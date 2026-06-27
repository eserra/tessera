"""Forecast — the honesty-first actionability layer.

The estimator answers a *diagnostic* question ("who raises/lowers my HRV?").
This module answers the *prescriptive* one the README calls the next phase:

    "If next week looks like THIS plan, what happens to my HRV — and how sure
     can I honestly be?"

It is deliberately conservative. A single user's effects are noisy, sparse and
estimated, so a forecast that quoted a point number would be a horoscope with a
decimal point. Instead every prediction carries:

* a 95% interval propagated from each effect's standard error (so a plan whose
  predicted gain can't be distinguished from zero says so, loudly);
* the lag model (an exposure on day D lands on the outcome of day ``D + lag``);
* the assumptions it cannot escape (effects add linearly and stay stable;
  co-occurring people can't be separated) surfaced as caveats, never hidden.

It consumes the *exact same* :class:`EntityEffect` objects the ranker already
produces — no new estimation, no new fishing.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

from tessera.correlation.config import DEFAULT_LAG, LAG_TABLE
from tessera.correlation.estimator import EntityEffect

Z_95 = 1.96  # normal-approx multiplier for a two-sided 95% interval


@dataclass(slots=True)
class PlannedDay:
    """One day of a candidate plan: which entities you intend to be exposed to."""

    day: dt.date
    entity_ids: list[str]


@dataclass(slots=True)
class DayForecast:
    outcome_day: dt.date
    predicted_lift: float  # personal-sigma units on the residualized metric
    contributors: list[tuple[str, float]]  # (entity_id, signed contribution), big-first


@dataclass(slots=True)
class Forecast:
    metric_id: str
    lag: int
    total_lift: float
    ci_low: float
    ci_high: float
    daily: list[DayForecast]
    used: list[str]  # entity_ids whose effects drove the forecast
    ignored: list[tuple[str, str]]  # (entity_id, human reason)
    summary: str
    caveats: list[str] = field(default_factory=list)

    @property
    def distinguishable_from_zero(self) -> bool:
        """True only if the whole 95% interval sits on one side of zero."""
        return self.ci_low > 0 or self.ci_high < 0


def forecast_plan(
    effects: list[EntityEffect],
    plan: list[PlannedDay],
    metric_id: str,
    *,
    include_exploratory: bool = False,
    names: dict[str, str] | None = None,
) -> Forecast:
    """Predict the metric trajectory for ``plan`` from already-estimated ``effects``.

    By default only **notable** effects (those that survived FDR) are used as
    levers — you should not plan your week around noise. Pass
    ``include_exploratory=True`` to also fold in ranked-but-not-notable effects;
    they are then flagged in the caveats as speculative.
    """
    names = names or {}
    lag = LAG_TABLE.get(metric_id, DEFAULT_LAG)
    by_id = {e.entity_id: e for e in effects if e.metric_id == metric_id}

    used: list[str] = []
    ignored: list[tuple[str, str]] = []
    planned_ids = {eid for d in plan for eid in d.entity_ids}
    for eid in sorted(planned_ids):
        eff = by_id.get(eid)
        if eff is None or not eff.ranked:
            ignored.append((eid, "no reliable effect yet (insufficient shared days)"))
        elif eff.notable or include_exploratory:
            used.append(eid)
        else:
            ignored.append((eid, "effect not statistically notable — ignored as noise"))

    used_set = set(used)

    # Per-day predicted lift: an exposure on day D contributes to the outcome of
    # day D + lag, so the trajectory is the plan shifted forward by the lag.
    by_outcome: dict[dt.date, list[tuple[str, float]]] = {}
    counts: dict[str, int] = {}
    for d in plan:
        outcome_day = d.day + dt.timedelta(days=lag)
        for eid in d.entity_ids:
            if eid not in used_set:
                continue
            contrib = by_id[eid].effect
            by_outcome.setdefault(outcome_day, []).append((eid, contrib))
            counts[eid] = counts.get(eid, 0) + 1

    daily = [
        DayForecast(
            outcome_day=day,
            predicted_lift=sum(c for _, c in contribs),
            contributors=sorted(contribs, key=lambda t: -abs(t[1])),
        )
        for day, contribs in sorted(by_outcome.items())
    ]

    total_lift = sum(by_id[eid].effect * n for eid, n in counts.items())

    # Uncertainty propagation. An entity's effect estimate is reused on every day
    # it appears, so its uncertainty scales by the count (perfectly correlated
    # across its own days); distinct entities are treated as independent.
    total_var = sum((by_id[eid].se * n) ** 2 for eid, n in counts.items())
    half = Z_95 * math.sqrt(total_var)
    ci_low, ci_high = total_lift - half, total_lift + half

    caveats = _forecast_caveats(used, by_id, include_exploratory)
    summary = _summary(total_lift, ci_low, ci_high, used, ignored, by_id, names)

    return Forecast(
        metric_id=metric_id, lag=lag, total_lift=total_lift,
        ci_low=ci_low, ci_high=ci_high, daily=daily,
        used=used, ignored=ignored, summary=summary, caveats=caveats,
    )


def _forecast_caveats(
    used: list[str], by_id: dict[str, EntityEffect], include_exploratory: bool
) -> list[str]:
    caveats = [
        "Predictions assume effects add up linearly and stay stable over time — "
        "neither is guaranteed for a single person.",
    ]
    if include_exploratory:
        caveats.append(
            "Includes exploratory (not statistically notable) effects — treat the "
            "forecast as a hypothesis to test, not a promise."
        )
    # Surface any co-exposure collinearity already detected by the ranker: if a
    # planned entity can't be separated from another, the plan can't either.
    coexposed = [
        by_id[eid] for eid in used
        if any("can't separate" in c for c in by_id[eid].caveats)
    ]
    if coexposed:
        caveats.append(
            "Some planned entities almost always co-occur, so their individual "
            "contributions below are not independently identifiable."
        )
    return caveats


def _summary(
    total: float,
    lo: float,
    hi: float,
    used: list[str],
    ignored: list[tuple[str, str]],
    by_id: dict[str, EntityEffect],
    names: dict[str, str],
) -> str:
    if not used:
        return (
            "No reliable levers to plan with yet — none of the planned people/places "
            "have a notable effect. Keep syncing, or retry with exploratory effects."
        )

    def nm(eid: str) -> str:
        return names.get(eid, eid)

    sigma = f"{total:+.2f}σ (95% CI [{lo:+.2f}, {hi:+.2f}])"
    distinguishable = lo > 0 or hi < 0

    if total > 0 and distinguishable:
        lead = f"This plan predicts a net **gain** of {sigma} on the residualized metric."
    elif total < 0 and distinguishable:
        lead = f"Heads up: this plan predicts a net **drop** of {sigma}."
    else:
        lead = (
            f"This plan predicts {sigma} — but the interval crosses zero, so the net "
            "effect is not distinguishable from no change. Treat it as a hypothesis."
        )

    # The single biggest lever in each direction, to make the advice actionable.
    levers = sorted(used, key=lambda e: by_id[e].effect)
    worst, best = by_id[levers[0]], by_id[levers[-1]]
    tips = []
    if best.effect > 0:
        tips.append(f"more **{nm(best.entity_id)}** ({best.effect:+.2f}σ/day)")
    if worst.effect < 0:
        tips.append(f"less **{nm(worst.entity_id)}** ({worst.effect:+.2f}σ/day)")
    tip = f" Biggest levers: {', '.join(tips)}." if tips else ""

    skipped = ""
    if ignored:
        skipped = f" Ignored {len(ignored)} planned entity(ies) with no reliable signal."

    return lead + tip + skipped
