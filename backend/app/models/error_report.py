from sqlalchemy import Column, DateTime, Integer, String, Text, func

from app.core.database import Base


class ErrorReport(Base):
    __tablename__ = "error_reports"

    id = Column(Integer, primary_key=True, index=True)
    fingerprint = Column(String(64), nullable=False, unique=True, index=True)
    category = Column(String(20), nullable=False, index=True)
    message = Column(String(500), nullable=False)
    route = Column(String(800), nullable=True)
    user_id = Column(Integer, nullable=True, index=True)
    user_agent_hash = Column(String(64), nullable=True)
    occurrence_count = Column(Integer, nullable=False, default=1)
    occurred_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
