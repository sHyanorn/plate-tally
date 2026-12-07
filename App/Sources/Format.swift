import Core
import Cost
import Foundation

extension Problem {
    /// The three parts of the error as one sentence for a screen. The reason code is shown by the caller.
    var message: String {
        let text = "\(what): expected \(expected), saw \(saw)"
        return text.prefix(1).uppercased() + text.dropFirst()
    }
}

/// A price of one call is a fraction of a cent or a fen, so four decimals, in the currency it was billed in.
func money(_ money: Money) -> String {
    money.amount.formatted(.currency(code: money.currency.rawValue).precision(.fractionLength(4)))
}

/// R9: every energy figure is an estimate, so it carries the approximation sign. A sum of nothing is exactly 0.
func kcalText(_ kcal: Double) -> String {
    if kcal == 0 { return "0 kcal" }
    return "≈ \(wholeNumber(kcal)) kcal"
}

func estimateSign(_ kcal: Double) -> String {
    kcal == 0 ? "" : "≈"
}

/// A whole number with the grouping of the region, for a figure nobody edits: 1,275.
func wholeNumber(_ value: Double) -> String {
    value.formatted(.number.precision(.fractionLength(0)))
}

func gramsText(_ grams: Double) -> String {
    "\(grams.formatted(.number.precision(.fractionLength(0...1)))) g"
}
