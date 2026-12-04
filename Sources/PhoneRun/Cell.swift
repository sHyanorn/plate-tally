import Foundation

/// The cell of amendment 4 of the evaluation (docs/evaluation-amendments.md): the files the measurement build
/// downloads and checks, and the names its records carry. CellTests compares each value with the amendment's
/// text and with the files it names.
public enum Cell {
    public static let id = "qwen3.5-4b-q4_k_m-phone"
    public static let promptID = "p2"
    /// SHA-256 of eval/prompts/p2.txt, the prompt each record names.
    public static let promptSHA256 = "ee8c04c67631bf377987f2821833d3f270523707010f804be3eba4216b9f2288"
    /// SHA-256 of App/LocalModel/Fixtures/prompt.txt, the chat prompt the build passes to the client.
    public static let chatPromptSHA256 = "0c5745e41ad03e3923441624a3386099fb1c38ff5e5d6012fe33e089522eae81"
    /// SHA-256 of the release asset llama-b12927-xcframework.zip.
    public static let releaseZipSHA256 = "e69ba6feaadf505bf2e3227704c8ee1af2a68a0243adf1a4f98dfce7a2361b9d"
    /// SHA-256 of llama.framework/llama in the release's ios-arm64 slice and in the unsigned archive.
    public static let deviceBinarySHA256 = "163c8b71e01b414047ae436cc44e5fff7d11eb9f8b513893556e0c94eafe71b5"
    /// The client files that gave the 31 replies on the PC, by file name.
    public static let clientSHA256 = [
        "local_model.c": "ea7972b6af3c09afc324554d82ade2f4abb54c998335ba0e0d1927615b4abac0",
        "local_model.h": "fef2cf019d5d43932f61fb9b6432602fe857138dcab9c6e41f96e37d9f884ce1",
    ]
    public static let maxTokens = 600

    public static let repository = "ggml-org/Qwen3.5-4B-GGUF"
    public static let revision = "8d43d974efc48399cb58957ad49c8b26bf5a109c"
    public static let model = ModelFile(
        name: "Qwen3.5-4B-Q4_K_M.gguf", bytes: 3_032_091_584,
        sha256: "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14")
    public static let imageEncoder = ModelFile(
        name: "mmproj-Qwen3.5-4B-BF16.gguf", bytes: 675_569_120,
        sha256: "aebc8a348f0be53d0eb7efc28fd2a42aa224c800a6c83fc9d42d5b96c7fa47c0")

    /// The protocol's public bucket (eval/plate_eval/config.py BASE_URL and image_path).
    public static func imageURL(dish: String) -> URL {
        URL(string: "https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/imagery/realsense_overhead/"
            + "\(dish)/rgb.png")!
    }
}

/// A model file of amendment 4 at its pinned revision.
public struct ModelFile: Equatable, Sendable {
    public let name: String
    public let bytes: Int
    public let sha256: String

    public var url: URL {
        URL(string: "https://huggingface.co/\(Cell.repository)/resolve/\(Cell.revision)/\(name)")!
    }
}

/// A dish and the SHA-256 that its downloaded PNG must have.
public struct Dish: Equatable, Sendable {
    public let id: String
    public let imageSHA256: String

    init(_ id: String, _ imageSHA256: String) {
        self.id = id
        self.imageSHA256 = imageSHA256
    }
}
