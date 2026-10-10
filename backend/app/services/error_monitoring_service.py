"""Internal, privacy-safe error report storage. No external provider is used."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.error_report import ErrorReport

VALID_CATEGORIES = {"auth", "validation", "permission", "system", "network"}
_SECRET_RE = re.compile(r"(?i)\b(authorization\s*[=:]\s*(?:bearer\s+)?\S+|password\s*[=:]\s*\S+|token\s*[=:]\s*\S+|api[_-]?key\s*[=:]\s*\S+)")


def _safe_route(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 800:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"[:800]
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned.split("?", 1)[0].split("#", 1)[0][:800]
    return None


def sanitize_error_report(payload: dict[str, Any]) -> dict[str, Any]:
    category = payload.get("category")
    if category not in VALID_CATEGORIES:
        raise ValueError("invalid error category")
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip() or len(message) > 1000:
        raise ValueError("error message is required")
    if payload.get("stack") is not None:
        raise ValueError("stack traces must not be sent")
    if len(message) > 500:
        message = message[:497] + "..."

    message = _SECRET_RE.sub("[REDACTED]", message)
    message = message.strip()
    user_agent = payload.get("user_agent")
    user_agent_hash = (
        hashlib.sha256(user_agent.encode("utf-8")).hexdigest()
        if isinstance(user_agent, str) and user_agent.strip()
        else None
    )
    fingerprint_source = f"{category}\n{message}\n{payload.get('route') or ''}"
    return {
        "fingerprint": hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest(),
        "category": category,
        "message": message,
        "route": _safe_route(payload.get("route")),
        "user_agent_hash": user_agent_hash,
    }


async def record_error(
    db: AsyncSession,
    payload: dict[str, Any],
    user_id: int | None,
    now: datetime | None = None,
) -> tuple[ErrorReport, bool]:
    now = now or datetime.now(timezone.utc)
    existing_result = await db.execute(select(ErrorReport).where(ErrorReport.fingerprint == payload["fingerprint"]))
    existing = existing_result.scalar_one_or_none()
    if existing:
        existing.occurrence_count += 1
        existing.last_seen_at = now
        await db.commit()
        await db.refresh(existing)
        return existing, False

    report = ErrorReport(
        fingerprint=payload["fingerprint"],
        category=payload["category"],
        message=payload["message"],
        route=payload["route"],
        user_id=user_id,
        user_agent_hash=payload["user_agent_hash"],
        occurrence_count=1,
        occurred_at=now,
        last_seen_at=now,
    )
    db.add(report)
    await db.commit()
    return report, True

