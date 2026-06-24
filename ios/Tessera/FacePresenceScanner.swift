import Foundation
import Photos
import Vision

/// On-device face clustering -> person-presence events.
///
/// PRIVACY: clustering happens entirely on-device with the Vision framework. We never
/// upload photos or face templates — only opaque `(cluster_id, timestamp)` events.
/// (Apple's curated "People" album and its embeddings are NOT available via any public
/// API, so we generate our own faceprints with `VNGenerateFaceprintRequest`.)
final class FacePresenceScanner {
    private let api: APIClient
    private let threshold: Float

    /// Cluster representatives (one exemplar faceprint per discovered person).
    private var clusters: [(id: String, exemplar: VNFaceObservation)] = []

    init(api: APIClient = APIClient(), threshold: Float = Config.faceMatchThreshold) {
        self.api = api
        self.threshold = threshold
    }

    func requestAuthorization() async -> Bool {
        await withCheckedContinuation { cont in
            PHPhotoLibrary.requestAuthorization(for: .readWrite) { status in
                cont.resume(returning: status == .authorized || status == .limited)
            }
        }
    }

    /// Scan photos taken since `start`, cluster faces, and push presence events.
    func scan(since start: Date) async throws {
        let assets = fetchImageAssets(since: start)
        var events: [APIClient.PresenceEvent] = []

        for asset in assets {
            guard let date = asset.creationDate, let cg = await loadCGImage(asset) else { continue }
            for face in try faceprints(in: cg) {
                let clusterId = assign(face)
                events.append(.init(cluster_id: clusterId, timestamp: date.iso8601UTC,
                                    confidence: Double(face.faceCaptureQuality ?? 1.0), label: nil))
            }
            if events.count >= 200 {  // push in batches
                try await api.pushPresence(events); events.removeAll()
            }
        }
        if !events.isEmpty { try await api.pushPresence(events) }
    }

    // MARK: PhotoKit

    private func fetchImageAssets(since start: Date) -> [PHAsset] {
        let opts = PHFetchOptions()
        opts.predicate = NSPredicate(format: "creationDate >= %@ AND mediaType == %d",
                                     start as NSDate, PHAssetMediaType.image.rawValue)
        opts.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: true)]
        let result = PHAsset.fetchAssets(with: opts)
        var assets: [PHAsset] = []
        result.enumerateObjects { asset, _, _ in assets.append(asset) }
        return assets
    }

    private func loadCGImage(_ asset: PHAsset) async -> CGImage? {
        await withCheckedContinuation { cont in
            let opts = PHImageRequestOptions()
            opts.isSynchronous = false
            opts.deliveryMode = .opportunistic
            opts.isNetworkAccessAllowed = false  // never fetch from iCloud; stay local
            let target = CGSize(width: 800, height: 800)
            PHImageManager.default().requestImage(for: asset, targetSize: target,
                                                  contentMode: .aspectFit, options: opts) { image, _ in
                cont.resume(returning: image?.cgImage)
            }
        }
    }

    // MARK: Vision

    private func faceprints(in image: CGImage) throws -> [VNFaceObservation] {
        let detect = VNDetectFaceRectanglesRequest()
        let handler = VNImageRequestHandler(cgImage: image, options: [:])
        try handler.perform([detect])
        guard let faces = detect.results, !faces.isEmpty else { return [] }

        let printReq = VNGenerateFaceprintRequest()
        printReq.inputFaceObservations = faces
        try handler.perform([printReq])
        return printReq.results ?? []
    }

    /// Nearest-exemplar assignment; spawn a new cluster if nothing is close enough.
    private func assign(_ face: VNFaceObservation) -> String {
        var best: (id: String, dist: Float)? = nil
        for c in clusters {
            var d: Float = .greatestFiniteMagnitude
            if (try? face.computeDistance(&d, to: c.exemplar)) != nil {
                if best == nil || d < best!.dist { best = (c.id, d) }
            }
        }
        if let best, best.dist <= threshold { return best.id }
        let id = "cluster_\(clusters.count + 1)"
        clusters.append((id, face))
        return id
    }
}
