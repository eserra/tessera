"""Whoop API connector (pull + webhook).

Docs: https://developer.whoop.com/api/

Recovery is tied to a sleep cycle; we attribute it to the night the sleep STARTED
(``sleep.start`` date), so a daytime exposure on day D aligns to that night (lag +1
for recovery via the lag table). Request the ``offline`` scope to get a refresh token.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx

from tessera.connectors.base import NormalizedBatch, NormalizedMetric, PullConnector

BASE = "https://api.prod.whoop.com/developer/v1"


class WhoopConnector(PullConnector):
    name = "whoop"

    def __init__(self, access_token: str | None) -> None:
        self.access_token = access_token

    @staticmethod
    def parse_recovery(payload: dict[str, Any], sleep_start_by_id: dict[str, dt.date]) -> list[NormalizedMetric]:
        """Parse a recovery collection. ``sleep_start_by_id`` maps sleep_id -> night-start date."""
        out: list[NormalizedMetric] = []
        for rec in payload.get("records", []):
            score = rec.get("score") or {}
            night = sleep_start_by_id.get(rec.get("sleep_id"))
            if night is None:
                night = _date(rec.get("created_at"))
            if night is None:
                continue
            if (rmssd := score.get("hrv_rmssd_milli")) is not None:
                out.append(NormalizedMetric("hrv_rmssd", night, float(rmssd), "whoop"))
            if (rhr := score.get("resting_heart_rate")) is not None:
                out.append(NormalizedMetric("resting_hr", night, float(rhr), "whoop"))
            if (rec_score := score.get("recovery_score")) is not None:
                out.append(NormalizedMetric("whoop_recovery", night, float(rec_score), "whoop"))
        return out

    @staticmethod
    def parse_sleep(payload: dict[str, Any]) -> tuple[dict[str, dt.date], list[NormalizedMetric]]:
        """Return (sleep_id -> night-start date, sleep_score metrics)."""
        starts: dict[str, dt.date] = {}
        metrics: list[NormalizedMetric] = []
        for rec in payload.get("records", []):
            night = _date(rec.get("start"))
            if night is None:
                continue
            starts[str(rec.get("id"))] = night
            perf = (rec.get("score") or {}).get("sleep_performance_percentage")
            if perf is not None:
                metrics.append(NormalizedMetric("sleep_score", night, float(perf), "whoop"))
        return starts, metrics

    def fetch(self, start: dt.date, end: dt.date) -> NormalizedBatch:
        if not self.access_token:
            return NormalizedBatch()
        headers = {"Authorization": f"Bearer {self.access_token}"}
        params = {"start": f"{start.isoformat()}T00:00:00.000Z", "end": f"{end.isoformat()}T00:00:00.000Z"}
        batch = NormalizedBatch()
        with httpx.Client(headers=headers, timeout=30) as client:
            sleep_json = _get(client, f"{BASE}/activity/sleep", params)
            starts, sleep_metrics = self.parse_sleep(sleep_json)
            batch.metrics += sleep_metrics
            rec_json = _get(client, f"{BASE}/recovery", params)
            batch.metrics += self.parse_recovery(rec_json, starts)
        return batch


def _get(client: httpx.Client, url: str, params: dict) -> dict:
    resp = client.get(url, params=params)
    resp.raise_for_status()
    return resp.json()


def _date(s: str | None) -> dt.date | None:
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
