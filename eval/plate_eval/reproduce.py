"""M5.3: the local client (App/LocalModel) against the records of qwen3.5-4b-q4_k_m-a3.

    python -m plate_eval.reproduce fixture --server BIN --models DIR --out DIR
    python -m plate_eval.reproduce calls --kind trial|run --out FILE
    python -m plate_eval.reproduce compare --fixture FILE --calls FILE --answers FILE

fixture: one session of the registered llama-server with the cell's files and flags, at debug
verbosity. It renders the chat prompt of P2 for a dish, tokenizes the text around the image, and
answers the first trial dish once more; that reply must equal its trial record. The prompt, the
server's batches and output tokens from its log become the fixture the client is checked against.
calls: the client's call lists in the order of the trial session and of the run session (its
first 20 dishes), each cached image checked against the SHA-256 in its record. Nothing is
downloaded. compare: the client's answers against the records, byte for byte; counts only."""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import anthropic

from plate_eval import config, data, local, runner, sampler
from plate_eval.data import sha256

CELL = config.QWEN_A3_CELL
MARKER = "<__media__>"  # mtmd_default_marker(); the server takes it from LLAMA_MEDIA_MARKER
# The chat parser reads the generation prompt in front of the output and keeps, as the reply,
# everything from the reasoning start tag on (common/chat.cpp 1933, chat-auto-parser-generator.cpp
# 147). With --reasoning-format none the empty thinking block of the generation prompt is thus the
# start of every reply, though the model never generated it.
REASONING_START = "<think>"
RUN_CALLS = 20  # the first dishes of the sample the client reproduces
FIELDS = ("content", "stop_reason", "input_tokens", "output_tokens", "prompt_n", "predicted_n")


def calls(kind: str) -> local.Todo:
    """(key, dish id, record path) of each call, in the order the server answered them."""
    if kind == "trial":
        return local.trial_todo(CELL)
    ids = sampler.read_ids(config.SAMPLE_FILE)[:RUN_CALLS]
    return local.run_todo(CELL, ids)


def checked_image(dish_id: str, expected_sha256: str) -> Path:
    """The cached image of a dish, refused unless its bytes are the ones the record names."""
    path = config.CACHE_DIR / data.image_cache_name(dish_id)
    if not path.is_file():
        raise RuntimeError(f"expected the cached image {path}; it is missing and is not fetched")
    found = sha256(path.read_bytes())
    if found != expected_sha256:
        raise RuntimeError(f"{path}: expected sha256 {expected_sha256}, got {found}")
    return path


def write_calls(kind: str, out: Path) -> int:
    lines = []
    for key, dish_id, record_path in calls(kind):
        record = json.loads(record_path.read_text())
        lines.append(f"{key}\t{checked_image(dish_id, record['image_sha256'])}\n")
    out.write_text("".join(lines))
    return len(lines)


def parse_log(text: str) -> dict:
    """What a debug-level server log of one completion shows of it."""
    budget = re.findall(
        r"reasoning budget: tokens=-?\d+, generation_prompt='(.*?)', start=", text, re.S
    )
    if len(budget) != 1:
        raise ValueError(f"expected one completion in the log, found {len(budget)}")
    # The budget line is written before the request's generation prompt is copied to the sampler
    # (common/chat.cpp 2061), so b12927 logs it empty. The same text the chat parser prepends
    # (chat.cpp 2022 to 2026) is read from the sampler's prefill lines, one token piece each; a
    # piece may hold newlines, so it ends where the next log line starts.
    generation_prompt = "".join(
        re.findall(
            r"common_sampler_init: prefill token: +-?\d+ = (.*?)\n(?=\d+(?:\.\d+)+ [A-Z] |\Z)",
            text,
            re.S,
        )
    )
    if REASONING_START not in generation_prompt:
        raise ValueError(
            f"expected {REASONING_START} in the generation prompt {generation_prompt!r}"
        )
    return {
        "generation_prompt": generation_prompt,
        "reply_prefix": generation_prompt[generation_prompt.index(REASONING_START) :],
        "batch_pos_max": [
            int(m)
            for m in re.findall(
                r"main/do_checkpoint = \w+, pos_min = -?\d+, pos_max = (-?\d+)", text
            )
        ],
        "output_ids": [int(m) for m in re.findall(r"next token: +(-?\d+) '", text)],
    }


def post_json(path: str, body: dict) -> dict:
    request = urllib.request.Request(
        f"{config.LOCAL_BASE_URL}{path}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as r:
        return json.load(r)


@contextmanager
def debug_server(binary: Path, models: Path, log_path: Path) -> Iterator[None]:
    """The cell's llama-server at debug verbosity, with mtmd's default media marker."""
    command = [str(binary), *local.server_args(CELL, models), "--log-verbosity", "5"]
    env = {**os.environ, "LLAMA_MEDIA_MARKER": MARKER}
    with open(log_path, "wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
        try:
            local.wait_until_serving(process, CELL.id)
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def reply_fields(record: dict) -> dict:
    """The parts of a record the client must reproduce."""
    response = record["response"]
    blocks = response["content"]
    return {
        "content": blocks[0]["text"].encode() if blocks else b"",
        "stop_reason": response["stop_reason"],
        "input_tokens": response["usage"]["input_tokens"],
        "output_tokens": response["usage"]["output_tokens"],
        "prompt_n": response["timings"]["prompt_n"],
        "predicted_n": response["timings"]["predicted_n"],
    }


def answer_fields(answer: dict, reply_prefix: str) -> dict:
    return {
        "content": reply_prefix.encode() + bytes.fromhex(answer["text_hex"]),
        "stop_reason": answer["stop_reason"],
        "input_tokens": answer["prompt_tokens"],
        "output_tokens": answer["output_tokens"],
        "prompt_n": answer["prompt_tokens"],
        "predicted_n": answer["output_tokens"],
    }


def fixture(binary: Path, models: Path, out: Path) -> int:
    """One server session; writes the fixture and the session's files to out. Exit 0 when the
    server's reply equals the trial record of the first trial dish."""
    out.mkdir(parents=True, exist_ok=True)
    key, dish_id, record_path = calls("trial")[0]
    recorded = json.loads(record_path.read_text())
    image = checked_image(dish_id, recorded["image_sha256"]).read_bytes()
    prompt = runner.load_prompts()[config.LOCAL_PROMPT]
    client = anthropic.Anthropic(
        base_url=config.LOCAL_BASE_URL,
        api_key=config.LOCAL_API_KEY,
        max_retries=0,
        timeout=config.LOCAL_TIMEOUT_S,
    )
    image_url = f"data:image/png;base64,{base64.b64encode(image).decode()}"
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": image_url}},
                {"type": "text", "text": prompt.text},
            ],
        }
    ]
    log_path = out / "server.log"
    with debug_server(binary, models, log_path):
        props = local.get_json("/props")
        chat_prompt = post_json("/apply-template", {"messages": messages})["prompt"]
        parts = chat_prompt.split(MARKER)
        if len(parts) != 2:
            raise RuntimeError(
                f"expected one media marker in the rendered prompt, got {len(parts) - 1}"
            )
        part_ids = [
            post_json("/tokenize", {"content": p, "add_special": False, "parse_special": True})[
                "tokens"
            ]
            for p in parts
        ]
        record = runner.make_record(client, CELL.id, prompt, dish_id, image, time.sleep)
    shown = parse_log(log_path.read_text(errors="replace"))
    fixture_data = {
        "llama_cpp_commit": config.LLAMA_CPP_COMMIT,
        "cell": CELL.id,
        "dish_id": dish_id,
        "media_marker": MARKER,
        "prompt": chat_prompt,
        "text_part_ids": part_ids,
        **shown,
    }
    (out / "fixture.json").write_text(json.dumps(fixture_data, indent=2, sort_keys=True) + "\n")
    (out / "prompt.txt").write_bytes(chat_prompt.encode())
    (out / "props.json").write_text(json.dumps(props, indent=2, sort_keys=True) + "\n")
    (out / f"{key}.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    differ = [f for f in FIELDS if reply_fields(record)[f] != reply_fields(recorded)[f]]
    print(f"fixture: prompt {len(chat_prompt.encode())} bytes, batches {shown['batch_pos_max']}")
    print(f"server reply against the trial record of {key}: {'equal' if not differ else differ}")
    return 0 if not differ else 1


def first_difference(a: bytes, b: bytes) -> int:
    """Offset of the first byte that differs; the shorter length when one is a prefix."""
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return i
    return min(len(a), len(b))


def compare(fixture_data: dict, todo: local.Todo, answers: list[dict]) -> tuple[list[str], int]:
    """Report lines and the number of calls with any difference. Text is never shown."""
    if [a["key"] for a in answers] != [key for key, _, _ in todo]:
        raise ValueError(
            f"expected answers for {[key for key, _, _ in todo]}, got {[a['key'] for a in answers]}"
        )
    before, after = fixture_data["text_part_ids"]
    lines, n_differ = [], 0
    equal = dict.fromkeys(FIELDS, 0)
    for answer, (key, _, record_path) in zip(answers, todo, strict=True):
        want = reply_fields(json.loads(record_path.read_text()))
        got = answer_fields(answer, fixture_data["reply_prefix"])
        problems = [f for f in FIELDS if want[f] != got[f]]
        for f in FIELDS:
            equal[f] += f not in problems
        if "content" in problems:
            offset = first_difference(want["content"], got["content"])
            problems[0] = f"content (first difference at byte {offset})"
        if answer["batch_pos_max"] != fixture_data["batch_pos_max"]:
            problems.append(f"batches {answer['batch_pos_max']} != {fixture_data['batch_pos_max']}")
        ids = answer["prompt_ids"]
        text_after = ids[len(ids) - ids[::-1].index(-1) :]  # after the last image token
        if ids[: len(before)] != before or text_after[len(text_after) - len(after) :] != after:
            problems.append("prompt token ids differ from the server's tokenization of the text")
        if key == fixture_data["dish_id"] and answer["output_ids"] != fixture_data["output_ids"]:
            problems.append("output token ids differ from the server's")
        if problems:
            n_differ += 1
            lines.append(f"  {key}: {'; '.join(problems)}")
    summary = ", ".join(f"{f} {equal[f]}" for f in FIELDS)
    lines.insert(
        0, f"{len(answers)} calls, {len(answers) - n_differ} equal in every field ({summary})"
    )
    return lines, n_differ


def read_answers(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="plate_eval.reproduce")
    commands = parser.add_subparsers(dest="command", required=True)
    f = commands.add_parser("fixture", help="one debug session of the registered llama-server")
    f.add_argument("--server", type=Path, required=True)
    f.add_argument("--models", type=Path, required=True)
    f.add_argument("--out", type=Path, required=True)
    c = commands.add_parser("calls", help="write a call list for the client")
    c.add_argument("--kind", choices=("trial", "run"), required=True)
    c.add_argument("--out", type=Path, required=True)
    k = commands.add_parser("compare", help="the client's answers against the records")
    k.add_argument("--kind", choices=("trial", "run"), required=True)
    k.add_argument("--fixture", type=Path, required=True)
    k.add_argument("--answers", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "fixture":
        return fixture(args.server, args.models, args.out)
    if args.command == "calls":
        print(f"{write_calls(args.kind, args.out)} calls written to {args.out}")
        return 0
    fixture_data = json.loads(args.fixture.read_text())
    lines, n_differ = compare(fixture_data, calls(args.kind), read_answers(args.answers))
    print("\n".join(lines))
    return 0 if n_differ == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
