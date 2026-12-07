import Core
import Estimation
import Foundation
import Tally

/// What the screens need: the state and the places of the keys.
struct Session {
    let model: AppModel
    let keys: Keys
}

/// The parts of the app that touch the system, put together.
@MainActor
enum AppEnvironment {
    static let keys: Keys = {
        guard let id = Bundle.main.bundleIdentifier else {
            fatalError("Info.plist key CFBundleIdentifier: expected a string, saw nil")
        }
        let service = "\(id).api-key"
        return Keys(
            anthropic: KeychainKeyStore(service: service, account: KeychainKeyStore.anthropicAccount),
            kimi: KeychainKeyStore(service: service, account: KeychainKeyStore.kimiAccount))
    }()

    /// The three files live in Application Support (D013). An unreadable one is an error and stays as it is.
    static func live() -> Result<Session, Problem> {
        let folder = URL.applicationSupportDirectory.appending(path: "PlateTally", directoryHint: .isDirectory)
        // The zone follows the system, as the date pickers and the formatters do.
        return model(folder: folder, keys: keys, clock: { Date() }, timeZone: .autoupdatingCurrent)
    }

    static func model(
        folder: URL, keys: Keys, clock: @escaping @MainActor () -> Date, timeZone: TimeZone,
        send: Transport? = nil
    ) -> Result<Session, Problem> {
        do throws(StoreError) {
            let model = try AppModel(
                ledgerFile: FileStore(url: folder.appending(path: "meals.json")),
                callFile: FileStore(url: folder.appending(path: "calls.json")),
                settingsFile: FileStore(url: folder.appending(path: "settings.json")),
                send: send ?? URLSessionTransport(keys: keys).transport,
                keyPresent: { (try? keys.store(for: $0).read()) != nil }, clock: clock, timeZone: timeZone)
            return .success(Session(model: model, keys: keys))
        } catch {
            return .failure(Problem(error))
        }
    }
}
