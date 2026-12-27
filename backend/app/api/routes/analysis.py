from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules import gqm_mapping, source_analysis
from app.schemas.analysis import (
    AnalysisRunResponse,
    AnalysisStartRequest,
    MetricResultResponse,
    RepositoryMetricsResponse,
)

router = APIRouter(tags=["Analysis & Metrics"])


@router.post(
    "/repositories/{repository_id}/analyses",
    response_model=AnalysisRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_analysis(
    repository_id: str,
    payload: AnalysisStartRequest | None = None,
    db: Session = Depends(get_db),
    x_github_token: str | None = Header(default=None),
) -> AnalysisRunResponse:
    req = payload or AnalysisStartRequest()
    run = source_analysis.start_and_execute_analysis(
        db=db,
        repository_id=repository_id,
        version_ref=req.version_ref,
        collector_ids=req.collector_ids,
        baselines=req.baselines.model_dump(exclude_none=True) if req.baselines else None,
        github_token=x_github_token,
    )
    return AnalysisRunResponse.model_validate(run)


@router.get(
    "/repositories/{repository_id}/analyses",
    response_model=list[AnalysisRunResponse],
)
def list_analyses(
    repository_id: str, db: Session = Depends(get_db)
) -> list[AnalysisRunResponse]:
    runs = source_analysis.list_repository_analyses(db, repository_id)
    return [AnalysisRunResponse.model_validate(r) for r in runs]


@router.get("/analyses/{analysis_id}", response_model=AnalysisRunResponse)
def get_analysis(
    analysis_id: str, db: Session = Depends(get_db)
) -> AnalysisRunResponse:
    run = source_analysis.get_analysis_run_or_404(db, analysis_id)
    return AnalysisRunResponse.model_validate(run)


@router.get(
    "/repositories/{repository_id}/metrics",
    response_model=RepositoryMetricsResponse,
)
def get_repository_metrics(
    repository_id: str,
    version: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RepositoryMetricsResponse:
    run = source_analysis.get_latest_completed_run(
        db=db, repository_id=repository_id, version_ref=version
    )
    filtered = (
        [m for m in run.metric_results if m.category == category]
        if category
        else list(run.metric_results)
    )
    return RepositoryMetricsResponse(
        repository_id=repository_id,
        analysis_run_id=run.id,
        version_ref=run.version_ref,
        commit_sha=run.commit_sha,
        category_filter=category,
        metrics=[MetricResultResponse.model_validate(m) for m in filtered],
        gqm_evaluation=gqm_mapping.evaluate_gqm_for_run(run),
    )


@router.get(
    "/analyses/{analysis_id}/metrics",
    response_model=RepositoryMetricsResponse,
)
def get_analysis_metrics(
    analysis_id: str,
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RepositoryMetricsResponse:
    run = source_analysis.get_analysis_run_or_404(db, analysis_id)
    filtered = (
        [m for m in run.metric_results if m.category == category]
        if category
        else list(run.metric_results)
    )
    return RepositoryMetricsResponse(
        repository_id=run.repository_id,
        analysis_run_id=run.id,
        version_ref=run.version_ref,
        commit_sha=run.commit_sha,
        category_filter=category,
        metrics=[MetricResultResponse.model_validate(m) for m in filtered],
        gqm_evaluation=gqm_mapping.evaluate_gqm_for_run(run),
    )
