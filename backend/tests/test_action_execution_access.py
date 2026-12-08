import sys
import unittest
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.models.project import Project  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.analysis_run import AnalysisRun  # noqa: F401
from app.models.action_item import ActionExecution, ActionItem, ActionObservation
from app.services import action_execution_service


class ActionExecutionAccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.engine.begin() as conn:
            await conn.execute(text("""
                CREATE TABLE action_items (
                    id INTEGER PRIMARY KEY,
                    project_id INTEGER NOT NULL,
                    source_run_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    recommendation_id TEXT,
                    description TEXT NOT NULL,
                    detail TEXT,
                    priority_snapshot TEXT,
                    action_type TEXT NOT NULL DEFAULT 'recommendation',
                    evidence_snapshot TEXT,
                    expected_impact TEXT,
                    expected_result TEXT,
                    owner TEXT,
                    deadline DATE,
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    completed_at DATETIME,
                    verification_run_id INTEGER,
                    verification_evidence TEXT,
                    verified_at DATETIME,
                    target_metric_name VARCHAR(80),
                    target_direction VARCHAR(20),
                    target_metric_source VARCHAR(20) DEFAULT 'none',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME
                )
            """))
            await conn.execute(text("""
                CREATE TABLE action_executions (
                    id INTEGER PRIMARY KEY,
                    action_id INTEGER NOT NULL,
                    project_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    kind VARCHAR(20) NOT NULL DEFAULT 'execution',
                    note TEXT,
                    evidence TEXT,
                    status_snapshot VARCHAR(20),
                    client_key VARCHAR(120) NOT NULL UNIQUE,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await conn.execute(text("""
                CREATE TABLE action_observations (
                    id INTEGER PRIMARY KEY,
                    action_id INTEGER NOT NULL,
                    verification_run_id INTEGER NOT NULL,
                    project_id INTEGER NOT NULL,
                    metric_name VARCHAR(80) NOT NULL,
                    before_value NUMERIC,
                    after_value NUMERIC,
                    absolute_delta NUMERIC,
                    percent_delta NUMERIC,
                    direction VARCHAR(20),
                    expected_direction VARCHAR(20),
                    alignment VARCHAR(30) NOT NULL,
                    executed BOOLEAN NOT NULL DEFAULT FALSE,
                    reason VARCHAR(250),
                    source VARCHAR(30) NOT NULL DEFAULT 'verification_metrics',
                    engine_version VARCHAR(40) NOT NULL DEFAULT 'action_observation_v1',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))

        async with self.session_factory() as session:
            session.add_all(
                [
                    ActionItem(
                        id=1,
                        project_id=1,
                        source_run_id=1,
                        user_id=1,
                        description="User A action",
                    ),
                    ActionItem(
                        id=2,
                        project_id=2,
                        source_run_id=2,
                        user_id=2,
                        description="User B action",
                    ),
                    ActionItem(
                        id=3,
                        project_id=2,
                        source_run_id=3,
                        user_id=1,
                        description="User A other-project action",
                    ),
                ]
            )
            session.add_all(
                [
                    ActionExecution(
                        id=1,
                        action_id=1,
                        project_id=1,
                        user_id=1,
                        kind="execution",
                        note="A execution",
                        evidence="A evidence",
                        status_snapshot="pending",
                        client_key="exec-a",
                    ),
                    ActionExecution(
                        id=2,
                        action_id=2,
                        project_id=2,
                        user_id=2,
                        kind="execution",
                        note="B execution",
                        evidence="B evidence",
                        status_snapshot="pending",
                        client_key="exec-b",
                    ),
                ]
            )
            session.add_all(
                [
                    ActionObservation(
                        id=1,
                        action_id=1,
                        verification_run_id=1,
                        project_id=1,
                        metric_name="total_sales",
                        alignment="aligned",
                    ),
                    ActionObservation(
                        id=2,
                        action_id=2,
                        verification_run_id=2,
                        project_id=2,
                        metric_name="total_sales",
                        alignment="not_aligned",
                    ),
                ]
            )
            await session.commit()

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def test_user_can_read_own_executions(self):
        async with self.session_factory() as session:
            records = await action_execution_service.list_executions(session, 1, 1, 1)
        self.assertEqual([record.note for record in records], ["A execution"])

    async def test_user_can_read_own_observations(self):
        async with self.session_factory() as session:
            rows = await action_execution_service.list_observations(session, 1, 1, 1)
        self.assertEqual([row.alignment for row in rows], ["aligned"])

    async def test_other_user_action_executions_are_not_found(self):
        async with self.session_factory() as session:
            records = await action_execution_service.list_executions(session, 1, 1, 2)
        self.assertIsNone(records)

    async def test_other_user_action_observations_are_not_found(self):
        async with self.session_factory() as session:
            rows = await action_execution_service.list_observations(session, 1, 1, 2)
        self.assertIsNone(rows)

    async def test_other_project_action_executions_are_not_found(self):
        async with self.session_factory() as session:
            records = await action_execution_service.list_executions(session, 1, 1, 3)
        self.assertIsNone(records)

    async def test_other_project_action_observations_are_not_found(self):
        async with self.session_factory() as session:
            rows = await action_execution_service.list_observations(session, 1, 1, 3)
        self.assertIsNone(rows)

    async def test_missing_action_is_not_found(self):
        async with self.session_factory() as session:
            self.assertIsNone(
                await action_execution_service.list_executions(session, 1, 1, 999)
            )
            self.assertIsNone(
                await action_execution_service.list_observations(session, 1, 1, 999)
            )


if __name__ == "__main__":
    unittest.main()
