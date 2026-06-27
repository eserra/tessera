# Tessera

Correlate stress / mental-health signals from wearables (Apple Watch, Oura, Whoop)
with the **people, places, and activities** in your life — to eventually answer things
like *"you need more Tatiana and less Tressia."*

This repo is the **foundation phase**: the **connectors**, the **correlation model**,
and the **framework** — not the polished app UI or the recommendation layer (those come
later). The headline outcome already works end-to-end on synthetic data:

```
$ python -m tessera.seed_demo
  + Tatiana   +1.00sigma  n=16  medium notable
  - Tressia   -0.91sigma  n=12  medium notable
      caveat: You mostly see this on weekends (100% vs 28% overall) — may be the weekend, not the entity.
  ? Marco     insufficient_data

GET /effects  ->  "You need more Tatiana, less Tressia."

=== Forecast: a planned week on hrv_rmssd ===
POST /forecast  ->  This plan predicts a net gain of +2.10sigma (95% CI [+0.89, +3.32]).
                    Biggest levers: more Tatiana (+1.00sigma/day), less Tressia (-0.91sigma/day).
```

The `/effects` answer is *diagnostic*; `/forecast` is the *prescriptive* counterpart —
give it a candidate week (who/where you plan to be exposed to, which days) and it
returns an honest predicted metric trajectory with a 95% interval. It plans only with
statistically-notable levers, respects each metric's lag, propagates each effect's
uncertainty, and refuses to quote a point gain when the interval crosses zero.

## Architecture

```
 iOS app (thin)                         FastAPI backend (Python)
 ─ HealthKit read ──push──▶  ┌─ connectors: oura/whoop/calendar (pull) ─┐
 ─ on-device face          │  healthkit/people (push)                  │
   clustering ──push──────▶ │─ ingest.normalize ──▶ Postgres            │
                            │─ correlation engine ──▶ /effects          │
 Oura / Whoop / Calendar ──pull/webhook──────────────────────────────┘
```

- **Apple HealthKit has no cloud API** → a native iOS client is required to read
  on-device data and push it. Stubbed in [`ios/`](ios/README.md) for a later phase.
- **Oura / Whoop / Calendar** are cloud REST APIs (OAuth2), pulled nightly + Whoop
  webhooks.
- **Correlation engine** is server-side Python (best stats ecosystem), DB-independent
  and unit-tested on synthetic data.

## Components

| Path | What |
|---|---|
| [`backend/`](backend/README.md) | FastAPI service: connectors, ingest, correlation engine, API |
| [`docs/correlation-methodology.md`](docs/correlation-methodology.md) | The statistical design (baselines, lag, shrinkage, traps) |
| [`ios/`](ios/README.md) | SwiftUI HealthKit + on-device face-clustering client (sources; needs Xcode to build) |
| `docker-compose.yml` | Postgres + backend for a local single-user run |

## Honesty by design

For a single user with sparse, autocorrelated data, naive correlation produces
horoscopes. The engine is a **hypothesis generator**: personal baselines, fixed-lag
alignment, weekend/confounder residualization, Bayesian shrinkage, block-permutation
significance, FDR control, and **loud plain-English caveats** (weekend confound,
co-exposure, reverse causality). It tells you what it *can't* separate, not just what it
can.

## Status

Foundation complete and tested (`cd backend && pytest`). Decisions locked: Python
backend, cloud single-user encrypted store, interpretable stats first (extensible to
OLS/causal), people via calendar attendees + on-device face recognition.

**Built:** all three connectors end-to-end (Oura + Whoop pull/webhook live; HealthKit +
face presence via the iOS app), correlation engine, effects API, iOS app sources.

**Built:** the first slice of the **recommendation/actionability layer** — `/forecast`
turns the diagnostic effects into an honest what-if week planner (uncertainty-aware,
lag-aware, notable-levers-only). See `docs/correlation-methodology.md`.

**Not yet built (next phases):** a polished consumer **frontend** (the iOS app today is
a minimal sync/permission shell, not the full UX); storage hardening (per-user auth,
encryption-at-rest, Timescale); and a richer actionability layer (joint-effect forecasts,
calendar-driven plans, goal optimization).
