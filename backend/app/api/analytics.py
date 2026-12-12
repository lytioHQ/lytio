from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.growth_event import GrowthEvent
from app.services import analytics_service, feedback_service
from app.services.site_access_service import (
    ip_access_summary,
    page_view_summary,
    source_conversion_performance,
)

admin_router = APIRouter(prefix="/api/admin/analytics", tags=["analytics_admin"])


def _event_row(event: GrowthEvent) -> dict:
    return {
        "client_event_id": event.client_event_id,
        "event_name": event.event_name,
        "source": event.source,
        "session_id": event.session_id,
        "anonymous_id": event.anonymous_id,
        "user_id": event.user_id,
        "occurred_at": event.occurred_at,
        "is_test": event.is_test,
        "project_id": event.project_id,
        "properties": event.properties,
    }


@admin_router.get("/summary")
async def analytics_summary(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
):
    events_result = await db.execute(select(GrowthEvent).order_by(GrowthEvent.occurred_at.desc()).limit(10000))
    events = [_event_row(event) for event in events_result.scalars().all()]
    if start:
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        events = [event for event in events if event["occurred_at"] >= start]
    if end:
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        events = [event for event in events if event["occurred_at"] <= end]
    feedback_records = await feedback_service.list_feedback(db)
    return {
        "growth": analytics_service.growth_summary(events),
        "access": {
            "summary": page_view_summary(events),
            "ip_summary": ip_access_summary(events),
            "sources": source_conversion_performance(events),
        },
        "feedback": analytics_service.feedback_summary(
            [
                {
                    "status": feedback.status,
                    "priority": feedback.priority,
                    "type": feedback.type,
                }
                for feedback in feedback_records
            ]
        ),
    }
