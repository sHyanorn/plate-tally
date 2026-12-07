"""Amendment 5: Kimi K3.1 Pro on the mainland platform. No network and no key: a fake client
answers, and one test sends a request through the real SDK to a transport inside the test."""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anthropic
import httpx2
import numpy as np
import pytest
from anthropic.types import Message
from fakes import FakeClient, connection_error, png, status_error

from plate_eval import cli, config, data, kimi, local, parse, runner, scorer
from plate_eval.data import sha256
from plate_eval.parse import classify

AMENDMENT_5 = " ".join(
    data.amendment_text(config.AMENDMENT_HEADINGS["amendment-5"]).decode().split()
)
COMMITTED_RUN_FILES = sorted(  # read before a fixture repoints the paths; run-kimi writes these
    p for d in (config.RAW_DIR, config.TRIAL_DIR) for p in d.glob(config.KIMI_RUN_FILE)
)
CELL = config.KIMI_CELL
ITEMS = '{"items": [{"name": "rice", "grams": 100, "kcal": 130}]}'
SECRET = "sk-test-not-a-key-0123456789"
P2 = runner.load_prompts()["p2"]


def reply(
    text: str | None = ITEMS,
    *,
    thinking: str | None = "The plate holds rice.",
    output_tokens: int = 400,
    thinking_tokens: int = 300,
    stop_reason: str = "end_turn",
    usage: dict | None = None,
) -> Message:
    """A reply in the form of the Messages page: thinking, then text, and the usage fields."""
    content = []
    if thinking is not None:
        content.append({"type": "thinking", "thinking": thinking, "signature": ""})
    if text is not None:
        content.append({"type": "text", "text": text})
    return Message(
        id="msg_kimi",
        content=content,
        model=CELL,
        role="assistant",
        stop_reason=stop_reason,
        stop_sequence=None,
        type="message",
        usage=usage
        or {
            "input_tokens": 700,
            "output_tokens": output_tokens,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "output_tokens_details": {"thinking_tokens": thinking_tokens},
        },
    )


def cost_of(output_tokens: int, input_tokens: int = 700) -> float:
    return kimi.estimate_cny(input_tokens, output_tokens)


@pytest.fixture
def kimi_setup(
    workspace: Callable[[int], list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """The workspace of 30 sample dishes, the bucket serving each dish's PNG, the records whose
    image_sha256 the images are checked against, and an amendments file with the headings the
    run file hashes. The published tables are taken as unchanged; their own tests check them."""
    ids = workspace(30)
    monkeypatch.setattr(config, "TRIAL_DIR", tmp_path / "trial")
    amendments = tmp_path / "evaluation-amendments.md"
    amendments.write_text(
        "# Amendments\n\n## Amendment 1: one\n\nOne.\n\n## Amendment 2: two\n\nTwo.\n\n"
        "## Amendment 3: three\n\nThree.\n\n## Amendment 5: five\n\nFive.\n"
    )
    monkeypatch.setattr(config, "AMENDMENTS_FILE", amendments)
    monkeypatch.setattr(data, "http_get", lambda url: png(tag=url.split("/")[-2]))
    monkeypatch.setattr(kimi, "changed_counts", lambda ids: [])
    sonnet = runner.new_record("claude-sonnet-5-5", P2, "")
    for dish_id in ids:
        sonnet.update(dish_id=dish_id, image_sha256=sha256(png(tag=dish_id)))
        data.atomic_write(
            runner.raw_path("claude-sonnet-5-5", "p2", dish_id), json.dumps(sonnet).encode()
        )
    for dish_id in local.trial_ids():
        record = {"dish_id": dish_id, "image_sha256": sha256(png(tag=dish_id))}
        path = local.local_path(config.TRIAL_DIR, config.KIMI_TRIAL_IMAGES_OF, dish_id)
        data.atomic_write(path, json.dumps(record).encode())
    return ids


def run(client: FakeClient, **kwargs: object) -> int:
    kwargs.setdefault("sleep", lambda s: None)
    return kimi.run_kimi(client, SECRET, **kwargs)


def files(trial: bool) -> list[Path]:
    root = (config.TRIAL_DIR if trial else config.RAW_DIR) / CELL / "p2"
    return sorted(root.glob("*.json")) if root.exists() else []


def halt_text() -> str:
    return runner.halt_path().read_text()


def test_the_code_matches_the_registered_amendment() -> None:
    text = AMENDMENT_5
    assert f"`{CELL}`" in text and f"`POST {config.KIMI_BASE_URL}/v1/messages`" in text
    assert config.KIMI_MAX_TOKENS == 4000 and "`max_tokens` 4,000" in text
    assert config.KIMI_OUTPUT_CONFIG == {"effort": "low"}
    assert '`output_config` `{"effort": "low"}`' in text
    assert config.TIMEOUT_S == 120 and "The timeout is the protocol's 120 seconds" in text
    assert config.KIMI_CALL_INTERVAL_S == 21 and "at least 21 seconds after the start" in text
    assert config.KIMI_PRICES_CNY == {
        "input": 13.00,
        "output": 68.00,
        "cache_read": 1.30,
        "cache_write_5m": 13.00,
        "cache_write_1h": 26.00,
    }
    prices = (
        "input ¥13.00, output ¥68.00, cache hit ¥1.30, cache write with a 5-minute lifetime "
        "¥13.00 and with a 1-hour lifetime ¥26.00"
    )
    assert prices in text and f"read {config.KIMI_PRICES_READ_UTC}" in text
    assert config.KIMI_COST_STOP_CNY == 23.00 and "above ¥23.00, the run stops" in text
    assert config.SAMPLE_SIZE == 300 and "If C + 300 x m is above ¥23.00" in text
    assert f"`eval/trial/{config.KIMI_RUN_FILE}` and `eval/raw/{config.KIMI_RUN_FILE}`" in text
    assert f"`eval/trial/{config.KIMI_TRIAL_IMAGES_OF}/p2/`" in text
    assert CELL in config.EMPTY_THINK_MODELS  # amendment 3's step
    for trial in (True, False):
        hashed = config.RUN_FILE_AMENDMENTS["amendment-5", trial]
        assert hashed == ("amendment-1", "amendment-2", "amendment-3", "amendment-5")
    assert "the texts of amendments 1, 2, 3 and 5" in text
    assert local.trial_ids()[0] == "dish_1556575327" and local.trial_ids()[-1] == "dish_1558031302"
    assert "exit code 4" in text and config.EXIT_YIELDED == 4
    assert config.KIMI_REFUSAL_STATUSES == {401, 403, 429}
    assert "a call whose error has HTTP status 401, 403 or 429" in text
    for name, digest in config.KIMI_PUBLISHED_TABLES_SHA256.items():
        assert f"`eval/results/{name}` (SHA-256 `{digest}`)" in text


def test_the_expected_costs_of_the_amendment_follow_from_the_prices() -> None:
    tokens_in, tokens_out = kimi.SONNET_P2_TOKENS
    assert "(566 input and 121 output: 169,800 and 36,295 over 300 calls)" in AMENDMENT_5
    assert (round(169_800 / 300), round(36_295 / 300)) == (tokens_in, tokens_out)
    per_call = kimi.estimate_cny(tokens_in, tokens_out)
    assert f"a call costs ¥{per_call:.4f} before thinking" in AMENDMENT_5
    calls = 311
    assert f"¥{calls * per_call:.2f} (0.73 USD) without thinking" in AMENDMENT_5
    assert (
        f"¥{calls * kimi.estimate_cny(tokens_in, tokens_out + 500):.1f} (2.31 USD)" in AMENDMENT_5
    )
    assert f"¥{calls * kimi.estimate_cny(tokens_in, tokens_out + 1000):.1f} at 1,000" in AMENDMENT_5
    largest = kimi.estimate_cny(*kimi.LARGEST_CALL_TOKENS)
    assert f"3,000 input and 4,000 output tokens (¥{largest:.2f})" in AMENDMENT_5
    assert f"can spend is ¥{config.KIMI_COST_STOP_CNY + largest:.2f}" in AMENDMENT_5
    # The trial check fires above a mean of 23 / 311 per call, at Sonnet's tokens about 860
    # thinking tokens.
    assert f"about ¥{23 / 311:.4f} per call" in AMENDMENT_5
    thinking = (23 / 311 - per_call) * 1e6 / config.KIMI_PRICES_CNY["output"]
    assert round(thinking, -1) == 860 and "about 860 thinking tokens" in AMENDMENT_5


def test_the_request_has_the_registered_settings_and_nothing_else() -> None:
    client = FakeClient(lambda kwargs: reply())
    record = runner.make_record(client, CELL, P2, "dish_x", png(), lambda s: None)
    (sent,) = client.calls
    assert set(sent) == {"model", "max_tokens", "output_config", "messages"}
    assert (sent["model"], sent["max_tokens"], sent["output_config"]) == (
        CELL,
        4000,
        {"effort": "low"},
    )
    image, text = sent["messages"][0]["content"]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/png"
    assert text == {"type": "text", "text": P2.text}
    assert record["request"]["output_config"] == {"effort": "low"}


def test_the_sdk_posts_to_the_mainland_endpoint_with_the_key_as_a_bearer_token_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The client the command line builds, with an Anthropic credential in the environment that
    # must not travel; its request goes to a transport inside the test.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-credential-from-the-environment")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "another-credential-from-the-environment")
    key_file = tmp_path / "key.txt"
    key_file.write_text(SECRET + "\n")
    built = []
    monkeypatch.setattr(kimi, "run_kimi", lambda client, key, **kwargs: built.append(client) or 0)
    assert cli.main(["run-kimi", "--trial", "--key-file", str(key_file)]) == 0
    (client,) = built
    assert (client.api_key, client.auth_token, client.max_retries) == (None, SECRET, 0)
    assert client.timeout == 120.0
    seen = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=reply().model_dump(mode="json"))

    client._client = httpx2.Client(transport=httpx2.MockTransport(answer))
    record = runner.make_record(client, CELL, P2, "dish_x", png(), lambda s: None)
    (request,) = seen
    assert str(request.url) == "https://api.moonshot.cn/anthropic/v1/messages"
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert "x-api-key" not in request.headers
    assert "environment" not in str(request.headers)
    body = json.loads(request.content)
    assert set(body) == {"model", "max_tokens", "output_config", "messages"}
    assert classify(record).status == "ok"


def test_custom_sdk_headers_in_the_environment_refuse_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The SDK would send them to the platform even with an explicit credential.
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "X-Extra: value")
    key_file = tmp_path / "key.txt"
    key_file.write_text(SECRET)
    monkeypatch.setattr(kimi, "run_kimi", lambda *args, **kwargs: pytest.fail("started"))
    assert cli.main(["run-kimi", "--trial", "--key-file", str(key_file)]) == config.EXIT_REFUSED
    assert "ANTHROPIC_CUSTOM_HEADERS is set" in capsys.readouterr().out


def test_thinking_blocks_stay_in_the_record_and_only_text_is_parsed() -> None:
    client = FakeClient(lambda kwargs: reply(thinking='{"items": []}'))
    record = runner.make_record(client, CELL, P2, "dish_x", png(), lambda s: None)
    blocks = [b["type"] for b in record["response"]["content"]]
    assert blocks == ["thinking", "text"]
    outcome = classify(record)
    assert (outcome.status, outcome.pred_kcal) == ("ok", 130.0)  # the text, not the thinking
    assert kimi.thinking_tokens(record) == 300
    only_thinking = runner.make_record(
        FakeClient(lambda kwargs: reply(text=None)), CELL, P2, "dish_x", png(), lambda s: None
    )
    assert (classify(only_thinking).status, classify(only_thinking).reason) == (
        "invalid",
        "empty_text",
    )


def test_amendment_3_step_applies_to_the_cell() -> None:
    client = FakeClient(lambda kwargs: reply(f"<think>\n\n</think>\n\n{ITEMS}"))
    record = runner.make_record(client, CELL, P2, "dish_x", png(), lambda s: None)
    assert classify(record).status == "ok" and classify(record).block_removed


def test_the_cost_in_cny_prices_each_kind_of_token() -> None:
    usage = {
        "input_tokens": 700,
        "cache_creation_input_tokens": 100,
        "cache_creation": {"ephemeral_5m_input_tokens": 60, "ephemeral_1h_input_tokens": 40},
        "cache_read_input_tokens": 50,
        "output_tokens": 300,
    }
    record = {"dish_id": "d", "response": {"usage": usage}, "error": None}
    expected = (700 * 13.00 + 60 * 13.00 + 40 * 26.00 + 50 * 1.30 + 300 * 68.00) / 1e6
    assert kimi.cost_cny(record) == pytest.approx(expected, rel=1e-15)
    assert kimi.input_parts(record) == (700, 50, 100)
    # Without the split by lifetime every write is a 5-minute one.
    del usage["cache_creation"]
    assert kimi.cost_cny(record) == pytest.approx(expected - 40 * 13.00 / 1e6, rel=1e-15)
    # More 1-hour writes than writes: no 5-minute write, and no error that would block a resume.
    usage["cache_creation"] = {"ephemeral_1h_input_tokens": 101}
    no_writes = (700 * 13.00 + 50 * 1.30 + 300 * 68.00) / 1e6
    assert kimi.cost_cny(record) == pytest.approx(no_writes + 101 * 26.00 / 1e6, rel=1e-15)


def lost(kwargs: dict) -> Message:
    raise connection_error()


def bad_request(kwargs: dict) -> Message:
    raise status_error(anthropic.BadRequestError, 400)


def test_a_call_without_an_http_status_costs_the_largest_call_and_a_rejected_one_nothing() -> None:
    timed_out = runner.make_record(FakeClient(lost), CELL, P2, "dish_x", png(), lambda s: None)
    assert kimi.unanswered(timed_out)
    assert kimi.cost_cny(timed_out) == pytest.approx((3000 * 13.00 + 4000 * 68.00) / 1e6)
    assert (
        f"counts as the largest call assumed below, ¥{kimi.largest_call_cny():.3f}" in AMENDMENT_5
    )
    rejected = runner.make_record(
        FakeClient(bad_request), CELL, P2, "dish_x", png(), lambda s: None
    )
    assert not kimi.unanswered(rejected) and kimi.cost_cny(rejected) == 0


def test_the_published_cells_keep_their_counts() -> None:
    # The committed records and tables, as the run checks them before its first call.
    assert kimi.changed_counts(runner.checked_sample()) == []


def test_a_change_of_handling_that_moves_a_published_count_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Without amendment 3's step, 299 replies of qwen3.5-4b-q4_k_m-a3 are not_json again.
    monkeypatch.setattr(parse, "EMPTY_THINK", re.compile(r"(?!)"))
    changed = kimi.changed_counts(runner.checked_sample())
    assert any(c.startswith("qwen3.5-4b-q4_k_m-a3 p2 n_valid: published '299'") for c in changed)
    assert not any(c.startswith("claude-") for c in changed)


def test_a_published_table_written_again_refuses_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A table that `score` wrote again with changed code would agree with the changed code.
    for name in config.KIMI_PUBLISHED_TABLES_SHA256:
        (tmp_path / name).write_bytes((config.RESULTS_DIR / name).read_bytes())
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    assert kimi.changed_counts(runner.checked_sample()) == []
    with open(tmp_path / "cells.tsv", "a") as f:
        f.write("\n")
    with pytest.raises(runner.Refused, match="cells.tsv to have the sha256 61a0854d"):
        kimi.changed_counts(runner.checked_sample())


def test_a_changed_published_count_refuses_the_start_before_any_call(
    kimi_setup: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(kimi, "changed_counts", lambda ids: ["claude-sonnet-5-5 p2 n_valid: ..."])
    client = FakeClient(lambda kwargs: reply())
    assert run(client, trial=True) == config.EXIT_REFUSED
    assert client.calls == [] and files(trial=True) == []


def test_the_trial_comes_first_then_the_run_with_the_run_files(kimi_setup: list[str]) -> None:
    client = FakeClient(lambda kwargs: reply())
    assert run(client) == config.EXIT_REFUSED  # no trial yet
    assert client.calls == []
    assert run(client, trial=True) == 0
    assert len(client.calls) == 11 and len(files(trial=True)) == 11
    again = local.trial_ids()[0] + config.TRIAL_REPEAT
    assert (config.TRIAL_DIR / CELL / "p2" / f"{again}.json").exists()
    info = json.loads((config.TRIAL_DIR / config.KIMI_RUN_FILE).read_text())
    assert info["trial"] is True and info["base_url"] == config.KIMI_BASE_URL
    assert info["request"] == {
        "model": CELL,
        "max_tokens": 4000,
        "output_config": {"effort": "low"},
    }
    assert set(info["sha256"]) >= {f"evaluation-amendments.md#amendment-{i}" for i in (1, 2, 3, 5)}
    assert run(client) == 0
    assert len(client.calls) == 11 + 30 and len(files(trial=False)) == 30
    assert json.loads((config.RAW_DIR / config.KIMI_RUN_FILE).read_text())["trial"] is False


def test_the_trial_report_shows_counts_cost_tokens_and_no_reply_text(
    kimi_setup: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    out = capsys.readouterr().out
    per_call = cost_of(400)
    assert f"{CELL}: 11/11 recorded; ok 11, invalid 0" in out
    assert f"cost of the trial {11 * per_call:.4f} CNY" in out
    assert f"rule 12 sum of the trial and the run: {11 * per_call:.4f} CNY" in out
    assert "thinking tokens mean 300.0 max 300 (11 of 11 replies report them)" in out
    assert f"trial cost plus 30 times its mean {41 * per_call:.4f} CNY" in out
    assert "repeated dish replies equal: yes" in out
    assert "rice" not in out and "plate holds" not in out


@pytest.mark.parametrize(("output_tokens", "held"), [(8000, False), (8200, True)])
def test_a_trial_whose_projection_is_above_23_holds_back_the_run(
    kimi_setup: list[str], output_tokens: int, held: bool
) -> None:
    # 30 sample dishes here: the trial plus 30 times the mean is 41 calls at this cost.
    assert (41 * cost_of(output_tokens) > 23.0) is held
    client = FakeClient(lambda kwargs: reply(output_tokens=output_tokens))
    assert run(client, trial=True) == (config.EXIT_PAUSE if held else 0)
    assert len(client.calls) == 11
    if not held:
        return
    assert "rule: trial_cost\n" in halt_text() and "cost_cny: " in halt_text()
    runner.halt_path().unlink()  # the check holds even without its marker
    assert run(client) == config.EXIT_REFUSED and len(client.calls) == 11
    # The owner's go: the run starts, and rule 12 stops it at its 30th record (41 calls).
    assert run(client, ack_halt=True) == config.EXIT_STOP and len(client.calls) == 41


def test_the_report_counts_every_input_token_of_a_call(
    kimi_setup: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    # The platform caches a repeated prefix by itself; input_tokens is then only the rest.
    usage = {
        "input_tokens": 10,
        "cache_creation_input_tokens": 900,
        "cache_read_input_tokens": 0,
        "output_tokens": 400,
    }
    assert run(FakeClient(lambda kwargs: reply(usage=usage)), trial=True) == 0
    out = capsys.readouterr().out
    assert (
        "input tokens mean 910.0 max 910, of which read from the cache mean 0.0 and written to "
        "it mean 900.0"
    ) in out


def test_the_trial_check_counts_calls_without_an_http_status_in_its_mean() -> None:
    def record(answer: Callable[[dict], Message]) -> dict:
        return runner.make_record(FakeClient(answer), CELL, P2, "dish_x", png(), lambda s: None)

    answered, timed_out, rejected = (
        record(lambda kwargs: reply()),
        record(lost),
        record(bad_request),
    )
    largest = kimi.largest_call_cny()
    total, mean = kimi.projection([answered, timed_out, rejected])
    assert total == pytest.approx(cost_of(400) + largest)
    assert mean == pytest.approx((cost_of(400) + largest) / 2)  # the rejected call is not billed
    assert kimi.projection([timed_out, rejected]) is None


def test_a_trial_without_a_reply_holds_back_the_run(
    kimi_setup: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter([lost, bad_request] * 6)
    client = FakeClient(lambda kwargs: next(answers)(kwargs))
    assert run(client, trial=True) == config.EXIT_PAUSE
    assert len(client.calls) == 11  # neither is retried
    assert "none of the 11 trial calls returned a reply" in halt_text()
    largest = kimi.largest_call_cny()
    assert f"cost_cny: {6 * largest:.4f}\n" in halt_text()
    assert f"6 calls ended without an HTTP status, each counted at {largest:.4f} CNY" in (
        capsys.readouterr().out
    )


@pytest.mark.parametrize(
    ("error", "status", "calls"),
    [
        (anthropic.AuthenticationError, 401, 6),
        (anthropic.PermissionDeniedError, 403, 6),
        (anthropic.RateLimitError, 429, 11),  # after the protocol's 5 retries
    ],
)
def test_a_refusal_by_the_platform_stops_the_run_and_is_not_recorded(
    kimi_setup: list[str],
    capsys: pytest.CaptureFixture[str],
    error: type[anthropic.APIStatusError],
    status: int,
    calls: int,
) -> None:
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    answers = iter(["ok"] * 5 + ["refused"] * 6)

    def answer(kwargs: dict) -> Message:
        if next(answers) == "refused":
            raise status_error(error, status, message=f"refused {SECRET[:8]}")
        return reply()

    client = FakeClient(answer)
    assert run(client) == config.EXIT_STOP
    assert len(client.calls) == calls and len(files(trial=False)) == 5
    assert "rule: platform_refusal\n" in halt_text() and f"HTTP {status} " in halt_text()
    assert SECRET[:8] not in halt_text()
    capsys.readouterr()
    # After the owner's go the refused dish is called again and the run goes on.
    client = FakeClient(lambda kwargs: reply())
    assert run(client, ack_halt=True) == 0
    assert len(client.calls) == 25 and len(files(trial=False)) == 30
    assert "which read:\nrule: platform_refusal\n" in capsys.readouterr().out


def test_rule_12_stops_after_the_record_that_brings_trial_and_run_above_23(
    kimi_setup: list[str],
) -> None:
    assert run(FakeClient(lambda kwargs: reply(output_tokens=100)), trial=True) == 0
    trial_cost = 11 * cost_of(100)
    per_call = cost_of(40_000)  # 2.7291 CNY; a fake usage, above max_tokens
    calls = next(k for k in range(1, 31) if trial_cost + k * per_call > 23.0)
    assert trial_cost + (calls - 1) * per_call <= 23.0
    client = FakeClient(lambda kwargs: reply(output_tokens=40_000))
    assert run(client) == config.EXIT_STOP
    assert len(client.calls) == calls == len(files(trial=False))
    text = halt_text()
    assert "rule: cost\n" in text
    assert f"cost_cny: {trial_cost + calls * per_call:.4f}\n" in text
    # A resumed invocation checks the records already written before its first call.
    runner.halt_path().unlink()
    assert run(client) == config.EXIT_STOP and len(client.calls) == calls


def test_the_cell_ends_after_its_16th_record_not_ok_without_a_pause(
    kimi_setup: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    client = FakeClient(lambda kwargs: reply("not json"))
    assert run(client) == 0
    assert len(client.calls) == 16 and not runner.halt_path().exists()
    assert "ended under amendment 2 after 16 records, 16 not ok" in capsys.readouterr().out
    assert run(client) == 0 and len(client.calls) == 16  # no further call after a resumption


def test_rule_3_stops_the_run_on_errors(kimi_setup: list[str]) -> None:
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    answers = iter([*(["error"] * 2), *(["ok"] * 28)])

    def answer(kwargs: dict) -> Message:
        if next(answers) == "error":
            raise status_error(anthropic.BadRequestError, 400)
        return reply()

    client = FakeClient(answer)
    assert run(client) == config.EXIT_STOP
    assert len(client.calls) == 20  # 2 of 20 is above 5% once 20 calls are complete
    assert "rule: error_share\n" in halt_text()


def test_calls_start_at_least_21_seconds_apart(kimi_setup: list[str]) -> None:
    now = [1000.0]
    starts: list[float] = []

    def sleep(seconds: float) -> None:
        now[0] += seconds

    def answer(kwargs: dict) -> Message:
        starts.append(now[0])
        now[0] += 4.0  # the call itself
        return reply()

    assert (
        kimi.run_kimi(FakeClient(answer), SECRET, trial=True, sleep=sleep, clock=lambda: now[0])
        == 0
    )
    gaps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
    assert len(gaps) == 10 and all(gap == pytest.approx(21.0) for gap in gaps)


def test_the_first_call_of_an_invocation_waits_for_the_latest_recorded_call(
    kimi_setup: list[str],
) -> None:
    now = datetime(2026, 12, 7, 12, 0, 10, tzinfo=UTC)
    records = [
        {"started_utc": "2026-12-07T12:00:00+00:00"},
        {"started_utc": "2026-12-07T11:59:00+00:00"},
    ]
    assert kimi.first_wait(records, now) == 12.0  # 22 seconds after 12:00:00
    assert kimi.first_wait(records, now + timedelta(seconds=30)) == 0.0
    assert kimi.first_wait([], now) == 0.0
    # The run right after its trial: its first call waits for the trial's last one.
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    sleeps: list[float] = []
    assert run(FakeClient(lambda kwargs: reply()), sleep=sleeps.append) == 0
    assert 15.0 < sleeps[0] <= 22.0


def test_the_stop_file_ends_the_invocation_between_calls_and_the_next_resumes(
    kimi_setup: list[str], tmp_path: Path
) -> None:
    stop_file = tmp_path / "QUIET"

    def answer(kwargs: dict) -> Message:
        if len(client.calls) == 3:
            stop_file.touch()
        return reply()

    client = FakeClient(answer)
    assert run(client, trial=True, stop_file=stop_file) == config.EXIT_YIELDED
    assert len(client.calls) == 3 and len(files(trial=True)) == 3
    assert not runner.halt_path().exists()
    stop_file.unlink()
    assert run(client, trial=True, stop_file=stop_file) == 0
    assert len(client.calls) == 11


@pytest.mark.parametrize("secret", [SECRET, 'sk-test-"quoted"-and-\\-escaped'])
def test_a_record_that_holds_the_key_is_not_written(kimi_setup: list[str], secret: str) -> None:
    # The record is JSON, where a quote or a backslash of the key would be escaped.
    def answer(kwargs: dict) -> Message:
        raise status_error(anthropic.BadRequestError, 400, message=f"bad key {secret}")

    with pytest.raises(
        RuntimeError, match=f"the key appears in the record of {local.trial_ids()[0]};"
    ):
        kimi.run_kimi(FakeClient(answer), secret, trial=True, sleep=lambda s: None)
    assert files(trial=True) == []


def test_a_trial_image_unlike_the_recorded_one_refuses_the_trial(
    kimi_setup: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(data, "http_get", lambda url: png(tag="other"))
    client = FakeClient(lambda kwargs: reply())
    assert run(client, trial=True) == config.EXIT_REFUSED
    assert client.calls == [] and not (config.TRIAL_DIR / config.KIMI_RUN_FILE).exists()


def test_a_sample_image_unlike_the_one_sonnet_saw_refuses_the_run(
    kimi_setup: list[str],
) -> None:
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    path = runner.raw_path("claude-sonnet-5-5", "p2", kimi_setup[5])
    record = json.loads(path.read_text())
    path.write_text(json.dumps(record | {"image_sha256": "0" * 64}))
    client = FakeClient(lambda kwargs: reply())
    assert run(client) == config.EXIT_REFUSED and client.calls == []


def test_a_restart_with_other_prices_refuses_to_start(
    kimi_setup: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(lambda kwargs: reply())
    assert run(client, trial=True, stop_file=None) == 0
    local.local_path(config.TRIAL_DIR, CELL, local.trial_ids()[-1]).unlink()
    monkeypatch.setitem(config.KIMI_PRICES_CNY, "output", 70.00)
    assert run(client, trial=True) == config.EXIT_REFUSED and len(client.calls) == 11


@pytest.mark.parametrize("path", COMMITTED_RUN_FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_the_committed_run_files_pass_the_restart_check(path: Path) -> None:
    local.check_run_info(path, kimi.run_info(trial=path.parent == config.TRIAL_DIR))


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (None, "it does not exist"),
        ("", "printable ASCII without spaces"),
        ("two words", "printable ASCII without spaces"),
        ("kéy", "printable ASCII without spaces"),
    ],
)
def test_the_key_file_must_hold_one_key(tmp_path: Path, content: str | None, problem: str) -> None:
    path = tmp_path / "key.txt"
    if content is not None:
        path.write_text(content)
    with pytest.raises(runner.Refused, match=problem) as refused:
        kimi.read_key(path)
    assert content is None or content == "" or content not in str(refused.value)


def test_the_key_file_must_be_outside_the_repository_and_may_start_with_a_bom(
    tmp_path: Path,
) -> None:
    with pytest.raises(runner.Refused, match="outside the repository"):
        kimi.read_key(config.EVAL_DIR / "pyproject.toml")
    path = tmp_path / "key.txt"
    path.write_bytes(b"\xef\xbb\xbf" + SECRET.encode() + b"\r\n")
    assert kimi.read_key(path) == SECRET


def test_the_dry_run_needs_no_key_and_calls_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(data, "http_get", lambda url: pytest.fail(f"downloaded {url}"))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: pytest.fail("built a client"))
    assert cli.main(["run-kimi", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "0.0156 CNY per call, 4.85 CNY for 311 calls" in out
    assert "at most 23.31 CNY" in out
    with pytest.raises(SystemExit):
        cli.main(["run-kimi", "--trial"])  # no key file


# Amendment 5, What is reported: a reply as the trial saw them, 607 input tokens of which 512
# were written to the cache, and 120 of its 200 output tokens thinking.
CACHED = {
    "input_tokens": 95,
    "cache_creation_input_tokens": 512,
    "cache_read_input_tokens": 0,
    "output_tokens": 200,
    "output_tokens_details": {"thinking_tokens": 120},
}


def scored(ids: list[str], sonnet_error: float) -> tuple[dict[str, str], str]:
    """Scores the cell against a Sonnet P2 cell that is ok on every dish and off by sonnet_error
    kcal. The replies say 130 kcal and each reference is 130 kcal. Returns the row of
    cells_kimi.tsv and the section of the markdown."""
    ref = np.full(len(ids), 130.0)
    sonnet = {config.SONNET_P2: scorer.CellData(np.full(len(ids), True), ref + sonnet_error, ref)}
    draws = scorer.draw_indices(len(ids), config.BOOTSTRAP_SEED, 1000)
    point, samples = scorer.bootstrap(sonnet, draws)
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    section = scorer.score_kimi(ids, ref, sonnet, point, samples, draws)
    header, line = (config.RESULTS_DIR / "cells_kimi.tsv").read_text().splitlines()
    return dict(zip(header.split("	"), line.split("	"), strict=True)), section


def test_the_cell_is_scored_with_its_cost_in_cny_and_every_input_token(
    kimi_setup: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    ref = np.full(30, 130.0)
    sonnet = {config.SONNET_P2: scorer.CellData(np.full(30, True), ref, ref)}
    assert scorer.score_kimi(kimi_setup, ref, sonnet, {}, {}, np.zeros((1, 30), int)) == ""
    assert not config.RESULTS_DIR.exists()  # nothing before run-kimi writes its run file

    assert run(FakeClient(lambda kwargs: reply(usage=CACHED)), trial=True) == 0
    answers = iter([lost, *[lambda kwargs: reply(usage=CACHED)] * 29])
    assert run(FakeClient(lambda kwargs: next(answers)(kwargs))) == 0
    paths = files(trial=False)
    for path, seconds in zip(paths[1:3], (120.0, 120.5), strict=True):  # the bound is inclusive
        path.write_text(json.dumps(json.loads(path.read_text()) | {"elapsed_s": seconds}))
    row, section = scored(kimi_setup, sonnet_error=10.0)

    per_call = kimi.usage_cost_cny(CACHED)
    assert per_call == pytest.approx((607 * 13.00 + 200 * 68.00) / 1e6)
    assert {k: row[k] for k in ("n_recorded", "n_valid", "n_error", "failure_share")} == {
        "n_recorded": "30",
        "n_valid": "29",
        "n_error": "1",
        "failure_share": str(1 - 29 / 30),
    }
    assert (row["input_tokens"], row["cache_read_input_tokens"]) == (str(29 * 607), "0")
    assert (row["cache_creation_input_tokens"], row["output_tokens"]) == (str(29 * 512), "5800")
    assert row["n_counted_as_largest_call"] == "1"
    assert float(row["cost_cny"]) == pytest.approx(29 * per_call + kimi.largest_call_cny())
    assert float(row["trial_cost_cny"]) == pytest.approx(11 * per_call)
    assert (row["trial_records"], row["trial_counted_as_largest_call"]) == ("11", "0")
    assert (row["n_thinking_reported"], row["thinking_tokens_mean"]) == ("29", "120.0")
    assert row["records_at_most_120_s"] == "29"
    # Each ok reply is exact and Sonnet is 10 kcal off on every dish: D = L = U = -10.
    assert [row[k] for k in ("mae_difference", "mae_difference_low", "mae_difference_high")] == [
        "-10.0"
    ] * 3
    assert row["bar"] == "met"
    assert "| kimi-k3.1-pro | 30 | 1 | 0.0 [0.0, 0.0] | -10.0 [-10.0, -10.0] | met |" in section
    assert (
        f"| 30 | 1 | {29 * per_call + 0.311:.4f} | {(29 * per_call + 0.311) / 30:.4f} |" in section
    )
    assert "ended under amendment 2" not in section and "(partial)" not in section

    lines = (config.RESULTS_DIR / "per_call_kimi.tsv").read_text().splitlines()
    assert lines[0].split("	") == scorer.KIMI_CALL_COLUMNS and len(lines) == 31
    unanswered = lines[1].split("	")
    reason = json.loads(paths[0].read_text())["error"]["type"]
    assert unanswered[3:5] == ["error", reason]
    assert unanswered[7:12] == ["0", "0", "0", "0", ""]
    assert float(unanswered[-1]) == pytest.approx(kimi.largest_call_cny())
    assert f"kimi-k3.1-pro p2: valid 29/30, records 30, reasons {reason}:1, cost " in (
        capsys.readouterr().out
    )


@pytest.mark.parametrize(
    ("answer", "largest_calls"),
    [(lambda kwargs: reply("not json"), "0"), (lost, "16")],
    ids=["invalid", "without an HTTP status"],
)
def test_a_cell_that_ended_under_amendment_2_is_partial_and_does_not_meet_the_bar(
    kimi_setup: list[str], answer: Callable[[dict], Message], largest_calls: str
) -> None:
    # K counts every record not ok: 16 errors end the cell before rule 3 needs 20 calls, and
    # their 16 x 0.311 CNY stay below rule 12.
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    assert run(FakeClient(answer)) == 0
    row, section = scored(kimi_setup, sonnet_error=10.0)
    assert (row["n_recorded"], row["partial"], row["failure_share"]) == ("16", "true", "n/a")
    assert (row["n_counted_as_largest_call"], row["bar"]) == (largest_calls, "not met")
    assert (
        "| kimi-k3.1-pro (partial) | 16 | 16 | not computed | not computed | not met |" in section
    )
    assert "`kimi-k3.1-pro` ended under amendment 2 after 16 records, 16 not valid." in section


def test_a_cell_short_of_its_records_with_at_most_15_not_ok_keeps_the_bar_pending(
    kimi_setup: list[str], tmp_path: Path
) -> None:
    # The owner's decision to end the run after a stop is not in the records.
    assert run(FakeClient(lambda kwargs: reply()), trial=True) == 0
    stop_file = tmp_path / "QUIET"

    def answer(kwargs: dict) -> Message:
        if len(client.calls) == 5:
            stop_file.touch()
        return reply()

    client = FakeClient(answer)
    assert run(client, stop_file=stop_file) == config.EXIT_YIELDED
    row, section = scored(kimi_setup, sonnet_error=10.0)
    assert (row["n_recorded"], row["n_valid"], row["bar"]) == ("5", "5", "pending")
    assert "| kimi-k3.1-pro (partial) | 5 | 0 |" in section
