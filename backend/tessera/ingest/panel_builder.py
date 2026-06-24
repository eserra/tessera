"""Build a :class:`DailyPanel` from persisted DB rows.

Keeps the correlation package DB-independent. Multi-source reconciliation for v1 uses
a fixed source priority per metric/day (cleaner than averaging incompatible raw sensor
values); proper per-source z-averaging is a future enhancement.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from tessera.correlation.config import DEFAULT_CONFIG, EngineConfig
from tessera.correlation.panel import DailyPanel, MetricInput, build_panel
from tessera.db.models import Entity, ExposureDay, MetricDef, MetricObservation

SOURCE_PRIORITY = {"oura": 3, "whoop": 2, "healthkit": 1}


def load_panel(session: Session, cfg: EngineConfig = DEFAULT_CONFIG) -> tuple[DailyPanel, dict[str, str]]:
    directions = {m.id: m.direction for m in session.scalars(select(MetricDef)).all()}

    # metric_id -> day -> (priority, value)
    best: dict[str, dict] = defaultdict(dict)
    for obs in session.scalars(select(MetricObservation)).all():
        prio = SOURCE_PRIORITY.get(obs.source, 0)
        cur = best[obs.metric_id].get(obs.day)
        if cur is None or prio > cur[0]:
            best[obs.metric_id][obs.day] = (prio, obs.value)

    metrics = [
        MetricInput(mid, directions.get(mid, 1), {d: v for d, (_, v) in days.items()})
        for mid, days in best.items()
    ]

    # Fold soft-merged entities into their target.
    target = {e.id: (e.merged_into or e.id) for e in session.scalars(select(Entity)).all()}
    names = {e.id: e.display_name for e in session.scalars(select(Entity)).all()}
    exposures: dict[str, dict] = defaultdict(dict)
    for ex in session.scalars(select(ExposureDay)).all():
        eid = target.get(ex.entity_id, ex.entity_id)
        exposures[eid][ex.day] = exposures[eid].get(ex.day, 0.0) + ex.dose

    return build_panel(metrics, dict(exposures), cfg), names
