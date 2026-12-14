"""Privacy-safe internal error monitoring tests."""

import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.main import app
from app.models.error_report import ErrorReport
from app.services.error_monitoring_service import record_error, sanitize_error_report

T0 = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)


class FakeResult:
    def __init__(self, value=None):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, existing=None):
        self.added = []
        self.existing = existing
        self.executed = False
        self.committed = False

    async def execute(self, query):
        self.executed = True
        return FakeResult(self.existing)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed = True

    async def refresh(self, value):
        return None


def test_error_report_sanitizes_secrets_and_forbids_stack():
    payload = sanitize_error_report(
        {
            "category": "system",
            "message": "Upload failed: Authorization=Bearer abc.def.ghi password=hunter2",
            "route": "https://www.lytio.co/project/42?token=secret",
            "user_agent": "Mozilla/5.0",
        }
    )
    assert payload["message"] == "Upload failed: [REDACTED] [REDACTED]"
    assert payload["route"] == "https://www.lytio.co/project/:id"
    assert "stack" not in payload
    assert "secret" not in str(payload)
    assert payload["fingerprint"]


def test_error_report_strips_userinfo_and_normalizes_dynamic_paths():
    payload = sanitize_error_report(
        {
            "category": "system",
            "message": "Request failed",
            "route": "https://user:pass@example.com/project/123/report.xlsx?token=secret#frag",
        }
    )
    assert payload["route"] == "https://example.com/project/:id/:file"
    assert "user" not in payload["route"]
    assert "pass" not in payload["route"]
    assert "secret" not in payload["route"]


def test_error_report_normalizes_dynamic_ids_to_the_same_route():
    first = sanitize_error_report(
        {"category": "system", "message": "x", "route": "/project/123"}
    )
    second = sanitize_error_report(
        {"category": "system", "message": "x", "route": "/project/999"}
    )
    assert first["route"] == second["route"] == "/project/:id"


def test_error_report_fingerprint_uses_normalized_route():
    first = sanitize_error_report(
        {"category": "system", "message": "same", "route": "/project/123"}
    )
    second = sanitize_error_report(
        {"category": "system", "message": "same", "route": "/project/999"}
    )

    assert first["route"] == second["route"] == "/project/:id"
    assert first["fingerprint"] == second["fingerprint"]


def test_error_report_preserves_static_routes():
    payload = sanitize_error_report(
        {"category": "system", "message": "x", "route": "/api/analysis/sales"}
    )
    assert payload["route"] == "/api/analysis/sales"


def test_error_report_rejects_stack_trace():
    try:
        sanitize_error_report({"category": "system", "message": "x", "stack": "secret"})
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")

def test_error_report_rejects_unknown_category_or_empty_message():
    for payload in (
        {"category": "security", "message": "x"},
        {"category": "system", "message": "   "},
        {"category": "system", "message": "x" * 1001},
    ):
        try:
            sanitize_error_report(payload)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {payload}")


def test_record_error_creates_then_merges_repeats():
    session = FakeSession()
    payload = sanitize_error_report({"category": "system", "message": "first", "route": "/"})
    first, created = asyncio.run(record_error(session, payload, 7, T0))
    assert created is True
    assert first.user_id == 7
    assert first.occurrence_count == 1
    assert session.committed

    existing = ErrorReport(category="system", message="first", fingerprint=payload["fingerprint"])
    existing.occurrence_count = 3
    session2 = FakeSession(existing)
    merged, created2 = asyncio.run(record_error(session2, payload, 7, T0))
    assert created2 is False
    assert merged.occurrence_count == 4
    assert len(session2.added) == 0


def test_error_report_model_and_route_exist():
    names = {column.name for column in ErrorReport.__table__.columns}
    assert {"id", "fingerprint", "category", "message", "route", "user_id", "user_agent_hash", "occurrence_count", "occurred_at", "last_seen_at"}.issubset(names)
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
    assert "/api/error-reports" in paths
