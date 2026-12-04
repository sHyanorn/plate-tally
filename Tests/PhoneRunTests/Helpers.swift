import Foundation
import Testing

@testable import Estimation
@testable import PhoneRun

#if canImport(CryptoKit)
    import CryptoKit
#endif

func repoRoot(file: String = #filePath) -> URL {
    URL(fileURLWithPath: file).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent()
}

func repoFile(_ path: String) throws -> Data {
    try Data(contentsOf: repoRoot().appendingPathComponent(path))
}

func repoText(_ path: String) throws -> String {
    String(decoding: try repoFile(path), as: UTF8.self)
}

/// The JSON object of a file of the repository.
func repoObject(_ path: String) throws -> [String: Any] {
    try #require(try JSONSerialization.jsonObject(with: repoFile(path)) as? [String: Any], "\(path)")
}

/// JSON as a value that compares: true is not 1, and 417 equals 417.0, as in Python.
func json(_ data: Data) throws -> JSONValue {
    try StrictJSON.parse(String(decoding: data, as: UTF8.self))
}

/// The SHA-256 of bytes in hex. The package takes its digests from the app (CryptoKit), so the tests make
/// their own: CryptoKit where it exists, coreutils' sha256sum on Linux.
func sha256(_ data: Data) throws -> String {
    #if canImport(CryptoKit)
        return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    #else
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/sha256sum")
        let input = Pipe()
        let output = Pipe()
        process.standardInput = input
        process.standardOutput = output
        try process.run()
        input.fileHandleForWriting.write(data)
        try input.fileHandleForWriting.close()
        let text = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        process.waitUntilExit()
        #expect(process.terminationStatus == 0)
        return String(text.prefix(64))
    #endif
}

/// The ids of a list file of eval/, in its order.
func evalIDs(_ name: String) throws -> [String] {
    try repoText("eval/\(name)").split(whereSeparator: \.isWhitespace).map(String.init)
}
