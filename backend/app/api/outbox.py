from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.services import action_item_service

router = APIRouter(prefix="/api/admin/outbox", tags=["outbox_admin"])


@router.get("/status")
async def status(
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    health = await action_item_service.outbox_health(db)
    worker = getattr(request.app.state, "outbox_worker", None)
    return {
        **health,
        "worker": {
            "running": bool(worker and not worker["stop_event"].is_set() and not worker["task"].done()),
            "last_run_at": worker.get("last_run_at") if worker else None,
            "last_result": worker.get("last_result") if worker else None,
            "last_error": worker.get("last_error") if worker else None,
        },
    }
