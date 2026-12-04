import Foundation
import Testing

@testable import PhoneRun

func readings(
    memory: Int = 3_000_000_000, thermal: ThermalState = .nominal, battery: Double = 0.8, charging: Bool = false
) -> DeviceReadings {
    DeviceReadings(
        modelIdentifier: "iPhone0,0", iosVersion: "0.0", availableMemory: memory, footprint: 3_800_000_000,
        thermalState: thermal, batteryLevel: battery, charging: charging)
}

/// A record of this call with this status (ok, invalid or error) and these seconds.
func record(_ call: Call, _ status: String = "ok", seconds: Double = 20) throws -> PhoneRecord {
    let result: ClientResult
    switch status {
    case "ok", "invalid":
        result = .answered(
            Answer(
                text: status == "ok" ? "```json\n{\"items\": []}\n```" : "no JSON", stopReason: "end_turn",
                promptTokens: 417, outputTokens: 11, imageMS: 1000, promptMS: 18000, generateMS: 700))
    default: result = .failed(message: "lm_run failed")
    }
    let made = try PhoneRecord.make(
        call: call, png: pngHeader(width: 640, height: 480), pngSHA256: call.dish.imageSHA256, result: result,
        prefix: "<think>\n\n</think>\n\n", started: Date(timeIntervalSince1970: 1_796_289_869),
        elapsed: .milliseconds(Int((seconds * 1000).rounded())), before: readings(), after: readings())
    #expect(made.status == status)
    return made
}

/// Plays the app's part: asks the state before each call, writes the records, keeps the run file in memory and
/// a clock that moves one second per step.
struct RunDriver {
    var state = RunState(log: [], records: [:])
    var log: [Logged] = []
    var clock = Date(timeIntervalSince1970: 1_796_289_869)

    mutating func tick(_ seconds: Double = 1) -> Date {
        clock += seconds
        return clock
    }

    /// Start pressed, or the build going on by itself, with these readings.
    @discardableResult
    mutating func next(_ readings: DeviceReadings = readings(), start: Bool = false) -> Step {
        let (step, events) = state.beforeCall(readings, at: tick(), start: start)
        log += events
        return step
    }

    /// The call now in flight returns in the foreground and writes its record.
    @discardableResult
    mutating func finish(_ status: String = "ok", seconds: Double = 20) throws -> [Logged] {
        let call = try #require(state.inFlight)
        let (write, events) = state.callReturned(active: true, at: tick())
        #expect(write && events.isEmpty)
        let made = try record(call, status, seconds: seconds)
        // The rules do not read the digest; the export test writes real ones.
        let written = state.recorded(made, sha256: "digest of \(call.path)", at: tick())
        log += written
        return written
    }

    /// One call: it must be the next one, and it writes its record.
    @discardableResult
    mutating func call(
        _ status: String = "ok", seconds: Double = 20, readings: DeviceReadings = readings(), start: Bool = false
    ) throws -> [Logged] {
        guard case .call = next(readings, start: start) else {
            Issue.record("expected a call, the state is \(String(describing: state.halt)) \(String(describing: state.end))")
            return []
        }
        return try finish(status, seconds: seconds)
    }

    /// The 11 trial calls, from Start.
    mutating func trial(seconds: Double = 20, status: String = "ok") throws {
        try call(status, seconds: seconds, start: true)
        for _ in 1..<11 { try call(status, seconds: seconds) }
    }

    /// The state that a launch of the app rebuilds from the run file and the records.
    var replayed: RunState { RunState(log: log, records: state.records) }

    mutating func append(_ events: [Logged]) { log += events }
}

func names(_ events: [Logged]) -> [String] {
    events.map {
        switch $0.event {
        case .build: "build"
        case .models: "models"
        case .load: "load"
        case .unload: "unload"
        case .start: "start"
        case .refused: "refused"
        case .record: "record"
        case .trialReport: "trial_report"
        case .interrupted: "interrupted"
        case .stop: "stop"
        case .pause: "pause"
        case .wait: "wait"
        case .batteryUnknown: "battery_unknown"
        case .confirm: "confirm"
        case .end: "end"
        case .notRun: "not_run"
        case .droppedLine: "dropped_line"
        }
    }
}
