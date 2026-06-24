"""Persist a :class:`NormalizedBatch` into canonical rows.

Responsibilities (the connectors stay pure; this is the only place that writes):
  * resolve entities via the alias table (get-or-create, dedup-friendly)
  * append immutable ``raw_event`` rows
  * upsert daily ``exposure_day`` rows (aggregate dose per entity per local day)
  * insert ``metric_observation`` rows, ignoring duplicates
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from tessera.connectors.base import NormalizedBatch, NormalizedEvent, NormalizedMetric
from tessera.db.models import Entity, EntityAlias, ExposureDay, MetricObservation, RawEvent


def ingest_batch(session: Session, batch: NormalizedBatch) -> dict[str, int]:
    counts = {"metrics": 0, "events": 0, "exposures_touched": 0}
    for m in batch.metrics:
        if _insert_metric(session, m):
            counts["metrics"] += 1
    for e in batch.events:
        entity = _resolve_entity(session, e)
        session.add(_raw_event(e, entity.id))
        _upsert_exposure(session, entity.id, e)
        counts["events"] += 1
        counts["exposures_touched"] += 1
    session.commit()
    return counts


def _insert_metric(session: Session, m: NormalizedMetric) -> bool:
    exists = session.scalar(
        select(MetricObservation.id).where(
            MetricObservation.metric_id == m.metric_id,
            MetricObservation.day == m.day,
            MetricObservation.source == m.source,
            MetricObservation.segment == m.segment,
        )
    )
    if exists:
        return False
    session.add(MetricObservation(
        metric_id=m.metric_id, day=m.day, value=m.value,
        source=m.source, observed_at=m.observed_at, segment=m.segment,
    ))
    return True


def _resolve_entity(session: Session, e: NormalizedEvent) -> Entity:
    alias = session.scalar(
        select(EntityAlias).where(
            EntityAlias.source == e.entity_source, EntityAlias.source_ref == e.entity_ref
        )
    )
    if alias:
        return session.get(Entity, alias.entity_id)
    entity = Entity(kind=e.entity_kind, display_name=e.entity_name, canonical_key=e.entity_ref)
    session.add(entity)
    session.flush()
    session.add(EntityAlias(entity_id=entity.id, source=e.entity_source, source_ref=e.entity_ref))
    session.flush()  # make the alias visible to lookups for later events in the same batch
    return entity


def _raw_event(e: NormalizedEvent, entity_id: str) -> RawEvent:
    return RawEvent(
        entity_id=entity_id, kind=e.kind, source=e.source,
        started_at=_naive(e.started_at), ended_at=_naive(e.ended_at), tz=e.tz,
        confidence=e.confidence, payload=e.payload,
    )


def _upsert_exposure(session: Session, entity_id: str, e: NormalizedEvent) -> None:
    day = _local_day(e.started_at, e.tz)
    dose = _dose_minutes(e.started_at, e.ended_at)
    row = session.scalar(
        select(ExposureDay).where(ExposureDay.entity_id == entity_id, ExposureDay.day == day)
    )
    if row is None:
        session.add(ExposureDay(
            entity_id=entity_id, day=day, dose=dose, present=True,
            earliest_at=_naive(e.started_at), source_kinds=[e.kind],
            confidence=e.confidence if e.confidence is not None else 1.0,
        ))
        session.flush()  # visible to same-batch lookups for the same (entity, day)
        return
    row.dose += dose
    if e.started_at and (row.earliest_at is None or _naive(e.started_at) < row.earliest_at):
        row.earliest_at = _naive(e.started_at)
    if e.kind not in row.source_kinds:
        row.source_kinds = [*row.source_kinds, e.kind]


# --------------------------------------------------------------------------- #
def _local_day(ts: dt.datetime, tz: str) -> dt.date:
    if ts.tzinfo is None:
        return ts.date()
    return ts.astimezone(ZoneInfo(tz)).date()


def _dose_minutes(start: dt.datetime, end: dt.datetime | None) -> float:
    if end is None:
        return 1.0
    minutes = (end - start).total_seconds() / 60.0
    return max(minutes, 1.0)


def _naive(ts: dt.datetime | None) -> dt.datetime | None:
    """Strip tz for storage (we keep the IANA tz string separately)."""
    if ts is None:
        return None
    return ts.replace(tzinfo=None) if ts.tzinfo else ts
