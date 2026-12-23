/// The tokens a call was billed for, from the `usage` fields of the response. `inputTokens` excludes the
/// tokens read from the cache and those written to it. Moonshot AI's platform caches a repeated prefix by
/// itself (amendment 5); the Anthropic API caches only on request, which the app never makes, so for Claude
/// Opus 5.6 the cache counts are 0.
public struct Usage: Equatable, Sendable, Codable {
    public var inputTokens: Int
    public var outputTokens: Int
    public var cacheReadInputTokens: Int
    /// Every token written to the cache, those with a lifetime of 1 hour included.
    public var cacheCreationInputTokens: Int
    public var cacheCreation1hInputTokens: Int

    public init(
        inputTokens: Int, outputTokens: Int, cacheReadInputTokens: Int = 0, cacheCreationInputTokens: Int = 0,
        cacheCreation1hInputTokens: Int = 0
    ) {
        self.inputTokens = inputTokens
        self.outputTokens = outputTokens
        self.cacheReadInputTokens = cacheReadInputTokens
        self.cacheCreationInputTokens = cacheCreationInputTokens
        self.cacheCreation1hInputTokens = cacheCreation1hInputTokens
    }

    private enum CodingKeys: String, CodingKey {
        case inputTokens, outputTokens, cacheReadInputTokens, cacheCreationInputTokens, cacheCreation1hInputTokens
    }

    /// A call log written before the second model has no cache counts; they were 0.
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        inputTokens = try values.decode(Int.self, forKey: .inputTokens)
        outputTokens = try values.decode(Int.self, forKey: .outputTokens)
        cacheReadInputTokens = try values.decodeIfPresent(Int.self, forKey: .cacheReadInputTokens) ?? 0
        cacheCreationInputTokens = try values.decodeIfPresent(Int.self, forKey: .cacheCreationInputTokens) ?? 0
        cacheCreation1hInputTokens = try values.decodeIfPresent(Int.self, forKey: .cacheCreation1hInputTokens) ?? 0
    }
}
