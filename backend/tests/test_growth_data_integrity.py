import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.action_event_outbox import ActionEventOutbox
from app.models.action_item import ActionItem
from app.services import action_item_service, growth_event_service


class FakeSession:
    def __init__(self):
        self.added = []
        self.committed = 0
        self.executed = []
        self.updates = []
        self.selected_rows = []

    def add(self, value):
        self.added.append(value)

    async def execute(self, query):
        self.executed.append(str(query))
        text = str(query).lower()
        if text.startswith("update"):
            self.updates.append(query.compile().params)
            return SimpleNamespace(rowcount=1)
        rows = self.pending_rows
        self.pending_rows = []
        if rows:
            self.selected_rows = rows
        return SimpleNamespace(
            scalars=lambda: SimpleNamespace(all=lambda: rows),
            scalar_one_or_none=lambda: rows[0] if rows else None,
        )

    async def commit(self):
        self.committed += 1

    async def rollback(self):
        return None


def action(action_id: int, project_id: int = 42):
    return SimpleNamespace(id=action_id, project_id=project_id)


def outbox(event_id: str, action_id: int = 42):
    return ActionEventOutbox(
        event_id=event_id,
        action_id=action_id,
        project_id=42,
        user_id=7,
        payload={
            "client_event_id": event_id,
            "event_name": "action_created",
            "source": "backend",
            "user_id": 7,
            "project_id": 42,
            "is_test": False,
            "properties": {"action_id": action_id},
        },
        status="pending",
        attempts=0,
    )


def test_enqueue_action_created_events_uses_unpredictable_delivery_ids():
    db = FakeSession()
    asyncio.run(action_item_service.enqueue_action_created_events([action(11), action(12)], 7, session=db))
    assert len({item.event_id for item in db.added}) == 2
    assert all(item.event_id.startswith("action-created-") for item in db.added)
    assert all(item.event_id != f"action-created-{item.action_id}" for item in db.added)
    assert all(item.payload["client_event_id"] == item.event_id for item in db.added)
    assert all(isinstance(item, ActionEventOutbox) for item in db.added)
    assert all(item.status == "pending" for item in db.added)
    assert all(item.user_id == 7 for item in db.added)
    assert all(item.project_id == 42 for item in db.added)


def test_created_actions_and_outbox_are_queued_before_commit():
    db = FakeSession()
    asyncio.run(action_item_service.enqueue_action_created_events([action(13)], 7, session=db))
    assert len(db.added) == 1
    assert db.committed == 0


def test_pending_event_delivery_is_idempotent_and_completed():
    db = FakeSession()
    db.pending_rows = [outbox("action-created-21")]
    recorded = []

    async def fake_record(db, payload, **_kwargs):
        recorded.append(payload["client_event_id"])
        return SimpleNamespace(client_event_id=payload["client_event_id"]), True

    original = growth_event_service.record_event
    growth_event_service.record_event = fake_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db))
    finally:
        growth_event_service.record_event = original
    assert recorded == ["action-created-21"]
    assert result == {"processed": 1, "failed": 0}
    assert db.selected_rows[0].status == "completed"
    assert db.selected_rows[0].processed_at is not None


def test_event_failure_leaves_durable_retry_without_business_failure():
    db = FakeSession()
    row = outbox("action-created-22")
    db.pending_rows = [row]

    async def fake_record(db, payload, **_kwargs):
        raise RuntimeError("growth_events unavailable")

    original = growth_event_service.record_event
    growth_event_service.record_event = fake_record
    try:
        result = asyncio.run(action_item_service.process_action_event_outbox(db))
    finally:
        growth_event_service.record_event = original
    assert result["processed"] == 0
    assert result["failed"] == 1
    update = db.updates[0]
    assert update["status"] == "pending"
    assert update["attempts"] == 1
    assert "growth_events unavailable" in update["last_error"]
