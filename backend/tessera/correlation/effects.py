"""v1 estimator: exposed-vs-unexposed mean difference on residualized z-scores.

Honest about a single user's sparse, autocorrelated data:
* Bayesian shrinkage toward zero (pseudo-count K) demotes low-N entities gracefully.
* Block-circular permutation gives a significance p-value that preserves weekly
  autocorrelation under the null.
* Effective N deflation accounts for day-to-day serial correlation.
* Caveats (weekend confound, reverse causality) are attached, never hidden.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tessera.correlation.config import DEFAULT_LAG, LAG_TABLE
from tessera.correlation.estimator import EffectEstimator, EntityEffect
from tessera.correlation.panel import DailyPanel


class MeanDiffEstimator(EffectEstimator):
    version = "meandiff-v1"

    def estimate(self, panel: DailyPanel, entity_id: str, metric_id: str) -> EntityEffect:
        cfg = self.config
        lag = LAG_TABLE.get(metric_id, DEFAULT_LAG)

        aligned = panel.aligned_outcome(metric_id, lag)
        dose = panel.exposure(entity_id)
        valid = aligned.notna()

        exposed_mask = valid & (dose > 0)
        unexposed_mask = valid & (dose <= 0)
        n_exp = int(exposed_mask.sum())
        n_unexp = int(unexposed_mask.sum())

        if n_exp < cfg.min_exposed or n_unexp < cfg.min_unexposed:
            return EntityEffect(
                entity_id=entity_id, metric_id=metric_id, estimator_version=self.version,
                effect=0.0, effect_raw=0.0, se=0.0, direction=0, n_exp=n_exp, n_unexp=n_unexp,
                n_eff=0.0, p=None, confidence="low", status="insufficient_data",
                caveats=[f"Not enough shared days yet (need {cfg.min_exposed}, have {n_exp})."],
            )

        out = aligned[valid].to_numpy()
        exp_idx = exposed_mask[valid].to_numpy()
        effect_raw = _mean_diff(out, exp_idx)

        # Autocorrelation-deflated effective N (both arms — serial correlation inflates
        # the apparent sample size of each group, so the SE must use the deflated counts).
        rho = _lag1_autocorr(aligned[valid])
        deflate = (1.0 - rho) / (1.0 + rho)
        n_eff = float(np.clip(n_exp * deflate, 1.0, n_exp))
        n_eff_unexp = float(np.clip(n_unexp * deflate, 1.0, n_unexp))

        # Bayesian shrinkage toward zero effect. The shrinkage factor scales the
        # estimator linearly, so the SE is scaled by the same factor.
        shrink = n_eff / (n_eff + cfg.shrinkage_k)
        effect_s = effect_raw * shrink
        se_s = _mean_diff_se(out, exp_idx, n_eff, n_eff_unexp) * shrink

        # Block-circular permutation null (preserves serial structure of labels).
        p = _block_permutation_p(out, exp_idx, effect_raw, cfg.block_length, cfg.n_permutations)

        caveats: list[str] = []
        wk = _weekend_caveat(panel, exposed_mask, cfg)
        if wk:
            caveats.append(wk)
        rev = _reverse_causality_caveat(panel, entity_id, metric_id, lag, dose, effect_raw, cfg)
        if rev:
            caveats.append(rev)

        return EntityEffect(
            entity_id=entity_id, metric_id=metric_id, estimator_version=self.version,
            effect=float(effect_s), effect_raw=float(effect_raw), se=float(se_s),
            direction=int(np.sign(effect_s)), n_exp=n_exp, n_unexp=n_unexp,
            n_eff=n_eff, p=float(p), confidence=_confidence(n_exp, cfg), caveats=caveats,
        )


# --------------------------------------------------------------------------- #
# Statistical primitives
# --------------------------------------------------------------------------- #
def _mean_diff(out: np.ndarray, exposed: np.ndarray) -> float:
    a = out[exposed]
    b = out[~exposed]
    if a.size == 0 or b.size == 0:
        return 0.0
    return float(a.mean() - b.mean())


def _mean_diff_se(out: np.ndarray, exposed: np.ndarray, n_eff_exp: float, n_eff_unexp: float) -> float:
    """SE of the exposed-minus-unexposed mean difference, on effective (deflated) N.

    Welch-style pooled standard error using each arm's variance but the
    autocorrelation-deflated sample sizes — so serially correlated days don't
    fake a tight confidence interval.
    """
    a = out[exposed]
    b = out[~exposed]
    if a.size < 2 or b.size < 2:
        return 0.0
    va = float(np.var(a, ddof=1))
    vb = float(np.var(b, ddof=1))
    return float(np.sqrt(va / max(n_eff_exp, 1.0) + vb / max(n_eff_unexp, 1.0)))


def _lag1_autocorr(series: pd.Series) -> float:
    x = series.to_numpy()
    if x.size < 3:
        return 0.0
    a, b = x[:-1], x[1:]
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return 0.0
    r = float(np.corrcoef(a, b)[0, 1])
    return max(0.0, min(r, 0.95))  # negative/None autocorr -> no inflation; cap to avoid blowup


def _block_permutation_p(
    out: np.ndarray, exposed: np.ndarray, observed: float, block: int, n_perm: int,
    seed: int = 12345,
) -> float:
    """Two-sided p via circular block rotation of exposure labels."""
    rng = np.random.default_rng(seed)
    n = out.size
    labels = exposed.astype(bool)
    hits = 0
    obs = abs(observed)
    for _ in range(n_perm):
        shift = int(rng.integers(block, max(block + 1, n)))  # rotate by >= one block
        perm = np.roll(labels, shift)
        null = _mean_diff(out, perm)
        if abs(null) >= obs:
            hits += 1
    return (1 + hits) / (n_perm + 1)


def _confidence(n_exp: int, cfg) -> str:
    for threshold, label in cfg.conf_bands:
        if n_exp >= threshold:
            return label
    return "low"


# --------------------------------------------------------------------------- #
# Caveats
# --------------------------------------------------------------------------- #
def _weekend_caveat(panel: DailyPanel, exposed_mask: pd.Series, cfg) -> str | None:
    is_weekend = panel.is_weekend
    base = float(is_weekend[exposed_mask.index].mean())  # base rate over panel
    exp_frac = float(is_weekend[exposed_mask].mean()) if exposed_mask.any() else 0.0
    if exp_frac - base > cfg.weekend_excess:
        return (
            f"You mostly see this on weekends ({exp_frac:.0%} of shared days vs "
            f"{base:.0%} overall) — the effect may be the weekend, not the entity."
        )
    return None


def _reverse_causality_caveat(
    panel: DailyPanel, entity_id: str, metric_id: str, lag: int,
    dose: pd.Series, effect_raw: float, cfg,
) -> str | None:
    """Does the day BEFORE exposure already look good? Then direction is suspect."""
    pre = panel.resid(metric_id).shift(-(lag - 1))  # outcome one day earlier than the aligned one
    valid = pre.notna()
    exp = valid & (dose > 0)
    unexp = valid & (dose <= 0)
    if exp.sum() < cfg.min_exposed or unexp.sum() < cfg.min_unexposed:
        return None
    pre_effect = float(pre[exp].mean() - pre[unexp].mean())
    if abs(effect_raw) > 1e-9 and np.sign(pre_effect) == np.sign(effect_raw):
        if abs(pre_effect) >= cfg.reverse_ratio * abs(effect_raw):
            return (
                "Good days may lead you to this rather than the other way around "
                "(the day before already trends the same direction)."
            )
    return None
