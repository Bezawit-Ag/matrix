from pydantic import BaseModel


class CollectorInfo(BaseModel):
    collector_id: str
    category: str
    name: str
    description: str
    implemented: bool


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    collectors: list[CollectorInfo]
