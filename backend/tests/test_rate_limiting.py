"""API tests for Online Beta process-local rate limiting."""

import os
import sys
import types
import ipaddress
from pathlib import Path

from fastapi.testclient import TestClient
from fastapi import Request

os.environ["APP_ENV"] = "development"
os.environ["JWT_SECRET"] = "rate-limit-local-test-secret"
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app
from app.core.rate_limit import default_rules, RateLimiter
from app.services import growth_event_service


def _fake_event(client_event_id: str):
    return types.SimpleNamespace(client_event_id=client_event_id)


def _install_growth_stub():
    original = growth_event_service.record_event

    async def fake_record_event(_db, payload):
        return _fake_event(payload["client_event_id"]), True

    growth_event_service.record_event = fake_record_event
    return original


def _restore_growth_stub(original):
    growth_event_service.record_event = original


def _use_growth_limit(limit: int, window_seconds: int = 3600):
    limiter = app.state.rate_limiter
    original_rules = limiter.rules
    original_now = limiter._now_func
    limiter.rules = tuple(
        rule if rule.name != "growth_events"
        else type(rule)("growth_events", limit, window_seconds, rule.pattern)
        for rule in default_rules()
    )
    return limiter, original_rules, original_now


def _client():
    return TestClient(app)


def _trusted_proxy_client():
    return TestClient(app, client=("127.0.0.1", 50000))


def _event_payload(client_event_id: str = "rate-limit-event-01"):
    return {
        "client_event_id": client_event_id,
        "event_name": "landing_view",
        "source": "rate_limit_test",
    }


def _request(method: str, path: str) -> Request:
    scope = {
        "type": "http",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("198.51.100.10", 12345),
        "server": ("testserver", 80),
        "state": {
            "edge_origin_authenticated": True,
            "edge_authenticated_client_ip": "198.51.100.10",
        },
    }
    return Request(scope)


def test_workbook_processing_routes_have_method_specific_limits():
    limiter = RateLimiter(rules=default_rules(), enabled=True)
    limiter.set_rule_limit("workbook", 1)
    assert limiter.check(_request("POST", "/api/workbook/inspect")) is None
    assert limiter.check(_request("POST", "/api/workbook/inspect")) is not None
    assert limiter.check(_request("GET", "/api/workbook/inspect")) is None


def test_project_write_routes_have_method_specific_limits():
    limiter = RateLimiter(rules=default_rules(), enabled=True)
    limiter.set_rule_limit("project_write", 1)
    assert limiter.check(_request("POST", "/api/projects")) is None
    assert limiter.check(_request("PATCH", "/api/projects/1/file")) is not None
    assert limiter.check(_request("DELETE", "/api/projects/1")) is not None
    assert limiter.check(_request("GET", "/api/projects")) is None


def test_action_write_routes_have_method_specific_limits():
    limiter = RateLimiter(rules=default_rules(), enabled=True)
    limiter.set_rule_limit("action_write", 1)
    assert limiter.check(_request("POST", "/api/projects/1/actions/from-run/2")) is None
    assert limiter.check(_request("PATCH", "/api/projects/1/actions/3")) is not None
    assert limiter.check(_request("POST", "/api/projects/1/actions/3/executions")) is not None
    assert limiter.check(_request("GET", "/api/projects/1/actions")) is None


def test_admin_write_routes_have_method_specific_limits():
    limiter = RateLimiter(rules=default_rules(), enabled=True)
    limiter.set_rule_limit("admin_write", 1)
    assert limiter.check(_request("POST", "/api/admin/releases")) is None
    assert limiter.check(_request("PATCH", "/api/admin/releases/1")) is not None
    assert limiter.check(_request("PATCH", "/api/admin/feedback/1")) is not None
    assert limiter.check(_request("GET", "/api/admin/releases")) is None


def test_growth_event_success_below_limit_then_429_with_retry_after():
    limiter, original_rules, original_now = _use_growth_limit(2)
    original_record = _install_growth_stub()
    limiter.clear()
    client = _client()
    try:
        first = client.post("/api/growth/events", json=_event_payload("rate-limit-event-01"))
        second = client.post("/api/growth/events", json=_event_payload("rate-limit-event-02"))
        third = client.post("/api/growth/events", json=_event_payload("rate-limit-event-03"))

        assert first.status_code == 202
        assert second.status_code == 202
        assert third.status_code == 429
        assert third.headers.get("retry-after") is not None
        assert third.json()["detail"] == "Too many requests. Please try again later."
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter.clear()
        _restore_growth_stub(original_record)


def test_limit_resets_after_window():
    limiter, original_rules, original_now = _use_growth_limit(1, window_seconds=60)
    original_record = _install_growth_stub()
    current_time = 1_000_000.0
    limiter._now_func = lambda: current_time
    limiter.clear()
    client = _client()
    try:
        first = client.post("/api/growth/events", json=_event_payload("rate-limit-reset-01"))
        blocked = client.post("/api/growth/events", json=_event_payload("rate-limit-reset-02"))
        current_time += 61
        reset = client.post("/api/growth/events", json=_event_payload("rate-limit-reset-03"))

        assert first.status_code == 202
        assert blocked.status_code == 429
        assert reset.status_code == 202
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter.clear()
        _restore_growth_stub(original_record)


def test_different_authenticated_client_ips_are_isolated():
    limiter, original_rules, original_now = _use_growth_limit(1)
    original_record = _install_growth_stub()
    limiter.clear()
    client = _trusted_proxy_client()
    original_identity = limiter._identity
    identities = iter(["203.0.113.10", "203.0.113.11", "203.0.113.10"])
    limiter._identity = lambda request: next(identities)
    try:
        first = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-01"),
        headers={"CF-Connecting-IP": "203.0.113.10"},
        )
        second = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-02"),
        headers={"CF-Connecting-IP": "203.0.113.11"},
        )
        same_source = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-03"),
        headers={"CF-Connecting-IP": "203.0.113.10"},
        )

        assert first.status_code == 202
        assert second.status_code == 202
        assert same_source.status_code == 429
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter._identity = original_identity
        limiter.clear()
        _restore_growth_stub(original_record)


def test_forwarded_headers_cannot_change_authenticated_identity():
    limiter, original_rules, original_now = _use_growth_limit(1)
    original_record = _install_growth_stub()
    limiter.clear()
    client = _client()
    original_identity = limiter._identity
    limiter._identity = lambda request: "198.51.100.10"
    try:
        first = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-untrust-01"),
        headers={"X-Forwarded-For": "203.0.113.20", "X-Real-IP": "203.0.113.20", "CF-Connecting-IP": "203.0.113.20"},
        )
        second = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-untrust-02"),
        headers={"X-Forwarded-For": "203.0.113.21", "X-Real-IP": "203.0.113.21", "CF-Connecting-IP": "203.0.113.21"},
        )

        assert first.status_code == 202
        assert second.status_code == 429
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter._identity = original_identity
        limiter.clear()
        _restore_growth_stub(original_record)


def test_request_body_identity_cannot_bypass_limit():
    limiter, original_rules, original_now = _use_growth_limit(1)
    original_record = _install_growth_stub()
    limiter.clear()
    client = _client()
    try:
        first = client.post(
            "/api/growth/events",
            json={**_event_payload("rate-limit-body-01"), "user_id": 7},
        )
        second = client.post(
            "/api/growth/events",
            json={**_event_payload("rate-limit-body-02"), "user_id": 99},
        )

        assert first.status_code == 202
        assert second.status_code == 429
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter.clear()
        _restore_growth_stub(original_record)


def test_normal_event_request_is_not_rate_limited_at_default_threshold():
    limiter = app.state.rate_limiter
    original_record = _install_growth_stub()
    limiter.clear()
    client = _client()
    try:
        response = client.post("/api/growth/events", json=_event_payload("rate-limit-normal-01"))
        assert response.status_code == 202
    finally:
        limiter.clear()
        _restore_growth_stub(original_record)
