/// The lines of the client's log of one load that the run file keeps (amendment 4, The cell and What is
/// reported): where the layers and the image encoder went, what flash attention resolved to, and the graph
/// splits.
public struct LoadLines: Equatable, Sendable {
    public let placement: [String]
    public let flashAttention: [String]
    public let graphSplits: [String]
}

/// Where llama.cpp b12927 put the model, read from the client's log as eval/plate_eval/smoke.py
/// placement_problems reads it for a GPU run (llama-model.cpp 1931, 1936 and 2125, mtmd-subcontext.cpp 91
/// and 96). "offloaded N/M" alone proves nothing: it prints n_gpu_layers capped at M, also when the layers
/// went to the CPU (the PC's CPU-only runs logged 33/33).
public enum Placement {
    private static var layer: Regex<(Substring, Substring)> {
        /load_tensors: layer +\d+ assigned to device (\S+), is_swa = \d+/
    }
    private static var offloaded: Regex<(Substring, Substring, Substring)> {
        /load_tensors: offloaded (\d+)\/(\d+) layers to GPU/
    }
    private static var encoder: Regex<(Substring, Substring)> { /mtmd_backends: using (\S+) backend/ }
    private static var metal: Regex<Substring> { /MTL\d+/ }

    /// The placement, flash attention and graph split lines of a log, in its order. Lines end at the scalar
    /// "\n", as Python's re.M reads them.
    public static func lines(log: String) -> LoadLines {
        let all = log.unicodeScalars.split(separator: "\n").map { String(String.UnicodeScalarView($0)) }
        return LoadLines(
            placement: all.filter {
                $0.wholeMatch(of: layer) != nil || $0.wholeMatch(of: offloaded) != nil
                    || $0.wholeMatch(of: encoder) != nil
            },
            flashAttention: all.filter { $0.hasPrefix("resolve_fused_ops: Flash Attention ") },
            graphSplits: all.filter { $0.hasPrefix("sched_reserve: graph") })
    }

    /// How the placement lines differ from every layer and the image encoder on Metal; empty when they do not.
    public static func problems(_ placement: [String]) -> [String] {
        let counts = placement.compactMap { $0.wholeMatch(of: offloaded) }.map { (Int($0.1)!, Int($0.2)!) }
        let layers = placement.compactMap { $0.wholeMatch(of: layer) }.map { String($0.1) }
        let encoders = placement.compactMap { $0.wholeMatch(of: encoder) }.map { String($0.1) }
        guard counts.count == 1, !layers.isEmpty, !encoders.isEmpty else {
            return [
                "expected one offloaded line, layer lines and an mtmd_backends line in the log, found "
                    + "\(counts.count), \(layers.count) and \(encoders.count)"
            ]
        }
        let (n, total) = counts[0]
        var problems: [String] = []
        if n != total {
            problems.append("expected \(total)/\(total) layers offloaded, the log says \(n)/\(total)")
        }
        if layers.count != total {
            problems.append("expected \(total) layer lines, found \(layers.count)")
        }
        for (what, found) in [("layers", layers), ("image encoder", encoders)] {
            let wrong = Dictionary(grouping: found.filter { $0.wholeMatch(of: metal) == nil }, by: { $0 })
            if !wrong.isEmpty {
                problems.append(
                    "expected the \(what) on Metal (MTL<n>), found on "
                        + wrong.keys.sorted().map { "\($0) (\(wrong[$0]!.count))" }.joined(separator: ", "))
            }
        }
        return problems
    }
}
