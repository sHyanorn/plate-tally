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
                    HistoryRow(
                        date: dayName(total.day, today: today, model: model, locale: locale, short: true),
                        spoken: dayName(total.day, today: today, model: model, locale: locale),
                        mealCount: total.mealCount, kcal: total.kcal)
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

/// One day of the history. The date is short so that it shows whole, and wraps or shrinks before it is cut; the
/// spoken label keeps the weekday. At accessibility text sizes the count and the energy go below it (D049).
private struct HistoryRow: View {
    let date: Text
    let spoken: Text
    let mealCount: Int
    let kcal: Double

    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let day = date.textRole(.name).lineLimit(2).minimumScaleFactor(0.6).accessibilityLabel(spoken)
        let count = Text("\(mealCount) meals").textRole(.caption).foregroundStyle(Palette.ink2)
        Group {
            if typeSize.isAccessibilitySize {
                VStack(alignment: .leading, spacing: 4) {
                    day
                    count
                    HStack(alignment: .lastTextBaseline, spacing: 4) {
                        KcalNumber(kcal: kcal, role: .cardNumber)
                        Text(verbatim: "kcal").textRole(.caption).foregroundStyle(Palette.ink2)
                            .accessibilityHidden(true)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            } else {
                HStack(spacing: 14) {
                    VStack(alignment: .leading, spacing: 2) {
                        day
                        count
                    }
                    Spacer(minLength: 8)
                    VStack(alignment: .trailing, spacing: 4) {
                        KcalNumber(kcal: kcal, role: .cardNumber)
                        Text(verbatim: "kcal").textRole(.caption).foregroundStyle(Palette.ink2)
                            .accessibilityHidden(true)
                    }
                }
            }
        }
        .frame(minHeight: 56)
        .cardPadding()
        .contentShape(.rect)
    }
}
