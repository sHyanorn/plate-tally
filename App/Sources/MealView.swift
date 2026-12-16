import Core
import Cost
import Ledger
import SwiftUI
import Tally

private struct ItemTarget: Identifiable {
    /// The index of the item, or nil for a new one.
    let index: Int?
    var id: Int { index ?? -1 }
}

/// One item on the card of items, with a hairline below it.
private struct ItemRow: View {
    let item: FoodItem

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 1) {
                Text(item.name).textRole(.name).lineLimit(1)
                Text(gramsText(item.grams)).textRole(.caption).foregroundStyle(Palette.ink2)
            }
            Spacer(minLength: 8)
            Text(kcalText(item.kcal)).textRole(.rowNumber)
        }
        .frame(minHeight: 64)
        .padding(.horizontal, 20)
        .overlay(alignment: .bottom) {
            Rectangle().fill(Palette.line).frame(height: 1).padding(.horizontal, 20)
        }
        .contentShape(.rect)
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

/// The time and the items of one meal, with their edits (R10). A draft and a saved meal share it: the
/// caller decides what `apply` does with the changed meal.
struct MealForm: View {
    let model: AppModel
    let meal: Meal
    let title: LocalizedStringKey
    var photo: Photo?
    var cost: Money?
    /// A stored meal shows its total beside its title; a draft shows it beside its save key (D050).
    var totalAtTop = false
    /// A saved meal keeps its last item: the meal goes only whole, with Delete meal or the swipe on its card in
    /// the day view, so no meal without items is stored (D035).
    var keepsLastItem = false
    let apply: @MainActor (Meal) throws(Problem) -> Void

    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var target: ItemTarget?
    @State private var problem: Problem?

    var body: some View {
        List {
            if let photo {
                PhotoRow(photo: photo, cost: cost)
                    .padding(.bottom, Metrics.gap)
                    .plainListRow()
            }
            ForEach(meal.items.indices, id: \.self) { index in
                Button {
                    target = ItemTarget(index: index)
                } label: {
                    ItemRow(item: meal.items[index])
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("item-\(index)")
                .cardListRow(roundsTop: index == 0, roundsBottom: false)
                .deleteDisabled(keepsLastItem && meal.items.count == 1)
            }
            .onDelete { remove(at: $0) }
            Button {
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
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .background(Palette.canvas)
        .foregroundStyle(Palette.ink)
        .safeAreaInset(edge: .top, spacing: 0) { header }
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

    /// The title, and the total of a stored meal, stay at the top while the items scroll (D050). The canvas runs up
    /// under the navigation bar, so no item shows above the title as it scrolls away.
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
            if totalAtTop {
                TotalTag(kcal: meal.totalKcal)
            }
        }
        .padding(.horizontal, Metrics.margin)
        .padding(.bottom, Metrics.gap)
        .background { Palette.canvas.ignoresSafeArea(edges: .top) }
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

    private func remove(at offsets: IndexSet) {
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
    @State private var problem: Problem?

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
        MealForm(model: model, meal: meal, title: "New meal", photo: photo, cost: cost) { meal = $0 }
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", systemImage: "xmark") { confirmingDiscard = true }
                }
            }
            // The total beside the key that saves it, in sight however long the list (D050). A row too narrow for
            // both, at large text, puts the key below the total.
            .safeAreaInset(edge: .bottom) {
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
                .padding(.horizontal, Metrics.margin)
                .padding(.vertical, 8)
                .background(Palette.canvas)
            }
            .confirmationDialog("Discard this meal?", isPresented: $confirmingDiscard, titleVisibility: .visible) {
                Button("Discard", role: .destructive) { onDiscard() }
                Button("Keep editing", role: .cancel) {}
            }
            .problemAlert("Could not save", $problem)
    }

    private var saveButton: some View {
        Button(action: save) {
            Text("Save meal").frame(maxWidth: .infinity)
        }
        .buttonStyle(PillButtonStyle())
        // A draft without items is not a meal (D035): an empty reply, or every item deleted.
        .disabled(meal.items.isEmpty)
        .accessibilityIdentifier("meal-save")
    }

    private func save() {
        do throws(Problem) {
            try model.add(meal)
            onSaved()
        } catch {
            problem = error
        }
    }
}

/// A saved meal (R12). Every edit is saved at once.
struct StoredMealView: View {
    let model: AppModel
    let id: UUID

    @Environment(\.dismiss) private var dismiss
    @Environment(\.locale) private var locale
    @State private var confirmingDelete = false
    @State private var problem: Problem?

    var body: some View {
        if let meal = model.ledger.meals.first(where: { $0.id == id }) {
            MealForm(model: model, meal: meal, title: "Meal", totalAtTop: true, keepsLastItem: true) {
                (next: Meal) throws(Problem) in
                try model.replace(next)
            }
                .toolbar {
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
