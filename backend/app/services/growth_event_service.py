"""Privacy-safe growth attribution and event ingestion."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.growth_event import GrowthEvent

ALLOWED_EVENT_NAMES = {
    "page_view",
    "landing_view",
    "register",
    "login",
    "demo_open",
    "demo_completed",
    "project_created",
    "workbook_uploaded",
    "analysis_started",
    "analysis_failed",
    "analysis_result_viewed",
    "feedback_submitted",
    "action_created",
    "action_executed",
    "verification_completed",
    "product_returned",
}

_CLIENT_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,100}$")
_MAX_PROPERTIES_JSON_BYTES = 4096
_DYNAMIC_PATH_SEGMENT_RE = re.compile(
    r"^(?:\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{16,})$",
    re.IGNORECASE,
)
_FILENAME_SEGMENT_RE = re.compile(r"\.[A-Za-z0-9]{1,10}$")


def _dimension(value: Any, max_length: int = 120) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length or cleaned.lower() in {"none", "null", "undefined"}:
        return None
    return cleaned


def _normalize_url_path(path: str | None) -> str:
    """Keep a diagnosable route without raw user, project or file identifiers."""
    if not path:
        return "/"
    segments: list[str] = []
    for raw_segment in path.strip("/").split("/"):
        if not raw_segment:
            continue
        if _DYNAMIC_PATH_SEGMENT_RE.fullmatch(raw_segment):
            segments.append(":id")
        elif _FILENAME_SEGMENT_RE.search(raw_segment):
            segments.append(":file")
        else:
            segments.append(raw_segment)
    return f"/{'/'.join(segments)}" if segments else "/"


def _safe_url(value: Any, max_length: int = 800) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    # Strip userinfo, query and fragment. Path identifiers are normalized so a
    # raw project, user or file name cannot leak through diagnostics.
    netloc = parsed.netloc.rsplit("@", 1)[-1]
    return f"{parsed.scheme}://{netloc}{_normalize_url_path(parsed.path)}"[:max_length]


def parse_attribution(query: str) -> dict[str, str | None]:
    """Parse only documented campaign dimensions from an untrusted query string."""
    params = parse_qs(query, keep_blank_values=True)

    def first(name: str, limit: int = 120) -> str | None:
        values = params.get(name, [])
        return _dimension(values[0] if values else None, limit)

    landing = _safe_url(params.get("landing_page", [None])[0])
    referrer = _safe_url(params.get("referrer", [None])[0])
    return {
        "source": first("utm_source"),
        "campaign": first("utm_campaign"),
        "content": first("utm_content"),
        "referrer": referrer,
        "landing_page": landing or "/",
    }


def _validate_properties(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > 10:
        raise ValueError("properties must be an object with at most 10 keys")
    result: dict[str, Any] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str) or not raw_key or len(raw_key) > 40:
            raise ValueError("invalid property key")
        if raw_value is None or isinstance(raw_value, (str, int, float, bool)):
            if isinstance(raw_value, float) and not math.isfinite(raw_value):
                raise ValueError("non-finite property value")
            if isinstance(raw_value, str):
                if len(raw_value) > 200:
                    raise ValueError("property value is too long")
                cleaned = raw_value.strip()
                if not cleaned:
                    continue
                result[raw_key] = cleaned
            else:
                result[raw_key] = raw_value
        else:
            raise ValueError("unsupported property value")
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > _MAX_PROPERTIES_JSON_BYTES:
        raise ValueError("properties are too large")
    return result


def _parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, str) and value:
        try:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid occurred_at") from exc
    else:
        result = datetime.now(timezone.utc)
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if result > now + timedelta(minutes=5):
        raise ValueError("occurred_at is in the future")
    return result


def sanitize_event_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Validate untrusted input into the persisted event contract."""
    client_event_id = data.get("client_event_id")
    if not isinstance(client_event_id, str) or not _CLIENT_EVENT_ID_RE.fullmatch(client_event_id):
        raise ValueError("invalid client_event_id")

    event_name = data.get("event_name")
    if event_name not in ALLOWED_EVENT_NAMES:
        raise ValueError("unknown event_name")

    user_id = data.get("user_id")
    project_id = data.get("project_id")
    for name, value in (("user_id", user_id), ("project_id", project_id)):
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value <= 0):
            raise ValueError(f"invalid {name}")

    return {
        "client_event_id": client_event_id,
        "event_name": event_name,
        "source": _dimension(data.get("source")),
        "campaign": _dimension(data.get("campaign")),
        "content": _dimension(data.get("content")),
        "referrer": _safe_url(data.get("referrer")),
        "landing_page": _safe_url(data.get("landing_page")) or "/",
        "session_id": _dimension(data.get("session_id"), 80),
        "anonymous_id": _dimension(data.get("anonymous_id"), 80),
        "user_id": user_id,
        "project_id": project_id,
        "is_test": bool(data.get("is_test", False)),
        "occurred_at": _parse_time(data.get("occurred_at")),
        "properties": _validate_properties(data.get("properties")),
    }


def _business_event_identity(value: Any) -> tuple[Any, ...]:
    def field(name: str) -> Any:
        if isinstance(value, dict):
            return value.get(name)
        return getattr(value, name, None)

    properties = field("properties") or {}
    return (
        field("event_name"),
        field("user_id"),
        field("project_id"),
        properties.get("action_id") if isinstance(properties, dict) else None,
        bool(field("is_test")),
    )


async def record_event(
    db: AsyncSession,
    payload: dict[str, Any],
    *,
    commit: bool = True,
) -> tuple[GrowthEvent, bool]:
    """Persist an event once by client_event_id.

    Transactional callers may pass ``commit=False`` to commit the event with
    their own bookkeeping row (for example, marking an outbox row completed).
    """
    existing = await db.execute(
        select(GrowthEvent).where(GrowthEvent.client_event_id == payload["client_event_id"])
    )
    found = existing.scalar_one_or_none()
    if found:
        if _business_event_identity(found) != _business_event_identity(payload):
            raise ValueError("client_event_id ownership conflict")
        return found, False

    event = GrowthEvent(**payload)
    db.add(event)
    try:
        if commit:
            await db.commit()
        return event, True
    except IntegrityError as exc:
        if not commit:
            # Transactional callers roll back and retry. The unique constraint
            # turns the lost race into a normal re-delivery instead of a
            # speculative success.
            raise
        await db.rollback()
        retry_result = await db.execute(
            select(GrowthEvent).where(
                GrowthEvent.client_event_id == payload["client_event_id"]
            )
        )
        retry_found = retry_result.scalar_one_or_none()
        if retry_found and _business_event_identity(retry_found) == _business_event_identity(payload):
            return retry_found, False
        raise ValueError("client_event_id ownership conflict") from exc
