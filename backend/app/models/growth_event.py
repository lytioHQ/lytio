from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, String, func

from app.core.database import Base


class GrowthEvent(Base):
    __tablename__ = "growth_events"

    id = Column(Integer, primary_key=True, index=True)
    client_event_id = Column(String(100), nullable=False, unique=True, index=True)
    event_name = Column(String(60), nullable=False, index=True)
    source = Column(String(120), nullable=True, index=True)
    campaign = Column(String(120), nullable=True, index=True)
    content = Column(String(120), nullable=True)
    referrer = Column(String(800), nullable=True)
    landing_page = Column(String(800), nullable=True)
    session_id = Column(String(80), nullable=True, index=True)
    anonymous_id = Column(String(80), nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    project_id = Column(Integer, nullable=True, index=True)
    is_test = Column(Boolean, nullable=False, default=False, index=True)
    properties = Column(JSON, nullable=False, default=dict)
    occurred_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
