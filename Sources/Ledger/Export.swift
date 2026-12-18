import Core
import Foundation

/// The files that settings export (R30, D056), named with the day of the export.
public enum ExportFile: CaseIterable, Sendable {
    /// The ledger in the bytes of meals.json, so the app's loader reads it back whole.
    case meals
    /// One row per day that has a meal, oldest first: its date, its number of meals and its intake, as the
    /// history gives them (R28). The intake is the shortest decimal that reads back as the same Double. No field
    /// holds text, so none needs quotes. Lines end in CRLF (RFC 4180).
    case dayTotals

    public func name(on day: LocalDay) -> String {
        switch self {
        case .meals: "plate-tally-meals-\(day).json"
        case .dayTotals: "plate-tally-days-\(day).csv"
        }
    }

    public func data(of ledger: Ledger) throws(FormatError) -> Data {
        switch self {
        case .meals:
            return try ledger.encoded()
        case .dayTotals:
            let rows = ledger.dayTotals().reversed().map { "\($0.day),\($0.mealCount),\(plainNumber($0.kcal))" }
            return Data((["date,meals,kcal"] + rows).map { $0 + "\r\n" }.joined().utf8)
        }
    }
}
