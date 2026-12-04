import Foundation
import Testing

@testable import PhoneRun

/// The text of amendment 4, from its heading to the end of the file.
private func amendment4() throws -> String {
    let text = try repoText("docs/evaluation-amendments.md")
    let start = try #require(text.range(of: "## Amendment 4:"))
    return String(text[start.lowerBound...])
}

private func grouped(_ number: Int) -> String {
    let digits = Array(String(number))
    return stride(from: digits.count, to: 0, by: -3).reversed()
        .map { String(digits[max(0, $0 - 3)..<$0]) }.joined(separator: ",")
}

@Suite struct CellTests {
    @Test func theModelFilesAreThoseOfTheAmendment() throws {
        let text = try amendment4()
        #expect(text.contains("from `\(Cell.repository)` at revision `\(Cell.revision)`"))
        for file in [Cell.model, Cell.imageEncoder] {
            #expect(text.contains("`\(file.name)`, \(grouped(file.bytes)) bytes, SHA-256 `\(file.sha256)`"), "\(file.name)")
            #expect(
                file.url.absoluteString
                    == "https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/\(Cell.revision)/\(file.name)")
        }
        #expect(grouped(3_032_091_584) == "3,032,091,584" && grouped(476) == "476")
    }

    @Test func theRuntimeAndClientHashesAreThoseOfTheAmendment() throws {
        let text = try amendment4()
        #expect(text.contains("the zip: 75,578,562 bytes, SHA-256 `\(Cell.releaseZipSHA256)`"))
        #expect(text.contains("is 14,012,024 bytes with SHA-256 `\(Cell.deviceBinarySHA256)`"))
        let client = try #require(Cell.clientSHA256["local_model.c"])
        let header = try #require(Cell.clientSHA256["local_model.h"])
        #expect(Cell.clientSHA256.count == 2)
        #expect(text.contains("SHA-256 `\(client)` and `\(header)`"))
        #expect(text.contains("476 bytes, SHA-256 `\(Cell.chatPromptSHA256)`"))
        #expect(text.contains("One cell is added: `\(Cell.id)`"))
        #expect(text.contains("at most 600 tokens") && Cell.maxTokens == 600)
    }

    @Test func theHashesAreThoseOfTheFiles() throws {
        #expect(try sha256(repoFile("eval/prompts/p2.txt")) == Cell.promptSHA256)
        #expect(try sha256(repoFile("App/LocalModel/Fixtures/prompt.txt")) == Cell.chatPromptSHA256)
        #expect(
            try sha256(repoFile("App/LocalModel/Sources/LocalModel/local_model.c"))
                == Cell.clientSHA256["local_model.c"])
        #expect(
            try sha256(repoFile("App/LocalModel/Sources/LocalModel/include/local_model.h"))
                == Cell.clientSHA256["local_model.h"])
    }

    @Test func imagesComeFromTheProtocolsBucket() throws {
        let config = try repoText("eval/plate_eval/config.py")
        let base = try #require(config.firstMatch(of: /BASE_URL = "([^"]+)"/)?.1)
        let path = try #require(config.firstMatch(of: /return f"(imagery\/[^"]+)"/)?.1)
        #expect(
            Cell.imageURL(dish: "dish_1557861216").absoluteString
                == String(base) + String(path).replacing("{dish_id}", with: "dish_1557861216"))
    }
}

@Suite struct DishesTests {
    /// The dishes of amendment 4, against the records that the amendment names for each image.
    @Test func eachDishHasTheImageHashOfItsRecord() throws {
        let sample = try evalIDs("sample_ids.txt")
        let trial = try evalIDs("pool_ids.txt").sorted().filter { !Set(sample).contains($0) }.prefix(10)
        #expect(Dishes.trial.map(\.id) == Array(trial))
        #expect(Dishes.sample.map(\.id) == sample && sample.count == 300)
        for (dishes, folder) in [
            (Dishes.trial, "eval/trial/qwen3.5-4b-q4_k_m-a3/p2"), (Dishes.sample, "eval/raw/claude-sonnet-5-5/p2"),
        ] {
            for dish in dishes {
                let record = try repoObject("\(folder)/\(dish.id).json")
                #expect(record["image_sha256"] as? String == dish.imageSHA256, "\(dish.id)")
            }
        }
        #expect(Set((Dishes.trial + Dishes.sample).map(\.id)).count == 310)
    }
}

@Suite struct CallPlanTests {
    @Test func theTrialIsTheTenDishesAndTheFirstAgain() {
        #expect(CallPlan.trial.count == 11)
        #expect(CallPlan.trial.map(\.dish).prefix(10) == Dishes.trial[...])
        let again = CallPlan.trial[10]
        #expect(again.key == "dish_1556575327-2" && again.dish == Dishes.trial[0] && again.phase == .trial)
        #expect(again.path == "trial/dish_1556575327-2.json" && CallPlan.trial[0].path == "trial/dish_1556575327.json")
        #expect(CallPlan.run.map(\.dish) == Dishes.sample && CallPlan.run.allSatisfy { $0.phase == .run })
        #expect(CallPlan.run[0].path == "raw/dish_1557861216.json")
    }

    @Test func theNextCallIsTheFirstWithoutARecord() {
        let paths = (CallPlan.trial + CallPlan.run).map(\.path)
        #expect(CallPlan.next(recorded: []) == CallPlan.trial[0])
        #expect(CallPlan.next(recorded: paths.prefix(10)) == CallPlan.trial[10])
        #expect(CallPlan.next(recorded: paths.prefix(11)) == CallPlan.run[0])
        // An interrupted call has no record, so it comes again before any later dish.
        #expect(CallPlan.next(recorded: paths.prefix(30).filter { $0 != paths[20] }) == CallPlan.run[9])
        #expect(CallPlan.next(recorded: paths.dropFirst(3)) == CallPlan.trial[0])
        #expect(CallPlan.next(recorded: paths) == nil)
    }
}

@Suite struct ReplyTextTests {
    @Test func thePrefixIsTheEndOfTheChatPromptFromThink() throws {
        let prefix = try ReplyText.prefix(chatPrompt: repoText("App/LocalModel/Fixtures/prompt.txt"))
        #expect(prefix == "<think>\n\n</think>\n\n")
        #expect(try repoObject("App/LocalModel/Fixtures/fixture.json")["reply_prefix"] as? String == prefix)
        #expect(try repoObject("eval/tests/fixtures/phone/inputs.json")["reply_prefix"] as? String == prefix)
    }

    /// Each reply of qwen3.5-4b-q4_k_m-a3 that the client reproduced on the PC begins with the prefix.
    @Test func everyTrialReplyOfTheA3CellBeginsWithThePrefix() throws {
        let prefix = try ReplyText.prefix(chatPrompt: repoText("App/LocalModel/Fixtures/prompt.txt"))
        for call in CallPlan.trial {
            let record = try repoObject("eval/trial/qwen3.5-4b-q4_k_m-a3/p2/\(call.key).json")
            let response = try #require(record["response"] as? [String: Any])
            let content = try #require(response["content"] as? [[String: Any]])
            let text = try #require(content.first?["text"] as? String)
            #expect(content.count == 1 && text.hasPrefix(prefix), "\(call.key)")
        }
    }

    /// The block that ends the prompt, also when the text before it names the tag.
    @Test func thePrefixStartsAtTheLastThink() throws {
        let prompt = "Say <think> once.<|im_start|>assistant\n<think>\n\n</think>\n\n"
        #expect(try ReplyText.prefix(chatPrompt: prompt) == "<think>\n\n</think>\n\n")
    }

    @Test func aPromptWithoutAThinkingBlockIsRefused() {
        #expect(throws: PhoneRunError.self) { try ReplyText.prefix(chatPrompt: "<|im_start|>assistant\n") }
    }
}
