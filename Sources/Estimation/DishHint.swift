import Core

/// What the user typed about the dish in the photo (R29, D036, D037). It goes to the model as data in a block of its
/// own after the measured prompt, so the text is made safe to stand between the marks of that block.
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
        var scalars = String.UnicodeScalarView()
        var gap = false
        for scalar in typed.unicodeScalars {
            let category = scalar.properties.generalCategory
            // Most format characters show nothing, like a zero width space or a mark that turns the direction
            // of the text, and could hide what the text says. The whole category goes, its few visible signs
            // too, and leaves no space.
            if category == .format { continue }
            // A bracket could close the mark around the text, or look as if it did. A newline could look like
            // a new part of the prompt.
            if Self.brackets.contains(scalar) || scalar.properties.isWhitespace || category == .control {
                gap = !scalars.isEmpty
                continue
            }
            // A gap's space comes only with the scalar after it, so the text never ends with a space.
            if scalars.count + (gap ? 2 : 1) > Limits.hintLength.upperBound { break }
            if gap {
                scalars.append(" ")
                gap = false
            }
            scalars.append(scalar)
        }
        guard !scalars.isEmpty else { return nil }
        text = String(scalars)
    }

    /// The start of a typed text that fits the limit, for the field that takes it: the field stops there, so
    /// the user sees what will be sent.
    public static func clipped(_ typed: String) -> String {
        var scalars = String.UnicodeScalarView()
        scalars.append(contentsOf: typed.unicodeScalars.prefix(Limits.hintLength.upperBound))
        return String(scalars)
    }
}
