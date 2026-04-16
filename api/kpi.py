from uuid import UUID

from fastapi import APIRouter, Depends, Query

from schemas.kpi import KPIPredictRequest, KPITrainRequest
from services.kpi_service import KPIService

router = APIRouter(tags=["kpi"])


def get_kpi_service() -> KPIService:
    return KPIService()


@router.post("/train")
async def train_model(
    request: KPITrainRequest,
    service: KPIService = Depends(get_kpi_service),
):
    return await service.train(request)


@router.post("/predict")
async def predict(
    request: KPIPredictRequest,
    service: KPIService = Depends(get_kpi_service),
):
    return await service.predict(request)


@router.get("/runs")
async def get_runs(
    organization_id: UUID | None = Query(default=None, alias="organizationId"),
    limit: int = 50,
    service: KPIService = Depends(get_kpi_service),
):
    return await service.get_runs(organization_id=organization_id, limit=limit)
