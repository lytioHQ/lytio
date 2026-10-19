from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.core.database import get_db
from app.models.user import User
from app.schemas.feedback import FeedbackCreate, FeedbackResponse, FeedbackUpdate
from app.services import auth_service, feature_flags, feedback_service

router = APIRouter(tags=["feedback"])
admin_router = APIRouter(prefix="/api/admin/feedback", tags=["feedback_admin"])


async def optional_current_user(
    authorization: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Feedback remains usable before login; authenticated users get attribution."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    user_id = auth_service.decode_access_token(authorization.removeprefix("Bearer "))
    if user_id is None:
        return None
    return await auth_service.get_user_by_id(db, user_id)


@router.post("/api/feedback", response_model=FeedbackResponse, status_code=201)
async def submit_feedback(
    data: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(optional_current_user),
):
    if not feature_flags.is_enabled("feedback_backend_enabled"):
        raise HTTPException(status_code=404, detail="Feature disabled")
    try:
        return await feedback_service.create_feedback(db, data.model_dump(), user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@admin_router.get("", response_model=list[FeedbackResponse])
async def list_feedback(
    status: str | None = None,
    priority: str | None = None,
    type: str | None = None,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not feature_flags.is_enabled("feedback_backend_enabled"):
        raise HTTPException(status_code=404, detail="Feature disabled")
    try:
        return await feedback_service.list_feedback(
            db,
            status=status,
            priority=priority,
            feedback_type=type,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@admin_router.patch("/{feedback_id}", response_model=FeedbackResponse)
async def update_feedback(
    feedback_id: int,
    changes: FeedbackUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not feature_flags.is_enabled("feedback_backend_enabled"):
        raise HTTPException(status_code=404, detail="Feature disabled")
    feedback = await feedback_service.get_feedback(db, feedback_id)
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    try:
        return await feedback_service.update_feedback(db, feedback, changes.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
