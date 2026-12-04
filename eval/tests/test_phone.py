"""Amendment 4: the cell qwen3.5-4b-q4_k_m-phone. No phone record exists, so the tests use the
recorded replies of qwen3.5-4b-q4_k_m-a3."""

import json
import re

from plate_eval import config, data
from plate_eval.data import sha256
from plate_eval.parse import classify

PHONE, A3 = config.QWEN_PHONE_CELL.id, config.QWEN_A3_CELL.id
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
