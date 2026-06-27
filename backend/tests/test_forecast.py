"""Forecast (actionability layer) tests.

Validates that the prescriptive layer is *honest*: it plans only with reliable
levers, respects the lag, propagates uncertainty into a 95% interval, and refuses
to overclaim when the predicted change can't be told apart from zero.
"""

from __future__ import annotations

import datetime as dt

from tessera.correlation.config import LAG_TABLE
from tessera.correlation.estimator import EntityEffect
from tessera.correlation.forecast import PlannedDay, forecast_plan
from tessera.correlation.panel import build_panel
from tessera.correlation.rank import rank_entities
from tessera.correlation.synth import generate_synthetic

METRIC = "hrv_rmssd"


def _ranked():
    metrics, exposures, names = generate_synthetic()
    panel = build_panel(metrics, exposures)
    return rank_entities(panel, METRIC, entity_names=names), names


def _eff(eid, *, effect, se, notable=True, status="ok", metric=METRIC):
    return EntityEffect(
        entity_id=eid, metric_id=metric, estimator_version="test",
        effect=effect, effect_raw=effect, se=se, direction=1 if effect >= 0 else -1,
        n_exp=20, n_unexp=40, n_eff=15.0, p=0.01, confidence="high",
        notable=notable, status=status,
    )


def test_estimator_emits_a_positive_standard_error():
    ranked, _ = _ranked()
    tatiana = next(r for r in ranked if r.entity_id == "tatiana")
    assert tatiana.se > 0  # a real estimate must carry uncertainty


def test_more_good_days_predicts_a_larger_gain():
    ranked, names = _ranked()
    day = dt.date(2025, 7, 21)
    one = forecast_plan(ranked, [PlannedDay(day, ["tatiana"])], METRIC, names=names)
    three = forecast_plan(
        ranked,
        [PlannedDay(day + dt.timedelta(days=i), ["tatiana"]) for i in range(3)],
        METRIC, names=names,
    )
    assert three.total_lift > one.total_lift > 0


def test_lag_shifts_the_outcome_day():
    # oura_readiness has lag +1: an exposure on D lands on the outcome of D+1.
    assert LAG_TABLE["oura_readiness"] == 1
    eff = _eff("x", effect=0.5, se=0.1, metric="oura_readiness")
    day = dt.date(2025, 7, 21)
    fc = forecast_plan([eff], [PlannedDay(day, ["x"])], "oura_readiness")
    assert fc.lag == 1
    assert fc.daily[0].outcome_day == day + dt.timedelta(days=1)


def test_notable_negative_lever_drags_the_forecast_down():
    pos = _eff("good", effect=0.6, se=0.05)
    neg = _eff("bad", effect=-0.9, se=0.05)
    day = dt.date(2025, 7, 21)
    fc = forecast_plan([pos, neg], [PlannedDay(day, ["good", "bad"])], METRIC)
    assert fc.total_lift < 0
    assert "drop" in fc.summary.lower()


def test_insufficient_and_non_notable_entities_are_ignored():
    notable = _eff("keep", effect=0.5, se=0.05, notable=True)
    noise = _eff("noise", effect=2.0, se=0.05, notable=False)  # huge but not notable
    missing = _eff("missing", effect=0.0, se=0.0, status="insufficient_data")
    day = dt.date(2025, 7, 21)
    fc = forecast_plan(
        [notable, noise, missing],
        [PlannedDay(day, ["keep", "noise", "missing"])],
        METRIC,
    )
    assert fc.used == ["keep"]
    ignored_ids = {eid for eid, _ in fc.ignored}
    assert ignored_ids == {"noise", "missing"}
    # The non-notable effect must NOT have moved the prediction.
    assert fc.total_lift == notable.effect


def test_include_exploratory_folds_in_non_notable_effects():
    noise = _eff("noise", effect=0.4, se=0.05, notable=False)
    day = dt.date(2025, 7, 21)
    plan = [PlannedDay(day, ["noise"])]
    without = forecast_plan([noise], plan, METRIC)
    with_expl = forecast_plan([noise], plan, METRIC, include_exploratory=True)
    assert without.used == [] and without.total_lift == 0
    assert with_expl.used == ["noise"]
    assert any("hypothesis" in c.lower() for c in with_expl.caveats)


def test_wide_uncertainty_is_not_distinguishable_from_zero():
    # A modest effect with a large SE: interval must straddle zero, and the
    # summary must say so rather than promising a gain.
    eff = _eff("shaky", effect=0.3, se=0.5)
    day = dt.date(2025, 7, 21)
    fc = forecast_plan([eff], [PlannedDay(day, ["shaky"])], METRIC)
    assert fc.ci_low < 0 < fc.ci_high
    assert not fc.distinguishable_from_zero
    assert "crosses zero" in fc.summary.lower()


def test_uncertainty_scales_with_repeated_exposure():
    eff = _eff("x", effect=0.5, se=0.1)
    day = dt.date(2025, 7, 21)
    one = forecast_plan([eff], [PlannedDay(day, ["x"])], METRIC)
    three = forecast_plan(
        [eff], [PlannedDay(day + dt.timedelta(days=i), ["x"]) for i in range(3)], METRIC
    )
    one_half = one.ci_high - one.total_lift
    three_half = three.ci_high - three.total_lift
    # Same estimate reused 3x -> interval widens ~3x (fully correlated), not sqrt(3).
    assert abs(three_half - 3 * one_half) < 1e-9


def test_empty_plan_has_no_levers():
    ranked, names = _ranked()
    fc = forecast_plan(ranked, [], METRIC, names=names)
    assert fc.used == []
    assert "no reliable levers" in fc.summary.lower()
