"""Real PostgreSQL integration checks for project deletion safety."""

from __future__ import annotations

import asyncio
import os
import secrets
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

os.environ["DATABASE_URL"] = os.environ.get(
    "DATABASE_URL",
    "postgresql://lytio_test@127.0.0.1:55435/lytio_pg_integration_test",
)
os.environ["UPLOAD_STORAGE_ROOT"] = str(
    BACKEND_ROOT / "tests" / ".tmp" / "pg-integration-uploads-20261214"
)
os.environ["UPLOAD_STORAGE_ROOT"] = str(Path(os.environ["UPLOAD_STORAGE_ROOT"]))

from sqlalchemy import delete, func, select, text

from app.core.database import async_session
from app.core.upload_storage import UploadStorageError, save_upload
from app.models.action_item import ActionExecution, ActionItem, ActionObservation
from app.models.analysis_job import AnalysisJob
from app.models.analysis_run import AnalysisRun
from app.models.audit_log import AuditLog
from app.models.business_memory import BusinessMemory
from app.models.project import Project
from app.models.project_file_cleanup import ProjectFileCleanupTask
from app.models.user import User
from app.services import project_service
from app.services.project_service import process_project_file_cleanup_task


ASYNCIO_OK = True


def unique_project_id() -> int:
    return 900000 + (uuid.uuid4().int % 90000)


def print_result(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" detail={detail}" if detail else ""))


async def create_user(db: Any, email: str) -> User:
    user = User(
        name="Project Deletion PG Integration",
        email=email,
        hashed_password=secrets.token_hex(32),
        plan="trial",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def create_project(db: Any, owner_id: int, saved_filename: str | None) -> Project:
    project = Project(
        owner_id=owner_id,
        title=f"PG integration {uuid.uuid4().hex[:10]}",
        industry="sales",
        language="zh",
        saved_filename=saved_filename,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


async def create_related_records(db: Any, project_id: int, user_id: int) -> None:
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
        description="pg integration action",
        verification_run_id=child_run.id,
    )
    db.add(action)
    await db.flush()
    db.add(
        ActionExecution(
            action_id=action.id,
            project_id=project_id,
            user_id=user_id,
            client_key=f"pg-integration-{uuid.uuid4().hex}",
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
            idempotency_key=f"pg-integration-{uuid.uuid4().hex}",
            analysis_type="full_analysis",
            analysis_direction="overview",
            result_run_id=child_run.id,
        )
    )
    db.add(BusinessMemory(project_id=project_id))
    await db.commit()


async def scalar_count(db: Any, model: Any, project_id: int | None = None) -> int:
    query = select(func.count()).select_from(model)
    if project_id is not None:
        query = query.where(model.project_id == project_id)
    result = await db.execute(query)
    return int(result.scalar_one() or 0)


async def scalar_one(db: Any, query: Any) -> Any:
    result = await db.execute(query)
    return result.scalar_one()


async def test_normal_delete() -> None:
    async with async_session() as db:
        user = await create_user(db, f"normal-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(user.id, "workbook.xlsx", b"pg integration")
        project = await create_project(db, user.id, saved_filename)
        await create_related_records(db, project.id, user.id)

        events: list[str] = []
        original_delete = project_service.delete_upload

        def delete_upload_wrapper(user_id: int, filename: str) -> bool:
            events.append("file_cleanup")
            return original_delete(user_id, filename)

        with patch.object(
            project_service,
            "delete_upload",
            side_effect=delete_upload_wrapper,
        ), patch(
            "app.core.logging_config.logger.info",
            side_effect=lambda *args, **kwargs: events.append("success_log"),
        ):
            deleted = await project_service.delete_project(db, project.id, user.id)

        assert deleted is True
        assert events == ["success_log", "file_cleanup"], events
        assert not file_path.exists()
        assert await db.get(Project, project.id) is None
        assert await scalar_count(db, AnalysisRun, project.id) == 0
        assert await scalar_count(db, ActionItem, project.id) == 0
        assert await scalar_count(db, ActionExecution, project.id) == 0
        assert await scalar_count(db, ActionObservation, project.id) == 0
        assert await scalar_count(db, AnalysisJob, project.id) == 0
        assert await scalar_count(db, BusinessMemory, project.id) == 0
        assert await scalar_count(db, AuditLog, project.id) == 1
        assert await scalar_count(db, ProjectFileCleanupTask, project.id) == 1
        task_result = await db.execute(
            select(ProjectFileCleanupTask).where(
                ProjectFileCleanupTask.project_id == project.id
            )
        )
        task = task_result.scalar_one()
        assert task.status == "completed"
        assert task.attempts == 1
        assert task.processed_at is not None
        assert task.last_error is None


async def test_non_owner_delete() -> None:
    async with async_session() as db:
        owner = await create_user(db, f"owner-{uuid.uuid4().hex[:12]}@example.invalid")
        attacker = await create_user(db, f"attacker-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(owner.id, "workbook.xlsx", b"owner file")
        project = await create_project(db, owner.id, saved_filename)
        deleted = await project_service.delete_project(db, project.id, attacker.id)
        assert deleted is False
        assert await db.get(Project, project.id) is not None
        assert file_path.exists()
        assert await scalar_count(db, ProjectFileCleanupTask, project.id) == 0
        assert await scalar_count(db, AuditLog, project.id) == 0


async def test_commit_failure_rolls_back_everything() -> None:
    async with async_session() as db:
        user = await create_user(db, f"commit-fail-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(user.id, "workbook.xlsx", b"rollback file")
        project = await create_project(db, user.id, saved_filename)
        await create_related_records(db, project.id, user.id)
        project_id = project.id

        async def oversized_audit_event(
            session: Any,
            user_id: int,
            event: str,
            project_id: int | None = None,
            *,
            commit: bool = True,
        ) -> None:
            session.add(
                AuditLog(
                    user_id=user_id,
                    event="x" * 51,
                    project_id=project_id,
                )
            )

        logged: list[Any] = []
        with patch(
            "app.services.audit_service.log_event",
            side_effect=oversized_audit_event,
        ), patch(
            "app.core.logging_config.logger.info",
            side_effect=lambda *args, **kwargs: logged.append(args[0]),
        ):
            try:
                await project_service.delete_project(db, project_id, user.id)
            except Exception:
                pass
            else:
                raise AssertionError("expected commit failure")

        await db.rollback()
        assert await db.get(Project, project_id) is not None
        assert await scalar_count(db, AuditLog, project_id) == 0
        assert await scalar_count(db, ProjectFileCleanupTask, project_id) == 0
        assert await scalar_count(db, AnalysisRun, project_id) == 2
        assert await scalar_count(db, ActionItem, project_id) == 1
        assert await scalar_count(db, ActionExecution, project_id) == 1
        assert await scalar_count(db, ActionObservation, project_id) == 1
        assert await scalar_count(db, AnalysisJob, project_id) == 1
        assert await scalar_count(db, BusinessMemory, project_id) == 1
        assert file_path.exists()
        assert not logged


async def test_concurrent_duplicate_delete() -> None:
    async with async_session() as db:
        user = await create_user(db, f"concurrent-del-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(user.id, "workbook.xlsx", b"concurrent file")
        project = await create_project(db, user.id, saved_filename)
        await create_related_records(db, project.id, user.id)

    async with async_session() as session_a, async_session() as session_b:
        results = await asyncio.gather(
            project_service.delete_project(session_a, project.id, user.id),
            project_service.delete_project(session_b, project.id, user.id),
            return_exceptions=True,
        )

    assert not isinstance(results[0], Exception), results[0]
    assert not isinstance(results[1], Exception), results[1]
    assert results[0] is True
    assert results[1] is False

    async with async_session() as db:
        assert await db.get(Project, project.id) is None
        assert await scalar_count(db, AuditLog, project.id) == 1
        assert await scalar_count(db, ProjectFileCleanupTask, project.id) == 1
        task = (
            await db.execute(
                select(ProjectFileCleanupTask).where(
                    ProjectFileCleanupTask.project_id == project.id
                )
            )
        ).scalar_one()
        assert task.status == "completed"
        assert task.attempts == 1
        assert not file_path.exists()


async def test_concurrent_cleanup() -> None:
    async with async_session() as db:
        user = await create_user(db, f"concurrent-task-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(user.id, "workbook.xlsx", b"concurrent cleanup")
        task = ProjectFileCleanupTask(
            project_id=unique_project_id(),
            owner_id=user.id,
            saved_filename=saved_filename,
            status="pending",
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)

    async with async_session() as session_a, async_session() as session_b:
        results = await asyncio.gather(
            process_project_file_cleanup_task(session_a, task.id),
            process_project_file_cleanup_task(session_b, task.id),
            return_exceptions=True,
        )

    assert not isinstance(results[0], Exception), results[0]
    assert not isinstance(results[1], Exception), results[1]
    assert results[0]["status"] == "completed"
    assert results[1]["status"] == "completed"
    assert not file_path.exists()

    async with async_session() as db:
        task_result = await db.execute(
            select(ProjectFileCleanupTask).where(ProjectFileCleanupTask.id == task.id)
        )
        current = task_result.scalar_one()
        assert current.status == "completed"
        assert current.attempts == 1
        assert current.processed_at is not None
        repeat = await process_project_file_cleanup_task(db, task.id)
        assert repeat["status"] == "skipped"
        assert current.attempts == 1


async def test_file_edge_cases_and_retry() -> None:
    async with async_session() as db:
        # Missing file completes only after path validation.
        missing_task = ProjectFileCleanupTask(
            project_id=unique_project_id(),
            owner_id=42,
            saved_filename="missing.xlsx",
            status="pending",
        )
        db.add(missing_task)
        await db.commit()
        await db.refresh(missing_task)
        result = await process_project_file_cleanup_task(db, missing_task.id)
        assert result["status"] == "completed"
        assert result["removed"] is False
        assert missing_task.status == "completed"

        # Path traversal is rejected and another owner's file survives.
        other_file = Path(os.environ["UPLOAD_STORAGE_ROOT"]) / "43" / "secret.xlsx"
        other_file.parent.mkdir(parents=True, exist_ok=True)
        other_file.write_bytes(b"secret")
        traversal_task = ProjectFileCleanupTask(
            project_id=unique_project_id(),
            owner_id=42,
            saved_filename="../43/secret.xlsx",
            status="pending",
        )
        db.add(traversal_task)
        await db.commit()
        await db.refresh(traversal_task)
        result = await process_project_file_cleanup_task(db, traversal_task.id)
        assert result["status"] == "failed"
        assert traversal_task.status == "failed"
        assert traversal_task.attempts == 1
        assert traversal_task.next_attempt_at is not None
        assert other_file.exists()

        # Directory targets are rejected.
        directory = Path(os.environ["UPLOAD_STORAGE_ROOT"]) / "42" / "directory.xlsx"
        directory.parent.mkdir(parents=True, exist_ok=True)
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir()
        directory_task = ProjectFileCleanupTask(
            project_id=unique_project_id(),
            owner_id=42,
            saved_filename="directory.xlsx",
            status="pending",
        )
        db.add(directory_task)
        await db.commit()
        await db.refresh(directory_task)
        result = await process_project_file_cleanup_task(db, directory_task.id)
        assert result["status"] == "failed"
        assert directory.exists()

        # Cross-user files remain unreachable from another owner's task.
        cross_file = Path(os.environ["UPLOAD_STORAGE_ROOT"]) / "43" / "cross-owner.xlsx"
        cross_file.parent.mkdir(parents=True, exist_ok=True)
        cross_file.write_bytes(b"cross owner")
        cross_task = ProjectFileCleanupTask(
            project_id=unique_project_id(),
            owner_id=42,
            saved_filename="cross-owner.xlsx",
            status="pending",
        )
        db.add(cross_task)
        await db.commit()
        await db.refresh(cross_task)
        result = await process_project_file_cleanup_task(db, cross_task.id)
        assert result["status"] == "completed"
        assert cross_file.exists()

        # Symlink deletion is rejected when the OS permits creating symlinks.
        outside = Path(os.environ["UPLOAD_STORAGE_ROOT"]) / "outside.xlsx"
        outside.write_bytes(b"outside")
        link = Path(os.environ["UPLOAD_STORAGE_ROOT"]) / "42" / "symlink.xlsx"
        try:
            if link.exists() or link.is_symlink():
                link.unlink()
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            print("NOT VERIFIED symlink case (OS denied symlink creation)")
        else:
            symlink_task = ProjectFileCleanupTask(
                project_id=unique_project_id(),
                owner_id=42,
                saved_filename="symlink.xlsx",
                status="pending",
            )
            db.add(symlink_task)
            await db.commit()
            await db.refresh(symlink_task)
            result = await process_project_file_cleanup_task(db, symlink_task.id)
            assert result["status"] == "failed"
            assert outside.exists()
            assert link.exists()


async def test_status_commit_failure_and_retry() -> None:
    async with async_session() as db:
        await db.execute(
            delete(ProjectFileCleanupTask).where(
                ProjectFileCleanupTask.project_id == 900007
            )
        )
        await db.commit()
        await db.execute(
            text(
                """
                create or replace function force_cleanup_status_failure()
                returns trigger
                language plpgsql
                as $$
                begin
                  if new.status = 'completed'
                     and old.status in ('pending', 'failed')
                     and new.project_id = 900007 then
                    raise exception 'FORCED_CLEANUP_STATUS_COMMIT_FAILURE';
                  end if;
                  return new;
                end;
                $$
                """
            )
        )
        await db.execute(
            text(
                """
                create trigger trg_force_cleanup_status_failure
                before update on project_file_cleanup_tasks
                for each row execute function force_cleanup_status_failure()
                """
            )
        )
        await db.commit()

        user = await create_user(db, f"commit-fail-task-{uuid.uuid4().hex[:12]}@example.invalid")
        file_path, saved_filename = save_upload(user.id, "workbook.xlsx", b"status commit failure")
        task = ProjectFileCleanupTask(
            project_id=900007,
            owner_id=user.id,
            saved_filename=saved_filename,
            status="pending",
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        task_id = task.id

    try:
        async with async_session() as db:
            await process_project_file_cleanup_task(db, task_id)
        raise AssertionError("expected forced status commit failure")
    except Exception:
        pass

    finally:
        async with async_session() as db:
            await db.execute(text("drop trigger if exists trg_force_cleanup_status_failure on project_file_cleanup_tasks"))
            await db.execute(text("drop function if exists force_cleanup_status_failure()"))
            await db.commit()

    assert not file_path.exists()
    async with async_session() as db:
        task = await db.get(ProjectFileCleanupTask, task_id)
        assert task is not None
        assert task.status == "pending"
        assert task.attempts == 0
        result = await process_project_file_cleanup_task(db, task_id)
        assert result["status"] == "completed"
        assert result["removed"] is False
        await db.refresh(task)
        assert task.status == "completed"
        assert task.attempts == 1


async def main() -> int:
    await test_normal_delete()
    print("PASS A_normal_delete")
    await test_non_owner_delete()
    print("PASS B_non_owner_delete")
    await test_commit_failure_rolls_back_everything()
    print("PASS C_commit_failure_rollback")
    await test_concurrent_duplicate_delete()
    print("PASS D_concurrent_duplicate_delete")
    await test_concurrent_cleanup()
    print("PASS E_concurrent_cleanup")
    await test_file_edge_cases_and_retry()
    print("PASS F_file_edge_cases_and_retry")
    await test_status_commit_failure_and_retry()
    print("PASS F_status_commit_failure_and_retry")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
