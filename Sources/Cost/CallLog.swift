import Core
import Foundation

/// One call that the API billed. Only a call with `usage` has one: a call that fails before a
/// message comes back costs nothing and is not logged, nor does it count against the limit.
public struct CallRecord: Equatable, Sendable {
    public let at: LocalDateTime
    public let model: String
    public let usage: Usage
    /// Worked out when the call is made and kept, so a later change of the prices cannot rewrite the past.
    public let cost: Money

    public init(at: LocalDateTime, model: String, usage: Usage) throws(CostError) {
        self.at = at
        self.model = model
        self.usage = usage
        self.cost = try Pricing.cost(of: usage, model: model)
    }
}

extension CallRecord: Codable {
    /// `costUSD` is the field of the records written before the second model (D032), all in USD.
    private enum Keys: String, CodingKey {
        case at, model, usage, cost, currency, costUSD
    }

    /// A Decimal encodes as a JSON number, which another reader takes for a binary fraction, so the
    /// cost is stored as text.
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: Keys.self)
        let currency = try values.decodeIfPresent(Currency.self, forKey: .currency) ?? .usd
        let costKey: Keys = values.contains(.currency) ? .cost : .costUSD
        let text = try values.decode(String.self, forKey: costKey)
        guard let amount = Self.cost(readFrom: text) else {
            throw DecodingError.dataCorruptedError(
                forKey: costKey, in: values, debugDescription: "not a decimal number written as text: \"\(text)\"")
        }
        self.at = try values.decode(LocalDateTime.self, forKey: .at)
        self.model = try values.decode(String.self, forKey: .model)
        self.usage = try values.decode(Usage.self, forKey: .usage)
        self.cost = Money(amount, currency)
    }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: Keys.self)
        try values.encode(at, forKey: .at)
        try values.encode(model, forKey: .model)
        try values.encode(usage, forKey: .usage)
        try values.encode(costText, forKey: .cost)
        try values.encode(cost.currency, forKey: .currency)
    }

    var costText: String { "\(cost.amount)" }

    /// The rule of the reader, which the writer checks too: ASCII digits with at most one point that has
    /// a digit on each side. `Decimal(string:)` reads a prefix and stops at the first stray character, so
    /// the text is checked first.
    static func cost(readFrom text: String) -> Decimal? {
        let parts = text.split(separator: ".", omittingEmptySubsequences: false)
        guard (1...2).contains(parts.count),
            parts.allSatisfy({ !$0.isEmpty && $0.allSatisfy { $0.isASCII && $0.isNumber } })
        else { return nil }
        return Decimal(string: text)
    }
}

/// The calls made, for the cost totals (R18) and the daily limit (R19). The limit counts the calls to every
/// model together.
public struct CallLog: Equatable, Sendable {
    public static let defaultDailyLimit = 30

    public private(set) var calls: [CallRecord] = []

    public init() {}

    public mutating func add(_ call: CallRecord) {
        calls.append(call)
    }

    public func count(on day: LocalDay) -> Int {
        calls.count { $0.at.day == day }
    }

    /// One total per currency that the day's calls were billed in, in the order of `Currency.allCases`.
    public func totals(on day: LocalDay) -> [Money] {
        totals(of: calls.filter { $0.at.day == day })
    }

    public func totals(inMonthOf day: LocalDay) -> [Money] {
        totals(of: calls.filter { $0.at.day.year == day.year && $0.at.day.month == day.month })
    }

    /// Amounts in two currencies are never added: no exchange rate enters a total.
    private func totals(of calls: [CallRecord]) -> [Money] {
        Currency.allCases.compactMap { currency in
            let billed = calls.filter { $0.cost.currency == currency }
            guard !billed.isEmpty else { return nil }
            return Money(billed.reduce(Decimal.zero) { $0 + $1.cost.amount }, currency)
        }
    }

    /// Throws when the day already has `limit` calls, logged or in flight (R19). A call in flight has no
    /// usage yet, so the caller counts it. The caller passes the limit of the settings.
    public func requireRoom(on day: LocalDay, limit: Int, inFlight: Int) throws(CostError) {
        let used = count(on: day) + inFlight
        guard used < limit else { throw .limitReached(limit: limit, count: used) }
    }
}

extension CallLog: StoredValue {
    private struct File: Codable {
        var version: Int
        var calls: [CallRecord]
    }

    /// A log is checked with the rule of the reader before it is written, as a ledger is: a file that cannot
    /// be read back stops the start for good.
    public func encoded() throws(FormatError) -> Data {
        for (index, call) in calls.enumerated() where CallRecord.cost(readFrom: call.costText) == nil {
            throw FormatError(
                what: "a cost cannot be stored", expected: "ASCII digits with at most one decimal point",
                saw: "\(call.costText) at calls.Index \(index).cost")
        }
        return try StoredFile.encode(File(version: StoredFile.version, calls: calls))
    }

    public init(decoding data: Data) throws(FormatError) {
        self.init()
        self.calls = try StoredFile.decode(File.self, from: data).calls
    }
}
