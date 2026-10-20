"""Transparent first-party analytics aggregates.

The functions intentionally accept plain event dictionaries so calculations can
be tested without a database. Missing input is represented as unavailable, never
as a fabricated zero or success rate.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

FUNNEL_STAGES = [
    "landing_view",
    "demo_open",
    "demo_completed",
    "register",
    "project_created",
    "workbook_uploaded",
    "analysis_started",
    "analysis_result_viewed",
    "action_created",
    "action_executed",
    "verification_completed",
    "product_returned",
]


def _identity(event: dict[str, Any]) -> str:
    return str(
        event.get("session_id")
        or event.get("anonymous_id")
        or (
            f"user:{event.get('user_id')}"
            if event.get("user_id") is not None
            else event.get("client_event_id")
        )
    )


def _user_identity(event: dict[str, Any]) -> str | None:
    user_id = event.get("user_id")
    if user_id is None or isinstance(user_id, bool) or user_id <= 0:
        return None
    return f"user:{user_id}"


def _event_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _unavailable(reason: str = "no data") -> dict[str, Any]:
    return {"availability": "unavailable", "reason": reason}


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def source_performance(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "total_events": 0,
            "test_events": 0,
            "landing_identities": set(),
            "register_identities": set(),
        }
    )
    for event in events:
        source = event.get("source") or "direct"
        group = groups[source]
        group["total_events"] += 1
        if event.get("is_test"):
            group["test_events"] += 1
            continue
        if event.get("event_name") == "landing_view":
            group["landing_identities"].add(_identity(event))
        if event.get("event_name") == "register":
            group["register_identities"].add(_identity(event))

    return [
        {
            "source": source,
            "total_events": row["total_events"],
            "test_events": row["test_events"],
            "landing_views": len(row["landing_identities"]),
            "registers": len(row["register_identities"]),
            "conversion_rate": _rate(len(row["register_identities"]), len(row["landing_identities"])),
        }
        for source, row in sorted(groups.items(), key=lambda pair: pair[0])
    ]


def funnel_summary(events: list[dict[str, Any]], *, window_days: int = 30) -> dict[str, Any]:
    if not events:
        return _unavailable()
    real_events = [event for event in events if not event.get("is_test")]
    by_identity: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in real_events:
        by_identity[_identity(event)].append(event)

    stage_rows: list[dict[str, Any]] = []
    for stage in FUNNEL_STAGES:
        reached: set[str] = set()
        for identity, identity_events in by_identity.items():
            timed_events = [
                (event, _event_time(event.get("occurred_at")))
                for event in identity_events
            ]
            timed_events = [(event, occurred_at) for event, occurred_at in timed_events if occurred_at is not None]
            timed_events.sort(key=lambda pair: pair[1])
            landing_time = next(
                (occurred_at for event, occurred_at in timed_events if event.get("event_name") == "landing_view"),
                None,
            )
            # The funnel cohort starts at landing; do not invent a cohort start
            # for identities that were observed only after registration.
            if landing_time is None:
                continue
            cutoff = landing_time + timedelta(days=window_days)
            if any(
                event.get("event_name") == stage and occurred_at <= cutoff
                for event, occurred_at in timed_events
            ):
                reached.add(identity)
        stage_rows.append({"stage": stage, "count": len(reached)})

    conversion_rates = []
    for index in range(1, len(stage_rows)):
        current = stage_rows[index]
        previous = stage_rows[index - 1]
        conversion_rates.append(
            {
                "from": previous["stage"],
                "to": current["stage"],
                "rate": _rate(current["count"], previous["count"]),
            }
        )

    landing = next((row["count"] for row in stage_rows if row["stage"] == "landing_view"), 0)
    result = next((row["count"] for row in stage_rows if row["stage"] == "analysis_result_viewed"), 0)
    return {
        "availability": "available",
        "identity_type": "browser_session_or_anonymous_id",
        "window_days": window_days,
        "stages": stage_rows,
        "conversion_rates": conversion_rates,
        "conversion_to_result": _rate(result, landing),
    }


def registered_return_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Return rate uses authenticated user IDs only; no identity is inferred."""

    real_events = [event for event in events if not event.get("is_test")]
    registered = {_user_identity(event) for event in real_events if event.get("event_name") == "register"}
    registered.discard(None)
    returning = {_user_identity(event) for event in real_events if event.get("event_name") == "product_returned"}
    returning.discard(None)
    missing_user_id = sum(
        1
        for event in real_events
        if event.get("event_name") in {"register", "product_returned"} and _user_identity(event) is None
    )
    return {
        "availability": "available" if registered else "unavailable",
        "reason": None if registered else "no registered users",
        "registered_users": len(registered),
        "returning_users": len(returning & registered),
        "conversion_rate": _rate(len(returning & registered), len(registered)),
        "events_without_user_id": missing_user_id,
    }


def growth_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    if not events:
        return _unavailable()
    real = [event for event in events if not event.get("is_test")]
    return {
        "availability": "available",
        "total_events": len(events),
        "real_events": len(real),
        "test_events": len(events) - len(real),
        "event_counts": dict(sorted(Counter(event.get("event_name") for event in events).items())),
        "sources": source_performance(events),
        "funnel": funnel_summary(events),
        "registered_return": registered_return_summary(events),
    }


def feedback_summary(feedback_records: list[dict[str, Any]]) -> dict[str, Any]:
    if not feedback_records:
        return _unavailable()
    by_status = Counter(record.get("status") for record in feedback_records)
    by_priority = Counter(record.get("priority") for record in feedback_records)
    by_type = Counter(record.get("type") for record in feedback_records)
    processing = by_status.get("processing", 0)
    return {
        "availability": "available",
        "total": len(feedback_records),
        "by_status": dict(sorted(by_status.items())),
        "by_priority": dict(sorted(by_priority.items())),
        "by_type": dict(sorted(by_type.items())),
        "processing_rate": _rate(processing, len(feedback_records)),
    }
