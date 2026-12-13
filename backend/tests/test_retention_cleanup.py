"""Unit tests for controlled Beta retention cleanup logic."""

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.retention_cleanup import (
    _candidate_ids,
    cutoff_for_days,
    execute_cleanup,
    plan_cleanup,
    normalize_database_url,
)
from app.models.growth_event import GrowthEvent


class FakeResult:
    def __init__(self, scalars=None, rows=None, rowcount=0):
        self._scalars = scalars or []
        self._rows = rows or []
        self.rowcount = rowcount

    def scalars(self):
        return SimpleNamespace(all=lambda: self._scalars)

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, results):
        self._results = list(results)
        self.executed = []
        self.commits = 0

    async def execute(self, query):
        self.executed.append(str(query))
        return self._results.pop(0)

    async def commit(self):
        self.commits += 1


NOW = datetime(2026, 10, 19, tzinfo=timezone.utc)


def test_cutoff_uses_utc_and_rejects_negative_days():
    assert cutoff_for_days(NOW, 90) == datetime(2026, 7, 21, tzinfo=timezone.utc)
    try:
        cutoff_for_days(NOW, -1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative retention days must fail")


def test_normalize_database_url_converts_standard_postgres_urls_for_asyncpg():
    assert normalize_database_url("postgresql://user:pass@localhost:5432/db") == "postgresql+asyncpg://user:pass@localhost:5432/db"
    assert normalize_database_url("postgres://user:pass@localhost:5432/db") == "postgresql+asyncpg://user:pass@localhost:5432/db"


def test_normalize_database_url_preserves_explicit_asyncpg_url():
    url = "postgresql+asyncpg://user:pass@localhost:5432/db"
    assert normalize_database_url(url) == url


def test_normalize_database_url_rejects_unsupported_database_url():
    try:
        normalize_database_url("mysql://user:pass@localhost:3306/db")
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported database URL must fail")


def test_dry_run_plans_counts_without_delete():
    feedback_result = FakeResult(scalars=[1, 2, 3])
    release_result = FakeResult(rows=[(1, [2]), (2, [])])
    db = FakeSession([feedback_result, release_result])

    plan = asyncio.run(plan_cleanup(db, "feedback", NOW))

    assert (plan.candidate_count, plan.protected_count, plan.deletable_count) == (3, 1, 2)
    assert not any("DELETE" in statement for statement in db.executed)
    assert db.commits == 0


def test_growth_events_cleanup_uses_occurred_at_for_delayed_reporting():
    db = FakeSession([FakeResult(scalars=[1])])

    plan = asyncio.run(plan_cleanup(db, "growth_events", NOW))

    assert plan.candidate_count == 1
    assert any("occurred_at" in statement for statement in db.executed)
    assert not any("created_at" in statement for statement in db.executed)


class SyncSessionAsAsync:
    def __init__(self, session: Session) -> None:
        self._session = session

    async def execute(self, query):
        return self._session.execute(query)


def test_growth_events_delayed_report_is_selected_by_occurred_at():
    engine = create_engine("sqlite://", echo=False)
    GrowthEvent.__table__.create(engine)

    with Session(engine) as session:
        delayed = GrowthEvent(
            client_event_id="delayed",
            event_name="action_created",
            properties={},
            occurred_at=NOW.replace(microsecond=0) - timedelta(days=400),
            created_at=NOW.replace(microsecond=0) - timedelta(days=1),
        )
        recent = GrowthEvent(
            client_event_id="recent",
            event_name="action_created",
            properties={},
            occurred_at=NOW.replace(microsecond=0) - timedelta(days=1),
            created_at=NOW.replace(microsecond=0) - timedelta(days=400),
        )
        session.add_all([delayed, recent])
        session.commit()
        delayed_id = delayed.id

        cutoff = cutoff_for_days(NOW, 365)
    async def run():
        return await _candidate_ids(
            SyncSessionAsAsync(session),
            "growth_events",
            cutoff,
        )

    candidate_ids = asyncio.run(run())
    assert candidate_ids == [delayed_id]


def test_execute_deletes_in_batches_and_skips_protected_feedback():
    feedback_result = FakeResult(scalars=[1, 2, 3])
    release_result = FakeResult(rows=[(1, [2])])
    delete_result_1 = FakeResult(rowcount=1)
    delete_result_2 = FakeResult(rowcount=1)
    db = FakeSession([feedback_result, release_result, delete_result_1, delete_result_2])

    result = asyncio.run(execute_cleanup(db, "feedback", NOW, batch_size=1))

    assert result == {"candidate_count": 3, "protected_count": 1, "deleted_count": 2}
    assert db.commits == 2
    delete_statements = [statement for statement in db.executed if "DELETE" in statement]
    assert len(delete_statements) == 2


def test_execute_rejects_unsafe_batch_size():
    db = FakeSession([])
    try:
        asyncio.run(execute_cleanup(db, "error_reports", NOW, batch_size=5001))
    except ValueError:
        pass
    else:
        raise AssertionError("batch size above 5000 must fail")
