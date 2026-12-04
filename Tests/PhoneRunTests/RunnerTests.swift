import Foundation
import Testing

@testable import PhoneRun

/// A stand-in's file ends with the SHA-256 it stands for; other bytes (records, the run file, the chat prompt) get
/// their real digest.
private func digest(_ data: Data) -> String {
    let tail = data.suffix(64)
    if tail.count == 64, tail.allSatisfy({ (UInt8(ascii: "0")...UInt8(ascii: "9")).contains($0)
        || (UInt8(ascii: "a")...UInt8(ascii: "f")).contains($0) })
    {
        return String(decoding: tail, as: UTF8.self)
    }
    return try! sha256(data)
}

/// The bytes a stand-in download writes: a PNG header for an image, and the digest the file stands for.
private func standIn(_ item: Download, sha256: String? = nil) -> Data {
    (item.isModel ? Data() : pngHeader(width: 640, height: 480)) + Data((sha256 ?? item.sha256).utf8)
}

private func loadLog(device: String) -> String {
    let layers = (0..<33).map { "load_tensors: layer \(String(repeating: " ", count: 3 - String($0).count))\($0) "
        + "assigned to device \(device), is_swa = 0" }
    let offloaded = device == "CPU" ? 0 : 33
    return (layers + ["load_tensors: offloaded \(offloaded)/33 layers to GPU", "mtmd_backends: using \(device) backend",
        "resolve_fused_ops: Flash Attention was auto, set to enabled", "sched_reserve: graph splits = 2"])
        .joined(separator: "\n") + "\n"
}

@MainActor final class FakeEngine: Engine {
    var log = loadLog(device: "MTL0")
    var loadFailure: String?
    var loads = 0
    var unloads = 0
    var calls = 0
    /// Runs while call n (from 1) is in flight: the app leaves the foreground, Pause is pressed.
    var during: [Int: @MainActor () -> Void] = [:]

    func load(model: URL, imageEncoder: URL) async -> LoadOutcome {
        loads += 1
        return loadFailure.map { .failed($0) } ?? .loaded(seconds: 4.25, log: log)
    }

    func run(png: Data, chatPrompt: Data) async -> (ClientResult, Duration) {
        calls += 1
        during[calls]?()
        let answer = Answer(
            text: "```json\n{\"items\": []}\n```", stopReason: "end_turn", promptTokens: 417, outputTokens: 11,
            imageMS: 1000, promptMS: 18000, generateMS: 700)
        return (.answered(answer), .milliseconds(20_500))
    }

    func unload() async { unloads += 1 }
}

@MainActor final class FakeDownloader: Downloader {
    var fetched: [String] = []
    /// Served once with other bytes.
    var wrong: Set<String> = []
    var status: [String: Int] = [:]
    /// Runs during the fetch of this file, which then ends as cancelled if the work was cancelled.
    var during: [String: @MainActor () -> Void] = [:]
    /// The progress callback of the last fetch, which a test calls after the work has ended.
    var lastProgress: (@MainActor @Sendable (FetchProgress) -> Void)?

    func fetch(_ url: URL, to file: URL, progress: @escaping @MainActor @Sendable (FetchProgress) -> Void) async
        -> FetchOutcome
    {
        let item = Downloads.all.first { $0.url == url }!
        fetched.append(item.name)
        if let code = status.removeValue(forKey: item.name) { return .status(code) }
        progress(.waitingForWiFi)
        progress(.bytes(10))
        lastProgress = progress
        during[item.name]?()
        if Task.isCancelled { return .cancelled }
        let bytes = standIn(item, sha256: wrong.remove(item.name) == nil ? nil : String(repeating: "0", count: 64))
        try! bytes.write(to: file)
        return .done
    }
}

@MainActor final class FakePhone {
    var readings = PhoneRunTests.readings()
    var free = 10_000_000_000
    var sleeps = 0
    /// What a wait under rule 10 changes before the next reading.
    var afterSleep: (FakePhone) -> Void = { _ in }

    func slept() {
        sleeps += 1
        afterSleep(self)
    }

    func set(memory: Int? = nil, thermal: ThermalState? = nil, ios: String? = nil) {
        let r = readings
        readings = DeviceReadings(
            modelIdentifier: r.modelIdentifier, iosVersion: ios ?? r.iosVersion, availableMemory: memory ?? r.availableMemory,
            footprint: r.footprint, thermalState: thermal ?? r.thermalState, batteryLevel: r.batteryLevel,
            charging: r.charging)
    }
}

let lowMemory = 900_000_000

@MainActor struct Bench {
    let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let engine = FakeEngine()
    let downloader = FakeDownloader()
    let phone = FakePhone()
    var chatPrompt: Data
    var buildInfo: BuildInfo? = BuildInfo(
        commit: "28c2db9721b071032398164088b7d2ca1e9892b0", runNumber: 1, runAttempt: 1,
        releaseZipSHA256: Cell.releaseZipSHA256, llamaDeviceBinarySHA256: Cell.deviceBinarySHA256,
        clientSHA256: Cell.clientSHA256, entitlement: false)

    init() throws {
        chatPrompt = try repoFile("App/LocalModel/Fixtures/prompt.txt")
    }

    func runner() -> Runner {
        let phone = phone
        let runner = Runner(
            root: root, buildInfo: buildInfo, chatPrompt: chatPrompt,
            effects: Effects(
                engine: engine, downloader: downloader, readings: { phone.readings }, freeSpace: { _ in phone.free },
                digest: digest, fileDigest: { digest(try Data(contentsOf: $0)) },
                sleep: { _ in await phone.slept() }))
        runner.launch()
        return runner
    }

    var folder: RunFolder { RunFolder(root: root.appendingPathComponent("run")) }
    var events: [String] { names((try? folder.log(at: Date())) ?? []) }

    /// Places the downloads as a finished Start would have left them.
    func place(_ items: [Download] = Downloads.all, wrong: String? = nil) throws {
        let downloads = Runner.downloads(in: root)
        try FileManager.default.createDirectory(at: downloads, withIntermediateDirectories: true)
        for item in items {
            try standIn(item, sha256: item.name == wrong ? String(repeating: "0", count: 64) : nil)
                .write(to: downloads.appendingPathComponent(item.name))
        }
    }
}

@MainActor @Suite struct RunnerTests {
    @Test func aStartDownloadsLoadsChecksAndRunsTheTrialAndTheRunToTheEnd() async throws {
        let bench = try Bench()
        let runner = bench.runner()
        #expect(runner.screen == Screen(lines: ["Trial: 0 of 11"], actions: [.start]))
        runner.start()
        await runner.settle()
        #expect(runner.screen == Screen(lines: ["Run ended: 300 of 300"], actions: [.export]))
        #expect(bench.downloader.fetched == Downloads.all.map(\.name))
        #expect(bench.engine.loads == 1 && bench.engine.calls == 311)
        let events = bench.events
        #expect(Array(events.prefix(4)) == ["build", "start", "load", "models"])
        #expect(events.count(where: { $0 == "record" }) == 311)
        #expect(Array(events.suffix(2)) == ["record", "end"])
        #expect(events.contains("trial_report"))

        let files = try #require(runner.exportFiles())
        #expect(files.count == 313 && files[Manifest.name] != nil && files[RunLog.name] != nil)
        let record = try JSONDecoder().decode(PhoneRecord.self, from: try #require(files["raw/dish_1557861216.json"]))
        #expect(record.status == "ok" && record.elapsedS == 20.5 && record.imageWidth == 640)

        // The same build and phone at the next launch add no build event.
        let again = bench.runner()
        #expect(again.screen == runner.screen && bench.events == events)
    }

    @Test func aWrongImageRefusesTheStartAndTheNextStartFetchesOnlyTheMissingFiles() async throws {
        let bench = try Bench()
        let wrong = Downloads.images[1]
        bench.downloader.wrong = [wrong.name]
        bench.phone.set(memory: lowMemory)
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        let text = ScreenText.wrongFile(file: wrong.name, expected: wrong.sha256, saw: String(repeating: "0", count: 64))
        #expect(runner.screen == Screen(lines: ["Trial: 0 of 11", text], actions: [.start]))
        #expect(bench.downloader.fetched == Downloads.all.prefix(4).map(\.name))
        #expect(bench.engine.loads == 0 && bench.events == ["build", "start", "refused"])

        runner.start()
        await runner.settle()
        #expect(Array(bench.downloader.fetched.dropFirst(4)) == Downloads.images.dropFirst().map(\.name))
        #expect(bench.events.suffix(4) == ["start", "load", "models", "stop"])
        #expect(runner.screen.actions == [.continueRun, .endRun])
    }

    @Test func aFailedDownloadOrShortSpaceRefusesTheStart() async throws {
        let bench = try Bench()
        bench.downloader.status = [Cell.imageEncoder.name: 503]
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(runner.screen.lines.last == ScreenText.downloadFailed(file: Cell.imageEncoder.name, status: "503"))

        bench.phone.free = 1_000_000_000
        runner.start()
        await runner.settle()
        // The model file is placed; the image encoder, the images and the margin are missing.
        let needed = Cell.imageEncoder.bytes + Downloads.imageBytes + 1_000_000_000
        #expect(needed == 1_799_680_918 && runner.screen.lines.last == ScreenText.notEnoughSpace(expected: needed, saw: 1_000_000_000))
        #expect(bench.events == ["build", "start", "refused", "start", "refused"])
    }

    @Test func aLoadThatFailsRefusesAndOneOffTheGPUStopsTheCellAsNotRun() async throws {
        let bench = try Bench()
        try bench.place()
        bench.engine.loadFailure = "gguf_init_from_file: failed to open GGUF file"
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(runner.screen.lines.last == ScreenText.modelDidNotLoad("gguf_init_from_file: failed to open GGUF file"))

        bench.engine.loadFailure = nil
        bench.engine.log = loadLog(device: "CPU")
        runner.start()
        await runner.settle()
        #expect(runner.screen.actions == [.export] && runner.screen.lines.first?.hasPrefix("Not run: Placement: ") == true)
        #expect(bench.engine.calls == 0 && bench.events.suffix(3) == ["start", "load", "not_run"])
        #expect(runner.exportFiles()?.count == 2)
    }

    @Test func aWrongModelFileAfterTheLoadIsUnloadedAndRemoved() async throws {
        let bench = try Bench()
        try bench.place(wrong: Cell.imageEncoder.name)
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(runner.screen.lines.last
            == ScreenText.wrongFile(file: Cell.imageEncoder.name, expected: Cell.imageEncoder.sha256, saw: String(repeating: "0", count: 64)))
        #expect(bench.engine.unloads == 1 && bench.events.suffix(4) == ["start", "load", "unload", "refused"])
        let file = Runner.downloads(in: bench.root).appendingPathComponent(Cell.imageEncoder.name)
        #expect(!FileManager.default.fileExists(atPath: file.path))
    }

    @Test func anImageWithOtherBytesAtItsCallIsRemovedAndRefused() async throws {
        let bench = try Bench()
        let image = Downloads.images[0]
        try bench.place(wrong: image.name)
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(bench.engine.calls == 0 && bench.events.suffix(4) == ["start", "load", "models", "refused"])
        #expect(runner.screen.lines.last
            == ScreenText.wrongFile(file: image.name, expected: image.sha256, saw: String(repeating: "0", count: 64)))
        let file = Runner.downloads(in: bench.root).appendingPathComponent(image.name)
        #expect(!FileManager.default.fileExists(atPath: file.path))
    }

    @Test func leavingTheForegroundDuringACallWritesNoRecordAndUnloadsAfterTheCall() async throws {
        let bench = try Bench()
        try bench.place()
        let runner = bench.runner()
        bench.engine.during[2] = { runner.leftForeground() }
        runner.start()
        await runner.settle()
        #expect(bench.engine.calls == 2 && bench.engine.unloads == 1)
        #expect(bench.events.suffix(4) == ["models", "record", "interrupted", "unload"])
        let marker = try #require(try bench.folder.marker())
        #expect(marker.key == CallPlan.trial[1].key && marker.leftForeground)
        #expect(runner.screen == Screen(lines: ["Trial: 1 of 11"], actions: [.start]))

        // Start does nothing in the background; back in the foreground it loads again and calls the dish again.
        runner.start()
        await runner.settle()
        #expect(bench.engine.loads == 1)
        runner.enteredForeground()
        bench.engine.during[3] = { bench.phone.set(memory: lowMemory) }
        runner.start()
        await runner.settle()
        #expect(bench.engine.loads == 2 && bench.events.suffix(5) == ["start", "load", "models", "record", "stop"])
        #expect(runner.screen.lines == ["Trial: 2 of 11", "Stopped by rule 8: 0.83 GiB of memory available, below 1 GiB"])
        let state = RunState(log: try #require(try bench.folder.log(at: Date())), records: [:])
        #expect(state.interruptions == 1)
    }

    @Test func pauseDuringACallTakesEffectAfterItsRecord() async throws {
        let bench = try Bench()
        try bench.place()
        let runner = bench.runner()
        bench.engine.during[1] = { runner.pause() }
        runner.start()
        await runner.settle()
        #expect(bench.engine.calls == 1 && runner.screen == Screen(lines: ["Trial: 1 of 11"], actions: [.start]))
        #expect(!bench.events.contains("pause"))
    }

    @Test func aDownloadReportAfterPauseLeavesTheIdleScreenAsItIs() async throws {
        let bench = try Bench()
        let runner = bench.runner()
        bench.downloader.during[Cell.model.name] = { runner.pause() }
        runner.start()
        await runner.settle()
        let idle = Screen(lines: ["Trial: 0 of 11"], actions: [.start])
        #expect(runner.screen == idle && bench.downloader.fetched == [Cell.model.name])
        // A report the fetch sent before Pause cancelled it, run after the work has ended.
        let late = try #require(bench.downloader.lastProgress)
        late(.bytes(8 << 20))
        #expect(runner.screen == idle)
    }

    @Test func aProcessEndDuringACallPausesAtTheNextLaunchUntilTheOwnerDecides() async throws {
        let bench = try Bench()
        try bench.place()
        _ = bench.runner()
        try bench.folder.write(marker: InFlight(CallPlan.trial[0], at: Date()))
        let runner = bench.runner()
        #expect(runner.screen == Screen(
            lines: ["Trial: 0 of 11", "Paused by rule 9: the app ended during a call"], actions: [.continueRun, .endRun]))
        #expect(try bench.folder.marker() == nil && bench.events.suffix(2) == ["interrupted", "pause"])
        runner.start()
        await runner.settle()
        #expect(bench.engine.loads == 0)

        bench.phone.set(memory: lowMemory)
        runner.continueRun()
        await runner.settle()
        #expect(bench.events.suffix(5) == ["confirm", "start", "load", "models", "stop"])
        runner.endRun()
        #expect(runner.screen == Screen(lines: ["Run ended: 0 of 300"], actions: [.export]))
        #expect(bench.events.last == "end")
    }

    @Test func aRecordThatCannotBeWrittenCountsNoProcessEndAndItsDishIsCalledAgain() async throws {
        let bench = try Bench()
        try bench.place()
        // A folder where the second record goes makes its write fail.
        let blocked = bench.root.appendingPathComponent("run/\(CallPlan.trial[1].path)")
        bench.engine.during[2] = { try! FileManager.default.createDirectory(at: blocked, withIntermediateDirectories: true) }
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(runner.screen.actions.isEmpty && runner.screen.lines.first?.hasPrefix("Files unreadable: ") == true)
        #expect(try bench.folder.marker() == nil)

        try FileManager.default.removeItem(at: blocked)
        let again = bench.runner()
        #expect(again.screen == Screen(lines: ["Trial: 1 of 11"], actions: [.start]))
        bench.engine.during[3] = { bench.phone.set(memory: lowMemory) }
        again.start()
        await again.settle()
        #expect(bench.events == ["build", "start", "load", "models", "record", "start", "load", "models", "record", "stop"])
        #expect(FileManager.default.fileExists(atPath: blocked.path))
    }

    @Test func rule10WaitsAndReadsTheThermalStateAgain() async throws {
        let bench = try Bench()
        try bench.place()
        bench.phone.set(thermal: .critical)
        bench.phone.afterSleep = { $0.set(memory: lowMemory, thermal: .nominal) }
        let runner = bench.runner()
        runner.start()
        await runner.settle()
        #expect(bench.phone.sleeps == 1 && bench.engine.calls == 0)
        #expect(bench.events.suffix(2) == ["wait", "stop"])
    }

    @Test func aLostRecordEndsWhatTheLaunchCanDo() async throws {
        let bench = try Bench()
        try bench.place()
        bench.engine.during[3] = { bench.phone.set(memory: lowMemory) }
        let first = bench.runner()
        first.start()
        await first.settle()
        #expect(first.screen.lines.first == "Trial: 3 of 11")
        try FileManager.default.removeItem(at: bench.root.appendingPathComponent("run/\(CallPlan.trial[1].path)"))
        #expect(bench.runner().screen == Screen(
            lines: [ScreenText.recordsLost(Loss(expected: 3, saw: 2, runFile: true))], actions: []))
    }

    @Test func aNewBuildOrSystemVersionIsRecordedAtLaunch() throws {
        var bench = try Bench()
        _ = bench.runner()
        _ = bench.runner()
        #expect(bench.events == ["build"])
        bench.phone.set(ios: "26.2")
        _ = bench.runner()
        #expect(bench.events == ["build", "build"])
        let build = bench.buildInfo
        bench.buildInfo = nil
        #expect(bench.runner().screen == Screen(lines: [ScreenText.noBuildInformation], actions: []))
        bench.chatPrompt += Data("\n".utf8)
        bench.buildInfo = build
        #expect(bench.runner().screen.lines.first?.hasPrefix("Wrong file: expected SHA-256 0c5745e4… for prompt.txt") == true)
    }

    @Test func redirectsAndSpace() {
        let hf = Cell.model.url
        #expect(Downloads.redirectAllowed(from: hf, to: URL(string: "https://cas-bridge.xethub.hf.co/x")!))
        #expect(Downloads.redirectAllowed(from: hf, to: URL(string: "https://us.aws.cdn.hf.co/x")!))
        #expect(!Downloads.redirectAllowed(from: hf, to: URL(string: "http://us.aws.cdn.hf.co/x")!))
        #expect(!Downloads.redirectAllowed(from: hf, to: URL(string: "https://hf.co.example.com/x")!))
        #expect(!Downloads.redirectAllowed(from: hf, to: URL(string: "https://example.com/x")!))
        #expect(!Downloads.redirectAllowed(from: Cell.imageURL(dish: "dish_1"), to: URL(string: "https://huggingface.co/x")!))
        #expect(Downloads.all.count == 312 && Set(Downloads.all.map(\.name)).count == 312)
        #expect(Downloads.spaceNeeded(Downloads.all) == 4_831_772_502)
        #expect(Downloads.spaceNeeded([]) == 1_000_000_000)
    }
}
