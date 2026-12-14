"""Isolated PostgreSQL integration checks for project deletion."""

from __future__ import annotations

import asyncio
import os
import secrets
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path
from unittest.mock import patch

import asyncpg

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))


def _server_database_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, "/postgres", parsed.query, parsed.fragment)
    )


def _target_database_url(url: str, database_name: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            f"/{database_name}",
            parsed.query,
            parsed.fragment,
        )
    )


async def _reset_database(server_url: str, database_name: str) -> None:
    conn = await asyncpg.connect(server_url)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{database_name}"')
        await conn.execute(f'CREATE DATABASE "{database_name}"')
    finally:
        await conn.close()


def _run_migrations(target_url: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = target_url
    env["DB_BACKUP_CONFIRMED"] = "true"
    result = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(BACKEND_ROOT / "migrations" / "migrate.py"),
        ],
        cwd=BACKEND_ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)


def _storage_root() -> Path:
    configured = os.getenv("UPLOAD_STORAGE_ROOT")
    if not configured:
        raise RuntimeError("UPLOAD_STORAGE_ROOT must point at a dedicated test directory")
    path = Path(configured)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _create_upload_file(user_id: int, filename: str) -> Path:
    path = _storage_root() / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    target = path / filename
    target.write_bytes(b"isolated test workbook")
    return target


async def _create_user(db, email: str):
    from app.models.user import User

    user = User(
        name="Project Deletion Test",
        email=email,
        hashed_password=secrets.token_hex(32),
        plan="trial",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _create_project(db, user_id: int, saved_filename: str | None = None):
    from app.models.project import Project

    project = Project(
        owner_id=user_id,
        title=f"Deletion test {uuid.uuid4().hex[:8]}",
        industry="sales",
        language="zh",
        saved_filename=saved_filename,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


async def _create_related_records(db, project_id: int, user_id: int) -> None:
    from app.models.action_item import ActionExecution, ActionItem, ActionObservation
    from app.models.analysis_job import AnalysisJob
    from app.models.analysis_run import AnalysisRun
    from app.models.business_memory import BusinessMemory

    parent_run = AnalysisRun(
        project_id=project_id,
        summary="parent",
        result_json="{}",
        analysis_type="health_scan",
        analysis_direction="overview",
    )
    db.add(parent_run)
    await db.flush()

    child_run = AnalysisRun(
        project_id=project_id,
        summary="child",
        result_json="{}",
        analysis_type="verification",
        analysis_direction="verification",
        parent_run_id=parent_run.id,
    )
    db.add(child_run)
    await db.flush()

    action = ActionItem(
        project_id=project_id,
        source_run_id=parent_run.id,
        user_id=user_id,
        description="delete integration action",
        verification_run_id=child_run.id,
    )
    db.add(action)
    await db.flush()

    db.add(
        ActionExecution(
            action_id=action.id,
            project_id=project_id,
            user_id=user_id,
            client_key=f"delete-test-{uuid.uuid4().hex}",
        )
    )
    db.add(
        ActionObservation(
            action_id=action.id,
            verification_run_id=child_run.id,
            project_id=project_id,
            metric_name="total_sales",
            alignment="aligned",
            executed=True,
        )
    )
    db.add(
        AnalysisJob(
            user_id=user_id,
            project_id=project_id,
            idempotency_key=f"delete-test-{uuid.uuid4().hex}",
            analysis_type="full_analysis",
            analysis_direction="overview",
            result_run_id=child_run.id,
        )
    )
    db.add(BusinessMemory(project_id=project_id))
    await db.commit()


async def _project_row_count(db, model, project_id: int) -> int:
    from sqlalchemy import func, select

    result = await db.execute(
        select(func.count()).select_from(model).where(model.project_id == project_id)
    )
    return int(result.scalar_one() or 0)


async def _assert_project_deleted(db, project_id: int) -> None:
    from app.models.action_item import ActionExecution, ActionItem, ActionObservation
    from app.models.analysis_job import AnalysisJob
    from app.models.analysis_run import AnalysisRun
    from app.models.business_memory import BusinessMemory
    from app.models.project import Project

    assert await db.get(Project, project_id) is None
    for model in (
        AnalysisRun,
        ActionItem,
        ActionExecution,
        ActionObservation,
        AnalysisJob,
        BusinessMemory,
    ):
        assert await _project_row_count(db, model, project_id) == 0, model.__name__


async def _test_project_without_relations_deletes(db) -> None:
    from app.services import project_service

    user = await _create_user(db, f"no-rel-{uuid.uuid4().hex[:10]}@example.invalid")
    project = await _create_project(db, user.id)
    assert await project_service.delete_project(db, project.id, user.id) is True
    await _assert_project_deleted(db, project.id)


async def _test_project_with_relations_deletes(db) -> None:
    from app.services import project_service

    user = await _create_user(db, f"all-rel-{uuid.uuid4().hex[:10]}@example.invalid")
    project = await _create_project(db, user.id)
    await _create_related_records(db, project.id, user.id)
    assert await project_service.delete_project(db, project.id, user.id) is True
    await _assert_project_deleted(db, project.id)


async def _test_owner_cannot_delete_other_users_project(db) -> None:
    from app.services import project_service

    owner = await _create_user(db, f"owner-{uuid.uuid4().hex[:10]}@example.invalid")
    attacker = await _create_user(db, f"attacker-{uuid.uuid4().hex[:10]}@example.invalid")
    project = await _create_project(db, owner.id)
    assert await project_service.delete_project(db, project.id, attacker.id) is False
    assert await db.get(type(project), project.id) is not None


async def _test_file_cleanup_success_removes_only_owner_file(db) -> None:
    from app.services import project_service

    owner = await _create_user(db, f"file-owner-{uuid.uuid4().hex[:10]}@example.invalid")
    other = await _create_user(db, f"file-other-{uuid.uuid4().hex[:10]}@example.invalid")
    owner_file = _create_upload_file(owner.id, f"{uuid.uuid4().hex}.xlsx")
    other_file = _create_upload_file(other.id, f"{uuid.uuid4().hex}.xlsx")
    project = await _create_project(db, owner.id, saved_filename=owner_file.name)
    await _create_project(db, other.id, saved_filename=other_file.name)

    assert await project_service.delete_project(db, project.id, owner.id) is True
    assert not owner_file.exists()
    assert other_file.exists()
    await _assert_project_deleted(db, project.id)


async def _test_file_cleanup_failure_is_diagnosable(db) -> None:
    from app.core.upload_storage import UploadStorageError
    from app.services import project_service

    owner = await _create_user(db, f"fail-owner-{uuid.uuid4().hex[:10]}@example.invalid")
    other = await _create_user(db, f"fail-other-{uuid.uuid4().hex[:10]}@example.invalid")
    owner_file = _create_upload_file(owner.id, f"{uuid.uuid4().hex}.xlsx")
    other_file = _create_upload_file(other.id, f"{uuid.uuid4().hex}.xlsx")
    project = await _create_project(db, owner.id, saved_filename=owner_file.name)
    other_project = await _create_project(db, other.id, saved_filename=other_file.name)

    def refuse_delete(*args, **kwargs):
        raise UploadStorageError("forced cleanup failure")

    with patch("app.core.upload_storage.delete_upload", side_effect=refuse_delete):
        try:
            await project_service.delete_project(db, project.id, owner.id)
        except project_service.ProjectDeletionError:
            pass
        else:
            raise AssertionError("expected ProjectDeletionError")

    assert await db.get(type(project), project.id) is not None
    assert await db.get(type(other_project), other_project.id) is not None
    assert owner_file.exists()
    assert other_file.exists()


async def main() -> int:
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        print("DATABASE_URL must point at the isolated PostgreSQL test server")
        return 2

    database_name = f"lytio_pr1_p1_project_deletion_{int(time.time())}"
    target_url = _target_database_url(raw_url, database_name)
    os.environ["DATABASE_URL"] = target_url
    os.environ.setdefault("UPLOAD_STORAGE_ROOT", str(BACKEND_ROOT / "tests" / ".tmp" / "p1-uploads"))
    _storage_root()

    await _reset_database(_server_database_url(raw_url), database_name)
    _run_migrations(target_url)

    from app.core.database import async_session

    async with async_session() as db:
        await _test_project_without_relations_deletes(db)
        await _test_project_with_relations_deletes(db)
        await _test_owner_cannot_delete_other_users_project(db)
        await _test_file_cleanup_success_removes_only_owner_file(db)
        await _test_file_cleanup_failure_is_diagnosable(db)

    print("ALL PROJECT DELETION POSTGRES TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
