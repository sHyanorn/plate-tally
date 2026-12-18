import Core
import Foundation
import Testing

@testable import Ledger

private func ledger(_ meals: Meal...) throws -> Ledger {
    var ledger = Ledger()
    for meal in meals { try ledger.add(meal) }
    return ledger
}

private func text(_ file: ExportFile, of ledger: Ledger) throws -> String {
    String(decoding: try file.data(of: ledger), as: UTF8.self)
}

@Suite struct ExportTests {
    @Test func theFilesAreNamedWithTheDayOfTheExport() throws {
        let day = try LocalDay("2026-12-18")
        #expect(ExportFile.meals.name(on: day) == "plate-tally-meals-2026-12-18.json")
        #expect(ExportFile.dayTotals.name(on: day) == "plate-tally-days-2026-12-18.csv")
    }

    /// The exported file is read by the loader that reads meals.json at the start, and gives the same ledger.
    @Test func theMealsFileReadsBackAsTheLedgerThroughTheAppsLoader() throws {
        let hard = FoodItem(name: "caf\u{E9}, \"x\" \u{1F600}", grams: 33.333333333333336, kcal: 0.1 + 0.2)
        let saved = try ledger(
            try meal([rice, hard], id: 1), try meal([peas], id: 2, at: "2026-11-24T08:00"),
            try meal([melon], id: 3, at: "2025-12-31T23:59"))
        let url = FileManager.default.temporaryDirectory.appending(path: "export-\(UUID().uuidString).json")
        defer { try? FileManager.default.removeItem(at: url) }
        try ExportFile.meals.data(of: saved).write(to: url)
        #expect(try FileStore<Ledger>(url: url).load() == saved)
        #expect(try ExportFile.meals.data(of: saved) == saved.encoded())
    }

    @Test func theDayTotalsAreOneRowPerDayWithAMealOldestFirst() throws {
        let saved = try ledger(
            try meal([melon], id: 1, at: "2026-11-24T19:00"), try meal([rice, peas], id: 2, at: "2025-12-31T23:59"),
            try meal([peas], id: 3, at: "2026-11-24T08:00"), try meal([rice], id: 4, at: "2026-11-23T12:30"),
            try meal([melon], id: 5, at: "2026-11-23T12:30"))
        #expect(
            try text(.dayTotals, of: saved)
                == "date,meals,kcal\r\n2025-12-31,1,259\r\n2026-11-23,2,255\r\n2026-11-24,2,124\r\n")
    }

    /// Each figure reads back as the Double the day view and the history show, to the last bit. The days between
    /// two meals have no row, and a name with a comma or a quote does not reach the file.
    @Test func eachRowHoldsTheMealsAndTheIntakeOfItsDay() throws {
        let bites = [0.1, 0.2, 0.3].map { FoodItem(name: "bite, \"small\"", grams: 1, kcal: $0) }
        let saved = try ledger(
            try meal([bites[2]], id: 1, at: "2026-11-23T20:00"), try meal([bites[0]], id: 2, at: "2026-11-23T08:00"),
            try meal([bites[1]], id: 3, at: "2026-11-23T12:00"),
            try meal([FoodItem(name: "rice, \"fried\"", grams: 151, kcal: 196.3)], id: 4, at: "2026-11-27T12:00"))
        let lines = try text(.dayTotals, of: saved).components(separatedBy: "\r\n")
        #expect(lines.first == "date,meals,kcal")
        #expect(lines.last == "")
        let rows = lines.dropFirst().dropLast().map { $0.split(separator: ",", omittingEmptySubsequences: false) }
        #expect(rows.map(\.count) == [3, 3])
        let days = try rows.map { try LocalDay(String($0[0])) }
        #expect(days == [try LocalDay("2026-11-23"), try LocalDay("2026-11-27")])
        for (row, day) in zip(rows, days) {
            #expect(Int(row[1]) == saved.meals(on: day).count)
            #expect(Double(row[2]) == saved.intake(on: day))
        }
        #expect(rows[0][2] == "0.6000000000000001")
    }

    @Test func anEmptyLedgerExportsTheHeaderOnly() throws {
        #expect(try text(.dayTotals, of: Ledger()) == "date,meals,kcal\r\n")
        #expect(try text(.meals, of: Ledger()) == #"{"meals":[],"version":1}"#)
    }
}
