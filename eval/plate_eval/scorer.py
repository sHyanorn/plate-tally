"""Scores the raw records: per-call table, per-cell metrics, paired bootstrap differences."""

import json
import warnings
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from plate_eval import config, data, decompress, kimi, large, local, runner, sampler, smoke
from plate_eval.parse import classify, usage_tokens

METRICS = (
    "mae",
    "signed_mean_error",
    "median_abs_error",
    "mape",
    "mean_relative_bias",
    "within_20",
    "within_30",
)
KCAL_METRICS = ("mae", "signed_mean_error", "median_abs_error")
TITLES = {
    "mae": "MAE (kcal)",
    "signed_mean_error": "Signed mean error (kcal)",
    "median_abs_error": "Median absolute error (kcal)",
    "mape": "MAPE",
    "mean_relative_bias": "Mean relative bias",
    "within_20": "Within 20%",
    "within_30": "Within 30%",
}

# Amendment 2: in the section of the local cells, a value without any eligible dish.
NOT_COMPUTED = "not computed"

CALL_COLUMNS = (
    "model prompt dish_id status reason ref_kcal pred_kcal input_tokens output_tokens cost_usd"
).split()

Cell = tuple[str, str]  # model id, prompt id


@dataclass
class CellData:
    """One cell over the sampled dishes, in sample order. pred is NaN where valid is False."""

    valid: np.ndarray
    pred: np.ndarray
    ref: np.ndarray


def masked_mean(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    count = mask.sum(axis=1)
    total = np.where(mask, values, 0.0).sum(axis=1)
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)


def cell_metrics(cell: CellData, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Metrics for each row of idx, which holds dish indices (repeats allowed).

    Every metric uses the valid calls among the dishes. The ratio metrics also need ref >= 50.
    Values are compared as parsed, in float64, with inclusive bounds: a share counts a dish when
    abs(error) <= 0.20 * reference, not when the quotient is at most 0.20.
    """
    err = cell.pred - cell.ref
    abs_err = np.abs(err)
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = err / cell.ref
    abs_rel = np.abs(rel)
    ok = cell.valid[idx]
    ok_ratio = (cell.valid & (cell.ref >= config.MIN_REF_KCAL))[idx]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a row without a valid dish gives NaN
        median = np.nanmedian(np.where(ok, abs_err[idx], np.nan), axis=1)
    return {
        "mae": masked_mean(abs_err[idx], ok),
        "signed_mean_error": masked_mean(err[idx], ok),
        "median_abs_error": median,
        "mape": masked_mean(abs_rel[idx], ok_ratio),
        "mean_relative_bias": masked_mean(rel[idx], ok_ratio),
        "within_20": masked_mean((abs_err <= 0.20 * cell.ref)[idx].astype(float), ok_ratio),
        "within_30": masked_mean((abs_err <= 0.30 * cell.ref)[idx].astype(float), ok_ratio),
    }


def draw_indices(n: int, seed: int, resamples: int) -> np.ndarray:
    """Dish indices of every resample. All cells and contrasts share them (paired)."""
    return np.random.default_rng(seed).integers(0, n, size=(resamples, n))


def point_metrics(cell: CellData) -> dict[str, float]:
    everything = np.arange(len(cell.ref))[None, :]
    return {m: float(v[0]) for m, v in cell_metrics(cell, everything).items()}


def bootstrap(
    cells: dict[Cell, CellData], draws: np.ndarray
) -> tuple[dict[Cell, dict[str, float]], dict[Cell, dict[str, np.ndarray]]]:
    """Point metrics and resampled metrics of every cell on the same draws."""
    point = {k: point_metrics(c) for k, c in cells.items()}
    samples = {k: cell_metrics(c, draws) for k, c in cells.items()}
    return point, samples


def interval(samples: np.ndarray) -> tuple[float, float]:
    """95% percentile interval of the resamples that have a value; NaN when none has."""
    if np.isnan(samples).all():
        return float("nan"), float("nan")
    low, high = np.nanpercentile(samples, [2.5, 97.5])
    return float(low), float(high)


def undefined_counts(samples: dict[str, np.ndarray]) -> dict[str, int]:
    """Resamples without a value, by metric."""
    return {m: int(np.isnan(v).sum()) for m, v in samples.items()}


def undefined_text(counts: dict[str, int]) -> str:
    return ";".join(f"{m}:{counts[m]}" for m in METRICS if counts.get(m))


def verdict(low: float, high: float) -> str:
    if np.isnan(low):
        return "n/a"
    if low > 0:
        return "positive"
    if high < 0:
        return "negative"
    return "not distinguished"


def contrasts() -> list[tuple[Cell, Cell, str]]:
    """P2 minus P1 within each model, then the second model minus the first within each prompt."""
    (_, first), (_, second) = config.MODELS
    p1, p2 = config.PROMPTS
    within_model = [((m, p2), (m, p1), f"{p2} minus {p1} ({m})") for _, m in config.MODELS]
    within_prompt = [
        ((second, p), (first, p), f"{second} minus {first} ({p})") for p in config.PROMPTS
    ]
    return within_model + within_prompt


Metrics = tuple[dict[str, float], dict[str, np.ndarray]]  # point and resampled values of a cell


def difference_rows(name: str, a: Metrics, b: Metrics, partial: bool) -> list[dict]:
    """One row per metric: a minus b, with the interval of the paired resamples."""
    rows = []
    for metric in METRICS:
        paired = a[1][metric] - b[1][metric]
        low, high = interval(paired)
        rows.append(
            {
                "comparison": name,
                "metric": metric,
                "difference": a[0][metric] - b[0][metric],
                "low": low,
                "high": high,
                "verdict": verdict(low, high),
                "partial": partial,
                "undefined": int(np.isnan(paired).sum()),
            }
        )
    return rows


Pairs = list[tuple[Cell, Cell, str]]  # (a, b, name): a minus b


def differences(
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    partial: frozenset[Cell] = frozenset(),
    pairs: Pairs | None = None,
) -> list[dict]:
    """Differences with each cell's own valid dishes; the registered contrasts by default."""
    rows = []
    for a, b, name in contrasts() if pairs is None else pairs:
        rows += difference_rows(
            name, (point[a], samples[a]), (point[b], samples[b]), a in partial or b in partial
        )
    return rows


def common_differences(
    cells: dict[Cell, CellData],
    draws: np.ndarray,
    partial: frozenset[Cell] = frozenset(),
    pairs: Pairs | None = None,
) -> list[dict]:
    """The same differences with both cells restricted to the dishes valid in both."""
    rows = []
    for a, b, name in contrasts() if pairs is None else pairs:
        both = cells[a].valid & cells[b].valid
        pair = [CellData(both, cells[k].pred, cells[k].ref) for k in (a, b)]
        first, second = ((point_metrics(c), cell_metrics(c, draws)) for c in pair)
        rows += difference_rows(name, first, second, a in partial or b in partial)
    return rows


def load_records(ids: list[str]) -> dict[tuple[str, str, str], dict]:
    """The raw records that exist, by (model, prompt, dish). Refuses records of another
    experiment or another cell. A dish without a record is simply absent."""
    run_info = config.RAW_DIR / "run.json"
    if run_info.exists():
        changed = runner.changed_files(json.loads(run_info.read_text())["sha256"])
        if changed:
            raise ValueError(
                f"expected the files hashed in {run_info} to be unchanged, "
                f"{', '.join(changed)} changed since the run"
            )
    return read_cells(ids, [(model, prompt_id) for _, model, prompt_id in config.CELLS])


def checked_run_file(path: Path, amendment: str) -> dict:
    """The run file of an amendment's cells, refused when a file it hashes has changed since."""
    info = json.loads(path.read_text())
    hashes = data.experiment_hashes(amendment, trial=False)
    changed = [n for n, d in hashes.items() if info["sha256"].get(n) != d]
    if changed:
        raise ValueError(
            f"expected the files hashed in {path} to be unchanged, "
            f"{', '.join(changed)} changed since the run"
        )
    return info


def load_local_records(ids: list[str]) -> dict[tuple[str, str, str], dict]:
    """The raw records of the local cells whose amendment has a run file, refused like those of
    the protocol. A record cannot exist without it: run-local writes it before the first call."""
    cells = []
    for amendment in local.amendments():
        run_info = local.run_file(config.RAW_DIR, amendment)
        if not run_info.exists():
            continue
        checked_run_file(run_info, amendment)
        cells += [(c.id, config.LOCAL_PROMPT) for c in local.amendment_cells(amendment)]
    return read_cells(ids, cells)


def read_cells(ids: list[str], cells: list[Cell]) -> dict[tuple[str, str, str], dict]:
    """The records of the cells that exist, by (model, prompt, dish). Refuses a record of another
    cell."""
    prompt_sha256 = {p.id: p.sha256 for p in runner.load_prompts().values()}
    records = {}
    for model, prompt_id in cells:
        for dish_id in ids:
            path = runner.raw_path(model, prompt_id, dish_id)
            if not path.exists():
                continue
            record = json.loads(path.read_text())
            expected = {
                "dish_id": dish_id,
                "model": model,
                "prompt_id": prompt_id,
                "prompt_sha256": prompt_sha256[prompt_id],
            }
            for key, value in expected.items():
                if record.get(key) != value:
                    raise ValueError(f"{path}: expected {key} {value!r}, got {record.get(key)!r}")
            records[model, prompt_id, dish_id] = record
    return records


def percent(value: float) -> str:
    return f"{100 * value:.1f}%"


def fmt(value: float, metric: str, missing: str = "n/a") -> str:
    """Display only: kcal metrics to one decimal, ratios as percentages with one decimal.
    missing stands for a value without any eligible dish."""
    if np.isnan(value):
        return missing
    return f"{value:.1f}" if metric in KCAL_METRICS else percent(value)


def fmt_interval(low: float, high: float, metric: str, missing: str = "n/a") -> str:
    return missing if np.isnan(low) else f"[{fmt(low, metric)}, {fmt(high, metric)}]"


def with_interval(value: float, low: float, high: float, metric: str, missing: str = "n/a") -> str:
    """The value and its interval; a single missing when the metric has no value."""
    text = fmt(value, metric, missing)
    return text if np.isnan(low) else f"{text} {fmt_interval(low, high, metric)}"


def label(model: str, partial: bool) -> str:
    return f"{model} (partial)" if partial else model


def footnote(entries: list[tuple[str, int]]) -> list[str]:
    """The line under a table that lists resamples without a value; nothing when none."""
    parts = [f"{name} {n}" for name, n in entries if n]
    if not parts:
        return []
    return ["", "Resamples without a value, left out of the interval: " + "; ".join(parts) + "."]


def difference_table(diffs: list[dict], missing: str = "n/a") -> list[str]:
    out = [
        "| Comparison | Metric | Difference | 95% interval | Verdict |",
        "|---|---|---|---|---|",
    ]
    for d in diffs:
        m = d["metric"]
        name = f"{d['comparison']} (partial)" if d["partial"] else d["comparison"]
        shown = missing if d["verdict"] == "n/a" else d["verdict"]  # n/a: no interval
        out.append(
            f"| {name} | {TITLES[m]} | {fmt(d['difference'], m, missing)} "
            f"| {fmt_interval(d['low'], d['high'], m, missing)} | {shown} |"
        )
    return out + footnote([(f"{d['comparison']} {d['metric']}", d["undefined"]) for d in diffs])


def render_markdown(
    counts: dict[Cell, dict],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    diffs: list[dict],
    common: list[dict],
    run_date: str,
    n: int,
) -> str:
    def share(c: dict) -> str:  # n/a for a partial cell
        value = c["failure_share"]
        return value if isinstance(value, str) else percent(value)

    def cost(c: dict) -> str:  # n/a for a cell without records
        value = c["mean_cost_per_call"]
        return value if isinstance(value, str) else f"{value:.6f}"

    out = [
        "# Evaluation results",
        "",
        "Protocol: [evaluation-protocol.md](evaluation-protocol.md)",
        "",
        "Reference energies are from Nutrition5k (Thames et al., CVPR 2021), released under "
        "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), data at "
        "https://github.com/google-research-datasets/Nutrition5k. "
        "`eval/results/per_call.tsv` repeats them for each dish. "
        f"The selection of {n} dishes is the only change to the data.",
        "",
        "## Headline",
        "",
        "MAE in kcal on valid calls with its 95% percentile interval, the share of sampled "
        "dishes without a valid call, and the mean cost of a call. A cell with fewer records "
        "than sampled dishes is partial and has no failure share.",
        "",
        "| Model | Prompt | MAE (kcal) | Failure share | Mean cost per call (USD) |",
        "|---|---|---|---|---|",
    ]
    for (model, prompt_id), c in counts.items():
        low, high = interval(samples[model, prompt_id]["mae"])
        mae = with_interval(point[model, prompt_id]["mae"], low, high, "mae")
        out.append(
            f"| {label(model, c['partial'])} | {prompt_id} | {mae} | {share(c)} | {cost(c)} |"
        )
    out += footnote(
        [
            (f"{model} {prompt_id} mae", undefined_counts(samples[model, prompt_id])["mae"])
            for model, prompt_id in counts
        ]
    )
    out += [
        "",
        "## Calls and cost",
        "",
        "| Model | Prompt | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted "
        "| Failure share | Input tokens | Output tokens | Cost (USD) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (model, prompt_id), c in counts.items():
        out.append(
            f"| {label(model, c['partial'])} | {prompt_id} | {c['n_sampled']} | {c['n_recorded']} "
            f"| {c['n_valid']} | {c['n_invalid']} | {c['n_error']} | {c['n_refusal']} "
            f"| {c['n_substituted']} "
            f"| {share(c)} | {c['input_tokens']} | {c['output_tokens']} | {c['cost_usd']:.4f} |"
        )
    out += [
        "",
        "## Metrics",
        "",
        f"Value and 95% percentile interval from {config.BOOTSTRAP_RESAMPLES:,} bootstrap "
        f"resamples of the {n} dishes. Metrics use the valid calls; a dish without a record "
        f"counts as not valid. MAPE, relative bias and the within-share metrics also need a "
        f"reference of at least {config.MIN_REF_KCAL} kcal. Ratios are shown as percentages.",
        "",
        "| Model | Prompt | " + " | ".join(TITLES[m] for m in METRICS) + " |",
        "|---|---|" + "---|" * len(METRICS),
    ]
    undefined = []
    for (model, prompt_id), values in point.items():
        cols = []
        for m in METRICS:
            low, high = interval(samples[model, prompt_id][m])
            cols.append(with_interval(values[m], low, high, m))
        name = label(model, counts[model, prompt_id]["partial"])
        out.append(f"| {name} | {prompt_id} | " + " | ".join(cols) + " |")
        for m, k in undefined_counts(samples[model, prompt_id]).items():
            undefined.append((f"{model} {prompt_id} {m}", k))
    out += footnote(undefined)
    out += [
        "",
        "## Differences",
        "",
        "Each cell uses its own valid dishes. Paired bootstrap on the same dish draws. The "
        "verdict is not distinguished when the interval contains 0.",
        "",
        *difference_table(diffs),
        "",
        "## Differences on common dishes",
        "",
        "The same differences with both cells restricted to the dishes that are valid in both, "
        "on the same dish draws.",
        "",
        *difference_table(common),
        "",
        f"Run date {run_date}, sample size {n}.",
        "",
    ]
    return "\n".join(out)


def tsv(rows: list[list]) -> str:
    def text(v: object) -> str:
        if v is None:
            return ""
        return str(v).lower() if isinstance(v, bool) else str(v)

    return "".join("\t".join(text(v) for v in row) + "\n" for row in rows)


def summarise_cell(
    model: str, prompt_id: str, ids: list[str], ref: np.ndarray, records: dict
) -> tuple[list[list], CellData, dict]:
    """Per-call rows, the data for the metrics and the counts of one cell. A dish without a
    record has no row and counts as not valid."""
    recorded = {
        i: records[model, prompt_id, d]
        for i, d in enumerate(ids)
        if (model, prompt_id, d) in records
    }
    outcomes = {i: classify(r) for i, r in recorded.items()}
    usage = {i: usage_tokens(r) for i, r in recorded.items()}
    costs = {i: config.cost_usd(model, *usage[i]) for i in recorded}
    rows = [
        [model, prompt_id, ids[i], o.status, o.reason, ref[i], o.pred_kcal, *usage[i], costs[i]]
        for i, o in outcomes.items()
    ]
    ok = {i: o.pred_kcal for i, o in outcomes.items() if o.status == "ok"}
    cell = CellData(
        valid=np.array([i in ok for i in range(len(ids))]),
        pred=np.array([ok.get(i, np.nan) for i in range(len(ids))]),
        ref=ref,
    )
    status = Counter(o.status for o in outcomes.values())
    reasons = Counter(o.reason for o in outcomes.values() if o.status != "ok")
    partial = len(recorded) < len(ids)
    total_cost = sum(costs.values())
    counts = {
        "n_sampled": len(ids),
        "n_recorded": len(recorded),
        "partial": partial,
        "n_valid": status["ok"],
        "n_invalid": status["invalid"],
        "n_error": status["error"],
        "n_refusal": status["refusal"],
        "n_substituted": status["substituted"],
        "failure_share": "n/a" if partial else 1 - status["ok"] / len(ids),
        "cost_usd": total_cost,
        "mean_cost_per_call": total_cost / len(recorded) if recorded else "n/a",
        "input_tokens": sum(a for a, _ in usage.values()),
        "output_tokens": sum(b for _, b in usage.values()),
        "reasons": ";".join(f"{r}:{n}" for r, n in sorted(reasons.items())),
    }
    return rows, cell, counts


DIFFERENCE_COLUMNS = "comparison metric difference low high verdict partial".split()


def difference_tsv(diffs: list[dict]) -> str:
    rows = [[*DIFFERENCE_COLUMNS, "undefined_resamples"]]
    for d in diffs:
        rows.append(
            [d[k] for k in DIFFERENCE_COLUMNS] + [undefined_text({d["metric"]: d["undefined"]})]
        )
    return tsv(rows)


def cell_table(
    counts: dict[Cell, dict],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
) -> list[list]:
    """cells.tsv: counts, then every metric with its interval, then undefined resamples."""
    metric_columns = [f"{m}{suffix}" for m in METRICS for suffix in ("", "_low", "_high")]
    cell_rows = [
        ["model", "prompt", *next(iter(counts.values())), *metric_columns, "undefined_resamples"]
    ]
    for (model, prompt_id), c in counts.items():
        metric_values = []
        for m in METRICS:
            low, high = interval(samples[model, prompt_id][m])
            metric_values += [point[model, prompt_id][m], low, high]
        undefined = undefined_text(undefined_counts(samples[model, prompt_id]))
        cell_rows.append([model, prompt_id, *c.values(), *metric_values, undefined])
    return cell_rows


def bar_verdict(run_ended: bool, n_records: int, n_not_ok: int, low: float, high: float) -> str:
    """Amendment 1, The bar. low and high are the interval of the MAE minus Sonnet P2's. The bar
    is applied once the run has ended; before that every cell is pending, a word the bar does
    not use."""
    if not run_ended:
        return "pending"
    if n_not_ok > config.BAR_MAX_NOT_OK:
        return "not met"
    if n_records < config.SAMPLE_SIZE:
        return "undecided"
    if high <= config.BAR_MARGIN_KCAL:
        return "met"
    if low > config.BAR_MARGIN_KCAL:
        return "not met"
    return "undecided"


def ended_early(counts: dict) -> bool:
    """Amendment 2: a local cell with more than 15 records not valid has ended."""
    return counts["n_recorded"] - counts["n_valid"] > config.BAR_MAX_NOT_OK


def spread(name: str, values: list[float]) -> dict:
    """Mean, median and 90th percentile, as amendment 1 computes the seconds per call."""
    if not values:
        return {f"{name}_mean": "n/a", f"{name}_median": "n/a", f"{name}_p90": "n/a"}
    return {
        f"{name}_mean": float(np.mean(values)),
        f"{name}_median": float(np.median(values)),
        f"{name}_p90": float(np.percentile(values, 90)),  # linear interpolation
    }


def seconds_stats(seconds: list[float]) -> dict:
    """Mean, median and 90th percentile of the seconds per call, as amendment 1 computes them."""
    return spread("seconds", seconds)


def time_and_memory(cell_id: str, ids: list[str], records: dict) -> dict:
    """Seconds per call over the records that made a request, and the server's peak memory."""
    made = [records.get((cell_id, config.LOCAL_PROMPT, d)) for d in ids]
    seconds = [r["elapsed_s"] for r in made if r is not None and r["request"] is not None]
    peaks = [s["peak_rss_bytes"] for s in local.sessions(config.RAW_DIR, cell_id)]
    return seconds_stats(seconds) | {"peak_rss_bytes": max(peaks) if peaks else "n/a"}


def local_markdown(
    counts: dict[Cell, dict],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    diffs: list[dict],
    common: list[dict],
    dates: dict[str, str],
    n: int,
    step: dict[str, int] | None,
) -> str:
    """The section of the local cells. step: R, N, S and T of amendment 3 once its run file
    exists; without it the section reads as before amendment 3."""
    sonnet = f"{config.SONNET_P2[0]} {config.SONNET_P2[1]}"
    cells_of = "[amendment 1](evaluation-amendments.md)"
    bar_rule = (
        "The amendment defines met, not met and undecided and applies the bar once the run has "
        "ended; before that the bar is pending."
    )
    run = "the run"
    if step is not None:
        cells_of += " and [amendment 3](evaluation-amendments.md)"
        bar_rule = (
            "Amendment 1 defines met, not met and undecided; the bar of a cell is applied once "
            "the run of its amendment has ended, and before that it is pending."
        )
        run = "the run of its amendment"
    out = [
        "",
        "## Amendment 1: two open-weight models",
        "",
        f"The cells of {cells_of}, each model with "
        f"{config.LOCAL_PROMPT} on the same {n} dishes and bootstrap draws, run with llama.cpp "
        f"{config.LLAMA_CPP_RELEASE} on a PC. The bar: at most {config.BAR_MAX_NOT_OK} records "
        f"not valid, and the upper end of the 95% interval of the MAE minus that of {sonnet} at "
        f"most {config.BAR_MARGIN_KCAL:.1f} kcal. {bar_rule} "
        "Under [amendment 2](evaluation-amendments.md) a cell ends once more than "
        f"{config.BAR_MAX_NOT_OK} of its records are not valid; once {run} has ended, its bar "
        "is not met.",
        "",
        f"| Model | Records | Not valid | MAE (kcal) | MAE minus {sonnet} (kcal) | Bar |",
        "|---|---|---|---|---|---|",
    ]
    for key, c in counts.items():
        low, high = interval(samples[key]["mae"])
        mae = with_interval(point[key]["mae"], low, high, "mae", NOT_COMPUTED)
        diff = with_interval(
            c["mae_difference"],
            c["mae_difference_low"],
            c["mae_difference_high"],
            "mae",
            NOT_COMPUTED,
        )
        out.append(
            f"| {label(key[0], c['partial'])} | {c['n_recorded']} "
            f"| {c['n_recorded'] - c['n_valid']} | {mae} | {diff} | {c['bar']} |"
        )
    for (model, _), c in counts.items():
        if ended_early(c):
            not_valid = c["n_recorded"] - c["n_valid"]
            out += [
                "",
                f"`{model}` ended under amendment 2 after {c['n_recorded']} records, "
                f"{not_valid} not valid.",
            ]
    if step is not None:
        r = step["r"]
        out += [
            "",
            f"`{config.QWEN_A3_CELL.id}` is Qwen3.5-4B under "
            "[amendment 3](evaluation-amendments.md): the model files, the other server flags "
            f"and the request settings of `{config.QWEN_CELL.id}`, with an empty thinking block "
            "at the start of a reply "
            f"removed before the text is stripped. A block was removed from {r} of its "
            f"{step['n']} records; under the registered handling each of these {r} records "
            "would not be valid.",
            "",
            "The same step applies to the four registered cells and to "
            f"`{config.GEMMA_CELL.id}`, as the protocol requires for a change of response "
            f"handling. It removed a block from {step['s']} of their {step['t']:,} records, so "
            "their scores under it equal those under the registered handling.",
        ]
    out += [
        "",
        "### Calls, time and memory",
        "",
        "Seconds per call over the calls made (mean, median, 90th percentile) and the peak "
        "resident memory of the server, on the PC that ran the cells.",
        "",
        "| Model | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted "
        "| Failure share | Input tokens | Output tokens | Seconds per call | Peak memory (MiB) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (model, _), c in counts.items():
        share, seconds, peak = c["failure_share"], c["seconds_mean"], c["peak_rss_bytes"]
        if not isinstance(share, str):  # n/a for a partial cell
            share = percent(share)
        if not isinstance(seconds, str):  # n/a without a call
            seconds = f"{seconds:.1f}, {c['seconds_median']:.1f}, {c['seconds_p90']:.1f}"
        if not isinstance(peak, str):  # n/a without a server session
            peak = f"{peak / 2**20:.0f}"
        out.append(
            f"| {label(model, c['partial'])} | {c['n_sampled']} | {c['n_recorded']} "
            f"| {c['n_valid']} | {c['n_invalid']} | {c['n_error']} | {c['n_refusal']} "
            f"| {c['n_substituted']} | {share} | {c['input_tokens']} | {c['output_tokens']} "
            f"| {seconds} | {peak} |"
        )
    out += [
        "",
        "### Metrics",
        "",
        "| Model | Prompt | " + " | ".join(TITLES[m] for m in METRICS) + " |",
        "|---|---|" + "---|" * len(METRICS),
    ]
    undefined = []
    for (model, prompt_id), values in point.items():
        cols = []
        for m in METRICS:
            low, high = interval(samples[model, prompt_id][m])
            cols.append(with_interval(values[m], low, high, m, NOT_COMPUTED))
        name = label(model, counts[model, prompt_id]["partial"])
        out.append(f"| {name} | {prompt_id} | " + " | ".join(cols) + " |")
        for m, k in undefined_counts(samples[model, prompt_id]).items():
            undefined.append((f"{model} {prompt_id} {m}", k))
    out += footnote(undefined)
    out += [
        "",
        f"### Differences from {sonnet}",
        "",
        "Each cell uses its own valid dishes, on the same dish draws.",
        "",
        *difference_table(diffs, NOT_COMPUTED),
        "",
        f"### Differences from {sonnet} on common dishes",
        "",
        "On the dishes valid in both cells. Not part of the bar.",
        "",
        *difference_table(common, NOT_COMPUTED),
        "",
    ]
    first = dates["amendment-1"]
    span = ""
    if step is not None:
        third = dates["amendment-3"]
        span = " for amendments 1, 2 and 3"
        if third != first:
            span = f" for amendments 1 and 2 and {third} for amendment 3"
    out += [f"Run date {first}{span}, sample size {n}.", ""]
    return "\n".join(out)


def score_local(
    ids: list[str],
    ref: np.ndarray,
    records: dict,
    cells: dict[Cell, CellData],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    draws: np.ndarray,
    stepped: tuple[int, int],
) -> str:
    """Amendments 1 and 3: the local cells whose amendment has a run file, their differences
    from Sonnet P2 and the bar. stepped: S and T of amendment 3. Writes the *_local.tsv tables
    and returns the section for the markdown."""
    files = {a: local.run_file(config.RAW_DIR, a) for a in local.amendments()}
    dates = {a: json.loads(p.read_text())["utc"][:10] for a, p in files.items() if p.exists()}
    amendment_of = {c.id: c.amendment for c in config.LOCAL_CELLS}
    call_rows = [CALL_COLUMNS]
    local_cells: dict[Cell, CellData] = {}
    counts: dict[Cell, dict] = {}
    for cell_id in (c.id for c in config.LOCAL_CELLS if c.amendment in dates):
        key = (cell_id, config.LOCAL_PROMPT)
        rows, local_cells[key], counts[key] = summarise_cell(
            cell_id, config.LOCAL_PROMPT, ids, ref, records
        )
        call_rows += rows
    local_point, local_samples = bootstrap(local_cells, draws)
    partial = frozenset(k for k, c in counts.items() if c["partial"])
    # The run of an amendment ends when each of its cells has every record or has ended under
    # amendment 2, and a cell's bar waits for the run of its own amendment. The owner's decision
    # to end a run after a stop is not in the records, so a cell short of every record with at
    # most 15 not valid keeps the bar pending.
    run_ended = {}
    for a in dates:
        own = [c for (m, _), c in counts.items() if amendment_of[m] == a]
        run_ended[a] = all(not c["partial"] or ended_early(c) for c in own)
    sonnet = config.SONNET_P2
    names = {k: f"{k[0]} minus {sonnet[0]} ({k[1]})" for k in local_cells}
    pairs = [(k, sonnet, names[k]) for k in local_cells]
    diffs = differences(point | local_point, samples | local_samples, partial, pairs)
    common = common_differences(cells | local_cells, draws, partial, pairs)
    by_name = {(d["comparison"], d["metric"]): d for d in diffs}
    for key, c in counts.items():
        mae = by_name[names[key], "mae"]
        c |= time_and_memory(key[0], ids, records)
        c |= {
            "mae_difference": mae["difference"],
            "mae_difference_low": mae["low"],
            "mae_difference_high": mae["high"],
            "bar": bar_verdict(
                run_ended[amendment_of[key[0]]],
                c["n_recorded"],
                c["n_recorded"] - c["n_valid"],
                mae["low"],
                mae["high"],
            ),
        }
    (config.RESULTS_DIR / "per_call_local.tsv").write_text(tsv(call_rows))
    cell_rows = cell_table(counts, local_point, local_samples)
    (config.RESULTS_DIR / "cells_local.tsv").write_text(tsv(cell_rows))
    (config.RESULTS_DIR / "differences_local.tsv").write_text(difference_tsv(diffs))
    (config.RESULTS_DIR / "differences_local_common.tsv").write_text(difference_tsv(common))
    for (model, prompt_id), c in counts.items():
        note = ", ended under amendment 2" if ended_early(c) else ""
        print(
            f"{model} {prompt_id}: valid {c['n_valid']}/{c['n_sampled']}, "
            f"records {c['n_recorded']}, reasons {c['reasons'] or 'none'}, bar {c['bar']}{note}"
        )
    step = None
    if "amendment-3" in dates:
        a3 = config.QWEN_A3_CELL.id
        removed = sum(classify(r).block_removed for (m, _, _), r in records.items() if m == a3)
        n_a3 = counts[a3, config.LOCAL_PROMPT]["n_recorded"]
        step = {"r": removed, "n": n_a3, "s": stepped[0], "t": stepped[1]}
    return local_markdown(counts, local_point, local_samples, diffs, common, dates, len(ids), step)


def run_end(events: list[dict], counts: dict) -> str | None:
    """How the phone cell's run ended (amendment 4, The bar), from its records and the build's
    run file; None while it has not. not_run: the cell stopped as not run, before its first call
    on a sample dish."""
    if any(e["event"] == "not_run" for e in events):
        return "not_run"
    if ended_early(counts):
        return "amendment-2"
    if not counts["partial"]:
        return "complete"
    # The owner's decision after a stop or a pause is only in the run file.
    if any(e["event"] == "end" and e.get("cause") == "owner" for e in events):
        return "owner"
    return None


def usability(end: str | None, seconds: list[float], events: list[dict]) -> str:
    """Amendment 4, Usability condition, over the elapsed_s of the run's records. A pause under
    rule 7 or the trial's time check counts when it fired at any time before the end."""
    if end is None:
        return "pending"
    if end == "not_run":
        return "not run"
    slow = sum(s > config.USABLE_SECONDS for s in seconds)
    process_end = any(
        e["event"] == "interrupted" and e.get("kind") == "process_end" and e.get("phase") == "run"
        for e in events
    )
    if len(seconds) == config.SAMPLE_SIZE and slow <= config.USABLE_MAX_SLOW and not process_end:
        return "met"
    timed_out = any(
        e["event"] in ("stop", "pause") and e.get("rule") in ("7", "trial_time") for e in events
    )
    # N is below 300 here unless more than 30 are slow or the process ended during a call.
    if slow > config.USABLE_MAX_SLOW or process_end or timed_out:
        return "not met"
    return "undecided"


def equal_replies(records: dict[str, dict], root: Path) -> int:
    """How many replies equal the record of the same call of qwen3.5-4b-q4_k_m-a3 under root,
    byte for byte with the same stop reason and token counts."""
    a3 = root / config.QWEN_A3_CELL.id / config.LOCAL_PROMPT
    equal = 0
    for key, record in records.items():
        path = a3 / f"{key}.json"
        if record["response"] is not None and path.exists():
            other = json.loads(path.read_text())
            equal += other["response"] is not None and smoke.same_reply(record, other)
    return equal


def phone_readings(records: list[dict]) -> dict:
    """Seconds, tokens and the phone's readings over these records (amendment 4, What is
    reported); "n/a" where no record has a value."""

    def mean_max(name: str, values: list[float]) -> dict:
        if not values:
            return {f"{name}_mean": "n/a", f"{name}_max": "n/a"}
        return {f"{name}_mean": sum(values) / len(values), f"{name}_max": max(values)}

    usage = [usage_tokens(r) for r in records if r["response"] is not None]
    devices = [r["device"] for r in records]
    levels = [d["battery_level"] for d in devices]
    return {
        "records": len(records),
        "statuses": dict(Counter(classify(r).status for r in records)),
        **mean_max("seconds", [r["elapsed_s"] for r in records]),
        **mean_max("input_tokens", [a for a, _ in usage]),
        **mean_max("output_tokens", [b for _, b in usage]),
        "lowest_available_memory_before": min(
            (d["available_memory_before"] for d in devices), default="n/a"
        ),
        "highest_footprint_after": max((d["footprint_after"] for d in devices), default="n/a"),
        "thermal_states": dict(Counter(d["thermal_state"] for d in devices)),
        "battery_levels": [min(levels), max(levels)] if levels else "n/a",
        "charging": dict(Counter("charging" if d["charging"] else "not charging" for d in devices)),
        "ios_versions": sorted({d["ios_version"] for d in devices}),
    }


def phone_loads(events: list[dict], before: datetime | None = None) -> list[dict]:
    """Each load of the model (before a time, if given): its seconds, how its placement differs
    from every layer and the image encoder on Metal, and its flash attention and graph split
    lines."""
    return [
        {
            "utc": e["utc"],
            "seconds": e["seconds"],
            "placement_problems": smoke.placement_problems("gpu", "\n".join(e["placement"])),
            "flash_attention": e["flash_attention"],
            "graph_splits": e["graph_splits"],
        }
        for e in events
        if e["event"] == "load" and (before is None or datetime.fromisoformat(e["utc"]) < before)
    ]


def phone_trial(events: list[dict]) -> dict:
    """Amendment 4: the trial report, completed on the PC from the trial's records and the run
    file. Its loads are those before the build wrote its trial report, after the 11th call; all
    of them when it wrote none, since the run then never started."""
    report = next((e for e in events if e["event"] == "trial_report"), None)
    keys = [key for key, _, _ in smoke.trial_calls()]
    root = config.TRIAL_DIR / config.QWEN_PHONE_CELL.id / config.LOCAL_PROMPT
    paths = {key: root / f"{key}.json" for key in keys}
    records = {k: json.loads(p.read_text()) for k, p in paths.items() if p.exists()}
    replies = [records.get(k, {}).get("response") for k in (keys[0], keys[-1])]
    repeat = "n/a" if None in replies else smoke.same_reply(records[keys[0]], records[keys[-1]])
    return phone_readings(list(records.values())) | {
        "loads": phone_loads(events, report and datetime.fromisoformat(report["utc"])),
        "repeated_dish_equal": repeat,
        "equal_to_a3": equal_replies(records, config.TRIAL_DIR),
        "report_of_the_build": report,
    }


def score_phone(
    ids: list[str],
    ref: np.ndarray,
    cells: dict[Cell, CellData],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    draws: np.ndarray,
) -> None:
    """Amendment 4: the phone cell once the import has written its run file, with the bar, the
    usability condition and what is reported beside them. Writes per_call_phone.tsv,
    cells_phone.tsv, differences_phone.tsv, differences_phone_common.tsv and phone.json;
    docs/evaluation-results.md is written without the cell."""
    cell = config.QWEN_PHONE_CELL
    path = config.RAW_DIR / config.LOCAL_RUN_FILES[cell.amendment]
    if not path.exists():
        return
    lines = checked_run_file(path, cell.amendment)["build_run_file"]
    events = [json.loads(line) for line in lines]
    key = (cell.id, config.LOCAL_PROMPT)
    records = read_cells(ids, [key])
    rows, phone_cell, counts = summarise_cell(*key, ids, ref, records)
    phone_point, phone_samples = bootstrap({key: phone_cell}, draws)
    partial = frozenset({key}) if counts["partial"] else frozenset()
    pairs = [(key, config.SONNET_P2, f"{cell.id} minus {config.SONNET_P2[0]} ({key[1]})")]
    diffs = differences(point | phone_point, samples | phone_samples, partial, pairs)
    common = common_differences(cells | {key: phone_cell}, draws, partial, pairs)
    mae = next(d for d in diffs if d["metric"] == "mae")
    run = {d: records[(*key, d)] for d in ids if (*key, d) in records}
    seconds = [r["elapsed_s"] for r in run.values()]
    end = run_end(events, counts)
    n, not_ok = counts["n_recorded"], counts["n_recorded"] - counts["n_valid"]
    bar = bar_verdict(end is not None, n, not_ok, mae["low"], mae["high"])
    if end == "not_run":  # amendment 4: its bar and usability condition are not applied
        bar = "not run"
    counts |= seconds_stats(seconds) | {
        "seconds_at_most_60": sum(s <= config.USABLE_SECONDS for s in seconds),
        "r": sum(classify(r).block_removed for r in run.values()),
        "equal_to_a3": equal_replies(run, config.RAW_DIR),
        "mae_difference": mae["difference"],
        "mae_difference_low": mae["low"],
        "mae_difference_high": mae["high"],
        "end": end or "n/a",
        "bar": bar,
        "usability": usability(end, seconds, events),
    }
    owner = [e["utc"] for e in events if e["event"] == "end" and e.get("cause") == "owner"]
    report = {
        "cell": cell.id,
        **{name: counts[name] for name in ("end", "bar", "usability", "r", "equal_to_a3")},
        "owner_ended_utc": owner[0] if owner else None,
        "run": phone_readings(list(run.values())),
        "waits": [e for e in events if e["event"] == "wait"],
        "loads": phone_loads(events),
        "interrupted": dict(
            Counter(f"{e['kind']}, {e['phase']}" for e in events if e["event"] == "interrupted")
        ),
        "stops_and_pauses": [e for e in events if e["event"] in ("stop", "pause")],
        "trial": phone_trial(events),
    }
    (config.RESULTS_DIR / "per_call_phone.tsv").write_text(tsv([CALL_COLUMNS, *rows]))
    cell_rows = cell_table({key: counts}, phone_point, phone_samples)
    (config.RESULTS_DIR / "cells_phone.tsv").write_text(tsv(cell_rows))
    (config.RESULTS_DIR / "differences_phone.tsv").write_text(difference_tsv(diffs))
    (config.RESULTS_DIR / "differences_phone_common.tsv").write_text(difference_tsv(common))
    content = json.dumps(report, indent=2, sort_keys=True) + "\n"
    (config.RESULTS_DIR / "phone.json").write_text(content)
    print(
        f"{cell.id} p2: valid {counts['n_valid']}/{counts['n_sampled']}, records "
        f"{counts['n_recorded']}, reasons {counts['reasons'] or 'none'}, end {counts['end']}, "
        f"bar {bar}, usability {counts['usability']}"
    )


KIMI_CALL_COLUMNS = (
    "model prompt dish_id status reason ref_kcal pred_kcal input_tokens cache_read_input_tokens "
    "cache_creation_input_tokens output_tokens thinking_tokens elapsed_s cost_cny"
).split()


def kimi_tokens(record: dict) -> tuple[int, int, int, int]:
    """Amendment 5: every input token of a call, the parts of it read from and written to the
    cache, and the output tokens; zeros without a response."""
    if record["response"] is None:
        return 0, 0, 0, 0
    not_cached, read, written = kimi.input_parts(record)
    return not_cached + read + written, read, written, usage_tokens(record)[1]


def summarise_kimi(
    ids: list[str], ref: np.ndarray, records: dict
) -> tuple[list[list], CellData, dict]:
    """summarise_cell for the cell of amendment 5: its cost in CNY as rule 12 counts it, every
    input token of a call with the two cache parts beside, and its seconds and thinking tokens."""
    key = (config.KIMI_CELL, config.LOCAL_PROMPT)
    recorded = {i: records[(*key, d)] for i, d in enumerate(ids) if (*key, d) in records}
    outcomes = {i: classify(r) for i, r in recorded.items()}
    tokens = {i: kimi_tokens(r) for i, r in recorded.items()}
    thinking = {i: kimi.thinking_tokens(r) for i, r in recorded.items()}
    costs = {i: kimi.cost_cny(r) for i, r in recorded.items()}
    rows = [
        [*key, ids[i], o.status, o.reason, ref[i], o.pred_kcal, *tokens[i], thinking[i]]
        + [recorded[i]["elapsed_s"], costs[i]]
        for i, o in outcomes.items()
    ]
    ok = {i: o.pred_kcal for i, o in outcomes.items() if o.status == "ok"}
    cell = CellData(
        valid=np.array([i in ok for i in range(len(ids))]),
        pred=np.array([ok.get(i, np.nan) for i in range(len(ids))]),
        ref=ref,
    )
    status = Counter(o.status for o in outcomes.values())
    reasons = Counter(o.reason for o in outcomes.values() if o.status != "ok")
    partial = len(recorded) < len(ids)
    total_cost = sum(costs.values())
    seconds = [r["elapsed_s"] for r in recorded.values() if r["request"] is not None]
    reported = [t for t in thinking.values() if t is not None]
    counts = {
        "n_sampled": len(ids),
        "n_recorded": len(recorded),
        "partial": partial,
        "n_valid": status["ok"],
        "n_invalid": status["invalid"],
        "n_error": status["error"],
        "n_refusal": status["refusal"],
        "n_substituted": status["substituted"],
        "failure_share": "n/a" if partial else 1 - status["ok"] / len(ids),
        "cost_cny": total_cost,
        "mean_cost_per_call_cny": total_cost / len(recorded) if recorded else "n/a",
        "n_counted_as_largest_call": sum(map(kimi.unanswered, recorded.values())),
        "input_tokens": sum(t[0] for t in tokens.values()),
        "cache_read_input_tokens": sum(t[1] for t in tokens.values()),
        "cache_creation_input_tokens": sum(t[2] for t in tokens.values()),
        "output_tokens": sum(t[3] for t in tokens.values()),
        "reasons": ";".join(f"{r}:{n}" for r, n in sorted(reasons.items())),
        **seconds_stats(seconds),
        # Amendment 5 reports the share of records within the protocol's timeout of 120 seconds.
        "records_at_most_120_s": sum(r["elapsed_s"] <= config.TIMEOUT_S for r in recorded.values()),
        "n_thinking_reported": len(reported),
        **spread("thinking_tokens", reported),
    }
    return rows, cell, counts


def kimi_markdown(
    counts: dict,
    point: dict[str, float],
    samples: dict[str, np.ndarray],
    diffs: list[dict],
    common: list[dict],
    run_date: str,
    n: int,
) -> str:
    """The section of the cell of amendment 5, with amendment 2's labels for a partial cell."""
    model = config.KIMI_CELL
    sonnet = f"{config.SONNET_P2[0]} {config.SONNET_P2[1]}"
    name = label(model, counts["partial"])
    low, high = interval(samples["mae"])
    mae = with_interval(point["mae"], low, high, "mae", NOT_COMPUTED)
    diff = with_interval(
        counts["mae_difference"],
        counts["mae_difference_low"],
        counts["mae_difference_high"],
        "mae",
        NOT_COMPUTED,
    )
    not_valid = counts["n_recorded"] - counts["n_valid"]
    out = [
        "",
        "## Amendment 5: Kimi K3.1 Pro",
        "",
        f"The cell of [amendment 5](evaluation-amendments.md), `{model}` (Moonshot AI) with "
        f"{config.LOCAL_PROMPT} on the same {n} dishes and bootstrap draws, called on Moonshot "
        f"AI's platform for mainland China with effort {config.KIMI_OUTPUT_CONFIG['effort']}. "
        f"The bar of amendment 1: {n} records, at most {config.BAR_MAX_NOT_OK} of them not "
        f"valid, and the upper end of the 95% interval of the MAE minus that of {sonnet} at most "
        f"{config.BAR_MARGIN_KCAL:.1f} kcal; amendment 1 defines met, not met and undecided. "
        "The bar is applied once the run has ended, and before that it is pending. Under "
        "[amendment 2](evaluation-amendments.md) the cell ends once more than "
        f"{config.BAR_MAX_NOT_OK} of its records are not valid; its bar is then not met.",
        "",
        f"| Model | Records | Not valid | MAE (kcal) | MAE minus {sonnet} (kcal) | Bar |",
        "|---|---|---|---|---|---|",
        f"| {name} | {counts['n_recorded']} | {not_valid} | {mae} | {diff} | {counts['bar']} |",
    ]
    if ended_early(counts):
        out += [
            "",
            f"`{model}` ended under amendment 2 after {counts['n_recorded']} records, "
            f"{not_valid} not valid.",
        ]
    share = counts["failure_share"]
    if not isinstance(share, str):  # n/a for a partial cell
        share = percent(share)

    def three(prefix: str) -> str:  # n/a without a value
        if isinstance(counts[f"{prefix}_mean"], str):
            return "n/a"
        return ", ".join(f"{counts[f'{prefix}_{k}']:.1f}" for k in ("mean", "median", "p90"))

    within = counts["records_at_most_120_s"]
    within = (
        f"{within} ({percent(within / counts['n_recorded'])})" if counts["n_recorded"] else "n/a"
    )
    largest = kimi.largest_call_cny()
    total = counts["trial_cost_cny"] + counts["cost_cny"]
    out += [
        "",
        "### Calls, time and cost",
        "",
        "Input tokens are every input token of a call, those read from the cache and written to "
        "it included, since the platform caches a repeated prefix by itself. Thinking tokens per "
        f"reply over the {counts['n_thinking_reported']} replies that report them, and seconds "
        "per call over the calls made, from the owner's PC in Australia: mean, median and 90th "
        f"percentile. Within {config.TIMEOUT_S:.0f} s: the records whose call took at most "
        f"{config.TIMEOUT_S:.0f} seconds.",
        "",
        "| Model | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted "
        "| Failure share | Input tokens | Read from the cache | Written to the cache "
        f"| Output tokens | Thinking tokens per reply | Seconds per call "
        f"| Within {config.TIMEOUT_S:.0f} s |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        f"| {name} | {counts['n_sampled']} | {counts['n_recorded']} | {counts['n_valid']} "
        f"| {counts['n_invalid']} | {counts['n_error']} | {counts['n_refusal']} "
        f"| {counts['n_substituted']} | {share} | {counts['input_tokens']} "
        f"| {counts['cache_read_input_tokens']} | {counts['cache_creation_input_tokens']} "
        f"| {counts['output_tokens']} | {three('thinking_tokens')} | {three('seconds')} "
        f"| {within} |",
        "",
        f"Cost in CNY at the platform's prices read {config.KIMI_PRICES_READ_UTC}, as rule 12 "
        f"counts it: a call that ended without an HTTP status counts {largest:.3f} CNY.",
        "",
        "| Part | Records | Counted at the largest call | Cost (CNY) | Mean cost per call (CNY) |",
        "|---|---|---|---|---|",
    ]
    parts = [
        (
            "Trial",
            counts["trial_records"],
            counts["trial_counted_as_largest_call"],
            counts["trial_cost_cny"],
        ),
        ("Run", counts["n_recorded"], counts["n_counted_as_largest_call"], counts["cost_cny"]),
        (
            "Trial and run",
            counts["trial_records"] + counts["n_recorded"],
            counts["trial_counted_as_largest_call"] + counts["n_counted_as_largest_call"],
            total,
        ),
    ]
    for part, records, largest_calls, cost in parts:
        mean = f"{cost / records:.4f}" if records else "n/a"
        out.append(f"| {part} | {records} | {largest_calls} | {cost:.4f} | {mean} |")
    out += [
        "",
        "### Metrics",
        "",
        "| Model | Prompt | " + " | ".join(TITLES[m] for m in METRICS) + " |",
        "|---|---|" + "---|" * len(METRICS),
    ]
    cols = []
    for m in METRICS:
        low, high = interval(samples[m])
        cols.append(with_interval(point[m], low, high, m, NOT_COMPUTED))
    out.append(f"| {name} | {config.LOCAL_PROMPT} | " + " | ".join(cols) + " |")
    out += footnote(
        [(f"{model} {config.LOCAL_PROMPT} {m}", k) for m, k in undefined_counts(samples).items()]
    )
    out += [
        "",
        f"### Differences from {sonnet}",
        "",
        "Each cell uses its own valid dishes, on the same dish draws.",
        "",
        *difference_table(diffs, NOT_COMPUTED),
        "",
        f"### Differences from {sonnet} on common dishes",
        "",
        "On the dishes valid in both cells. Not part of the bar.",
        "",
        *difference_table(common, NOT_COMPUTED),
        "",
        f"Run date {run_date}, sample size {n}.",
        "",
    ]
    return "\n".join(out)


def score_kimi(
    ids: list[str],
    ref: np.ndarray,
    cells: dict[Cell, CellData],
    point: dict[Cell, dict[str, float]],
    samples: dict[Cell, dict[str, np.ndarray]],
    draws: np.ndarray,
) -> str:
    """Amendment 5: the cell once run-kimi has written its run file, with its differences from
    Sonnet P2 and the bar. Writes per_call_kimi.tsv, cells_kimi.tsv, differences_kimi.tsv and
    differences_kimi_common.tsv, and returns the section for the markdown; nothing before the
    run file exists."""
    path = config.RAW_DIR / config.KIMI_RUN_FILE
    if not path.exists():
        return ""
    run_date = checked_run_file(path, "amendment-5")["utc"][:10]
    key = (config.KIMI_CELL, config.LOCAL_PROMPT)
    rows, kimi_cell, counts = summarise_kimi(ids, ref, read_cells(ids, [key]))
    kimi_point, kimi_samples = bootstrap({key: kimi_cell}, draws)
    partial = frozenset({key}) if counts["partial"] else frozenset()
    pairs = [(key, config.SONNET_P2, f"{key[0]} minus {config.SONNET_P2[0]} ({key[1]})")]
    diffs = differences(point | kimi_point, samples | kimi_samples, partial, pairs)
    common = common_differences(cells | {key: kimi_cell}, draws, partial, pairs)
    mae = next(d for d in diffs if d["metric"] == "mae")
    trial = list(kimi.records_of(kimi.trial_todo()).values())
    # The run ends with 300 records or under amendment 2. The owner's decision to end it after a
    # stop is not in the records, so a cell short of 300 with at most 15 not valid stays pending.
    run_ended = not counts["partial"] or ended_early(counts)
    n, not_ok = counts["n_recorded"], counts["n_recorded"] - counts["n_valid"]
    counts |= {
        "trial_records": len(trial),
        "trial_counted_as_largest_call": sum(map(kimi.unanswered, trial)),
        "trial_cost_cny": sum(map(kimi.cost_cny, trial)),
        "mae_difference": mae["difference"],
        "mae_difference_low": mae["low"],
        "mae_difference_high": mae["high"],
        "bar": bar_verdict(run_ended, n, not_ok, mae["low"], mae["high"]),
    }
    (config.RESULTS_DIR / "per_call_kimi.tsv").write_text(tsv([KIMI_CALL_COLUMNS, *rows]))
    cell_rows = cell_table({key: counts}, kimi_point, kimi_samples)
    (config.RESULTS_DIR / "cells_kimi.tsv").write_text(tsv(cell_rows))
    (config.RESULTS_DIR / "differences_kimi.tsv").write_text(difference_tsv(diffs))
    (config.RESULTS_DIR / "differences_kimi_common.tsv").write_text(difference_tsv(common))
    note = ", ended under amendment 2" if ended_early(counts) else ""
    print(
        f"{key[0]} {key[1]}: valid {counts['n_valid']}/{counts['n_sampled']}, records {n}, "
        f"reasons {counts['reasons'] or 'none'}, cost {counts['cost_cny']:.4f} CNY, "
        f"bar {counts['bar']}{note}"
    )
    return kimi_markdown(
        counts, kimi_point[key], kimi_samples[key], diffs, common, run_date, len(ids)
    )


# Amendment 6: large meals. Variants are the prompt alone and the prompt with dc; the sets are
# L300 ("large") and the sample ("original").
LARGE_METRICS = (
    "mean_relative_bias",
    "mae",
    "median_relative_error",
    "share_under",
    "within_20",
    "within_30",
)
LARGE_TITLES = {
    "mean_relative_bias": "Mean relative bias",
    "mae": "MAE (kcal)",
    "median_relative_error": "Median relative error",
    "share_under": "Under-estimated",
    "within_20": "Within 20%",
    "within_30": "Within 30%",
}
VARIANTS = ("p2", "p2+dc", "p3", "p3+dc")
SIMPLER_FIRST = ("p3", "p2+dc", "p3+dc")  # the decision's order of simplicity
SET_NAMES = {"large": "L300", "original": "the sample"}
LARGE_CALL_COLUMNS = (
    "set model prompt dish_id status reason ref_kcal pred_kcal pred_dc_kcal input_tokens "
    "output_tokens cost_usd"
).split()


def variant_metrics(pred: np.ndarray, ref: np.ndarray, ok: np.ndarray) -> dict[str, np.ndarray]:
    """Amendment 6's metrics of each row of dishes. As in the protocol, every metric uses the
    valid calls, the relative ones also need a reference of at least 50 kcal, and the bounds are
    inclusive. pred holds each row's own totals, since dc refits for every resample."""
    err = pred - ref
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = err / ref
    ok_ratio = ok & (ref >= config.MIN_REF_KCAL)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a row without a valid dish gives NaN
        median = np.nanmedian(np.where(ok_ratio, rel, np.nan), axis=1)
    return {
        "mean_relative_bias": masked_mean(rel, ok_ratio),
        "mae": masked_mean(np.abs(err), ok),
        "median_relative_error": median,
        "share_under": masked_mean((err < 0).astype(float), ok),
        "within_20": masked_mean((np.abs(err) <= 0.20 * ref).astype(float), ok_ratio),
        "within_30": masked_mean((np.abs(err) <= 0.30 * ref).astype(float), ok_ratio),
    }


@dataclass
class Fit:
    """dc of one prompt: the fit on all its valid calls on the sample, which L300 uses, and the
    corrected totals of the sample, each from the fit on the other folds."""

    a: float
    b: float
    cross: np.ndarray
    folds: list[tuple[float, float]]


LargeMetrics = dict[tuple[str, str], Metrics]  # (set, variant): point and resampled values


def variant_values(point: np.ndarray, rows: np.ndarray, cell: CellData, idx: np.ndarray) -> Metrics:
    """Point values from the totals of the whole set, resampled values from each row's own."""
    values = variant_metrics(point[None, :], cell.ref[None, :], cell.valid[None, :])
    resampled = variant_metrics(rows, cell.ref[idx], cell.valid[idx])
    return {m: float(v[0]) for m, v in values.items()}, resampled


def large_metrics(
    original: dict[str, CellData],
    large_cells: dict[str, CellData],
    draws: np.ndarray,
    large_draws: np.ndarray,
) -> tuple[LargeMetrics, dict[str, Fit]]:
    """Every variant on both sets. Row r of the sample's draws refits dc for row r of L300's,
    so the intervals of the dc variants on L300 carry the uncertainty of the fit too."""
    fold = decompress.folds(len(original["p2"].ref), config.FOLD_SEED, config.FOLDS)
    found: LargeMetrics = {}
    fits = {}
    for prompt, cell in original.items():
        a, b = decompress.fit(cell.ref, cell.pred, cell.valid)
        cross, folds = decompress.cross_fit(cell.ref, cell.pred, cell.valid, fold)
        fits[prompt] = Fit(float(a), float(b), cross, folds)
        found["original", prompt] = variant_values(cell.pred, cell.pred[draws], cell, draws)
        found["original", f"{prompt}+dc"] = variant_values(cross, cross[draws], cell, draws)
        big = large_cells[prompt]
        rows = big.pred[large_draws]
        found["large", prompt] = variant_values(big.pred, rows, big, large_draws)
        a_rows, b_rows = decompress.fit(cell.ref[draws], cell.pred[draws], cell.valid[draws])
        found["large", f"{prompt}+dc"] = variant_values(
            decompress.correct(big.pred, a, b),
            decompress.correct(rows, a_rows[:, None], b_rows[:, None]),
            big,
            large_draws,
        )
    return found, fits


@dataclass(frozen=True)
class Candidate:
    """A variant other than p2, as the decision of amendment 6 sees it."""

    variant: str
    guard: bool  # complete cells, MAE on both sets, and not ok on both sets
    bias: float  # mean relative bias on L300
    low: float  # 95% interval of bias minus p2's, paired
    high: float


def guard_passes(
    complete: bool,
    mae_minus_p2: float,
    mae_large_minus_p2: float,
    not_ok_original: int,
    not_ok_large: int,
) -> bool:
    """Amendment 6, The guard, compared as computed with inclusive bounds. mae_minus_p2 is on the
    sample, mae_large_minus_p2 on L300; a NaN fails."""
    return (
        complete
        and mae_minus_p2 <= config.GUARD_MAE_MARGIN_KCAL
        and mae_large_minus_p2 <= 0
        and not_ok_original <= config.BAR_MAX_NOT_OK
        and not_ok_large <= config.BAR_MAX_NOT_OK
    )


def qualifies(candidate: Candidate, p2_bias: float) -> bool:
    """It passes the guard, its bias differs from p2's (the interval excludes 0) and is smaller
    in size. A NaN fails every comparison, so a variant without a value does not qualify."""
    distinguished = candidate.low > 0 or candidate.high < 0
    return candidate.guard and distinguished and abs(candidate.bias) < abs(p2_bias)


def choose(candidates: list[Candidate], p2_bias: float) -> str:
    """Amendment 6, The decision: the qualifying variant with the smallest absolute mean relative
    bias on L300, or a simpler qualifying one within 3 percentage points of it; p2 when none
    qualifies."""
    found = {c.variant: c for c in candidates if qualifies(c, p2_bias)}
    if not found:
        return "p2"
    best = min(abs(c.bias) for c in found.values())
    return next(
        v
        for v in SIMPLER_FIRST
        if v in found and abs(found[v].bias) - best <= config.SIMPLER_WITHIN
    )


def read_large_records(cell: tuple[str, str], ids: list[str]) -> dict[tuple[str, str, str], dict]:
    """The records of one cell of amendment 6, keyed as summarise_cell reads them. Refuses a
    record of another dish, model or prompt."""
    prompt = runner.read_prompt(cell[1])
    records = {}
    for dish_id in ids:
        path = large.cell_path(config.RAW_DIR, cell, dish_id)
        if not path.exists():
            continue
        record = json.loads(path.read_text())
        expected = {
            "dish_id": dish_id,
            "model": config.LARGE_MODEL,
            "prompt_id": prompt.id,
            "prompt_sha256": prompt.sha256,
        }
        for key, value in expected.items():
            if record.get(key) != value:
                raise ValueError(f"{path}: expected {key} {value!r}, got {record.get(key)!r}")
        records[config.LARGE_MODEL, prompt.id, dish_id] = record
    return records


def read_ended() -> str | None:
    """The UTC date in eval/raw/amendment-6-ended.txt, the owner's decision to end the run short
    of its records, or None without the file."""
    path = config.RAW_DIR / config.LARGE_ENDED_FILE
    if not path.exists():
        return None
    text = path.read_text().strip()
    try:
        date = datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        date = None
    if date != text:
        raise ValueError(f"{path}: expected the UTC date as YYYY-MM-DD, got {text!r}")
    return text


def large_markdown(
    counts: dict[tuple[str, str], dict],
    fits: dict[str, Fit],
    found: LargeMetrics,
    diffs: list[dict],
    decisions: list[dict],
    outcome: str,
    costs: tuple[float, float],
    run_date: str,
    ended_on: str | None,
) -> str:
    """The section of amendment 6."""
    trial_cost, run_cost = costs
    out = [
        "",
        "## Amendment 6: large meals",
        "",
        f"The cells of [amendment 6](evaluation-amendments.md): `{config.LARGE_MODEL}` with p3 on "
        "the sample (A), and with p2 (B) and p3 (C) on L300, 300 dishes of at least "
        f"{config.LARGE_MIN_KCAL:g} kcal from both depth splits. The p2 records of the protocol "
        "are reused on the sample. dc is the linear de-compression of a total, fitted per prompt "
        "on its valid calls on the sample. The primary metric is the mean relative bias on L300. "
        f"A variant passes the guard when B and its own cells (A and C for p3 and p3+dc) have "
        f"{config.SAMPLE_SIZE} records each, its MAE on the sample is at most "
        f"{config.GUARD_MAE_MARGIN_KCAL:g} kcal above p2's, with dc cross-fitted in 10 folds "
        "there, its MAE on L300 is not above p2's, and at most "
        f"{config.BAR_MAX_NOT_OK} of its calls are not valid on each set. It qualifies when it "
        "passes the guard, the 95% interval of its mean relative bias minus p2's on L300 "
        "excludes 0, and its absolute mean relative bias is smaller than p2's. The decision is "
        "the qualifying variant with the smallest absolute mean relative bias, or a simpler "
        f"qualifying one within {100 * config.SIMPLER_WITHIN:g} percentage points of it "
        f"(simplest first: {', '.join(SIMPLER_FIRST)}); with none, p2 stays. Intervals are "
        f"95% percentile intervals of {config.BOOTSTRAP_RESAMPLES:,} paired resamples.",
        "",
        "### Calls and cost",
        "",
        "| Set | Prompt | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted "
        "| Input tokens | Output tokens | Cost (USD) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (set_name, prompt), c in counts.items():
        out.append(
            f"| {SET_NAMES[set_name]} | {prompt} | {c['n_sampled']} | {c['n_recorded']} "
            f"| {c['n_valid']} | {c['n_invalid']} | {c['n_error']} | {c['n_refusal']} "
            f"| {c['n_substituted']} | {c['input_tokens']} | {c['output_tokens']} "
            f"| {c['cost_usd']:.4f} |"
        )
    out += [
        "",
        "p2 on the sample is the protocol's cell. Rule 14 counted "
        f"{trial_cost:.4f} USD for the trial and {run_cost:.4f} USD for the run, "
        f"{trial_cost + run_cost:.4f} USD of the cap of {config.LARGE_COST_CAP_USD:.2f} USD.",
        "",
        "### Linear de-compression",
        "",
        "OLS of predicted on reference kcal over the valid calls on the sample. A total above "
        "the crossing a / (1 - b) becomes (total - a) / b; one at or below it stays.",
        "",
        "| Prompt | a (kcal) | b | Crossing (kcal) |",
        "|---|---|---|---|",
    ]
    for prompt, f in fits.items():
        active = f.a > 0 and 0 < f.b < 1
        crossing = f"{f.a / (1 - f.b):.1f}" if active else "none: dc is the identity"
        out.append(f"| {prompt} | {f.a:.1f} | {f.b:.3f} | {crossing} |")
    for set_name in ("large", "original"):
        out += [
            "",
            f"### Metrics on {SET_NAMES[set_name]}",
            "",
            "| Variant | " + " | ".join(LARGE_TITLES[m] for m in LARGE_METRICS) + " |",
            "|---|" + "---|" * len(LARGE_METRICS),
        ]
        undefined = []
        for variant in VARIANTS:
            point, samples = found[set_name, variant]
            cols = []
            for m in LARGE_METRICS:
                low, high = interval(samples[m])
                cols.append(with_interval(point[m], low, high, m))
                undefined.append((f"{variant} {m}", int(np.isnan(samples[m]).sum())))
            out.append(f"| {variant} | " + " | ".join(cols) + " |")
        out += footnote(undefined)
        out += [
            "",
            f"Differences from p2 on {SET_NAMES[set_name]}, paired:",
            "",
            "| Comparison | Metric | Difference | 95% interval | Verdict |",
            "|---|---|---|---|---|",
        ]
        for d in diffs:
            if d["set"] == set_name:
                m = d["metric"]
                out.append(
                    f"| {d['comparison']} | {LARGE_TITLES[m]} | {fmt(d['difference'], m)} "
                    f"| {fmt_interval(d['low'], d['high'], m)} | {d['verdict']} |"
                )
    out += [
        "",
        "### Guard and decision",
        "",
        "| Variant | MAE minus p2's on the sample (kcal) | MAE on L300 (kcal) "
        "| Minus p2's on L300 (kcal) | Not valid on the sample | Not valid on L300 | Guard "
        "| Mean relative bias on L300 | Minus p2's (95% interval) | Qualifies |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for d in decisions:
        out.append(
            f"| {d['variant']} | {fmt(d['mae_minus_p2_original'], 'mae')} "
            f"| {fmt(d['mae_large'], 'mae')} | {fmt(d['mae_minus_p2_large'], 'mae')} "
            f"| {d['not_ok_original']} | {d['not_ok_large']} "
            f"| {'passes' if d['guard'] else 'fails'} "
            f"| {fmt(d['bias_large'], 'mean_relative_bias')} "
            f"| {fmt_interval(d['low'], d['high'], 'mean_relative_bias')} "
            f"| {'yes' if d['qualifies'] else 'no'} |"
        )
    p2_mae = found["large", "p2"][0]["mae"]
    out += ["", f"p2's MAE on L300 is {fmt(p2_mae, 'mae')} kcal."]
    if ended_on is not None:
        out += [
            "",
            f"The owner ended the run on {ended_on} (`eval/raw/{config.LARGE_ENDED_FILE}`).",
        ]
    out += ["", f"Decision: {outcome}.", "", f"Run date {run_date}.", ""]
    return "\n".join(out)


def score_large(
    ids: list[str],
    ref: np.ndarray,
    reference: dict[str, float],
    records: dict[tuple[str, str, str], dict],
    draws: np.ndarray,
) -> str:
    """Amendment 6, once run-large has written its run file: the three cells, the four
    variants on both sets, the guard and the decision. Writes per_call_large.tsv,
    cells_large.tsv, variants_large.tsv, differences_large.tsv and decision_large.tsv, and
    returns the section for the markdown."""
    path = config.RAW_DIR / config.LARGE_RUN_FILE
    if not path.exists():
        return ""
    info = json.loads(path.read_text())
    changed = [n for n, d in large.experiment_hashes().items() if info["sha256"].get(n) != d]
    if changed:
        raise ValueError(
            f"expected the files hashed in {path} to be unchanged, "
            f"{', '.join(changed)} changed since the run"
        )
    large_ids = sampler.read_ids(config.LARGE_SAMPLE_FILE)
    no_reference = [i for i in large_ids if i not in reference]
    if no_reference:
        raise ValueError(f"expected a reference energy for every dish, missing {no_reference}")
    sets = {
        "original": (ids, ref),
        "large": (large_ids, np.array([reference[i] for i in large_ids])),
    }
    model = config.LARGE_MODEL
    by_cell = {("original", "p2"): records}
    by_cell |= {c: read_large_records(c, sets[c[0]][0]) for c in config.LARGE_CELLS}
    rows, cell_data, counts = {}, {}, {}
    for cell in (("original", "p2"), *config.LARGE_CELLS):
        set_ids, set_ref = sets[cell[0]]
        rows[cell], cell_data[cell], counts[cell] = summarise_cell(
            model, cell[1], set_ids, set_ref, by_cell[cell]
        )
        if cell in config.LARGE_CELLS:  # Cost: a call without an HTTP status at its worst case
            cost_of = {d: large.cost(r) for (_, _, d), r in by_cell[cell].items()}
            for row in rows[cell]:
                row[-1] = cost_of[row[2]]
            total = sum(cost_of.values())
            counts[cell]["cost_usd"] = total
            counts[cell]["mean_cost_per_call"] = total / len(cost_of) if cost_of else "n/a"
    original = {p: cell_data["original", p] for p in config.LARGE_PROMPTS}
    large_cells = {p: cell_data["large", p] for p in config.LARGE_PROMPTS}
    large_draws = draw_indices(len(large_ids), config.LARGE_BOOTSTRAP_SEED, len(draws))
    found, fits = large_metrics(original, large_cells, draws, large_draws)

    diffs = []
    for set_name in ("large", "original"):
        for variant in VARIANTS[1:]:
            for m in LARGE_METRICS:
                paired = found[set_name, variant][1][m] - found[set_name, "p2"][1][m]
                low, high = interval(paired)
                diffs.append(
                    {
                        "set": set_name,
                        "comparison": f"{variant} minus p2",
                        "metric": m,
                        "difference": found[set_name, variant][0][m] - found[set_name, "p2"][0][m],
                        "low": low,
                        "high": high,
                        "verdict": verdict(low, high),
                        "undefined": int(np.isnan(paired).sum()),
                    }
                )

    def not_ok(cell: tuple[str, str]) -> int:  # a dish without a record is not valid
        return counts[cell]["n_sampled"] - counts[cell]["n_valid"]

    def complete(*cells: tuple[str, str]) -> bool:
        return all(not counts[c]["partial"] for c in cells)

    ended_on = read_ended()
    ended = complete(*config.LARGE_CELLS) or ended_on is not None
    p2_mae = found["original", "p2"][0]["mae"]
    p2_mae_large = found["large", "p2"][0]["mae"]
    p2_bias = found["large", "p2"][0]["mean_relative_bias"]
    decisions, candidates = [], []
    for variant in VARIANTS[1:]:
        prompt = variant.removesuffix("+dc")
        bias = next(
            d
            for d in diffs
            if d["set"] == "large"
            and d["comparison"] == f"{variant} minus p2"
            and d["metric"] == "mean_relative_bias"
        )
        mae_minus_p2 = found["original", variant][0]["mae"] - p2_mae
        mae_large = found["large", variant][0]["mae"]
        candidate = Candidate(
            variant,
            guard_passes(
                complete(("large", "p2"), ("original", prompt), ("large", prompt)),
                mae_minus_p2,
                mae_large - p2_mae_large,
                not_ok(("original", prompt)),
                not_ok(("large", prompt)),
            ),
            found["large", variant][0]["mean_relative_bias"],
            bias["low"],
            bias["high"],
        )
        candidates.append(candidate)
        decisions.append(
            {
                "variant": variant,
                "mae_minus_p2_original": mae_minus_p2,
                "mae_large": mae_large,
                "mae_minus_p2_large": mae_large - p2_mae_large,
                "not_ok_original": not_ok(("original", prompt)),
                "not_ok_large": not_ok(("large", prompt)),
                "guard": candidate.guard,
                "bias_large": candidate.bias,
                "low": candidate.low,
                "high": candidate.high,
                "qualifies": qualifies(candidate, p2_bias),
            }
        )
    # The decision is applied once the run has ended: its three cells are complete, or the owner
    # ended it after a stop or a pause, as eval/raw/amendment-6-ended.txt records.
    adopted = choose(candidates, p2_bias) if ended else "pending"
    outcome = {"pending": "pending, the run has not ended", "p2": "none qualifies, p2 stays"}
    outcome_text = outcome.get(adopted, f"adopt {adopted}")

    call_rows = [LARGE_CALL_COLUMNS]
    dc_of = {p: fits[p].cross for p in config.LARGE_PROMPTS}
    for (set_name, prompt), cell_rows in rows.items():
        set_ids = sets[set_name][0]
        if set_name == "original":
            corrected = dc_of[prompt]
        else:
            f = fits[prompt]
            corrected = decompress.correct(cell_data[set_name, prompt].pred, f.a, f.b)
        position = {d: i for i, d in enumerate(set_ids)}
        for row in cell_rows:
            value = corrected[position[row[2]]]
            dc_value = None if np.isnan(value) else float(value)
            call_rows.append([set_name, *row[:7], dc_value, *row[7:]])
    run_records = [
        r for c in config.LARGE_CELLS for r in by_cell[c].values()
    ]  # rule 14 counts these and the trial
    trial = large.records_of(large.trial_todo()).values()
    costs = (sum(map(large.cost, trial)), sum(map(large.cost, run_records)))

    results = config.RESULTS_DIR
    (results / "per_call_large.tsv").write_text(tsv(call_rows))
    first = next(iter(counts.values()))
    cell_rows = [["set", "prompt", *first]]
    cell_rows += [[s, p, *c.values()] for (s, p), c in counts.items()]
    (results / "cells_large.tsv").write_text(tsv(cell_rows))
    variant_rows = [["set", "variant", "metric", "value", "low", "high", "undefined_resamples"]]
    for (set_name, variant), (point, samples) in found.items():
        for m in LARGE_METRICS:
            low, high = interval(samples[m])
            variant_rows.append(
                [set_name, variant, m, point[m], low, high, int(np.isnan(samples[m]).sum())]
            )
    (results / "variants_large.tsv").write_text(tsv(variant_rows))
    columns = ["set", "comparison", "metric", "difference", "low", "high", "verdict", "undefined"]
    (results / "differences_large.tsv").write_text(
        tsv([columns, *([d[k] for k in columns] for d in diffs)])
    )
    columns = list(decisions[0])
    decision_rows = [[*columns, "adopted"]]
    decision_rows += [[*(d[k] for k in columns), d["variant"] == adopted] for d in decisions]
    (results / "decision_large.tsv").write_text(tsv(decision_rows))
    print(
        f"amendment 6: records A {counts['original', 'p3']['n_recorded']}, "
        f"B {counts['large', 'p2']['n_recorded']}, C {counts['large', 'p3']['n_recorded']}; "
        f"cost {costs[0] + costs[1]:.4f} USD; decision: {outcome_text}"
    )
    return large_markdown(
        counts, fits, found, diffs, decisions, outcome_text, costs, info["utc"][:10], ended_on
    )


def score() -> int:
    ids = sampler.read_ids(config.SAMPLE_FILE)
    reference = data.load_reference()
    no_reference = [i for i in ids if i not in reference]
    if no_reference:
        raise ValueError(f"expected a reference energy for every dish, missing {no_reference}")
    records = load_records(ids)
    local_records = load_local_records(ids)
    # Amendment 3, string 3: the step removes no block from the registered cells and Gemma, so
    # their scores stand; if it did, both handlings' scores would have to be published.
    gemma = config.GEMMA_CELL.id
    stepped = [*records.values(), *(r for (m, _, _), r in local_records.items() if m == gemma)]
    removed = sum(classify(r).block_removed for r in stepped)
    if removed:
        raise ValueError(
            f"expected no empty thinking block in the {len(stepped)} records of the registered "
            f"cells and {gemma}, found {removed}"
        )
    ref = np.array([reference[i] for i in ids])

    call_rows = [CALL_COLUMNS]
    cells: dict[Cell, CellData] = {}
    counts: dict[Cell, dict] = {}
    for _, model, prompt_id in config.CELLS:
        rows, cells[model, prompt_id], counts[model, prompt_id] = summarise_cell(
            model, prompt_id, ids, ref, records
        )
        call_rows += rows

    draws = draw_indices(len(ids), config.BOOTSTRAP_SEED, config.BOOTSTRAP_RESAMPLES)
    point, samples = bootstrap(cells, draws)
    partial = frozenset(k for k, c in counts.items() if c["partial"])
    diffs = differences(point, samples, partial)
    common = common_differences(cells, draws, partial)

    run_date = json.loads((config.RAW_DIR / "run.json").read_text())["utc"][:10]
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.RESULTS_DIR / "per_call.tsv").write_text(tsv(call_rows))
    (config.RESULTS_DIR / "cells.tsv").write_text(tsv(cell_table(counts, point, samples)))
    (config.RESULTS_DIR / "differences.tsv").write_text(difference_tsv(diffs))
    (config.RESULTS_DIR / "differences_common.tsv").write_text(difference_tsv(common))
    markdown = render_markdown(counts, point, samples, diffs, common, run_date, len(ids))
    for (model, prompt_id), c in counts.items():
        note = f", partial ({c['n_recorded']}/{c['n_sampled']} records)" if c["partial"] else ""
        print(
            f"{model} {prompt_id}: valid {c['n_valid']}/{c['n_sampled']}, invalid "
            f"{c['n_invalid']}, error {c['n_error']}, refusal {c['n_refusal']}, "
            f"substituted {c['n_substituted']}, "
            f"cost {c['cost_usd']:.4f} USD, reasons {c['reasons'] or 'none'}{note}"
        )
    if local_records:  # the registered part of the markdown stays as it was
        counts_s_t = (removed, len(stepped))
        markdown += score_local(ids, ref, local_records, cells, point, samples, draws, counts_s_t)
    score_phone(ids, ref, cells, point, samples, draws)
    markdown += score_kimi(ids, ref, cells, point, samples, draws)
    markdown += score_large(ids, ref, reference, records, draws)
    config.RESULTS_MD.write_text(markdown)
    return 0
