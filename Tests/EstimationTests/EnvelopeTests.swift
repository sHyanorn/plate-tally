import Core
import Foundation
import Testing

@testable import Estimation

private let oneItem = #"{"items": [{"name": "rice", "grams": 100, "kcal": 130}]}"#

@Suite struct EnvelopeTests {
    @Test func thinkingBlocksAreIgnoredAndTextBlocksAreJoinedWithoutSeparator() throws {
        let body = try response(
            blocks: [
                ["type": "thinking", "thinking": "", "signature": "x"],
                ["type": "text", "text": #"{"items": ["#],
                ["type": "text", "text": #"{"name": "rice", "grams": 100, "kcal": 130}]}"#],
            ])
        let reply = try Estimation.read(status: 200, body: body)
        #expect(try reply.items.get() == [FoodItem(name: "rice", grams: 100, kcal: 130)])
    }

    /// A reply of Claude Opus 5.6 that thinks first, in the shape the API gives by default: the thinking text is
    /// empty, a signature follows, and the thinking is billed as output. No reply of amendment 7's 600 has one.
    @Test func anOpusReplyThatThinksFirstGivesItsText() throws {
        let body = try response(
            blocks: [
                ["type": "thinking", "thinking": "", "signature": "EqQBCkYIBxgC"],
                ["type": "text", "text": oneItem, "citations": NSNull()],
            ],
            input: 1237, output: 412, extraUsage: ["output_tokens_details": ["thinking_tokens": 300]])
        let reply = try Estimation.read(status: 200, body: body)
        #expect(try reply.items.get() == [FoodItem(name: "rice", grams: 100, kcal: 130)])
        #expect(reply.usage == Usage(inputTokens: 1237, outputTokens: 412))
    }

    @Test func usageComesWithTheItems() throws {
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, input: 566, output: 107))
        #expect(reply.usage == Usage(inputTokens: 566, outputTokens: 107))
        #expect(try reply.items.get().count == 1)
    }

    /// A call whose reply fails validation is billed all the same (SPEC, Cost).
    @Test func usageComesWithAnInvalidReply() throws {
        let reply = try Estimation.read(status: 200, body: response(text: "nope", input: 1036, output: 3))
        #expect(reply.usage == Usage(inputTokens: 1036, outputTokens: 3))
        #expect(reply.items.failure?.reason == .notJSON)
    }

    @Test func theCacheCountsAreReadAndOtherFieldsOfTheUsageAreIgnored() throws {
        let extra: [String: Any] = [
            "cache_read_input_tokens": 5, "service_tier": "standard", "speed": "standard",
            "cache_creation": ["ephemeral_5m_input_tokens": 0], "server_tool_use": NSNull(),
        ]
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, extraUsage: extra))
        #expect(reply.usage == Usage(inputTokens: 100, outputTokens: 50, cacheReadInputTokens: 5))
    }

    /// A reply of Kimi K3.1 Pro as amendment 5 recorded it (eval/raw/kimi-k3.1-pro/p2/dish_1557861216.json): a
    /// thinking block without a signature before the text, and the platform's own cache write in the usage.
    @Test func aKimiReplyGivesItsTextAndItsCacheCounts() throws {
        let usage: [String: Any] = [
            "cache_creation": ["ephemeral_1h_input_tokens": 0, "ephemeral_5m_input_tokens": 512],
            "cache_creation_input_tokens": 512, "cache_read_input_tokens": 0, "cached_tokens": 0,
            "completion_tokens": 32, "inference_geo": "not_available", "input_tokens": 95, "output_tokens": 32,
            "output_tokens_details": ["thinking_tokens": 14], "prompt_tokens": 607, "server_tool_use": NSNull(),
            "service_tier": "standard", "speed": NSNull(), "total_tokens": 639,
        ]
        let message: [String: Any] = [
            "id": "chatcmpl-1", "type": "message", "role": "assistant", "model": "kimi-k3.1-pro",
            "content": [
                ["type": "thinking", "thinking": "I should respond JSON only.", "signature": NSNull()],
                ["type": "text", "text": oneItem, "citations": NSNull()],
            ],
            "stop_reason": "end_turn", "stop_sequence": NSNull(), "usage": usage,
        ]
        let reply = try Estimation.read(status: 200, body: JSONSerialization.data(withJSONObject: message))
        #expect(try reply.items.get() == [FoodItem(name: "rice", grams: 100, kcal: 130)])
        #expect(reply.usage == Usage(inputTokens: 95, outputTokens: 32, cacheCreationInputTokens: 512))
    }

    @Test func aOneHourCacheWriteIsReadApart() throws {
        let extra: [String: Any] = [
            "cache_creation_input_tokens": 30, "cache_creation": ["ephemeral_1h_input_tokens": 20],
        ]
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, extraUsage: extra))
        #expect(reply.usage == Usage(inputTokens: 100, outputTokens: 50, cacheCreationInputTokens: 30, cacheCreation1hInputTokens: 20))
    }

    @Test func absentOrNullCacheCountsAreZero() throws {
        let extra: [String: Any] = [
            "cache_read_input_tokens": NSNull(), "cache_creation_input_tokens": NSNull(), "cache_creation": NSNull(),
        ]
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, extraUsage: extra))
        #expect(reply.usage == Usage(inputTokens: 100, outputTokens: 50))
    }

    @Test(arguments: [
        ["cache_read_input_tokens": -1], ["cache_creation_input_tokens": -1],
        ["cache_creation": ["ephemeral_1h_input_tokens": -1]], ["cache_read_input_tokens": "1"],
    ] as [[String: any Sendable]])
    func aBadCacheCountIsNoUsage(extra: [String: any Sendable]) throws {
        let body = try response(text: oneItem, extraUsage: extra)
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 200, body: body) }
        #expect(error?.reason == .badResponse)
    }

    @Test func aRefusalIsAnErrorWhateverTheTextSays() throws {
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, stop: "refusal", output: 0))
        #expect(reply.items.failure == .refusal)
        #expect(reply.usage.outputTokens == 0)
    }

    @Test func aCutOffReplyIsAnErrorEvenIfItsTextParses() throws {
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, stop: "max_tokens", output: 600))
        let error = try #require(reply.items.failure)
        #expect(error.reason == .maxTokens)
        #expect(error.description == "max_tokens: the reply was cut off: expected a finished reply, saw stop reason max_tokens after 600 output tokens")
    }

    @Test(arguments: [Optional("end_turn"), "stop_sequence", nil])
    func otherStopReasonsAreRead(stop: String?) throws {
        let reply = try Estimation.read(status: 200, body: response(text: oneItem, stop: stop))
        #expect(try reply.items.get().count == 1)
    }

    @Test func noTextBlockIsAnEmptyText() throws {
        let body = try response(blocks: [["type": "thinking", "thinking": "hm", "signature": "x"]])
        #expect(try Estimation.read(status: 200, body: body).items.failure?.reason == .emptyText)
    }

    @Test(arguments: [
        "", "not json", "[]", "{}", #"{"content": [], "stop_reason": "end_turn"}"#,
        #"{"content": [], "stop_reason": "end_turn", "usage": {"input_tokens": "1", "output_tokens": 1}}"#,
        #"{"content": [], "stop_reason": "end_turn", "usage": {"input_tokens": 1}}"#,
    ])
    func aBodyWithoutUsageCannotBeBilledAndThrows(body: String) {
        let error = #expect(throws: EstimationError.self) {
            try Estimation.read(status: 200, body: Data(body.utf8))
        }
        #expect(error?.reason == .badResponse)
    }

    /// A count below 0 is not a usage: it would cost less than nothing and write a log the next start refuses.
    @Test(arguments: [(-1, 0), (0, -1)])
    func aNegativeTokenCountIsNoUsage(input: Int, output: Int) throws {
        let body = try response(text: oneItem, input: input, output: output)
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 200, body: body) }
        #expect(error?.reason == .badResponse)
        #expect(error?.what == "the response has no usage")
    }

    /// The usage is read on its own: a response that states its tokens was billed, whatever else is wrong
    /// with it (SPEC, Cost).
    @Test(arguments: [
        #"{"stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}"#,
        #"{"content": "x", "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}"#,
        #"{"content": [{"text": "x"}], "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}"#,
    ])
    func aBodyWithUsageAndABrokenEnvelopeIsBilledAndIsABadResponse(body: String) throws {
        let reply = try Estimation.read(status: 200, body: Data(body.utf8))
        #expect(reply.usage == Usage(inputTokens: 1, outputTokens: 1))
        #expect(reply.items.failure?.reason == .badResponse)
    }

    @Test func aMissingUsageIsNamed() {
        let body = #"{"content": [], "stop_reason": "end_turn"}"#
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 200, body: Data(body.utf8)) }
        #expect(error?.saw == "no key usage")
    }

    @Test func anErrorBodyGivesStatusTypeAndMessage() {
        let body = #"{"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}"#
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 401, body: Data(body.utf8)) }
        #expect(
            error?.description
                == "http: the request failed: expected status 200, saw status 401, authentication_error: invalid x-api-key")
    }

    /// The answer to a key whose workspace does not keep data for 30 days, which Claude Opus 5.6 requires. The
    /// screen shows the provider's sentence whole: it says what is wrong and what to turn on (SPEC, Privacy).
    @Test func aWorkspaceWithoutDataRetentionIsToldSoInTheProvidersWords() {
        let sentence =
            "In order to access this model, your organization or workspace must have data retention enabled."
        let body = #"{"type":"error","error":{"type":"invalid_request_error","message":"\#(sentence)"}}"#
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 400, body: Data(body.utf8)) }
        #expect(error?.reason == .http)
        #expect(
            error?.sentence
                == "the request failed: expected status 200, saw status 400, invalid_request_error: \(sentence)")
    }

    @Test func aBodyThatIsNotAnErrorObjectIsQuoted() {
        let error = #expect(throws: EstimationError.self) {
            try Estimation.read(status: 529, body: Data("<html>Overloaded</html>".utf8))
        }
        #expect(error?.saw == #"status 529, body "<html>Overloaded</html>""#)
    }

    /// Only status 200 is a message. A response of another status that states its usage was billed all the same.
    @Test(arguments: [201, 204, 301, 400, 429, 500, 529])
    func anotherStatusWithUsageIsBilledAndIsAnHTTPError(status: Int) throws {
        let reply = try Estimation.read(status: status, body: response(text: oneItem))
        #expect(reply.usage == Usage(inputTokens: 100, outputTokens: 50))
        #expect(reply.items.failure?.reason == .http)
    }
}
