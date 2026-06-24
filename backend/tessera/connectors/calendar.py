"""Google Calendar connector (pull).

Turns each event into exposure-implying :class:`NormalizedEvent` records:
  * one ``person`` event per (real, accepted) attendee -> alias source ``calendar_attendee``
  * one ``place`` event if the event has a location
  * one ``activity`` event from the event summary

Docs: https://developers.google.com/calendar/api/v3/reference/events
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import httpx

from tessera.connectors.base import NormalizedBatch, NormalizedEvent, PullConnector

BASE = "https://www.googleapis.com/calendar/v3"


class CalendarConnector(PullConnector):
    name = "calendar"

    def __init__(self, access_token: str | None, tz: str, self_email: str | None = None) -> None:
        self.access_token = access_token
        self.tz = tz
        self.self_email = (self_email or "").lower()

    def parse_event(self, ev: dict[str, Any]) -> list[NormalizedEvent]:
        start = _event_dt(ev.get("start"))
        end = _event_dt(ev.get("end"))
        if start is None:
            return []
        events: list[NormalizedEvent] = []

        for att in ev.get("attendees", []) or []:
            email = (att.get("email") or "").lower()
            if not email or email == self.self_email or att.get("resource"):
                continue
            if att.get("responseStatus") == "declined":
                continue
            name = att.get("displayName") or email.split("@")[0]
            events.append(NormalizedEvent(
                kind="calendar", source="calendar", started_at=start, ended_at=end, tz=self.tz,
                entity_kind="person", entity_name=name,
                entity_source="calendar_attendee", entity_ref=email,
                payload={"event_id": ev.get("id"), "summary": ev.get("summary")},
            ))

        if location := ev.get("location"):
            events.append(NormalizedEvent(
                kind="place_visit", source="calendar", started_at=start, ended_at=end, tz=self.tz,
                entity_kind="place", entity_name=location,
                entity_source="place", entity_ref=_norm_key(location),
                payload={"event_id": ev.get("id")},
            ))

        if summary := ev.get("summary"):
            events.append(NormalizedEvent(
                kind="activity", source="calendar", started_at=start, ended_at=end, tz=self.tz,
                entity_kind="activity", entity_name=summary,
                entity_source="manual", entity_ref=_norm_key(summary),
                payload={"event_id": ev.get("id")},
            ))
        return events

    def fetch(self, start: dt.date, end: dt.date) -> NormalizedBatch:
        if not self.access_token:
            return NormalizedBatch()
        headers = {"Authorization": f"Bearer {self.access_token}"}
        params = {
            "timeMin": f"{start.isoformat()}T00:00:00Z",
            "timeMax": f"{end.isoformat()}T00:00:00Z",
            "singleEvents": "true", "orderBy": "startTime", "maxResults": 2500,
        }
        batch = NormalizedBatch()
        with httpx.Client(headers=headers, timeout=30) as client:
            resp = client.get(f"{BASE}/calendars/primary/events", params=params)
            resp.raise_for_status()
            for ev in resp.json().get("items", []):
                batch.events += self.parse_event(ev)
        return batch


def _event_dt(node: dict | None) -> dt.datetime | None:
    if not node:
        return None
    if (s := node.get("dateTime")):
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if (s := node.get("date")):  # all-day event
        return dt.datetime.fromisoformat(s)
    return None


def _norm_key(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())
