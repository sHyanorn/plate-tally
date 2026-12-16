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
    /// Whether the field has the keyboard, for the outline of its card.
    @State private var dishFocused = false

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
                DishField(text: $dish, focused: $dishFocused)
            }
            Button {
                // The typing ends first: a character that the keyboard is composing is chosen, and the field
                // cuts and hands over its last text before the request reads it.
                UIApplication.shared.sendAction(
                    #selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
                phase = .running
                attempts.start()
            } label: {
                Text("Analyze").frame(maxWidth: .infinity)
            }
            .buttonStyle(PillButtonStyle())
            .accessibilityIdentifier("analyze")
        }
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
            // A new call that the limit or a missing key refuses would fail before it leaves and replace the code
            // and the cost above, so the screen says why instead of offering it (R19, R20).
            if model.analysisRefusal == nil {
                Button("Try again") {
                    phase = .running
                    attempts.start()
                }
                .buttonStyle(PillButtonStyle())
                .padding(.top, 8)
            } else {
                // The texts of the alert that the day shows for the same refusal.
                VStack(alignment: .leading, spacing: 2) {
                    Label(
                        LocalizedStringKey(model.hasKey ? "Daily limit reached" : "No API key"),
                        systemImage: "exclamationmark.circle")
                    if model.hasKey {
                        Text("\(model.callLog.count(on: model.today)) of \(model.settings.dailyCallLimit)")
                            .foregroundStyle(Palette.ink2)
                    }
                }
                .textRole(.label)
                .padding(.top, 8)
            }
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
        // A screen that leaves cancels this task, and the task runs again when the screen comes back. When an
        // earlier run claimed the tap, it sent the request or was cancelled just before, and a request now
        // could be a second one for the same tap, a retry that nobody asked for (R7). Nothing is sent then,
        // and the screen shows the stop before the call, where a tap sends.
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
            // The meal is at the time the call started, not when its reply came back, which can be the next day.
            // A reply with items is always billed, so its call is there; the clock is only a fallback.
            onResult(photo, model.draft(items: items, at: outcome.call?.at ?? model.now), outcome.call?.cost)
        case .failure(let problem):
            phase = .failed(problem, cost: outcome.call?.cost)
        }
    }
}

/// The field for the dish name. It stops at the limit of the request, so the user sees what will be sent (R29,
/// D039, D040). The field cuts its own text on each change, before the text reaches the screen's state. A SwiftUI
/// text field took the cut through the state: the cut could set the state back to the text that the field had
/// shown last, SwiftUI then saw no change and left the field as it was, and keys typed fast past the limit
/// stayed on the screen.
private struct DishField: UIViewRepresentable {
    @Binding var text: String
    @Binding var focused: Bool

    func makeUIView(context: Context) -> UITextField {
        let field = UITextField()
        field.delegate = context.coordinator
        field.addTarget(context.coordinator, action: #selector(Coordinator.edited(_:)), for: .editingChanged)
        // The text role of an input text (Theme): rounded, black, scaled as the title 2 style is.
        let plain = UIFont.systemFont(ofSize: TextRole.inputText.size, weight: .black)
        let rounded = plain.fontDescriptor.withDesign(.rounded).map { UIFont(descriptor: $0, size: 0) } ?? plain
        field.font = UIFontMetrics(forTextStyle: .title2).scaledFont(for: rounded)
        field.adjustsFontForContentSizeCategory = true
        field.returnKeyType = .done
        field.accessibilityIdentifier = "dish-name"
        return field
    }

    func updateUIView(_ field: UITextField, context: Context) {
        context.coordinator.parent = self
        // The colours of the design as the screen resolves them, so the scheme that a test sets reaches them.
        // Each is set only when it changes: setting it restyles the whole text, a part being composed too.
        let ink = UIColor(cgColor: Palette.ink.resolve(in: context.environment).cgColor)
        let moss = UIColor(cgColor: Palette.moss.resolve(in: context.environment).cgColor)
        if field.textColor != ink { field.textColor = ink }
        if field.tintColor != moss { field.tintColor = moss }
        if field.text != text { field.text = text }
    }

    /// The width that the card offers and the height of one line of the font.
    func sizeThatFits(_ proposal: ProposedViewSize, uiView field: UITextField, context: Context) -> CGSize? {
        let width = proposal.width.flatMap { $0.isFinite ? $0 : nil } ?? field.intrinsicContentSize.width
        return CGSize(width: width, height: field.intrinsicContentSize.height)
    }

    func makeCoordinator() -> Coordinator { Coordinator(parent: self) }

    @MainActor
    final class Coordinator: NSObject, UITextFieldDelegate {
        var parent: DishField

        init(parent: DishField) { self.parent = parent }

        @objc func edited(_ field: UITextField) { cut(field) }

        func textFieldDidBeginEditing(_ field: UITextField) {
            if !parent.focused { parent.focused = true }
        }

        /// The end of the typing commits a character being composed, so the cut that waited for it comes now.
        func textFieldDidEndEditing(_ field: UITextField) {
            cut(field)
            if parent.focused { parent.focused = false }
        }

        func textFieldShouldReturn(_ field: UITextField) -> Bool {
            field.resignFirstResponder()
            return true
        }

        /// Cuts the text at the limit and hands it to the screen. Text that the keyboard still composes, such as
        /// pinyin before a character is chosen, is marked: a cut would break it, so it is not counted, and the
        /// cut comes with the change that commits it. Text before and after it is counted at once.
        private func cut(_ field: UITextField) {
            let shown = field.text ?? ""
            var settled = shown
            if let marked = field.markedTextRange {
                let start = field.offset(from: field.beginningOfDocument, to: marked.start)
                let length = field.offset(from: marked.start, to: marked.end)
                settled = (shown as NSString).replacingCharacters(
                    in: NSRange(location: start, length: length), with: "")
            }
            let kept = DishHint.clipped(settled)
            // Setting the text ends a composition, so it happens only when the settled text is over the limit.
            if kept != settled { field.text = kept }
            let handed = field.text ?? ""
            if parent.text != handed { parent.text = handed }
        }
    }
}
