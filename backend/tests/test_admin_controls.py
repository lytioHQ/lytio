"""Admin account-control service tests using local test doubles only."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import admin_controls, audit_service


class FakeResult:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value


class FakeDB:
    def __init__(self, target: Any, *, admin_count: int = 2) -> None:
        self.target = target
        self.admin_count = admin_count
        self.commits = 0

    async def get(self, _model: Any, user_id: int) -> Any:
        if self.target.id == user_id:
            return self.target
        return None

    async def execute(self, _query: Any) -> FakeResult:
        return FakeResult(self.admin_count)

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


def make_user(user_id: int, *, is_admin: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        is_admin=is_admin,
        banned_at=None,
        ban_reason=None,
        ai_paused_at=None,
        ai_pause_reason=None,
    )


audit_calls: list[dict[str, Any]] = []


def install_audit_spy() -> None:
    audit_calls.clear()

    async def spy(db: Any, user_id: int, event: str, project_id: Any = None, *, commit: bool = True, detail: str | None = None) -> None:
        audit_calls.append({"user_id": user_id, "event": event, "detail": detail, "commit": commit})

    admin_controls.audit_service.log_event = spy  # type: ignore[attr-defined]
    _ = audit_service  # keep import reference explicit


def test_ban_self_is_rejected():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    db = FakeDB(admin, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_banned(db, admin=admin, target_id=1, banned=True, reason="test")
    )
    assert result == {"ok": False, "code": "cannot_ban_self"}
    assert db.commits == 0
    assert audit_calls == []


def test_ban_last_active_admin_is_protected():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(2, is_admin=True)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_banned(db, admin=admin, target_id=2, banned=True, reason="test")
    )
    assert result == {"ok": False, "code": "last_admin_protected"}
    assert target.banned_at is None
    assert db.commits == 0


def test_ban_normal_user_writes_audit_record():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(7)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_banned(db, admin=admin, target_id=7, banned=True, reason="abuse")
    )
    assert result == {"ok": True, "code": "admin_ban_user"}
    assert target.banned_at is not None
    assert target.ban_reason == "abuse"
    assert db.commits == 1
    assert len(audit_calls) == 1
    assert audit_calls[0]["user_id"] == 1
    assert audit_calls[0]["event"] == "admin_ban_user"
    assert audit_calls[0]["detail"] == "target=7;reason=abuse"
    assert audit_calls[0]["commit"] is False


def test_unban_clears_fields_and_writes_audit_record():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(7)
    target.banned_at = datetime.now(timezone.utc)
    target.ban_reason = "old"
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_banned(db, admin=admin, target_id=7, banned=False, reason="")
    )
    assert result == {"ok": True, "code": "admin_unban_user"}
    assert target.banned_at is None
    assert target.ban_reason is None
    assert audit_calls[0]["event"] == "admin_unban_user"


def test_pause_self_is_rejected():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    db = FakeDB(admin, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_ai_paused(db, admin=admin, target_id=1, paused=True, reason="test")
    )
    assert result == {"ok": False, "code": "cannot_pause_self"}
    assert db.commits == 0


def test_pause_last_active_admin_is_protected():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(2, is_admin=True)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_ai_paused(db, admin=admin, target_id=2, paused=True, reason="test")
    )
    assert result == {"ok": False, "code": "last_admin_protected"}
    assert target.ai_paused_at is None
    assert db.commits == 0


def test_pause_and_resume_user_ai():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(7)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_ai_paused(db, admin=admin, target_id=7, paused=True, reason="cost guard")
    )
    assert result == {"ok": True, "code": "admin_pause_ai"}
    assert target.ai_paused_at is not None
    assert target.ai_pause_reason == "cost guard"
    resumed = asyncio.run(
        admin_controls.set_user_ai_paused(db, admin=admin, target_id=7, paused=False, reason="")
    )
    assert resumed == {"ok": True, "code": "admin_resume_ai"}
    assert target.ai_paused_at is None
    assert audit_calls[-1]["event"] == "admin_resume_ai"


def test_pause_already_active_is_idempotent():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(7)
    target.ai_paused_at = datetime.now(timezone.utc)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_ai_paused(db, admin=admin, target_id=7, paused=True, reason="again")
    )
    assert result == {"ok": True, "code": "already_paused"}
    assert db.commits == 0
    assert audit_calls == []


def test_target_not_found():
    install_audit_spy()
    admin = make_user(1, is_admin=True)
    target = make_user(7)
    db = FakeDB(target, admin_count=1)
    result = asyncio.run(
        admin_controls.set_user_banned(db, admin=admin, target_id=999, banned=True, reason="x")
    )
    assert result == {"ok": False, "code": "target_not_found"}
