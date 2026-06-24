"""People / face-presence connector (push).

Privacy-critical: face *clustering happens on-device* in the iOS app. Only opaque
presence events leave the phone — never photos or biometric face templates::

    {"events": [
        {"cluster_id": "cluster_42", "timestamp": "2025-01-10T15:00:00Z",
         "confidence": 0.91, "label": "Tatiana"}
    ]}

A cluster maps to one ``person`` entity via alias source ``face_cluster``. The user
later names/merges clusters and links them to calendar-derived people (``merged_into``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from tessera.config import get_settings
from tessera.connectors.base import NormalizedBatch, NormalizedEvent, PushConnector


class PeopleConnector(PushConnector):
    name = "people"

    def __init__(self, tz: str | None = None) -> None:
        self.tz = tz or get_settings().user_timezone

    def normalize(self, payload: dict[str, Any]) -> NormalizedBatch:
        batch = NormalizedBatch()
        for e in payload.get("events", []):
            ts = _dt(e.get("timestamp"))
            cluster = e.get("cluster_id")
            if ts is None or not cluster:
                continue
            name = e.get("label") or cluster
            batch.events.append(NormalizedEvent(
                kind="face_presence", source="photos", started_at=ts, tz=self.tz,
                entity_kind="person", entity_name=name,
                entity_source="face_cluster", entity_ref=str(cluster),
                confidence=e.get("confidence"),
                payload={"cluster_id": cluster},
            ))
        return batch


def _dt(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
