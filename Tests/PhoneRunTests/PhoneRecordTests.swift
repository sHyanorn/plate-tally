import Foundation
import Testing

@testable import Estimation
@testable import PhoneRun

/// The status and reason of each P2 row of one model in one table of eval/results, by dish id.
private func evaluationJudgements(table: String, model: String) throws -> [String: Judgement] {
    let lines = try repoText("eval/results/\(table)").split(separator: "\n")
        .map { $0.split(separator: "\t", omittingEmptySubsequences: false).map(String.init) }
    let header = try #require(lines.first)
    func column(_ name: String) throws -> Int { try #require(header.firstIndex(of: name), "no column \(name)") }
    let (modelAt, promptAt, dishAt) = (try column("model"), try column("prompt"), try column("dish_id"))
    let (statusAt, reasonAt) = (try column("status"), try column("reason"))
    var judgements: [String: Judgement] = [:]
    for fields in lines.dropFirst() where fields[modelAt] == model && fields[promptAt] == "p2" {
        judgements[fields[dishAt]] = Judgement(status: fields[statusAt], reason: fields[reasonAt])
    }
    return judgements
}

/// A PNG's first 24 bytes: the signature and an IHDR chunk with this width and height. No image is used.
func pngHeader(width: Int, height: Int) -> Data {
    func number(_ value: Int) -> [UInt8] { [24, 16, 8, 0].map { UInt8(truncatingIfNeeded: value >> $0) } }
    return Data([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0, 0, 0, 13] + Array("IHDR".utf8) + number(width)
        + number(height))
}

/// One call of eval/tests/fixtures/phone/inputs.json: what the build has after the client returns.
struct FixtureCall {
    let call: Call
    let imageSHA256: String
    let answer: Answer
    let started: Date
    let elapsed: Duration
    let readings: (before: DeviceReadings, after: DeviceReadings)

    static func all() throws -> [FixtureCall] {
        let inputs = try repoObject("eval/tests/fixtures/phone/inputs.json")
        let calls = try #require(inputs["calls"] as? [[String: Any]])
        let plan = Dictionary(uniqueKeysWithValues: (CallPlan.trial + CallPlan.run).map { ($0.path, $0) })
        return try calls.map { c in
            let device = try #require(c["device"] as? [String: Any])
            func readings(_ when: String) throws -> DeviceReadings {
                DeviceReadings(
                    modelIdentifier: try #require(device["model_identifier"] as? String),
                    iosVersion: try #require(device["ios_version"] as? String),
                    availableMemory: try #require(device["available_memory_\(when)"] as? Int),
                    footprint: try #require(device["footprint_\(when)"] as? Int),
                    thermalState: try #require(ThermalState(rawValue: device["thermal_state"] as? String ?? "")),
                    batteryLevel: try #require(device["battery_level"] as? Double),
                    charging: try #require(device["charging"] as? Bool))
            }
            let startedUTC = try #require(c["started_utc"] as? String)
            let started = try #require(ISO8601DateFormatter().date(from: startedUTC))
            let path = try #require(c["path"] as? String)
            let seconds = try #require(c["elapsed_s"] as? Double)
            return FixtureCall(
                call: try #require(plan[path]),
                imageSHA256: try #require(c["image_sha256"] as? String),
                answer: Answer(
                    text: try #require(c["text"] as? String), stopReason: try #require(c["stop_reason"] as? String),
                    promptTokens: try #require(c["prompt_tokens"] as? Int),
                    outputTokens: try #require(c["output_tokens"] as? Int),
                    imageMS: try #require(c["image_ms"] as? Double), promptMS: try #require(c["prompt_ms"] as? Double),
                    generateMS: try #require(c["generate_ms"] as? Double)),
                started: started, elapsed: .milliseconds(Int((seconds * 1000).rounded())),
                readings: (try readings("before"), try readings("after")))
        }
    }

    func record(_ result: ClientResult? = nil) throws -> PhoneRecord {
        try PhoneRecord.make(
            call: call, png: pngHeader(width: 640, height: 480), pngSHA256: imageSHA256,
            result: result ?? .answered(answer), prefix: "<think>\n\n</think>\n\n", started: started,
            elapsed: elapsed, before: readings.before, after: readings.after)
    }
}

@Suite struct JudgementTests {
    /// Amendment 4, Response handling: the build's status and reason must be the scorer's. The 1,200 recorded
    /// P2 replies it names, each judged by the build and compared with the evaluation's row.
    @Test(arguments: [
        ("claude-haiku-5-5", "per_call.tsv"), ("claude-sonnet-5-5", "per_call.tsv"),
        ("gemma-4-e2b-it-q4_0", "per_call_local.tsv"), ("qwen3.5-4b-q4_k_m-a3", "per_call_local.tsv"),
    ])
    func eachRecordedReplyIsJudgedAsTheScorerJudgedIt(model: String, table: String) throws {
        let expected = try evaluationJudgements(table: table, model: model)
        let folder = repoRoot().appendingPathComponent("eval/raw/\(model)/p2")
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "json" }
        #expect(files.count == 300 && expected.count == 300)
        for file in files {
            let record = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? [String: Any])
            let response = try JSONSerialization.data(withJSONObject: try #require(record["response"]))
            let dish = file.deletingPathExtension().lastPathComponent
            #expect(try Judgement.of(response: response) == expected[dish], "\(model) \(dish)")
        }
    }

    @Test func aRefusalAndACutOffAreJudgedAsTheScorerDoes() throws {
        func judged(_ stop: String) throws -> Judgement {
            let body: [String: Any] = [
                "content": [["type": "text", "text": #"{"items": []}"#]], "stop_reason": stop,
                "usage": ["input_tokens": 417, "output_tokens": 600],
            ]
            return try Judgement.of(response: JSONSerialization.data(withJSONObject: body))
        }
        #expect(try judged("refusal") == Judgement(status: "refusal", reason: "refusal"))
        #expect(try judged("max_tokens") == Judgement(status: "invalid", reason: "max_tokens"))
        #expect(try judged("end_turn") == Judgement(status: "ok", reason: ""))
    }
}

@Suite struct PhoneRecordTests {
    /// The records the build writes from the fixture's client answers and readings are the fixture's records,
    /// which eval/plate_eval/phone.py reads (ruling 14). JSON is compared as values: Swift and Python lay it out
    /// differently.
    @Test func theRecordsAreThoseOfTheExportFixture() throws {
        let calls = try FixtureCall.all()
        #expect(calls.count == 13)
        for fixture in calls {
            let written = try fixture.record().encoded()
            let expected = try repoFile("eval/tests/fixtures/phone/export/qwen3.5-4b-q4_k_m-phone/\(fixture.call.path)")
            #expect(try json(written) == json(expected), "\(fixture.call.path)")
            #expect(written.last == UInt8(ascii: "\n"))
            #expect(try JSONDecoder().decode(PhoneRecord.self, from: written) == fixture.record())
        }
    }

    @Test func aFailedCallIsAnErrorRecordWithTheClientsMessage() throws {
        let fixture = try #require(try FixtureCall.all().first)
        let message = String(repeating: "é", count: 499) + "\u{1F600}" + "cut"
        let record = try fixture.record(.failed(message: message))
        #expect(record.status == "error" && record.reason == "LocalModelError")
        let value = try json(record.encoded())
        guard case .object(let fields) = value, case .object(let error)? = fields["error"] else {
            Issue.record("no error object in \(value)")
            return
        }
        #expect(fields["response"] == .null && fields["request"] == .null && fields["attempts"] == .array([]))
        #expect(error["type"] == .string("LocalModelError") && error["status"] == .null && error["request_id"] == .null)
        // At most 500 code points, as the runner keeps of an API error's message.
        #expect(error["message"] == .string(String(repeating: "é", count: 499) + "\u{1F600}"))
        guard case .object(let runtime)? = fields["runtime"] else { return }
        #expect(runtime["image_ms"] == .null)
    }

    /// Memory and footprint before and after the call; the thermal state, battery and charging that the rules
    /// read before it.
    @Test func theReadingsAreThoseBeforeAndAfterTheCall() throws {
        let fixture = try #require(try FixtureCall.all().first)
        let before = DeviceReadings(
            modelIdentifier: "iPhone0,0", iosVersion: "0.0", availableMemory: 2, footprint: 3, thermalState: .fair,
            batteryLevel: 0.5, charging: true)
        let after = DeviceReadings(
            modelIdentifier: "iPhone0,0", iosVersion: "0.0", availableMemory: 1, footprint: 4, thermalState: .serious,
            batteryLevel: 0.4, charging: false)
        let made = try PhoneRecord.make(
            call: fixture.call, png: pngHeader(width: 640, height: 480), pngSHA256: fixture.imageSHA256,
            result: .answered(fixture.answer), prefix: "", started: fixture.started, elapsed: fixture.elapsed,
            before: before, after: after)
        #expect(made.device == PhoneRecord.Device(
            modelIdentifier: "iPhone0,0", iosVersion: "0.0", availableMemoryBefore: 2, availableMemoryAfter: 1,
            footprintBefore: 3, footprintAfter: 4, thermalState: .fair, batteryLevel: 0.5, charging: true))
    }

    @Test func elapsedSecondsHaveThreeDecimalsRoundedHalfUp() {
        #expect(PhoneRecord.seconds(.milliseconds(19_934)) == 19.934)
        #expect(PhoneRecord.seconds(.microseconds(19_934_499)) == 19.934)
        #expect(PhoneRecord.seconds(.microseconds(19_934_500)) == 19.935)
        #expect(PhoneRecord.seconds(.nanoseconds(60_000_499_999)) == 60.0)
        #expect(PhoneRecord.seconds(.nanoseconds(60_000_500_000)) == 60.001)
        #expect(PhoneRecord.seconds(.zero) == 0)
    }

    @Test func theImageSizeComesFromItsHeader() throws {
        let size = try PhoneRecord.pngSize(pngHeader(width: 640, height: 480))
        let wide = try PhoneRecord.pngSize(pngHeader(width: 70_000, height: 1))
        #expect(size.0 == 640 && size.1 == 480 && wide.0 == 70_000 && wide.1 == 1)
        var jpeg = pngHeader(width: 640, height: 480)
        jpeg[0] = 0xFF
        #expect(throws: PhoneRunError.self) { try PhoneRecord.pngSize(jpeg) }
        #expect(throws: PhoneRunError.self) { try PhoneRecord.pngSize(pngHeader(width: 640, height: 480).prefix(23)) }
    }

    @Test func timesAreWrittenAsPythonsIsoformat() {
        #expect(UTC.text(Date(timeIntervalSince1970: 1_796_289_869.9)) == "2026-12-03T09:24:29+00:00")
    }
}
