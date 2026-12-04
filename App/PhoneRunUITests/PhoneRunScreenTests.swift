import PhoneRun
import XCTest

/// The measurement app's screen, checked by the texts of ScreenText and kept as screenshots.
@MainActor
final class PhoneRunScreenTests: XCTestCase {
    override func setUp() async throws {
        continueAfterFailure = false
    }

    func testTheFirstLaunchShowsTheProgressAndStart() {
        let app = XCUIApplication()
        app.launch()
        let progress = ScreenText.progress(RunState(log: [], records: [:]))
        XCTAssertTrue(app.staticTexts[progress].waitForExistence(timeout: 10))
        XCTAssertTrue(app.buttons[ScreenText.start].exists)
        snap("phone-run-first-launch")
    }

    private func snap(_ name: String) {
        let screenshot = XCUIScreen.main.screenshot()
        let attachment = XCTAttachment(screenshot: screenshot)
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
        guard let folder = ProcessInfo.processInfo.environment["SCREENSHOT_DIR"] else { return }
        do {
            let directory = URL(fileURLWithPath: folder, isDirectory: true)
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try screenshot.pngRepresentation.write(to: directory.appending(path: "\(name).png"))
        } catch {
            XCTFail("screenshot \(name): expected a PNG written to \(folder), saw \(error)")
        }
    }
}
