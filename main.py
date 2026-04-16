from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.base import router as api_router
from infrastructure.db.create_tables import create_tables


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI KPI Service",
        version="1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://localhost:4173",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:4173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api")

    @app.on_event("startup")
    async def startup() -> None:
        await create_tables()

    @app.get("/health", tags=["health"])
    async def health():
        return {"status": "ok"}

    return app


myApp = create_app()
