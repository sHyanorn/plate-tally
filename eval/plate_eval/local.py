"""Amendments 1 to 3: the local cells on llama-server, their trials, stop rules 4 to 6, the
early end of a cell with more than 15 records not ok, and the cell of amendment 3 with its own
run files.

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
from typing import NamedTuple

import anthropic

from plate_eval import config, data, runner, sampler
from plate_eval.config import LocalCell
from plate_eval.data import sha256
from plate_eval.parse import classify, usage_tokens


class Server(NamedTuple):
    """A started llama-server, as a session sees it."""

    poll: Callable[[], int | None]  # its exit code, None while it runs
    peak: Callable[[], int]  # its peak resident memory so far, in bytes; only while it runs


Serve = Callable[[LocalCell], AbstractContextManager[Server]]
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
    """sha256 of the model files by name, each file read once: the cell of amendment 3 shares
    Qwen's. Raises Refused on a missing file or other bytes."""
    found = {}
    for cell in config.LOCAL_CELLS:
        for name, expected in (
            (cell.model_file, cell.model_sha256),
            (cell.mmproj_file, cell.mmproj_sha256),
        ):
            path = models / name
            if name not in found:
                if not path.is_file():
                    raise runner.Refused(f"expected the model file {path}, it does not exist")
                found[name] = file_sha256(path)
            if found[name] != expected:
                raise runner.Refused(f"{path}: expected sha256 {expected}, got {found[name]}")
    return found


def meminfo_value(text: str, key: str) -> int:
    """A kB line of /proc/meminfo or /proc/<pid>/status, in bytes."""
    for line in text.splitlines():
        if line.startswith(f"{key}:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError(f"expected a {key} line, found none in:\n{text}")


def read_mem_available() -> int:
    return meminfo_value(Path("/proc/meminfo").read_text(), "MemAvailable")


def get_json(path: str) -> dict:
    with urllib.request.urlopen(f"{config.LOCAL_BASE_URL}{path}", timeout=5) as r:
        return json.load(r)


def wait_until_serving(
    process: subprocess.Popen, alias: str, sleep: Callable[[float], None] = time.sleep
) -> None:
    """Returns once the model is loaded and the server lists the alias. /health decides: it
    answers 503 until the model is loaded, while some builds answer /v1/models during loading."""
    deadline = time.monotonic() + config.SERVER_START_TIMEOUT_S
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"llama-server exited with code {process.returncode} before serving {alias}; "
                f"its log is in {config.CACHE_DIR / 'llama-server'}"
            )
        try:
            get_json("/health")
            body = get_json("/v1/models")
        except (OSError, http.client.HTTPException, ValueError):  # not listening yet, or loading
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
def llama_server(binary: Path, models: Path, cell: LocalCell) -> Iterator[Server]:
    """llama-server for one cell, stopped when the block ends."""
    log_dir = config.CACHE_DIR / "llama-server"
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / f"{cell.id}.log", "ab") as log:
        command = [str(binary), *server_args(cell, models)]
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_until_serving(process, cell.id)
            status = Path(f"/proc/{process.pid}/status")
            yield Server(process.poll, lambda: meminfo_value(status.read_text(), "VmHWM"))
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
    """The guard of the local cells: rule 4 takes the place of rule 2, rules 1 and 3 hold, and
    rule 6 follows them (amendment 2)."""

    def ended(self, cell_id: str) -> bool:
        """Amendment 2: more than 15 records not ok end the cell; it makes no further call."""
        statuses = self.cells[cell_id].status.values()
        return sum(s != "ok" for s in statuses) > config.BAR_MAX_NOT_OK

    def check_cell(self, label: str, cell: runner.CellState, dish_id: str) -> runner.Stop | None:
        return super().check_cell(label, cell, dish_id) or self.check_early_end(label, cell)

    def check_early_end(self, label: str, cell: runner.CellState) -> runner.Stop | None:
        # Rule 6. Only the record that ends a cell gets here with ended() true, since an ended
        # cell makes no further call, and records of earlier invocations never get here.
        if not self.ended(label):
            return None
        counts = Counter(cell.status.values())
        bad = counts["error"] + counts["refusal"] + counts["substituted"]
        order = list(self.cells)  # the order of config.LOCAL_CELLS
        following = order[order.index(label) + 1 :]
        if bad and following:
            detail = (
                f"cell {label} ended after {len(cell.status)} records with error "
                f"{counts['error']}, refusal {counts['refusal']} and substituted "
                f"{counts['substituted']}; {following[0]} has not started"
            )
            return runner.Stop(config.EXIT_PAUSE, "early_end", detail)
        return None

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


def amendment_text(heading: str) -> bytes:
    """One amendment, from its heading to the next amendment. Amendments are appended to one
    file, and a later one must not change what defines these cells."""
    text = config.AMENDMENTS_FILE.read_text()
    start = text.find(heading)
    if start == -1:
        raise ValueError(f"expected a {heading!r} heading in {config.AMENDMENTS_FILE}, found none")
    end = text.find("\n## Amendment ", start + len(heading))
    return text[start : None if end == -1 else end].rstrip().encode()


def experiment_hashes(amendment: str, trial: bool) -> dict[str, str]:
    """sha256 of what defines the cells of an amendment, under the names used in its run file.
    The trial of amendment 1 ran before amendment 2, so its run file holds amendment 1 only
    (amendment 2, What is published)."""
    paths = {
        "evaluation-protocol.md": config.PROTOCOL_FILE,
        f"{config.LOCAL_PROMPT}.txt": config.PROMPTS_DIR / f"{config.LOCAL_PROMPT}.txt",
        "pool_ids.txt": config.POOL_FILE,
        "sample_ids.txt": config.SAMPLE_FILE,
    }
    hashes = {name: sha256(path.read_bytes()) for name, path in paths.items()}
    return hashes | {
        f"evaluation-amendments.md#{key}": sha256(amendment_text(config.AMENDMENT_HEADINGS[key]))
        for key in config.RUN_FILE_AMENDMENTS[amendment, trial]
    }


def amendments() -> list[str]:
    """The amendments that define local cells, in the order of their cells."""
    return list(dict.fromkeys(c.amendment for c in config.LOCAL_CELLS))


def amendment_cells(amendment: str) -> list[LocalCell]:
    return [c for c in config.LOCAL_CELLS if c.amendment == amendment]


def run_file(root: Path, amendment: str) -> Path:
    return root / config.LOCAL_RUN_FILES[amendment]


def run_info(root: Path, model_files: dict[str, str], version: str, amendment: str) -> dict:
    """The run file of the cells of one amendment: only their server flags and model files."""
    trial = root == config.TRIAL_DIR
    cells = amendment_cells(amendment)
    names = {name for c in cells for name in (c.model_file, c.mmproj_file)}
    return {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "trial": trial,
        "sdk_version": anthropic.__version__,
        "llama_cpp_release": config.LLAMA_CPP_RELEASE,
        "llama_server_version": version,
        "sha256": experiment_hashes(amendment, trial),
        "model_files": {name: sha for name, sha in model_files.items() if name in names},
        "server_args": {c.id: server_args(c, Path("<models>")) for c in cells},
        "request": {"max_tokens": config.MAX_TOKENS, **config.LOCAL_SAMPLING},
        "timeout_s": config.LOCAL_TIMEOUT_S,
        "mem_floor_bytes": config.MEM_FLOOR_BYTES,
        "time_limit_s": config.TIME_LIMIT_S,
    }


def check_run_info(path: Path, info: dict) -> None:
    """A restart must continue the same experiment: every entry of the run file but its date
    (files, models, server build and flags, request, SDK, timeout and limits)."""
    recorded = json.loads(path.read_text())
    changed = [k for k in info if k != "utc" and recorded.get(k) != info[k]]
    if changed:
        raise runner.Refused(
            f"{', '.join(changed)} differ from {path}; a restart must continue the same experiment"
        )


def checked_sample_images(ids: list[str], sleep: Callable[[float], None]) -> None:
    """Download every sample image before the first call; each must have the bytes the
    Sonnet P2 cell saw. Any other case refuses the start and the owner decides (amendment 1,
    Calls)."""
    sonnet = "/".join(config.SONNET_P2)
    missing = [d for d in ids if not runner.raw_path(*config.SONNET_P2, d).exists()]
    if missing:
        raise runner.Refused(
            f"expected a {sonnet} record of every sample dish, {len(missing)} have none: "
            f"{', '.join(missing[:5])}"
        )
    unavailable = runner.prefetch_images(ids, sleep)
    if unavailable:
        shown = "; ".join(f"{d}: {p.message}" for d, p in list(unavailable.items())[:5])
        raise runner.Refused(
            f"expected all {len(ids)} sample images, {len(unavailable)} cannot be used: {shown}"
        )
    mismatched = []
    for dish_id in ids:
        recorded = json.loads(runner.raw_path(*config.SONNET_P2, dish_id).read_text())
        if sha256(data.image_bytes(dish_id, sleep)) != recorded["image_sha256"]:
            mismatched.append(dish_id)
    if mismatched:
        raise runner.Refused(
            f"expected each image to have the sha256 of its {sonnet} record, "
            f"{len(mismatched)} differ: {', '.join(mismatched[:5])}"
        )


def preflight(
    root: Path,
    models: Path,
    ack_halt: bool,
    sleep: Callable[[float], None],
    version: str,
) -> tuple[list[str], dict[str, runner.ImageProblem]]:
    """Every check before the first call. Returns the sample ids and the unusable trial images
    (a sample image must be usable). Raises Refused."""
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
        # The trial's rule holds even when its invocation ended before checking it: no sample
        # dish is called until the owner decides (--ack-halt).
        slow = trial_projection()
        if slow is not None and not ack_halt:
            raise runner.Refused(f"{slow.detail}; the owner decides, then pass --ack-halt")
    ids = runner.checked_sample()
    # b12927 prints "version: 1.1.0-dev (build 12927, commit 765002119)"
    release = config.LLAMA_CPP_RELEASE.removeprefix("b")
    build = f"build {release}, commit {config.LLAMA_CPP_COMMIT[:7]}"
    if build not in version:
        raise runner.Refused(
            f"expected llama-server {config.LLAMA_CPP_RELEASE}, commit {config.LLAMA_CPP_COMMIT}; "
            f"its --version says: {version!r}"
        )
    model_files = checked_model_files(models)
    infos = {run_file(root, a): run_info(root, model_files, version, a) for a in amendments()}
    for path, info in infos.items():  # each amendment's cells continue only their experiment
        if path.exists():
            check_run_info(path, info)
    unavailable: dict[str, runner.ImageProblem] = {}
    if trial:
        found = {d: runner.fetch_image(d, sleep) for d in trial_ids()}
        unavailable = {d: p for d, p in found.items() if p is not None}
    else:
        checked_sample_images(ids, sleep)
    if halt.exists():  # only now: a refused start keeps the reason of the halt
        halt.unlink()
        print(f"removed {halt}")
    for path, info in infos.items():
        if not path.exists():
            data.atomic_write(path, (json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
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
    session's peak memory and lowest MemAvailable to the sessions file, also when the session
    ends in an exception. Raises RuntimeError when the server exits during the cell."""
    prompt = runner.load_prompts()[config.LOCAL_PROMPT]
    started = datetime.now(UTC).isoformat(timespec="seconds")
    lowest, calls = None, 0
    with serve(cell) as server:
        peak = server.peak()  # VmHWM only grows; it is read while the server runs
        try:
            for key, dish_id, path in todo:
                # An ended cell makes no further call: neither rule 5 nor the server is read.
                if guard.stop is not None or guard.ended(cell.id):
                    break
                code = server.poll()
                if code is not None:  # every call from now on would be a connection error
                    raise RuntimeError(
                        f"expected llama-server to run until {cell.id} ends, it exited with "
                        f"code {code} before the call of {key}; its log is in "
                        f"{config.CACHE_DIR / 'llama-server'}"
                    )
                peak = server.peak()
                available = mem_available()  # rule 5: before each call, not before each retry
                lowest = available if lowest is None else min(lowest, available)
                if available < config.MEM_FLOOR_BYTES:
                    detail = (
                        f"MemAvailable {available} bytes is below {config.MEM_FLOOR_BYTES} "
                        f"bytes before the call of {cell.id} {key}"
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
            if server.poll() is None:
                peak = server.peak()
        finally:
            session = {
                "cell": cell.id,
                "started_utc": started,
                "ended_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                "calls": calls,
                "peak_rss_bytes": peak,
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


def report(root: Path, todos: dict[str, Todo]) -> str:
    """Per cell: counts per status, seconds per call, tokens per reply, memory, and for the trial
    whether the two replies to the repeated dish are equal. Nothing from the replies is shown."""
    lines = []
    amendment = {c.id: c.amendment for c in config.LOCAL_CELLS}
    for cell_id, todo in todos.items():
        records = {key: json.loads(p.read_text()) for key, _, p in todo if p.exists()}
        statuses = Counter(classify(r).status for r in records.values())
        seconds = [r["elapsed_s"] for r in records.values()]
        usage = [usage_tokens(r) for r in records.values() if r["response"] is not None]
        runs = sessions(root, cell_id)
        peaks = [s["peak_rss_bytes"] for s in runs]
        lows = [s["lowest_mem_available_bytes"] for s in runs if s["lowest_mem_available_bytes"]]
        parts = [
            f"{cell_id}: {len(records)}/{len(todo)} recorded",
            ", ".join(f"{s} {statuses[s]}" for s in runner.STATUSES),
        ]
        if seconds:
            parts.append(
                f"seconds per call mean {sum(seconds) / len(seconds):.1f} max {max(seconds):.1f}"
            )
        if usage:  # a record without a reply has no tokens to count
            parts += [
                f"input tokens mean {sum(a for a, _ in usage) / len(usage):.1f} "
                f"max {max(a for a, _ in usage)}",
                f"output tokens mean {sum(b for _, b in usage) / len(usage):.1f} "
                f"max {max(b for _, b in usage)}",
            ]
        if peaks:
            parts.append(f"peak resident memory {max(peaks)} bytes")
        if lows:
            parts.append(f"lowest MemAvailable {min(lows)} bytes")
        not_ok = len(records) - statuses["ok"]
        if not_ok > config.BAR_MAX_NOT_OK:
            parts.append(f"ended under amendment 2 after {len(records)} records, {not_ok} not ok")
        if amendment[cell_id] == "amendment-3":  # R of the amendment: a count only
            removed = sum(classify(r).block_removed for r in records.values())
            parts.append(f"empty thinking block removed from {removed} of {len(records)} records")
        again = [key for key, _, _ in todo if key.endswith(config.TRIAL_REPEAT)]
        if again and again[0] in records:
            replies = [
                records[key]["response"]
                for key in (again[0].removesuffix(config.TRIAL_REPEAT), again[0])
            ]
            same = "n/a"  # unless both calls have a reply
            if None not in replies:
                same = "yes" if replies[0]["content"] == replies[1]["content"] else "no"
            parts.append(f"repeated dish replies equal: {same}")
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
        if todo and not guard.ended(cell.id):  # an ended cell starts no server (amendment 2)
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
    version: str,  # what llama-server --version printed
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
    lines.append(
        f"amendment 2: a cell ends when more than {config.BAR_MAX_NOT_OK} of its records are not "
        "ok; rule 6: pause before the next cell when an ended cell has an error, refusal or "
        "substituted record"
    )
    lines.append(
        "amendment 3: an empty thinking block at the start of a reply is removed before the text "
        f"is stripped, for every cell but {config.QWEN_CELL.id}"
    )
    return "\n".join(lines)
