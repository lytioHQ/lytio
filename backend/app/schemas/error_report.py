from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["auth", "validation", "permission", "system", "network"]
    message: str = Field(min_length=1, max_length=1000)
    route: str | None = Field(default=None, max_length=800)
