"""Amendment 1: the local cells, their trial, rules 4 and 5, the bar. No server, no model file,
no network: a fake client answers and a fake server only records that it was started."""

import dataclasses
import io
import json
import subprocess
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import anthropic
import pytest
from anthropic.types import Message
from fakes import FakeClient, connection_error, http_error, message, png, reply_for

from plate_eval import cli, config, data, local, runner, scorer
from plate_eval.data import sha256
from plate_eval.parse import classify

AMENDMENTS = config.AMENDMENTS_FILE.read_text()  # read before a fixture repoints the paths
SONNET = "claude-sonnet-5-5"
GEMMA, QWEN = config.LOCAL_IDS
P2 = runner.load_prompts()["p2"]
IMAGE = png(tag="x")
GIB = 2**30
PEAK = 123 * 2**20
# What llama-server --version of the registered build printed on the owner's PC.
VERSION = (
    "version: 1.1.0-dev (build 12927, commit 765002119)\nbuilt with GNU 11.4.0 for Linux x86_64"
)


def plenty() -> int:
    return 8 * GIB


def local_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ids: list[str], sonnet_records: bool = True
) -> Path:
    """After the workspace fixture: small model files with matching hashes, the bucket serving
    every dish's PNG, and, unless a registered run made them, Sonnet P2 records that saw the
    cached images. Returns the models directory."""
    monkeypatch.setattr(config, "TRIAL_DIR", tmp_path / "trial")
    amendments = tmp_path / "evaluation-amendments.md"
    amendments.write_text(
        "# Amendments\n\n## Amendment 1: the local cells\n\nText one.\n\n"
        "## Amendment 2: the early end\n\nText two.\n"
    )
    monkeypatch.setattr(config, "AMENDMENTS_FILE", amendments)
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2]))
    models = tmp_path / "models"
    models.mkdir()
    cells = []
    for cell in config.LOCAL_CELLS:
        text, image = cell.id.encode(), b"mmproj " + cell.id.encode()
        (models / cell.model_file).write_bytes(text)
        (models / cell.mmproj_file).write_bytes(image)
        cells.append(
            dataclasses.replace(cell, model_sha256=sha256(text), mmproj_sha256=sha256(image))
        )
    monkeypatch.setattr(config, "LOCAL_CELLS", tuple(cells))
    if sonnet_records:
        for dish_id in ids:
            record = runner.new_record(SONNET, P2, dish_id)
            record["image_sha256"] = sha256(png(tag=dish_id))
            data.atomic_write(runner.raw_path(SONNET, "p2", dish_id), json.dumps(record).encode())
    return models


def fake_serve(started: list[str]) -> local.Serve:
    @contextmanager
    def serve(cell: config.LocalCell) -> Iterator[local.Server]:
        started.append(cell.id)
        yield local.Server(lambda: None, lambda: PEAK)

    return serve


def run(
    models: Path,
    client: FakeClient,
    *,
    trial: bool = False,
    ack_halt: bool = False,
    mem: Callable[[], int] = plenty,
    started: list[str] | None = None,
    serve: local.Serve | None = None,
    version: str = VERSION,
) -> int:
    return local.run_local(
        client,
        serve or fake_serve([] if started is None else started),
        models,
        trial=trial,
        ack_halt=ack_halt,
        version=version,
        sleep=lambda s: None,
        mem_available=mem,
    )


class FakeProcess:
    """Stands in for the Popen of llama-server: it runs until it is given an exit code."""

    pid = 0
    returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def wait(self, timeout: float | None = None) -> int | None:
        return self.returncode

    def kill(self) -> None:
        self.returncode = -9


def fake_urlopen(loading: int, asked: list[str]) -> Callable[..., io.BytesIO]:
    """llama-server's answers: /health answers 503 to its first `loading` requests, then 200.
    /v1/models always lists the alias, as some builds do while the model loads."""

    def urlopen(url: str, timeout: float) -> io.BytesIO:
        path = url.removeprefix(config.LOCAL_BASE_URL)
        asked.append(path)
        if path == "/health" and asked.count(path) <= loading:
            raise http_error(503)
        body = {"status": "ok"} if path == "/health" else {"data": [{"id": GEMMA}]}
        return io.BytesIO(json.dumps(body).encode())

    return urlopen


def test_the_code_matches_the_registered_amendment() -> None:
    text = " ".join(AMENDMENTS.split())
    assert " ".join(config.SERVER_ARGS) in text
    assert "only, `--image-min-tokens 280`" in text
    for cell in config.LOCAL_CELLS:
        for value in (cell.model_file, cell.model_sha256, cell.mmproj_file, cell.mmproj_sha256):
            assert value in text
        assert f"`{cell.id}`" in text
    assert local.trial_ids() == [
        "dish_1556575327",
        "dish_1557936555",
        "dish_1557936599",
        "dish_1557937157",
        "dish_1557937335",
        "dish_1557937715",
        "dish_1557937758",
        "dish_1558030383",
        "dish_1558031133",
        "dish_1558031302",
    ]
    assert all(f"`{dish_id}`" in text for dish_id in local.trial_ids())
    assert config.TIME_LIMIT_S == 43_200 and "43,200 seconds" in text
    assert config.MEM_FLOOR_BYTES == 3_221_225_472 and "3,221,225,472 bytes" in text
    assert config.BAR_MARGIN_KCAL == 30 and "margin M = 30 kcal" in text
    assert config.BAR_MAX_NOT_OK == 15 and "at most 15 of the 300 calls not `ok`" in text
    assert f"llama.cpp release {config.LLAMA_CPP_RELEASE}" in text
    assert f"commit `{config.LLAMA_CPP_COMMIT}`" in text
    assert all(heading in text for heading in config.AMENDMENT_HEADINGS.values())
    assert config.BAR_MAX_NOT_OK == 15
    assert "When a record makes K greater than 15, the cell ends at once" in text
    assert "6. Ended cell:" in text
    assert config.LOCAL_TIMEOUT_S == 600 and "a request timeout of 600 seconds" in text


def test_server_command_line_of_each_cell() -> None:
    gemma, qwen = config.LOCAL_CELLS
    models = Path("models")
    assert local.server_args(qwen, models) == [
        "--model",
        str(models / qwen.model_file),
        "--mmproj",
        str(models / qwen.mmproj_file),
        "--alias",
        QWEN,
        *config.SERVER_ARGS,
    ]
    assert local.server_args(gemma, models)[-2:] == ["--image-min-tokens", "280"]


def test_a_local_request_is_greedy_and_sends_no_thinking() -> None:
    client = FakeClient()
    record = runner.make_record(client, QWEN, P2, "dish_000", IMAGE, lambda s: None)
    (request,) = client.calls
    assert set(request) == {"model", "max_tokens", "extra_body", "messages"}
    assert request["model"] == QWEN
    assert request["max_tokens"] == 600
    assert request["extra_body"] == {"temperature": 0, "top_k": 1}
    assert record["request"]["extra_body"] == {"temperature": 0, "top_k": 1}
    assert classify(record).status == "ok"


def test_a_reply_under_another_alias_is_substituted() -> None:
    client = FakeClient(lambda kw: message('{"items": []}', model="another-model"))
    record = runner.make_record(client, GEMMA, P2, "dish_000", IMAGE, lambda s: None)
    assert classify(record).status == "substituted"


def test_the_server_is_ready_once_health_answers_not_when_it_lists_the_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen(3, asked))
    sleeps: list[float] = []
    local.wait_until_serving(FakeProcess(), GEMMA, sleeps.append)
    assert sleeps == [1, 1, 1]
    assert asked == ["/health"] * 4 + ["/v1/models"]


def test_llama_server_starts_the_cell_and_passes_on_the_exit_of_its_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen(0, []))
    process, commands = FakeProcess(), []

    def popen(command: list[str], **kwargs: object) -> FakeProcess:
        commands.append(command)
        return process

    monkeypatch.setattr(subprocess, "Popen", popen)
    gemma = config.LOCAL_CELLS[0]
    with local.llama_server(Path("bin"), Path("models"), gemma) as server:
        assert server.poll() is None
        process.returncode = 137  # killed, as the kernel does when memory runs out
        assert server.poll() == 137
    assert commands == [["bin", *local.server_args(gemma, Path("models"))]]


def test_a_server_that_exits_mid_cell_ends_the_run_before_the_next_call(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    client = FakeClient()

    @contextmanager
    def serve(cell: config.LocalCell) -> Iterator[local.Server]:
        # The server exits after its third call.
        yield local.Server(lambda: 137 if len(client.calls) >= 3 else None, lambda: PEAK)

    with pytest.raises(RuntimeError, match="exited with code 137 before the call of"):
        run(models, client, trial=True, serve=serve)
    assert len(client.calls) == 3
    assert len(list((config.TRIAL_DIR / GEMMA / "p2").iterdir())) == 3
    lines = (config.TRIAL_DIR / config.SESSIONS_FILE_NAME).read_text().splitlines()
    (session,) = [json.loads(line) for line in lines]
    assert (session["calls"], session["peak_rss_bytes"]) == (3, PEAK)


def test_the_trial_report_counts_tokens_and_compares_replies_only_where_there_is_a_reply(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))

    def answer(kwargs: dict) -> Message:
        # The first cell gets no reply to the first trial dish, in either of its two calls.
        if len(client.calls) in (1, 11):
            raise connection_error()
        return reply_for(kwargs)

    client = FakeClient(answer)
    assert run(models, client, trial=True) == 0
    out = capsys.readouterr().out
    assert "repeated dish replies equal: n/a" in out
    assert "repeated dish replies equal: yes" in out
    assert out.count("input tokens mean 500.0 max 500") == 2


def test_the_trial_comes_first_then_the_run(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    models = local_setup(tmp_path, monkeypatch, ids)
    client = FakeClient()
    assert run(models, client) == config.EXIT_REFUSED
    assert client.calls == []

    started: list[str] = []
    assert run(models, client, trial=True, started=started) == 0
    assert started == [GEMMA, QWEN]
    assert len(client.calls) == 22
    first = local.trial_ids()[0]
    for cell_id in config.LOCAL_IDS:
        files = {p.name for p in (config.TRIAL_DIR / cell_id / "p2").iterdir()}
        assert files == {f"{d}.json" for d in local.trial_ids()} | {f"{first}-2.json"}
    out = capsys.readouterr().out
    assert out.count("repeated dish replies equal: yes") == 2
    assert out.count(f"peak resident memory {PEAK} bytes") == 2
    info = json.loads((config.TRIAL_DIR / config.LOCAL_RUN_FILE_NAME).read_text())
    assert info["trial"] is True and info["request"] == {"max_tokens": 600, **config.LOCAL_SAMPLING}

    assert run(models, client) == 0
    assert len(client.calls) == 22 + 2 * len(ids)
    for cell_id in config.LOCAL_IDS:
        for dish_id in ids:
            record = json.loads(runner.raw_path(cell_id, "p2", dish_id).read_text())
            assert classify(record).status == "ok"
    assert run(models, client) == 0  # a recorded call is never repeated
    assert len(client.calls) == 22 + 2 * len(ids)


def test_a_model_file_with_other_bytes_is_refused(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    (models / config.LOCAL_CELLS[1].mmproj_file).write_bytes(b"other bytes")
    started: list[str] = []
    client = FakeClient()
    assert run(models, client, trial=True, started=started) == config.EXIT_REFUSED
    assert started == []
    assert client.calls == []


def gone(url: str) -> bytes:
    """The bucket no longer has the file."""
    raise http_error(404)


def test_a_server_of_another_build_is_refused(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    started: list[str] = []
    client = FakeClient()
    other = "version: 1.1.0-dev (build 12926, commit 1a2b3c4d5)"
    assert run(models, client, trial=True, started=started, version=other) == config.EXIT_REFUSED
    assert started == []
    assert client.calls == []


@pytest.mark.parametrize(
    ("spoil", "shown"),
    [("other bytes", "1 differ"), ("no record", "1 have none"), ("no image", "1 cannot be used")],
)
def test_a_sample_image_unlike_the_one_sonnet_saw_refuses_the_run(
    spoil: str,
    shown: str,
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    models = local_setup(tmp_path, monkeypatch, ids)
    client = FakeClient()
    assert run(models, client, trial=True) == 0
    path = runner.raw_path(SONNET, "p2", ids[7])
    if spoil == "other bytes":
        record = json.loads(path.read_text())
        record["image_sha256"] = "0" * 64
        path.write_text(json.dumps(record))
    elif spoil == "no record":
        path.unlink()
    else:  # the image is not cached and the bucket no longer has it
        (config.CACHE_DIR / data.image_cache_name(ids[7])).unlink()
        monkeypatch.setattr(data, "http_get", gone)
    assert run(models, client) == config.EXIT_REFUSED
    assert len(client.calls) == 22
    assert f"{shown}: {ids[7]}" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("change", "code", "calls"),
    [
        ("amendment 3 appended", 0, 22),
        ("amendment 1 edited", config.EXIT_REFUSED, 5),
        ("amendment 2 edited", 0, 22),  # the trial's run file holds amendment 1 only
        ("sampling", config.EXIT_REFUSED, 5),
        ("server flags", config.EXIT_REFUSED, 5),
    ],
)
def test_a_restart_continues_only_the_same_experiment(
    change: str,
    code: int,
    calls: int,
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    readings = iter([8 * GIB] * 5 + [GIB])  # the trial stops after 5 calls
    client = FakeClient()
    assert run(models, client, trial=True, mem=lambda: next(readings)) == config.EXIT_STOP
    amendments = config.AMENDMENTS_FILE.read_text()
    if change == "amendment 3 appended":
        config.AMENDMENTS_FILE.write_text(amendments + "\n## Amendment 3: later\n\nText three.\n")
    elif change == "amendment 1 edited":
        config.AMENDMENTS_FILE.write_text(amendments.replace("Text one.", "Other text."))
    elif change == "amendment 2 edited":
        config.AMENDMENTS_FILE.write_text(amendments.replace("Text two.", "Other text."))
    elif change == "sampling":
        monkeypatch.setattr(config, "LOCAL_SAMPLING", {"temperature": 0.7, "top_k": 20})
    else:
        monkeypatch.setattr(config, "SERVER_ARGS", (*config.SERVER_ARGS, "--flash-attn", "on"))
    assert run(models, client, trial=True, ack_halt=True) == code
    assert len(client.calls) == calls


def test_a_restart_of_the_run_refuses_an_edited_amendment_2(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    readings = iter([8 * GIB] * 5 + [GIB])  # the run stops after 5 calls
    client = FakeClient()
    assert run(models, client, mem=lambda: next(readings)) == config.EXIT_STOP
    amendments = config.AMENDMENTS_FILE.read_text()
    config.AMENDMENTS_FILE.write_text(amendments.replace("Text two.", "Other text."))
    assert run(models, client, ack_halt=True) == config.EXIT_REFUSED
    assert len(client.calls) == 5


@pytest.mark.parametrize("root", ["trial", "raw"])
def test_the_committed_run_files_pass_the_restart_check(root: str) -> None:
    # The second reader's reproduction: the trial's run file, written before amendment 2, holds
    # the hash of amendment 1 only; the run's holds both. Model files and server version are
    # taken as recorded, everything else as the code and the repository give it now.
    directory = config.TRIAL_DIR if root == "trial" else config.RAW_DIR
    path = directory / config.LOCAL_RUN_FILE_NAME
    recorded = json.loads(path.read_text())
    info = local.run_info(directory, recorded["model_files"], recorded["llama_server_version"])
    local.check_run_info(path, info)


def test_rule_5_stops_before_the_call_when_memory_is_below_3_gib(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    readings = iter([3 * GIB] * 3 + [3 * GIB - 1])  # exactly 3 GiB is not below the floor
    client = FakeClient()
    assert run(models, client, trial=True, mem=lambda: next(readings)) == config.EXIT_STOP
    assert len(client.calls) == 3
    halt = runner.halt_path().read_text()
    assert "rule: memory" in halt
    assert f"MemAvailable {3 * GIB - 1} bytes" in halt
    lines = (config.TRIAL_DIR / config.SESSIONS_FILE_NAME).read_text().splitlines()
    (session,) = [json.loads(line) for line in lines]
    assert session["calls"] == 3
    assert session["lowest_mem_available_bytes"] == 3 * GIB - 1
    assert session["peak_rss_bytes"] == PEAK


def test_a_trial_over_the_time_limit_pauses_and_holds_back_the_run(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    monkeypatch.setattr(config, "TIME_LIMIT_S", -1)  # any trial is too slow
    client = FakeClient()
    assert run(models, client, trial=True) == config.EXIT_PAUSE
    assert len(client.calls) == 22  # both cells finish their trial first
    assert "rule: trial_time" in runner.halt_path().read_text()
    assert run(models, client) == config.EXIT_REFUSED
    assert len(client.calls) == 22


def test_rule_4_pauses_each_cell_once_after_its_first_20_dishes(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    client = FakeClient()
    assert run(models, client, trial=True) == 0
    monkeypatch.setattr(config, "TIME_LIMIT_S", -1)  # every cell is too slow
    assert run(models, client) == config.EXIT_PAUSE
    assert len(client.calls) == 22 + 20
    assert "rule: time" in runner.halt_path().read_text()
    assert run(models, client) == config.EXIT_REFUSED  # until the owner decides
    # The first cell is not checked again; the second pauses after its own first 20.
    assert run(models, client, ack_halt=True) == config.EXIT_PAUSE
    assert len(client.calls) == 22 + 30 + 20
    assert run(models, client, ack_halt=True) == 0
    assert len(client.calls) == 22 + 60


def local_record(dish_id: str, seconds: float) -> dict:
    record = runner.new_record(GEMMA, P2, dish_id)
    record["response"] = message('{"items": []}', model=GEMMA).model_dump(mode="json")
    record["elapsed_s"] = seconds
    return record


@pytest.mark.parametrize(("seconds", "paused"), [(144.0, False), (144.001, True)])
def test_rule_4_compares_the_mean_of_the_first_20_times_300_with_12_hours(
    tmp_path: Path, seconds: float, paused: bool
) -> None:
    ids = [f"dish_{i:03d}" for i in range(300)]
    cells = {GEMMA: runner.CellState()}
    guard = local.LocalGuard(tuple(ids[:20]), {}, tmp_path / "HALTED.txt", cells=cells)
    for dish_id in ids[20:40]:  # later dishes do not count, however slow
        guard.add(GEMMA, GEMMA, dish_id, local_record(dish_id, 9999.0))
    for dish_id in ids[:20]:
        guard.add(GEMMA, GEMMA, dish_id, local_record(dish_id, seconds))
    assert (guard.stop is not None) == paused
    if paused:
        assert (guard.stop.rule, guard.stop.exit_code) == ("time", config.EXIT_PAUSE)


@pytest.mark.parametrize(
    ("ended", "records", "not_ok", "low", "high", "verdict"),
    [
        (True, 300, 15, -5.0, 30.0, "met"),
        (True, 300, 0, -50.0, -40.0, "met"),
        (True, 300, 16, -50.0, -40.0, "not met"),
        (True, 120, 16, float("nan"), float("nan"), "not met"),
        (True, 300, 0, 30.000001, 60.0, "not met"),
        (True, 300, 0, 30.0, 60.0, "undecided"),
        (True, 300, 15, -5.0, 30.000001, "undecided"),
        (True, 299, 0, -50.0, -40.0, "undecided"),
        # The bar is applied once the run has ended, also to a complete cell.
        (False, 300, 0, -50.0, -40.0, "pending"),
        (False, 120, 16, float("nan"), float("nan"), "pending"),
    ],
)
def test_bar_verdict(
    ended: bool, records: int, not_ok: int, low: float, high: float, verdict: str
) -> None:
    assert scorer.bar_verdict(ended, records, not_ok, low, high) == verdict


def test_score_adds_the_local_section_and_keeps_the_registered_part(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = workspace(5)
    rows = "".join(f"{dish_id},{50 + 100 * i}.0,1,1,1,1\n" for i, dish_id in enumerate(ids))
    (config.CACHE_DIR / "dish_metadata_cafe1.csv").write_text(rows)
    (config.CACHE_DIR / "dish_metadata_cafe2.csv").write_text("")
    assert runner.run(FakeClient(), sleep=lambda s: None) == 0
    assert scorer.score() == 0
    names = ("per_call.tsv", "cells.tsv", "differences.tsv", "differences_common.tsv")
    before = {name: (config.RESULTS_DIR / name).read_text() for name in names}
    registered = config.RESULTS_MD.read_text()

    models = local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
    client = FakeClient()
    assert run(models, client, trial=True) == 0
    assert run(models, client) == 0
    assert scorer.score() == 0

    assert {name: (config.RESULTS_DIR / name).read_text() for name in names} == before
    markdown = config.RESULTS_MD.read_text()
    assert markdown.startswith(registered)
    assert "## Amendment 1: two open-weight models" in markdown[len(registered) :]
    lines = (config.RESULTS_DIR / "cells_local.tsv").read_text().splitlines()
    header = lines[0].split("\t")
    cells = [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]
    # The fake answers 130 kcal for every dish in every cell: no difference from Sonnet P2.
    assert [(c["model"], c["bar"]) for c in cells] == [(GEMMA, "met"), (QWEN, "met")]
    assert all(float(c["mae_difference"]) == 0 for c in cells)
    assert all(c["peak_rss_bytes"] == str(PEAK) for c in cells)
    assert (config.RESULTS_DIR / "per_call_local.tsv").exists()


# Amendment 2: the early end of a cell and rule 6. Each run below follows a trial made with a
# plain client, so the scripted client's calls start at the first sample dish.


def scripted(plan: dict[str, list[str]]) -> FakeClient:
    """A client whose calls of each local cell follow the plan in order: "ok", "invalid" (a
    reply that is not JSON) or "error" (a connection error). Calls beyond the plan are ok."""
    made: Counter[str] = Counter()

    def answer(kwargs: dict) -> Message:
        model = kwargs["model"]
        outcomes = plan.get(model, [])
        outcome = outcomes[made[model]] if made[model] < len(outcomes) else "ok"
        made[model] += 1
        if outcome == "error":
            raise connection_error()
        if outcome == "invalid":
            return message("not json", model=model)
        return reply_for(kwargs)

    return FakeClient(answer)


def calls_of(client: FakeClient, cell_id: str) -> int:
    return sum(call["model"] == cell_id for call in client.calls)


def write_records(cell_id: str, dish_ids: list[str], outcome: str) -> None:
    """Records of a local cell as an earlier invocation would have left them: "ok" with the
    fake's 130 kcal, or "invalid"."""
    items = '{"items": [{"name": "rice", "grams": 100, "kcal": 130}]}'
    for dish_id in dish_ids:
        record = runner.new_record(cell_id, P2, dish_id)
        text = items if outcome == "ok" else "not json"
        record["response"] = message(text, model=cell_id).model_dump(mode="json")
        data.atomic_write(runner.raw_path(cell_id, "p2", dish_id), json.dumps(record).encode())


def files_of(cell_id: str) -> int:
    return len(list((config.RAW_DIR / cell_id / "p2").iterdir()))


def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ids: list[str]) -> Path:
    """The local setup with its trial done. Returns the models directory."""
    models = local_setup(tmp_path, monkeypatch, ids)
    assert run(models, FakeClient(), trial=True) == 0
    return models


def test_an_ended_cell_makes_no_further_call_and_the_next_cell_starts(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({GEMMA: ["invalid"] * 30})
    started: list[str] = []
    assert run(models, client, started=started) == 0
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (16, 30)
    assert files_of(GEMMA) == 16
    assert started == [GEMMA, QWEN]
    assert "ended under amendment 2 after 16 records, 16 not ok" in capsys.readouterr().out
    assert not runner.halt_path().exists()  # invalid records alone do not pause the run


def test_15_records_not_ok_do_not_end_a_cell(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({GEMMA: ["invalid"] * 15})
    assert run(models, client) == 0
    assert calls_of(client, GEMMA) == 30


def test_rule_4_is_never_checked_for_a_cell_that_ends_before_its_20th_record(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    monkeypatch.setattr(config, "TIME_LIMIT_S", -1)  # any cell that reaches 20 records pauses
    client = scripted({GEMMA: ["invalid"] * 30})
    assert run(models, client) == config.EXIT_PAUSE
    halt = runner.halt_path().read_text()
    assert "rule: time" in halt and f"cell {QWEN}:" in halt
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (16, 20)


def test_memory_is_not_read_after_a_cell_ends(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    reads: list[int] = []

    def mem() -> int:
        reads.append(1)
        return plenty()

    assert run(models, scripted({GEMMA: ["invalid"] * 30}), mem=mem) == 0
    assert len(reads) == 16 + 30


def test_rule_6_pauses_before_the_next_cell_when_an_ended_cell_has_an_error(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({GEMMA: ["invalid"] * 15 + ["error"]})
    started: list[str] = []
    assert run(models, client, started=started) == config.EXIT_PAUSE
    assert "rule: early_end" in runner.halt_path().read_text()
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (16, 0)
    assert started == [GEMMA]
    assert run(models, client) == config.EXIT_REFUSED  # until the owner decides
    assert len(client.calls) == 16
    started.clear()
    assert run(models, client, ack_halt=True, started=started) == 0
    assert started == [QWEN]
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (16, 30)
    assert not runner.halt_path().exists()


def test_rule_6_applies_when_the_last_sample_dish_is_the_16th_not_ok(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({GEMMA: ["invalid"] * 15 + ["ok"] * 14 + ["error"]})
    assert run(models, client) == config.EXIT_PAUSE
    assert "rule: early_end" in runner.halt_path().read_text()
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (30, 0)


def test_rule_6_does_not_pause_after_the_last_cell(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({QWEN: ["invalid"] * 15 + ["error"]})
    assert run(models, client) == 0
    assert not runner.halt_path().exists()
    assert files_of(QWEN) == 16


def test_rule_3_on_the_ending_record_decides_and_the_cell_stays_ended(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    client = scripted({GEMMA: ["invalid"] * 14 + ["error"] + ["ok"] * 4 + ["error"]})
    assert run(models, client) == config.EXIT_STOP
    assert "rule: error_share" in runner.halt_path().read_text()  # 2 of 20 is above 5%
    assert calls_of(client, GEMMA) == 20
    started: list[str] = []
    assert run(models, client, ack_halt=True, started=started) == 0
    assert started == [QWEN]
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (20, 30)
    assert "early_end" not in capsys.readouterr().out  # rule 6 is not checked on resumption
    assert not runner.halt_path().exists()


def test_rule_4_on_the_ending_record_decides_and_rule_6_does_not_replace_it(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    monkeypatch.setattr(config, "TIME_LIMIT_S", -1)
    client = scripted({GEMMA: ["invalid"] * 15 + ["ok"] * 4 + ["error"]})  # rule 3: 1 of 20
    assert run(models, client) == config.EXIT_PAUSE
    halt = runner.halt_path().read_text()
    assert "rule: time" in halt and f"cell {GEMMA}:" in halt
    started: list[str] = []
    assert run(models, client, ack_halt=True, started=started) == config.EXIT_PAUSE
    assert started == [QWEN]
    halt = runner.halt_path().read_text()
    assert "rule: time" in halt and f"cell {QWEN}:" in halt
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (20, 20)


def test_a_resumed_run_starts_no_server_for_an_ended_cell_and_names_it(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    models = ready(tmp_path, monkeypatch, ids)
    write_records(GEMMA, ids[:16], "invalid")
    client = FakeClient()
    started: list[str] = []
    assert run(models, client, started=started) == 0
    assert started == [QWEN]
    assert files_of(GEMMA) == 16
    assert (calls_of(client, GEMMA), calls_of(client, QWEN)) == (0, 30)
    out = capsys.readouterr().out
    assert f"{GEMMA}: 16/30 recorded" in out
    assert "ended under amendment 2 after 16 records, 16 not ok" in out


def test_the_run_file_holds_the_hash_of_each_amendment(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30))
    assert run(models, FakeClient()) == 0
    hashes = json.loads((config.RAW_DIR / config.LOCAL_RUN_FILE_NAME).read_text())["sha256"]
    one, two = (local.amendment_text(h) for h in config.AMENDMENT_HEADINGS.values())
    assert hashes["evaluation-amendments.md#amendment-1"] == sha256(one)
    assert hashes["evaluation-amendments.md#amendment-2"] == sha256(two)
    assert one.endswith(b"Text one.") and two.endswith(b"Text two.")


def registered_scores(ids: list[str]) -> str:
    """Reference energies, the four registered cells and their scores. Returns the markdown."""
    rows = "".join(f"{dish_id},{50 + 100 * i}.0,1,1,1,1\n" for i, dish_id in enumerate(ids))
    (config.CACHE_DIR / "dish_metadata_cafe1.csv").write_text(rows)
    (config.CACHE_DIR / "dish_metadata_cafe2.csv").write_text("")
    assert runner.run(FakeClient(), sleep=lambda s: None) == 0
    assert scorer.score() == 0
    return config.RESULTS_MD.read_text()


def write_local_run_file() -> None:
    """What score reads of the run's file: its date, a day other than the registered run's, and
    the hashes of what defines the cells."""
    info = {"utc": "2026-01-02T03:04:05+00:00", "sha256": local.experiment_hashes(trial=False)}
    data.atomic_write(config.RAW_DIR / config.LOCAL_RUN_FILE_NAME, json.dumps(info).encode())


def local_cells_table() -> dict[str, dict[str, str]]:
    """cells_local.tsv by model."""
    lines = (config.RESULTS_DIR / "cells_local.tsv").read_text().splitlines()
    header = lines[0].split("\t")
    table = [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]
    return {c["model"]: c for c in table}


def test_the_bar_stays_pending_while_a_cell_is_neither_complete_nor_ended(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = workspace(30)
    registered_scores(ids)
    local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
    write_records(GEMMA, ids[:16], "invalid")  # ended
    write_records(QWEN, ids[:10], "ok")  # 10 of 30 records, none ended it
    write_local_run_file()
    assert scorer.score() == 0
    cells = local_cells_table()
    assert (cells[GEMMA]["bar"], cells[QWEN]["bar"]) == ("pending", "pending")


def test_amendment_2_left_the_hash_of_amendment_1_as_registered() -> None:
    # The SHA-256 of amendment 1's section on main 5cd4789, before amendment 2 was appended.
    registered = "d60e9531326c600f9a4283b7f14dddcc0b712eefbc61cec5d9cab17e50daa925"
    assert sha256(local.amendment_text(config.AMENDMENT_HEADINGS["amendment-1"])) == registered


def test_score_gives_an_ended_cell_not_met_and_shows_what_it_lacks_as_not_computed(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    registered = registered_scores(ids)
    local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
    write_records(GEMMA, ids[:16], "invalid")
    write_records(QWEN, ids, "ok")
    write_local_run_file()
    assert scorer.score() == 0

    cells = local_cells_table()
    assert (cells[GEMMA]["bar"], cells[GEMMA]["n_recorded"]) == ("not met", "16")
    assert cells[QWEN]["bar"] == "met"
    assert "bar not met, ended under amendment 2" in capsys.readouterr().out
    markdown = config.RESULTS_MD.read_text()
    assert markdown.startswith(registered)
    section = markdown[len(registered) :]
    intro = (
        "before that the bar is pending. Under [amendment 2](evaluation-amendments.md) a cell "
        "ends once more than 15 of its records are not valid; once the run has ended, its bar "
        "is not met.\n"
    )
    assert intro in section
    assert f"`{GEMMA}` ended under amendment 2 after 16 records, 16 not valid." in section
    nc = "not computed"
    assert f"| {GEMMA} (partial) | 16 | 16 | {nc} | {nc} | not met |" in section
    assert f"| {GEMMA} (partial) | p2 | " + " | ".join([nc] * 7) + " |" in section
    mae = f"| {GEMMA} minus {SONNET} (p2) (partial) | MAE (kcal) | {nc} | {nc} | {nc} |"
    assert section.count(mae) == 2  # on its own valid dishes and on the common ones


def test_the_local_section_heads_the_differences_on_common_dishes(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = workspace(30)
    registered = registered_scores(ids)
    local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
    write_records(GEMMA, ids, "ok")
    write_records(QWEN, ids, "ok")
    write_local_run_file()
    assert scorer.score() == 0
    section = config.RESULTS_MD.read_text()[len(registered) :]
    heading = (
        f"\n### Differences from {SONNET} p2 on common dishes\n\n"
        "On the dishes valid in both cells. Not part of the bar.\n\n"
    )
    assert section.count(heading) == 1
    first, second = section.split(heading)
    assert f"\n### Differences from {SONNET} p2\n" in first
    assert second.startswith("| Comparison |")
    assert f"| {GEMMA} minus {SONNET} (p2) | MAE (kcal) |" in second


def test_the_local_section_ends_with_the_date_of_the_run_and_the_sample_size(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = workspace(30)
    registered = registered_scores(ids)
    local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
    write_records(GEMMA, ids, "ok")
    write_records(QWEN, ids, "ok")
    write_local_run_file()  # dated 2026-01-02; run.json has today's date
    assert scorer.score() == 0
    section = config.RESULTS_MD.read_text()[len(registered) :]
    assert section.endswith("\n\nRun date 2026-01-02, sample size 30.\n")
    assert section.count("Run date") == 1


def test_run_local_dry_run_starts_nothing_and_uses_no_network(
    workspace: Callable[[int], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workspace(30)

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a dry run must not start a server or reach the network")

    monkeypatch.setattr(anthropic, "Anthropic", refuse)
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(local, "llama_server", refuse)
    monkeypatch.setattr(local, "llama_version", refuse)
    assert cli.main(["run-local", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "sample dishes: 30" in out
    assert out.count("--reasoning-format none") == 2
    assert out.count("--image-min-tokens 280") == 1
    assert "amendment 2: a cell ends when more than 15 of its records are not ok; rule 6:" in out
    with pytest.raises(SystemExit):  # a real run needs the server binary and the models
        cli.main(["run-local", "--trial"])


def test_cli_run_local_builds_a_local_client_and_passes_the_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: kwargs)
    monkeypatch.setattr(local, "llama_version", lambda binary: f"version of {binary}")

    def fake_run(client: object, serve: object, models: Path, **kw: object) -> int:
        seen.append((client, models, kw))
        return 0

    monkeypatch.setattr(local, "run_local", fake_run)
    assert cli.main(["run-local", "--server", "bin", "--models", "m", "--trial"]) == 0
    (client, models, kw) = seen[0]
    assert client == {
        "base_url": "http://127.0.0.1:8080",
        "api_key": config.LOCAL_API_KEY,
        "max_retries": 0,
        "timeout": 600.0,
    }
    assert models == Path("m")
    assert kw == {"trial": True, "ack_halt": False, "version": f"version of {Path('bin')}"}
