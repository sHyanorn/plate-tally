"""Constants of the evaluation. The protocol and its amendments quote these values."""

import math
from dataclasses import dataclass, replace
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = EVAL_DIR.parent
PROMPTS_DIR = EVAL_DIR / "prompts"
CACHE_DIR = EVAL_DIR / ".cache"
RAW_DIR = EVAL_DIR / "raw"
HALT_FILE_NAME = "HALTED.txt"  # in RAW_DIR; written when a stop or pause is decided
LOCK_FILE_NAME = ".lock"  # in RAW_DIR; held for the duration of a real run
RESULTS_DIR = EVAL_DIR / "results"
POOL_FILE = EVAL_DIR / "pool_ids.txt"
EXCLUDED_FILE = EVAL_DIR / "pool_excluded.tsv"
SAMPLE_FILE = EVAL_DIR / "sample_ids.txt"
PROTOCOL_FILE = REPO_DIR / "docs" / "evaluation-protocol.md"
RESULTS_MD = REPO_DIR / "docs" / "evaluation-results.md"

BASE_URL = "https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/"
SPLIT_PATH = "dish_ids/splits/depth_test_ids.txt"
METADATA_PATHS = ("metadata/dish_metadata_cafe1.csv", "metadata/dish_metadata_cafe2.csv")
HEAD_WORKERS = 16
DOWNLOAD_WORKERS = 16
# SHA-256 of the reference files by cache file name. Other bytes are refused.
EXPECTED_SHA256 = {
    "depth_test_ids.txt": "6e43a5334a72bd06fa9c0d4b3bc86e2f57e5342b0b260d3fa003a76f7e39eca2",
    "dish_metadata_cafe1.csv": "881df31f27c2343d0ce219964527e0796f6ddadd60701ce6840fa801e8c2a960",
    "dish_metadata_cafe2.csv": "ef9f800d7b9c2e7e9a9e7cda5cbb4cfe51c760a8c1af4c05786ccf051bf5d77d",
}


def image_path(dish_id: str) -> str:
    return f"imagery/realsense_overhead/{dish_id}/rgb.png"


SAMPLE_SEED = 20261122
SAMPLE_SIZE = 300
BOOTSTRAP_SEED = 20261123
BOOTSTRAP_RESAMPLES = 10000
MIN_REF_KCAL = 50

MAX_TOKENS = 600
TIMEOUT_S = 120.0
MODELS = (("haiku", "claude-haiku-5-5"), ("sonnet", "claude-sonnet-5-5"))
PROMPTS = ("p1", "p2")
CELLS = tuple((key, model, prompt) for key, model in MODELS for prompt in PROMPTS)
# Sonnet 5.5 rejects {"type": "disabled"}; between_tools turns off up-front thinking.
THINKING = {
    "claude-haiku-5-5": {"type": "disabled"},
    "claude-sonnet-5-5": {"type": "between_tools"},
}

# USD per million tokens (input, output). Haiku's are for prompts up to 100,000 tokens.
# Vendor pricing page, read 2026-11-22.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}

DATASET_IMAGE_SIZE = (640, 480)  # for the token estimate; an image of another size is sent as is
EXPECTED_OUTPUT_TOKENS = {"p1": 40, "p2": 300}

WORKERS_PER_CELL = 4
RETRY_WAITS_S = (2, 4, 8, 16, 32)
RETRY_AFTER_MAX_S = 60
COST_STOP_USD = 3.50
PAUSE_AFTER_CALLS = 20
PAUSE_FACTOR = 1.5
ERROR_SHARE_MAX = 0.05
ERROR_SHARE_MIN_CALLS = 20
ERROR_MESSAGE_MAX_CHARS = 500
EXIT_STOP = 2
EXIT_REFUSED = 2  # the run did not start; nothing was spent
EXIT_PAUSE = 3

# Amendment 1 (docs/evaluation-amendments.md): two open-weight models on a local llama-server.
AMENDMENTS_FILE = REPO_DIR / "docs" / "evaluation-amendments.md"
DECISIONS_FILE = REPO_DIR / "docs" / "DECISIONS.md"
# The amendments that define the local cells, by the suffix of their run file entry.
AMENDMENT_HEADINGS = {
    "amendment-1": "## Amendment 1:",
    "amendment-2": "## Amendment 2:",
    "amendment-3": "## Amendment 3:",
    "amendment-4": "## Amendment 4:",
    "amendment-5": "## Amendment 5:",
}
TRIAL_DIR = EVAL_DIR / "trial"
# The run file of the cells of each amendment, in RAW_DIR, and in TRIAL_DIR for its trial. The
# import of the phone export writes amendment 4's.
LOCAL_RUN_FILES = {
    "amendment-1": "run-local.json",
    "amendment-3": "run-local-amendment-3.json",
    "amendment-4": "run-local-amendment-4.json",
}
RUN_FILE_AMENDMENTS = {  # (amendment of the cells, trial): amendments hashed in its run file
    ("amendment-1", True): ("amendment-1",),  # the trial ran before amendment 2
    ("amendment-1", False): ("amendment-1", "amendment-2"),
    ("amendment-3", True): ("amendment-1", "amendment-2", "amendment-3"),
    ("amendment-3", False): ("amendment-1", "amendment-2", "amendment-3"),
    ("amendment-4", True): ("amendment-1", "amendment-2", "amendment-3", "amendment-4"),
    ("amendment-4", False): ("amendment-1", "amendment-2", "amendment-3", "amendment-4"),
    ("amendment-5", True): ("amendment-1", "amendment-2", "amendment-3", "amendment-5"),
    ("amendment-5", False): ("amendment-1", "amendment-2", "amendment-3", "amendment-5"),
}
SESSIONS_FILE_NAME = "server-sessions.jsonl"  # next to it: one line per server start
LLAMA_CPP_RELEASE = "b12927"
LLAMA_CPP_COMMIT = "76500211950d5337bc5750df4dd98e8584ed1384"


@dataclass(frozen=True)
class LocalCell:
    id: str  # the cell id: the server's --alias and the model field of the cell's records
    model_file: str
    model_sha256: str
    mmproj_file: str
    mmproj_sha256: str
    extra_args: tuple[str, ...] = ()
    amendment: str = "amendment-1"  # the amendment that defines the cell: its run file and hashes


GEMMA_CELL = LocalCell(
    "gemma-4-e2b-it-q4_0",
    "gemma-4-E2B-it-Q4_0.gguf",
    "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52",
    "mmproj-gemma-4-E2B-it-BF16.gguf",
    "81a9cc75a12f1cd9fa91d69896794e1791489c423a59fbf0d50cf5ad633493c0",
    # The runtime's default would give a 640 x 480 image 130 tokens; the model's own processor
    # budget is 280.
    ("--image-min-tokens", "280"),
)
QWEN_CELL = LocalCell(
    "qwen3.5-4b-q4_k_m",
    "Qwen3.5-4B-Q4_K_M.gguf",
    "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14",
    "mmproj-Qwen3.5-4B-BF16.gguf",
    "aebc8a348f0be53d0eb7efc28fd2a42aa224c800a6c83fc9d42d5b96c7fa47c0",
)
# Amendment 3: the same model, files and flags under a new cell id, with its own handling.
QWEN_A3_CELL = replace(QWEN_CELL, id="qwen3.5-4b-q4_k_m-a3", amendment="amendment-3")
LOCAL_CELLS = (GEMMA_CELL, QWEN_CELL, QWEN_A3_CELL)  # run in this order
LOCAL_IDS = tuple(cell.id for cell in LOCAL_CELLS)
# Amendment 4: the same model files on the author's phone. The measurement build makes its calls
# and the PC imports its export, so run-local never runs it.
QWEN_PHONE_CELL = replace(QWEN_CELL, id="qwen3.5-4b-q4_k_m-phone", amendment="amendment-4")
# Amendment 3, Response handling: every model of the study but qwen3.5-4b-q4_k_m, which has
# ended under amendment 2 and keeps the registered handling. Amendment 4 states the step for its
# cell; the build applies it too, and the import compares the two.
EMPTY_THINK_MODELS = frozenset(
    {
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
        "gemma-4-e2b-it-q4_0",
        "qwen3.5-4b-q4_k_m-a3",
        "qwen3.5-4b-q4_k_m-phone",
        "kimi-k3.1-pro",  # amendment 5
        "claude-opus-5-5",  # amendment 7
    }
)
LOCAL_PROMPT = "p2"
LOCAL_BASE_URL = "http://127.0.0.1:8080"
# fmt: off
SERVER_ARGS = (
    "--host", "127.0.0.1", "--port", "8080", "--threads", "4", "--threads-batch", "4",
    "--ctx-size", "4096", "--parallel", "1", "--no-cache-prompt", "--cache-ram", "0",
    "--reasoning", "off", "--reasoning-format", "none",
)
# fmt: on
# llama-server checks no key, but the SDK sends no request without one. The placeholder keeps
# ANTHROPIC_API_KEY from the environment out of the requests; the SDK still sends
# ANTHROPIC_AUTH_TOKEN, if set, as a bearer token, and only to 127.0.0.1.
LOCAL_API_KEY = "no-key-local-server"
# Greedy decoding. SDK 2.12.0 has no temperature or top_k argument, so they go in extra_body,
# which the SDK merges into the JSON body.
LOCAL_SAMPLING = {"temperature": 0, "top_k": 1}
LOCAL_TIMEOUT_S = 600.0
SERVER_START_TIMEOUT_S = 900.0  # loading about 3.8 GB of model files
MEM_FLOOR_BYTES = 3 * 2**30  # rule 5
TIME_LIMIT_S = 43_200  # rule 4 and the trial: mean seconds per call times 300
TRIAL_SIZE = 10
TRIAL_REPEAT = "-2"  # file name suffix of the trial's second call of its first dish
BAR_MARGIN_KCAL = 30.0
# Of 300 records: a failure share of at most 5%. One more ends the cell (amendment 2), since
# the bar is then not met whatever the remaining calls give.
BAR_MAX_NOT_OK = 15
SONNET_P2 = ("claude-sonnet-5-5", "p2")  # the cell the bar compares with
PRICES.update({cell_id: (0.0, 0.0) for cell_id in (*LOCAL_IDS, QWEN_PHONE_CELL.id)})  # per token
# Amendment 4, The cell: the client files that passed the check on the PC, the chat prompt
# (App/LocalModel/Fixtures/prompt.txt), the release zip, and the llama binary of its device slice
# as the unsigned archive holds it.
PHONE_CLIENT_SHA256 = {
    "local_model.c": "ea7972b6af3c09afc324554d82ade2f4abb54c998335ba0e0d1927615b4abac0",
    "local_model.h": "fef2cf019d5d43932f61fb9b6432602fe857138dcab9c6e41f96e37d9f884ce1",
}
PHONE_PROMPT_SHA256 = "0c5745e41ad03e3923441624a3386099fb1c38ff5e5d6012fe33e089522eae81"
LLAMA_XCFRAMEWORK_SHA256 = "e69ba6feaadf505bf2e3227704c8ee1af2a68a0243adf1a4f98dfce7a2361b9d"
LLAMA_DEVICE_BINARY_SHA256 = "163c8b71e01b414047ae436cc44e5fff7d11eb9f8b513893556e0c94eafe71b5"
# Amendment 4, Settings: what the client sets, for the cell's run files.
PHONE_SETTINGS = {
    "context_tokens": 4096,
    "sequences": 1,
    "n_batch": 2048,
    "n_ubatch": 512,
    "n_outputs_max": 1,
    "cpu_threads": 4,
    "n_gpu_layers": -1,
    "image_encoder": "gpu",
    "flash_attention": "auto",
    "kv_cache": "f16",
    "model_file": "memory-mapped",
    "warmup": "BOS and EOS decoded once at load, then the memory cleared",
    "batch_pos_max": [-1, 4, 132],
    "temperature": 0,
    "top_k": 1,
    "max_tokens": MAX_TOKENS,
}
# Amendment 4, Usability condition: at most 30 of the 300 records above 60.0 seconds.
USABLE_SECONDS = 60.0
USABLE_MAX_SLOW = 30

# Amendment 5: Kimi K3.1 Pro (Moonshot AI) on the Messages-compatible endpoint of the mainland
# platform. The model always thinks; its thinking tokens count in output_tokens.
KIMI_CELL = "kimi-k3.1-pro"
KIMI_BASE_URL = "https://api.moonshot.cn/anthropic"
KIMI_MAX_TOKENS = 4000
KIMI_OUTPUT_CONFIG = {"effort": "low"}
# The lowest tier allows 3 requests a minute: one second above the 20 that allows. It holds
# across invocations too, counted from started_utc, which is cut to whole seconds.
KIMI_CALL_INTERVAL_S = 21.0
# CNY per million tokens, platform pricing page, read 2026-12-07T12:18:39Z. input_tokens excludes
# the cached and the cache-written tokens; a write is 5-minute unless the request asks for 1 hour.
KIMI_PRICES_CNY = {
    "input": 13.00,
    "output": 68.00,
    "cache_read": 1.30,
    "cache_write_5m": 13.00,
    "cache_write_1h": 26.00,
}
KIMI_PRICES_READ_UTC = "2026-12-07T12:18:39Z"
KIMI_COST_STOP_CNY = 23.00  # rule 12 and the trial check
# Rule 13: the statuses by which the platform refuses the key, the account or its limits, not
# the dish (errors page, read 2026-12-07). Such a call is not recorded.
KIMI_REFUSAL_STATUSES = frozenset({401, 403, 429})
# The published cell tables as they were when amendment 5 was registered.
KIMI_PUBLISHED_TABLES_SHA256 = {
    "cells.tsv": "61a0854df7ce778590d85802d3e5db8347a1c4fa44dd806c24edeb5ba8cb6ad3",
    "cells_local.tsv": "ef58b3cbf1fe85e8a66dd4ca388c9ea02351c59badb05cf8619fc8e9f3c2a33f",
}
KIMI_RUN_FILE = "run-kimi.json"  # in RAW_DIR, and in TRIAL_DIR for the trial
# The trial images must have the sha256 of this cell's trial records (amendment 5, Images).
KIMI_TRIAL_IMAGES_OF = "qwen3.5-4b-q4_k_m-a3"
EXIT_YIELDED = 4  # ended between calls because the named file exists; not a stop or a pause

# Amendment 6: large meals. Claude Sonnet 5.5 with prompt p3 and with a linear de-compression of
# the total (dc), on a second sample of dishes of at least 450 kcal from both depth splits.
LARGE_SPLIT_PATHS = ("dish_ids/splits/depth_train_ids.txt", SPLIT_PATH)
EXPECTED_SHA256["depth_train_ids.txt"] = (
    "d9702b71ade32b012fcb272f1f58b1d19178acd4536eccc651857760eab4bc30"
)
LARGE_MIN_KCAL = 450.0
LARGE_POOL_FILE = EVAL_DIR / "large_pool_ids.txt"
LARGE_EXCLUDED_FILE = EVAL_DIR / "large_pool_excluded.tsv"
LARGE_IMAGES_FILE = EVAL_DIR / "large_pool_images.tsv"  # sha256 and size of each pool image
LARGE_SAMPLE_FILE = EVAL_DIR / "large_sample_ids.txt"  # L300, SAMPLE_SIZE dishes
LARGE_SAMPLE_SEED = 20261217
LARGE_BOOTSTRAP_SEED = 20261218  # L300's draws, paired row by row with the registered ones
FOLD_SEED = 20261219  # the 10 folds of the cross-fitted dc on the sample
FOLDS = 10
LARGE_MODEL = "claude-sonnet-5-5"
LARGE_PROMPTS = ("p2", "p3")
LARGE_ROOT = "amendment-6"  # in RAW_DIR and TRIAL_DIR: <set>/<prompt>/<dish>.json
# The cells in run order: (set, prompt). B and C on L300, then A on the sample.
LARGE_CELLS = (("large", "p2"), ("large", "p3"), ("original", "p3"))
LARGE_TRIAL_CELL = ("large", "p3")
LARGE_RUN_FILE = "run-amendment-6.json"  # in RAW_DIR, and in TRIAL_DIR for the trial
# In RAW_DIR, outside the hashed files: the UTC date on which the owner ended the run short of its
# records, after a stop or a pause (The decision).
LARGE_ENDED_FILE = "amendment-6-ended.txt"
LARGE_BASE_URL = "https://api.anthropic.com"
LARGE_PRICES_READ = "2026-11-22"  # PRICES of LARGE_MODEL, as the app's Pricing.swift has them
# Rule 14: the records of the amendment, trial and run, may cost at most this. Before a call, its
# worst case is reserved: LARGE_INPUT_BOUND input tokens, or the most a record of the amendment
# has had, and MAX_TOKENS output tokens. A call that ended without an HTTP status costs that.
LARGE_COST_CAP_USD = 3.50
LARGE_INPUT_BOUND = 1000
# Rule 15: statuses by which the API refuses the key, the account or its limits, not the dish. A
# workspace's spend limit returns 400, a usage tier's cap and rate limits 429.
LARGE_REFUSAL_STATUSES = frozenset({400, 401, 402, 403, 429})
GUARD_MAE_MARGIN_KCAL = 15.0  # a variant's MAE on the sample at most this above p2's
SIMPLER_WITHIN = 0.03  # 3 percentage points of absolute mean relative bias
AMENDMENT_HEADINGS["amendment-6"] = "## Amendment 6:"

# Amendment 7: prompt P4 on Claude Sonnet 5.5 (stage "prompt"), then Claude Opus 5.5 with the
# prompt the first stage leaves to the app, X (stage "model"). L300, its images and the price
# check are amendment 6's.
OPUS_MODEL = "claude-opus-5-5"
# Claude Opus 5.5 refuses thinking disabled, so it thinks adaptively; effort low is its lowest
# effort. Its thinking tokens count in output_tokens and against max_tokens.
OPUS_MAX_TOKENS = 2000
OPUS_OUTPUT_CONFIG = {"effort": "low"}
PRICES[OPUS_MODEL] = (4.00, 20.00)
A7_PRICES_READ = "2026-12-18T13:01:27Z"  # the pricing page, for both models
A7_ROOT = "amendment-7"  # in RAW_DIR: <model>/<set>/<prompt>/<dish>.json; in TRIAL_DIR: no set
A7_RUN_FILE = "run-amendment-7.json"  # in RAW_DIR, and in TRIAL_DIR for the trials
# Rule 16: the records of the amendment, trials and runs of both models, may cost at most this.
# Before a call, its worst case is reserved at its model's prices: LARGE_INPUT_BOUND input
# tokens, or the most a record of the amendment has had, and the request's max_tokens.
A7_COST_CAP_USD = 19.50
# cells_large.tsv as amendment 6 published it: a table written again with changed code would
# agree with the changed code.
A7_LARGE_TABLE_SHA256 = "06df7d4285cbe1d86643a151eac967976e555951aae6fb702f582950be041cdf"
A7_BIAS_MARGIN = 0.03  # 3 percentage points of mean relative bias
A7_MAE_MARGIN_KCAL = 10.0
# The model decision's margins on the sample, each failing a model equal to Claude Sonnet 5.5
# (or, for the floor, an unbiased one) at most about one time in ten.
A7_SAMPLE_MAE_MARGIN_KCAL = 15.0
A7_SAMPLE_BIAS_MARGIN = 0.12
A7_SLOW_S = 60.0  # the app's limit for a call to the API
A7_MAX_SLOW = 3  # replies of a cell of Claude Opus 5.5 whose attempt took above A7_SLOW_S
# On the sample, the lower end of the interval of Claude Opus 5.5's own mean relative bias.
A7_OWN_BIAS_FLOOR = 0.15
# In RAW_DIR, each holding the UTC date on which its stage ended short of its records.
A7_ENDED_FILES = {"prompt": "amendment-7-prompt-ended.txt", "model": "amendment-7-model-ended.txt"}
# The image tokens of the app's 1024 x 768 JPEG (1,036) minus those of the dataset's PNG (414).
A7_APP_IMAGE_TOKENS = 622
A7_DEFAULT_PRICE_USD = 0.020  # per meal: at most this, Claude Opus 5.5 may become the default
AMENDMENT_HEADINGS["amendment-7"] = "## Amendment 7:"


def image_tokens(width: int, height: int) -> int:
    return math.ceil(width / 28) * math.ceil(height / 28)


def prompt_tokens(text: str) -> int:
    # The vendor says the current tokenizer gives about 30% more tokens than the old one;
    # 3 characters per token is an assumption (protocol, Cost).
    return math.ceil(len(text) / 3)


def is_retryable(status: int) -> bool:
    return status == 429 or status >= 500


def parse_retry_after(value: str | None) -> float | None:
    """The retry-after header in seconds; None when absent or not a non-negative number."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


def retry_wait_s(attempt: int, retry_after: float | None) -> float:
    """Seconds before the next try: retry-after if present, else the schedule; at most 60."""
    wait = RETRY_WAITS_S[attempt] if retry_after is None else retry_after
    return min(wait, RETRY_AFTER_MAX_S)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES[model]
    return input_tokens * price_in / 1e6 + output_tokens * price_out / 1e6
