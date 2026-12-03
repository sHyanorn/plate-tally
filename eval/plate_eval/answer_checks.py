"""The client's (App/LocalModel) answers against the fixture of the b12927 server: what the PC
reproduction (reproduce.py) and the runner's smoke run (smoke.py) both check beside the reply.
Standard library only, since the runner has neither uv nor the SDK."""


def input_problems(fixture: dict, answer: dict) -> list[str]:
    """How the client's input differs from the server's: the batches and the token ids of the text
    around the image. Neither depends on the device the model runs on."""
    problems = []
    if answer["batch_pos_max"] != fixture["batch_pos_max"]:
        problems.append(f"batches {answer['batch_pos_max']} != {fixture['batch_pos_max']}")
    before, after = fixture["text_part_ids"]
    ids = answer["prompt_ids"]
    text_after = ids[len(ids) - ids[::-1].index(-1) :]  # after the last image token
    if ids[: len(before)] != before or text_after[len(text_after) - len(after) :] != after:
        problems.append("prompt token ids differ from the server's tokenization of the text")
    return problems


def output_problems(fixture: dict, key: str, answer: dict) -> list[str]:
    """The output token ids of the fixture's dish against the server's."""
    if key == fixture["dish_id"] and answer["output_ids"] != fixture["output_ids"]:
        return ["output token ids differ from the server's"]
    return []
