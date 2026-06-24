# Tessera iOS client

A SwiftUI app that feeds the backend the two things only an on-device app can get:
**HealthKit metrics** (Apple Health has no cloud API) and **on-device face presence**
(Apple's "People" album is not exposed via any public API, so we generate our own
faceprints with Vision).

> **Build status:** the Swift sources here are complete and target the iOS 16+ SDK, but
> they require **Xcode** to compile into an app (this repo was built in a Linux CI
> environment with no Xcode/iOS toolchain, so they are delivered as source, not a built
> `.app`). Drop them into an Xcode iOS App target — see *Setup* below.

## What it does

| File | Responsibility |
|---|---|
| `Tessera/HealthKitReader.swift` | Reads HRV (SDNN), resting HR (+ sleep auth) and POSTs to `/ingest/healthkit` |
| `Tessera/FacePresenceScanner.swift` | PhotoKit + Vision **on-device** face clustering → `/ingest/people` (never uploads photos/templates) |
| `Tessera/APIClient.swift` | Auth'd JSON push (`X-Device-Token`); payloads mirror the backend connector contracts |
| `Tessera/SyncCoordinator.swift` | Authorization + a full sync pass; tracks last-sync watermark |
| `Tessera/ContentView.swift` / `TesseraApp.swift` | Minimal UI: authorize + "Sync now" |
| `Tessera/Config.swift` | Backend URL, device token, clustering threshold |
| `Tessera/Info.plist` | Required Health/Photos usage strings + background mode |

## Privacy model

Face **clustering runs entirely on-device** (`VNGenerateFaceprintRequest` +
`computeDistance`). iCloud network access is disabled in the image requests. Only opaque
`{cluster_id, timestamp, confidence}` events leave the phone; the user later names a
cluster and the backend links it to calendar-derived people via `entity_alias` /
`merged_into`.

## Setup (Xcode)

1. Create a new **iOS App** (SwiftUI lifecycle), then add the files under `Tessera/` to
   the target (or point the target at this folder).
2. Capabilities → add **HealthKit**.
3. Merge `Info.plist` keys into your target's Info settings (usage strings are mandatory).
4. Set `Config.backendBaseURL` to your machine's LAN IP (not `localhost`) when running on
   a physical device, and match `Config.deviceToken` to `TESSERA_DEVICE_TOKEN`.
5. Run on a **real device** (HealthKit/Photos are limited in the simulator), tap
   *Authorize*, then *Sync now*. Watch rows land via the backend's `GET /effects`.

## Backend endpoints consumed

Both require header `X-Device-Token: <TESSERA_DEVICE_TOKEN>`:
- `POST /ingest/healthkit` — `{ "samples": [{ "type", "value", "start", "end", "unit" }] }`
- `POST /ingest/people` — `{ "events": [{ "cluster_id", "timestamp", "confidence", "label" }] }`

## Next steps
1. `HKObserverQuery` + background delivery for incremental, automatic sync.
2. Persist cluster exemplars across launches (archive `VNFaceObservation`, `NSSecureCoding`).
3. In-app UI to name/merge clusters and confirm people.
