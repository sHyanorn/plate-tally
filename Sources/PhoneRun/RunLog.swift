import Foundation

/// A rule of amendment 4 that stops, pauses or holds the calls, by the name the run file gives it.
public enum Rule: String, Codable, Sendable {
    case errorShare = "3"
    case time = "7"
    case memory = "8"
    case interruptions = "9"
    case heat = "10"
    case battery = "11"
    /// The trial's stop: its mean seconds per call times 300 above 18,000 seconds.
    case trialTime = "trial_time"
}

/// The reading that fired a rule.
public enum Reading: Equatable, Sendable {
    /// Rule 3: error, refusal and substituted records, and the run's records.
    case errors(Int, calls: Int)
    /// Rule 7 and the trial's stop: the mean elapsed_s.
    case meanSeconds(Double)
    /// Rule 8: os_proc_available_memory in bytes.
    case availableMemory(Int)
    /// Rule 9: the interrupted calls so far, trial and run together, and whether the last was a process end.
    case interrupted(Int, processEnd: Bool)
    case thermal(ThermalState)
    case battery(level: Double, charging: Bool)
}

/// How a call was interrupted (amendment 4, Interrupted calls).
public enum Interruption: String, Codable, Sendable {
    case leftForeground = "left_foreground"
    case processEnd = "process_end"
}

/// Why the run ended (eval/plate_eval/phone.py).
public enum EndCause: String, Codable, Sendable {
    case complete
    case earlyEnd = "amendment-2"
    case owner
}

/// App/PhoneRun/BuildInfo.json, which the workflow writes into the measurement build.
public struct BuildInfo: Codable, Equatable, Sendable {
    public let commit: String
    public let runNumber: Int
    public let runAttempt: Int
    public let releaseZipSHA256: String
    public let llamaDeviceBinarySHA256: String
    public let clientSHA256: [String: String]
    public let entitlement: Bool

    enum CodingKeys: String, CodingKey {
        case commit, entitlement
        case runNumber = "run_number", runAttempt = "run_attempt", releaseZipSHA256 = "release_zip_sha256"
        case llamaDeviceBinarySHA256 = "llama_device_binary_sha256", clientSHA256 = "client_sha256"
    }

    public init(
        commit: String, runNumber: Int, runAttempt: Int, releaseZipSHA256: String, llamaDeviceBinarySHA256: String,
        clientSHA256: [String: String], entitlement: Bool
    ) {
        self.commit = commit
        self.runNumber = runNumber
        self.runAttempt = runAttempt
        self.releaseZipSHA256 = releaseZipSHA256
        self.llamaDeviceBinarySHA256 = llamaDeviceBinarySHA256
        self.clientSHA256 = clientSHA256
        self.entitlement = entitlement
    }
}

/// One line of the run file. The names and fields are those eval/plate_eval/phone.py documents and the scorer
/// reads; the run file keeps every event the build writes, also those the PC does not read.
public enum Event: Equatable, Sendable {
    /// The build information, the SHA-256 of the chat prompt in the app, and the phone.
    case build(BuildInfo, promptSHA256: String, modelIdentifier: String, iosVersion: String)
    /// The SHA-256 of both model files, by file name, at each check.
    case models(sha256: [String: String])
    case load(seconds: Double, lines: LoadLines)
    case unload
    /// Start was pressed.
    case start
    /// Start was refused: a download failed, a file had other bytes, or the space was short.
    case refused(reason: String)
    case record(path: String, sha256: String)
    case trialReport(TrialReport)
    case interrupted(Interruption, phase: Phase, dish: String)
    case stop(Rule, Reading)
    case pause(Rule, Reading)
    case wait(Rule, seconds: Double, Reading)
    /// A call made without rule 11's check: the battery level was unknown (-1). The battery reading.
    case batteryUnknown(Reading)
    /// The owner confirmed on the screen that the run goes on after a stop or a pause.
    case confirm(Rule)
    case end(EndCause)
    case notRun(reason: String)
    /// A last line without its line feed, which a process end during an append left, cut from the run file at the
    /// next launch: its bytes as text and their number.
    case droppedLine(text: String, bytes: Int)
}

/// An event and the time it was written.
public struct Logged: Equatable, Sendable {
    public let event: Event
    public let utc: String

    public init(_ event: Event, at date: Date) {
        self.event = event
        utc = UTC.text(date)
    }
}

/// The run file: one JSON object per line, each with "event" and "utc", appended to (RunFolder).
public enum RunLog {
    public static let name = "run.jsonl"

    public static func line(_ logged: Logged) throws(PhoneRunError) -> Data {
        try PhoneRecord.encoded(logged) + Data("\n".utf8)
    }

    /// The bytes after the last line feed: a line that a process end during an append left unterminated.
    public static func torn(_ data: Data) -> Data {
        guard let last = data.lastIndex(of: UInt8(ascii: "\n")) else { return data }
        return data[(last + 1)...]
    }

    /// The events of the lines that end with a line feed; an unterminated last line (`torn`) is not read.
    public static func read(_ data: Data) throws(PhoneRunError) -> [Logged] {
        var events: [Logged] = []
        for (n, line) in data.dropLast(torn(data).count).split(separator: UInt8(ascii: "\n")).enumerated() {
            do {
                events.append(try JSONDecoder().decode(Logged.self, from: Data(line)))
            } catch {
                throw PhoneRunError(
                    what: "the run file cannot be read", expected: "an event on each line",
                    saw: "line \(n + 1): \(String(decoding: line.prefix(80), as: UTF8.self))")
            }
        }
        return events
    }
}

private struct Key: CodingKey {
    let stringValue: String
    var intValue: Int? { nil }
    init(_ name: String) { stringValue = name }
    init(stringValue: String) { self.stringValue = stringValue }
    init?(intValue: Int) { nil }
}

extension Logged: Codable {
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: Key.self)
        func value<T: Decodable>(_ name: String) throws -> T { try values.decode(T.self, forKey: Key(name)) }
        utc = try value("utc")
        let name: String = try value("event")
        switch name {
        case "build":
            event = .build(
                try BuildInfo(from: decoder), promptSHA256: try value("prompt_sha256"),
                modelIdentifier: try value("model_identifier"), iosVersion: try value("ios_version"))
        case "models": event = .models(sha256: try value("sha256"))
        case "load":
            event = .load(
                seconds: try value("seconds"),
                lines: LoadLines(
                    placement: try value("placement"), flashAttention: try value("flash_attention"),
                    graphSplits: try value("graph_splits")))
        case "unload": event = .unload
        case "start": event = .start
        case "refused": event = .refused(reason: try value("reason"))
        case "record": event = .record(path: try value("path"), sha256: try value("sha256"))
        case "trial_report": event = .trialReport(try TrialReport(from: decoder))
        case "interrupted":
            event = .interrupted(try value("kind"), phase: try value("phase"), dish: try value("dish_id"))
        case "stop": event = .stop(try value("rule"), try value("reading"))
        case "pause": event = .pause(try value("rule"), try value("reading"))
        case "wait": event = .wait(try value("rule"), seconds: try value("seconds"), try value("reading"))
        case "battery_unknown": event = .batteryUnknown(try value("reading"))
        case "confirm": event = .confirm(try value("rule"))
        case "end": event = .end(try value("cause"))
        case "not_run": event = .notRun(reason: try value("reason"))
        case "dropped_line": event = .droppedLine(text: try value("text"), bytes: try value("bytes"))
        default:
            throw DecodingError.dataCorruptedError(
                forKey: Key("event"), in: values, debugDescription: "no event \(name)")
        }
    }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: Key.self)
        func put(_ value: some Encodable, _ name: String) throws { try values.encode(value, forKey: Key(name)) }
        try put(utc, "utc")
        switch event {
        case .build(let info, let prompt, let model, let ios):
            try put("build", "event")
            try info.encode(to: encoder)
            try put(prompt, "prompt_sha256")
            try put(model, "model_identifier")
            try put(ios, "ios_version")
        case .models(let sha256):
            try put("models", "event")
            try put(sha256, "sha256")
        case .load(let seconds, let lines):
            try put("load", "event")
            try put(seconds, "seconds")
            try put(lines.placement, "placement")
            try put(lines.flashAttention, "flash_attention")
            try put(lines.graphSplits, "graph_splits")
        case .unload: try put("unload", "event")
        case .start: try put("start", "event")
        case .refused(let reason):
            try put("refused", "event")
            try put(reason, "reason")
        case .record(let path, let sha256):
            try put("record", "event")
            try put(path, "path")
            try put(sha256, "sha256")
        case .trialReport(let report):
            try put("trial_report", "event")
            try report.encode(to: encoder)
        case .interrupted(let kind, let phase, let dish):
            try put("interrupted", "event")
            try put(kind, "kind")
            try put(phase, "phase")
            try put(dish, "dish_id")
        case .stop(let rule, let reading), .pause(let rule, let reading):
            if case .stop = event { try put("stop", "event") } else { try put("pause", "event") }
            try put(rule, "rule")
            try put(reading, "reading")
        case .wait(let rule, let seconds, let reading):
            try put("wait", "event")
            try put(rule, "rule")
            try put(seconds, "seconds")
            try put(reading, "reading")
        case .batteryUnknown(let reading):
            try put("battery_unknown", "event")
            try put(reading, "reading")
        case .confirm(let rule):
            try put("confirm", "event")
            try put(rule, "rule")
        case .end(let cause):
            try put("end", "event")
            try put(cause, "cause")
        case .notRun(let reason):
            try put("not_run", "event")
            try put(reason, "reason")
        case .droppedLine(let text, let bytes):
            try put("dropped_line", "event")
            try put(text, "text")
            try put(bytes, "bytes")
        }
    }
}

extension Reading: Codable {
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: Key.self)
        func value<T: Decodable>(_ name: String) throws -> T { try values.decode(T.self, forKey: Key(name)) }
        if values.contains(Key("errors")) {
            self = .errors(try value("errors"), calls: try value("calls"))
        } else if values.contains(Key("mean_seconds")) {
            self = .meanSeconds(try value("mean_seconds"))
        } else if values.contains(Key("available_memory")) {
            self = .availableMemory(try value("available_memory"))
        } else if values.contains(Key("interrupted")) {
            self = .interrupted(try value("interrupted"), processEnd: try value("process_end"))
        } else if values.contains(Key("thermal_state")) {
            self = .thermal(try value("thermal_state"))
        } else {
            self = .battery(level: try value("battery_level"), charging: try value("charging"))
        }
    }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: Key.self)
        func put(_ value: some Encodable, _ name: String) throws { try values.encode(value, forKey: Key(name)) }
        switch self {
        case .errors(let errors, let calls):
            try put(errors, "errors")
            try put(calls, "calls")
        case .meanSeconds(let seconds): try put(seconds, "mean_seconds")
        case .availableMemory(let bytes): try put(bytes, "available_memory")
        case .interrupted(let count, let processEnd):
            try put(count, "interrupted")
            try put(processEnd, "process_end")
        case .thermal(let state): try put(state, "thermal_state")
        case .battery(let level, let charging):
            try put(level, "battery_level")
            try put(charging, "charging")
        }
    }
}
