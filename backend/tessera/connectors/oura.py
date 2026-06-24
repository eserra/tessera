"""Oura API v2 connector (pull).

Docs: https://cloud.ouraring.com/v2/docs

Day-attribution invariant: Oura reports ``day`` as the morning you wake up, so the
night STARTED on ``day - 1``. We store ``metric.day = oura_day - 1`` so a daytime
exposure on day D aligns to that night's recovery (lag 0).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx

from tessera.connectors.base import NormalizedBatch, NormalizedMetric, PullConnector

BASE = "https://api.ouraring.com/v2/usercollection"


class OuraConnector(PullConnector):
    name = "oura"

    def __init__(self, access_token: str | None) -> None:
        self.access_token = access_token

    # -- pure parsing (unit-tested without network) ----------------------- #
    @staticmethod
    def parse_sleep(payload: dict[str, Any]) -> list[NormalizedMetric]:
        out: list[NormalizedMetric] = []
        for doc in payload.get("data", []):
            night = _night_start(doc.get("day"))
            if night is None:
                continue
            if (hrv := doc.get("average_hrv")) is not None:
                out.append(NormalizedMetric("hrv_rmssd", night, float(hrv), "oura"))
            if (rhr := doc.get("lowest_heart_rate")) is not None:
                out.append(NormalizedMetric("resting_hr", night, float(rhr), "oura"))
        return out

    @staticmethod
    def parse_daily_sleep(payload: dict[str, Any]) -> list[NormalizedMetric]:
        out = []
        for doc in payload.get("data", []):
            night = _night_start(doc.get("day"))
            if night is not None and (score := doc.get("score")) is not None:
                out.append(NormalizedMetric("sleep_score", night, float(score), "oura"))
        return out

    @staticmethod
    def parse_readiness(payload: dict[str, Any]) -> list[NormalizedMetric]:
        out = []
        for doc in payload.get("data", []):
            night = _night_start(doc.get("day"))
            if night is not None and (score := doc.get("score")) is not None:
                out.append(NormalizedMetric("oura_readiness", night, float(score), "oura"))
        return out

    @staticmethod
    def parse_stress(payload: dict[str, Any]) -> list[NormalizedMetric]:
        out = []
        for doc in payload.get("data", []):
            day = _parse_date(doc.get("day"))
            # daily_stress is attributed to the day itself (daytime), lag handled per-metric.
            if day is not None and (hi := doc.get("stress_high")) is not None:
                out.append(NormalizedMetric("oura_stress", day, float(hi), "oura"))
        return out

    # -- network ---------------------------------------------------------- #
    def fetch(self, start: dt.date, end: dt.date) -> NormalizedBatch:
        if not self.access_token:
            return NormalizedBatch()
        params = {"start_date": start.isoformat(), "end_date": end.isoformat()}
        headers = {"Authorization": f"Bearer {self.access_token}"}
        batch = NormalizedBatch()
        with httpx.Client(headers=headers, timeout=30) as client:
            batch.metrics += self.parse_sleep(_get(client, f"{BASE}/sleep", params))
            batch.metrics += self.parse_daily_sleep(_get(client, f"{BASE}/daily_sleep", params))
            batch.metrics += self.parse_readiness(_get(client, f"{BASE}/daily_readiness", params))
            batch.metrics += self.parse_stress(_get(client, f"{BASE}/daily_stress", params))
        return batch


def _get(client: httpx.Client, url: str, params: dict) -> dict:
    resp = client.get(url, params=params)
    resp.raise_for_status()
    return resp.json()


def _parse_date(s: str | None) -> dt.date | None:
    return dt.date.fromisoformat(s) if s else None


def _night_start(day: str | None) -> dt.date | None:
    d = _parse_date(day)
    return d - dt.timedelta(days=1) if d else None
