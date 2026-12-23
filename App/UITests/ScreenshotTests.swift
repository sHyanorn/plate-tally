import XCTest

/// Drives each screen and state of the app, checks what it shows, and keeps a screenshot of it in light and
/// dark. The app runs on the options of UITestHarness: no network, no key, a fixed clock.
@MainActor
final class ScreenshotTests: XCTestCase {
    override func setUp() async throws {
        continueAfterFailure = false
    }

    // MARK: Day

    func testTheEmptyDayAndTheRefusalWithoutAKey() {
        eachAppearance { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("intake", in: app), "0 kcal")
            XCTAssertTrue(app.buttons["add-profile"].exists)
            snap("day-empty", look)

            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            XCTAssertFalse(app.buttons["history-row"].exists)
            snap("history-empty", look)
            tapAgainIfNotTaken(app.navigationBars.buttons.firstMatch) {
                app.staticTexts["history-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForNonExistence(timeout: 5))

            let alert = app.alerts["No API key"]
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { alert.waitForExistence(timeout: $0) }
            XCTAssertTrue(alert.waitForExistence(timeout: 5))
            XCTAssertTrue(alert.buttons["Open settings"].exists)
            let threeParts = NSPredicate(format: "label CONTAINS 'expected'")
            XCTAssertFalse(alert.staticTexts.matching(threeParts).firstMatch.exists)
            snap("refusal-no-key", look)
        }
    }

    func testTheDayWithMeals() {
        eachAppearance(["-ui-key", "-ui-profile", "-ui-seed"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            // 160 + 105 + 195 + 165 + 31 kcal, and 2555.5625 kcal of expenditure for the test vector.
            XCTAssertEqual(figure("intake", in: app), "≈ 656 kcal")
            XCTAssertEqual(figure("expenditure", in: app), "≈ 2,556 kcal")
            // VoiceOver stops once on each block and reads its label and then its figure. The texts inside the
            // block stay visible to a UI test, which lists them although VoiceOver does not visit them.
            XCTAssertEqual(energy("intake", in: app).label, "Intake")
            XCTAssertEqual(energy("expenditure", in: app).label, "Expenditure")
            // A card leads with the time and the number of items (D049).
            let rows = app.descendants(matching: .any).matching(identifier: "meal-row")
            XCTAssertTrue(rows.element(boundBy: 0).label.contains("2 items"))
            XCTAssertTrue(rows.element(boundBy: 1).label.contains("3 items"))
            XCTAssertTrue(rows.element(boundBy: 1).label.contains("Broccoli"))
            snap("day-meals", look)
        }
        // At an accessibility text size the tag and the expenditure stack.
        let largest = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXL"]
        eachAppearance(["-ui-key", "-ui-profile", "-ui-seed"] + largest, looks: ["light"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("intake", in: app), "≈ 656 kcal")
            snap("day-meals-ax", look)
        }
    }

    /// Today offers the ways to log a meal at once: the camera in the middle, the library and the converter on
    /// either side, or the camera below the two when one row does not fit (D048). The simulator has no camera, so
    /// `-ui-camera` shows its button for the picture of the layout. In Chinese at the default size the three fit
    /// one row, and the row is chosen only when the camera's label fits whole.
    func testTodayOffersThePhotoEntriesAtOnce() {
        let options = ["-ui-key", "-ui-profile", "-ui-seed", "-ui-camera"]
        let chinese = ["-ui-language", "zh"]
        let largest = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXL"]
        let runs: [(options: [String], looks: [String], name: String, suffix: String, oneRow: Bool)] = [
            (options, ["light", "dark"], "day-entries", "", false),
            (options + chinese, ["light"], "day-entries", "-zh", true),
            (options + largest, ["light"], "day-entries-ax", "", false),
            (options + chinese + largest, ["light"], "day-entries-ax", "-zh", false),
        ]
        for run in runs {
            eachAppearance(run.options, looks: run.looks) { app, look in
                let camera = app.buttons["take-photo"]
                XCTAssertTrue(camera.waitForExistence(timeout: 10))
                let photos = app.buttons["choose-photo"].frame
                let manual = app.buttons["log-by-hand"].frame
                let between = camera.frame.minX >= photos.maxX && camera.frame.maxX <= manual.minX
                let below = camera.frame.minY >= max(photos.maxY, manual.maxY)
                XCTAssertTrue(between || below, "camera \(camera.frame), photos \(photos), by hand \(manual)")
                if run.oneRow {
                    XCTAssertTrue(between, "one row expected: camera \(camera.frame), by hand \(manual)")
                }
                // The two quiet buttons always share a row, and in one row the camera is the widest.
                XCTAssertEqual(photos.midY, manual.midY, accuracy: 1)
                if between {
                    XCTAssertGreaterThan(camera.frame.width, max(photos.width, manual.width))
                }
                snap(run.name, look + run.suffix)
            }
        }
    }

    /// The clock starts 30 s before midnight. The open day moves on to the new one, which has no meals yet.
    func testTheDayMovesOnAtMidnight() {
        eachAppearance(["-ui-seed", "-ui-midnight"], looks: ["light"]) { app, _ in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("intake", in: app), "≈ 656 kcal")
            XCTAssertTrue(waitForFigure("intake", in: app, "0 kcal", timeout: 60))
            XCTAssertEqual(app.staticTexts["day-title"].label, "Today")
            XCTAssertFalse(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch.exists)
        }
    }

    // MARK: History

    /// The history lists the days with meals, newest first; a past day opens with its meals, and Today goes back
    /// to the start (R28).
    func testTheHistoryOpensPastDays() {
        eachAppearance(["-ui-key", "-ui-profile", "-ui-seed"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            let rows = app.buttons.matching(identifier: "history-row")
            XCTAssertEqual(rows.count, 3)
            XCTAssertTrue(rows.element(boundBy: 0).label.contains("Today"))
            XCTAssertTrue(rows.element(boundBy: 0).label.contains("2 meals"))
            XCTAssertTrue(rows.element(boundBy: 0).label.contains("≈ 656 kcal"))
            XCTAssertTrue(rows.element(boundBy: 1).label.contains("1 meal"))
            XCTAssertFalse(rows.element(boundBy: 1).label.contains("1 meals"))
            XCTAssertFalse(rows.element(boundBy: 1).label.contains("2026"))
            XCTAssertTrue(rows.element(boundBy: 2).label.contains("2025"))
            snap("history", look)

            tapAgainIfNotTaken(rows.element(boundBy: 1)) {
                app.staticTexts["history-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForNonExistence(timeout: 5))
            XCTAssertNotEqual(app.staticTexts["day-title"].label, "Today")
            XCTAssertEqual(figure("intake", in: app), "≈ 480 kcal")
            XCTAssertEqual(app.descendants(matching: .any).matching(identifier: "meal-row").count, 1)
            XCTAssertFalse(app.buttons["choose-photo"].exists)
            // The expenditure of a past day is that of the current profile (D030).
            XCTAssertEqual(figure("expenditure", in: app), "≈ 2,556 kcal")
            snap("history-day", look)

            tapAgainIfNotTaken(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch) {
                app.staticTexts["meal-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 480 kcal")
            tapAgainIfNotTaken(app.navigationBars.buttons.firstMatch) {
                app.staticTexts["meal-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForNonExistence(timeout: 5))
            XCTAssertEqual(figure("intake", in: app), "≈ 480 kcal")

            tapAgainIfNotTaken(app.navigationBars.buttons.firstMatch) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            tapAgainIfNotTaken(app.buttons.matching(identifier: "history-row").element(boundBy: 0)) {
                app.buttons["choose-photo"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.buttons["choose-photo"].waitForExistence(timeout: 5))
            XCTAssertEqual(app.staticTexts["day-title"].label, "Today")
            XCTAssertEqual(figure("intake", in: app), "≈ 656 kcal")
        }
        // At an accessibility text size the date of another year still shows whole (D049).
        let largest = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXL"]
        eachAppearance(["-ui-seed"] + largest, looks: ["light"]) { app, look in
            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            let rows = app.buttons.matching(identifier: "history-row")
            XCTAssertEqual(rows.count, 3)
            XCTAssertTrue(rows.element(boundBy: 2).label.contains("2025"))
            snap("history-ax", look)
        }
    }

    // MARK: Analysis, items, saving

    func testAnalyzeEditSaveAndDelete() {
        eachAppearance(["-ui-key", "-ui-profile"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("expenditure", in: app), "≈ 2,556 kcal")
            snap("day-profile", look)

            analyzePhoto(in: app)

            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 360 kcal")
            XCTAssertTrue(app.staticTexts["Billed $0.0070"].exists)
            snap("meal-draft", look)

            // The photo is small and whole beside its cost; a tap opens it to the width of the screen, another
            // closes it (D050).
            let photo = app.buttons["meal-photo"]
            XCTAssertEqual(photo.label, "View photo")
            XCTAssertLessThan(photo.frame.width, 120)
            photo.tap()
            XCTAssertTrue(waitForLabel(of: photo, "Collapse photo"))
            XCTAssertTrue(waitUntil { photo.frame.width > 300 }, "open photo \(photo.frame)")
            snap("meal-photo-open", look)
            photo.tap()
            XCTAssertTrue(waitForLabel(of: photo, "View photo"))
            XCTAssertTrue(waitUntil { photo.frame.width < 120 }, "closed photo \(photo.frame)")

            // R10: 150 g to 300 g scales 195 kcal to 390 kcal.
            let grams = app.textFields["item-grams"]
            tapAgainIfNotTaken(app.buttons["item-0"]) { grams.waitForExistence(timeout: $0) }
            XCTAssertTrue(grams.waitForExistence(timeout: 5))
            snap("item-edit", look)
            replaceText(of: grams, with: "300")
            snap("item-edit-scaled", look)
            XCTAssertEqual(app.textFields["item-kcal"].value as? String, "390")
            // In kJ the field shows 390 x 4.18 and the pill gives the kcal back.
            app.buttons["kJ"].tap()
            XCTAssertEqual(app.textFields["item-kcal"].value as? String, "1630.2")
            XCTAssertEqual(app.staticTexts["kcal-equivalent"].label, "= 390 kcal")
            snap("item-edit-kj", look)
            XCTAssertTrue(waitUntilHittable(app.buttons["item-save"]))
            tapAgainIfNotTaken(app.buttons["item-save"]) { app.buttons["item-save"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.buttons["item-save"].waitForNonExistence(timeout: 5))
            XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 555 kcal"))

            tapAgainIfNotTaken(app.buttons["meal-save"]) { app.staticTexts["meal-title"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 555 kcal"))

            // A saved meal opens with its items and is deleted after a confirmation.
            tapAgainIfNotTaken(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch) {
                app.staticTexts["meal-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            snap("meal-stored", look)
            tapAgainIfNotTaken(app.buttons["delete-meal"]) { app.buttons["Delete"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.buttons["Delete"].waitForExistence(timeout: 5))
            // The question names the meal: its day and time, its first item and count, and its energy (D050).
            let line = text(containing: "· Rice, 2 items total · ≈ 555 kcal", in: app)
            XCTAssertTrue(line.waitForExistence(timeout: 5))
            XCTAssertTrue(line.label.hasPrefix("Today 12:30"), line.label)
            snap("meal-delete-confirm", look)
            app.buttons["Delete"].tap()
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("intake", in: app), "0 kcal")
        }
    }

    /// The draft leads with its items, its total beside the key that saves it, in Chinese and at an accessibility
    /// text size too (D050).
    func testTheDraftInChineseAndAtLargeText() {
        eachAppearance(["-ui-key", "-ui-language", "zh"], looks: ["light"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 360 kcal")
            XCTAssertEqual(app.buttons["meal-save"].label, "保存这餐")
            XCTAssertEqual(app.buttons["meal-photo"].label, "查看照片")
            snap("meal-draft", look + "-zh")
        }
        let largest = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXL"]
        eachAppearance(["-ui-key"] + largest, looks: ["light"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 360 kcal")
            XCTAssertTrue(app.buttons["meal-save"].isHittable)
            snap("meal-draft-ax", look)
        }
    }

    /// The swipe on a meal of the day asks first and names the meal, so lunch is told from breakfast (D050).
    func testDeletingAMealOfTheDayNamesIt() {
        eachAppearance(["-ui-seed"], looks: ["light"]) { app, look in
            let rows = app.descendants(matching: .any).matching(identifier: "meal-row")
            XCTAssertTrue(rows.element(boundBy: 1).waitForExistence(timeout: 10))
            revealSwipeActions(of: rows.element(boundBy: 1))
            XCTAssertTrue(app.buttons["Delete"].waitForExistence(timeout: 5))
            app.buttons["Delete"].tap()
            let line = text(containing: "· Rice, 3 items total · ≈ 391 kcal", in: app)
            XCTAssertTrue(line.waitForExistence(timeout: 5))
            XCTAssertTrue(line.label.hasPrefix("Today 12:05"), line.label)
            snap("day-delete-confirm", look)
        }
    }

    /// A tap into the energy field types nothing: the energy still follows the grams and stays an estimate
    /// (R9, R10).
    func testAFocusOnTheEnergyOfAnItemTypesNothing() {
        eachAppearance(["-ui-key"], looks: ["light"]) { app, _ in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            let energy = app.textFields["item-kcal"]
            tapAgainIfNotTaken(app.buttons["item-0"]) { energy.waitForExistence(timeout: $0) }
            XCTAssertTrue(energy.waitForExistence(timeout: 5))
            XCTAssertTrue(app.staticTexts["item-estimate"].exists)

            energy.tap()
            replaceText(of: app.textFields["item-grams"], with: "300")
            XCTAssertEqual(energy.value as? String, "390")
            XCTAssertTrue(app.staticTexts["item-estimate"].exists)
        }
    }

    /// The call log cannot be written after the call. The flow says so once, over the draft, which stays, and
    /// the day does not say it again.
    func testACallLogThatCannotBeWrittenIsReportedOnceOverTheDraft() {
        eachAppearance(["-ui-key", "-ui-calls-unwritable"], looks: ["light"]) { app, _ in
            analyzePhoto(in: app)
            let alert = app.alerts["Could not save"]
            XCTAssertTrue(alert.waitForExistence(timeout: 10))
            tapAgainIfNotTaken(alert.buttons["OK"]) { alert.waitForNonExistence(timeout: $0) }
            // The draft is still there, so the alert came over the flow and did not close it.
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            XCTAssertFalse(app.alerts.firstMatch.waitForExistence(timeout: 2))

            tapAgainIfNotTaken(app.buttons["meal-save"]) { app.staticTexts["meal-title"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertFalse(app.alerts.firstMatch.waitForExistence(timeout: 2))
        }
    }

    func testAnAnalysisThatFailsShowsItsReasonCodeAndCost() {
        eachAppearance(["-ui-key", "-ui-reply", "invalid"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["Analysis failed"].waitForExistence(timeout: 10))
            XCTAssertTrue(app.staticTexts["not_json"].exists)
            XCTAssertTrue(app.staticTexts["Billed $0.0070"].exists)
            XCTAssertTrue(app.buttons["Try again"].exists)
            snap("analysis-failed", look)
            tapAgainIfNotTaken(app.buttons["Close"]) {
                app.staticTexts["Analysis failed"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 5))
        }
    }

    /// At the limit a failed analysis keeps its reason code and its cost and offers no new call, which the limit
    /// would refuse before it leaves (R19).
    func testAFailedAnalysisAtTheLimitOffersNoNewCall() {
        eachAppearance(["-ui-key", "-ui-reply", "invalid", "-ui-limit", "1"], looks: ["light"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["Analysis failed"].waitForExistence(timeout: 10))
            XCTAssertTrue(app.staticTexts["not_json"].exists)
            XCTAssertTrue(app.staticTexts["Billed $0.0070"].exists)
            XCTAssertTrue(hasText("Daily limit reached", in: app))
            XCTAssertTrue(app.staticTexts["1 of 1"].exists)
            XCTAssertFalse(app.buttons["Try again"].exists)
            snap("analysis-failed-limit", look)
        }
    }

    /// An empty list is a valid reply (R5), but a meal without items is not saved (D035). An added item makes
    /// the draft a meal.
    func testAnEmptyReplyGivesADraftThatCannotBeSaved() {
        eachAppearance(["-ui-key", "-ui-reply", "empty"], looks: ["light"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "0 kcal")
            XCTAssertFalse(app.buttons["meal-save"].isEnabled)
            snap("meal-draft-empty", look)

            tapAgainIfNotTaken(app.buttons["add-item"]) { app.textFields["item-name"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.textFields["item-name"].waitForExistence(timeout: 5))
            fill(app.textFields["item-name"], "Rice", in: app)
            fill(app.textFields["item-grams"], "150", in: app)
            fill(app.textFields["item-kcal"], "195", in: app)
            XCTAssertTrue(waitUntilHittable(app.buttons["item-save"]))
            tapAgainIfNotTaken(app.buttons["item-save"]) { app.buttons["item-save"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 195 kcal"))
            XCTAssertTrue(app.buttons["meal-save"].isEnabled)
        }
    }

    /// The last item of a saved meal cannot be swiped away: the meal goes only whole, with Delete meal or the
    /// swipe on its card in the day view (D035).
    func testASavedMealKeepsItsLastItem() {
        eachAppearance(["-ui-key", "-ui-seed"], looks: ["light"]) { app, _ in
            // Lunch has three items, so one of them can go.
            let rows = app.descendants(matching: .any).matching(identifier: "meal-row")
            XCTAssertTrue(rows.element(boundBy: 1).waitForExistence(timeout: 10))
            tapAgainIfNotTaken(rows.element(boundBy: 1)) { app.buttons["item-0"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.buttons["item-0"].waitForExistence(timeout: 5))
            revealSwipeActions(of: app.buttons["item-0"])
            XCTAssertTrue(app.buttons["Delete"].waitForExistence(timeout: 5))
            app.buttons["item-0"].swipeRight()
            XCTAssertTrue(app.buttons["Delete"].waitForNonExistence(timeout: 5))
            tapAgainIfNotTaken(app.navigationBars.buttons.firstMatch) {
                app.staticTexts["meal-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForNonExistence(timeout: 5))

            // The meal of 2026-11-21 has one item.
            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            tapAgainIfNotTaken(app.buttons.matching(identifier: "history-row").element(boundBy: 1)) {
                app.staticTexts["history-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 480 kcal"))
            tapAgainIfNotTaken(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch) {
                app.buttons["item-0"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.buttons["item-0"].waitForExistence(timeout: 5))
            revealSwipeActions(of: app.buttons["item-0"])
            XCTAssertFalse(app.buttons["Delete"].waitForExistence(timeout: 2))
            XCTAssertTrue(app.buttons["delete-meal"].exists)
        }
    }

    /// The photo is analysed 30 s before midnight and its reply comes after it. The meal is at the time of the call,
    /// on the day before, and today stays empty (R11, D046).
    func testAReplyAfterMidnightLeavesTheMealOnTheDayOfTheCall() {
        eachAppearance(["-ui-key", "-ui-midnight", "-ui-reply", "late"], looks: ["light"]) { app, _ in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 60))
            let title = app.staticTexts["meal-title"]
            tapAgainIfNotTaken(app.buttons["meal-save"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(title.waitForNonExistence(timeout: 10))
            XCTAssertTrue(waitForFigure("intake", in: app, "0 kcal"))

            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            let rows = app.buttons.matching(identifier: "history-row")
            XCTAssertEqual(rows.count, 1)
            XCTAssertFalse(rows.element(boundBy: 0).label.contains("Today"))
            XCTAssertTrue(rows.element(boundBy: 0).label.contains("≈ 360 kcal"))
        }
    }

    /// A meal holds at most 20 items (R10). The form of a 21st item says why the meal refuses it and keeps what was
    /// typed.
    func testAFullMealRefusesAnItemAndTheFormSaysWhy() {
        eachAppearance(["-ui-full-meal"], looks: ["light"]) { app, _ in
            let row = app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch
            XCTAssertTrue(row.waitForExistence(timeout: 10))
            tapAgainIfNotTaken(row) { app.staticTexts["meal-title"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            let add = app.buttons["add-item"]
            // The button is below 20 rows of items.
            for _ in 0..<10 where !(add.exists && add.isHittable) { app.swipeUp() }
            tapAgainIfNotTaken(add) { app.textFields["item-name"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.textFields["item-name"].waitForExistence(timeout: 5))
            fill(app.textFields["item-name"], "Tea", in: app)
            fill(app.textFields["item-grams"], "250", in: app)
            fill(app.textFields["item-kcal"], "2", in: app)
            XCTAssertTrue(waitUntilHittable(app.buttons["item-save"]))
            tapAgainIfNotTaken(app.buttons["item-save"]) {
                waitForText("The meal has too many items", in: app, timeout: $0)
            }
            XCTAssertTrue(waitForText("The meal has too many items", in: app))
            XCTAssertTrue(app.staticTexts["item-title"].exists)
            XCTAssertEqual(app.textFields["item-grams"].value as? String, "250")
        }
    }

    /// The change of a stored meal cannot be written. The form of the item stays open with the new grams and says
    /// why, and the meal keeps its old grams (R12, D015).
    func testAnItemThatCannotBeSavedKeepsItsForm() {
        eachAppearance(["-ui-seed", "-ui-meals-unwritable"], looks: ["light"]) { app, _ in
            let row = app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch
            XCTAssertTrue(row.waitForExistence(timeout: 10))
            tapAgainIfNotTaken(row) { app.buttons["item-0"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.buttons["item-0"].waitForExistence(timeout: 5))
            let grams = app.textFields["item-grams"]
            tapAgainIfNotTaken(app.buttons["item-0"]) { grams.waitForExistence(timeout: $0) }
            XCTAssertTrue(grams.waitForExistence(timeout: 5))
            replaceText(of: grams, with: "300")
            XCTAssertTrue(waitUntilHittable(app.buttons["item-save"]))
            tapAgainIfNotTaken(app.buttons["item-save"]) {
                waitForText("The file cannot be written", in: app, timeout: $0)
            }
            XCTAssertTrue(waitForText("The file cannot be written", in: app))
            XCTAssertTrue(app.staticTexts["item-title"].exists)
            XCTAssertEqual(grams.value as? String, "300")

            tapAgainIfNotTaken(app.buttons["Close"]) { app.staticTexts["item-title"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["item-title"].waitForNonExistence(timeout: 5))
            // Breakfast is still 160 + 105 kcal.
            XCTAssertEqual(figure("meal-total", in: app), "≈ 265 kcal")
        }
    }

    /// The grams of a row are typed in place (D051): 150 g to 300 g scales 195 kcal to 390 kcal and the total from
    /// 360 to 555 kcal. Revert puts back 150 g and writes nothing; Save meal writes the meal once.
    func testTheGramsOfAnItemChangeInPlace() {
        for chinese in [false, true] {
            let language = chinese ? ["-ui-language", "zh"] : []
            eachAppearance(["-ui-key"] + language, looks: ["light"]) { app, look in
                analyzePhoto(in: app)
                XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
                let grams = app.textFields["item-grams-0"]
                XCTAssertTrue(grams.waitForExistence(timeout: 5))
                typeGrams("300", into: grams, in: app)
                XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 555 kcal"))
                XCTAssertTrue(app.buttons["item-0"].label.hasSuffix("≈ 390 kcal"), app.buttons["item-0"].label)
                XCTAssertEqual(grams.label, chinese ? "修改Rice的重量" : "Edit weight for Rice")
                XCTAssertEqual(app.buttons["meal-save"].label, chinese ? "保存这餐" : "Save meal")
                XCTAssertEqual(app.buttons["meal-revert"].label, chinese ? "还原" : "Revert")
                snap("meal-grams-edit", look + (chinese ? "-zh" : ""))

                let revert = app.buttons["meal-revert"]
                tapAgainIfNotTaken(revert) { revert.waitForNonExistence(timeout: $0) }
                XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 360 kcal"))
                XCTAssertEqual(grams.value as? String, "150")
                XCTAssertTrue(app.staticTexts["meal-title"].exists)

                typeGrams("300", into: grams, in: app)
                XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 555 kcal"))
                let save = app.buttons["meal-save"]
                tapAgainIfNotTaken(save) { app.staticTexts["meal-title"].waitForNonExistence(timeout: $0) }
                XCTAssertTrue(waitForFigure("intake", in: app, "≈ 555 kcal"))
                XCTAssertEqual(app.descendants(matching: .any).matching(identifier: "meal-row").count, 1)
            }
        }
    }

    /// Grams typed in a stored meal are held until Save changes (D051). Leaving asks first, and Discard leaves the
    /// meal as it was; Save changes writes it and goes back to the day, and the meal opens with the new grams.
    func testAStoredMealKeepsTypedGramsUntilSaveChanges() {
        eachAppearance(["-ui-key", "-ui-seed"], looks: ["light"]) { app, look in
            // Lunch: rice 150 g and 195 kcal, chicken 165 kcal, broccoli 31 kcal.
            let lunch = app.descendants(matching: .any).matching(identifier: "meal-row").element(boundBy: 1)
            XCTAssertTrue(lunch.waitForExistence(timeout: 10))
            tapAgainIfNotTaken(lunch) { app.staticTexts["meal-title"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 391 kcal")
            let grams = app.textFields["item-grams-0"]
            typeGrams("300", into: grams, in: app)
            XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 586 kcal"))
            XCTAssertEqual(app.buttons["meal-save"].label, "Save changes")
            snap("meal-stored-editing", look)

            let discard = app.buttons["Discard"]
            tapAgainIfNotTaken(app.buttons["meal-cancel"]) { discard.waitForExistence(timeout: $0) }
            XCTAssertTrue(discard.waitForExistence(timeout: 5))
            XCTAssertTrue(waitForText("Discard changes?", in: app))
            tapAgainIfNotTaken(discard) { app.staticTexts["meal-title"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForNonExistence(timeout: 5))
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 656 kcal"))

            tapAgainIfNotTaken(lunch) { app.staticTexts["meal-title"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 391 kcal")
            typeGrams("300", into: grams, in: app)
            let save = app.buttons["meal-save"]
            tapAgainIfNotTaken(save) { app.staticTexts["meal-title"].waitForNonExistence(timeout: $0) }
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 851 kcal"))

            tapAgainIfNotTaken(lunch) { app.staticTexts["meal-title"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 586 kcal")
            XCTAssertEqual(grams.value as? String, "300")
        }
    }

    /// The meals cannot be written, so any write says so. Neither typing nor Revert writes; Save changes tries once,
    /// and its refusal keeps the grams as typed (D042, D051).
    func testTypedGramsThatCannotBeSavedStay() {
        eachAppearance(["-ui-seed", "-ui-meals-unwritable"], looks: ["light"]) { app, _ in
            // Breakfast: oatmeal 240 g and 160 kcal, a banana 105 kcal.
            let row = app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch
            XCTAssertTrue(row.waitForExistence(timeout: 10))
            let grams = app.textFields["item-grams-0"]
            tapAgainIfNotTaken(row) { grams.waitForExistence(timeout: $0) }
            XCTAssertTrue(grams.waitForExistence(timeout: 5))
            typeGrams("480", into: grams, in: app)
            XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 425 kcal"))
            let revert = app.buttons["meal-revert"]
            tapAgainIfNotTaken(revert) { revert.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(waitForFigure("meal-total", in: app, "≈ 265 kcal"))
            XCTAssertFalse(app.alerts.firstMatch.waitForExistence(timeout: 2))

            typeGrams("480", into: grams, in: app)
            let alert = app.alerts["Could not save"]
            tapAgainIfNotTaken(app.buttons["meal-save"]) { alert.waitForExistence(timeout: $0) }
            XCTAssertTrue(waitForText("The file cannot be written", in: app))
            tapAgainIfNotTaken(alert.buttons["OK"]) { alert.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(alert.waitForNonExistence(timeout: 5))
            XCTAssertEqual(grams.value as? String, "480")
            XCTAssertEqual(figure("meal-total", in: app), "≈ 425 kcal")
            XCTAssertTrue(app.buttons["meal-save"].exists)
        }
    }

    /// The last of 20 rows, at the foot of the list, stays in sight above the keys and the bar on them.
    func testTheTypedRowStaysAboveTheKeys() {
        eachAppearance(["-ui-full-meal"], looks: ["light"]) { app, _ in
            let row = app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch
            XCTAssertTrue(row.waitForExistence(timeout: 10))
            tapAgainIfNotTaken(row) { app.staticTexts["meal-title"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            let last = app.textFields["item-grams-19"]
            for _ in 0..<10 where !(last.exists && last.isHittable) { app.swipeUp() }
            typeGrams("20", into: last, in: app)
        }
    }

    /// The reply is held, so the progress screen stays up while the test looks at it.
    func testTheAnalysisShowsItsProgress() {
        eachAppearance(["-ui-key", "-ui-reply", "hold"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.descendants(matching: .any)["Analyzing meal"].waitForExistence(timeout: 5))
            snap("analyzing", look)
        }
    }

    /// The photo waits with a field for the dish name, and no call leaves before the tap on Analyze. A typed
    /// name goes with the photo: the stand-in model answers with one item of that name. Without a name the
    /// reply is the one of the photo alone (R29).
    func testADishNameGoesWithThePhoto() {
        eachAppearance(["-ui-key"]) { app, look in
            let field = app.textFields["dish-name"]
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { field.waitForExistence(timeout: $0) }
            XCTAssertTrue(field.waitForExistence(timeout: 10))
            XCTAssertTrue(hasText("Dish name (optional)", in: app))
            XCTAssertEqual(app.buttons["analyze"].label, "Analyze")
            // The stand-in reply takes 2 s. No draft after 5 s: the photo alone started nothing.
            XCTAssertFalse(app.staticTexts["meal-title"].waitForExistence(timeout: 5))
            snap("analysis-ready", look)

            fill(field, "pork congee\n", in: app)
            XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
            // The keyboard may correct a word, so the item is held against what the field shows.
            let typed = field.value as? String ?? ""
            XCTAssertFalse(typed.isEmpty)
            snap("analysis-ready-named", look)
            let analyze = app.buttons["analyze"]
            tapAgainIfNotTaken(analyze) { analyze.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 280 kcal")
            XCTAssertTrue(app.buttons["item-0"].label.contains(typed))
            XCTAssertFalse(app.buttons["item-1"].exists)
            XCTAssertTrue(hasText("$0.0070", in: app))
        }
        eachAppearance(["-ui-key", "-ui-language", "zh"], looks: ["light"]) { app, look in
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { app.buttons["analyze"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.buttons["analyze"].waitForExistence(timeout: 10))
            XCTAssertEqual(app.buttons["analyze"].label, "开始分析")
            XCTAssertTrue(hasText("菜名（可选）", in: app))
            snap("analysis-ready", look + "-zh")
            let analyze = app.buttons["analyze"]
            tapAgainIfNotTaken(analyze) { analyze.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("meal-total", in: app), "≈ 360 kcal")
        }
    }

    /// The field for the dish name stops at 100 characters: of 110 typed, it keeps the first 100 (R29, D040).
    func testTheDishNameStopsAtTheLimit() {
        eachAppearance(["-ui-key"], looks: ["light"]) { app, _ in
            let field = app.textFields["dish-name"]
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { field.waitForExistence(timeout: $0) }
            XCTAssertTrue(field.waitForExistence(timeout: 10))
            // Digits, which the keyboard does not correct. 110 are typed.
            fill(field, String(repeating: "1234567890", count: 11), in: app)
            // The value is held once it settles: a read at once could come between a key and its cut.
            let kept = String(repeating: "1234567890", count: 10)
            let settled = XCTNSPredicateExpectation(predicate: NSPredicate(format: "value == %@", kept), object: field)
            if XCTWaiter().wait(for: [settled], timeout: 5) != .completed {
                let value = field.value as? String ?? ""
                XCTFail("dish-name: expected the first 100 of 110 digits within 5 s, saw \(value.count): \(value)")
            }
        }
    }

    func testAnAnalysisWithoutNetworkShowsNoCost() {
        eachAppearance(["-ui-key", "-ui-reply", "offline"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["Analysis failed"].waitForExistence(timeout: 10))
            XCTAssertFalse(app.staticTexts["not_json"].exists)
            XCTAssertFalse(app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Billed'")).firstMatch.exists)
            snap("analysis-offline", look)
        }
    }

    // MARK: Limit and settings

    func testTheDailyLimitRefusesTheNextAnalysis() {
        eachAppearance(["-ui-key", "-ui-limit", "1"]) { app, look in
            analyzePhoto(in: app)
            XCTAssertTrue(app.staticTexts["meal-title"].waitForExistence(timeout: 10))
            let title = app.staticTexts["meal-title"]
            tapAgainIfNotTaken(app.buttons["meal-save"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(title.waitForNonExistence(timeout: 10))
            XCTAssertTrue(waitUntilHittable(app.buttons["choose-photo"]))

            let alert = app.alerts["Daily limit reached"]
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { alert.waitForExistence(timeout: $0) }
            XCTAssertTrue(alert.waitForExistence(timeout: 5))
            XCTAssertTrue(alert.staticTexts["1 of 1"].exists)
            snap("refusal-limit", look)
        }
    }

    func testSettingsTakeAKeyAndAProfileAndTheDayShowsTheExpenditure() {
        eachAppearance { app, look in
            tapAgainIfNotTaken(app.buttons["settings"]) {
                app.staticTexts["settings-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["settings-title"].waitForExistence(timeout: 5))
            snap("settings-empty", look)
            XCTAssertTrue(hasText("Light", in: app))

            app.secureTextFields["api-key"].tap()
            app.secureTextFields["api-key"].typeText("test-key-value")
            // The tests keep the key in memory, not in the keychain: the label follows the tap in one update.
            tapAgainIfNotTaken(app.buttons["save-key"]) { app.staticTexts["Key saved"].waitForExistence(timeout: $0) }
            XCTAssertTrue(app.staticTexts["Key saved"].waitForExistence(timeout: 5))
            // The model group pushes the profile down: with the keyboard up, a tap on a row under the bar above
            // the keyboard lands on the bar.
            app.buttons["keyboard-done"].tap()

            fill(app.textFields["height"], "175", in: app)
            app.buttons["keyboard-done"].tap()
            fill(app.textFields["weight"], "70", in: app)
            // The bar above the keyboard covers the age row while the weight is typed.
            app.buttons["keyboard-done"].tap()
            fill(app.textFields["age"], "30", in: app)
            tapAgainIfNotTaken(app.buttons["keyboard-done"]) {
                app.keyboards.firstMatch.waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
            app.buttons["sex"].tap()
            app.buttons["Male"].tap()
            snap("settings-filled", look)

            tapAgainIfNotTaken(app.buttons["settings-done"]) {
                app.staticTexts["settings-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(figure("expenditure", in: app), "≈ 2,556 kcal")
        }
    }

    /// An age of 0 is not a profile value. Typed over the stored 30, it is not saved: when its typing ends the
    /// field names the problem, and the stored age and the day's expenditure stay (D045). The rule itself is the
    /// package test aProfileFieldTakesBlankOrAValueTheProfileTakes. A profile field is saved when its typing
    /// ends, so settings closed by a swipe or by Done in the middle of the typing save it too.
    func testAProfileValueThatIsNotValidKeepsTheStoredOne() {
        eachAppearance(["-ui-key", "-ui-profile"], looks: ["light"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            XCTAssertEqual(figure("expenditure", in: app), "≈ 2,556 kcal")
            let title = app.staticTexts["settings-title"]
            let age = app.textFields["age"]
            tapAgainIfNotTaken(app.buttons["settings"]) { age.waitForExistence(timeout: $0) }
            XCTAssertTrue(age.waitForExistence(timeout: 5))
            typeOver(age, with: "0", in: app)
            XCTAssertFalse(hasText("The age was not saved", in: app))
            tapAgainIfNotTaken(app.buttons["keyboard-done"]) {
                waitForText("The age was not saved", in: app, timeout: $0)
            }
            XCTAssertTrue(waitForText("The age was not saved", in: app))
            snap("settings-age-refused", look)
            tapAgainIfNotTaken(app.buttons["settings-done"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(title.waitForNonExistence(timeout: 5))
            XCTAssertTrue(waitForFigure("expenditure", in: app, "≈ 2,556 kcal"))
            tapAgainIfNotTaken(app.buttons["settings"]) { age.waitForExistence(timeout: $0) }
            XCTAssertTrue(age.waitForExistence(timeout: 5))
            XCTAssertEqual(age.value as? String, "30")

            // 80 kg with the stored age of 30: 1748.75 kcal times 1.55 is 2710.56 kcal.
            typeOver(app.textFields["weight"], with: "80", in: app)
            // A swipe on the title is only as long as the title is high, too short to close the sheet, so the
            // drag runs from the title to the foot of the screen. The first can lower the keyboard only, which
            // ends the typing; the second closes the sheet.
            let foot = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.95))
            for _ in 0..<2 where title.exists {
                title.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
                    .press(forDuration: 0.1, thenDragTo: foot)
                _ = title.waitForNonExistence(timeout: 3)
            }
            XCTAssertTrue(title.waitForNonExistence(timeout: 5))
            XCTAssertTrue(waitForFigure("expenditure", in: app, "≈ 2,711 kcal"))

            tapAgainIfNotTaken(app.buttons["settings"]) { title.waitForExistence(timeout: $0) }
            XCTAssertTrue(title.waitForExistence(timeout: 5))
            typeOver(app.textFields["weight"], with: "70", in: app)
            tapAgainIfNotTaken(app.buttons["settings-done"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(title.waitForNonExistence(timeout: 5))
            XCTAssertTrue(waitForFigure("expenditure", in: app, "≈ 2,556 kcal"))
        }
    }

    // MARK: Converter

    func testTheConverterTurnsLabelEnergyIntoAnItem() {
        eachAppearance(["-ui-seed"]) { app, look in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            tapAgainIfNotTaken(app.buttons["log-by-hand"]) {
                app.staticTexts["converter-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["converter-title"].waitForExistence(timeout: 5))
            // The seed has meals today, yet the form starts on a new meal (D058).
            let target = app.descendants(matching: .any).matching(identifier: "converter-target").firstMatch
            XCTAssertTrue(target.label.contains("New meal"))

            // Per serving, 1250 kJ are 1250 / 4.18 = 299.04 kcal.
            fill(app.textFields["converter-name"], "Muesli bar", in: app)
            fill(app.textFields["converter-grams"], "35", in: app)
            fill(app.textFields["converter-kj"], "1250", in: app)
            XCTAssertEqual(app.textFields["converter-kcal"].value as? String, "299")
            snap("converter-serving", look)
            // With the keyboard up, the edge of the bar runs below the target menu, not across it.
            XCTAssertLessThanOrEqual(
                frame(of: "converter-target", in: app).maxY, frame(of: "converter-bar", in: app).minY)

            // Per 100 g, 1520 kJ for 35 g eaten are 127.27 kcal and 532 kJ.
            app.buttons["Per 100 g"].tap()
            fill(app.textFields["converter-kj"], "1520", in: app)
            XCTAssertEqual(app.textFields["converter-kcal"].value as? String, "363.6")
            XCTAssertEqual(app.staticTexts["converter-result"].label, "= 127 kcal")
            // The target menu is under the bar now, so the button names the meal.
            XCTAssertTrue(app.buttons["converter-add"].label.hasPrefix("Add to New meal"))
            snap("converter-100g", look)

            // The item starts a third meal of the day: 656 + 127.27 kcal. Today lies under the converter, so its
            // title is there at once; only the converter's closing shows that the tap was taken.
            let title = app.staticTexts["converter-title"]
            tapAgainIfNotTaken(app.buttons["converter-add"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 783 kcal"))
            XCTAssertEqual(app.buttons.matching(identifier: "meal-row").count, 3)
        }
        // A day without meals offers a new meal only, and the item starts it.
        eachAppearance(["-ui-language", "zh"], looks: ["light"]) { app, look in
            XCTAssertTrue(app.buttons["log-by-hand"].waitForExistence(timeout: 10))
            tapAgainIfNotTaken(app.buttons["log-by-hand"]) {
                app.staticTexts["converter-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["converter-title"].waitForExistence(timeout: 5))
            app.buttons["每 100 g"].tap()
            fill(app.textFields["converter-name"], "Muesli bar", in: app)
            fill(app.textFields["converter-grams"], "35", in: app)
            fill(app.textFields["converter-kj"], "1520", in: app)
            // The checks come before the screenshot, as in English: together they take longer than the half
            // second the digits roll after the last key.
            XCTAssertEqual(app.textFields["converter-kcal"].value as? String, "363.6")
            XCTAssertEqual(app.staticTexts["converter-result"].label, "= 127 kcal")
            XCTAssertTrue(app.buttons["converter-add"].label.contains("新的一餐"))
            snap("converter-100g", look + "-zh")
            let title = app.staticTexts["converter-title"]
            tapAgainIfNotTaken(app.buttons["converter-add"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 127 kcal"))
        }
    }

    /// The converter opened before midnight offers the latest meal of that day, one pick away. A tap after midnight
    /// is refused with the reason, the target becomes a new meal of the new day, and the next tap adds the item
    /// there (R27).
    func testTheConverterRefusesAMealOfTheDayBefore() {
        eachAppearance(["-ui-seed", "-ui-midnight"], looks: ["light"]) { app, _ in
            // The clock of the app starts 30 s before midnight when the app starts, which is before this line.
            let midnight = Date().addingTimeInterval(30)
            XCTAssertTrue(app.buttons["log-by-hand"].waitForExistence(timeout: 10))
            tapAgainIfNotTaken(app.buttons["log-by-hand"]) {
                app.staticTexts["converter-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["converter-title"].waitForExistence(timeout: 5))
            let target = app.descendants(matching: .any).matching(identifier: "converter-target").firstMatch
            target.tap()
            let latest = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Latest meal'")).firstMatch
            XCTAssertTrue(latest.waitForExistence(timeout: 5))
            latest.tap()
            XCTAssertTrue(target.label.contains("12:05"))
            fill(app.textFields["converter-name"], "Muesli bar", in: app)
            fill(app.textFields["converter-grams"], "35", in: app)
            fill(app.textFields["converter-kj"], "1250", in: app)

            _ = XCTWaiter().wait(
                for: [XCTestExpectation(description: "midnight")], timeout: max(midnight.timeIntervalSinceNow, 0) + 1)
            app.buttons["converter-add"].tap()
            XCTAssertTrue(waitForText("The meal is from another day", in: app))
            XCTAssertTrue(target.label.contains("New meal"))
            let title = app.staticTexts["converter-title"]
            tapAgainIfNotTaken(app.buttons["converter-add"]) { title.waitForNonExistence(timeout: $0) }
            XCTAssertTrue(title.waitForNonExistence(timeout: 5))
            // 1250 kJ in a new meal of the new day; lunch keeps its 391 kcal on the day before. One read of the
            // day under the closing converter took over 4 s on the runner, so the wait allows several.
            XCTAssertTrue(waitForFigure("intake", in: app, "≈ 299 kcal", timeout: 15))
        }
    }

    /// A tap into the field that shows the conversion types nothing: the kJ stay as typed.
    func testAFocusOnTheConvertedEnergyTypesNothing() {
        eachAppearance(looks: ["light"]) { app, _ in
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 10))
            tapAgainIfNotTaken(app.buttons["log-by-hand"]) {
                app.staticTexts["converter-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["converter-title"].waitForExistence(timeout: 5))
            fill(app.textFields["converter-kj"], "1250", in: app)
            XCTAssertEqual(app.textFields["converter-kcal"].value as? String, "299")
            // Per serving the energy alone makes an item: the name and the grams are optional (D058).
            XCTAssertTrue(app.buttons["converter-add"].isEnabled)

            app.textFields["converter-kcal"].tap()
            app.textFields["converter-name"].tap()
            XCTAssertEqual(app.textFields["converter-kj"].value as? String, "1250")
        }
    }

    // MARK: Chinese

    func testTheDayAndAMealInChinese() {
        eachAppearance(["-ui-key", "-ui-profile", "-ui-seed", "-ui-language", "zh"]) { app, look in
            XCTAssertTrue(app.buttons["choose-photo"].waitForExistence(timeout: 10))
            XCTAssertNotEqual(app.staticTexts["day-title"].label, "Today")
            XCTAssertEqual(app.buttons["choose-photo"].label, "相册")
            XCTAssertEqual(app.buttons["log-by-hand"].label, "手动输入")
            XCTAssertEqual(figure("intake", in: app), "≈ 656 kcal")
            snap("day-meals", look + "-zh")

            tapAgainIfNotTaken(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch) {
                app.buttons["add-item"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.buttons["add-item"].waitForExistence(timeout: 5))
            XCTAssertNotEqual(app.buttons["add-item"].label, "Add item")
            snap("meal-stored", look + "-zh")
        }
        eachAppearance(["-ui-seed", "-ui-language", "zh"], looks: ["light"]) { app, look in
            tapAgainIfNotTaken(app.buttons["history"]) {
                app.staticTexts["history-title"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForExistence(timeout: 5))
            XCTAssertNotEqual(app.staticTexts["history-title"].label, "History")
            let rows = app.buttons.matching(identifier: "history-row")
            XCTAssertEqual(rows.count, 3)
            XCTAssertTrue(rows.element(boundBy: 2).label.contains("2025"))
            snap("history", look + "-zh")

            tapAgainIfNotTaken(rows.element(boundBy: 1)) {
                app.staticTexts["history-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["history-title"].waitForNonExistence(timeout: 5))
            let meal = app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch
            XCTAssertTrue(meal.label.contains("1 项"), meal.label)
            snap("history-day", look + "-zh")
        }
    }

    /// The locale of the environment reaches the system alert and the confirmation dialog too.
    func testAnAlertAndADialogInChinese() {
        eachAppearance(["-ui-language", "zh"]) { app, look in
            tapAgainIfNotTaken(app.buttons["choose-photo"]) { app.alerts.firstMatch.waitForExistence(timeout: $0) }
            XCTAssertTrue(app.alerts.firstMatch.waitForExistence(timeout: 5))
            XCTAssertNotEqual(app.alerts.firstMatch.label, "No API key")
            snap("refusal-no-key", look + "-zh")
        }
        eachAppearance(["-ui-key", "-ui-seed", "-ui-language", "zh"]) { app, look in
            tapAgainIfNotTaken(app.descendants(matching: .any).matching(identifier: "meal-row").firstMatch) {
                app.buttons["delete-meal"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.buttons["delete-meal"].waitForExistence(timeout: 5))
            tapAgainIfNotTaken(app.buttons["delete-meal"]) {
                text(containing: "· Oatmeal 等 2 项 · ≈ 265 kcal", in: app).waitForExistence(timeout: $0)
            }
            // Breakfast: oatmeal and a banana, 160 + 105 kcal.
            XCTAssertTrue(text(containing: "· Oatmeal 等 2 项 · ≈ 265 kcal", in: app).waitForExistence(timeout: 5))
            snap("meal-delete-confirm", look + "-zh")
        }
    }

    /// Settings in Chinese, then the language set to English: the screen changes at once.
    func testSwitchingTheLanguageAtOnce() {
        eachAppearance(["-ui-language", "zh"]) { app, look in
            tapAgainIfNotTaken(app.buttons["settings"]) {
                app.secureTextFields["api-key"].waitForExistence(timeout: $0)
            }
            XCTAssertTrue(app.secureTextFields["api-key"].waitForExistence(timeout: 5))
            XCTAssertNotEqual(app.staticTexts["settings-title"].label, "Settings")
            snap("settings", look + "-zh")

            tapAgainIfNotTaken(app.descendants(matching: .any)["English"].firstMatch) {
                app.staticTexts["Settings"].waitForExistence(timeout: $0)
            }
            // The screen is kept before the checks, so a failure leaves its picture.
            _ = app.staticTexts["Settings"].waitForExistence(timeout: 5)
            snap("settings-switched", look)
            XCTAssertEqual(app.secureTextFields["api-key"].placeholderValue, "Anthropic API key")
            XCTAssertEqual(app.staticTexts["settings-title"].label, "Settings")

            // The day draws its own title, and it follows the switch too.
            tapAgainIfNotTaken(app.buttons["settings-done"]) {
                app.staticTexts["settings-title"].waitForNonExistence(timeout: $0)
            }
            XCTAssertTrue(app.staticTexts["day-title"].waitForExistence(timeout: 5))
            XCTAssertEqual(app.staticTexts["day-title"].label, "Today")
        }
    }

    /// Settings with Kimi chosen, in English and in Chinese: the key card is Kimi's, and the Anthropic key saved
    /// before does not count for it (D032). The screens are kept before the key is typed.
    func testChoosingKimiShowsItsOwnKey() {
        let languages: [(options: [String], suffix: String, kimi: String, anthropic: String)] = [
            ([], "", "Kimi API key", "Anthropic API key"),
            (["-ui-language", "zh"], "-zh", "Kimi API 密钥", "Anthropic API 密钥"),
        ]
        for language in languages {
            eachAppearance(["-ui-key"] + language.options, looks: ["light"]) { app, look in
                tapAgainIfNotTaken(app.buttons["settings"]) { app.buttons["remove-key"].waitForExistence(timeout: $0) }
                XCTAssertTrue(app.buttons["remove-key"].waitForExistence(timeout: 5))
                tapAgainIfNotTaken(app.descendants(matching: .any)["Kimi K3.1 Pro"].firstMatch) {
                    app.buttons["remove-key"].waitForNonExistence(timeout: $0)
                }
                // The screen is kept before the checks, so a failure leaves its picture.
                _ = app.buttons["remove-key"].waitForNonExistence(timeout: 5)
                snap("settings-kimi", look + language.suffix)
                XCTAssertEqual(app.secureTextFields["api-key"].placeholderValue, language.kimi)
                XCTAssertFalse(app.buttons["remove-key"].exists)

                // Back on Claude Opus 5.6, its own key counts again.
                tapAgainIfNotTaken(app.descendants(matching: .any)["Claude Opus 5.6"].firstMatch) {
                    app.buttons["remove-key"].waitForExistence(timeout: $0)
                }
                XCTAssertTrue(app.buttons["remove-key"].waitForExistence(timeout: 5))
                XCTAssertEqual(app.secureTextFields["api-key"].placeholderValue, language.anthropic)

                tapAgainIfNotTaken(app.descendants(matching: .any)["Kimi K3.1 Pro"].firstMatch) {
                    app.buttons["remove-key"].waitForNonExistence(timeout: $0)
                }
                XCTAssertTrue(app.buttons["remove-key"].waitForNonExistence(timeout: 5))
                app.secureTextFields["api-key"].tap()
                app.secureTextFields["api-key"].typeText("test-kimi-key-value")
                tapAgainIfNotTaken(app.buttons["save-key"]) { app.buttons["remove-key"].waitForExistence(timeout: $0) }
                XCTAssertTrue(app.buttons["remove-key"].waitForExistence(timeout: 5))
            }
        }
    }

    // MARK: Helpers

    /// Runs the check once with each look, light and dark unless named, on a fresh launch each.
    private func eachAppearance(
        _ options: [String] = [], looks: [String] = ["light", "dark"], _ check: (XCUIApplication, String) -> Void
    ) {
        for look in looks {
            let app = XCUIApplication()
            app.launchArguments = ["-ui-test", "-ui-appearance", look] + options
            app.launch()
            check(app, look)
            app.terminate()
        }
    }

    /// Replaces the text of a left-aligned field, as the item form has. A tap in its middle lands behind the text,
    /// which puts the caret there, and the delete key works behind the caret only.
    private func replaceText(of field: XCUIElement, with text: String) {
        field.tap()
        let count = (field.value as? String ?? "").count
        field.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: count))
        XCTAssertEqual(field.value as? String ?? "", "", "\(field.identifier) kept text after its deletes")
        field.typeText(text)
    }

    /// Replaces the whole text of a profile field through the edit menu's Select All, so nothing depends on where
    /// a tap puts the caret. In the right-aligned field a tap left of the text puts the caret before it, and in
    /// iOS build 49859634877 a tap right of it left the caret there and opened the menu instead; four builds
    /// failed on the caret. Settings are first scrolled to their end, which lifts the profile above the keyboard's
    /// bar (in build 49844467144 a tap on the age row landed on the bar's Done), and then back until the field is
    /// clear of the header, since the rows after the profile decide how far the end lifts it: in run 50237605519 the
    /// weight lay under the header. A second tap on the focused field opens the edit menu, as the recording of
    /// build 49859634877 shows; Select All takes the whole text whatever the caret, and the text typed replaces it.
    private func typeOver(_ field: XCUIElement, with text: String, in app: XCUIApplication) {
        scrollToTheEnd(in: app)
        bringBelowTheHeader(field, in: app)
        tapAgainIfNotFocused(field, in: app)
        let bar = app.buttons["keyboard-done"]
        XCTAssertTrue(bar.waitForExistence(timeout: 5))
        XCTAssertLessThanOrEqual(field.frame.maxY, bar.frame.minY, "\(field.identifier) is under the keyboard's bar")
        field.tap()
        let types = [XCUIElement.ElementType.menuItem.rawValue, XCUIElement.ElementType.button.rawValue]
        let selectAll = app.descendants(matching: .any)
            .matching(NSPredicate(format: "label == %@ AND elementType IN %@", "Select All", types)).firstMatch
        XCTAssertTrue(selectAll.waitForExistence(timeout: 5), "\(field.identifier): no edit menu")
        selectAll.tap()
        typeAgainIfNotTaken(text, into: field)
        XCTAssertEqual(field.value as? String, text, "\(field.identifier) after typing over its text")
    }

    /// Types grams into the field of a row. The tap selects the old value (D051), so the text replaces it wherever
    /// the caret would go. The field must be in sight above the bar of the save key, which rides on the keys; the
    /// list may still be scrolling it there.
    private func typeGrams(_ text: String, into field: XCUIElement, in app: XCUIApplication) {
        tapAgainIfNotFocused(field, in: app)
        let bar = app.buttons["meal-revert"]
        XCTAssertTrue(bar.waitForExistence(timeout: 5))
        XCTAssertTrue(
            waitUntil { field.frame.maxY <= bar.frame.minY }, "\(field.identifier) \(field.frame), bar \(bar.frame)")
        typeAgainIfNotTaken(text, into: field)
        XCTAssertEqual(field.value as? String, text, "\(field.identifier) after typing")
    }

    /// Drags the screen up from its left margin, where no control lies, further than it can scroll, so it ends
    /// at its end whatever the speed of the drag.
    private func scrollToTheEnd(in app: XCUIApplication) {
        let margin = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 10, dy: 0))
        let height = app.windows.firstMatch.frame.height
        margin.withOffset(CGVector(dx: 0, dy: height * 0.85))
            .press(forDuration: 0.1, thenDragTo: margin.withOffset(CGVector(dx: 0, dy: height * 0.2)))
    }

    /// Drags settings down about a row at a time until the field lies below the sheet's header, which pads 12 pt
    /// under its title and Done. The drag ends held still, so the list stops where the finger does.
    private func bringBelowTheHeader(_ field: XCUIElement, in app: XCUIApplication) {
        let title = app.staticTexts["settings-title"]
        let done = app.buttons["settings-done"]
        func headerBottom() -> CGFloat { max(title.frame.maxY, done.frame.maxY) + 12 }
        let margin = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 10, dy: 0))
        let start = margin.withOffset(CGVector(dx: 0, dy: app.windows.firstMatch.frame.height * 0.5))
        for _ in 0..<10 where field.frame.minY < headerBottom() {
            start.press(
                forDuration: 0.1, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 60)), withVelocity: .slow,
                thenHoldForDuration: 0.3)
        }
        XCTAssertGreaterThanOrEqual(
            field.frame.minY, headerBottom(), "\(field.identifier) \(field.frame) is under the header after 10 drags")
    }

    /// Waits until the text field holds the keyboard's focus, which typing needs. The query asks what typing
    /// itself asks before it types.
    private func waitForKeyboardFocus(_ field: XCUIElement, in app: XCUIApplication) -> Bool {
        let focused = NSPredicate(format: "identifier == %@ AND hasKeyboardFocus == true", field.identifier)
        return app.textFields.matching(focused).firstMatch.waitForExistence(timeout: 5)
    }

    /// A block of energy is one element: its label names it and its value is the figure, "≈ 656 kcal".
    private func energy(_ id: String, in app: XCUIApplication) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    private func figure(_ id: String, in app: XCUIApplication) -> String? {
        energy(id, in: app).value as? String
    }

    /// Waits until the figure of the block is the text. A screen under a closing sheet or cover is already in
    /// the tree, so a read at once can see it before the change reaches it.
    private func waitForFigure(
        _ id: String, in app: XCUIApplication, _ text: String, timeout: TimeInterval = 5
    ) -> Bool {
        let element = energy(id, in: app)
        let expectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "value == %@", text), object: element)
        let result = XCTWaiter().wait(for: [expectation], timeout: timeout)
        if result != .completed {
            XCTFail("\(id): expected the figure \(text), saw \(element.exists ? String(describing: element.value) : "no element")")
        }
        return result == .completed
    }

    /// Waits until the element takes a tap. While a sheet or cover closes, a tap on the screen below is lost.
    private func waitUntilHittable(_ element: XCUIElement, timeout: TimeInterval = 5) -> Bool {
        let expectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "hittable == true"), object: element)
        return XCTWaiter().wait(for: [expectation], timeout: timeout) == .completed
    }

    /// The first static text whose label holds the text.
    private func text(containing text: String, in app: XCUIApplication) -> XCUIElement {
        app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    }

    /// Waits until the label of the element is the text, as after a tap that changes what a button says.
    private func waitForLabel(of element: XCUIElement, _ text: String, timeout: TimeInterval = 5) -> Bool {
        let expectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", text), object: element)
        return XCTWaiter().wait(for: [expectation], timeout: timeout) == .completed
    }

    /// Checks the condition every quarter second until it holds, for what a query cannot wait for, such as the size
    /// of an element at the end of its animation.
    private func waitUntil(timeout: TimeInterval = 5, _ condition: () -> Bool) -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while !condition() {
            guard Date() < end else { return false }
            _ = XCTWaiter().wait(for: [XCTestExpectation(description: "a quarter second")], timeout: 0.25)
        }
        return true
    }

    /// True when some element of the screen has the text in its label.
    private func hasText(_ text: String, in app: XCUIApplication) -> Bool {
        let labelled = NSPredicate(format: "label CONTAINS %@", text)
        return app.descendants(matching: .any).matching(labelled).firstMatch.exists
    }

    /// Waits until some element of the screen has the text in its label.
    private func waitForText(_ text: String, in app: XCUIApplication, timeout: TimeInterval = 5) -> Bool {
        let labelled = NSPredicate(format: "label CONTAINS %@", text)
        return app.descendants(matching: .any).matching(labelled).firstMatch.waitForExistence(timeout: timeout)
    }

    /// The frame of the element with the identifier, whatever its type.
    private func frame(of id: String, in app: XCUIApplication) -> CGRect {
        app.descendants(matching: .any).matching(identifier: id).firstMatch.frame
    }

    /// Drags the row about a third of its width to the left, which opens its actions. A full swipe would run the
    /// delete at once.
    private func revealSwipeActions(of row: XCUIElement) {
        row.coordinate(withNormalizedOffset: CGVector(dx: 0.9, dy: 0.5))
            .press(forDuration: 0.1, thenDragTo: row.coordinate(withNormalizedOffset: CGVector(dx: 0.55, dy: 0.5)))
    }

    /// Picks the stand-in photo and starts the analysis without a dish name: the photo waits for the tap (R29).
    /// A tap that is taken replaces Analyze with the progress at once.
    private func analyzePhoto(in app: XCUIApplication) {
        let analyze = app.buttons["analyze"]
        tapAgainIfNotTaken(app.buttons["choose-photo"]) { analyze.waitForExistence(timeout: $0) }
        XCTAssertTrue(analyze.waitForExistence(timeout: 10))
        tapAgainIfNotTaken(analyze) { analyze.waitForNonExistence(timeout: $0) }
    }

    /// Taps the element and, when `taken` does not see the result of the tap within 5 s, taps it once more. Taps in
    /// CI have left their screen as it was until the check after them failed, while the app answered every query
    /// (iOS build #64 on Save key; #66 on Analyze, where the app also reported the touch; 49844467144 on the
    /// converter's add, which showed its press for 0.1 s with a valid form and no problem; 50322837619 on Photos).
    /// So every tap whose result the test waits for, an element that comes or goes, goes through here. Taps stay
    /// bare when nothing checks their result, or when a second tap after a slow first one would undo or repeat it:
    /// the photo that opens and closes, the target menu, the deletes, and the converter's add before midnight,
    /// whose refusal makes the next tap add the item. A second tap is what a person does on a screen that did not
    /// answer. The activity names it, so the log shows each time it happens.
    private func tapAgainIfNotTaken(_ element: XCUIElement, taken: (TimeInterval) -> Bool) {
        element.tap()
        guard !taken(5) else { return }
        XCTContext.runActivity(named: "The tap on \(element.identifier) was not taken, tapping it once more") { _ in
            element.tap()
        }
    }

    /// Taps the field and, when it has no keyboard focus within 5 s, taps it once more. In run 47761526208 the tap
    /// on the converter's grams was synthesized and the typing after it found no keyboard focus. The activity names
    /// it, as for a tap not taken.
    private func tapAgainIfNotFocused(_ field: XCUIElement, in app: XCUIApplication) {
        field.tap()
        guard !waitForKeyboardFocus(field, in: app) else { return }
        let activity = "The tap on \(field.identifier) gave it no keyboard focus, tapping it once more"
        XCTContext.runActivity(named: activity) { _ in
            field.tap()
        }
        XCTAssertTrue(waitForKeyboardFocus(field, in: app), "\(field.identifier) has no keyboard focus")
    }

    /// Types the text into the focused field and, when the field does not show it within 5 s, deletes what it shows
    /// and types the whole text once more. In run 50292318664 "300" typed into a row's grams read "30", a key lost
    /// on the way. The deletes work behind the caret, which the typing leaves at the end of the text; the caller
    /// still checks the field shows the text.
    private func typeAgainIfNotTaken(_ text: String, into field: XCUIElement) {
        field.typeText(text)
        let shown = XCTNSPredicateExpectation(predicate: NSPredicate(format: "value == %@", text), object: field)
        guard XCTWaiter().wait(for: [shown], timeout: 5) != .completed else { return }
        let typed = field.value as? String ?? ""
        let activity = "\(field.identifier) shows \"\(typed)\" after \"\(text)\" is typed, typing it once more"
        XCTContext.runActivity(named: activity) { _ in
            if !typed.isEmpty {
                field.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: typed.count))
            }
            field.typeText(text)
        }
    }

    private func fill(_ field: XCUIElement, _ text: String, in app: XCUIApplication) {
        tapAgainIfNotFocused(field, in: app)
        field.typeText(text)
    }

    /// Attaches the screen to the result and writes it as PNG into the folder that the workflow names.
    private func snap(_ name: String, _ look: String) {
        let screenshot = XCUIScreen.main.screenshot()
        let attachment = XCTAttachment(screenshot: screenshot)
        attachment.name = "\(name)-\(look)"
        attachment.lifetime = .keepAlways
        add(attachment)
        guard let folder = ProcessInfo.processInfo.environment["SCREENSHOT_DIR"] else { return }
        do {
            let directory = URL(fileURLWithPath: folder, isDirectory: true)
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try screenshot.pngRepresentation.write(to: directory.appending(path: "\(name)-\(look).png"))
        } catch {
            XCTFail("screenshot \(name)-\(look): expected a PNG written to \(folder), saw \(error)")
        }
    }
}
