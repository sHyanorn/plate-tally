#if DEBUG
import Core
import Estimation
import Foundation
import SwiftUI
import Tally
import UIKit

/// The UI tests start the app with `-ui-test`. The app then runs on a fresh folder, a fixed clock (a running
/// one with `-ui-midnight`), an in-memory key and a canned model reply, and a generated picture stands in for
/// the camera and the library, so a test needs no network and no key. The options:
/// `-ui-key` starts with an Anthropic key and no Kimi key, `-ui-profile` with a profile, `-ui-seed` with two meals today and one on each
/// of 2026-11-21 and 2025-12-31, `-ui-full-meal` with a meal of 20 items today, the most a meal holds (R10),
/// `-ui-limit N` with a daily limit of N, `-ui-reply good|invalid|offline|hold|late|empty` picks the reply
/// (hold: the good reply after 10 minutes, so a test can see the progress screen; late: the good reply after
/// 40 s, which with `-ui-midnight` comes back on the next day; empty: no items; good: two items, or one item
/// named by the dish description when the request has one),
/// `-ui-midnight` starts the clock 30 s before the end of the day and lets it run,
/// `-ui-language zh` starts in Chinese (the tests read the English texts otherwise).
/// `-ui-camera` shows the camera button, which the simulator has no camera for, so a screenshot shows the bar
/// of a phone. A tap on it is not tested.
/// `-ui-calls-unwritable` puts a folder where the call log goes, so no call can be written to it, and
/// `-ui-meals-unwritable` one where the meals go, after the seed, so no change of a meal can be written.
/// `-ui-appearance light|dark` sets the colour scheme of the app. The appearance that the tests set
/// through XCUIDevice did not reach it.
/// Release builds have none of this.
@MainActor
enum UITestHarness {
    private static let arguments = ProcessInfo.processInfo.arguments

    /// 2026-11-23 12:30 UTC, the day of the test vector.
    private static let now = Date(timeIntervalSince1970: 1_795_437_000)

    /// 2026-11-24 00:00 UTC, the midnight after `now`.
    private static let midnight = Date(timeIntervalSince1970: 1_795_478_400)

    static var isActive: Bool { arguments.contains("-ui-test") }

    static var showsCamera: Bool { isActive && arguments.contains("-ui-camera") }

    /// The colour scheme that `-ui-appearance` names, or nil to follow the system.
    static var colorScheme: ColorScheme? {
        guard isActive else { return nil }
        switch option("-ui-appearance") {
        case "dark": return .dark
        case "light": return .light
        default: return nil
        }
    }

    /// The picture that the "Choose photo" button hands over instead of opening the library.
    static var photo: UIImage? {
        guard isActive else { return nil }
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        return UIGraphicsImageRenderer(size: CGSize(width: 1600, height: 1200), format: format).image { context in
            UIColor.systemBrown.withAlphaComponent(0.35).setFill()
            context.fill(CGRect(x: 0, y: 0, width: 1600, height: 1200))
            UIColor.white.setFill()
            context.cgContext.fillEllipse(in: CGRect(x: 300, y: 100, width: 1000, height: 1000))
            let food: [(UIColor, CGRect)] = [
                (.systemYellow, CGRect(x: 450, y: 300, width: 400, height: 300)),
                (.systemBrown, CGRect(x: 800, y: 450, width: 300, height: 300)),
                (.systemGreen, CGRect(x: 520, y: 650, width: 260, height: 260)),
            ]
            for (color, rect) in food {
                color.setFill()
                context.cgContext.fillEllipse(in: rect)
            }
        }
    }

    static func session() -> Result<Session, Problem>? {
        guard isActive else { return nil }
        let folder = FileManager.default.temporaryDirectory.appending(
            path: "plate-tally-ui-\(UUID().uuidString)", directoryHint: .isDirectory)
        let keys = Keys(
            anthropic: MemoryKeyStore(arguments.contains("-ui-key") ? "test-key-value" : nil), kimi: MemoryKeyStore())
        let start = Date()
        let runs = arguments.contains("-ui-midnight")
        // One closure literal: two in a conditional are typed before the conversion and are not Sendable.
        let clock: @MainActor () -> Date = { runs ? midnight - 30 + Date().timeIntervalSince(start) : now }
        let result = AppEnvironment.model(
            folder: folder, keys: keys, clock: clock, timeZone: TimeZone(identifier: "UTC")!,
            send: transport(reply: option("-ui-reply") ?? "good"))
        if case .success(let session) = result {
            seed(session.model)
            if arguments.contains("-ui-calls-unwritable") { block("calls.json", in: folder) }
            if arguments.contains("-ui-meals-unwritable") { block("meals.json", in: folder) }
        }
        return result
    }

    /// The model has read the file already, so only the writes after this fail: a file cannot replace a folder.
    private static func block(_ name: String, in folder: URL) {
        let file = folder.appending(path: name)
        do {
            if FileManager.default.fileExists(atPath: file.path) { try FileManager.default.removeItem(at: file) }
            try FileManager.default.createDirectory(at: file, withIntermediateDirectories: true)
        } catch {
            fatalError("UI test: expected a folder in place of \(name), saw \(error)")
        }
    }

    private static func option(_ name: String) -> String? {
        arguments.firstIndex(of: name).flatMap { arguments.indices.contains($0 + 1) ? arguments[$0 + 1] : nil }
    }

    private static func seed(_ model: AppModel) {
        var settings = UserSettings()
        settings.language = option("-ui-language") == "zh" ? .chinese : .english
        if arguments.contains("-ui-profile") {
            settings.heightCm = 175
            settings.weightKg = 70
            settings.ageYears = 30
            settings.sex = .male
        }
        if let limit = option("-ui-limit").flatMap(Int.init) { settings.dailyCallLimit = limit }
        do throws(Problem) {
            try model.update(settings)
            if arguments.contains("-ui-full-meal") {
                try model.add(
                    Meal(
                        id: UUID(), at: try! LocalDateTime("2026-11-23T13:00"),
                        items: (1...Limits.maxItems).map { FoodItem(name: "Item \($0)", grams: 10, kcal: 10) }))
            }
            guard arguments.contains("-ui-seed") else { return }
            try model.add(
                Meal(
                    id: UUID(), at: try! LocalDateTime("2026-11-23T08:10"),
                    items: [
                        FoodItem(name: "Oatmeal", grams: 240, kcal: 160),
                        FoodItem(name: "Banana", grams: 118, kcal: 105),
                    ]))
            try model.add(
                Meal(
                    id: UUID(), at: try! LocalDateTime("2026-11-23T12:05"),
                    items: [
                        FoodItem(name: "Rice", grams: 150, kcal: 195),
                        FoodItem(name: "Grilled chicken", grams: 100, kcal: 165),
                        FoodItem(name: "Broccoli", grams: 90, kcal: 31),
                    ]))
            try model.add(
                Meal(
                    id: UUID(), at: try! LocalDateTime("2026-11-21T19:30"),
                    items: [FoodItem(name: "Noodle soup", grams: 450, kcal: 480)]))
            try model.add(
                Meal(
                    id: UUID(), at: try! LocalDateTime("2025-12-31T20:00"),
                    items: [FoodItem(name: "Dumplings", grams: 300, kcal: 560)]))
        } catch {
            fatalError("UI test seed: expected the seed to be stored, saw \(error)")
        }
    }

    /// 1,200 input and 110 output tokens: 0.0035 USD.
    private static func transport(reply: String) -> Transport {
        { request throws(TransportFailure) in
            // A test that waits for the draft sees the progress screen on the way. Only `hold` keeps it up for
            // certain: the wait for the app to be idle after a tap can outlast 2 s.
            try? await Task.sleep(for: .seconds(reply == "hold" ? 600 : reply == "late" ? 40 : 2))
            switch reply {
            case "offline":
                throw TransportFailure(
                    what: "the request did not complete", expected: "a response from api.anthropic.com",
                    saw: "URL error -1009, The Internet connection appears to be offline.")
            case "invalid":
                return HTTPResponse(status: 200, body: body(text: "Here are the foods on the plate: rice and chicken."))
            case "empty":
                return HTTPResponse(status: 200, body: body(text: #"{"items":[]}"#))
            default:
                // A request with a dish description is answered with that one dish, so a test sees what left
                // with the photo.
                if let dish = dishDescription(in: request) {
                    return HTTPResponse(status: 200, body: body(text: oneItem(named: dish)))
                }
                return HTTPResponse(
                    status: 200,
                    body: body(
                        text: #"{"items":[{"name":"Rice","grams":150,"kcal":195},{"name":"Grilled chicken","grams":100,"kcal":165}]}"#
                    ))
            }
        }
    }

    /// The text between the marks of the block that follows the prompt, or nil for a request without one.
    private nonisolated static func dishDescription(in request: HTTPRequest) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: request.body) as? [String: Any],
            let messages = json["messages"] as? [[String: Any]],
            let content = messages.first?["content"] as? [[String: Any]],
            content.count == 3, let text = content[2]["text"] as? String,
            let open = text.range(of: "<description>"),
            let close = text.range(of: "</description>", range: open.upperBound..<text.endIndex)
        else { return nil }
        return String(text[open.upperBound..<close.lowerBound])
    }

    private nonisolated static func oneItem(named name: String) -> String {
        let reply: [String: Any] = ["items": [["name": name, "grams": 350, "kcal": 280]]]
        // A literal of strings and numbers always serializes.
        return String(decoding: try! JSONSerialization.data(withJSONObject: reply), as: UTF8.self)
    }

    private nonisolated static func body(text: String) -> Data {
        let message: [String: Any] = [
            "content": [["type": "text", "text": text]],
            "stop_reason": "end_turn",
            "usage": ["input_tokens": 1200, "output_tokens": 110],
        ]
        // A literal of strings and numbers always serializes.
        return try! JSONSerialization.data(withJSONObject: message)
    }
}
#endif
