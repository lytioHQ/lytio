"""Admin-only AI model price configuration endpoints (fixed zh console)."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.user import User
from app.services.ai_model_price_admin import (
    PriceValidationError,
    create_price,
    get_history,
    list_prices,
    update_price,
)


router = APIRouter(prefix="/api/admin/ai-model-prices", tags=["ai_prices_admin"])

_USD_PER_1M = Field(gt=Decimal("0"), le=Decimal("50"), description="USD / 1M tokens")


class AiModelPriceCreateRequest(BaseModel):
    model_api_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    display_name: str = Field(min_length=1, max_length=120)
    cached_input_price_usd_per_1m: Decimal = _USD_PER_1M
    input_miss_price_usd_per_1m: Decimal = _USD_PER_1M
    output_price_usd_per_1m: Decimal = _USD_PER_1M


class AiModelPriceUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    cached_input_price_usd_per_1m: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("50"))
    input_miss_price_usd_per_1m: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("50"))
    output_price_usd_per_1m: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("50"))
    is_active: bool | None = None
    reason: str = Field(default="", max_length=180)
    expected_version: int = Field(gt=0)


def _raise_for_service_result(result: dict) -> None:
    code = result.get("code")
    if result.get("ok"):
        return
    if code == "not_found":
        raise HTTPException(status_code=404, detail="not_found")
    if code in {"version_conflict", "duplicate_model_api_id", "last_admin_protected"}:
        raise HTTPException(status_code=409, detail=code)
    raise HTTPException(status_code=400, detail=code)


@router.get("")
async def list_model_prices(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    return {"prices": await list_prices(db)}


@router.get("/history")
async def price_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    return {"history": await get_history(db, limit=limit)}


@router.post("")
async def create_model_price(
    payload: AiModelPriceCreateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        result = await create_price(
            db,
            admin=admin,
            model_api_id=payload.model_api_id,
            display_name=payload.display_name,
            cached_input_price_usd_per_1m=payload.cached_input_price_usd_per_1m,
            input_miss_price_usd_per_1m=payload.input_miss_price_usd_per_1m,
            output_price_usd_per_1m=payload.output_price_usd_per_1m,
        )
    except PriceValidationError as exc:
        raise HTTPException(status_code=400, detail=exc.code) from exc
    _raise_for_service_result(result)
    return result


@router.patch("/{price_id}")
async def update_model_price(
    price_id: int,
    payload: AiModelPriceUpdateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        result = await update_price(
            db,
            admin=admin,
            price_id=price_id,
            expected_version=payload.expected_version,
            display_name=payload.display_name,
            cached_input_price_usd_per_1m=payload.cached_input_price_usd_per_1m,
            input_miss_price_usd_per_1m=payload.input_miss_price_usd_per_1m,
            output_price_usd_per_1m=payload.output_price_usd_per_1m,
            is_active=payload.is_active,
            reason=payload.reason,
        )
    except PriceValidationError as exc:
        raise HTTPException(status_code=400, detail=exc.code) from exc
    _raise_for_service_result(result)
    return result
