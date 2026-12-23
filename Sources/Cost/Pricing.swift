import Core
import Foundation

/// The currency of a price and of a cost. Each model is costed in the currency its provider bills (D032).
public enum Currency: String, Sendable, Codable, CaseIterable {
    case usd = "USD"
    case cny = "CNY"
}

/// An amount in one currency.
public struct Money: Equatable, Sendable {
    public let amount: Decimal
    public let currency: Currency

    public init(_ amount: Decimal, _ currency: Currency) {
        self.amount = amount
        self.currency = currency
    }
}

/// Per million tokens, in `currency`.
struct Price: Equatable, Sendable {
    let currency: Currency
    let input: Decimal
    let output: Decimal
    /// Nil for a model whose request never asks for the cache: its cache counts are 0 and are not costed.
    let cache: CachePrice?
    /// When the prices were read on the provider's pricing page (SPEC, Cost).
    let readOn: String
}

struct CachePrice: Equatable, Sendable {
    let read: Decimal
    let write5m: Decimal
    let write1h: Decimal
}

public enum Pricing {
    /// Built from integers: a Decimal made from a float literal would carry a binary fraction. Kimi's are those
    /// amendment 5 costed its calls at. The Claude prices are those of
    /// https://platform.claude.com/docs/en/about-claude/pricing. Claude Sonnet 5.5 is no longer called; its price
    /// stays as the record of what the calls in older logs were costed at (D061).
    static let table: [String: Price] = [
        "claude-sonnet-5-5": Price(
            currency: .usd, input: Decimal(2), output: Decimal(10), cache: nil, readOn: "2026-11-22"),
        "claude-opus-5-6": Price(
            currency: .usd, input: Decimal(4), output: Decimal(20), cache: nil, readOn: "2026-12-23"),
        "kimi-k3.1-pro": Price(
            currency: .cny, input: Decimal(13), output: Decimal(68),
            cache: CachePrice(read: Decimal(130) / Decimal(100), write5m: Decimal(13), write1h: Decimal(26)),
            readOn: "2026-12-07T12:18:39Z"),
    ]

    /// The currency a model's calls are billed in.
    public static func currency(of model: String) throws(CostError) -> Currency {
        try Self.price(of: model).currency
    }

    /// The price of a call, exact, in the currency of its model (R17). `model` is the id the app sent. The
    /// writes with a lifetime of 5 minutes are all writes minus those of 1 hour, and 0 if those exceed all.
    public static func cost(of usage: Usage, model: String) throws(CostError) -> Money {
        let price = try Self.price(of: model)
        var perMillion = Decimal(usage.inputTokens) * price.input + Decimal(usage.outputTokens) * price.output
        if let cache = price.cache {
            let oneHour = usage.cacheCreation1hInputTokens
            let fiveMinutes = max(0, usage.cacheCreationInputTokens - oneHour)
            perMillion += Decimal(usage.cacheReadInputTokens) * cache.read + Decimal(fiveMinutes) * cache.write5m
                + Decimal(oneHour) * cache.write1h
        }
        return Money(perMillion / Decimal(1_000_000), price.currency)
    }

    private static func price(of model: String) throws(CostError) -> Price {
        guard let price = table[model] else { throw .unknownModel(model, known: table.keys.sorted()) }
        return price
    }
}
