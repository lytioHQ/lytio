"""Feedback persistence for the user widget and authorized admin inbox."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import Feedback
from app.models.user import User

VALID_TYPES = {"page", "data", "feature", "other"}
VALID_STATUSES = {"pending", "processing", "done"}
VALID_PRIORITIES = {"P0", "P1", "P2", "P3"}


def _safe_page(value: Any) -> str | None:
    if value is None or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 800:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"[:800]
    return None


def _clean_labels(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 8:
        raise ValueError("labels must be a list with at most 8 entries")
    result: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ValueError("labels must be strings")
        cleaned = raw.strip()
        if not cleaned:
            continue
        if len(cleaned) > 30:
            raise ValueError("label is too long")
        if cleaned not in result:
            result.append(cleaned)
    return result


def _validate_common(payload: dict[str, Any]) -> dict[str, Any]:
    feedback_type = payload.get("type")
    if feedback_type not in VALID_TYPES:
        raise ValueError("invalid feedback type")
    desc = payload.get("desc")
    if not isinstance(desc, str) or not desc.strip() or len(desc.strip()) > 4000:
        raise ValueError("feedback description is required")
    priority = payload.get("priority") or "P2"
    if priority not in VALID_PRIORITIES:
        raise ValueError("invalid priority")
    project_id = payload.get("project_id")
    if project_id is not None and (not isinstance(project_id, int) or isinstance(project_id, bool) or project_id <= 0):
        raise ValueError("invalid project_id")
    return {
        "type": feedback_type,
        "desc": desc.strip(),
        "page": _safe_page(payload.get("page")),
        "project_id": project_id,
        "priority": priority,
        "status": "pending",
        "labels": _clean_labels(payload.get("labels")),
    }


async def create_feedback(
    db: AsyncSession,
    payload: dict[str, Any],
    current_user: User | None = None,
) -> Feedback:
    validated = _validate_common(payload)
    feedback = Feedback(**validated)
    if current_user:
        feedback.user_id = current_user.id
        feedback.user_email = current_user.email
    db.add(feedback)
    await db.commit()
    return feedback


async def list_feedback(
    db: AsyncSession,
    status: str | None = None,
    priority: str | None = None,
    feedback_type: str | None = None,
    search: str | None = None,
) -> list[Feedback]:
    query = select(Feedback)
    if status:
        if status not in VALID_STATUSES:
            raise ValueError("invalid status filter")
        query = query.where(Feedback.status == status)
    if priority:
        if priority not in VALID_PRIORITIES:
            raise ValueError("invalid priority filter")
        query = query.where(Feedback.priority == priority)
    if feedback_type:
        if feedback_type not in VALID_TYPES:
            raise ValueError("invalid type filter")
        query = query.where(Feedback.type == feedback_type)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(or_(Feedback.desc.ilike(term), Feedback.user_email.ilike(term)))
    query = query.order_by(Feedback.created_at.desc())
    result = await db.execute(query)
    return list(result.scalars().all())


async def get_feedback(db: AsyncSession, feedback_id: int) -> Feedback | None:
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    return result.scalar_one_or_none()


async def update_feedback(db: AsyncSession, feedback: Feedback, changes: dict[str, Any]) -> Feedback:
    if "status" in changes and changes["status"] is not None:
        if changes["status"] not in VALID_STATUSES:
            raise ValueError("invalid status")
        feedback.status = changes["status"]
    if "priority" in changes and changes["priority"] is not None:
        if changes["priority"] not in VALID_PRIORITIES:
            raise ValueError("invalid priority")
        feedback.priority = changes["priority"]
    if "labels" in changes and changes["labels"] is not None:
        feedback.labels = _clean_labels(changes["labels"])
    await db.commit()
    await db.refresh(feedback)
    return feedback

