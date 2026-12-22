"""Amendment 6: large meals. No network and no key: a fake client answers, and one test sends a
request through the real SDK to a transport inside the test."""

import base64
import json
import random
import statistics
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anthropic
import httpx2
import numpy as np
import pytest
from anthropic.types import Message
from fakes import FakeClient, connection_error, http_error, message, png, status_error

from plate_eval import cli, config, data, decompress, kimi, large, runner, sampler, scorer
from plate_eval.data import sha256
from plate_eval.parse import classify

MODEL = config.LARGE_MODEL
SECRET = "sk-test-not-a-key-0123456789"
COMMITTED = {  # read before a fixture repoints the paths
    "per_call": config.RESULTS_DIR / "per_call.tsv",
    "pool": config.POOL_FILE,
    "sample": config.SAMPLE_FILE,
    "large_pool": config.LARGE_POOL_FILE,
    "large_excluded": config.LARGE_EXCLUDED_FILE,
    "large_images": config.LARGE_IMAGES_FILE,
    "large_sample": config.LARGE_SAMPLE_FILE,
    "cache": config.CACHE_DIR,
    "amendments": config.AMENDMENTS_FILE,
}
PER_CALL = (566 * 2 + 143 * 10) / 1e6  # USD, a reply of P2's size on large dishes
WORST = (1000 * 2 + 600 * 10) / 1e6  # USD, rule 14's worst case of a call


def amendment_6() -> str:
    text = COMMITTED["amendments"].read_text()
    start = text.index(config.AMENDMENT_HEADINGS["amendment-6"])
    end = text.find("\n## Amendment ", start + 1)
    return " ".join(text[start : None if end == -1 else end].split())


def sonnet_p2_rows() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Reference, prediction and validity of Claude Sonnet 5.5 with P2 on the sample, as the
    committed per_call.tsv has them."""
    lines = COMMITTED["per_call"].read_text().splitlines()
    header = lines[0].split("\t")
    rows = [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]
    rows = [r for r in rows if (r["model"], r["prompt"]) == (MODEL, "p2")]
    ok = np.array([r["status"] == "ok" for r in rows])
    ref = np.array([float(r["ref_kcal"]) for r in rows])
    pred = np.array([float(r["pred_kcal"]) if r["status"] == "ok" else np.nan for r in rows])
    return ref, pred, ok


def test_the_code_matches_the_registered_amendment() -> None:
    text = amendment_6()
    assert config.LARGE_MODEL == "claude-sonnet-5-5" and f"`{MODEL}`" in text
    assert config.LARGE_BASE_URL == "https://api.anthropic.com"
    assert "`POST https://api.anthropic.com/v1/messages`" in text
    assert runner.model_params(MODEL) == {"max_tokens": 600, "thinking": {"type": "between_tools"}}
    assert '`max_tokens` 600, `thinking` `{"type": "between_tools"}`' in text
    assert config.TIMEOUT_S == 120 and "the protocol's 120 seconds" in text
    assert config.EXPECTED_SHA256["depth_train_ids.txt"] in text
    assert config.LARGE_MIN_KCAL == 450 and "of at least 450 kcal, are not in" in text
    assert config.LARGE_SAMPLE_SEED == 20261217 and "`random.Random(20261217)" in text
    assert config.LARGE_BOOTSTRAP_SEED == 20261218
    assert "`rng = numpy.random.default_rng(20261218)`" in text
    assert (config.FOLD_SEED, config.FOLDS) == (20261219, 10)
    assert "`numpy.random.default_rng(20261219).permutation(300) % 10`" in text
    assert sha256((config.PROMPTS_DIR / "p3.txt").read_bytes()) in text
    p3 = runner.read_prompt("p3").text
    assert f"```\n{p3}\n```" in COMMITTED["amendments"].read_text()
    assert large.expected_tokens(("large", "p3")) == (608, 143)
    assert large.expected_tokens(("original", "p3")) == (608, 121)
    assert large.expected_tokens(("large", "p2")) == (566, 143)
    for name in ("large_pool_ids.txt", "large_pool_images.tsv", "large_sample_ids.txt"):
        assert sha256((config.EVAL_DIR / name).read_bytes()) in text
    assert config.LARGE_CELLS == (("large", "p2"), ("large", "p3"), ("original", "p3"))
    assert "- B: P2 on L300. - C: P3 on L300. - A: P3 on the sample." in text
    for cell in config.LARGE_CELLS:
        assert f"`eval/raw/amendment-6/{cell[0]}/{cell[1]}/`" in text
    assert f"`eval/trial/amendment-6/{'/'.join(config.LARGE_TRIAL_CELL)}/`" in text
    trial = sampler.read_ids(COMMITTED["large_pool"])
    l300 = set(sampler.read_ids(COMMITTED["large_sample"]))
    trial = [d for d in trial if d not in l300][:10]
    assert ", ".join(f"`{d}`" for d in trial) in text and f"then `{trial[0]}` a second" in text
    assert config.PRICES[MODEL] == (2.0, 10.0) and config.LARGE_PRICES_READ == "2026-11-22"
    assert "2 USD input and 10 USD output, as the protocol read them on 2026-11-22" in text
    assert large.PRICE_AGE_MAX == timedelta(hours=24) and "more than 24 hours old" in text
    assert config.LARGE_COST_CAP_USD == 3.50 and config.LARGE_INPUT_BOUND == 1000
    assert "1,000 input and 600 output tokens, 0.0080 USD" in text
    assert "could be above 3.50 USD" in text and "C + 900 x m is above 3.50 USD" in text
    assert config.LARGE_REFUSAL_STATUSES == {400, 401, 402, 403, 429}
    assert "HTTP status 400, 401, 402, 403 or 429" in text
    assert config.GUARD_MAE_MARGIN_KCAL == 15 and "at most 15 kcal above P2's MAE" in text
    assert "its MAE on L300, over the corrected totals for a dc variant, is not above P2's" in text
    assert config.BAR_MAX_NOT_OK == 15 and "at most 15 of the 300 calls of its prompt" in text
    assert config.SIMPLER_WITHIN == 0.03 and "within 3 percentage points of it" in text
    assert "biases differ by at most 0.03" in text
    assert "an endpoint equal to 0 counts as including 0" in text
    assert f"`eval/raw/{config.LARGE_ENDED_FILE}`" in text and "within 7 days" in text
    assert scorer.SIMPLER_FIRST == ("p3", "p2+dc", "p3+dc")
    assert "the first such variant in the order P3, P2+dc, P3+dc" in text
    assert f"`eval/trial/{config.LARGE_RUN_FILE}` and `eval/raw/{config.LARGE_RUN_FILE}`" in text
    names = "`p2.txt`, `p3.txt`, `pool_ids.txt`, `sample_ids.txt`, `large_pool_ids.txt`, "
    names += "`large_pool_images.tsv`, `large_sample_ids.txt` and the texts of amendments 3 and 6"
    assert names in text
    assert "`eval/results/per_call_large.tsv`, `cells_large.tsv`, `variants_large.tsv`, " in text
    assert "`differences_large.tsv` and `decision_large.tsv`" in text
    assert "| Total, 911 calls | | | 2.3193 |" in text and "would cost 7.2880 USD" in text


# The failure that amendment 6 answers, from the committed records.


def test_the_committed_p2_records_shrink_totals_and_under_estimate_large_dishes() -> None:
    ref, pred, ok = sonnet_p2_rows()
    assert len(ref) == 300 and ok.sum() == 295
    b, a = np.polyfit(ref[ok], pred[ok], 1)  # predicted = a + b x reference
    assert b < 1 and a > 0
    assert (round(float(b), 3), round(float(a), 1)) == (0.703, 81.3)
    assert np.mean(pred[ok] - ref[ok]) == pytest.approx(2.6, abs=0.05)
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = (pred - ref) / ref  # as in the protocol, only for references of at least 50 kcal
    small = ok & (ref >= config.MIN_REF_KCAL) & (ref < 450)
    mid, big = ok & (ref >= 450) & (ref < 600), ok & (ref >= 600)
    assert np.mean(rel[small]) == pytest.approx(0.23, abs=0.005)
    for mask, n, low, mean_kcal, mean_rel in (
        (mid, 26, 19, -67, -0.13),
        (big, 19, 17, -227, -0.28),
    ):
        assert mask.sum() == n and (pred[mask] < ref[mask]).sum() == low
        assert np.mean(pred[mask] - ref[mask]) == pytest.approx(mean_kcal, abs=0.5)
        assert np.mean(rel[mask]) == pytest.approx(mean_rel, abs=0.005)
    assert np.mean(rel[ok & (ref >= 450)]) < 0


# dc


A, B = 81.3, 0.703
CROSSING = A / (1 - B)


def test_dc_is_the_identity_up_to_the_crossing_and_the_inverse_above() -> None:
    below = np.linspace(0, CROSSING, 50)
    assert np.array_equal(decompress.correct(below, A, B), below)
    above = np.linspace(CROSSING + 1, 3000, 50)
    assert np.allclose(decompress.correct(above, A, B), (above - A) / B)
    assert np.all(decompress.correct(above, A, B) > above)


def test_dc_is_continuous_and_increasing() -> None:
    grid = np.linspace(0, 4000, 40001)
    out = decompress.correct(grid, A, B)
    assert np.all(np.diff(out) > 0)
    assert np.max(np.abs(np.diff(out))) <= np.diff(grid)[0] / B + 1e-9  # no jump
    eps = 1e-6
    assert decompress.correct(np.array(CROSSING + eps), A, B) == pytest.approx(CROSSING, abs=1e-5)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (81.3, 1.0),
        (81.3, 1.2),
        (0.0, 0.7),
        (-20.0, 0.7),
        (81.3, 0.0),
        (81.3, -0.5),
        (np.nan, np.nan),
    ],
)
def test_dc_is_the_identity_unless_the_fit_shrinks_toward_a_positive_crossing(
    a: float, b: float
) -> None:
    grid = np.linspace(0, 4000, 101)
    assert np.array_equal(decompress.correct(grid, np.float64(a), np.float64(b)), grid)


def test_dc_is_the_identity_for_a_slope_of_1_given_as_python_floats() -> None:
    # The scorer passes the fit of the sample as Python floats; 1 - b is then 0.0.
    grid = np.linspace(0, 4000, 101)
    assert np.array_equal(decompress.correct(grid, 50.0, 1.0), grid)


def test_the_fit_is_ols_over_the_valid_dishes_and_fits_each_row() -> None:
    rng = np.random.default_rng(1)
    ref = rng.uniform(50, 1500, (5, 40))
    pred = 60 + 0.75 * ref + rng.normal(0, 40, ref.shape)
    ok = rng.random(ref.shape) > 0.1
    pred = np.where(ok, pred, np.nan)  # an invalid call has no total
    a, b = decompress.fit(ref, pred, ok)
    for r in range(5):
        slope, intercept = np.polyfit(ref[r][ok[r]], pred[r][ok[r]], 1)
        assert (a[r], b[r]) == (pytest.approx(intercept), pytest.approx(slope))
    a, b = decompress.fit(np.array([100.0, 100.0]), np.array([90.0, 120.0]), np.array([True] * 2))
    assert np.isnan(a) and np.isnan(b)  # no spread of references: no fit, and dc does nothing


def test_the_folds_are_fixed_and_even() -> None:
    fold = decompress.folds(300, config.FOLD_SEED, config.FOLDS)
    assert np.array_equal(fold, decompress.folds(300, config.FOLD_SEED, config.FOLDS))
    assert np.bincount(fold).tolist() == [30] * 10
    assert np.bincount(decompress.folds(295, 1, 10)).tolist() == [30] * 5 + [29] * 5


def test_cross_fitting_never_uses_a_dish_for_its_own_correction() -> None:
    ref, pred, ok = sonnet_p2_rows()
    fold = decompress.folds(len(ref), config.FOLD_SEED, config.FOLDS)
    out, fits = decompress.cross_fit(ref, pred, ok, fold)
    for k, (a, b) in enumerate(fits):
        held = fold == k
        assert (a, b) == pytest.approx(tuple(map(float, decompress.fit(ref, pred, ok & ~held))))
        assert np.array_equal(out[held], decompress.correct(pred[held], a, b), equal_nan=True)
    rng = random.Random(2)
    for i in rng.sample([i for i in range(len(ref)) if ok[i]], 20):
        moved_ref, moved_pred = ref.copy(), pred.copy()
        moved_ref[i] *= 3.0  # what a dish's own record feeds into a fit
        moved_pred[i] += 500.0
        again, _ = decompress.cross_fit(moved_ref, moved_pred, ok, fold)
        same = fold == fold[i]
        own = np.arange(len(ref)) == i
        # its fold, itself included, is corrected by the same fit; its own total moves only
        # because its prediction moved
        assert np.array_equal(again[same & ~own], out[same & ~own], equal_nan=True)
        a, b = fits[fold[i]]
        assert again[i] == decompress.correct(np.array(moved_pred[i]), a, b)
        assert not np.allclose(again[~same & ok], out[~same & ok])  # other folds use it


def test_dc_of_p2_on_the_committed_records_is_as_the_amendment_reports() -> None:
    ref, pred, ok = sonnet_p2_rows()
    a, b = decompress.fit(ref, pred, ok)
    assert (round(float(a), 4), round(float(b), 6)) == (81.2664, 0.702856)
    assert round(float(a / (1 - b)), 2) == 273.49 and round(float(1 / b), 4) == 1.4228
    for fitted in ((a, b), (81.2664, 0.702856)):  # the printed fit gives the printed examples
        totals = decompress.correct(np.array([450.0, 600.0, 800.0]), *fitted)
        assert [round(float(t), 2) for t in totals] == [524.62, 738.04, 1022.59]
        assert round(fitted[0] / (1 - fitted[1]), 2) == 273.49
        assert round(1 / fitted[1], 4) == 1.4228
    fold = decompress.folds(len(ref), config.FOLD_SEED, config.FOLDS)
    cross, _ = decompress.cross_fit(ref, pred, ok, fold)
    mae, p2_mae = np.mean(np.abs(cross[ok] - ref[ok])), np.mean(np.abs(pred[ok] - ref[ok]))
    assert (round(float(mae), 1), round(float(p2_mae), 1)) == (104.3, 92.3)
    assert round(float(mae - p2_mae), 1) == 12.0
    big = ok & (ref >= 450)
    assert big.sum() == 45
    assert round(float(np.mean((cross[big] - ref[big]) / ref[big])), 3) == -0.041
    assert round(float(np.mean((pred[big] - ref[big]) / ref[big])), 3) == -0.194


# L300


def test_l300_is_a_fixed_draw_with_its_own_seed() -> None:
    pool = [f"dish_{2000 + i}" for i in range(505)]
    drawn = sampler.draw_large_sample(pool)
    assert drawn == sampler.draw_large_sample(list(reversed(pool)))
    assert len(drawn) == 300 == len(set(drawn)) and drawn == sorted(drawn)
    assert set(drawn) <= set(pool) and drawn != sampler.draw_sample(pool)


def test_the_committed_pool_and_l300_are_the_registered_ones() -> None:
    pool = sampler.read_ids(COMMITTED["large_pool"])
    l300 = sampler.read_ids(COMMITTED["large_sample"])
    sample = set(sampler.read_ids(COMMITTED["sample"]))
    images = sampler.read_images(COMMITTED["large_images"])
    assert len(pool) == 505 and pool == sorted(set(pool))
    assert COMMITTED["large_excluded"].read_text() == "dish_id\treason\n"
    assert sorted(images) == pool
    assert {(w, h) for _, w, h in images.values()} == {(640, 480)}
    assert l300 == sampler.draw_large_sample(pool)
    assert not set(pool) & sample
    assert sampler.cmd_sample_large(check=True) == 0


def test_the_committed_pool_follows_from_the_cached_reference_files() -> None:
    cache = COMMITTED["cache"]
    names = [
        "depth_train_ids.txt",
        "depth_test_ids.txt",
        *(Path(p).name for p in config.METADATA_PATHS),
    ]
    if not all((cache / n).exists() for n in names):
        pytest.skip("eval/.cache holds no reference files; run build-large-pool first")
    for name in names:
        assert data.verified(name, (cache / name).read_bytes())
    ids = {i for n in names[:2] for i in (cache / n).read_text().split()}
    reference = data.parse_reference([(cache / n).read_text() for n in names[2:]])
    sample = set(sampler.read_ids(COMMITTED["sample"]))
    candidates = sorted(i for i in ids if reference.get(i, 0) >= 450 and i not in sample)
    assert candidates == sampler.read_ids(COMMITTED["large_pool"])
    l300 = sampler.read_ids(COMMITTED["large_sample"])
    kcal = sorted(reference[i] for i in l300)
    quartiles = statistics.quantiles(kcal, n=4, method="inclusive")
    assert [round(q, 1) for q in (kcal[0], *quartiles, kcal[-1])] == [
        450.2,
        499.8,
        561.1,
        670.7,
        1324.1,
    ]


def bucket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    monkeypatch.setattr(config, "SAMPLE_FILE", tmp_path / "sample_ids.txt")
    sampler.write_ids(config.SAMPLE_FILE, ["dish_s"])
    cafe1 = "dish_a,450.0,1\ndish_b,449.9,1\ndish_c,900,1\ndish_d,700,1\ndish_s,800,1\n"
    cafe1 += "dish_e,600,1\ndish_f,500,1\ndish_g,500,1\ndish_h,520,1\n"
    return {
        config.LARGE_SPLIT_PATHS[0]: b"dish_a\ndish_b\ndish_c\ndish_s\ndish_x\ndish_e\n",
        config.LARGE_SPLIT_PATHS[1]: b"dish_d\ndish_f\ndish_g\ndish_h\ndish_y\n",
        config.METADATA_PATHS[0]: cafe1.encode(),
        config.METADATA_PATHS[1]: b"dish_x,10,1\n",
    }


def test_the_pool_takes_both_splits_at_least_450_kcal_outside_the_sample_with_a_png(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = bucket(tmp_path, monkeypatch)
    status = {config.image_path(f"dish_{d}"): 200 for d in "acdefgh"}
    status |= {config.image_path("dish_c"): 404, config.image_path("dish_d"): 403}

    def image(dish_id: str) -> bytes:
        if dish_id == "dish_f":
            raise http_error(500)
        if dish_id == "dish_g":
            raise ConnectionResetError("reset")
        if dish_id == "dish_h":
            return b"GIF89a" + b"\x00" * 40
        return png(800 if dish_id == "dish_e" else 640, 480, tag=dish_id)

    pool, excluded, images, counts = sampler.build_large_pool(
        files.__getitem__, status.__getitem__, image
    )
    assert pool == ["dish_a", "dish_e"]
    assert excluded == {
        "dish_c": "no_image",
        "dish_d": "head_status_403",
        "dish_f": "download_status_500",
        "dish_g": "download_failed_ConnectionResetError",
        "dish_h": "not_png",
    }
    assert images == {
        "dish_a": (sha256(png(tag="dish_a")), 640, 480),
        "dish_e": (sha256(png(800, 480, tag="dish_e")), 800, 480),
    }
    assert counts == {
        "split dishes": 11,
        "with a total energy": 10,
        "at least 450 kcal": 8,
        "of these in the sample": 1,
        "candidates": 7,
    }


def test_build_large_pool_writes_the_pool_its_exclusions_and_its_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    files = bucket(tmp_path, monkeypatch)
    for name in ("LARGE_POOL_FILE", "LARGE_EXCLUDED_FILE", "LARGE_IMAGES_FILE"):
        monkeypatch.setattr(config, name, tmp_path / getattr(config, name).name)
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(config, "EXPECTED_SHA256", {})

    def get(url: str) -> bytes:
        rel = url.removeprefix(config.BASE_URL)
        if rel in files:
            return files[rel]
        dish_id = rel.split("/")[-2]
        if dish_id == "dish_h":
            return b"GIF89a" + b"\x00" * 40
        return png(tag=dish_id)

    monkeypatch.setattr(data, "http_get", get)
    monkeypatch.setattr(data, "http_head", lambda url: 404 if "dish_c" in url else 200)
    assert sampler.cmd_build_large_pool() == 0
    assert sampler.read_ids(config.LARGE_POOL_FILE) == [
        "dish_a",
        "dish_d",
        "dish_e",
        "dish_f",
        "dish_g",
    ]
    assert config.LARGE_EXCLUDED_FILE.read_text() == (
        "dish_id\treason\ndish_c\tno_image\ndish_h\tnot_png\n"
    )
    images = sampler.read_images(config.LARGE_IMAGES_FILE)
    assert images["dish_d"] == (sha256(png(tag="dish_d")), 640, 480) and len(images) == 5
    out = capsys.readouterr().out
    assert "candidates: 7" in out and "pool: 5 dishes, excluded: 2" in out
    assert "image sizes: 640 x 480: 5" in out


# Rule 14, rule 15, the trial check and the prices


def record_of(answer: Callable[[dict], Message], prompt: str = "p3") -> dict:
    client = FakeClient(answer)
    return runner.make_record(
        client, MODEL, runner.read_prompt(prompt), "dish_x", png(), lambda s: None
    )


def reply(kcal: float = 500.0, *, input_tokens: int = 566, output_tokens: int = 143) -> Message:
    text = json.dumps({"items": [{"name": "rice", "grams": 300, "kcal": kcal}]})
    return message(text, input_tokens=input_tokens, output_tokens=output_tokens, model=MODEL)


def test_the_cost_of_a_record_is_its_usage_or_the_worst_case_without_an_http_status() -> None:
    assert large.worst_case(1000) == pytest.approx(WORST) == pytest.approx(0.008)
    assert large.cost(record_of(lambda kwargs: reply())) == pytest.approx(PER_CALL)

    def lost(kwargs: dict) -> Message:
        raise connection_error()

    def rejected(kwargs: dict) -> Message:
        raise status_error(anthropic.BadRequestError, 400)

    assert large.cost(record_of(lost)) == pytest.approx(WORST)
    assert large.cost(record_of(rejected)) == 0.0


def guard(tmp_path: Path) -> large.LargeGuard:
    return large.LargeGuard((), {}, tmp_path / "HALTED.txt", cells={"large/p3": runner.CellState()})


def test_rule_14_reserves_the_worst_case_of_every_call_in_flight(tmp_path: Path) -> None:
    g = guard(tmp_path)
    g.cost = 3.50 - 4 * WORST
    held = [g.reserve() for _ in range(4)]
    assert held == [pytest.approx(WORST)] * 4 and g.stop is None
    assert g.reserve() is None  # a fifth call could pass the cap
    assert g.stop.rule == "cost" and g.stop.exit_code == config.EXIT_STOP
    assert "rule: cost\n" in (tmp_path / "HALTED.txt").read_text()
    for worst in held:
        g.release(worst)
    assert g.reserved == pytest.approx(0.0) and g.reserve() is None  # the run has stopped


def test_rule_14_reserves_more_after_a_call_with_more_input_tokens(tmp_path: Path) -> None:
    g = guard(tmp_path)
    g.add("large/p3", MODEL, "dish_x", record_of(lambda kwargs: reply(input_tokens=1500)))
    assert g.largest_input == 1500
    assert g.reserve() == pytest.approx(large.worst_case(1500))


def test_rule_14_stops_when_the_records_are_above_the_cap(tmp_path: Path) -> None:
    g = guard(tmp_path)
    g.cost = 3.50
    assert g.check_cost() is None
    g.cost = 3.5001
    assert g.check_cost().rule == "cost"


@pytest.mark.parametrize(
    ("read", "prices", "problem"),
    [
        ("2026-12-18T01:02:03Z", "2,10", None),
        ("2026-12-18T01:02:03+00:00", "2.00,10.00", None),
        ("2026-12-18T12:02:03+11:00", "2,10", "expected a UTC time"),
        ("2026-12-18T01:02:03", "2,10", "expected a UTC time"),
        ("yesterday", "2,10", "expected a UTC time"),
        ("2026-12-18T02:00:00Z", "2,10", "within the last"),  # after the start
        ("2026-12-17T01:00:00Z", "2,10", "within the last"),  # more than a day before
        ("2026-12-18T01:02:03Z", "3,15", "the owner decides"),
        ("2026-12-18T01:02:03Z", "2", "the owner decides"),
        ("2026-12-18T01:02:03Z", "two,ten", "the owner decides"),
    ],
)
def test_the_price_reading_must_be_recent_utc_and_the_registered_prices(
    read: str, prices: str, problem: str | None
) -> None:
    now = datetime(2026, 12, 18, 1, 30, tzinfo=UTC)
    if problem is None:
        assert large.checked_prices(read, prices, now) == read
        return
    with pytest.raises(runner.Refused, match=problem):
        large.checked_prices(read, prices, now)


# The run, with a fake client


def kcal_of(dish_id: str) -> float:
    """The fake reference: 100 to 1280 kcal on the sample, 450 to 1185 kcal on the pool."""
    n = int(dish_id.removeprefix("dish_"))
    return 100.0 + 20 * n if n < 500 else 450.0 + 15 * (n - 500)


def answers(**reply_args: object) -> Callable[[dict], Message]:
    """A reply that shrinks totals as Claude Sonnet 5.5 does: p2 says 80 + 0.7 x the reference,
    p3 says 30 + 0.9 x it."""

    def answer(kwargs: dict) -> Message:
        image = base64.b64decode(kwargs["messages"][0]["content"][0]["source"]["data"])
        dish_id = IMAGES[sha256(image)]
        prompt = kwargs["messages"][0]["content"][1]["text"]
        ref = kcal_of(dish_id)
        kcal = 80 + 0.7 * ref if "cafeteria" in prompt else 30 + 0.9 * ref
        return reply(kcal, **reply_args)

    return answer


IMAGES: dict[str, str] = {}


@pytest.fixture
def large_setup(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[str], list[str]]:
    """The workspace of 30 sample dishes, a pool of 50 large dishes and L300 of 30 drawn from it,
    the bucket serving each dish's PNG, Claude Sonnet 5.5's P2 records on the sample, and an
    amendments file with the headings the run file hashes. The published tables are taken as
    unchanged; their own tests check them."""
    ids = workspace(30)
    monkeypatch.setattr(config, "TRIAL_DIR", tmp_path / "trial")
    amendments = tmp_path / "evaluation-amendments.md"
    amendments.write_text(
        "# Amendments\n\n## Amendment 3: three\n\nThree.\n\n## Amendment 6: six\n"
    )
    monkeypatch.setattr(config, "AMENDMENTS_FILE", amendments)
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2]))
    monkeypatch.setattr(kimi, "changed_counts", lambda ids: [])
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
    IMAGES.clear()
    IMAGES.update({sha256(png(tag=d)): d for d in [*ids, *pool]})
    client = FakeClient(answers())
    p2 = runner.read_prompt("p2")
    for dish_id in ids:
        record = runner.make_record(client, MODEL, p2, dish_id, png(tag=dish_id), lambda s: None)
        data.atomic_write(runner.raw_path(MODEL, "p2", dish_id), json.dumps(record).encode())
    return ids, sampler.read_ids(config.LARGE_SAMPLE_FILE)


def run(client: FakeClient, **kwargs: object) -> int:
    kwargs.setdefault("sleep", lambda s: None)
    kwargs.setdefault("prices_read_utc", "2026-12-18T01:02:03Z")
    return large.run_large(client, SECRET, **kwargs)


def files(cell: tuple[str, str], trial: bool = False) -> list[Path]:
    root = (config.TRIAL_DIR if trial else config.RAW_DIR) / config.LARGE_ROOT / cell[0] / cell[1]
    return sorted(root.glob("*.json")) if root.exists() else []


def halt_text() -> str:
    return runner.halt_path().read_text()


def test_the_trial_comes_first_then_the_three_cells_in_order(
    large_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, l300 = large_setup
    client = FakeClient(answers())
    assert run(client) == config.EXIT_REFUSED and client.calls == []  # no trial yet
    assert run(client, trial=True) == 0
    trial = large.trial_ids()
    assert len(trial) == 10 and not set(trial) & set(l300) and set(trial) < set(IMAGES.values())
    assert len(client.calls) == 11 and len(files(config.LARGE_TRIAL_CELL, trial=True)) == 11
    again = config.TRIAL_DIR / config.LARGE_ROOT / "large" / "p3" / f"{trial[0]}-2.json"
    assert again.exists()
    out = capsys.readouterr().out
    assert "trial large/p3: 11/11 recorded; ok 11, invalid 0, error 0" in out
    assert f"cost {11 * PER_CALL:.4f} USD" in out and "repeated dish replies equal: yes" in out
    assert "trial check: passed" in out and "rice" not in out
    info = json.loads((config.TRIAL_DIR / config.LARGE_RUN_FILE).read_text())
    assert info["trial"] is True and info["base_url"] == "https://api.anthropic.com"
    assert info["request"] == {
        "model": MODEL,
        "max_tokens": 600,
        "thinking": {"type": "between_tools"},
    }
    assert info["prices_usd_per_million_tokens"] == [2.0, 10.0]
    assert info["prices_read_utc"] == "2026-12-18T01:02:03Z" and info["cost_cap_usd"] == 3.5
    assert set(info["sha256"]) == {
        "evaluation-protocol.md",
        "p2.txt",
        "p3.txt",
        "pool_ids.txt",
        "sample_ids.txt",
        "large_pool_ids.txt",
        "large_pool_images.tsv",
        "large_sample_ids.txt",
        "evaluation-amendments.md#amendment-3",
        "evaluation-amendments.md#amendment-6",
    }

    assert run(client, prices_read_utc="2026-12-18T05:00:00Z") == 0
    assert len(client.calls) == 11 + 90
    prompts = [c["messages"][0]["content"][1]["text"] for c in client.calls[11:]]
    texts = {p: runner.read_prompt(p).text for p in ("p2", "p3")}
    assert prompts == [texts["p2"]] * 30 + [texts["p3"]] * 60  # B, C, then A
    for cell, expected in zip(config.LARGE_CELLS, (l300, l300, ids), strict=True):
        assert [p.stem for p in files(cell)] == sorted(expected)
        record = json.loads(files(cell)[0].read_text())
        assert record["prompt_id"] == cell[1] and classify(record).status == "ok"
    assert not runner.raw_path(MODEL, "p3", ids[0]).exists()  # the protocol's cells are not touched
    assert json.loads((config.RAW_DIR / config.LARGE_RUN_FILE).read_text())["trial"] is False
    out = capsys.readouterr().out
    assert f"rule 14 sum of the trial and the run: {101 * PER_CALL:.4f} USD" in out
    assert out.rstrip().endswith("finished")
    assert run(client) == 0 and len(client.calls) == 101  # a recorded call is never repeated


def test_every_request_is_the_protocols_with_p3(large_setup: tuple[list[str], list[str]]) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    request = client.calls[0]
    assert set(request) == {"model", "max_tokens", "thinking", "messages"}
    assert (request["model"], request["max_tokens"]) == (MODEL, 600)
    assert request["thinking"] == {"type": "between_tools"}
    image, text = request["messages"][0]["content"]
    assert image["source"]["media_type"] == "image/png"
    assert text == {"type": "text", "text": runner.read_prompt("p3").text}


def test_rule_14_stops_the_run_before_the_call_that_could_pass_the_cap(
    large_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    # One call at a time: the 6th run call can still start, the 7th could pass the cap. The
    # trial check would hold back a run under this cap: the owner's go passes it.
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    cap = 16 * PER_CALL + WORST + 1e-9
    monkeypatch.setattr(config, "LARGE_COST_CAP_USD", cap)
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    assert run(client, ack_halt=True) == config.EXIT_STOP
    assert len(client.calls) == 11 + 6 and len(files(config.LARGE_CELLS[0])) == 6
    assert "rule: cost\n" in halt_text() and "exit_code: 2\n" in halt_text()
    assert f"cost_usd: {17 * PER_CALL:.4f}" in halt_text()
    assert 17 * PER_CALL <= cap
    assert run(client) == config.EXIT_REFUSED  # the owner decides
    assert run(client, ack_halt=True) == config.EXIT_STOP and len(client.calls) == 17


def test_a_call_without_an_http_status_counts_its_worst_case(
    large_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(FakeClient(answers()), trial=True) == 0
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    monkeypatch.setattr(config, "LARGE_COST_CAP_USD", 11 * PER_CALL + 3 * WORST + 1e-9)

    def lost(kwargs: dict) -> Message:
        raise connection_error()

    client = FakeClient(lost)
    assert run(client, ack_halt=True) == config.EXIT_STOP
    assert len(client.calls) == 3  # each lost call is counted at 0.008 USD
    assert "rule: cost\n" in halt_text()


@pytest.mark.parametrize(
    ("error", "status", "calls"),
    [
        (anthropic.BadRequestError, 400, 6),  # a workspace spend limit
        (anthropic.AuthenticationError, 401, 6),
        (anthropic.APIStatusError, 402, 6),
        (anthropic.PermissionDeniedError, 403, 6),
        (anthropic.RateLimitError, 429, 11),  # after the protocol's 5 retries
    ],
)
def test_rule_15_a_refusal_of_the_key_stops_the_run_and_is_not_recorded(
    large_setup: tuple[list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: type[anthropic.APIStatusError],
    status: int,
    calls: int,
) -> None:
    assert run(FakeClient(answers()), trial=True) == 0
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)
    good = answers()
    replies = iter(["ok"] * 5 + ["refused"] * 6)

    def answer(kwargs: dict) -> Message:
        if next(replies) == "refused":
            raise status_error(error, status, message=f"refused {SECRET[:8]}")
        return good(kwargs)

    client = FakeClient(answer)
    assert run(client) == config.EXIT_STOP
    assert len(client.calls) == calls and len(files(config.LARGE_CELLS[0])) == 5
    assert "rule: platform_refusal\n" in halt_text() and f"HTTP {status} " in halt_text()
    assert SECRET[:8] not in halt_text()
    capsys.readouterr()
    client = FakeClient(answers())
    assert run(client, ack_halt=True) == 0
    assert len(client.calls) == 85 and len(files(config.LARGE_CELLS[0])) == 30


def test_rule_3_stops_the_run_on_errors(
    large_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(FakeClient(answers()), trial=True) == 0
    monkeypatch.setattr(config, "WORKERS_PER_CELL", 1)

    def not_found(kwargs: dict) -> Message:  # a 4xx other than the refusals of rule 15
        raise status_error(anthropic.NotFoundError, 404)

    client = FakeClient(not_found)
    assert run(client) == config.EXIT_STOP
    assert len(client.calls) == 20 and "rule: error_share\n" in halt_text()


@pytest.mark.parametrize(("input_tokens", "held"), [(16000, False), (17000, True)])
def test_a_trial_whose_projection_passes_the_cap_holds_back_the_run(
    large_setup: tuple[list[str], list[str]], input_tokens: int, held: bool
) -> None:
    # 30 dishes per cell here: the trial plus 90 times its mean is 101 calls at this cost.
    each = (input_tokens * 2 + 143 * 10) / 1e6
    assert (101 * each > 3.5) is held
    client = FakeClient(answers(input_tokens=input_tokens))
    assert run(client, trial=True) == (config.EXIT_PAUSE if held else 0)
    assert len(client.calls) == 11
    if not held:
        return
    assert "rule: trial_cost\n" in halt_text()
    runner.halt_path().unlink()  # the check holds even without its marker
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    # The owner's go: rule 14, which now reserves for 17,000 input tokens, stops the run
    # before its records pass the cap, with up to 4 calls in flight.
    assert run(client, ack_halt=True) == config.EXIT_STOP
    assert "rule: cost\n" in halt_text() and 11 < len(client.calls) < 101
    paths = [*(config.TRIAL_DIR / config.LARGE_ROOT).rglob("*.json")]
    paths += [*(config.RAW_DIR / config.LARGE_ROOT).rglob("*.json")]
    assert len(paths) == len(client.calls)  # the calls in flight at the stop were recorded
    assert sum(large.cost(json.loads(p.read_text())) for p in paths) <= 3.5


def test_a_trial_without_a_reply_holds_back_the_run(
    large_setup: tuple[list[str], list[str]],
) -> None:
    def lost(kwargs: dict) -> Message:
        raise connection_error()

    assert run(FakeClient(lost), trial=True) == config.EXIT_PAUSE
    assert "none of the 11 trial calls returned a reply" in halt_text()
    assert f"cost_usd: {11 * WORST:.4f}" in halt_text()


def test_a_record_that_holds_the_key_is_not_written(
    large_setup: tuple[list[str], list[str]],
) -> None:
    with pytest.raises(RuntimeError, match="the key appears in the record"):
        run(FakeClient(lambda kwargs: message(SECRET, model=MODEL)), trial=True)
    assert files(config.LARGE_TRIAL_CELL, trial=True) == []


def test_a_pool_image_unlike_the_recorded_one_refuses_the_start(
    large_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The trial's images are not in the cache yet; the bucket now serves other bytes.
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2] + "x"))
    client = FakeClient(answers())
    assert run(client, trial=True) == config.EXIT_REFUSED and client.calls == []


def test_a_restart_with_another_request_or_l300_refuses_to_start(
    large_setup: tuple[list[str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(answers())
    assert run(client, trial=True) == 0
    monkeypatch.setattr(config, "LARGE_COST_CAP_USD", 4.0)
    assert run(client, trial=True) == config.EXIT_REFUSED
    monkeypatch.setattr(config, "LARGE_COST_CAP_USD", 3.5)
    pool = sampler.read_ids(config.LARGE_POOL_FILE)
    sampler.write_ids(config.LARGE_POOL_FILE, pool[:-1])
    assert run(client, trial=True) == config.EXIT_REFUSED
    assert len(client.calls) == 11


def test_the_cli_sends_the_key_from_the_environment_to_the_api_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "another-credential-from-the-environment")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.invalid")
    built = []
    monkeypatch.setattr(
        large, "run_large", lambda client, key, **kwargs: built.append((client, key, kwargs)) or 0
    )
    read = datetime.now(UTC).isoformat(timespec="seconds")
    argv = ["run-large", "--trial", "--prices-read-utc", read, "--prices", "2,10"]
    assert cli.main(argv) == 0
    ((client, key, kwargs),) = built
    assert key == SECRET and kwargs == {
        "prices_read_utc": read,
        "trial": True,
        "ack_halt": False,
    }
    assert (client.api_key, client.max_retries, client.timeout) == (SECRET, 0, 120.0)
    seen = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=reply().model_dump(mode="json"))

    client._client = httpx2.Client(transport=httpx2.MockTransport(answer))
    record = runner.make_record(
        client, MODEL, runner.read_prompt("p3"), "dish_x", png(), lambda s: None
    )
    (request,) = seen
    assert str(request.url) == "https://api.anthropic.com/v1/messages"
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert "environment" not in str(request.headers)
    assert set(json.loads(request.content)) == {"model", "max_tokens", "thinking", "messages"}
    assert classify(record).status == "ok"


@pytest.mark.parametrize(
    ("env", "argv", "problem"),
    [
        ({}, ["--prices-read-utc", "NOW", "--prices", "2,10"], "expected the key in"),
        (
            {"ANTHROPIC_API_KEY": SECRET, "ANTHROPIC_CUSTOM_HEADERS": "X-Extra: value"},
            ["--prices-read-utc", "NOW", "--prices", "2,10"],
            "ANTHROPIC_CUSTOM_HEADERS is set",
        ),
        (
            {"ANTHROPIC_API_KEY": SECRET},
            ["--prices-read-utc", "NOW", "--prices", "3,15"],
            "the owner decides",
        ),
    ],
)
def test_the_cli_refuses_to_start_without_its_inputs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
    argv: list[str],
    problem: str,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(large, "run_large", lambda *args, **kwargs: pytest.fail("started"))
    now = datetime.now(UTC).isoformat(timespec="seconds")
    argv = [now if a == "NOW" else a for a in argv]
    assert cli.main(["run-large", *argv]) == config.EXIT_REFUSED
    out = capsys.readouterr().out
    assert problem in out and SECRET not in out
    with pytest.raises(SystemExit):
        cli.main(["run-large", "--trial"])  # no price reading


def test_the_dry_run_needs_no_key_and_calls_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(data, "http_get", lambda url: pytest.fail(f"downloaded {url}"))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: pytest.fail("built a client"))
    assert cli.main(["run-large", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "trial large/p3: 11 calls, 608 input and 143 output tokens expected" in out
    assert "large/p2: 300 calls, 566 input and 143 output tokens expected" in out
    assert "original/p3: 300 calls, 608 input and 121 output tokens expected" in out
    assert "expected total for 911 calls: 2.3193 USD" in out
    assert "if every call used 1000 input and 600 output tokens: 7.2880 USD" in out
    assert "before each call 0.0080 USD is reserved" in out
    assert "rule 15: HTTP 400, 401, 402, 403, 429 stop the run" in out


# Scoring and the decision


def candidate(
    variant: str, bias: float, low: float, high: float, guard: bool = True
) -> scorer.Candidate:
    return scorer.Candidate(variant, guard, bias, low, high)


P2_BIAS = -0.20


@pytest.mark.parametrize(
    ("candidates", "adopted"),
    [
        # none differs from p2: p2 stays
        ([candidate("p3", -0.18, -0.01, 0.05), candidate("p2+dc", -0.19, -0.02, 0.04)], "p2"),
        # the only one that differs fails the guard
        ([candidate("p3+dc", -0.01, 0.15, 0.25, guard=False)], "p2"),
        # it differs, but its bias is larger than p2's
        ([candidate("p3", -0.30, -0.15, -0.05)], "p2"),
        # no value
        ([candidate("p3", float("nan"), float("nan"), float("nan"))], "p2"),
        # the smallest bias wins when nothing simpler is within 3 percentage points
        (
            [
                candidate("p3", -0.10, 0.05, 0.15),
                candidate("p2+dc", -0.06, 0.10, 0.18),
                candidate("p3+dc", -0.02, 0.14, 0.22),
            ],
            "p3+dc",
        ),
        # a simpler one within 3 points wins, in the order p3, p2+dc, p3+dc
        (
            [
                candidate("p3", -0.045, 0.10, 0.20),
                candidate("p2+dc", -0.03, 0.12, 0.22),
                candidate("p3+dc", -0.02, 0.14, 0.22),
            ],
            "p3",
        ),
        (
            [
                candidate("p3", -0.06, 0.10, 0.20),
                candidate("p2+dc", 0.035, 0.12, 0.22),
                candidate("p3+dc", -0.01, 0.14, 0.22),
            ],
            "p2+dc",
        ),
        # a simpler one that does not qualify is not adopted
        (
            [
                candidate("p3", -0.02, 0.10, 0.20, guard=False),
                candidate("p3+dc", 0.01, 0.14, 0.22),
            ],
            "p3+dc",
        ),
        # an over-correction counts by its size
        ([candidate("p2+dc", 0.08, 0.20, 0.30), candidate("p3+dc", -0.04, 0.10, 0.22)], "p3+dc"),
    ],
)
def test_the_decision_rule(candidates: list[scorer.Candidate], adopted: str) -> None:
    assert scorer.choose(candidates, P2_BIAS) == adopted


@pytest.mark.parametrize(
    ("complete", "mae", "mae_large", "not_ok_original", "not_ok_large", "passes"),
    [
        (True, 15.0, 0.0, 15, 15, True),
        (True, -40.0, -60.0, 0, 0, True),
        (True, 15.01, -60.0, 0, 0, False),
        (True, 0.0, 0.01, 0, 0, False),  # its MAE on L300 is above P2's
        (True, 0.0, -60.0, 16, 0, False),
        (True, 0.0, -60.0, 0, 16, False),
        (False, 0.0, -60.0, 0, 0, False),
        (True, float("nan"), -60.0, 0, 0, False),
        (True, 0.0, float("nan"), 0, 0, False),
    ],
)
def test_the_guard(
    complete: bool,
    mae: float,
    mae_large: float,
    not_ok_original: int,
    not_ok_large: int,
    passes: bool,
) -> None:
    assert scorer.guard_passes(complete, mae, mae_large, not_ok_original, not_ok_large) is passes


@pytest.mark.parametrize(("low", "high"), [(0.0, 0.2), (-0.2, 0.0), (0.0, 0.0)])
def test_an_interval_with_an_endpoint_at_0_does_not_exclude_0(low: float, high: float) -> None:
    assert not scorer.qualifies(candidate("p3", -0.01, low, high), P2_BIAS)
    assert scorer.verdict(low, high) == "not distinguished"
    assert scorer.qualifies(candidate("p3", -0.01, 1e-12, 0.2), P2_BIAS)


def score_large(ids: list[str], resamples: int = 500) -> str:
    reference = {d: kcal_of(d) for d in [*ids, *sampler.read_ids(config.LARGE_POOL_FILE)]}
    ref = np.array([reference[d] for d in ids])
    records = {
        (MODEL, "p2", d): json.loads(runner.raw_path(MODEL, "p2", d).read_text()) for d in ids
    }
    draws = scorer.draw_indices(len(ids), config.BOOTSTRAP_SEED, resamples)
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    return scorer.score_large(ids, ref, reference, records, draws)


def rows_of(name: str) -> list[dict[str, str]]:
    header, *lines = (config.RESULTS_DIR / name).read_text().splitlines()
    return [dict(zip(header.split("\t"), line.split("\t"), strict=True)) for line in lines]


def test_nothing_is_scored_before_the_run_file_exists(
    large_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = large_setup
    assert score_large(ids) == ""
    assert list(config.RESULTS_DIR.iterdir()) == []


def test_the_dry_run_of_all_three_cells_is_scored_and_decided(
    large_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    ids, l300 = large_setup
    client = FakeClient(answers())
    assert run(client, trial=True) == 0 and run(client) == 0
    section = score_large(ids)

    calls = rows_of("per_call_large.tsv")
    assert len(calls) == 4 * 30
    assert {(r["set"], r["prompt"]) for r in calls} == {
        ("original", "p2"),
        *config.LARGE_CELLS,
    }
    # p2 is 80 + 0.7 x the reference, so dc on L300 gives back the reference
    for r in calls:
        if (r["set"], r["prompt"]) == ("large", "p2"):
            assert float(r["pred_dc_kcal"]) == pytest.approx(float(r["ref_kcal"]))
    variants = {(r["set"], r["variant"], r["metric"]): r for r in rows_of("variants_large.tsv")}
    bias = {v: float(variants["large", v, "mean_relative_bias"]["value"]) for v in scorer.VARIANTS}
    expected_p2 = np.mean([(80 + 0.7 * kcal_of(d)) / kcal_of(d) - 1 for d in l300])
    assert bias["p2"] == pytest.approx(expected_p2) and bias["p2"] < -0.1
    assert bias["p2+dc"] == pytest.approx(0.0, abs=1e-9)
    assert bias["p3+dc"] == pytest.approx(0.0, abs=1e-9)
    assert -0.1 < bias["p3"] < 0
    decision = {r["variant"]: r for r in rows_of("decision_large.tsv")}
    assert [r["guard"] for r in decision.values()] == ["true"] * 3
    assert [r["qualifies"] for r in decision.values()] == ["true"] * 3
    adopted = [v for v, r in decision.items() if r["adopted"] == "true"]
    assert adopted == ["p2+dc"]  # p3 is more than 3 points from 0, p2+dc is simpler than p3+dc
    assert "Decision: adopt p2+dc." in section
    assert "## Amendment 6: large meals" in section
    cells = {(r["set"], r["prompt"]): r for r in rows_of("cells_large.tsv")}
    assert all(r["n_recorded"] == "30" for r in cells.values())
    assert (
        f"Rule 14 counted {11 * PER_CALL:.4f} USD for the trial and {90 * PER_CALL:.4f}" in section
    )
    assert "amendment 6: records A 30, B 30, C 30" in capsys.readouterr().out


def test_a_run_short_of_its_records_leaves_the_decision_pending(
    large_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = large_setup
    client = FakeClient(answers())
    assert run(client, trial=True) == 0 and run(client) == 0
    files(config.LARGE_CELLS[2])[0].unlink()
    section = score_large(ids)
    assert "Decision: pending, the run has not ended." in section
    assert all(r["adopted"] == "false" for r in rows_of("decision_large.tsv"))


def test_the_owners_end_decision_lets_a_short_run_be_decided(
    large_setup: tuple[list[str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    # Rule 14 stopped the run with B complete, C short and A not started (B 300, C 77, A 0 at
    # full size).
    ids, _ = large_setup
    client = FakeClient(answers())
    assert run(client, trial=True) == 0 and run(client) == 0
    for path in files(config.LARGE_CELLS[1])[8:] + files(config.LARGE_CELLS[2]):
        path.unlink()
    section = score_large(ids)
    assert "Decision: pending, the run has not ended." in section
    assert all(r["adopted"] == "false" for r in rows_of("decision_large.tsv"))
    ended = config.RAW_DIR / config.LARGE_ENDED_FILE
    ended.write_text("2026-12-24\n")
    section = score_large(ids)
    assert "Decision: adopt p2+dc." in section
    assert "The owner ended the run on 2026-12-24 (`eval/raw/amendment-6-ended.txt`)" in section
    decision = {r["variant"]: r for r in rows_of("decision_large.tsv")}
    assert [decision[v]["guard"] for v in ("p2+dc", "p3", "p3+dc")] == ["true", "false", "false"]
    assert [r["variant"] for r in decision.values() if r["adopted"] == "true"] == ["p2+dc"]
    assert "decision: adopt p2+dc" in capsys.readouterr().out
    ended.write_text("next week\n")
    with pytest.raises(ValueError, match="expected the UTC date"):
        score_large(ids)


def test_a_variant_whose_mae_on_l300_is_above_p2s_fails_the_guard(
    large_setup: tuple[list[str], list[str]],
) -> None:
    # P3 is 2% high on the sample; on L300 it is 30% off in turn above and below, so its mean
    # relative bias is about 0 and its errors are larger than P2's.
    ids, _ = large_setup
    shrink = answers()

    def answer(kwargs: dict) -> Message:
        image = base64.b64decode(kwargs["messages"][0]["content"][0]["source"]["data"])
        dish_id = IMAGES[sha256(image)]
        if "cafeteria" in kwargs["messages"][0]["content"][1]["text"]:
            return shrink(kwargs)
        n = int(dish_id.removeprefix("dish_"))
        factor = 1.02 if n < 500 else (1.3 if n % 2 else 0.7)
        return reply(factor * kcal_of(dish_id))

    client = FakeClient(answer)
    assert run(client, trial=True) == 0 and run(client) == 0
    section = score_large(ids)
    decision = {r["variant"]: r for r in rows_of("decision_large.tsv")}
    variants = {(r["set"], r["variant"], r["metric"]): r for r in rows_of("variants_large.tsv")}
    p3 = decision["p3"]
    assert float(p3["mae_large"]) == float(variants["large", "p3", "mae"]["value"])
    mae_p2 = float(variants["large", "p2", "mae"]["value"])
    assert float(p3["mae_minus_p2_large"]) == pytest.approx(float(p3["mae_large"]) - mae_p2)
    assert float(p3["mae_minus_p2_large"]) > 0 and float(p3["mae_minus_p2_original"]) < 0
    assert float(p3["low"]) > 0 and abs(float(p3["bias_large"])) < 0.05
    assert (p3["guard"], p3["qualifies"]) == ("false", "false")
    assert decision["p2+dc"]["adopted"] == "true"
    mae_cells = f"| {float(p3['mae_large']):.1f} | {float(p3['mae_minus_p2_large']):.1f} |"
    assert any(line.startswith("| p3 | ") and mae_cells in line for line in section.splitlines())
    assert f"p2's MAE on L300 is {mae_p2:.1f} kcal." in section


def test_a_call_without_an_http_status_is_scored_at_its_worst_case(
    large_setup: tuple[list[str], list[str]],
) -> None:
    ids, l300 = large_setup
    assert run(FakeClient(answers()), trial=True) == 0
    good = answers()

    def answer(kwargs: dict) -> Message:
        if kwargs is client.calls[0]:  # the first call, whichever worker makes it
            raise connection_error()
        return good(kwargs)

    client = FakeClient(answer)
    assert run(client) == 0
    score_large(ids)
    cells = {(r["set"], r["prompt"]): r for r in rows_of("cells_large.tsv")}
    assert float(cells["large", "p2"]["cost_usd"]) == pytest.approx(29 * PER_CALL + WORST)
    assert (cells["large", "p2"]["n_error"], cells["large", "p2"]["n_valid"]) == ("1", "29")
    lost = [r for r in rows_of("per_call_large.tsv") if r["status"] == "error"]
    assert len(lost) == 1 and float(lost[0]["cost_usd"]) == pytest.approx(WORST)
    assert lost[0]["pred_dc_kcal"] == ""


def test_scoring_refuses_files_changed_since_the_run(
    large_setup: tuple[list[str], list[str]],
) -> None:
    ids, _ = large_setup
    client = FakeClient(answers())
    assert run(client, trial=True) == 0 and run(client) == 0
    (config.PROMPTS_DIR / "p3.txt").write_text("another prompt\n")
    with pytest.raises(ValueError, match="p3.txt changed since the run"):
        score_large(ids)


def test_the_dc_intervals_on_l300_carry_the_uncertainty_of_the_fit() -> None:
    rng = np.random.default_rng(3)
    ref = rng.uniform(100, 1200, 60)
    pred = 80 + 0.7 * ref + rng.normal(0, 60, 60)
    original = {p: scorer.CellData(np.full(60, True), pred, ref) for p in ("p2", "p3")}
    big_ref = rng.uniform(450, 1300, 60)
    big = scorer.CellData(np.full(60, True), 80 + 0.7 * big_ref, big_ref)
    draws = scorer.draw_indices(60, 1, 400)
    large_draws = np.tile(np.arange(60), (400, 1))  # L300 itself in every row
    found, fits = scorer.large_metrics(original, {"p2": big, "p3": big}, draws, large_draws)
    _, rows = found["large", "p2+dc"]
    assert np.std(rows["mean_relative_bias"]) > 0.005  # only the fit varies
    _, rows = found["large", "p2"]
    assert np.std(rows["mean_relative_bias"]) == 0
    assert fits["p2"].b == pytest.approx(float(decompress.fit(ref, pred, np.full(60, True))[1]))
