import Foundation

/// Minimal client for the Tessera backend's device-push endpoints.
struct APIClient {
    let baseURL: URL
    let deviceToken: String

    init(baseURL: URL = Config.backendBaseURL, deviceToken: String = Config.deviceToken) {
        self.baseURL = baseURL
        self.deviceToken = deviceToken
    }

    // MARK: Payload models (mirror the backend connector contracts)

    struct HealthKitSample: Encodable {
        let type: String      // e.g. "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
        let value: Double
        let start: String     // ISO-8601 UTC
        let end: String?
        let unit: String?
    }

    struct PresenceEvent: Encodable {
        let cluster_id: String
        let timestamp: String // ISO-8601 UTC
        let confidence: Double?
        let label: String?
    }

    // MARK: Endpoints

    func pushHealthKit(_ samples: [HealthKitSample]) async throws {
        try await post(path: "/ingest/healthkit", body: ["samples": samples])
    }

    func pushPresence(_ events: [PresenceEvent]) async throws {
        try await post(path: "/ingest/people", body: ["events": events])
    }

    // MARK: Plumbing

    private func post<T: Encodable>(path: String, body: T) async throws {
        var req = URLRequest(url: baseURL.appendingPathComponent(path))
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(deviceToken, forHTTPHeaderField: "X-Device-Token")
        req.httpBody = try JSONEncoder().encode(body)

        let (data, resp) = try await URLSession.shared.data(for: req)
        guard let http = resp as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
            let text = String(data: data, encoding: .utf8) ?? ""
            throw NSError(domain: "Tessera", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "POST \(path) failed: \(text)"])
        }
    }
}

extension Date {
    /// ISO-8601 in UTC, matching what the backend parses.
    var iso8601UTC: String {
        let f = ISO8601DateFormatter()
        f.timeZone = TimeZone(identifier: "UTC")
        return f.string(from: self)
    }
}
