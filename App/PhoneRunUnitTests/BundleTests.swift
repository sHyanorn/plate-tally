import Foundation
import PhoneRun
import Testing

@testable import PlateTallyPhoneRun

/// What the measurement app carries into its run file: the chat prompt, the build information of the workflow
/// run that built it, its approved name, and llama.cpp's licence.
@Suite struct BundleTests {
    private func resource(_ name: String, _ type: String?) throws -> URL {
        try #require(Bundle.main.url(forResource: name, withExtension: type), "expected \(name) in the app")
    }

    @Test func theChatPromptIsTheOneThatGaveThePCReplies() throws {
        let url = try resource("prompt", "txt")
        #expect(try FileHash.sha256(of: url) == Cell.chatPromptSHA256)
        #expect(FileHash.sha256(try Data(contentsOf: url)) == Cell.chatPromptSHA256)
    }

    /// The workflow computes these from the release zip, its device binary and the client files; amendment 4
    /// names the values, and a client file changed since the PC check fails here.
    @Test func theBuildInformationMatchesAmendment4() throws {
        let info = try JSONDecoder().decode(BuildInfo.self, from: try Data(contentsOf: resource("BuildInfo", "json")))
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

    /// llama.cpp is MIT licensed; its notice ships with the binary.
    @Test func llamaCppsLicenceIsInTheApp() throws {
        let text = try String(contentsOf: resource("LICENSE", nil), encoding: .utf8)
        #expect(text.hasPrefix("MIT License") && text.contains("The ggml authors"))
    }
}
