from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from app.modules import gqm_data_store

router = APIRouter(tags=["GQM Dataset & Raw Outputs"])


@router.get("/summary")
def get_summary(
    goal_id: str | None = Query(default=None, description="Optional goal filter, e.g. G1"),
) -> dict:
    """Return merged version comparison metrics from data/summary.json."""
    return gqm_data_store.get_summary_data(goal_id=goal_id)


@router.get("/goals")
def list_goals() -> dict:
    """Return all GQM goals (G1-G5), questions, and metric status counts from data/summary.json."""
    return gqm_data_store.list_goals()


@router.get("/goals/{goal_id}")
def get_goal_metrics(
    goal_id: str,
    version: str | None = Query(default=None, description="Optional version tag filter, e.g. v1.14.0"),
) -> dict:
    """Return per-version metrics and supporting details from data/<version>/ for one GQM goal."""
    return gqm_data_store.get_goal_metrics(goal_id=goal_id, version=version)


@router.get("/raw")
def list_raw_files(
    folder: str | None = Query(default=None, description="Optional folder filter (e.g. v1.14.0, v1.15.2, process)"),
) -> dict:
    """List untouched raw tool and API output files stored in raw/."""
    return gqm_data_store.list_raw_files(folder=folder)


@router.get("/raw/content")
def get_raw_file_content(
    path: str = Query(..., min_length=1, description="Relative path inside raw/"),
    max_lines: int = Query(default=200, ge=1, le=1000),
) -> dict:
    """Preview lines from a raw output file in raw/."""
    return gqm_data_store.read_raw_file_preview(relative_path=path, max_lines=max_lines)


@router.get("/raw/download")
def download_raw_file(
    path: str = Query(..., min_length=1, description="Relative path inside raw/"),
) -> FileResponse:
    """Download an untouched raw tool or API output file from raw/."""
    target = gqm_data_store.resolve_raw_file_path(path)
    return FileResponse(path=target, filename=target.name, media_type="application/octet-stream")
