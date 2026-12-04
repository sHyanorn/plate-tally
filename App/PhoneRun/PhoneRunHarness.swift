#if DEBUG
import Foundation
import PhoneRun

/// The app under the UI tests. `-ui-test` gives a fresh folder, a stand-in client and stand-in downloads, and
/// readings from the launch arguments, so no test touches the network or a model. Release builds (TestFlight)
/// hold none of this.
///
/// - `-ui-no-build-info`: run as a build without BuildInfo.json.
/// - `-ui-delay <s>`: seconds per call (0.05).
/// - `-ui-memory <bytes>`: os_proc_available_memory (4 GB); `-ui-battery <level>` (0.9, not charging);
///   `-ui-heat`: the thermal state critical.
/// - `-ui-cpu`: the load puts the layers and the image encoder on the CPU.
/// - `-ui-wrong-image`: the second trial image arrives with other bytes once.
enum PhoneRunHarness {
    @MainActor static func runner(buildInfo: BuildInfo?, chatPrompt: Data) -> Runner? {
        let arguments = ProcessInfo.processInfo.arguments
        guard arguments.contains("-ui-test") else { return nil }
        func value(_ name: String) -> Double? {
            arguments.firstIndex(of: name).flatMap { Double(arguments[$0 + 1]) }
        }
        let memory = Int(value("-ui-memory") ?? 4_000_000_000)
        let battery = value("-ui-battery") ?? 0.9
        let thermal: ThermalState = arguments.contains("-ui-heat") ? .critical : .nominal
        let engine = StandInEngine(
            delay: .milliseconds(Int((value("-ui-delay") ?? 0.05) * 1000)),
            device: arguments.contains("-ui-cpu") ? "CPU" : "MTL0")
        let wrong = arguments.contains("-ui-wrong-image") ? [Downloads.images[1].name] : []
        return Runner(
            root: FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString),
            buildInfo: arguments.contains("-ui-no-build-info") ? nil : buildInfo, chatPrompt: chatPrompt,
            effects: Effects(
                engine: engine, downloader: StandInDownloads(wrong: Set(wrong)),
                readings: {
                    let phone = Phone.readings()
                    return DeviceReadings(
                        modelIdentifier: phone.modelIdentifier, iosVersion: phone.iosVersion, availableMemory: memory,
                        footprint: phone.footprint, thermalState: thermal, batteryLevel: battery, charging: false)
                },
                freeSpace: { _ in 100_000_000_000 }, digest: digest,
                fileDigest: { digest(try Data(contentsOf: $0)) }))
    }

    /// A stand-in download ends with the SHA-256 it stands for; other bytes (records, the run file, the chat prompt)
    /// get their real digest.
    @Sendable static func digest(_ data: Data) -> String {
        let tail = data.suffix(64)
        if tail.count == 64, let text = String(data: tail, encoding: .ascii),
            text.allSatisfy({ $0.isHexDigit && !$0.isUppercase })
        {
            return text
        }
        return FileHash.sha256(data)
    }
}

/// Answers each call after a fixed delay with a reply that P2 accepts; the load reports where the layers went.
private struct StandInEngine: Engine {
    let delay: Duration
    let device: String

    func load(model: URL, imageEncoder: URL) async -> LoadOutcome {
        let layers = (0..<33).map { "load_tensors: layer \(String(repeating: " ", count: 3 - String($0).count))\($0) "
            + "assigned to device \(device), is_swa = 0" }
        let offloaded = device == "CPU" ? 0 : 33
        let log = layers + [
            "load_tensors: offloaded \(offloaded)/33 layers to GPU", "mtmd_backends: using \(device) backend",
        ]
        return .loaded(seconds: 0.5, log: log.joined(separator: "\n") + "\n")
    }

    func run(png: Data, chatPrompt: Data) async -> (ClientResult, Duration) {
        // A cancelled wait (the app left the foreground) returns early, as a call that the system stopped.
        try? await Task.sleep(for: delay)
        let answer = Answer(
            text: "```json\n{\"items\": []}\n```", stopReason: "end_turn", promptTokens: 417, outputTokens: 11,
            imageMS: 1000, promptMS: 18000, generateMS: 700)
        return (.answered(answer), delay)
    }

    func unload() async {}
}

/// Writes each file as a PNG header (for an image) and the SHA-256 the file must have.
private actor StandInDownloads: Downloader {
    var wrong: Set<String>

    init(wrong: Set<String>) {
        self.wrong = wrong
    }

    func fetch(_ url: URL, to file: URL, progress: @escaping @MainActor @Sendable (FetchProgress) -> Void) async
        -> FetchOutcome
    {
        guard let item = Downloads.all.first(where: { $0.url == url }) else { return .status(404) }
        let sha256 = wrong.remove(item.name) == nil ? item.sha256 : String(repeating: "0", count: 64)
        let header: [UInt8] = item.isModel ? [] : [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0, 0, 0, 13]
            + Array("IHDR".utf8) + [0, 0, 2, 128, 0, 0, 1, 224]
        let bytes = Data(header) + Data(sha256.utf8)
        do {
            try bytes.write(to: file)
        } catch {
            return .failed(error.localizedDescription)
        }
        await progress(.bytes(bytes.count))
        return .done
    }
}
#endif
