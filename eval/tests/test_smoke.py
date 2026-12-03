"""M5.5: the call list and the records of the runner's smoke run. No model and no network: the
answers are made from the PC records."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fakes import png

from plate_eval import config, local, parse, smoke
from plate_eval.data import sha256

PREFIX = "<think>\n\n</think>\n\n"
P2 = (config.PROMPTS_DIR / "p2.txt").read_text().strip()
PROMPT = f"<|im_start|>user\n<__media__>{P2}<|im_end|>\n<|im_start|>assistant\n{PREFIX}"
BEFORE, AFTER = [10, 11, 12], [20, 21]
FIXTURE = {
    "dish_id": "dish_a",
    "prompt": PROMPT,
    "reply_prefix": PREFIX,
    "batch_pos_max": [-1, 4, 9],
    "text_part_ids": [BEFORE, AFTER],
    "output_ids": [7, 8, 9],
}
PC_RECORD = config.TRIAL_DIR / smoke.CELL.id / config.LOCAL_PROMPT / "dish_1556575327.json"


def test_trial_calls_are_the_trial_sessions() -> None:
    assert smoke.trial_calls() == local.trial_todo(config.QWEN_A3_CELL)
    assert smoke.trial_calls(2) == local.trial_todo(config.QWEN_A3_CELL)[:2]


def test_the_module_needs_no_package_beyond_the_standard_library() -> None:
    # The runner has Python but neither the SDK nor numpy.
    block = "import sys; sys.modules['anthropic'] = sys.modules['numpy'] = None"
    subprocess.run(
        [sys.executable, "-c", f"{block}; import plate_eval.smoke"], check=True, cwd=config.EVAL_DIR
    )


def test_image_urls_name_each_trial_dish_once() -> None:
    urls = smoke.image_urls()
    assert len(urls) == config.TRIAL_SIZE
    assert urls[0] == (
        "dish_1556575327",
        config.BASE_URL + "imagery/realsense_overhead/dish_1556575327/rgb.png",
    )
    assert smoke.image_urls(2) == urls[:2]


def answer_for(record: dict, key: str) -> dict:
    """What the client answers for a PC record: the text after the prefix and the counts."""
    response = record["response"]
    text = response["content"][0]["text"]
    assert text.startswith(PREFIX)
    return {
        "key": key,
        "stop_reason": response["stop_reason"],
        "prompt_tokens": response["usage"]["input_tokens"],
        "output_tokens": response["usage"]["output_tokens"],
        "image_ms": 1000.0,
        "prompt_ms": 2000.0,
        "generate_ms": 3500.0,
        "started_utc": "2026-12-04T00:00:00+00:00",
        "text_hex": text[len(PREFIX) :].encode().hex(),
        "batch_pos_max": [-1, 4, 9],
        "prompt_ids": [*BEFORE, -1, -1, -1, *AFTER],
        "output_ids": [7, 8, 9],
    }


@pytest.fixture
def two_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[dict]]:
    """A dish and its repeat, with a PC record each whose image hash is the fake image's."""
    images = tmp_path / "images"
    images.mkdir()
    image = png(tag="smoke")
    (images / "dish_a.png").write_bytes(image)
    template = json.loads(PC_RECORD.read_text())
    calls, answers = [], []
    for key in ("dish_a", "dish_a-2"):
        record = {**template, "dish_id": "dish_a", "image_sha256": sha256(image)}
        path = tmp_path / f"{key}.json"
        path.write_text(json.dumps(record))
        calls.append((key, "dish_a", path))
        answers.append(answer_for(record, key))
    monkeypatch.setattr(smoke, "trial_calls", lambda count=None: calls[:count])
    return images, answers


def test_records_equal_to_the_pc_records_are_counted_equal(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    lines, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out"
    )
    assert lines == [
        "gpu: 2 of 2 calls answered; status ok 2",
        "input tokens: 417 in 2",
        "equal to the PC trial record (reply bytes, stop reason, tokens; prompt, batches, prompt "
        "token ids; output token ids of dish_a): 2 of 2",
        "dish_a and dish_a-2: equal",
        "seconds per call: mean 5.5, max 5.5",
    ]
    assert failures == []
    record = json.loads((tmp_path / "out" / "dish_a-2.json").read_text())
    pc = json.loads(PC_RECORD.read_text())
    # Measured from eval/prompts, not copied from the PC record.
    assert (record["prompt_id"], record["prompt_sha256"]) == (
        "p2",
        sha256((config.PROMPTS_DIR / "p2.txt").read_bytes()),
    )
    assert record["prompt_sha256"] == pc["prompt_sha256"]
    pc_text = pc["response"]["content"][0]["text"]
    assert record["response"]["content"] == [{"type": "text", "text": pc_text}]
    assert (record["model"], record["dish_id"], record["runtime"]["device"]) == (
        "qwen3.5-4b-q4_k_m-a3",
        "dish_a",
        "gpu",
    )
    # Amendment 3's handling applies, as to the PC record.
    assert parse.classify(record) == parse.classify(pc)
    assert parse.classify(record).block_removed


def test_a_run_stopped_by_its_time_limit_writes_what_it_answered_and_fails(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    lines, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), answers[:1], tmp_path / "out"
    )
    assert lines[0] == "gpu: 1 of 2 calls answered; status ok 1"
    assert lines[2].endswith(": 1 of 1")
    assert not any(" and dish_a-2: " in line for line in lines)  # the repeat was not answered
    assert failures == ["answered 1 of 2 calls"]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["dish_a.json"]
    lines, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), [], tmp_path / "none"
    )
    assert (lines, failures) == (["gpu: 0 of 2 calls answered"], ["answered 0 of 2 calls"])


def test_a_count_takes_the_first_calls_only(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    assert smoke.write_calls(images, tmp_path / "calls.tsv", count=1) == 1
    lines, failures = smoke.write_records(
        "cpu", images, FIXTURE, PROMPT.encode(), answers[:1], tmp_path / "out", count=1
    )
    assert lines[0] == "cpu: 1 of 1 calls answered; status ok 1"
    assert failures == []
    with pytest.raises(ValueError, match="expected answers for"):
        smoke.write_records(
            "cpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out", count=1
        )


def test_a_changed_byte_is_counted_and_named(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    text = bytearray.fromhex(answers[1]["text_hex"])
    text[5] ^= 1
    answers[1]["text_hex"] = text.hex()
    lines, failures = smoke.write_records(
        "cpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out"
    )
    assert lines[2].endswith(": 1 of 2; differ: dish_a-2 (reply)")
    assert lines[3] == "dish_a and dish_a-2: differ"
    assert failures == []


def test_other_output_ids_of_the_fixture_dish_are_counted(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    answers[0]["output_ids"] = [7, 8, 10]
    answers[1]["output_ids"] = [1]  # not the fixture's call, so not compared
    lines, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out"
    )
    assert lines[2].endswith(": 1 of 2; differ: dish_a (output token ids differ from the server's)")
    assert failures == []


def test_other_batches_or_prompt_ids_fail(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    answers[0]["batch_pos_max"] = [-1, 9]
    answers[1]["prompt_ids"] = [*BEFORE, -1, -1, -1, 20, 22]
    lines, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out"
    )
    assert failures == [
        "dish_a: batches [-1, 9] != [-1, 4, 9]",
        "dish_a-2: prompt token ids differ from the server's tokenization of the text",
    ]
    assert lines[2].endswith(
        ": 0 of 2; differ: dish_a (batches [-1, 9] != [-1, 4, 9]), "
        "dish_a-2 (prompt token ids differ from the server's tokenization "
        "of the text)"
    )
    (tmp_path / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers))
    (tmp_path / "fixture.json").write_text(json.dumps(FIXTURE))
    (tmp_path / "prompt.txt").write_bytes(PROMPT.encode())
    args = ["--images", str(images), "--fixture", str(tmp_path / "fixture.json")]
    args += ["--prompt", str(tmp_path / "prompt.txt"), "--answers", str(tmp_path / "answers.jsonl")]
    assert smoke.main(["records", "--device", "gpu", *args, "--out", str(tmp_path / "o")]) == 1


def test_a_pc_record_with_another_prompt_fails(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    calls = smoke.trial_calls()
    for _, _, path in calls:
        record = json.loads(path.read_text())
        path.write_text(json.dumps({**record, "prompt_sha256": "0" * 64}))
    _, failures = smoke.write_records(
        "gpu", images, FIXTURE, PROMPT.encode(), answers, tmp_path / "out"
    )
    assert len(failures) == 2
    assert failures[0].startswith("dish_a: prompt ('p2', ")


def test_a_prompt_file_other_than_the_fixtures_is_refused(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    with pytest.raises(ValueError, match="equal the fixture's prompt"):
        smoke.write_records(
            "gpu", images, FIXTURE, PROMPT.encode() + b" ", answers, tmp_path / "out"
        )
    without_p2 = {**FIXTURE, "prompt": PROMPT.replace(P2, "Describe the plate.")}
    with pytest.raises(ValueError, match="p2.txt in the fixture's prompt"):
        smoke.write_records(
            "gpu", images, without_p2, without_p2["prompt"].encode(), answers, tmp_path / "out"
        )


def test_answers_out_of_order_are_refused(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, answers = two_calls
    with pytest.raises(ValueError, match="expected answers for"):
        smoke.write_records(
            "cpu", images, FIXTURE, PROMPT.encode(), answers[::-1], tmp_path / "out"
        )


def test_an_image_with_other_bytes_is_refused(
    tmp_path: Path, two_calls: tuple[Path, list[dict]]
) -> None:
    images, _ = two_calls
    (images / "dish_a.png").write_bytes(png(tag="other"))
    with pytest.raises(ValueError, match="expected sha256"):
        smoke.write_calls(images, tmp_path / "calls.tsv")


def test_the_call_list_names_each_image(tmp_path: Path, two_calls: tuple[Path, list[dict]]) -> None:
    images, _ = two_calls
    assert smoke.write_calls(images, tmp_path / "calls.tsv") == 2
    assert (tmp_path / "calls.tsv").read_text() == (
        f"dish_a\t{images / 'dish_a.png'}\ndish_a-2\t{images / 'dish_a.png'}\n"
    )


def client_log(offloaded: int, layers: str, encoder: str, total: int = 33) -> str:
    """The lines of a b12927 client log that say where the model ran."""
    lines = [
        f"load_tensors: layer {i:3d} assigned to device {layers}, is_swa = 0" for i in range(total)
    ]
    lines.append(f"load_tensors: offloaded {offloaded}/{total} layers to GPU")
    lines.append(f"mtmd_backends: using {encoder} backend")
    return "llama_model_loader: loaded meta data\n" + "\n".join(lines) + "\n"


def test_a_run_on_its_device_passes() -> None:
    assert smoke.placement_problems("gpu", client_log(33, "MTL0", "MTL0")) == []
    assert smoke.placement_problems("cpu", client_log(0, "CPU", "CPU")) == []


def test_a_gpu_run_that_ran_on_the_cpu_fails() -> None:
    # What the PC's CPU-only runs logged: 33/33 "offloaded", yet every layer on the CPU.
    assert smoke.placement_problems("gpu", client_log(33, "CPU", "CPU")) == [
        "expected the layers on Metal (MTL<n>), found on CPU (33)",
        "expected the image encoder on Metal (MTL<n>), found on CPU (1)",
    ]


def test_a_partial_offload_fails() -> None:
    log = client_log(20, "MTL0", "MTL0").replace(
        "layer   0 assigned to device MTL0", "layer   0 assigned to device CPU"
    )
    assert smoke.placement_problems("gpu", log) == [
        "expected 33/33 layers offloaded, the log says 20/33",
        "expected the layers on Metal (MTL<n>), found on CPU (1)",
    ]


def test_a_cpu_run_with_layers_offloaded_fails() -> None:
    assert smoke.placement_problems("cpu", client_log(33, "MTL0", "CPU")) == [
        "expected 0/33 layers offloaded, the log says 33/33",
        "expected the layers on the CPU, found on MTL0 (33)",
    ]


def test_a_log_without_the_lines_fails(tmp_path: Path) -> None:
    log = tmp_path / "gpu.log"
    log.write_text("gguf_init_from_file: failed to open GGUF file\n")
    assert smoke.main(["placement", "--device", "gpu", "--log", str(log)]) == 1
