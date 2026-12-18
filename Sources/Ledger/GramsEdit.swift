import Core

/// The grams of one item typed in place in the list of a meal (R10, D051). The kcal follow the grams of the item
/// as it was when the typing began, never a figure of the screen, so a number typed key by key ends where it
/// would if typed at once. A text that makes no valid item leaves the meal with the last valid grams. A blank text is
/// no grams here: the row edits the grams an item has, and the item form takes them away (D058).
public struct GramsEdit: Equatable, Sendable {
    /// The row of the item in the meal.
    public let index: Int
    private let original: FoodItem
    private var editor: ItemEditor

    public init(of meal: Meal, at index: Int) {
        self.index = index
        original = meal.items[index]
        editor = ItemEditor(editing: original)
    }

    /// The text as typed.
    public var text: String { editor.gramsText }

    /// Takes the typed text and gives the meal with the item at its grams, or the meal as it is while the text
    /// makes no item the meal takes.
    public mutating func type(_ text: String, in meal: Meal) -> Meal {
        editor.gramsText = text
        guard !isBlank(text), case .success(let next) = editor.applied(to: meal, at: index) else { return meal }
        return next
    }

    /// False while the text makes no item, a blank one included, so the meal cannot be saved with it.
    public var isValid: Bool {
        if !isBlank(text), case .success = editor.item() { return true }
        return false
    }

    /// Why the text makes no item, as the item form says it (R26). Nil while the text is blank.
    public var problem: Problem? { editor.problem }

    /// The meal with the item as it was before the typing began.
    public func reverting(_ meal: Meal) -> Meal {
        var reverted = meal
        reverted.items[index] = original
        return reverted
    }
}
