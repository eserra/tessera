"""Forecast API: what-if planning on top of the ranked effects.

POST a candidate plan (which people/places/activities you intend to be exposed
to on which upcoming days) and get back an honest predicted metric trajectory
with a 95% interval and the assumptions baked in. This is the prescriptive
counterpart to GET /effects.

Entities may be referenced by ``entity_id`` (as returned by /effects) or by
display name (case-insensitive) for convenience.
"""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tessera.correlation.config import PRIMARY_METRIC
from tessera.correlation.forecast import PlannedDay, forecast_plan
from tessera.correlation.rank import rank_entities
from tessera.db.session import get_session
from tessera.ingest.panel_builder import load_panel

router = APIRouter(prefix="/forecast", tags=["forecast"])


class PlanDayIn(BaseModel):
    date: dt.date
    entities: list[str] = Field(default_factory=list, description="entity_id or display name")


class ForecastRequest(BaseModel):
    metric: str = PRIMARY_METRIC
    include_exploratory: bool = False
    plan: list[PlanDayIn]


@router.post("")
def post_forecast(req: ForecastRequest, session: Session = Depends(get_session)) -> dict:
    panel, names = load_panel(session)
    results = rank_entities(panel, req.metric, entity_names=names)

    resolver = _name_resolver(names)
    plan = [
        PlannedDay(day=d.date, entity_ids=[resolver(e) for e in d.entities])
        for d in req.plan
    ]

    fc = forecast_plan(
        results, plan, req.metric,
        include_exploratory=req.include_exploratory, names=names,
    )

    def nm(eid: str) -> str:
        return names.get(eid, eid)

    return {
        "metric": fc.metric_id,
        "lag_days": fc.lag,
        "summary": fc.summary,
        "predicted_total_lift_sigma": round(fc.total_lift, 3),
        "ci95_sigma": [round(fc.ci_low, 3), round(fc.ci_high, 3)],
        "distinguishable_from_zero": fc.distinguishable_from_zero,
        "trajectory": [
            {
                "outcome_date": d.outcome_day.isoformat(),
                "predicted_lift_sigma": round(d.predicted_lift, 3),
                "contributors": [
                    {"entity": nm(eid), "entity_id": eid, "sigma": round(c, 3)}
                    for eid, c in d.contributors
                ],
            }
            for d in fc.daily
        ],
        "used": [{"entity": nm(e), "entity_id": e} for e in fc.used],
        "ignored": [{"entity": nm(e), "entity_id": e, "reason": why} for e, why in fc.ignored],
        "caveats": fc.caveats,
    }


def _name_resolver(names: dict[str, str]):
    """Map a user-supplied token (entity_id or display name) to an entity_id."""
    by_name = {v.lower(): k for k, v in names.items()}
    valid_ids = set(names)

    def resolve(token: str) -> str:
        if token in valid_ids:
            return token
        return by_name.get(token.lower(), token)

    return resolve
