from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class AnalysisBaselines(BaseModel):
    test_coverage_pct: float | None = Field(default=None, ge=0, le=100)
    test_pass_rate_pct: float | None = Field(default=None, ge=0, le=100)
    planned_duration_days: float | None = Field(default=None, gt=0)
    actual_duration_days: float | None = Field(default=None, ge=0)
    planned_cost: float | None = Field(default=None, gt=0)
    actual_cost: float | None = Field(default=None, ge=0)
    function_points: float | None = Field(default=None, ge=0)


class AnalysisStartRequest(BaseModel):
    version_ref: str | None = Field(default=None, min_length=1, max_length=255)
    collector_ids: list[str] | None = None
    baselines: AnalysisBaselines | None = None


class MetricResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    collector_id: str
    category: str
    status: str
    summary_json: dict[str, Any]
    details_json: dict[str, Any]
    created_at: datetime


class AnalysisRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repository_id: str
    version_ref: str
    commit_sha: str | None = None
    status: str
    files_scanned: int
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    metric_results: list[MetricResultResponse] = []


class RepositoryMetricsResponse(BaseModel):
    repository_id: str
    analysis_run_id: str
    version_ref: str
    commit_sha: str | None = None
    category_filter: str | None = None
    metrics: list[MetricResultResponse]
    gqm_evaluation: list[dict[str, Any]]
