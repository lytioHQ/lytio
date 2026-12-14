"""Project deletion transaction and durable file cleanup tests."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.upload_storage import UploadStorageError
from app.models.project_file_cleanup import ProjectFileCleanupTask
from app.services import audit_service, project_service
from app.services.project_service import (
    list_due_project_file_cleanup_task_ids,
    process_project_file_cleanup_task,
)


@contextmanager
def temporary_upload_root():
    root = BACKEND_ROOT / "tests" / ".tmp" / f"project-file-cleanup-{uuid.uuid4().hex}"
    root.mkdir(parents=True)
    original = os.environ.get("UPLOAD_STORAGE_ROOT")
    os.environ["UPLOAD_STORAGE_ROOT"] = str(root)
    try:
        yield root
    finally:
        if original is None:
            os.environ.pop("UPLOAD_STORAGE_ROOT", None)
        else:
            os.environ["UPLOAD_STORAGE_ROOT"] = original
        shutil.rmtree(root)


class FakeResult:
    def __init__(self, *, scalar: Any = None, rowcount: int = 0) -> None:
        self.scalar = scalar
        self.rowcount = rowcount

    def scalar_one_or_none(self) -> Any:
        return self.scalar


class FakeScalars:
    def __init__(self, values: list[Any]) -> None:
        self.values = values

    def all(self) -> list[Any]:
        return self.values


class ScalarListResult:
    def __init__(self, values: list[Any]) -> None:
        self.values = values

    def scalars(self) -> FakeScalars:
        return FakeScalars(self.values)


class FakeSession:
    def __init__(
        self,
        *,
        project: Any = None,
        task: Any = None,
        rowcount: int = 0,
        commit_error: Exception | None = None,
    ) -> None:
        self.project = project
        self.task = task
        self.rowcount = rowcount
        self.commit_error = commit_error
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.executed: list[Any] = []
        self.commits = 0
        self.rollbacks = 0
        self.refreshed: list[Any] = []

    async def execute(self, query: Any) -> FakeResult | ScalarListResult:
        self.executed.append(query)
        if isinstance(query, SimpleNamespace) and query.kind == "scalar_list":
            return ScalarListResult(query.values)
        result = FakeResult(scalar=self.project, rowcount=self.rowcount)
        if result.rowcount and self.task is not None and hasattr(query, "compile"):
            for key, value in query.compile().params.items():
                if key != "id_1" and hasattr(self.task, key):
                    setattr(self.task, key, value)
        return result

    async def get(self, _model: Any, _item_id: int) -> Any:
        return self.task

    def add(self, item: Any) -> None:
        self.added.append(item)

    async def delete(self, item: Any) -> None:
        self.deleted.append(item)

    async def flush(self) -> None:
        for item in self.added:
            if getattr(item, "id", None) is None:
                item.id = len(self.added)
        if self.added and isinstance(self.added[-1], ProjectFileCleanupTask):
            self.task = self.added[-1]

    async def commit(self) -> None:
        if self.commit_error is not None:
            raise self.commit_error
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def refresh(self, item: Any) -> None:
        self.refreshed.append(item)


class StagedUpdateSession(FakeSession):
    def __init__(self, *, task: Any, rowcount: int, commit_error: Exception) -> None:
        super().__init__(task=task, rowcount=rowcount)
        self.commit_error = commit_error
        self.staged_query: Any = None

    async def execute(self, query: Any) -> FakeResult:
        self.executed.append(query)
        self.staged_query = query
        return FakeResult(rowcount=self.rowcount)

    async def commit(self) -> None:
        if self.commit_error is not None:
            raise self.commit_error
        if self.staged_query is not None and self.task is not None:
            for key, value in self.staged_query.compile().params.items():
                if key != "id_1" and hasattr(self.task, key):
                    setattr(self.task, key, value)
        self.commits += 1


def scalar_list(values: list[Any]) -> Any:
    return SimpleNamespace(kind="scalar_list", values=values)


def write_user_file(root: Path, owner_id: int, filename: str = "workbook.xlsx") -> Path:
    user_dir = root / str(owner_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    path = user_dir / filename
    path.write_bytes(b"workbook")
    return path


def make_task(
    *,
    saved_filename: str = "workbook.xlsx",
    owner_id: int = 42,
    status: str = "pending",
) -> ProjectFileCleanupTask:
    return ProjectFileCleanupTask(
        id=7,
        project_id=1,
        owner_id=owner_id,
        saved_filename=saved_filename,
        status=status,
        attempts=0,
    )


def test_owner_delete_is_committed_before_file_cleanup():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(project=project, rowcount=1)
        assert asyncio.run(project_service.delete_project(db, 1, 42)) is True
        assert db.commits == 2
        assert not path.exists()
        assert len(db.added) == 2
        assert db.added[0].saved_filename == "workbook.xlsx"
        assert db.added[1].event == "delete"


def test_non_owner_cannot_delete_or_touch_file():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(project=None, rowcount=1)
        assert asyncio.run(project_service.delete_project(db, 1, 43)) is False
        assert path.exists()
        assert db.commits == 0
        assert not db.deleted


def test_commit_failure_does_not_delete_file():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(
            project=project,
            rowcount=1,
            commit_error=RuntimeError("forced commit failure"),
        )
        try:
            asyncio.run(project_service.delete_project(db, 1, 42))
        except RuntimeError:
            pass
        else:
            raise AssertionError("expected commit failure to propagate")
        assert path.exists()
        assert db.rollbacks == 1


def test_audit_failure_prevents_commit_and_file_deletion():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(project=project, rowcount=1)
        original = audit_service.log_event

        async def fail_log_event(*args: Any, **kwargs: Any) -> None:
            raise RuntimeError("forced audit failure")

        audit_service.log_event = fail_log_event  # type: ignore[method-assign]
        try:
            try:
                asyncio.run(project_service.delete_project(db, 1, 42))
            except RuntimeError:
                pass
            else:
                raise AssertionError("expected audit failure to propagate")
            assert path.exists()
            assert db.commits == 0
        finally:
            audit_service.log_event = original  # type: ignore[method-assign]


def test_cleanup_success_only_deletes_task_file():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        other_file = write_user_file(root, 43)
        task = make_task()
        db = FakeSession(task=task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, task.id))
        assert result == {"status": "completed", "task_id": 7, "removed": True}
        assert task.status == "completed"
        assert task.attempts == 1
        assert not path.exists()
        assert other_file.exists()
        assert db.commits == 1


def test_cleanup_failure_keeps_retryable_task():
    with temporary_upload_root() as root:
        directory = root / "42"
        directory.mkdir(parents=True)
        blocked = directory / "workbook.xlsx"
        blocked.mkdir()
        before = datetime.now(timezone.utc)
        task = make_task()
        db = FakeSession(task=task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, task.id))
        assert result == {"status": "failed", "task_id": 7, "removed": False}
        assert task.status == "failed"
        assert task.attempts == 1
        assert task.last_error.startswith("Refusing to delete")
        assert task.next_attempt_at > before
        assert blocked.exists()


def test_status_write_failure_keeps_retry_task_and_is_safe_on_retry():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        other_file = write_user_file(root, 43)
        task = make_task()
        db = StagedUpdateSession(
            task=task,
            rowcount=1,
            commit_error=RuntimeError("forced task status commit failure"),
        )
        try:
            asyncio.run(process_project_file_cleanup_task(db, task.id))
        except RuntimeError:
            pass
        else:
            raise AssertionError("expected task status commit failure to propagate")

        assert not path.exists()
        assert other_file.exists()
        assert task.status == "pending"

        db = FakeSession(task=task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, task.id))
        assert result == {"status": "completed", "task_id": 7, "removed": False}
        assert task.status == "completed"
        assert other_file.exists()


def test_missing_file_is_an_idempotent_completed_cleanup():
    task = make_task(saved_filename="missing.xlsx")
    db = FakeSession(task=task, rowcount=1)
    result = asyncio.run(process_project_file_cleanup_task(db, task.id))
    assert result == {"status": "completed", "task_id": 7, "removed": False}
    assert task.status == "completed"


def test_path_traversal_task_cannot_delete_other_user_file():
    with temporary_upload_root() as root:
        other_file = write_user_file(root, 43)
        task = make_task(saved_filename="../43/workbook.xlsx")
        db = FakeSession(task=task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, task.id))
        assert result["status"] == "failed"
        assert other_file.exists()


def test_directory_and_symlink_targets_are_rejected():
    with temporary_upload_root() as root:
        directory = write_user_file(root, 42, "directory.xlsx")
        directory.unlink()
        directory.mkdir()
        task = make_task(saved_filename="directory.xlsx")
        db = FakeSession(task=task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, task.id))
        assert result["status"] == "failed"
        assert directory.exists()

        outside = root / "outside.xlsx"
        outside.write_bytes(b"outside")
        link = root / "42" / "link.xlsx"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            return
        link_task = make_task(saved_filename="link.xlsx")
        db = FakeSession(task=link_task, rowcount=1)
        result = asyncio.run(process_project_file_cleanup_task(db, link_task.id))
        assert result["status"] == "failed"
        assert outside.exists()
        assert link.exists()


def test_cleanup_model_prevents_duplicate_project_file_tasks():
    table = ProjectFileCleanupTask.__table__
    unique_indexes = {
        tuple(column.name for column in index.columns)
        for index in table.indexes
        if index.unique and index.name == "uq_project_file_cleanup_task"
    }
    assert ("project_id", "owner_id", "saved_filename") in unique_indexes
    check = next(
        constraint
        for constraint in table.constraints
        if getattr(constraint, "name", "") == "project_file_cleanup_tasks_status_check"
    )
    assert "pending" in str(check.sqltext)
    assert "failed" in str(check.sqltext)
    assert "completed" in str(check.sqltext)


def test_model_and_migration_014_definitions_align():
    table = ProjectFileCleanupTask.__table__
    expected_columns = {
        "id",
        "project_id",
        "owner_id",
        "saved_filename",
        "status",
        "attempts",
        "next_attempt_at",
        "last_attempt_at",
        "last_error",
        "created_at",
        "updated_at",
        "processed_at",
    }
    assert {column.name for column in table.columns} == expected_columns
    assert table.c.status.nullable is False
    assert table.c.status.server_default is not None
    assert table.c.attempts.server_default is not None

    actual_indexes = {
        index.name: (
            index.unique,
            tuple(column.name for column in index.columns),
        )
        for index in table.indexes
    }
    assert actual_indexes["uq_project_file_cleanup_task"] == (
        True,
        ("project_id", "owner_id", "saved_filename"),
    )
    assert actual_indexes["ix_project_file_cleanup_tasks_project_id"] == (
        False,
        ("project_id",),
    )
    assert actual_indexes["ix_project_file_cleanup_tasks_status_next_attempt"] == (
        False,
        ("status", "next_attempt_at"),
    )
    assert actual_indexes["ix_project_file_cleanup_tasks_owner"] == (
        False,
        ("owner_id",),
    )

    migration = (
        BACKEND_ROOT / "migrations" / "014_project_file_cleanup_tasks.sql"
    ).read_text(encoding="utf-8")
    for index_name in actual_indexes:
        assert f"CREATE {'UNIQUE ' if actual_indexes[index_name][0] else ''}INDEX IF NOT EXISTS {index_name}" in migration
    assert "ix_project_file_cleanup_tasks_project_id" in migration
    assert "ADD CONSTRAINT" not in migration


def test_due_task_listing_respects_limit():
    db = FakeSession()
    query = None
    original_execute = db.execute

    async def execute(q: Any) -> ScalarListResult:
        nonlocal query
        query = q
        limit = getattr(query, "_limit", None)
        values = [1, 2, 3]
        if limit is not None:
            values = values[:limit]
        return ScalarListResult(values)

    db.execute = execute  # type: ignore[method-assign]
    try:
        ids = asyncio.run(
            list_due_project_file_cleanup_task_ids(
                db,
                datetime.now(timezone.utc),
                2,
            )
        )
    finally:
        db.execute = original_execute  # type: ignore[method-assign]

    assert ids == [1, 2]
    assert query is not None
    assert "LIMIT" in str(query.compile()).upper()


def test_migration_is_additive_and_has_no_project_fk():
    sql = (BACKEND_ROOT / "migrations" / "014_project_file_cleanup_tasks.sql").read_text(
        encoding="utf-8"
    )
    assert "CREATE TABLE IF NOT EXISTS project_file_cleanup_tasks" in sql
    assert "REFERENCES projects" not in sql
    assert "ON DELETE" not in sql
    assert "status IN ('pending', 'failed', 'completed')" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_project_file_cleanup_task" in sql


def test_project_deleted_success_log_is_emitted_after_commit():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(project=project, rowcount=1)
        events: list[str] = []
        original_commit = db.commit
        project_commit_seen = False

        async def commit() -> None:
            nonlocal project_commit_seen
            if project_commit_seen:
                events.append("cleanup_status_commit")
            else:
                events.append("project_commit")
                project_commit_seen = True
            await original_commit()

        db.commit = commit  # type: ignore[method-assign]

        with patch(
            "app.core.logging_config.logger.info",
            side_effect=lambda *args, **kwargs: events.append("success_log"),
        ):
            assert asyncio.run(project_service.delete_project(db, 1, 42)) is True

        assert events == [
            "project_commit",
            "success_log",
            "cleanup_status_commit",
        ]
        assert not path.exists()


def test_project_deleted_success_log_is_omitted_on_commit_failure():
    with temporary_upload_root() as root:
        path = write_user_file(root, 42)
        project = SimpleNamespace(id=1, owner_id=42, saved_filename="workbook.xlsx")
        db = FakeSession(
            project=project,
            rowcount=1,
            commit_error=RuntimeError("forced commit failure"),
        )
        events: list[str] = []

        with patch(
            "app.core.logging_config.logger.info",
            side_effect=lambda *args, **kwargs: events.append("success_log"),
        ):
            try:
                asyncio.run(project_service.delete_project(db, 1, 42))
            except RuntimeError:
                pass
            else:
                raise AssertionError("expected commit failure to propagate")

        assert events == []
        assert db.rollbacks == 1
        assert path.exists()
