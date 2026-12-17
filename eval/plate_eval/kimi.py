"""Amendment 5: Kimi K3.1 Pro (Moonshot AI) on the Messages-compatible endpoint of the mainland
platform. Its trial and run, its cost in CNY, rule 12, the trial check, and the check that the
published cells keep their counts.

Calls go one at a time through the SDK of the registered run, so a record has the same shape as
in the registered run. Thinking blocks stay in the record and are never parsed: the protocol's
handling joins text blocks only."""

import csv
import fcntl
import json
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import anthropic
import numpy as np

from plate_eval import config, data, local, runner, sampler, scorer
from plate_eval.data import sha256
from plate_eval.parse import classify, usage_tokens

CELL = config.KIMI_CELL
PROMPT = config.LOCAL_PROMPT  # p2
# The columns of the published cell tables that the cell must leave as they are (amendment 5).
COUNT_COLUMNS = (
    "n_recorded",
    "n_valid",
    "n_invalid",
    "n_error",
    "n_refusal",
    "n_substituted",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "reasons",
)
# Amendment 5, Expected cost: Claude Sonnet 5.5's mean P2 tokens per call (169,800 input and
# 36,295 output tokens over 300 calls), and the assumed largest call.
SONNET_P2_TOKENS = (566, 121)
LARGEST_CALL_TOKENS = (3000, 4000)


def usage_cost_cny(usage: dict) -> float:
    """CNY at the platform's prices. input_tokens excludes the cached and the cache-written
    tokens; output_tokens includes the thinking tokens. A missing field counts 0, and so do the
    5-minute writes when the 1-hour writes exceed all writes."""
    price = config.KIMI_PRICES_CNY
    written = usage.get("cache_creation_input_tokens") or 0
    written_1h = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return (
        (usage.get("input_tokens") or 0) * price["input"]
        + max(0, written - written_1h) * price["cache_write_5m"]
        + written_1h * price["cache_write_1h"]
        + (usage.get("cache_read_input_tokens") or 0) * price["cache_read"]
        + (usage.get("output_tokens") or 0) * price["output"]
    ) / 1e6


def largest_call_cny() -> float:
    tokens_in, tokens_out = LARGEST_CALL_TOKENS
    return usage_cost_cny({"input_tokens": tokens_in, "output_tokens": tokens_out})


def unanswered(record: dict) -> bool:
    """A call that ended without an HTTP status, by a timeout or a lost connection: the
    platform may have generated its reply and billed it."""
    error = record["error"]
    return record["response"] is None and error is not None and error["status"] is None


def cost_cny(record: dict) -> float:
    """Amendment 5, Cost: a reply at its usage; a call that ended without an HTTP status at the
    largest call assumed; any other record without a response at 0, as the protocol says."""
    if unanswered(record):
        return largest_call_cny()
    return usage_cost_cny((record["response"] or {}).get("usage") or {})


def input_parts(record: dict) -> tuple[int, int, int]:
    """The input tokens of a reply not cached, read from the cache and written to it; their sum
    is every input token of the call (Messages page)."""
    usage = record["response"].get("usage") or {}
    return (
        usage.get("input_tokens") or 0,
        usage.get("cache_read_input_tokens") or 0,
        usage.get("cache_creation_input_tokens") or 0,
    )


def thinking_tokens(record: dict) -> int | None:
    """The part of output_tokens used for thinking; None when the reply does not report it."""
    usage = (record["response"] or {}).get("usage") or {}
    return (usage.get("output_tokens_details") or {}).get("thinking_tokens")


def trial_todo() -> local.Todo:
    """The trial dishes of amendment 1, then the first one a second time."""
    ids = local.trial_ids()
    again = ids[0] + config.TRIAL_REPEAT
    calls = [(d, d) for d in ids] + [(again, ids[0])]
    return [(key, d, local.local_path(config.TRIAL_DIR, CELL, key)) for key, d in calls]


def run_todo(ids: list[str]) -> local.Todo:
    return [(d, d, local.local_path(config.RAW_DIR, CELL, d)) for d in ids]


def records_of(todo: local.Todo) -> dict[str, dict]:
    return {key: json.loads(path.read_text()) for key, _, path in todo if path.exists()}


class KimiGuard(local.LocalGuard):
    """Rule 12 in place of rule 1; rule 3 and the early end of amendment 2 as for the local
    cells. It is given no first dishes, so neither rule 2 nor rule 4 is checked, and no cell
    follows, so rule 6 never pauses."""

    currency = "cny"

    def record_cost(self, model: str, record: dict) -> float:
        return cost_cny(record)

    def check_cost(self) -> runner.Stop | None:
        if self.cost > config.KIMI_COST_STOP_CNY:
            detail = (
                f"cost {self.cost:.4f} CNY of the records of amendment 5 is above "
                f"{config.KIMI_COST_STOP_CNY:.2f} CNY"
            )
            return runner.Stop(config.EXIT_STOP, "cost", detail)
        return None


def projection(records: list[dict]) -> tuple[float, float] | None:
    """The trial's summed cost and its mean per call that may have been billed: with a reply,
    or ended without an HTTP status. None without a reply."""
    if all(r["response"] is None for r in records):
        return None
    billed = [cost_cny(r) for r in records if r["response"] is not None or unanswered(r)]
    return sum(cost_cny(r) for r in records), sum(billed) / len(billed)


def trial_check() -> runner.Stop | None:
    """Amendment 5, Trial: the trial's cost plus 300 times its mean per call that may have been
    billed, against the limit of rule 12. Without a reply the cost per call is unknown and the
    check fires."""
    records = list(records_of(trial_todo()).values())
    found = projection(records)
    limit = config.KIMI_COST_STOP_CNY
    if found is None:
        detail = f"none of the {len(records)} trial calls returned a reply"
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    total, mean = found
    projected = total + config.SAMPLE_SIZE * mean
    if projected > limit:
        detail = (
            f"trial cost {total:.4f} CNY plus {config.SAMPLE_SIZE} times its mean of {mean:.4f} "
            f"CNY per call that may have been billed is {projected:.4f} CNY, above {limit:.2f} CNY"
        )
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    return None


def platform_refusal(
    record: dict, statuses: frozenset[int] = config.KIMI_REFUSAL_STATUSES
) -> runner.Stop | None:
    """Rule 13 (rule 15 of amendment 6 with its statuses): the platform refused the key, the
    account or its limits, not the dish. The call is not recorded, so it never counts in K or
    rule 3, and the dish is called on resumption. The error's message is not shown: it may quote
    part of the key."""
    error = record["error"]
    if error is None or error["status"] not in statuses:
        return None
    detail = (
        f"{record['dish_id']}: HTTP {error['status']} ({error['type']}); not recorded, the dish "
        "is called again when the run resumes"
    )
    return runner.Stop(config.EXIT_STOP, "platform_refusal", detail)


def published_cells() -> dict[tuple[str, str], dict[str, str]]:
    """The rows of the published cell tables, which must be the tables of when amendment 5 was
    registered: a table written again with changed code would pass the comparison."""
    rows = {}
    for name, expected in config.KIMI_PUBLISHED_TABLES_SHA256.items():
        path = config.RESULTS_DIR / name
        found = sha256(path.read_bytes())
        if found != expected:
            raise runner.Refused(
                f"expected {path} to have the sha256 {expected} registered in amendment 5, "
                f"it has {found}"
            )
        with open(path, newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                rows[row["model"], row["prompt"]] = row
    return rows


def changed_counts(ids: list[str]) -> list[str]:
    """Amendment 5, Cost: each published cell's counts, tokens and cost, computed again from its
    records with the scorer's code, against the published tables. Returns what differs."""
    published = published_cells()
    records = scorer.read_cells(ids, list(published))
    no_reference = np.zeros(len(ids))  # the counts do not depend on it
    changed = []
    for (model, prompt_id), row in published.items():
        _, _, counts = scorer.summarise_cell(model, prompt_id, ids, no_reference, records)
        for column in COUNT_COLUMNS:
            if str(counts[column]) != row[column]:
                changed.append(
                    f"{model} {prompt_id} {column}: published {row[column]!r}, "
                    f"computed now {str(counts[column])!r}"
                )
    return changed


def checked_trial_images(sleep: Callable[[float], None]) -> None:
    """Each trial image must have the bytes of the trial record of the same dish in the cell
    KIMI_TRIAL_IMAGES_OF. Any other case refuses the start and the owner decides."""
    root = config.TRIAL_DIR / config.KIMI_TRIAL_IMAGES_OF / PROMPT
    problems = []
    for dish_id in local.trial_ids():
        path = root / f"{dish_id}.json"
        if not path.exists():
            problems.append(f"{dish_id} has no record")
            continue
        problem = runner.fetch_image(dish_id, sleep)
        if problem is not None:
            problems.append(f"{dish_id}: {problem.message}")
        elif (
            sha256(data.image_bytes(dish_id, sleep)) != json.loads(path.read_text())["image_sha256"]
        ):
            problems.append(f"{dish_id} differs")
    if problems:
        raise runner.Refused(
            f"expected each trial image to have the sha256 of its record in {root}: "
            f"{'; '.join(problems)}"
        )


def run_info(trial: bool) -> dict:
    """The run file: everything a restart must find unchanged, and the date."""
    return {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "trial": trial,
        "sdk_version": anthropic.__version__,
        "base_url": config.KIMI_BASE_URL,
        "request": {"model": CELL, **runner.model_params(CELL)},
        "timeout_s": config.TIMEOUT_S,
        "call_interval_s": config.KIMI_CALL_INTERVAL_S,
        "prices_cny_per_million_tokens": config.KIMI_PRICES_CNY,
        "prices_read_utc": config.KIMI_PRICES_READ_UTC,
        "cost_stop_cny": config.KIMI_COST_STOP_CNY,
        "sha256": data.experiment_hashes("amendment-5", trial),
    }


def preflight(trial: bool, ack_halt: bool, sleep: Callable[[float], None]) -> list[str]:
    """Every check before the first call. Returns the sample ids. Raises Refused."""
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
        # The trial check holds even when the trial's invocation ended before checking it: no
        # sample dish is called until the owner decides (--ack-halt).
        held = trial_check()
        if held is not None and not ack_halt:
            raise runner.Refused(f"{held.detail}; the owner decides, then pass --ack-halt")
    ids = runner.checked_sample()
    changed = changed_counts(ids)
    if changed:
        raise runner.Refused(
            "expected the published cells to keep their counts, tokens and cost:\n"
            + "\n".join(changed)
        )
    path = (config.TRIAL_DIR if trial else config.RAW_DIR) / config.KIMI_RUN_FILE
    info = run_info(trial)
    if path.exists():  # a restart continues the same experiment
        local.check_run_info(path, info)
    if trial:
        checked_trial_images(sleep)
    else:
        local.checked_sample_images(ids, sleep)
    if halt.exists():  # only now: a refused start keeps the reason of the halt
        print(f"removed {halt}, which read:\n{halt.read_text()}", end="")
        halt.unlink()
    if not path.exists():
        data.atomic_write(path, (json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
    return ids


def report(todo: local.Todo, trial: bool) -> str:
    """Counts per status, cost, tokens, thinking tokens and seconds; for the trial its
    projection and whether the two replies to the repeated dish are equal. Nothing from the
    replies is shown."""
    records = records_of(todo)
    statuses = Counter(classify(r).status for r in records.values())
    answered = [r for r in records.values() if r["response"] is not None]
    parts = [
        f"{CELL}: {len(records)}/{len(todo)} recorded",
        ", ".join(f"{s} {statuses[s]}" for s in runner.STATUSES),
        f"cost of the {'trial' if trial else 'run'} "
        f"{sum(cost_cny(r) for r in records.values()):.4f} CNY",
    ]
    timed_out = sum(map(unanswered, records.values()))
    if timed_out:
        parts.append(
            f"{timed_out} calls ended without an HTTP status, each counted at "
            f"{largest_call_cny():.4f} CNY"
        )
    if answered:
        costs = [cost_cny(r) for r in answered]
        inputs = [input_parts(r) for r in answered]
        totals = [sum(p) for p in inputs]
        outputs = [usage_tokens(r)[1] for r in answered]
        parts += [
            f"cost per call with a reply mean {sum(costs) / len(costs):.4f} "
            f"max {max(costs):.4f} CNY",
            f"input tokens mean {sum(totals) / len(totals):.1f} max {max(totals)}, of which "
            f"read from the cache mean {sum(p[1] for p in inputs) / len(inputs):.1f} and "
            f"written to it mean {sum(p[2] for p in inputs) / len(inputs):.1f}",
            f"output tokens mean {sum(outputs) / len(outputs):.1f} max {max(outputs)}",
        ]
        thinking = [t for t in map(thinking_tokens, answered) if t is not None]
        if thinking:
            parts.append(
                f"thinking tokens mean {sum(thinking) / len(thinking):.1f} max {max(thinking)} "
                f"({len(thinking)} of {len(answered)} replies report them)"
            )
    seconds = [r["elapsed_s"] for r in records.values()]
    if seconds:
        parts.append(
            f"seconds per call mean {sum(seconds) / len(seconds):.1f} max {max(seconds):.1f}"
        )
    not_ok = len(records) - statuses["ok"]
    if not trial and not_ok > config.BAR_MAX_NOT_OK:
        parts.append(f"ended under amendment 2 after {len(records)} records, {not_ok} not ok")
    if trial and len(records) == len(todo):
        found = projection(list(records.values()))
        if found is not None:
            total, mean = found
            parts.append(
                f"trial cost plus {config.SAMPLE_SIZE} times its mean "
                f"{total + config.SAMPLE_SIZE * mean:.4f} CNY"
            )
        again = todo[-1][0]
        replies = [records[again.removesuffix(config.TRIAL_REPEAT)]["response"]]
        replies.append(records[again]["response"])
        same = "n/a"  # unless both calls have a reply
        if None not in replies:
            same = "yes" if replies[0]["content"] == replies[1]["content"] else "no"
        parts.append(f"repeated dish replies equal: {same}")
    return "; ".join(parts)


def first_wait(records: list[dict], now: datetime) -> float:
    """Seconds before the first call of an invocation, so that it starts at least the interval
    after the latest call recorded. started_utc is cut to whole seconds: one more is waited."""
    if not records:
        return 0.0
    latest = max(datetime.fromisoformat(r["started_utc"]) for r in records)
    return max(0.0, (latest - now).total_seconds() + 1 + config.KIMI_CALL_INTERVAL_S)


def execute(
    client: anthropic.Anthropic,
    secret: str,
    trial: bool,
    ids: list[str],
    sleep: Callable[[float], None],
    stop_file: Path | None,
    clock: Callable[[], float],
) -> int:
    todo = trial_todo() if trial else run_todo(ids)
    other = run_todo(ids) if trial else trial_todo()
    own, others = records_of(todo), records_of(other)
    guard = KimiGuard((), {}, runner.halt_path(), cells={CELL: runner.CellState()})
    guard.cost = sum(cost_cny(r) for r in others.values())  # rule 12: both parts
    for key, record in own.items():  # records of earlier invocations
        guard.add(CELL, CELL, key, record, live=False)
    guard.decide(guard.check_cost())

    prompt = runner.load_prompts()[PROMPT]
    # The first call is paced after the latest call of earlier invocations as well.
    wait = first_wait([*own.values(), *others.values()], datetime.now(UTC))
    yielded, last_start = False, clock() - config.KIMI_CALL_INTERVAL_S + wait
    for key, dish_id, path in todo:
        if path.exists():  # a recorded call is never repeated
            continue
        if guard.stop is not None or guard.ended(CELL):  # an ended cell makes no further call
            break
        sleep(max(0.0, last_start + config.KIMI_CALL_INTERVAL_S - clock()))
        if stop_file is not None and stop_file.exists():
            yielded = True
            break
        last_start = clock()
        image = data.image_bytes(dish_id, sleep)
        record = runner.make_record(client, CELL, prompt, dish_id, image, sleep)
        refusal = platform_refusal(record)
        if refusal is not None:
            guard.decide(refusal)
            break
        content = json.dumps(record, indent=2, sort_keys=True) + "\n"
        if secret in content or json.dumps(secret)[1:-1] in content:
            raise RuntimeError(f"the key appears in the record of {key}; it was not written")
        data.atomic_write(path, content.encode())
        guard.add(CELL, CELL, key, record)
    if trial and guard.stop is None and all(path.exists() for _, _, path in todo):
        guard.decide(trial_check())

    print(report(todo, trial))
    print(f"rule 12 sum of the trial and the run: {guard.cost:.4f} CNY")
    if guard.stop is not None:
        stop = guard.stop
        print(
            f"halted by rule {stop.rule}, exit code {stop.exit_code}: {stop.detail}; "
            f"marker {guard.halt_file}"
        )
        return stop.exit_code
    if yielded:
        print(f"ended between two calls: {stop_file} exists; no marker, a new invocation resumes")
        return config.EXIT_YIELDED
    print("finished")
    return 0


def run_kimi(
    client: anthropic.Anthropic,
    secret: str,
    *,
    trial: bool = False,
    ack_halt: bool = False,
    stop_file: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Exit code: 0 finished, 2 stopped or refused to start, 3 paused, 4 ended between calls
    because stop_file exists. secret is the key: a record that holds it is not written."""
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = config.RAW_DIR / config.LOCK_FILE_NAME  # one lock for every run of the study
    with open(lock_path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"refusing to start: {lock_path} is held by another run")
            return config.EXIT_REFUSED
        try:
            ids = preflight(trial, ack_halt, sleep)
        except runner.Refused as e:
            print(f"refusing to start: {e}")
            return config.EXIT_REFUSED
        return execute(client, secret, trial, ids, sleep, stop_file, clock)


def read_key(path: Path) -> str:
    """The key from a file outside the repository. Its value is never printed."""
    resolved = path.resolve()
    if resolved.is_relative_to(config.REPO_DIR.resolve()):
        raise runner.Refused(f"expected the key file outside the repository, {path} is inside")
    if not resolved.is_file():
        raise runner.Refused(f"expected the key file {path}, it does not exist")
    key = resolved.read_text(encoding="utf-8-sig").strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise runner.Refused(
            f"expected {path} to hold one key of printable ASCII without spaces, it does not"
        )
    return key


def estimate_cny(input_tokens: int, output_tokens: int) -> float:
    return usage_cost_cny({"input_tokens": input_tokens, "output_tokens": output_tokens})


def dry_run_report() -> str:
    """The plan of the cell and its expected cost: no key, no network, nothing called."""
    n = len(sampler.read_ids(config.SAMPLE_FILE))
    calls = len(trial_todo()) + n
    limit = config.KIMI_COST_STOP_CNY
    tokens_in, tokens_out = SONNET_P2_TOKENS
    lines = [
        f"{CELL} at {config.KIMI_BASE_URL}, anthropic {anthropic.__version__}, max_retries 0",
        f"request: {runner.model_params(CELL)}, prompt {PROMPT}, timeout {config.TIMEOUT_S:.0f} s, "
        f"call starts at least {config.KIMI_CALL_INTERVAL_S:.0f} s apart",
        f"prices in CNY per million tokens, read {config.KIMI_PRICES_READ_UTC}: "
        f"{config.KIMI_PRICES_CNY}",
        f"trial dishes: {', '.join(local.trial_ids())}, then the first again",
        f"sample dishes: {n}",
    ]
    for thinking in (0, 500, 1000):
        per_call = estimate_cny(tokens_in, tokens_out + thinking)
        lines.append(
            f"{tokens_in} input and {tokens_out} output tokens with {thinking} thinking tokens: "
            f"{per_call:.4f} CNY per call, {calls * per_call:.2f} CNY for {calls} calls"
        )
    largest = largest_call_cny()
    lines += [
        f"trial check: no sample call when the trial's cost plus {config.SAMPLE_SIZE} times its "
        f"mean per call that may have been billed is above {limit:.2f} CNY",
        f"rule 12: stop once the records of amendment 5 cost more than {limit:.2f} CNY; with one "
        f"more call of {LARGEST_CALL_TOKENS[0]} input and {LARGEST_CALL_TOKENS[1]} output tokens "
        f"({largest:.4f} CNY), the cost at which a call without an HTTP status counts, "
        f"at most {limit + largest:.2f} CNY",
        f"rule 13: HTTP {', '.join(map(str, sorted(config.KIMI_REFUSAL_STATUSES)))} stop the run "
        "and the call is not recorded",
    ]
    return "\n".join(lines)
