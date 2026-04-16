from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Index, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class KPIHistory(Base):
    __tablename__ = "kpi_history"
    __table_args__ = (
        UniqueConstraint("organization_id", "metric_date", name="uq_kpi_history_organization_metric_date"),
        Index("ix_kpi_history_organization_id_metric_date", "organization_id", "metric_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)

    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    overdue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    in_progress_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=0, server_default="0")

    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        server_onupdate=func.now(),
    )


class KPIPrediction(Base):
    __tablename__ = "kpi_predictions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "predicted_for_date",
            "model_version",
            name="uq_kpi_predictions_organization_date_model",
        ),
        Index("ix_kpi_predictions_organization_id_predicted_for_date", "organization_id", "predicted_for_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    predicted_for_date: Mapped[date] = mapped_column(Date, nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)

    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")

    predicted_created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    predicted_completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    predicted_overdue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    predicted_in_progress_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    predicted_revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=0, server_default="0")

    confidence_low_created_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_high_created_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_low_completed_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_high_completed_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_low_overdue_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_high_overdue_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_low_revenue_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    confidence_high_revenue_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
