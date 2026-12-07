import Core
import Ledger
import SwiftUI
import Tally

/// Each day that has a meal, newest first, with its number of meals and its intake (R28). No expenditure, no
/// difference, no target (D004).
struct HistoryView: View {
    let model: AppModel
    let today: LocalDay
    let open: (LocalDay) -> Void

    @Environment(\.locale) private var locale
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let totals = model.ledger.dayTotals()
        List {
            Text("History")
                .textRole(.pageTitle)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
                .accessibilityAddTraits(.isHeader)
                .accessibilityIdentifier("history-title")
                .plainListRow()
            if totals.isEmpty {
                EmptyDay().plainListRow()
            }
            ForEach(totals, id: \.day) { total in
                Button {
                    open(total.day)
                } label: {
                    HStack(spacing: 14) {
                        VStack(alignment: .leading, spacing: 2) {
                            dayName(total.day, today: today, model: model, locale: locale)
                                .textRole(.name)
                                .lineLimit(typeSize.isAccessibilitySize ? 2 : 1)
                            Text("\(total.mealCount) meals").textRole(.caption).foregroundStyle(Palette.ink2)
                        }
                        Spacer(minLength: 8)
                        VStack(alignment: .trailing, spacing: 4) {
                            KcalNumber(kcal: total.kcal, role: .cardNumber)
                            Text(verbatim: "kcal").textRole(.caption).foregroundStyle(Palette.ink2)
                                .accessibilityHidden(true)
                        }
                    }
                    .frame(minHeight: 56)
                    .cardPadding()
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("history-row")
                .cardListRow()
            }
        }
        .listStyle(.plain)
        .listRowSpacing(Metrics.gap)
        .scrollContentBackground(.hidden)
        .background(Palette.canvas)
        .foregroundStyle(Palette.ink)
    }
}
