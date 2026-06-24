"""Per-metric personal baseline -> z-scores.

Median/MAD over a trailing window that EXCLUDES the current day (no leakage), so
each day is expressed as a personal, drift-adjusted deviation. Robust statistics
(median, MAD) are used because wearable streams spike.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tessera.correlation.config import EngineConfig


def rolling_zscores(values: pd.Series, cfg: EngineConfig) -> pd.DataFrame:
    """Compute rolling baseline & z for a daily series indexed by a continuous date range.

    Returns a frame with columns ``mu``, ``sigma``, ``n_window``, ``z`` aligned to
    ``values.index``. Days without enough history get ``z = NaN`` and are excluded
    downstream.
    """
    v = values.astype(float)
    n = len(v)
    mu = np.full(n, np.nan)
    sigma = np.full(n, np.nan)
    nwin = np.zeros(n, dtype=int)

    arr = v.to_numpy()
    # Long-run scale (robust) to floor sigma against flat stretches.
    finite = arr[np.isfinite(arr)]
    long_sigma = float(cfg.mad_scale * _mad(finite)) if finite.size else 0.0
    sigma_floor = max(cfg.sigma_floor_frac * long_sigma, 1e-9)

    for i in range(n):
        lo = max(0, i - cfg.baseline_window)
        window = arr[lo:i]  # strictly before day i
        w = window[np.isfinite(window)]
        nwin[i] = w.size
        if w.size < cfg.baseline_min_days:
            continue
        med = float(np.median(w))
        s = max(float(cfg.mad_scale * _mad(w)), sigma_floor)
        mu[i] = med
        sigma[i] = s

    z = (arr - mu) / sigma
    return pd.DataFrame({"mu": mu, "sigma": sigma, "n_window": nwin, "z": z}, index=values.index)


def _mad(x: np.ndarray) -> float:
    """Median absolute deviation."""
    if x.size == 0:
        return 0.0
    return float(np.median(np.abs(x - np.median(x))))
