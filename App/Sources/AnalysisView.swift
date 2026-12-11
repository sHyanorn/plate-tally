import Core
import Cost
import SwiftUI
import Tally

/// One analysis: the spinner while the photo is prepared and the model works, with the photo once it is ready,
/// and the error with its reason code when the reply cannot be used. A good reply goes to `onResult` (R6, R7,
/// R17).
struct AnalysisView: View {
    let model: AppModel
    let source: PhotoSource
    let onResult: (_ photo: Photo, _ meal: Meal, _ cost: Money?) -> Void
    let onClose: () -> Void

    private enum Phase {
        case running
        case failed(Problem, cost: Money?)
    }

    @State private var photo: Photo?
    @State private var phase = Phase.running
    @State private var attempt = 0
    @State private var photoProblem: Problem?

    var body: some View {
        VStack(spacing: 24) {
            if let photo {
                Image(uiImage: photo.thumbnail)
                    .resizable()
                    .scaledToFit()
                    .frame(maxHeight: 240)
                    .clipShape(.rect(cornerRadius: Metrics.cardRadius))
                    .accessibilityLabel("Photo of the meal")
            }
            switch phase {
            case .running:
                ProgressView {
                    Text("Analyzing meal").textRole(.label)
                }
            case .failed(let problem, let cost):
                failure(problem, cost: cost)
            }
            Spacer()
        }
        .padding(Metrics.margin)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Palette.canvas)
        .foregroundStyle(Palette.ink)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) {
                if isRunning {
                    Button("Cancel", systemImage: "xmark", action: onClose)
                } else {
                    Button("Close", systemImage: "xmark", action: onClose)
                }
            }
        }
        // A new attempt cancels the old task, and closing the screen cancels the request (R7).
        .task(id: attempt) { await run() }
        // A photo that cannot be used ends the flow: closing the alert closes the cover.
        .problemAlert(
            "Could not use the photo",
            Binding(main: { photoProblem }, set: { if $0 == nil { onClose() } }))
    }

    private var isRunning: Bool {
        if case .running = phase { return true }
        return false
    }

    private func failure(_ problem: Problem, cost: Money?) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Analysis failed").textRole(.name)
            if let code = problem.code {
                Text(code).font(.caption.monospaced()).foregroundStyle(Palette.ink2)
            }
            Text(problem.message).textRole(.body)
            if let cost {
                Text("Billed \(money(cost))").textRole(.caption).foregroundStyle(Palette.ink2)
            }
            Button("Try again") {
                phase = .running
                attempt += 1
            }
            .buttonStyle(PillButtonStyle())
            .padding(.top, 8)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func run() async {
        if photo == nil {
            switch await source.photo() {
            case .success(let prepared):
                photo = prepared
            case .failure(let problem):
                // A closed screen cancels a library load, which is no problem to show.
                if !Task.isCancelled { photoProblem = problem }
                return
            }
        }
        // Closed while the photo was prepared: no call may leave.
        guard let photo, !Task.isCancelled else { return }
        // The time keeps a call that is under way when the app leaves the foreground, so its reply and its
        // count are not lost.
        let outcome = await BackgroundTime.around { await model.analyze(photo.jpeg) }
        guard !Task.isCancelled else { return }
        switch outcome.items {
        case .success(let items):
            onResult(photo, model.draft(items: items), outcome.call?.cost)
        case .failure(let problem):
            phase = .failed(problem, cost: outcome.call?.cost)
        }
    }
}
