import Core
import Cost
import Energy
import Estimation
import Foundation

/// The language of the screens. The app starts in Chinese whatever the language of the device is.
public enum Language: String, Sendable, Codable, CaseIterable {
    case chinese = "zh-Hans"
    case english = "en"

    public var locale: Locale { Locale(identifier: rawValue) }
}

/// What the user sets (R13, R19): the language, the model, the profile, the activity factor and the daily call
/// limit. The keys are not here, because the package never holds them (R23).
public struct UserSettings: Equatable, Sendable, Codable {
    public static let dailyLimits = 1...100

    public var heightCm: Double?
    public var weightKg: Double?
    public var ageYears: Int?
    /// Unset until the user picks one: a default would change the estimate without being seen.
    public var sex: Sex?
    public var activity: ActivityLevel = .light
    public var dailyCallLimit = CallLog.defaultDailyLimit
    public var language = Language.chinese
    public var model = HostedModel.claudeOpus

    public init() {}

    private enum CodingKeys: String, CodingKey {
        case heightCm, weightKg, ageYears, sex, activity, dailyCallLimit, language, model
    }

    /// The Claude model of the builds before D061, as their settings files store it.
    private static let replacedModel = "claude-sonnet-5-5"

    /// Claude Opus 5.6 took the place of Claude Sonnet 5.5 (D061), so a file that names the old model means the new
    /// one, and so does a file from before the second model, which names none (D032).
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        heightCm = try values.decodeIfPresent(Double.self, forKey: .heightCm)
        weightKg = try values.decodeIfPresent(Double.self, forKey: .weightKg)
        ageYears = try values.decodeIfPresent(Int.self, forKey: .ageYears)
        sex = try values.decodeIfPresent(Sex.self, forKey: .sex)
        activity = try values.decode(ActivityLevel.self, forKey: .activity)
        dailyCallLimit = try values.decode(Int.self, forKey: .dailyCallLimit)
        language = try values.decode(Language.self, forKey: .language)
        let stored = try values.decodeIfPresent(String.self, forKey: .model)
        model =
            stored == nil || stored == Self.replacedModel
            ? .claudeOpus : try values.decode(HostedModel.self, forKey: .model)
    }

    /// The profile of R13, or nil until the four values are there and above 0. Expenditure needs all four.
    public var profile: Profile? {
        guard let heightCm, heightCm > 0, let weightKg, weightKg > 0, let ageYears, ageYears > 0, let sex else {
            return nil
        }
        return Profile(heightCm: heightCm, weightKg: weightKg, ageYears: ageYears, sex: sex, activity: activity)
    }

    /// Takes the text of a field of the profile (R13). A blank field unsets the value. A number that the profile
    /// takes replaces it: above 0, and a whole number for the age. Any other text changes nothing and is refused,
    /// so a slip of the finger does not replace a value that was there (D045).
    public mutating func take(_ text: String, for field: ProfileField) throws(ProfileError) {
        if text.allSatisfy(\.isWhitespace) {
            switch field {
            case .height: heightCm = nil
            case .weight: weightKg = nil
            case .age: ageYears = nil
            }
            return
        }
        guard let value = try? Number.parse(text, field: field.rawValue), value > 0 else {
            throw ProfileError(field: field, text: text)
        }
        switch field {
        case .height: heightCm = value
        case .weight: weightKg = value
        case .age:
            guard let years = Int(exactly: value) else { throw ProfileError(field: field, text: text) }
            ageYears = years
        }
    }

    fileprivate func validate() throws(FormatError) {
        guard Self.dailyLimits.contains(dailyCallLimit) else {
            throw FormatError(
                what: "the daily call limit is out of range",
                expected: "\(Self.dailyLimits.lowerBound) to \(Self.dailyLimits.upperBound)",
                saw: "\(dailyCallLimit)")
        }
    }
}

/// A number of the profile typed in settings.
public enum ProfileField: String, Sendable, CaseIterable {
    case height
    case weight
    case age
}

/// The text of a field of the profile is not a value that the profile takes, so the old value stays.
public struct ProfileError: PlateError, Equatable {
    public let field: ProfileField
    public let text: String

    public var what: String { "the \(field.rawValue) was not saved" }
    public var expected: String { field == .age ? "a whole number above 0, or nothing" : "a number above 0, or nothing" }
    public var saw: String { "\"\(text)\"" }
}

extension UserSettings: StoredValue {
    private struct File: Codable {
        var version: Int
        var settings: UserSettings
    }

    public func encoded() throws(FormatError) -> Data {
        try validate()
        return try StoredFile.encode(File(version: StoredFile.version, settings: self))
    }

    public init(decoding data: Data) throws(FormatError) {
        self = try StoredFile.decode(File.self, from: data).settings
        try validate()
    }
}
