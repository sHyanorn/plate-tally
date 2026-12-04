import Foundation
import Testing

@testable import Estimation
@testable import PhoneRun

private let fixtureExport = "eval/tests/fixtures/phone/export/qwen3.5-4b-q4_k_m-phone"

/// The story of the export fixture, played by the build's code with the fixture's answers and readings: the 11
/// trial calls and their report, the first run call interrupted when the app left the foreground, the model
/// unloaded and loaded again at Start, the first 2 sample dishes, rule 8 before the 3rd, and the owner's end.
/// The run file, records and manifest go to a folder as the app stores them, then to the export.
@Suite struct ExportTests {
    @Test func theBuildWritesTheExportThatThePCReads() throws {
        let folder = RunFolder(root: FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString))
        let calls = try FixtureCall.all()
        let fixtureLog = try RunLog.read(repoFile("\(fixtureExport)/run.jsonl"))
        var clock = try #require(calls.first?.started) - 600
        func at() -> Date {
            clock += 1
            return clock
        }
        var state = RunState(log: try folder.log(at: clock) ?? [], records: [:])
        try folder.append(state.launch(marker: try folder.marker(), at: at()))

        let build = BuildInfo(
            commit: "e4d8d581ca8d07ddb2ffd2bba857eefdb91d16b5", runNumber: 1, runAttempt: 1,
            releaseZipSHA256: Cell.releaseZipSHA256, llamaDeviceBinarySHA256: Cell.deviceBinarySHA256,
            clientSHA256: Cell.clientSHA256, entitlement: true)
        let models = [Cell.model.name: Cell.model.sha256, Cell.imageEncoder.name: Cell.imageEncoder.sha256]
        let loads = fixtureLog.compactMap { logged -> (Double, LoadLines)? in
            if case .load(let seconds, let lines) = logged.event { return (seconds, lines) }
            return nil
        }
        func start(load: Int) throws {
            try folder.append([Logged(.start, at: at())])
            try folder.append(state.loaded(seconds: loads[load].0, lines: loads[load].1, at: at()))
            try folder.append([Logged(.models(sha256: models), at: at())])
        }
        func call(_ fixture: FixtureCall, active: Bool = true, start: Bool = false) throws {
            let (step, events) = state.beforeCall(fixture.readings.before, at: at(), start: start)
            try folder.append(events)
            #expect(step == .call(fixture.call))
            try folder.write(marker: InFlight(fixture.call, at: clock))
            if !active {
                try folder.write(marker: InFlight(fixture.call, at: clock).marked())
                try folder.append(state.leftForeground(at: at()))
            }
            let (write, returned) = state.callReturned(active: active, at: at())
            try folder.append(returned)
            guard write else { return }
            let bytes = try fixture.record().encoded()
            try folder.write(record: bytes, path: fixture.call.path)
            try folder.append(state.recorded(fixture.record(), sha256: try sha256(bytes), at: at()))
            try folder.removeMarker()
        }

        try folder.append([Logged(.build(build, promptSHA256: Cell.chatPromptSHA256, modelIdentifier: "iPhone0,0",
                                         iosVersion: "0.0"), at: at())])
        try folder.append([Logged(.models(sha256: models), at: at())])
        try start(load: 0)
        try call(calls[0], start: true)
        for fixture in calls[1..<11] { try call(fixture) }
        try call(calls[11], active: false)
        try folder.append([Logged(.unload, at: at())])
        try start(load: 1)
        try call(calls[11], start: true)
        try call(calls[12])
        let before = calls[12].readings.before
        let low = DeviceReadings(
            modelIdentifier: before.modelIdentifier, iosVersion: before.iosVersion, availableMemory: 1_000_000_000,
            footprint: before.footprint, thermalState: before.thermalState, batteryLevel: before.batteryLevel,
            charging: before.charging)
        let (step, events) = state.beforeCall(low, at: at())
        try folder.append(events)
        #expect(step == .halted(Halt(rule: .memory, reading: .availableMemory(1_000_000_000), pause: false)))
        try folder.append(state.endByOwner(at: at()))
        #expect(state.exportable)

        // The run file holds the fixture's events in its order, and the presses of Start.
        let log = try #require(try folder.log(at: clock))
        #expect(names(log).filter { $0 != "start" } == names(fixtureLog))
        #expect(RunState(log: log, records: state.records).end == .owner)

        let records = try folder.records()
        let digests = try records.mapValues { try sha256($0) }
        #expect(Integrity.check(log: log, onDisk: digests).loss == nil)
        let runFile = try Data(contentsOf: folder.runFile)
        // A failed digest leaves an empty one, which the check of the manifest below finds.
        let files = Manifest.export(records: records, runFile: runFile) { (try? sha256($0)) ?? "" }
        #expect(Set(files.keys) == Set(try fixtureFiles()))
        for (path, data) in files where path.hasSuffix(".json") {
            #expect(try json(data) == json(repoFile("\(fixtureExport)/\(path)")), "\(path)")
        }
        for line in String(decoding: try #require(files[Manifest.name]), as: UTF8.self).split(separator: "\n") {
            let (digest, path) = (String(line.prefix(64)), String(line.dropFirst(66)))
            #expect(try sha256(try #require(files[path])) == digest && line.dropFirst(64).hasPrefix("  "))
        }

        // For `python3 -m plate_eval.phone check`: the export as the system zips it, one folder named after the cell.
        if let out = ProcessInfo.processInfo.environment["PHONE_RUN_EXPORT_DIR"] {
            let root = URL(fileURLWithPath: out).appendingPathComponent(Manifest.folder)
            for (path, data) in files {
                let url = root.appendingPathComponent(path)
                try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                try data.write(to: url)
            }
        }
    }

    private func fixtureFiles() throws -> [String] {
        let root = repoRoot().appendingPathComponent(fixtureExport)
        let manifest = String(decoding: try Data(contentsOf: root.appendingPathComponent("SHA256SUMS")), as: UTF8.self)
        return manifest.split(separator: "\n").map { String($0.dropFirst(66)) } + ["SHA256SUMS"]
    }
}
