from sqlalchemy import JSON, Column, DateTime, Integer, String, Text, func

from app.core.database import Base


class ReleaseRecord(Base):
    __tablename__ = "release_records"

    id = Column(Integer, primary_key=True, index=True)
    version = Column(String(60), nullable=False, unique=True, index=True)
    title = Column(String(120), nullable=False)
    notes = Column(Text, nullable=True)
    environment = Column(String(20), nullable=False, default="local", index=True)
    status = Column(String(20), nullable=False, default="draft", index=True)
    verification_status = Column(String(30), nullable=False, default="not_verified", index=True)
    feedback_ids = Column(JSON, nullable=False, default=list)
    change_summary = Column(Text, nullable=True)
    released_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
