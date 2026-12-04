import Foundation
import Testing

@testable import PhoneRun

private func halted(_ step: Step) -> Halt? {
    if case .halted(let halt) = step { return halt }
    return nil
}

@Suite struct StartAndTrialTests {
    @Test func callsWaitForStartAndFollowThePlan() throws {
        var run = RunDriver()
        #expect(run.next() == .idle)
        #expect(run.next(start: true) == .call(CallPlan.trial[0]))
        try run.finish()
        for call in CallPlan.trial.dropFirst() + CallPlan.run.prefix(2) {
            #expect(run.next() == .call(call))
            try run.finish()
        }
        #expect(run.state.progress.trial == 11 && run.state.progress.run == 2)
        #expect(!run.state.exportable)
    }

    /// The report once, after the 11th trial call; a mean of 60.0 s is not above 60 s, so the run starts.
    @Test func theTrialReportIsWrittenOnceAndAMeanOf60SecondsGoesOn() throws {
        var run = RunDriver()
        try run.trial(seconds: 60)
        #expect(names(run.log).suffix(2) == ["record", "trial_report"])
        guard case .trialReport(let report) = run.log.last?.event else { return }
        #expect(report == TrialReport.make(records: CallPlan.trial.map { run.state.records[$0.path]! }, loadSeconds: []))
        #expect(report.secondsMean == 60 && report.calls == 11)
        try run.call()
        #expect(names(run.log).filter { $0 == "trial_report" }.count == 1)
    }

    @Test func aTrialAbove60SecondsStopsBeforeTheRun() throws {
        var run = RunDriver()
        try run.call(seconds: 60.011, start: true)
        for _ in 1..<11 { try run.call(seconds: 60) }
        let mean = ([60.011] + Array(repeating: 60.0, count: 10)).reduce(0, +) / 11
        #expect(run.log.last?.event == .stop(.trialTime, .meanSeconds(mean)) && mean > 60)
        #expect(run.next(start: true) == .halted(Halt(rule: .trialTime, reading: .meanSeconds(mean), pause: false)))
        #expect(run.replayed.halt == run.state.halt)
        run.append(run.state.confirm(at: run.tick()))
        #expect(run.next(start: true) == .call(CallPlan.run[0]))
    }

    /// The build stopped between the 11th trial record and its report: the report and the trial's stop come
    /// before the first sample dish all the same.
    @Test func theTrialsStopHoldsAfterAResumption() throws {
        var run = RunDriver()
        try run.trial(seconds: 70)
        let cut = Array(run.log.prefix { if case .trialReport = $0.event { false } else { true } })
        var resumed = RunState(log: cut, records: run.state.records)
        let (step, events) = resumed.beforeCall(readings(), at: run.tick(), start: true)
        #expect(names(events) == ["trial_report", "stop"])
        #expect(halted(step)?.rule == .trialTime)
    }

    /// Rule 8 or 9 in the trial stops or pauses it: no further call, trial or sample, until the owner decides.
    @Test func aRuleInTheTrialHoldsTheSampleDishes() throws {
        var run = RunDriver()
        try run.call(start: true)
        #expect(halted(run.next(readings(memory: 1_000_000_000))) != nil)
        #expect(halted(run.next(start: true)) != nil)
        run.append(run.state.confirm(at: run.tick()))
        #expect(run.next(start: true) == .call(CallPlan.trial[1]))
    }
}

@Suite struct EarlyEndTests {
    @Test func theSixteenthRecordNotOkEndsTheCellAtOnce() throws {
        var run = RunDriver()
        try run.trial(status: "invalid")  // trial records do not count
        for _ in 0..<15 { try run.call("invalid") }
        #expect(run.state.end == nil)
        let events = try run.call("invalid")
        #expect(names(events) == ["record", "end"] && run.state.end == .earlyEnd)
        #expect(run.next(start: true) == .ended(.earlyEnd) && run.state.exportable)
        var resumed = run.replayed
        #expect(resumed.beforeCall(readings(), at: run.tick(), start: true).0 == .ended(.earlyEnd))
    }

    /// Without the end event, as after a process end right after the 16th record: the launch ends the cell.
    @Test func aResumedRunMakesNoCallOnceKIsAbove15() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<16 { try run.call("error") }
        let cut = run.log.filter { $0.event != .end(.earlyEnd) }
        var resumed = RunState(log: cut, records: run.state.records)
        #expect(resumed.end == nil)
        #expect(resumed.launch(marker: nil, at: run.tick()).map(\.event) == [.end(.earlyEnd)])
        #expect(resumed.beforeCall(readings(), at: run.tick(), start: true).0 == .ended(.earlyEnd))
    }

    @Test func the300thRecordEndsTheRun() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<299 { try run.call() }
        #expect(run.state.end == nil)
        #expect(names(try run.call()) == ["record", "end"] && run.state.end == .complete)
        #expect(run.next(start: true) == .ended(.complete))
    }
}

@Suite struct RuleThreeTests {
    @Test func fewerThan20CallsAreNotChecked() throws {
        var run = RunDriver()
        try run.trial(status: "error")  // trial records do not count
        try run.call("error")
        try run.call("error")
        for _ in 0..<17 { try run.call() }
        #expect(run.state.halt == nil && run.state.progress.run == 19)
        // The 20th call makes the check: 2 of 20 is above 5%.
        #expect(try run.call().last?.event == .stop(.errorShare, .errors(2, calls: 20)))
        #expect(halted(run.next(start: true))?.rule == .errorShare)
    }

    @Test func oneErrorIn20IsNotAbove5Percent() throws {
        var run = RunDriver()
        try run.trial()
        try run.call("error")
        for _ in 0..<19 { try run.call() }
        #expect(run.state.halt == nil)
        // 2 of 21 is above: checked after each completed call.
        #expect(try run.call("error").last?.event == .stop(.errorShare, .errors(2, calls: 21)))
    }

    @Test func invalidRecordsDoNotCount() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<5 { try run.call("invalid") }
        for _ in 0..<20 { try run.call() }
        #expect(run.state.halt == nil)
    }

    /// After the owner confirms, the next record is checked again.
    @Test func theRuleIsReadAgainAfterEachRecord() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<2 { try run.call("error") }
        for _ in 0..<18 { try run.call() }
        run.append(run.state.confirm(at: run.tick()))
        #expect(try run.call(start: true).last?.event == .stop(.errorShare, .errors(2, calls: 21)))
        // Above 5% until 2 of 40.
        for n in 22...40 {
            run.append(run.state.confirm(at: run.tick()))
            let events = try run.call(start: true)
            #expect((events.last?.event == .stop(.errorShare, .errors(2, calls: n))) == (n < 40), "\(n)")
        }
        #expect(run.state.halt == nil)
    }
}

@Suite struct RuleSevenTests {
    @Test func aMeanOf60SecondsOverTheFirst20DoesNotPause() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<20 { try run.call(seconds: 60) }
        #expect(run.state.halt == nil)
    }

    @Test func aMeanAbove60SecondsPausesOnTheTwentiethRecord() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<19 { try run.call(seconds: 60) }
        #expect(run.state.halt == nil)
        let mean = (60.0 * 19 + 60.001) / 20
        #expect(try run.call(seconds: 60.001).last?.event == .pause(.time, .meanSeconds(mean)))
        #expect(run.next(start: true) == .halted(Halt(rule: .time, reading: .meanSeconds(mean), pause: true)))
    }

    /// Checked once, when the record that completes the 20 arrives: neither a later record nor a resumption
    /// checks it again.
    @Test func theRuleIsCheckedOnce() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<20 { try run.call(seconds: 60) }
        try run.call(seconds: 500)
        #expect(run.state.halt == nil)
        var resumed = run.replayed
        #expect(resumed.beforeCall(readings(), at: run.tick(), start: true).0 == .call(CallPlan.run[21]))
    }

    /// Both rules fire on the 20th record: rule 7 decides, and rule 3 fires on the next record.
    @Test func ruleSevenIsReadBeforeRuleThree() throws {
        var run = RunDriver()
        try run.trial()
        for _ in 0..<2 { try run.call("error", seconds: 100) }
        for _ in 0..<18 { try run.call(seconds: 100) }
        #expect(run.state.halt?.rule == .time)
        #expect(names(run.log).filter { $0 == "stop" || $0 == "pause" } == ["pause"])
        run.append(run.state.confirm(at: run.tick()))
        #expect(try run.call(start: true).last?.event == .stop(.errorShare, .errors(2, calls: 21)))
    }
}

@Suite struct RuleEightTests {
    @Test func oneGiBIsEnough() throws {
        var run = RunDriver()
        try run.call(readings: readings(memory: 1_073_741_824), start: true)
        #expect(run.state.halt == nil && run.state.progress.trial == 1)
    }

    @Test func oneByteLessStopsWithoutTheCall() throws {
        var run = RunDriver()
        let step = run.next(readings(memory: 1_073_741_823), start: true)
        #expect(step == .halted(Halt(rule: .memory, reading: .availableMemory(1_073_741_823), pause: false)))
        #expect(run.state.inFlight == nil && run.state.progress.trial == 0)
        #expect(names(run.log) == ["stop"])
        // Start is refused until the owner confirms.
        #expect(halted(run.next(start: true)) != nil && run.replayed.halt == run.state.halt)
        #expect(names(run.state.confirm(at: run.tick())) == ["confirm"])
        #expect(run.next(start: true) == .call(CallPlan.trial[0]))
    }
}

@Suite struct RuleNineTests {
    /// A call interrupted when the app leaves the foreground: counted then, no record, called again after Start.
    private func interrupt(_ run: inout RunDriver, start: Bool = false) throws {
        guard case .call(let call) = run.next(start: start) else {
            Issue.record("expected a call")
            return
        }
        run.append(run.state.leftForeground(at: run.tick()))
        let (write, events) = run.state.callReturned(active: false, at: run.tick())
        #expect(!write && events.isEmpty && run.state.inFlight == nil)
        #expect(run.state.records[call.path] == nil)
    }

    @Test func theFourthInterruptionPausesAndEachAfterIt() throws {
        var run = RunDriver()
        try interrupt(&run, start: true)
        try run.call(start: true)
        try interrupt(&run)
        try run.trial()  // 11 more calls: the interrupted one is made again first
        try interrupt(&run, start: false)
        #expect(run.state.halt == nil && run.state.interruptions == 3)
        #expect(run.next() == .idle)  // after the app left the foreground the calls wait for Start
        try interrupt(&run, start: true)
        #expect(run.state.halt == Halt(rule: .interruptions, reading: .interrupted(4, processEnd: false), pause: true))
        run.append(run.state.confirm(at: run.tick()))
        try run.call(start: true)
        try interrupt(&run)
        #expect(run.state.halt?.reading == .interrupted(5, processEnd: false))
        #expect(names(run.log).filter { $0 == "interrupted" }.count == 5 && run.replayed.interruptions == 5)
    }

    @Test func aCallThatReturnsWhileTheAppIsNotActiveIsCountedOnce() throws {
        var run = RunDriver()
        guard case .call(let call) = run.next(start: true) else { return }
        let (write, events) = run.state.callReturned(active: false, at: run.tick())
        #expect(!write && events.map(\.event) == [.interrupted(.leftForeground, phase: .trial, dish: call.dish.id)])
        #expect(run.state.interruptions == 1)
    }

    /// The app left the foreground and came back before the call returned: the call is still interrupted.
    @Test func aCallInterruptedAndBackInTheForegroundWritesNoRecord() throws {
        var run = RunDriver()
        #expect(run.next(start: true) == .call(CallPlan.trial[0]))
        #expect(run.state.leftForeground(at: run.tick()).count == 1)
        #expect(run.state.leftForeground(at: run.tick()).isEmpty)
        let (write, events) = run.state.callReturned(active: true, at: run.tick())
        #expect(!write && events.isEmpty && run.state.interruptions == 1)
    }

    /// The call returned while the app was active, and the app left the foreground before its record was written:
    /// not interrupted, the record is written, and the calls wait for Start.
    @Test func leavingTheForegroundBetweenTheReturnAndTheRecordInterruptsNothing() throws {
        var run = RunDriver()
        guard case .call(let call) = run.next(start: true) else {
            Issue.record("expected a call")
            return
        }
        let (write, returned) = run.state.callReturned(active: true, at: run.tick())
        #expect(write && returned.isEmpty)
        run.append(run.state.leftForeground(at: run.tick()))
        #expect(run.log.isEmpty && run.state.interruptions == 0)
        run.append(run.state.recorded(try record(call), sha256: "digest", at: run.tick()))
        #expect(names(run.log) == ["record"] && run.state.records[call.path] != nil)
        #expect(run.next() == .idle && run.replayed.interruptions == 0)
        #expect(run.next(start: true) == .call(CallPlan.trial[1]))
    }

    @Test func aProcessEndInTheForegroundPausesAtOnce() throws {
        var run = RunDriver()
        try run.trial()
        guard case .call(let call) = run.next() else { return }
        var relaunched = run.replayed
        let events = relaunched.launch(marker: InFlight(call, at: run.clock), at: run.tick())
        #expect(events.map(\.event) == [
            .interrupted(.processEnd, phase: .run, dish: call.dish.id),
            .pause(.interruptions, .interrupted(1, processEnd: true)),
        ])
        #expect(relaunched.beforeCall(readings(), at: run.tick(), start: true).0 == .halted(relaunched.halt!))
    }
}

@Suite struct InFlightTests {
    @Test func theFourCasesOfAMarkerAtLaunch() {
        let call = CallPlan.run[0]
        let marker = InFlight(call, at: Date())
        #expect(InFlight.found(nil, recorded: []) == .none)
        #expect(InFlight.found(marker, recorded: [call.path]) == .recorded)
        #expect(InFlight.found(marker.marked(), recorded: []) == .counted)
        #expect(InFlight.found(marker, recorded: ["raw/dish_1557862345.json"]) == .processEnd)
    }

    /// The trial's second call of its first dish while the first call's record exists.
    @Test func theMarkerTellsTheTrialsTwoCallsOfOneDishApart() {
        let marker = InFlight(CallPlan.trial[10], at: Date())
        #expect(marker.dishID == CallPlan.trial[0].dish.id)
        #expect(InFlight.found(marker, recorded: [CallPlan.trial[0].path]) == .processEnd)
    }

    @Test func onlyAProcessEndIsCountedAtLaunch() throws {
        for (marker, events) in [(nil, 0), (InFlight(CallPlan.trial[0], at: Date()).marked(), 0)] as [(InFlight?, Int)] {
            var state = RunState(log: [], records: [:])
            #expect(state.launch(marker: marker, at: Date()).count == events && state.interruptions == 0)
        }
        var state = RunState(log: [], records: [CallPlan.trial[0].path: try record(CallPlan.trial[0])])
        #expect(state.launch(marker: InFlight(CallPlan.trial[0], at: Date()), at: Date()).isEmpty)
    }

    @Test func theMarkerIsStoredAndRemoved() throws {
        let folder = RunFolder(root: FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString))
        #expect(try folder.marker() == nil)
        let marker = InFlight(CallPlan.trial[10], at: Date(timeIntervalSince1970: 1_796_289_869))
        try folder.write(marker: marker)
        #expect(try folder.marker() == marker)
        try folder.write(marker: marker.marked())
        #expect(try folder.marker()?.leftForeground == true)
        try folder.removeMarker()
        #expect(try folder.marker() == nil)
        let text = String(decoding: try PhoneRecord.encoded(marker), as: UTF8.self)
        #expect(text == #"{"dish_id":"dish_1556575327","key":"dish_1556575327-2","left_foreground":false,"#
            + #""phase":"trial","utc":"2026-12-03T09:24:29+00:00"}"#)
    }
}

@Suite struct RuleTenTests {
    @Test func aSeriousThermalStateDoesNotHold() throws {
        var run = RunDriver()
        try run.call(readings: readings(thermal: .serious), start: true)
        #expect(run.log.allSatisfy { if case .wait = $0.event { false } else { true } })
    }

    /// No call while critical, read again every 60 seconds; the wait is recorded with its length and is not a
    /// stop or a pause.
    @Test func criticalWaitsAndRecordsTheWait() throws {
        var run = RunDriver()
        let first = run.next(readings(thermal: .critical), start: true)
        #expect(first == .held(.heat(since: run.clock)) && run.state.inFlight == nil)
        run.clock += 59
        #expect(run.next(readings(thermal: .critical)) == first)
        run.clock += 59
        #expect(run.next(readings(thermal: .fair)) == .call(CallPlan.trial[0]))
        #expect(run.log.map(\.event) == [.wait(.heat, seconds: 120, .thermal(.critical))])
        #expect(run.state.halt == nil)
    }
}

@Suite struct RuleElevenTests {
    @Test func thirtyPercentIsEnough() throws {
        var run = RunDriver()
        try run.call(readings: readings(battery: 0.30), start: true)
        try run.call(readings: readings(battery: 0.29, charging: true))
        #expect(run.state.progress.trial == 2 && run.log.count == 2)
    }

    /// Below 30% and not charging: no call until Start is pressed with the phone charging or at 30% or above.
    @Test func belowThirtyPercentHoldsUntilStart() throws {
        var run = RunDriver()
        try run.call(start: true)
        let held = run.next(readings(battery: 0.29))
        #expect(held == .held(.battery(since: run.clock, level: 0.29)))
        #expect(run.next(readings(battery: 0.9, charging: true)) == held)  // not Start
        #expect(run.next(readings(battery: 0.29), start: true) == held)
        run.clock += 100
        #expect(run.next(readings(battery: 0.29, charging: true), start: true) == .call(CallPlan.trial[1]))
        #expect(run.log.last?.event == .wait(.battery, seconds: 103, .battery(level: 0.29, charging: false)))
        #expect(run.state.halt == nil)
    }

    /// Held for the battery, Start pressed while the thermal state is critical: once rule 10 lets go, the battery
    /// hold stands until Start again, whatever the battery reads.
    @Test func aBatteryHoldOutlastsAHeatWait() throws {
        var run = RunDriver()
        try run.call(start: true)
        _ = run.next(readings(battery: 0.29))
        #expect(run.next(readings(thermal: .critical, battery: 0.29), start: true) == .held(.heat(since: run.clock)))
        guard case .held(.battery) = run.next(readings(battery: 0.9, charging: true)) else {
            Issue.record("expected the battery hold")
            return
        }
        #expect(run.next(readings(battery: 0.9, charging: true), start: true) == .call(CallPlan.trial[1]))
        #expect(names(run.log).suffix(2) == ["wait", "wait"])
    }

    /// Ruling 25: an unknown level (-1, battery monitoring off) is not below 30%. The call is made, and the run file
    /// records the reading before it.
    @Test func anUnknownLevelDoesNotHoldAndIsRecorded() throws {
        var run = RunDriver()
        #expect(run.next(readings(battery: -1), start: true) == .call(CallPlan.trial[0]))
        #expect(run.log.map(\.event) == [.batteryUnknown(.battery(level: -1, charging: false))])
        try run.finish()
        try run.call(readings: readings(battery: -1, charging: true))
        #expect(names(run.log) == ["battery_unknown", "record", "battery_unknown", "record"])
        #expect(run.state.halt == nil && run.state.progress.trial == 2)
    }
}

@Suite struct PauseAndEndTests {
    /// Pause takes effect after the call in flight has written its record, writes no marker and is not a pause.
    @Test func pauseWaitsForTheRecordAndStartGoesOn() throws {
        var run = RunDriver()
        #expect(run.next(start: true) == .call(CallPlan.trial[0]))
        #expect(run.state.pressPause(at: run.tick()).isEmpty && run.state.pausing)
        #expect(names(try run.finish()) == ["record"])
        #expect(run.next() == .idle && run.state.halt == nil && !run.state.pausing)
        #expect(run.state.endByOwner(at: run.tick()).isEmpty)  // it cannot end the run
        #expect(run.next(start: true) == .call(CallPlan.trial[1]))
    }

    @Test func theOwnerEndsTheRunOnlyAfterAStopOrAPause() throws {
        var run = RunDriver()
        try run.trial()
        #expect(run.state.endByOwner(at: run.tick()).isEmpty)
        _ = run.next(readings(memory: 0))
        run.append(run.state.endByOwner(at: run.tick()))
        #expect(run.state.end == .owner && run.state.exportable && run.next(start: true) == .ended(.owner))
        #expect(run.replayed.end == .owner && run.replayed.halt == nil)
    }
}

@Suite struct NotRunTests {
    private let wrong = LoadLines(
        placement: ["load_tensors: offloaded 33/33 layers to GPU", "mtmd_backends: using CPU backend"],
        flashAttention: [], graphSplits: [])

    @Test func aWrongPlacementBeforeTheFirstSampleCallStopsTheCell() throws {
        var run = RunDriver()
        try run.trial()
        let events = run.state.loaded(seconds: 12, lines: wrong, at: run.tick())
        #expect(names(events) == ["load", "not_run"])
        run.append(events)
        #expect(run.next(start: true) == .notRun(run.state.notRun!) && run.state.exportable)
        #expect(run.replayed.notRun == run.state.notRun)
    }

    @Test func aWrongPlacementAfterASampleCallIsOnlyReported() throws {
        var run = RunDriver()
        try run.trial()
        try run.call()
        #expect(names(run.state.loaded(seconds: 12, lines: wrong, at: run.tick())) == ["load"])
        #expect(run.next(start: true) == .call(CallPlan.run[1]))
    }

    /// A call on a sample dish that was interrupted was made all the same.
    @Test func anInterruptedSampleCallCountsAsMade() throws {
        var run = RunDriver()
        try run.trial()
        _ = run.next()
        run.append(run.state.leftForeground(at: run.tick()))
        _ = run.state.callReturned(active: false, at: run.tick())
        var replayed = run.replayed
        #expect(names(replayed.loaded(seconds: 12, lines: wrong, at: run.tick())) == ["load"])
    }

    @Test func theRunnersMetalPlacementGoesOn() throws {
        var run = RunDriver()
        let lines = Placement.lines(
            log: (0..<33).map { "load_tensors: layer \($0) assigned to device MTL0, is_swa = 0" }
                .joined(separator: "\n") + "\nload_tensors: offloaded 33/33 layers to GPU\nmtmd_backends: using MTL0 backend")
        #expect(names(run.state.loaded(seconds: 40, lines: lines, at: run.tick())) == ["load"])
    }
}
