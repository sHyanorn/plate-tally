import PhoneRun
import XCTest

/// The measurement app's screen in each state, checked by the texts of ScreenText and kept as screenshots. The app
/// runs on PhoneRunHarness: a stand-in client and downloads, readings from the launch arguments.
@MainActor
final class PhoneRunScreenTests: XCTestCase {
    override func setUp() async throws {
        continueAfterFailure = false
    }

    func testAStartRunsTheTrialAndTheRunToTheEndAndOffersExport() {
        let app = launch()
        XCTAssertTrue(app.staticTexts["Trial: 0 of 11"].waitForExistence(timeout: 10))
        snap("phone-run-first-launch")
        app.buttons[ScreenText.start].tap()
        XCTAssertTrue(app.buttons[ScreenText.pause].waitForExistence(timeout: 10))
        snap("phone-run-calling")
        XCTAssertTrue(app.staticTexts["Run ended: 300 of 300"].waitForExistence(timeout: 300))
        XCTAssertTrue(app.buttons[ScreenText.export].exists)
        XCTAssertFalse(app.buttons[ScreenText.start].exists)
        snap("phone-run-ended")
    }

    func testRule8StopsTheRunAndTheOwnerEndsIt() {
        let app = launch(["-ui-memory", "900000000"])
        app.buttons[ScreenText.start].tap()
        let stop = "Stopped by rule 8: 0.83 GiB of memory available, below 1 GiB"
        XCTAssertTrue(app.staticTexts[stop].waitForExistence(timeout: 30))
        XCTAssertTrue(app.buttons[ScreenText.continueRun].exists)
        snap("phone-run-rule-8")
        app.buttons[ScreenText.endRun].tap()
        let alert = app.alerts[ScreenText.endRunQuestion]
        XCTAssertTrue(alert.waitForExistence(timeout: 5))
        XCTAssertTrue(alert.buttons[ScreenText.cancel].exists)
        snap("phone-run-end-question")
        alert.buttons[ScreenText.endRun].tap()
        XCTAssertTrue(app.staticTexts["Run ended: 0 of 300"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.buttons[ScreenText.export].exists)
        snap("phone-run-ended-by-owner")
    }

    func testRule11HoldsTheCallsOnALowBattery() {
        let app = launch(["-ui-battery", "0.27"])
        app.buttons[ScreenText.start].tap()
        let hold = "Battery 27% and not charging (rule 11). Press Start when it charges."
        XCTAssertTrue(app.staticTexts[hold].waitForExistence(timeout: 30))
        XCTAssertTrue(app.buttons[ScreenText.start].exists)
        snap("phone-run-rule-11")
    }

    func testRule10WaitsWhileThePhoneIsCritical() {
        let app = launch(["-ui-heat"])
        app.buttons[ScreenText.start].tap()
        XCTAssertTrue(app.staticTexts["Waiting (rule 10): thermal state critical"].waitForExistence(timeout: 30))
        XCTAssertTrue(app.buttons[ScreenText.pause].exists)
        snap("phone-run-rule-10")
        app.buttons[ScreenText.pause].tap()
        XCTAssertTrue(app.buttons[ScreenText.start].waitForExistence(timeout: 5))
    }

    /// Pressed during the second call, which starts as the first call's record shows in the count.
    func testPauseTakesEffectAfterTheCallInFlight() {
        let app = launch(["-ui-delay", "3"])
        app.buttons[ScreenText.start].tap()
        XCTAssertTrue(app.staticTexts["Trial: 1 of 11"].waitForExistence(timeout: 30))
        app.buttons[ScreenText.pause].tap()
        XCTAssertTrue(app.staticTexts[ScreenText.pausing].waitForExistence(timeout: 2))
        snap("phone-run-pausing")
        XCTAssertTrue(app.buttons[ScreenText.start].waitForExistence(timeout: 10))
        XCTAssertTrue(app.staticTexts["Trial: 2 of 11"].exists)
    }

    /// The home button during the second call: it writes no record, and the calls go on only after Start.
    func testLeavingTheForegroundInterruptsTheCall() {
        let app = launch(["-ui-delay", "4"])
        app.buttons[ScreenText.start].tap()
        XCTAssertTrue(app.staticTexts["Trial: 1 of 11"].waitForExistence(timeout: 30))
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(app.buttons[ScreenText.start].waitForExistence(timeout: 15))
        XCTAssertTrue(app.staticTexts["Trial: 1 of 11"].exists)
        snap("phone-run-interrupted")
    }

    func testAWrongImageRefusesTheStartAndTheNextStartGoesOn() {
        let app = launch(["-ui-wrong-image"])
        app.buttons[ScreenText.start].tap()
        let wrong = NSPredicate(format: "label BEGINSWITH 'Wrong file: expected SHA-256 7d986c45… for dish_1557936555.png'")
        XCTAssertTrue(app.staticTexts.matching(wrong).firstMatch.waitForExistence(timeout: 30))
        snap("phone-run-wrong-image")
        app.buttons[ScreenText.start].tap()
        XCTAssertTrue(app.buttons[ScreenText.pause].waitForExistence(timeout: 30))
    }

    func testALoadOffTheGPUStopsTheCellAsNotRun() {
        let app = launch(["-ui-cpu"])
        app.buttons[ScreenText.start].tap()
        let notRun = NSPredicate(format: "label BEGINSWITH 'Not run: Placement: expected 33 of 33 layers'")
        XCTAssertTrue(app.staticTexts.matching(notRun).firstMatch.waitForExistence(timeout: 30))
        XCTAssertTrue(app.buttons[ScreenText.export].exists)
        snap("phone-run-not-run")
    }

    func testABuildWithoutBuildInformationMakesNoCall() {
        let app = launch(["-ui-no-build-info"])
        XCTAssertTrue(app.staticTexts[ScreenText.noBuildInformation].waitForExistence(timeout: 10))
        XCTAssertFalse(app.buttons[ScreenText.start].exists)
        snap("phone-run-no-build-information")
    }

    private func launch(_ options: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-test"] + options
        app.launch()
        return app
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
