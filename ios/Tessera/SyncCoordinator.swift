import Foundation
import SwiftUI

/// Orchestrates authorization + a full sync pass, and tracks the last sync time.
@MainActor
final class SyncCoordinator: ObservableObject {
    @Published var status: String = "Idle"
    @Published var isSyncing = false
    @Published var lastSync: Date? = UserDefaults.standard.object(forKey: "lastSync") as? Date

    private let health = HealthKitReader()
    private let faces = FacePresenceScanner()

    func authorize() async {
        status = "Requesting permissions…"
        do {
            try await health.requestAuthorization()
            _ = await faces.requestAuthorization()
            status = "Authorized"
        } catch {
            status = "Auth error: \(error.localizedDescription)"
        }
    }

    func syncNow() async {
        guard !isSyncing else { return }
        isSyncing = true
        defer { isSyncing = false }

        let start = lastSync ?? Calendar.current.date(
            byAdding: .day, value: -Config.initialLookbackDays, to: Date())!

        do {
            status = "Syncing HealthKit…"
            try await health.syncQuantities(since: start)
            status = "Scanning photos for presence…"
            try await faces.scan(since: start)

            let now = Date()
            lastSync = now
            UserDefaults.standard.set(now, forKey: "lastSync")
            status = "Synced ✓"
        } catch {
            status = "Sync error: \(error.localizedDescription)"
        }
    }
}
