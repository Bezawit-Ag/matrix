from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules import report_generation
from app.schemas.report import ReportGenerateRequest, ReportResponse

router = APIRouter(tags=["Reports"])


@router.post(
    "/repositories/{repository_id}/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_report(
    repository_id: str,
    payload: ReportGenerateRequest | None = None,
    db: Session = Depends(get_db),
) -> ReportResponse:
    req = payload or ReportGenerateRequest()
    report = report_generation.create_report(
        db=db,
        repository_id=repository_id,
        version_ref=req.version_ref,
        compare_to_version=req.compare_to_version,
        title=req.title,
        report_format=req.format,
    )
    return ReportResponse.model_validate(report)


@router.get("/reports", response_model=list[ReportResponse])
def list_reports(
    repository_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    reports = report_generation.list_reports(db, repository_id=repository_id)
    return [ReportResponse.model_validate(r) for r in reports]


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(report_id: str, db: Session = Depends(get_db)) -> ReportResponse:
    report = report_generation.get_report_or_404(db, report_id)
    return ReportResponse.model_validate(report)
