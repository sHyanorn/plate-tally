import Core
import Cost
import Ledger
import SwiftUI
import Tally
import UIKit

private struct ItemTarget: Identifiable {
    /// The index of the item, or nil for a new one.
    let index: Int?
    var id: Int { index ?? -1 }
}

/// The grams of one row as a field of their own (D051). A tap opens the number keys with the old value selected, so
/// the first digit replaces it. A UIKit field, because its selection can be set once the tap that focused it has
/// placed the caret.
private struct GramsField: UIViewRepresentable {
    let text: String
    let editing: Bool
    let spoken: String
    let id: String
    let onBegin: @MainActor () -> Void
    let onType: @MainActor (String) -> Void
    let onEnd: @MainActor () -> Void

    func makeUIView(context: Context) -> ChipField {
        let field = ChipField()
        field.delegate = context.coordinator
        field.addTarget(context.coordinator, action: #selector(Coordinator.edited(_:)), for: .editingChanged)
        // The text role of a name (Theme): rounded, heavy, scaled as the headline style is.
        field.font = .rounded(TextRole.name.size, weight: .heavy, style: .headline)
        field.adjustsFontForContentSizeCategory = true
        field.unit.font = field.font
        field.unit.adjustsFontForContentSizeCategory = true
        field.keyboardType = .decimalPad
        return field
    }

    func updateUIView(_ field: ChipField, context: Context) {
        context.coordinator.parent = self
        // As in the dish field: the colours as the screen resolves them, each set only when it changes.
        let ink = UIColor(cgColor: Palette.ink.resolve(in: context.environment).cgColor)
        let ink2 = UIColor(cgColor: Palette.ink2.resolve(in: context.environment).cgColor)
        let moss = UIColor(cgColor: Palette.moss.resolve(in: context.environment).cgColor)
        if field.textColor != ink { field.textColor = ink }
        if field.unit.textColor != ink2 { field.unit.textColor = ink2 }
        if field.tintColor != moss { field.tintColor = moss }
        if field.text != text { field.text = text }
        field.accessibilityLabel = spoken
        field.accessibilityIdentifier = id
        if !editing && field.isFirstResponder { field.resignFirstResponder() }
    }

    /// As wide as the text and its unit, one line high, never under the 44 pt of a touch target.
    func sizeThatFits(_ proposal: ProposedViewSize, uiView field: ChipField, context: Context) -> CGSize? {
        guard let font = field.font else { return nil }
        let typed = ((field.text ?? "") as NSString).size(withAttributes: [.font: font]).width
        return CGSize(
            width: ceil(max(typed, font.pointSize) + 2) + field.margins,
            height: max(44, ceil(font.lineHeight) + 16))
    }

    func makeCoordinator() -> Coordinator { Coordinator(parent: self) }

    @MainActor
    final class Coordinator: NSObject, UITextFieldDelegate {
        var parent: GramsField

        init(parent: GramsField) { self.parent = parent }

        @objc func edited(_ field: UITextField) { parent.onType(field.text ?? "") }

        func textFieldDidBeginEditing(_ field: UITextField) {
            parent.onBegin()
            // The tap places the caret after this call, so the selection of the whole text waits for it.
            Task { @MainActor in
                field.selectedTextRange = field.textRange(from: field.beginningOfDocument, to: field.endOfDocument)
            }
        }

        /// The typing ends on its own when the keys are swiped away or another row takes them. An end that the
        /// form asked for, by Revert or a save, has nothing left to tell it.
        func textFieldDidEndEditing(_ field: UITextField) {
            if parent.editing { parent.onEnd() }
        }
    }
}

/// A text field drawn as a chip: the text, then its unit at the trailing end, the whole chip one target.
private final class ChipField: UITextField {
    let unit = UILabel()
    private let side: CGFloat = 14
    private let gap: CGFloat = 3

    override init(frame: CGRect) {
        super.init(frame: frame)
        unit.text = "g"
        rightView = unit
        rightViewMode = .always
    }

    required init?(coder: NSCoder) { return nil }

    /// The width around the text: the sides, the gap and the unit.
    var margins: CGFloat { 2 * side + gap + ceil(unit.intrinsicContentSize.width) }

    override func textRect(forBounds bounds: CGRect) -> CGRect {
        bounds.inset(by: UIEdgeInsets(top: 0, left: side, bottom: 0, right: margins - side))
    }

    override func editingRect(forBounds bounds: CGRect) -> CGRect { textRect(forBounds: bounds) }

    override func rightViewRect(forBounds bounds: CGRect) -> CGRect {
        let size = unit.intrinsicContentSize
        return CGRect(
            x: bounds.maxX - side - size.width, y: bounds.midY - size.height / 2, width: size.width,
            height: size.height)
    }
}

/// The photo of a draft, which is never stored (R11): small and whole in the first row beside the cost of its
/// analysis (R17), so the items come first. A tap opens it whole in place, another closes it (D050).
private struct PhotoRow: View {
    let photo: Photo
    let cost: Money?

    @State private var open = false
    @ScaledMetric(relativeTo: .body) private var thumbnailHeight: CGFloat = 56
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let aspect = photo.thumbnail.size.width / photo.thumbnail.size.height
        let layout =
            open ? AnyLayout(VStackLayout(alignment: .leading, spacing: 10)) : AnyLayout(HStackLayout(spacing: 14))
        layout {
            Button {
                withAnimation(reduceMotion ? Animation.easeInOut(duration: 0.2) : .snappy) { open.toggle() }
            } label: {
                Image(uiImage: photo.thumbnail)
                    .resizable()
                    .aspectRatio(contentMode: .fit)
                    .frame(width: open ? nil : thumbnailHeight * aspect, height: open ? nil : thumbnailHeight)
                    .frame(maxWidth: open ? CGFloat.infinity : nil)
                    .clipShape(.rect(cornerRadius: open ? Metrics.cardRadius : 12))
            }
            .buttonStyle(.plain)
            .accessibilityLabel(open ? Text("Collapse photo") : Text("View photo"))
            .accessibilityIdentifier("meal-photo")
            if let cost {
                Text("Billed \(money(cost))").textRole(.caption).foregroundStyle(Palette.ink2)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The total of a meal as a small moss tag with its punched hole (D017), beside the save key of a draft or at the
/// top of a stored meal, so it stays in sight whatever the list scrolls to (D050).
private struct TotalTag: View {
    let kcal: Double
    /// Whether the tag takes the width it is offered, on a row of its own.
    var fills = false

    var body: some View {
        HStack(spacing: 10) {
            TagHole()
            VStack(alignment: .leading, spacing: 0) {
                Text("Total").textRole(.unit)
                HStack(alignment: .lastTextBaseline, spacing: 3) {
                    KcalNumber(kcal: kcal, role: .cardNumber)
                    Text(verbatim: "kcal").textRole(.unit).accessibilityHidden(true)
                }
            }
        }
        .padding(.horizontal, 16)
        .frame(maxWidth: fills ? CGFloat.infinity : nil, minHeight: Metrics.pillHeight, alignment: .leading)
        .foregroundStyle(Palette.onMoss)
        .background(Palette.moss, in: .rect(cornerRadius: Metrics.inputRadius))
        .modifier(EnergyReading(label: "Total", kcal: kcal, id: "meal-total"))
    }
}

/// The time and the items of one meal, with their edits (R10). A draft and a saved meal share it: the caller
/// decides what `apply` does with an edit of the time, the list or an item's form, what `hold` does with grams as
/// they are typed (D051), and what `save` writes.
struct MealForm: View {
    let model: AppModel
    let meal: Meal
    let title: LocalizedStringKey
    var photo: Photo?
    var cost: Money?
    /// A saved meal keeps its last item: the meal goes only whole, with Delete meal or the swipe on its card in
    /// the day view, so no meal without items is stored (D035).
    var keepsLastItem = false
    /// Whether the meal differs from what is stored, as a draft always does.
    let hasChanges: Bool
    let saveLabel: LocalizedStringKey
    let apply: @MainActor (Meal) throws(Problem) -> Void
    let hold: @MainActor (Meal) -> Void
    let save: @MainActor (Meal) throws(Problem) -> Void

    @Environment(\.dynamicTypeSize) private var typeSize
    @Environment(\.locale) private var locale
    @State private var target: ItemTarget?
    @State private var gramsEdit: GramsEdit?
    @State private var problem: Problem?

    var body: some View {
        ScrollViewReader { proxy in
            List {
                if let photo {
                    PhotoRow(photo: photo, cost: cost)
                        .padding(.bottom, Metrics.gap)
                        .plainListRow()
                }
                ForEach(meal.items.indices, id: \.self) { index in
                    itemRow(index)
                        .cardListRow(roundsTop: index == 0, roundsBottom: false)
                        .deleteDisabled(keepsLastItem && meal.items.count == 1)
                }
                .onDelete { remove(at: $0) }
                Button {
                    gramsEdit = nil
                    target = ItemTarget(index: nil)
                } label: {
                    HStack(spacing: 10) {
                        Image(systemName: "plus")
                            .font(.system(.subheadline, design: .rounded, weight: .heavy))
                            .frame(width: 30, height: 30)
                            .foregroundStyle(Palette.onInk)
                            .background(Palette.ink, in: .circle)
                            .accessibilityHidden(true)
                        Text("Add item").textRole(.label)
                    }
                    .frame(maxWidth: .infinity, minHeight: 58, alignment: .leading)
                    .padding(.horizontal, 20)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("add-item")
                .cardListRow(roundsTop: meal.items.isEmpty, roundsBottom: true)
            }
            .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardDidShowNotification)) { _ in
                // The keys rise over the lower rows of a long meal, and the field is a UIKit one, which the list
                // does not scroll into view on its own.
                if let index = gramsEdit?.index { withAnimation { proxy.scrollTo(index) } }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .background(Palette.canvas)
        .foregroundStyle(Palette.ink)
        .safeAreaInset(edge: .top, spacing: 0) { header }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if showsBar { bar }
        }
        .toolbar {
            // The picker draws its own capsules. Without this the toolbar's glass holds them, and on a saved meal
            // the delete button too, in one more capsule.
            ToolbarItem(placement: .topBarTrailing) {
                DatePicker("Time", selection: time).labelsHidden()
            }
            .sharedBackgroundVisibility(.hidden)
        }
        .sheet(item: $target) { edited in
            // The form shows a refusal itself and stays open, so what was typed is not lost (D042).
            ItemEditView(meal: meal, index: edited.index, onSave: apply)
        }
        .problemAlert("Could not save", $problem)
    }

    /// The total and the save key wait at the foot, above the keys while grams are typed: a draft's always, a
    /// stored meal's once it has a change to save (D050, D051).
    private var showsBar: Bool { hasChanges || gramsEdit != nil }

    /// One item: its name, then its grams as a field of their own and its energy. A tap anywhere but the grams
    /// opens the item's form. An item typed without a name or grams shows neither; its grams are given in the form,
    /// where the kcal do not follow them (D058).
    private func itemRow(_ index: Int) -> some View {
        let item = meal.items[index]
        let typing = gramsEdit?.index == index
        let spoken =
            item.name.isEmpty
            ? LocalizedStringResource("Grams", locale: locale)
            : LocalizedStringResource("Edit weight for \(item.name)", locale: locale)
        return VStack(alignment: .leading, spacing: 4) {
            // The name and the energy are read with the row's button, and a tap on them reaches it.
            if !item.name.isEmpty {
                Text(item.name).textRole(.name).lineLimit(1).allowsHitTesting(false).accessibilityHidden(true)
            }
            HStack(spacing: 12) {
                if let grams = item.grams {
                    GramsField(
                        text: typing ? gramsEdit?.text ?? "" : plainNumber(grams), editing: typing,
                        spoken: String(localized: spoken),
                        id: "item-grams-\(index)",
                        onBegin: { gramsEdit = GramsEdit(of: meal, at: index) },
                        onType: { text in
                            guard var edit = gramsEdit else { return }
                            let next = edit.type(text, in: meal)
                            gramsEdit = edit
                            hold(next)
                        },
                        onEnd: { gramsEdit = nil })
                    .background(Palette.surface2, in: .capsule)
                    .overlay {
                        if typing { Capsule().strokeBorder(Palette.ink, lineWidth: 2).allowsHitTesting(false) }
                    }
                }
                Spacer(minLength: 8)
                Text(kcalText(item.kcal)).textRole(.rowNumber).allowsHitTesting(false).accessibilityHidden(true)
            }
            if typing, let problem = gramsEdit?.problem {
                ProblemText(problem: problem).allowsHitTesting(false)
            }
        }
        .padding(.vertical, 10)
        .padding(.horizontal, 20)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background {
            Button {
                gramsEdit = nil
                target = ItemTarget(index: index)
            } label: {
                Color.clear.contentShape(.rect)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(
                Text(verbatim: item.name.isEmpty ? kcalText(item.kcal) : "\(item.name), \(kcalText(item.kcal))"))
            .accessibilityIdentifier("item-\(index)")
        }
        .overlay(alignment: .bottom) {
            Rectangle().fill(Palette.line).frame(height: 1).padding(.horizontal, 20)
        }
    }

    /// The title, and the total of a stored meal without changes, stay at the top while the items scroll (D050).
    /// The canvas runs up under the navigation bar, so no item shows above the title as it scrolls away.
    private var header: some View {
        let layout =
            typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: 8)) : AnyLayout(HStackLayout(spacing: 12))
        return layout {
            Text(title)
                .textRole(.pageTitle)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
                .accessibilityAddTraits(.isHeader)
                .accessibilityIdentifier("meal-title")
                .frame(maxWidth: .infinity, alignment: .leading)
            if !showsBar {
                TotalTag(kcal: meal.totalKcal)
            }
        }
        .padding(.horizontal, Metrics.margin)
        .padding(.bottom, Metrics.gap)
        .background { Palette.canvas.ignoresSafeArea(edges: .top) }
    }

    /// Revert while grams are typed, then the total beside the key that saves it. A row too narrow for both, at
    /// large text, puts the key below the total.
    private var bar: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let edit = gramsEdit {
                Button("Revert") {
                    hold(edit.reverting(meal))
                    gramsEdit = nil
                }
                .buttonStyle(PillButtonStyle(kind: .quiet))
                .accessibilityIdentifier("meal-revert")
            }
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 10) {
                    TotalTag(kcal: meal.totalKcal)
                    saveButton
                }
                VStack(spacing: 10) {
                    TotalTag(kcal: meal.totalKcal, fills: true)
                    saveButton
                }
            }
        }
        .padding(.horizontal, Metrics.margin)
        .padding(.vertical, 8)
        .background(Palette.canvas)
    }

    private var saveButton: some View {
        Button(action: saveMeal) {
            Text(saveLabel).frame(maxWidth: .infinity)
        }
        .buttonStyle(PillButtonStyle())
        // A draft without items is not a meal (D035), and grams typed that make no item are not saved (D051).
        .disabled(!hasChanges || meal.items.isEmpty || gramsEdit?.isValid == false)
        .accessibilityIdentifier("meal-save")
    }

    private var time: Binding<Date> {
        Binding(
            main: { model.instant(of: meal.at) },
            set: { date in
                guard let at = model.localTime(of: date) else { return }
                var moved = meal
                moved.at = at
                commit(moved)
            })
    }

    /// The meal already holds the last valid grams typed, so the typing ends and the rows keep their places.
    private func remove(at offsets: IndexSet) {
        gramsEdit = nil
        var next = meal
        do throws(LedgerError) {
            for index in offsets.sorted(by: >) { next = try next.removingItem(at: index) }
        } catch {
            problem = Problem(error)
            return
        }
        commit(next)
    }

    private func commit(_ next: Meal) {
        do throws(Problem) {
            try apply(next)
        } catch {
            problem = error
        }
    }

    /// One write, then the caller leaves. A refused write keeps the grams as typed (D042).
    private func saveMeal() {
        do throws(Problem) {
            try save(meal)
            gramsEdit = nil
        } catch {
            problem = error
        }
    }
}

/// A meal that came back from the model and is not saved yet. Saving stores it (R11); the photo goes with
/// the screen and is never stored.
struct DraftMealView: View {
    let model: AppModel
    let photo: Photo
    let cost: Money?
    let onSaved: () -> Void
    let onDiscard: () -> Void

    @State private var meal: Meal
    @State private var confirmingDiscard = false

    init(
        model: AppModel, photo: Photo, cost: Money?, meal: Meal, onSaved: @escaping () -> Void,
        onDiscard: @escaping () -> Void
    ) {
        self.model = model
        self.photo = photo
        self.cost = cost
        self.onSaved = onSaved
        self.onDiscard = onDiscard
        _meal = State(initialValue: meal)
    }

    var body: some View {
        MealForm(
            model: model, meal: meal, title: "New meal", photo: photo, cost: cost, hasChanges: true,
            saveLabel: "Save meal", apply: { meal = $0 }, hold: { meal = $0 },
            save: { (next: Meal) throws(Problem) in
                try model.add(next)
                onSaved()
            }
        )
        .toolbar {
            ToolbarItem(placement: .cancellationAction) {
                Button("Cancel", systemImage: "xmark") { confirmingDiscard = true }
            }
        }
        .confirmationDialog("Discard this meal?", isPresented: $confirmingDiscard, titleVisibility: .visible) {
            Button("Discard", role: .destructive) { onDiscard() }
            Button("Keep editing", role: .cancel) {}
        }
    }
}

/// A saved meal (R12). An edit of the time, the list or an item's form is saved at once; grams typed in a row are
/// held until Save changes, which writes them and goes back to the day, and leaving with them asks first (D051).
struct StoredMealView: View {
    let model: AppModel
    let id: UUID

    @Environment(\.dismiss) private var dismiss
    @Environment(\.locale) private var locale
    /// The meal with the changes not saved yet. Every later edit joins them, and Save changes writes them at once.
    @State private var pending: Meal?
    @State private var confirmingDelete = false
    @State private var confirmingDiscard = false
    @State private var problem: Problem?

    var body: some View {
        if let stored = model.ledger.meals.first(where: { $0.id == id }) {
            let meal = pending ?? stored
            let changed = meal != stored
            MealForm(
                model: model, meal: meal, title: "Meal", keepsLastItem: true, hasChanges: changed,
                saveLabel: "Save changes",
                apply: { (next: Meal) throws(Problem) in
                    if changed { pending = next } else { try model.replace(next) }
                },
                hold: { pending = $0 },
                save: { (next: Meal) throws(Problem) in
                    try model.replace(next)
                    dismiss()
                }
            )
            .navigationBarBackButtonHidden(changed)
            .toolbar {
                if changed {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Cancel", systemImage: "xmark") { confirmingDiscard = true }
                            .accessibilityIdentifier("meal-cancel")
                            .confirmationDialog(
                                "Discard changes?", isPresented: $confirmingDiscard, titleVisibility: .visible
                            ) {
                                Button("Discard", role: .destructive) { dismiss() }
                                Button("Keep editing", role: .cancel) {}
                            }
                    }
                }
                ToolbarItem(placement: .destructiveAction) {
                    Button("Delete meal", systemImage: "trash", role: .destructive) { confirmingDelete = true }
                        .accessibilityIdentifier("delete-meal")
                }
            }
            .confirmationDialog("Delete this meal?", isPresented: $confirmingDelete, titleVisibility: .visible) {
                Button("Delete", role: .destructive) { delete() }
                Button("Cancel", role: .cancel) {}
            } message: {
                mealSummary(meal, model: model, locale: locale)
            }
            .problemAlert("Could not delete", $problem)
        }
    }

    private func delete() {
        do throws(Problem) {
            try model.deleteMeal(id: id)
            dismiss()
        } catch {
            problem = error
        }
    }
}
