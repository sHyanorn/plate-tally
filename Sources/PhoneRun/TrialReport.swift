import Foundation

/// The trial report the build writes into its run file after the 11th trial call, without showing it
/// (amendment 4, What is reported). The PC completes it after the import: the loads' placement and how many
/// replies equal those of qwen3.5-4b-q4_k_m-a3 (eval/plate_eval/scorer.py phone_trial).
public struct TrialReport: Codable, Equatable, Sendable {
    public let calls: Int
    public let statuses: [String: Int]
    public let secondsMean: Double
    public let secondsMax: Double
    /// nil when no call has a reply.
    public let inputTokensMean: Double?
    public let inputTokensMax: Int?
    public let outputTokensMean: Double?
    public let outputTokensMax: Int?
    /// The lowest os_proc_available_memory before a call and the highest phys_footprint after one.
    public let lowestAvailableMemory: Int
    public let highestFootprint: Int
    public let thermalStates: [String: Int]
    /// The lowest and the highest battery level before a call.
    public let batteryLevels: [Double]
    /// Whether any call was made while the phone was charging.
    public let charging: Bool
    public let loadSeconds: [Double]
    /// Whether the two replies to the first dish are equal in text bytes, stop reason and token counts; nil when
    /// either call failed.
    public let repeatEqual: Bool?

    enum CodingKeys: String, CodingKey {
        case calls, statuses, charging
        case secondsMean = "seconds_mean", secondsMax = "seconds_max"
        case inputTokensMean = "input_tokens_mean", inputTokensMax = "input_tokens_max"
        case outputTokensMean = "output_tokens_mean", outputTokensMax = "output_tokens_max"
        case lowestAvailableMemory = "lowest_available_memory", highestFootprint = "highest_footprint"
        case thermalStates = "thermal_states", batteryLevels = "battery_levels", loadSeconds = "load_seconds"
        case repeatEqual = "repeat_equal"
    }

    /// The report of the 11 trial records, in the order of the trial, and the load times before it.
    public static func make(records: [PhoneRecord], loadSeconds: [Double]) -> TrialReport {
        let seconds = records.map(\.elapsedS)
        let usages = records.compactMap(\.response?.usage)
        let devices = records.map(\.device)
        func mean(_ values: [Int]) -> Double? {
            values.isEmpty ? nil : Double(values.reduce(0, +)) / Double(values.count)
        }
        let first = records.first?.response
        let again = records.count == CallPlan.trial.count ? records.last?.response : nil
        return TrialReport(
            calls: records.count, statuses: counts(records.map(\.status)),
            secondsMean: thousandths(seconds.reduce(0, +) / Double(seconds.count)), secondsMax: seconds.max() ?? 0,
            inputTokensMean: mean(usages.map(\.inputTokens)).map(thousandths),
            inputTokensMax: usages.map(\.inputTokens).max(),
            outputTokensMean: mean(usages.map(\.outputTokens)).map(thousandths),
            outputTokensMax: usages.map(\.outputTokens).max(),
            lowestAvailableMemory: devices.map(\.availableMemoryBefore).min() ?? 0,
            highestFootprint: devices.map(\.footprintAfter).max() ?? 0,
            thermalStates: counts(devices.map(\.thermalState.rawValue)),
            batteryLevels: [devices.map(\.batteryLevel).min() ?? 0, devices.map(\.batteryLevel).max() ?? 0],
            charging: devices.contains { $0.charging }, loadSeconds: loadSeconds,
            repeatEqual: first.flatMap { a in again.map { b in sameReply(a, b) } })
    }

    /// eval/plate_eval/smoke.py same_reply: text bytes, stop reason and token counts.
    static func sameReply(_ a: PhoneRecord.Response, _ b: PhoneRecord.Response) -> Bool {
        Data(a.content.map(\.text).joined().utf8) == Data(b.content.map(\.text).joined().utf8)
            && a.stopReason == b.stopReason && a.usage == b.usage
    }

    private static func counts(_ names: [String]) -> [String: Int] {
        names.reduce(into: [:]) { $0[$1, default: 0] += 1 }
    }

    private static func thousandths(_ value: Double) -> Double { (value * 1000).rounded() / 1000 }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(calls, forKey: .calls)
        try values.encode(statuses, forKey: .statuses)
        try values.encode(secondsMean, forKey: .secondsMean)
        try values.encode(secondsMax, forKey: .secondsMax)
        try values.encode(inputTokensMean, forKey: .inputTokensMean)
        try values.encode(inputTokensMax, forKey: .inputTokensMax)
        try values.encode(outputTokensMean, forKey: .outputTokensMean)
        try values.encode(outputTokensMax, forKey: .outputTokensMax)
        try values.encode(lowestAvailableMemory, forKey: .lowestAvailableMemory)
        try values.encode(highestFootprint, forKey: .highestFootprint)
        try values.encode(thermalStates, forKey: .thermalStates)
        try values.encode(batteryLevels, forKey: .batteryLevels)
        try values.encode(charging, forKey: .charging)
        try values.encode(loadSeconds, forKey: .loadSeconds)
        try values.encode(repeatEqual, forKey: .repeatEqual)
    }
}
