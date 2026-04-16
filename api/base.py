from fastapi import APIRouter

from api.kpi import router as kpi_router

router = APIRouter(tags=["base"])
router.include_router(kpi_router, prefix="/kpi")


@router.get("/name/{name}")
async def health(name: str):
    return {"status": f"Hello {name}"}
