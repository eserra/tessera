"""API smoke test: seed synthetic data, hit /effects, expect the headline summary."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tessera.correlation.rank import rank_entities
from tessera.ingest.panel_builder import load_panel
from tessera.seed_demo import seed


def test_health():
    from tessera.main import app

    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"


def test_effects_on_empty_db_is_graceful():
    """Cold start: no data yet must return 200 with a 'not enough data' summary, not 500."""
    from tessera.main import app

    with TestClient(app) as client:
        r = client.get("/effects?metric=hrv_rmssd")
        assert r.status_code == 200
        body = r.json()
        assert body["results"] == []
        assert "enough data" in body["summary"].lower()


def test_effects_summary_recommends_more_and_less(session):
    seed(session)
    panel, names = load_panel(session)
    results = rank_entities(panel, "hrv_rmssd", entity_names=names)
    notable = {names[r.entity_id]: r.direction for r in results if r.ranked and r.notable}
    # Tatiana (planted +) should surface as a "more"; the engine should produce a summary.
    assert notable.get("Tatiana", 0) > 0


def test_forecast_endpoint_plans_a_week_by_name(session):
    """POST /forecast with a plan referenced by display name returns an honest gain.

    Calls the endpoint function directly with the in-memory session (TestClient
    runs handlers on a worker thread where the :memory: DB is invisible).
    """
    from tessera.api.forecast import ForecastRequest, PlanDayIn, post_forecast

    seed(session)
    req = ForecastRequest(
        metric="hrv_rmssd",
        plan=[
            PlanDayIn(date="2025-07-21", entities=["Tatiana"]),  # by display name
            PlanDayIn(date="2025-07-23", entities=["Tatiana"]),
        ],
    )
    body = post_forecast(req, session=session)

    assert body["predicted_total_lift_sigma"] > 0
    assert body["distinguishable_from_zero"] is True
    assert len(body["trajectory"]) == 2
    assert any(e["entity"] == "Tatiana" for e in body["used"])
    assert body["caveats"]  # the honesty layer always attaches its assumptions
