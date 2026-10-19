from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GrowthEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_event_id: str = Field(min_length=8, max_length=100)
    event_name: str = Field(min_length=3, max_length=60)
    source: str | None = Field(default=None, max_length=120)
    campaign: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=120)
    referrer: str | None = Field(default=None, max_length=800)
    landing_page: str | None = Field(default=None, max_length=800)
    session_id: str | None = Field(default=None, max_length=80)
    anonymous_id: str | None = Field(default=None, max_length=80)
    user_id: int | None = Field(default=None, ge=1)
    project_id: int | None = Field(default=None, ge=1)
    is_test: bool = False
    occurred_at: datetime | None = None
    properties: dict[str, Any] = Field(default_factory=dict)
