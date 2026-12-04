import Foundation

/// The marker of the call in flight (amendment 4, Interrupted calls): written afresh before each call, marked
/// when the app leaves the foreground, removed after the record is written.
public struct InFlight: Codable, Equatable, Sendable {
    /// The record's key: the dish alone does not tell the trial's two calls of its first dish apart.
    public let key: String
    public let dishID: String
    public let phase: Phase
    public let utc: String
    /// The app left the foreground during the call, and the call was counted then.
    public private(set) var leftForeground = false

    enum CodingKeys: String, CodingKey {
        case key, phase, utc
        case dishID = "dish_id", leftForeground = "left_foreground"
    }

    public init(_ call: Call, at date: Date) {
        key = call.key
        dishID = call.dish.id
        phase = call.phase
        utc = UTC.text(date)
    }

    /// The marker of a call during which the app left the foreground. The build writes it before it appends the
    /// interrupted event: if the process ends between the two, the call goes uncounted rather than counted
    /// again as a process end, which would also fail the usability condition.
    public func marked() -> InFlight {
        var copy = self
        copy.leftForeground = true
        return copy
    }

    public var path: String { "\(phase == .trial ? "trial" : "raw")/\(key).json" }

    /// What a marker found at launch means.
    public enum Found: Equatable, Sendable {
        /// No marker: no call was in flight.
        case none
        /// Its record exists: the process ended after the record was written. Removed, not counted.
        case recorded
        /// It was marked: the call was counted when the app left the foreground. Removed, not counted again.
        case counted
        /// Neither: the process ended in the foreground during the call. Counted now, then removed.
        case processEnd
    }

    public static func found(_ marker: InFlight?, recorded: Set<String>) -> Found {
        guard let marker else { return .none }
        if recorded.contains(marker.path) { return .recorded }
        return marker.leftForeground ? .counted : .processEnd
    }
}

/// The build's folder: the records, the run file and the in-flight marker. Records are written once and never
/// replaced; the run file is only appended to, but for an unterminated last line, cut at launch (`log(at:)`).
public struct RunFolder: Sendable {
    public let root: URL

    public init(root: URL) {
        self.root = root
    }

    public var runFile: URL { root.appendingPathComponent(RunLog.name) }
    var markerFile: URL { root.appendingPathComponent("in-flight.json") }

    /// Writes a record that does not exist yet: whole, through a temporary file that is then moved to its path,
    /// which fails when a file is there already.
    public func write(record: Data, path: String) throws(PhoneRunError) {
        let target = root.appendingPathComponent(path)
        let temporary = root.appendingPathComponent("\(UUID().uuidString).partial")
        try attempt("the record cannot be written", path) {
            try FileManager.default.createDirectory(
                at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
            try record.write(to: temporary)
            do {
                try FileManager.default.moveItem(at: temporary, to: target)
            } catch {
                try FileManager.default.removeItem(at: temporary)
                throw error
            }
        }
    }

    public func append(_ events: [Logged]) throws(PhoneRunError) {
        guard !events.isEmpty else { return }
        var lines = Data()
        for event in events { lines += try RunLog.line(event) }
        try attempt("the run file cannot be written", RunLog.name) {
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
            if !FileManager.default.fileExists(atPath: runFile.path) {
                FileManager.default.createFile(atPath: runFile.path, contents: nil)
            }
            let handle = try FileHandle(forWritingTo: runFile)
            try handle.seekToEnd()
            try handle.write(contentsOf: lines)
            try handle.synchronize()
            try handle.close()
        }
    }

    /// The run file's events, or nil when there is no run file. An unterminated last line, which a process end
    /// during an append leaves, is cut from the file, so that the next line does not join it, and a dropped_line
    /// event with its bytes is appended in its place.
    public func log(at date: Date) throws(PhoneRunError) -> [Logged]? {
        guard FileManager.default.fileExists(atPath: runFile.path) else { return nil }
        let data = try attempt("the run file cannot be read", RunLog.name) { try Data(contentsOf: runFile) }
        let events = try RunLog.read(data)
        let torn = RunLog.torn(data)
        guard !torn.isEmpty else { return events }
        try attempt("the run file cannot be written", RunLog.name) {
            let handle = try FileHandle(forWritingTo: runFile)
            try handle.truncate(atOffset: UInt64(data.count - torn.count))
            try handle.synchronize()
            try handle.close()
        }
        let dropped = Logged(.droppedLine(text: String(decoding: torn, as: UTF8.self), bytes: torn.count), at: date)
        try append([dropped])
        return events + [dropped]
    }

    /// The bytes of every record, by path.
    public func records() throws(PhoneRunError) -> [String: Data] {
        var found: [String: Data] = [:]
        for folder in ["trial", "raw"] {
            let url = root.appendingPathComponent(folder)
            guard FileManager.default.fileExists(atPath: url.path) else { continue }
            try attempt("the records cannot be read", folder) {
                for file in try FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: nil)
                where file.pathExtension == "json" {
                    found["\(folder)/\(file.lastPathComponent)"] = try Data(contentsOf: file)
                }
            }
        }
        return found
    }

    public func marker() throws(PhoneRunError) -> InFlight? {
        guard FileManager.default.fileExists(atPath: markerFile.path) else { return nil }
        return try attempt("the in-flight marker cannot be read", markerFile.lastPathComponent) {
            try JSONDecoder().decode(InFlight.self, from: Data(contentsOf: markerFile))
        }
    }

    public func write(marker: InFlight) throws(PhoneRunError) {
        let data = try PhoneRecord.encoded(marker)
        try attempt("the in-flight marker cannot be written", markerFile.lastPathComponent) {
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
            try data.write(to: markerFile, options: .atomic)
        }
    }

    public func removeMarker() throws(PhoneRunError) {
        try attempt("the in-flight marker cannot be removed", markerFile.lastPathComponent) {
            if FileManager.default.fileExists(atPath: markerFile.path) {
                try FileManager.default.removeItem(at: markerFile)
            }
        }
    }

    private func attempt<T>(_ what: String, _ path: String, _ body: () throws -> T) throws(PhoneRunError) -> T {
        do {
            return try body()
        } catch {
            throw PhoneRunError(
                what: what, expected: "readable and writable measurement files",
                saw: "\(path): \(error.localizedDescription)")
        }
    }
}
