import PhoneRun
import SwiftUI

/// The measurement build of amendment 4 (docs/evaluation-amendments.md): it runs the phone cell on the author's
/// phone and exports its records. Every text of its screen comes from ScreenText.
@main
struct PhoneRunApp: App {
    private let buildInfo = Self.readBuildInfo()

    var body: some Scene {
        WindowGroup {
            PhoneRunView(buildInfo: buildInfo)
        }
    }

    /// BuildInfo.json, which the iOS workflow writes before it generates the project. A local build has none.
    private nonisolated static func readBuildInfo() -> BuildInfo? {
        guard let url = Bundle.main.url(forResource: "BuildInfo", withExtension: "json") else { return nil }
        do {
            return try JSONDecoder().decode(BuildInfo.self, from: Data(contentsOf: url))
        } catch {
            // The unit tests decode the same file in the same workflow run, so this is a defect of the workflow.
            fatalError("BuildInfo.json: expected the build information, saw \(error)")
        }
    }
}

struct PhoneRunView: View {
    let buildInfo: BuildInfo?

    var body: some View {
        VStack(spacing: 24) {
            if buildInfo == nil {
                Text(verbatim: ScreenText.noBuildInformation)
            } else {
                Text(verbatim: ScreenText.progress(RunState(log: [], records: [:])))
                Button(ScreenText.start) {}
                    .buttonStyle(.borderedProminent)
                    .disabled(true)
            }
        }
        .padding()
    }
}
