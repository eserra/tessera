"""Nightly pull orchestration.

Runs every pull connector for a date range and ingests the results. Intended to be
called from cron / APScheduler (single-user). Whoop also pushes webhooks for freshness;
those hit the API directly and reuse :func:`ingest_batch`.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from tessera.config import get_settings
from tessera.connectors.base import PullConnector
from tessera.connectors.calendar import CalendarConnector
from tessera.connectors.oura import OuraConnector
from tessera.connectors.whoop import WhoopConnector
from tessera.ingest.normalize import ingest_batch


def pull_connectors() -> list[PullConnector]:
    s = get_settings()
    return [
        OuraConnector(s.oura_access_token),
        WhoopConnector(s.whoop_access_token),
        CalendarConnector(s.google_access_token, s.user_timezone),
    ]


def run_nightly_pull(session: Session, lookback_days: int = 7) -> dict[str, dict]:
    """Pull a trailing window (re-pulling recent days is safe; ingest dedupes)."""
    end = dt.date.today()
    start = end - dt.timedelta(days=lookback_days)
    report: dict[str, dict] = {}
    for conn in pull_connectors():
        try:
            batch = conn.fetch(start, end)
            report[conn.name] = ingest_batch(session, batch)
        except Exception as exc:  # one bad connector shouldn't sink the rest
            report[conn.name] = {"error": str(exc)}
    return report
