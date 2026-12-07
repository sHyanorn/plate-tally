import Estimation
import Foundation
import Testing

@testable import PlateTally

/// These run against the real keychain of the simulator, under a service name of their own.
@Suite struct KeychainTests {
    private func store() -> KeychainKeyStore {
        KeychainKeyStore(service: "plate-tally-tests-\(UUID().uuidString)", account: KeychainKeyStore.anthropicAccount)
    }

    @Test func nothingIsStoredAtFirst() throws {
        #expect(try store().read() == nil)
    }

    @Test func aSavedKeyComesBackIsReplacedAndRemoved() throws {
        let store = store()
        try store.save("first-test-key")
        #expect(try store.read() == "first-test-key")
        try store.save("second-test-key")
        #expect(try store.read() == "second-test-key")
        try store.remove()
        #expect(try store.read() == nil)
    }

    @Test func removingWhatIsNotThereIsNotAnError() throws {
        try store().remove()
    }

    /// One item per provider under the app's service: saving or removing one key leaves the other (D032).
    @Test func theTwoProvidersKeysAreSeparateItems() throws {
        let service = "plate-tally-tests-\(UUID().uuidString)"
        let anthropic = KeychainKeyStore(service: service, account: KeychainKeyStore.anthropicAccount)
        let kimi = KeychainKeyStore(service: service, account: KeychainKeyStore.kimiAccount)
        try anthropic.save("anthropic-test-key")
        #expect(try kimi.read() == nil)
        try kimi.save("kimi-test-key")
        #expect(try anthropic.read() == "anthropic-test-key")
        #expect(try kimi.read() == "kimi-test-key")
        try anthropic.remove()
        #expect(try anthropic.read() == nil)
        #expect(try kimi.read() == "kimi-test-key")
        try kimi.remove()
    }

    /// The Anthropic key keeps the account it had before the second model, so an installed app keeps its key.
    @Test func theAccountsAreFixed() {
        #expect(KeychainKeyStore.anthropicAccount == "anthropic-api-key")
        #expect(KeychainKeyStore.kimiAccount == "kimi-api-key")
    }

    @Test func eachModelUsesTheKeyOfItsProvider() throws {
        let keys = Keys(anthropic: MemoryKeyStore("anthropic-test-key"), kimi: MemoryKeyStore("kimi-test-key"))
        #expect(try keys.store(for: .claudeSonnet).read() == "anthropic-test-key")
        #expect(try keys.store(for: .kimi).read() == "kimi-test-key")
    }
}
