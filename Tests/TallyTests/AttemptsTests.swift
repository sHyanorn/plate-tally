import Testing

@testable import Tally

/// One tap, one request at most (R7, R29).
@Suite struct AttemptsTests {
    @Test func nothingIsSentBeforeTheFirstTap() {
        var attempts = Attempts()
        #expect(attempts.count == 0)
        #expect(!attempts.claim())
    }

    /// The screen's task runs again for the same attempt when the screen comes back into view.
    @Test func anAttemptSendsOnce() {
        var attempts = Attempts()
        attempts.start()
        #expect(attempts.count == 1)
        #expect(attempts.claim())
        #expect(!attempts.claim())
        #expect(!attempts.claim())
        #expect(attempts.count == 1)
    }

    @Test func theNextTapSendsAgain() {
        var attempts = Attempts()
        attempts.start()
        #expect(attempts.claim())
        attempts.start()
        #expect(attempts.count == 2)
        #expect(attempts.claim())
        #expect(!attempts.claim())
    }
}
