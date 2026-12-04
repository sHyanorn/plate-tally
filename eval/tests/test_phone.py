"""Amendment 4: the cell qwen3.5-4b-q4_k_m-phone and the import of the phone's export. No phone
record exists, so the tests use the recorded replies of qwen3.5-4b-q4_k_m-a3: the fixture in
fixtures/phone is made of 13 of them, with invented device readings."""

import json
import re
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from plate_eval import cli, config, data, phone, smoke
from plate_eval.data import sha256
from plate_eval.parse import classify

PHONE, A3, SONNET = config.QWEN_PHONE_CELL.id, config.QWEN_A3_CELL.id, config.SONNET_P2[0]
# Read before a fixture repoints the paths.
AMENDMENT_4 = " ".join(
    data.amendment_text(config.AMENDMENT_HEADINGS["amendment-4"]).decode().split()
)
A3_PATHS = sorted((config.RAW_DIR / A3 / "p2").glob("*.json")) + sorted(
    (config.TRIAL_DIR / A3 / "p2").glob("*.json")
)
LOCAL_MODEL = config.REPO_DIR / "App" / "LocalModel"


def stated(pattern: str) -> tuple[str, ...]:
    """The SHA-256 values that amendment 4 states where the pattern places HASH."""
    found = re.findall(pattern.replace("HASH", "`([0-9a-f]{64})`"), AMENDMENT_4)
    assert len(found) == 1, f"expected one match of {pattern!r} in amendment 4, found {found}"
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def test_the_phone_cell_is_the_cell_of_amendment_4() -> None:
    cell, qwen = config.QWEN_PHONE_CELL, config.QWEN_CELL
    assert f"One cell is added: `{cell.id}`." in AMENDMENT_4
    assert (cell.amendment, cell.extra_args) == ("amendment-4", ())
    assert (cell.model_file, cell.mmproj_file) == (qwen.model_file, qwen.mmproj_file)
    for name, digest in (
        (cell.model_file, cell.model_sha256),
        (cell.mmproj_file, cell.mmproj_sha256),
    ):
        assert stated(f"`{re.escape(name)}`, [\\d,]+ bytes, SHA-256 HASH") == (digest,)
    assert cell.id not in config.LOCAL_IDS  # run-local never calls it
    assert config.PRICES[cell.id] == (0.0, 0.0)
    assert config.LOCAL_RUN_FILES[cell.amendment] == "run-local-amendment-4.json"


def test_the_build_constants_are_those_of_amendment_4_and_of_the_files() -> None:
    client = (
        LOCAL_MODEL / "Sources" / "LocalModel" / "local_model.c",
        LOCAL_MODEL / "Sources" / "LocalModel" / "include" / "local_model.h",
    )
    assert stated("at commit `cb618dc` SHA-256 HASH and HASH") == tuple(
        config.PHONE_CLIENT_SHA256[p.name] for p in client
    )
    assert {p.name: sha256(p.read_bytes()) for p in client} == config.PHONE_CLIENT_SHA256
    assert stated("476 bytes, SHA-256 HASH") == (config.PHONE_PROMPT_SHA256,)
    prompt = (LOCAL_MODEL / "Fixtures" / "prompt.txt").read_bytes()
    assert (len(prompt), sha256(prompt)) == (476, config.PHONE_PROMPT_SHA256)
    assert stated("the zip: [\\d,]+ bytes, SHA-256 HASH") == (config.LLAMA_XCFRAMEWORK_SHA256,)
    assert stated("is [\\d,]+ bytes with SHA-256 HASH") == (config.LLAMA_DEVICE_BINARY_SHA256,)


def test_the_run_file_hashes_amendments_1_to_4_and_leaves_the_earlier_ones_as_recorded() -> None:
    recorded = json.loads((config.RAW_DIR / "run-local-amendment-3.json").read_text())["sha256"]
    for trial in (True, False):
        hashes = data.experiment_hashes("amendment-4", trial)
        assert hashes == recorded | {
            "evaluation-amendments.md#amendment-4": sha256(
                data.amendment_text(config.AMENDMENT_HEADINGS["amendment-4"])
            )
        }


def test_the_phone_cell_derives_each_status_as_the_cell_of_amendment_3() -> None:
    # The build applies the step to its cell; without the registration the scorer would not, and
    # 310 of these replies would be invalid on the PC and ok on the phone.
    assert len(A3_PATHS) == 311
    removed = 0
    for path in A3_PATHS:
        record = json.loads(path.read_text())
        a3 = classify(record)
        record["model"] = record["response"]["model"] = PHONE
        assert classify(record) == a3, path.name
        removed += a3.block_removed
    assert removed == 310
    record["model"] = record["response"]["model"] = config.QWEN_CELL.id
    assert classify(record).reason == "not_json"


def test_the_settings_of_the_run_files_are_those_of_amendment_4() -> None:
    s = config.PHONE_SETTINGS
    rows = [
        f"| Context | {s['context_tokens']:,} tokens, one sequence |",
        f"| Batches | `n_batch` {s['n_batch']:,}, `n_ubatch` {s['n_ubatch']}, one output per "
        f"batch (`n_outputs_max` {s['n_outputs_max']}) |",
        f"| CPU threads | {s['cpu_threads']}, for the work that runs on the CPU |",
        f"| Placement | every layer of the model (`n_gpu_layers` {s['n_gpu_layers']}) and the "
        "image encoder on the GPU",
        f"| Flash attention | {s['flash_attention']}; the value it resolves to is recorded |",
        f"| K and V cache | {s['kv_cache'].upper()} |",
        f"| Model file | {s['model_file']} |",
        f"| Warmup | {s['warmup']} |",
        f"(`batch_pos_max` {json.dumps(s['batch_pos_max'])} in",
        f"`temperature` {s['temperature']} and `top_k` {s['top_k']}: greedy |",
        f"| Output | at most {s['max_tokens']} tokens.",
    ]
    assert [row for row in rows if row not in AMENDMENT_4] == []
    assert (s["sequences"], s["image_encoder"]) == (1, "gpu")
    assert len(s) == 16


# The import of the export (amendment 4, Records and scoring).

FIXTURE = Path(__file__).parent / "fixtures" / "phone"
EXPORT = FIXTURE / "export" / PHONE
PREFIX = "<think>\n\n</think>\n\n"
TRIAL_1, RUN_1, RUN_2 = (
    "trial/dish_1556575327.json",
    "raw/dish_1557861216.json",
    "raw/dish_1557862345.json",
)
OTHER_SHA256 = "0" * 64
Files = dict[str, bytes]


def export_files() -> Files:
    """The fixture's export: its files by path in its directory."""
    paths = (p for p in sorted(EXPORT.rglob("*")) if p.is_file())
    return {p.relative_to(EXPORT).as_posix(): p.read_bytes() for p in paths}


def with_manifest(files: Files) -> Files:
    """The files with SHA256SUMS written afresh for every other file."""
    body = {n: c for n, c in files.items() if n != phone.MANIFEST}
    lines = "".join(f"{sha256(c)}  {n}\n" for n, c in sorted(body.items()))
    return body | {phone.MANIFEST: lines.encode()}


def write_zip(path: Path, files: Files) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name, content in files.items():
            z.writestr(f"{PHONE}/{name}", content)
    return path


def dumps(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def a3_record(name: str) -> dict:
    """The record of qwen3.5-4b-q4_k_m-a3 for the same path in an export."""
    folder, file_name = name.split("/")
    root = config.TRIAL_DIR if folder == "trial" else config.RAW_DIR
    return json.loads((root / A3 / "p2" / file_name).read_text())


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def eval_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """eval/trial and eval/raw in tmp_path, with the records whose images the import compares."""
    for name, model in (("TRIAL_DIR", A3), ("RAW_DIR", SONNET)):
        root = tmp_path / name.removesuffix("_DIR").lower()
        shutil.copytree(getattr(config, name) / model, root / model)
        monkeypatch.setattr(config, name, root)
    return tmp_path


def test_the_fixture_is_made_of_recorded_replies() -> None:
    files = export_files()
    assert with_manifest(files) == files
    inputs = json.loads((FIXTURE / "inputs.json").read_text())
    assert inputs["reply_prefix"] == PREFIX
    names = [c["path"] for c in inputs["calls"]]
    assert sorted(names) == sorted(n for n in files if n.startswith(("trial/", "raw/")))
    assert len(names) == 13 and sum(n.startswith("trial/") for n in names) == 11
    for call in inputs["calls"]:
        record, a3 = json.loads(files[call["path"]]), a3_record(call["path"])
        assert smoke.same_reply(record, a3)
        assert record["response"]["content"] == [{"type": "text", "text": PREFIX + call["text"]}]
        for key in ("dish_id", "image_sha256", "started_utc", "elapsed_s"):
            assert record[key] == a3[key] == call[key]
        assert record["prompt_sha256"] == a3["prompt_sha256"]
        assert (record["model"], record["response"]["model"]) == (PHONE, PHONE)
        assert (record["request"], record["error"]) == (None, None)
        assert record["device"] == call["device"]
        outcome = classify(record)
        assert (record["status"], record["reason"]) == (outcome.status, outcome.reason)


def test_check_passes_on_the_fixture_with_the_standard_library_only(tmp_path: Path) -> None:
    # The macOS runner checks an export written in the simulator; it has neither SDK nor numpy.
    path = write_zip(tmp_path / "export.zip", export_files())
    block = "import sys; sys.modules['anthropic'] = sys.modules['numpy'] = None"
    check = f"from plate_eval import phone; sys.exit(phone.main(['check', {str(path)!r}]))"
    done = subprocess.run(
        [sys.executable, "-c", f"{block}; {check}"],
        cwd=config.EVAL_DIR,
        capture_output=True,
        text=True,
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, f"{path}: passed\n", "")


def test_the_import_places_the_records_unchanged_and_writes_the_two_run_files(
    eval_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = export_files()
    path = write_zip(tmp_path / "export.zip", files)
    assert cli.main(["import-phone", str(path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("imported 11 trial records and 2 run records of " + PHONE)
    assert "not placed" not in out
    for name, content in files.items():
        if name.startswith(("trial/", "raw/")):
            folder, file_name = name.split("/")
            root = config.TRIAL_DIR if folder == "trial" else config.RAW_DIR
            assert (root / PHONE / "p2" / file_name).read_bytes() == content
    trial, run = (
        json.loads((root / "run-local-amendment-4.json").read_text())
        for root in (config.TRIAL_DIR, config.RAW_DIR)
    )
    assert (trial.pop("trial"), run.pop("trial")) == (True, False)
    assert trial == run
    events = [json.loads(line) for line in files[phone.RUN_FILE].decode().splitlines()]
    build = events[0]
    cell = config.QWEN_PHONE_CELL
    assert run == {
        "utc": build["utc"],
        "cell": PHONE,
        "build": {"commit": build["commit"], "run_number": 1, "run_attempt": 1},
        "release_zip_sha256": config.LLAMA_XCFRAMEWORK_SHA256,
        "llama_device_binary_sha256": config.LLAMA_DEVICE_BINARY_SHA256,
        "prompt_sha256": config.PHONE_PROMPT_SHA256,
        "client_sha256": config.PHONE_CLIENT_SHA256,
        "entitlement": True,
        "model_files": {cell.model_file: cell.model_sha256, cell.mmproj_file: cell.mmproj_sha256},
        "settings": config.PHONE_SETTINGS,
        "devices": [{"model_identifier": "iPhone0,0", "ios_version": "0.0"}],
        "stops_and_pauses": [e for e in events if e["event"] == "stop"],
        "interrupted": [e for e in events if e["event"] == "interrupted"],
        "sha256": data.experiment_hashes("amendment-4", trial=False),
        "manifest": files[phone.MANIFEST].decode().splitlines(),
        "build_run_file": files[phone.RUN_FILE].decode().splitlines(),
    }
    assert len(run["stops_and_pauses"]) == len(run["interrupted"]) == 1
    before = tree(eval_copy)
    assert phone.import_export(path) == 1  # a record or run file is never replaced
    assert "not imported: " in capsys.readouterr().out
    assert tree(eval_copy) == before


@pytest.mark.parametrize(
    ("status", "change"),
    [
        (
            ("error", "LocalModelError"),
            {"response": None, "error": {"type": "LocalModelError", "message": "lm_run: failed"}},
        ),
        (("invalid", "max_tokens"), {}),
    ],
)
def test_a_record_not_ok_passes_when_the_build_derived_the_scorers_status(
    status: tuple[str, str], change: dict, eval_copy: Path, tmp_path: Path
) -> None:
    files = export_files()
    record = json.loads(files[RUN_1]) | change | {"status": status[0], "reason": status[1]}
    if record["response"] is not None:
        record["response"]["stop_reason"] = "max_tokens"
    path = write_zip(tmp_path / "export.zip", with_manifest(files | {RUN_1: dumps(record)}))
    _, problems = phone.check(path)
    assert problems == []


def edit_record(name: str, edit: Callable[[dict], object]) -> Callable[[Files], Files]:
    def apply(files: Files) -> Files:
        record = json.loads(files[name])
        edit(record)
        return with_manifest(files | {name: dumps(record)})

    return apply


def edit_events(edit: Callable[[list[dict]], list[dict]]) -> Callable[[Files], Files]:
    def apply(files: Files) -> Files:
        events = [json.loads(line) for line in files[phone.RUN_FILE].decode().splitlines()]
        lines = "".join(json.dumps(e, sort_keys=True) + "\n" for e in edit(events))
        return with_manifest(files | {phone.RUN_FILE: lines.encode()})

    return apply


def set_last(kind: str, **fields: object) -> Callable[[Files], Files]:
    """Changes the last event of the kind."""

    def edit(events: list[dict]) -> list[dict]:
        last = max(i for i, e in enumerate(events) if e["event"] == kind)
        return [e | fields if i == last else e for i, e in enumerate(events)]

    return edit_events(edit)


def without(*names: str, manifest: bool = True) -> Callable[[Files], Files]:
    def apply(files: Files) -> Files:
        kept = {n: c for n, c in files.items() if n not in names}
        return with_manifest(kept) if manifest else kept

    return apply


def renamed(old: str, new: str) -> Callable[[Files], Files]:
    return lambda files: with_manifest(without(old)(files) | {new: files[old]})


def relabelled(record: dict) -> None:
    record["model"] = record["response"]["model"] = A3


M = phone.MANIFEST
BUILD = "run file, build event of 2026-12-03T09:09:11+00:00: "
# Each failed check, the line it prints first, and how many checks fail.
BROKEN = [
    (
        "a changed byte",
        lambda f: f | {TRIAL_1: f[TRIAL_1].replace(b'"elapsed_s": ', b'"elapsed_s":  ')},
        f"manifest: expected {TRIAL_1} to have SHA-256 ",
        1,
    ),
    (
        "a file not listed",
        lambda f: f | {"notes.txt": b"x"},
        "manifest: expected the SHA-256 of every file, it has none for notes.txt",
        1,
    ),
    (
        "a listed file missing",
        without(RUN_2, manifest=False),
        f"manifest: expected {RUN_2} in the export, it is not there",
        1,
    ),
    (
        "a line of another form",
        lambda f: f | {M: f[M] + b"no hash here\n"},
        "manifest: expected line 15 to read '<sha256>  <path>', saw 'no hash here'",
        1,
    ),
    ("no manifest", without(M, manifest=False), f"manifest: expected {M} in the export", 1),
    (
        "dish_id",
        edit_record(RUN_1, lambda r: r.update(dish_id="dish_1557862345")),
        f"record {RUN_1}: expected dish_id 'dish_1557861216', saw 'dish_1557862345'",
        1,
    ),
    (
        "a dish outside the trial and the sample",
        renamed(RUN_1, "raw/dish_1556575327.json"),
        "record raw/dish_1556575327.json: expected a call of the trial or a dish of "
        "sample_ids.txt, saw neither",
        1,
    ),
    (
        "model",
        edit_record(RUN_1, relabelled),
        f"record {RUN_1}: expected model '{PHONE}', saw '{A3}'",
        1,
    ),
    (
        "prompt_id",  # P1's rules then make the reply wrong_keys, so the status differs too
        edit_record(RUN_1, lambda r: r.update(prompt_id="p1")),
        f"record {RUN_1}: expected prompt_id 'p2', saw 'p1'",
        2,
    ),
    (
        "prompt_sha256",
        edit_record(RUN_1, lambda r: r.update(prompt_sha256=OTHER_SHA256)),
        f"record {RUN_1}: expected prompt_sha256 '",
        1,
    ),
    (
        "image_sha256 of a trial dish",
        edit_record(TRIAL_1, lambda r: r.update(image_sha256=OTHER_SHA256)),
        f"record {TRIAL_1}: expected image_sha256 '",
        1,
    ),
    (
        "image_sha256 of a sample dish",
        edit_record(RUN_1, lambda r: r.update(image_sha256=OTHER_SHA256)),
        f"record {RUN_1}: expected image_sha256 '",
        1,
    ),
    (
        "status",
        edit_record(RUN_1, lambda r: r.update(status="invalid", reason="not_json")),
        f"record {RUN_1}: expected the scorer's status and reason 'ok' and '', the build "
        "wrote 'invalid' and 'not_json'",
        1,
    ),
    (
        "reason",
        edit_record(RUN_1, lambda r: r.update(reason="block_removed")),
        f"record {RUN_1}: expected the scorer's status and reason 'ok' and '', the build "
        "wrote 'ok' and 'block_removed'",
        1,
    ),
    (
        "a record that is not JSON",
        lambda f: with_manifest(f | {RUN_1: b"{"}),
        f"record {RUN_1}: expected JSON, saw ",
        1,
    ),
    (
        "a model file",
        set_last(
            "models",
            sha256={
                config.QWEN_CELL.model_file: OTHER_SHA256,
                config.QWEN_CELL.mmproj_file: config.QWEN_CELL.mmproj_sha256,
            },
        ),
        "run file, models event of 2026-12-03T09:24:19+00:00: expected sha256 ",
        1,
    ),
    (
        "the release zip",
        set_last("build", release_zip_sha256=OTHER_SHA256),
        f"{BUILD}expected release_zip_sha256 '{config.LLAMA_XCFRAMEWORK_SHA256}', "
        f"saw '{OTHER_SHA256}'",
        1,
    ),
    (
        "the device binary",
        set_last("build", llama_device_binary_sha256=OTHER_SHA256),
        f"{BUILD}expected llama_device_binary_sha256 ",
        1,
    ),
    (
        "the chat prompt",
        set_last("build", prompt_sha256=OTHER_SHA256),
        f"{BUILD}expected prompt_sha256 '{config.PHONE_PROMPT_SHA256}'",
        1,
    ),
    (
        "a client file",
        set_last(
            "build", client_sha256=config.PHONE_CLIENT_SHA256 | {"local_model.h": OTHER_SHA256}
        ),
        f"{BUILD}expected client_sha256 ",
        1,
    ),
    (
        "the entitlement",
        set_last("build", entitlement=False),
        f"{BUILD}expected entitlement true, saw False",
        1,
    ),
    (
        "no build event",
        edit_events(lambda events: [e for e in events if e["event"] != "build"]),
        "run file: expected a build event, saw none",
        1,
    ),
    (
        "no models event",
        edit_events(lambda events: [e for e in events if e["event"] != "models"]),
        "run file: expected a models event, saw none",
        1,
    ),
    (
        "a run file line that is not JSON",
        lambda f: with_manifest(f | {phone.RUN_FILE: f[phone.RUN_FILE] + b"{\n"}),
        "run file: expected line 25 to be JSON, saw ",
        1,
    ),
    (
        "no run file",  # nor its build and models events
        without(phone.RUN_FILE),
        "run file: expected run.jsonl in the export, saw none",
        3,
    ),
]


@pytest.mark.parametrize(
    ("change", "first", "count"), [pytest.param(*case[1:], id=case[0]) for case in BROKEN]
)
def test_each_failed_check_refuses_the_import_and_nothing_is_written(
    change: Callable[[Files], Files],
    first: str,
    count: int,
    eval_copy: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = write_zip(tmp_path / "export.zip", change(export_files()))
    before = tree(eval_copy)
    assert phone.import_export(path) == config.EXIT_REFUSED
    out = capsys.readouterr().out.splitlines()
    failed = [line.removeprefix("failed check: ") for line in out if line.startswith("failed")]
    assert failed[0].startswith(first) and len(failed) == count, failed
    assert out[-1].startswith(f"import refused: {count} failed checks of ")
    assert tree(eval_copy) == before
    assert phone.main(["check", str(path)]) == config.EXIT_REFUSED
    assert capsys.readouterr().out.endswith(f"{path}: {count} failed checks\n")


def test_a_zip_of_two_directories_or_with_a_file_twice_is_refused(
    eval_copy: Path, tmp_path: Path
) -> None:
    files = export_files()
    two = write_zip(tmp_path / "two.zip", files)
    with zipfile.ZipFile(two, "a") as z:
        z.writestr(f"other/{phone.RUN_FILE}", files[phone.RUN_FILE])
    _, problems = phone.check(two)
    assert problems[0] == (
        f"manifest: expected one directory holding every file, the zip has ['other', '{PHONE}']"
    )
    twice = write_zip(tmp_path / "twice.zip", files)
    with zipfile.ZipFile(twice, "a") as z, pytest.warns(UserWarning, match="Duplicate name"):
        z.writestr(f"{PHONE}/{RUN_1}", files[RUN_1])
    _, problems = phone.check(twice)
    assert problems == [f"manifest: expected each file once, the zip holds {PHONE}/{RUN_1} twice"]


def test_a_listed_file_that_is_neither_a_record_nor_the_run_file_is_named_and_not_placed(
    eval_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_zip(tmp_path / "export.zip", with_manifest(export_files() | {"notes.txt": b"x"}))
    assert phone.import_export(path) == 0
    assert capsys.readouterr().out.endswith(
        "\nnot placed, neither a record nor the run file: notes.txt\n"
    )
    assert not list(tmp_path.rglob("notes.txt"))
