from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, func, text

from app.core.database import Base
from app.models.user import User  # noqa: F401  registers the users FK target


class AiModelPrice(Base):
    """Admin-editable per-model price configuration (USD / 1M tokens as
    integer micros). Prices drive cost estimation and budget metering only;
    they never influence model routing."""

    __tablename__ = "ai_model_prices"

    id = Column(BigInteger, primary_key=True)
    model_api_id = Column(String(120), nullable=False)
    display_name = Column(String(120), nullable=False)
    cached_input_price_micros = Column(BigInteger, nullable=False)
    input_miss_price_micros = Column(BigInteger, nullable=False)
    output_price_micros = Column(BigInteger, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    __table_args__ = (
        Index("uq_ai_model_prices_active_api_id", "model_api_id", unique=True,
              postgresql_where=text("is_active")),
        Index("ix_ai_model_prices_active", "is_active"),
    )
