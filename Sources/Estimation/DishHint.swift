import Core

/// What the user typed about the dish in the photo (R29, D036). It goes to the model as data in a block of its
/// own after the measured prompt, so the text is made safe to stand between the marks of that block.
public struct DishHint: Equatable, Sendable {
    /// 1 to 100 Unicode scalars, without `<` and `>`, with one space where whitespace or control characters
    /// stood, and none at either end.
    public let text: String

    /// Nil when nothing is left to send, so an empty field gives the measured request.
    public init?(_ typed: String) {
        var scalars = String.UnicodeScalarView()
        var gap = false
        for scalar in typed.unicodeScalars {
            // The angle brackets could close the mark around the text. A newline could look like a new part of
            // the prompt.
            if scalar == "<" || scalar == ">" || scalar.properties.isWhitespace
                || scalar.properties.generalCategory == .control
            {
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
