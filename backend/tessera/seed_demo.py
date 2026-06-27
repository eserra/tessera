"""Seed the database with synthetic data and print the ranked effects.

    python -m tessera.seed_demo

Demonstrates the whole pipeline end-to-end (DB -> panel -> ranking -> phrasing)
without any real device data. After running, GET /effects returns the same result.
"""

from __future__ import annotations

import datetime as dt

from tessera.connectors.base import NormalizedBatch, NormalizedEvent, NormalizedMetric
from tessera.correlation.config import PRIMARY_METRIC
from tessera.correlation.forecast import PlannedDay, forecast_plan
from tessera.correlation.rank import rank_entities
from tessera.correlation.synth import generate_synthetic
from tessera.db.session import SessionLocal, init_db
from tessera.ingest.normalize import ingest_batch
from tessera.ingest.panel_builder import load_panel


def seed(session) -> None:
    metrics_in, exposures, names = generate_synthetic()
    batch = NormalizedBatch()
    for m in metrics_in:
        for day, value in m.values.items():
            batch.metrics.append(NormalizedMetric(m.metric_id, day, value, "oura"))
    for eid, days in exposures.items():
        for day in days:
            ts = dt.datetime.combine(day, dt.time(14, 0))
            batch.events.append(NormalizedEvent(
                kind="calendar", source="demo", started_at=ts, tz="Europe/Rome",
                entity_kind="person", entity_name=names[eid],
                entity_source="manual", entity_ref=eid,
            ))
    ingest_batch(session, batch)


def main() -> None:
    init_db()
    with SessionLocal() as session:
        seed(session)
        panel, names = load_panel(session)
        results = rank_entities(panel, PRIMARY_METRIC, entity_names=names)
        print(f"\n=== Effects on {PRIMARY_METRIC} ===")
        for r in results:
            if r.status != "ok":
                print(f"  ? {names.get(r.entity_id, r.entity_id):10s} {r.status}")
                continue
            tag = "notable" if r.notable else "exploratory"
            print(f"  {'+' if r.direction > 0 else '-'} {names.get(r.entity_id, r.entity_id):10s} "
                  f"{r.effect:+.2f}sigma  n={r.n_exp:2d}  {r.confidence:6s} {tag:11s} p={r.p:.3f}")
            for c in r.caveats:
                print(f"      caveat: {c}")

        _print_forecast(results, names)


def _print_forecast(results, names) -> None:
    """Show the prescriptive layer: plan a week, get an honest predicted trajectory."""
    # Plan three Tatiana days (the good lever) and one Tressia day (the bad one).
    # Real entity_ids are UUIDs, so resolve the friendly names the API exposes.
    eid = {name: i for i, name in names.items()}
    monday = dt.date(2025, 7, 21)
    plan = [
        PlannedDay(monday + dt.timedelta(days=0), [eid["Tatiana"]]),
        PlannedDay(monday + dt.timedelta(days=2), [eid["Tatiana"]]),
        PlannedDay(monday + dt.timedelta(days=4), [eid["Tatiana"], eid["Tressia"]]),
    ]
    fc = forecast_plan(results, plan, PRIMARY_METRIC, names=names)
    print(f"\n=== Forecast: a planned week on {PRIMARY_METRIC} ===")
    print(f"  POST /forecast  ->  {fc.summary}")
    for d in fc.daily:
        who = ", ".join(f"{names.get(e, e)} {c:+.2f}" for e, c in d.contributors)
        print(f"    {d.outcome_day}  {d.predicted_lift:+.2f}sigma  ({who})")
    for c in fc.caveats:
        print(f"      caveat: {c}")


if __name__ == "__main__":
    main()
