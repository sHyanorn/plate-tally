import UIKit

/// Time that the system grants to finish a model call after the app leaves the foreground. Without it the system
/// suspends the app soon after, and a Kimi call took 29.2 s on average in the evaluation (D032): the reply would
/// be lost, and a call the provider may have billed would go unlogged. Nothing is retried (R7).
@MainActor
final class BackgroundTime {
    private var id = UIBackgroundTaskIdentifier.invalid
    private var expired = false
    private let end: @MainActor (UIBackgroundTaskIdentifier) -> Void

    private init(end: @escaping @MainActor (UIBackgroundTaskIdentifier) -> Void) {
        self.end = end
    }

    /// Runs the body with the time held. The time goes back once, when the body returns or when the system
    /// says it runs out, whichever comes first; a body that returns by a reply, an error or a cancel ends it
    /// alike. `begin` and `end` are the application's, or a test's.
    static func around<Value>(
        begin: @MainActor (_ onExpiry: @escaping @MainActor @Sendable () -> Void) -> UIBackgroundTaskIdentifier = {
            UIApplication.shared.beginBackgroundTask(withName: "Analysis", expirationHandler: $0)
        },
        end: @escaping @MainActor (UIBackgroundTaskIdentifier) -> Void = { UIApplication.shared.endBackgroundTask($0) },
        _ body: @MainActor () async -> Value
    ) async -> Value {
        let time = BackgroundTime(end: end)
        time.id = begin { time.expire() }
        // An expiry before `begin` returned found no task to end.
        if time.expired { time.finish() }
        defer { time.finish() }
        return await body()
    }

    private func expire() {
        expired = true
        finish()
    }

    /// The system kills an app that leaves a task unended, and an ended task must not be ended again.
    private func finish() {
        guard id != .invalid else { return }
        end(id)
        id = .invalid
    }
}
