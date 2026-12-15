"""Admin-only account controls: per-user AI pause and account ban.

Every mutation is enforced server-side, audited through audit_logs, and
protects the last active admin account from lockout.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.user import User
from app.services import admin_controls


router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


class AiPauseRequest(BaseModel):
    paused: bool
    reason: str = Field(default="", max_length=200)


class BanRequest(BaseModel):
    banned: bool
    reason: str = Field(default="", max_length=200)


@router.patch("/{user_id}/ai-pause")
async def set_ai_pause(
    user_id: int,
    payload: AiPauseRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await admin_controls.set_user_ai_paused(
        db, admin=admin, target_id=user_id, paused=payload.paused, reason=payload.reason
    )
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["code"])
    return {"ok": True, "user_id": user_id, "ai_paused": payload.paused, "code": result["code"]}


@router.patch("/{user_id}/ban")
async def set_ban(
    user_id: int,
    payload: BanRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await admin_controls.set_user_banned(
        db, admin=admin, target_id=user_id, banned=payload.banned, reason=payload.reason
    )
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["code"])
    return {"ok": True, "user_id": user_id, "banned": payload.banned, "code": result["code"]}
