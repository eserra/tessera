# Correlation Methodology

How Tessera turns daily wearable signals + life events into honest statements like
*"you need more Tatiana and less Tressia."*

## Stance

For a **single user** with **sparse, autocorrelated daily data** you cannot do real
causal inference and must not pretend to. The engine is a **hypothesis generator**:
surface candidate associations, rank by a shrinkage-adjusted effect, and attach **loud
caveats**. It optimizes for interpretability and not-lying over statistical power.

## Pipeline

The whole pipeline operates on a `DailyPanel` (one row per calendar day) and is
DB-independent, so the methodology is testable on synthetic data
(`tests/test_correlation.py`).

### 1. Baseline → personal z-scores (`baseline.py`)
Each metric is expressed as a **median/MAD z-score** over a **28-day trailing window**
(≥14 days present), *excluding the current day* (no leakage). Robust stats because
wearable streams spike. Oriented by `metric_def.direction` so **+z always means "a good
day"** (higher HRV/readiness, lower RHR/stress) → `z_good`.

### 2. Residualize confounders (`panel.py`)
Subtract the **weekday/weekend stratum mean** from `z_good` → `z_resid`. This single
step removes the most common confound: *you only see X on weekends, and weekends already
wreck your sleep.*

### 3. Lag alignment (`align` via `config.LAG_TABLE`)
Invariant: `metric_observation.day = D` means "the night that began on the evening of
day D." A daytime exposure on day D aligns to `outcome.day = D + lag`:

| Outcome | Lag | Why |
|---|---|---|
| HRV, resting HR, sleep score, Oura stress | 0 | acute, same night/day |
| Oura readiness, Whoop recovery | +1 | morning-after composite |

**No lag-fishing in v1** — one fixed lag per metric (searching lags inflates false
positives). Multi-source HRV (Oura + Whoop): average the **z-scores**, never raw values.

### 4. Effect (`effects.py` — `MeanDiffEstimator`)
`effect = mean(z_resid | exposed) − mean(z_resid | unexposed)`, in personal-σ units.
Then:
- **Bayesian shrinkage** toward zero: `effect_s = effect · n_eff/(n_eff + K)`, **K=8**.
  Low-N entities are demoted gracefully, no hard cliff.
- **Effective N** for autocorrelation: `n_eff = n·(1−ρ)/(1+ρ)` (ρ = lag-1 autocorr).
- **Significance** via **7-day block-circular permutation** (2000 perms) — preserves
  weekly serial structure under the null instead of assuming i.i.d. days.

### 5. Rank (`rank.py`)
- **Display floor:** `n_exp ≥ 5`, `n_unexp ≥ 20`, `≥60 days` history — else
  `insufficient_data`.
- **BH-FDR q=0.10 on the primary metric only** sets the `notable` badge. Secondary
  metrics are confirmatory, never fished for the best-looking result per entity.
- Sort by `notable`, then `|effect_s|`.

## Caveats (always surfaced, never hidden)
- **Weekend/confound imbalance** — exposed-day weekend fraction > base + 0.40.
- **Co-exposure collinearity** — entity-pair Jaccard ≥ 0.60 ("Tatiana and 'beach'
  always co-occur — can't separate them").
- **Reverse causality** — the pre-exposure day already trends the same way ("good days
  may lead you to see Tatiana, not the other way around").

## Thresholds (all in `correlation/config.py`)

| Guard | Value |
|---|---|
| Baseline window / min days | 28d / 14 |
| Min history before any ranking | 60d |
| Min exposed / unexposed days | 5 / 20 |
| Shrinkage K | 8 |
| Permutation block / count | 7d / 2000 |
| FDR | BH q = 0.10 (primary metric) |
| Confidence bands (n_exp) | low 5–9 / med 10–19 / high ≥20 |

## From diagnosis to action: the forecast (`correlation/forecast.py`)

The ranker is *diagnostic* ("who moves my HRV?"). The forecast is the *prescriptive*
counterpart ("if next week looks like **this**, what happens — and how sure can I
honestly be?"). It reuses the **exact same `EntityEffect` objects** — no new
estimation, no lag-fishing — and stays inside the same not-lying budget:

* **Levers, not noise.** Only effects that passed FDR (`notable`) are used by default.
  Insufficient-data and merely-exploratory entities are *listed as ignored*, never
  silently folded in. `include_exploratory=True` opts them in but stamps a speculative
  caveat on the result.
* **Lag-aware trajectory.** An exposure on day *D* is placed on the outcome of day
  *D + lag* (`LAG_TABLE`), so the predicted series is the plan shifted forward, not
  the plan itself.
* **Propagated uncertainty.** Each effect now carries a standard error (Welch SE on the
  autocorrelation-**deflated** effective N, scaled by the same shrinkage factor as the
  effect). A plan's 95% interval is built by summing variance across distinct entities
  (independent) while letting a single entity's uncertainty scale with the number of
  days it is reused (fully correlated). If the interval crosses zero, the summary
  **says so** instead of quoting a point gain.
* **Honest assumptions, surfaced.** Additivity and effect-stability caveats are always
  attached; co-exposure collinearity already flagged by the ranker is propagated so a
  plan never claims to separate the inseparable.

This is intentionally a thin, transparent layer — a planner you can audit, not a black
box. The natural v2 (joint OLS effects → correlated covariance → proper joint interval)
drops in behind the same `Forecast` shape.

## Extensibility

One clean boundary: the **`EffectEstimator`** interface over a tidy **`DailyPanel`**.
Everything else (baseline, residualization, exposure assembly, permutation utils) is
shared, and the `EntityEffect` output schema is fixed. Upgrade path, same panel, no
schema change:

```
v1 MeanDiffEstimator  →  v2 OLSEstimator (z_good ~ Σ entity_dose + confounders,
                                          jointly fixes co-exposure)
                      →  v3 mixed-effects / GP
                      →  v4 causal (G-computation / DoWhy / synthetic control)
```
