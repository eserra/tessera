"""Connector contract.

Every source — pull (Oura/Whoop/Calendar) or push (HealthKit/face presence) —
normalizes its raw payloads into the same two canonical record types so the rest
of the pipeline is source-agnostic:

* :class:`NormalizedMetric` -> ``metric_observation`` rows (outcomes)
* :class:`NormalizedEvent`   -> ``raw_event`` rows (-> resolved into exposures)

A connector NEVER writes to the DB itself; it returns normalized records and the
ingest layer (:mod:`tessera.ingest.normalize`) persists + dedupes them. This keeps
connectors pure and trivially unit-testable against recorded payloads.
"""

from __future__ import annotations

import abc
import datetime as dt
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class NormalizedMetric:
    """A single daily wearable outcome value."""

    metric_id: str  # must match a MetricDef.id (e.g. "hrv_rmssd")
    day: dt.date  # user-local day the sleep/recovery window STARTED in
    value: float
    source: str  # "oura" | "whoop" | "healthkit"
    observed_at: dt.datetime | None = None
    segment: str = "daily"


@dataclass(slots=True)
class NormalizedEvent:
    """A life event that implies exposure to a person / place / activity."""

    kind: str  # calendar | face_presence | place_visit | activity
    source: str
    started_at: dt.datetime
    tz: str
    # Entity resolution hints — the ingest layer turns these into an Entity + alias.
    entity_kind: str  # person | place | activity
    entity_name: str
    entity_source: str  # alias source: calendar_attendee | face_cluster | place | manual
    entity_ref: str  # alias source_ref: email | cluster_id | place_id | normalized name
    ended_at: dt.datetime | None = None
    confidence: float | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class NormalizedBatch:
    metrics: list[NormalizedMetric] = field(default_factory=list)
    events: list[NormalizedEvent] = field(default_factory=list)


class PullConnector(abc.ABC):
    """A source we poll on a schedule (cloud REST APIs)."""

    name: str

    @abc.abstractmethod
    def fetch(self, start: dt.date, end: dt.date) -> NormalizedBatch:
        """Return all metrics/events for ``[start, end]`` already normalized."""


class PushConnector(abc.ABC):
    """A source that posts to us (the iOS app: HealthKit samples, face presence)."""

    name: str

    @abc.abstractmethod
    def normalize(self, payload: dict[str, Any]) -> NormalizedBatch:
        """Turn one inbound HTTP payload into normalized records."""
