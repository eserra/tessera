"""Synthetic single-user data with KNOWN planted effects.

Used by the methodology test and the local demo seed. We plant:
  * "Tatiana"  -> raises HRV (good), spread across all days  -> should rank positive & notable
  * "Tressia"  -> lowers HRV (bad), seen ONLY on weekends    -> negative, flagged weekend-confounded
  * "Marco"    -> only a few shared days                      -> insufficient_data
on top of a systematic weekend sleep penalty (the confounder).
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from tessera.correlation.panel import MetricInput


def generate_synthetic(seed: int = 7, days: int = 200, start: dt.date = dt.date(2025, 1, 1)):
    """Return ``(metrics, exposures, entity_names)`` with planted ground truth."""
    rng = np.random.default_rng(seed)
    dates = [start + dt.timedelta(days=i) for i in range(days)]
    weekends = [d for d in dates if d.weekday() >= 5]

    def pick(pool, n):
        pool = np.array(pool, dtype=object)
        return set(rng.choice(pool, size=min(n, len(pool)), replace=False))

    tatiana = pick(dates, 18)
    tressia = pick(weekends, 12)
    marco = pick(dates, 3)

    hrv: dict[dt.date, float] = {}
    for d in dates:
        val = rng.normal(50.0, 4.0)
        if d.weekday() >= 5:
            val -= 4.0  # systematic weekend penalty (the confounder)
        if d in tatiana:
            val += 6.0  # planted positive effect
        if d in tressia:
            val -= 8.0  # planted negative effect
        hrv[d] = float(val)

    metrics = [MetricInput("hrv_rmssd", +1, hrv)]
    exposures = {
        "tatiana": {d: 1.0 for d in tatiana},
        "tressia": {d: 1.0 for d in tressia},
        "marco": {d: 1.0 for d in marco},
    }
    names = {"tatiana": "Tatiana", "tressia": "Tressia", "marco": "Marco"}
    return metrics, exposures, names
