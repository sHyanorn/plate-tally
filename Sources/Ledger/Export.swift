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

/// The meals of an exported file, which settings restore (R31, D057), and the days they span, which the confirmation
/// names before they replace the log.
public struct ExportedMeals: Equatable, Sendable {
    public let ledger: Ledger
    public let days: ClosedRange<LocalDay>

    /// Decodes the file as the start decodes meals.json, so a file the start would refuse is refused here with the
    /// same message and the path, as FileStore gives it. A missing file is an error: FileStore would read it as the
    /// empty log of a first start. A file without meals is refused too: it spans no days, and restoring it would
    /// only empty the log.
    public init(contentsOf url: URL) throws(Problem) {
        let data: Data
        do {
            data = try Data(contentsOf: url)
        } catch {
            throw Problem(
                FormatError(
                    what: "the file cannot be read", expected: "a readable file",
                    saw: "\(url.path): \(error.localizedDescription)"))
        }
        let ledger: Ledger
        do throws(FormatError) {
            ledger = try Ledger(decoding: data)
        } catch {
            throw Problem(FormatError(what: error.what, expected: error.expected, saw: "\(error.saw) in \(url.path)"))
        }
        let days = ledger.meals.map(\.at.day)
        guard let first = days.min(), let last = days.max() else {
            throw Problem(
                FormatError(
                    what: "the file holds no meals", expected: "at least one meal", saw: "0 meals in \(url.path)"))
        }
        self.ledger = ledger
        self.days = first...last
    }
}
