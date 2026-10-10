"""Feedback persistence and server-side admin authorization tests."""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")
from app.api.deps import require_admin
from app.main import app
from app.models.feedback import Feedback
from app.models.user import User
from app.services.feedback_service import create_feedback, update_feedback


class FakeResult:
    def __init__(self, value=None):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, existing=None):
        self.added = []
        self.existing = existing
        self.committed = False

    def add(self, value):
        self.added.append(value)

    async def execute(self, query):
        assert "feedback" in str(query).lower()
        return FakeResult(self.existing)

    async def refresh(self, value):
        return None

    async def commit(self):
        self.committed = True


def test_require_admin_rejects_regular_user():
    regular = User(name="Normal", email="user@example.com", hashed_password="x")
    try:
        asyncio.run(require_admin(regular))
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 403
    else:
        raise AssertionError("expected 403")


def test_require_admin_accepts_database_flag_and_admin_email():
    from app.api import deps
    flagged = User(name="Flagged", email="flag@example.com", hashed_password="x")
    flagged.is_admin = True
    assert asyncio.run(require_admin(flagged)).id is None

    deps.ADMIN_EMAILS.add("owner@lytio.co")
    env_admin = User(name="Env", email="owner@lytio.co", hashed_password="x")
    assert asyncio.run(require_admin(env_admin)).email == "owner@lytio.co"


def test_feedback_api_routes_exist():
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
    assert "/api/feedback" in paths
    assert "/api/admin/feedback" in paths
    assert "/api/admin/feedback/{feedback_id}" in paths

def test_create_feedback_sanitizes_and_uses_safe_defaults():
    db = FakeSession()
    feedback = asyncio.run(
        create_feedback(
            db,
            {
                "type": "page",
                "desc": "  The status badge overlaps on mobile.  ",
                "page": "https://www.lytio.co/project/42?token=secret",
                "project_id": 42,
            },
            None,
        )
    )
    assert feedback.status == "pending"
    assert feedback.priority == "P2"
    assert feedback.labels == []
    assert feedback.desc == "The status badge overlaps on mobile."
    assert feedback.page == "https://www.lytio.co/project/42"
    assert feedback.project_id == 42
    assert feedback.user_id is None
    assert db.committed is True
    assert len(db.added) == 1


def test_create_feedback_rejects_invalid_or_oversized_input():
    for payload in (
        {"type": "security", "desc": "valid"},
        {"type": "page", "desc": ""},
        {"type": "page", "desc": "x" * 4001},
        {"type": "page", "desc": "valid", "priority": "P9"},
        {"type": "page", "desc": "valid", "labels": ["x" * 31]},
        {"type": "page", "desc": "valid", "labels": "not-a-list"},
    ):
        try:
            asyncio.run(create_feedback(FakeSession(), payload, None))
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {payload}")


def test_feedback_attaches_authenticated_user_email():
    user = User(name="U", email="user@example.com", hashed_password="x")
    feedback = asyncio.run(
        create_feedback(
            FakeSession(),
            {"type": "data", "desc": "total sales does not match workbook"},
            user,
        )
    )
    assert feedback.user_id is None
    assert feedback.user_email == "user@example.com"


def test_update_feedback_changes_only_allowed_fields():
    existing = Feedback(type="page", desc="old", priority="P2")
    updated = asyncio.run(
        update_feedback(
            FakeSession(existing),
            existing,
            {"status": "processing", "priority": "P0", "labels": ["layout", "mobile"]},
        )
    )
    assert updated.status == "processing"
    assert updated.priority == "P0"
    assert updated.labels == ["layout", "mobile"]
    assert updated.desc == "old"


def test_update_feedback_rejects_invalid_values():
    existing = Feedback(type="page", desc="old")
    for changes in ({"status": "deleted"}, {"priority": "P9"}, {"labels": [123]}):
        try:
            asyncio.run(update_feedback(FakeSession(existing), existing, changes))
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {changes}")






