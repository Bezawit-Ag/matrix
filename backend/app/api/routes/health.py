from fastapi import APIRouter
from app.core.config import settings
from app.modules.source_analysis import build_default_collector_registry
from app.schemas.common import CollectorInfo, HealthResponse

router = APIRouter(tags=["Health & Capabilities"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    registry = build_default_collector_registry()
    collectors = [
        CollectorInfo(
            collector_id=c.collector_id,
            category=c.category,
            name=c.name,
            description=c.description,
            implemented=c.implemented,
        )
        for c in registry.list_collectors()
    ]
    return HealthResponse(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        collectors=collectors,
    )
