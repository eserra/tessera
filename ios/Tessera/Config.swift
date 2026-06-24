import Foundation

/// App configuration. In production, store the device token in the Keychain and
/// obtain the backend URL from a secure config — these defaults are for local dev.
enum Config {
    /// Backend base URL. Use your machine's LAN IP when testing on a real device.
    static let backendBaseURL = URL(string: "http://localhost:8000")!

    /// Shared secret presented on device-push endpoints (matches TESSERA_DEVICE_TOKEN).
    static let deviceToken = "dev-device-token-change-me"

    /// Face-clustering distance threshold (Vision faceprint L2 distance). Lower = stricter.
    static let faceMatchThreshold: Float = 0.6

    /// How far back to scan on first run.
    static let initialLookbackDays = 120
}
