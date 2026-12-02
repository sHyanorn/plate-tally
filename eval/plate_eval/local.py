"""Amendment 1: the two local cells on llama-server, their trial and stop rules 4 and 5.

The server runs one cell at a time with the registered flags. Calls go one at a time through
the SDK of the registered run to the server's Messages-compatible endpoint, so a record has the
same shape as in the registered run."""

import fcntl
import hashlib
import http.client
import json
import subprocess
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path

import anthropic

from plate_eval import config, data, runner, sampler
from plate_eval.config import LocalCell
from plate_eval.data import sha256
from plate_eval.parse import classify, usage_tokens

PeakMemory = Callable[[], int]  # the server's peak resident memory so far, in bytes
Serve = Callable[[LocalCell], AbstractContextManager[PeakMemory]]
Todo = list[tuple[str, str, Path]]  # (record key, dish id, raw file) of each call


def server_args(cell: LocalCell, models: Path) -> list[str]:
    return [
        "--model",
        str(models / cell.model_file),
        "--mmproj",
        str(models / cell.mmproj_file),
        "--alias",
        cell.id,
        *config.SERVER_ARGS,
        *cell.extra_args,
    ]


def file_sha256(path: Path) -> str:
    """sha256 of a file read in chunks: a model file does not fit in memory twice."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def checked_model_files(models: Path) -> dict[str, str]:
    """sha256 of the four model files by name. Raises Refused on a missing file or other bytes."""
    found = {}
    for cell in config.LOCAL_CELLS:
        for name, expected in (
            (cell.model_file, cell.model_sha256),
            (cell.mmproj_file, cell.mmproj_sha256),
        ):
            path = models / name
            if not path.is_file():
                raise runner.Refused(f"expected the model file {path}, it does not exist")
            actual = file_sha256(path)
            if actual != expected:
                raise runner.Refused(f"{path}: expected sha256 {expected}, got {actual}")
            found[name] = actual
    return found


def meminfo_value(text: str, key: str) -> int:
    """A kB line of /proc/meminfo or /proc/<pid>/status, in bytes."""
    for line in text.splitlines():
        if line.startswith(f"{key}:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError(f"expected a {key} line, found none in:\n{text}")


def read_mem_available() -> int:
    return meminfo_value(Path("/proc/meminfo").read_text(), "MemAvailable")


def wait_until_serving(
    process: subprocess.Popen, alias: str, sleep: Callable[[float], None] = time.sleep
) -> None:
    """Returns once the server lists the alias as its model. While it loads, requests fail."""
    deadline = time.monotonic() + config.SERVER_START_TIMEOUT_S
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"llama-server exited with code {process.returncode} before serving {alias}; "
                f"its log is in {config.CACHE_DIR / 'llama-server'}"
            )
        try:
            with urllib.request.urlopen(f"{config.LOCAL_BASE_URL}/v1/models", timeout=5) as r:
                body = json.load(r)
        except (OSError, http.client.HTTPException, ValueError):  # still loading
            sleep(1)
            continue
        served = [m["id"] for m in body["data"]]
        if served != [alias]:
            raise RuntimeError(f"expected the server to serve [{alias!r}], it serves {served}")
        return
    raise RuntimeError(
        f"llama-server did not serve {alias} within {config.SERVER_START_TIMEOUT_S:.0f} s"
    )


@contextmanager
def llama_server(binary: Path, models: Path, cell: LocalCell) -> Iterator[PeakMemory]:
    """llama-server for one cell, stopped when the block ends. Yields its peak memory reader."""
    log_dir = config.CACHE_DIR / "llama-server"
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / f"{cell.id}.log", "ab") as log:
        command = [str(binary), *server_args(cell, models)]
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_until_serving(process, cell.id)
            status = Path(f"/proc/{process.pid}/status")
            yield lambda: meminfo_value(status.read_text(), "VmHWM")
        finally:
            process.terminate()
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def server_for(binary: Path, models: Path) -> Serve:
    return lambda cell: llama_server(binary, models, cell)


def llama_version(binary: Path) -> str:
    """What the binary says of its build, for the run file."""
    done = subprocess.run(
        [str(binary), "--version"], capture_output=True, text=True, timeout=60, check=True
    )
    return (done.stdout + done.stderr).strip()


def trial_ids() -> list[str]:
    """The first dishes of the pool, in sorted order, that are not in the sample."""
    sample = set(sampler.read_ids(config.SAMPLE_FILE))
    pool = sorted(sampler.read_ids(config.POOL_FILE))
    return [d for d in pool if d not in sample][: config.TRIAL_SIZE]


def local_path(root: Path, cell_id: str, key: str) -> Path:
    return root / cell_id / config.LOCAL_PROMPT / f"{key}.json"


def run_todo(cell: LocalCell, ids: list[str]) -> Todo:
    return [(d, d, local_path(config.RAW_DIR, cell.id, d)) for d in ids]


def trial_todo(cell: LocalCell) -> Todo:
    """Each trial dish once, then the first one a second time."""
    ids = trial_ids()
    again = ids[0] + config.TRIAL_REPEAT
    calls = [(d, d, local_path(config.TRIAL_DIR, cell.id, d)) for d in ids]
    return [*calls, (again, ids[0], local_path(config.TRIAL_DIR, cell.id, again))]


class LocalGuard(runner.Guard):
    """The guard of the local cells: rule 4 takes the place of rule 2. Rules 1 and 3 hold."""

    def check_first_dishes(
        self, label: str, cell: runner.CellState, dish_id: str
    ) -> runner.Stop | None:
        # Fires once, when the record that completes the first dishes arrives (as rule 2).
        if dish_id in self.first and all(d in cell.status for d in self.first):
            mean = sum(cell.elapsed[d] for d in self.first) / len(self.first)
            if mean * config.SAMPLE_SIZE > config.TIME_LIMIT_S:
                detail = (
                    f"cell {label}: mean {mean:.1f} s per call over its first {len(self.first)} "
                    f"dishes times {config.SAMPLE_SIZE} is above {config.TIME_LIMIT_S} s"
                )
                return runner.Stop(config.EXIT_PAUSE, "time", detail)
        return None


def experiment_hashes() -> dict[str, str]:
    """sha256 of the files that define the local cells, under the names used in the run file."""
    paths = {
        "evaluation-protocol.md": config.PROTOCOL_FILE,
        "evaluation-amendments.md": config.AMENDMENTS_FILE,
        f"{config.LOCAL_PROMPT}.txt": config.PROMPTS_DIR / f"{config.LOCAL_PROMPT}.txt",
        "pool_ids.txt": config.POOL_FILE,
        "sample_ids.txt": config.SAMPLE_FILE,
    }
    return {name: sha256(path.read_bytes()) for name, path in paths.items()}


def run_info(root: Path, model_files: dict[str, str], version: str) -> dict:
    return {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "trial": root == config.TRIAL_DIR,
        "sdk_version": anthropic.__version__,
        "llama_cpp_release": config.LLAMA_CPP_RELEASE,
        "llama_server_version": version,
        "sha256": experiment_hashes(),
        "model_files": model_files,
        "server_args": {c.id: server_args(c, Path("<models>")) for c in config.LOCAL_CELLS},
        "request": {"max_tokens": config.MAX_TOKENS, **config.LOCAL_SAMPLING},
        "timeout_s": config.LOCAL_TIMEOUT_S,
        "mem_floor_bytes": config.MEM_FLOOR_BYTES,
        "time_limit_s": config.TIME_LIMIT_S,
    }


def check_run_info(path: Path, info: dict) -> None:
    """A restart must continue the same experiment: same files, models and server build."""
    recorded = json.loads(path.read_text())
    keys = ("sha256", "model_files", "llama_server_version")
    changed = [k for k in keys if recorded[k] != info[k]]
    if changed:
        raise runner.Refused(
            f"{', '.join(changed)} differ from {path}; a restart must continue the same experiment"
        )


def checked_sample_images(
    ids: list[str], sleep: Callable[[float], None]
) -> dict[str, runner.ImageProblem]:
    """Download every sample image before the first call; each must have the bytes the
    Sonnet P2 cell saw. Returns the dishes without a usable image, as the registered run does."""
    unavailable = runner.prefetch_images(ids, sleep)
    mismatched = []
    for dish_id in ids:
        if dish_id in unavailable:
            continue
        recorded = json.loads(runner.raw_path(*config.SONNET_P2, dish_id).read_text())
        if sha256(data.image_bytes(dish_id, sleep)) != recorded["image_sha256"]:
            mismatched.append(dish_id)
    if mismatched:
        raise runner.Refused(
            f"expected each image to have the sha256 of its {'/'.join(config.SONNET_P2)} "
            f"record, {len(mismatched)} differ: {', '.join(mismatched[:5])}"
        )
    return unavailable


def preflight(
    root: Path,
    models: Path,
    ack_halt: bool,
    sleep: Callable[[float], None],
    version: str,
) -> tuple[list[str], dict[str, runner.ImageProblem]]:
    """Every check before the first call. Returns the sample ids and the unusable images.
    Raises Refused."""
    halt = runner.halt_path()
    if halt.exists() and not ack_halt:
        raise runner.Refused(
            f"{halt} exists, a stop or pause was decided earlier:\n{halt.read_text()}"
            "read it, then pass --ack-halt to delete it and continue"
        )
    trial = root == config.TRIAL_DIR
    if not trial:
        expected = [p for c in config.LOCAL_CELLS for _, _, p in trial_todo(c)]
        done = sum(p.exists() for p in expected)
        if done < len(expected):
            raise runner.Refused(
                f"expected the trial to come first, {done} of its {len(expected)} records exist"
            )
    ids = runner.checked_sample()
    info = run_info(root, checked_model_files(models), version)
    info_path = root / config.LOCAL_RUN_FILE_NAME
    if info_path.exists():
        check_run_info(info_path, info)
    if trial:
        found = {d: runner.fetch_image(d, sleep) for d in trial_ids()}
        unavailable = {d: p for d, p in found.items() if p is not None}
    else:
        unavailable = checked_sample_images(ids, sleep)
    if halt.exists():  # only now: a refused start keeps the reason of the halt
        halt.unlink()
        print(f"removed {halt}")
    if not info_path.exists():
        data.atomic_write(info_path, (json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
    return ids, unavailable


def registered_cost(ids: list[str]) -> float:
    """Cost of the registered records: rule 1 sums over every record of the study."""
    return sum(
        config.cost_usd(model, *usage_tokens(record))
        for _, model, _, record in runner.read_records(ids)
    )


def run_session(
    client: anthropic.Anthropic,
    serve: Serve,
    cell: LocalCell,
    todo: Todo,
    guard: LocalGuard,
    unavailable: dict[str, runner.ImageProblem],
    root: Path,
    mem_available: Callable[[], int],
    sleep: Callable[[float], None],
) -> None:
    """One server start: the calls of todo in order, until a rule stops the run. Appends the
    session's peak memory and lowest MemAvailable to the sessions file."""
    prompt = runner.load_prompts()[config.LOCAL_PROMPT]
    started = datetime.now(UTC).isoformat(timespec="seconds")
    lowest, calls = None, 0
    with serve(cell) as peak:
        for key, dish_id, path in todo:
            if guard.stop is not None:
                break
            available = mem_available()  # rule 5: before each call, not before each retry
            lowest = available if lowest is None else min(lowest, available)
            if available < config.MEM_FLOOR_BYTES:
                detail = (
                    f"MemAvailable {available} bytes is below {config.MEM_FLOOR_BYTES} bytes "
                    f"before the call of {cell.id} {key}"
                )
                guard.decide(runner.Stop(config.EXIT_STOP, "memory", detail))
                break
            problem = unavailable.get(dish_id)
            if problem:
                record = runner.image_error_record(cell.id, prompt, dish_id, problem)
            else:
                image = data.image_bytes(dish_id, sleep)
                record = runner.make_record(client, cell.id, prompt, dish_id, image, sleep)
            content = json.dumps(record, indent=2, sort_keys=True) + "\n"
            data.atomic_write(path, content.encode())
            calls += 1
            guard.add(cell.id, cell.id, key, record)
        peak_bytes = peak()
    session = {
        "cell": cell.id,
        "started_utc": started,
        "ended_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "calls": calls,
        "peak_rss_bytes": peak_bytes,
        "lowest_mem_available_bytes": lowest,
    }
    with open(root / config.SESSIONS_FILE_NAME, "a") as f:
        f.write(json.dumps(session, sort_keys=True) + "\n")


def trial_projection() -> runner.Stop | None:
    """Rule of the trial: each cell's mean seconds per call over its trial calls, times 300."""
    for cell in config.LOCAL_CELLS:
        seconds = [json.loads(p.read_text())["elapsed_s"] for _, _, p in trial_todo(cell)]
        mean = sum(seconds) / len(seconds)
        if mean * config.SAMPLE_SIZE > config.TIME_LIMIT_S:
            detail = (
                f"cell {cell.id}: mean {mean:.1f} s per call over its {len(seconds)} trial calls "
                f"times {config.SAMPLE_SIZE} is above {config.TIME_LIMIT_S} s"
            )
            return runner.Stop(config.EXIT_PAUSE, "trial_time", detail)
    return None


def sessions(root: Path, cell_id: str) -> list[dict]:
    path = root / config.SESSIONS_FILE_NAME
    if not path.exists():
        return []
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    return [s for s in lines if s["cell"] == cell_id]


def reply_content(record: dict) -> object:
    return (record["response"] or {}).get("content")


def report(root: Path, todos: dict[str, Todo]) -> str:
    """Per cell: counts per status, seconds and tokens per call, memory, and for the trial
    whether the two replies to the repeated dish are equal. Nothing from the replies is shown."""
    lines = []
    for cell_id, todo in todos.items():
        records = {key: json.loads(p.read_text()) for key, _, p in todo if p.exists()}
        statuses = Counter(classify(r).status for r in records.values())
        seconds = [r["elapsed_s"] for r in records.values()]
        usage = [usage_tokens(r) for r in records.values()]
        runs = sessions(root, cell_id)
        peaks = [s["peak_rss_bytes"] for s in runs]
        lows = [s["lowest_mem_available_bytes"] for s in runs if s["lowest_mem_available_bytes"]]
        parts = [
            f"{cell_id}: {len(records)}/{len(todo)} recorded",
            ", ".join(f"{s} {statuses[s]}" for s in runner.STATUSES),
        ]
        if records:
            parts += [
                f"seconds per call mean {sum(seconds) / len(seconds):.1f} max {max(seconds):.1f}",
                f"input tokens mean {sum(a for a, _ in usage) / len(usage):.1f} "
                f"max {max(a for a, _ in usage)}",
                f"output tokens mean {sum(b for _, b in usage) / len(usage):.1f} "
                f"max {max(b for _, b in usage)}",
            ]
        if peaks:
            parts.append(f"peak resident memory {max(peaks)} bytes")
        if lows:
            parts.append(f"lowest MemAvailable {min(lows)} bytes")
        again = [key for key, _, _ in todo if key.endswith(config.TRIAL_REPEAT)]
        if again and again[0] in records:
            first = records[again[0].removesuffix(config.TRIAL_REPEAT)]
            same = reply_content(first) == reply_content(records[again[0]])
            parts.append(f"repeated dish replies equal: {'yes' if same else 'no'}")
        lines.append("; ".join(parts))
    return "\n".join(lines)


def execute(
    client: anthropic.Anthropic,
    serve: Serve,
    root: Path,
    ids: list[str],
    unavailable: dict[str, runner.ImageProblem],
    mem_available: Callable[[], int],
    sleep: Callable[[float], None],
) -> int:
    trial = root == config.TRIAL_DIR
    todos = {c.id: trial_todo(c) if trial else run_todo(c, ids) for c in config.LOCAL_CELLS}
    first = () if trial else tuple(ids[: config.PAUSE_AFTER_CALLS])  # rule 4 is not in the trial
    cells = {cell_id: runner.CellState() for cell_id in todos}
    guard = LocalGuard(first, {}, runner.halt_path(), cells=cells)
    guard.cost = registered_cost(ids)
    for cell_id, todo in todos.items():  # records of earlier invocations
        for key, _, path in todo:
            if path.exists():
                record = json.loads(path.read_text())
                guard.add(cell_id, cell_id, key, record, live=False)
    guard.decide(guard.check_cost())

    for cell in config.LOCAL_CELLS:  # a cell is finished before the next starts
        if guard.stop is not None:
            break
        todo = [t for t in todos[cell.id] if not t[2].exists()]
        if todo:
            run_session(client, serve, cell, todo, guard, unavailable, root, mem_available, sleep)
    if trial and guard.stop is None:
        guard.decide(trial_projection())

    print(report(root, todos))
    if guard.stop is None:
        print("finished")
        return 0
    stop = guard.stop
    print(
        f"halted by rule {stop.rule}, exit code {stop.exit_code}: {stop.detail}; "
        f"marker {guard.halt_file}"
    )
    return stop.exit_code


def run_local(
    client: anthropic.Anthropic,
    serve: Serve,
    models: Path,
    *,
    trial: bool = False,
    ack_halt: bool = False,
    version: str = "",
    sleep: Callable[[float], None] = time.sleep,
    mem_available: Callable[[], int] = read_mem_available,
) -> int:
    """Exit code: 0 finished, 2 stopped or refused to start, 3 paused."""
    root = config.TRIAL_DIR if trial else config.RAW_DIR
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = config.RAW_DIR / config.LOCK_FILE_NAME  # one lock for every run of the study
    with open(lock_path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"refusing to start: {lock_path} is held by another run")
            return config.EXIT_REFUSED
        try:
            ids, unavailable = preflight(root, models, ack_halt, sleep, version)
        except runner.Refused as e:
            print(f"refusing to start: {e}")
            return config.EXIT_REFUSED
        return execute(client, serve, root, ids, unavailable, mem_available, sleep)


def dry_run_report() -> str:
    """The plan of the local cells: no file is hashed, no server started, nothing called."""
    ids = sampler.read_ids(config.SAMPLE_FILE)
    lines = [
        f"llama.cpp {config.LLAMA_CPP_RELEASE}, base URL {config.LOCAL_BASE_URL}",
        f"request: max_tokens {config.MAX_TOKENS}, {config.LOCAL_SAMPLING}, "
        f"prompt {config.LOCAL_PROMPT}, timeout {config.LOCAL_TIMEOUT_S:.0f} s",
        f"trial dishes: {', '.join(trial_ids())}, then the first again",
        f"sample dishes: {len(ids)}",
    ]
    for cell in config.LOCAL_CELLS:
        lines.append(f"{cell.id}: llama-server {' '.join(server_args(cell, Path('<models>')))}")
    lines.append(
        f"rule 4: pause when the mean of the first {config.PAUSE_AFTER_CALLS} calls times "
        f"{config.SAMPLE_SIZE} is above {config.TIME_LIMIT_S} s; rule 5: stop when MemAvailable "
        f"is below {config.MEM_FLOOR_BYTES} bytes"
    )
    return "\n".join(lines)
