"""Amendment 7: prompt P4 with Claude Sonnet 5.5, then Claude Opus 5.5 with X, the prompt that
the first stage leaves to the app. The trials and runs of both stages, rule 16 (rule 14 on the
records of this amendment, each call's worst case at its model's prices), rule 15, the trial
check, and the early ends, which apply the scorer's decisions.

A cell is (model, set, prompt). Calls, records and checks are amendment 6's."""

import csv
import fcntl
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

import anthropic
import numpy as np

from plate_eval import config, data, kimi, large, local, runner, scorer
from plate_eval.data import sha256

SONNET = config.LARGE_MODEL
OPUS = config.OPUS_MODEL
STAGES = {"prompt": SONNET, "model": OPUS}  # the model each stage calls
Cell = tuple[str, str, str]  # (model, set, prompt); set is "original" (the sample) or "large"
LETTERS = {
    (SONNET, "original"): "D",
    (SONNET, "large"): "E",
    (OPUS, "large"): "F",
    (OPUS, "original"): "G",
}
EARLY_END = {  # why a stage's second cell is not called
    "prompt": "D's counts or the sample bullet of the prompt decision fail",
    "model": "F's counts or the L300 bullet of the model decision fail",
}
# Amendment 7, Expected cost: P3's records of Claude Sonnet 5.5 have 613 input tokens per call,
# and P4 adds about 67; their mean output tokens on each set and in the trial; P3's longest reply.
INPUT_TOKENS = 613 + 67
OUTPUT_TOKENS = {"original": 130.4, "large": 180.9, "trial": 118.5}
THINKING_GUESSES = (0, 300, 1000)  # Claude Opus 5.5's thinking tokens per call, before its trial
LONGEST_SONNET_REPLY = 508
DATE_PLACEHOLDER = "<date>"  # in amendment 7 and D059 until they are registered


def label(cell: Cell) -> str:
    return f"{LETTERS[cell[:2]]} {'/'.join(cell)}"


def stage_cells(stage: str, prompt: str) -> tuple[Cell, Cell]:
    """The cells of a stage in run order: D then E, or F then G."""
    sets = ("original", "large") if stage == "prompt" else ("large", "original")
    return (STAGES[stage], sets[0], prompt), (STAGES[stage], sets[1], prompt)


def cell_path(cell: Cell, key: str) -> Path:
    return config.RAW_DIR / config.A7_ROOT / cell[0] / cell[1] / cell[2] / f"{key}.json"


def trial_todo(stage: str, prompt: str) -> local.Todo:
    """The stage's prompt and model on amendment 6's trial dishes, then on the first again."""
    ids = large.trial_ids()
    calls = [(d, d) for d in ids] + [(ids[0] + config.TRIAL_REPEAT, ids[0])]
    root = config.TRIAL_DIR / config.A7_ROOT / STAGES[stage] / prompt
    return [(key, d, root / f"{key}.json") for key, d in calls]


def run_todos(
    stage: str, prompt: str, original: list[str], large_ids: list[str]
) -> dict[Cell, local.Todo]:
    ids = {"original": original, "large": large_ids}
    return {
        cell: [(d, d, cell_path(cell, d)) for d in ids[cell[1]]]
        for cell in stage_cells(stage, prompt)
    }


def recorded() -> dict[Path, dict]:
    """Every record of the amendment: the trials and runs of both stages."""
    roots = (config.TRIAL_DIR / config.A7_ROOT, config.RAW_DIR / config.A7_ROOT)
    return {p: json.loads(p.read_text()) for root in roots for p in sorted(root.rglob("*.json"))}


@dataclass
class Guard(large.LargeGuard):
    """Rule 16: rule 14 on the records of this amendment, with its cap."""

    cap: float = field(default_factory=lambda: config.A7_COST_CAP_USD)
    amendment: ClassVar[str] = "amendment 7"


def trial_check(stage: str, prompt: str) -> runner.Stop | None:
    """Amendment 7, Trial check: C, the cost of the amendment's records so far, plus the
    stage's run calls times m, its trial's mean cost per call that may have been billed, against
    the cap. C leaves out the stage's own run records, which the projection stands for, so a
    restart sees the check as the trial did. Without a reply the check fires."""
    trial = list(large.records_of(trial_todo(stage, prompt)).values())
    if not any(r["response"] is not None for r in trial):
        detail = f"none of the {len(trial)} trial calls returned a reply"
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    billed = [large.cost(r) for r in trial if r["response"] is not None or kimi.unanswered(r)]
    mean = sum(billed) / len(billed)
    own = config.RAW_DIR / config.A7_ROOT / STAGES[stage]
    so_far = sum(large.cost(r) for p, r in recorded().items() if not p.is_relative_to(own))
    calls = len(stage_cells(stage, prompt)) * config.SAMPLE_SIZE
    projected = so_far + calls * mean
    if projected > config.A7_COST_CAP_USD:
        detail = (
            f"cost {so_far:.4f} USD of the records of amendment 7 plus {calls} times the trial's "
            f"mean of {mean:.6f} USD per call that may have been billed is {projected:.4f} USD, "
            f"above {config.A7_COST_CAP_USD:.2f} USD"
        )
        return runner.Stop(config.EXIT_PAUSE, "trial_cost", detail)
    return None


def published_changes(original: list[str], large_ids: list[str]) -> list[str]:
    """Amendment 7, What this amendment does not change: the counts, tokens and cost of the
    published cells, computed again from their records with the scorer's code, against
    cells.tsv and cells_local.tsv as amendment 5 compares them, and against cells_large.tsv,
    which must have the sha256 that amendment 7 registers. Returns what differs; raises Refused
    for a table written again."""
    changed = kimi.changed_counts(original)
    path = config.RESULTS_DIR / "cells_large.tsv"
    found = sha256(path.read_bytes())
    if found != config.A7_LARGE_TABLE_SHA256:
        raise runner.Refused(
            f"expected {path} to have the sha256 {config.A7_LARGE_TABLE_SHA256} registered in "
            f"amendment 7, it has {found}"
        )
    with open(path, newline="") as f:
        published = {(r["set"], r["prompt"]): r for r in csv.DictReader(f, delimiter="\t")}
    sets = {  # the counts do not depend on the reference
        "original": (original, np.zeros(len(original))),
        "large": (large_ids, np.zeros(len(large_ids))),
    }
    records = scorer.read_cells(original, [(config.LARGE_MODEL, "p2")])
    _, _, counts, _ = scorer.large_cell_counts(sets, records)
    for (set_name, prompt), row in published.items():
        for column in kimi.COUNT_COLUMNS:
            now = str(counts[set_name, prompt][column])
            if now != row[column]:
                changed.append(
                    f"{set_name} {prompt} {column}: published {row[column]!r}, computed now {now!r}"
                )
    return changed


def experiment_hashes() -> dict[str, str]:
    """sha256 of what defines the cells of amendment 7, under the names used in its run files."""
    paths = {
        "evaluation-protocol.md": config.PROTOCOL_FILE,
        **{f"{p}.txt": config.PROMPTS_DIR / f"{p}.txt" for p in ("p3", "p4")},
        "pool_ids.txt": config.POOL_FILE,
        "sample_ids.txt": config.SAMPLE_FILE,
        "large_pool_ids.txt": config.LARGE_POOL_FILE,
        "large_pool_images.tsv": config.LARGE_IMAGES_FILE,
        "large_sample_ids.txt": config.LARGE_SAMPLE_FILE,
    }
    hashes = {name: sha256(path.read_bytes()) for name, path in paths.items()}
    return hashes | {
        f"evaluation-amendments.md#{key}": sha256(
            data.amendment_text(config.AMENDMENT_HEADINGS[key])
        )
        for key in ("amendment-3", "amendment-6", "amendment-7")
    }


def unfilled_dates() -> list[str]:
    """The texts that still hold the placeholder of their date: the section of amendment 7,
    whose sha256 the run files keep, and D059."""
    decisions = config.DECISIONS_FILE.read_text()
    start = decisions.index("## D059:")
    end = decisions.find("\n## ", start)
    texts = {
        "amendment 7": data.amendment_text(config.AMENDMENT_HEADINGS["amendment-7"]).decode(),
        "D059": decisions[start : None if end == -1 else end],
    }
    return [name for name, text in texts.items() if DATE_PLACEHOLDER in text]


def run_info(trial: bool, prices_read_utc: str) -> dict:
    """The run file of both stages: everything a restart must find unchanged, the date and the
    price reading."""
    models = list(STAGES.values())
    return {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "trial": trial,
        "sdk_version": anthropic.__version__,
        "base_url": config.LARGE_BASE_URL,
        "requests": {m: {"model": m, **runner.model_params(m)} for m in models},
        "timeout_s": config.TIMEOUT_S,
        "workers_per_cell": 1 if trial else config.WORKERS_PER_CELL,
        "prices_usd_per_million_tokens": {m: list(config.PRICES[m]) for m in models},
        "prices_registered": config.A7_PRICES_READ,
        "prices_read_utc": prices_read_utc,
        "cost_cap_usd": config.A7_COST_CAP_USD,
        "input_bound_tokens": config.LARGE_INPUT_BOUND,
        "sha256": experiment_hashes(),
    }


@dataclass
class Plan:
    """What an invocation calls, as preflight found it."""

    prompt: str  # p4 in stage 1, X in stage 2
    original: list[str]
    large_ids: list[str]
    reference: dict[str, float]


def preflight(
    stage: str, trial: bool, ack_halt: bool, prices_read_utc: str, sleep: Callable[[float], None]
) -> Plan:
    """Every check before the first call. Raises Refused."""
    unfilled = unfilled_dates()
    if unfilled:
        raise runner.Refused(
            "expected the dates of amendment 7 and D059 to be filled in before any call, "
            + ", ".join(f"{name} still holds {DATE_PLACEHOLDER}" for name in unfilled)
        )
    ended = config.RAW_DIR / config.A7_ENDED_FILES[stage]
    if ended.exists():
        raise runner.Refused(
            f"{ended} exists: stage {stage} ended on {ended.read_text().strip()} and makes no "
            "further call"
        )
    halt = runner.halt_path()
    if halt.exists() and not ack_halt:
        raise runner.Refused(
            f"{halt} exists, a stop or pause was decided earlier:\n{halt.read_text()}"
            "read it, then pass --ack-halt to delete it and continue"
        )
    original, large_ids = runner.checked_sample(), large.checked_large_sample()
    reference = data.load_reference()
    prompt = "p4"
    if stage == "model":
        prompt = scorer.a7_score(original, large_ids, reference, config.BOOTSTRAP_RESAMPLES).prompt
        if prompt == "pending":
            raise runner.Refused("expected stage 1 to have ended, the prompt decision is pending")
    if not trial:
        expected = trial_todo(stage, prompt)
        done = sum(path.exists() for _, _, path in expected)
        if done < len(expected):
            raise runner.Refused(
                f"expected the trial to come first, {done} of its {len(expected)} records exist"
            )
        held = trial_check(stage, prompt)  # holds even when the trial's invocation ended early
        if held is not None and not ack_halt:
            raise runner.Refused(f"{held.detail}; the owner decides, then pass --ack-halt")
    changed = published_changes(original, large_ids)
    if changed:
        raise runner.Refused(
            "expected the published cells to keep their counts, tokens and cost:\n"
            + "\n".join(changed)
        )
    path = (config.TRIAL_DIR if trial else config.RAW_DIR) / config.A7_RUN_FILE
    info = run_info(trial, prices_read_utc)
    if path.exists():
        large.check_run_info(path, info)
    if trial:
        large.checked_large_images(large.trial_ids(), sleep)
    else:
        local.checked_sample_images(original, sleep)
        large.checked_large_images(large_ids, sleep)
    if halt.exists():  # only now: a refused start keeps the reason of the halt
        print(f"removed {halt}, which read:\n{halt.read_text()}", end="")
        halt.unlink()
    if not path.exists():
        data.atomic_write(path, (json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
    return Plan(prompt, original, large_ids, reference)


def report(todos: dict[str, local.Todo], trial: bool, stage: str, prompt: str) -> str:
    """Amendment 6's report, with each trial reply's thinking tokens. Nothing from the replies."""
    lines = [large.cell_line(name, todo) for name, todo in todos.items()]
    if trial:
        todo = next(iter(todos.values()))
        replies = [r for r in large.records_of(todo).values() if r["response"] is not None]
        if replies:
            tokens = [scorer.thinking_tokens(r) for r in replies]
            shown = ", ".join("n/a" if t is None else str(t) for t in tokens)
            lines.append(f"thinking tokens per reply: {shown}")
        if all(path.exists() for _, _, path in todo):
            lines.append(f"repeated dish replies equal: {large.repeated_equal(todo)}")
            held = trial_check(stage, prompt)
            lines.append(f"trial check: {'passed' if held is None else held.detail}")
    return "\n".join(lines)


def execute(
    client: anthropic.Anthropic,
    secret: str,
    stage: str,
    trial: bool,
    plan: Plan,
    sleep: Callable[[float], None],
) -> int:
    model, prompt = STAGES[stage], plan.prompt
    if trial:
        todos = {f"trial {model}/{prompt}": trial_todo(stage, prompt)}
    else:
        runs = run_todos(stage, prompt, plan.original, plan.large_ids)
        todos = {label(cell): todo for cell, todo in runs.items()}
    cells = {name: runner.CellState() for name in todos}
    guard = Guard((), {}, runner.halt_path(), cells=cells, model=model)
    own = {path for todo in todos.values() for _, _, path in todo}
    for path, record in recorded().items():  # rule 16 counts the trials and runs of both stages
        if path not in own:
            guard.cost += guard.record_cost(record["model"], record)
    for name, todo in todos.items():  # records of earlier invocations
        for key, record in large.records_of(todo).items():
            guard.add(name, model, key, record, live=False)
    guard.decide(guard.check_cost())

    def decided() -> scorer.A7Score:
        return scorer.a7_score(
            plan.original, plan.large_ids, plan.reference, config.BOOTSTRAP_RESAMPLES
        )

    workers = 1 if trial else config.WORKERS_PER_CELL  # the trial's repeated call comes last
    names = list(todos)
    skipped = None
    for name, todo in todos.items():
        if guard.stop is not None:
            break
        if name == names[-1] and not trial:  # the early ends, before the second cell's first call
            score = decided()
            if score.prompt_early if stage == "prompt" else score.model_early:
                skipped = name
                break
        large.run_cell(client, secret, guard, name, prompt, todo, workers, sleep)
    if trial and guard.stop is None and all(path.exists() for _, _, path in todos[names[0]]):
        guard.decide(trial_check(stage, prompt))

    print(report(todos, trial, stage, prompt))
    if skipped is not None:
        print(f"{skipped} is not called: {EARLY_END[stage]}")
    if not trial and guard.stop is None:
        score = decided()
        if stage == "prompt":
            print(f"prompt decision: {scorer.prompt_outcome_text(score)}")
        else:
            print(f"model decision: {scorer.model_outcome_text(score)}")
    print(f"rule 16 sum of the records of amendment 7: {guard.cost:.4f} USD")
    if guard.stop is not None:
        stop = guard.stop
        print(
            f"halted by rule {stop.rule}, exit code {stop.exit_code}: {stop.detail}; "
            f"marker {guard.halt_file}"
        )
        return stop.exit_code
    print("finished")
    return 0


def run_a7(
    client: anthropic.Anthropic,
    secret: str,
    *,
    stage: str,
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
            plan = preflight(stage, trial, ack_halt, prices_read_utc, sleep)
        except runner.Refused as e:
            print(f"refusing to start: {e}")
            return config.EXIT_REFUSED
        return execute(client, secret, stage, trial, plan, sleep)


def dry_run_report() -> str:
    """The plan and its expected cost: no key, no network, nothing called."""
    n = config.SAMPLE_SIZE
    trial_calls = config.TRIAL_SIZE + 1
    lines = [
        f"{SONNET}, then {OPUS}, at {config.LARGE_BASE_URL}, anthropic {anthropic.__version__}, "
        "max_retries 0",
    ]
    for model in STAGES.values():
        price_in, price_out = config.PRICES[model]
        lines.append(
            f"{model}: request {runner.model_params(model)}; {price_in:g} and {price_out:g} USD "
            "per million input and output tokens"
        )
    lines += [
        f"prices read {config.A7_PRICES_READ}; read again before each invocation",
        f"timeout {config.TIMEOUT_S:.0f} s, up to {config.WORKERS_PER_CELL} calls at a time in "
        "a cell, a trial one at a time",
        f"trial dishes: {', '.join(large.trial_ids())}, then the first again",
    ]
    plan = [
        (f"trial {SONNET}/p4", SONNET, "trial", trial_calls),
        *((label(c), SONNET, c[1], n) for c in stage_cells("prompt", "p4")),
        (f"trial {OPUS}/X", OPUS, "trial", trial_calls),
        *((label(c), OPUS, c[1], n) for c in stage_cells("model", "X")),
    ]
    guesses = " / ".join(map(str, THINKING_GUESSES))
    totals = [0.0] * len(THINKING_GUESSES)
    for name, model, kind, k in plan:
        tokens_out = OUTPUT_TOKENS[kind]
        each = [config.cost_usd(model, INPUT_TOKENS, tokens_out)] * len(THINKING_GUESSES)
        expected = f"{INPUT_TOKENS} input and {tokens_out:g} output tokens"
        if model == SONNET:
            costs = f"{each[0]:.6f} USD per call, {k * each[0]:.4f} USD"
        else:
            each = [config.cost_usd(model, INPUT_TOKENS, tokens_out + t) for t in THINKING_GUESSES]
            expected += f" and {guesses} thinking tokens"
            costs = f"{' / '.join(f'{k * e:.4f}' for e in each)} USD"
        totals = [total + k * e for total, e in zip(totals, each, strict=True)]
        lines.append(f"{name}: {k} calls, {expected} expected, {costs}")
    every = sum(k for *_, k in plan)
    longest = {SONNET: LONGEST_SONNET_REPLY, OPUS: runner.model_params(OPUS)["max_tokens"]}
    twice = sum(
        2 * k * config.cost_usd(m, config.LARGE_INPUT_BOUND, longest[m]) for _, m, _, k in plan
    )
    worst = {m: large.worst_case(config.LARGE_INPUT_BOUND, m) for m in STAGES.values()}
    cap = f"{config.A7_COST_CAP_USD:.2f} USD"
    lines += [
        f"expected total for {every} calls: {' / '.join(f'{t:.4f}' for t in totals)} USD, "
        f"at {guesses} thinking tokens per call of {OPUS}",
        f"if every call were made twice with {config.LARGE_INPUT_BOUND} input tokens and "
        f"{longest[SONNET]} ({SONNET}) or {longest[OPUS]} ({OPUS}) output tokens: "
        f"{twice:.4f} USD, which rule 16 stops at {cap}",
        f"rule 16: before each call {worst[SONNET]:.4f} USD ({SONNET}) or {worst[OPUS]:.4f} USD "
        f"({OPUS}) is reserved; no call starts that could bring the records of amendment 7 "
        f"above {cap}",
        f"trial check: no run call of a stage when the cost of the records so far plus "
        f"{2 * n} times its trial's mean per call is above {cap}",
        f"early ends: E is not called when {EARLY_END['prompt']}; G is not called when "
        f"{EARLY_END['model']}",
        f"rule 15: HTTP {', '.join(map(str, sorted(config.LARGE_REFUSAL_STATUSES)))} stop the "
        "run and the call is not recorded",
    ]
    return "\n".join(lines)
