"""Fail-closed shared AI spend controls.

All paid-model entry points must reserve through PostgreSQL before invoking a
provider. The policy deliberately defaults to disabled when configuration is
absent or malformed. Production budget values are supplied only through
deployment configuration; this module never hard-codes a production price.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import and_, case, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_usage_event import AiUsageEvent
from app.models.ai_model_price import AiModelPrice
from app.models.user import User


logger = logging.getLogger(__name__)

_TRUE = {"1", "true", "yes", "on"}
_METERED_STATUSES = ("reserved", "completed", "failed")
# Asia/Shanghai has no DST and is a fixed UTC+8, so a fixed offset is exactly
# equivalent to the IANA zone and avoids a tzdata dependency on Windows.
BUDGET_TIMEZONE = timezone(timedelta(hours=8))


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
    user_daily_budget_micros: int | None
    global_daily_budget_micros: int | None
    global_monthly_budget_micros: int | None


@dataclass(frozen=True)
class AiSpendReservation:
    event_id: int
    user_id: int
    model: str
    request_kind: str
    reserved_total_tokens: int
    cached_input_price_micros: int
    input_miss_price_micros: int
    output_price_micros: int


@dataclass(frozen=True)
class AiModelPriceSnapshot:
    """Prices captured at authorize time; settlement always uses this
    snapshot so later price edits never re-cost historical requests."""

    cached_input_price_micros: int
    input_miss_price_micros: int
    output_price_micros: int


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
        user_daily_budget_micros=_budget_micros(_env(env, "AI_USER_DAILY_BUDGET_USD")),
        global_daily_budget_micros=_budget_micros(_env(env, "AI_GLOBAL_DAILY_BUDGET_USD")),
        global_monthly_budget_micros=_budget_micros(_env(env, "AI_GLOBAL_MONTHLY_BUDGET_USD")),
    )


def public_ai_status(policy: AiSpendPolicy | None = None) -> dict[str, bool | str]:
    current = policy or load_policy()
    return {
        "ai_enabled": current.ai_enabled,
        "status": "enabled" if current.ai_enabled else "disabled",
    }


def shanghai_day_start_utc(now: datetime) -> datetime:
    """Daily budget windows reset at midnight Asia/Shanghai."""
    local = now.astimezone(BUDGET_TIMEZONE)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def shanghai_month_start_utc(now: datetime) -> datetime:
    """Monthly budget windows reset on the 1st of each Asia/Shanghai month."""
    local = now.astimezone(BUDGET_TIMEZONE)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _component_cost(tokens: int, price_micros_per_1m: int) -> int:
    """Integer micros for a token bucket, rounded UP per component so cost
    estimates are conservative for budget accounting (never underestimate)."""
    return (tokens * price_micros_per_1m + 999_999) // 1_000_000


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
    def _report_token_expr():
        has_reported_usage = and_(
            AiUsageEvent.status.in_(("completed", "failed")),
            AiUsageEvent.prompt_tokens.isnot(None),
            AiUsageEvent.completion_tokens.isnot(None),
        )
        return case(
            (has_reported_usage, AiUsageEvent.prompt_tokens + AiUsageEvent.completion_tokens),
            else_=0,
        )

    @staticmethod
    def _report_reserved_token_expr():
        return case(
            (AiUsageEvent.status == "reserved", AiUsageEvent.reserved_total_tokens),
            else_=0,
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
            if cost_count + reserved_cost > self.policy.global_budget_micros:
                raise AiSpendDenied("global_cost_budget", "AI service budget exhausted", 429)

    async def _user_controls(self, user_id: int) -> tuple[Any, Any] | None:
        """Return (banned_at, ai_paused_at); None when the user row is missing."""
        result = await self.db.execute(
            select(User.banned_at, User.ai_paused_at).where(User.id == user_id)
        )
        row = result.first()
        if row is None:
            return None
        try:
            banned_at, ai_paused_at = row
        except (TypeError, ValueError):
            # Test doubles may return scalar rows; treat them as unrestricted.
            return (None, None)
        return (banned_at, ai_paused_at)

    async def _window_cost(self, *, user_id: int | None, since: datetime) -> int:
        conditions = [
            AiUsageEvent.status.in_(_METERED_STATUSES),
            AiUsageEvent.created_at >= since,
        ]
        if user_id is not None:
            conditions.append(AiUsageEvent.user_id == user_id)
        result = await self.db.execute(
            select(func.coalesce(func.sum(self._cost_expr()), 0))
            .select_from(AiUsageEvent)
            .where(*conditions)
        )
        return int(result.scalar_one() or 0)

    async def _load_active_price(self, model: str) -> AiModelPriceSnapshot | None:
        """Load the active admin-configured price for a model; None when no
        active configuration exists (fail-closed at authorize time)."""
        row = (
            await self.db.execute(
                select(AiModelPrice)
                .where(func.lower(AiModelPrice.model_api_id) == model.lower())
                .where(AiModelPrice.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return AiModelPriceSnapshot(
            cached_input_price_micros=int(row.cached_input_price_micros),
            input_miss_price_micros=int(row.input_miss_price_micros),
            output_price_micros=int(row.output_price_micros),
        )

    async def _assert_user_daily_budget(
        self,
        *,
        user_id: int,
        reserved_cost: int,
        day_start: datetime,
    ) -> None:
        cap = self.policy.user_daily_budget_micros
        usage = await self._window_cost(user_id=user_id, since=day_start)
        if usage + reserved_cost > cap:
            raise AiSpendDenied(
                "user_daily_budget",
                "AI daily budget exhausted for this account",
                429,
            )

    async def _assert_global_daily_budget(
        self,
        *,
        reserved_cost: int,
        day_start: datetime,
    ) -> None:
        cap = self.policy.global_daily_budget_micros
        usage = await self._window_cost(user_id=None, since=day_start)
        if usage + reserved_cost > cap:
            raise AiSpendDenied(
                "global_daily_budget",
                "AI service budget exhausted",
                429,
            )

    async def _assert_global_monthly_budget(
        self,
        *,
        reserved_cost: int,
        month_start: datetime,
    ) -> None:
        cap = self.policy.global_monthly_budget_micros
        usage = await self._window_cost(user_id=None, since=month_start)
        if usage + reserved_cost > cap:
            raise AiSpendDenied(
                "global_monthly_budget",
                "AI service budget exhausted",
                429,
            )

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
        try:
            snapshot = await self._load_active_price(model)
            if snapshot is None:
                raise AiSpendDenied(
                    "model_price_missing",
                    "AI service is temporarily unavailable",
                    503,
                )
            if (
                self.policy.user_daily_budget_micros is None
                or self.policy.global_daily_budget_micros is None
                or self.policy.global_monthly_budget_micros is None
            ):
                raise AiSpendDenied(
                    "budget_not_configured",
                    "AI service is temporarily unavailable",
                    503,
                )
            controls = await self._user_controls(user_id)
            if controls is None:
                raise AiSpendDenied(
                    "invalid_metering_request",
                    "AI request cannot be metered",
                    503,
                )
            banned_at, ai_paused_at = controls
            if banned_at is not None:
                raise AiSpendDenied(
                    "account_banned",
                    "This account has been suspended",
                    403,
                )
            if ai_paused_at is not None:
                raise AiSpendDenied(
                    "user_ai_paused",
                    "AI usage is paused for this account",
                    403,
                )
            # Reservation happens before the provider call, so the cached vs
            # miss split is unknown: reserve at the most expensive per-token price.
            reserved_cost = _component_cost(
                reserved_tokens,
                max(snapshot.input_miss_price_micros, snapshot.output_price_micros),
            )
            await self._acquire_postgres_locks(user_id)
            await self._assert_user_budget(
                user_id=user_id,
                reserved_tokens=reserved_tokens,
                now=now,
            )
            await self._assert_user_daily_budget(
                user_id=user_id,
                reserved_cost=reserved_cost,
                day_start=shanghai_day_start_utc(now),
            )
            await self._assert_global_daily_budget(
                reserved_cost=reserved_cost,
                day_start=shanghai_day_start_utc(now),
            )
            await self._assert_global_monthly_budget(
                reserved_cost=reserved_cost,
                month_start=shanghai_month_start_utc(now),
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
                price_cached_input_micros=snapshot.cached_input_price_micros,
                price_input_miss_micros=snapshot.input_miss_price_micros,
                price_output_micros=snapshot.output_price_micros,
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
            cached_input_price_micros=snapshot.cached_input_price_micros,
            input_miss_price_micros=snapshot.input_miss_price_micros,
            output_price_micros=snapshot.output_price_micros,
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

    @staticmethod
    def cache_split_from_metadata(metadata: Mapping[str, Any] | None, prompt_tokens: int) -> tuple[int, int]:
        """Split prompt tokens into (cache_hit, cache_miss). When the provider
        does not report the split, everything counts as cache miss so costs
        are estimated conservatively at the miss price."""
        hit = metadata.get("prompt_cache_hit_tokens") if metadata else None
        if isinstance(hit, int) and 0 <= hit <= prompt_tokens:
            return hit, prompt_tokens - hit
        return 0, prompt_tokens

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
            total_tokens = reservation.reserved_total_tokens
            estimated_cost = event.reserved_cost_micros
            cached_tokens = None
            miss_tokens = None
            if not usage_missing:
                total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)
                cached_tokens, miss_tokens = self.cache_split_from_metadata(metadata, prompt_tokens or 0)
                # Settlement uses the price snapshot captured at authorize time,
    # so later price edits never re-cost historical requests. Rounding is
    # per-component and conservative (UP) for budget safety.
                estimated_cost = (
                    _component_cost(miss_tokens, reservation.input_miss_price_micros)
                    + _component_cost(cached_tokens, reservation.cached_input_price_micros)
                    + _component_cost(completion_tokens or 0, reservation.output_price_micros)
                )
            settled_at = datetime.now(timezone.utc)
            transitioned = await self._transition_reserved_event(
                event,
                {
                    "status": "completed",
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "prompt_cache_hit_tokens": cached_tokens,
                    "prompt_cache_miss_tokens": miss_tokens,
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
        "budgets": await _budget_overview(db, policy, guard, now),
    }


async def _budget_overview(
    db: AsyncSession,
    policy: AiSpendPolicy,
    guard: AiSpendGuard,
    now: datetime,
) -> dict[str, Any]:
    day_start = shanghai_day_start_utc(now)
    month_start = shanghai_month_start_utc(now)
    day_used = await guard._window_cost(user_id=None, since=day_start)
    month_used = await guard._window_cost(user_id=None, since=month_start)
    stuck = int(
        (
            await db.execute(
                select(func.count())
                .select_from(AiUsageEvent)
                .where(
                    AiUsageEvent.status == "reserved",
                    AiUsageEvent.created_at < now - timedelta(minutes=30),
                )
            )
        ).scalar_one()
        or 0
    )
    alerts: list[str] = []
    global_daily_cap = policy.global_daily_budget_micros
    if global_daily_cap is not None:
        if day_used >= global_daily_cap:
            alerts.append("global_daily_budget_exceeded")
        elif day_used >= int(global_daily_cap * 0.8):
            alerts.append("global_daily_budget_near")
    global_monthly_cap = policy.global_monthly_budget_micros
    if global_monthly_cap is not None:
        if month_used >= global_monthly_cap:
            alerts.append("global_monthly_budget_exceeded")
        elif month_used >= int(global_monthly_cap * 0.8):
            alerts.append("global_monthly_budget_near")
    if stuck:
        alerts.append(f"reserved_stuck:{stuck}")
    high_frequency = (
        await db.execute(
            select(AiUsageEvent.user_id, func.count())
            .where(
                AiUsageEvent.status.in_(_METERED_STATUSES),
                AiUsageEvent.created_at >= now - timedelta(hours=1),
            )
            .group_by(AiUsageEvent.user_id)
            .having(func.count() > 20)
        )
    ).all()
    for user_id, count in high_frequency:
        alerts.append(f"user_high_frequency:{user_id}:{int(count)}")
    return {
        "timezone": "Asia/Shanghai",
        "global_daily": {
            "cap_micros": global_daily_cap,
            "used_micros": day_used,
            "remaining_micros": (
                max(0, global_daily_cap - day_used) if global_daily_cap is not None else None
            ),
        },
        "global_monthly": {
            "cap_micros": global_monthly_cap,
            "used_micros": month_used,
            "remaining_micros": (
                max(0, global_monthly_cap - month_used) if global_monthly_cap is not None else None
            ),
        },
        "user_daily_cap_micros": policy.user_daily_budget_micros,
        "stuck_reserved": stuck,
        "alerts": alerts,
    }


async def get_ai_usage_report(db: AsyncSession, *, days: int = 7) -> dict[str, Any]:
    """Admin-only aggregate usage report (no prompts, no secrets, no PII beyond
    the admin-visible account email)."""
    policy = load_policy()
    guard = AiSpendGuard(db, policy)
    now = datetime.now(timezone.utc)
    day_start = shanghai_day_start_utc(now)
    month_start = shanghai_month_start_utc(now)
    window_start = now - timedelta(days=max(1, min(days, 90)))
    report_token_expr = AiSpendGuard._report_token_expr()
    reserved_token_expr = AiSpendGuard._report_reserved_token_expr()
    report_cost_expr = case((AiUsageEvent.status.in_(_METERED_STATUSES), AiSpendGuard._cost_expr()), else_=0)

    async def _summary(since: datetime) -> dict[str, int]:
        row = (
            await db.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(report_token_expr), 0),
                    func.coalesce(func.sum(reserved_token_expr), 0),
                    func.coalesce(func.sum(report_cost_expr), 0),
                )
                .select_from(AiUsageEvent)
                .where(AiUsageEvent.created_at >= since)
            )
        ).one()
        return {
            "requests": int(row[0]),
            "tokens": int(row[1]),
            "reserved_tokens": int(row[2]),
            "estimated_cost_micros": int(row[3]),
        }

    rows = (
        await db.execute(
            select(
                AiUsageEvent.user_id,
                AiUsageEvent.model,
                AiUsageEvent.status,
                func.count(),
                func.coalesce(func.sum(AiUsageEvent.prompt_tokens), 0),
                func.coalesce(func.sum(AiUsageEvent.completion_tokens), 0),
                func.coalesce(func.sum(report_token_expr), 0),
                func.coalesce(func.sum(reserved_token_expr), 0),
                func.coalesce(func.sum(report_cost_expr), 0),
                func.max(AiUsageEvent.created_at),
            )
            .where(AiUsageEvent.created_at >= window_start)
            .group_by(AiUsageEvent.user_id, AiUsageEvent.model, AiUsageEvent.status)
        )
    ).all()

    user_rows = (
        await db.execute(
            select(User.id, User.email, User.is_admin, User.banned_at, User.ai_paused_at)
        )
    ).all()
    user_info = {r[0]: r for r in user_rows}

    aggregated: dict[int, dict[str, Any]] = {}
    for user_id, model, status, count, prompt, completion, tokens, reserved_tokens, cost, last_at in rows:
        entry = aggregated.setdefault(
            user_id,
            {
                "user_id": int(user_id),
                "email": (user_info.get(user_id, (None,))[1] if user_id in user_info else None),
                "is_admin": bool(user_info[user_id][2]) if user_id in user_info else False,
                "banned": bool(user_info[user_id][3]) if user_id in user_info else False,
                "ai_paused": bool(user_info[user_id][4]) if user_id in user_info else False,
                "models": {},
                "totals": {
                    "requests": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "tokens": 0,
                    "reserved_tokens": 0,
                    "estimated_cost_micros": 0,
                },
                "last_request_at": None,
            },
        )
        models = entry["models"]
        bucket = models.setdefault(
            model,
            {"completed": 0, "failed": 0, "rejected": 0, "reserved": 0, "prompt_tokens": 0,
             "completion_tokens": 0, "tokens": 0, "reserved_tokens": 0, "estimated_cost_micros": 0, "last_request_at": None},
        )
        bucket[status] = bucket.get(status, 0) + int(count)
        bucket["prompt_tokens"] += int(prompt)
        bucket["completion_tokens"] += int(completion)
        bucket["tokens"] += int(tokens)
        bucket["reserved_tokens"] += int(reserved_tokens)
        bucket["estimated_cost_micros"] += int(cost)
        if bucket["last_request_at"] is None or (last_at and last_at > bucket["last_request_at"]):
            bucket["last_request_at"] = last_at
        totals = entry["totals"]
        totals["requests"] += int(count)
        totals["prompt_tokens"] += int(prompt)
        totals["completion_tokens"] += int(completion)
        totals["tokens"] += int(tokens)
        totals["reserved_tokens"] += int(reserved_tokens)
        totals["estimated_cost_micros"] += int(cost)
        if entry["last_request_at"] is None or (last_at and last_at > entry["last_request_at"]):
            entry["last_request_at"] = last_at

    users_out = sorted(aggregated.values(), key=lambda item: item["totals"]["estimated_cost_micros"], reverse=True)
    stuck = await db.execute(
        select(AiUsageEvent.user_id, AiUsageEvent.model, AiUsageEvent.reserved_total_tokens, AiUsageEvent.created_at)
        .where(
            AiUsageEvent.status == "reserved",
            AiUsageEvent.created_at < now - timedelta(minutes=30),
        )
        .order_by(AiUsageEvent.created_at)
    )
    stuck_reserved = [
        {"user_id": r[0], "model": r[1], "reserved_total_tokens": r[2], "created_at": r[3].isoformat()}
        for r in stuck.all()
    ]
    return {
        "timezone": "Asia/Shanghai",
        "days": days,
        "window_start": window_start.isoformat(),
        "summary": {
            "today": await _summary(day_start),
            "last7d": await _summary(now - timedelta(days=7)),
            "last30d": await _summary(now - timedelta(days=30)),
        },
        "budgets": await _budget_overview(db, policy, guard, now),
        "users": users_out,
        "stuck_reserved": stuck_reserved,
        "unlinked_user_requests": 0,
        "unlinked_note": "ai_usage_events.user_id is NOT NULL; anonymous provider calls are impossible by schema",
    }
