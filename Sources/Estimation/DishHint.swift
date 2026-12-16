import Core

/// What the user typed about the dish in the photo (R29, D036, D037, D039). It goes to the model as data in a block
/// of its own after the measured prompt, so the text is made safe to stand between the marks of that block.
public struct DishHint: Equatable, Sendable {
    /// 1 to 100 Unicode scalars. One space stands where whitespace, control characters, `<`, `>` or a bracket
    /// that looks like one of the two stood, and none at either end. Format characters are left out.
    public let text: String

    /// `<`, `>` and the brackets that look like them: the single guillemets, the angle brackets of technical
    /// text, of mathematics and of CJK text, the three pairs of angle ornaments, and the small and the
    /// fullwidth signs.
    private static let brackets: Set<Unicode.Scalar> = [
        "<", ">", "\u{2039}", "\u{203A}", "\u{2329}", "\u{232A}", "\u{276C}", "\u{276D}", "\u{276E}", "\u{276F}",
        "\u{2770}", "\u{2771}", "\u{27E8}", "\u{27E9}", "\u{3008}", "\u{3009}", "\u{FE64}", "\u{FE65}",
        "\u{FF1C}", "\u{FF1E}",
    ]

    /// Nil when nothing is left to send, so an empty field gives the measured request.
    public init?(_ typed: String) {
        let cleaned = Self.clean(typed)
        guard !cleaned.text.isEmpty else { return nil }
        text = String(cleaned.text)
    }

    /// The start of a typed text that the request takes, for the field that takes it: the field stops where the
    /// cleaning stops, so the user sees what will be sent (D039). A scalar that the cleaning leaves out or joins
    /// into one space takes no room, so a run of zero width spaces cannot fill the field with nothing to send.
    public static func clipped(_ typed: String) -> String {
        String(String.UnicodeScalarView(typed.unicodeScalars[..<clean(typed).end]))
    }

    /// The text to send, and the end of the typed scalars that it takes: all of them, or those up to the last
    /// scalar sent when the limit stops the text.
    private static func clean(_ typed: String) -> (text: String.UnicodeScalarView, end: String.Index) {
        let input = typed.unicodeScalars
        var scalars = String.UnicodeScalarView()
        var count = 0
        var gap = false
        var sent = input.startIndex
        for index in input.indices {
            let scalar = input[index]
            let category = scalar.properties.generalCategory
            // Most format characters show nothing, like a zero width space or a mark that turns the direction
            // of the text, and could hide what the text says. The whole category goes, its few visible signs
            // too, and leaves no space.
            if category == .format { continue }
            // A bracket could close the mark around the text, or look as if it did. A newline could look like
            // a new part of the prompt.
            if Self.brackets.contains(scalar) || scalar.properties.isWhitespace || category == .control {
                gap = count > 0
                continue
            }
            // A gap's space comes only with the scalar after it, so the text never ends with a space.
            let added = gap ? 2 : 1
            if count + added > Limits.hintLength.upperBound { return (scalars, sent) }
            if gap {
                scalars.append(" ")
                gap = false
            }
            scalars.append(scalar)
            count += added
            sent = input.index(after: index)
        }
        return (scalars, input.endIndex)
    }
}
