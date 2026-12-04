import Foundation
import Testing

@testable import PhoneRun

/// The lines of the export fixture's first load: those of the GPU log of run 47185098609 on the runner, where
/// the model loaded on Metal before the encoder stopped it (pt-m5-out/smoke-47185098609).
private func runnerLoad() throws -> LoadLines {
    let runFile = try repoText("eval/tests/fixtures/phone/export/qwen3.5-4b-q4_k_m-phone/run.jsonl")
    for line in runFile.split(separator: "\n") {
        let event = try #require(try JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any])
        if event["event"] as? String == "load" {
            return LoadLines(
                placement: try #require(event["placement"] as? [String]),
                flashAttention: try #require(event["flash_attention"] as? [String]),
                graphSplits: try #require(event["graph_splits"] as? [String]))
        }
    }
    throw PhoneRunError(what: "no load event", expected: "one", saw: "none")
}

/// A client log that says where the model ran, as eval/tests/test_smoke.py builds it.
private func clientLog(offloaded: Int, layers: String, encoder: String, total: Int = 33) -> String {
    let lines = (0..<total).map { "load_tensors: layer \(String(repeating: " ", count: 3 - String($0).count))\($0) "
        + "assigned to device \(layers), is_swa = 0" }
    return (["llama_model_loader: loaded meta data"] + lines + [
        "load_tensors: offloaded \(offloaded)/\(total) layers to GPU", "mtmd_backends: using \(encoder) backend",
    ]).joined(separator: "\n") + "\n"
}

@Suite struct PlacementTests {
    @Test func theRunnersMetalLoadPasses() throws {
        let load = try runnerLoad()
        #expect(load.placement.count == 35 && Placement.problems(load.placement) == [])
        #expect(Placement.problems(Placement.lines(log: clientLog(offloaded: 33, layers: "MTL0", encoder: "MTL0")).placement) == [])
    }

    /// The lines kept from a whole log: other lines, among them one that names a layer and a device in another
    /// form, are left out.
    @Test func theLinesOfALoadAreTakenFromTheLog() throws {
        let load = try runnerLoad()
        var lines = ["llama_context: flash_attn            = auto"]
        lines += load.placement.prefix(33)
        lines.append("resolve_fused_ops: layer 3 is assigned to device MTL0 but Flash Attention is assigned to device CPU")
        lines += load.flashAttention
        lines += load.placement.suffix(2)
        lines += load.graphSplits
        lines.append("mtmd_cli: done")
        let log = lines.joined(separator: "\n")
        #expect(Placement.lines(log: log) == LoadLines(
            placement: load.placement, flashAttention: load.flashAttention, graphSplits: load.graphSplits))
        // A line ends at "\n" only: a carriage return before it is part of the line, as in Python's re.M.
        let crlf = Placement.lines(log: log.replacingOccurrences(of: "\n", with: "\r\n"))
        #expect(crlf.placement.isEmpty)
    }

    /// The PC's CPU-only runs logged 33/33 offloaded with every layer on the CPU.
    @Test func thePCsCPULoadFails() {
        let lines = Placement.lines(log: clientLog(offloaded: 33, layers: "CPU", encoder: "CPU")).placement
        #expect(Placement.problems(lines) == [
            "expected the layers on Metal (MTL<n>), found on CPU (33)",
            "expected the image encoder on Metal (MTL<n>), found on CPU (1)",
        ])
    }

    /// The runner's CPU run (--cpu) logged 0/33.
    @Test func theRunnersCPULoadFails() {
        let lines = Placement.lines(log: clientLog(offloaded: 0, layers: "CPU", encoder: "CPU")).placement
        #expect(Placement.problems(lines) == [
            "expected 33/33 layers offloaded, the log says 0/33",
            "expected the layers on Metal (MTL<n>), found on CPU (33)",
            "expected the image encoder on Metal (MTL<n>), found on CPU (1)",
        ])
    }

    @Test func aPartialOffloadFails() {
        let log = clientLog(offloaded: 20, layers: "MTL0", encoder: "MTL0")
            .replacingOccurrences(of: "layer   0 assigned to device MTL0", with: "layer   0 assigned to device CPU")
        #expect(Placement.problems(Placement.lines(log: log).placement) == [
            "expected 33/33 layers offloaded, the log says 20/33",
            "expected the layers on Metal (MTL<n>), found on CPU (1)",
        ])
    }

    @Test func aLogWithoutTheLinesFails() throws {
        let load = try runnerLoad()
        #expect(Placement.problems([]) == [
            "expected one offloaded line, layer lines and an mtmd_backends line in the log, found 0, 0 and 0"
        ])
        #expect(Placement.problems(load.placement + load.placement) == [
            "expected one offloaded line, layer lines and an mtmd_backends line in the log, found 2, 66 and 2"
        ])
        #expect(Placement.problems(Array(load.placement.dropFirst())) == ["expected 33 layer lines, found 32"])
    }
}
