import Core
import Estimation
import Foundation
import Testing

@testable import Cost

private let sonnet = "claude-sonnet-5-5"

private func day(_ text: String) throws -> LocalDay { try LocalDay(text) }

private func call(_ at: String, input: Int = 1000, output: Int = 100) throws -> CallRecord {
    try CallRecord(at: LocalDateTime(at), model: sonnet, usage: Usage(inputTokens: input, outputTokens: output))
}

/// 1,000 input and 100 output tokens: 0.002 + 0.001.
private let usd003 = decimal("0.003")

private func log(_ calls: CallRecord...) -> CallLog {
    var log = CallLog()
    for call in calls { log.add(call) }
    return log
}

@Suite struct CallRecordTests {
    @Test func theCostIsWorkedOutFromTheUsageAndTheTable() throws {
        let record = try call("2026-11-23T12:30", input: 566, output: 107)
        #expect(record.cost == Money(decimal("0.002202"), .usd))
        #expect(record.usage == Usage(inputTokens: 566, outputTokens: 107))
    }

    /// The reply carries the usage, and a failed call has no reply, so there is nothing to put in a record.
    @Test func aCallThatFailsWithAnHTTPErrorGivesNoReplyAndNoUsage() {
        let body = Data(#"{"error":{"type":"api_error","message":"Internal server error"}}"#.utf8)
        let error = #expect(throws: EstimationError.self) { try Estimation.read(status: 500, body: body) }
        #expect(error?.reason == .http)
    }

    @Test func aCallToAnUnknownModelHasNoRecord() throws {
        #expect(throws: CostError.self) {
            try CallRecord(at: LocalDateTime("2026-11-23T12:30"), model: "no-such-model", usage: Usage(inputTokens: 1, outputTokens: 1))
        }
    }
}

@Suite struct TotalsTests {
    @Test func aNewLogHasNoCallsAndNoCost() throws {
        let empty = CallLog()
        #expect(empty.count(on: try day("2026-11-23")) == 0)
        #expect(empty.totals(on: try day("2026-11-23")) == [])
        #expect(empty.totals(inMonthOf: try day("2026-11-23")) == [])
    }

    @Test func aDayCountsAndSumsItsOwnCalls() throws {
        let calls = log(
            try call("2026-11-23T08:00"), try call("2026-11-23T12:30", input: 566, output: 107),
            try call("2026-11-24T08:00"))
        #expect(calls.count(on: try day("2026-11-23")) == 2)
        #expect(calls.totals(on: try day("2026-11-23")) == [Money(usd003 + decimal("0.002202"), .usd)])
        #expect(calls.count(on: try day("2026-11-24")) == 1)
        #expect(calls.totals(on: try day("2026-11-24")) == [Money(usd003, .usd)])
    }

    @Test func aDayIsAYearAMonthAndADayNotOnlyADayOfTheMonth() throws {
        let calls = log(try call("2026-11-23T12:00"), try call("2026-12-23T12:00"), try call("2025-11-23T12:00"))
        #expect(calls.count(on: try day("2026-11-23")) == 1)
        #expect(calls.totals(on: try day("2026-11-23")) == [Money(usd003, .usd)])
    }

    @Test func aCallBelongsToTheDayOfItsLocalTimeAcrossMidnight() throws {
        let calls = log(try call("2026-11-23T23:59"), try call("2026-11-24T00:00"), try call("2026-11-24T00:01"))
        #expect(calls.count(on: try day("2026-11-23")) == 1)
        #expect(calls.count(on: try day("2026-11-24")) == 2)
        #expect(calls.totals(on: try day("2026-11-24")) == [Money(usd003 * 2, .usd)])
    }

    @Test func aMonthHoldsEveryDayOfThatMonthAndNoOtherMonth() throws {
        let calls = log(
            try call("2026-10-31T23:59"), try call("2026-11-01T00:00"), try call("2026-11-15T12:00"),
            try call("2026-11-30T23:59"), try call("2026-12-01T00:00"))
        for anyDay in ["2026-11-01", "2026-11-15", "2026-11-30"] {
            #expect(calls.totals(inMonthOf: try day(anyDay)) == [Money(usd003 * 3, .usd)], "from \(anyDay)")
        }
        #expect(calls.totals(inMonthOf: try day("2026-12-31")) == [Money(usd003, .usd)])
        #expect(calls.totals(inMonthOf: try day("2026-10-01")) == [Money(usd003, .usd)])
    }

    @Test func aMonthOfAnotherYearIsAnotherMonth() throws {
        let calls = log(try call("2025-11-23T12:00"), try call("2026-11-23T12:00"), try call("2026-11-24T12:00"))
        #expect(calls.totals(inMonthOf: try day("2026-11-01")) == [Money(usd003 * 2, .usd)])
        #expect(calls.totals(inMonthOf: try day("2025-11-30")) == [Money(usd003, .usd)])
    }

    /// One line per currency, USD first: no exchange rate enters a total (D032).
    @Test func callsToTwoModelsGiveOneTotalPerCurrency() throws {
        let kimi = try CallRecord(
            at: LocalDateTime("2026-11-23T09:00"), model: "kimi-k3.1-pro", usage: Usage(inputTokens: 1000, outputTokens: 100))
        let calls = log(kimi, try call("2026-11-23T08:00"), kimi, try call("2026-11-30T08:00"))
        let cny = decimal("0.0198")  // 1,000 x 13 + 100 x 68 per million
        #expect(calls.totals(on: try day("2026-11-23")) == [Money(usd003, .usd), Money(cny * 2, .cny)])
        #expect(calls.totals(on: try day("2026-11-30")) == [Money(usd003, .usd)])
        #expect(calls.totals(inMonthOf: try day("2026-11-01")) == [Money(usd003 * 2, .usd), Money(cny * 2, .cny)])
        #expect(log(kimi).totals(on: try day("2026-11-23")) == [Money(cny, .cny)])
    }

    @Test func theYearEndFallsInTwoMonths() throws {
        let calls = log(try call("2026-12-31T23:59"), try call("2027-01-01T00:00"))
        #expect(calls.totals(inMonthOf: try day("2026-12-15")) == [Money(usd003, .usd)])
        #expect(calls.totals(inMonthOf: try day("2027-01-15")) == [Money(usd003, .usd)])
    }
}

@Suite struct LimitTests {
    private func callsToday(_ count: Int) throws -> CallLog {
        var log = CallLog()
        for minute in 0..<count { log.add(try call("2026-11-23T10:\(String(format: "%02d", minute))")) }
        return log
    }

    @Test func theDefaultLimitIs30() {
        #expect(CallLog.defaultDailyLimit == 30)
    }

    @Test func the30thCallIsAllowedAndThe31stRefused() throws {
        let today = try day("2026-11-23")
        #expect(throws: Never.self) { try self.callsToday(29).requireRoom(on: today, limit: CallLog.defaultDailyLimit, inFlight: 0) }
        let error = #expect(throws: CostError.self) {
            try self.callsToday(30).requireRoom(on: today, limit: CallLog.defaultDailyLimit, inFlight: 0)
        }
        #expect(error == .limitReached(limit: 30, count: 30))
        #expect(error?.description == "the daily call limit is reached: expected fewer than 30 calls today, saw 30 calls")
    }

    @Test func theLimitComesFromTheCaller() throws {
        let today = try day("2026-11-23")
        #expect(throws: CostError.limitReached(limit: 5, count: 5)) { try self.callsToday(5).requireRoom(on: today, limit: 5, inFlight: 0) }
        #expect(throws: Never.self) { try self.callsToday(5).requireRoom(on: today, limit: 6, inFlight: 0) }
        #expect(throws: CostError.limitReached(limit: 0, count: 0)) { try CallLog().requireRoom(on: today, limit: 0, inFlight: 0) }
    }

    @Test func theLimitCountsOnlyTheDayAsked() throws {
        let full = try callsToday(30)
        #expect(throws: Never.self) { try full.requireRoom(on: try day("2026-11-24"), limit: 30, inFlight: 0) }
        #expect(throws: Never.self) { try full.requireRoom(on: try day("2026-11-22"), limit: 30, inFlight: 0) }
    }

    /// A call in flight has no record yet and counts all the same, so overlapping analyses share the limit.
    @Test func callsInFlightCountWithTheLoggedOnes() throws {
        let today = try day("2026-11-23")
        #expect(throws: Never.self) { try self.callsToday(4).requireRoom(on: today, limit: 5, inFlight: 0) }
        #expect(throws: CostError.limitReached(limit: 5, count: 5)) {
            try self.callsToday(4).requireRoom(on: today, limit: 5, inFlight: 1)
        }
    }

    /// One count over both models: the limit is on calls, whichever model they go to.
    @Test func theLimitCountsTheCallsToEveryModel() throws {
        var calls = try callsToday(2)
        calls.add(
            try CallRecord(
                at: LocalDateTime("2026-11-23T11:00"), model: "kimi-k3.1-pro", usage: Usage(inputTokens: 1, outputTokens: 1)))
        #expect(calls.count(on: try day("2026-11-23")) == 3)
        #expect(throws: CostError.limitReached(limit: 3, count: 3)) {
            try calls.requireRoom(on: try day("2026-11-23"), limit: 3, inFlight: 0)
        }
    }

    @Test func callsPastTheLimitAreStillCounted() throws {
        #expect(try callsToday(31).count(on: try day("2026-11-23")) == 31)
    }
}

@Suite struct CallLogFileTests {
    private let oneCall =
        #"{"calls":[{"at":"2026-11-23T12:30","cost":"0.002202","currency":"USD","model":"claude-sonnet-5-5","usage":{"cacheCreation1hInputTokens":0,"cacheCreationInputTokens":0,"cacheReadInputTokens":0,"inputTokens":566,"outputTokens":107}}],"version":1}"#
    /// A call as the app wrote it before the second model (D032): the cost in USD under costUSD, no cache counts.
    private let oldCall =
        #"{"calls":[{"at":"2026-11-23T12:30","costUSD":"0.002202","model":"claude-sonnet-5-5","usage":{"inputTokens":566,"outputTokens":107}}],"version":1}"#

    @Test func theFileIsTheDocumentedJSONWithTheCostAsText() throws {
        let data = try log(try call("2026-11-23T12:30", input: 566, output: 107)).encoded()
        #expect(String(decoding: data, as: UTF8.self) == oneCall)
    }

    @Test func anOldCallLogReadsAsUSDWithoutCacheCountsAndIsWrittenInTheNewForm() throws {
        let old = try CallLog(decoding: Data(oldCall.utf8))
        #expect(old.calls == [try call("2026-11-23T12:30", input: 566, output: 107)])
        #expect(old.calls.first?.cost == Money(decimal("0.002202"), .usd))
        #expect(String(decoding: try old.encoded(), as: UTF8.self) == oneCall)
    }

    /// A log of the build before D061 keeps its Sonnet calls as they are, and Opus calls join them: each keeps
    /// its model, its price and its sum, and the totals add both.
    @Test func aLogWithCallsOfBothClaudeModelsKeepsEachAndAddsUp() throws {
        var log = try CallLog(decoding: Data(oneCall.utf8))
        let usage = Usage(inputTokens: 566, outputTokens: 107)
        log.add(try CallRecord(at: LocalDateTime("2026-11-23T19:00"), model: "claude-opus-5-6", usage: usage))
        let again = try CallLog(decoding: log.encoded())
        #expect(again == log)
        #expect(again.calls.map(\.model) == [sonnet, "claude-opus-5-6"])
        #expect(again.calls.map(\.cost) == [Money(decimal("0.002202"), .usd), Money(decimal("0.004404"), .usd)])
        #expect(again.totals(on: try day("2026-11-23")) == [Money(decimal("0.006606"), .usd)])
        #expect(again.totals(inMonthOf: try day("2026-11-23")) == [Money(decimal("0.006606"), .usd)])
    }

    @Test func anOldCostThatIsNotPlainDecimalTextIsRefusedAtItsPlace() {
        let text = oldCall.replacingOccurrences(of: "0.002202", with: "abc")
        let error = #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
        #expect(error?.description.hasSuffix(#""abc" at calls.Index 0.costUSD"#) == true)
    }

    @Test func aKimiCallIsStoredInCNYWithItsCacheCounts() throws {
        let usage = Usage(inputTokens: 95, outputTokens: 32, cacheCreationInputTokens: 512)
        let saved = log(try CallRecord(at: LocalDateTime("2026-11-23T12:30"), model: "kimi-k3.1-pro", usage: usage))
        let text = String(decoding: try saved.encoded(), as: UTF8.self)
        #expect(
            text
                == #"{"calls":[{"at":"2026-11-23T12:30","cost":"0.010067","currency":"CNY","model":"kimi-k3.1-pro","usage":{"cacheCreation1hInputTokens":0,"cacheCreationInputTokens":512,"cacheReadInputTokens":0,"inputTokens":95,"outputTokens":32}}],"version":1}"#
        )
        #expect(try CallLog(decoding: Data(text.utf8)) == saved)
    }

    @Test func aCurrencyTheAppDoesNotKnowIsRefused() {
        let text = oneCall.replacingOccurrences(of: #""USD""#, with: #""EUR""#)
        #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
    }

    @Test func anEmptyLogIsAVersionAndAnEmptyList() throws {
        #expect(String(decoding: try CallLog().encoded(), as: UTF8.self) == #"{"calls":[],"version":1}"#)
    }

    @Test func aLogRoundTripsWithItsExactCosts() throws {
        let saved = log(try call("2026-11-23T12:30", input: 566, output: 107), try call("2026-11-24T00:00", input: 1, output: 0))
        let again = try CallLog(decoding: saved.encoded())
        #expect(again == saved)
        #expect(again.totals(inMonthOf: try day("2026-11-23")) == [Money(decimal("0.002202") + decimal("0.000002"), .usd)])
        #expect(try again.encoded() == saved.encoded())
    }

    @Test func aReadLogCountsAndLimitsAsBefore() throws {
        let again = try CallLog(decoding: Data(oneCall.utf8))
        #expect(again.count(on: try day("2026-11-23")) == 1)
        #expect(throws: CostError.limitReached(limit: 1, count: 1)) { try again.requireRoom(on: try day("2026-11-23"), limit: 1, inFlight: 0) }
    }

    /// A price that changes later must not change what an old call cost.
    @Test func aStoredCostIsKeptNotWorkedOutAgain() throws {
        let text = oneCall.replacingOccurrences(of: "0.002202", with: "9.99")
        #expect(try CallLog(decoding: Data(text.utf8)).calls.first?.cost == Money(decimal("9.99"), .usd))
    }

    @Test func aFileOfAnotherVersionIsRefusedWithBothVersions() {
        let error = #expect(throws: FormatError.self) { try CallLog(decoding: Data(#"{"calls":[],"version":2}"#.utf8)) }
        #expect(error?.description == "the file has another version: expected version 1, saw version 2")
    }

    /// A log is checked with the rule of the reader before it is written, as a ledger is: a file that
    /// cannot be read back stops the next start for good.
    @Test func aCostThatTheReaderWouldRefuseIsNotWritten() throws {
        var log = CallLog()
        log.add(try CallRecord(at: LocalDateTime("2026-11-23T12:30"), model: sonnet, usage: Usage(inputTokens: -1, outputTokens: 0)))
        let error = #expect(throws: FormatError.self) { try log.encoded() }
        #expect(error?.description == "a cost cannot be stored: expected ASCII digits with at most one decimal point, saw -0.000002 at calls.Index 0.cost")
    }

    @Test(arguments: ["abc", "", "1.5x", "-1", "1e3", "1.2.3", ".5", "5.", "+1", " 1", "\u{661}\u{662}", "NaN"])
    func aCostThatIsNotPlainDecimalTextIsRefused(cost: String) {
        let text = oneCall.replacingOccurrences(of: "0.002202", with: cost)
        #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
    }

    @Test(arguments: ["0", "12", "0.002202", "0.000002", "1234.5678"])
    func aPlainDecimalCostIsRead(cost: String) throws {
        let text = oneCall.replacingOccurrences(of: "0.002202", with: cost)
        #expect(try CallLog(decoding: Data(text.utf8)).calls.first?.cost == Money(decimal(cost), .usd))
    }

    @Test func aCostThatIsNotTextSaysSoAtItsPlace() {
        let text = oneCall.replacingOccurrences(of: "0.002202", with: "abc")
        let error = #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
        #expect(
            error?.description
                == #"the file cannot be read: expected the format of version 1, saw not a decimal number written as text: "abc" at calls.Index 0.cost"#
        )
    }

    @Test func aBadDateIsReportedWithItsPlaceInTheFile() {
        let text = oneCall.replacingOccurrences(of: "2026-11-23T12:30", with: "2026-02-30T12:00")
        let error = #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
        #expect(
            error?.description
                == #"the file cannot be read: expected the format of version 1, saw not a calendar day and time written as YYYY-MM-DDTHH:MM: "2026-02-30T12:00" at calls.Index 0.at"#
        )
    }

    @Test func aCostWrittenAsANumberIsRefused() {
        let text = oneCall.replacingOccurrences(of: #""0.002202""#, with: "0.002202")
        #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
    }

    @Test(arguments: [
        "", "[]", "{}", #"{"calls":[]}"#, #"{"version":1}"#, #"{"version":1,"calls":{}}"#, #"{"version":1,"calls":[{}]}"#,
        #"{"version":1,"calls":[{"at":"2026-13-01T00:00","costUSD":"1","model":"m","usage":{"inputTokens":1,"outputTokens":1}}]}"#,
        #"{"version":1,"calls":[{"at":"2026-11-23T12:30","costUSD":"1","model":"m","usage":{"inputTokens":"1","outputTokens":1}}]}"#,
    ])
    func aFileThatIsNotTheFormatIsRefused(text: String) {
        #expect(throws: FormatError.self) { try CallLog(decoding: Data(text.utf8)) }
    }
}
