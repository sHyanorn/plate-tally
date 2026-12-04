import Foundation

/// Every text of the measurement app's screen, each in one place (m56-strings-1.md, 34 strings, as proposed to
/// the owner). Until the run has ended the screen shows only the progress count and, while a rule holds or stops
/// the calls, that rule and its reading (amendment 4, Stop rules): no status, no count per status, no K and
/// nothing from the replies. Numbers are formatted without the phone's locale.
public enum ScreenText {
    // 1 to 8: the app's name, buttons and the confirmation.
    public static let appName = "PT Measure"
    public static let start = "Start"
    public static let pause = "Pause"
    public static let export = "Export"
    public static let continueRun = "Continue"
    public static let endRun = "End run"
    public static let cancel = "Cancel"
    public static let endRunQuestion = "End the run? No further call will be made."

    // 9 to 13: before the calls.
    public static let waitingForWiFi = "Waiting for Wi-Fi"

    public static func downloadingModel(bytes: Int) -> String {
        let total = Cell.model.bytes + Cell.imageEncoder.bytes
        return "Downloading model files: \(decimal(Double(bytes) / 1e9, 2)) of \(decimal(Double(total) / 1e9, 2)) GB"
    }

    public static func downloadingImages(_ done: Int) -> String {
        "Downloading images: \(done) of \(Dishes.trial.count + Dishes.sample.count)"
    }

    public static let checkingModel = "Checking model files"
    public static let loading = "Loading the model"

    // 14 to 18: progress and the end.
    public static func progress(_ state: RunState) -> String {
        let (trial, run) = state.progress
        return trial < CallPlan.trial.count ? "Trial: \(trial) of \(CallPlan.trial.count)"
            : "Run: \(run) of \(CallPlan.run.count)"
    }

    public static let pausing = "Pausing after this call"

    public static func ended(_ state: RunState) -> String { "Run ended: \(state.progress.run) of \(CallPlan.run.count)" }

    public static func notRun(problems: String) -> String { "Not run: \(placement(problems: problems))" }

    // 19 to 26: the rules.
    public static func halt(_ halt: Halt) -> String {
        switch (halt.rule, halt.reading) {
        case (.errorShare, .errors(let errors, let calls)):
            return "Stopped by rule 3: \(errors) errors in \(calls) calls, above 5%"
        case (.time, .meanSeconds(let mean)):
            return "Paused by rule 7: the first 20 calls took \(above(mean)) s on average, above 60 s"
        case (.memory, .availableMemory(let bytes)):
            return "Stopped by rule 8: \(below(Double(bytes) / 1_073_741_824)) GiB of memory available, below 1 GiB"
        case (.interruptions, .interrupted(_, processEnd: true)):
            return "Paused by rule 9: the app ended during a call"
        case (.interruptions, .interrupted(let count, processEnd: false)):
            return "Paused by rule 9: \(count) interrupted calls"
        case (.trialTime, .meanSeconds(let mean)):
            return "Stopped after the trial: \(above(mean)) s per call on average, above 60 s"
        default:
            preconditionFailure("rule \(halt.rule.rawValue) with the reading \(halt.reading)")
        }
    }

    public static func hold(_ hold: Hold) -> String {
        switch hold {
        case .heat: return "Waiting (rule 10): thermal state critical"
        case .battery(_, let level):
            return "Battery \(RunState.batteryPercent(level))% and not charging (rule 11). Press Start when it charges."
        }
    }

    // 27 to 34: errors, each saying what was expected and what was seen.
    public static func downloadFailed(file: String, status: String) -> String {
        "Download failed: expected HTTP 200 for \(file), saw \(status)"
    }

    public static func wrongFile(file: String, expected: String, saw: String) -> String {
        "Wrong file: expected SHA-256 \(expected.prefix(8))… for \(file), saw \(saw.prefix(8))…"
    }

    public static func notEnoughSpace(expected: Int, saw: Int) -> String {
        "Not enough free space: expected at least \(decimal(Double(expected) / 1e9, 2)) GB, "
            + "saw \(decimal(Double(saw) / 1e9, 2)) GB"
    }

    public static func modelDidNotLoad(_ error: String) -> String {
        "The model did not load: expected a loaded model, saw \(error)"
    }

    public static func placement(problems: String) -> String {
        "Placement: expected 33 of 33 layers and the image encoder on the GPU, saw \(problems)"
    }

    public static func recordsLost(_ loss: Loss) -> String {
        "Records lost: expected \(loss.expected) records and the run file, saw \(loss.saw) records and "
            + (loss.runFile ? "the run file" : "no run file")
    }

    public static let noBuildInformation = "No build information: expected BuildInfo.json in the app, saw none"

    public static func filesUnreadable(_ error: PhoneRunError) -> String {
        "Files unreadable: expected readable measurement files, saw \(error.saw)"
    }

    private static func decimal(_ value: Double, _ places: Int) -> String {
        String(format: "%.\(places)f", value)
    }

    /// A reading that fired a rule for being above a limit, rounded up, so the screen never shows the limit.
    /// The 1e-9 keeps a mean that is a tenth in decimal but a little above it in binary from going up: 19 calls
    /// of 64.046 s and one of 69.126 s average 64.30000000000001.
    private static func above(_ seconds: Double) -> String { decimal((seconds * 10 - 1e-9).rounded(.up) / 10, 1) }

    /// A reading below a limit, rounded down.
    private static func below(_ value: Double) -> String { decimal((value * 100).rounded(.down) / 100, 2) }
}
