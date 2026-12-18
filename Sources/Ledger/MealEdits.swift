import Core

/// The edits of R10 that a meal makes itself. An item is changed by ItemEditor. Each returns the changed
/// meal and leaves this one as it is, so a refused edit changes nothing. The total is derived from the
/// items, so it follows every edit.
extension Meal {
    public func removingItem(at index: Int) throws(LedgerError) -> Meal {
        _ = try requireItem(at: index)
        var copy = self
        copy.items.remove(at: index)
        return copy
    }

    public func adding(_ item: FoodItem) throws(LedgerError) -> Meal {
        guard items.count < Limits.maxItems else { throw .tooManyItems(items.count + 1) }
        try Self.requireInBounds(item)
        var copy = self
        copy.items.append(item)
        return copy
    }

    /// The bounds of R5 for one item. An added item and an item read from a file both meet them. An item typed by
    /// hand may have no name, stored as "", and no grams (D058).
    static func requireInBounds(_ item: FoodItem) throws(LedgerError) {
        if !item.name.isEmpty { try requireName(item.name) }
        if let grams = item.grams, !Limits.grams.contains(grams) { throw .grams(grams) }
        guard Limits.kcal.contains(item.kcal) else { throw .kcal(item.kcal) }
    }

    private func requireItem(at index: Int) throws(LedgerError) -> FoodItem {
        guard items.indices.contains(index) else { throw .itemIndex(index, count: items.count) }
        return items[index]
    }

    /// Swaps the item at the index for another, which the caller has checked.
    func replacingItem(at index: Int, with item: FoodItem) throws(LedgerError) -> Meal {
        _ = try requireItem(at: index)
        return replacing(index, with: item)
    }

    private func replacing(_ index: Int, with item: FoodItem) -> Meal {
        var copy = self
        copy.items[index] = item
        return copy
    }

    private static func requireName(_ name: String) throws(LedgerError) {
        let length = Limits.nameLength(of: name)
        guard Limits.nameLength.contains(length) else { throw .name(length: length) }
    }
}

/// Scaled kcal that end above the bound by at most 1e-9 are the bound. The scaling is not exact to the last
/// bit: 5000 kcal at 1541.3 g set to 1324.1 g and back gives 5000.000000000001, and so do 1045 kJ per 100 g
/// for 2000 g eaten, which would refuse a restore and a label of exactly 5000 kcal.
func keepingTheBound(_ kcal: Double) -> Double {
    let upper = Limits.kcal.upperBound
    return kcal > upper && kcal - upper <= 1e-9 ? upper : kcal
}

extension FoodItem {
    /// Grams equal to the current ones change nothing, because the scaling can move the kcal by one ulp. An item
    /// without grams has no energy per gram to scale, so its kcal stay (D058).
    func settingGrams(to grams: Double) throws(LedgerError) -> FoodItem {
        guard Limits.grams.contains(grams) else { throw .grams(grams) }
        if grams == self.grams { return self }
        var changed = self
        changed.grams = grams
        guard let old = self.grams else { return changed }
        // Multiply first, then divide: when the product is exact, one rounding is all the result
        // has, and whole numbers stay whole (195 kcal at 150 g set to 300 g is 390).
        let scaled = kcal * grams / old
        let kept = keepingTheBound(scaled)
        guard Limits.kcal.contains(kept) else { throw .scaledKcal(name: name, grams: grams, kcal: scaled) }
        changed.kcal = kept
        return changed
    }
}
