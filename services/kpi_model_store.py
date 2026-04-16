from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterable
from uuid import UUID

from core.settings import settings


@dataclass
class KPIModelSnapshotRow:
    metric_date: date
    created_count: int
    completed_count: int
    overdue_count: int
    in_progress_count: int
    revenue_amount: Decimal


@dataclass
class KPIModelSnapshot:
    organization_id: UUID
    model_version: str
    lookback_days: int
    trained_at_utc: datetime
    source_rows_count: int
    period_from_utc: datetime | None
    period_to_utc: datetime | None
    rows: list[KPIModelSnapshotRow]

    def to_payload(self) -> dict:
        return {
            "organization_id": str(self.organization_id),
            "model_version": self.model_version,
            "lookback_days": self.lookback_days,
            "trained_at_utc": self.trained_at_utc.isoformat(),
            "source_rows_count": self.source_rows_count,
            "period_from_utc": self.period_from_utc.isoformat() if self.period_from_utc else None,
            "period_to_utc": self.period_to_utc.isoformat() if self.period_to_utc else None,
            "rows": [
                {
                    "metric_date": row.metric_date.isoformat(),
                    "created_count": row.created_count,
                    "completed_count": row.completed_count,
                    "overdue_count": row.overdue_count,
                    "in_progress_count": row.in_progress_count,
                    "revenue_amount": str(row.revenue_amount),
                }
                for row in self.rows
            ],
        }

    @classmethod
    def from_payload(cls, payload: dict) -> "KPIModelSnapshot":
        rows = [
            KPIModelSnapshotRow(
                metric_date=date.fromisoformat(item["metric_date"]),
                created_count=int(item["created_count"]),
                completed_count=int(item["completed_count"]),
                overdue_count=int(item["overdue_count"]),
                in_progress_count=int(item["in_progress_count"]),
                revenue_amount=Decimal(str(item["revenue_amount"])),
            )
            for item in payload.get("rows", [])
        ]

        return cls(
            organization_id=UUID(payload["organization_id"]),
            model_version=payload["model_version"],
            lookback_days=int(payload["lookback_days"]),
            trained_at_utc=datetime.fromisoformat(payload["trained_at_utc"]),
            source_rows_count=int(payload["source_rows_count"]),
            period_from_utc=datetime.fromisoformat(payload["period_from_utc"]) if payload.get("period_from_utc") else None,
            period_to_utc=datetime.fromisoformat(payload["period_to_utc"]) if payload.get("period_to_utc") else None,
            rows=rows,
        )


class KPIModelStore:
    def __init__(self, base_dir: str | None = None):
        self.base_dir = Path(base_dir or settings.MODEL_STORAGE_DIR)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_model_path(self, organization_id: UUID, model_version: str) -> Path:
        return self.base_dir / str(organization_id) / f"{model_version}.json"

    def save(self, snapshot: KPIModelSnapshot) -> Path:
        path = self.get_model_path(snapshot.organization_id, snapshot.model_version)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot.to_payload(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load(self, organization_id: UUID, model_version: str) -> KPIModelSnapshot | None:
        path = self.get_model_path(organization_id, model_version)
        if not path.exists():
            return None

        payload = json.loads(path.read_text(encoding="utf-8"))
        return KPIModelSnapshot.from_payload(payload)

    def has_model(self, organization_id: UUID, model_version: str) -> bool:
        return self.get_model_path(organization_id, model_version).exists()

    def list_versions(self, organization_id: UUID) -> list[str]:
        directory = self.base_dir / str(organization_id)
        if not directory.exists():
            return []
        return sorted(path.stem for path in directory.glob("*.json"))
