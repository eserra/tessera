"""End-to-end DB path: ingest normalized records -> rows -> panel -> ranking."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select

from tessera.connectors.base import NormalizedBatch, NormalizedEvent, NormalizedMetric
from tessera.db.models import Entity, EntityAlias, ExposureDay, MetricObservation
from tessera.ingest.normalize import ingest_batch
from tessera.ingest.panel_builder import load_panel


def _event(name, ref, source, ts):
    return NormalizedEvent(
        kind="calendar", source="calendar", started_at=ts, tz="Europe/Rome",
        entity_kind="person", entity_name=name, entity_source=source, entity_ref=ref,
    )


def test_metric_dedup_on_reingest(session):
    m = NormalizedMetric("hrv_rmssd", dt.date(2025, 1, 10), 45.0, "oura")
    ingest_batch(session, NormalizedBatch(metrics=[m]))
    ingest_batch(session, NormalizedBatch(metrics=[m]))  # same row again
    assert session.scalar(select(func.count()).select_from(MetricObservation)) == 1


def test_entity_resolution_and_exposure_aggregation(session):
    ts = dt.datetime(2025, 1, 10, 14, 0)
    # Two events for the same attendee on the same day -> one entity, one exposure row.
    ingest_batch(session, NormalizedBatch(events=[
        _event("Tatiana", "tatiana@x.com", "calendar_attendee", ts),
        _event("Tatiana", "tatiana@x.com", "calendar_attendee", ts + dt.timedelta(hours=2)),
    ]))
    assert session.scalar(select(func.count()).select_from(Entity)) == 1
    assert session.scalar(select(func.count()).select_from(EntityAlias)) == 1
    exposures = session.scalars(select(ExposureDay)).all()
    assert len(exposures) == 1
    assert exposures[0].day == dt.date(2025, 1, 10)


def test_load_panel_roundtrip(session):
    # A few metrics + one exposure should build a panel with the right entity/metric.
    metrics = [NormalizedMetric("hrv_rmssd", dt.date(2025, 1, 1) + dt.timedelta(d), 50.0, "oura")
               for d in range(40)]
    ingest_batch(session, NormalizedBatch(metrics=metrics))
    ingest_batch(session, NormalizedBatch(events=[
        _event("Tatiana", "tatiana@x.com", "calendar_attendee", dt.datetime(2025, 1, 5, 12))
    ]))
    panel, names = load_panel(session)
    assert "hrv_rmssd" in panel.metrics
    assert len(panel.entity_ids) == 1
    assert "Tatiana" in names.values()
