"""M5.3: the call lists, the server log and the comparison of the local client's answers. No
server, no model file, no network: the logs and answers are written here."""

import json
from pathlib import Path

import pytest
from fakes import png

from plate_eval import config, local, reproduce
from plate_eval.data import sha256

BLOCK = "<think>\n\n</think>\n\n"
GENERATION_PROMPT = f"<|im_start|>assistant\n{BLOCK}"
PREFILL = [
    (248045, "<|im_start|>"),
    (74455, "assistant"),
    (198, "\n"),
    (248068, "<think>"),
    (271, "\n\n"),
    (248069, "</think>"),
    (271, "\n\n"),
]
REPLY = '```json\n{"items": [{"name": "rice", "grams": 100, "kcal": 130}]}\n```'
BEFORE, AFTER = [10, 11, 12], [20, 21, 22, 23, 24]
PROMPT_IDS = [*BEFORE, 13, *([-1] * 6), 19, *AFTER]
FIXTURE = {
    "dish_id": "dish_a",
    "reply_prefix": BLOCK,
    "batch_pos_max": [-1, 9, 11],
    "text_part_ids": [BEFORE, AFTER],
    "output_ids": [7, 8, 9],
}


def log_text(batches: list[int], tokens: list[tuple[int, str]], completions: int = 1) -> str:
    lines = ["0.00.001 I srv  llama_server: initializing ..."]
    for _ in range(completions):
        # b12927 logs the budget line before the generation prompt is set, then the sampler's
        # prefill tokens, whose pieces may be newlines.
        lines.append(
            "0.10.001 D srv  params_from_: reasoning budget: tokens=-1, "
            "generation_prompt='', start=1 toks, end=1 seqs, forced=0 toks"
        )
        for token, piece in PREFILL:
            lines.append(f"0.10.002 D common_sampler_init: prefill token: {token} = {piece}")
    for pos_max in batches:
        lines.append(
            "0.11.001 D slot update_slots: id  0 | task 0 | main/do_checkpoint = no, "
            f"pos_min = -1, pos_max = {pos_max}"
        )
    for token, piece in tokens:
        lines.append(
            "0.12.001 D slot process_toke: id  0 | task 0 | n_gen = 1, n_remaining = 599, "
            f"next token: {token:5d} '{piece}'"
        )
    return "\n".join(lines) + "\n"


def test_parse_log_reads_prompt_batches_and_tokens() -> None:
    text = log_text([-1, 308, 411], [(1, "```"), (198, "\n"), (248046, "")])
    shown = reproduce.parse_log(text)
    assert shown == {
        "generation_prompt": GENERATION_PROMPT,
        "reply_prefix": BLOCK,
        "batch_pos_max": [-1, 308, 411],
        "output_ids": [1, 198, 248046],
    }


@pytest.mark.parametrize("completions", [0, 2])
def test_parse_log_refuses_other_than_one_completion(completions: int) -> None:
    with pytest.raises(ValueError, match=f"found {completions}"):
        reproduce.parse_log(log_text([], [], completions))


def record(tmp_path: Path, key: str, text: str | None, **change: object) -> Path:
    response = {
        "content": [] if text is None else [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": len(PROMPT_IDS), "output_tokens": 3},
        "timings": {"prompt_n": len(PROMPT_IDS), "predicted_n": 3},
    }
    response.update(change)
    path = tmp_path / f"{key}.json"
    path.write_text(json.dumps({"response": response}))
    return path


def answer(key: str, text: bytes, **change: object) -> dict:
    return {
        "key": key,
        "stop_reason": "end_turn",
        "prompt_tokens": len(PROMPT_IDS),
        "output_tokens": 3,
        "batch_pos_max": [-1, 9, 11],
        "prompt_ids": PROMPT_IDS,
        "output_ids": [7, 8, 9],
        "text_hex": text.hex(),
        **change,
    }


def test_compare_counts_byte_equal_answers(tmp_path: Path) -> None:
    todo = [("dish_a", "dish_a", record(tmp_path, "dish_a", BLOCK + REPLY))]
    lines, n_differ = reproduce.compare(FIXTURE, todo, [answer("dish_a", REPLY.encode())])
    assert n_differ == 0
    assert lines == [
        "1 calls, 1 equal in every field (content 1, stop_reason 1, input_tokens 1, "
        "output_tokens 1, prompt_n 1, predicted_n 1)"
    ]


def test_compare_finds_one_changed_byte_without_showing_text(tmp_path: Path) -> None:
    todo = [("dish_b", "dish_b", record(tmp_path, "dish_b", BLOCK + REPLY))]
    changed = REPLY.replace("130", "131").encode()
    lines, n_differ = reproduce.compare(FIXTURE, todo, [answer("dish_b", changed)])
    assert n_differ == 1
    assert (
        lines[1]
        == f"  dish_b: content (first difference at byte {len(BLOCK) + REPLY.index('130') + 2})"
    )
    assert "rice" not in "\n".join(lines)


def test_compare_needs_the_reply_prefix(tmp_path: Path) -> None:
    """The server's reply starts with the empty block of the generation prompt; without the
    prefix the client's text is not the record."""
    todo = [("dish_b", "dish_b", record(tmp_path, "dish_b", BLOCK + REPLY))]
    no_prefix = {**FIXTURE, "reply_prefix": ""}
    _, n_differ = reproduce.compare(no_prefix, todo, [answer("dish_b", REPLY.encode())])
    assert n_differ == 1


def test_compare_checks_stop_tokens_batches_and_ids(tmp_path: Path) -> None:
    keys = ["dish_a", "s1", "s2", "s3", "s4"]
    todo = [(k, k, record(tmp_path, k, BLOCK + REPLY)) for k in keys]
    answers = [
        answer("dish_a", REPLY.encode(), output_ids=[7, 8, 10]),
        answer("s1", REPLY.encode(), stop_reason="max_tokens"),
        answer("s2", REPLY.encode(), output_tokens=4),
        answer("s3", REPLY.encode(), batch_pos_max=[-1, 11]),
        answer("s4", REPLY.encode(), prompt_ids=[10, 99, 12, 13, -1, *AFTER]),
    ]
    lines, n_differ = reproduce.compare(FIXTURE, todo, answers)
    assert n_differ == 5
    assert lines[1:] == [
        "  dish_a: output token ids differ from the server's",
        "  s1: stop_reason",
        "  s2: output_tokens; predicted_n",
        "  s3: batches [-1, 11] != [-1, 9, 11]",
        "  s4: prompt token ids differ from the server's tokenization of the text",
    ]


def test_compare_reads_an_empty_reply(tmp_path: Path) -> None:
    todo = [("dish_e", "dish_e", record(tmp_path, "dish_e", None))]
    no_prefix = {**FIXTURE, "reply_prefix": ""}
    _, n_differ = reproduce.compare(no_prefix, todo, [answer("dish_e", b"")])
    assert n_differ == 0


def test_compare_refuses_answers_out_of_order(tmp_path: Path) -> None:
    todo = [(k, k, record(tmp_path, k, REPLY)) for k in ("x", "y")]
    with pytest.raises(ValueError, match="expected answers for"):
        reproduce.compare(FIXTURE, todo, [answer("y", b""), answer("x", b"")])


def test_calls_follow_the_two_server_sessions_of_the_records() -> None:
    """The trial: 10 dishes and the first again; the run: its first 20 dishes. Every call has a
    committed record of the cell."""
    trial, run = reproduce.calls("trial"), reproduce.calls("run")
    assert [key for key, _, _ in trial] == [*local.trial_ids(), local.trial_ids()[0] + "-2"]
    assert [key for key, _, _ in run] == (config.SAMPLE_FILE.read_text().split())[:20]
    for _, _, path in [*trial, *run]:
        recorded = json.loads(path.read_text())
        assert recorded["model"] == config.QWEN_A3_CELL.id
        assert recorded["prompt_id"] == config.LOCAL_PROMPT


def test_write_calls_checks_each_image_against_its_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    images = config.CACHE_DIR / "images"
    images.mkdir(parents=True)
    todo = []
    for i in range(3):
        image = png(tag=str(i))
        (images / f"dish_{i}.png").write_bytes(image)
        path = tmp_path / f"dish_{i}.json"
        path.write_text(json.dumps({"image_sha256": sha256(image)}))
        todo.append((f"dish_{i}", f"dish_{i}", path))
    monkeypatch.setattr(reproduce, "calls", lambda kind: todo)
    out = tmp_path / "calls.tsv"
    assert reproduce.write_calls("trial", out) == 3
    assert out.read_text().splitlines()[1] == f"dish_1\t{images / 'dish_1.png'}"

    (images / "dish_2.png").write_bytes(png(tag="other"))
    with pytest.raises(RuntimeError, match="dish_2.png: expected sha256"):
        reproduce.write_calls("trial", out)
    (images / "dish_2.png").unlink()
    with pytest.raises(RuntimeError, match="is missing and is not fetched"):
        reproduce.write_calls("trial", out)
