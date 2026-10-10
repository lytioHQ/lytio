from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1, max_length=30)
    desc: str = Field(min_length=1, max_length=4000)
    page: str | None = Field(default=None, max_length=800)
    project_id: int | None = Field(default=None, ge=1)
    priority: str | None = Field(default=None, pattern=r"^P[0-3]$")
    labels: list[str] | None = Field(default=None, max_length=8)


class FeedbackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(default=None, pattern=r"^(pending|processing|done)$")
    priority: str | None = Field(default=None, pattern=r"^P[0-3]$")
    labels: list[str] | None = Field(default=None, max_length=8)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    desc: str
    page: str | None
    project_id: int | None
    user_id: int | None
    user_email: str | None
    status: str
    priority: str
    labels: list[str]
    created_at: datetime | None
    updated_at: datetime | None

