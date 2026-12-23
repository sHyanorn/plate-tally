"""Amendment 7: prompt P4 on Claude Sonnet 5.5, then Claude Sonnet 5.6 and Claude Opus 5.6. No
network and no key: a fake client answers."""

import base64
import json
import math
import statistics
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import numpy as np
import pytest
from anthropic.types import Message
from fakes import FakeClient, connection_error, message, png, status_error

from plate_eval import a7, cli, config, data, large, runner, sampler, scorer
from plate_eval.data import sha256
from plate_eval.parse import classify

AMENDMENTS = config.AMENDMENTS_FILE  # read before a fixture repoints the paths
PROMPTS = config.PROMPTS_DIR
COMMITTED_RAW = config.RAW_DIR
COMMITTED_TRIAL = config.TRIAL_DIR
SONNET, SONNET_5_6, OPUS = "claude-sonnet-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
SECRET = "sk-test-not-a-key-0123456789"
P3_SHA256 = "70d59181a40625a61891537109f53f9d7331cab8f9b0361dfae08bec1a9eb006"  # amendment 6
SMALL_PORTIONS = (
    "If the plate holds only a small portion, such as a side, a snack or a few bites, give it its "
    "small weight, and add fat only where the food was cooked in it or dressed with it."
)
IN, OUT, THINKING = 680, 181, 120  # tokens of every fake reply; the candidates think
PER_SONNET = (IN * 2 + OUT * 10) / 1e6  # USD, Claude Sonnet 5.5 and Claude Sonnet 5.6
PER_OPUS = (IN * 4 + OUT * 20) / 1e6
WORST_SONNET = (1000 * 2 + 600 * 10) / 1e6  # rule 16's worst case of a call
WORST_SONNET_5_6 = (1000 * 2 + 2000 * 10) / 1e6
WORST_OPUS = (1000 * 4 + 2000 * 20) / 1e6
NAN = float("nan")


def up(x: float) -> float:
    return float(np.nextafter(x, np.inf))


def down(x: float) -> float:
    return float(np.nextafter(x, -np.inf))


def amendment_7() -> str:
    text = AMENDMENTS.read_text()
    return text[text.index("## Amendment 7:") :]


def test_p4_is_p3_with_one_line_on_small_portions() -> None:
    p3 = (PROMPTS / "p3.txt").read_bytes()
    p4 = (PROMPTS / "p4.txt").read_bytes()
    assert sha256(p3) == P3_SHA256
    lines = p3.decode().split("\n")
    assert p4.decode().split("\n") == [*lines[:3], SMALL_PORTIONS, *lines[3:]]
    assert (len(p3.decode().strip()), len(p4.decode().strip())) == (521, 697)
    text = amendment_7()
    assert "Its stripped text has 697 characters, 176 more than P3's 521." in text
    assert f"(SHA-256 `{sha256(p4)}`)" in text
    assert f"```\n{p4.decode().strip()}\n```" in text


def test_the_code_matches_the_registered_amendment() -> None:
    text = " ".join(amendment_7().split())
    assert {name: (s.model, s.cells) for name, s in a7.STAGES.items()} == {
        "prompt": (SONNET, {"D": "original", "E": "large"}),
        "sonnet": (SONNET_5_6, {"F": "large", "G": "original"}),
        "opus": (OPUS, {"H": "large", "I": "original"}),
    }
    assert "Stage 1, `claude-sonnet-5-5` with P4: D on the sample, then E on L300." in text
    assert "Stage 2, `claude-sonnet-5-6` with X: F on L300, then G on the sample." in text
    assert "Stage 3, `claude-opus-5-6` with X: H on L300, then I on the sample." in text
    candidate = {"max_tokens": 2000, "output_config": {"effort": "low"}}
    assert runner.model_params(SONNET) == {"max_tokens": 600, "thinking": {"type": "between_tools"}}
    assert runner.model_params(SONNET_5_6) == runner.model_params(OPUS) == candidate
    assert '`max_tokens` 2,000, `output_config` `{"effort": "low"}` and no `thinking` field' in text
    assert config.PRICES[SONNET] == config.PRICES[SONNET_5_6] == (2.0, 10.0)
    assert config.PRICES[OPUS] == (4.0, 20.0)
    assert "Claude Sonnet 5.5 and Claude Sonnet 5.6 2 and 10 USD, Claude Opus 5.6 4 and 20" in text
    assert f"pricing, read {config.A7_PRICES_READ})" in text
    assert large.PRICE_AGE_MAX == timedelta(hours=24) and "more than 24 hours old" in text
    assert config.A7_COST_CAP_USD == 19.50 and "with a cap of 19.50 USD" in text
    assert large.worst_case(1000, SONNET) == pytest.approx(WORST_SONNET) == pytest.approx(0.008)
    worst = large.worst_case(1000, SONNET_5_6)
    assert worst == pytest.approx(WORST_SONNET_5_6) == pytest.approx(0.022)
    assert large.worst_case(1000, OPUS) == pytest.approx(WORST_OPUS) == pytest.approx(0.044)
    assert "0.0080 USD for Claude Sonnet 5.5, 0.0220 USD for Claude Sonnet 5.6 and 0.0440" in text
    assert "If C + 600 x m is above 19.50 USD" in text
    assert a7.stage_cells("prompt", "p4") == {
        "D": (SONNET, "original", "p4"),
        "E": (SONNET, "large", "p4"),
    }
    assert a7.stage_cells("opus", "p3") == {
        "H": (OPUS, "large", "p3"),
        "I": (OPUS, "original", "p3"),
    }
    assert "`eval/raw/amendment-7/<model>/<set>/<prompt>/<dish>.json`" in text
    path = COMMITTED_RAW / "amendment-7" / OPUS / "large" / "p4" / "dish_1.json"
    assert a7.cell_path((OPUS, "large", "p4"), "dish_1") == path
    assert "`eval/trial/amendment-7/claude-sonnet-5-5/p4/`" in text
    assert "`eval/trial/amendment-7/claude-sonnet-5-6/<X>/`" in text
    assert "`eval/trial/amendment-7/claude-opus-5-6/<X>/`" in text
    trial = a7.trial_todo("opus", "p3")
    assert len(trial) == 11 and [d for _, d, _ in trial] == [*large.trial_ids(), trial[0][1]]
    assert trial[-1][2] == COMMITTED_TRIAL / "amendment-7" / OPUS / "p3" / f"{trial[0][1]}-2.json"
    assert f"`eval/trial/{config.A7_RUN_FILE}` and `eval/raw/{config.A7_RUN_FILE}`" in text
    assert "`cells_large.tsv` in the same way, with its SHA-256 " in text
    assert f"`{config.A7_LARGE_TABLE_SHA256}`" in text
    assert config.BAR_MAX_NOT_OK == 15 and "at most 15 of each are not valid" in text
    assert (config.A7_MAX_SLOW, config.A7_SLOW_S) == (3, 60.0)
    assert "at most 3 of each are replies whose attempt took more than 60 seconds" in text
    assert config.A7_BIAS_MARGIN == 0.03 and "minus P3's is at least -0.03" in text
    assert config.A7_MAE_MARGIN_KCAL == 10 and config.A7_SAMPLE_MAE_MARGIN_KCAL == 15
    assert config.A7_SAMPLE_BIAS_MARGIN == 0.12 and "are at most 15 kcal and at most 0.12" in text
    assert "or for the floor an unbiased model, fails at most about one time in ten" in text
    assert "0.642 for relative errors and 0.658 for absolute errors" in text
    assert "MAE minus P3's is at most 10 kcal" in text
    assert config.A7_APP_IMAGE_TOKENS == 622 and "raised by 622" in text
    assert config.A7_DEFAULT_PRICE_USD == 0.020 and "a price per meal of at most 0.020 USD" in text
    assert "`eval/results/per_call_a7.tsv`, `cells_a7.tsv`, `differences_a7.tsv` and " in text
    assert "`decision_a7.tsv`" in text and 'the section "Amendment 7"' in text
    assert {SONNET_5_6, OPUS} < config.EMPTY_THINK_MODELS  # amendment 6's handling: every cell
    assert config.A7_OWN_BIAS_FLOOR == 0.15 and "own mean relative bias is at least -0.15" in text
    assert "so 0.03 is 3 percentage points" in text
    assert all(f"`eval/raw/{a7.ended_file(stage)}`" in text for stage in a7.STAGES)
    assert a7.ended_file("opus") == "amendment-7-opus-ended.txt"
    assert "within 7 days of a stop or a pause" in text
    assert "to at least 25 USD, which replaces the protocol's 5 USD" in text
    assert "0.088 USD in stage 2 (4 x 0.0220 USD) and 0.176 USD in stage 3 (4 x 0.0440" in text
    assert "at most about 19.68 USD" in text


def test_the_expected_tokens_are_those_of_p3s_records() -> None:
    def usages(root: Path) -> list[dict]:
        records = [json.loads(p.read_text()) for p in sorted(root.glob("*.json"))]
        return [r["response"]["usage"] for r in records]

    sample = usages(COMMITTED_RAW / "amendment-6" / "original" / "p3")
    l300 = usages(COMMITTED_RAW / "amendment-6" / "large" / "p3")
    trial = usages(COMMITTED_TRIAL / "amendment-6" / "large" / "p3")
    assert {u["input_tokens"] for u in sample + l300 + trial} == {613}
    assert a7.INPUT_TOKENS == 613 + 67
    for found, key in ((sample, "original"), (l300, "large"), (trial, "trial")):
        assert round(statistics.mean(u["output_tokens"] for u in found), 1) == a7.OUTPUT_TOKENS[key]
    assert max(u["output_tokens"] for u in sample + l300) == a7.LONGEST_SONNET_REPLY == 508
    text = " ".join(amendment_7().split())
    assert "613 input tokens per call, and 130.4 output tokens on average on the sample" in text
    assert "and 180.9 on L300. P4 adds about 67 input tokens." in text
    assert "P3's longest reply (508 tokens)" in text


def test_the_dry_run_needs_no_key_and_calls_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(data, "http_get", lambda url: pytest.fail(f"downloaded {url}"))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: pytest.fail("built a client"))
    assert cli.main(["run-a7", "--dry-run"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert [line.split(" calls, ")[0] for line in lines if " calls, " in line][:9] == [
        "trial claude-sonnet-5-5/p4: 11",
        "D claude-sonnet-5-5/original/p4: 300",
        "E claude-sonnet-5-5/large/p4: 300",
        "trial claude-sonnet-5-6/X: 11",
        "F claude-sonnet-5-6/large/X: 300",
        "G claude-sonnet-5-6/original/X: 300",
        "trial claude-opus-5-6/X: 11",
        "H claude-opus-5-6/large/X: 300",
        "I claude-opus-5-6/original/X: 300",
    ]
    for cost in (
        "0.0280 USD",
        "0.7992 USD",
        "0.9507 USD",
        "0.0280 / 0.0610 / 0.1380 USD",
        "0.9507 / 1.8507 / 3.9507 USD",
        "0.7992 / 1.6992 / 3.7992 USD",
        "0.0560 / 0.1220 / 0.2760 USD",
        "1.9014 / 3.7014 / 7.9014 USD",
        "1.5984 / 3.3984 / 7.5984 USD",
    ):
        assert cost in out
    assert "expected total for 1833 calls: 7.1116 / 12.6106 / 25.4416 USD" in out
    assert "89.3038 USD, which rule 16 stops at 19.50 USD" in out
    assert (
        "0.0080 USD (claude-sonnet-5-5), 0.0220 USD (claude-sonnet-5-6) or 0.0440 USD "
        "(claude-opus-5-6) is reserved" in out
    )
    assert "what a later stage would need is not counted" in out
    text = " ".join(amendment_7().split())
    assert "At 300 per call the 1,833 calls cost 12.61 USD (trials 0.21, D 0.80, E 0.95, F " in text
    assert "1.85, G 1.70, H 3.70, I 3.40); at 0 they cost 7.11 USD and at 1,000 they " in text
    assert "would cost 25.44 USD, above the cap" in text
    assert "the calls would cost 89.30 USD" in text


# The decisions' bullets: inclusive bounds, values compared as computed in 64-bit floats, and a
# value that could not be computed (NaN) fails.


@pytest.mark.parametrize(
    ("low", "high", "p4_bias", "p3_bias", "p4_mae", "p3_mae", "holds"),
    [
        (-0.30, -0.20, 0.05, 0.30, 90.0, 100.0, True),
        (-0.30, down(0.0), 0.05, 0.30, 90.0, 100.0, True),
        (-0.30, 0.0, 0.05, 0.30, 90.0, 100.0, False),  # an endpoint at 0 does not exclude 0
        (0.0, 0.20, 0.05, 0.30, 90.0, 100.0, False),
        (-0.30, -0.20, -0.30, 0.30, 90.0, 100.0, False),  # the same size is not smaller
        (-0.30, -0.20, down(-0.30) + 2 * 0.30, 0.30, 90.0, 100.0, True),
        (-0.30, -0.20, 0.05, 0.30, 100.0, 100.0, True),  # an equal MAE is not above
        (-0.30, -0.20, 0.05, 0.30, up(100.0), 100.0, False),
        (NAN, NAN, 0.05, 0.30, 90.0, 100.0, False),
        (-0.30, -0.20, NAN, 0.30, 90.0, 100.0, False),
        (-0.30, -0.20, 0.05, 0.30, NAN, 100.0, False),
    ],
)
def test_the_prompt_decisions_bullet_on_the_sample(
    low: float,
    high: float,
    p4_bias: float,
    p3_bias: float,
    p4_mae: float,
    p3_mae: float,
    holds: bool,
) -> None:
    assert scorer.prompt_sample_bullet(low, high, p4_bias, p3_bias, p4_mae, p3_mae) is holds


@pytest.mark.parametrize(
    ("bias_low", "mae_high", "holds"),
    [
        (-0.03, 10.0, True),
        (down(-0.03), 10.0, False),
        (-0.03, up(10.0), False),
        (0.2, -40.0, True),
        (NAN, 0.0, False),
        (0.0, NAN, False),
    ],
)
def test_the_prompt_decisions_bullet_on_l300(bias_low: float, mae_high: float, holds: bool) -> None:
    assert scorer.prompt_large_bullet(bias_low, mae_high) is holds


@pytest.mark.parametrize(
    ("mae_high", "own_bias", "sonnet_bias", "holds"),
    [
        (down(0.0), 0.05, 0.05, True),
        (0.0, 0.01, 0.05, False),  # the upper end must be below 0
        (-30.0, -0.05, 0.05, True),  # an equal size is not above
        (-30.0, up(0.05), 0.05, False),
        (-30.0, 0.0, -0.05, True),
        (NAN, 0.0, 0.05, False),
        (-30.0, NAN, 0.05, False),
    ],
)
def test_the_model_decisions_bullet_on_l300(
    mae_high: float, own_bias: float, sonnet_bias: float, holds: bool
) -> None:
    assert scorer.model_large_bullet(mae_high, own_bias, sonnet_bias) is holds


@pytest.mark.parametrize(
    ("mae_high", "bias_high", "own_low", "holds"),
    [
        (15.0, 0.12, -0.15, True),
        (15.0, 0.0, 0.0, True),
        (0.0, 0.12, 0.0, True),
        (0.0, 0.0, -0.15, True),
        (up(15.0), 0.12, -0.15, False),
        (15.0, up(0.12), -0.15, False),
        (15.0, 0.12, down(-0.15), False),  # its own bias may not reach far below 0
        (-50.0, -0.2, 0.0, True),
        (-50.0, -0.2, -0.3, False),  # far under the reference, though below Sonnet's bias
        (NAN, 0.0, 0.0, False),
        (0.0, NAN, 0.0, False),
        (0.0, 0.0, NAN, False),
    ],
)
def test_the_model_decisions_bullet_on_the_sample(
    mae_high: float, bias_high: float, own_low: float, holds: bool
) -> None:
    assert scorer.model_sample_bullet(mae_high, bias_high, own_low) is holds


@pytest.mark.parametrize(
    ("recorded", "valid", "slow", "latency", "holds"),
    [
        (300, 285, 0, False, True),  # 15 not valid
        (300, 284, 0, False, False),
        (299, 299, 0, False, False),
        (300, 300, 3, True, True),
        (300, 300, 4, True, False),
        (300, 300, 4, False, True),  # Claude Sonnet 5.5's cells have no bound on seconds
    ],
)
def test_a_cells_counts(recorded: int, valid: int, slow: int, latency: bool, holds: bool) -> None:
    counts = {
        "n_sampled": 300,
        "n_recorded": recorded,
        "partial": recorded < 300,
        "n_valid": valid,
        "n_slow": slow,
    }
    checks = scorer.a7_count_checks(counts, latency)
    assert all(ok for _, _, ok in checks.values()) is holds


@pytest.mark.parametrize(
    ("qualifies", "price", "use"),
    [(True, 0.020, "default"), (True, up(0.020), "offered"), (False, 0.001, "unchanged")],
)
def test_the_price_per_meal_bounds_a_candidates_use(
    qualifies: bool, price: float, use: str
) -> None:
    assert scorer.app_use(qualifies, price) == use


# The outcome for the app: (use of Claude Sonnet 5.6, use of Claude Opus 5.6, upper end of H minus
# F's MAE on L300, the default, the models offered beside it).
OUTCOMES = [
    ("unchanged", "unchanged", -9.0, SONNET, ()),
    ("default", "unchanged", -9.0, SONNET_5_6, ()),
    ("offered", "unchanged", -9.0, SONNET, (SONNET_5_6,)),
    ("unchanged", "default", 9.0, OPUS, ()),
    ("unchanged", "offered", -9.0, SONNET, (OPUS,)),
    ("default", "default", -9.0, OPUS, (SONNET_5_6,)),
    ("default", "default", 9.0, SONNET_5_6, (OPUS,)),
    ("default", "offered", -9.0, SONNET_5_6, (OPUS,)),
    ("offered", "default", 9.0, OPUS, (SONNET_5_6,)),
    ("offered", "offered", -9.0, SONNET, (SONNET_5_6, OPUS)),
]


@pytest.mark.parametrize(
    ("sonnet", "opus", "mae_high", "default", "offered"),
    [
        *OUTCOMES,
        ("default", "default", down(0.0), OPUS, (SONNET_5_6,)),
        ("default", "default", 0.0, SONNET_5_6, (OPUS,)),  # the upper end must be below 0
        ("default", "default", NAN, SONNET_5_6, (OPUS,)),
    ],
)
def test_the_apps_models_follow_from_both_candidates(
    sonnet: str, opus: str, mae_high: float, default: str, offered: tuple[str, ...]
) -> None:
    assert scorer.app_models({"sonnet": sonnet, "opus": opus}, mae_high) == (default, offered)


def test_the_outcome_table_of_the_amendment_is_the_one_the_code_applies() -> None:
    uses = {
        "does not qualify": "unchanged",
        "qualifies, at most 0.020 USD": "default",
        "qualifies, above 0.020 USD": "offered",
    }
    models = {"Claude Sonnet 5.6": SONNET_5_6, "Claude Opus 5.6": OPUS}
    text = amendment_7()
    table = text[text.index("### The outcome for the app") : text.index("### Early ends")]
    rows = [line for line in table.splitlines() if line.startswith("| ")][1:]
    written = []
    for row in rows:
        sonnet, opus, high, default, offered = (c.strip() for c in row.strip("|").split("|"))
        for value in {"below 0": (-9.0,), "0 or above": (0.0, 9.0), "any": (-9.0, 9.0)}[high]:
            stays = default == "none, Claude Sonnet 5.5 stays"
            expected = (
                SONNET if stays else models[default],
                () if offered == "none" else tuple(models[m] for m in offered.split(" and ")),
            )
            found = scorer.app_models({"sonnet": uses[sonnet], "opus": uses[opus]}, value)
            assert found == expected
        written.append((uses[sonnet], uses[opus], high))
    assert len(written) == len(set(written)) == len(OUTCOMES) == 10
    assert {(s, o) for s, o, _ in written} == {(s, o) for s in uses.values() for o in uses.values()}


# The decisions, one bullet at a time. The metrics of each cell are (point, low, high): low and high
# are the ends of its 95% interval. The resamples are paired and only one cell of a difference
# varies, or both alike, so the ends of a difference are the differences of the ends.
MAE, BIAS = "mae", "mean_relative_bias"
METRICS = {
    ("A", MAE): (100, 100, 100),
    ("A", BIAS): (0.30, 0.30, 0.30),
    ("C", MAE): (180, 180, 180),
    ("C", BIAS): (-0.05, -0.05, -0.05),
    ("D", MAE): (90, 90, 90),
    ("D", BIAS): (0.10, 0.10, 0.10),
    ("E", MAE): (180, 180, 180),
    ("E", BIAS): (-0.06, -0.06, -0.06),
    ("F", MAE): (160, 150, 170),
    ("F", BIAS): (-0.04, -0.06, -0.02),
    ("H", MAE): (140, 130, 150),
    ("H", BIAS): (-0.03, -0.05, -0.01),
    **{(cell, MAE): (92, 85, 100) for cell in "GI"},
    **{(cell, BIAS): (0.10, 0.04, 0.16) for cell in "GI"},
}


@pytest.fixture
def score_of(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., scorer.A7Score]:
    """a7_score on cells with all their records and METRICS, but for the values given. The replies
    of a cell have OUT output tokens, but for the cells given."""

    def score(
        changed: dict[tuple[str, str], tuple] | None = None, tokens: dict[str, int] | None = None
    ) -> scorer.A7Score:
        table = METRICS | (changed or {})

        def cell(name: str, key: tuple[str, str, str], reused: bool, *_: object) -> scorer.A7Cell:
            counts = dict.fromkeys(("n_sampled", "n_recorded", "n_valid"), 300)
            answer = reply(model=key[0], output_tokens=(tokens or {}).get(name, OUT))
            point, resampled = {}, {}
            for metric in scorer.LARGE_METRICS:
                value, low, high = table.get((name, metric), (0, 0, 0))
                point[metric] = value
                resampled[metric] = np.array([low] * 10 + [value] * 80 + [high] * 10, dtype=float)
            return scorer.A7Cell(
                name,
                key,
                reused,
                rows=[],
                counts=counts | {"partial": False, "n_slow": 0},
                records={"dish_x": record_of(key[0], lambda kwargs: answer)},
                found=(point, resampled),
            )

        monkeypatch.setattr(scorer, "a7_cell", cell)
        monkeypatch.setattr(config, "RAW_DIR", tmp_path)  # no ended file
        return scorer.a7_score(["dish_x"], ["dish_x"], {"dish_x": 500.0}, 1)

    return score


@pytest.mark.parametrize(
    ("stage", "cell", "metric", "values"),
    [
        ("prompt", "D", BIAS, (0.10, 0.02, 0.31)),  # D minus A holds 0
        ("prompt", "D", BIAS, (-0.31, -0.35, -0.27)),  # clearly below A, but larger in size
        ("prompt", "D", MAE, (101, 101, 101)),
        ("prompt", "E", BIAS, (-0.06, -0.09, -0.03)),  # E minus C: low -0.04, high 0.02
        ("prompt", "E", MAE, (180, 170, 191)),  # E minus C: 0, high 11
        *(
            (stage, cell, metric, values)
            for stage, first, second in (("sonnet", "F", "G"), ("opus", "H", "I"))
            for cell, metric, values in (
                (first, MAE, (160, 150, 181)),  # minus E: -20, high 1
                (first, BIAS, (-0.08, -0.10, -0.06)),  # larger than E's in size, not than D's
                (second, MAE, (92, 85, 106)),  # minus D: 2, high 16
                (second, BIAS, (0.10, 0.04, 0.23)),  # minus D: 0, high 0.13
                (second, BIAS, (0.00, -0.16, 0.10)),  # its own low; the first cell's is -0.06
            )
        ),
    ],
)
def test_one_failing_bullet_settles_its_own_decision_only(
    score_of: Callable[..., scorer.A7Score],
    stage: str,
    cell: str,
    metric: str,
    values: tuple[float, float, float],
) -> None:
    passed = {"prompt": "p4", "sonnet": "qualifies", "opus": "qualifies"}
    assert score_of().outcome == passed
    score = score_of({(cell, metric): values})
    failed = "p3" if stage == "prompt" else "does not qualify"
    assert score.outcome == passed | {stage: failed}
    assert score.early == dict.fromkeys(a7.STAGES, False) | {stage: cell in "DFH"}
    assert score.app[0] == (SONNET_5_6 if stage == "opus" else OPUS)


def test_the_upper_end_of_h_minus_f_decides_between_two_that_qualify(
    score_of: Callable[..., scorer.A7Score],
) -> None:
    assert score_of().app == (OPUS, (SONNET_5_6,))  # H minus F: high -20
    score = score_of({("H", MAE): (155, 145, 172)})  # H minus F: -5, high 2
    assert score.outcome["opus"] == "qualifies" and score.app == (SONNET_5_6, (OPUS,))


def test_a_candidates_price_is_over_the_replies_of_both_its_cells(
    score_of: Callable[..., scorer.A7Score],
) -> None:
    score = score_of(tokens={"F": 100, "G": 300, "H": 181, "I": 1500})
    assert score.price["sonnet"] == pytest.approx((IN + 622) * 2e-6 + 200 * 10e-6)
    assert score.price["opus"] == pytest.approx((IN + 622) * 4e-6 + 840.5 * 20e-6)
    assert score.app == (SONNET_5_6, (OPUS,))  # above 0.020 USD; H alone costs 0.0088 USD


def test_the_reused_cells_keep_their_published_intervals() -> None:
    # The committed records of amendment 6, each set on its own draws.
    reference = {r["dish_id"]: float(r["ref_kcal"]) for r in rows_of("per_call_large.tsv")}
    published = {(r["set"], r["variant"], r["metric"]): r for r in rows_of("variants_large.tsv")}
    score = scorer.a7_score(
        runner.checked_sample(), large.checked_large_sample(), reference, config.BOOTSTRAP_RESAMPLES
    )
    for name in ("A", "C"):
        cell = score.cells[name]
        for metric in scorer.LARGE_METRICS:
            row = published[cell.cell[1], "p3", metric]
            expected = (float(row["low"]), float(row["high"]))
            assert scorer.interval(cell.found[1][metric]) == pytest.approx(expected)


# Requests, records and their cost


def reply(
    kcal: float = 500.0,
    *,
    model: str = OPUS,
    input_tokens: int = IN,
    output_tokens: int = OUT,
    thinking: str | None = None,
) -> Message:
    """A reply of one item; with thinking, a thinking block first, as the candidates send."""
    content: list[dict] = []
    usage: dict = {"input_tokens": input_tokens, "output_tokens": output_tokens}
    if thinking is not None:
        content.append({"type": "thinking", "thinking": thinking, "signature": "sig"})
        usage["output_tokens_details"] = {"thinking_tokens": THINKING}
    text = json.dumps({"items": [{"name": "rice", "grams": 300, "kcal": kcal}]})
    content.append({"type": "text", "text": text})
    return Message(
        id="msg_a7",
        content=content,
        model=model,
        role="assistant",
        stop_reason="end_turn",
        stop_sequence=None,
        type="message",
        usage=usage,
    )


def lost(kwargs: dict) -> Message:
    raise connection_error()


def record_of(model: str, answer: Callable[[dict], Message]) -> dict:
    p4 = runner.read_prompt("p4")
    return runner.make_record(FakeClient(answer), model, p4, "dish_x", png(), lambda s: None)


def test_thinking_blocks_are_kept_and_never_parsed() -> None:
    hidden = json.dumps({"items": [{"name": "rice", "grams": 300, "kcal": 999}]})
    record = record_of(OPUS, lambda kwargs: reply(130.0, thinking=hidden))
    assert record["request"]["output_config"] == {"effort": "low"}
    assert "thinking" not in record["request"] and record["request"]["max_tokens"] == 2000
    blocks = record["response"]["content"]
    assert [b["type"] for b in blocks] == ["thinking", "text"] and blocks[0]["thinking"] == hidden
    assert (classify(record).status, classify(record).pred_kcal) == ("ok", 130.0)

    def only_thinking(kwargs: dict) -> Message:
        answer = reply(thinking=hidden)
        answer.content = answer.content[:1]
        return answer

    record = record_of(OPUS, only_thinking)
    assert (classify(record).status, classify(record).reason) == ("invalid", "empty_text")


@pytest.mark.parametrize(
    ("model", "settings"),
    [
        (
            SONNET,
            '"max_tokens":600,"messages":[MESSAGE],"model":"claude-sonnet-5-5",'
            '"thinking":{"type":"between_tools"}',
        ),
        (
            SONNET_5_6,
            '"max_tokens":2000,"messages":[MESSAGE],"model":"claude-sonnet-5-6",'
            '"output_config":{"effort":"low"}',
        ),
        (
            OPUS,
            '"max_tokens":2000,"messages":[MESSAGE],"model":"claude-opus-5-6",'
            '"output_config":{"effort":"low"}',
        ),
    ],
)
def test_the_request_of_each_model_byte_for_byte(model: str, settings: str) -> None:
    image = '{"type":"image","source":{"type":"base64","media_type":"image/png","data":DATA}}'
    text = '{"type":"text","text":TEXT}'
    body = "{" + settings.replace("MESSAGE", f'{{"role":"user","content":[{image},{text}]}}') + "}"
    body = body.replace("DATA", json.dumps(base64.b64encode(png()).decode()))
    body = body.replace("TEXT", json.dumps(runner.read_prompt("p4").text, ensure_ascii=False))
    sent = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(200, json=reply(model=model).model_dump(mode="json"))

    client = anthropic.Anthropic(api_key=SECRET, base_url=config.LARGE_BASE_URL, max_retries=0)
    client._client = httpx2.Client(transport=httpx2.MockTransport(answer))
    record = runner.make_record(
        client, model, runner.read_prompt("p4"), "dish_x", png(), lambda s: None
    )
    (request,) = sent
    assert request.content.decode() == body
    assert str(request.url) == "https://api.anthropic.com/v1/messages"
    assert "anthropic-beta" not in request.headers
    assert classify(record).status == "ok"


def test_a_refusal_is_not_valid_and_counts_at_its_usage() -> None:
    def refused(kwargs: dict) -> Message:
        return reply(output_tokens=0).model_copy(update={"stop_reason": "refusal", "content": []})

    record = record_of(OPUS, refused)
    assert classify(record).status == "refusal"
    assert large.cost(record) == pytest.approx(IN * 4e-6)
    assert scorer.price_per_meal([record]) == pytest.approx((IN + 622) * 4e-6)


def test_each_attempt_records_its_seconds() -> None:
    # A clock that only the attempts, the waits between them and the conversion of a reply move.
    now = 100.0

    def wait(seconds: float) -> None:
        nonlocal now
        now += seconds

    class SlowReply:
        def model_dump(self, mode: str) -> dict:
            wait(0.003)
            return reply().model_dump(mode=mode)

    overloaded = status_error(anthropic.InternalServerError, 529)
    unavailable = status_error(anthropic.InternalServerError, 503, {"retry-after": "7"})
    for steps, expected, total in (
        (
            [(1.5, overloaded), (4.25, unavailable), (59.999, SlowReply())],
            [(529, 1.5), (503, 4.25), (200, 59.999)],
            1.5 + 2 + 4.25 + 7 + 59.999 + 0.003,
        ),
        ([(0.75, overloaded), (5.5, connection_error())], [(529, 0.75), (None, 5.5)], 8.25),
    ):

        def answer(kwargs: dict, steps: list = steps) -> SlowReply:
            seconds, result = steps.pop(0)
            wait(seconds)
            if isinstance(result, Exception):
                raise result
            return result

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: now))
            record = runner.make_record(
                FakeClient(answer), OPUS, runner.read_prompt("p4"), "dish_x", png(), wait
            )
        assert [(a["status"], a["elapsed_s"]) for a in record["attempts"]] == expected
        assert record["elapsed_s"] == pytest.approx(total)
    assert "The seconds are kept to the millisecond." in amendment_7()


@pytest.mark.parametrize(
    ("answered", "status"),
    [
        (OPUS, "ok"),
        (f"{OPUS}-20261201", "ok"),
        (SONNET, "substituted"),
        (SONNET_5_6, "substituted"),
    ],
)
def test_the_model_of_a_reply_must_be_the_one_requested(answered: str, status: str) -> None:
    assert classify(record_of(OPUS, lambda kwargs: reply(model=answered))).status == status


def test_a_records_cost_is_at_its_models_prices() -> None:
    def rejected(kwargs: dict) -> Message:
        raise status_error(anthropic.BadRequestError, 400)

    assert large.cost(record_of(SONNET, lambda kwargs: reply(model=SONNET))) == pytest.approx(
        PER_SONNET
    )
    assert large.cost(record_of(OPUS, lambda kwargs: reply())) == pytest.approx(PER_OPUS)
    assert large.cost(record_of(SONNET, lost)) == pytest.approx(WORST_SONNET)
    assert large.cost(record_of(SONNET_5_6, lost)) == pytest.approx(WORST_SONNET_5_6)
    assert large.cost(record_of(OPUS, lost)) == pytest.approx(WORST_OPUS)
    assert large.cost(record_of(OPUS, rejected)) == 0.0


def test_the_price_per_meal_is_the_mean_of_the_replies_with_the_apps_image() -> None:
    replies = [
        record_of(OPUS, lambda kwargs: reply(input_tokens=680, output_tokens=181)),
        record_of(OPUS, lambda kwargs: reply(input_tokens=700, output_tokens=400)),
    ]
    each = [(680 + 622) * 4e-6 + 181 * 20e-6, (700 + 622) * 4e-6 + 400 * 20e-6]
    price = scorer.price_per_meal([*replies, record_of(OPUS, lost)])
    assert price == pytest.approx(statistics.mean(each))
    assert math.isnan(scorer.price_per_meal([record_of(OPUS, lost)]))


def test_rule_16_reserves_the_worst_case_at_the_prices_of_the_model_called(
    tmp_path: Path,
) -> None:
    halt = tmp_path / "HALTED.txt"
    guard = a7.Guard((), {}, halt, cells={}, model=OPUS)
    assert guard.cap == 19.50
    guard.cost = 19.50 - 2 * WORST_OPUS - 1e-9
    held = [guard.reserve(), guard.reserve()]
    assert held == [pytest.approx(WORST_OPUS)] * 2 and guard.stop is None
    assert guard.reserve() is None  # a third call in flight could pass the cap
    assert guard.stop.rule == "cost" and guard.stop.exit_code == config.EXIT_STOP
    assert "of amendment 7" in guard.stop.detail and "rule: cost\n" in halt.read_text()
    for model, worst in ((SONNET, WORST_SONNET), (SONNET_5_6, WORST_SONNET_5_6)):
        assert a7.Guard((), {}, halt, cells={}, model=model).reserve() == pytest.approx(worst)


# The runs, with a fake client


def kcal_of(dish_id: str) -> float:
    """The fake reference: 100 to 1280 kcal on the sample, 450 to 1185 kcal on the pool."""
    n = int(dish_id.removeprefix("dish_"))
    return 100.0 + 20 * n if n < 500 else 450.0 + 15 * (n - 500)


# A reply's total as a share of the reference, by (model, prompt, set). P3 over-estimates the
# sample; P4 keeps most of it small; Claude Sonnet 5.6 is near the reference on L300 and Claude
# Opus 5.6 is right, so both qualify and Claude Opus 5.6 is better.
FACTORS = {
    (SONNET, "p2", "original"): 1.0,
    (SONNET, "p3", "original"): 1.3,
    (SONNET, "p3", "large"): 0.95,
    (SONNET, "p4", "original"): 1.05,
    (SONNET, "p4", "large"): 0.95,
    **{(SONNET_5_6, p, "original"): 1.0 for p in ("p3", "p4")},
    **{(SONNET_5_6, p, "large"): 0.98 for p in ("p3", "p4")},
    **{(OPUS, p, s): 1.0 for p in ("p3", "p4") for s in ("original", "large")},
}
IMAGES: dict[str, str] = {}
TEXTS: dict[str, str] = {}


def answers(
    factors: dict[tuple[str, str, str], float] | None = None, **reply_args: object
) -> Callable[[dict], Message]:
    table = FACTORS | (factors or {})

    def answer(kwargs: dict) -> Message:
        image = base64.b64decode(kwargs["messages"][0]["content"][0]["source"]["data"])
        dish_id = IMAGES[sha256(image)]
        prompt = TEXTS[kwargs["messages"][0]["content"][1]["text"]]
        set_name = "original" if int(dish_id.removeprefix("dish_")) < 500 else "large"
        model = kwargs["model"]
        kcal = table[model, prompt, set_name] * kcal_of(dish_id)
        thinking = None if model == SONNET else "Rice, about 300 g."
        return reply(kcal, model=model, thinking=thinking, **reply_args)

    return answer


@pytest.fixture
def a7_setup(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[str], list[str]]:
    """The workspace of 30 sample dishes, a pool of 50 large dishes and L300 of 30 drawn from it,
    the bucket serving each dish's PNG, the reference energies in the cache, the protocol's P2
    records and amendment 6's cells A and C, and an amendments file with the headings the run file
    hashes. The published tables are taken as unchanged; their own tests check them."""
    ids = workspace(30)
    monkeypatch.setattr(config, "TRIAL_DIR", tmp_path / "trial")
    amendments = tmp_path / "evaluation-amendments.md"
    amendments.write_text(
        "# Amendments\n\n## Amendment 3: three\n\nThree.\n\n## Amendment 6: six\n\nSix.\n\n"
        "## Amendment 7: seven\n\nSeven.\n"
    )
    monkeypatch.setattr(config, "AMENDMENTS_FILE", amendments)
    decisions = tmp_path / "DECISIONS.md"
    decisions.write_text("# Decisions\n\n## D059: seven\n\nDate: 2026-12-19\n\nSeven.\n")
    monkeypatch.setattr(config, "DECISIONS_FILE", decisions)
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2]))
    monkeypatch.setattr(a7, "published_changes", lambda original, large_ids: [])
    for name in (
        "LARGE_POOL_FILE",
        "LARGE_EXCLUDED_FILE",
        "LARGE_IMAGES_FILE",
        "LARGE_SAMPLE_FILE",
    ):
        monkeypatch.setattr(config, name, tmp_path / getattr(config, name).name)
    pool = [f"dish_{500 + i}" for i in range(50)]
    sampler.write_ids(config.LARGE_POOL_FILE, pool)
    sampler.write_ids(config.LARGE_SAMPLE_FILE, sampler.draw_large_sample(pool))
    rows = "".join(f"{d}\t{sha256(png(tag=d))}\t640\t480\n" for d in pool)
    config.LARGE_IMAGES_FILE.write_text("dish_id\tsha256\twidth\theight\n" + rows)
    dishes = [*sampler.read_ids(config.POOL_FILE), *pool]
    metadata = "".join(f"{d},{kcal_of(d)}\n" for d in dishes)
    (config.CACHE_DIR / "dish_metadata_cafe1.csv").write_text(metadata)
    (config.CACHE_DIR / "dish_metadata_cafe2.csv").write_text("")
    IMAGES.clear()
    IMAGES.update({sha256(png(tag=d)): d for d in dishes})
    TEXTS.clear()
    TEXTS.update({runner.read_prompt(p).text: p for p in ("p2", "p3", "p4")})
    client = FakeClient(answers())
    l300 = sampler.read_ids(config.LARGE_SAMPLE_FILE)
    for prompt, path_of, set_ids in (
        ("p2", lambda d: runner.raw_path(SONNET, "p2", d), ids),
        ("p3", lambda d: large.cell_path(config.RAW_DIR, ("original", "p3"), d), ids),  # A
        ("p3", lambda d: large.cell_path(config.RAW_DIR, ("large", "p3"), d), l300),  # C
    ):
        for dish_id in set_ids:
            record = runner.make_record(
                client, SONNET, runner.read_prompt(prompt), dish_id, png(tag=dish_id), lambda s: 0
            )
            data.atomic_write(path_of(dish_id), json.dumps(record).encode())
    return ids, l300


def run(client: FakeClient, stage: str = "prompt", **kwargs: object) -> int:
    kwargs.setdefault("sleep", lambda s: None)
    kwargs.setdefault("prices_read_utc", "2026-12-18T14:00:00Z")
    return a7.run_a7(client, SECRET, stage=stage, **kwargs)


def files(cell: tuple[str, str, str]) -> list[Path]:
    root = a7.cell_path(cell, "x").parent
    return sorted(root.glob("*.json")) if root.exists() else []


def trial_files(model: str, prompt: str) -> list[Path]:
    root = config.TRIAL_DIR / config.A7_ROOT / model / prompt
    return sorted(root.glob("*.json")) if root.exists() else []


def halt_text() -> str:
    return runner.halt_path().read_text()


def dishes_called(client: FakeClient, start: int) -> list[str]:
    return [
        IMAGES[sha256(base64.b64decode(c["messages"][0]["content"][0]["source"]["data"]))]
        for c in client.calls[start:]
    ]


def prompts_sent(client: FakeClient, start: int) -> list[str]:
    return [TEXTS[c["messages"][0]["content"][1]["text"]] for c in client.calls[start:]]


def run_stages(client: FakeClient, *stages: str) -> None:
    for stage in stages:
        assert run(client, stage, trial=True) == 0 and run(client, stage) == 0


def test_stage_1_runs_its_trial_then_d_then_e_with_p4(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, l300 = a7_setup
    client = FakeClient(answers())
    assert run(client) == config.EXIT_REFUSED and client.calls == []  # no trial yet
    assert run(client, trial=True) == 0
    assert len(client.calls) == 11 and len(trial_files(SONNET, "p4")) == 11
    again = config.TRIAL_DIR / "amendment-7" / SONNET / "p4" / f"{large.trial_ids()[0]}-2.json"
    assert again.exists() and prompts_sent(client, 0) == ["p4"] * 11
    out = capsys.readouterr().out
    assert "trial claude-sonnet-5-5/p4: 11/11 recorded; ok 11, invalid 0, error 0" in out
    assert "repeated dish replies equal: yes" in out and "trial check: passed" in out
    assert "rice" not in out
    info = json.loads((config.TRIAL_DIR / config.A7_RUN_FILE).read_text())
    assert info["trial"] is True and info["base_url"] == "https://api.anthropic.com"
    assert info["requests"] == {
        SONNET: {"model": SONNET, "max_tokens": 600, "thinking": {"type": "between_tools"}},
        SONNET_5_6: {
            "model": SONNET_5_6,
            "max_tokens": 2000,
            "output_config": {"effort": "low"},
        },
        OPUS: {"model": OPUS, "max_tokens": 2000, "output_config": {"effort": "low"}},
    }
    assert info["prices_usd_per_million_tokens"] == {
        SONNET: [2.0, 10.0],
        SONNET_5_6: [2.0, 10.0],
        OPUS: [4.0, 20.0],
    }
    assert info["prices_registered"] == config.A7_PRICES_READ and info["cost_cap_usd"] == 19.5
    assert set(info["sha256"]) == {
        "evaluation-protocol.md",
        "p3.txt",
        "p4.txt",
        "pool_ids.txt",
        "sample_ids.txt",
        "large_pool_ids.txt",
        "large_pool_images.tsv",
        "large_sample_ids.txt",
        "evaluation-amendments.md#amendment-3",
        "evaluation-amendments.md#amendment-6",
        "evaluation-amendments.md#amendment-7",
    }

    assert run(client, prices_read_utc="2026-12-18T18:00:00Z") == 0
    assert len(client.calls) == 71 and prompts_sent(client, 11) == ["p4"] * 60
    called = dishes_called(client, 11)
    assert set(called[:30]) == set(ids) and set(called[30:]) == set(l300)  # D, then E
    assert [p.stem for p in files((SONNET, "original", "p4"))] == sorted(ids)
    assert [p.stem for p in files((SONNET, "large", "p4"))] == sorted(l300)
    assert json.loads((config.RAW_DIR / config.A7_RUN_FILE).read_text())["trial"] is False
    out = capsys.readouterr().out
    assert "prompt decision: adopt p4" in out
    assert f"rule 16 sum of the records of amendment 7: {71 * PER_SONNET:.4f} USD" in out
    assert out.rstrip().endswith("finished")
    assert run(client) == 0 and len(client.calls) == 71  # a recorded call is never repeated


def test_each_candidate_waits_for_the_stage_before_it_and_gets_x(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, l300 = a7_setup
    client = FakeClient(answers())
    for stage in ("sonnet", "opus"):
        assert run(client, stage, trial=True) == config.EXIT_REFUSED and client.calls == []
        assert "expected stage 1 (prompt) to have ended" in capsys.readouterr().out
    run_stages(client, "prompt")
    start = len(client.calls)
    assert start == 71
    for stage, model, first, second in (
        ("sonnet", SONNET_5_6, "F", "G"),
        ("opus", OPUS, "H", "I"),
    ):
        assert run(client, stage, trial=True) == 0 and len(client.calls) == start + 11
        request = client.calls[start]
        assert set(request) == {"model", "max_tokens", "output_config", "messages"}
        assert (request["model"], request["max_tokens"]) == (model, 2000)
        assert request["output_config"] == {"effort": "low"}
        assert prompts_sent(client, start) == ["p4"] * 11 and len(trial_files(model, "p4")) == 11
        out = capsys.readouterr().out
        assert f"trial {model}/p4: 11/11 recorded; ok 11" in out
        assert f"thinking tokens per reply: {', '.join(['120'] * 11)}" in out
        if stage == "sonnet":  # stage 3 waits for stage 2, not for its trial only
            assert run(client, "opus", trial=True) == config.EXIT_REFUSED
            assert "expected stage 2 (sonnet) to have ended" in capsys.readouterr().out
        assert run(client, stage) == 0 and len(client.calls) == start + 71
        called = dishes_called(client, start + 11)
        assert set(called[:30]) == set(l300) and set(called[30:]) == set(ids)
        assert [p.stem for p in files((model, "large", "p4"))] == sorted(l300)
        assert [p.stem for p in files((model, "original", "p4"))] == sorted(ids)
        out = capsys.readouterr().out
        assert f"{first} {model}/large/p4: 30/30" in out
        assert f"{second} {model}/original/p4: 30/30" in out
        start = len(client.calls)
        if stage == "sonnet":
            assert f"model decision: {SONNET_5_6} qualifies at 0.0044 USD per meal" in out
            assert "the app: pending until every stage has ended" in out
    assert f"model decision: {OPUS} qualifies at 0.0088 USD per meal" in out
    assert f"the app: {OPUS} may become the default, {SONNET_5_6} may be offered beside it" in out
    total = 142 * PER_SONNET + 71 * PER_OPUS
    assert f"rule 16 sum of the records of amendment 7: {total:.4f} USD" in out


def test_an_early_end_after_d_skips_e_and_x_is_p3(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(answers({(SONNET, "p4", "original"): 1.3}))  # P4 is P3 on the sample
    assert run(client, trial=True) == 0 and run(client) == 0
    assert len(client.calls) == 41 and files((SONNET, "large", "p4")) == []
    assert not runner.halt_path().exists()  # a cell that is not called is not a stop
    out = capsys.readouterr().out
    assert "claude-sonnet-5-5/large/p4 is not called" in out
    assert "prompt decision: p4 is not adopted, E was not called; X is p3" in out
    assert out.rstrip().endswith("finished")
    assert run(client) == 0 and len(client.calls) == 41
    assert run(client, "sonnet", trial=True) == 0 and len(trial_files(SONNET_5_6, "p3")) == 11
    assert prompts_sent(client, 41) == ["p3"] * 11


def test_an_early_end_after_f_skips_g_and_stage_3_is_still_judged(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(answers({(SONNET_5_6, "p4", "large"): 0.7}))  # worse than 5.5
    run_stages(client, "prompt", "sonnet")
    assert len(client.calls) == 82 + 30 and files((SONNET_5_6, "original", "p4")) == []
    assert not runner.halt_path().exists()
    out = capsys.readouterr().out
    assert f"G {SONNET_5_6}/original/p4 is not called" in out
    assert f"model decision: {SONNET_5_6} does not qualify, G was not called" in out
    run_stages(client, "opus")
    out = capsys.readouterr().out
    assert f"model decision: {OPUS} qualifies" in out
    assert f"the app: {OPUS} may become the default\n" in out


def test_an_early_end_after_h_skips_i(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(answers({(OPUS, "p4", "large"): 0.7}))
    run_stages(client, "prompt", "sonnet", "opus")
    assert len(client.calls) == 142 + 11 + 30 and files((OPUS, "original", "p4")) == []
    out = capsys.readouterr().out
    assert f"I {OPUS}/original/p4 is not called" in out
    assert f"model decision: {OPUS} does not qualify, I was not called" in out
    assert f"the app: {SONNET_5_6} may become the default\n" in out


def test_rule_16_stops_stage_3_before_the_call_that_could_pass_the_cap(
    a7_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # One call at a time. Stages 1 and 2 and the trial of stage 3 fit; the 6th call of H can still
    # start, the 7th could pass the cap with its 0.0440 USD. The trial check would hold back H
    # under this cap: the owner's go passes it.
    before_h = 142 * PER_SONNET + 11 * PER_OPUS
    cap = before_h + 5 * PER_OPUS + WORST_OPUS + 1e-9
    monkeypatch.setattr(config, "A7_COST_CAP_USD", cap)
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    client = FakeClient(answers())
    run_stages(client, "prompt", "sonnet")  # their checks do not count what stage 3 needs
    assert run(client, "opus", trial=True) == config.EXIT_PAUSE
    assert "rule: trial_cost\n" in halt_text() and len(client.calls) == 153
    assert run(client, "opus") == config.EXIT_REFUSED and len(client.calls) == 153
    assert run(client, "opus", ack_halt=True) == config.EXIT_STOP
    assert len(client.calls) == 153 + 6 and len(files((OPUS, "large", "p4"))) == 6
    assert "rule: cost\n" in halt_text() and "exit_code: 2\n" in halt_text()
    assert f"cost_usd: {before_h + 6 * PER_OPUS:.4f}" in halt_text()
    assert sum(large.cost(r) for r in a7.recorded().values()) <= cap
    assert run(client, "opus") == config.EXIT_REFUSED  # the owner decides
    assert run(client, "opus", ack_halt=True) == config.EXIT_STOP and len(client.calls) == 159


def test_when_the_money_ends_before_stage_3_it_is_not_run_and_the_app_is_decided(
    a7_setup: tuple[list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ids, _ = a7_setup
    # Stages 1 and 2 fit to the cent: not one call of Claude Opus 5.6 can start.
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 142 * PER_SONNET + WORST_SONNET_5_6)
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    client = FakeClient(answers())
    run_stages(client, "prompt", "sonnet")
    assert run(client, "opus", trial=True) == config.EXIT_STOP and len(client.calls) == 142
    assert "rule: cost\n" in halt_text()
    score_a7(ids)
    assert parts_of()["app", "default"]["value"] == "pending"
    (config.RAW_DIR / a7.ended_file("opus")).write_text("2026-12-28\n")
    capsys.readouterr()
    section = score_a7(ids)
    parts = parts_of()
    assert parts["sonnet", "outcome"]["value"] == "qualifies"
    assert parts["opus", "outcome"]["value"] == "not run"
    assert parts["app", "default"]["value"] == SONNET_5_6
    assert parts["app", "offered beside it"]["value"] == "none"
    text = f"{OPUS} is not judged, its stage was not run"
    assert text in section and text in capsys.readouterr().out
    assert "Stage 3 ended on 2026-12-28" in section
    assert f"The app: {SONNET_5_6} may become the default." in section
    assert run(client, "opus", trial=True, ack_halt=True) == config.EXIT_REFUSED
    assert len(client.calls) == 142


@pytest.mark.parametrize("stage", a7.CANDIDATES)
def test_a_stage_the_owner_does_not_start_ends_with_its_file(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str], stage: str
) -> None:
    # No stop and no pause before the decision, and money left.
    ids, _ = a7_setup
    client = FakeClient(answers())
    run_stages(client, *list(a7.STAGES)[: list(a7.STAGES).index(stage)])
    assert not runner.halt_path().exists()
    (config.RAW_DIR / a7.ended_file(stage)).write_text("2026-12-28\n")
    calls = len(client.calls)
    capsys.readouterr()
    for trial in (True, False):
        assert run(client, stage, trial=trial) == config.EXIT_REFUSED
        assert f"stage {stage} ended on 2026-12-28 and makes no further call" in (
            capsys.readouterr().out
        )
    assert len(client.calls) == calls and trial_files(a7.STAGES[stage].model, "p4") == []
    if stage == "sonnet":  # stage 3 does not wait for it
        run_stages(client, "opus")
    score_a7(ids)
    parts = parts_of()
    assert parts[stage, "outcome"]["value"] == "not run"
    assert parts["app", "default"]["value"] == (OPUS if stage == "sonnet" else SONNET_5_6)
    assert parts["app", "offered beside it"]["value"] == "none"


@pytest.mark.parametrize(("input_tokens", "held"), [(136000, False), (137000, True)])
def test_a_trial_whose_projection_passes_the_cap_pauses_with_exit_3(
    a7_setup: tuple[list[str], list[str]], input_tokens: int, held: bool
) -> None:
    # 30 dishes per cell here: C is the trial's 11 calls, and the run is 60 more. What stages 2 and
    # 3 would need is not counted.
    each = (input_tokens * 2 + OUT * 10) / 1e6
    assert (71 * each > 19.50) is held
    client = FakeClient(answers(input_tokens=input_tokens))
    assert run(client, trial=True) == (config.EXIT_PAUSE if held else 0)
    assert len(client.calls) == 11
    if not held:
        return
    assert "rule: trial_cost\n" in halt_text() and "exit_code: 3\n" in halt_text()
    runner.halt_path().unlink()  # the check holds even without its marker
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11


def test_the_trial_check_of_a_restart_leaves_out_the_stages_own_run_records(
    a7_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The cap fits the trial and the run's 60 calls, whose last one still reserves its worst case.
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 71 * PER_SONNET + WORST_SONNET)
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    client = FakeClient(answers())
    run_stages(client, "prompt")
    files((SONNET, "large", "p4"))[0].unlink()
    assert run(client) == 0 and len(client.calls) == 72


def test_a_run_waits_for_every_trial_record(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    trial_files(SONNET, "p4")[0].unlink()
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    assert "10 of its 11 records exist" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("model", SONNET_5_6),
        ("dish_id", "dish_1"),
        ("prompt_id", "p3"),
        ("prompt_sha256", P3_SHA256),
    ],
)
def test_a_trial_record_of_another_call_refuses_the_start(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str], key: str, value: str
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    for path in trial_files(SONNET, "p4")[:2]:  # the repeated call, then the first
        content = path.read_text()
        path.write_text(json.dumps(json.loads(content) | {key: value}))
        for trial in (True, False):
            assert run(client, trial=trial) == config.EXIT_REFUSED and len(client.calls) == 11
            assert f"{path}: expected {key} " in capsys.readouterr().out
        path.write_text(content)
    assert run(client) == 0 and len(client.calls) == 71


def test_a_trial_without_a_reply_pauses_with_exit_3(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    assert run(FakeClient(lost), trial=True) == config.EXIT_PAUSE
    assert "none of the 11 trial calls returned a reply" in halt_text()
    assert f"cost_usd: {11 * WORST_SONNET:.4f}" in halt_text()


def test_a_refusal_of_the_key_stops_the_run_and_is_not_recorded(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    good = answers()

    def answer(kwargs: dict) -> Message:
        if len(client.calls) > 3:
            raise status_error(anthropic.BadRequestError, 400)
        return good(kwargs)

    client = FakeClient(answer)
    assert run(client, trial=True) == config.EXIT_STOP
    assert len(trial_files(SONNET, "p4")) == 3 and "rule: platform_refusal\n" in halt_text()


@pytest.mark.parametrize("ack_halt", [False, True])
def test_rule_3_holds_on_the_records_a_crash_left(
    a7_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch, ack_halt: bool
) -> None:
    # The 1st and the 20th call of D are lost, and the process ends once the 20th has its record.
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    good, add = answers(), a7.Guard.add

    def answer(kwargs: dict) -> Message:
        return lost(kwargs) if len(client.calls) in (12, 31) else good(kwargs)

    def killed(guard: a7.Guard, *args: object, live: bool = True) -> None:
        if live and len(client.calls) == 31:
            raise RuntimeError("killed")
        add(guard, *args, live=live)

    client = FakeClient(answer)
    assert run(client, trial=True) == 0
    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="killed"):
        patch.setattr(a7.Guard, "add", killed)
        run(client)
    assert len(files((SONNET, "original", "p4"))) == 20 and not runner.halt_path().exists()
    # No marker: there is no stop yet that --ack-halt could acknowledge.
    assert run(client, ack_halt=ack_halt) == config.EXIT_STOP and len(client.calls) == 31
    assert "rule: error_share\n" in halt_text() and "error 2," in halt_text()
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 31
    for calls in (32, 33):  # acknowledged: the run goes on, and the rule holds after each call
        assert run(client, ack_halt=True) == config.EXIT_STOP and len(client.calls) == calls


def test_a_restart_with_a_changed_run_file_refuses_to_start(
    a7_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    assert run(client, trial=True, prices_read_utc="2026-12-19T09:00:00Z") == 0  # read again
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 20.0)
    assert run(client, trial=True) == config.EXIT_REFUSED
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 19.5)
    monkeypatch.setitem(config.PRICES, OPUS, (5.0, 25.0))
    assert run(client, trial=True) == config.EXIT_REFUSED
    monkeypatch.setitem(config.PRICES, OPUS, (4.0, 20.0))
    p4 = config.PROMPTS_DIR / "p4.txt"
    text = p4.read_text()
    p4.write_text(text + "\n")
    assert run(client, trial=True) == config.EXIT_REFUSED
    p4.write_text(text)
    protocol = config.PROTOCOL_FILE.read_text()
    config.PROTOCOL_FILE.write_text(protocol + "changed\n")
    assert run(client, trial=True) == config.EXIT_REFUSED
    config.PROTOCOL_FILE.write_text(protocol)
    amendments = config.AMENDMENTS_FILE.read_text()
    config.AMENDMENTS_FILE.write_text(amendments.replace("Seven.", "Seven, changed."))
    assert run(client, trial=True) == config.EXIT_REFUSED
    config.AMENDMENTS_FILE.write_text(amendments)
    assert run(client, trial=True) == 0 and len(client.calls) == 11


def test_a_run_restarted_with_a_changed_run_file_refuses_to_start(
    a7_setup: tuple[list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(answers())
    run_stages(client, "prompt")
    files((SONNET, "large", "p4"))[0].unlink()
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 20.0)
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 71
    changed = config.RAW_DIR / config.A7_RUN_FILE
    assert f"cost_cap_usd differ from {changed}" in capsys.readouterr().out
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 19.5)
    assert run(client) == 0 and len(client.calls) == 72


def test_a_run_with_other_settings_than_its_trial_refuses_to_start(
    a7_setup: tuple[list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    trial_file = config.TRIAL_DIR / config.A7_RUN_FILE
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 20.0)
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    assert f"cost_cap_usd differ from {trial_file}" in capsys.readouterr().out
    monkeypatch.setattr(config, "A7_COST_CAP_USD", 19.5)
    amendments = config.AMENDMENTS_FILE.read_text()
    config.AMENDMENTS_FILE.write_text(amendments.replace("Seven.", "Seven, changed."))
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    assert f"sha256 differ from {trial_file}" in capsys.readouterr().out
    assert not (config.RAW_DIR / config.A7_RUN_FILE).exists()
    config.AMENDMENTS_FILE.write_text(amendments)
    assert run(client) == 0 and len(client.calls) == 71


def test_a_date_left_to_fill_refuses_every_invocation(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(answers())
    amendments = config.AMENDMENTS_FILE.read_text()
    config.AMENDMENTS_FILE.write_text(amendments.replace("Seven.", "Registered: <date> (UTC)."))
    assert run(client, trial=True) == config.EXIT_REFUSED
    assert "amendment 7 still holds <date>" in capsys.readouterr().out
    config.AMENDMENTS_FILE.write_text(amendments)
    decisions = config.DECISIONS_FILE.read_text()
    config.DECISIONS_FILE.write_text(decisions.replace("2026-12-19", "<date>"))
    for stage, trial in ((s, trial) for s in a7.STAGES for trial in (True, False)):
        assert run(client, stage, trial=trial) == config.EXIT_REFUSED
        assert "D059 still holds <date>" in capsys.readouterr().out
    assert client.calls == []
    config.DECISIONS_FILE.write_text(decisions)
    assert run(client, trial=True) == 0


def test_a_record_that_holds_the_key_is_not_written(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    with pytest.raises(RuntimeError, match="the key appears in the record"):
        run(FakeClient(lambda kwargs: message(SECRET, model=SONNET)), trial=True)
    assert trial_files(SONNET, "p4") == []


def test_a_changed_published_count_refuses_the_start_before_any_call(
    a7_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = ["large p3 n_valid: published '292', computed now '291'"]
    monkeypatch.setattr(a7, "published_changes", lambda original, large_ids: changed)
    client = FakeClient(answers())
    assert run(client, trial=True) == config.EXIT_REFUSED and client.calls == []


def test_the_published_cells_keep_their_counts() -> None:
    # The committed records and tables, as the run checks them before its first call.
    assert a7.published_changes(runner.checked_sample(), large.checked_large_sample()) == []


def test_a_change_that_moves_a_count_of_amendment_6_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(large, "cost", lambda record: 0.0)
    changed = a7.published_changes(runner.checked_sample(), large.checked_large_sample())
    assert any(c.startswith("large p3 cost_usd: published '0.91041'") for c in changed)
    assert not any(c.startswith("original p2 ") for c in changed)  # the protocol's prices


def test_cells_large_written_again_refuses_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("cells.tsv", "cells_local.tsv", "cells_large.tsv"):
        (tmp_path / name).write_bytes((config.RESULTS_DIR / name).read_bytes())
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    original, l300 = runner.checked_sample(), large.checked_large_sample()
    assert a7.published_changes(original, l300) == []
    with open(tmp_path / "cells_large.tsv", "a") as f:
        f.write("\n")
    with pytest.raises(runner.Refused, match="cells_large.tsv to have the sha256 06df7d42"):
        a7.published_changes(original, l300)


def test_the_cli_reads_the_key_and_checks_the_prices_of_the_stages_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    built = []
    monkeypatch.setattr(
        a7, "run_a7", lambda client, key, **kwargs: built.append((client, key, kwargs)) or 0
    )
    read = datetime.now(UTC).isoformat(timespec="seconds")
    argv = ["run-a7", "--stage", "opus", "--trial", "--prices-read-utc", read]
    assert cli.main([*argv, "--prices", "4,20"]) == 0
    ((client, key, kwargs),) = built
    assert key == SECRET and kwargs == {
        "stage": "opus",
        "prices_read_utc": read,
        "trial": True,
        "ack_halt": False,
    }
    assert (client.api_key, client.max_retries, client.timeout) == (SECRET, 0, 120.0)
    assert cli.main([*argv, "--prices", "2,10"]) == config.EXIT_REFUSED
    out = capsys.readouterr().out
    assert "expected the prices of claude-opus-5-6 to be 4,20" in out and SECRET not in out
    for stage in ("prompt", "sonnet"):
        argv = ["run-a7", "--stage", stage, "--prices-read-utc", read, "--prices", "2,10"]
        assert cli.main(argv) == 0 and built[-1][2]["stage"] == stage
    with pytest.raises(SystemExit):
        cli.main(["run-a7", "--prices-read-utc", read, "--prices", "2,10"])  # no stage
    with pytest.raises(SystemExit):
        cli.main(["run-a7", "--stage", "prompt"])  # no price reading


# Scoring


def score_a7(ids: list[str]) -> str:
    reference = {d: kcal_of(d) for d in [*ids, *sampler.read_ids(config.LARGE_POOL_FILE)]}
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    return scorer.score_a7(ids, reference, 500)


def rows_of(name: str) -> list[dict[str, str]]:
    header, *lines = (config.RESULTS_DIR / name).read_text().splitlines()
    return [dict(zip(header.split("\t"), line.split("\t"), strict=True)) for line in lines]


def parts_of() -> dict[tuple[str, str], dict[str, str]]:
    return {(r["decision"], r["part"]): r for r in rows_of("decision_a7.tsv")}


def test_nothing_is_scored_before_the_run_file_exists(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = a7_setup
    assert score_a7(ids) == "" and list(config.RESULTS_DIR.iterdir()) == []


def test_every_decision_is_scored_and_written(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, _ = a7_setup
    run_stages(FakeClient(answers()), "prompt", "sonnet", "opus")
    section = score_a7(ids)
    cells = {r["cell"]: r for r in rows_of("cells_a7.tsv")}
    assert list(cells) == ["A", "D", "C", "E", "F", "G", "H", "I"]
    assert [c for c in cells if cells[c]["reused"] == "true"] == ["A", "C"]
    for name, model, set_name in (
        ("F", SONNET_5_6, "large"),
        ("G", SONNET_5_6, "original"),
        ("H", OPUS, "large"),
        ("I", OPUS, "original"),
    ):
        cell = cells[name]
        assert (cell["model"], cell["set"], cell["prompt"]) == (model, set_name, "p4")
        assert cell["n_recorded"] == "30" and cell["thinking_tokens"] == str(30 * THINKING)
        assert cell["n_slow"] == "0"
    assert float(cells["F"]["cost_usd"]) == pytest.approx(30 * PER_SONNET)
    assert float(cells["H"]["cost_usd"]) == pytest.approx(30 * PER_OPUS)
    assert cells["E"]["thinking_tokens"] == "n/a"
    assert cells["A"]["n_slow"] == cells["C"]["n_slow"] == "n/a"  # no time per attempt
    assert float(cells["D"]["mean_relative_bias"]) == pytest.approx(0.05)
    diffs = {(r["comparison"], r["metric"]): r for r in rows_of("differences_a7.tsv")}
    compared = ("D minus A", "E minus C", "F minus E", "G minus D", "H minus E", "I minus D")
    assert {c for c, _ in diffs} == {*compared, "H minus F"} and len(diffs) == 7 * 6
    assert float(diffs["D minus A", "mean_relative_bias"]["difference"]) == pytest.approx(-0.25)
    assert diffs["D minus A", "mean_relative_bias"]["verdict"] == "negative"
    assert float(diffs["E minus C", "mae"]["high"]) == 0.0
    for comparison in ("F minus E", "H minus E", "H minus F"):
        assert diffs[comparison, "mae"]["verdict"] == "negative"
    parts = parts_of()
    assert parts["prompt", "outcome"]["value"] == "p4"
    assert parts["sonnet", "outcome"]["value"] == parts["opus", "outcome"]["value"] == "qualifies"
    assert parts["app", "default"]["value"] == OPUS
    assert parts["app", "offered beside it"]["value"] == SONNET_5_6
    assert {r["holds"] for r in parts.values()} == {"true", ""}
    prices = {
        "sonnet": (IN + 622) * 2e-6 + OUT * 10e-6,
        "opus": (IN + 622) * 4e-6 + OUT * 20e-6,
    }
    for stage, price in prices.items():
        assert float(parts[stage, "price per meal (USD)"]["value"]) == pytest.approx(price)
        assert f"{a7.STAGES[stage].model} qualifies at {price:.4f} USD per meal." in section
    calls = rows_of("per_call_a7.tsv")
    assert len(calls) == 6 * 30
    assert {r["thinking_tokens"] for r in calls if r["model"] != SONNET} == {"120"}
    assert "## Amendment 7: prompt P4, Claude Sonnet 5.6 and Claude Opus 5.6" in section
    assert "Decision: adopt p4; X is p4." in section
    assert f"The app: {OPUS} may become the default, {SONNET_5_6} may be offered" in section
    assert "amendment 7: records D 30, E 30, F 30, G 30, H 30, I 30" in capsys.readouterr().out


def test_claude_sonnet_5_6_keeps_the_default_when_claude_opus_5_6_is_not_better(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = a7_setup
    client = FakeClient(answers({(SONNET_5_6, "p4", "large"): 1.0}))  # equal: the upper end is 0
    run_stages(client, "prompt", "sonnet", "opus")
    score_a7(ids)
    parts = parts_of()
    row = parts["app", "H minus F: high of the MAE"]
    assert float(row["value"]) == 0.0 and row["holds"] == "false"
    assert parts["app", "default"]["value"] == SONNET_5_6
    assert parts["app", "offered beside it"]["value"] == OPUS


def test_a_stage_short_of_its_records_leaves_its_decision_pending(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = a7_setup
    client = FakeClient(answers())
    run_stages(client, "prompt")
    files((SONNET, "large", "p4"))[0].unlink()
    section = score_a7(ids)
    parts = parts_of()
    assert parts["prompt", "outcome"]["value"] == "pending"
    assert {decision for decision, _ in parts} == {"prompt"}
    assert "Decision: pending, the stage has not ended." in section
    assert run(client, "sonnet", trial=True) == config.EXIT_REFUSED


def test_a_cell_short_of_its_records_is_marked_partial_with_its_undefined_resamples(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, l300 = a7_setup
    run_stages(FakeClient(answers()), "prompt")
    for path in files((SONNET, "large", "p4"))[2:]:
        path.unlink()
    section = score_a7(ids)
    metrics = section[section.index("### Metrics") : section.index("Differences, paired:")]
    assert f"| E (partial) | L300 | `{SONNET}` | p4 | " in metrics
    assert f"| D | the sample | `{SONNET}` | p4 | " in metrics and metrics.count("partial") == 1
    kept = [l300.index(path.stem) for path in files((SONNET, "large", "p4"))]
    draws = scorer.draw_indices(len(l300), config.LARGE_BOOTSTRAP_SEED, 500)
    without = sum(not set(kept) & set(row) for row in draws.tolist())
    assert 0 < without < 500
    cells = {r["cell"]: r for r in rows_of("cells_a7.tsv")}
    for name, partial, undefined in (("D", "false", 0), ("E", "true", without)):
        assert cells[name]["partial"] == partial
        for metric in scorer.LARGE_METRICS:
            assert cells[name][f"{metric}_undefined"] == str(undefined)


def test_a_stage_ended_short_fails_its_counts_and_makes_no_further_call(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = a7_setup
    client = FakeClient(answers())
    run_stages(client, "prompt")
    files((SONNET, "large", "p4"))[0].unlink()  # E short, as after a stop
    (config.RAW_DIR / a7.ended_file("prompt")).write_text("2026-12-20\n")
    section = score_a7(ids)
    parts = parts_of()
    assert parts["prompt", "E records"]["holds"] == "false"
    assert parts["prompt", "outcome"]["value"] == "p3"
    assert "Stage 1 ended on 2026-12-20" in section
    calls = len(client.calls)
    for trial in (True, False):
        assert run(client, trial=trial) == config.EXIT_REFUSED and len(client.calls) == calls

    # Stage 2 ends with G short: Claude Sonnet 5.6 does not qualify and stage 3 is still judged,
    # with P3 against A and C.
    run_stages(client, "sonnet")
    assert prompts_sent(client, calls) == ["p3"] * 71
    files((SONNET_5_6, "original", "p3"))[0].unlink()
    score_a7(ids)
    parts = parts_of()
    assert parts["sonnet", "outcome"]["value"] == parts["app", "default"]["value"] == "pending"
    assert run(client, "opus", trial=True) == config.EXIT_REFUSED
    (config.RAW_DIR / a7.ended_file("sonnet")).write_text("2026-12-21\n")
    run_stages(client, "opus")
    score_a7(ids)
    parts = parts_of()
    assert parts["sonnet", "G records"]["holds"] == "false"
    assert parts["sonnet", "outcome"]["value"] == "does not qualify"
    assert "H minus C" in parts["opus", "L300 bullet"]["bound"]
    assert "I minus A" in parts["opus", "sample bullet"]["bound"]
    assert parts["opus", "outcome"]["value"] == "qualifies"
    assert parts["app", "default"]["value"] == OPUS
    assert parts["app", "offered beside it"]["value"] == "none"


@pytest.mark.parametrize(("stage", "first"), [("sonnet", "F"), ("opus", "H")])
def test_four_replies_above_60_seconds_fail_a_candidate(
    a7_setup: tuple[list[str], list[str]], stage: str, first: str
) -> None:
    ids, _ = a7_setup
    run_stages(FakeClient(answers()), "prompt", "sonnet", "opus")
    paths = files((a7.STAGES[stage].model, "large", "p4"))

    def rewrite(path: Path, reply_s: float, total_s: float) -> None:
        """A retry and its wait, then the attempt that returned the reply."""
        record = json.loads(path.read_text())
        retry = {"status": 529, "retry_after": None, "elapsed_s": 1.0}
        attempts = [retry, record["attempts"][-1] | {"elapsed_s": reply_s}]
        path.write_text(json.dumps(record | {"attempts": attempts, "elapsed_s": total_s}))

    for path, seconds in zip(paths, (60.0, 60.001, 60.001, 60.001), strict=False):
        rewrite(path, seconds, seconds + 3.0)
    for path in paths[4:10]:
        rewrite(path, 30.0, 150.0)  # above 60 s only through the retry and its wait
    failed = json.loads(paths[10].read_text())  # a call that used up its retries
    error = {"type": "overloaded_error", "status": 529, "request_id": None, "message": "busy"}
    paths[10].write_text(json.dumps(failed | {"response": None, "error": error, "elapsed_s": 200}))
    score_a7(ids)
    parts = parts_of()
    assert parts[stage, f"{first} above 60 s"]["value"] == "3"  # 60.0 s is not above 60 s
    assert parts[stage, f"{first} not valid"]["value"] == "1"
    assert parts[stage, "outcome"]["value"] == "qualifies"
    rewrite(paths[4], 61.0, 64.0)
    score_a7(ids)
    parts = parts_of()
    assert parts[stage, f"{first} above 60 s"]["holds"] == "false"
    assert parts[stage, "outcome"]["value"] == "does not qualify"


def test_a_call_without_an_http_status_is_scored_at_its_models_worst_case(
    a7_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, _ = a7_setup
    client = FakeClient(answers())
    run_stages(client, "prompt")
    assert run(client, "sonnet", trial=True) == 0
    good = answers()

    def answer(kwargs: dict) -> Message:
        if kwargs is client.calls[82]:  # the first call of F, whichever worker makes it
            raise connection_error()
        return good(kwargs)

    client.handler = answer
    assert run(client, "sonnet") == 0
    capsys.readouterr()
    score_a7(ids)
    lost_dish = next(
        p.stem
        for p in files((SONNET_5_6, "large", "p4"))
        if json.loads(p.read_text())["response"] is None
    )
    out = capsys.readouterr().out
    assert f"price per meal leaves out 1 call without usage: F {lost_dish}" in out
    cells = {r["cell"]: r for r in rows_of("cells_a7.tsv")}
    assert float(cells["F"]["cost_usd"]) == pytest.approx(29 * PER_SONNET + WORST_SONNET_5_6)
    assert (cells["F"]["n_error"], cells["F"]["n_valid"]) == ("1", "29")
    price = (IN + 622) * 2e-6 + OUT * 10e-6  # over the replies only
    assert float(parts_of()["sonnet", "price per meal (USD)"]["value"]) == pytest.approx(price)


def test_scoring_refuses_files_changed_since_the_run(
    a7_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = a7_setup
    client = FakeClient(answers())
    assert run(client, trial=True) == 0 and run(client) == 0
    (config.PROMPTS_DIR / "p4.txt").write_text("another prompt\n")
    with pytest.raises(ValueError, match="p4.txt changed since the run"):
        score_a7(ids)
