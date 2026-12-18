import Core
import CoreTransferable
import Foundation
import Ledger
import Testing

@testable import PlateTally

/// The share sheet copies each file of the export from where the item writes it.
@Suite struct ExportItemTests {
    @Test func eachFileIsWrittenUnderItsNameWithItsBytes() throws {
        var ledger = Ledger()
        let rice = FoodItem(name: "rice", grams: 150, kcal: 195)
        try ledger.add(Meal(id: UUID(), at: LocalDateTime("2026-12-17T12:30"), items: [rice]))
        let day = try LocalDay("2026-12-18")
        for file in ExportFile.allCases {
            let sent = try ExportItem(file: file, ledger: ledger, day: day).written()
            #expect(sent.file.lastPathComponent == file.name(on: day))
            #expect(try Data(contentsOf: sent.file) == file.data(of: ledger))
        }
    }
}
