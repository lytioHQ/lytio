from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, func

from app.core.database import Base
from app.models.user import User  # noqa: F401  registers the users FK target


class AiModelPriceHistory(Base):
    """Immutable audit trail of every create/update/deactivate on prices."""

    __tablename__ = "ai_model_price_history"

    id = Column(BigInteger, primary_key=True)
    price_id = Column(BigInteger, ForeignKey("ai_model_prices.id"), nullable=False, index=True)
    model_api_id = Column(String(120), nullable=False)
    display_name = Column(String(120), nullable=False)
    cached_input_price_micros = Column(BigInteger, nullable=False)
    input_miss_price_micros = Column(BigInteger, nullable=False)
    output_price_micros = Column(BigInteger, nullable=False)
    is_active = Column(Boolean, nullable=False)
    version = Column(Integer, nullable=False)
    change_type = Column(String(20), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
