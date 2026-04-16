from __future__ import annotations

from datetime import date, timedelta
from random import Random


def generate_daily_kpi_rows(days: int = 365, seed: int = 42) -> list[dict]:
    rnd = Random(seed)
    today = date.today()
    start = today - timedelta(days=days - 1)
    rows: list[dict] = []

    created_base = 18
    completed_base = 15
    overdue_base = 2
    revenue_base = 250000

    for offset in range(days):
        current_date = start + timedelta(days=offset)
        weekday_factor = 0.75 if current_date.weekday() >= 5 else 1.0
        seasonal_factor = 1.0 + (offset % 30) * 0.005

        created = max(0, int((created_base * weekday_factor * seasonal_factor) + rnd.randint(-3, 5)))
        completed = max(0, int((completed_base * weekday_factor * seasonal_factor) + rnd.randint(-4, 4)))
        overdue = max(0, int((overdue_base * seasonal_factor) + max(0, created - completed) * 0.2 + rnd.randint(-1, 2)))
        in_progress = max(0, created - completed + rnd.randint(0, 6))
        revenue = max(0, revenue_base + created * 4000 + completed * 2500 + rnd.randint(-20000, 30000))

        rows.append(
            {
                "metric_date": current_date,
                "created_count": created,
                "completed_count": completed,
                "overdue_count": overdue,
                "in_progress_count": in_progress,
                "revenue_amount": revenue,
            }
        )

    return rows
