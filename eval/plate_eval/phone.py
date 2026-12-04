"""Amendment 4: the export of the measurement build, checked on the PC and placed in eval/.

    uv run --project eval python -m plate_eval import-phone ZIP
    python3 -m plate_eval.phone check ZIP

Both make the checks of amendment 4 (Records and scoring): the manifest, each record against the
amendment and against the scorer's status and reason, and the build's run file. import-phone
then places the records unchanged in eval/trial and eval/raw and writes the cell's two run
files; check writes nothing. A failed check exits 2, says what was expected and what was seen,
and nothing is written. Only the standard library is imported: the macOS runner that checks an
export written in the simulator has Python but no uv and no SDK.

The export is one zip holding one directory, named after the cell, with:
- SHA256SUMS: "<sha256>  <path>" for every other file, as shasum writes it;
- run.jsonl: the build's run file, one JSON object per line, each with "event" and "utc";
- trial/<key>.json and raw/<dish id>.json: the records of the trial and of the run.
The import reads the directory that holds SHA256SUMS and the files it lists; every other entry
of the zip (a file not listed, another top-level entry, the __MACOSX/ and .DS_Store entries that
a share sheet or an archiver adds) is ignored and named in the import's report.
A record has the form that smoke.py writes, with "request" null, plus "status" and "reason" as
the build derived them and "device": model_identifier, ios_version, available_memory_before,
available_memory_after, footprint_before, footprint_after, thermal_state, battery_level,
charging. The events the PC reads: build (commit, run_number, run_attempt, release_zip_sha256,
llama_device_binary_sha256, client_sha256, prompt_sha256, entitlement, model_identifier,
ios_version); models (sha256 by file name, at each check of the model files); load (seconds, and
the client's log lines placement, flash_attention and graph_splits); interrupted (kind
left_foreground or process_end, phase trial or run, dish_id); stop and pause (rule: 3, 7, 8, 9
or trial_time; reading); wait (rule, seconds, reading); end (cause: complete, amendment-2 or
owner); not_run (reason). The run files keep every event as written, also those the PC does not
read: start, unload, refused (reason), record (path, sha256), confirm (rule) and battery_unknown
(reading: battery_level and charging), which the build writes before a call made while the
battery level was unknown (-1), since rule 11 does not read an unknown level. A last line of
run.jsonl without its line feed, which a process end during an append leaves, is dropped and
named in the report; the build cuts it at its next launch and appends a dropped_line event (text,
bytes)."""

import argparse
import json
import re
import sys
import zipfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from plate_eval import config, data, sampler, smoke
from plate_eval.data import sha256
from plate_eval.parse import classify

CELL = config.QWEN_PHONE_CELL
MANIFEST = "SHA256SUMS"
RUN_FILE = "run.jsonl"
MANIFEST_LINE = re.compile(r"([0-9a-f]{64}) [ *](.+)")  # shasum's text and binary forms


class Export(NamedTuple):
    files: dict[str, bytes]  # the manifest and the files it lists, by path in its directory
    records: dict[str, dict]  # trial/<key>.json and raw/<dish id>.json
    events: list[dict]  # the lines of the run file
    ignored: list[str]  # the zip's other entries, by path in the zip


def read_manifest(content: bytes) -> tuple[dict[str, str], list[str]]:
    """The SHA-256 of each path the manifest lists, and its lines of another form."""
    listed: dict[str, str] = {}
    problems = []
    for n, line in enumerate(content.decode(errors="replace").splitlines(), 1):
        match = MANIFEST_LINE.fullmatch(line)
        if match is None:
            problems.append(f"manifest: expected line {n} to read '<sha256>  <path>', saw {line!r}")
        elif match[2] in listed:
            problems.append(f"manifest: expected each path once, {match[2]} is listed twice")
        else:
            listed[match[2]] = match[1]
    return listed, problems


def read_export(path: Path) -> tuple[dict[str, bytes], list[str], list[str]]:
    """The manifest and the files it lists, by path in the directory that holds the manifest;
    the zip's other entries; and the failed checks of the manifest: a listed file missing, held
    twice or with another SHA-256."""
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        held = Counter(i.filename for i in infos)
        manifests = sorted(
            n for n in held if n.split("/")[-1] == MANIFEST and not n.startswith("__MACOSX/")
        )
        if len(manifests) != 1:
            saw = ", ".join(manifests) or "none"
            return {}, sorted(held), [f"manifest: expected one {MANIFEST} in the zip, saw {saw}"]
        root = manifests[0].removesuffix(MANIFEST)
        listed, problems = read_manifest(z.read(manifests[0]))
        wanted = {root + name: name for name in (MANIFEST, *listed)}
        files = {wanted[i.filename]: z.read(i) for i in infos if i.filename in wanted}
    problems += [
        f"manifest: expected each file once, the zip holds {n} twice"
        for n in sorted(wanted)
        if held[n] > 1
    ]
    for name, digest in listed.items():
        if name not in files:
            problems.append(f"manifest: expected {name} in the export, it is not there")
        elif (seen := sha256(files[name])) != digest:
            problems.append(f"manifest: expected {name} to have SHA-256 {digest}, saw {seen}")
    return files, sorted(set(held) - set(wanted)), problems


def expected_records() -> dict[str, tuple[str, Path]]:
    """Every record the export may hold, by its path in the export: its dish, and the record
    whose image_sha256 its image must have (amendment 4, Order, trial and interrupted calls)."""
    a3 = config.TRIAL_DIR / config.QWEN_A3_CELL.id / config.LOCAL_PROMPT
    sonnet = config.RAW_DIR.joinpath(*config.SONNET_P2)
    trial = {f"trial/{key}.json": (d, a3 / f"{d}.json") for key, d, _ in smoke.trial_calls()}
    ids = sampler.read_ids(config.SAMPLE_FILE)
    return trial | {f"raw/{d}.json": (d, sonnet / f"{d}.json") for d in ids}


def status_problems(where: str, record: dict) -> list[str]:
    """The status and reason the build wrote against those the scorer derives."""
    try:
        outcome = classify(record)
    except (KeyError, TypeError) as e:
        return [f"{where}: expected a record the scorer can read, it raised {e!r}"]
    built = (record.get("status"), record.get("reason"))
    if built == (outcome.status, outcome.reason):
        return []
    return [
        f"{where}: expected the scorer's status and reason {outcome.status!r} and "
        f"{outcome.reason!r}, the build wrote {built[0]!r} and {built[1]!r}"
    ]


def check_records(files: dict[str, bytes]) -> tuple[dict[str, dict], list[str]]:
    """Each record's dish_id, model, prompt_id, prompt_sha256 and image_sha256 against amendment
    4, and its status and reason against the scorer's."""
    expected = expected_records()
    prompt = sha256((config.PROMPTS_DIR / f"{config.LOCAL_PROMPT}.txt").read_bytes())
    records, problems = {}, []
    for name in sorted(n for n in files if n.startswith(("trial/", "raw/"))):
        where = f"record {name}"
        if name not in expected:
            problems.append(
                f"{where}: expected a call of the trial or a dish of {config.SAMPLE_FILE.name}, "
                "saw neither"
            )
            continue
        try:
            record = json.loads(files[name])
        except ValueError as e:
            problems.append(f"{where}: expected JSON, saw {e}")
            continue
        if not isinstance(record, dict):
            problems.append(f"{where}: expected a JSON object, saw {type(record).__name__}")
            continue
        dish_id, reference = expected[name]
        fields = {
            "dish_id": dish_id,
            "model": CELL.id,
            "prompt_id": config.LOCAL_PROMPT,
            "prompt_sha256": prompt,
            "image_sha256": json.loads(reference.read_text())["image_sha256"],
        }
        problems += [
            f"{where}: expected {key} {value!r}, saw {record.get(key)!r}"
            for key, value in fields.items()
            if record.get(key) != value
        ]
        problems += status_problems(where, record)
        records[name] = record
    return records, problems


def run_file_lines(content: bytes) -> tuple[list[str], bytes]:
    """The run file's lines that end with a line feed, and the bytes after the last line feed:
    a line that a process end during an append left unterminated, which is dropped."""
    end = content.rfind(b"\n") + 1
    return content[:end].decode(errors="replace").split("\n")[:-1], content[end:]


def read_events(files: dict[str, bytes]) -> tuple[list[dict], list[str]]:
    if RUN_FILE not in files:
        return [], [f"run file: expected {RUN_FILE} in the export, saw none"]
    events, problems = [], []
    for n, line in enumerate(run_file_lines(files[RUN_FILE])[0], 1):
        try:
            event = json.loads(line)
        except ValueError as e:
            problems.append(f"run file: expected line {n} to be JSON, saw {e}")
            continue
        if not isinstance(event, dict) or not isinstance(event.get("event"), str):
            problems.append(
                f"run file: expected line {n} to be an object with an event, saw {line!r}"
            )
            continue
        events.append(event)
    return events, problems


def check_run_file(events: list[dict]) -> list[str]:
    """In the build's run file: the SHA-256 of both model files, of the release zip, of the llama
    binary in the unsigned archive and of the chat prompt against amendment 4, of the client files
    against those that passed the check on the PC, and the entitlement."""
    build = {
        "release_zip_sha256": config.LLAMA_XCFRAMEWORK_SHA256,
        "llama_device_binary_sha256": config.LLAMA_DEVICE_BINARY_SHA256,
        "prompt_sha256": config.PHONE_PROMPT_SHA256,
        "client_sha256": config.PHONE_CLIENT_SHA256,
    }
    model_files = {CELL.model_file: CELL.model_sha256, CELL.mmproj_file: CELL.mmproj_sha256}
    problems = [
        f"run file: expected a {kind} event, saw none"
        for kind in ("build", "models")
        if not any(e["event"] == kind for e in events)
    ]
    for e in events:
        where = f"run file, {e['event']} event of {e.get('utc')}"
        if e["event"] == "build":
            problems += [
                f"{where}: expected {key} {value!r}, saw {e.get(key)!r}"
                for key, value in build.items()
                if e.get(key) != value
            ]
            if e.get("entitlement") is not True:
                problems.append(f"{where}: expected entitlement true, saw {e.get('entitlement')!r}")
        elif e["event"] == "models" and e.get("sha256") != model_files:
            problems.append(f"{where}: expected sha256 {model_files}, saw {e.get('sha256')!r}")
    return problems


def check(path: Path) -> tuple[Export, list[str]]:
    """The export and every failed check of amendment 4; none when it may be imported."""
    files, ignored, problems = read_export(path)
    if MANIFEST not in files:  # nothing is listed, so the export holds nothing
        return Export(files, {}, [], ignored), problems
    records, found = check_records(files)
    events, unread = read_events(files)
    export = Export(files, records, events, ignored)
    return export, problems + found + unread + check_run_file(events)


def print_checks(export: Export, problems: list[str]) -> None:
    for problem in problems:
        print(f"failed check: {problem}")
    if export.ignored:
        print(f"ignored, not listed in {MANIFEST}: {', '.join(export.ignored)}")
    if torn := run_file_lines(export.files.get(RUN_FILE, b""))[1]:
        print(
            f"dropped, the unterminated last line of {RUN_FILE}: {torn.decode(errors='replace')!r}"
        )


def run_info(export: Export, trial: bool) -> dict:
    """A run file of the cell, with what amendment 4 lists under Records and scoring; the two
    are equal but for "trial"."""
    build = next(e for e in export.events if e["event"] == "build")
    models = next(e for e in export.events if e["event"] == "models")
    readings = [build, *(r.get("device") or {} for r in export.records.values())]
    devices = {(d.get("model_identifier"), d.get("ios_version")) for d in readings}
    hashed = ("release_zip_sha256", "llama_device_binary_sha256", "prompt_sha256", "client_sha256")
    return {
        "utc": build.get("utc"),
        "trial": trial,
        "cell": CELL.id,
        "build": {key: build.get(key) for key in ("commit", "run_number", "run_attempt")},
        **{key: build[key] for key in hashed},
        "entitlement": build["entitlement"],
        "model_files": models["sha256"],
        "settings": config.PHONE_SETTINGS,
        "devices": [{"model_identifier": m, "ios_version": v} for m, v in sorted(devices, key=str)],
        "stops_and_pauses": [e for e in export.events if e["event"] in ("stop", "pause")],
        "interrupted": [e for e in export.events if e["event"] == "interrupted"],
        "sha256": data.experiment_hashes(CELL.amendment, trial),
        "manifest": export.files[MANIFEST].decode().splitlines(),
        "build_run_file": run_file_lines(export.files[RUN_FILE])[0],
    }


def placements(export: Export) -> dict[Path, bytes]:
    """What the import writes: the records unchanged, then the two run files."""
    out = {}
    for name in export.records:
        folder, file_name = name.split("/")
        root = config.TRIAL_DIR if folder == "trial" else config.RAW_DIR
        out[root / CELL.id / config.LOCAL_PROMPT / file_name] = export.files[name]
    for root in (config.TRIAL_DIR, config.RAW_DIR):
        info = run_info(export, trial=root == config.TRIAL_DIR)
        content = json.dumps(info, indent=2, sort_keys=True) + "\n"
        out[root / config.LOCAL_RUN_FILES[CELL.amendment]] = content.encode()
    return out


def import_export(path: Path) -> int:
    """Exit code: 0 imported; 2 a check failed; 1 the cell has records or run files already.
    Nothing is written unless the code is 0, and nothing is ever replaced."""
    export, problems = check(path)
    print_checks(export, problems)
    if problems:
        print(f"import refused: {len(problems)} failed checks of {path}; nothing was written")
        return config.EXIT_REFUSED
    out = placements(export)
    roots = (config.TRIAL_DIR, config.RAW_DIR)
    cell_paths = [r / p for r in roots for p in (CELL.id, config.LOCAL_RUN_FILES[CELL.amendment])]
    present = [str(p) for p in cell_paths if p.exists()]
    if present:
        print(f"not imported: {', '.join(present)} exist; the import replaces nothing")
        return 1
    for target, content in out.items():
        data.atomic_write(target, content)
    build = next(e for e in export.events if e["event"] == "build")
    trial = sum(name.startswith("trial/") for name in export.records)
    print(
        f"imported {trial} trial records and {len(export.records) - trial} run records of "
        f"{CELL.id}, and its two run files; build commit {build.get('commit')}, run "
        f"{build.get('run_number')} attempt {build.get('run_attempt')}"
    )
    other = sorted(set(export.files) - set(export.records) - {MANIFEST, RUN_FILE})
    if other:
        print(f"not placed, neither a record nor the run file: {', '.join(other)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="plate_eval.phone")
    commands = parser.add_subparsers(dest="command", required=True)
    check_command = commands.add_parser("check", help="make the import's checks, write nothing")
    check_command.add_argument("zip", type=Path, help="the export of the measurement build")
    args = parser.parse_args(argv)
    export, problems = check(args.zip)
    print_checks(export, problems)
    print(f"{args.zip}: {len(problems)} failed checks" if problems else f"{args.zip}: passed")
    return config.EXIT_REFUSED if problems else 0


if __name__ == "__main__":
    sys.exit(main())
