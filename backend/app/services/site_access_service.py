"""Isolated, privacy-safe site access analytics helpers.

This module must not depend on Excel relevance guard. Raw IPs are never stored;
only an HMAC hash is used when an edge-authenticated IP is available.
"""

from __future__ import annotations

import hashlib
import hmac
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any


def hash_client_ip(ip: str | None, secret: str) -> str:
    """Create a deterministic pseudonymous IP identifier; never reveal source IP."""
    if not ip or not secret:
        return "unknown"
    digest = hmac.new(secret.encode("utf-8"), ip.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"ip_{digest[:32]}"


def _trusted_ip_hash(request: Any, secret: str) -> str:
    state = getattr(getattr(request, "state", None), "_state", None) or {}
    if not state.get("edge_origin_authenticated"):
        return "unknown"
    ip = state.get("edge_authenticated_client_ip")
    return hash_client_ip(str(ip) if ip is not None else None, secret)


def attach_access_properties(
    properties: dict[str, Any],
    request: Any,
    secret: str,
) -> dict[str, Any]:
    """Add access-only properties without accepting forwarding headers."""
    result = dict(properties or {})
    result["ip_hash"] = _trusted_ip_hash(request, secret)
    result["raw_ip_not_stored"] = True
    result["ip_source"] = "unknown" if result["ip_hash"] == "unknown" else "edge_auth"
    return result


def _event_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _real_page_views(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        event
        for event in events
        if event.get("event_name") == "page_view" and not event.get("is_test")
    ]


def page_view_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    views = _real_page_views(events)
    session_set: set[str] = set()
    ip_set: set[str] = set()
    anonymous_set: set[str] = set()
    user_set: set[int] = set()
    daily_views: dict[str, int] = defaultdict(int)
    daily_ips: dict[str, set[str]] = defaultdict(set)
    daily_sessions: dict[str, set[str]] = defaultdict(set)

    for event in views:
        properties = event.get("properties") or {}
        ip_hash = str(properties.get("ip_hash") or "unknown")
        session_id = str(event.get("session_id") or "")
        occurred_at = _event_time(event.get("occurred_at"))
        date_key = occurred_at.date().isoformat() if occurred_at else "unknown"
        daily_views[date_key] += 1
        daily_ips[date_key].add(ip_hash)
        daily_sessions[date_key].add(session_id)
        ip_set.add(ip_hash)
        if session_id:
            session_set.add(session_id)
        if event.get("anonymous_id"):
            anonymous_set.add(str(event["anonymous_id"]))
        user_id = event.get("user_id")
        if isinstance(user_id, int) and not isinstance(user_id, bool) and user_id > 0:
            user_set.add(user_id)

    dates = sorted(daily_views)
    return {
        "availability": "available" if views else "unavailable",
        "reason": None if views else "no_page_views",
        "total_page_views": len(views),
        "sessions": len(session_set),
        "unique_ips": len(ip_set),
        "anonymous_ids": len(anonymous_set),
        "authenticated_users": len(user_set),
        "raw_ip_not_stored": True,
        "daily_trend": [
            {
                "date": date,
                "page_views": daily_views[date],
                "unique_ips": len(daily_ips[date]),
                "sessions": len(daily_sessions[date]),
            }
            for date in dates
        ],
    }


def ip_access_summary(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    views = _real_page_views(events)
    groups: dict[str, dict[str, Any]] = {}
    for event in views:
        properties = event.get("properties") or {}
        ip_hash = str(properties.get("ip_hash") or "unknown")
        row = groups.setdefault(
            ip_hash,
            {
                "ip_hash": ip_hash,
                "page_views": 0,
                "sessions": set(),
                "raw_ip_not_stored": bool(properties.get("raw_ip_not_stored", True)),
            },
        )
        row["page_views"] += 1
        if event.get("session_id"):
            row["sessions"].add(str(event["session_id"]))
    return [
        {
            "ip_hash": row["ip_hash"],
            "page_views": row["page_views"],
            "sessions": len(row["sessions"]),
            "raw_ip_not_stored": row["raw_ip_not_stored"],
        }
        for row in sorted(groups.values(), key=lambda item: (-item["page_views"], item["ip_hash"]))
    ]


def source_conversion_performance(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate first-party UTM dimensions without changing the legacy funnel."""
    groups: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "total_events": 0,
            "test_events": 0,
            "landing_views": set(),
            "page_views": 0,
            "sessions": set(),
            "registers": 0,
            "demo_opens": 0,
            "project_created": 0,
            "workbook_uploaded": 0,
            "analysis_started": 0,
        }
    )
    for event in events:
        if event.get("is_test"):
            properties = event.get("properties") or {}
            source = str(event.get("source") or "direct")
            medium = str(properties.get("medium") or "unknown")
            term = str(properties.get("term") or "unknown")
            test_row = groups[f"{source}|{medium}|{term}"]
            test_row["source"] = source
            test_row["medium"] = medium
            test_row["term"] = term
            test_row["total_events"] += 1
            test_row["test_events"] += 1
            continue
        properties = event.get("properties") or {}
        source = str(event.get("source") or "direct")
        medium = str(properties.get("medium") or "unknown")
        term = str(properties.get("term") or "unknown")
        row = groups[f"{source}|{medium}|{term}"]
        row["source"] = source
        row["medium"] = medium
        row["term"] = term
        row["total_events"] += 1
        if event.get("event_name") == "landing_view" and event.get("session_id"):
            row["landing_views"].add(str(event["session_id"]))
        if event.get("event_name") == "page_view":
            row["page_views"] += 1
        if event.get("session_id"):
            row["sessions"].add(str(event["session_id"]))
        event_name = event.get("event_name")
        if event_name == "register":
            row["registers"] += 1
        elif event_name == "demo_open":
            row["demo_opens"] += 1
        elif event_name == "project_created":
            row["project_created"] += 1
        elif event_name == "workbook_uploaded":
            row["workbook_uploaded"] += 1
        elif event_name == "analysis_started":
            row["analysis_started"] += 1
    return [
        {
            "source": row["source"],
            "medium": row["medium"],
            "term": row["term"],
            "total_events": row["total_events"],
            "test_events": row["test_events"],
            "landing_views": len(row["landing_views"]),
            "page_views": row["page_views"],
            "sessions": len(row["sessions"]),
            "registers": row["registers"],
            "demo_opens": row["demo_opens"],
            "project_created": row["project_created"],
            "workbook_uploaded": row["workbook_uploaded"],
            "analysis_started": row["analysis_started"],
            "conversion_rate": round(row["analysis_started"] / row["page_views"], 4) if row["page_views"] else None,
        }
        for row in sorted(groups.values(), key=lambda item: (item["source"], item["medium"], item["term"]))
    ]
