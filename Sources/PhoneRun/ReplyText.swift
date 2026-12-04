import Core
import Foundation

/// A measurement step that cannot go on. The place is in `saw`, because the screen shows only this text.
public struct PhoneRunError: PlateError, Equatable {
    public let what: String
    public let expected: String
    public let saw: String
}

/// The reply text of a record (amendment 4, Response handling): what the b12927 server would have returned for
/// the same generated tokens.
public enum ReplyText {
    /// The end of the chat prompt from its last "<think>" on. With thinking off the template ends the prompt
    /// with an empty thinking block, and the server put that part of the prompt in front of the generated text.
    public static func prefix(chatPrompt: String) throws(PhoneRunError) -> String {
        guard let start = chatPrompt.range(of: "<think>", options: [.backwards, .literal]) else {
            throw PhoneRunError(
                what: "the chat prompt has no thinking block", expected: "\"<think>\" in the chat prompt",
                saw: "none in \(chatPrompt.utf8.count) bytes")
        }
        return String(chatPrompt[start.lowerBound...])
    }
}
