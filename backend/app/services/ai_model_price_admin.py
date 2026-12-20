"""Admin-managed AI model price CRUD.

Prices are stored as integer micros per 1M tokens (USD). They drive cost
estimation and budget metering only; they never change model routing.
Every mutation writes an immutable history row and an audit log entry.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_model_price import AiModelPrice
from app.models.ai_model_price_history import AiModelPriceHistory
from app.models.user import User
from app.services import audit_service

_MODEL_API_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,118}$")
_MAX_PRICE_USD_PER_1M = Decimal("50.00")
_MAX_REASON = 180


class PriceValidationError(Exception):
    """Safe validation failure surfaced to the admin as a 400."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _price_micros(value: Any) -> int:
    """USD / 1M tokens (Decimal) -> integer micros. Exact, > 0, sanity-capped."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise PriceValidationError("invalid_price", "价格格式无效，请输入数字。")
    if amount <= 0:
        raise PriceValidationError("price_must_be_positive", "价格必须大于 0，不允许免费模型。")
    if amount > _MAX_PRICE_USD_PER_1M:
        raise PriceValidationError("price_exceeds_sanity_cap", "单项价格不得超过 50 USD / 1M tokens。")
    scaled = amount * 1_000_000
    micros = int(scaled.to_integral_value())
    if Decimal(micros) / 1_000_000 != amount:
        raise PriceValidationError("invalid_price", "价格最多支持 6 位小数（USD / 1M tokens）。")
    return micros


def _validate_model_api_id(model_api_id: str) -> str:
    cleaned = (model_api_id or "").strip()
    if not cleaned or not _MODEL_API_ID_RE.fullmatch(cleaned):
        raise PriceValidationError("invalid_model_api_id", "模型 API 标识只能包含字母、数字、点、下划线和连字符。")
    return cleaned


def _validate_display_name(display_name: str) -> str:
    cleaned = (display_name or "").strip()
    if not cleaned or len(cleaned) > 120:
        raise PriceValidationError("invalid_display_name", "模型名称不能为空且不超过 120 字。")
    return cleaned


async def list_prices(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(AiModelPrice, User.email)
            .join(User, User.id == AiModelPrice.updated_by)
            .order_by(AiModelPrice.is_active.desc(), AiModelPrice.model_api_id)
        )
    ).all()
    return [
        {
            "id": price.id,
            "model_api_id": price.model_api_id,
            "display_name": price.display_name,
            "cached_input_price_micros": int(price.cached_input_price_micros),
            "input_miss_price_micros": int(price.input_miss_price_micros),
            "output_price_micros": int(price.output_price_micros),
            "is_active": bool(price.is_active),
            "version": int(price.version),
            "updated_at": price.updated_at.isoformat() if price.updated_at else None,
            "updated_by_email": email,
        }
        for price, email in rows
    ]


async def get_history(db: AsyncSession, *, limit: int = 50) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(AiModelPriceHistory, User.email)
            .join(User, User.id == AiModelPriceHistory.changed_by)
            .order_by(AiModelPriceHistory.changed_at.desc())
            .limit(max(1, min(limit, 200)))
        )
    ).all()
    return [
        {
            "model_api_id": row.model_api_id,
            "display_name": row.display_name,
            "cached_input_price_micros": int(row.cached_input_price_micros),
            "input_miss_price_micros": int(row.input_miss_price_micros),
            "output_price_micros": int(row.output_price_micros),
            "is_active": bool(row.is_active),
            "version": int(row.version),
            "change_type": row.change_type,
            "changed_by_email": email,
            "changed_at": row.changed_at.isoformat() if row.changed_at else None,
        }
        for row, email in rows
    ]


async def create_price(
    db: AsyncSession,
    *,
    admin: User,
    model_api_id: str,
    display_name: str,
    cached_input_price_usd_per_1m: Any,
    input_miss_price_usd_per_1m: Any,
    output_price_usd_per_1m: Any,
) -> dict[str, Any]:
    api_id = _validate_model_api_id(model_api_id)
    name = _validate_display_name(display_name)
    cached_micros = _price_micros(cached_input_price_usd_per_1m)
    miss_micros = _price_micros(input_miss_price_usd_per_1m)
    output_micros = _price_micros(output_price_usd_per_1m)

    duplicate = (
        await db.execute(
            select(AiModelPrice.id).where(
                AiModelPrice.model_api_id == api_id,
                AiModelPrice.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        return {"ok": False, "code": "duplicate_model_api_id"}

    price = AiModelPrice(
        model_api_id=api_id,
        display_name=name,
        cached_input_price_micros=cached_micros,
        input_miss_price_micros=miss_micros,
        output_price_micros=output_micros,
        is_active=True,
        version=1,
        updated_by=admin.id,
    )
    db.add(price)
    await db.flush()
    db.add(
        AiModelPriceHistory(
            price_id=price.id,
            model_api_id=api_id,
            display_name=name,
            cached_input_price_micros=cached_micros,
            input_miss_price_micros=miss_micros,
            output_price_micros=output_micros,
            is_active=True,
            version=1,
            change_type="created",
            changed_by=admin.id,
        )
    )
    await audit_service.log_event(
        db,
        admin.id,
        "admin_ai_price_created",
        detail=f"model={api_id};cached={cached_micros};miss={miss_micros};output={output_micros}",
        commit=False,
    )
    await db.commit()
    return {"ok": True, "price_id": price.id, "code": "created"}


async def update_price(
    db: AsyncSession,
    *,
    admin: User,
    price_id: int,
    expected_version: int,
    display_name: str | None = None,
    cached_input_price_usd_per_1m: Any = None,
    input_miss_price_usd_per_1m: Any = None,
    output_price_usd_per_1m: Any = None,
    is_active: bool | None = None,
    reason: str = "",
) -> dict[str, Any]:
    current = await db.get(AiModelPrice, price_id)
    if current is None:
        return {"ok": False, "code": "not_found"}

    values: dict[str, Any] = {}
    name = current.display_name
    if display_name is not None:
        name = _validate_display_name(display_name)
        values["display_name"] = name
    cached_micros = int(current.cached_input_price_micros)
    miss_micros = int(current.input_miss_price_micros)
    output_micros = int(current.output_price_micros)
    if cached_input_price_usd_per_1m is not None:
        cached_micros = _price_micros(cached_input_price_usd_per_1m)
        values["cached_input_price_micros"] = cached_micros
    if input_miss_price_usd_per_1m is not None:
        miss_micros = _price_micros(input_miss_price_usd_per_1m)
        values["input_miss_price_micros"] = miss_micros
    if output_price_usd_per_1m is not None:
        output_micros = _price_micros(output_price_usd_per_1m)
        values["output_price_micros"] = output_micros

    active = current.is_active if is_active is None else bool(is_active)
    if active != current.is_active:
        values["is_active"] = active
    change_type = "updated"
    if is_active is not None and active != current.is_active:
        change_type = "deactivated" if not active else "reactivated"

    # Atomic optimistic lock: a concurrent edit that already bumped the
    # version makes this UPDATE match zero rows instead of silently winning.
    result = await db.execute(
        AiModelPrice.__table__.update()
        .where(AiModelPrice.id == price_id, AiModelPrice.version == expected_version)
        .values(**values, version=expected_version + 1, updated_by=admin.id, updated_at=datetime.now(timezone.utc))
    )
    if result.rowcount != 1:
        return {"ok": False, "code": "version_conflict"}

    if active and change_type in {"updated", "reactivated"}:
        conflict = (
            await db.execute(
                select(AiModelPrice.id).where(
                    AiModelPrice.model_api_id == current.model_api_id,
                    AiModelPrice.is_active.is_(True),
                    AiModelPrice.id != price_id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            await db.rollback()
            return {"ok": False, "code": "duplicate_model_api_id"}

    db.add(
        AiModelPriceHistory(
            price_id=price_id,
            model_api_id=current.model_api_id,
            display_name=name,
            cached_input_price_micros=cached_micros,
            input_miss_price_micros=miss_micros,
            output_price_micros=output_micros,
            is_active=active,
            version=expected_version + 1,
            change_type=change_type,
            changed_by=admin.id,
        )
    )
    await audit_service.log_event(
        db,
        admin.id,
        "admin_ai_price_updated",
        detail=f"model={current.model_api_id};version={expected_version + 1};change={change_type};reason={reason[:180]}",
        commit=False,
    )
    await db.commit()
    return {"ok": True, "code": change_type}
