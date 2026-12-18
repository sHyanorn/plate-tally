import Core
import CoreTransferable
import Cost
import Energy
import Estimation
import Ledger
import SwiftUI
import Tally
import UniformTypeIdentifiers

/// The model and its key, the profile, the activity factor and the call limit (R13, R19, R20), the cost totals (R18),
/// the export (R30) and the restore (R31). Every change is saved at once except a profile field, which is saved when
/// its typing ends or settings close. Then a blank field unsets its value; text that the profile cannot take keeps the
/// stored value and is named under the card (D045).
/// The key card is that of the chosen model, so a key typed there is saved for that model's provider only.
struct SettingsView: View {
    let model: AppModel
    let keys: Keys

    @Environment(\.dismiss) private var dismiss
    @Environment(\.locale) private var locale
    @State private var keyText = ""
    @State private var confirmingRemove = false
    @State private var problem: Problem?
    @State private var choosingFile = false
    /// The meals of the picked file until the restore is confirmed or cancelled.
    @State private var restoring: ExportedMeals?
    @State private var restoreProblem: Problem?
    @State private var heightText: String
    @State private var weightText: String
    @State private var ageText: String
    /// The identifier of the field being typed in. The number pads have no key that ends the typing.
    @FocusState private var focused: String?

    init(model: AppModel, keys: Keys) {
        self.model = model
        self.keys = keys
        _heightText = State(initialValue: model.settings.heightCm.map(plainNumber) ?? "")
        _weightText = State(initialValue: model.settings.weightKg.map(plainNumber) ?? "")
        _ageText = State(initialValue: model.settings.ageYears.map(String.init) ?? "")
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                group("Language") {
                    Picker("Language", selection: languageBinding) {
                        ForEach(Language.allCases, id: \.self) { language in
                            Text(verbatim: language.locale.localizedString(forIdentifier: language.rawValue) ?? language.rawValue)
                                .tag(language)
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .accessibilityIdentifier("language")
                }
                group("Model") {
                    Picker("Model", selection: modelBinding) {
                        ForEach(HostedModel.allCases, id: \.self) { hosted in
                            Text(verbatim: Self.name(of: hosted)).tag(hosted)
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .accessibilityIdentifier("model")
                }
                group("API key") {
                    SettingsCard {
                        HStack(spacing: 12) {
                            SecureField(Self.keyField(of: model.settings.model), text: $keyText)
                                .textInputAutocapitalization(.never)
                                .autocorrectionDisabled()
                                .tint(Palette.moss)
                                .focused($focused, equals: "api-key")
                                .accessibilityIdentifier("api-key")
                            Button("Save key", action: saveKey)
                                .buttonStyle(SmallPillStyle(prominent: false))
                                .disabled(trimmedKey.isEmpty)
                                .accessibilityIdentifier("save-key")
                        }
                        .settingsRow()
                        if model.hasKey {
                            SettingsDivider()
                            HStack(spacing: 12) {
                                Label("Key saved", systemImage: "checkmark")
                                Spacer(minLength: 8)
                                Button("Remove key", role: .destructive) { confirmingRemove = true }
                                    .buttonStyle(SmallPillStyle(prominent: false))
                                    .accessibilityIdentifier("remove-key")
                            }
                            .settingsRow()
                        }
                    }
                }
                group("Profile") {
                    SettingsCard {
                        field("Height (cm)", text: $heightText, id: "height", keyboard: .decimalPad)
                        SettingsDivider()
                        field("Weight (kg)", text: $weightText, id: "weight", keyboard: .decimalPad)
                        SettingsDivider()
                        field("Age (years)", text: $ageText, id: "age", keyboard: .numberPad)
                        SettingsDivider()
                        sexRow
                    }
                    ForEach(profileProblems, id: \.what) { ProblemText(problem: $0) }
                }
                group("Activity", detail: activityFactor) {
                    Picker("Activity", selection: activityBinding) {
                        ForEach(ActivityLevel.allCases, id: \.self) { level in
                            Text(Self.name(of: level)).tag(level)
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                }
                group("Calls") {
                    SettingsCard {
                        Stepper(value: limitBinding, in: UserSettings.dailyLimits) {
                            LabeledContent("Daily limit", value: "\(model.settings.dailyCallLimit)")
                        }
                        .settingsRow()
                        .accessibilityIdentifier("daily-limit")
                    }
                }
                group("Usage") {
                    SettingsCard {
                        let today = model.today
                        LabeledContent("Calls today") {
                            Text("\(model.callLog.count(on: today)) of \(model.settings.dailyCallLimit)")
                        }
                        .settingsRow()
                        SettingsDivider()
                        LabeledContent("Cost today") { costLines(model.callLog.totals(on: today)) }.settingsRow()
                        SettingsDivider()
                        LabeledContent("Cost this month") { costLines(model.callLog.totals(inMonthOf: today)) }
                            .settingsRow()
                        SettingsDivider()
                        LabeledContent("Version", value: Self.version).settingsRow()
                    }
                }
                group("History") {
                    SettingsCard {
                        exportRow
                        SettingsDivider()
                        restoreRow
                    }
                }
            }
            .padding(.horizontal, Metrics.margin)
            .padding(.bottom, Metrics.margin)
            .foregroundStyle(Palette.ink)
        }
        .scrollDismissesKeyboard(.interactively)
        .safeAreaInset(edge: .top, spacing: 0) {
            SheetHeader(title: "Settings", titleID: "settings-title") {
                Button("Done") {
                    commitProfile()
                    // A profile that could not be written keeps settings open under its alert.
                    if problem == nil { dismiss() }
                }
                .buttonStyle(SmallPillStyle(prominent: true))
                // The keyboard's bar has a Done of its own, so a query by the label finds two.
                .accessibilityIdentifier("settings-done")
            }
        }
        .background(Palette.canvas)
        .toolbar {
            ToolbarItemGroup(placement: .keyboard) {
                Spacer()
                Button("Done") { focused = nil }.accessibilityIdentifier("keyboard-done")
            }
        }
        // A key typed for one model is never saved for the other.
        .onChange(of: model.settings.model) { keyText = "" }
        .onChange(of: focused) { left, _ in
            if let left, let field = ProfileField(rawValue: left) { commit(field) }
        }
        // A swipe down closes settings without Done or the end of the typing.
        .onDisappear(perform: commitProfile)
        .confirmationDialog("Remove the saved key?", isPresented: $confirmingRemove, titleVisibility: .visible) {
            Button("Remove", role: .destructive) { removeKey() }
            Button("Cancel", role: .cancel) {}
        }
        .problemAlert("Could not save", $problem)
        .fileImporter(isPresented: $choosingFile, allowedContentTypes: [.json]) { read($0) }
        .confirmationDialog(
            "Replace all meals?",
            isPresented: Binding(main: { restoring != nil }, set: { if !$0 { restoring = nil } }),
            titleVisibility: .visible, presenting: restoring
        ) { exported in
            Button("Replace", role: .destructive) { restore(exported) }
            Button("Cancel", role: .cancel) {}
        } message: { exported in
            let count = exported.ledger.meals.count
            let first = dayName(exported.days.lowerBound, today: model.today, model: model, locale: locale, short: true)
            let last = dayName(exported.days.upperBound, today: model.today, model: model, locale: locale, short: true)
            Text("The file holds \(count) meals from \(first) to \(last). They replace all meals on this phone.")
        }
        .problemAlert("Could not restore", $restoreProblem)
        .designSheet()
    }

    /// A group of settings under its caption, with an optional figure at the end of the caption row.
    private func group(
        _ title: LocalizedStringKey, detail: String? = nil, @ViewBuilder content: () -> some View
    ) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text(title).accessibilityAddTraits(.isHeader)
                if let detail {
                    Spacer(minLength: 8)
                    Text(verbatim: detail)
                }
            }
            .textRole(.caption)
            .foregroundStyle(Palette.ink2)
            content()
        }
    }

    private func field(_ title: LocalizedStringKey, text: Binding<String>, id: String, keyboard: UIKeyboardType) -> some View {
        LabeledContent(title) {
            TextField("", text: text)
                .keyboardType(keyboard)
                .multilineTextAlignment(.trailing)
                .textRole(.name)
                .tint(Palette.moss)
                .focused($focused, equals: id)
                .accessibilityIdentifier(id)
        }
        .settingsRow()
    }

    /// The whole row opens the menu, as a row of a list does: with the number pad up after the age, only the
    /// top of the row stays in sight.
    private var sexRow: some View {
        Menu {
            Picker(selection: sexBinding) {
                ForEach(Self.sexes, id: \.self) { sex in
                    Text(Self.name(of: sex)).tag(sex)
                }
            } label: {
                EmptyView()
            }
        } label: {
            HStack(spacing: 6) {
                Text("Sex")
                Spacer(minLength: 8)
                Text(Self.name(of: model.settings.sex))
                Image(systemName: "chevron.up.chevron.down")
                    .font(.system(.footnote, design: .rounded, weight: .bold))
                    .accessibilityHidden(true)
            }
            .foregroundStyle(Palette.ink)
            .frame(maxWidth: .infinity)
            .settingsRow()
            .contentShape(.rect)
        }
        .accessibilityIdentifier("sex")
    }

    /// Opens the share sheet with the two files of the export (D056). The row is laid out as the sex row is.
    private var exportRow: some View {
        let day = model.today
        let items = ExportFile.allCases.map { ExportItem(file: $0, ledger: model.ledger, day: day) }
        return ShareLink(items: items, preview: { SharePreview($0.name) }) {
            HStack(spacing: 6) {
                Text("Export")
                Spacer(minLength: 8)
                Image(systemName: "square.and.arrow.up")
                    .font(.system(.footnote, design: .rounded, weight: .bold))
                    .accessibilityHidden(true)
            }
            .foregroundStyle(Palette.ink)
            .frame(maxWidth: .infinity)
            .settingsRow()
            .contentShape(.rect)
        }
        .accessibilityIdentifier("export")
    }

    /// Opens the file picker for an exported meals file (D057). The row is laid out as the export row is.
    private var restoreRow: some View {
        Button {
            choosingFile = true
        } label: {
            HStack(spacing: 6) {
                Text("Restore from file")
                Spacer(minLength: 8)
                Image(systemName: "square.and.arrow.down")
                    .font(.system(.footnote, design: .rounded, weight: .bold))
                    .accessibilityHidden(true)
            }
            .foregroundStyle(Palette.ink)
            .frame(maxWidth: .infinity)
            .settingsRow()
            .contentShape(.rect)
        }
        .accessibilityIdentifier("restore")
    }

    /// The factor of the chosen level tells what the level means; the segments hold only the names.
    private var activityFactor: String {
        "×" + model.settings.activity.factor.formatted(.number.precision(.fractionLength(2)))
    }

    /// One line per currency billed (D032). Before the first call, 0 in the currency of the chosen model.
    private func costLines(_ totals: [Money]) -> some View {
        let currency = (try? Pricing.currency(of: model.settings.model.rawValue)) ?? .usd
        let lines = totals.isEmpty ? [Money(0, currency)] : totals
        return VStack(alignment: .trailing, spacing: 2) {
            ForEach(lines, id: \.currency) { line in
                Text(verbatim: money(line))
            }
        }
    }

    private var trimmedKey: String { keyText.trimmingCharacters(in: .whitespacesAndNewlines) }

    private var modelBinding: Binding<HostedModel> {
        Binding(main: { model.settings.model }, set: { value in change { $0.model = value } })
    }

    private var languageBinding: Binding<Language> {
        Binding(main: { model.settings.language }, set: { value in change { $0.language = value } })
    }

    private var sexBinding: Binding<Sex?> {
        Binding(main: { model.settings.sex }, set: { value in change { $0.sex = value } })
    }

    private var activityBinding: Binding<ActivityLevel> {
        Binding(main: { model.settings.activity }, set: { value in change { $0.activity = value } })
    }

    private var limitBinding: Binding<Int> {
        Binding(main: { model.settings.dailyCallLimit }, set: { value in change { $0.dailyCallLimit = value } })
    }

    /// Saves the value of a profile field when the profile takes its text. Other text stays in the field, the
    /// stored value stays, and `profileProblems` names the field. It runs when the typing ends, not on each key: a
    /// value deleted key by key passes through blank, which would unset it before the new value is typed.
    private func commit(_ field: ProfileField) {
        var next = model.settings
        guard (try? next.take(text(of: field), for: field)) != nil, next != model.settings else { return }
        change { $0 = next }
    }

    private func commitProfile() {
        ProfileField.allCases.forEach(commit)
    }

    private func text(of field: ProfileField) -> String {
        switch field {
        case .height: heightText
        case .weight: weightText
        case .age: ageText
        }
    }

    /// The fields whose text the profile does not take, in the order of the card. A field being typed in is not
    /// named: its text is not saved until the typing ends.
    private var profileProblems: [Problem] {
        ProfileField.allCases.filter { $0.rawValue != focused }.compactMap { field -> Problem? in
            var settings = model.settings
            do throws(ProfileError) {
                try settings.take(text(of: field), for: field)
                return nil
            } catch {
                return Problem(error)
            }
        }
    }

    private func change(_ edit: (inout UserSettings) -> Void) {
        var next = model.settings
        edit(&next)
        do throws(Problem) {
            try model.update(next)
        } catch {
            problem = error
        }
    }

    /// Reads the picked file, which lies outside the app and can be read only while access to it is open.
    private func read(_ picked: Result<URL, any Error>) {
        let url: URL
        switch picked {
        case .success(let found):
            url = found
        case .failure(let error):
            restoreProblem = Problem(
                FormatError(
                    what: "the file cannot be opened", expected: "a file from the picker",
                    saw: error.localizedDescription))
            return
        }
        let opened = url.startAccessingSecurityScopedResource()
        defer { if opened { url.stopAccessingSecurityScopedResource() } }
        do throws(Problem) {
            restoring = try ExportedMeals(contentsOf: url)
        } catch {
            restoreProblem = error
        }
    }

    private func restore(_ exported: ExportedMeals) {
        do throws(Problem) {
            try model.restore(exported)
        } catch {
            restoreProblem = error
        }
    }

    private func saveKey() {
        do throws(KeychainError) {
            try keys.store(for: model.settings.model).save(trimmedKey)
            keyText = ""
            model.refreshKey()
        } catch {
            problem = Problem(error)
        }
    }

    private func removeKey() {
        do throws(KeychainError) {
            try keys.store(for: model.settings.model).remove()
            model.refreshKey()
        } catch {
            problem = Problem(error)
        }
    }

    private static let sexes: [Sex?] = [nil, .female, .male]

    /// Product names, the same in both languages.
    private static func name(of hosted: HostedModel) -> String {
        switch hosted {
        case .claudeSonnet: "Claude Sonnet 5.5"
        case .kimi: "Kimi K3.1 Pro"
        }
    }

    private static func keyField(of hosted: HostedModel) -> LocalizedStringKey {
        switch hosted {
        case .claudeSonnet: "Anthropic API key"
        case .kimi: "Kimi API key"
        }
    }

    private static func name(of sex: Sex?) -> LocalizedStringKey {
        switch sex {
        case nil: "Not set"
        case .female?: "Female"
        case .male?: "Male"
        }
    }

    private static func name(of level: ActivityLevel) -> LocalizedStringKey {
        switch level {
        case .sedentary: "Sedentary"
        case .atHome: "At home"
        case .light: "Light"
        case .moderate: "Moderate"
        case .heavy: "Heavy"
        }
    }

    /// The name and the build number that CI gave the app.
    private static let version = "\(infoValue("CFBundleShortVersionString")) (\(infoValue("CFBundleVersion")))"
}

// A missing key stops the app, because CI sets both and a wrong build must not be installed unnoticed.
private func infoValue(_ key: String) -> String {
    let value = Bundle.main.object(forInfoDictionaryKey: key)
    guard let text = value as? String else {
        fatalError("Info.plist key \(key): expected a string, saw \(String(describing: value))")
    }
    return text
}

/// One file of the export. The share sheet asks for it once a target is chosen, so the meals are encoded then and
/// not each time settings are drawn.
struct ExportItem: Transferable {
    let file: ExportFile
    let ledger: Ledger
    let day: LocalDay

    var name: String { file.name(on: day) }

    static var transferRepresentation: some TransferRepresentation {
        FileRepresentation(exportedContentType: .json) { try $0.written() }
            .exportingCondition { $0.file == .meals }
        FileRepresentation(exportedContentType: .commaSeparatedText) { try $0.written() }
            .exportingCondition { $0.file == .dayTotals }
    }

    /// The file under its name in the temporary folder. The system copies it from there.
    func written() throws -> SentTransferredFile {
        let url = URL.temporaryDirectory.appending(path: name)
        try file.data(of: ledger).write(to: url, options: .atomic)
        return SentTransferredFile(url)
    }
}

/// Rows of settings on one card.
private struct SettingsCard<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        VStack(spacing: 0) {
            content
        }
        .textRole(.body)
        .padding(.horizontal, 20)
        .padding(.vertical, 4)
        .background(Palette.surface, in: .rect(cornerRadius: Metrics.cardRadius))
    }
}

private struct SettingsDivider: View {
    var body: some View {
        Rectangle().fill(Palette.line).frame(height: 1)
    }
}

extension View {
    fileprivate func settingsRow() -> some View {
        frame(minHeight: 52)
    }
}

/// A small round button inside a row or beside a title. The prominent one is ink, the other the second surface.
private struct SmallPillStyle: ButtonStyle {
    let prominent: Bool

    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .textRole(.label)
            .lineLimit(1)
            .padding(.horizontal, 16)
            .frame(minHeight: 36)
            .foregroundStyle(prominent ? Palette.onInk : Palette.ink)
            .background(prominent ? Palette.ink : Palette.surface2, in: .capsule)
            .contentShape(.capsule)
            .opacity(isEnabled ? (configuration.isPressed ? 0.7 : 1) : 0.4)
    }
}
