from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.upload_storage import UploadStorageError, delete_upload, resolve_upload_path
from app.models.project_file_cleanup import ProjectFileCleanupTask
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectUpdate


CLEANUP_RETRY_SECONDS = 60
CLEANUP_MAX_ERROR_LENGTH = 500


class ProjectDeletionError(RuntimeError):
    """Raised when uploaded-file cleanup prevents a safe project deletion."""


async def list_projects(db: AsyncSession, user_id: int) -> list[Project]:
    result = await db.execute(
        select(Project)
        .where(Project.owner_id == user_id, Project.status != "archived")
        .order_by(Project.last_opened_at.desc())
    )
    return list(result.scalars().all())


async def get_project(db: AsyncSession, project_id: int, user_id: int) -> Project | None:
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    return result.scalar_one_or_none()


async def create_project(db: AsyncSession, user_id: int, data: ProjectCreate) -> Project:
    project = Project(
        owner_id=user_id,
        title=data.title,
        industry=data.industry,
        language=data.language,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


async def save_schema_mapping(
    db: AsyncSession, project_id: int, user_id: int, mapping: dict,
) -> Project | None:
    """Persist a schema_mapping payload onto a project (overwrite)."""
    project = await get_project(db, project_id, user_id)
    if not project:
        return None
    project.schema_mapping = mapping
    project.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(project)
    return project


async def ensure_schema_mapping(
    db: AsyncSession,
    project_id: int,
    user_id: int,
    *,
    sheet_name: str | None = None,
) -> dict | None:
    """Auto-detect and persist a mapping when a project has none yet.
    Never blocks upload or analysis on detection failures."""
    project = await get_project(db, project_id, user_id)
    if not project or not project.saved_filename:
        return None
    if project.schema_mapping:
        return project.schema_mapping
    try:
        from app.services.schema_intelligence import detect_schema_intelligent
        from app.services.workbook_service import extract_canonical_dataset
        dataset = extract_canonical_dataset(
            user_id,
            project.saved_filename,
            sheet_name=sheet_name,
        )
        detection = await detect_schema_intelligent(
            dataset["headers"], dataset["column_types"], rows_sample=dataset["rows"][:200],
            industry_hint=project.industry, source_file=project.saved_filename,
            user_id=user_id, db=db,
        )
        mapping = detection.to_dict()
        project.schema_mapping = mapping
        project.updated_at = datetime.now(timezone.utc)
        await db.commit()
        return mapping
    except Exception:
        from app.core.logging_config import logger
        logger.warning(
            "schema_mapping_detect_skipped",
            extra={"event": "schema_mapping", "project_id": project_id}, exc_info=True,
        )
        return None
    await db.refresh(project)
    return project


async def update_project(db: AsyncSession, project_id: int, user_id: int, data: ProjectUpdate) -> Project | None:
    project = await get_project(db, project_id, user_id)
    if not project:
        return None
    if data.title is not None:
        project.title = data.title
    if data.status is not None:
        project.status = data.status
    project.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(project)
    return project


async def touch_project(db: AsyncSession, project_id: int, user_id: int) -> None:
    await db.execute(
        update(Project)
        .where(Project.id == project_id, Project.owner_id == user_id)
        .values(last_opened_at=datetime.now(timezone.utc))
    )
    await db.commit()


async def set_project_file(
    db: AsyncSession, project_id: int, user_id: int,
    original_filename: str, saved_filename: str,
) -> None:
    await db.execute(
        update(Project)
        .where(Project.id == project_id, Project.owner_id == user_id)
        .values(
            original_filename=original_filename,
            saved_filename=saved_filename,
            status="ready",
            # M2.14.5: a replaced dataset invalidates the previous schema mapping.
            schema_mapping=None,
        )
    )
    await db.commit()


async def delete_project(db: AsyncSession, project_id: int, user_id: int) -> bool:
    """Delete project data, then durably clean its owned workbook."""
    from app.models.analysis_run import AnalysisRun
    from app.models.action_item import ActionExecution, ActionItem, ActionObservation
    from app.models.analysis_job import AnalysisJob
    from app.models.business_memory import BusinessMemory
    from app.services import audit_service

    result = await db.execute(
        select(Project)
        .where(Project.id == project_id, Project.owner_id == user_id)
        .with_for_update()
    )
    project = result.scalar_one_or_none()
    if not project:
        return False

    saved_filename = project.saved_filename
    if saved_filename:
        try:
            resolve_upload_path(user_id, saved_filename, project=project)
        except UploadStorageError as exc:
            from app.core.logging_config import logger
            logger.warning(
                "project_file_delete_failed",
                extra={"event": "project_delete", "user_id": user_id, "project_id": project_id},
                exc_info=exc,
            )
            raise ProjectDeletionError(
                "Uploaded file cleanup failed; project was not deleted"
            ) from exc

    # Delete child rows before their referenced parents. All rows are already
    # constrained to the authorized project, so no other user's data is touched.
    await db.execute(delete(ActionObservation).where(ActionObservation.project_id == project_id))
    await db.execute(delete(ActionExecution).where(ActionExecution.project_id == project_id))
    await db.execute(delete(AnalysisJob).where(AnalysisJob.project_id == project_id))
    await db.execute(delete(ActionItem).where(ActionItem.project_id == project_id))
    await db.execute(delete(BusinessMemory).where(BusinessMemory.project_id == project_id))
    await db.execute(delete(AnalysisRun).where(AnalysisRun.project_id == project_id))

    # Delete the project itself
    await db.delete(project)

    cleanup_task = None
    if saved_filename:
        cleanup_task = ProjectFileCleanupTask(
            project_id=project_id,
            owner_id=user_id,
            saved_filename=saved_filename,
            status="pending",
        )
        db.add(cleanup_task)
        await db.flush()

    # Audit log + structured logging
    await audit_service.log_event(db, user_id, "delete", project_id, commit=False)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    from app.core.logging_config import logger
    logger.info("project_deleted", extra={"event": "delete", "user_id": user_id, "project_id": project_id})

    if cleanup_task is not None:
        await process_project_file_cleanup_task(db, int(cleanup_task.id))

    return True


async def process_project_file_cleanup_task(
    db: AsyncSession,
    task_id: int,
) -> dict[str, object]:
    """Safely process one durable cleanup task and persist its terminal state."""
    task = await db.get(ProjectFileCleanupTask, task_id)
    if task is None or task.status == "completed":
        return {"status": "skipped", "task_id": task_id, "removed": False}

    now = datetime.now(timezone.utc)
    try:
        resolve_upload_path(task.owner_id, task.saved_filename)
        removed = delete_upload(task.owner_id, task.saved_filename)
    except Exception as exc:
        await _mark_project_file_cleanup_failed(db, task, exc, now)
        return {"status": "failed", "task_id": task_id, "removed": False}

    await _mark_project_file_cleanup_completed(db, task, now)
    return {"status": "completed", "task_id": task_id, "removed": removed}


async def list_due_project_file_cleanup_task_ids(
    db: AsyncSession,
    now: datetime,
    limit: int,
) -> list[int]:
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000")
    result = await db.execute(
        select(ProjectFileCleanupTask.id)
        .where(
            ProjectFileCleanupTask.status.in_(["pending", "failed"]),
            ProjectFileCleanupTask.next_attempt_at <= now,
        )
        .order_by(
            ProjectFileCleanupTask.next_attempt_at.asc(),
            ProjectFileCleanupTask.id.asc(),
        )
        .limit(limit)
    )
    return list(result.scalars().all())


async def _mark_project_file_cleanup_completed(
    db: AsyncSession,
    task: ProjectFileCleanupTask,
    now: datetime,
) -> None:
    result = await db.execute(
        update(ProjectFileCleanupTask)
        .where(
            ProjectFileCleanupTask.id == task.id,
            ProjectFileCleanupTask.status.in_(["pending", "failed"]),
        )
        .values(
            status="completed",
            attempts=(task.attempts or 0) + 1,
            last_attempt_at=now,
            last_error=None,
            next_attempt_at=now,
            processed_at=now,
            updated_at=now,
        )
    )
    if result.rowcount == 1:
        await db.commit()
        await db.refresh(task)
        return
    await db.rollback()


async def _mark_project_file_cleanup_failed(
    db: AsyncSession,
    task: ProjectFileCleanupTask,
    exc: Exception,
    now: datetime,
) -> None:
    result = await db.execute(
        update(ProjectFileCleanupTask)
        .where(
            ProjectFileCleanupTask.id == task.id,
            ProjectFileCleanupTask.status.in_(["pending", "failed"]),
        )
        .values(
            status="failed",
            attempts=(task.attempts or 0) + 1,
            last_attempt_at=now,
            last_error=_cleanup_error_message(exc),
            next_attempt_at=now + timedelta(seconds=CLEANUP_RETRY_SECONDS),
            processed_at=None,
            updated_at=now,
        )
    )
    if result.rowcount == 1:
        await db.commit()
        await db.refresh(task)
        return
    await db.rollback()


def _cleanup_error_message(exc: Exception) -> str:
    # UploadStorageError messages are fixed safety diagnostics. Arbitrary
    # exception text may contain paths or user data, so only retain its type.
    message = str(exc) if isinstance(exc, UploadStorageError) else type(exc).__name__
    return message[:CLEANUP_MAX_ERROR_LENGTH]


async def save_analysis_result(
    db: AsyncSession, project_id: int, user_id: int,
    summary: str, result_json: str,
) -> None:
    await db.execute(
        update(Project)
        .where(Project.id == project_id, Project.owner_id == user_id)
        .values(
            latest_summary=summary[:5000],
            latest_result_json=result_json,
            status="completed",
            updated_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
