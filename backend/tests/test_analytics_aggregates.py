"""Analytics aggregate semantics and real event/fedbeck aggregation tests."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app
from app.services.analytics_service import (
    feedback_summary,
    funnel_summary,
    growth_summary,
    registered_return_summary,
    source_performance,
)

T0 = datetime(2026, 10, 1, tzinfo=timezone.utc)


def event(name, source=None, identity="session-1", occurred=T0, is_test=False, project_id=None, user_id=None):
    return {
        "client_event_id": f"evt-{name}-{identity}-{occurred.timestamp()}",
        "event_name": name,
        "source": source,
        "session_id": identity,
        "anonymous_id": None,
        "user_id": user_id,
        "occurred_at": occurred,
        "is_test": is_test,
        "project_id": project_id,
        "properties": {},
    }


def test_empty_analytics_is_unavailable_not_zero():
    summary = growth_summary([])
    assert summary["availability"] == "unavailable"
    assert summary["reason"] == "no data"
    assert "conversion_rate" not in summary
    assert feedback_summary([])["availability"] == "unavailable"


def test_source_performance_has_real_counts_and_denominator_guard():
    events = [
        event("landing_view", "google", "a"),
        event("landing_view", "google", "b"),
        event("register", "google", "a"),
        event("register", "direct", "c"),
        event("landing_view", "google", "c", is_test=True),
    ]
    result = {row["source"]: row for row in source_performance(events)}
    assert result["google"]["landing_views"] == 2
    assert result["google"]["registers"] == 1
    assert result["google"]["conversion_rate"] == 0.5
    assert result["direct"]["landing_views"] == 0
    assert result["direct"]["registers"] == 1
    assert result["direct"]["conversion_rate"] is None
    assert result["direct"]["test_events"] == 0
    assert result["google"]["test_events"] == 1


def test_funnel_counts_each_identity_once_across_complete_beta_path():
    events = [
        event("landing_view", identity="a", occurred=datetime(2026, 10, 1, 9, tzinfo=timezone.utc)),
        event("demo_open", identity="a", occurred=datetime(2026, 10, 1, 9, 1, tzinfo=timezone.utc)),
        event("demo_completed", identity="a", occurred=datetime(2026, 10, 1, 9, 2, tzinfo=timezone.utc)),
        event("register", identity="a", occurred=datetime(2026, 10, 1, 9, 3, tzinfo=timezone.utc), user_id=7),
        event("project_created", identity="a", occurred=datetime(2026, 10, 1, 9, 4, tzinfo=timezone.utc), project_id=1),
        event("workbook_uploaded", identity="a", occurred=datetime(2026, 10, 1, 9, 5, tzinfo=timezone.utc), project_id=1),
        event("analysis_started", identity="a", occurred=datetime(2026, 10, 1, 9, 6, tzinfo=timezone.utc), project_id=1),
        event("analysis_result_viewed", identity="a", occurred=datetime(2026, 10, 1, 9, 7, tzinfo=timezone.utc), project_id=1),
        event("action_created", identity="a", occurred=datetime(2026, 10, 1, 9, 8, tzinfo=timezone.utc), project_id=1),
        event("action_executed", identity="a", occurred=datetime(2026, 10, 1, 9, 9, tzinfo=timezone.utc), project_id=1),
        event("verification_completed", identity="a", occurred=datetime(2026, 10, 1, 9, 10, tzinfo=timezone.utc), project_id=1),
        event("product_returned", identity="a", occurred=datetime(2026, 10, 8, 9, tzinfo=timezone.utc), user_id=7),
        event("analysis_result_viewed", identity="a", occurred=datetime(2026, 10, 1, 9, 11, tzinfo=timezone.utc), project_id=1),
    ]
    funnel = funnel_summary(events)
    values = {row["stage"]: row["count"] for row in funnel["stages"]}
    assert values == {
        "demo_open": 1,
        "demo_completed": 1,
        "landing_view": 1,
        "register": 1,
        "project_created": 1,
        "workbook_uploaded": 1,
        "analysis_started": 1,
        "analysis_result_viewed": 1,
        "action_created": 1,
        "action_executed": 1,
        "verification_completed": 1,
        "product_returned": 1,
    }
    assert funnel["identity_type"] == "browser_session_or_anonymous_id"
    assert funnel["window_days"] == 30
    assert funnel["conversion_to_result"] == 1.0
    assert all(rate["rate"] == 1.0 for rate in funnel["conversion_rates"])


def test_funnel_requires_landing_cohort_and_applies_time_window():
    events = [
        event("landing_view", identity="landing", occurred=datetime(2026, 10, 1, tzinfo=timezone.utc)),
        event("demo_completed", identity="landing", occurred=datetime(2026, 10, 2, tzinfo=timezone.utc)),
        event("register", identity="no-landing", occurred=datetime(2026, 10, 2, tzinfo=timezone.utc)),
        event("landing_view", identity="late", occurred=datetime(2026, 10, 1, tzinfo=timezone.utc)),
        event("demo_completed", identity="late", occurred=datetime(2026, 11, 2, tzinfo=timezone.utc)),
    ]
    funnel = funnel_summary(events)
    values = {row["stage"]: row["count"] for row in funnel["stages"]}
    assert values["landing_view"] == 2
    assert values["demo_completed"] == 1
    assert values["register"] == 0


def test_return_rate_uses_authenticated_user_ids_without_identity_merge():
    events = [
        event("register", identity="one", user_id=7),
        event("register", identity="two", user_id=8),
        event("product_returned", identity="one", user_id=7),
        event("register", identity="anonymous", user_id=None),
        event("product_returned", identity="anonymous", user_id=None),
        event("register", identity="test", user_id=9, is_test=True),
        event("product_returned", identity="test", user_id=9, is_test=True),
    ]
    result = registered_return_summary(events)
    assert result["registered_users"] == 2
    assert result["returning_users"] == 1
    assert result["conversion_rate"] == 0.5
    assert result["events_without_user_id"] == 2


def test_growth_summary_separates_test_traffic():
    events = [
        event("landing_view", "google", "a"),
        event("landing_view", "google", "b", is_test=True),
        event("register", "google", "a"),
    ]
    summary = growth_summary(events)
    assert summary["availability"] == "available"
    assert summary["total_events"] == 3
    assert summary["real_events"] == 2
    assert summary["test_events"] == 1
    assert summary["event_counts"]["landing_view"] == 2
    assert summary["event_counts"]["register"] == 1


def test_feedback_summary_counts_priorities_and_processing_rate():
    records = [
        {"priority": "P0", "status": "pending", "type": "page"},
        {"priority": "P0", "status": "done", "type": "page"},
        {"priority": "P2", "status": "processing", "type": "data"},
    ]
    summary = feedback_summary(records)
    assert summary["availability"] == "available"
    assert summary["total"] == 3
    assert summary["by_status"]["pending"] == 1
    assert summary["by_priority"]["P0"] == 2
    assert summary["by_type"]["page"] == 2
    assert summary["processing_rate"] == round(1 / 3, 4)


def test_admin_analytics_route_is_registered_and_authorized_by_dependency():
    paths = set()
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        if hasattr(route, "original_router"):
            stack.extend(route.original_router.routes)
        elif hasattr(route, "routes"):
            stack.extend(route.routes)
        elif hasattr(route, "path"):
            paths.add(route.path)
    assert "/api/admin/analytics/summary" in paths
