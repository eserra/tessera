"""HealthKit connector (push).

Apple Health has no cloud API, so the iOS app reads HealthKit on-device and POSTs
samples here. Payload shape::

    {"samples": [
        {"type": "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
         "value": 42.0, "start": "2025-01-10T23:30:00Z", "end": "...", "unit": "ms"}
    ]}

HRV during sleep is attributed to the night it started in (``start`` date) = lag 0.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from tessera.connectors.base import NormalizedBatch, NormalizedMetric, PushConnector

# HealthKit identifier -> canonical metric id.
TYPE_MAP = {
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": "hrv_sdnn",
    "HKQuantityTypeIdentifierRestingHeartRate": "resting_hr",
}


class HealthKitConnector(PushConnector):
    name = "healthkit"

    def normalize(self, payload: dict[str, Any]) -> NormalizedBatch:
        batch = NormalizedBatch()
        for s in payload.get("samples", []):
            metric_id = TYPE_MAP.get(s.get("type"))
            start = _dt(s.get("start"))
            if metric_id is None or start is None or s.get("value") is None:
                continue
            batch.metrics.append(NormalizedMetric(
                metric_id=metric_id, day=start.date(), value=float(s["value"]),
                source="healthkit", observed_at=start,
            ))
        return batch


def _dt(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
