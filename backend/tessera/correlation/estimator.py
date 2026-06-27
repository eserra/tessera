"""The one clean boundary: :class:`EffectEstimator` over a :class:`DailyPanel`.

Everything else in the engine (baseline, residualization, exposure assembly,
permutation utilities) is shared. Upgrading from the v1 mean-difference estimator
to OLS / mixed-effects / causal models means swapping the estimator only — the
panel and the :class:`EntityEffect` output schema do not change.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field

from tessera.correlation.config import DEFAULT_CONFIG, EngineConfig
from tessera.correlation.panel import DailyPanel


@dataclass(slots=True)
class EntityEffect:
    """Fixed output schema shared by every estimator version."""

    entity_id: str
    metric_id: str
    estimator_version: str
    effect: float  # shrunken, personal-sigma units (+ = a better day)
    effect_raw: float
    se: float  # standard error of the shrunken effect (personal-sigma units)
    direction: int  # sign of the shrunken effect
    n_exp: int
    n_unexp: int
    n_eff: float
    p: float | None
    confidence: str  # low | medium | high
    notable: bool = False  # set by FDR pass over the entity set
    caveats: list[str] = field(default_factory=list)
    status: str = "ok"  # ok | insufficient_data

    @property
    def ranked(self) -> bool:
        return self.status == "ok"


class EffectEstimator(abc.ABC):
    version: str

    def __init__(self, config: EngineConfig = DEFAULT_CONFIG) -> None:
        self.config = config

    @abc.abstractmethod
    def estimate(self, panel: DailyPanel, entity_id: str, metric_id: str) -> EntityEffect:
        """Estimate one entity's effect on one metric from the panel."""
