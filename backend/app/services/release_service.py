"""Release records that keep feedback, changes and verification evidence linked."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import Feedback
from app.models.release import ReleaseRecord

VALID_ENVIRONMENTS = {"local", "staging", "production"}
VALID_STATUSES = {"draft", "released", "archived"}
VALID_VERIFICATION = {"not_verified", "local_verified", "pre_release_verified", "production_verified"}


def _text(value: Any, max_length: int, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise ValueError("required text is missing")
        return None
    if not isinstance(value, str):
        raise ValueError("text fields must be strings")
    cleaned = value.strip()
    if required and not cleaned:
        raise ValueError("required text is missing")
    if len(cleaned) > max_length:
        raise ValueError("text field is too long")
    return cleaned or None


async def create_release(db: AsyncSession, payload: dict[str, Any]) -> ReleaseRecord:
    version = _text(payload.get("version"), 60, True)
    title = _text(payload.get("title"), 120, True)
    environment = payload.get("environment") or "local"
    if environment not in VALID_ENVIRONMENTS:
        raise ValueError("invalid environment")
    feedback_ids = payload.get("feedback_ids") or []
    if not isinstance(feedback_ids, list) or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in feedback_ids):
        raise ValueError("feedback_ids must be positive integers")
    feedback_ids = list(dict.fromkeys(feedback_ids))
    if feedback_ids:
        result = await db.execute(select(Feedback.id).where(Feedback.id.in_(feedback_ids)))
        existing = set(result.scalars().all())
        missing = [feedback_id for feedback_id in feedback_ids if feedback_id not in existing]
        if missing:
            raise ValueError(f"unknown feedback ids: {missing}")

    release = ReleaseRecord(
        version=version,
        title=title,
        notes=_text(payload.get("notes"), 4000),
        environment=environment,
        status="draft",
        verification_status="not_verified",
        feedback_ids=feedback_ids,
        change_summary=_text(payload.get("change_summary"), 4000),
    )
    db.add(release)
    await db.commit()
    await db.refresh(release)
    return release


async def list_releases(db: AsyncSession) -> list[ReleaseRecord]:
    result = await db.execute(select(ReleaseRecord).order_by(ReleaseRecord.created_at.desc()))
    return list(result.scalars().all())


async def get_release(db: AsyncSession, release_id: int) -> ReleaseRecord | None:
    result = await db.execute(select(ReleaseRecord).where(ReleaseRecord.id == release_id))
    return result.scalar_one_or_none()


async def update_release(db: AsyncSession | None, release: ReleaseRecord, changes: dict[str, Any]) -> ReleaseRecord:
    if "status" in changes and changes["status"] is not None:
        if changes["status"] not in VALID_STATUSES:
            raise ValueError("invalid release status")
        release.status = changes["status"]
        release.released_at = datetime.now(timezone.utc) if changes["status"] == "released" else None
    if "verification_status" in changes and changes["verification_status"] is not None:
        if changes["verification_status"] not in VALID_VERIFICATION:
            raise ValueError("invalid verification status")
        release.verification_status = changes["verification_status"]
    if "environment" in changes and changes["environment"] is not None:
        if changes["environment"] not in VALID_ENVIRONMENTS:
            raise ValueError("invalid environment")
        release.environment = changes["environment"]
    if "notes" in changes and changes["notes"] is not None:
        release.notes = _text(changes["notes"], 4000)
    if db:
        await db.commit()
        await db.refresh(release)
    return release
