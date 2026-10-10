from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.error_report import ErrorReportCreate
from app.services import error_monitoring_service, feature_flags

router = APIRouter(prefix="/api/error-reports", tags=["error_monitoring"])


@router.post("", status_code=202)
async def create_error_report(
    data: ErrorReportCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    user_agent: str | None = Header(None),
):
    try:
        payload = error_monitoring_service.sanitize_error_report(
            {**data.model_dump(), "user_agent": user_agent, "stack": None}
        )
        report, created = await error_monitoring_service.record_error(db, payload, user.id)
    except ValueError as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "created": created, "fingerprint": report.fingerprint}
