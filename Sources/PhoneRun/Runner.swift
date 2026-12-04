import Foundation
import Observation

/// What a load of the client gave.
public enum LoadOutcome: Equatable, Sendable {
    /// The seconds the load took, shader compilation included, and the client's log lines of this load.
    case loaded(seconds: Double, log: String)
    /// lm_open returned NULL with this message, or the client's log could not be read.
    case failed(String)
}

/// The client of App/LocalModel. The run's order is tested with a stand-in; the app passes the real one.
public protocol Engine: Sendable {
    func load(model: URL, imageEncoder: URL) async -> LoadOutcome
    /// One call of lm_run on the PNG bytes and the chat prompt: its result, and its wall time from the moment the
    /// bytes are passed to the moment the reply text returns (amendment 4, Usability condition).
    func run(png: Data, chatPrompt: Data) async -> (ClientResult, Duration)
    func unload() async
}

public enum FetchProgress: Equatable, Sendable {
    case waitingForWiFi
    /// Bytes of the file received so far.
    case bytes(Int)
}

public enum FetchOutcome: Equatable, Sendable {
    case done
    /// The final response had another status than 200, a refused redirect included.
    case status(Int)
    case failed(String)
    case cancelled
}

/// Fetches over Wi-Fi only (App/PhoneRun/URLSessionDownloader.swift).
public protocol Downloader: Sendable {
    /// Fetches the URL into the file, replacing it.
    func fetch(_ url: URL, to file: URL, progress: @escaping @MainActor @Sendable (FetchProgress) -> Void) async
        -> FetchOutcome
}

/// What the run needs of the phone.
public struct Effects {
    public var engine: any Engine
    public var downloader: any Downloader
    public var readings: @MainActor () -> DeviceReadings
    /// The free space of the volume that holds the URL, in bytes.
    public var freeSpace: @MainActor (URL) -> Int
    /// The SHA-256 of bytes in hex.
    public var digest: @Sendable (Data) -> String
    /// The SHA-256 of a file in hex, read in parts: the model files are 3.7 GB.
    public var fileDigest: @Sendable (URL) async throws -> String
    public var sleep: @Sendable (Duration) async throws -> Void
    public var now: @Sendable () -> Date

    public init(
        engine: any Engine, downloader: any Downloader, readings: @escaping @MainActor () -> DeviceReadings,
        freeSpace: @escaping @MainActor (URL) -> Int, digest: @escaping @Sendable (Data) -> String,
        fileDigest: @escaping @Sendable (URL) async throws -> String,
        sleep: @escaping @Sendable (Duration) async throws -> Void = { try await Task.sleep(for: $0) },
        now: @escaping @Sendable () -> Date = { Date() }
    ) {
        self.engine = engine
        self.downloader = downloader
        self.readings = readings
        self.freeSpace = freeSpace
        self.digest = digest
        self.fileDigest = fileDigest
        self.sleep = sleep
        self.now = now
    }
}

/// A button of the screen.
public enum Action: Equatable, Sendable {
    case start, pause, continueRun, endRun, export
}

/// What the screen shows: its lines, all from ScreenText, and its buttons in their order.
public struct Screen: Equatable, Sendable {
    public let lines: [String]
    public let actions: [Action]
}

/// The measurement run on the phone: the files at launch, the downloads and the load at Start, the calls and their
/// records, and what leaving the foreground, Pause, Continue, End run and Export do. RunState decides each call;
/// this class carries its events to the run file and acts on its steps.
@MainActor @Observable
public final class Runner {
    private enum Busy {
        case idle
        /// Downloads, the load and the calls after Start.
        case working
        /// The app left the foreground: the call in flight returns and the model is unloaded.
        case leaving
    }

    private var state: RunState?
    /// A condition that ends what this launch can do: no build information, a wrong chat prompt, lost records or
    /// files that cannot be read or written.
    private var fatal: String?
    private var busy = Busy.idle
    private var activity: String?
    /// Why the last Start was refused, or why the export failed.
    private var problem: String?
    private var hold: Hold?
    public private(set) var foreground = true

    @ObservationIgnored private let folder: RunFolder
    @ObservationIgnored private let downloads: URL
    @ObservationIgnored private let buildInfo: BuildInfo?
    @ObservationIgnored private let chatPrompt: Data
    @ObservationIgnored private let effects: Effects
    @ObservationIgnored private var prefix = ""
    @ObservationIgnored private var log: [Logged] = []
    @ObservationIgnored private var marker: InFlight?
    @ObservationIgnored private var loaded = false
    @ObservationIgnored private var modelsChecked = false
    @ObservationIgnored private var work: Task<Void, Never>?
    @ObservationIgnored private var generation = 0

    /// `root` holds the run folder (`run`: records, run file, in-flight marker) and the downloads (`downloads`).
    public init(root: URL, buildInfo: BuildInfo?, chatPrompt: Data, effects: Effects) {
        folder = RunFolder(root: root.appendingPathComponent("run"))
        downloads = root.appendingPathComponent("downloads")
        self.buildInfo = buildInfo
        self.chatPrompt = chatPrompt
        self.effects = effects
    }

    public static func downloads(in root: URL) -> URL { root.appendingPathComponent("downloads") }

    public var screen: Screen {
        if let fatal { return Screen(lines: [fatal], actions: []) }
        guard let state else { return Screen(lines: [], actions: []) }
        let problemLines = problem.map { [$0] } ?? []
        if state.end != nil { return Screen(lines: [ScreenText.ended(state)] + problemLines, actions: [.export]) }
        if let notRun = state.notRun {
            return Screen(lines: [ScreenText.notRun(problems: notRun)] + problemLines, actions: [.export])
        }
        var lines = [ScreenText.progress(state)]
        if let halt = state.halt {
            lines.append(ScreenText.halt(halt))
        } else if let hold {
            lines.append(ScreenText.hold(hold))
        }
        if state.pausing { lines.append(ScreenText.pausing) }
        lines += [activity].compactMap { $0 } + problemLines
        switch busy {
        case .leaving: return Screen(lines: lines, actions: [])
        case .working: return Screen(lines: lines, actions: state.pausing ? [] : [.pause])
        case .idle: return Screen(lines: lines, actions: state.halt != nil ? [.continueRun, .endRun] : [.start])
        }
    }

    // MARK: Launch

    /// Reads the run folder: the run file (a torn last line cut), the records against the run file's record events,
    /// a build event when this build or phone differs from the last one, the records whose event is missing, and
    /// the in-flight marker.
    public func launch() {
        guard let buildInfo else { return fail(ScreenText.noBuildInformation) }
        let promptSHA256 = effects.digest(chatPrompt)
        guard promptSHA256 == Cell.chatPromptSHA256 else {
            return fail(ScreenText.wrongFile(file: "prompt.txt", expected: Cell.chatPromptSHA256, saw: promptSHA256))
        }
        do throws(PhoneRunError) {
            prefix = try ReplyText.prefix(chatPrompt: String(decoding: chatPrompt, as: UTF8.self))
            let found = try folder.log(at: effects.now())
            let files = try folder.records()
            let digests = files.mapValues(effects.digest)
            let (loss, unlisted) = Integrity.check(log: found, onDisk: digests)
            if let loss { return fail(ScreenText.recordsLost(loss)) }
            var records: [String: PhoneRecord] = [:]
            for (path, data) in files {
                records[path] = try decoded(data, path)
            }
            log = found ?? []
            let now = effects.now()
            let phone = effects.readings()
            let build = Event.build(
                buildInfo, promptSHA256: promptSHA256, modelIdentifier: phone.modelIdentifier,
                iosVersion: phone.iosVersion)
            let lastBuild = log.last(where: { if case .build = $0.event { true } else { false } })?.event
            var events = lastBuild == build ? [] : [Logged(build, at: now)]
            events += unlisted.map { Logged(.record(path: $0, sha256: digests[$0]!), at: now) }
            try write(events)
            var state = RunState(log: log, records: records)
            let marker = try folder.marker()
            try write(state.launch(marker: marker, at: now))
            if marker != nil { try folder.removeMarker() }
            self.state = state
        } catch {
            fail(error)
        }
    }

    private func decoded(_ data: Data, _ path: String) throws(PhoneRunError) -> PhoneRecord {
        do {
            return try JSONDecoder().decode(PhoneRecord.self, from: data)
        } catch {
            throw PhoneRunError(what: "a record cannot be read", expected: "a record of the build", saw: "\(path): \(error)")
        }
    }

    // MARK: The owner's buttons

    public func start() { begin(confirming: false) }

    /// After a stop or a pause: the owner confirms that the run goes on, and the calls go on.
    public func continueRun() { begin(confirming: true) }

    private func begin(confirming: Bool) {
        guard fatal == nil, busy == .idle, foreground, let current = state, current.end == nil,
            current.notRun == nil, confirming == (current.halt != nil)
        else { return }
        let now = effects.now()
        if confirming, !change({ $0.confirm(at: now) }) { return }
        guard append([Logged(.start, at: now)]) else { return }
        problem = nil
        enqueue(.working) { await self.prepareAndCall() }
    }

    /// Pause takes effect after the call in flight has written its record; with none in flight (downloads, the
    /// load, a wait under rule 10), at once.
    public func pause() {
        guard busy == .working, let calling = state.map({ $0.inFlight != nil }) else { return }
        guard change({ $0.pressPause(at: self.effects.now()) }), !calling else { return }
        hold = nil
        activity = nil
        work?.cancel()
    }

    /// End run: only after a stop or a pause under the rules.
    public func endRun() {
        guard busy == .idle, state?.halt != nil else { return }
        _ = change { $0.endByOwner(at: self.effects.now()) }
    }

    /// The files of the export by path in its folder, once the run has ended or the cell has stopped as not run.
    /// The records are checked against the run file again; a loss ends what this launch can do.
    public func exportFiles() -> [String: Data]? {
        guard fatal == nil, busy == .idle, state?.exportable == true else { return nil }
        do throws(PhoneRunError) {
            let records = try folder.records()
            if let loss = Integrity.check(log: log, onDisk: records.mapValues(effects.digest)).loss {
                fail(ScreenText.recordsLost(loss))
                return nil
            }
            let runFile = try read(folder.runFile, RunLog.name)
            problem = nil
            return Manifest.export(records: records, runFile: runFile, digest: effects.digest)
        } catch {
            fail(error)
            return nil
        }
    }

    /// The system could not write or zip the export.
    public func exportFailed(_ error: any Error) {
        problem = ScreenText.filesUnreadable(
            PhoneRunError(
                what: "the export cannot be written", expected: "readable measurement files",
                saw: "\(Manifest.folder).zip: \(error.localizedDescription)"))
    }

    // MARK: The app

    /// The app left the foreground: a call in flight is interrupted (its marker marked before the event), a wait
    /// ends, downloads stop, and the model is unloaded once the call in flight has returned.
    public func leftForeground() {
        guard foreground else { return }
        foreground = false
        if fatal == nil, state != nil {
            let events = state!.leftForeground(at: effects.now())
            if interrupts(events), let marker {
                do throws(PhoneRunError) { try folder.write(marker: marker.marked()) } catch { fail(error) }
            }
            if fatal == nil { append(events) }
        }
        hold = nil
        activity = nil
        work?.cancel()
        enqueue(.leaving) { await self.unload() }
    }

    public func enteredForeground() {
        foreground = true
    }

    // MARK: Start

    private func prepareAndCall() async {
        guard await download(), !Task.isCancelled else { return }
        if !loaded {
            activity = ScreenText.loading
            let outcome = await effects.engine.load(
                model: file(Cell.model.name), imageEncoder: file(Cell.imageEncoder.name))
            switch outcome {
            case .failed(let message):
                return refuse(ScreenText.modelDidNotLoad(message))
            case .loaded(let seconds, let text):
                loaded = true
                modelsChecked = false
                let now = effects.now()
                guard change({ $0.loaded(seconds: seconds, lines: Placement.lines(log: text), at: now) }) else {
                    return
                }
            }
        }
        guard !Task.isCancelled, state?.notRun == nil else { return }
        if !modelsChecked {
            guard await checkModels() else { return }
        }
        activity = nil
        guard !Task.isCancelled else { return }
        await callLoop()
    }

    nonisolated private func file(_ name: String) -> URL { downloads.appendingPathComponent(name) }

    nonisolated private func placed(_ name: String) -> Bool { FileManager.default.fileExists(atPath: file(name).path) }

    /// The missing files, each checked before it is placed; one failed or wrong download refuses the start.
    private func download() async -> Bool {
        let missing = Downloads.missing(placed: placed)
        guard !missing.isEmpty else { return true }
        let partial = downloads.appendingPathComponent("partial")
        do throws(PhoneRunError) {
            try attempt("the downloads folder cannot be written", partial.path) {
                try FileManager.default.createDirectory(at: partial, withIntermediateDirectories: true)
            }
        } catch { return failed(error) }
        let needed = Downloads.spaceNeeded(missing)
        let free = effects.freeSpace(downloads)
        guard free >= needed else {
            refuse(ScreenText.notEnoughSpace(expected: needed, saw: free))
            return false
        }
        var images = Downloads.images.count(where: { placed($0.name) })
        for item in missing {
            guard !Task.isCancelled else { return false }
            let modelBytes = Downloads.models.filter { $0 != item && placed($0.name) }.compactMap(\.bytes).reduce(0, +)
            // A report sent before Pause or leaving the foreground cancelled the fetch can arrive after the work has
            // ended; it leaves the screen as it is.
            let show: @MainActor @Sendable (FetchProgress) -> Void = { [weak self, images] progress in
                guard let self, self.busy == .working else { return }
                switch progress {
                case .waitingForWiFi: self.activity = ScreenText.waitingForWiFi
                case .bytes(let bytes):
                    self.activity = item.isModel
                        ? ScreenText.downloadingModel(bytes: modelBytes + bytes) : ScreenText.downloadingImages(images)
                }
            }
            show(.bytes(0))
            let temporary = partial.appendingPathComponent(item.name)
            switch await effects.downloader.fetch(item.url, to: temporary, progress: show) {
            case .done: break
            case .cancelled: return false
            case .status(let code):
                refuse(ScreenText.downloadFailed(file: item.name, status: String(code)))
                return false
            case .failed(let message):
                refuse(ScreenText.downloadFailed(file: item.name, status: message))
                return false
            }
            if item.isModel { activity = ScreenText.checkingModel }
            do throws(PhoneRunError) {
                let seen = item.isModel
                    ? try await digestOf(temporary) : effects.digest(try read(temporary, item.name))
                guard seen == item.sha256 else {
                    try remove(temporary)
                    refuse(ScreenText.wrongFile(file: item.name, expected: item.sha256, saw: seen))
                    return false
                }
                try attempt("a download cannot be placed", item.name) {
                    try FileManager.default.moveItem(at: temporary, to: file(item.name))
                }
            } catch { return failed(error) }
            if !item.isModel { images += 1 }
        }
        return true
    }

    /// After each load, before its first call: both model files against amendment 4. A wrong one is unloaded and
    /// removed, so the next Start fetches it again.
    private func checkModels() async -> Bool {
        activity = ScreenText.checkingModel
        var sha256: [String: String] = [:]
        for model in Downloads.models {
            do throws(PhoneRunError) {
                let seen = try await digestOf(file(model.name))
                guard seen == model.sha256 else {
                    await unload()
                    try remove(file(model.name))
                    refuse(ScreenText.wrongFile(file: model.name, expected: model.sha256, saw: seen))
                    return false
                }
                sha256[model.name] = seen
            } catch { return failed(error) }
        }
        modelsChecked = true
        return append([Logged(.models(sha256: sha256), at: effects.now())])
    }

    private func unload() async {
        guard loaded else { return }
        await effects.engine.unload()
        loaded = false
        modelsChecked = false
        append([Logged(.unload, at: effects.now())])
    }

    // MARK: The calls

    /// One call after another until RunState says otherwise; while rule 10 holds, its reading again every 60 s.
    private func callLoop() async {
        var start = true
        while let current = state, let next = CallPlan.next(recorded: current.records.keys) {
            let image: (png: Data, sha256: String)
            do throws(PhoneRunError) {
                let png = try read(file(next.dish.id + ".png"), next.dish.id + ".png")
                image = (png, effects.digest(png))
            } catch { return fail(error) }
            guard image.sha256 == next.dish.imageSHA256 else {
                do throws(PhoneRunError) { try remove(file(next.dish.id + ".png")) } catch { return fail(error) }
                return refuse(ScreenText.wrongFile(file: "\(next.dish.id).png", expected: next.dish.imageSHA256, saw: image.sha256))
            }
            let readings = effects.readings()
            let now = effects.now()
            var step = Step.idle
            guard change({ state in
                let (decided, events) = state.beforeCall(readings, at: now, start: start)
                step = decided
                return events
            }) else { return }
            start = false
            switch step {
            case .call(let call):
                hold = nil
                precondition(call == next, "RunState and CallPlan name the same next call")
                guard await make(call, image: image, before: readings) else { return }
            case .held(let held):
                hold = held
                guard case .heat = held else { return }
                do { try await effects.sleep(RunState.heatInterval) } catch { return }
            default:
                hold = nil
                return
            }
        }
    }

    /// The marker, the call, and its record unless the call was interrupted.
    private func make(_ call: Call, image: (png: Data, sha256: String), before: DeviceReadings) async -> Bool {
        let started = effects.now()
        let marker = InFlight(call, at: started)
        do throws(PhoneRunError) { try folder.write(marker: marker) } catch { return failed(error) }
        self.marker = marker
        let (result, elapsed) = await effects.engine.run(png: image.png, chatPrompt: chatPrompt)
        let (keep, events) = state!.callReturned(active: foreground, at: effects.now())
        if interrupts(events) {
            do throws(PhoneRunError) { try folder.write(marker: marker.marked()) } catch { return failed(error) }
        }
        guard append(events), keep else { return false }
        let record: PhoneRecord
        let bytes: Data
        do throws(PhoneRunError) {
            record = try PhoneRecord.make(
                call: call, png: image.png, pngSHA256: image.sha256, result: result, prefix: prefix,
                started: started, elapsed: elapsed, before: before, after: effects.readings())
            bytes = try record.encoded()
            try folder.write(record: bytes, path: call.path)
        } catch {
            // The call returned in the foreground and has no record. Without its marker the next launch counts no
            // process end, and the resumed run calls the dish again. A marker that cannot be removed still counts
            // one.
            try? folder.removeMarker()
            return failed(error)
        }
        do throws(PhoneRunError) {
            try self.write(state!.recorded(record, sha256: effects.digest(bytes), at: effects.now()))
            try folder.removeMarker()
            self.marker = nil
        } catch { return failed(error) }
        return true
    }

    private func interrupts(_ events: [Logged]) -> Bool {
        events.contains { if case .interrupted = $0.event { true } else { false } }
    }

    // MARK: Files and failures

    /// Runs the work after what is queued before it; the last queued work sets the app idle again.
    private func enqueue(_ busy: Busy, _ body: @escaping @MainActor () async -> Void) {
        generation += 1
        let mine = generation
        let previous = work
        self.busy = busy
        work = Task {
            await previous?.value
            await body()
            if self.generation == mine {
                self.busy = .idle
                self.activity = nil
                self.work = nil
            }
        }
    }

    /// Returns once the queued work is done (RunnerTests).
    func settle() async {
        while let pending = work { await pending.value }
    }

    /// Applies a change of RunState and appends its events to the run file.
    private func change(_ body: (inout RunState) -> [Logged]) -> Bool {
        guard state != nil else { return false }
        return append(body(&state!))
    }

    @discardableResult
    private func append(_ events: [Logged]) -> Bool {
        do throws(PhoneRunError) {
            try write(events)
            return true
        } catch {
            fail(error)
            return false
        }
    }

    private func write(_ events: [Logged]) throws(PhoneRunError) {
        try folder.append(events)
        log += events
    }

    private func refuse(_ reason: String) {
        problem = reason
        activity = nil
        append([Logged(.refused(reason: reason), at: effects.now())])
    }

    private func fail(_ text: String) {
        fatal = text
        activity = nil
        work?.cancel()
    }

    private func fail(_ error: PhoneRunError) { fail(ScreenText.filesUnreadable(error)) }

    private func failed(_ error: PhoneRunError) -> Bool {
        fail(error)
        return false
    }

    private func digestOf(_ url: URL) async throws(PhoneRunError) -> String {
        do {
            return try await effects.fileDigest(url)
        } catch {
            throw PhoneRunError(
                what: "a file cannot be read", expected: "readable measurement files",
                saw: "\(url.lastPathComponent): \(error.localizedDescription)")
        }
    }

    private func read(_ url: URL, _ name: String) throws(PhoneRunError) -> Data {
        try attempt("a file cannot be read", name) { try Data(contentsOf: url) }
    }

    private func remove(_ url: URL) throws(PhoneRunError) {
        try attempt("a wrong file cannot be removed", url.lastPathComponent) {
            try FileManager.default.removeItem(at: url)
        }
    }

    private func attempt<T>(_ what: String, _ name: String, _ body: () throws -> T) throws(PhoneRunError) -> T {
        do {
            return try body()
        } catch {
            throw PhoneRunError(
                what: what, expected: "readable and writable measurement files",
                saw: "\(name): \(error.localizedDescription)")
        }
    }
}
