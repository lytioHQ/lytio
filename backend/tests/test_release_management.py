"""Release record and feedback traceability tests."""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.main import app
from app.models.release import ReleaseRecord
from app.services.release_service import create_release, update_release

T0 = "2026-10-10T00:00:00+00:00"


class FakeResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


class FakeSession:
    def __init__(self, feedback_ids=None):
        self.added = []
        self.feedback_ids = feedback_ids or []
        self.committed = False

    async def execute(self, query):
        return FakeResult(self.feedback_ids)

    def add(self, value):
        self.added.append(value)

    async def refresh(self, value):
        return None

    async def commit(self):
        self.committed = True


def test_release_requires_safe_fields_and_rejects_unknown_feedback():
    try:
        asyncio.run(create_release(FakeSession([1, 2]), {"version": "", "title": "x", "feedback_ids": [1]}))
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")

    try:
        asyncio.run(create_release(FakeSession([1, 2]), {"version": "v1.0.0", "title": "x", "feedback_ids": [1, 99]}))
    except ValueError:
        pass
    else:
        raise AssertionError("expected unknown feedback link to fail")


def test_create_release_links_existing_feedback_and_records_local_scope():
    db = FakeSession([1, 2])
    release = asyncio.run(
        create_release(
            db,
            {
                "version": "v1.2.3-local",
                "title": "Feedback persistence",
                "notes": "Local candidate",
                "environment": "local",
                "change_summary": "Backend persistence and admin inbox",
                "feedback_ids": [2, 1, 1],
                "created_at": T0,
            },
        )
    )
    assert release.feedback_ids == [2, 1]
    assert release.environment == "local"
    assert release.status == "draft"
    assert release.verification_status == "not_verified"
    assert release.released_at is None
    assert db.committed


def test_update_release_verification_statuses_and_release_time():
    release = ReleaseRecord(version="v1", title="x", environment="local")
    updated = asyncio.run(update_release(None, release, {"status": "released", "verification_status": "local_verified"}))
    assert updated.status == "released"
    assert updated.verification_status == "local_verified"
    assert updated.released_at is not None

    for changes in (
        {"status": "bad"},
        {"verification_status": "bad"},
        {"environment": "bad"},
    ):
        try:
            asyncio.run(update_release(None, ReleaseRecord(version="v", title="x", environment="local"), changes))
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {changes}")


def test_release_model_and_admin_routes_exist():
    names = {column.name for column in ReleaseRecord.__table__.columns}
    assert {"id", "version", "title", "notes", "environment", "status", "verification_status", "feedback_ids", "change_summary", "released_at"}.issubset(names)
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
    assert "/api/admin/releases" in paths
    assert "/api/admin/releases/{release_id}" in paths

