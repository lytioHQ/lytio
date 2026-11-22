import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.core.database import Base
from app.core.schema_startup import schema_auto_create_enabled, verify_database_schema
from app.services import action_item_service, analysis_job_service


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, rows):
        self._rows = rows

    async def execute(self, query):
        return FakeResult(self._rows)


def test_schema_auto_create_is_enabled_outside_production():
    assert schema_auto_create_enabled("development") is True
    assert schema_auto_create_enabled(" test ") is True
    assert schema_auto_create_enabled(None) is True


def test_schema_auto_create_is_disabled_only_in_production():
    assert schema_auto_create_enabled("production") is False
    assert schema_auto_create_enabled("Production") is False


def test_verify_database_schema_accepts_complete_schema():
    rows = [
        (table.name, column.name)
        for table in Base.metadata.sorted_tables
        for column in table.columns
    ]
    asyncio.run(verify_database_schema(FakeSession(rows)))


def test_verify_database_schema_fails_closed_with_migration_guidance():
    rows = [("projects", "id"), ("projects", "owner_id")]
    try:
        asyncio.run(verify_database_schema(FakeSession(rows)))
    except RuntimeError as exc:
        assert "migration" in str(exc).lower()
        assert "excelpilot" not in str(exc).lower()
    else:
        raise AssertionError("incomplete production schema must fail startup")


def test_production_lifespan_verifies_schema_without_create_all():
    import app.main as main_module

    calls = []

    async def fail_init_db():
        calls.append("init_db")

    async def fake_verify_schema(session_factory):
        calls.append("verify_schema")

    async def fake_reconcile(_db):
        return None

    async def fake_process_outbox(_db):
        return 0

    original_env = os.environ.get("APP_ENV")
    original_init_db = main_module.init_db
    original_verify = main_module.verify_database_schema
    original_reconcile = analysis_job_service.reconcile_stale_jobs
    original_outbox = action_item_service.process_action_event_outbox
    os.environ["APP_ENV"] = "production"
    main_module.init_db = fail_init_db
    main_module.verify_database_schema = fake_verify_schema
    analysis_job_service.reconcile_stale_jobs = fake_reconcile
    action_item_service.process_action_event_outbox = fake_process_outbox
    try:
        asyncio.run(main_module.lifespan(main_module.app).__aenter__())
        assert calls == ["verify_schema"]
    finally:
        if original_env is None:
            os.environ.pop("APP_ENV", None)
        else:
            os.environ["APP_ENV"] = original_env
        main_module.init_db = original_init_db
        main_module.verify_database_schema = original_verify
        analysis_job_service.reconcile_stale_jobs = original_reconcile
        action_item_service.process_action_event_outbox = original_outbox


def test_development_lifespan_initializes_schema_without_production_gate():
    import app.main as main_module

    calls = []

    async def fake_init_db():
        calls.append("init_db")

    async def fail_verify(_session_factory):
        calls.append("verify_schema")

    async def fake_reconcile(_db):
        return None

    async def fake_process_outbox(_db):
        return 0

    original_env = os.environ.get("APP_ENV")
    original_init_db = main_module.init_db
    original_verify = main_module.verify_database_schema
    original_reconcile = analysis_job_service.reconcile_stale_jobs
    original_outbox = action_item_service.process_action_event_outbox
    os.environ["APP_ENV"] = "development"
    main_module.init_db = fake_init_db
    main_module.verify_database_schema = fail_verify
    analysis_job_service.reconcile_stale_jobs = fake_reconcile
    action_item_service.process_action_event_outbox = fake_process_outbox
    try:
        asyncio.run(main_module.lifespan(main_module.app).__aenter__())
        assert calls == ["init_db"]
    finally:
        if original_env is None:
            os.environ.pop("APP_ENV", None)
        else:
            os.environ["APP_ENV"] = original_env
        main_module.init_db = original_init_db
        main_module.verify_database_schema = original_verify
        analysis_job_service.reconcile_stale_jobs = original_reconcile
        action_item_service.process_action_event_outbox = original_outbox
