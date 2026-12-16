"""Server-side enforcement helpers for admin account controls."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.services import audit_service


_MAX_REASON = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _active_admin_count(db: AsyncSession) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(User)
        .where(User.is_admin.is_(True), User.banned_at.is_(None), User.ai_paused_at.is_(None))
    )
    return int(result.scalar_one() or 0)


def _clip_reason(reason: str) -> str:
    return (reason or "").strip()[:_MAX_REASON]


async def set_user_ai_paused(
    db: AsyncSession,
    *,
    admin: User,
    target_id: int,
    paused: bool,
    reason: str,
) -> dict:
    target = await db.get(User, target_id)
    if target is None:
        return {"ok": False, "code": "target_not_found"}
    clipped = _clip_reason(reason)
    if paused:
        if target.ai_paused_at is not None:
            return {"ok": True, "code": "already_paused"}
        if target.id == admin.id:
            return {"ok": False, "code": "cannot_pause_self"}
        if target.is_admin and target.banned_at is None and target.ai_paused_at is None:
            if await _active_admin_count(db) <= 1:
                return {"ok": False, "code": "last_admin_protected"}
        target.ai_paused_at = _now()
        target.ai_pause_reason = clipped
        event = "admin_pause_ai"
    else:
        if target.ai_paused_at is None:
            return {"ok": True, "code": "already_active"}
        target.ai_paused_at = None
        target.ai_pause_reason = None
        event = "admin_resume_ai"
    await audit_service.log_event(
        db,
        admin.id,
        event,
        detail=f"target={target.id};reason={clipped}",
        commit=False,
    )
    await db.commit()
    return {"ok": True, "code": event}


async def set_user_banned(
    db: AsyncSession,
    *,
    admin: User,
    target_id: int,
    banned: bool,
    reason: str,
) -> dict:
    target = await db.get(User, target_id)
    if target is None:
        return {"ok": False, "code": "target_not_found"}
    clipped = _clip_reason(reason)
    if banned:
        if target.id == admin.id:
            return {"ok": False, "code": "cannot_ban_self"}
        if target.is_admin and target.banned_at is None:
            if await _active_admin_count(db) <= 1:
                return {"ok": False, "code": "last_admin_protected"}
        target.banned_at = _now()
        target.ban_reason = clipped
        event = "admin_ban_user"
    else:
        if target.banned_at is None:
            return {"ok": True, "code": "already_active"}
        target.banned_at = None
        target.ban_reason = None
        event = "admin_unban_user"
    await audit_service.log_event(
        db,
        admin.id,
        event,
        detail=f"target={target.id};reason={clipped}",
        commit=False,
    )
    await db.commit()
    return {"ok": True, "code": event}
