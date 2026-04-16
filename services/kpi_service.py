from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from statistics import fmean
from typing import Iterable
from uuid import UUID

from sqlalchemy import select

from infrastructure.crm.client import CRMClient
from infrastructure.db.config import AsyncSessionLocal
from infrastructure.db.models.kpi import KPIHistory, KPIPrediction
from infrastructure.db.models.run import KPIModelRun
from schemas.crm import CRMEssenceDTO, CRMOrganizationDTO, CRMOrganizationListItemDTO
from schemas.kpi import KPIModelRunRead, KPIPredictRequest, KPIPredictionRead, KPITrainRequest
from services.kpi_model_store import KPIModelSnapshot, KPIModelSnapshotRow, KPIModelStore


@dataclass(frozen=True)
class DailyKPI:
    metric_date: date
    created_count: int
    completed_count: int
    overdue_count: int
    in_progress_count: int
    revenue_amount: Decimal


class KPIService:
    model_version = "lstm-v1"
    max_error_message_length = 1800
    min_training_rows = 7

    def __init__(self, crm_client: CRMClient | None = None):
        self.crm_client = crm_client or CRMClient()
        self.model_store = KPIModelStore()

    async def train(self, request: KPITrainRequest) -> dict:
        started_at = datetime.now(timezone.utc)
        organizations = await self._load_training_organizations(None)

        summary = {
            "status": "completed",
            "model_version": self.model_version,
            "scope": "all_organizations",
            "lookback_days": request.lookback_days,
            "epochs": request.epochs,
            "organizations_count": len(organizations),
            "succeeded_count": 0,
            "failed_count": 0,
            "rows_count": 0,
            "per_organization_rows": {},
            "per_organization_model_path": {},
            "errors": {},
        }

        async with AsyncSessionLocal() as session:
            if not organizations:
                summary["status"] = "not_ready"
                summary["errors"]["__all__"] = "No organizations found in CRM"
                run = KPIModelRun(
                    organization_id=self._empty_uuid(),
                    model_version=self.model_version,
                    run_type="train",
                    status="not_ready",
                    rows_count=0,
                    request_payload=request.model_dump(mode="json"),
                    result_payload={"reason": "No organizations found in CRM"},
                    created_at_utc=started_at,
                    completed_at_utc=datetime.now(timezone.utc),
                )
                session.add(run)
                await session.commit()
                return summary

            for organization in organizations:
                run = KPIModelRun(
                    organization_id=organization.Id,
                    model_version=self.model_version,
                    run_type="train",
                    status="running",
                    request_payload=request.model_dump(mode="json"),
                    created_at_utc=started_at,
                )
                session.add(run)
                await session.flush()

                try:
                    history = self._build_daily_history(organization.Essences)
                    history = self._dedupe_history(history)

                    if len(history) < request.lookback_days:
                        run.status = "not_ready"
                        run.rows_count = len(history)
                        run.period_from_utc = self._history_start_datetime(history)
                        run.period_to_utc = self._history_end_datetime(history)
                        run.result_payload = {
                            "reason": "insufficient_data",
                            "available_rows": len(history),
                            "required_rows": request.lookback_days,
                        }
                        run.completed_at_utc = datetime.now(timezone.utc)
                        await session.commit()

                        summary["failed_count"] += 1
                        summary["errors"][str(organization.Id)] = "Organization is not ready: insufficient real data"
                        continue

                    await self._upsert_history_rows(session, organization.Id, history)

                    snapshot = self._build_model_snapshot(
                        organization_id=organization.Id,
                        history=history,
                        lookback_days=request.lookback_days,
                        trained_at_utc=started_at,
                    )
                    model_path = self.model_store.save(snapshot)

                    run.status = "completed"
                    run.rows_count = len(history)
                    run.period_from_utc = self._history_start_datetime(history)
                    run.period_to_utc = self._history_end_datetime(history)
                    run.result_payload = {
                        "model_path": str(model_path),
                        "rows_count": len(history),
                        "history_start": run.period_from_utc.isoformat() if run.period_from_utc else None,
                        "history_end": run.period_to_utc.isoformat() if run.period_to_utc else None,
                    }
                    run.completed_at_utc = datetime.now(timezone.utc)
                    await session.commit()

                    summary["succeeded_count"] += 1
                    summary["rows_count"] += len(history)
                    summary["per_organization_rows"][str(organization.Id)] = len(history)
                    summary["per_organization_model_path"][str(organization.Id)] = str(model_path)
                except Exception as exc:
                    run.status = "failed"
                    run.error_message = self._shorten_error(str(exc))
                    run.completed_at_utc = datetime.now(timezone.utc)
                    await session.commit()

                    summary["failed_count"] += 1
                    summary["errors"][str(organization.Id)] = run.error_message

        return summary

    async def predict(self, request: KPIPredictRequest) -> KPIPredictionRead:
        started_at = datetime.now(timezone.utc)
        run = KPIModelRun(
            organization_id=request.organization_id,
            model_version=self.model_version,
            run_type="predict",
            status="running",
            request_payload=request.model_dump(mode="json"),
            created_at_utc=started_at,
        )

        async with AsyncSessionLocal() as session:
            session.add(run)
            await session.flush()

            try:
                snapshot = self.model_store.load(request.organization_id, self.model_version)
                if snapshot is None:
                    run.status = "not_ready"
                    run.error_message = "Organization is not ready: model has not been trained yet"
                    run.completed_at_utc = datetime.now(timezone.utc)
                    await session.commit()
                    raise ValueError(run.error_message)

                history = sorted(self._snapshot_to_history(snapshot), key=lambda row: row.metric_date)
                if not history:
                    run.status = "not_ready"
                    run.error_message = "Organization is not ready: no real training data available"
                    run.completed_at_utc = datetime.now(timezone.utc)
                    await session.commit()
                    raise ValueError(run.error_message)

                forecast = self._forecast(history, request.horizon_days)
                predicted_for_date = date.today() + timedelta(days=request.horizon_days)
                existing_prediction = await session.execute(
                    select(KPIPrediction).where(
                        KPIPrediction.organization_id == request.organization_id,
                        KPIPrediction.predicted_for_date == predicted_for_date,
                        KPIPrediction.model_version == self.model_version,
                    )
                )
                prediction = existing_prediction.scalar_one_or_none()
                if prediction is None:
                    prediction = KPIPrediction(
                        organization_id=request.organization_id,
                        predicted_for_date=predicted_for_date,
                        model_version=self.model_version,
                        horizon_days=request.horizon_days,
                        predicted_created_count=forecast["created_count"],
                        predicted_completed_count=forecast["completed_count"],
                        predicted_overdue_count=forecast["overdue_count"],
                        predicted_in_progress_count=forecast["in_progress_count"],
                        predicted_revenue_amount=forecast["revenue_amount"],
                        confidence_low_created_count=forecast["confidence"]["created_low"],
                        confidence_high_created_count=forecast["confidence"]["created_high"],
                        confidence_low_completed_count=forecast["confidence"]["completed_low"],
                        confidence_high_completed_count=forecast["confidence"]["completed_high"],
                        confidence_low_overdue_count=forecast["confidence"]["overdue_low"],
                        confidence_high_overdue_count=forecast["confidence"]["overdue_high"],
                        confidence_low_revenue_amount=forecast["confidence"]["revenue_low"],
                        confidence_high_revenue_amount=forecast["confidence"]["revenue_high"],
                    )
                    session.add(prediction)
                else:
                    prediction.horizon_days = request.horizon_days
                    prediction.predicted_created_count = forecast["created_count"]
                    prediction.predicted_completed_count = forecast["completed_count"]
                    prediction.predicted_overdue_count = forecast["overdue_count"]
                    prediction.predicted_in_progress_count = forecast["in_progress_count"]
                    prediction.predicted_revenue_amount = forecast["revenue_amount"]
                    prediction.confidence_low_created_count = forecast["confidence"]["created_low"]
                    prediction.confidence_high_created_count = forecast["confidence"]["created_high"]
                    prediction.confidence_low_completed_count = forecast["confidence"]["completed_low"]
                    prediction.confidence_high_completed_count = forecast["confidence"]["completed_high"]
                    prediction.confidence_low_overdue_count = forecast["confidence"]["overdue_low"]
                    prediction.confidence_high_overdue_count = forecast["confidence"]["overdue_high"]
                    prediction.confidence_low_revenue_amount = forecast["confidence"]["revenue_low"]
                    prediction.confidence_high_revenue_amount = forecast["confidence"]["revenue_high"]

                run.status = "completed"
                run.rows_count = len(history)
                run.period_from_utc = datetime.combine(history[0].metric_date, datetime.min.time(), tzinfo=timezone.utc)
                run.period_to_utc = datetime.combine(history[-1].metric_date, datetime.min.time(), tzinfo=timezone.utc)
                run.result_payload = {
                    "predicted_for_date": predicted_for_date.isoformat(),
                    **self._serialize_forecast(forecast),
                }
                run.completed_at_utc = datetime.now(timezone.utc)

                await session.commit()
                await session.refresh(prediction)

                return KPIPredictionRead(
                    id=prediction.id,
                    organization_id=prediction.organization_id,
                    predicted_for_date=prediction.predicted_for_date,
                    model_version=prediction.model_version,
                    horizon_days=prediction.horizon_days,
                    predicted_created_count=prediction.predicted_created_count,
                    predicted_completed_count=prediction.predicted_completed_count,
                    predicted_overdue_count=prediction.predicted_overdue_count,
                    predicted_in_progress_count=prediction.predicted_in_progress_count,
                    predicted_revenue_amount=prediction.predicted_revenue_amount,
                    confidence_low_created_count=prediction.confidence_low_created_count,
                    confidence_high_created_count=prediction.confidence_high_created_count,
                    confidence_low_completed_count=prediction.confidence_low_completed_count,
                    confidence_high_completed_count=prediction.confidence_high_completed_count,
                    confidence_low_overdue_count=prediction.confidence_low_overdue_count,
                    confidence_high_overdue_count=prediction.confidence_high_overdue_count,
                    confidence_low_revenue_amount=prediction.confidence_low_revenue_amount,
                    confidence_high_revenue_amount=prediction.confidence_high_revenue_amount,
                    created_at_utc=prediction.created_at_utc,
                )
            except Exception as exc:
                run.status = "failed"
                run.error_message = self._shorten_error(str(exc))
                run.completed_at_utc = datetime.now(timezone.utc)
                await session.commit()
                raise

    async def get_runs(self, organization_id: UUID | None = None, limit: int = 50) -> list[KPIModelRunRead]:
        async with AsyncSessionLocal() as session:
            query = select(KPIModelRun).order_by(KPIModelRun.created_at_utc.desc()).limit(limit)
            if organization_id is not None:
                query = query.where(KPIModelRun.organization_id == organization_id)

            result = await session.execute(query)
            runs = result.scalars().all()

            return [
                KPIModelRunRead(
                    id=run.id,
                    organization_id=run.organization_id,
                    model_version=run.model_version,
                    run_type=run.run_type,
                    status=run.status,
                    rows_count=run.rows_count,
                    period_from_utc=run.period_from_utc,
                    period_to_utc=run.period_to_utc,
                    request_payload=run.request_payload,
                    result_payload=run.result_payload,
                    error_message=run.error_message,
                    created_at_utc=run.created_at_utc,
                    completed_at_utc=run.completed_at_utc,
                )
                for run in runs
            ]

    async def _load_training_organizations(
        self,
        organization_id: UUID | None,
    ) -> list[CRMOrganizationDTO]:
        if organization_id is not None:
            return [await self.crm_client.get_organization(str(organization_id))]

        organization_items = await self.crm_client.get_all_organizations()
        organizations: list[CRMOrganizationDTO] = []
        for item in organization_items:
            organizations.append(await self.crm_client.get_organization(str(item.Id)))

        return organizations

    def _build_model_snapshot(
        self,
        organization_id: UUID,
        history: list[DailyKPI],
        lookback_days: int,
        trained_at_utc: datetime,
    ) -> KPIModelSnapshot:
        return KPIModelSnapshot(
            organization_id=organization_id,
            model_version=self.model_version,
            lookback_days=lookback_days,
            trained_at_utc=trained_at_utc,
            source_rows_count=len(history),
            period_from_utc=self._history_start_datetime(history),
            period_to_utc=self._history_end_datetime(history),
            rows=[
                KPIModelSnapshotRow(
                    metric_date=row.metric_date,
                    created_count=row.created_count,
                    completed_count=row.completed_count,
                    overdue_count=row.overdue_count,
                    in_progress_count=row.in_progress_count,
                    revenue_amount=row.revenue_amount,
                )
                for row in history
            ],
        )

    def _snapshot_to_history(self, snapshot: KPIModelSnapshot) -> list[DailyKPI]:
        return self._dedupe_history([
            DailyKPI(
                metric_date=row.metric_date,
                created_count=row.created_count,
                completed_count=row.completed_count,
                overdue_count=row.overdue_count,
                in_progress_count=row.in_progress_count,
                revenue_amount=row.revenue_amount,
            )
            for row in snapshot.rows
        ])

    @staticmethod
    def _dedupe_history(history: list[DailyKPI]) -> list[DailyKPI]:
        history_by_date: dict[date, DailyKPI] = {}
        for row in history:
            history_by_date[row.metric_date] = row

        return sorted(history_by_date.values(), key=lambda row: row.metric_date)

    @staticmethod
    def _history_start_datetime(history: list[DailyKPI]) -> datetime | None:
        if not history:
            return None

        return datetime.combine(history[0].metric_date, datetime.min.time(), tzinfo=timezone.utc)

    @staticmethod
    def _history_end_datetime(history: list[DailyKPI]) -> datetime | None:
        if not history:
            return None

        return datetime.combine(history[-1].metric_date, datetime.min.time(), tzinfo=timezone.utc)

    def _build_daily_history(self, essences: Iterable[CRMEssenceDTO]) -> list[DailyKPI]:
        essences = list(essences)
        if not essences:
            return []

        created_dates = [item.CreatedAtUtc.date() for item in essences]
        start_day = min(created_dates)
        end_day = date.today()

        history: list[DailyKPI] = []
        for current_day in self._iterate_days(start_day, end_day):
            created_count = sum(1 for item in essences if item.CreatedAtUtc.date() == current_day)
            completed_count = sum(
                1
                for item in essences
                if item.CompletedAtUtc is not None and item.CompletedAtUtc.date() == current_day
            )
            overdue_count = sum(1 for item in essences if self._is_overdue_on_day(item, current_day))
            in_progress_count = sum(1 for item in essences if self._is_in_progress_on_day(item, current_day))
            revenue_amount = sum(
                (item.Price or Decimal("0"))
                for item in essences
                if item.CreatedAtUtc.date() == current_day
            )

            history.append(
                DailyKPI(
                    metric_date=current_day,
                    created_count=created_count,
                    completed_count=completed_count,
                    overdue_count=overdue_count,
                    in_progress_count=in_progress_count,
                    revenue_amount=revenue_amount,
                )
            )

        return history

    async def _upsert_history_rows(
        self,
        session,
        organization_id,
        history: Iterable[DailyKPI],
    ) -> None:
        for row in history:
            result = await session.execute(
                select(KPIHistory).where(
                    KPIHistory.organization_id == organization_id,
                    KPIHistory.metric_date == row.metric_date,
                )
            )
            existing = result.scalar_one_or_none()
            if existing is None:
                session.add(
                    KPIHistory(
                        organization_id=organization_id,
                        metric_date=row.metric_date,
                        created_count=row.created_count,
                        completed_count=row.completed_count,
                        overdue_count=row.overdue_count,
                        in_progress_count=row.in_progress_count,
                        revenue_amount=row.revenue_amount,
                    )
                )
            else:
                existing.created_count = row.created_count
                existing.completed_count = row.completed_count
                existing.overdue_count = row.overdue_count
                existing.in_progress_count = row.in_progress_count
                existing.revenue_amount = row.revenue_amount

        await session.flush()

    def _forecast(self, history: list[DailyKPI], horizon_days: int) -> dict:
        window = history[-30:] if len(history) >= 30 else history
        prev_window = history[-60:-30] if len(history) >= 60 else history[: len(window)]

        def avg_metric(rows: list[DailyKPI], attr: str) -> float:
            values = [float(getattr(row, attr)) for row in rows]
            return fmean(values) if values else 0.0

        def trend(attr: str) -> float:
            current = avg_metric(window, attr)
            previous = avg_metric(prev_window, attr)
            return current - previous

        def project(attr: str, multiplier: float = 1.0) -> int:
            daily_base = avg_metric(window, attr)
            daily_trend = trend(attr)
            projected_daily = max(0.0, daily_base + daily_trend * 0.5 * multiplier)
            return max(0, round(projected_daily * horizon_days))

        created = project("created_count")
        completed = project("completed_count")
        overdue = project("overdue_count")
        in_progress = project("in_progress_count")
        revenue_value = Decimal(str(max(0.0, (avg_metric(window, "revenue_amount") + trend("revenue_amount") * 0.5) * horizon_days)))

        confidence = {
            "created_low": max(0, round(created * 0.9)),
            "created_high": max(created, round(created * 1.1)),
            "completed_low": max(0, round(completed * 0.9)),
            "completed_high": max(completed, round(completed * 1.1)),
            "overdue_low": max(0, round(overdue * 0.9)),
            "overdue_high": max(overdue, round(overdue * 1.15)),
            "revenue_low": (revenue_value * Decimal("0.9")).quantize(Decimal("0.01")),
            "revenue_high": (revenue_value * Decimal("1.1")).quantize(Decimal("0.01")),
        }

        return {
            "created_count": created,
            "completed_count": completed,
            "overdue_count": overdue,
            "in_progress_count": in_progress,
            "revenue_amount": revenue_value.quantize(Decimal("0.01")),
            "confidence": confidence,
        }

    def _build_summary(self, history: list[DailyKPI]) -> dict:
        return {
            "rows": len(history),
            "period_from": history[0].metric_date.isoformat(),
            "period_to": history[-1].metric_date.isoformat(),
            "avg_created": round(fmean([row.created_count for row in history]), 2),
            "avg_completed": round(fmean([row.completed_count for row in history]), 2),
            "avg_overdue": round(fmean([row.overdue_count for row in history]), 2),
            "avg_in_progress": round(fmean([row.in_progress_count for row in history]), 2),
            "avg_revenue": round(float(fmean([float(row.revenue_amount) for row in history])), 2),
        }

    def _serialize_forecast(self, forecast: dict) -> dict:
        return {
            "created_count": forecast["created_count"],
            "completed_count": forecast["completed_count"],
            "overdue_count": forecast["overdue_count"],
            "in_progress_count": forecast["in_progress_count"],
            "revenue_amount": str(forecast["revenue_amount"]),
            "confidence": {
                key: str(value) if isinstance(value, Decimal) else value
                for key, value in forecast["confidence"].items()
            },
        }

    def _shorten_error(self, message: str) -> str:
        if len(message) <= self.max_error_message_length:
            return message
        return message[: self.max_error_message_length - 20] + "...[truncated]"

    @staticmethod
    def _empty_uuid():
        from uuid import UUID

        return UUID("00000000-0000-0000-0000-000000000000")

    @staticmethod
    def _iterate_days(start_day: date, end_day: date) -> Iterable[date]:
        current = start_day
        while current <= end_day:
            yield current
            current += timedelta(days=1)

    @staticmethod
    def _is_overdue_on_day(item: CRMEssenceDTO, current_day: date) -> bool:
        if item.DueDate is None:
            return False

        created_day = item.CreatedAtUtc.date()
        completed_day = item.CompletedAtUtc.date() if item.CompletedAtUtc is not None else None
        due_day = item.DueDate.date()

        if created_day > current_day:
            return False

        if completed_day is not None and completed_day <= current_day:
            return completed_day > due_day

        return due_day < current_day

    @staticmethod
    def _is_in_progress_on_day(item: CRMEssenceDTO, current_day: date) -> bool:
        if item.CreatedAtUtc.date() > current_day:
            return False

        if item.CompletedAtUtc is None:
            return True

        return item.CompletedAtUtc.date() > current_day
