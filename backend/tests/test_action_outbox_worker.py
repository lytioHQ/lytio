import asyncio
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.models.action_event_outbox import ActionEventOutbox
from app.services import action_item_service, growth_event_service


NOW = datetime(2026, 11, 6, tzinfo=timezone.utc)


class FakeResult:
    def __init__(self, rows=None, rowcount=0):
        self._rows = rows or []
        self.rowcount = rowcount

    def scalars(self):
        return SimpleNamespace(all=lambda: self._rows, first=lambda: self._rows[0] if self._rows else None)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self, pending_rows=None, aggregate_rows=None):
        self.pending_rows = pending_rows or []
        self.aggregate_rows = aggregate_rows or []
        self.updates = []
        self.rolled_back = False
        self.committed = 0

    def add(self, value):
        self.pending_rows.append(value)

    async def execute(self, query):
        text = str(query).lower()
        if text.startswith("update"):
            self.updates.append(query.compile().params)
            return FakeResult([], rowcount=1)
        if "group by" in text or "count(" in text or "min(" in text or "max(" in text:
            return FakeResult(self.aggregate_rows)
        if self.pending_rows:
            rows = self.pending_rows
            self.pending_rows = []
            return FakeResult(rows)
        return FakeResult([], rowcount=1)

    async def rollback(self):
        self.rolled_back = True

    async def commit(self):
        self.committed += 1


def outbox(event_id: str, attempts: int = 0, next_attempt_at: datetime | None = None):
    return ActionEventOutbox(
        event_id=event_id,
        action_id=1,
        project_id=42,
        user_id=7,
        payload={"client_event_id": event_id, "event_name": "action_created", "user_id": 7, "project_id": 42},
        status="pending",
        attempts=attempts,
        next_attempt_at=next_attempt_at or NOW,
    )


def test_retry_delay_uses_exponential_backoff_with_cap():
    assert action_item_service.next_retry_at(NOW, 1) == NOW + timedelta(seconds=30)
    assert action_item_service.next_retry_at(NOW, 2) == NOW + timedelta(seconds=60)
    assert action_item_service.next_retry_at(NOW, 3) == NOW + timedelta(seconds=120)
    assert action_item_service.next_retry_at(NOW, 8) == NOW + timedelta(seconds=600)


def test_enqueue_action_created_events_is_disabled_with_growth_feature_flag():
    original = os.environ.get("GROWTH_FLAG_GROWTH_EVENTS_ENABLED")
    os.environ["GROWTH_FLAG_GROWTH_EVENTS_ENABLED"] = "false"
    db = FakeSession()
    try:
        asyncio.run(action_item_service.enqueue_action_created_events([SimpleNamespace(id=11, project_id=42)], 7, session=db))
        assert db.pending_rows == []
    finally:
        if original is None:
            os.environ.pop("GROWTH_FLAG_GROWTH_EVENTS_ENABLED", None)
        else:
            os.environ["GROWTH_FLAG_GROWTH_EVENTS_ENABLED"] = original


def test_outbox_success_marks_completed_and_reports_counts():
    db = FakeSession([outbox("action-created-31")])
    recorded = []

    async def fake_record(_db, payload, **kwargs):
        recorded.append(payload["client_event_id"])
        recorded.append(kwargs["commit"])
        return SimpleNamespace(client_event_id=payload["client_event_id"]), True

    original = growth_event_service.record_event
    growth_event_service.record_event = fake_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db, now=NOW))
    finally:
        growth_event_service.record_event = original

    assert recorded == ["action-created-31", False]
    assert result == {"processed": 1, "failed": 0}
    assert db.committed >= 1


def test_outbox_failure_schedules_exponential_retry_without_deleting_event():
    row = outbox("action-created-32", attempts=1)
    db = FakeSession([row])

    async def fail_record(_db, _payload, **_kwargs):
        raise RuntimeError("growth database unavailable")

    original = growth_event_service.record_event
    growth_event_service.record_event = fail_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db, now=NOW))
    finally:
        growth_event_service.record_event = original

    assert result == {"processed": 0, "failed": 1}
    assert db.rolled_back is True
    assert db.updates[0]["status"] == "pending"
    assert db.updates[0]["attempts"] == 2
    assert db.updates[0]["next_attempt_at"] == NOW + timedelta(seconds=60)


def test_outbox_exhausted_retries_move_to_failed_state():
    row = outbox("action-created-33", attempts=8)
    db = FakeSession([row])

    async def fail_record(_db, _payload, **_kwargs):
        raise RuntimeError("permanent input error")

    original = growth_event_service.record_event
    growth_event_service.record_event = fail_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db, now=NOW))
    finally:
        growth_event_service.record_event = original

    assert result == {"processed": 0, "failed": 1}
    assert db.updates[0]["status"] == "failed"
    assert db.updates[0]["attempts"] == 9
    assert "permanent input error" in db.updates[0]["last_error"]


def test_invalid_payload_is_sanitized_and_fails_without_record_event():
    row = outbox("invalid-outbox-1")
    row.payload = {"client_event_id": "invalid-outbox-1", "event_name": "not_a_real_event", "user_id": 7}
    db = FakeSession([row])
    record_calls = []

    async def fail_record(_db, _payload, **_kwargs):
        record_calls.append(_payload)
        raise RuntimeError("record_event must not receive unsanitized payload")

    original = growth_event_service.record_event
    growth_event_service.record_event = fail_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db, now=NOW))
    finally:
        growth_event_service.record_event = original

    assert result == {"processed": 0, "failed": 1}
    assert record_calls == []
    assert db.updates[0]["status"] == "failed"
    assert db.updates[0]["attempts"] == 1
    assert "unknown event_name" in db.updates[0]["last_error"]


def test_worker_cycle_is_disabled_when_growth_flag_is_off_and_history_is_not_deleted():
    original = os.environ.get("GROWTH_FLAG_GROWTH_EVENTS_ENABLED")
    os.environ["GROWTH_FLAG_GROWTH_EVENTS_ENABLED"] = "false"
    calls = []
    stop = asyncio.Event()

    async def fail_process(_db, **_kwargs):
        calls.append("process")
        raise AssertionError("disabled worker must not process events")

    original_process = action_item_service.process_action_event_outbox
    action_item_service.process_action_event_outbox = fail_process
    try:
        result = asyncio.run(action_item_service.run_action_event_outbox_worker(
            lambda: None, stop, max_cycles=1, interval_seconds=0
        ))
    finally:
        action_item_service.process_action_event_outbox = original_process
        if original is None:
            os.environ.pop("GROWTH_FLAG_GROWTH_EVENTS_ENABLED", None)
        else:
            os.environ["GROWTH_FLAG_GROWTH_EVENTS_ENABLED"] = original

    assert calls == []
    assert result == {"cycles": 1, "processed": 0, "failed": 0, "database_errors": 0}


def test_worker_cycle_survives_database_failure_and_can_resume():
    calls = []
    stop = asyncio.Event()
    worker_state = {}

    @asynccontextmanager
    async def fake_session():
        yield None

    async def failing_process(_db, **_kwargs):
        raise RuntimeError("temporary outage")

    async def successful_process(_db, **_kwargs):
        calls.append("success")
        return {"processed": 1, "failed": 0}

    original_process = action_item_service.process_action_event_outbox
    action_item_service.process_action_event_outbox = failing_process
    try:
        result = asyncio.run(action_item_service.run_action_event_outbox_worker(
            fake_session, stop, max_cycles=1, interval_seconds=0, worker_state=worker_state
        ))
    finally:
        action_item_service.process_action_event_outbox = original_process

    assert result["cycles"] == 1
    assert result["database_errors"] == 1
    assert worker_state["last_run_at"] is not None
    assert worker_state["last_error"] == "RuntimeError"

    action_item_service.process_action_event_outbox = successful_process
    try:
        resumed = asyncio.run(action_item_service.run_action_event_outbox_worker(
            fake_session, stop, max_cycles=1, interval_seconds=0
        ))
    finally:
        action_item_service.process_action_event_outbox = original_process

    assert calls == ["success"]
    assert resumed["processed"] == 1


def test_admin_outbox_status_route_exists_and_requires_admin():
    import app.api.deps as deps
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
            if route.path == "/api/admin/outbox/status":
                dependencies = [call.call for call in route.dependant.dependencies]
                assert deps.require_admin in dependencies
    assert "/api/admin/outbox/status" in paths
