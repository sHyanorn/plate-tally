import Foundation
import Testing

@testable import Estimation

/// One row of a per-call table of eval/results, the evaluation's verdict on one recorded call.
private struct EvaluationRow {
    let status: String
    let reason: String
    let predictedKcal: Double?
    let inputTokens: Int
    let outputTokens: Int
}

/// The rows of one model and prompt in one table, by dish id, of one set of dishes when the table has several.
private func evaluationRows(table: String, model: String, prompt: String, set: String?) throws -> [String: EvaluationRow] {
    let file = repoRoot().appendingPathComponent("eval/results/\(table)")
    let lines = String(decoding: try Data(contentsOf: file), as: UTF8.self)
        .split(separator: "\n").map { $0.split(separator: "\t", omittingEmptySubsequences: false) }
    let header = try #require(lines.first)
    func column(_ name: String) throws -> Int { try #require(header.firstIndex { $0 == name }, "no column \(name)") }
    let (modelAt, promptAt, dishAt) = (try column("model"), try column("prompt"), try column("dish_id"))
    let (statusAt, reasonAt, kcalAt) = (try column("status"), try column("reason"), try column("pred_kcal"))
    let setAt = try set.map { _ in try column("set") }
    let (inputAt, outputAt) = (try column("input_tokens"), try column("output_tokens"))

    var rows: [String: EvaluationRow] = [:]
    for fields in lines.dropFirst() where fields[modelAt] == model && fields[promptAt] == prompt {
        if let set, let setAt, fields[setAt] != set { continue }
        rows[String(fields[dishAt])] = EvaluationRow(
            status: String(fields[statusAt]), reason: String(fields[reasonAt]),
            predictedKcal: Double(fields[kcalAt]),
            inputTokens: try #require(Int(fields[inputAt])), outputTokens: try #require(Int(fields[outputAt])))
    }
    return rows
}

/// The body of each recorded response in one folder of eval/raw, by dish id.
private func recordedResponses(folder: String) throws -> [String: Data] {
    let folder = repoRoot().appendingPathComponent("eval/raw/\(folder)")
    var bodies: [String: Data] = [:]
    for file in try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
    where file.pathExtension == "json" {
        let record = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? [String: Any])
        let message = try #require(record["response"] as? [String: Any], "\(file.lastPathComponent) has no response")
        bodies[file.deletingPathExtension().lastPathComponent] = try JSONSerialization.data(withJSONObject: message)
    }
    return bodies
}

@Suite struct RecordedRepliesTests {
    /// The 1,200 recorded P2 replies that amendment 4 names and the 300 of amendment 5, 300 per cell, each judged
    /// by the rules of the app and compared with the evaluation's row for the same dish. Kimi's hold thinking
    /// blocks before the text, which the app ignores as the evaluation did. qwen3.5-4b-q4_k_m is not among them: it keeps
    /// the registered handling, without the step of amendment 3, and its 16 replies fail there as not_json.
    @Test(arguments: [
        ("claude-haiku-5-5", "per_call.tsv", ["ok": 300]),
        ("claude-sonnet-5-5", "per_call.tsv", ["ok": 295, "not_json": 4, "wrong_keys": 1]),
        ("gemma-4-e2b-it-q4_0", "per_call_local.tsv", ["ok": 294, "max_tokens": 5, "too_many_items": 1]),
        ("qwen3.5-4b-q4_k_m-a3", "per_call_local.tsv", ["ok": 299, "max_tokens": 1]),
        ("kimi-k3.1-pro", "per_call_kimi.tsv", ["ok": 300]),
    ])
    func eachRecordedReplyIsJudgedAsTheEvaluationJudgedIt(model: String, table: String, expected: [String: Int])
        throws
    {
        let rows = try evaluationRows(table: table, model: model, prompt: "p2", set: nil)
        try judge(recordedResponses(folder: "\(model)/p2"), as: rows, expected: expected)
    }

    /// The 600 replies of Claude Opus 5.6 to P3 (amendment 7), which the app sends (D061).
    @Test(arguments: [("large", ["ok": 300]), ("original", ["ok": 299, "bad_value": 1])])
    func eachReplyOfOpusIsJudgedAsTheEvaluationJudgedIt(set: String, expected: [String: Int]) throws {
        let model = HostedModel.claudeOpus.rawValue
        let rows = try evaluationRows(table: "per_call_a7.tsv", model: model, prompt: "p3", set: set)
        try judge(recordedResponses(folder: "amendment-7/\(model)/\(set)/p3"), as: rows, expected: expected)
    }

    private func judge(_ bodies: [String: Data], as rows: [String: EvaluationRow], expected: [String: Int]) throws {
        #expect(bodies.count == 300 && Set(bodies.keys) == Set(rows.keys))

        var counts: [String: Int] = [:]
        for (dish, body) in bodies {
            let row = try #require(rows[dish], "no row for \(dish)")
            let reply = try Estimation.read(status: 200, body: body)
            switch reply.items {
            case .success(let items):
                counts["ok", default: 0] += 1
                let total = items.reduce(0) { $0 + $1.kcal }
                #expect(row.status == "ok" && row.reason == "", "\(dish): the evaluation has \(row.status) \(row.reason)")
                #expect(row.predictedKcal == total, "\(dish): kcal \(String(describing: row.predictedKcal)) there, \(total) here")
            case .failure(let error):
                counts[error.reason.rawValue, default: 0] += 1
                #expect(
                    row.status == "invalid" && row.reason == error.reason.rawValue,
                    "\(dish): \(error.reason.rawValue) here, \(row.status) \(row.reason) there")
                #expect(row.predictedKcal == nil, "\(dish): kcal")
            }
            // The tables count every input token of a call; Kimi's replies split off those of the cache.
            let usage = reply.usage
            let input = usage.inputTokens + usage.cacheReadInputTokens + usage.cacheCreationInputTokens
            #expect(row.inputTokens == input, "\(dish): input tokens")
            #expect(row.outputTokens == reply.usage.outputTokens, "\(dish): output tokens")
        }
        #expect(counts == expected)
    }
}
