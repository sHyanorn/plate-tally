"""Amendment 6: large meals. The trial and the run of Claude Sonnet 5.5 with p2 and p3 on L300
and with p3 on the sample, rule 14 (the cost of the amendment's calls, reserved before each
call), rule 15 (a refusal of the key, the account or its limits stops the run without a record)
and the trial check.

Calls go through the SDK of the registered run with the protocol's request, which the app sends
too, up to 4 at a time inside a cell, as the protocol says. Records keep the protocol's shape, so
classify and the scorer read them as they read the registered ones."""

import fcntl
import json
import math
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import ClassVar

import anthropic

from plate_eval import config, data, kimi, local, runner, sampler
from plate_eval.data import sha256
from plate_eval.parse import classify, usage_tokens

MODEL = config.LARGE_MODEL
Cell = tuple[str, str]  # (set, prompt); set is "large" (L300) or "original" (the sample)
# Amendment 6, Cost: Claude Sonnet 5.5's P2 calls on the sample, 566 input tokens each and 121
# output tokens on average, 142.7 on its 47 dishes of at least 450 kcal.
P2_INPUT_TOKENS = 566
OUTPUT_TOKENS = {"original": 121, "large": 143}
PRICE_AGE_MAX = timedelta(hours=24)  # "just before the run": the price page read within a day


def label(cell: Cell) -> str:
    return "/".join(cell)


def cell_path(root: Path, cell: Cell, key: str) -> Path:
    return root / config.LARGE_ROOT / cell[0] / cell[1] / f"{key}.json"


def checked_large_sample() -> list[str]:
    """L300, refused unless it equals the registered draw from its pool."""
    ids = sampler.read_ids(config.LARGE_SAMPLE_FILE)
    drawn = sampler.draw_large_sample(sampler.read_ids(config.LARGE_POOL_FILE))
    if ids != drawn:
        raise runner.Refused(
            f"{config.LARGE_SAMPLE_FILE.name} differs from the draw of "
            f"{config.LARGE_POOL_FILE.name}: {len(set(ids) ^ set(drawn))} ids differ"
        )
    return ids


def trial_ids() -> list[str]:
    """The first dishes of the pool of L300, in sorted order, that are not in L300."""
    large = set(sampler.read_ids(config.LARGE_SAMPLE_FILE))
    pool = sorted(sampler.read_ids(config.LARGE_POOL_FILE))
    return [d for d in pool if d not in large][: config.TRIAL_SIZE]


def trial_todo() -> local.Todo:
    """p3 on each trial dish once, then on the first one a second time."""
    ids = trial_ids()
    calls = [(d, d) for d in ids] + [(ids[0] + config.TRIAL_REPEAT, ids[0])]
    return [(key, d, cell_path(config.TRIAL_DIR, config.LARGE_TRIAL_CELL, key)) for key, d in calls]


def run_todos(original: list[str], large: list[str]) -> dict[Cell, local.Todo]:
    """Each cell's calls, the cells in run order."""
    ids = {"original": original, "large": large}
    return {
        cell: [(d, d, cell_path(config.RAW_DIR, cell, d)) for d in ids[cell[0]]]
        for cell in config.LARGE_CELLS
    }


def records_of(todo: local.Todo) -> dict[str, dict]:
    return {key: json.loads(path.read_text()) for key, _, path in todo if path.exists()}


def worst_case(input_tokens: int, model: str = MODEL) -> float:
    """A call of the model with these input tokens and its request's max_tokens of output."""
    return config.cost_usd(model, input_tokens, runner.model_params(model)["max_tokens"])


def cost(record: dict) -> float:
    """Rule 14 (and rule 16 of amendment 7): a reply at its usage and its model's prices; a call
    that ended without an HTTP status, which may have been billed, at the worst case of
    LARGE_INPUT_BOUND input tokens."""
    if kimi.unanswered(record):
        return worst_case(config.LARGE_INPUT_BOUND, record["model"])
    return config.cost_usd(record["model"], *usage_tokens(record))


@dataclass
class LargeGuard(runner.Guard):
    """Rule 14 in place of rule 1, and rule 3. It is given no first dishes, so rule 2 is never
    checked. Before each call the call's worst case is reserved, at the prices of the model
    called, so the calls in flight are counted too."""

    reserved: float = 0.0
    largest_input: int = 0
    model: str = MODEL  # of the calls this invocation makes
    cap: float = field(default_factory=lambda: config.LARGE_COST_CAP_USD)
    amendment: ClassVar[str] = "amendment 6"

    def record_cost(self, model: str, record: dict) -> float:
        self.largest_input = max(self.largest_input, usage_tokens(record)[0])
        return cost(record)

    def check_cost(self) -> runner.Stop | None:
        if self.cost > self.cap:
            detail = (
                f"cost {self.cost:.4f} USD of the records of {self.amendment} is above "
                f"{self.cap:.2f} USD"
            )
            return runner.Stop(config.EXIT_STOP, "cost", detail)
        return None

    def reserve(self) -> float | None:
        """Before a call: its worst case, or None when the run has stopped or the call could
        bring the cost above the cap, which stops the run without the call."""
        with self.lock:
            if self.stop is not None:
                return None
            worst = worst_case(max(config.LARGE_INPUT_BOUND, self.largest_input), self.model)
            if self.cost + self.reserved + worst > self.cap:
                detail = (
                    f"cost {self.cost:.4f} USD of the records of {self.amendment}, "
                    f"{self.reserved:.4f} USD reserved for the calls in flight and {worst:.4f} "
                    f"USD for the next call could be above {self.cap:.2f} USD"
                )
                self.decide(runner.Stop(config.EXIT_STOP, "cost", detail))
                return None
            self.reserved += worst
            return worst

    def release(self, worst: float) -> None:
        with self.lock:
            self.reserved -= worst

    def refuse(self, stop: runner.Stop) -> None:
        with self.lock:
            self.decide(stop)


def run_cell(
    client: anthropic.Anthropic,
    secret: str,
    guard: LargeGuard,
    name: str,
    prompt_id: str,
    todo: local.Todo,
    workers: int,
    sleep: Callable[[float], None],
) -> None:
    """The calls of one cell, named as the guard's cells are, with the guard's model."""
    prompt = runner.read_prompt(prompt_id)

    def work(call: tuple[str, str, Path]) -> None:
        key, dish_id, path = call
        if guard.stopped.is_set() or path.exists():  # a recorded call is never repeated
            return
        try:
            worst = guard.reserve()
            if worst is None:
                return
            try:
                image = data.image_bytes(dish_id, sleep)
                record = runner.make_record(client, guard.model, prompt, dish_id, image, sleep)
                refusal = kimi.platform_refusal(record, config.LARGE_REFUSAL_STATUSES)
                if refusal is not None:  # rule 15: no record
                    guard.refuse(refusal)
                    return
                content = json.dumps(record, indent=2, sort_keys=True) + "\n"
                if secret in content or json.dumps(secret)[1:-1] in content:
                    raise RuntimeError(
                        f"the key appears in the record of {key}; it was not written"
                    )
                data.atomic_write(path, content.encode())
                guard.add(name, guard.model, key, record)
            finally:
                guard.release(worst)
        except BaseException:
            guard.stopped.set()  # a crash must not leave the other workers calling the API
            raise

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, [c for c in todo if not c[2].exists()]))


def trial_check() -> runner.Stop | None:
    """Amendment 6, Trial: the trial's cost plus the run's calls times its mean cost per call
    that may have been billed, against the cap of rule 14. Without a reply the cost per call is
    unknown and the check fires."""
    records = list(records_of(trial_todo()).values())
    billed = [cost(r) for r in records if r["response"] is not None or kimi.unanswered(r)]
    if not any(r["response"] is not None for r in records):
        detail = f"none of the {len(records)} trial calls returned a reply"
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    total, mean = sum(map(cost, records)), sum(billed) / len(billed)
    calls = len(config.LARGE_CELLS) * config.SAMPLE_SIZE
    projected = total + calls * mean
    if projected > config.LARGE_COST_CAP_USD:
        detail = (
            f"trial cost {total:.4f} USD plus {calls} times its mean of {mean:.6f} USD per call "
            f"that may have been billed is {projected:.4f} USD, above "
            f"{config.LARGE_COST_CAP_USD:.2f} USD"
        )
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    return None


def checked_prices(
    read_utc: str, prices: str, now: datetime, model: str = MODEL, amendment: str = "amendment 6"
) -> str:
    """The reading of the price page just before the start: the time, as given, and the input
    and output prices it showed for the model called, which must be the amendment's. Raises
    Refused."""
    try:
        read = datetime.fromisoformat(read_utc)
    except ValueError:
        read = None
    if read is None or read.utcoffset() != timedelta(0):
        raise runner.Refused(f"expected a UTC time such as 2026-12-18T01:02:03Z, got {read_utc!r}")
    if not timedelta(0) <= now - read <= PRICE_AGE_MAX:
        raise runner.Refused(
            f"expected the price page read within the last {PRICE_AGE_MAX} before the start, "
            f"read at {read_utc}, now {now.isoformat(timespec='seconds')}"
        )
    expected = config.PRICES[model]
    try:
        seen = tuple(float(p) for p in prices.split(","))
    except ValueError:
        seen = ()
    if seen != expected:
        raise runner.Refused(
            f"expected the prices of {model} to be {expected[0]:g},{expected[1]:g} USD per "
            f"million input and output tokens, as {amendment} registers them, got {prices!r}; "
            "the owner decides"
        )
    return read_utc


def experiment_hashes() -> dict[str, str]:
    """sha256 of what defines the cells of amendment 6, under the names used in its run file."""
    paths = {
        "evaluation-protocol.md": config.PROTOCOL_FILE,
        **{f"{p}.txt": config.PROMPTS_DIR / f"{p}.txt" for p in config.LARGE_PROMPTS},
        "pool_ids.txt": config.POOL_FILE,
        "sample_ids.txt": config.SAMPLE_FILE,
        "large_pool_ids.txt": config.LARGE_POOL_FILE,
        "large_pool_images.tsv": config.LARGE_IMAGES_FILE,
        "large_sample_ids.txt": config.LARGE_SAMPLE_FILE,
    }
    hashes = {name: sha256(path.read_bytes()) for name, path in paths.items()}
    return hashes | {  # amendment 3: the step of the reply handling
        f"evaluation-amendments.md#{key}": sha256(
            data.amendment_text(config.AMENDMENT_HEADINGS[key])
        )
        for key in ("amendment-3", "amendment-6")
    }


def run_info(trial: bool, prices_read_utc: str) -> dict:
    """The run file: everything a restart must find unchanged, the date and the price reading."""
    return {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "trial": trial,
        "sdk_version": anthropic.__version__,
        "base_url": config.LARGE_BASE_URL,
        "request": {"model": MODEL, **runner.model_params(MODEL)},
        "timeout_s": config.TIMEOUT_S,
        "workers_per_cell": 1 if trial else config.WORKERS_PER_CELL,
        "prices_usd_per_million_tokens": list(config.PRICES[MODEL]),
        "prices_registered": config.LARGE_PRICES_READ,
        "prices_read_utc": prices_read_utc,
        "cost_cap_usd": config.LARGE_COST_CAP_USD,
        "input_bound_tokens": config.LARGE_INPUT_BOUND,
        "sha256": experiment_hashes(),
    }


def check_run_info(path: Path, info: dict) -> None:
    """A restart continues the same experiment: every entry but the date and the price reading,
    which each invocation makes again."""
    recorded = json.loads(path.read_text())
    changed = [
        k for k in info if k not in ("utc", "prices_read_utc") and recorded.get(k) != info[k]
    ]
    if changed:
        raise runner.Refused(
            f"{', '.join(changed)} differ from {path}; a restart must continue the same experiment"
        )


def checked_large_images(ids: list[str], sleep: Callable[[float], None]) -> None:
    """Download each image before the first call; it must have the sha256 that the pool build
    recorded. Any other case refuses the start and the owner decides."""
    recorded = sampler.read_images(config.LARGE_IMAGES_FILE)
    problems = []
    for dish_id in ids:
        if dish_id not in recorded:
            problems.append(f"{dish_id} has no row")
            continue
        problem = runner.fetch_image(dish_id, sleep)
        if problem is not None:
            problems.append(f"{dish_id}: {problem.message}")
        elif sha256(data.image_bytes(dish_id, sleep)) != recorded[dish_id][0]:
            problems.append(f"{dish_id} differs")
    if problems:
        raise runner.Refused(
            f"expected each image to have the sha256 in {config.LARGE_IMAGES_FILE.name}, "
            f"{len(problems)} do not: {'; '.join(problems[:5])}"
        )


def preflight(
    trial: bool, ack_halt: bool, prices_read_utc: str, sleep: Callable[[float], None]
) -> tuple[list[str], list[str]]:
    """Every check before the first call. Returns the sample and L300. Raises Refused."""
    halt = runner.halt_path()
    if halt.exists() and not ack_halt:
        raise runner.Refused(
            f"{halt} exists, a stop or pause was decided earlier:\n{halt.read_text()}"
            "read it, then pass --ack-halt to delete it and continue"
        )
    if not trial:
        expected = trial_todo()
        done = sum(path.exists() for _, _, path in expected)
        if done < len(expected):
            raise runner.Refused(
                f"expected the trial to come first, {done} of its {len(expected)} records exist"
            )
        held = trial_check()  # holds even when the trial's invocation ended before checking it
        if held is not None and not ack_halt:
            raise runner.Refused(f"{held.detail}; the owner decides, then pass --ack-halt")
    original, large = runner.checked_sample(), checked_large_sample()
    changed = kimi.changed_counts(original)  # p2 on the sample is reused: it must be as published
    if changed:
        raise runner.Refused(
            "expected the published cells to keep their counts, tokens and cost:\n"
            + "\n".join(changed)
        )
    path = (config.TRIAL_DIR if trial else config.RAW_DIR) / config.LARGE_RUN_FILE
    info = run_info(trial, prices_read_utc)
    if path.exists():
        check_run_info(path, info)
    if trial:
        checked_large_images(trial_ids(), sleep)
    else:
        local.checked_sample_images(original, sleep)
        checked_large_images(large, sleep)
    if halt.exists():  # only now: a refused start keeps the reason of the halt
        print(f"removed {halt}, which read:\n{halt.read_text()}", end="")
        halt.unlink()
    if not path.exists():
        data.atomic_write(path, (json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
    return original, large


def spread(name: str, values: list[float]) -> str:
    return f"{name} mean {sum(values) / len(values):.1f} max {max(values):g}"


def cell_line(name: str, todo: local.Todo) -> str:
    """Counts per status, cost, tokens and seconds of a cell's records; nothing from the
    replies."""
    records = records_of(todo)
    statuses = Counter(classify(r).status for r in records.values())
    parts = [
        f"{name}: {len(records)}/{len(todo)} recorded",
        ", ".join(f"{s} {statuses[s]}" for s in runner.STATUSES),
        f"cost {sum(map(cost, records.values())):.4f} USD",
    ]
    answered = [r for r in records.values() if r["response"] is not None]
    if answered:
        parts.append(spread("input tokens", [usage_tokens(r)[0] for r in answered]))
        parts.append(spread("output tokens", [usage_tokens(r)[1] for r in answered]))
    if records:
        parts.append(spread("seconds", [r["elapsed_s"] for r in records.values()]))
    return "; ".join(parts)


def repeated_equal(todo: local.Todo) -> str:
    """Whether the two replies to the trial's repeated dish have equal content blocks; n/a
    unless both calls have a reply."""
    records = records_of(todo)
    again = todo[-1][0]
    replies = [records[again.removesuffix(config.TRIAL_REPEAT)]["response"]]
    replies.append(records[again]["response"])
    if None in replies:
        return "n/a"
    return "yes" if replies[0]["content"] == replies[1]["content"] else "no"


def report(todos: dict[Cell, local.Todo], trial: bool) -> str:
    """Per cell: counts per status, tokens, cost and seconds; for the trial its projection and
    whether the two replies to the repeated dish are equal. Nothing from the replies."""
    lines = [cell_line(f"{'trial ' if trial else ''}{label(c)}", t) for c, t in todos.items()]
    if trial:
        todo = next(iter(todos.values()))
        if all(path.exists() for _, _, path in todo):
            lines.append(f"repeated dish replies equal: {repeated_equal(todo)}")
            held = trial_check()
            lines.append(f"trial check: {'passed' if held is None else held.detail}")
    return "\n".join(lines)


def execute(
    client: anthropic.Anthropic,
    secret: str,
    trial: bool,
    original: list[str],
    large: list[str],
    sleep: Callable[[float], None],
) -> int:
    runs = run_todos(original, large)
    todos = {config.LARGE_TRIAL_CELL: trial_todo()} if trial else runs
    others = runs if trial else {config.LARGE_TRIAL_CELL: trial_todo()}
    cells = {label(c): runner.CellState() for c in todos}
    guard = LargeGuard((), {}, runner.halt_path(), cells=cells)
    for todo in others.values():  # rule 14 counts the trial and the run
        guard.cost += sum(guard.record_cost(MODEL, r) for r in records_of(todo).values())
    for cell, todo in todos.items():  # records of earlier invocations
        for key, record in records_of(todo).items():
            guard.add(label(cell), MODEL, key, record, live=False)
    guard.decide(guard.check_cost())

    workers = 1 if trial else config.WORKERS_PER_CELL  # the trial's repeated call comes last
    for cell, todo in todos.items():
        if guard.stop is not None:
            break
        run_cell(client, secret, guard, label(cell), cell[1], todo, workers, sleep)
    if trial and guard.stop is None and all(path.exists() for _, _, path in trial_todo()):
        guard.decide(trial_check())

    print(report(todos, trial))
    print(f"rule 14 sum of the trial and the run: {guard.cost:.4f} USD")
    if guard.stop is not None:
        stop = guard.stop
        print(
            f"halted by rule {stop.rule}, exit code {stop.exit_code}: {stop.detail}; "
            f"marker {guard.halt_file}"
        )
        return stop.exit_code
    print("finished")
    return 0


def run_large(
    client: anthropic.Anthropic,
    secret: str,
    *,
    prices_read_utc: str,
    trial: bool = False,
    ack_halt: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Exit code: 0 finished, 2 stopped or refused to start, 3 paused. secret is the key: a
    record that holds it is not written."""
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = config.RAW_DIR / config.LOCK_FILE_NAME  # one lock for every run of the study
    with open(lock_path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"refusing to start: {lock_path} is held by another run")
            return config.EXIT_REFUSED
        try:
            original, large = preflight(trial, ack_halt, prices_read_utc, sleep)
        except runner.Refused as e:
            print(f"refusing to start: {e}")
            return config.EXIT_REFUSED
        return execute(client, secret, trial, original, large, sleep)


def expected_tokens(cell: Cell) -> tuple[int, int]:
    """Amendment 6, Cost: p2's measured input tokens, p3's with its added characters at the
    protocol's 3 characters per token, and p2's mean output on the set's kind of dishes."""
    extra = 0
    if cell[1] == "p3":
        texts = [runner.read_prompt(p).text for p in config.LARGE_PROMPTS]
        extra = math.ceil((len(texts[1]) - len(texts[0])) / 3)
    return P2_INPUT_TOKENS + extra, OUTPUT_TOKENS[cell[0]]


def dry_run_report() -> str:
    """The plan and its expected cost: no key, no network, nothing called."""
    n = config.SAMPLE_SIZE
    trial_calls = config.TRIAL_SIZE + 1
    calls = [(f"trial {label(config.LARGE_TRIAL_CELL)}", config.LARGE_TRIAL_CELL, trial_calls)]
    calls += [(label(c), c, n) for c in config.LARGE_CELLS]
    price_in, price_out = config.PRICES[MODEL]
    lines = [
        f"{MODEL} at {config.LARGE_BASE_URL}, anthropic {anthropic.__version__}, max_retries 0",
        f"request: {runner.model_params(MODEL)}, timeout {config.TIMEOUT_S:.0f} s, "
        f"up to {config.WORKERS_PER_CELL} calls at a time in a cell, the trial one at a time",
        f"prices: {price_in:g} and {price_out:g} USD per million input and output tokens "
        f"(read {config.LARGE_PRICES_READ}; read again before the start)",
        f"trial dishes: {', '.join(trial_ids())}, then the first again",
    ]
    total = 0.0
    for name, cell, k in calls:
        tokens_in, tokens_out = expected_tokens(cell)
        each = config.cost_usd(MODEL, tokens_in, tokens_out)
        total += k * each
        lines.append(
            f"{name}: {k} calls, {tokens_in} input and {tokens_out} output tokens expected, "
            f"{each:.6f} USD per call, {k * each:.4f} USD"
        )
    every = trial_calls + len(config.LARGE_CELLS) * n
    worst = worst_case(config.LARGE_INPUT_BOUND)
    lines += [
        f"expected total for {every} calls: {total:.4f} USD",
        f"if every call used {config.LARGE_INPUT_BOUND} input and {config.MAX_TOKENS} output "
        f"tokens: {every * worst:.4f} USD, which rule 14 stops at "
        f"{config.LARGE_COST_CAP_USD:.2f} USD",
        f"rule 14: before each call {worst:.4f} USD is reserved; no call starts that could "
        f"bring the records of amendment 6 above {config.LARGE_COST_CAP_USD:.2f} USD",
        f"trial check: no run call when the trial's cost plus "
        f"{len(config.LARGE_CELLS) * n} times its mean per call is above "
        f"{config.LARGE_COST_CAP_USD:.2f} USD",
        f"rule 15: HTTP {', '.join(map(str, sorted(config.LARGE_REFUSAL_STATUSES)))} stop the "
        "run and the call is not recorded",
    ]
    return "\n".join(lines)
