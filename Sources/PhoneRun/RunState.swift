import Foundation

/// A stop or a pause under the stop rules: the marker of amendment 4. Start is refused while it stands, until
/// the owner confirms that the run goes on or ends the run. The run file is the marker: the halt is its last
/// stop or pause that no confirmation or end follows, so the marker and the run file cannot disagree.
public struct Halt: Equatable, Sendable {
    public let rule: Rule
    public let reading: Reading
    /// A pause, or a stop.
    public let pause: Bool
}

/// A rule that holds the calls without a stop or a pause.
public enum Hold: Equatable, Sendable {
    /// Rule 10: the thermal state is critical; it is read again every 60 seconds.
    case heat(since: Date)
    /// Rule 11: not charging and below 30%; no call until Start is pressed with the phone charging or at 30%
    /// or above.
    case battery(since: Date, level: Double)
}

/// What the build does next.
public enum Step: Equatable, Sendable {
    case call(Call)
    case halted(Halt)
    case held(Hold)
    /// Waiting for Start: at launch, after Pause, after the app left the foreground.
    case idle
    case ended(EndCause)
    case notRun(String)
}

/// The run of amendment 4 as its run file and records state it, and the rules that decide each call: the early
/// end of amendment 2, rules 3 and 7 to 11, the trial's stop, Pause and the stop as not run. Every change of
/// state is an event that the caller appends to the run file before it acts, and the same events replayed at
/// launch give the same state. The records come from the build's folder; the run file never holds their text.
public struct RunState: Sendable {
    public static let maxNotOK = 15
    public static let errorShareMinCalls = 20
    public static let errorShareMax = 0.05
    /// Rule 7: the first 20 sample dishes, and 300 calls of 60 seconds.
    public static let timeCalls = 20
    public static let timeLimitSeconds = 18_000.0
    /// Rule 8: 1 GiB.
    public static let memoryFloor = 1_073_741_824
    /// Rule 9: the 4th interrupted call and each one after it.
    public static let interruptionsToPause = 4
    /// Rule 10.
    public static let heatInterval: Duration = .seconds(60)
    /// Rule 11.
    public static let batteryFloorPercent = 30

    /// By path in the build's folder.
    public private(set) var records: [String: PhoneRecord]
    public private(set) var halt: Halt?
    public private(set) var end: EndCause?
    public private(set) var notRun: String?
    /// Interrupted calls, trial and run together.
    public private(set) var interruptions = 0
    public private(set) var inFlight: Call?
    /// Pause was pressed during the call in flight; it takes effect once its record is written.
    public private(set) var pausing = false
    private var heatSince: Date?
    private var battery: (since: Date, level: Double)?
    private var trialReported = false
    private var runCallMade: Bool
    private var trialLoadSeconds: [Double] = []
    private var inFlightCounted = false
    /// The call in flight returned while the app was active and waits for its record: leaving the foreground no
    /// longer interrupts it.
    private var inFlightReturned = false
    private var needsStart = true

    /// The state after the run file's events, with the records on disk by path.
    public init(log: [Logged], records: [String: PhoneRecord]) {
        self.records = records
        runCallMade = records.keys.contains { $0.hasPrefix("raw/") }
        for logged in log { apply(logged.event) }
    }

    private mutating func apply(_ event: Event) {
        switch event {
        case .stop(let rule, let reading): halt = Halt(rule: rule, reading: reading, pause: false)
        case .pause(let rule, let reading): halt = Halt(rule: rule, reading: reading, pause: true)
        case .confirm: halt = nil
        case .end(let cause):
            end = cause
            halt = nil
        case .notRun(let reason): notRun = reason
        case .interrupted(_, let phase, _):
            interruptions += 1
            runCallMade = runCallMade || phase == .run
        case .trialReport: trialReported = true
        case .load(let seconds, _) where !trialReported: trialLoadSeconds.append(seconds)
        default: break
        }
    }

    private mutating func log(_ event: Event, _ date: Date) -> Logged {
        apply(event)
        return Logged(event, at: date)
    }

    /// The records of the run on sample dishes, in the order of eval/sample_ids.txt.
    private var runRecords: [PhoneRecord] { CallPlan.run.compactMap { records[$0.path] } }

    /// The progress count of the screen: records of the trial and of the run.
    public var progress: (trial: Int, run: Int) {
        (CallPlan.trial.count(where: { records[$0.path] != nil }), runRecords.count)
    }

    /// Export is offered only after the run has ended or the cell has stopped as not run.
    public var exportable: Bool { end != nil || notRun != nil }

    private var settled: Step? {
        if let end { return .ended(end) }
        if let notRun { return .notRun(notRun) }
        if let halt { return .halted(halt) }
        return nil
    }

    // MARK: Launch

    /// At launch: the in-flight marker found (InFlight.found), and the end that the records already make.
    public mutating func launch(marker: InFlight?, at date: Date) -> [Logged] {
        var out: [Logged] = []
        if let marker, InFlight.found(marker, recorded: Set(records.keys)) == .processEnd {
            out += interrupt(.processEnd, phase: marker.phase, dish: marker.dishID, at: date)
        }
        return out + endIfDue(at: date)
    }

    /// Amendment 2: the cell ends once more than 15 of its run records are not ok, at once, also after a
    /// resumption. Otherwise the run ends with its 300th record.
    private mutating func endIfDue(at date: Date) -> [Logged] {
        guard end == nil, notRun == nil else { return [] }
        let run = runRecords
        if run.count(where: { $0.status != "ok" }) > Self.maxNotOK { return [log(.end(.earlyEnd), date)] }
        if run.count == CallPlan.run.count { return [log(.end(.complete), date)] }
        return []
    }

    // MARK: Before a call

    /// Before each call: the end, the marker, the trial's report and stop, then rules 8, 10 and 11 in their
    /// order on these readings. `start` is true when the owner pressed Start (or Continue); the build calls this
    /// again by itself after each record and every 60 seconds while rule 10 holds.
    public mutating func beforeCall(_ readings: DeviceReadings, at date: Date, start: Bool = false) -> (
        Step, [Logged]
    ) {
        var out = endIfDue(at: date)
        if let settled { return (settled, out) }
        guard let call = CallPlan.next(recorded: records.keys) else { preconditionFailure("no call left and no end") }
        // The trial's stop holds even when the build was stopped between the 11th trial record and its report.
        if call.phase == .run, !trialReported {
            out += reportTrial(at: date)
            if let settled { return (settled, out) }
        }
        if start { needsStart = false }
        if needsStart { return (.idle, out) }
        if let battery, heatSince == nil, !start {
            return (.held(.battery(since: battery.since, level: battery.level)), out)
        }

        if readings.availableMemory < Self.memoryFloor {
            out += closeHolds(at: date)
            out.append(log(.stop(.memory, .availableMemory(readings.availableMemory)), date))
            return (settled!, out)
        }
        if readings.thermalState == .critical {
            heatSince = heatSince ?? date
            return (.held(.heat(since: heatSince!)), out)
        }
        out += closeHeat(at: date)
        let unknown = readings.batteryLevel < 0
        let low = !readings.charging && !unknown
            && Self.batteryPercent(readings.batteryLevel) < Self.batteryFloorPercent
        if low || (battery != nil && !start) {
            battery = battery ?? (date, readings.batteryLevel)
            return (.held(.battery(since: battery!.since, level: battery!.level)), out)
        }
        out += closeHolds(at: date)
        if unknown {
            out.append(log(.batteryUnknown(.battery(level: readings.batteryLevel, charging: readings.charging)), date))
        }
        inFlight = call
        inFlightCounted = false
        inFlightReturned = false
        return (.call(call), out)
    }

    /// The battery level in whole percent, as UIDevice reports it. Rule 11 does not read an unknown level (-1): it
    /// is not below 30%, and the run file records it before the call.
    public static func batteryPercent(_ level: Double) -> Int { Int((level * 100).rounded()) }

    private static func seconds(_ from: Date, _ to: Date) -> Double {
        (to.timeIntervalSince(from) * 1000).rounded() / 1000
    }

    /// A wait ends: its event, with its length and the reading that began it.
    private mutating func closeHeat(at date: Date) -> [Logged] {
        guard let since = heatSince else { return [] }
        heatSince = nil
        return [log(.wait(.heat, seconds: Self.seconds(since, date), .thermal(.critical)), date)]
    }

    private mutating func closeHolds(at date: Date) -> [Logged] {
        var out = closeHeat(at: date)
        if let battery {
            let reading = Reading.battery(level: battery.level, charging: false)
            out.append(log(.wait(.battery, seconds: Self.seconds(battery.since, date), reading), date))
            self.battery = nil
        }
        return out
    }

    /// The trial report, once, when the 11 trial calls have records; then the trial's stop.
    private mutating func reportTrial(at date: Date) -> [Logged] {
        let trial = CallPlan.trial.compactMap { records[$0.path] }
        guard !trialReported, trial.count == CallPlan.trial.count else { return [] }
        var out = [log(.trialReport(TrialReport.make(records: trial, loadSeconds: trialLoadSeconds)), date)]
        let mean = trial.map(\.elapsedS).reduce(0, +) / Double(trial.count)
        if mean * Double(CallPlan.run.count) > Self.timeLimitSeconds {
            out.append(log(.stop(.trialTime, .meanSeconds(mean)), date))
        }
        return out
    }

    // MARK: During and after a call

    /// The client returned. True when the record is to be written: the app stayed in the foreground for the
    /// whole call. A call that returns while the app is not active is interrupted and writes no record.
    public mutating func callReturned(active: Bool, at date: Date) -> (Bool, [Logged]) {
        guard let call = inFlight else { preconditionFailure("a call returned with none in flight") }
        var out: [Logged] = []
        if !active, !inFlightCounted {
            inFlightCounted = true
            needsStart = true
            out += interrupt(.leftForeground, phase: call.phase, dish: call.dish.id, at: date)
        }
        if inFlightCounted {
            inFlight = nil
            pausing = false
            return (false, out)
        }
        inFlightReturned = true
        return (true, out)
    }

    /// The record of the call in flight is written, with this SHA-256: its event, then the rules that read a
    /// record. The first rule that fires decides; rule 7 is read before rule 3, in the order of the PC's
    /// runner (eval/plate_eval/local.py), so a pause under rule 7 is never hidden behind a stop under rule 3,
    /// which is read again after the next record.
    public mutating func recorded(_ record: PhoneRecord, sha256: String, at date: Date) -> [Logged] {
        guard let call = inFlight else { preconditionFailure("a record with no call in flight") }
        records[call.path] = record
        inFlight = nil
        var out = [log(.record(path: call.path, sha256: sha256), date)]
        if call.phase == .run {
            runCallMade = true
            if let reading = timeCheck(after: call) {
                out.append(log(.pause(.time, reading), date))
            } else if let reading = errorShare() {
                out.append(log(.stop(.errorShare, reading), date))
            }
            out += endIfDue(at: date)
        } else {
            out += reportTrial(at: date)
        }
        if pausing {
            pausing = false
            needsStart = true
        }
        return out
    }

    /// Rule 7, read once: on the record that completes the first 20 sample dishes.
    private func timeCheck(after call: Call) -> Reading? {
        let first = CallPlan.run.prefix(Self.timeCalls)
        guard first.contains(call) else { return nil }
        let seconds = first.compactMap { records[$0.path]?.elapsedS }
        guard seconds.count == Self.timeCalls else { return nil }
        let mean = seconds.reduce(0, +) / Double(Self.timeCalls)
        return mean * Double(CallPlan.run.count) > Self.timeLimitSeconds ? .meanSeconds(mean) : nil
    }

    /// Rule 3 over the run's records, after each one, once there are at least 20.
    private func errorShare() -> Reading? {
        let run = runRecords
        let bad = run.count(where: { ["error", "refusal", "substituted"].contains($0.status) })
        guard run.count >= Self.errorShareMinCalls, Double(bad) / Double(run.count) > Self.errorShareMax else {
            return nil
        }
        return .errors(bad, calls: run.count)
    }

    private mutating func interrupt(_ kind: Interruption, phase: Phase, dish: String, at date: Date) -> [Logged] {
        var out = [log(.interrupted(kind, phase: phase, dish: dish), date)]
        if kind == .processEnd || interruptions >= Self.interruptionsToPause {
            out.append(log(.pause(.interruptions, .interrupted(interruptions, processEnd: kind == .processEnd)), date))
        }
        return out
    }

    // MARK: The owner and the app

    /// The app left the foreground: a call in flight is interrupted and counted now, a wait ends, and the
    /// calls go on only after Start. A call that has returned while the app was active is not interrupted: its
    /// record is written.
    public mutating func leftForeground(at date: Date) -> [Logged] {
        var out = closeHolds(at: date)
        needsStart = true
        pausing = false
        if let call = inFlight, !inFlightCounted, !inFlightReturned {
            inFlightCounted = true
            out += interrupt(.leftForeground, phase: call.phase, dish: call.dish.id, at: date)
        }
        return out
    }

    /// The screen's Pause: after the call in flight has written its record, or at once when none is in
    /// flight. It writes no marker and is not a pause under the rules.
    public mutating func pressPause(at date: Date) -> [Logged] {
        if inFlight != nil {
            pausing = true
            return []
        }
        needsStart = true
        return closeHolds(at: date)
    }

    /// Continue after a stop or a pause: the owner confirms that the run goes on.
    public mutating func confirm(at date: Date) -> [Logged] {
        guard let halt else { return [] }
        return [log(.confirm(halt.rule), date)]
    }

    /// End run: only after a stop or a pause under the rules.
    public mutating func endByOwner(at date: Date) -> [Logged] {
        guard halt != nil else { return [] }
        return [log(.end(.owner), date)]
    }

    /// A load of the model with the lines of its log. A placement other than every layer and the image encoder
    /// on Metal, before the first call on a sample dish, stops the cell as not run; after it, the run goes on.
    public mutating func loaded(seconds: Double, lines: LoadLines, at date: Date) -> [Logged] {
        var out = [log(.load(seconds: seconds, lines: lines), date)]
        let problems = Placement.problems(lines.placement)
        if !problems.isEmpty, !runCallMade, end == nil, notRun == nil {
            out.append(log(.notRun(reason: problems.joined(separator: "; ")), date))
        }
        return out
    }
}
