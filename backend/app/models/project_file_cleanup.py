from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    func,
)

from app.core.database import Base


class ProjectFileCleanupTask(Base):
    """Durable post-deletion workbook cleanup task.

    ``project_id`` intentionally has no FK: the task must survive the deleted
    Project row. The stored identifier is never an absolute filesystem path.
    """

    __tablename__ = "project_file_cleanup_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'failed', 'completed')",
            name="project_file_cleanup_tasks_status_check",
        ),
        Index(
            "uq_project_file_cleanup_task",
            "project_id",
            "owner_id",
            "saved_filename",
            unique=True,
        ),
        Index(
            "ix_project_file_cleanup_tasks_status_next_attempt",
            "status",
            "next_attempt_at",
        ),
        Index("ix_project_file_cleanup_tasks_owner", "owner_id"),
    )

    id = Column(BigInteger, primary_key=True)
    project_id = Column(Integer, nullable=False, index=True)
    owner_id = Column(Integer, nullable=False)
    saved_filename = Column(String(500), nullable=False)
    status = Column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    processed_at = Column(DateTime(timezone=True), nullable=True)
