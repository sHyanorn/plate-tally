import Core
import Energy
import Estimation
import Foundation
import Testing

@testable import Tally

private func complete() -> UserSettings {
    var settings = UserSettings()
    settings.heightCm = 175
    settings.weightKg = 70
    settings.ageYears = 30
    settings.sex = .male
    return settings
}

@Suite struct SettingsTests {
    @Test func aNewSettingsHasNoProfileTheLightFactorThirtyCallsAndChinese() {
        let settings = UserSettings()
        #expect(settings.profile == nil)
        #expect(settings.activity == .light)
        #expect(settings.dailyCallLimit == 30)
        #expect(settings.language == .chinese)
        #expect(settings.model == .claudeOpus)
    }

    @Test func theLanguagesAreChineseAndEnglishWithTheirLocales() {
        #expect(Language.allCases == [.chinese, .english])
        #expect(Language.chinese.locale.identifier == "zh-Hans")
        #expect(Language.english.locale.identifier == "en")
    }

    @Test func fourValuesMakeTheProfileOfTheEnergyTestVector() throws {
        let profile = try #require(complete().profile)
        #expect(try Energy.expenditure(profile) == 2555.5625)
    }

    @Test func theProfileFollowsTheActivityChoice() throws {
        var settings = complete()
        settings.activity = .heavy
        #expect(try #require(settings.profile).activity == .heavy)
    }

    @Test(arguments: ["height", "weight"])
    func aMissingOrZeroNumberLeavesNoProfile(field: String) {
        func profile(_ value: Double?) -> Profile? {
            var settings = complete()
            if field == "height" { settings.heightCm = value } else { settings.weightKg = value }
            return settings.profile
        }
        #expect(profile(nil) == nil)
        #expect(profile(0) == nil)
    }

    @Test func aMissingAgeOrSexLeavesNoProfile() {
        var noAge = complete()
        noAge.ageYears = nil
        var zeroAge = complete()
        zeroAge.ageYears = 0
        var noSex = complete()
        noSex.sex = nil
        #expect(noAge.profile == nil && zeroAge.profile == nil && noSex.profile == nil)
    }

    /// A blank field unsets its value, a number the profile takes replaces it, and any other text is refused and
    /// leaves the old value: a slip does not wipe a complete profile (D045).
    @Test func aProfileFieldTakesBlankOrAValueTheProfileTakes() throws {
        var settings = complete()
        try settings.take(" 180 ", for: .height)
        try settings.take("72,5", for: .weight)
        try settings.take("31", for: .age)
        #expect(settings.heightCm == 180 && settings.weightKg == 72.5 && settings.ageYears == 31)
        for (text, field) in [("0", ProfileField.age), ("30.5", .age), ("0", .height), ("abc", .weight), ("-3", .height)] {
            let before = settings
            let error = #expect(throws: ProfileError.self) { try settings.take(text, for: field) }
            #expect(settings == before)
            #expect(settings.profile != nil)
            #expect(error?.field == field)
        }
        #expect(
            ProfileError(field: .age, text: "30.5").description
                == #"the age was not saved: expected a whole number above 0, or nothing, saw "30.5""#)
        try settings.take("", for: .age)
        #expect(settings.ageYears == nil)
    }

    @Test func theFileRoundTripsWithEveryField() throws {
        var settings = complete()
        settings.activity = .atHome
        settings.dailyCallLimit = 12
        settings.language = .english
        settings.model = .kimi
        #expect(try UserSettings(decoding: settings.encoded()) == settings)
    }

    @Test func anEmptySettingsRoundTripsToo() throws {
        #expect(try UserSettings(decoding: UserSettings().encoded()) == UserSettings())
    }

    @Test func theFileHoldsTheVersionAndTheSettings() throws {
        let text = String(decoding: try UserSettings().encoded(), as: UTF8.self)
        #expect(
            text
                == #"{"settings":{"activity":"light","dailyCallLimit":30,"language":"zh-Hans","model":"claude-opus-5-6"},"version":1}"#
        )
    }

    /// A file written before the second model has no model and means Claude, now Claude Opus 5.6 (D032, D061).
    @Test func aFileWithoutAModelChoosesOpus() throws {
        let old = #"{"settings":{"activity":"moderate","ageYears":30,"dailyCallLimit":12,"heightCm":175,"language":"en","sex":"male","weightKg":70},"version":1}"#
        let settings = try UserSettings(decoding: Data(old.utf8))
        var expected = complete()
        expected.activity = .moderate
        expected.dailyCallLimit = 12
        expected.language = .english
        #expect(settings == expected)
        #expect(settings.model == .claudeOpus)
    }

    /// The bytes that the build before D061 wrote for these settings. They open, mean Claude Opus 5.6 and keep the
    /// profile, the limit and the language, and the next save names the new model.
    @Test func aFileThatNamesSonnetOpensAsOpusWithEverythingElseKept() throws {
        let old = #"{"settings":{"activity":"moderate","ageYears":41,"dailyCallLimit":12,"heightCm":172.5,"language":"en","model":"claude-sonnet-5-5","sex":"female","weightKg":68.4},"version":1}"#
        var expected = UserSettings()
        expected.heightCm = 172.5
        expected.weightKg = 68.4
        expected.ageYears = 41
        expected.sex = .female
        expected.activity = .moderate
        expected.dailyCallLimit = 12
        expected.language = .english
        expected.model = .claudeOpus
        let settings = try UserSettings(decoding: Data(old.utf8))
        #expect(settings == expected)
        #expect(settings.profile != nil)
        let saved = String(decoding: try settings.encoded(), as: UTF8.self)
        #expect(saved == old.replacingOccurrences(of: "claude-sonnet-5-5", with: "claude-opus-5-6"))
    }

    @Test func aFileThatNamesKimiKeepsKimi() throws {
        let old = #"{"settings":{"activity":"light","dailyCallLimit":30,"language":"zh-Hans","model":"kimi-k3.1-pro"},"version":1}"#
        #expect(try UserSettings(decoding: Data(old.utf8)).model == .kimi)
    }

    @Test func aModelTheAppDoesNotKnowIsRefused() {
        let file = #"{"settings":{"activity":"light","dailyCallLimit":30,"language":"en","model":"other"},"version":1}"#
        #expect(throws: FormatError.self) { try UserSettings(decoding: Data(file.utf8)) }
    }

    @Test(arguments: [0, 101, -3])
    func aLimitOutOfRangeIsRefusedWhenWritingAndWhenReading(limit: Int) {
        var settings = UserSettings()
        settings.dailyCallLimit = limit
        let written = #expect(throws: FormatError.self) { try settings.encoded() }
        #expect(written?.what == "the daily call limit is out of range")
        #expect(written?.saw == "\(limit)")
        let file = Data(#"{"settings":{"activity":"light","dailyCallLimit":\#(limit),"language":"en"},"version":1}"#.utf8)
        let read = #expect(throws: FormatError.self) { try UserSettings(decoding: file) }
        #expect(read?.expected == "1 to 100")
    }

    @Test func theBoundsOfTheLimitAreAccepted() throws {
        for limit in [1, 100] {
            var settings = UserSettings()
            settings.dailyCallLimit = limit
            #expect(try UserSettings(decoding: settings.encoded()).dailyCallLimit == limit)
        }
    }

    @Test func anotherVersionIsRefused() {
        let error = #expect(throws: FormatError.self) {
            try UserSettings(decoding: Data(#"{"settings":{},"version":2}"#.utf8))
        }
        #expect(error?.what == "the file has another version")
    }
}
