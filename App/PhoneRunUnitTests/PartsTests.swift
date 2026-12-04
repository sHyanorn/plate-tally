import Foundation
import PhoneRun
import Testing
import UIKit

@testable import PlateTallyPhoneRun

/// The test bundle, which holds eval/tests/fixtures/phone as the folder `phone`.
private final class TestBundle {}

private func fixture(_ path: String) throws -> URL {
    let folder = try #require(Bundle(for: TestBundle.self).url(forResource: "phone", withExtension: nil))
    return folder.appendingPathComponent(path)
}

private func temporaryFile() -> URL {
    FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
}

@Suite struct FileHashTests {
    /// Parts of 8 MiB give the digest of the whole: 20 MiB and 3 bytes, so the last part is short.
    @Test func aFileReadInPartsHasTheDigestOfItsBytes() throws {
        let data = Data((0..<(20 << 20) + 3).map { UInt8(truncatingIfNeeded: $0 &* 31) })
        let url = temporaryFile()
        try data.write(to: url)
        #expect(try FileHash.sha256(of: url) == FileHash.sha256(data))
        #expect(FileHash.sha256(Data()) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    }
}

/// Serves each URL from `responses`, so no request leaves the test.
final class StubProtocol: URLProtocol {
    nonisolated(unsafe) static var responses: [URL: (status: Int, body: Data)] = [:]

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let url = request.url!
        let (status, body) = Self.responses[url] ?? (404, Data())
        let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: "HTTP/1.1", headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

@Suite(.serialized) struct DownloaderTests {
    @Test func theSessionUsesWiFiOnlyAndWaitsForIt() {
        let configuration = URLSessionDownloader.configuration()
        #expect(!configuration.allowsCellularAccess)
        #expect(!configuration.allowsExpensiveNetworkAccess)
        #expect(!configuration.allowsConstrainedNetworkAccess)
        #expect(configuration.waitsForConnectivity)
    }

    @Test func aFileIsWrittenAndAnotherStatusIsReported() async throws {
        let configuration = URLSessionDownloader.configuration()
        configuration.protocolClasses = [StubProtocol.self]
        let downloader = URLSessionDownloader(configuration: configuration)
        let found = URL(string: "https://storage.googleapis.com/test/found.png")!
        let missing = URL(string: "https://storage.googleapis.com/test/missing.png")!
        StubProtocol.responses = [found: (200, Data("image bytes".utf8)), missing: (503, Data("busy".utf8))]
        let file = temporaryFile()
        #expect(await downloader.fetch(found, to: file) { _ in } == .done)
        #expect(try Data(contentsOf: file) == Data("image bytes".utf8))
        #expect(await downloader.fetch(missing, to: temporaryFile()) { _ in } == .status(503))
    }

    /// Pause or leaving the foreground can cancel the run's work before the download is registered; the fetch
    /// still returns.
    @Test func aFetchCancelledBeforeItStartsReturnsCancelled() async {
        let configuration = URLSessionDownloader.configuration()
        configuration.protocolClasses = [StubProtocol.self]
        let downloader = URLSessionDownloader(configuration: configuration)
        let url = URL(string: "https://storage.googleapis.com/test/found.png")!
        StubProtocol.responses = [url: (200, Data("image bytes".utf8))]
        let fetch = Task {
            withUnsafeCurrentTask { $0?.cancel() }
            return await downloader.fetch(url, to: temporaryFile()) { _ in }
        }
        #expect(await fetch.value == .cancelled)
    }

    /// URLSession finds the redirect method by the protocol's Objective-C selector, which the method has only when
    /// its signature matches the protocol's; a signature that misses it fails the first expectation.
    @Test func redirectsAreFollowedOnlyFromHuggingFaceToItsHosts() async throws {
        let downloader = URLSessionDownloader()
        let selector = NSSelectorFromString("URLSession:task:willPerformHTTPRedirection:newRequest:completionHandler:")
        #expect(downloader.responds(to: selector))
        let session = URLSession(configuration: .ephemeral)
        let task = session.downloadTask(with: Cell.model.url)
        let response = HTTPURLResponse(url: Cell.model.url, statusCode: 302, httpVersion: "HTTP/1.1", headerFields: nil)!
        let targets = [
            ("https://us.aws.cdn.hf.co/xet/file", true), ("https://example.com/file", false),
            ("http://us.aws.cdn.hf.co/xet/file", false),
        ]
        for (target, followed) in targets {
            let request = URLRequest(url: URL(string: target)!)
            let decided = await downloader.urlSession(
                session, task: task, willPerformHTTPRedirection: response, newRequest: request)
            #expect((decided?.url == request.url) == followed)
        }
        task.cancel()
    }
}

@Suite struct EngineTests {
    /// The client of App/LocalModel, linked from the simulator slice: a load of files that do not exist fails
    /// with the client's message and writes its log.
    @Test func aLoadOfMissingFilesFailsWithTheClientsMessage() async throws {
        let log = temporaryFile()
        let engine = LlamaEngine(logFile: log)
        let outcome = await engine.load(model: temporaryFile(), imageEncoder: temporaryFile())
        guard case .failed(let message) = outcome else {
            Issue.record("expected a failed load, saw \(outcome)")
            return
        }
        #expect(message.hasPrefix("could not load the model"))
        #expect(FileManager.default.fileExists(atPath: log.path))
    }

    /// The placement is read from the log, so a log that cannot be read (here its path is a folder) fails the load
    /// before lm_open, and the Start is refused.
    @Test func aLogThatCannotBeReadFailsTheLoad() async throws {
        let log = temporaryFile()
        try FileManager.default.createDirectory(at: log, withIntermediateDirectories: false)
        let outcome = await LlamaEngine(logFile: log).load(model: temporaryFile(), imageEncoder: temporaryFile())
        guard case .failed(let message) = outcome else {
            Issue.record("expected a failed load, saw \(outcome)")
            return
        }
        #expect(message.hasPrefix("the client's log cannot be read: "))
    }
}

@MainActor @Suite struct ReadingsTests {
    @Test func thePhoneIsReadForEveryRecord() {
        let readings = Phone.readings()
        #expect(readings.iosVersion == UIDevice.current.systemVersion && !readings.modelIdentifier.isEmpty)
        #expect(readings.footprint > 0)
        // The simulator has no battery, so its monitoring flag says nothing about the phone; the level is checked.
        #expect(readings.batteryLevel == -1 || (0...1).contains(readings.batteryLevel))
    }
}

/// The export as the phone sends it: the fixture's calls made into records by the app's code, the fixture's run
/// file with their SHA-256, the manifest by CryptoKit, and the zip by the system. The workflow checks the zip with
/// `python3 -m plate_eval.phone check` (PHONE_RUN_EXPORT_DIR).
@Suite struct ExportTests {
    @Test func theAppWritesAnExportThatThePCChecks() throws {
        let inputs = try JSONSerialization.jsonObject(with: Data(contentsOf: fixture("inputs.json"))) as! [String: Any]
        let plan = Dictionary(uniqueKeysWithValues: (CallPlan.trial + CallPlan.run).map { ($0.path, $0) })
        var records: [String: Data] = [:]
        for call in inputs["calls"] as! [[String: Any]] {
            let device = call["device"] as! [String: Any]
            func readings(_ when: String) -> DeviceReadings {
                DeviceReadings(
                    modelIdentifier: device["model_identifier"] as! String, iosVersion: device["ios_version"] as! String,
                    availableMemory: device["available_memory_\(when)"] as! Int, footprint: device["footprint_\(when)"] as! Int,
                    thermalState: ThermalState(rawValue: device["thermal_state"] as! String)!,
                    batteryLevel: device["battery_level"] as! Double, charging: device["charging"] as! Bool)
            }
            let path = call["path"] as! String
            let answer = Answer(
                text: call["text"] as! String, stopReason: call["stop_reason"] as! String,
                promptTokens: call["prompt_tokens"] as! Int, outputTokens: call["output_tokens"] as! Int,
                imageMS: call["image_ms"] as! Double, promptMS: call["prompt_ms"] as! Double,
                generateMS: call["generate_ms"] as! Double)
            let header: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0, 0, 0, 13] + Array("IHDR".utf8)
                + [0, 0, 2, 128, 0, 0, 1, 224]
            let record = try PhoneRecord.make(
                call: try #require(plan[path]), png: Data(header), pngSHA256: call["image_sha256"] as! String,
                result: .answered(answer), prefix: "<think>\n\n</think>\n\n",
                started: try #require(ISO8601DateFormatter().date(from: call["started_utc"] as! String)),
                elapsed: .milliseconds(Int(((call["elapsed_s"] as! Double) * 1000).rounded())),
                before: readings("before"), after: readings("after"))
            records[path] = try record.encoded()
        }
        let runFile = try RunLog.read(Data(contentsOf: fixture("export/\(Manifest.folder)/\(RunLog.name)")))
            .reduce(into: Data()) { file, logged in
                let date = ISO8601DateFormatter().date(from: logged.utc)!
                if case .record(let path, _) = logged.event {
                    file += try RunLog.line(Logged(.record(path: path, sha256: FileHash.sha256(records[path]!)), at: date))
                } else {
                    file += try RunLog.line(logged)
                }
            }
        let files = Manifest.export(records: records, runFile: runFile, digest: FileHash.sha256)
        #expect(files.count == 15)
        let zip = try Export.zip(files)
        #expect(try Data(contentsOf: zip).prefix(4) == Data([0x50, 0x4B, 0x03, 0x04]))
        guard let folder = ProcessInfo.processInfo.environment["PHONE_RUN_EXPORT_DIR"] else { return }
        let out = URL(fileURLWithPath: folder).appendingPathComponent(zip.lastPathComponent)
        try FileManager.default.createDirectory(at: out.deletingLastPathComponent(), withIntermediateDirectories: true)
        if FileManager.default.fileExists(atPath: out.path) { try FileManager.default.removeItem(at: out) }
        try FileManager.default.copyItem(at: zip, to: out)
    }
}
