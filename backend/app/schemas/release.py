from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReleaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=4000)
    environment: Literal["local", "staging", "production"] = "local"
    change_summary: str | None = Field(default=None, max_length=4000)
    feedback_ids: list[int] = Field(default_factory=list, max_length=100)


class ReleaseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "released", "archived"] | None = None
    verification_status: Literal["not_verified", "local_verified", "pre_release_verified", "production_verified"] | None = None
    environment: Literal["local", "staging", "production"] | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ReleaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: str
    title: str
    notes: str | None
    environment: str
    status: str
    verification_status: str
    feedback_ids: list[int]
    change_summary: str | None
    released_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None
