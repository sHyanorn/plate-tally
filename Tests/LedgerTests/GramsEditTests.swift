import Core
import Testing

@testable import Ledger

private let chicken = FoodItem(name: "grilled chicken", grams: 100, kcal: 165)

/// The grams typed in place in the list of a meal (R10, D051).
@Suite struct GramsEditTests {
    /// The draft of the photo: 150 g of rice at 195 kcal and chicken at 165 kcal. 300 g give 390 kcal and the meal
    /// 555 kcal.
    @Test func theKcalAndTheTotalFollowTheTypedGrams() throws {
        let draft = try meal([rice, chicken])
        var edit = GramsEdit(of: draft, at: 0)
        #expect(edit.text == "150")
        let edited = edit.type("300", in: draft)
        #expect(edited.items == [FoodItem(name: "rice", grams: 300, kcal: 390), chicken])
        #expect(edited.totalKcal == 555)
        #expect(edit.isValid)
        #expect(edit.problem == nil)
    }

    /// Typed key by key, 3, 30 and 300 g each scale from the 150 g of the item, not from the kcal of the key
    /// before: the end is what 300 typed at once gives.
    @Test func eachKeyScalesFromTheItemAsItWas() throws {
        let draft = try meal([FoodItem(name: "soup", grams: 7, kcal: 10)])
        var edit = GramsEdit(of: draft, at: 0)
        var shown = draft
        for text in ["", "3", "30", "300"] { shown = edit.type(text, in: shown) }
        #expect(shown.items[0].kcal == 10.0 * 300 / 7)
    }

    /// A text that makes no item leaves the meal with the last valid grams, says why, and cannot be saved.
    @Test func anInvalidTextKeepsTheLastValidGrams() throws {
        let draft = try meal([rice, chicken])
        var edit = GramsEdit(of: draft, at: 0)
        var shown = edit.type("300", in: draft)
        shown = edit.type("2001", in: shown)
        #expect(shown.items[0] == FoodItem(name: "rice", grams: 300, kcal: 390))
        #expect(edit.text == "2001")
        #expect(!edit.isValid)
        #expect(edit.problem == Problem(LedgerError.grams(2001)))
    }

    /// Grams whose kcal in proportion pass 5,000 are refused as the item form refuses them.
    @Test func scaledKcalOutOfTheBoundsAreRefused() throws {
        let draft = try meal([FoodItem(name: "oil", grams: 100, kcal: 884)])
        var edit = GramsEdit(of: draft, at: 0)
        let shown = edit.type("600", in: draft)
        #expect(shown == draft)
        #expect(edit.problem == Problem(LedgerError.scaledKcal(name: "oil", grams: 600, kcal: 5304)))
    }

    /// A blank field is no item and no complaint, as in the item form.
    @Test func aBlankTextIsInvalidWithoutAProblem() throws {
        let draft = try meal([rice])
        var edit = GramsEdit(of: draft, at: 0)
        #expect(edit.type("", in: draft) == draft)
        #expect(!edit.isValid)
        #expect(edit.problem == nil)
    }

    /// Revert puts back the item as it was when the typing began and leaves the other items as they are.
    @Test func revertPutsBackTheItem() throws {
        let draft = try meal([rice, chicken])
        var first = GramsEdit(of: draft, at: 0)
        let riceDone = first.type("300", in: draft)
        var second = GramsEdit(of: riceDone, at: 1)
        let both = second.type("200", in: riceDone)
        #expect(both.totalKcal == 390 + 330)
        #expect(second.reverting(both) == riceDone)
    }
}
