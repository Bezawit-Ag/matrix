from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class ReportGenerateRequest(BaseModel):
    version_ref: str | None = Field(default=None, min_length=1, max_length=255)
    compare_to_version: str | None = Field(default=None, min_length=1, max_length=255)
    title: str | None = Field(default=None, max_length=300)
    format: Literal["json", "markdown"] = "json"


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repository_id: str
    title: str
    version_ref: str
    compare_to_version: str | None = None
    format: str
    content_json: dict[str, Any]
    content_markdown: str | None = None
    created_at: datetime
