import Foundation

/// Records or the run file lost (amendment 4, Order, trial and interrupted calls): no further call is made,
/// no export is offered, and the cell has no scored result.
public struct Loss: Equatable, Sendable {
    /// The records the run file lists, or without a run file the records on disk.
    public let expected: Int
    /// Those of them on disk with the SHA-256 the run file gives.
    public let saw: Int
    public let runFile: Bool
}

/// The run file's record events against the record files on disk.
public enum Integrity {
    /// `log` is nil when there is no run file; `onDisk` holds the SHA-256 of each record file by path.
    /// `unlisted` are records on disk that the run file does not list yet: the build stopped between writing
    /// one and appending its event, so the event is appended now.
    public static func check(log: [Logged]?, onDisk: [String: String]) -> (loss: Loss?, unlisted: [String]) {
        guard let log else {
            return (onDisk.isEmpty ? nil : Loss(expected: onDisk.count, saw: onDisk.count, runFile: false), [])
        }
        var listed: [String: String] = [:]
        for logged in log {
            if case .record(let path, let sha256) = logged.event { listed[path] = sha256 }
        }
        let saw = listed.count(where: { onDisk[$0.key] == $0.value })
        if saw < listed.count { return (Loss(expected: listed.count, saw: saw, runFile: true), []) }
        return (nil, onDisk.keys.filter { listed[$0] == nil }.sorted())
    }
}

/// The export: the records and the run file as stored, and SHA256SUMS over them, in one folder named after the
/// cell, which the system zips (eval/plate_eval/phone.py).
public enum Manifest {
    public static let name = "SHA256SUMS"
    public static let folder = Cell.id

    /// The files of the export by path in its folder. `digest` gives the SHA-256 of bytes in hex.
    public static func export(records: [String: Data], runFile: Data, digest: (Data) -> String) -> [String: Data] {
        var files = records
        files[RunLog.name] = runFile
        let lines = files.keys.sorted().map { "\(digest(files[$0]!))  \($0)\n" }
        files[name] = Data(lines.joined().utf8)
        return files
    }
}
