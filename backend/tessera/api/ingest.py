"""Ingestion endpoints: device push (HealthKit, face presence), Whoop webhook, manual pull."""

from __future__ import annotations

import hashlib
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from tessera.api.deps import require_device_token
from tessera.config import get_settings
from tessera.connectors.healthkit import HealthKitConnector
from tessera.connectors.people import PeopleConnector
from tessera.db.session import get_session
from tessera.ingest.normalize import ingest_batch
from tessera.ingest.scheduler import run_nightly_pull, run_whoop_pull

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


@router.post("/webhooks/whoop")
async def whoop_webhook(
    request: Request,
    x_whoop_signature: str | None = Header(default=None),
    x_whoop_signature_timestamp: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> dict:
    """Whoop notifies us new data is ready; we pull the recent window.

    If ``TESSERA_WHOOP_WEBHOOK_SECRET`` is set, the HMAC-SHA256 signature
    (timestamp + raw body, per Whoop's spec) is verified before acting.
    """
    body = await request.body()
    secret = get_settings().whoop_webhook_secret
    if secret:
        if not x_whoop_signature or not x_whoop_signature_timestamp:
            raise HTTPException(status_code=401, detail="missing signature")
        expected = hmac.new(
            secret.encode(), (x_whoop_signature_timestamp + body.decode()).encode(),
            hashlib.sha256,
        ).digest()
        import base64

        if not hmac.compare_digest(base64.b64encode(expected).decode(), x_whoop_signature):
            raise HTTPException(status_code=401, detail="bad signature")
    return run_whoop_pull(session, lookback_days=2)
