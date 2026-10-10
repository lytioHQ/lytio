"""Transparent first-party analytics aggregates.

The functions intentionally accept plain event dictionaries so calculations can
be tested without a database. Missing input is represented as unavailable, never
as a fabricated zero or success rate.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

FUNNEL_STAGES = [
    "landing_view",
    "register",
    "project_created",
    "workbook_uploaded",
    "analysis_started",
    "analysis_result_viewed",
]


def _identity(event: dict[str, Any]) -> str:
    return str(event.get("session_id") or event.get("anonymous_id") or event.get("client_event_id"))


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


def funnel_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    if not events:
        return _unavailable()
    by_identity: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        by_identity[_identity(event)].append(event)

    stage_rows: list[dict[str, Any]] = []
    for stage in FUNNEL_STAGES:
        reached: set[str] = set()
        for identity, identity_events in by_identity.items():
            ordered = sorted(identity_events, key=lambda item: item.get("occurred_at") or 0)
            if any(item.get("event_name") == stage for item in ordered):
                reached.add(identity)
        stage_rows.append({"stage": stage, "count": len(reached)})

    landing = next((row["count"] for row in stage_rows if row["stage"] == "landing_view"), 0)
    result = next((row["count"] for row in stage_rows if row["stage"] == "analysis_result_viewed"), 0)
    return {
        "availability": "available",
        "stages": stage_rows,
        "conversion_to_result": _rate(result, landing),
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

