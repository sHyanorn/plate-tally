import Core
import PhotosUI
import SwiftUI
import Tally

/// A screen on the stack above today.
enum Route: Hashable {
    case meal(UUID)
    case history
    case day(LocalDay)
}

/// One analysis, from the photo's source to the saved meal.
private struct Capture: Identifiable {
    let id = UUID()
    let source: PhotoSource
}

/// Today (R15) with the bar of the ways to log a meal. Past days open from the history (R28).
struct DayView: View {
    let model: AppModel
    let keys: Keys

    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.dynamicTypeSize) private var typeSize
    /// Read from the clock again at local midnight and when the app becomes active, so the screen moves on to
    /// the new day.
    @State private var today: LocalDay
    @State private var path: [Route] = []
    @State private var showSettings = false
    @State private var showConverter = false
    @State private var showCamera = false
    @State private var showLibrary = false
    @State private var pickedItem: PhotosPickerItem?
    @State private var capture: Capture?
    @State private var showRefusal = false
    @State private var photoProblem: Problem?

    init(model: AppModel, keys: Keys) {
        self.model = model
        self.keys = keys
        _today = State(initialValue: model.today)
    }

    /// Grows with every saved item, whichever screen saved it, and with nothing else.
    private var storedItems: Int { model.ledger.meals.reduce(0) { $0 + $1.items.count } }

    var body: some View {
        NavigationStack(path: $path) {
            DayContent(model: model, day: today, today: today, path: $path) {
                showSettings = true
            }
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("Settings", systemImage: "gearshape") { showSettings = true }
                        .accessibilityIdentifier("settings")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("History", systemImage: "calendar") { path.append(.history) }
                        .accessibilityIdentifier("history")
                }
            }
            .navigationDestination(for: Route.self) { route in
                switch route {
                case .meal(let id):
                    StoredMealView(model: model, id: id)
                case .history:
                    HistoryView(model: model, today: today, open: open)
                case .day(let day):
                    DayContent(model: model, day: day, today: today, path: $path) { showSettings = true }
                }
            }
            .safeAreaBar(edge: .bottom) {
                entries
                    .padding(.horizontal, Metrics.margin)
                    .padding(.vertical, 8)
                    // The canvas hides the meals that scroll under the bar, as in the converter. Without it they
                    // show between and below the pills.
                    .background(Palette.canvas)
            }
        }
        .sheet(isPresented: $showSettings) { SettingsView(model: model, keys: keys) }
        .sheet(isPresented: $showConverter) { ConverterView(model: model) }
        .fullScreenCover(item: $capture) { capture in
            CaptureFlow(model: model, source: capture.source) { self.capture = nil }
        }
        .fullScreenCover(isPresented: $showCamera) {
            CameraPicker(
                onImage: { image in
                    showCamera = false
                    capture = Capture(source: .camera(image))
                },
                onFailure: { problem in
                    showCamera = false
                    photoProblem = problem
                },
                onCancel: { showCamera = false }
            )
            .ignoresSafeArea()
        }
        .photosPicker(isPresented: $showLibrary, selection: $pickedItem, matching: .images)
        .onChange(of: pickedItem) { _, item in
            guard let item else { return }
            pickedItem = nil
            capture = Capture(source: .library(item))
        }
        .alert(
            LocalizedStringKey(model.hasKey ? "Daily limit reached" : "No API key"), isPresented: $showRefusal
        ) {
            if model.hasKey {
                Button("OK") {}
            } else {
                Button("Open settings") { showSettings = true }
                Button("Cancel", role: .cancel) {}
            }
        } message: {
            if model.hasKey {
                Text("\(model.callLog.count(on: model.today)) of \(model.settings.dailyCallLimit)")
            }
        }
        .problemAlert("Could not use the photo", $photoProblem)
        // While the capture flow is open it shows this problem itself: from the day, the alert would close the
        // cover and lose the draft.
        .problemAlert(
            "Could not save",
            Binding(
                main: { capture == nil ? model.storeProblem : nil },
                set: { if $0 == nil { model.dismissStoreProblem() } })
        )
        .sensoryFeedback(.success, trigger: storedItems) { old, new in new > old }
        .onChange(of: scenePhase) { _, phase in
            guard phase == .active else { return }
            model.refreshKey()
            today = model.today
        }
        // A screen left open past midnight moves on, so a meal saved after it is on the day shown.
        .task(id: today) {
            while model.today == today {
                do { try await Task.sleep(for: model.untilNextDay) } catch { return }
            }
            today = model.today
        }
    }

    /// Today is the root, so its row in the history goes back there; any other day opens above the history.
    private func open(_ day: LocalDay) {
        if day == today {
            path.removeAll()
        } else {
            path.append(.day(day))
        }
    }

    /// Whether the device has a camera. The UI tests show its button on the simulator for the picture of the layout.
    private var hasCamera: Bool {
        #if DEBUG
        if UITestHarness.showsCamera { return true }
        #endif
        return CameraPicker.isAvailable
    }

    /// The ways to log a meal, in reach of the thumb: the camera in the middle as the primary button, the library
    /// and the converter on either side (D048). Without a camera only the two others. In one row the two quiet
    /// buttons keep the width of their words and the camera takes the rest, since equal thirds cut its label. A row
    /// that does not fit, and any accessibility text size, puts the two quiet buttons above the camera; they share
    /// their row and shrink their words before a third row covers the meals.
    @ViewBuilder private var entries: some View {
        let quiet = HStack(spacing: 10) {
            photoButton
            manualButton
        }
        if !hasCamera {
            quiet
        } else if typeSize.isAccessibilitySize {
            VStack(spacing: 10) {
                quiet
                cameraButton
            }
        } else {
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 10) {
                    photoButton.fixedSize(horizontal: true, vertical: false)
                    cameraButton
                    manualButton.fixedSize(horizontal: true, vertical: false)
                }
                VStack(spacing: 10) {
                    quiet
                    cameraButton
                }
            }
        }
    }

    private var cameraButton: some View {
        Button(action: takePhoto) {
            Label("Take photo", systemImage: "camera").frame(maxWidth: .infinity)
        }
        .buttonStyle(PillButtonStyle())
        .accessibilityIdentifier("take-photo")
    }

    private var photoButton: some View {
        Button(action: choosePhoto) {
            Text("Photos").minimumScaleFactor(0.5).frame(maxWidth: .infinity)
        }
        .buttonStyle(PillButtonStyle(kind: .quiet))
        .accessibilityIdentifier("choose-photo")
    }

    /// The converter until a form of its own replaces it. It needs no key and no call, so it is always there.
    private var manualButton: some View {
        Button {
            showConverter = true
        } label: {
            Text("Log by hand").minimumScaleFactor(0.5).frame(maxWidth: .infinity)
        }
        .buttonStyle(PillButtonStyle(kind: .quiet))
        .accessibilityIdentifier("log-by-hand")
    }

    /// The limit and the key are checked before the photo is taken, so no photo is wasted: while either refuses,
    /// a photo button shows the refusal (R19, R20).
    private func takePhoto() {
        if model.analysisRefusal == nil {
            showCamera = true
        } else {
            showRefusal = true
        }
    }

    private func choosePhoto() {
        guard model.analysisRefusal == nil else {
            showRefusal = true
            return
        }
        #if DEBUG
        if let picture = UITestHarness.photo {
            capture = Capture(source: .camera(picture))
            return
        }
        #endif
        showLibrary = true
    }
}

/// "Today", or the weekday, day and month, with the year when it is not this year. The short form, for a list,
/// leaves out the weekday and gives the month short, "Dec 31, 2025", so the date fits whole (D049).
@MainActor
func dayName(_ day: LocalDay, today: LocalDay, model: AppModel, locale: Locale, short: Bool = false) -> Text {
    if day == today { return Text("Today") }
    // Noon, because a clock change at midnight can skip the first hour of a day. 12:00 is always a valid time.
    let noon = model.instant(of: try! LocalDateTime(day: day, hour: 12, minute: 0))
    let full = Date.FormatStyle.dateTime.weekday(.wide).day().month(.wide)
    let style = short ? Date.FormatStyle.dateTime.day().month(.abbreviated) : full
    return Text(noon.formatted((day.year == today.year ? style : style.year()).locale(locale)))
}

/// The meal a delete removes, so that two meals of a day are told apart: its day as the history names it and its
/// time as its card gives it, its first item and its number of items, and its energy, "Today 12:05 PM · Rice,
/// 3 items total · ≈ 391 kcal" (D050). A meal of one item gives its name alone, and a meal without items, from a
/// file older than D035, its time and energy. The first item with a name stands for the meal; without one, the meal
/// gives its number of items as its card does (D058).
@MainActor
func mealSummary(_ meal: Meal, model: AppModel, locale: Locale) -> Text {
    let time = model.instant(of: meal.at)
        .formatted(Date.FormatStyle(date: .omitted, time: .shortened).locale(locale))
    let when =
        dayName(meal.at.day, today: model.today, model: model, locale: locale, short: true)
        + Text(verbatim: " \(time)")
    let energy = kcalText(meal.totalKcal)
    guard let first = meal.items.first(where: { !$0.name.isEmpty }) else {
        if meal.items.count < 2 { return when + Text(verbatim: " · \(energy)") }
        return Text("\(when) · \(meal.items.count) items") + Text(verbatim: " · \(energy)")
    }
    if meal.items.count == 1 { return when + Text(verbatim: " · \(first.name) · \(energy)") }
    return Text("\(when) · \(first.name), \(meal.items.count) items total · \(energy)")
}

/// One day: what was eaten, the intake and the estimated expenditure. No difference, no target (D004). A meal
/// opens on a tap and is deleted by a swipe.
private struct DayContent: View {
    let model: AppModel
    let day: LocalDay
    let today: LocalDay
    @Binding var path: [Route]
    let addProfile: () -> Void

    @Environment(\.locale) private var locale
    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var deleting: Meal?
    @State private var deleteProblem: Problem?

    private var meals: [Meal] { model.meals(on: day) }

    var body: some View {
        List {
            dayName(day, today: today, model: model, locale: locale)
                .textRole(.pageTitle)
                .lineLimit(typeSize.isAccessibilitySize ? 2 : 1)
                .minimumScaleFactor(0.6)
                .accessibilityAddTraits(.isHeader)
                .accessibilityIdentifier("day-title")
                .plainListRow()
            EnergyHero(intake: model.intake(on: day), expenditure: model.expenditure, addProfile: addProfile)
                .plainListRow()
            if meals.isEmpty {
                EmptyDay().plainListRow()
            }
            ForEach(meals, id: \.id) { meal in
                Button {
                    path.append(.meal(meal.id))
                } label: {
                    MealCard(
                        meal: meal,
                        time: model.instant(of: meal.at)
                            .formatted(Date.FormatStyle(date: .omitted, time: .shortened).locale(locale)))
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("meal-row")
                .cardListRow()
                .swipeActions(edge: .trailing) {
                    Button("Delete", role: .destructive) { deleting = meal }
                }
            }
        }
        .listStyle(.plain)
        .listRowSpacing(Metrics.gap)
        .scrollContentBackground(.hidden)
        .background(Palette.canvas)
        .foregroundStyle(Palette.ink)
        .confirmationDialog(
            "Delete this meal?",
            isPresented: Binding(main: { deleting != nil }, set: { if !$0 { deleting = nil } }),
            titleVisibility: .visible, presenting: deleting
        ) { meal in
            Button("Delete", role: .destructive) { delete(meal) }
            Button("Cancel", role: .cancel) {}
        } message: { meal in
            mealSummary(meal, model: model, locale: locale)
        }
        .problemAlert("Could not delete", $deleteProblem)
    }

    private func delete(_ meal: Meal) {
        do throws(Problem) {
            try model.deleteMeal(id: meal.id)
        } catch {
            deleteProblem = error
        }
    }
}

/// The intake as a moss price tag beside the outlined expenditure. They stand side by side and nothing compares
/// them (R15, D004). At accessibility text sizes the two stack.
private struct EnergyHero: View {
    let intake: Double
    let expenditure: Double?
    let addProfile: () -> Void

    @Environment(\.dynamicTypeSize) private var typeSize
    @ScaledMetric(relativeTo: .title) private var sideWidth: CGFloat = 136
    /// The height of a block inside its 18 pt padding, 132 pt in all.
    @ScaledMetric(relativeTo: .largeTitle) private var innerHeight: CGFloat = Metrics.tagHeight - 36

    var body: some View {
        let stacked = typeSize.isAccessibilitySize
        let layout = stacked ? AnyLayout(VStackLayout(spacing: 10)) : AnyLayout(HStackLayout(spacing: 10))
        // Stacked, each block is as high as its text: the height that keeps two blocks side by side even would
        // push the meals below the first screen (D049).
        let minHeight = stacked ? 0 : innerHeight
        layout {
            EnergyTag(label: "Intake", kcal: intake, id: "intake", minHeight: minHeight)
            VStack(alignment: .leading) {
                // The unit goes below the label: beside it, the two need 126 pt of the 108 the block has, and
                // the label would shrink below the size of "Intake".
                VStack(alignment: .leading, spacing: 2) {
                    Text("Expenditure").textRole(.label).lineLimit(1).minimumScaleFactor(0.6)
                    if expenditure != nil {
                        Text(verbatim: "kcal").textRole(.unit).accessibilityHidden(true)
                    }
                }
                Spacer(minLength: 8)
                if let expenditure {
                    KcalNumber(kcal: expenditure, role: .sideNumber)
                } else {
                    Button(action: addProfile) {
                        Text("Add profile")
                            .underline()
                            .lineLimit(2)
                            .frame(maxWidth: .infinity, minHeight: 44, alignment: .bottomLeading)
                            .contentShape(.rect)
                    }
                    .buttonStyle(.plain)
                    .textRole(.label)
                    .accessibilityIdentifier("add-profile")
                }
            }
            .frame(width: stacked ? nil : sideWidth - 28)
            .frame(
                maxWidth: stacked ? CGFloat.infinity : nil, minHeight: minHeight, maxHeight: .infinity,
                alignment: .leading)
            .padding(.vertical, 18)
            .padding(.horizontal, 14)
            .background(Palette.surface, in: .rect(cornerRadius: Metrics.tagRadius))
            .overlay { RoundedRectangle(cornerRadius: Metrics.tagRadius).strokeBorder(Palette.line, lineWidth: 1.5) }
            .modifier(EnergyReading(label: "Expenditure", kcal: expenditure, id: "expenditure"))
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

/// A meal leads with its time, its number of items and its energy, which tell the meals of a day apart, and
/// then its names, on at most two lines at the usual text sizes (D049).
private struct MealCard: View {
    let meal: Meal
    let time: String

    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let header = Text("\(time) · \(meal.items.count) items").textRole(.name)
        // An item without a name adds none (D058).
        let named = meal.items.map(\.name).filter { !$0.isEmpty }
        let names = Text(named.joined(separator: ", "))
            .textRole(.body)
            .foregroundStyle(Palette.ink2)
        Group {
            if typeSize.isAccessibilitySize {
                VStack(alignment: .leading, spacing: 6) {
                    header
                    HStack(alignment: .lastTextBaseline, spacing: 4) {
                        KcalNumber(kcal: meal.totalKcal, role: .cardNumber)
                        Text(verbatim: "kcal").textRole(.caption).foregroundStyle(Palette.ink2)
                            .accessibilityHidden(true)
                    }
                    if !named.isEmpty { names }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            } else {
                HStack(alignment: .top, spacing: 14) {
                    VStack(alignment: .leading, spacing: 4) {
                        // The time and the count take their room first; the names wrap below them.
                        header.fixedSize()
                        if !named.isEmpty { names.lineLimit(2) }
                    }
                    Spacer(minLength: 8)
                    VStack(alignment: .trailing, spacing: 4) {
                        KcalNumber(kcal: meal.totalKcal, role: .cardNumber)
                        Text(verbatim: "kcal").textRole(.caption).foregroundStyle(Palette.ink2)
                            .accessibilityHidden(true)
                    }
                    .layoutPriority(1)
                }
            }
        }
        .frame(minHeight: 56)
        .cardPadding()
        .contentShape(.rect)
    }
}

/// A day without meals, or a history without days: an outlined card that names the state.
struct EmptyDay: View {
    @ScaledMetric(relativeTo: .title) private var circle: CGFloat = 64

    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: "fork.knife")
                .font(.system(.title, design: .rounded, weight: .semibold))
                .frame(width: circle, height: circle)
                .background(Palette.surface2, in: .circle)
                .accessibilityHidden(true)
            Text("No meals").textRole(.name).foregroundStyle(Palette.ink2)
        }
        .frame(maxWidth: .infinity, minHeight: 220)
        .overlay { RoundedRectangle(cornerRadius: Metrics.cardRadius).strokeBorder(Palette.line, lineWidth: 2) }
    }
}
