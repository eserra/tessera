"""Connector normalization tests — pure parsing of recorded provider payloads."""

from __future__ import annotations

import datetime as dt

from tessera.connectors.calendar import CalendarConnector
from tessera.connectors.healthkit import HealthKitConnector
from tessera.connectors.oura import OuraConnector
from tessera.connectors.people import PeopleConnector
from tessera.connectors.whoop import WhoopConnector


def test_oura_sleep_attributes_to_night_start():
    payload = {"data": [{"day": "2025-01-11", "average_hrv": 45.0, "lowest_heart_rate": 52.0}]}
    metrics = OuraConnector.parse_sleep(payload)
    by_id = {m.metric_id: m for m in metrics}
    # Oura "day" is the wake morning -> night started the day before.
    assert by_id["hrv_rmssd"].day == dt.date(2025, 1, 10)
    assert by_id["hrv_rmssd"].value == 45.0
    assert by_id["resting_hr"].day == dt.date(2025, 1, 10)


def test_oura_readiness_parses_score():
    metrics = OuraConnector.parse_readiness({"data": [{"day": "2025-01-11", "score": 78}]})
    assert metrics[0].metric_id == "oura_readiness"
    assert metrics[0].value == 78.0


def test_whoop_recovery_uses_sleep_night():
    starts, _ = WhoopConnector.parse_sleep(
        {"records": [{"id": "s1", "start": "2025-01-10T23:00:00.000Z",
                      "score": {"sleep_performance_percentage": 88}}]}
    )
    assert starts["s1"] == dt.date(2025, 1, 10)
    metrics = WhoopConnector.parse_recovery(
        {"records": [{"sleep_id": "s1", "created_at": "2025-01-11T07:00:00.000Z",
                      "score": {"hrv_rmssd_milli": 60.0, "resting_heart_rate": 50,
                                "recovery_score": 66}}]},
        starts,
    )
    by_id = {m.metric_id: m for m in metrics}
    assert by_id["whoop_recovery"].value == 66.0
    assert by_id["hrv_rmssd"].day == dt.date(2025, 1, 10)


def test_calendar_event_yields_person_place_activity():
    conn = CalendarConnector(access_token=None, tz="Europe/Rome", self_email="me@x.com")
    ev = {
        "id": "e1", "summary": "Dinner",
        "start": {"dateTime": "2025-01-10T19:00:00+01:00"},
        "end": {"dateTime": "2025-01-10T21:00:00+01:00"},
        "location": "Trattoria Roma",
        "attendees": [
            {"email": "me@x.com", "responseStatus": "accepted"},
            {"email": "tatiana@x.com", "displayName": "Tatiana", "responseStatus": "accepted"},
            {"email": "declined@x.com", "responseStatus": "declined"},
        ],
    }
    events = conn.parse_event(ev)
    kinds = {e.entity_kind for e in events}
    assert kinds == {"person", "place", "activity"}
    people = [e for e in events if e.entity_kind == "person"]
    # self and declined attendees are excluded.
    assert len(people) == 1
    assert people[0].entity_name == "Tatiana"
    assert people[0].entity_ref == "tatiana@x.com"


def test_healthkit_maps_hrv_to_night():
    batch = HealthKitConnector().normalize({"samples": [
        {"type": "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
         "value": 42.0, "start": "2025-01-10T23:30:00Z", "end": "2025-01-10T23:35:00Z"},
        {"type": "HKQuantityTypeIdentifierStepCount", "value": 1000, "start": "2025-01-10T10:00:00Z"},
    ]})
    assert len(batch.metrics) == 1  # unmapped step count dropped
    assert batch.metrics[0].metric_id == "hrv_sdnn"
    assert batch.metrics[0].day == dt.date(2025, 1, 10)


def test_people_face_presence_is_person_event():
    batch = PeopleConnector(tz="Europe/Rome").normalize({"events": [
        {"cluster_id": "cluster_42", "timestamp": "2025-01-10T15:00:00Z",
         "confidence": 0.9, "label": "Tatiana"}
    ]})
    assert len(batch.events) == 1
    e = batch.events[0]
    assert e.entity_kind == "person"
    assert e.entity_source == "face_cluster"
    assert e.entity_ref == "cluster_42"
    assert e.confidence == 0.9
