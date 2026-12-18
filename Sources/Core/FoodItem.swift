/// One food of a meal: weight and energy for that weight, as the model gave them or the user typed them. An item
/// typed by hand may have no name, stored as "", and no grams (D058).
public struct FoodItem: Equatable, Sendable, Codable {
    public var name: String
    public var grams: Double?
    public var kcal: Double

    public init(name: String, grams: Double?, kcal: Double) {
        self.name = name
        self.grams = grams
        self.kcal = kcal
    }

    /// Derived, not stored: a stored copy could disagree with `kcal` after an edit. Nil without grams.
    public var kcalPer100g: Double? { grams.map { kcal * 100 / $0 } }
}
