import Core
import Estimation
import Foundation
import Testing

@testable import Cost

private func repoRoot(file: String = #filePath) -> URL {
    URL(fileURLWithPath: file).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent()
}

func decimal(_ text: String) -> Decimal { Decimal(string: text)! }

private let sonnet = "claude-sonnet-5-5"
private let opus = "claude-opus-5-6"
private let kimi = "kimi-k3.1-pro"

@Suite struct PricingTests {
    @Test func theTableHoldsTheSpecPricesAndTheDayTheyWereRead() {
        #expect(Pricing.table.count == 3)
        #expect(Pricing.table[sonnet] == Price(currency: .usd, input: 2, output: 10, cache: nil, readOn: "2026-11-22"))
        #expect(Pricing.table[opus] == Price(currency: .usd, input: 4, output: 20, cache: nil, readOn: "2026-12-23"))
        #expect(
            Pricing.table[kimi]
                == Price(
                    currency: .cny, input: 13, output: 68,
                    cache: CachePrice(read: decimal("1.3"), write5m: 13, write1h: 26), readOn: "2026-12-07T12:18:39Z"))
    }

    @Test func everyModelTheAppCanSendHasAPrice() {
        #expect(HostedModel.allCases.allSatisfy { Pricing.table[$0.rawValue] != nil })
    }

    @Test(arguments: [
        (566, 107, "0.002202"), (1_000_000, 0, "2"), (0, 1_000_000, "10"), (0, 0, "0"), (1, 0, "0.000002"),
        (0, 1, "0.00001"), (1036, 3, "0.002102"), (169_800, 36_295, "0.70255"),
    ])
    func costIsInputAndOutputTokensTimesTheirPrices(input: Int, output: Int, usd: String) throws {
        #expect(
            try Pricing.cost(of: Usage(inputTokens: input, outputTokens: output), model: sonnet) == Money(decimal(usd), .usd))
    }

    @Test(arguments: [
        (615, 118, "0.00482"), (1_000_000, 0, "4"), (0, 1_000_000, "20"), (1, 0, "0.000004"), (0, 1, "0.00002"),
    ])
    func opusIsCostedAtItsOwnPrices(input: Int, output: Int, usd: String) throws {
        #expect(
            try Pricing.cost(of: Usage(inputTokens: input, outputTokens: output), model: opus) == Money(decimal(usd), .usd))
    }

    /// The request to Claude never asks for the cache, so cache counts, which the API reports as 0, are not costed.
    @Test(arguments: [(sonnet, "0.002202"), (opus, "0.004404")])
    func claudeIsCostedOnInputAndOutputOnly(model: String, usd: String) throws {
        let usage = Usage(
            inputTokens: 566, outputTokens: 107, cacheReadInputTokens: 9, cacheCreationInputTokens: 9,
            cacheCreation1hInputTokens: 9)
        #expect(try Pricing.cost(of: usage, model: model) == Money(decimal(usd), .usd))
    }

    /// Amendment 5, Cost: (input + 5-minute writes) x 13 + 1-hour writes x 26 + reads x 1.30 + output x 68, per
    /// million, in CNY. The first case is the evaluation's first Kimi record.
    @Test(arguments: [
        (Usage(inputTokens: 95, outputTokens: 32, cacheCreationInputTokens: 512), "0.010067"),
        (Usage(inputTokens: 1_000_000, outputTokens: 0), "13"),
        (Usage(inputTokens: 0, outputTokens: 1_000_000), "68"),
        (Usage(inputTokens: 0, outputTokens: 0, cacheReadInputTokens: 1_000_000), "1.3"),
        (Usage(inputTokens: 0, outputTokens: 0, cacheReadInputTokens: 1), "0.0000013"),
        (Usage(inputTokens: 0, outputTokens: 0, cacheCreationInputTokens: 1000, cacheCreation1hInputTokens: 400), "0.0182"),
        (Usage(inputTokens: 0, outputTokens: 0, cacheCreationInputTokens: 100, cacheCreation1hInputTokens: 400), "0.0104"),
        (Usage(inputTokens: 0, outputTokens: 0), "0"),
    ])
    func kimiIsCostedInCNYWithItsCacheParts(usage: Usage, cny: String) throws {
        #expect(try Pricing.cost(of: usage, model: kimi) == Money(decimal(cny), .cny))
    }

    /// A Double sum of ten 0.000002 is not 0.00002. A Decimal sum is.
    @Test func sumsAreExact() throws {
        let one = try Pricing.cost(of: Usage(inputTokens: 1, outputTokens: 0), model: sonnet).amount
        #expect((0..<10).reduce(Decimal.zero) { total, _ in total + one } == decimal("0.00002"))
    }

    @Test func anUnknownModelIsRefusedWithTheKnownOnes() {
        let error = #expect(throws: CostError.self) {
            try Pricing.cost(of: Usage(inputTokens: 1, outputTokens: 1), model: "no-such-model")
        }
        #expect(error == .unknownModel("no-such-model", known: [opus, sonnet, kimi]))
        #expect(
            error?.description
                == "the model has no price: expected one of claude-opus-5-6, claude-sonnet-5-5, kimi-k3.1-pro, saw no-such-model")
    }

    /// A reply that fails R5 or R6 comes back with its usage, and the call is billed all the same.
    @Test func aReplyThatFailsValidationIsStillCosted() throws {
        let body = try JSONSerialization.data(withJSONObject: [
            "content": [["type": "text", "text": "about 300 kcal"]], "stop_reason": "end_turn",
            "usage": ["input_tokens": 1036, "output_tokens": 3],
        ])
        let reply = try Estimation.read(status: 200, body: body)
        #expect(reply.items.isFailure)
        #expect(try Pricing.cost(of: reply.usage, model: sonnet) == Money(decimal("0.002102"), .usd))
    }
}

@Suite struct RecordedCallsTests {
    private func rows() throws -> [String: Double] {
        let file = repoRoot().appendingPathComponent("eval/results/per_call.tsv")
        let lines = String(decoding: try Data(contentsOf: file), as: UTF8.self).split(separator: "\n")
            .map { $0.split(separator: "\t", omittingEmptySubsequences: false) }
        let header = try #require(lines.first)
        let (model, prompt) = (try #require(header.firstIndex { $0 == "model" }), try #require(header.firstIndex { $0 == "prompt" }))
        let (dish, cost) = (try #require(header.firstIndex { $0 == "dish_id" }), try #require(header.firstIndex { $0 == "cost_usd" }))
        var costs: [String: Double] = [:]
        for fields in lines.dropFirst() where fields[model] == sonnet && fields[prompt] == "p2" {
            let usd = try #require(Double(String(fields[cost])))
            costs[String(fields[dish])] = usd
        }
        return costs
    }

    /// The 300 recorded calls of the chosen model and prompt (D009): 169,800 input and 36,295 output
    /// tokens, 0.70255 USD. The cost_usd column of eval/results/per_call.tsv sums to the same number.
    @Test func theRecordedCallsCostWhatTheEvaluationSaidIncludingTheInvalidOnes() throws {
        let expected = try rows()
        let folder = repoRoot().appendingPathComponent("eval/raw/\(sonnet)/p2")
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "json" }
        #expect(files.count == 300 && expected.count == 300)

        var total = Decimal.zero
        var tokens = (input: 0, output: 0)
        var invalid = 0
        for file in files {
            let record = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? [String: Any])
            let message = try #require(record["response"] as? [String: Any])
            let reply = try Estimation.read(status: 200, body: JSONSerialization.data(withJSONObject: message))
            let cost = try Pricing.cost(of: reply.usage, model: sonnet).amount
            let dish = file.deletingPathExtension().lastPathComponent
            // The evaluation computed in binary floats, so its column is off by up to 1e-18 per row.
            #expect(abs(NSDecimalNumber(decimal: cost).doubleValue - (expected[dish] ?? .nan)) < 1e-12, "\(dish)")
            total += cost
            tokens.input += reply.usage.inputTokens
            tokens.output += reply.usage.outputTokens
            if reply.items.isFailure { invalid += 1 }
        }
        #expect(invalid == 5)
        #expect(tokens.input == 169_800 && tokens.output == 36_295)
        #expect(total == decimal("0.70255"))
    }
}

/// The 600 recorded calls of Claude Opus 5.6 (amendment 7), costed by the app as the evaluation costed them:
/// 369,000 input and 87,151 output tokens, 3.21902 USD in all.
@Suite struct RecordedOpusCallsTests {
    @Test func theRecordedOpusCallsCostWhatTheEvaluationSaid() throws {
        var total = Decimal.zero
        var tokens = (input: 0, output: 0)
        for set in ["large", "original"] {
            let folder = repoRoot().appendingPathComponent("eval/raw/amendment-7/\(opus)/\(set)/p3")
            let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
                .filter { $0.pathExtension == "json" }
            #expect(files.count == 300)
            for file in files {
                let record = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? [String: Any])
                let message = try #require(record["response"] as? [String: Any])
                let reply = try Estimation.read(status: 200, body: JSONSerialization.data(withJSONObject: message))
                total += try Pricing.cost(of: reply.usage, model: opus).amount
                tokens.input += reply.usage.inputTokens
                tokens.output += reply.usage.outputTokens
            }
        }
        #expect(tokens.input == 369_000 && tokens.output == 87_151)
        #expect(total == decimal("3.21902"))
    }
}

/// The 300 recorded calls of amendment 5, costed by the app as the evaluation costed them: every row of the
/// cost_cny column of eval/results/per_call_kimi.tsv exactly, 7.417252 CNY in all.
@Suite struct RecordedKimiCallsTests {
    @Test func theRecordedKimiCallsCostWhatTheEvaluationSaid() throws {
        let file = repoRoot().appendingPathComponent("eval/results/per_call_kimi.tsv")
        let lines = String(decoding: try Data(contentsOf: file), as: UTF8.self).split(separator: "\n")
            .map { $0.split(separator: "\t", omittingEmptySubsequences: false) }
        let header = try #require(lines.first)
        let (dishAt, costAt) = (try #require(header.firstIndex { $0 == "dish_id" }), try #require(header.firstIndex { $0 == "cost_cny" }))
        let expected = Dictionary(uniqueKeysWithValues: lines.dropFirst().map { (String($0[dishAt]), decimal(String($0[costAt]))) })

        let folder = repoRoot().appendingPathComponent("eval/raw/\(kimi)/p2")
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "json" }
        #expect(files.count == 300 && expected.count == 300)
        var total = Decimal.zero
        for file in files {
            let record = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? [String: Any])
            let message = try #require(record["response"] as? [String: Any])
            let reply = try Estimation.read(status: 200, body: JSONSerialization.data(withJSONObject: message))
            let cost = try Pricing.cost(of: reply.usage, model: kimi)
            let dish = file.deletingPathExtension().lastPathComponent
            #expect(cost == Money(try #require(expected[dish]), .cny), "\(dish)")
            total += cost.amount
        }
        #expect(total == decimal("7.417252"))
    }
}

extension Result {
    var isFailure: Bool {
        if case .failure = self { return true }
        return false
    }
}
