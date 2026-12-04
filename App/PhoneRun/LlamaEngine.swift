import Foundation
import LocalModel
import PhoneRun

/// The client of App/LocalModel on one serial queue: a load, a call and an unload never overlap, so the unload
/// after the app leaves the foreground waits for the call in flight to return.
final class LlamaEngine: Engine, @unchecked Sendable {
    private let queue = DispatchQueue(label: "io.github.shyanorn.plate-tally.phone-run.llama")
    /// llama.cpp's log, appended by every load; the phone keeps no stderr.
    private let logFile: URL
    /// Read and written on `queue` only.
    private var model: OpaquePointer?

    init(logFile: URL) {
        self.logFile = logFile
    }

    func load(model modelFile: URL, imageEncoder: URL) async -> LoadOutcome {
        await onQueue { self.open(modelFile, imageEncoder) }
    }

    func run(png: Data, chatPrompt: Data) async -> (ClientResult, Duration) {
        await onQueue { self.call(png, chatPrompt) }
    }

    func unload() async {
        await onQueue {
            if let model = self.model { lm_close(model) }
            self.model = nil
        }
    }

    private func onQueue<T: Sendable>(_ body: @escaping @Sendable () -> T) async -> T {
        await withCheckedContinuation { continuation in
            queue.async { continuation.resume(returning: body()) }
        }
    }

    /// lm_open with the server's device choice (every layer and the image encoder on the GPU), timed with its
    /// warmup, which compiles the Metal shaders; the log lines it wrote come back for the placement check. A log
    /// that cannot be read fails the load: read as empty, it would hold no placement lines and stop the cell.
    private func open(_ modelFile: URL, _ imageEncoder: URL) -> LoadOutcome {
        precondition(model == nil, "a model is loaded already")
        let before: Data
        do { before = try logBytes() } catch { return unreadableLog(error) }
        var err = [CChar](repeating: 0, count: 4096)
        let errLen = err.count
        let clock = ContinuousClock()
        var opened: OpaquePointer?
        let elapsed = clock.measure {
            opened = lm_open(modelFile.path, imageEncoder.path, nil, false, logFile.path, &err, errLen)
        }
        guard let opened else { return .failed(text(err)) }
        let after: Data
        do {
            after = try logBytes()
        } catch {
            lm_close(opened)
            return unreadableLog(error)
        }
        model = opened
        let (whole, atto) = elapsed.components
        let seconds = ((Double(whole) + Double(atto) / 1e18) * 1000).rounded() / 1000
        return .loaded(seconds: seconds, log: String(decoding: after.dropFirst(before.count), as: UTF8.self))
    }

    /// One lm_run, timed from the moment it gets the PNG bytes to the moment it returns the reply.
    private func call(_ png: Data, _ chatPrompt: Data) -> (ClientResult, Duration) {
        guard let model else { preconditionFailure("a call with no model loaded") }
        var out = lm_result()
        var err = [CChar](repeating: 0, count: 4096)
        let errLen = err.count
        var status: Int32 = 0
        let elapsed = png.withUnsafeBytes { image in
            chatPrompt.withUnsafeBytes { prompt in
                ContinuousClock().measure {
                    status = lm_run(
                        model, image.bindMemory(to: UInt8.self).baseAddress, image.count,
                        prompt.bindMemory(to: CChar.self).baseAddress, prompt.count, Int32(Cell.maxTokens), &out, &err,
                        errLen)
                }
            }
        }
        guard status == 0 else { return (.failed(message: text(err)), elapsed) }
        defer { lm_result_free(&out) }
        let answer = Answer(
            text: String(decoding: UnsafeRawBufferPointer(start: out.text, count: out.text_len), as: UTF8.self),
            stopReason: String(cString: out.stop_reason), promptTokens: Int(out.prompt_tokens),
            outputTokens: Int(out.output_tokens), imageMS: out.image_ms, promptMS: out.prompt_ms,
            generateMS: out.generate_ms)
        return (.answered(answer), elapsed)
    }

    /// The log so far; none before the first load.
    private func logBytes() throws -> Data {
        guard FileManager.default.fileExists(atPath: logFile.path) else { return Data() }
        return try Data(contentsOf: logFile)
    }

    private func unreadableLog(_ error: any Error) -> LoadOutcome {
        .failed("the client's log cannot be read: \(error.localizedDescription)")
    }

    private func text(_ buffer: [CChar]) -> String {
        buffer.withUnsafeBufferPointer { String(cString: $0.baseAddress!) }
    }
}
