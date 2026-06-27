"""Effects API: ranked entity effects + a plain-English summary.

The summary is the "more Tatiana, less Tressia" phrasing layer — built strictly from
the engine's structured output, with every caveat preserved (the honesty is the point).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from tessera.correlation.config import PRIMARY_METRIC
from tessera.correlation.estimator import EntityEffect
from tessera.correlation.rank import rank_entities
from tessera.db.session import get_session
from tessera.ingest.panel_builder import load_panel

router = APIRouter(prefix="/effects", tags=["effects"])


@router.get("")
def get_effects(
    metric: str = Query(PRIMARY_METRIC, description="metric_id, e.g. hrv_rmssd"),
    session: Session = Depends(get_session),
) -> dict:
    panel, names = load_panel(session)
    results = rank_entities(panel, metric, entity_names=names)
    rows = [_row(r, names) for r in results]
    return {
        "metric": metric,
        "summary": _summary(results, names),
        "results": rows,
    }


def _row(r: EntityEffect, names: dict[str, str]) -> dict:
    return {
        "entity": names.get(r.entity_id, r.entity_id),
        "entity_id": r.entity_id,
        "status": r.status,
        "effect_sigma": round(r.effect, 3),
        "effect_raw_sigma": round(r.effect_raw, 3),
        "se_sigma": round(r.se, 3),
        "direction": r.direction,
        "n_exposed": r.n_exp,
        "n_effective": round(r.n_eff, 2),
        "p_value": None if r.p is None else round(r.p, 4),
        "confidence": r.confidence,
        "notable": r.notable,
        "caveats": r.caveats,
    }


def _summary(results: list[EntityEffect], names: dict[str, str]) -> str:
    """Compose 'you need more X and less Y' from notable, ranked effects."""
    notable = [r for r in results if r.ranked and r.notable]
    more = [names.get(r.entity_id, r.entity_id) for r in notable if r.direction > 0][:2]
    less = [names.get(r.entity_id, r.entity_id) for r in notable if r.direction < 0][:2]
    if not more and not less:
        ranked = [r for r in results if r.ranked]
        if not ranked:
            return "Not enough data yet to draw conclusions — keep syncing."
        return "No statistically notable people/places/activities yet — signals are still weak."
    parts = []
    if more:
        parts.append("more " + " and ".join(more))
    if less:
        parts.append("less " + " and ".join(less))
    return "You need " + ", ".join(parts) + "."
