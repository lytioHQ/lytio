from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.services.ai_spend import get_ai_spend_status


admin_router = APIRouter(prefix="/api/admin/ai-spend", tags=["ai-spend"])


@admin_router.get("/status")
async def ai_spend_status(
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
) -> dict:
    return await get_ai_spend_status(db)
