"""Ranking: run the estimator across entities, add cross-entity caveats, FDR, sort.

Multiple-comparison control (BH-FDR) is applied to the PRIMARY metric only — secondary
metrics are confirmatory, never fished for the best-looking result per entity.
"""

from __future__ import annotations

import numpy as np

from tessera.correlation.config import DEFAULT_CONFIG, EngineConfig
from tessera.correlation.effects import MeanDiffEstimator
from tessera.correlation.estimator import EffectEstimator, EntityEffect
from tessera.correlation.panel import DailyPanel


def rank_entities(
    panel: DailyPanel,
    metric_id: str,
    estimator: EffectEstimator | None = None,
    entity_names: dict[str, str] | None = None,
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> list[EntityEffect]:
    """Return entity effects on ``metric_id``, ranked, with caveats and notable flags."""
    estimator = estimator or MeanDiffEstimator(cfg)
    names = entity_names or {}

    if not panel.has_metric(metric_id) or panel.history_days(metric_id) < cfg.min_history_days:
        return []  # unknown metric, or not enough baseline history to say anything honest yet

    results = [estimator.estimate(panel, eid, metric_id) for eid in panel.entity_ids]

    _add_coexposure_caveats(panel, results, names, cfg)

    ranked = [r for r in results if r.ranked]
    _apply_bh_fdr(ranked, cfg.fdr_q)

    # notable first, then by shrunken magnitude.
    ranked.sort(key=lambda r: (not r.notable, -abs(r.effect)))

    insufficient = [r for r in results if not r.ranked]
    return ranked + insufficient


def _apply_bh_fdr(results: list[EntityEffect], q: float) -> None:
    """Benjamini-Hochberg: set ``notable=True`` on effects passing FDR at level q."""
    scored = [r for r in results if r.p is not None]
    if not scored:
        return
    scored.sort(key=lambda r: r.p)
    m = len(scored)
    passing = 0
    for i, r in enumerate(scored, start=1):
        if r.p <= (i / m) * q:
            passing = i
    for i, r in enumerate(scored, start=1):
        r.notable = i <= passing


def _add_coexposure_caveats(
    panel: DailyPanel, results: list[EntityEffect], names: dict[str, str], cfg: EngineConfig
) -> None:
    """Flag entity pairs whose exposure days overlap too much to separate."""
    sets = {
        eid: set(np.flatnonzero((panel.exposure(eid) > 0).to_numpy()))
        for eid in panel.entity_ids
    }
    by_id = {r.entity_id: r for r in results}
    for eid, days in sets.items():
        if not days or eid not in by_id:
            continue
        best_other, best_j = None, 0.0
        for oid, odays in sets.items():
            if oid == eid or not odays:
                continue
            j = len(days & odays) / len(days | odays)
            if j > best_j:
                best_other, best_j = oid, j
        if best_other and best_j >= cfg.coexposure_jaccard:
            other = names.get(best_other, best_other)
            by_id[eid].caveats.append(
                f"Almost always co-occurs with '{other}' (overlap {best_j:.0%}) — "
                "can't separate their effects."
            )
