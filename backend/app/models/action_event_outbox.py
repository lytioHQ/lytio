from sqlalchemy import JSON, BigInteger, Column, DateTime, Integer, String, Text, func

from app.core.database import Base


class ActionEventOutbox(Base):
    """Durable action-created event pending delivery to growth_events."""

    __tablename__ = "action_event_outbox"

    id = Column(BigInteger, primary_key=True)
    event_id = Column(String(100), nullable=False, unique=True, index=True)
    action_id = Column(Integer, nullable=False, index=True)
    project_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default="pending", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    processed_at = Column(DateTime(timezone=True), nullable=True)
