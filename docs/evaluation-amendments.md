# Evaluation amendments

Amendments to `docs/evaluation-protocol.md`, oldest first. The owner approves each amendment before it is written here. Like the protocol, an amendment is not edited after it lands; a change is a new amendment.

## Amendment 1: two open-weight models that fit a phone

Registered: 2026-12-02 (UTC). Approved by the owner: 2026-12-02 (UTC), with margin M = 30 kcal.

### What had been seen

The four registered cells ran on 2026-11-23; their results are in `docs/evaluation-results.md` and had been seen when this amendment was written. No reply of the two models below to any Nutrition5k image had been produced or seen. This amendment changes nothing in the four registered cells: their records, scores and tables stay as published.

### Question

Does an open-weight vision-language model small enough for an iPhone with 8 GB of memory estimate the energy of a plate within a stated margin of Claude Sonnet 5.5 (Anthropic) with P2? Two cells are added, each one model with P2 on the same 300 dishes, and a bar fixed here decides for each cell whether it qualifies.

### Models

| Cell id | Model | Vendor | Files (ggml-org conversion) | Licence |
| --- | --- | --- | --- | --- |
| `gemma-4-e2b-it-q4_0` | Gemma 4 E2B, instruction-tuned | Google DeepMind | `ggml-org/gemma-4-E2B-it-GGUF` at revision `2a8538c2e2d4687953a86c422c7c623cfd022880`: `gemma-4-E2B-it-Q4_0.gguf`, 2,841,481,184 bytes, SHA-256 `8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52`; `mmproj-gemma-4-E2B-it-BF16.gguf`, 986,833,696 bytes, SHA-256 `81a9cc75a12f1cd9fa91d69896794e1791489c423a59fbf0d50cf5ad633493c0` | Apache 2.0 |
| `qwen3.5-4b-q4_k_m` | Qwen3.5-4B | Qwen team, Alibaba Cloud | `ggml-org/Qwen3.5-4B-GGUF` at revision `8d43d974efc48399cb58957ad49c8b26bf5a109c`: `Qwen3.5-4B-Q4_K_M.gguf`, 3,032,091,584 bytes, SHA-256 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`; `mmproj-Qwen3.5-4B-BF16.gguf`, 675,569,120 bytes, SHA-256 `aebc8a348f0be53d0eb7efc28fd2a42aa224c800a6c83fc9d42d5b96c7fa47c0` | Apache 2.0 |

Both are the makers' own instruction-tuned models; no fine-tune by a third party is used. ggml-org made the Gemma 4 E2B text file from Google's quantization-aware-trained checkpoint `google/gemma-4-E2B-it-qat-q4_0-unquantized` (revision `6befbaca7398925921802abd1f277b495b78b738`): Q4_0 with token embeddings in Q8_0. The Qwen3.5-4B text file is Q4_K_M, a mixed format of mostly 4-bit blocks. The second file of each cell holds the image encoder in BF16 (Gemma's also holds an audio encoder, which is not used). The runner checks the SHA-256 of all four files before the first call and refuses other bytes. The two files of a cell together are 3.83 GB (Gemma 4 E2B) and 3.71 GB (Qwen3.5-4B).

### Runtime

llama.cpp release b12927 (ggml-org, commit `76500211950d5337bc5750df4dd98e8584ed1384`), the prebuilt Ubuntu x64 CPU build `llama-b12927-bin-ubuntu-x64.tar.gz` (SHA-256 `fcd6eb9f13aec787d1e506a8e6425abd08c97f38096faec8c537fdcee06146a0`), in WSL 2 with Ubuntu 24.04 on the owner's PC: Intel Core Ultra 7 256V, 8 logical processors, 15.5 GiB of memory, of which WSL may use 12 GB. The runner starts `llama-server` for one cell at a time and stops it after the cell, with these flags:

```
--model <text file> --mmproj <image file> --alias <cell id>
--host 127.0.0.1 --port 8080 --threads 4 --threads-batch 4
--ctx-size 4096 --parallel 1 --no-cache-prompt --cache-ram 0
--reasoning off --reasoning-format none
```

and, for `gemma-4-e2b-it-q4_0` only, `--image-min-tokens 280`. No other flag is set.

Reasons for the flags. One slot and no prompt cache make every call start from an empty context, so calls do not depend on each other and the input token count of each reply is complete. Thinking is off because Qwen3.5 thinks by default and its thinking text would use the 600 output tokens; Gemma 4 E2B thinks only when asked. With `--reasoning-format none` the server does not split the reply, so the reply text is what the model wrote. Four threads leave the other four logical processors to other work. Image tokens: Qwen3.5-4B's 32-pixel grid fits 640 x 480 exactly, 20 x 15 = 300 tokens, with no flag. For Gemma 4 E2B the runtime's default would round 640 x 480 to its 48-pixel grid, 624 x 480 and 130 tokens, while the model's own processor gives an image a budget of 280 tokens; `--image-min-tokens 280` makes the runtime scale the image up to at least that budget, by its code to 960 x 720 pixels and 20 x 15 = 300 tokens. Both cells thus see 300 image tokens; each reply records the count in its input tokens, and the trial checks it.

### Calls

Each (dish, cell) is called once in the run: 300 dishes x 2 cells = 600 calls. The prompt is `eval/prompts/p2.txt` (SHA-256 `ee8c04c67631bf377987f2821833d3f270523707010f804be3eba4216b9f2288`), sent as the protocol says. Each call goes to the server's Messages-compatible endpoint, `POST /v1/messages` at `http://127.0.0.1:8080`, through the SDK of the registered run (`anthropic` 2.12.0, `max_retries=0`), so a raw record has the same shape as in the registered run. The request is `model` (the cell id), `max_tokens` 600, `temperature` 0, `top_k` 1 and one user message: the image block, then the prompt text. No system prompt, no tools, no thinking parameter. With `top_k` 1 every step takes the most probable token (greedy decoding).

Changes from the protocol for these two cells: one call at a time (the protocol allows up to 4 at a time inside a cell), a request timeout of 600 seconds (the protocol's 120 seconds was set for the hosted models), and the trial's second call of one dish (below). The context of 4,096 tokens holds the largest call these settings allow (at most 1,120 image tokens, the prompt and 600 output tokens); a request the server rejects is an API error, as the protocol says.

The image is the 640 x 480 PNG of each dish, sent as downloaded; any resizing happens inside the runtime, as described above. Before the first call of the run, the runner downloads all 300 images and checks that the SHA-256 of each equals the `image_sha256` of the same dish in `eval/raw/claude-sonnet-5-5/p2/`, so both cells see the bytes the Sonnet cell saw. One mismatch refuses the start (exit code 2, no call made) and the owner decides. The protocol's other image rules hold.

A timeout or a connection error is an API error: recorded as `error` and not repeated, as the protocol says. Retries also follow the protocol (HTTP 429 and 5xx only). `elapsed_s` is the wall time of a call, retries and waits included, recorded for every call, a timeout included.

### Order and resumption

The trial of both cells comes first (see Trial). Then the run: `gemma-4-e2b-it-q4_0`, then `qwen3.5-4b-q4_k_m`, each over the dishes in the order of `eval/sample_ids.txt` (the file is sorted). Resumption as the protocol says: a dish with a raw record is never called again, and a cell is finished before the next starts. The four registered cells are not run again.

### Response handling

As the protocol says for P2, unchanged. The server reports the stop reason `end_turn` when the model ends its reply and `max_tokens` otherwise; no stop word is set. A reply with `max_tokens` is `invalid`, as registered, even if its text parses. The server never reports `refusal`. It reports its `--alias` as the `model` of every reply, so `substituted` means that another server answered; such a call is not repeated and counts in rule 3, as registered.

### Metrics and comparison

Per cell: the protocol's metrics and 95% intervals with the same bootstrap draws (`numpy.random.default_rng(20261123)`, 10,000 resamples of the 300 dishes in the order of `eval/sample_ids.txt`), so every comparison with a registered cell is paired. A 95% interval is the 2.5th to the 97.5th percentile of the resampled values, as the protocol defines it. Differences: each new cell minus `claude-sonnet-5-5` with P2, for every metric, first with each cell's own `ok` dishes, then on the dishes `ok` in both. Reported beside them, outside the bar: seconds per call (mean, median and 90th percentile of `elapsed_s`, the percentile by `numpy.percentile` with linear interpolation) and the peak resident memory of the server (`VmHWM` in `/proc/<pid>/status`), both measured on this PC.

### The bar

Let D be the MAE of the cell minus the MAE of `claude-sonnet-5-5` with P2, each on its own `ok` dishes, and [L, U] the 95% interval of D from the paired resamples above. Let N be the number of records of the cell and K the number of its records that are not `ok`. The margin M is 30 kcal. D, L and U are compared with M as computed, in 64-bit floats without rounding; the bounds are inclusive. The failure share condition is written in counts: at most 15 of the 300 calls not `ok` is a failure share of at most 5%.

- Met: N is 300, K is at most 15, and U is at most M.
- Not met: K is above 15, whatever N is; or N is 300 and L is above M.
- Undecided: N is 300, K is at most 15, L is at most M and U is above M; or N is below 300 and K is at most 15 when the run ends.

The differences on the dishes `ok` in both cells are reported and are not part of the bar.

The run ends when both cells have 300 records, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date. The bar is applied once the run has ended. A cell that meets the bar qualifies; whether the app uses it is a separate decision, recorded in `docs/DECISIONS.md` after the results have been seen. If both cells meet the bar, that decision chooses between them.

### Trial

After this amendment is on main and before the first call on a sample dish, each cell, in the order above, is run on the first 10 dishes, in sorted order, of `eval/pool_ids.txt` that are not in `eval/sample_ids.txt`: `dish_1556575327`, `dish_1557936555`, `dish_1557936599`, `dish_1557937157`, `dish_1557937335`, `dish_1557937715`, `dish_1557937758`, `dish_1558030383`, `dish_1558031133`, `dish_1558031302`; then on `dish_1556575327` a second time: 11 calls per cell, 22 in all. Settings as above. These images have no earlier record, so only the protocol's PNG check applies to them. Records go to `eval/trial/<cell id>/p2/` and are not scored.

The trial report holds, per cell: counts per status, seconds per call (mean and largest over its 11 calls), input and output tokens (mean and largest), the peak resident memory of the server, the lowest MemAvailable, and whether the two replies to `dish_1556575327` are equal byte for byte. Nothing from the replies is read or shown. The trial changes no setting of this amendment; its statuses and a difference between the two replies are reported and do not stop the run. Rule 5 applies during the trial. If either cell's mean seconds per call over its 11 trial calls, times 300, is above 43,200 seconds, or rule 5 stops the trial, no sample dish is called and the owner decides.

### Stop rules

The protocol's rules 1 and 3 apply to the two cells as registered: rule 1 stops the whole run when the summed cost of all records of the study is above 3.50 USD; rule 3 stops the whole run when, in a cell with at least 20 completed calls, `error`, `refusal` and `substituted` together are more than 5% of its completed calls. The two cells add 0 USD (price 0 per token). Rule 2 (token overrun) does not apply to them; rules 4 and 5 take its place.

4. Time: once the first 20 dishes of a cell, in the order of `eval/sample_ids.txt`, all have records of any status, the mean `elapsed_s` of those 20 calls times 300 is compared with 43,200 seconds (12 hours); above it, the run pauses (exit code 3). The rule is checked once per cell, when the record that completes the 20 arrives; a resumed run does not check it again.
5. Memory: before each call, not before each retry, the runner reads MemAvailable from `/proc/meminfo`; below 3 GiB (3,221,225,472 bytes), the run stops (exit code 2) without making that call.

The first rule that fires decides the stop or the pause. Either writes the marker file as the protocol says, and the run continues only after the owner decides. Its report holds what the protocol lists (counts per status, tokens and cost) and, as a change for these cells, seconds per call, memory and the rule; nothing from the replies.

### Limits

- This PC is not the phone. The same files could run on a phone through llama.cpp's iOS build (release b12927 ships one), but its GPU kernels add numbers in another order than the CPU's, so a greedy reply can differ where two tokens are nearly tied. A conversion for MLX or Core ML would be another file, with its own quantization and image preprocessing; it is not measured here. Seconds and memory are this PC's.
- Greedy decoding, one reply per dish; the Sonnet cell sampled at its API default. The model cards recommend sampling (Qwen3.5 without thinking: temperature 0.7, top_p 0.8, top_k 20, presence_penalty 1.5; Gemma 4: temperature 1.0, top_p 0.95, top_k 64). Greedy decoding may score differently and may repeat text until the 600-token limit, which counts as `invalid`.
- Image tokens are set as described under Runtime, 300 for each cell by the runtime's code; the trial and every reply record the real count. Gemma 4 E2B gets about 300 tokens where its own processor budget is 280, and its image is scaled up from 640 x 480 to 960 x 720 inside the runtime.
- Training data: the Gemma 4 card describes pre-training data of web documents, code, images and audio up to January 2025; the Qwen3.5 card names no training data. Nutrition5k has been public since 2021 and may be in the training data of any model measured here, the two Claude models included.
- Two cells are judged against one bar, each at 95%, with no correction for two comparisons.
- The protocol's limits hold. The app sends JPEGs with a 1024 px long side; for Qwen3.5-4B a 1024 x 768 image would be 32 x 24 = 768 image tokens instead of 300, with more time per call.

### What is published

The raw records of the two cells (`eval/raw/<cell id>/p2/`) and of the trial (`eval/trial/<cell id>/p2/`), the per-call rows and result tables (`eval/results/`, `docs/evaluation-results.md`), and a run file with the llama.cpp build, the server flags and the SHA-256 of every model file, whatever the result is.

### Reproduction

```
uv run --project eval python -m plate_eval run-local --trial --server <llama-server> --models <directory>
uv run --project eval python -m plate_eval run-local --server <llama-server> --models <directory>
uv run --project eval python -m plate_eval score
```

`run-local` needs no API key. It is added with the code of this amendment.
