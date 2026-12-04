import PhoneRun
import SwiftUI

/// The run's screen: the progress count first, then what holds or stops the calls, then the buttons. Every text
/// comes from ScreenText (Runner.screen).
struct PhoneRunView: View {
    let runner: Runner
    @State private var confirmingEnd = false
    @State private var shared: SharedFile?

    var body: some View {
        let screen = runner.screen
        VStack(spacing: 32) {
            Spacer()
            VStack(spacing: 12) {
                ForEach(Array(screen.lines.enumerated()), id: \.offset) { index, line in
                    Text(verbatim: line)
                        .font(index == 0 ? .title2.weight(.semibold).monospacedDigit() : .body)
                        .foregroundStyle(index == 0 ? HierarchicalShapeStyle.primary : .secondary)
                        .multilineTextAlignment(.center)
                }
            }
            Spacer()
            VStack(spacing: 12) {
                ForEach(screen.actions, id: \.self) { button($0) }
            }
            .controlSize(.large)
        }
        .padding(24)
        .alert(ScreenText.endRunQuestion, isPresented: $confirmingEnd) {
            Button(ScreenText.endRun, role: .destructive) { runner.endRun() }
            Button(ScreenText.cancel, role: .cancel) {}
        }
        .sheet(item: $shared) { ShareSheet(url: $0.url) }
    }

    @ViewBuilder
    private func button(_ action: Action) -> some View {
        switch action {
        case .start:
            Button(ScreenText.start) { runner.start() }.buttonStyle(.borderedProminent)
        case .pause:
            Button(ScreenText.pause) { runner.pause() }.buttonStyle(.bordered)
        case .continueRun:
            Button(ScreenText.continueRun) { runner.continueRun() }.buttonStyle(.borderedProminent)
        case .endRun:
            Button(ScreenText.endRun, role: .destructive) { confirmingEnd = true }.buttonStyle(.bordered)
        case .export:
            Button(ScreenText.export) { export() }.buttonStyle(.borderedProminent)
        }
    }

    private func export() {
        guard let files = runner.exportFiles() else { return }
        do {
            shared = SharedFile(url: try Export.zip(files))
        } catch {
            runner.exportFailed(error)
        }
    }
}

private struct SharedFile: Identifiable {
    let url: URL
    var id: URL { url }
}
