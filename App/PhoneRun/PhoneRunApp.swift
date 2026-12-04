import PhoneRun
import SwiftUI

/// The measurement build of amendment 4 (docs/evaluation-amendments.md): it runs the phone cell on the author's
/// phone and exports its records. Every text of its screen comes from ScreenText.
@main
struct PhoneRunApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @State private var runner: Runner

    init() {
        // Rule 11 reads the battery; without monitoring UIDevice reports -1.
        UIDevice.current.isBatteryMonitoringEnabled = true
        let buildInfo = Self.readBuildInfo()
        let chatPrompt = Self.chatPrompt()
        #if DEBUG
        if let harness = PhoneRunHarness.runner(buildInfo: buildInfo, chatPrompt: chatPrompt) {
            harness.launch()
            _runner = State(initialValue: harness)
            return
        }
        #endif
        let root = Self.folder()
        let runner = Runner(
            root: root, buildInfo: buildInfo, chatPrompt: chatPrompt,
            effects: Effects(
                engine: LlamaEngine(logFile: Runner.downloads(in: root).appendingPathComponent("llama.log")),
                downloader: URLSessionDownloader(), readings: { Phone.readings() }, freeSpace: { Phone.freeSpace($0) },
                digest: { FileHash.sha256($0) },
                fileDigest: { url in try await Task.detached { try FileHash.sha256(of: url) }.value }))
        runner.launch()
        _runner = State(initialValue: runner)
    }

    var body: some Scene {
        WindowGroup {
            PhoneRunView(runner: runner)
        }
        .onChange(of: scenePhase, initial: true) { _, phase in
            switch phase {
            case .background:
                runner.leftForeground()
            case .active:
                runner.enteredForeground()
                // A lock of the screen would take the app out of the foreground and interrupt the call.
                UIApplication.shared.isIdleTimerDisabled = true
            case .inactive:
                runner.enteredForeground()
            @unknown default:
                runner.leftForeground()
            }
        }
    }

    /// BuildInfo.json, which the iOS workflow writes before it generates the project. A local build has none.
    private static func readBuildInfo() -> BuildInfo? {
        guard let url = Bundle.main.url(forResource: "BuildInfo", withExtension: "json") else { return nil }
        do {
            return try JSONDecoder().decode(BuildInfo.self, from: Data(contentsOf: url))
        } catch {
            // The unit tests decode the same file in the same workflow run, so this is a defect of the workflow.
            fatalError("BuildInfo.json: expected the build information, saw \(error)")
        }
    }

    /// App/LocalModel/Fixtures/prompt.txt, a resource of the target; the Runner checks its SHA-256 at launch.
    private static func chatPrompt() -> Data {
        do {
            return try Data(contentsOf: Bundle.main.url(forResource: "prompt", withExtension: "txt")!)
        } catch {
            fatalError("prompt.txt: expected the chat prompt in the app, saw \(error)")
        }
    }

    /// Application Support/PhoneRun, with its downloads (3.83 GB) kept out of the phone's backups.
    private static func folder() -> URL {
        do {
            let root = try FileManager.default.url(
                for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true
            ).appendingPathComponent("PhoneRun")
            var downloads = Runner.downloads(in: root)
            try FileManager.default.createDirectory(at: downloads, withIntermediateDirectories: true)
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try downloads.setResourceValues(values)
            return root
        } catch {
            fatalError("Application Support/PhoneRun: expected a folder outside the backups, saw \(error)")
        }
    }
}
