"""Fail-closed AI spend policy tests using local test doubles only."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.ai_spend import (
    AiSpendDenied,
    AiSpendGuard,
    AiSpendReservation,
    load_policy,
)


class FakeResult:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value


class FakeSession:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []
        self.bind = None
        self.added: list[Any] = []
        self.commits = 0
        self.rolled_back = 0

    async def execute(self, _query: Any) -> FakeResult:
        return FakeResult(self.values.pop(0) if self.values else 0)

    def add(self, item: Any) -> None:
        self.added.append(item)

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rolled_back += 1

    async def refresh(self, _item: Any) -> None:
        return None


class CompleteFailureSession(FakeSession):
    def __init__(self, event: Any) -> None:
        super().__init__()
        self.event = event
        self.commit_failures = 1
        self.gets = 0

    async def get(self, _model: Any, _event_id: int) -> Any:
        self.gets += 1
        return self.event

    async def commit(self) -> None:
        if self.commit_failures:
            self.commit_failures -= 1
            raise RuntimeError("forced complete failure")
        self.commits += 1


def test_ai_defaults_fail_closed():
    policy = load_policy(env={})
    assert policy.ai_enabled is False
    assert policy.user_request_limit > 0
    assert policy.user_token_limit > 0
    assert policy.global_request_limit > 0
    assert policy.global_token_limit > 0


def test_invalid_ai_enabled_fails_closed():
    assert load_policy(env={"AI_ENABLED": "maybe"}).ai_enabled is False


def test_kill_switch_rejects_without_provider_call():
    session = FakeSession()
    guard = AiSpendGuard(session, load_policy(env={}))
    with raise_denied() as catcher:
        asyncio.run(
            guard.authorize(
                user_id=1,
                model="deepseek-v4-pro",
                request_kind="test",
                reserved_tokens=100,
            )
        )
    assert catcher.reason == "ai_disabled"
    assert len(session.added) == 1


def test_usage_metadata_without_tokens_is_not_fabricated():
    assert AiSpendGuard.usage_from_metadata(None) == (None, None)
    assert AiSpendGuard.usage_from_metadata({"prompt_tokens": 0}) == (None, None)
    assert AiSpendGuard.usage_from_metadata(
        {"prompt_tokens": 3, "completion_tokens": 5}
    ) == (3, 5)


def test_global_cost_budget_requires_model_price():
    policy = load_policy(
        env={
            "AI_ENABLED": "true",
            "AI_GLOBAL_BUDGET_USD": "1.00",
            "AI_MODEL_PRICES_USD_PER_1M_TOKENS": "{}",
        }
    )
    session = FakeSession([0] * 10)
    guard = AiSpendGuard(session, policy)
    with raise_denied() as catcher:
        asyncio.run(
            guard.authorize(
                user_id=1,
                model="deepseek-v4-pro",
                request_kind="test",
                reserved_tokens=100,
            )
        )
    assert catcher.reason == "budget_pricing_unavailable"


def test_user_token_budget_fails_closed_at_boundary():
    policy = load_policy(
        env={
            "AI_ENABLED": "true",
            "AI_USER_TOKEN_LIMIT": "1000",
            "AI_GLOBAL_TOKEN_LIMIT": "1000",
        }
    )
    session = FakeSession([0] * 10)
    guard = AiSpendGuard(session, policy)

    async def usage(*, user_id: int | None, cutoff: Any, model: str | None = None):
        return 0, 990, 0

    guard._window_usage = usage  # type: ignore[method-assign]
    with raise_denied() as catcher:
        asyncio.run(
            guard.authorize(
                user_id=1,
                model="deepseek-v4-pro",
                request_kind="test",
                reserved_tokens=11,
            )
        )
    assert catcher.reason == "user_token_budget"


def raise_denied():
    class Catcher:
        reason: str | None = None

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            if exc_type is not AiSpendDenied:
                return False
            assert exc is not None
            self.reason = exc.reason
            return True

    return Catcher()


def test_complete_failure_marks_reservation_failed_without_double_settlement():
    event = SimpleNamespace(
        id=1,
        user_id=1,
        model="deepseek-v4-pro",
        status="reserved",
        prompt_tokens=None,
        completion_tokens=None,
        total_tokens=None,
        usage_missing=False,
        estimated_cost_micros=None,
        completed_at=None,
        updated_at=None,
    )
    session = CompleteFailureSession(event)
    guard = AiSpendGuard(session, load_policy(env={}))
    reservation = AiSpendReservation(
        event_id=1,
        user_id=1,
        model="deepseek-v4-pro",
        request_kind="test",
        reserved_total_tokens=2048,
    )

    asyncio.run(
        guard.complete(
            reservation,
            metadata={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        )
    )

    assert event.status == "failed"
    assert session.rolled_back == 1
    assert session.commits == 1
    assert session.gets == 2
