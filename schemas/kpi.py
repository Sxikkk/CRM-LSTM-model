from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class KPIHistoryCreate(BaseModel):
    organization_id: UUID
    metric_date: date
    created_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    overdue_count: int = Field(ge=0)
    in_progress_count: int = Field(ge=0)
    revenue_amount: Decimal = Field(ge=0)


class KPIHistoryRead(KPIHistoryCreate):
    id: int
    created_at_utc: datetime
    updated_at_utc: datetime


class KPIPredictRequest(BaseModel):
    organization_id: UUID
    horizon_days: int = Field(default=30, ge=1, le=365)


class KPIPredictionRead(BaseModel):
    id: int
    organization_id: UUID
    predicted_for_date: date
    model_version: str
    horizon_days: int
    predicted_created_count: int
    predicted_completed_count: int
    predicted_overdue_count: int
    predicted_in_progress_count: int
    predicted_revenue_amount: Decimal
    confidence_low_created_count: int | None = None
    confidence_high_created_count: int | None = None
    confidence_low_completed_count: int | None = None
    confidence_high_completed_count: int | None = None
    confidence_low_overdue_count: int | None = None
    confidence_high_overdue_count: int | None = None
    confidence_low_revenue_amount: Decimal | None = None
    confidence_high_revenue_amount: Decimal | None = None
    created_at_utc: datetime


class KPITrainRequest(BaseModel):
    lookback_days: int = Field(default=30, ge=7, le=365)
    epochs: int = Field(default=20, ge=1, le=500)


class KPIModelRunRead(BaseModel):
    id: int
    organization_id: UUID
    model_version: str
    run_type: str
    status: str
    rows_count: int
    period_from_utc: datetime | None = None
    period_to_utc: datetime | None = None
    request_payload: dict | None = None
    result_payload: dict | None = None
    error_message: str | None = None
    created_at_utc: datetime
    completed_at_utc: datetime | None = None
