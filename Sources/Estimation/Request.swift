import Foundation

/// A request ready to send. The key is not in it: the app adds it under `model.keyHeader`, so no key value
/// ever passes through the package (R23).
public struct HTTPRequest: Equatable, Sendable {
    public let url: URL
    public let method: String
    public let headers: [String: String]
    public let body: Data
    /// The model the request is for, which tells the app whose key to add, how, and how long the call may take.
    public let model: HostedModel

    /// Public so that the app's tests can build the request their transport is given.
    public init(url: URL, method: String, headers: [String: String], body: Data, model: HostedModel) {
        self.url = url
        self.method = method
        self.headers = headers
        self.body = body
        self.model = model
    }
}

/// The models the app can call (D009, D032). The raw value is the model id that the request sends and the
/// settings file stores.
public enum HostedModel: String, Sendable, Codable, CaseIterable {
    case claudeSonnet = "claude-sonnet-5-5"
    case kimi = "kimi-k3.1-pro"

    // Constant texts of valid URLs. Kimi's is the endpoint of Moonshot AI's platform for mainland China that
    // amendment 5 measured.
    public var endpoint: URL {
        switch self {
        case .claudeSonnet: URL(string: "https://api.anthropic.com/v1/messages")!
        case .kimi: URL(string: "https://api.moonshot.cn/anthropic/v1/messages")!
        }
    }

    /// The header that carries the key. Each key goes only to its own provider (R23).
    public var keyHeader: String {
        switch self {
        case .claudeSonnet: "x-api-key"
        case .kimi: "Authorization"
        }
    }

    /// The value of `keyHeader`: the key itself, or the key as a bearer token, as amendment 5 sent it.
    public func keyValue(_ key: String) -> String {
        switch self {
        case .claudeSonnet: key
        case .kimi: "Bearer \(key)"
        }
    }

    /// Seconds for the whole call: 60 for Sonnet (D015), the evaluation's 120 for Kimi, whose thinking makes
    /// its calls longer (amendment 5: 90th percentile 57.8 s, longest within 120 s).
    public var callTimeout: TimeInterval {
        switch self {
        case .claudeSonnet: 60
        case .kimi: 120
        }
    }

    /// The prompt the model was measured with: P3 for Sonnet (amendment 6), P2 for Kimi (amendment 5), which has
    /// not been measured with P3 (D055).
    var prompt: String {
        switch self {
        case .claudeSonnet: Prompt.p3
        case .kimi: Prompt.p2
        }
    }
}

public enum Estimation {
    // The parameters of the evaluation (D012, amendment 5). Sonnet 5.5 rejects thinking disabled, and
    // between_tools turns off up-front thinking. Kimi K3.1 Pro always thinks; effort low keeps the thinking,
    // which counts against max_tokens, as short as the model allows.
    static let apiVersion = "2026-10-21"

    /// One user message: the image, then the prompt, then the dish description when the user typed one (R4).
    /// No system prompt, no tool, no fallback. Without a description the body is the measured one, byte for
    /// byte.
    public static func request(image: JPEGImage, model: HostedModel, hint: DishHint? = nil) -> HTTPRequest {
        var content: [Block] = [.image(base64: image.bytes.base64EncodedString()), .text(model.prompt)]
        if let hint { content.append(.text(Prompt.description(hint))) }
        let turn = Turn(role: "user", content: content)
        let body =
            switch model {
            case .claudeSonnet:
                Body(
                    model: model.rawValue, maxTokens: 600, thinking: Thinking(type: "between_tools"),
                    outputConfig: nil, messages: [turn])
            case .kimi:
                Body(
                    model: model.rawValue, maxTokens: 4000, thinking: nil, outputConfig: OutputConfig(effort: "low"),
                    messages: [turn])
            }
        let encoder = JSONEncoder()
        // Sorted keys make the body the same bytes every time. A base64 text has slashes.
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        // Strings and integers always encode.
        let data = try! encoder.encode(body)
        // The SDK of the evaluation sent this version to both endpoints.
        return HTTPRequest(
            url: model.endpoint, method: "POST",
            headers: ["content-type": "application/json", "anthropic-version": apiVersion],
            body: data, model: model)
    }
}

/// A field that is nil is left out of the body.
private struct Body: Encodable {
    let model: String
    let maxTokens: Int
    let thinking: Thinking?
    let outputConfig: OutputConfig?
    let messages: [Turn]

    enum CodingKeys: String, CodingKey {
        case model
        case maxTokens = "max_tokens"
        case thinking
        case outputConfig = "output_config"
        case messages
    }
}

private struct Thinking: Encodable {
    let type: String
}

private struct OutputConfig: Encodable {
    let effort: String
}

private struct Turn: Encodable {
    let role: String
    let content: [Block]
}

private enum Block: Encodable {
    case image(base64: String)
    case text(String)

    enum Keys: String, CodingKey {
        case type
        case source
        case text
    }

    enum SourceKeys: String, CodingKey {
        case type
        case mediaType = "media_type"
        case data
    }

    func encode(to encoder: Encoder) throws {
        var block = encoder.container(keyedBy: Keys.self)
        switch self {
        case .image(let base64):
            try block.encode("image", forKey: .type)
            var source = block.nestedContainer(keyedBy: SourceKeys.self, forKey: .source)
            try source.encode("base64", forKey: .type)
            try source.encode("image/jpeg", forKey: .mediaType)
            try source.encode(base64, forKey: .data)
        case .text(let text):
            try block.encode("text", forKey: .type)
            try block.encode(text, forKey: .text)
        }
    }
}
