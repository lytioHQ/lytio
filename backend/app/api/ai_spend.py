from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.services.ai_spend import get_ai_spend_status, get_ai_usage_report


admin_router = APIRouter(prefix="/api/admin/ai-spend", tags=["ai-spend"])


@admin_router.get("/status")
async def ai_spend_status(
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
) -> dict:
    return await get_ai_spend_status(db)


@admin_router.get("/usage")
async def ai_spend_usage(
    days: int = 7,
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
) -> dict:
    return await get_ai_usage_report(db, days=days)
