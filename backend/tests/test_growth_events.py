"""Growth attribution and core event contracts (pure implementation tests)."""

import asyncio
import json
import math
from datetime import datetime, timezone

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.growth_event import GrowthEvent
from app.services.growth_event_service import (
    ALLOWED_EVENT_NAMES,
    parse_attribution,
    record_event,
    sanitize_event_payload,
)


def test_core_events_are_explicitly_defined():
    required = {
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
    assert required.issubset(ALLOWED_EVENT_NAMES)
    assert all(name == name.lower() for name in ALLOWED_EVENT_NAMES)


def test_attribution_accepts_documented_dimensions_and_strips_url_content():
    attribution = parse_attribution(
        "utm_source=google&utm_campaign=spring&utm_content=v1&"
        "utm_term=ignored&referrer=https%3A%2F%2Fexample.com%2Fpage%3Fsecret%3D1"
    )
    assert attribution["source"] == "google"
    assert attribution["campaign"] == "spring"
    assert attribution["content"] == "v1"
    assert attribution["landing_page"] == "/"
    assert attribution["referrer"] == "https://example.com/page"
    assert "secret" not in json.dumps(attribution)


def test_attribution_strips_userinfo_and_normalizes_dynamic_paths():
    attribution = parse_attribution(
        "referrer=https%3A%2F%2Fuser%3Apass%40example.com%2Fproject%2F123%2Freport.xlsx%3Ftoken%3Dsecret%23frag"
    )
    assert attribution["referrer"] == "https://example.com/project/:id/:file"
    assert "user" not in json.dumps(attribution)
    assert "pass" not in json.dumps(attribution)
    assert "secret" not in json.dumps(attribution)


def test_attribution_normalizes_dynamic_ids_to_the_same_route():
    first = parse_attribution("referrer=https://example.com/project/123")
    second = parse_attribution("referrer=https://example.com/project/999")
    assert first["referrer"] == second["referrer"] == "https://example.com/project/:id"


def test_attribution_preserves_static_routes():
    attribution = parse_attribution("referrer=https://example.com/analysis/overview")
    assert attribution["referrer"] == "https://example.com/analysis/overview"


def test_demo_completion_uses_sample_data_marker_and_stable_dedup_id():
    payload = sanitize_event_payload(
        {
            "client_event_id": "demo-completed-session-1",
            "event_name": "demo_completed",
            "session_id": "demo-session-1",
            "properties": {"locale": "zh", "sample_data": True},
        }
    )
    assert payload["event_name"] == "demo_completed"
    assert payload["session_id"] == "demo-session-1"
    assert payload["properties"] == {"locale": "zh", "sample_data": True}


def test_attribution_rejects_oversized_and_non_http_values():
    attribution = parse_attribution(
        "utm_source=" + "x" * 121 + "&referrer=javascript:alert(1)&landing_page=https://example.com/ok"
    )
    assert attribution["source"] is None
    assert attribution["referrer"] is None
    assert attribution["landing_page"] == "https://example.com/ok"


def test_event_payload_is_sanitized_and_properties_have_bounds():
    payload = sanitize_event_payload(
        {
            "client_event_id": "evt_2026-10-10_test_001",
            "event_name": "analysis_result_viewed",
            "source": "google",
            "campaign": "spring",
            "content": "v1",
            "referrer": "https://example.com/page",
            "landing_page": "https://app.example.com/project",
            "session_id": "s-1",
            "anonymous_id": "a-1",
            "user_id": 7,
            "project_id": 12,
            "is_test": True,
            "occurred_at": "2026-10-10T00:00:00Z",
            "properties": {"metric": "total_sales", "locale": "zh", "ok": 1.5},
        }
    )
    assert payload["event_name"] == "analysis_result_viewed"
    assert payload["user_id"] == 7
    assert payload["project_id"] == 12
    assert payload["is_test"] is True
    assert payload["occurred_at"] == datetime(2026, 10, 10, tzinfo=timezone.utc)
    assert payload["properties"] == {"metric": "total_sales", "locale": "zh", "ok": 1.5}


def test_growth_event_schema_rejects_undocumented_captured_at():
    from pydantic import ValidationError

    from app.schemas.growth import GrowthEventCreate

    try:
        GrowthEventCreate.model_validate(
            {
                "client_event_id": "evt_contract_001",
                "event_name": "landing_view",
                "captured_at": "2026-10-10T00:00:00Z",
            }
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("captured_at must not re-enter the growth event contract")


def test_event_payload_rejects_unknown_event_or_nonfinite_property():
    for invalid in (
        {"client_event_id": "evt_unique_001", "event_name": "made_up_event", "properties": {}},
        {
            "client_event_id": "evt_unique_002",
            "event_name": "landing_view",
            "properties": {"amount": float("inf")},
        },
        {"client_event_id": "short", "event_name": "landing_view", "properties": {}},
    ):
        try:
            sanitize_event_payload(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {invalid}")


def test_record_event_is_idempotent():
    class Result:
        def __init__(self, value):
            self._value = value

        def scalar_one_or_none(self):
            return self._value

    class Existing:
        client_event_id = "evt_repeat_001"
        event_name = "register"
        user_id = None
        project_id = None
        is_test = False
        properties = {"locale": "zh"}

    class Session:
        def __init__(self):
            self.added = []

        async def execute(self, query):
            assert "client_event_id" in str(query)
            return Result(self.existing)

        def add(self, event):
            self.added.append(event)

        async def commit(self):
            self.committed = True

    session = Session()
    session.existing = None
    payload = sanitize_event_payload(
        {
            "client_event_id": "evt_repeat_001",
            "event_name": "register",
            "properties": {"locale": "zh"},
        }
    )
    event, created = asyncio.run(record_event(session, payload))
    assert created is True
    assert event.event_name == "register"
    assert event.client_event_id == "evt_repeat_001"

    session.existing = Existing()
    event2, created2 = asyncio.run(record_event(session, payload))
    assert created2 is False
    assert event2 is session.existing
    assert len(session.added) == 1


def test_growth_event_api_route_is_registered():
    import os
    os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")
    from app.main import app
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
    assert "/api/growth/events" in paths

def test_growth_event_model_has_dedup_and_test_partition_columns():
    table = GrowthEvent.__table__
    names = {column.name for column in table.columns}
    assert {
        "id",
        "client_event_id",
        "event_name",
        "source",
        "campaign",
        "content",
        "referrer",
        "landing_page",
        "session_id",
        "anonymous_id",
        "user_id",
        "project_id",
        "is_test",
        "properties",
        "occurred_at",
        "created_at",
    }.issubset(names)
    assert table.columns["client_event_id"].unique is True
