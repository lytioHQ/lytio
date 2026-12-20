from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, func

from app.core.database import Base
from app.models.user import User  # noqa: F401  registers the users FK target


class AiUsageEvent(Base):
    """Shared provider-usage record and reservation used by AI spend controls.

    ``reserved_total_tokens`` is deliberately consumed until the provider call
    reaches a terminal state. This prevents concurrent callers from passing a
    request/token boundary while the first request is still in flight.
    """

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        Index("ix_ai_usage_events_created_at", "created_at"),
        Index("ix_ai_usage_events_user_created", "user_id", "created_at"),
        Index("ix_ai_usage_events_model_created", "model", "created_at"),
    )

    id = Column(BigInteger, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    model = Column(String(120), nullable=False, index=True)
    request_kind = Column(String(50), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="reserved", index=True)
    reserved_total_tokens = Column(Integer, nullable=False)
    price_cached_input_micros = Column(BigInteger, nullable=False, default=0)
    price_input_miss_micros = Column(BigInteger, nullable=False, default=0)
    price_output_micros = Column(BigInteger, nullable=False, default=0)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    prompt_cache_hit_tokens = Column(Integer, nullable=True)
    prompt_cache_miss_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    usage_missing = Column(Boolean, nullable=False, default=False)
    reserved_cost_micros = Column(Integer, nullable=False, default=0)
    estimated_cost_micros = Column(Integer, nullable=True)
    actual_cost_micros = Column(Integer, nullable=True)
    rejection_reason = Column(String(80), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
