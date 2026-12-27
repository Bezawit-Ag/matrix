from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class WrappedToolCatalogItem(BaseModel):
    tool_id: str
    name: str
    mode: str
    available: bool
    version: str
    capabilities: list[str]
    description: str
    scanner_cli_detected: bool | None = None
    java_runtime_detected: bool | None = None


class SonarQubeSyncRequest(BaseModel):
    base_url: str = Field(..., min_length=1, max_length=500)
    project_key: str = Field(..., min_length=1, max_length=255)
    token: str | None = Field(default=None, max_length=500)
    version_ref: str | None = Field(default=None, max_length=255)


class ToolReportImportRequest(BaseModel):
    tool_name: Literal["ckjm", "codeclimate", "metricsreloaded", "jacoco", "coverage_xml", "junit"]
    raw_content: str = Field(..., min_length=1)
    version_ref: str | None = Field(default=None, max_length=255)


class ExternalToolResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repository_id: str
    analysis_run_id: str | None = None
    version_ref: str
    tool_name: str
    source_type: str
    status: str
    normalized_metrics_json: dict[str, Any]
    raw_summary_json: dict[str, Any]
    created_at: datetime


class AggregatedToolsResponse(BaseModel):
    version_ref: str
    wrapped_tools_active: list[str]
    external_tools_synced: list[str]
    codeclimate_summary: dict[str, Any] | None = None
    metricsreloaded_summary: dict[str, Any] | None = None
    comparison_rows: list[dict[str, Any]]
    imported_results: list[ExternalToolResultResponse]
