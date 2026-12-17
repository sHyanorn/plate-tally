"""Amendment 6: large meals. The registration: the failure it answers, the pool, L300 and P3.
No network: a fake bucket answers."""

import statistics
from pathlib import Path

import numpy as np
import pytest
from fakes import http_error, png

from plate_eval import config, data, runner, sampler
from plate_eval.data import sha256

MODEL = config.LARGE_MODEL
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
    assert "more than 24 hours old" in text
    assert config.LARGE_COST_CAP_USD == 3.50 and config.LARGE_INPUT_BOUND == 1000
    assert "1,000 input and 600 output tokens, 0.0080 USD" in text
    assert "could be above 3.50 USD" in text and "C + 900 x m is above 3.50 USD" in text
    assert config.LARGE_REFUSAL_STATUSES == {401, 402, 403, 429}
    assert "HTTP status 401, 402, 403 or 429" in text
    assert config.GUARD_MAE_MARGIN_KCAL == 15 and "at most 15 kcal above P2's MAE" in text
    assert config.BAR_MAX_NOT_OK == 15 and "at most 15 of the 300 calls of its prompt" in text
    assert config.SIMPLER_WITHIN == 0.03 and "within 3 percentage points of it" in text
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
