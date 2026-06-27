# Tessera backend

Python/FastAPI service: wearable connectors + correlation engine + framework.

## Quickstart (zero infra, SQLite)

```bash
cd backend
pip install -e ".[dev]"

# See the whole pipeline end-to-end on synthetic data:
python -m tessera.seed_demo
#   + Tatiana   +1.00sigma  n=16  medium notable
#   - Tressia   -0.91sigma  n=12  medium notable
#       caveat: You mostly see this on weekends ...
#   ? Marco     insufficient_data

# Run the API:
uvicorn tessera.main:app --reload
# GET http://localhost:8000/effects?metric=hrv_rmssd  ->  "You need more Tatiana, less Tressia."

# Plan a week and get an honest, uncertainty-aware forecast (entities by id or name):
curl -s localhost:8000/forecast -H 'content-type: application/json' -d '{
  "metric": "hrv_rmssd",
  "plan": [
    {"date": "2025-07-21", "entities": ["Tatiana"]},
    {"date": "2025-07-25", "entities": ["Tatiana", "Tressia"]}
  ]
}'
# -> predicted_total_lift_sigma + ci95_sigma + per-day trajectory + caveats
```

## With Postgres

```bash
docker compose up --build        # from repo root
```

## Tests

```bash
cd backend && python -m pytest
```
- `tests/test_correlation.py` — the methodology validated on synthetic data (recovers
  planted effects, flags the weekend confound, gates low-N and short history).
- `tests/test_connectors.py` — Oura/Whoop/Calendar/HealthKit/people normalization.
- `tests/test_ingest.py` — DB persistence, entity resolution, panel build.
- `tests/test_forecast.py` — the actionability layer: notable-only levers, lag shift,
  uncertainty propagation, "indistinguishable from zero" honesty.
- `tests/test_api.py` — `/effects` and `/forecast` end-to-end.

## Layout

```
tessera/
  connectors/   pull (oura, whoop, calendar) + push (healthkit, people) -> normalized records
  ingest/       normalize (persist), scheduler (nightly pull), panel_builder (DB -> DailyPanel)
  correlation/  baseline, panel, effects (estimator), rank, forecast, config, synth  <- the framework
  api/          effects + forecast + ingest endpoints
  db/           SQLAlchemy models + session
```

See `../docs/correlation-methodology.md` for the statistical design.

## Configuration

Copy `.env.example` → `.env`. All settings use the `TESSERA_` env prefix. Secrets
(wearable tokens, device token) must come from the environment — never commit them.

## Wiring a real source (Oura is cleanest)

1. Put a personal access token in `TESSERA_OURA_ACCESS_TOKEN`.
2. `POST /admin/pull?lookback_days=30` (or run `ingest.scheduler.run_nightly_pull`).
3. `GET /effects` once ≥60 days of history exist.
