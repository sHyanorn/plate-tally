import Testing
import UIKit

@testable import PlateTally

/// The time is begun and ended by the test, so no background task of the system is involved.
@MainActor @Suite struct BackgroundTimeTests {
    @MainActor private final class System {
        var expire: (@MainActor @Sendable () -> Void)?
        var ended: [UIBackgroundTaskIdentifier] = []
        var granted = UIBackgroundTaskIdentifier(rawValue: 7)

        func begin(_ onExpiry: @escaping @MainActor @Sendable () -> Void) -> UIBackgroundTaskIdentifier {
            expire = onExpiry
            return granted
        }
    }

    /// A reply, an error and a cancel all return from the call, and each gives the time back once.
    @Test func theTimeIsHeldDuringTheCallAndGivenBackOnceAfterIt() async {
        let system = System()
        let value = await BackgroundTime.around(begin: { system.begin($0) }, end: { system.ended.append($0) }) {
            #expect(system.expire != nil)
            #expect(system.ended.isEmpty)
            return 42
        }
        #expect(value == 42)
        #expect(system.ended == [UIBackgroundTaskIdentifier(rawValue: 7)])
    }

    /// The system ends the app that keeps a task past its time, so the time goes back when it says so, and not
    /// a second time when the call returns.
    @Test func timeThatRunsOutIsGivenBackThenAndNotAgain() async {
        let system = System()
        _ = await BackgroundTime.around(begin: { system.begin($0) }, end: { system.ended.append($0) }) {
            system.expire?()
            #expect(system.ended == [UIBackgroundTaskIdentifier(rawValue: 7)])
        }
        #expect(system.ended == [UIBackgroundTaskIdentifier(rawValue: 7)])
    }

    @Test func timeThatIsNotGrantedIsNotGivenBack() async {
        let system = System()
        system.granted = .invalid
        _ = await BackgroundTime.around(begin: { system.begin($0) }, end: { system.ended.append($0) }) {}
        #expect(system.ended.isEmpty)
    }
}
