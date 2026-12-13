"""Controlled Beta retention cleanup.

The CLI is dry-run by default and requires explicit confirmation for deletion.
It is intentionally manual: no scheduler or production policy is enabled until
the proposed retention periods are approved.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.error_report import ErrorReport
from app.models.feedback import Feedback
from app.models.growth_event import GrowthEvent
from app.models.release import ReleaseRecord

CATEGORIES = {"feedback", "error_reports", "growth_events"}


@dataclass(frozen=True)
class CleanupPlan:
    category: str
    cutoff: datetime
    candidate_count: int
    protected_count: int
    deletable_count: int


def parse_utc_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def cutoff_for_days(now: datetime, days: int) -> datetime:
    if days < 0:
        raise ValueError("older_than_days must not be negative")
    return (now.astimezone(timezone.utc) - timedelta(days=days)).replace(microsecond=0)


def normalize_database_url(database_url: str) -> str:
    """Convert the documented Postgres URLs to the async engine dialect."""
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+asyncpg://", 1)
    raise ValueError("DATABASE_URL must use postgresql:// or postgresql+asyncpg://")


def _model_for(category: str):
    if category == "feedback":
        return Feedback
    if category == "error_reports":
        return ErrorReport
    if category == "growth_events":
        return GrowthEvent
    raise ValueError(f"unsupported cleanup category: {category}")


async def _candidate_ids(db: AsyncSession, category: str, cutoff: datetime) -> list[int]:
    model = _model_for(category)
    timestamp_column = model.occurred_at if category == "growth_events" else model.created_at
    result = await db.execute(
        select(model.id).where(timestamp_column < cutoff).order_by(model.id.asc())
    )
    return list(result.scalars().all())


async def _protected_feedback_ids(db: AsyncSession) -> set[int]:
    """Release records are not FK-linked, so references are checked explicitly."""

    result = await db.execute(select(ReleaseRecord.id, ReleaseRecord.feedback_ids))
    protected: set[int] = set()
    for _release_id, feedback_ids in result.all():
        if not feedback_ids:
            continue
        raw = feedback_ids if isinstance(feedback_ids, list) else json.loads(feedback_ids)
        for feedback_id in raw:
            if isinstance(feedback_id, int) and not isinstance(feedback_id, bool) and feedback_id > 0:
                protected.add(feedback_id)
    return protected


async def plan_cleanup(
    db: AsyncSession,
    category: str,
    cutoff: datetime,
) -> CleanupPlan:
    """Identify deletable records without modifying the database."""

    candidate_ids = await _candidate_ids(db, category, cutoff)
    protected: set[int] = set()
    if category == "feedback":
        protected = await _protected_feedback_ids(db)
    deletable = [feedback_id for feedback_id in candidate_ids if feedback_id not in protected]
    return CleanupPlan(
        category=category,
        cutoff=cutoff,
        candidate_count=len(candidate_ids),
        protected_count=len(protected & set(candidate_ids)),
        deletable_count=len(deletable),
    )


async def execute_cleanup(
    db: AsyncSession,
    category: str,
    cutoff: datetime,
    *,
    batch_size: int = 500,
) -> dict[str, int]:
    """Delete eligible records in bounded batches and return non-sensitive counts."""

    if batch_size <= 0 or batch_size > 5000:
        raise ValueError("batch_size must be between 1 and 5000")
    model = _model_for(category)
    candidate_ids = await _candidate_ids(db, category, cutoff)
    protected: set[int] = set()
    if category == "feedback":
        protected = await _protected_feedback_ids(db)

    deletable = [item_id for item_id in candidate_ids if item_id not in protected]
    deleted = 0
    for start in range(0, len(deletable), batch_size):
        batch = deletable[start : start + batch_size]
        result = await db.execute(delete(model).where(model.id.in_(batch)))
        deleted += result.rowcount or 0
        await db.commit()
    return {
        "candidate_count": len(candidate_ids),
        "protected_count": len(protected & set(candidate_ids)),
        "deleted_count": deleted,
    }
