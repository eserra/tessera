"""Ingestion endpoints: device push (HealthKit, face presence), Whoop webhook, manual pull."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tessera.api.deps import require_device_token
from tessera.connectors.healthkit import HealthKitConnector
from tessera.connectors.people import PeopleConnector
from tessera.db.session import get_session
from tessera.ingest.normalize import ingest_batch
from tessera.ingest.scheduler import run_nightly_pull

router = APIRouter(tags=["ingest"])


@router.post("/ingest/healthkit", dependencies=[Depends(require_device_token)])
def ingest_healthkit(payload: dict, session: Session = Depends(get_session)) -> dict:
    return ingest_batch(session, HealthKitConnector().normalize(payload))


@router.post("/ingest/people", dependencies=[Depends(require_device_token)])
def ingest_people(payload: dict, session: Session = Depends(get_session)) -> dict:
    return ingest_batch(session, PeopleConnector().normalize(payload))


@router.post("/admin/pull")
def trigger_pull(lookback_days: int = 7, session: Session = Depends(get_session)) -> dict:
    return run_nightly_pull(session, lookback_days=lookback_days)
