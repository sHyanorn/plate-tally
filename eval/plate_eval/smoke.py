"""M5.5: the local client on the hosted macOS runner, on the trial dishes of qwen3.5-4b-q4_k_m-a3.

    python3 -m plate_eval.smoke images [--count N]
    python3 -m plate_eval.smoke calls [--count N] --images DIR --out FILE
    python3 -m plate_eval.smoke records [--count N] --device cpu|gpu --images DIR --fixture FILE \
        --prompt FILE --answers FILE --out DIR
    python3 -m plate_eval.smoke placement --device cpu|gpu --log FILE

--count N takes the first N calls of the trial session (all 11 when left out). images: one
"dish id<TAB>URL" line per trial dish, for the job to download. calls: the client's call list in
the order of the trial session, each image refused unless its SHA-256 is the one in its PC record.
records: the client's answers as records in the format of eval/trial, one file per call, and
counts against the PC records in what the PC reproduction (M5.3) checked; no reply text is
printed. It refuses a prompt file other than the fixture's, and exits 1 when the prompt, the
client's batches or its prompt token ids differ from the PC's, since none depends on the device,
or when the client answered fewer calls than the list holds (a run stopped by its time limit
leaves the answers it finished, and those are still written and counted).
placement: exit 1 unless the client's log shows every layer and the image encoder on the device
the run is named for. Only the standard library and the modules that need nothing else are
imported: the runner has Python but no uv and no SDK."""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from plate_eval import answer_checks, config, data, parse, sampler

CELL = config.QWEN_A3_CELL
Call = tuple[str, str, Path]  # (record key, dish id, PC trial record)

# llama.cpp b12927 log lines: llama-model.cpp 1931, 1936 and 2125, mtmd-subcontext.cpp 91 and 96.
# "offloaded N/M" alone proves nothing: it prints n_gpu_layers capped at M, also when the layers
# went to the CPU (the PC's CPU-only runs logged 33/33).
LAYER = re.compile(r"^load_tensors: layer +\d+ assigned to device (\S+), is_swa = \d+$", re.M)
OFFLOADED = re.compile(r"^load_tensors: offloaded (\d+)/(\d+) layers to GPU$", re.M)
ENCODER = re.compile(r"^mtmd_backends: using (\S+) backend$", re.M)
METAL = re.compile(r"MTL\d+")  # ggml-metal-device.m 1316


def trial_calls(count: int | None = None) -> list[Call]:
    """local.trial_todo of the cell without the SDK it imports: each trial dish, the first again;
    the first count of these when count is given."""
    sample = set(sampler.read_ids(config.SAMPLE_FILE))
    pool = sorted(sampler.read_ids(config.POOL_FILE))
    ids = [d for d in pool if d not in sample][: config.TRIAL_SIZE]
    keys = [(d, d) for d in ids] + [(ids[0] + config.TRIAL_REPEAT, ids[0])]
    root = config.TRIAL_DIR / CELL.id / config.LOCAL_PROMPT
    return [(key, dish_id, root / f"{key}.json") for key, dish_id in keys][:count]


def image_urls(count: int | None = None) -> list[tuple[str, str]]:
    dish_ids = dict.fromkeys(dish_id for _, dish_id, _ in trial_calls(count))
    return [(d, config.BASE_URL + config.image_path(d)) for d in dish_ids]


def checked_image(images: Path, dish_id: str, expected_sha256: str) -> bytes:
    path = images / f"{dish_id}.png"
    content = path.read_bytes()
    if (found := data.sha256(content)) != expected_sha256:
        raise ValueError(f"{path}: expected sha256 {expected_sha256}, got {found}")
    return content


def write_calls(images: Path, out: Path, count: int | None = None) -> int:
    lines = []
    for key, dish_id, record_path in trial_calls(count):
        record = json.loads(record_path.read_text())
        checked_image(images, dish_id, record["image_sha256"])
        lines.append(f"{key}\t{images / f'{dish_id}.png'}\n")
    out.write_text("".join(lines))
    return len(lines)


def prompt_of(fixture: dict, prompt: bytes) -> tuple[str, str]:
    """(id, SHA-256) of the evaluation prompt, measured from its file. Refused unless the client's
    prompt file is the fixture's chat prompt and that holds the evaluation prompt's text."""
    if prompt != fixture["prompt"].encode():
        raise ValueError(
            "expected the client's prompt file to equal the fixture's prompt; it differs"
        )
    raw = (config.PROMPTS_DIR / f"{config.LOCAL_PROMPT}.txt").read_bytes()
    if raw.decode().strip() not in fixture["prompt"]:
        raise ValueError(
            f"expected the text of {config.LOCAL_PROMPT}.txt in the fixture's prompt; it is missing"
        )
    return config.LOCAL_PROMPT, data.sha256(raw)


def make_record(
    answer: dict, pc: dict, image: bytes, reply_prefix: str, prompt: tuple[str, str], device: str
) -> dict:
    """The answer as llama-server would have recorded it: the reply starts with the empty thinking
    block of the generation prompt (reproduce.py), and the token counts are the client's."""
    width, height = data.png_size(image)
    elapsed_ms = answer["prompt_ms"] + answer["generate_ms"]
    text = reply_prefix + bytes.fromhex(answer["text_hex"]).decode()
    return {
        "dish_id": pc["dish_id"],
        "model": CELL.id,
        "prompt_id": prompt[0],
        "prompt_sha256": prompt[1],
        "image_sha256": data.sha256(image),
        "image_width": width,
        "image_height": height,
        "request": None,  # the client takes the fixture's chat prompt, not an API request
        "attempts": [],
        "response": {
            "model": CELL.id,
            "content": [{"type": "text", "text": text}],
            "stop_reason": answer["stop_reason"],
            "usage": {
                "input_tokens": answer["prompt_tokens"],
                "output_tokens": answer["output_tokens"],
            },
            "timings": {
                "prompt_n": answer["prompt_tokens"],
                "prompt_ms": answer["prompt_ms"],
                "predicted_n": answer["output_tokens"],
                "predicted_ms": answer["generate_ms"],
            },
        },
        "error": None,
        "started_utc": answer["started_utc"],
        "elapsed_s": round(elapsed_ms / 1000, 3),
        "runtime": {
            "client": "App/LocalModel",
            "llama_cpp": config.LLAMA_CPP_RELEASE,
            "device": device,
            "image_ms": answer["image_ms"],
        },
    }


def placement_problems(device: str, log: str) -> list[str]:
    """How the client's log differs from all layers and the image encoder on Metal (gpu) or on
    the CPU (cpu); empty when it does not."""
    offloaded, layers, encoders = OFFLOADED.findall(log), LAYER.findall(log), ENCODER.findall(log)
    if len(offloaded) != 1 or not layers or not encoders:
        return [
            "expected one offloaded line, layer lines and an mtmd_backends line in the log, found "
            f"{len(offloaded)}, {len(layers)} and {len(encoders)}"
        ]
    n, total = (int(x) for x in offloaded[0])
    if device == "gpu":
        want_n, want_name, expected = total, "Metal (MTL<n>)", METAL.fullmatch
    else:
        want_n, want_name, expected = 0, "the CPU", "CPU".__eq__
    problems = []
    if n != want_n:
        problems.append(f"expected {want_n}/{total} layers offloaded, the log says {n}/{total}")
    if len(layers) != total:
        problems.append(f"expected {total} layer lines, found {len(layers)}")
    for what, found in (("layers", layers), ("image encoder", encoders)):
        if wrong := Counter(d for d in found if not expected(d)):
            problems.append(
                f"expected the {what} on {want_name}, found on "
                + ", ".join(f"{d} ({c})" for d, c in sorted(wrong.items()))
            )
    return problems


def same_reply(a: dict, b: dict) -> bool:
    """Equal in the reply: text bytes, stop reason and token counts."""
    ra, rb = a["response"], b["response"]
    return (
        parse.joined_text(ra["content"]).encode() == parse.joined_text(rb["content"]).encode()
        and ra["stop_reason"] == rb["stop_reason"]
        and ra["usage"]["input_tokens"] == rb["usage"]["input_tokens"]
        and ra["usage"]["output_tokens"] == rb["usage"]["output_tokens"]
    )


def write_records(
    device: str,
    images: Path,
    fixture: dict,
    prompt: bytes,
    answers: list[dict],
    out: Path,
    count: int | None = None,
) -> tuple[list[str], list[str]]:
    """Writes one record per answered call to out. Returns the summary lines and the failures: a
    prompt or an input to the model that differs from the PC's, or calls left unanswered."""
    calls = trial_calls(count)
    keys = [key for key, _, _ in calls]
    if [a["key"] for a in answers] != keys[: len(answers)]:
        raise ValueError(
            f"expected answers for the first of {keys}, got {[a['key'] for a in answers]}"
        )
    measured = prompt_of(fixture, prompt)
    out.mkdir(parents=True, exist_ok=True)
    records, statuses, differ, failures = {}, Counter(), [], []
    if len(answers) < len(calls):
        failures.append(f"answered {len(answers)} of {len(calls)} calls")
    if not answers:
        return [f"{device}: 0 of {len(calls)} calls answered"], failures
    for answer, (key, dish_id, pc_path) in zip(answers, calls[: len(answers)], strict=True):
        pc = json.loads(pc_path.read_text())
        image = checked_image(images, dish_id, pc["image_sha256"])
        record = make_record(answer, pc, image, fixture["reply_prefix"], measured, device)
        (out / f"{key}.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        records[key] = record
        statuses[parse.classify(record).status] += 1
        wrong_input = answer_checks.input_problems(fixture, answer)
        if measured != (pc["prompt_id"], pc["prompt_sha256"]):
            wrong_input.insert(0, f"prompt {measured} != the PC record's")
        problems = [
            *([] if same_reply(record, pc) else ["reply"]),
            *wrong_input,
            *answer_checks.output_problems(fixture, key, answer),
        ]
        if problems:
            differ.append(f"{key} ({'; '.join(problems)})")
        failures += [f"{key}: {p}" for p in wrong_input]
    seconds = [r["elapsed_s"] for r in records.values()]
    inputs = Counter(r["response"]["usage"]["input_tokens"] for r in records.values())
    n = len(records)
    lines = [
        f"{device}: {n} of {len(calls)} calls answered; status "
        + ", ".join(f"{s} {c}" for s, c in sorted(statuses.items())),
        f"input tokens: {', '.join(f'{t} in {c}' for t, c in sorted(inputs.items()))}",
        "equal to the PC trial record (reply bytes, stop reason, tokens; prompt, batches, prompt "
        f"token ids; output token ids of {fixture['dish_id']}): {n - len(differ)} of {n}"
        + (f"; differ: {', '.join(differ)}" if differ else ""),
    ]
    first, again = keys[0], keys[0] + config.TRIAL_REPEAT
    if again in records:
        repeat = "equal" if same_reply(records[first], records[again]) else "differ"
        lines.append(f"{first} and {again}: {repeat}")
    lines.append(f"seconds per call: mean {sum(seconds) / n:.1f}, max {max(seconds):.1f}")
    return lines, failures


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="plate_eval.smoke")
    commands = parser.add_subparsers(dest="command", required=True)
    i = commands.add_parser("images", help="the trial dishes' image URLs")
    c = commands.add_parser("calls", help="write the client's call list")
    c.add_argument("--images", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    r = commands.add_parser("records", help="the client's answers as records, with counts")
    r.add_argument("--device", choices=("cpu", "gpu"), required=True)
    r.add_argument("--images", type=Path, required=True)
    r.add_argument("--fixture", type=Path, required=True)
    r.add_argument("--prompt", type=Path, required=True)
    r.add_argument("--answers", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    for command in (i, c, r):
        command.add_argument("--count", type=int, help="the first N calls of the trial session")
    p = commands.add_parser("placement", help="exit 1 unless the run used the device it names")
    p.add_argument("--device", choices=("cpu", "gpu"), required=True)
    p.add_argument("--log", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "images":
        print("".join(f"{dish_id}\t{url}\n" for dish_id, url in image_urls(args.count)), end="")
        return 0
    if args.command == "calls":
        print(f"{write_calls(args.images, args.out, args.count)} calls written to {args.out}")
        return 0
    if args.command == "placement":
        problems = placement_problems(args.device, args.log.read_text(errors="replace"))
        for problem in problems:
            print(f"error: {args.device} run: {problem}", file=sys.stderr)
        if not problems:
            print(f"{args.device}: every layer and the image encoder where expected")
        return 1 if problems else 0
    answers = [json.loads(x) for x in args.answers.read_text().splitlines() if x.strip()]
    fixture = json.loads(args.fixture.read_text())
    lines, failures = write_records(
        args.device, args.images, fixture, args.prompt.read_bytes(), answers, args.out, args.count
    )
    print("\n".join(lines))
    for failure in failures:
        print(f"error: {args.device} run: {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
