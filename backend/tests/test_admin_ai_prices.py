"""Admin AI model price service tests using local test doubles only."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import ai_model_price_admin
from app.services.ai_model_price_admin import PriceValidationError


class FakeResult:
    def __init__(self, value: Any = None, *, rowcount: int = 1) -> None:
        self.value = value
        self.rowcount = rowcount

    def scalar_one(self) -> Any:
        return self.value

    def scalar_one_or_none(self) -> Any:
        return self.value


class FakeDB:
    """execute() returns queued results in order; empty queue -> rowcount=1."""

    def __init__(self, target: Any = None, *, admin_count: int = 2, exec_results: list[Any] | None = None) -> None:
        self.target = target
        self.admin_count = admin_count
        self.exec_results = list(exec_results or [])
        self.added: list[Any] = []
        self.commits = 0
        self.rolled_back = 0

    async def get(self, _model: Any, user_id: int) -> Any:
        if self.target is not None and self.target.id == user_id:
            return self.target
        return None

    async def execute(self, _query: Any) -> FakeResult:
        if self.exec_results:
            return FakeResult(self.exec_results.pop(0))
        return FakeResult(None)

    async def execute_queued(self, _query: Any) -> FakeResult:
        return FakeResult(None)

    def add(self, item: Any) -> None:
        self.added.append(item)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rolled_back += 1


def make_user(user_id: int, email: str = "admin@lytio.co") -> SimpleNamespace:
    return SimpleNamespace(id=user_id, email=email, is_admin=True, banned_at=None, ai_paused_at=None)


def make_price(price_id: int = 5, version: int = 1) -> SimpleNamespace:
    return SimpleNamespace(
        id=price_id,
        model_api_id="deepseek-v4-flash",
        display_name="DeepSeek V4.1 Flash",
        cached_input_price_micros=100_000,
        input_miss_price_micros=1_000_000,
        output_price_micros=2_000_000,
        is_active=True,
        version=version,
        updated_by=1,
        updated_at=datetime.now(timezone.utc),
    )


audit_calls: list[dict[str, Any]] = []


def install_audit_spy() -> None:
    audit_calls.clear()

    async def spy(db: Any, user_id: int, event: str, project_id: Any = None, *, commit: bool = True, detail: str | None = None) -> None:
        audit_calls.append({"user_id": user_id, "event": event, "detail": detail, "commit": commit})

    ai_model_price_admin.audit_service.log_event = spy  # type: ignore[attr-defined]


def test_create_rejects_non_positive_prices():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB()
    for bad in ("0", "-1.5"):
        try:
            asyncio.run(
                ai_model_price_admin.create_price(
                    db, admin=admin, model_api_id="deepseek-v4-flash", display_name="Flash",
                    cached_input_price_usd_per_1m=bad, input_miss_price_usd_per_1m="1.00",
                    output_price_usd_per_1m="2.00",
                )
            )
            raise AssertionError("expected PriceValidationError")
        except PriceValidationError as exc:
            assert exc.code == "price_must_be_positive"
    assert db.commits == 0 and audit_calls == []


def test_create_rejects_prices_over_sanity_cap():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB()
    try:
        asyncio.run(
            ai_model_price_admin.create_price(
                db, admin=admin, model_api_id="deepseek-v4-flash", display_name="Flash",
                cached_input_price_usd_per_1m="60.00", input_miss_price_usd_per_1m="1.00",
                output_price_usd_per_1m="2.00",
            )
        )
        raise AssertionError("expected PriceValidationError")
    except PriceValidationError as exc:
        assert exc.code == "price_exceeds_sanity_cap"
    assert db.commits == 0


def test_create_rejects_more_than_six_decimals():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB()
    try:
        asyncio.run(
            ai_model_price_admin.create_price(
                db, admin=admin, model_api_id="deepseek-v4-flash", display_name="Flash",
                cached_input_price_usd_per_1m="0.1234567", input_miss_price_usd_per_1m="1.00",
                output_price_usd_per_1m="2.00",
            )
        )
        raise AssertionError("expected PriceValidationError")
    except PriceValidationError as exc:
        assert exc.code == "invalid_price"
    assert db.commits == 0


def test_create_rejects_invalid_model_api_id():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB()
    try:
        asyncio.run(
            ai_model_price_admin.create_price(
                db, admin=admin, model_api_id="bad model id!", display_name="Flash",
                cached_input_price_usd_per_1m="0.10", input_miss_price_usd_per_1m="1.00",
                output_price_usd_per_1m="2.00",
            )
        )
        raise AssertionError("expected PriceValidationError")
    except PriceValidationError as exc:
        assert exc.code == "invalid_model_api_id"
    assert db.commits == 0


def test_create_success_writes_history_and_audit():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB(exec_results=[None])
    result = asyncio.run(
        ai_model_price_admin.create_price(
            db, admin=admin, model_api_id="DeepSeek-V4-Flash", display_name="DeepSeek V4.1 Flash",
            cached_input_price_usd_per_1m="0.10", input_miss_price_usd_per_1m="1.00",
            output_price_usd_per_1m="2.00",
        )
    )
    assert result["ok"] is True
    price = db.added[0]
    assert price.model_api_id == "DeepSeek-V4-Flash"
    assert price.cached_input_price_micros == 100_000
    assert price.input_miss_price_micros == 1_000_000
    assert price.output_price_micros == 2_000_000
    history = db.added[1]
    assert history.change_type == "created"
    assert history.version == 1
    assert db.commits == 1
    assert audit_calls[0]["event"] == "admin_ai_price_created"
    assert "model=DeepSeek-V4-Flash" in audit_calls[0]["detail"]


def test_update_version_conflict_does_not_write():
    install_audit_spy()
    admin = make_user(1)
    target = make_price(5, version=3)
    db = FakeDB(target)

    class ZeroRowResult(FakeResult):
        def __init__(self) -> None:
            super().__init__(None, rowcount=0)

    async def execute(_q: Any) -> FakeResult:
        return ZeroRowResult()

    db.execute = execute  # type: ignore[assignment]
    result = asyncio.run(
        ai_model_price_admin.update_price(
            db, admin=admin, price_id=5, expected_version=2,
            output_price_usd_per_1m="2.50",
        )
    )
    assert result == {"ok": False, "code": "version_conflict"}
    assert db.commits == 0
    assert target.output_price_micros == 2_000_000
    assert audit_calls == []


def test_update_success_bumps_version_and_writes_history():
    install_audit_spy()
    admin = make_user(1)
    target = make_price(5, version=2)
    db = FakeDB(target)
    result = asyncio.run(
        ai_model_price_admin.update_price(
            db, admin=admin, price_id=5, expected_version=2,
            input_miss_price_usd_per_1m="1.20", is_active=False,
        )
    )
    assert result == {"ok": True, "code": "deactivated"}
    assert db.added[0].change_type == "deactivated"
    assert db.added[0].version == 3
    assert db.commits == 1
    assert audit_calls[0]["event"] == "admin_ai_price_updated"


def test_update_not_found():
    install_audit_spy()
    admin = make_user(1)
    db = FakeDB(None)
    result = asyncio.run(
        ai_model_price_admin.update_price(
            db, admin=admin, price_id=999, expected_version=1,
            output_price_usd_per_1m="2.00",
        )
    )
    assert result == {"ok": False, "code": "not_found"}
    assert db.commits == 0
