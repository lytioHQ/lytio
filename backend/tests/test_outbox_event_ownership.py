import asyncio
import sys
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.action_event_outbox import ActionEventOutbox
from app.models.growth_event import GrowthEvent
from app.services import action_item_service, growth_event_service


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self, existing=None):
        self.existing = existing
        self.added = []
        self.committed = 0
        self.rolled_back = 0

    async def execute(self, _query):
        return FakeResult([self.existing] if self.existing else [])

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed += 1

    async def rollback(self):
        self.rolled_back += 1


def payload(client_event_id="evt-outbox-owner-001"):
    return growth_event_service.sanitize_event_payload(
        {
            "client_event_id": client_event_id,
            "event_name": "action_created",
            "source": "backend",
            "user_id": 7,
            "project_id": 42,
            "is_test": False,
            "properties": {"action_id": 91},
        }
    )


def existing_event(**overrides):
    base = {
        "client_event_id": "evt-outbox-owner-001",
        "event_name": "action_created",
        "user_id": 7,
        "project_id": 42,
        "is_test": False,
        "properties": {"action_id": 91},
    }
    base.update(overrides)
    return SimpleNamespace(**base)


class FakeWorkerSession:
    def __init__(self, pending_rows):
        self.pending_rows = list(pending_rows)
        self.selected_rows = []
        self.updates = []

    async def execute(self, query):
        text = str(query).lower()
        if text.startswith("update"):
            self.updates.append(query.compile().params)
            return SimpleNamespace(rowcount=1)
        rows = self.pending_rows
        self.pending_rows = []
        self.selected_rows = rows
        return SimpleNamespace(
            scalars=lambda: SimpleNamespace(all=lambda: rows),
            scalar_one_or_none=lambda: rows[0] if rows else None,
        )

    async def rollback(self):
        return None

    async def commit(self):
        return None


def outbox_payload(event_id):
    data = payload(event_id)
    data.pop("occurred_at")
    return data


def outbox_row(event_id="evt-outbox-owner-001"):
    return ActionEventOutbox(
        event_id=event_id,
        action_id=91,
        project_id=42,
        user_id=7,
        payload=outbox_payload(event_id),
        status="pending",
        attempts=0,
    )


class GrowthEventOwnershipTests(unittest.TestCase):
    def test_matching_duplicate_is_idempotent(self):
        db = FakeSession(existing=existing_event())
        event, created = asyncio.run(
            growth_event_service.record_event(db, payload())
        )
        self.assertIs(event, db.existing)
        self.assertFalse(created)
        self.assertEqual(db.added, [])

    def test_conflicting_user_is_rejected(self):
        db = FakeSession(existing=existing_event(user_id=8))
        with self.assertRaisesRegex(ValueError, "client_event_id ownership conflict"):
            asyncio.run(growth_event_service.record_event(db, payload()))
        self.assertEqual(db.added, [])

    def test_conflicting_project_is_rejected(self):
        db = FakeSession(existing=existing_event(project_id=43))
        with self.assertRaisesRegex(ValueError, "client_event_id ownership conflict"):
            asyncio.run(growth_event_service.record_event(db, payload()))

    def test_conflicting_event_type_is_rejected(self):
        db = FakeSession(existing=existing_event(event_name="landing_view"))
        with self.assertRaisesRegex(ValueError, "client_event_id ownership conflict"):
            asyncio.run(growth_event_service.record_event(db, payload()))

    def test_conflicting_action_is_rejected(self):
        db = FakeSession(existing=existing_event(properties={"action_id": 92}))
        with self.assertRaisesRegex(ValueError, "client_event_id ownership conflict"):
            asyncio.run(growth_event_service.record_event(db, payload()))

    def test_outbox_event_ids_do_not_embed_action_id(self):
        db = FakeSession()
        asyncio.run(
            action_item_service.enqueue_action_created_events(
                [SimpleNamespace(id=91, project_id=42)], 7, session=db
            )
        )
        row = db.added[0]
        self.assertNotIn("action-created-91", row.event_id)
        self.assertNotEqual(row.event_id, row.payload["client_event_id"] + "-91")
        self.assertRegex(row.event_id, r"^action-created-[0-9a-f]{32}$")
        self.assertEqual(row.payload["properties"]["action_id"], 91)
        asyncio.run(
            action_item_service.enqueue_action_created_events(
                [SimpleNamespace(id=91, project_id=42)], 7, session=db
            )
        )
        self.assertNotEqual(db.added[0].event_id, db.added[1].event_id)

    def test_conflicting_duplicate_fails_outbox_without_completion(self):
        row = outbox_row()
        db = FakeWorkerSession([row])

        async def conflicting_record(_db, _payload, **_kwargs):
            raise ValueError("client_event_id ownership conflict")

        original = growth_event_service.record_event
        growth_event_service.record_event = conflicting_record
        try:
            result = asyncio.run(action_item_service.process_action_event_outbox(db))
        finally:
            growth_event_service.record_event = original

        self.assertEqual(result, {"processed": 0, "failed": 1})
        self.assertEqual(row.status, "pending")
        self.assertEqual(db.updates[0]["status"], "failed")
        self.assertIn("ownership conflict", db.updates[0]["last_error"])


class GrowthEventSQLiteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
            import aiosqlite  # noqa: F401
        except ImportError as exc:
            self.skipTest(f"SQLite async driver unavailable: {exc}")
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)
        from app.core.database import Base

        async with self.engine.begin() as conn:
            await conn.run_sync(
                Base.metadata.create_all,
                tables=[GrowthEvent.__table__, ActionEventOutbox.__table__],
            )

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def _insert_event(self, session):
        event = GrowthEvent(**payload())
        session.add(event)
        await session.commit()
        return event

    async def test_matching_duplicate_uses_unique_constraint_safely(self):
        async with self.session_factory() as session:
            await self._insert_event(session)
        async with self.session_factory() as session:
            event, created = await growth_event_service.record_event(
                session, payload()
            )
            self.assertFalse(created)
            self.assertEqual(event.user_id, 7)
            self.assertEqual(event.project_id, 42)

    async def test_conflicting_unique_row_is_rejected(self):
        async with self.session_factory() as session:
            conflicting = GrowthEvent(**payload())
            conflicting.user_id = 8
            session.add(conflicting)
            await session.commit()
        async with self.session_factory() as session:
            with self.assertRaisesRegex(ValueError, "client_event_id ownership conflict"):
                await growth_event_service.record_event(session, payload())
            count = len((await session.execute(__import__("sqlalchemy").select(GrowthEvent))).scalars().all())
            self.assertEqual(count, 1)

    async def test_concurrent_insert_does_not_mark_conflicting_outbox_completed(self):
        event_id = f"action-created-{uuid.uuid4().hex}"
        row = outbox_row(event_id)
        row.id = 1
        async with self.session_factory() as setup:
            setup.add(row)
            await setup.commit()

        async def insert_conflicting_event():
            async with self.session_factory() as session:
                event = GrowthEvent(**payload(event_id))
                event.user_id = 8
                event.project_id = 43
                session.add(event)
                await session.commit()

        async def conflicting_record(_db, _payload, **_kwargs):
            await insert_conflicting_event()
            raise ValueError("client_event_id ownership conflict")

        original = growth_event_service.record_event
        growth_event_service.record_event = conflicting_record
        try:
            async with self.session_factory() as session:
                result = await action_item_service.process_action_event_outbox(session)
        finally:
            growth_event_service.record_event = original

        self.assertEqual(result, {"processed": 0, "failed": 1})
        async with self.session_factory() as session:
            from sqlalchemy import select

            refreshed = (
                await session.execute(select(ActionEventOutbox))
            ).scalar_one()
            self.assertEqual(refreshed.status, "failed")


if __name__ == "__main__":
    unittest.main()
