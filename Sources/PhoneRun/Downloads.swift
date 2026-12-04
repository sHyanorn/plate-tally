import Foundation

/// A file the measurement build downloads before its first call: a model file at its pinned revision or a
/// dish's image from the protocol's public bucket, with the SHA-256 it must have (amendment 4, The cell and
/// Order, trial and interrupted calls).
public struct Download: Equatable, Sendable {
    public let url: URL
    /// The file's name in the downloads folder and in the screen's errors.
    public let name: String
    public let sha256: String
    /// A model file's size; nil for an image.
    public let bytes: Int?

    public var isModel: Bool { bytes != nil }
}

public enum Downloads {
    public static let models = [Cell.model, Cell.imageEncoder].map {
        Download(url: $0.url, name: $0.name, sha256: $0.sha256, bytes: $0.bytes)
    }
    /// The 10 trial dishes, then the 300 sample dishes.
    public static let images = (Dishes.trial + Dishes.sample).map {
        Download(url: Cell.imageURL(dish: $0.id), name: "\($0.id).png", sha256: $0.imageSHA256, bytes: nil)
    }
    public static let all = models + images

    /// The 310 PNGs of the bucket, as the PC's image cache holds them (du -sb, 2026-12-04).
    public static let imageBytes = 124_111_798
    /// Free space kept beyond the downloads.
    public static let margin = 1_000_000_000

    /// The downloads whose file is not in place: a file is placed only after its SHA-256 has been checked, so
    /// a failed or wrong download leaves its file missing, and the next Start fetches only the missing ones.
    public static func missing(placed: (String) -> Bool) -> [Download] {
        all.filter { !placed($0.name) }
    }

    /// The free space a Start needs: the missing model files, all images when one is missing, and the margin.
    public static func spaceNeeded(_ missing: [Download]) -> Int {
        let models = missing.compactMap(\.bytes).reduce(0, +)
        return models + (missing.contains { !$0.isModel } ? imageBytes : 0) + margin
    }

    /// A redirect is followed only from huggingface.co, over HTTPS, to huggingface.co or a host under hf.co,
    /// where its files are served; the bucket's images are fetched without one.
    public static func redirectAllowed(from original: URL, to target: URL) -> Bool {
        guard original.host == "huggingface.co", target.scheme == "https", let host = target.host else {
            return false
        }
        return host == "huggingface.co" || host.hasSuffix(".hf.co")
    }
}
