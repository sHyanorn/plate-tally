import CryptoKit
import Foundation
import PhoneRun
import Testing

/// What the measurement app carries into its run file: the chat prompt, the build information of the workflow
/// run that built it, and its approved name.
@Suite struct BundleTests {
    private func resource(_ name: String, _ type: String) throws -> Data {
        let url = try #require(
            Bundle.main.url(forResource: name, withExtension: type), "expected \(name).\(type) in the app")
        return try Data(contentsOf: url)
    }

    @Test func theChatPromptIsTheOneThatGaveThePCReplies() throws {
        let digest = SHA256.hash(data: try resource("prompt", "txt"))
        #expect(digest.map { String(format: "%02x", $0) }.joined() == Cell.chatPromptSHA256)
    }

    /// The workflow computes these from the release zip, its device binary and the client files; amendment 4
    /// names the values, and a client file changed since the PC check fails here.
    @Test func theBuildInformationMatchesAmendment4() throws {
        let info = try JSONDecoder().decode(BuildInfo.self, from: try resource("BuildInfo", "json"))
        #expect(info.releaseZipSHA256 == Cell.releaseZipSHA256)
        #expect(info.llamaDeviceBinarySHA256 == Cell.deviceBinarySHA256)
        #expect(info.clientSHA256 == Cell.clientSHA256)
        #expect(info.commit.count == 40)
        #expect(info.runNumber > 0 && info.runAttempt > 0)
        #expect(!info.entitlement)
    }

    @Test func theAppHasItsApprovedName() {
        #expect(Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String == ScreenText.appName)
    }
}
