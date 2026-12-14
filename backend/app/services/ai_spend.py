"""Fail-closed shared AI spend controls.

All paid-model entry points must reserve through PostgreSQL before invoking a
provider. The policy deliberately defaults to disabled when configuration is
absent or malformed. Production budget values are supplied only through
deployment configuration; this module never hard-codes a production price.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import case, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_usage_event import AiUsageEvent


logger = logging.getLogger(__name__)

_TRUE = {"1", "true", "yes", "on"}
_METERED_STATUSES = ("reserved", "completed", "failed")


@dataclass(frozen=True)
class AiSpendPolicy:
    ai_enabled: bool
    user_request_limit: int
    user_request_window_seconds: int
    user_token_limit: int
    user_concurrent_limit: int
    global_request_limit: int
    global_request_window_seconds: int
    global_token_limit: int
    global_budget_micros: int | None
    model_prices_micros_per_1m: Mapping[str, int]


@dataclass(frozen=True)
class AiSpendReservation:
    event_id: int
    user_id: int
    model: str
    request_kind: str
    reserved_total_tokens: int


class AiSpendDenied(Exception):
    """A safe denial that must stop the provider call."""

    def __init__(self, reason: str, detail: str, status_code: int = 403) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail
        self.status_code = status_code


def _env(mapping: Mapping[str, str] | None, name: str) -> str | None:
    source = os.environ if mapping is None else mapping
    value = source.get(name)
    return value if value is None else value.strip()


def _enabled(value: str | None) -> bool:
    if value is None:
        return False
    cleaned = value.strip().lower()
    if cleaned in _TRUE:
        return True
    if cleaned in {"0", "false", "no", "off"}:
        return False
    return False


def _limit(value: str | None, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _budget_micros(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        amount = float(value)
    except ValueError:
        return 0
    if amount < 0:
        return 0
    return int(amount * 1_000_000)


def _model_prices(value: str | None) -> dict[str, int]:
    if not value:
        return {}
    try:
        raw = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    prices: dict[str, int] = {}
    for model, price in raw.items():
        try:
            amount = float(price)
        except (TypeError, ValueError):
            continue
        if amount < 0:
            continue
        prices[str(model).strip().lower()] = int(amount * 1_000_000)
    return prices


def load_policy(env: Mapping[str, str] | None = None) -> AiSpendPolicy:
    return AiSpendPolicy(
        ai_enabled=_enabled(_env(env, "AI_ENABLED")),
        user_request_limit=_limit(_env(env, "AI_USER_REQUEST_LIMIT"), 10),
        user_request_window_seconds=_limit(
            _env(env, "AI_USER_REQUEST_WINDOW_SECONDS"), 3600
        ),
        user_token_limit=_limit(_env(env, "AI_USER_TOKEN_LIMIT"), 120_000),
        user_concurrent_limit=_limit(_env(env, "AI_USER_CONCURRENT_LIMIT"), 2),
        global_request_limit=_limit(_env(env, "AI_GLOBAL_REQUEST_LIMIT"), 500),
        global_request_window_seconds=_limit(
            _env(env, "AI_GLOBAL_REQUEST_WINDOW_SECONDS"), 3600
        ),
        global_token_limit=_limit(_env(env, "AI_GLOBAL_TOKEN_LIMIT"), 2_000_000),
        global_budget_micros=_budget_micros(_env(env, "AI_GLOBAL_BUDGET_USD")),
        model_prices_micros_per_1m=_model_prices(
            _env(env, "AI_MODEL_PRICES_USD_PER_1M_TOKENS")
        ),
    )


def public_ai_status(policy: AiSpendPolicy | None = None) -> dict[str, bool | str]:
    current = policy or load_policy()
    return {
        "ai_enabled": current.ai_enabled,
        "status": "enabled" if current.ai_enabled else "disabled",
    }


def _cost_micros(price: int | None, tokens: int) -> int | None:
    if price is None:
        return None
    return int((tokens / 1_000_000) * price)


class AiSpendGuard:
    """Reserve and reconcile paid-model usage in the shared metering table."""

    def __init__(self, db: AsyncSession, policy: AiSpendPolicy | None = None) -> None:
        self.db = db
        self.policy = policy or load_policy()

    async def _acquire_postgres_locks(self, user_id: int) -> None:
        if self.db.bind is not None and self.db.bind.dialect.name != "postgresql":
            return
        await self.db.execute(
            select(text("pg_advisory_xact_lock(hashtext(:key))")).params(
                key=f"lytio-ai-user:{user_id}"
            )
        )
        await self.db.execute(
            select(text("pg_advisory_xact_lock(hashtext(:key))")).params(
                key="lytio-ai-global"
            )
        )

    async def _record_rejection(
        self,
        *,
        user_id: int | None,
        model: str,
        request_kind: str,
        reason: str,
        reserved_tokens: int = 0,
    ) -> None:
        if user_id is None:
            logger.warning(
                "ai_spend_rejected",
                extra={"event": "ai_spend", "reason": reason, "user_id": None},
            )
            return
        event = AiUsageEvent(
            user_id=user_id,
            model=model,
            request_kind=request_kind,
            status="rejected",
            reserved_total_tokens=reserved_tokens,
            usage_missing=False,
            rejection_reason=reason,
        )
        try:
            self.db.add(event)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            logger.warning(
                "ai_spend_rejection_record_failed",
                extra={"event": "ai_spend", "reason": reason, "user_id": user_id},
                exc_info=True,
            )

    @staticmethod
    def _token_expr():
        return case(
            (AiUsageEvent.total_tokens.isnot(None), AiUsageEvent.total_tokens),
            else_=AiUsageEvent.reserved_total_tokens,
        )

    @staticmethod
    def _cost_expr():
        # Completed requests settle at their actual/estimated cost. If usage
        # was missing, complete() keeps the conservative reservation cost.
        return case(
            (AiUsageEvent.estimated_cost_micros.isnot(None), AiUsageEvent.estimated_cost_micros),
            else_=AiUsageEvent.reserved_cost_micros,
        )

    @staticmethod
    def _cutoff(now: datetime, window_seconds: int) -> datetime:
        return now - timedelta(seconds=max(1, window_seconds))

    async def _window_usage(
        self, *, user_id: int | None, cutoff: datetime, model: str | None = None
    ) -> tuple[int, int, int]:
        conditions = [
            AiUsageEvent.status.in_(_METERED_STATUSES),
            AiUsageEvent.created_at >= cutoff,
        ]
        if user_id is not None:
            conditions.append(AiUsageEvent.user_id == user_id)
        if model is not None:
            conditions.append(func.lower(AiUsageEvent.model) == model.lower())
        token_expr = self._token_expr()
        count_result = await self.db.execute(
            select(func.count()).select_from(AiUsageEvent).where(*conditions)
        )
        token_result = await self.db.execute(
            select(func.coalesce(func.sum(token_expr), 0))
            .select_from(AiUsageEvent)
            .where(*conditions)
        )
        cost_result = await self.db.execute(
            select(func.coalesce(func.sum(self._cost_expr()), 0))
            .select_from(AiUsageEvent)
            .where(*conditions)
        )
        return (
            int(count_result.scalar_one() or 0),
            int(token_result.scalar_one() or 0),
            int(cost_result.scalar_one() or 0),
        )

    async def _assert_user_budget(
        self,
        *,
        user_id: int,
        reserved_tokens: int,
        now: datetime,
    ) -> None:
        cutoff = self._cutoff(now, self.policy.user_request_window_seconds)
        request_count, token_count, _ = await self._window_usage(
            user_id=user_id, cutoff=cutoff
        )
        if request_count >= self.policy.user_request_limit:
            raise AiSpendDenied("user_request_budget", "AI request budget exhausted", 429)
        if token_count + reserved_tokens > self.policy.user_token_limit:
            raise AiSpendDenied("user_token_budget", "AI token budget exhausted", 429)
        if self.policy.user_concurrent_limit <= 0:
            raise AiSpendDenied("user_concurrency", "AI request budget exhausted", 429)
        concurrent_result = await self.db.execute(
            select(func.count())
            .select_from(AiUsageEvent)
            .where(
                AiUsageEvent.user_id == user_id,
                AiUsageEvent.status == "reserved",
                AiUsageEvent.created_at
                >= self._cutoff(now, max(self.policy.user_request_window_seconds, 3600)),
            )
        )
        if int(concurrent_result.scalar_one() or 0) >= self.policy.user_concurrent_limit:
            raise AiSpendDenied("user_concurrency", "AI request budget exhausted", 429)

    async def _assert_global_budget(
        self,
        *,
        model: str,
        reserved_tokens: int,
        reserved_cost: int,
        now: datetime,
    ) -> None:
        cutoff = self._cutoff(now, self.policy.global_request_window_seconds)
        request_count, token_count, cost_count = await self._window_usage(
            user_id=None, cutoff=cutoff
        )
        if request_count >= self.policy.global_request_limit:
            raise AiSpendDenied("global_request_budget", "AI service budget exhausted", 429)
        if token_count + reserved_tokens > self.policy.global_token_limit:
            raise AiSpendDenied("global_token_budget", "AI service budget exhausted", 429)
        if self.policy.global_budget_micros is not None:
            price = self.policy.model_prices_micros_per_1m.get(model.lower())
            if price is None:
                raise AiSpendDenied(
                    "budget_pricing_unavailable",
                    "AI service is temporarily unavailable",
                    503,
                )
            if cost_count + reserved_cost > self.policy.global_budget_micros:
                raise AiSpendDenied("global_cost_budget", "AI service budget exhausted", 429)

    async def authorize(
        self,
        *,
        user_id: int,
        model: str,
        request_kind: str,
        reserved_tokens: int,
    ) -> AiSpendReservation:
        model = model.strip()
        request_kind = request_kind.strip()
        if not self.policy.ai_enabled:
            await self._record_rejection(
                user_id=user_id,
                model=model,
                request_kind=request_kind,
                reason="ai_disabled",
            )
            raise AiSpendDenied("ai_disabled", "AI is currently disabled")
        if user_id <= 0 or not model or not request_kind or reserved_tokens <= 0:
            await self._record_rejection(
                user_id=user_id,
                model=model,
                request_kind=request_kind,
                reason="invalid_metering_request",
            )
            raise AiSpendDenied("invalid_metering_request", "AI request cannot be metered", 503)

        now = datetime.now(timezone.utc)
        price = self.policy.model_prices_micros_per_1m.get(model.lower())
        reserved_cost = _cost_micros(price, reserved_tokens) or 0
        try:
            await self._acquire_postgres_locks(user_id)
            await self._assert_user_budget(
                user_id=user_id,
                reserved_tokens=reserved_tokens,
                now=now,
            )
            await self._assert_global_budget(
                model=model,
                reserved_tokens=reserved_tokens,
                reserved_cost=reserved_cost,
                now=now,
            )
            event = AiUsageEvent(
                user_id=user_id,
                model=model,
                request_kind=request_kind,
                status="reserved",
                reserved_total_tokens=reserved_tokens,
                usage_missing=False,
                reserved_cost_micros=reserved_cost,
            )
            self.db.add(event)
            await self.db.commit()
            await self.db.refresh(event)
        except AiSpendDenied as exc:
            await self._record_rejection(
                user_id=user_id,
                model=model,
                request_kind=request_kind,
                reason=exc.reason,
                reserved_tokens=reserved_tokens,
            )
            raise
        except Exception as exc:
            await self.db.rollback()
            logger.warning(
                "ai_spend_metering_unavailable",
                extra={"event": "ai_spend", "user_id": user_id, "reason": "metering_unavailable"},
                exc_info=exc,
            )
            await self._record_rejection(
                user_id=user_id,
                model=model,
                request_kind=request_kind,
                reason="metering_unavailable",
            )
            raise AiSpendDenied(
                "metering_unavailable",
                "AI service is temporarily unavailable",
                503,
            ) from exc

        return AiSpendReservation(
            event_id=int(event.id),
            user_id=user_id,
            model=model,
            request_kind=request_kind,
            reserved_total_tokens=reserved_tokens,
        )

    @staticmethod
    def usage_from_metadata(metadata: Mapping[str, Any] | None) -> tuple[int | None, int | None]:
        if not metadata:
            return None, None
        prompt = metadata.get("prompt_tokens")
        completion = metadata.get("completion_tokens")
        if not isinstance(prompt, int) or not isinstance(completion, int) or prompt < 0 or completion < 0:
            return None, None
        total = metadata.get("total_tokens")
        if not isinstance(total, int) or total < 0:
            total = prompt + completion
        return prompt, completion

    async def complete(
        self,
        reservation: AiSpendReservation,
        *,
        metadata: Mapping[str, Any] | None,
    ) -> None:
        prompt_tokens, completion_tokens = self.usage_from_metadata(metadata)
        usage_missing = prompt_tokens is None or completion_tokens is None
        try:
            event = await self.db.get(AiUsageEvent, reservation.event_id)
            if event is None:
                logger.warning(
                    "ai_spend_reservation_missing",
                    extra={"event": "ai_spend", "user_id": reservation.user_id},
                )
                return
            price = self.policy.model_prices_micros_per_1m.get(reservation.model.lower())
            total_tokens = reservation.reserved_total_tokens
            estimated_cost = event.reserved_cost_micros
            if not usage_missing:
                total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)
                calculated_cost = _cost_micros(price, total_tokens)
                if calculated_cost is not None:
                    estimated_cost = calculated_cost
            settled_at = datetime.now(timezone.utc)
            transitioned = await self._transition_reserved_event(
                event,
                {
                    "status": "completed",
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "usage_missing": usage_missing,
                    "estimated_cost_micros": estimated_cost,
                    "completed_at": settled_at,
                    "updated_at": settled_at,
                },
            )
            if not transitioned:
                logger.info(
                    "ai_spend_settlement_skipped_not_reserved",
                    extra={"event": "ai_spend", "user_id": reservation.user_id},
                )
        except Exception:
            await self.db.rollback()
            logger.warning(
                "ai_spend_reconcile_failed",
                extra={"event": "ai_spend", "user_id": reservation.user_id},
                exc_info=True,
            )
            await self.fail(reservation)

    async def fail(self, reservation: AiSpendReservation) -> None:
        try:
            event = await self.db.get(AiUsageEvent, reservation.event_id)
            if event is None:
                return
            settled_at = datetime.now(timezone.utc)
            transitioned = await self._transition_reserved_event(
                event,
                {
                    "status": "failed",
                    "usage_missing": True,
                    "completed_at": settled_at,
                    "updated_at": settled_at,
                },
            )
            if not transitioned:
                logger.info(
                    "ai_spend_fail_skipped_not_reserved",
                    extra={"event": "ai_spend", "user_id": reservation.user_id},
                )
        except Exception:
            await self.db.rollback()
            logger.warning(
                "ai_spend_failure_reconcile_failed",
                extra={"event": "ai_spend", "user_id": reservation.user_id},
                exc_info=True,
            )

    async def _transition_reserved_event(
        self,
        event: AiUsageEvent,
        values: dict[str, Any],
    ) -> bool:
        """Atomically move a reservation out of the reserved state.

        The status predicate is the concurrency boundary. A competing caller
        that reaches this UPDATE after the first commit will match zero rows
        and therefore cannot overwrite a terminal state.
        """
        result = await self.db.execute(
            update(AiUsageEvent)
            .where(
                AiUsageEvent.id == event.id,
                AiUsageEvent.status == "reserved",
            )
            .values(**values)
        )
        transitioned = bool(result.rowcount == 1)
        if transitioned:
            await self.db.commit()
            await self.db.refresh(event)
        else:
            await self.db.rollback()
        return transitioned

    @staticmethod
    def default_reserved_tokens(max_tokens: int | None, default: int) -> int:
        if not isinstance(max_tokens, int) or max_tokens <= 0:
            return default
        return max_tokens


async def get_ai_spend_status(db: AsyncSession) -> dict[str, Any]:
    policy = load_policy()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=3600)
    guard = AiSpendGuard(db, policy)
    request_count, token_count, cost_count = await guard._window_usage(
        user_id=None, cutoff=cutoff
    )
    outcome_result = await db.execute(
        select(AiUsageEvent.status, func.count())
        .where(AiUsageEvent.created_at >= cutoff)
        .group_by(AiUsageEvent.status)
    )
    outcomes = {status: int(count) for status, count in outcome_result.all()}
    last_update_result = await db.execute(select(func.max(AiUsageEvent.updated_at)))
    missing_result = await db.execute(
        select(func.count())
        .select_from(AiUsageEvent)
        .where(AiUsageEvent.usage_missing.is_(True), AiUsageEvent.created_at >= cutoff)
    )
    return {
        "ai_enabled": policy.ai_enabled,
        "window": "1h",
        "metered_requests": request_count,
        "metered_tokens": token_count,
        "estimated_cost_micros": cost_count,
        "actual_cost_micros": None,
        "outcomes": outcomes,
        "usage_missing": int(missing_result.scalar_one() or 0),
        "last_meter_update_at": last_update_result.scalar_one(),
        "rejected_events": outcomes.get("rejected", 0),
    }
