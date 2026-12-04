import Foundation
import Testing

@testable import Estimation
@testable import PhoneRun

private let fixtureExport = "eval/tests/fixtures/phone/export/qwen3.5-4b-q4_k_m-phone"

private func temporaryFolder() -> RunFolder {
    RunFolder(root: FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString))
}

@Suite struct RunLogTests {
    /// Every line of the fixture's run file reads as an event and is written back as the same JSON value: the
    /// build writes the events in the form eval/plate_eval/phone.py documents (ruling 14).
    @Test func theFixturesRunFileIsReadAndWrittenAsItIs() throws {
        let data = try repoFile("\(fixtureExport)/run.jsonl")
        let events = try RunLog.read(data)
        let lines = data.split(separator: UInt8(ascii: "\n"))
        #expect(events.count == 24 && lines.count == 24)
        for (event, line) in zip(events, lines) {
            let written = try RunLog.line(event)
            #expect(try json(written) == json(Data(line)), "\(String(decoding: line.prefix(60), as: UTF8.self))")
            #expect(written.last == UInt8(ascii: "\n") && !written.dropLast().contains(UInt8(ascii: "\n")))
        }
    }

    @Test func eachEventIsReadBackAsWritten() throws {
        let at = Date(timeIntervalSince1970: 1_796_289_869)
        let events: [Event] = [
            .start, .unload, .refused(reason: "Download failed: expected HTTP 200 for x, saw 503"),
            .interrupted(.processEnd, phase: .trial, dish: "dish_1556575327"),
            .stop(.errorShare, .errors(2, calls: 25)), .pause(.time, .meanSeconds(63.2)),
            .stop(.memory, .availableMemory(902_000_000)), .pause(.interruptions, .interrupted(4, processEnd: false)),
            .wait(.heat, seconds: 120, .thermal(.critical)), .wait(.battery, seconds: 3.5, .battery(level: 0.27, charging: false)),
            .batteryUnknown(.battery(level: -1, charging: false)),
            .stop(.trialTime, .meanSeconds(75)), .confirm(.time), .end(.earlyEnd), .end(.complete),
            .notRun(reason: "expected 33/33 layers offloaded, the log says 0/33"),
            .droppedLine(text: #"{"event":"rec"#, bytes: 13),
        ]
        for event in events {
            #expect(try RunLog.read(RunLog.line(Logged(event, at: at))) == [Logged(event, at: at)])
        }
        #expect(throws: PhoneRunError.self) { try RunLog.read(Data(#"{"event": "lunch", "utc": "x"}"#.utf8 + [10])) }
    }

    /// Ruling 24: a process end during an append leaves a last line without its line feed. It is not read; a line
    /// with its line feed that is not an event still is refused.
    @Test func anUnterminatedLastLineIsNotRead() throws {
        let at = Date(timeIntervalSince1970: 1_796_289_869)
        let lines = try RunLog.line(Logged(.start, at: at)) + RunLog.line(Logged(.unload, at: at))
        let cut = try RunLog.line(Logged(.end(.owner), at: at)).prefix(20)
        #expect(RunLog.torn(lines).isEmpty && RunLog.torn(lines + cut) == cut)
        #expect(try RunLog.read(lines + cut) == [Logged(.start, at: at), Logged(.unload, at: at)])
        #expect(try RunLog.read(cut) == [])
        #expect(throws: PhoneRunError.self) { try RunLog.read(lines + cut + [10]) }
    }
}

@Suite struct TrialReportTests {
    /// The report the build writes from the fixture's 11 trial records and its first load is the fixture's.
    @Test func theReportOfTheFixturesTrialIsTheFixtures() throws {
        let records = try CallPlan.trial.map {
            try JSONDecoder().decode(PhoneRecord.self, from: repoFile("\(fixtureExport)/\($0.path)"))
        }
        let report = TrialReport.make(records: records, loadSeconds: [41.0])
        let logged = try RunLog.read(repoFile("\(fixtureExport)/run.jsonl"))
        #expect(logged.contains { $0.event == .trialReport(report) })
        #expect(report.repeatEqual == true && report.statuses == ["ok": 11])
    }

    @Test func aFailedRepeatHasNoComparison() throws {
        var records = try CallPlan.trial.map { try record($0) }
        #expect(TrialReport.make(records: records, loadSeconds: []).repeatEqual == true)
        records[10] = try record(CallPlan.trial[10], "error")
        let report = TrialReport.make(records: records, loadSeconds: [])
        #expect(report.repeatEqual == nil && report.statuses == ["ok": 10, "error": 1] && report.inputTokensMax == 417)
        records[0] = try record(CallPlan.trial[0], "invalid")
        #expect(TrialReport.make(records: Array(records.prefix(10)) + [try record(CallPlan.trial[10], "ok")], loadSeconds: []).repeatEqual == false)
    }
}

@Suite struct RunFolderTests {
    @Test func aRecordIsWrittenOnceAndNeverReplaced() throws {
        let folder = temporaryFolder()
        try folder.write(record: Data("first\n".utf8), path: "raw/dish_1557861216.json")
        #expect(throws: PhoneRunError.self) { try folder.write(record: Data("second\n".utf8), path: "raw/dish_1557861216.json") }
        #expect(try folder.records() == ["raw/dish_1557861216.json": Data("first\n".utf8)])
        let left = try FileManager.default.contentsOfDirectory(atPath: folder.root.path)
        #expect(left.sorted() == ["raw"])
    }

    @Test func theRunFileIsAppendedTo() throws {
        let folder = temporaryFolder()
        let at = Date(timeIntervalSince1970: 1_796_289_869)
        #expect(try folder.log(at: at) == nil)
        try folder.append([Logged(.start, at: at)])
        try folder.append([Logged(.unload, at: at), Logged(.end(.owner), at: at)])
        #expect(try folder.log(at: at) == [Logged(.start, at: at), Logged(.unload, at: at), Logged(.end(.owner), at: at)])
    }

    /// Ruling 24: at launch the unterminated last line is cut from the file and a dropped_line event with its bytes
    /// takes its place, so the next append starts a line of its own and the run goes on.
    @Test func anUnterminatedLastLineIsCutAndRecordedAtLaunch() throws {
        let folder = temporaryFolder()
        let at = Date(timeIntervalSince1970: 1_796_289_869)
        let launch = at + 60
        try folder.append([Logged(.start, at: at)])
        let handle = try FileHandle(forWritingTo: folder.runFile)
        try handle.seekToEnd()
        try handle.write(contentsOf: Data(#"{"event":"rec"#.utf8))
        try handle.close()
        let dropped = Logged(.droppedLine(text: #"{"event":"rec"#, bytes: 13), at: launch)
        #expect(try folder.log(at: launch) == [Logged(.start, at: at), dropped])
        #expect(try Data(contentsOf: folder.runFile) == RunLog.line(Logged(.start, at: at)) + RunLog.line(dropped))
        try folder.append([Logged(.unload, at: launch)])
        #expect(try folder.log(at: launch + 1) == [Logged(.start, at: at), dropped, Logged(.unload, at: launch)])
    }
}

@Suite struct IntegrityTests {
    private let at = Date(timeIntervalSince1970: 1_796_289_869)
    private func listing(_ paths: String...) -> [Logged] {
        [Logged(.start, at: at)] + paths.map { Logged(.record(path: $0, sha256: "sha of \($0)"), at: at) }
    }

    @Test func nothingIsLostWhenEveryListedRecordIsThere() {
        let check = Integrity.check(log: listing("trial/a.json"), onDisk: ["trial/a.json": "sha of trial/a.json"])
        #expect(check.loss == nil && check.unlisted.isEmpty)
        #expect(Integrity.check(log: nil, onDisk: [:]).loss == nil)
    }

    @Test func aMissingOrChangedRecordIsALoss() {
        let log = listing("trial/a.json", "trial/b.json")
        #expect(Integrity.check(log: log, onDisk: ["trial/a.json": "sha of trial/a.json"]).loss
            == Loss(expected: 2, saw: 1, runFile: true))
        let changed = ["trial/a.json": "sha of trial/a.json", "trial/b.json": "other"]
        #expect(Integrity.check(log: log, onDisk: changed).loss == Loss(expected: 2, saw: 1, runFile: true))
    }

    @Test func aLostRunFileIsALoss() {
        #expect(Integrity.check(log: nil, onDisk: ["trial/a.json": "x"]).loss == Loss(expected: 1, saw: 1, runFile: false))
    }

    /// A record written just before the process ended, without its event: it is listed now, not lost.
    @Test func aRecordWithoutItsEventIsListed() {
        let check = Integrity.check(log: listing("trial/a.json"), onDisk: ["trial/a.json": "sha of trial/a.json", "trial/b.json": "y"])
        #expect(check.loss == nil && check.unlisted == ["trial/b.json"])
    }
}

@Suite struct ManifestTests {
    @Test func theManifestListsEveryOtherFileAsShasumDoes() throws {
        let records = ["trial/b.json": Data("b".utf8), "raw/a.json": Data("a".utf8)]
        let files = Manifest.export(records: records, runFile: Data("r".utf8)) { "<\(String(decoding: $0, as: UTF8.self))>" }
        #expect(Set(files.keys) == ["trial/b.json", "raw/a.json", "run.jsonl", "SHA256SUMS"])
        #expect(String(decoding: files["SHA256SUMS"]!, as: UTF8.self) == "<a>  raw/a.json\n<r>  run.jsonl\n<b>  trial/b.json\n")
        #expect(Manifest.folder == "qwen3.5-4b-q4_k_m-phone")
    }
}

@Suite struct ScreenTextTests {
    /// The 34 strings of m56-strings-1.md with its example numbers.
    @Test func eachStringReadsAsProposed() throws {
        #expect([ScreenText.appName, ScreenText.start, ScreenText.pause, ScreenText.export, ScreenText.continueRun,
                 ScreenText.endRun, ScreenText.cancel, ScreenText.endRunQuestion, ScreenText.waitingForWiFi] == [
            "PT Measure", "Start", "Pause", "Export", "Continue", "End run", "Cancel",
            "End the run? No further call will be made.", "Waiting for Wi-Fi",
        ])
        #expect(ScreenText.downloadingModel(bytes: 1_240_000_000) == "Downloading model files: 1.24 of 3.71 GB")
        #expect(ScreenText.downloadingImages(120) == "Downloading images: 120 of 310")
        #expect(ScreenText.checkingModel == "Checking model files" && ScreenText.loading == "Loading the model")
        #expect(ScreenText.pausing == "Pausing after this call")

        var run = RunDriver()
        try run.call(start: true)
        try run.call()
        try run.call()
        #expect(ScreenText.progress(run.state) == "Trial: 3 of 11")
        for _ in 0..<8 { try run.call() }
        #expect(ScreenText.progress(run.state) == "Run: 0 of 300")
        try run.call()
        #expect(ScreenText.progress(run.state) == "Run: 1 of 300")
        #expect(ScreenText.ended(run.state) == "Run ended: 1 of 300")

        let placement = "expected 33/33 layers offloaded, the log says 0/33"
        #expect(ScreenText.notRun(problems: placement) == "Not run: Placement: expected 33 of 33 layers and the image "
            + "encoder on the GPU, saw expected 33/33 layers offloaded, the log says 0/33")
        let halts: [(Halt, String)] = [
            (Halt(rule: .errorShare, reading: .errors(2, calls: 25), pause: false),
             "Stopped by rule 3: 2 errors in 25 calls, above 5%"),
            (Halt(rule: .time, reading: .meanSeconds(63.2), pause: true),
             "Paused by rule 7: the first 20 calls took 63.2 s on average, above 60 s"),
            (Halt(rule: .time, reading: .meanSeconds(60.00005), pause: true),
             "Paused by rule 7: the first 20 calls took 60.1 s on average, above 60 s"),
            (Halt(rule: .time, reading: .meanSeconds(([Double](repeating: 64.046, count: 19) + [69.126]).reduce(0, +) / 20),
                  pause: true),
             "Paused by rule 7: the first 20 calls took 64.3 s on average, above 60 s"),
            (Halt(rule: .memory, reading: .availableMemory(902_000_000), pause: false),
             "Stopped by rule 8: 0.84 GiB of memory available, below 1 GiB"),
            (Halt(rule: .memory, reading: .availableMemory(1_073_741_823), pause: false),
             "Stopped by rule 8: 0.99 GiB of memory available, below 1 GiB"),
            (Halt(rule: .interruptions, reading: .interrupted(4, processEnd: false), pause: true),
             "Paused by rule 9: 4 interrupted calls"),
            (Halt(rule: .interruptions, reading: .interrupted(2, processEnd: true), pause: true),
             "Paused by rule 9: the app ended during a call"),
            (Halt(rule: .trialTime, reading: .meanSeconds(75), pause: false),
             "Stopped after the trial: 75.0 s per call on average, above 60 s"),
        ]
        for (halt, text) in halts { #expect(ScreenText.halt(halt) == text) }
        #expect(ScreenText.hold(.heat(since: Date())) == "Waiting (rule 10): thermal state critical")
        #expect(ScreenText.hold(.battery(since: Date(), level: 0.27))
            == "Battery 27% and not charging (rule 11). Press Start when it charges.")

        #expect(ScreenText.downloadFailed(file: "rgb.png", status: "503") == "Download failed: expected HTTP 200 for rgb.png, saw 503")
        #expect(ScreenText.wrongFile(file: Cell.model.name, expected: Cell.model.sha256, saw: Cell.imageEncoder.sha256)
            == "Wrong file: expected SHA-256 217002fa… for Qwen3.5-4B-Q4_K_M.gguf, saw aebc8a34…")
        #expect(ScreenText.notEnoughSpace(expected: 4_831_772_502, saw: 2_100_000_000)
            == "Not enough free space: expected at least 4.83 GB, saw 2.10 GB")
        #expect(ScreenText.modelDidNotLoad("no file") == "The model did not load: expected a loaded model, saw no file")
        #expect(ScreenText.placement(problems: placement) == "Placement: expected 33 of 33 layers and the image encoder "
            + "on the GPU, saw expected 33/33 layers offloaded, the log says 0/33")
        #expect(ScreenText.recordsLost(Loss(expected: 12, saw: 11, runFile: true))
            == "Records lost: expected 12 records and the run file, saw 11 records and the run file")
        #expect(ScreenText.recordsLost(Loss(expected: 12, saw: 12, runFile: false))
            == "Records lost: expected 12 records and the run file, saw 12 records and no run file")
        #expect(ScreenText.noBuildInformation == "No build information: expected BuildInfo.json in the app, saw none")
        let error = PhoneRunError(what: "w", expected: "e", saw: "run.jsonl: no permission")
        #expect(ScreenText.filesUnreadable(error) == "Files unreadable: expected readable measurement files, saw run.jsonl: no permission")
    }
}
