import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.growth import GrowthEventCreate
from app.services import auth_service, feature_flags, growth_event_service
from app.services.site_access_service import attach_access_properties

router = APIRouter(prefix="/api/growth", tags=["growth"])


async def optional_user_id(
    authorization: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
) -> int | None:
    """Allow anonymous public events, but attach a real user id when authenticated."""
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        return None
    user_id = auth_service.decode_access_token(authorization.removeprefix("Bearer "))
    if user_id is None:
        return None
    user = await auth_service.get_user_by_id(db, user_id)
    return user.id if user else None


@router.post("/events", status_code=202)
async def create_event(
    data: GrowthEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user_id: int | None = Depends(optional_user_id),
):
    if not feature_flags.is_enabled("growth_events_enabled"):
        raise HTTPException(status_code=404, detail="Feature disabled")
    try:
        # Identity is authoritative only when it comes from a verified token.
        # A client-supplied user_id must never claim another account, and
        # anonymous callers stay anonymous rather than inheriting body data.
        properties = data.properties
        if data.event_name == "page_view":
            properties = attach_access_properties(
                properties,
                request,
                os.environ.get("ACCESS_ANALYTICS_IP_HASH_SECRET", ""),
            )
        payload = growth_event_service.sanitize_event_payload(
            {
                **data.model_dump(mode="json"),
                "user_id": current_user_id,
                "properties": properties,
            }
        )
        event, created = await growth_event_service.record_event(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "created": created, "client_event_id": event.client_event_id}
