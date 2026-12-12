import Testing

@testable import Tally

/// One tap, one request at most (R7, R29).
@Suite struct AttemptsTests {
    @Test func nothingIsClaimedBeforeTheFirstTap() {
        var attempts = Attempts()
        #expect(attempts.count == 0)
        let claimed = attempts.claim()
        #expect(!claimed)
    }

    /// The screen's task runs again for the same tap when the screen comes back into view.
    @Test func aTapIsClaimedOnce() {
        var attempts = Attempts()
        attempts.start()
        #expect(attempts.count == 1)
        let first = attempts.claim()
        let second = attempts.claim()
        let third = attempts.claim()
        #expect(first)
        #expect(!second)
        #expect(!third)
        #expect(attempts.count == 1)
    }

    @Test func theNextTapIsClaimedAgain() {
        var attempts = Attempts()
        attempts.start()
        let first = attempts.claim()
        attempts.start()
        #expect(attempts.count == 2)
        let second = attempts.claim()
        let third = attempts.claim()
        #expect(first)
        #expect(second)
        #expect(!third)
    }

    /// Two taps before a run are one request, for the newer tap.
    @Test func twoTapsBeforeARunAreClaimedOnce() {
        var attempts = Attempts()
        attempts.start()
        attempts.start()
        #expect(attempts.count == 2)
        let first = attempts.claim()
        let second = attempts.claim()
        #expect(first)
        #expect(!second)
    }
}
