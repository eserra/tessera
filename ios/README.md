# Tessera iOS client (stub — later phase)

Apple HealthKit has **no cloud API**: health data lives on-device and only a native
app can read it. So even in this framework phase a thin iOS client is mandatory. It is
intentionally **not built yet** — the backend connectors, correlation engine, and
framework come first (see the repo root plan). This document is the contract the iOS
app must satisfy so the backend is ready for it today.

## Responsibilities

1. **HealthKit ingestion.** Read HRV (SDNN), resting HR (and later sleep stages) via
   `HKHealthStore`, batch them, and POST to the backend.
2. **On-device face clustering (privacy-critical).** Cluster faces in the photo library
   **entirely on-device** using the Vision framework (`VNGenerateFaceprintRequest` +
   local clustering). **Never upload photos or face templates.** Emit only opaque
   presence events. The user names/merges clusters in-app; names map to calendar people
   server-side via the `entity_alias` / `merged_into` machinery.

## Backend endpoints (already implemented)

Both require header `X-Device-Token: <TESSERA_DEVICE_TOKEN>`.

### `POST /ingest/healthkit`
```json
{ "samples": [
  { "type": "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
    "value": 42.0, "start": "2025-01-10T23:30:00Z", "end": "2025-01-10T23:35:00Z", "unit": "ms" },
  { "type": "HKQuantityTypeIdentifierRestingHeartRate",
    "value": 52.0, "start": "2025-01-10T07:00:00Z" }
] }
```
Mapped types: `...HeartRateVariabilitySDNN → hrv_sdnn`, `...RestingHeartRate → resting_hr`
(extend `tessera/connectors/healthkit.py:TYPE_MAP`).

### `POST /ingest/people`
```json
{ "events": [
  { "cluster_id": "cluster_42", "timestamp": "2025-01-10T15:00:00Z",
    "confidence": 0.91, "label": "Tatiana" }
] }
```

## Suggested build order (when this phase starts)
1. HealthKit read + push (validate real HRV rows land via `/effects`).
2. Background delivery / `HKObserverQuery` for incremental sync.
3. On-device face clustering → presence events (heaviest; do last).
