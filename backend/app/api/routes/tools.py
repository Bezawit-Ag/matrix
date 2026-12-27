from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules import source_analysis, tool_wrappers
from app.schemas.tools import (
    AggregatedToolsResponse,
    ExternalToolResultResponse,
    SonarQubeSyncRequest,
    ToolReportImportRequest,
    WrappedToolCatalogItem,
)

router = APIRouter(tags=["Tool Wrappers & Aggregations"])


@router.get("/tools", response_model=list[WrappedToolCatalogItem])
def list_wrapped_tools() -> list[WrappedToolCatalogItem]:
    return [WrappedToolCatalogItem(**item) for item in tool_wrappers.get_wrapped_tools_catalog()]


@router.post(
    "/repositories/{repository_id}/tools/sonarqube",
    response_model=ExternalToolResultResponse,
    status_code=status.HTTP_201_CREATED,
)
def sync_sonarqube(
    repository_id: str,
    payload: SonarQubeSyncRequest,
    db: Session = Depends(get_db),
) -> ExternalToolResultResponse:
    record = tool_wrappers.sync_sonarqube_for_repository(
        db=db,
        repository_id=repository_id,
        base_url=payload.base_url,
        project_key=payload.project_key,
        token=payload.token,
        version_ref=payload.version_ref,
    )
    return ExternalToolResultResponse.model_validate(record)


@router.post(
    "/repositories/{repository_id}/tools/import",
    response_model=ExternalToolResultResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_tool_report(
    repository_id: str,
    payload: ToolReportImportRequest,
    db: Session = Depends(get_db),
) -> ExternalToolResultResponse:
    record = tool_wrappers.import_external_tool_report(
        db=db,
        repository_id=repository_id,
        tool_name=payload.tool_name,
        raw_content=payload.raw_content,
        version_ref=payload.version_ref,
    )
    return ExternalToolResultResponse.model_validate(record)


@router.get(
    "/repositories/{repository_id}/tools/aggregated",
    response_model=AggregatedToolsResponse,
)
def get_aggregated_tools(
    repository_id: str,
    version: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AggregatedToolsResponse:
    run = source_analysis.get_latest_completed_run(
        db=db, repository_id=repository_id, version_ref=version
    )
    ext_results = tool_wrappers.list_external_tool_results(
        db=db, repository_id=repository_id, version_ref=run.version_ref
    )
    agg = tool_wrappers.build_aggregated_tool_comparison(run, ext_results)
    return AggregatedToolsResponse(
        **agg,
        imported_results=[ExternalToolResultResponse.model_validate(r) for r in ext_results],
    )
