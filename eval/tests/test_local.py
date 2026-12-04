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
GEMMA, QWEN, QWEN_A3 = config.LOCAL_IDS
BLOCK = "<think>\n\n</think>\n\n"  # the leading empty thinking block of amendment 3
ITEMS = '{"items": [{"name": "rice", "grams": 100, "kcal": 130}]}'  # the fake's 130 kcal
THINK_REPLY = f"{BLOCK}```json\n{ITEMS}\n```"  # the form of Qwen's replies (amendment 3)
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


def use_cells(monkeypatch: pytest.MonkeyPatch, cells: tuple[config.LocalCell, ...]) -> None:
    monkeypatch.setattr(config, "LOCAL_CELLS", cells)
    monkeypatch.setattr(config, "LOCAL_IDS", tuple(c.id for c in cells))


def local_setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ids: list[str],
    sonnet_records: bool = True,
    amendment_3: bool = False,
) -> Path:
    """After the workspace fixture: small model files with matching hashes, the bucket serving
    every dish's PNG, and, unless a registered run made them, Sonnet P2 records that saw the
    cached images. Without amendment_3 only the two cells of amendment 1 exist, so the calls and
    servers a test counts are theirs alone. Returns the models directory."""
    monkeypatch.setattr(config, "TRIAL_DIR", tmp_path / "trial")
    amendments = tmp_path / "evaluation-amendments.md"
    amendments.write_text(
        "# Amendments\n\n## Amendment 1: the local cells\n\nText one.\n\n"
        "## Amendment 2: the early end\n\nText two.\n\n"
        "## Amendment 3: the handling\n\nText three.\n"
    )
    monkeypatch.setattr(config, "AMENDMENTS_FILE", amendments)
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2]))
    models = tmp_path / "models"
    models.mkdir()
    hashes = {}  # the cell of amendment 3 shares Qwen's files
    for cell in config.LOCAL_CELLS:
        for name in (cell.model_file, cell.mmproj_file):
            if name not in hashes:
                (models / name).write_bytes(name.encode())
                hashes[name] = sha256(name.encode())
    cells = tuple(
        dataclasses.replace(
            cell, model_sha256=hashes[cell.model_file], mmproj_sha256=hashes[cell.mmproj_file]
        )
        for cell in config.LOCAL_CELLS
        if amendment_3 or cell.amendment == "amendment-1"
    )
    use_cells(monkeypatch, cells)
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
    # Amendment 3: the same model under a new id, and the four whitespace characters of its step.
    qwen, a3 = config.QWEN_CELL, config.QWEN_A3_CELL
    assert (a3.amendment, a3.extra_args) == ("amendment-3", ()) and qwen.amendment == "amendment-1"
    for field in ("model_file", "model_sha256", "mmproj_file", "mmproj_sha256"):
        assert getattr(a3, field) == getattr(qwen, field)
    whitespace = "space (U+0020), tab (U+0009), line feed (U+000A) and carriage return (U+000D)"
    assert whitespace in text


def test_server_command_line_of_each_cell() -> None:
    gemma, qwen, qwen_a3 = config.LOCAL_CELLS
    models = Path("models")
    renamed = [QWEN_A3 if arg == QWEN else arg for arg in local.server_args(qwen, models)]
    assert local.server_args(qwen_a3, models) == renamed
    assert "--image-min-tokens" not in renamed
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
    info = json.loads(local.run_file(config.TRIAL_DIR, "amendment-1").read_text())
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
    ("change", "amendment_3", "code", "calls"),
    [
        ("amendment 4 appended", True, 0, 33),
        ("amendment 1 edited", True, config.EXIT_REFUSED, 5),
        # The trial's run file of amendment 1 holds amendment 1 only; that of amendment 3 holds
        # amendments 1 to 3.
        ("amendment 2 edited", False, 0, 22),
        ("amendment 2 edited", True, config.EXIT_REFUSED, 5),
        ("amendment 3 edited", True, config.EXIT_REFUSED, 5),
        ("sampling", True, config.EXIT_REFUSED, 5),
        ("server flags", True, config.EXIT_REFUSED, 5),
    ],
)
def test_a_restart_continues_only_the_same_experiment(
    change: str,
    amendment_3: bool,
    code: int,
    calls: int,
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30), amendment_3=amendment_3)
    readings = iter([8 * GIB] * 5 + [GIB])  # the trial stops after 5 calls
    client = FakeClient()
    assert run(models, client, trial=True, mem=lambda: next(readings)) == config.EXIT_STOP
    amendments = config.AMENDMENTS_FILE.read_text()
    if change == "amendment 4 appended":
        config.AMENDMENTS_FILE.write_text(amendments + "\n## Amendment 4: later\n\nText four.\n")
    elif change.endswith(" edited"):
        number = {"1": "one", "2": "two", "3": "three"}[change.split()[1]]
        config.AMENDMENTS_FILE.write_text(amendments.replace(f"Text {number}.", "Other text."))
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


AMENDMENT_OF_RUN_FILE = {name: a for a, name in config.LOCAL_RUN_FILES.items()}
COMMITTED_RUN_FILES = sorted(  # read before a fixture repoints the paths; run-local wrote these
    p
    for directory in (config.RAW_DIR, config.TRIAL_DIR)
    for p in directory.glob("run-local*.json")
    if AMENDMENT_OF_RUN_FILE[p.name] in local.amendments()
)


@pytest.mark.parametrize("path", COMMITTED_RUN_FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_the_committed_run_files_pass_the_restart_check(path: Path) -> None:
    # Every committed run file, each with its amendment: the trial's of amendment 1, written
    # before amendment 2, holds the hash of amendment 1 only. Model files and server version are
    # taken as recorded, everything else as the code and the repository give it now.
    recorded = json.loads(path.read_text())
    amendment = AMENDMENT_OF_RUN_FILE[path.name]
    version = recorded["llama_server_version"]
    info = local.run_info(path.parent, recorded["model_files"], version, amendment)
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


def test_a_slow_trial_holds_back_the_run_also_without_its_marker(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As if the trial's invocation ended after its last record and before its own check.
    models = ready(tmp_path, monkeypatch, workspace(30))
    for path in (config.TRIAL_DIR / GEMMA / "p2").iterdir():
        record = json.loads(path.read_text())
        record["elapsed_s"] = config.TIME_LIMIT_S / config.SAMPLE_SIZE + 1  # just too slow
        path.write_text(json.dumps(record))
    client = FakeClient()
    assert run(models, client) == config.EXIT_REFUSED
    assert client.calls == [] and not runner.halt_path().exists()
    assert run(models, client, ack_halt=True) == 0  # the owner decided to go on
    assert len(client.calls) == 60


def test_rule_4_pauses_each_cell_once_after_its_first_20_dishes(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_setup(tmp_path, monkeypatch, workspace(30))
    client = FakeClient()
    assert run(models, client, trial=True) == 0
    monkeypatch.setattr(config, "TIME_LIMIT_S", -1)  # every cell is too slow
    assert run(models, client) == config.EXIT_REFUSED  # so was the trial; the owner decides
    assert run(models, client, ack_halt=True) == config.EXIT_PAUSE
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
    reply that is not JSON), "error" (a connection error) or "think" (the fake's 130 kcal,
    fenced, after an empty thinking block). Calls beyond the plan are ok."""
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
        if outcome == "think":
            return message(THINK_REPLY, model=model)
        return reply_for(kwargs)

    return FakeClient(answer)


def calls_of(client: FakeClient, cell_id: str) -> int:
    return sum(call["model"] == cell_id for call in client.calls)


def write_records(cell_id: str, dish_ids: list[str], outcome: str) -> None:
    """Records of a local cell as an earlier invocation would have left them: "ok" with the
    fake's 130 kcal, "think" (the same, fenced, after an empty thinking block) or "invalid"."""
    text = {"ok": ITEMS, "think": THINK_REPLY, "invalid": "not json"}[outcome]
    for dish_id in dish_ids:
        record = runner.new_record(cell_id, P2, dish_id)
        record["response"] = message(text, model=cell_id).model_dump(mode="json")
        data.atomic_write(runner.raw_path(cell_id, "p2", dish_id), json.dumps(record).encode())


def files_of(cell_id: str) -> int:
    return len(list((config.RAW_DIR / cell_id / "p2").iterdir()))


def ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ids: list[str], amendment_3: bool = False
) -> Path:
    """The local setup with its trial done. Returns the models directory."""
    models = local_setup(tmp_path, monkeypatch, ids, amendment_3=amendment_3)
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
    # The trial is too slow under this limit too; the owner lets the run start.
    assert run(models, client, ack_halt=True) == config.EXIT_PAUSE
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
    assert run(models, client, ack_halt=True) == config.EXIT_PAUSE  # past the trial's rule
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
    hashes = json.loads(local.run_file(config.RAW_DIR, "amendment-1").read_text())["sha256"]
    headings = [config.AMENDMENT_HEADINGS[f"amendment-{i}"] for i in (1, 2, 3)]
    one, two, three = (data.amendment_text(h) for h in headings)
    assert hashes["evaluation-amendments.md#amendment-1"] == sha256(one)
    assert hashes["evaluation-amendments.md#amendment-2"] == sha256(two)
    assert "evaluation-amendments.md#amendment-3" not in hashes
    assert one.endswith(b"Text one.") and two.endswith(b"Text two.")
    assert three.endswith(b"Text three.")


def registered_scores(ids: list[str]) -> str:
    """Reference energies, the four registered cells and their scores. Returns the markdown."""
    rows = "".join(f"{dish_id},{50 + 100 * i}.0,1,1,1,1\n" for i, dish_id in enumerate(ids))
    (config.CACHE_DIR / "dish_metadata_cafe1.csv").write_text(rows)
    (config.CACHE_DIR / "dish_metadata_cafe2.csv").write_text("")
    assert runner.run(FakeClient(), sleep=lambda s: None) == 0
    assert scorer.score() == 0
    return config.RESULTS_MD.read_text()


def write_local_run_file(
    amendment: str = "amendment-1", utc: str = "2026-01-02T03:04:05+00:00"
) -> None:
    """What score reads of a run file: its date, by default a day other than the registered
    run's, and the hashes of what defines the cells of its amendment."""
    info = {"utc": utc, "sha256": data.experiment_hashes(amendment, trial=False)}
    data.atomic_write(local.run_file(config.RAW_DIR, amendment), json.dumps(info).encode())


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


def test_later_amendments_left_the_hashes_of_amendments_1_and_2_as_registered() -> None:
    # Amendment 1's section on main 5cd4789, before amendment 2 was appended, and amendment 2's
    # as eval/raw/run-local.json records it, before amendment 3 was appended.
    registered = {
        "amendment-1": "d60e9531326c600f9a4283b7f14dddcc0b712eefbc61cec5d9cab17e50daa925",
        "amendment-2": "0d4406ee01f93b69f81f1a999eaf67d8adc822a312e7adaa014e630b8ef0d093",
    }
    for key, digest in registered.items():
        assert sha256(data.amendment_text(config.AMENDMENT_HEADINGS[key])) == digest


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


# Amendment 3: the cell qwen3.5-4b-q4_k_m-a3, its own trial and run files, and the step.


def test_the_cell_of_amendment_3_runs_its_own_trial_then_its_run(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    models = local_setup(tmp_path, monkeypatch, ids, amendment_3=True)
    three = config.LOCAL_CELLS
    use_cells(monkeypatch, three[:2])  # amendment 1's trial and run, done before amendment 3
    assert run(models, FakeClient(), trial=True) == 0
    assert run(models, FakeClient()) == 0
    paths = [local.run_file(root, "amendment-1") for root in (config.TRIAL_DIR, config.RAW_DIR)]
    amendment_1 = {p: p.read_bytes() for p in paths}
    use_cells(monkeypatch, three)
    client = scripted({QWEN_A3: ["think"] * 41})
    assert run(models, client) == config.EXIT_REFUSED  # its trial comes first
    assert client.calls == []

    started: list[str] = []
    assert run(models, client, trial=True, started=started) == 0
    assert started == [QWEN_A3] and len(client.calls) == 11
    first = local.trial_ids()[0]
    files = {p.name for p in (config.TRIAL_DIR / QWEN_A3 / "p2").iterdir()}
    assert files == {f"{d}.json" for d in local.trial_ids()} | {f"{first}-2.json"}
    assert "empty thinking block removed from 11 of 11 records" in capsys.readouterr().out
    info = json.loads(local.run_file(config.TRIAL_DIR, "amendment-3").read_text())
    keys = {k for k in info["sha256"] if k.startswith("evaluation-amendments.md#")}
    assert keys == {f"evaluation-amendments.md#amendment-{i}" for i in (1, 2, 3)}
    assert info["trial"] is True and list(info["server_args"]) == [QWEN_A3]
    assert set(info["model_files"]) == {config.QWEN_CELL.model_file, config.QWEN_CELL.mmproj_file}

    started.clear()
    assert run(models, client, started=started) == 0
    assert started == [QWEN_A3] and calls_of(client, QWEN_A3) == 11 + 30
    outcomes = [classify(json.loads(runner.raw_path(QWEN_A3, "p2", d).read_text())) for d in ids]
    assert all(o.status == "ok" and o.block_removed for o in outcomes)
    assert local.run_file(config.RAW_DIR, "amendment-3").exists()
    assert {p: p.read_bytes() for p in paths} == amendment_1


def test_the_cell_of_amendment_1_keeps_the_registered_handling_at_run_time(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = ready(tmp_path, monkeypatch, workspace(30), amendment_3=True)
    client = scripted({QWEN: ["think"] * 30})
    started: list[str] = []
    assert run(models, client, started=started) == 0
    assert started == [GEMMA, QWEN, QWEN_A3]
    assert [calls_of(client, c) for c in (GEMMA, QWEN, QWEN_A3)] == [30, 16, 30]
    records = [json.loads(p.read_text()) for p in (config.RAW_DIR / QWEN / "p2").iterdir()]
    outcomes = {(o.status, o.reason, o.block_removed) for o in map(classify, records)}
    assert outcomes == {("invalid", "not_json", False)}


def test_the_cell_of_amendment_3_ends_under_amendment_2_with_no_pause_after_it(
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids = workspace(30)
    models = ready(tmp_path, monkeypatch, ids, amendment_3=True)
    write_records(GEMMA, ids, "ok")
    write_records(QWEN, ids[:16], "invalid")  # ended, as on main
    client = scripted({QWEN_A3: ["error"] + ["invalid"] * 29})
    started: list[str] = []
    assert run(models, client, started=started) == 0  # rule 6: no cell follows it
    assert started == [QWEN_A3] and calls_of(client, QWEN_A3) == 16
    assert not runner.halt_path().exists()
    out = capsys.readouterr().out
    assert f"{QWEN_A3}: 16/30 recorded; ok 0, invalid 15, error 1," in out
    assert "ended under amendment 2 after 16 records, 16 not ok" in out.split(f"{QWEN_A3}:")[-1]


def scored_outputs() -> dict[str, str]:
    """The results document and every table score writes, by file name."""
    paths = [config.RESULTS_MD, *sorted(config.RESULTS_DIR.iterdir())]
    return {p.name: p.read_text() for p in paths}


def test_score_adds_the_cell_of_amendment_3_once_its_run_file_exists(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = workspace(30)
    registered = registered_scores(ids)
    local_setup(tmp_path, monkeypatch, ids, sonnet_records=False, amendment_3=True)
    write_records(GEMMA, ids, "ok")
    write_records(QWEN, ids[:16], "think")
    write_local_run_file()
    assert scorer.score() == 0
    before = scored_outputs()
    assert "[amendment 3]" not in before[config.RESULTS_MD.name]
    stepped = config.EMPTY_THINK_MODELS
    monkeypatch.setattr(config, "EMPTY_THINK_MODELS", frozenset())  # the handling before it
    assert scorer.score() == 0
    assert scored_outputs() == before
    monkeypatch.setattr(config, "EMPTY_THINK_MODELS", stepped)

    write_local_run_file("amendment-3", "2026-01-05T06:07:08+00:00")
    write_records(QWEN_A3, ids[:10], "think")
    assert scorer.score() == 0
    after = scored_outputs()
    for name in ("per_call.tsv", "cells.tsv", "differences.tsv", "differences_common.tsv"):
        assert after[name] == before[name]
    markdown = after[config.RESULTS_MD.name]
    assert markdown.startswith(registered)
    old, new = (o["cells_local.tsv"].splitlines() for o in (before, after))
    assert new[1:3] == old[1:3]  # the rows of Gemma and Qwen, in this order
    assert new[1].startswith(f"{GEMMA}\t") and new[2].startswith(f"{QWEN}\t")
    cells = local_cells_table()
    assert [cells[c]["bar"] for c in (GEMMA, QWEN, QWEN_A3)] == ["met", "not met", "pending"]
    assert (cells[QWEN]["reasons"], cells[QWEN_A3]["n_recorded"]) == ("not_json:16", "10")
    section = markdown[len(registered) :]
    approved = [
        "The cells of [amendment 1](evaluation-amendments.md) and [amendment 3]"
        "(evaluation-amendments.md), each model with p2 on the same 30 dishes and bootstrap "
        "draws, run with llama.cpp b12927 on a PC. The bar: at most 15 records not valid, and "
        "the upper end of the 95% interval of the MAE minus that of claude-sonnet-5-5 p2 at most "
        "30.0 kcal. Amendment 1 defines met, not met and undecided; the bar of a cell is applied "
        "once the run of its amendment has ended, and before that it is pending. Under "
        "[amendment 2](evaluation-amendments.md) a cell ends once more than 15 of its records "
        "are not valid; once the run of its amendment has ended, its bar is not met.",
        "`qwen3.5-4b-q4_k_m-a3` is Qwen3.5-4B under [amendment 3](evaluation-amendments.md): "
        "the model files, the other server flags and the request settings of "
        "`qwen3.5-4b-q4_k_m`, with an empty thinking block at the start of a reply removed "
        "before the text is stripped. A block was removed from 10 of its 10 records; under the "
        "registered handling each of these 10 records would not be valid.",
        "The same step applies to the four registered cells and to `gemma-4-e2b-it-q4_0`, as "
        "the protocol requires for a change of response handling. It removed a block from 0 of "
        "their 150 records, so their scores under it equal those under the registered handling.",
    ]
    assert all(f"\n\n{text}\n\n" in section for text in approved)
    two_dates = "for amendments 1 and 2 and 2026-01-05 for amendment 3, sample size 30.\n"
    assert section.endswith(f"\n\nRun date 2026-01-02 {two_dates}")
    write_local_run_file("amendment-3")  # the same day as the run of amendment 1
    assert scorer.score() == 0
    one_date = "\n\nRun date 2026-01-02 for amendments 1, 2 and 3, sample size 30.\n"
    assert config.RESULTS_MD.read_text().endswith(one_date)

    write_records(QWEN_A3, ids[10:26], "invalid")  # 16 not valid: the cell ends
    assert scorer.score() == 0
    cells = local_cells_table()
    assert [cells[c]["bar"] for c in (GEMMA, QWEN, QWEN_A3)] == ["met", "not met", "not met"]
    section = config.RESULTS_MD.read_text()[len(registered) :]
    assert f"`{QWEN_A3}` ended under amendment 2 after 26 records, 16 not valid." in section
    assert "A block was removed from 10 of its 26 records;" in section


@pytest.mark.parametrize(("model", "records"), [(SONNET, 120), (GEMMA, 150)])
def test_score_stops_when_the_step_removes_a_block_from_a_registered_cell_or_gemma(
    model: str,
    records: int,
    workspace: Callable[[int], list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ids = workspace(30)
    registered_scores(ids)
    if model == GEMMA:  # its run, as on main
        local_setup(tmp_path, monkeypatch, ids, sonnet_records=False)
        write_records(GEMMA, ids, "ok")
        write_local_run_file()
    path = runner.raw_path(model, "p2", ids[0])
    record = json.loads(path.read_text())
    record["response"]["content"][0]["text"] = THINK_REPLY
    path.write_text(json.dumps(record))
    shown = f"in the {records} records of the registered cells and {GEMMA}, found 1"
    with pytest.raises(ValueError, match=shown):
        scorer.score()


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
    assert out.count("--reasoning-format none") == 3
    assert out.count("--image-min-tokens 280") == 1
    assert f"{QWEN_A3}: llama-server " in out
    assert "amendment 2: a cell ends when more than 15 of its records are not ok; rule 6:" in out
    step = "amendment 3: an empty thinking block at the start of a reply is removed before the text"
    assert f"{step} is stripped, for every cell but {QWEN}" in out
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
