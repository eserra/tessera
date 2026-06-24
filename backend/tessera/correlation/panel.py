"""DailyPanel — the tidy, DB-independent daily table every estimator consumes.

One row per calendar day over a continuous date range (gaps filled with NaN so
positional lag-shifts are correct). Columns:

* ``zgood__<metric>``  — personal z, oriented so + = a good day
* ``zresid__<metric>`` — zgood with weekday/weekend stratum mean removed (confound control)
* ``exp__<entity>``    — exposure dose that day (0.0 if absent)
* ``is_weekend``, ``dow`` — confounder columns
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd

from tessera.correlation.baseline import rolling_zscores
from tessera.correlation.config import DEFAULT_CONFIG, EngineConfig


@dataclass(slots=True)
class MetricInput:
    metric_id: str
    direction: int  # +1 higher-better, -1 higher-worse
    values: dict[dt.date, float]


def _zcol(mid: str) -> str:
    return f"zgood__{mid}"


def _rcol(mid: str) -> str:
    return f"zresid__{mid}"


def _ecol(eid: str) -> str:
    return f"exp__{eid}"


@dataclass(slots=True)
class DailyPanel:
    df: pd.DataFrame
    metrics: list[str]
    entity_ids: list[str]
    config: EngineConfig

    # -- accessors used by estimators ------------------------------------- #
    def resid(self, metric_id: str) -> pd.Series:
        return self.df[_rcol(metric_id)]

    def aligned_outcome(self, metric_id: str, lag: int) -> pd.Series:
        """Outcome for exposure-day D, i.e. ``zresid[D + lag]`` indexed by D."""
        return self.df[_rcol(metric_id)].shift(-lag)

    def exposure(self, entity_id: str) -> pd.Series:
        return self.df[_ecol(entity_id)]

    @property
    def is_weekend(self) -> pd.Series:
        return self.df["is_weekend"]

    def has_metric(self, metric_id: str) -> bool:
        return _zcol(metric_id) in self.df.columns

    def history_days(self, metric_id: str) -> int:
        if not self.has_metric(metric_id):
            return 0
        return int(self.df[_zcol(metric_id)].notna().sum())


def build_panel(
    metrics: list[MetricInput],
    exposures: dict[str, dict[dt.date, float]],
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> DailyPanel:
    """Assemble a :class:`DailyPanel` from metric series + per-entity exposures."""
    # Continuous daily index spanning all observed days.
    all_days: set[dt.date] = set()
    for m in metrics:
        all_days.update(m.values.keys())
    for ex in exposures.values():
        all_days.update(ex.keys())
    if not all_days:
        idx = pd.DatetimeIndex([])
    else:
        idx = pd.date_range(min(all_days), max(all_days), freq="D")

    df = pd.DataFrame(index=idx)
    df["dow"] = idx.dayofweek
    df["is_weekend"] = idx.dayofweek >= 5

    for m in metrics:
        raw = pd.Series({pd.Timestamp(d): v for d, v in m.values.items()}, dtype=float)
        raw = raw.reindex(idx)
        z = rolling_zscores(raw, cfg)["z"] * m.direction  # orient: + = good day
        df[_zcol(m.metric_id)] = z
        df[_rcol(m.metric_id)] = _residualize(z, df["is_weekend"])

    for eid, days in exposures.items():
        col = pd.Series({pd.Timestamp(d): float(dose) for d, dose in days.items()}, dtype=float)
        df[_ecol(eid)] = col.reindex(idx).fillna(0.0)

    return DailyPanel(
        df=df,
        metrics=[m.metric_id for m in metrics],
        entity_ids=list(exposures.keys()),
        config=cfg,
    )


def _residualize(zgood: pd.Series, is_weekend: pd.Series) -> pd.Series:
    """Subtract the weekend/weekday stratum mean so the dominant confound is removed."""
    out = zgood.copy()
    for flag in (True, False):
        mask = is_weekend == flag
        vals = zgood[mask]
        m = vals.mean(skipna=True)
        if np.isfinite(m):
            out[mask] = zgood[mask] - m
    return out
