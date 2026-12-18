import Core

/// The form behind one item (R10): the three texts as the user typed them. It says which item they make
/// and why they do not, so a screen has no rule of its own. The energy is needed; a blank name or blank grams
/// leave them out (D058).
public struct ItemEditor: Equatable, Sendable {
    public var name: String
    public var gramsText: String
    /// The unit in which the energy field shows and takes its number. A change of it changes no item.
    public var unit = EnergyUnit.kcal
    /// Set when the user types in the energy field. Until then the energy follows the grams.
    public private(set) var typedEnergy: TypedEnergy?
    /// The item being edited, or nil for a new one.
    private let original: FoodItem?

    public init() {
        name = ""
        gramsText = ""
        original = nil
    }

    public init(editing item: FoodItem) {
        name = item.name
        gramsText = item.grams.map(plainNumber) ?? ""
        original = item
    }

    /// Takes the text of the energy field, in the unit the field is in. The text the field shows is no input:
    /// a field hands it back when it gains or loses the focus, and taken as typed it would stop the energy
    /// from following the grams.
    public mutating func typeEnergy(_ text: String) {
        guard text != energyText else { return }
        typedEnergy = TypedEnergy(unit: unit, text: text)
    }

    /// What the energy field shows: the text typed in this unit, else the energy in this unit to one decimal.
    public var energyText: String {
        if let typedEnergy, typedEnergy.unit == unit { return typedEnergy.text }
        return energyKcal.map { Number.fieldText(unit.value(ofKcal: $0)) } ?? ""
    }

    /// The kcal of the field while it is in kJ, or nil in kcal and while the field holds no number.
    public var kcalEquivalent: Double? { unit == .kJ ? energyKcal : nil }

    /// True while the energy is the item's own and not typed, which the screen marks as an estimate (R9). An
    /// energy of exactly 0 carries no mark, as in every list (D015, D049).
    public var energyIsEstimate: Bool { typedEnergy == nil && original != nil && energyKcal != 0 }

    /// The item the texts make, or the first thing wrong with them.
    public func item() -> Result<FoodItem, Problem> {
        Result { () throws(Problem) in try build() }
    }

    /// What to tell the user now. Nil when the item is valid, and nil while the energy is still blank,
    /// because a form that was just opened needs no complaint.
    public var problem: Problem? {
        guard case .failure(let problem) = item() else { return nil }
        // An energy field that was never typed in is blank for a new item and follows the grams otherwise.
        let energyBlank = typedEnergy.map { isBlank($0.text) } ?? (original == nil)
        return energyBlank ? nil : problem
    }

    /// The meal with this item put in place of the one at the index, or added when the index is nil.
    /// A refused edit gives a problem and nothing else changes.
    public func applied(to meal: Meal, at index: Int?) -> Result<Meal, Problem> {
        Result { () throws(Problem) in
            let built = try item().get()
            do throws(LedgerError) {
                if let index { return try meal.replacingItem(at: index, with: built) }
                return try meal.adding(built)
            } catch {
                throw Problem(error)
            }
        }
    }

    /// The energy of the form in kcal with the bounds aside: typed, or following the grams.
    private var energyKcal: Double? {
        if let typedEnergy { return try? typedEnergy.kcal(field: "Energy") }
        guard let original else { return nil }
        let followed = (try? Number.parse(gramsText, field: "Grams")).flatMap { try? original.settingGrams(to: $0) }
        return (followed ?? original).kcal
    }

    private func build() throws(Problem) -> FoodItem {
        let name = try itemName(name)
        let grams = try isBlank(gramsText) ? nil : number(gramsText, field: "Grams")
        if let typedEnergy {
            let kcal: Double
            do throws(NumberError) { kcal = try typedEnergy.kcal(field: "Energy") } catch { throw Problem(error) }
            guard Limits.kcal.contains(kcal) else { throw Problem(LedgerError.kcal(kcal)) }
            try requireGrams(grams)
            return FoodItem(name: name, grams: grams, kcal: kcal)
        }
        // A new item has nothing to follow, so its energy must be typed.
        guard let original else { throw Problem(NumberError(field: "Energy", text: "")) }
        var followed = original
        if let grams {
            do throws(LedgerError) { followed = try original.settingGrams(to: grams) } catch { throw Problem(error) }
        } else {
            followed.grams = nil
        }
        followed.name = name
        return followed
    }
}

/// The name of a form as the item stores it: "" when blank, else as typed within the bounds of R5 (D058).
func itemName(_ text: String) throws(Problem) -> String {
    let length = Limits.nameLength(of: text)
    if length == 0 { return "" }
    guard Limits.nameLength.contains(length) else { throw Problem(LedgerError.name(length: length)) }
    return text
}

/// Grams of a form within the bounds of R5, or none.
func requireGrams(_ grams: Double?) throws(Problem) {
    if let grams, !Limits.grams.contains(grams) { throw Problem(LedgerError.grams(grams)) }
}

/// A number from a field of a form, its refusal as a problem the form shows.
func number(_ text: String, field: String) throws(Problem) -> Double {
    do throws(NumberError) {
        return try Number.parse(text, field: field)
    } catch {
        throw Problem(error)
    }
}

func isBlank(_ text: String) -> Bool {
    text.allSatisfy(\.isWhitespace)
}
