/// Whether a call belongs to the trial or to the run.
public enum Phase: String, Codable, Sendable {
    case trial
    case run
}

/// One call of the cell and the record it writes.
public struct Call: Equatable, Sendable {
    /// The record's file name without ".json": the dish id, or for the trial's second call of its first dish,
    /// the dish id and "-2" (eval/plate_eval/config.py TRIAL_REPEAT).
    public let key: String
    public let dish: Dish
    public let phase: Phase

    /// The record's path in the build's folder and in the export (eval/plate_eval/phone.py).
    public var path: String { "\(phase == .trial ? "trial" : "raw")/\(key).json" }
}

/// The calls of amendment 4 in their order: the trial, then the run.
public enum CallPlan {
    /// The 10 trial dishes, then the first one again: 11 calls.
    public static let trial: [Call] =
        Dishes.trial.map { Call(key: $0.id, dish: $0, phase: .trial) }
        + [Call(key: Dishes.trial[0].id + "-2", dish: Dishes.trial[0], phase: .trial)]

    /// The 300 dishes of eval/sample_ids.txt in its order.
    public static let run: [Call] = Dishes.sample.map { Call(key: $0.id, dish: $0, phase: .run) }

    /// The first call of the trial, then of the run, whose record is not among these paths. A dish with a
    /// record is never called again; one without is called when the run resumes.
    public static func next(recorded: some Collection<String>) -> Call? {
        let done = Set(recorded)
        return (trial + run).first { !done.contains($0.path) }
    }
}
