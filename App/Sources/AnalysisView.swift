import Core
import Cost
import Estimation
import SwiftUI
import Tally
import UIKit

/// One analysis: the photo with a field for what the dish is, the spinner once the user starts the model, and
/// the error with its reason code when the reply cannot be used. No call leaves before the tap on Analyze
/// (R29). A good reply goes to `onResult` (R6, R7, R17).
struct AnalysisView: View {
    let model: AppModel
    let source: PhotoSource
    let onResult: (_ photo: Photo, _ meal: Meal, _ cost: Money?) -> Void
    let onClose: () -> Void

    private enum Phase {
        case preparing
        case ready
        case running
        case failed(Problem, cost: Money?)
    }

    @State private var photo: Photo?
    @State private var phase = Phase.preparing
    @State private var attempts = Attempts()
    @State private var photoProblem: Problem?
    /// What the user typed about the dish. It lives with this screen and goes into the request only (R29).
    @State private var dish = ""
    /// True while the keyboard composes a character in the field, such as pinyin on its way to Chinese.
    @State private var composing = false
    @FocusState private var dishFocused: Bool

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
            case .preparing:
                ProgressView()
            case .ready:
                start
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
                if isFailed {
                    Button("Close", systemImage: "xmark", action: onClose)
                } else {
                    Button("Cancel", systemImage: "xmark", action: onClose)
                }
            }
        }
        // A new attempt cancels the old task, and closing the screen cancels the request (R7).
        .task(id: attempts.count) { await run() }
        // A photo that cannot be used ends the flow: closing the alert closes the cover.
        .problemAlert(
            "Could not use the photo",
            Binding(main: { photoProblem }, set: { if $0 == nil { onClose() } }))
    }

    private var isFailed: Bool {
        if case .failed = phase { return true }
        return false
    }

    /// The stop before the call: the field can stay empty, and the button starts the one request.
    private var start: some View {
        VStack(spacing: 16) {
            InputCard(label: "Dish name (optional)", focused: dishFocused) {
                TextField("", text: $dish)
                    .textRole(.inputText)
                    .focused($dishFocused)
                    .submitLabel(.done)
                    .tint(Palette.moss)
                    .accessibilityIdentifier("dish-name")
                    // The field under the text says after each change whether a composition is under way.
                    // Which of this and the change of the text comes first is not fixed, so both cut.
                    .onReceive(
                        NotificationCenter.default.publisher(for: UITextField.textDidChangeNotification)
                    ) { change in
                        composing = (change.object as? UITextField)?.markedTextRange != nil
                        clipDish()
                    }
                    .onChange(of: dish) { clipDish() }
            }
            Button {
                dishFocused = false
                phase = .running
                attempts.start()
            } label: {
                Text("Analyze").frame(maxWidth: .infinity)
            }
            .buttonStyle(PillButtonStyle())
            .accessibilityIdentifier("analyze")
        }
    }

    /// The field stops at the limit of the request, so the user sees what will be sent. The cut waits for the
    /// end of a composition: a cut in the middle of one could break it.
    private func clipDish() {
        guard !composing else { return }
        let clipped = DishHint.clipped(dish)
        if clipped != dish { dish = clipped }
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
                attempts.start()
            }
            .buttonStyle(PillButtonStyle())
            .padding(.top, 8)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func prepare() async {
        switch await source.photo() {
        case .success(let prepared):
            photo = prepared
            phase = .ready
        case .failure(let problem):
            // A closed screen cancels a library load, which is no problem to show.
            if !Task.isCancelled { photoProblem = problem }
        }
    }

    private func run() async {
        guard let photo else {
            await prepare()
            return
        }
        // The task also starts when the screen comes back into view. Only a tap on Analyze or on Try again
        // sets the phase, so no call leaves without one.
        guard case .running = phase, !Task.isCancelled else { return }
        // A screen that left while its call was under way cancelled that call. When it comes back, this run
        // is for the same tap, which has sent its request, and a second request would be a retry that nobody
        // asked for (R7). Nothing is sent, and the screen shows the stop before the call, where a tap sends.
        guard attempts.claim() else {
            phase = .ready
            return
        }
        // Try again sends the same description: the field is not on the screen then.
        let hint = DishHint(dish)
        // The time keeps a call that is under way when the app leaves the foreground, so its reply and its
        // count are not lost.
        let outcome = await BackgroundTime.around { await model.analyze(photo.jpeg, hint: hint) }
        guard !Task.isCancelled else { return }
        switch outcome.items {
        case .success(let items):
            onResult(photo, model.draft(items: items), outcome.call?.cost)
        case .failure(let problem):
            phase = .failed(problem, cost: outcome.call?.cost)
        }
    }
}
