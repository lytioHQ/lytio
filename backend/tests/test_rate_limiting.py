"""API tests for Online Beta process-local rate limiting."""

import os
import sys
import types
from pathlib import Path

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "development"
os.environ["JWT_SECRET"] = "rate-limit-local-test-secret"
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app
from app.core.rate_limit import default_rules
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


def _event_payload(client_event_id: str = "rate-limit-event-01"):
    return {
        "client_event_id": client_event_id,
        "event_name": "landing_view",
        "source": "rate_limit_test",
    }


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


def test_different_proxy_sources_are_isolated_when_trusted():
    limiter, original_rules, original_now = _use_growth_limit(1)
    original_record = _install_growth_stub()
    original_trust = limiter.trust_proxy_headers
    limiter.trust_proxy_headers = True
    limiter.clear()
    client = _client()
    try:
        first = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-01"),
            headers={"X-Forwarded-For": "203.0.113.10"},
        )
        second = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-02"),
            headers={"X-Forwarded-For": "203.0.113.11"},
        )
        same_source = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-proxy-03"),
            headers={"X-Forwarded-For": "203.0.113.10"},
        )

        assert first.status_code == 202
        assert second.status_code == 202
        assert same_source.status_code == 429
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter.trust_proxy_headers = original_trust
        limiter.clear()
        _restore_growth_stub(original_record)


def test_proxy_header_is_not_trusted_by_default():
    limiter, original_rules, original_now = _use_growth_limit(1)
    original_record = _install_growth_stub()
    original_trust = limiter.trust_proxy_headers
    limiter.trust_proxy_headers = False
    limiter.clear()
    client = _client()
    try:
        first = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-untrust-01"),
            headers={"X-Forwarded-For": "203.0.113.20"},
        )
        second = client.post(
            "/api/growth/events",
            json=_event_payload("rate-limit-untrust-02"),
            headers={"X-Forwarded-For": "203.0.113.21"},
        )

        assert first.status_code == 202
        assert second.status_code == 429
    finally:
        limiter.rules = original_rules
        limiter._now_func = original_now
        limiter.trust_proxy_headers = original_trust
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
