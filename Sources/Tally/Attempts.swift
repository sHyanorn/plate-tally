/// The attempts of one analysis screen: one tap, one request at most (R7, R29). The screen's task runs again
/// when the screen comes back into view, and that run is for a tap that has sent its request already.
public struct Attempts: Equatable, Sendable {
    /// The taps on Analyze and on Try again so far. The screen's task restarts when the count changes.
    public private(set) var count = 0
    /// The attempt that sent its request last.
    private var sent = 0

    public init() {}

    /// A tap on Analyze or on Try again.
    public mutating func start() { count += 1 }

    /// True once for each attempt, and never before the first tap.
    public mutating func claim() -> Bool {
        guard sent < count else { return false }
        sent = count
        return true
    }
}
