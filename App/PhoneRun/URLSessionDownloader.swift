import Foundation
import PhoneRun

/// Downloads over Wi-Fi only: no cellular, expensive or constrained network, and a request waits for Wi-Fi instead
/// of failing. A redirect is followed only where Downloads.redirectAllowed allows it; a refused one ends the
/// download with its own status.
final class URLSessionDownloader: NSObject, Downloader, URLSessionDownloadDelegate, @unchecked Sendable {
    static func configuration() -> URLSessionConfiguration {
        let configuration = URLSessionConfiguration.default
        configuration.allowsCellularAccess = false
        configuration.allowsExpensiveNetworkAccess = false
        configuration.allowsConstrainedNetworkAccess = false
        configuration.waitsForConnectivity = true
        return configuration
    }

    private struct Pending {
        let file: URL
        let progress: @MainActor @Sendable (FetchProgress) -> Void
        let continuation: CheckedContinuation<FetchOutcome, Never>
        var outcome: FetchOutcome?
        var reported: Int64 = 0
    }

    private let lock = NSLock()
    /// By task identifier, under `lock`.
    private var pending: [Int: Pending] = [:]
    private var session: URLSession!

    init(configuration: URLSessionConfiguration = URLSessionDownloader.configuration()) {
        super.init()
        session = URLSession(configuration: configuration, delegate: self, delegateQueue: nil)
    }

    func fetch(_ url: URL, to file: URL, progress: @escaping @MainActor @Sendable (FetchProgress) -> Void) async
        -> FetchOutcome
    {
        let task = session.downloadTask(with: url)
        return await withTaskCancellationHandler {
            await withCheckedContinuation { continuation in
                // Checked under the lock that didCompleteWithError takes: a cancellation before the check never
                // starts the task, whose completion then finds no entry; one after it finds the entry.
                let cancelled = lock.withLock {
                    if Task.isCancelled { return true }
                    pending[task.taskIdentifier] = Pending(file: file, progress: progress, continuation: continuation)
                    return false
                }
                if cancelled {
                    continuation.resume(returning: .cancelled)
                } else {
                    task.resume()
                }
            }
        } onCancel: {
            task.cancel()
        }
    }

    func urlSession(
        _ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest
    ) async -> URLRequest? {
        guard let from = task.originalRequest?.url, let to = request.url else { return nil }
        return Downloads.redirectAllowed(from: from, to: to) ? request : nil
    }

    func urlSession(_ session: URLSession, taskIsWaitingForConnectivity task: URLSessionTask) {
        report(task, .waitingForWiFi)
    }

    func urlSession(
        _ session: URLSession, downloadTask: URLSessionDownloadTask, didWriteData bytesWritten: Int64,
        totalBytesWritten: Int64, totalBytesExpectedToWrite: Int64
    ) {
        // One report per 8 MiB moves the screen's count without a task per packet.
        let due = lock.withLock {
            guard let entry = pending[downloadTask.taskIdentifier], totalBytesWritten - entry.reported >= 8 << 20 else {
                return false
            }
            pending[downloadTask.taskIdentifier]?.reported = totalBytesWritten
            return true
        }
        if due { report(downloadTask, .bytes(Int(totalBytesWritten))) }
    }

    /// The file at `location` is deleted when this returns, so it is moved here.
    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didFinishDownloadingTo location: URL) {
        guard let file = lock.withLock({ pending[downloadTask.taskIdentifier]?.file }) else { return }
        let status = (downloadTask.response as? HTTPURLResponse)?.statusCode ?? 0
        var outcome = FetchOutcome.status(status)
        if status == 200 {
            do {
                if FileManager.default.fileExists(atPath: file.path) { try FileManager.default.removeItem(at: file) }
                try FileManager.default.moveItem(at: location, to: file)
                outcome = .done
            } catch {
                outcome = .failed(error.localizedDescription)
            }
        }
        lock.withLock { pending[downloadTask.taskIdentifier]?.outcome = outcome }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: (any Error)?) {
        guard let entry = lock.withLock({ pending.removeValue(forKey: task.taskIdentifier) }) else { return }
        let outcome: FetchOutcome
        if let error = error as? URLError, error.code == .cancelled {
            outcome = .cancelled
        } else if let error {
            outcome = .failed(error.localizedDescription)
        } else {
            outcome = entry.outcome ?? .failed("the response held no file")
        }
        entry.continuation.resume(returning: outcome)
    }

    private func report(_ task: URLSessionTask, _ progress: FetchProgress) {
        guard let callback = lock.withLock({ pending[task.taskIdentifier]?.progress }) else { return }
        Task { @MainActor in callback(progress) }
    }
}
