import Foundation
import HealthKit

/// Reads HRV (SDNN), resting HR, and sleep from HealthKit and pushes them to the backend.
///
/// Apple Health has no cloud API, so this on-device reader is the only way to get
/// Apple Watch data out. It maps HealthKit identifiers to the backend's canonical
/// metric ids via the `type` string (see `connectors/healthkit.py:TYPE_MAP`).
final class HealthKitReader {
    private let store = HKHealthStore()
    private let api: APIClient

    init(api: APIClient = APIClient()) {
        self.api = api
    }

    private var readTypes: Set<HKObjectType> {
        var types = Set<HKObjectType>()
        if let hrv = HKObjectType.quantityType(forIdentifier: .heartRateVariabilitySDNN) { types.insert(hrv) }
        if let rhr = HKObjectType.quantityType(forIdentifier: .restingHeartRate) { types.insert(rhr) }
        if let sleep = HKObjectType.categoryType(forIdentifier: .sleepAnalysis) { types.insert(sleep) }
        return types
    }

    func requestAuthorization() async throws {
        guard HKHealthStore.isHealthDataAvailable() else {
            throw NSError(domain: "Tessera", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "HealthKit unavailable"])
        }
        try await store.requestAuthorization(toShare: [], read: readTypes)
    }

    /// Fetch quantity samples since `start` and push them.
    func syncQuantities(since start: Date) async throws {
        var payload: [APIClient.HealthKitSample] = []
        payload += try await fetchQuantity(.heartRateVariabilitySDNN,
                                           identifier: "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
                                           unit: HKUnit.secondUnit(with: .milli), since: start)
        payload += try await fetchQuantity(.restingHeartRate,
                                           identifier: "HKQuantityTypeIdentifierRestingHeartRate",
                                           unit: HKUnit.count().unitDivided(by: .minute()), since: start)
        guard !payload.isEmpty else { return }
        try await api.pushHealthKit(payload)
    }

    private func fetchQuantity(
        _ id: HKQuantityTypeIdentifier, identifier: String, unit: HKUnit, since start: Date
    ) async throws -> [APIClient.HealthKitSample] {
        guard let type = HKObjectType.quantityType(forIdentifier: id) else { return [] }
        let predicate = HKQuery.predicateForSamples(withStart: start, end: Date(), options: .strictStartDate)

        return try await withCheckedThrowingContinuation { cont in
            let query = HKSampleQuery(sampleType: type, predicate: predicate,
                                      limit: HKObjectQueryNoLimit, sortDescriptors: nil) { _, samples, error in
                if let error { cont.resume(throwing: error); return }
                let out = (samples as? [HKQuantitySample] ?? []).map { s in
                    APIClient.HealthKitSample(
                        type: identifier,
                        value: s.quantity.doubleValue(for: unit),
                        start: s.startDate.iso8601UTC,
                        end: s.endDate.iso8601UTC,
                        unit: unit.unitString)
                }
                cont.resume(returning: out)
            }
            self.store.execute(query)
        }
    }
}
