"""Tunable parameters for the correlation engine.

Kept as data (not buried in code) so the lag model and statistical thresholds are
auditable and adjustable without touching algorithms. Values are the opinionated
v1 defaults from the design.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Exposure-day D aligns to outcome on day ``D + lag``.
#   metric_observation.day = D  ==  "the night that began on the evening of day D".
# A daytime stressor shows up that night (lag 0) or in the morning-after
# composite scores (lag +1). No lag-fishing in v1 — one fixed lag per metric.
LAG_TABLE: dict[str, int] = {
    "hrv_rmssd": 0,
    "hrv_sdnn": 0,
    "resting_hr": 0,
    "sleep_score": 0,
    "oura_stress": 0,
    "oura_readiness": 1,
    "whoop_recovery": 1,
}
DEFAULT_LAG = 0
PRIMARY_METRIC = "hrv_rmssd"


@dataclass(frozen=True)
class EngineConfig:
    # Baseline (median/MAD personal z-score).
    baseline_window: int = 28  # trailing days
    baseline_min_days: int = 14  # min present days in window, else baseline is NaN
    sigma_floor_frac: float = 0.25  # floor sigma at this fraction of the long-run sigma
    mad_scale: float = 1.4826  # MAD -> sigma for normal data

    # Analysis horizon and history gate.
    horizon_days: int = 180
    min_history_days: int = 60  # no rankings until this much baseline-valid history

    # Display floors.
    min_exposed: int = 5
    min_unexposed: int = 20

    # Effect estimation.
    shrinkage_k: float = 8.0  # Bayesian pseudo-count toward zero effect
    n_permutations: int = 2000
    block_length: int = 7  # block-permutation block (preserves weekly autocorrelation)

    # Multiple comparisons (primary metric only).
    fdr_q: float = 0.10

    # Caveat thresholds.
    weekend_excess: float = 0.40  # exposed-weekend frac > base + this -> confound flag
    coexposure_jaccard: float = 0.60  # entity pair Jaccard >= this -> collinearity flag
    reverse_ratio: float = 0.50  # lag-1 effect >= this * lag-0 effect -> reverse-causality flag

    # Confidence bands by exposed-day count.
    conf_bands: tuple[tuple[int, str], ...] = field(
        default=((20, "high"), (10, "medium"), (5, "low"))
    )


DEFAULT_CONFIG = EngineConfig()
