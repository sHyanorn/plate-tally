/// The attempts of one analysis screen: one tap, one request at most (R7, R29). The screen's task runs again
/// when the screen comes back into view, and that run can be for a tap that an earlier run claimed.
public struct Attempts: Equatable, Sendable {
    /// The taps on Analyze and on Try again so far. The screen's task restarts when the count changes.
    public private(set) var count = 0
    /// The count of the taps at the last claim.
    private var claimed = 0

    public init() {}

    /// A tap on Analyze or on Try again.
    public mutating func start() { count += 1 }

    /// True for the first run after a tap, and false until the next tap. The caller sends its request only on
    /// true. The claim is recorded before the request leaves, so a run that stops in between sends nothing and
    /// a later run for the same tap sends nothing either: one request at most, not exactly one.
    public mutating func claim() -> Bool {
        guard claimed < count else { return false }
        claimed = count
        return true
    }
}
