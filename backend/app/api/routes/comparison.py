from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules import version_comparison
from app.schemas.comparison import VersionCompareRequest, VersionComparisonResponse

router = APIRouter(tags=["Version Comparison"])


@router.post(
    "/repositories/{repository_id}/compare",
    response_model=VersionComparisonResponse,
)
def compare_versions_post(
    repository_id: str,
    payload: VersionCompareRequest,
    db: Session = Depends(get_db),
) -> VersionComparisonResponse:
    result = version_comparison.compare_analyzed_versions(
        db=db,
        repository_id=repository_id,
        base_version=payload.base_version,
        target_version=payload.target_version,
    )
    return VersionComparisonResponse(**result)


@router.get(
    "/repositories/{repository_id}/compare",
    response_model=VersionComparisonResponse,
)
def compare_versions_get(
    repository_id: str,
    base_version: str = Query(..., min_length=1),
    target_version: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> VersionComparisonResponse:
    result = version_comparison.compare_analyzed_versions(
        db=db,
        repository_id=repository_id,
        base_version=base_version,
        target_version=target_version,
    )
    return VersionComparisonResponse(**result)
