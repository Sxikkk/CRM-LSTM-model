from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, JSON, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class KPIModelRun(Base):
    __tablename__ = "kpi_model_runs"
    __table_args__ = (
        Index("ix_kpi_model_runs_organization_id_created_at_utc", "organization_id", "created_at_utc"),
        Index("ix_kpi_model_runs_run_type_status", "run_type", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    run_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed", server_default="completed")

    rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    period_from_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_to_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    request_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    result_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
