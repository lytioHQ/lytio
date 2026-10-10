from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, String, Text, func

from app.core.database import Base


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(String(30), nullable=False, index=True)
    desc = Column("description", Text, nullable=False)
    page = Column(String(800), nullable=True)
    project_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    user_email = Column(String(255), nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    priority = Column(String(5), nullable=False, default="P2", index=True)
    labels = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

