from pydantic import BaseModel, Field


class VersionCompareRequest(BaseModel):
    base_version: str = Field(..., min_length=1, max_length=255)
    target_version: str = Field(..., min_length=1, max_length=255)


class SummaryDeltaResponse(BaseModel):
    metric_key: str
    label: str
    base_value: int | float
    target_value: int | float
    delta: int | float
    percent_change: float | None = None


class ChangedFileDiffResponse(BaseModel):
    file_path: str
    change_type: str
    base_sloc: int
    target_sloc: int
    sloc_delta: int


class VersionComparisonResponse(BaseModel):
    repository_id: str
    base_version: str
    base_commit_sha: str | None = None
    target_version: str
    target_commit_sha: str | None = None
    summary_deltas: list[SummaryDeltaResponse]
    changed_files: list[ChangedFileDiffResponse]
    unimplemented_comparisons: list[str]
