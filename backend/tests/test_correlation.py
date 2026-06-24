"""Primary methodology test: recover planted effects AND flag the weekend confound.

This validates the whole correlation framework on synthetic data, before any real
device data exists.
"""

from __future__ import annotations

from tessera.correlation.panel import build_panel
from tessera.correlation.rank import rank_entities
from tessera.correlation.synth import generate_synthetic


def _run():
    metrics, exposures, names = generate_synthetic()
    panel = build_panel(metrics, exposures)
    results = rank_entities(panel, "hrv_rmssd", entity_names=names)
    return {r.entity_id: r for r in results}


def test_recovers_positive_effect_for_tatiana():
    r = _run()["tatiana"]
    assert r.status == "ok"
    assert r.effect > 0  # planted +6 HRV
    assert r.direction == 1
    assert r.notable  # large effect over 18 days should pass FDR
    # Tatiana is spread across all days -> no weekend confound caveat.
    assert not any("weekend" in c.lower() for c in r.caveats)


def test_recovers_negative_effect_for_tressia_with_weekend_caveat():
    r = _run()["tressia"]
    assert r.status == "ok"
    assert r.effect < 0  # planted -8 HRV survives residualization
    assert r.direction == -1
    # Seen only on weekends -> must be flagged as confounded.
    assert any("weekend" in c.lower() for c in r.caveats)


def test_low_n_entity_is_insufficient_data():
    r = _run()["marco"]
    assert r.status == "insufficient_data"
    assert r.n_exp < 5


def test_history_gate_blocks_short_series():
    # Only 30 days of history -> below the 60-day gate -> no rankings.
    metrics, exposures, names = generate_synthetic(days=30)
    panel = build_panel(metrics, exposures)
    assert rank_entities(panel, "hrv_rmssd", entity_names=names) == []


def test_effect_is_shrunken_relative_to_raw():
    r = _run()["tatiana"]
    # Shrinkage pulls the reported effect toward zero vs the raw mean difference.
    assert abs(r.effect) < abs(r.effect_raw)
