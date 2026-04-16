import asyncio

from infrastructure.db.base import Base
from infrastructure.db.config import engine

# Ensure model modules are imported before create_all.
from infrastructure.db.models import KPIHistory, KPIModelRun, KPIPrediction  # noqa: F401


async def create_tables() -> None:
    last_error: Exception | None = None

    for attempt in range(1, 6):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            return
        except Exception as exc:
            last_error = exc
            if attempt == 5:
                break
            await asyncio.sleep(3)

    raise RuntimeError("Failed to initialize database tables after retries") from last_error
