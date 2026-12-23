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

## Amendment 2: a local cell ends once more than 15 of its records are not `ok`

Registered: 2026-12-03 (UTC). Approved by the owner: 2026-12-03 (UTC).

### What had been seen

The trial of amendment 1 ran on 2026-12-03 (UTC), 11 calls per cell. `gemma-4-e2b-it-q4_0` had 11 records `ok`. `qwen3.5-4b-q4_k_m` had 11 records `invalid`, all 11 with reason `not_json` and stop reason `end_turn`, each reply one text block. The trial report's seconds per call, tokens and memory, and whether the two replies to the repeated dish were equal, had been seen too. No text of a trial reply had been read. When this amendment was written, no call on a sample dish had been made and no record of the run existed. The results of the four registered cells had been seen, as amendment 1 states.

### Why

Under amendment 1 a cell makes all 300 calls unless the owner, after a stop or a pause, decides not to continue. `invalid` counts in no stop rule: rule 3 counts `error`, `refusal` and `substituted` only. Once K exceeds 15, the bar fixes the outcome of the cell: "Not met: K is above 15, whatever N is". The remaining calls of the cell cannot change it.

### The rule

This amendment applies to the two cells of amendment 1. For each, N and K are as the bar defines them, counted over the cell's records on sample dishes (`eval/raw/<cell id>/p2/`); trial records do not count. When a record makes K greater than 15, the cell ends at once and makes no further call, in this invocation or after a resumption. Calls run one at a time (amendment 1), so no call is in flight when a cell ends. The record that ends a cell is its 16th record that is not `ok`, so an ended cell has K = 16 and N from 16 to 300; a cell whose 300th record is its 16th not `ok` has ended too. The dishes after the record that ends a cell are not called, so the run makes fewer than the 600 calls that amendment 1 states under Calls, and the ended cell does not cover the same 300 dishes.

Ending a cell writes no marker file, waits for no decision of the owner and does not change the exit code, except under rule 6 below. Otherwise the run goes on with the next cell in the order of amendment 1 (`gemma-4-e2b-it-q4_0`, then `qwen3.5-4b-q4_k_m`) or, after the last cell, ends.

The sentence of amendment 1 "The run ends when both cells have 300 records, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date." is replaced by: "The run ends when each cell has 300 records or has ended under amendment 2, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date." The bar is applied once the run has ended, and it is unchanged: an ended cell has K above 15, so its outcome is "Not met", as the bar already states.

### Stop rules

Rules 1, 3, 4 and 5 hold as amendment 1 states them, and rule 6 is added. Rules 1, 3 and 4 apply to every record as amendment 1 says, the record that ends a cell included.

- Rule 3 needs at least 20 completed calls in the cell. A cell that ends before its 20th record is never checked by rule 3; its `error`, `refusal` and `substituted` records count in K and in its reported counts, and rule 6 applies to them.
- Rule 4 is checked once per cell, when the record that completes its first 20 dishes arrives. Calls follow the order of `eval/sample_ids.txt` one at a time, so these are its first 20 records. A cell that ends before its 20th record is never checked by rule 4.
- Rule 5 is checked before each call. An ended cell makes no further call, so after its end rule 5 is checked only before the calls of the next cell.
- Rule 1 is unchanged; the two cells add 0 USD.

6. Ended cell: when a cell ends under this amendment, at least one of its records is `error`, `refusal` or `substituted`, and another cell follows it in the order of amendment 1, the run pauses (exit code 3) before that cell starts. Rule 6 is checked once, on the record that ends the cell, after rules 1, 3 and 4; a resumed run does not check it again.

Rule 3 counts these statuses but needs 20 completed calls; rule 6 lets the owner see their counts before the next cell starts, also when the cell ended before its 20th record. A cell that does not end under this amendment goes on to the next cell as amendment 1 says, whether or not it has such records. As amendment 1 says for a stop or a pause, the first rule that fires on a record decides; the stop or pause writes the marker file and its report, and the run continues only after the owner decides. When the run continues, the ended cell makes no further call and the next cell starts.

### Resumption

The order and resumption of amendment 1 hold. Before its first call, a resumed run counts K over the records of each cell; it starts no server and makes no call for a cell whose K is above 15, and goes on with the next cell. An ended cell counts as finished where the protocol says that a cell is finished before the next starts. It is not dropped: its records are scored and published.

### The trial

Unchanged. Its records stay unscored, and its statuses decide nothing about the run: each cell starts the run at its first sample dish, and only its own records on sample dishes can end it. With 11 calls per cell, K could not exceed 15 in the trial.

### What is reported

For every cell, what amendment 1 and the protocol list. For a cell with N below 300, whether it ended under this amendment or the run ended before it had 300 records:

- Its counts per status and its tokens are reported, and, where it made calls, its seconds per call over those calls (mean, median and 90th percentile) and the peak resident memory of its server. Its failure share is not, and its metrics are labelled partial, as the protocol says for a cell with fewer than 300 calls.
- Its metrics and their 95% intervals use the 300 sampled dishes and the same bootstrap draws; a dish without a record counts as not `ok`. A resample with no eligible dish for a metric gives no value, and the number of such resamples is reported, as the protocol says.
- Its differences from `claude-sonnet-5-5` with P2, on its own `ok` dishes and on the dishes `ok` in both, are reported and labelled partial. When K is above 15 they do not change its outcome.

In the section of `docs/evaluation-results.md` on the cells of amendment 1, a metric, an interval or a difference without any eligible dish is not computed and is shown as "not computed", and so is the verdict of such a difference. A cell with no `ok` dish thus has no MAE, no interval of its MAE, and no D, L or U. The section names each cell that ended under this amendment, with its N and K.

The report of the runner at the end of an invocation names each cell that has ended under this amendment, with its N and K, and holds nothing from the replies.

### What is published

What amendment 1 lists. A cell that ended under this amendment has raw records, and rows in the per-call table, only for the N dishes it called. The run file also holds the SHA-256 of the text of this amendment, beside that of amendment 1; the run file of the trial, written before this amendment, holds that of amendment 1 only.

### What this amendment does not change

Everything else in the protocol and in amendment 1: the models and their files, the runtime and its flags, the request, the prompt, the images, the response handling and the statuses, the metrics and the bootstrap draws, the bar with M = 30 kcal and its limit of 15 records not `ok`, the order of the cells, the trial, stop rules 1 to 5, the reproduction commands and the four registered cells.

### Limits

- An ended cell is measured on the first N dishes of `eval/sample_ids.txt`. The file is sorted by dish id, so these dishes are not a random subset of the sample, and the metrics of the cell describe only its `ok` dishes among them, which may be few or none.
- How many of the 300 dishes an ended cell would have answered `ok` is not measured; the results show only that 16 of its first N records were not `ok`.
- A cell that ends before its 20th record is never checked by rule 3. Rule 6 pauses the run before a later cell when the ended cell has an `error`, `refusal` or `substituted` record; when the ended cell is the last one, the run ends without a pause, and these records show only in its counts per status.
- If the run is interrupted after the record that ends a cell is written and before rule 6 is checked on it, rule 6 is not checked for that cell, as a resumed run does not check it again; rule 4 has the same gap in amendment 1.

## Amendment 3: Qwen3.5-4B with a leading empty thinking block removed

Registered: 2026-12-03 (UTC). Approved by the owner: 2026-12-03 (UTC).

### What had been seen

The results of the four registered cells and of the two cells of amendment 1, and the report of amendment 1's trial, had been seen. `qwen3.5-4b-q4_k_m` ended under amendment 2 after 16 records, on the first 16 dishes of `eval/sample_ids.txt`, all `invalid` with reason `not_json`; its bar is not met (D022). After the run had ended, the form of its 16 run replies and 11 trial replies was checked, as D022 records: each is one text block that begins with `<think>`, two line feeds, `</think>` and two line feeds, followed by a fenced JSON object. With that block removed, all 16 run replies and all 11 trial replies pass the P2 rules. Their predicted totals were not kept, and when this amendment was written no kcal error of any reply of this model had been computed. So 16 of the 300 sample dishes already have replies of this model, under the settings of amendment 1, recorded and classified under the registered handling.

### Question

With the files, runtime, flags and request settings of amendment 1 and the response handling below, does Qwen3.5-4B meet the bar of amendment 1? One cell is added: `qwen3.5-4b-q4_k_m-a3`.

### The cell

`qwen3.5-4b-q4_k_m-a3` is `qwen3.5-4b-q4_k_m` of amendment 1 under a new cell id: the same two model files, checked by their SHA-256 before the first call; llama.cpp b12927 with the server flags of amendment 1 and the cell id as `--alias`; the request of amendment 1 with the cell id as `model` (prompt P2, `max_tokens` 600, `temperature` 0, `top_k` 1, a timeout of 600 seconds, one call at a time); the same 300 dishes and images, checked as amendment 1 says; the same metrics, bootstrap draws and bar, with M = 30 kcal, against `claude-sonnet-5-5` with P2. Its response handling differs from that of `qwen3.5-4b-q4_k_m` by the step below.

### Response handling

From this amendment on, the response handling of every cell but `qwen3.5-4b-q4_k_m` has one more step: the four registered cells, `gemma-4-e2b-it-q4_0` and this cell. It comes after the checks for an API error, another model, a refusal and the stop reason `max_tokens`, and before the text is stripped. The text blocks of the response are joined with no separator, as the protocol says. If the joined text begins, at its first character, with `<think>`, then zero or more whitespace characters, then `</think>`, that block and any of these whitespace characters directly after it are removed. Whitespace here means four characters: space (U+0020), tab (U+0009), line feed (U+000A) and carriage return (U+000D). The tags match only as written, in lower case. At most one block is removed. A text that does not begin this way, including one with any other character between the two tags, is left as it is. The rest then goes through the registered handling: it is stripped as the protocol says (the four characters above define only the step), one surrounding fence is accepted, and it must be one JSON object that passes the rules of its prompt. Nothing else in the reply is removed or repaired. A reply that holds only the block is `invalid` with reason `empty_text`. R is the number of a cell's records whose status was derived from their text and from which a block was removed.

### Change from the protocol and amendment 1

The protocol says: "A change to response handling after any call is an amendment that applies to all four cells, and the scores under the registered handling are published beside the scores under the amended handling." Calls have been made, so the step applies to the four registered cells, and to `gemma-4-e2b-it-q4_0`, which took the protocol's handling unchanged. It removes nothing from their records: none of their 1,511 records in `eval/raw` and `eval/trial` contains `<think>`. Their scores under the step therefore equal those under the registered handling, and the results section states this.

`qwen3.5-4b-q4_k_m` is a cell of amendment 1, not one of the protocol's four. It has ended under amendment 2, makes no further call and keeps the registered handling; its results under it stand beside this cell's. Under the step its 16 records would pass the P2 rules, K would fall from 16 to 0, and the cell would no longer have ended: it would resume at its 17th dish, against amendment 2 and on 16 replies whose form had been seen, or stay at 16 records, undecided under the bar; and the kcal errors of those 16 replies would be computed.

### Order, trial and run files

The cells of amendment 1 make no further call: `gemma-4-e2b-it-q4_0` has 300 records and `qwen3.5-4b-q4_k_m` has ended. This cell comes after them. After this amendment is on main and before this cell's first call on a sample dish, it runs its own trial as amendment 1 describes: the 10 trial dishes of amendment 1, then `dish_1556575327` a second time, 11 calls recorded in `eval/trial/qwen3.5-4b-q4_k_m-a3/p2/` and not scored; as in amendment 1, only the protocol's PNG check applies to their images. Its report and its stop are as amendment 1 states: if the mean seconds per call over its 11 calls, times 300, is above 43,200 seconds, or rule 5 stops it, no sample dish is called and the owner decides. The report also gives R. Then the run calls the sample dishes in the order of `eval/sample_ids.txt`, starting with the 16 dishes above, and records them in `eval/raw/qwen3.5-4b-q4_k_m-a3/p2/`. No record of another cell is reused.

The trial and the run of this cell each have their own run file, `eval/trial/run-local-amendment-3.json` and `eval/raw/run-local-amendment-3.json`, with what amendment 1 lists for this cell and the SHA-256 of the texts of amendments 1, 2 and 3. The run files of amendment 1 are not changed. The reproduction commands of amendment 1, with the code of this amendment, run this trial and this run.

### Stop rules and the end of the run

Rules 1 and 3 to 5 apply as amendments 1 and 2 state them, and this cell adds 0 USD. The early end of amendment 2 with rule 6 applies to this cell as to the cells of amendment 1: the cell ends once more than 15 of its records are not `ok`. No cell follows it, so rule 6 does not pause the run after it. The run of this amendment ends when the cell has 300 records or has ended under amendment 2, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date. The bar of this cell is applied once that run has ended.

### What is reported

The cells of amendment 1 keep their records, scores and outcomes; `qwen3.5-4b-q4_k_m` stays not met. In the section of `docs/evaluation-results.md` on the local cells, this cell is one more row of each table, after `qwen3.5-4b-q4_k_m`, with its differences from `claude-sonnet-5-5` with P2 and its bar. The section states its handling, its R, the date of its run, and that the step removed no block from the records of the four registered cells and of `gemma-4-e2b-it-q4_0`. Its records, its trial records and its run files are published, whatever the result is.

### What this amendment does not change

The protocol and amendments 1 and 2, except the response handling as stated above; the records and outcomes of their cells; the model files, the runtime and its flags, the request settings, the prompts, the images, the statuses, the metrics and the bootstrap draws, the bar with M = 30 kcal and its limit of 15 records not `ok`, the stop rules and the reproduction commands.

### Limits

- The step was chosen after the form of this model's replies had been seen. In amendment 1's trial, its two replies to `dish_1556575327` were equal byte for byte, so its replies in this cell to the first 16 sample dishes can repeat the recorded ones. If they do, whether they pass the P2 rules after the step was known before the run; their kcal errors were not.
- Whether the model or the runtime's chat template produces the empty block is not determined.
- A reply with text inside the block, or with any character before it, whitespace included, fails as registered.
- This is a second measurement of Qwen3.5-4B against the same bar, at 95% and with no correction for the added comparison.
- The limits of amendment 1 hold.

## Amendment 4: Qwen3.5-4B on the author's phone

Registered: 2026-12-03 (UTC). Approved by the owner: 2026-12-03 (UTC).

### What had been seen

The results of the four registered cells and of the cells of amendments 1 and 3, and the reports of the trials of amendments 1 and 3, had been seen. `qwen3.5-4b-q4_k_m-a3` met the bar of amendment 1 on the PC: 300 records, 1 not `ok`, D = 16.8 kcal with [L, U] = [6.0, 28.4] (D024). Its records and per-call rows (`eval/raw/`, `eval/trial/`, `eval/results/per_call_local.tsv`) are public, with the text and the predicted total of each reply.

The calls that the b12927 server made were then written as a C client in `App/LocalModel/`. On the PC, linked with the release's Linux libraries, the client at commit `1cfd40e` gave the 11 trial replies and the first 20 sample replies of `qwen3.5-4b-q4_k_m-a3` byte for byte, with the same prompt token ids, prompt batches, stop reasons and token counts, on 2026-12-03 (UTC). The same check showed where the empty thinking block of amendment 3 comes from (Response handling, below). The client was changed at commit `55767a0` (error reporting, three more checked returns, a switch to keep the model on the CPU); after the runner's calls below, at commit `2f9cbfd` on 2026-12-03 (UTC), the same check on the PC gave the same 31 replies byte for byte.

The client then ran on a hosted macOS runner, an M1 virtual machine with 3 cores and 7.0 GiB, in GitHub Actions runs 47171945888 and 47185098609 of `local-model-smoke.yml`, on trial dishes only. On the runner's CPU it answered 8 of the 13 calls asked; run 47171945888 was cancelled at its 60-minute limit during its 7th call. Of the 8 replies, 3 equal the PC records byte for byte and 5 differ, each first at one token (a capital letter or one number), with the same prompt token ids and batches as on the PC; the differing tokens were read. The two calls made in both runs gave the same reply in both, and both records of run 47185098609 are `ok`. These calls took 399.4 to 691.4 seconds each. The runner's GPU, a paravirtual Metal device, could not run the model: the client stopped while loading the image encoder (exit code 134) and answered none of its 11 calls.

The owner set the usability condition's limit of 60 seconds on 2026-12-03 (UTC), after the seconds per call of `qwen3.5-4b-q4_k_m-a3` on the PC (mean 21.6 s, median 21.1 s, 90th percentile 26.1 s) had been seen and before the runner's calls.

No call has been made on a phone, and no phone reply to any dish exists.

### Question

With the two model files of amendment 1 and the iOS build of llama.cpp b12927, every layer of the model on the phone's GPU, does Qwen3.5-4B meet the bar of amendment 1 on the author's iPhone 18 Pro, and does it meet the usability condition below? One cell is added: `qwen3.5-4b-q4_k_m-phone`.

### The cell

Model files: those of `qwen3.5-4b-q4_k_m` in amendment 1, from `ggml-org/Qwen3.5-4B-GGUF` at revision `8d43d974efc48399cb58957ad49c8b26bf5a109c`: `Qwen3.5-4B-Q4_K_M.gguf`, 3,032,091,584 bytes, SHA-256 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`; `mmproj-Qwen3.5-4B-BF16.gguf`, 675,569,120 bytes, SHA-256 `aebc8a348f0be53d0eb7efc28fd2a42aa224c800a6c83fc9d42d5b96c7fa47c0`. The measurement build downloads them from that revision on Hugging Face over Wi-Fi only. It checks the SHA-256 of both files after the download and before the first call after each load, and refuses other bytes.

Runtime: llama.cpp release b12927 (commit `76500211950d5337bc5750df4dd98e8584ed1384`), the device slice `ios-arm64` of the release asset `llama-b12927-xcframework.zip` (the zip: 75,578,562 bytes, SHA-256 `e69ba6feaadf505bf2e3227704c8ee1af2a68a0243adf1a4f98dfce7a2361b9d`, the release's digest). The slice's binary `llama.framework/llama` is 14,012,024 bytes with SHA-256 `163c8b71e01b414047ae436cc44e5fff7d11eb9f8b513893556e0c94eafe71b5`, as attempt 2 of run 47142877463 of `ios-build.yml` logged it on 2026-12-03 (UTC) for the release's slice and for the binary in its unsigned archive. The release builds Metal into this slice, with its shader source embedded and compiled on the device at run time. The app's iOS build (`.github/workflows/ios-build.yml`) checks the zip against its SHA-256 and fails when the llama binary in its unsigned archive differs from the release's device binary. Signing for the phone may add a code signature to that binary, so the identity rests on the unsigned archive: the workflow run that uploads the measurement build to TestFlight must pass this check, and the run file records that run's number and the SHA-256 of the llama binary in its unsigned archive, which must be the SHA-256 above.

Client: `App/LocalModel/Sources/LocalModel/local_model.c` and `App/LocalModel/Sources/LocalModel/include/local_model.h`, at commit `cb618dc` SHA-256 `ea7972b6af3c09afc324554d82ade2f4abb54c998335ba0e0d1927615b4abac0` and `fef2cf019d5d43932f61fb9b6432602fe857138dcab9c6e41f96e37d9f884ce1`. It makes the calls of the b12927 server under the flags of amendment 1, in the same order. Before the first call on the phone, the client files of the measurement build, compiled on the PC against the release's Linux libraries, must give the 11 trial replies and the first 20 sample replies of `qwen3.5-4b-q4_k_m-a3` byte for byte, with the same prompt token ids, prompt batches, stop reasons and token counts. Until they do, no call is made on the phone. The run file records the SHA-256 of the client files in the build.

Settings, as the client sets them. Each is the value the server ran with under amendment 1. The placement setting is the server's too; its effect differs, since the PC build had no GPU.

| Setting | Value |
| --- | --- |
| Context | 4,096 tokens, one sequence |
| Batches | `n_batch` 2,048, `n_ubatch` 512, one output per batch (`n_outputs_max` 1) |
| CPU threads | 4, for the work that runs on the CPU |
| Placement | every layer of the model (`n_gpu_layers` -1) and the image encoder on the GPU the build has: on the phone, its GPU through Metal. The PC build had no GPU, so the PC cells ran on the CPU. |
| Flash attention | auto; the value it resolves to is recorded |
| K and V cache | F16 |
| Model file | memory-mapped |
| Warmup | BOS and EOS decoded once at load, then the memory cleared |
| Prompt batches | as the server split them (`batch_pos_max` [-1, 4, 132] in `App/LocalModel/Fixtures/fixture.json`) |
| Decoding | the server's sampler chain for `temperature` 0 and `top_k` 1: greedy |
| Output | at most 600 tokens. An end token stops the reply with `end_turn`, also as the 600th token; 600 tokens without one stop it with `max_tokens`. |
| Each call | starts from an empty context |

After each load the build reads the client's log: 33 of 33 layers offloaded to the GPU and the image encoder on the Metal backend. If a load before the first call on a sample dish shows another placement, the build makes no further call and the cell stops as not run: its bar and its usability condition are not applied, and its trial records, its run file and the reason are published. If a later load shows another placement, the run goes on; the placement of every load is reported.

Chat prompt: P2 (`eval/prompts/p2.txt`, its text as the protocol sends it) in the chat template stored in the text model file, which the b12927 server applies when no template flag is set, rendered with thinking off and with mtmd's media marker `<__media__>` in place of the image. These are the bytes of `App/LocalModel/Fixtures/prompt.txt`, 476 bytes, SHA-256 `0c5745e41ad03e3923441624a3386099fb1c38ff5e5d6012fe33e089522eae81`, taken from the b12927 server. The build passes these bytes to the client and renders no template itself.

Image: the 640 x 480 PNG of each dish from the protocol's public bucket, as downloaded, not resized, decoded by mtmd on the phone as by the server. Qwen3.5-4B's 32-pixel grid gives 300 image tokens, and each call of `qwen3.5-4b-q4_k_m-a3` had 417 input tokens.

Device and build: the author's iPhone 18 Pro, with the measurement build of the app, built by `ios-build.yml` from a commit of main that holds this amendment, with the increased memory limit entitlement, installed through TestFlight. Each record holds the phone's model identifier and iOS version.

### Response handling

The reply text of a record is what the b12927 server would have returned for the same generated tokens: the end of the chat prompt from `<think>` on, which is `<think>`, two line feeds, `</think>` and two line feeds, followed by the generated text without the end token. The template ends the prompt with this block when thinking is off, and the server put that part of the prompt in front of the generated text. The model generated none of it: the server's log lists the block among the tokens fed before generation, the first generated token is three backticks, and each of the client's 31 replies, which hold only generated text, equals its record once the block is put in front.

The response handling of this cell is that of the protocol for P2 with one more step, the step of amendment 3, stated here in full with three changes of wording for this cell: "an error" for "an API error", since the cell makes no API call; "the rules of P2" for "the rules of its prompt"; and "the cell's" for "a cell's". It comes after the checks for an error, another model, a refusal and the stop reason `max_tokens`, and before the text is stripped. The text blocks of the response are joined with no separator, as the protocol says. If the joined text begins, at its first character, with `<think>`, then zero or more whitespace characters, then `</think>`, that block and any of these whitespace characters directly after it are removed. Whitespace here means four characters: space (U+0020), tab (U+0009), line feed (U+000A) and carriage return (U+000D). The tags match only as written, in lower case. At most one block is removed. A text that does not begin this way, including one with any other character between the two tags, is left as it is. The rest then goes through the registered handling: it is stripped as the protocol says (the four characters above define only the step), one surrounding fence is accepted, and it must be one JSON object that passes the rules of P2. Nothing else in the reply is removed or repaired. A reply that holds only the block is `invalid` with reason `empty_text`. R is the number of the cell's records whose status was derived from their text and from which a block was removed.

A call that the client reports as failed is recorded as `error` with the client's message and is not repeated, as the protocol says for an API error. The build writes the cell id as the `model` of every reply, so `substituted` cannot occur, and the client never reports `refusal`.

The scorer derives each status. During the run the build derives the status and reason of each record with the app's own reply handling, writes them into the record, and acts on them for amendment 2's early end and rule 3. The two must agree, and this is checked twice. Before the first call on the phone, the app's handling must give the scorer's status and reason for each of the 1,200 recorded P2 replies of `claude-haiku-5-5`, `claude-sonnet-5-5`, `gemma-4-e2b-it-q4_0` and `qwen3.5-4b-q4_k_m-a3`; until it does, no call is made on the phone. At the import, the status and reason in each record of the cell must equal those the scorer derives from the record; one difference is a failed check of the import (Records and scoring).

### Order, trial and interrupted calls

One call at a time. The model is loaded when Start is pressed and stays loaded while the app is in the foreground; each load time, shader compilation included, is recorded. Before the first trial call, the build downloads the 10 trial images and the 300 sample images and checks that the SHA-256 of each equals the `image_sha256` of the same dish in `eval/trial/qwen3.5-4b-q4_k_m-a3/p2/` (trial dishes) or in `eval/raw/claude-sonnet-5-5/p2/` (sample dishes). One mismatch or failed download refuses the start: no call is made and the owner decides.

Trial: the 10 trial dishes of amendment 1 in its order, then `dish_1556575327` a second time: 11 calls, recorded in `eval/trial/qwen3.5-4b-q4_k_m-phone/p2/` and not scored. After the 11th call the build writes the trial report into its run file, without showing it, and starts the run at once, unless the trial's stop under Stop rules fires. The trial changes no setting of this amendment; its statuses, its seconds, the number of replies equal to those of `qwen3.5-4b-q4_k_m-a3` and a difference between the two replies to `dish_1556575327` are reported and do not stop the run.

Run: the 300 dishes of `eval/sample_ids.txt`, in its order (the file is sorted), recorded in `eval/raw/qwen3.5-4b-q4_k_m-phone/p2/`. A dish with a record is never called again, and a dish without one is called when the run resumes, as the protocol says. No record of another cell is reused.

The cell has one trial and one run, on one installation of the measurement build on the author's phone. The build never deletes or replaces a record or its run file. Export is offered only after the run has ended, or after the cell has stopped as not run; that export holds every record of the trial and the run and the run file, and it is the only one imported, scored and published. If the build's records or run file are lost before that export, no further call is made, the cell has no scored result and the reason is published; a new run of this cell is a new amendment.

Interrupted calls: a call during which the app leaves the foreground, or during which the app's process ends, writes no record, whatever the client returned. Its dish then has no record, so the resumed run calls it again. The build keeps a marker for the call in flight: written afresh before each call, a repeated call included, with the dish, whether it is a trial or a run call, and the time; marked when the app leaves the foreground; and removed after the record is written. A call is counted once, when it is interrupted: when the app leaves the foreground during it, or, for a marker found at launch without that mark and without a record of its dish, as a process end in the foreground. A marker found at launch whose dish has a record, or whose call was already counted, is removed and not counted again. A process end in the foreground counts as a memory kill for the usability condition: the build does not separate the system's termination for memory from other ends of its process, so every such end counts. The run file lists each interrupted call with its kind (left the foreground, process end in the foreground), its dish, trial or run, and its time.

Changes from the protocol and amendment 1 for this cell: no server, no HTTP and no SDK, since the client runs inside the app; no retries and no request timeout, since a call uses no network; the trial images are checked against records; rules 4 and 5 are replaced (Stop rules); the records reach the PC in one export after the run has ended.

### The bar

The bar of amendment 1, unchanged, with N and K counted over this cell's records on sample dishes. D is the MAE of this cell minus the MAE of `claude-sonnet-5-5` with P2, each on its own `ok` dishes, and [L, U] is the 95% interval of D from the paired resamples of amendment 1 (`numpy.random.default_rng(20261123)`, 10,000 resamples of the 300 dishes in the order of `eval/sample_ids.txt`). M is 30 kcal. D, L and U are compared with M as computed, in 64-bit floats without rounding; the bounds are inclusive.

- Met: N is 300, K is at most 15, and U is at most M.
- Not met: K is above 15, whatever N is; or N is 300 and L is above M.
- Undecided: N is 300, K is at most 15, L is at most M and U is above M; or N is below 300 and K is at most 15 when the run ends.

The early end of amendment 2 applies to this cell: when a record makes K greater than 15, the cell ends at once and makes no further call, in this session or after a resumption. No cell follows it, so rule 6 does not apply. The run ends when the cell has 300 records or has ended under amendment 2, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date. The bar is applied once the run has ended.

### Usability condition

Beside the bar and not part of it, applied once the run has ended, over the run's records; trial records do not count. `elapsed_s` is the wall time of one call of the client (`lm_run`), measured by the build from the moment it passes the PNG bytes in memory to the moment the reply text returns, in seconds to three decimals; it is not the sum of the client's timings that `smoke.py` writes for the runner. Loading the model is not part of a call. The bounds are inclusive.

- Met: N is 300, at least 270 of the 300 records have `elapsed_s` at most 60.0 seconds, and no process end in the foreground happened during a call of the run.
- Not met: more than 30 records have `elapsed_s` above 60.0 seconds; or a process end in the foreground happened during a call of the run; or the run ended with N below 300 after a pause under rule 7 or after the trial's time check fired.
- Undecided: neither, with N below 300.

The app offers the model only if the cell meets both the bar and this condition. Whether it does is decided in `docs/DECISIONS.md` after the results have been seen.

### Stop rules

Rules 1 and 3 apply as amendments 1 and 2 state them, and this cell adds 0 USD. Rule 2 does not apply. Rules 4 and 5 are replaced for this cell by rules 7 and 8: rule 5 reads `/proc/meminfo`, which the phone does not have, and rule 4's limit was set for the PC. Rule 6 does not apply.

7. Time: once the first 20 sample dishes all have records, the mean `elapsed_s` of those 20 calls times 300 is compared with 18,000 seconds (300 calls of 60 seconds); above it, the run pauses. The rule is checked once, when the record that completes the 20 arrives; a resumed run does not check it again.
8. Memory: before each call the build reads `os_proc_available_memory`; below 1 GiB (1,073,741,824 bytes), the run stops without making that call.
9. Interruptions: the run pauses at the 4th interrupted call of the cell, trial and run together, and at each one after it, and at once after a process end in the foreground during a call.
10. Heat: before each call the build reads the thermal state. While it is critical, the build makes no call and reads it again every 60 seconds. Each wait is recorded with its length; a wait is not a stop or a pause.
11. Battery: before each call, if the phone is not charging and its battery is below 30%, the build makes no call until Start is pressed with the phone charging or at 30% or above. This is not a stop or a pause.

The first rule that fires decides. A stop or a pause writes a marker, as the protocol says; the build refuses Start while the marker exists, until the owner confirms on the screen that the run goes on, and the run file records each stop, pause, wait and confirmation with its time, its rule and the reading that fired it. The owner can end the run only after a stop or a pause under these rules. Until the run has ended, the screen shows only the progress count and, while a rule holds or stops the calls, that rule and the reading that fired it: no status, no count per status, no K and nothing from the replies. The counts per status and tokens at each stop or pause are reported on the PC after the run has ended. The screen's Pause button takes effect after the call in flight has written its record; it writes no marker, is not a pause under these rules and cannot end the run, and the calls go on when Start is pressed.

Trial: if the mean `elapsed_s` of the 11 trial calls times 300 is above 18,000 seconds, or rule 8 or 9 stops or pauses the trial, no sample dish is called and the owner decides.

### What is reported

For the cell, what the protocol and amendment 1 list, and R. Beside them, outside the bar: seconds per call over every record of the cell (mean, median and 90th percentile of `elapsed_s`, as amendment 1 computes them, and the number of records at most 60.0 seconds); the usability condition; the lowest `os_proc_available_memory` before a call and the highest `phys_footprint` after a call; the thermal states and the waits; the battery levels and whether the phone was charging; each load time; the interrupted calls by kind; the placement of every load and the flash attention and graph split lines of the client's log; the iOS versions; and the number of this cell's replies equal byte for byte, with the same stop reason and token counts, to the record of the same dish in `qwen3.5-4b-q4_k_m-a3`, which is not part of the bar. For a cell with N below 300, amendment 2's rules for what is reported apply.

The trial report, written by the build into its run file and completed on the PC after the import, holds counts per status, seconds per call (mean and largest), input and output tokens (mean and largest), memory, thermal states, battery, the load time, the placement lines, whether the two replies to `dish_1556575327` are equal byte for byte, and how many of the 11 replies equal the trial record of the same call in `qwen3.5-4b-q4_k_m-a3`. Nothing from the replies is read or shown.

### Records and scoring

Each call writes one JSON record in the form that `eval/plate_eval/smoke.py` writes for the client's calls on the runner. It holds the fields that `classify` and the scorer read in the records of `qwen3.5-4b-q4_k_m-a3`: `dish_id`, `model` (the cell id), `prompt_id` (`p2`), `prompt_sha256` (of `eval/prompts/p2.txt`), `error`, and `response` with `model`, `content` (one text block), `stop_reason` and `usage` (`input_tokens`, `output_tokens`). It also holds `image_sha256`, `image_width`, `image_height`, `started_utc`, `elapsed_s` as the usability condition defines it, the client's timings, and `request` empty, since the client takes the chat prompt and no API request exists. It adds the status and reason the build derived, the phone's model identifier and iOS version, the memory readings before and after the call, the thermal state, the battery level and whether the phone was charging.

The build exports the records, its run file and a manifest with the SHA-256 of every file as one zip, through the phone's share sheet. On the PC, an import command added with the code of this amendment checks every SHA-256 of the manifest; each record's `dish_id`, `model`, `prompt_id`, `prompt_sha256` and `image_sha256` against this amendment, and its status and reason against the scorer's; and, in the build's run file, the SHA-256 of both model files, of the release zip, of the llama binary in the unsigned archive of the workflow run that uploaded the build, and of the chat prompt bytes against this amendment, the SHA-256 of the client files against those that passed the check on the PC, and that the build carries the entitlement. It places the records unchanged in `eval/trial/qwen3.5-4b-q4_k_m-phone/p2/` and `eval/raw/qwen3.5-4b-q4_k_m-phone/p2/`, and writes `eval/trial/run-local-amendment-4.json` and `eval/raw/run-local-amendment-4.json`: the build's commit and run number, the SHA-256 of the release zip, of the llama binary in the unsigned archive, of `App/LocalModel/Fixtures/prompt.txt` and of the client files, whether the build carries the entitlement, the model files' SHA-256, the settings, the device fields, the stops, pauses and interrupted calls, and the SHA-256 of the protocol, `p2.txt`, `pool_ids.txt`, `sample_ids.txt` and the texts of amendments 1 to 4. A failed check refuses the import; no further call is made, and the export and the reason are published. The cell is registered in `eval/plate_eval/config.py` with price 0 per token and the step above, and `uv run --project eval python -m plate_eval score` scores it with the other cells.

### What is published

The records of the cell and of its trial, the per-call rows and result tables (`eval/results/`, `docs/evaluation-results.md`), the two run files and the manifest of the export, whatever the result is.

### What this amendment does not change

The protocol and amendments 1 to 3 for their cells: their records, scores and outcomes, the prompts, the images, the statuses, the metrics and the bootstrap draws, the bar with M = 30 kcal and its limit of 15 records not `ok`, and stop rules 1 to 6 as they apply to those cells.

### Limits

- One phone, one build, one run. Seconds, memory and heat depend on the phone's state, its iOS version, other apps and whether it is charging; they describe this run.
- The PC's CPU, the runner's CPU and the phone's GPU add numbers in different orders. On the runner's CPU, 5 of 8 replies differed from the PC's, each first at one token with the same input, and then went their own way; the logits were not recorded, so how close the two tokens were is not known. A reply that differs from the PC's can change its kcal. `qwen3.5-4b-q4_k_m-a3` had U = 28.4 kcal, 1.6 kcal below M, so differing replies can move this cell across the bar in either direction. Only this cell's records decide.
- The runner's GPU could not run the model, so the trial is the first time this study runs the model on a GPU. Whether each operation runs on the phone's GPU shows only in the client's log.
- The empty thinking block comes from the chat prompt, as Response handling states; this answers the statement of amendment 3 that its origin is not determined. The step removes that fixed part of the prompt from each reply.
- The client renders each generated token as plain text; the server rendered the template's own tags in their special form. None of the 311 replies of `qwen3.5-4b-q4_k_m-a3` has such a token after the block.
- The build does not separate the system's termination for memory from a crash; both count against the usability condition.
- The images are the dataset's PNGs, 640 x 480 with 300 image tokens. The app's own photos and image path are not measured here.
- This is the third measurement of Qwen3.5-4B against the same bar (`qwen3.5-4b-q4_k_m`, `qwen3.5-4b-q4_k_m-a3`, this cell), at 95% and with no correction for the added comparisons.
- None of the 31 calls checked on the PC reached 600 output tokens, so the client's handling of `max_tokens` rests on reading its code; the one `max_tokens` record of `qwen3.5-4b-q4_k_m-a3` is on a sample dish.
- The status and kcal error of every reply of `qwen3.5-4b-q4_k_m-a3` are public, so for each phone reply equal to the PC's they were known before the run; only the replies that differ bring new information to the bar.
- The limits of amendments 1 to 3 hold.

### Reproduction

On the phone: the measurement build, Start (the trial, then the run), and Export once the run has ended. On the PC, the import command added with the code of this amendment, then:

```
uv run --project eval python -m plate_eval score
```

## Amendment 5: Kimi K3.1 Pro on Moonshot AI's mainland platform

Registered: 2026-12-07 (UTC). The owner approved its spending cap of ¥23.31 from his balance on the platform and the platform's terms for the data sent.

### What had been seen

The results of the four registered cells and of the cells of amendments 1 and 3, the reports of the trials of amendments 1 and 3, and what amendment 4 lists as seen had been seen. No call was made under amendment 4: its measurement was stopped before it ran (D029). No reply of Kimi K3.1 Pro to a Nutrition5k image or to P2 had been produced or seen. One request without a key was sent from the owner's PC to the endpoint below at 2026-12-07T12:00:24Z and was answered with HTTP 401. This amendment changes nothing in the cells of the protocol and of amendments 1 to 4.

### Question

Does Kimi K3.1 Pro (Moonshot AI), called through the Messages-compatible endpoint of Moonshot AI's platform for mainland China, estimate the energy of a plate within the margin of amendment 1 of Claude Sonnet 5.5 (Anthropic) with P2? One cell is added, `kimi-k3.1-pro`: this model with P2 on the same 300 dishes, judged by the bar of amendment 1. If it meets the bar, the app could offer it as a second hosted model, for people in mainland China.

### The cell

The model is `kimi-k3.1-pro` on platform.kimi.com, Moonshot AI's platform for mainland China; the cell id is the model id. It always thinks: thinking cannot be turned off, and the reasoning effort is `low`, `high` or `max` (default `max`); the model's guide advises `low` when the thinking is too long (https://platform.kimi.com/docs/guide/kimi-k3-1-pro-quickstart.md, read 2026-12-07). Its replies hold thinking blocks before the text block, and `output_tokens` in the usage of a reply includes the thinking tokens, which `output_tokens_details.thinking_tokens` reports (https://platform.kimi.com/docs/api/messages.md, read 2026-12-07). The key used is one of a project on the platform with a daily spending budget of ¥23; the platform refuses the project's requests once its budget is reached, up to about 10 minutes late (https://platform.kimi.com/docs/guide/account-and-payments.md, read 2026-12-07).

### Request

Each call goes through the SDK of the registered run, `anthropic` 2.12.0 with `max_retries=0`, to `POST https://api.moonshot.cn/anthropic/v1/messages`, the platform's endpoint for Anthropic Messages requests, with the key as a bearer token in the `Authorization` header, as the Messages page states. The SDK is given the key as `auth_token`, so no Anthropic key from the environment is sent. The request is `model` `kimi-k3.1-pro`, `max_tokens` 4,000, `output_config` `{"effort": "low"}` (the field and values that the Messages page names), and one user message: the image block, then the prompt text, as the protocol sends them. The prompt is P2 (`eval/prompts/p2.txt`, SHA-256 `ee8c04c67631bf377987f2821833d3f270523707010f804be3eba4216b9f2288`). No system prompt, no tools, no output format, no `cache_control` and no `temperature`: the model's guide lists temperature 1.0 and top_p 0.95 as fixed values and advises not to send them.

Reasons. `max_tokens` bounds the tokens generated and `output_tokens` includes the thinking tokens (Messages page), so thinking counts against it, and the protocol's 600 was set for replies without thinking; 4,000 leaves room for thinking at the lowest effort, whose length is not known before the trial. Effort `low` keeps the thinking, which is billed as output, as short as the model allows.

The timeout is the protocol's 120 seconds, and retries follow the protocol: only HTTP 429 and 5xx, at most 5 retries, waiting 2, 4, 8, 16 and 32 seconds, or the value of `retry-after` capped at 60 seconds. Any other failure (connection error, timeout, other 4xx) is recorded as `error` and is not repeated, except the refusals of rule 13, which are not recorded. `elapsed_s` is the wall time of a call, retries and waits included, recorded for every call, as amendment 1 says.

Calls run one at a time, and each starts at least 21 seconds after the start of the one before. Across invocations this holds as well: the first call of an invocation waits until 22 seconds after the latest `started_utc` of the cell's trial and run records, since `started_utc` is cut to whole seconds. The platform's lowest tier allows 1 request at a time, 3 requests a minute, 500,000 tokens a minute and 1,500,000 tokens a day (https://platform.kimi.com/docs/pricing/limits, read 2026-12-07); 21 seconds is one second above the 20 that 3 a minute allow. A retry waits as the protocol says.

### Images

The 640 x 480 PNG of each dish, as downloaded, sent as the protocol says. Before the first call of the trial, the 10 trial images are downloaded and the SHA-256 of each must equal the `image_sha256` of the same dish in `eval/trial/qwen3.5-4b-q4_k_m-a3/p2/`; before the first call of the run, the 300 sample images are downloaded and checked against `eval/raw/claude-sonnet-5-5/p2/`, as amendment 1 says. One mismatch or failed download refuses the start (exit code 2, no call made) and the owner decides.

### Response handling

As the protocol says for P2, with the step of amendment 3, which applies to every cell but `qwen3.5-4b-q4_k_m`. The protocol joins the text blocks of a response, so thinking blocks are never part of the parsed text; they stay in the record as received. A reply with no text block is `invalid` with reason `empty_text`. A reply with stop reason `max_tokens` is `invalid`, whatever its text. A reply with stop reason `refusal` is `refusal`. The `model` of the response, without a date suffix, is compared with `kimi-k3.1-pro`, as the protocol says.

### Cost

Prices of `kimi-k3.1-pro`, in CNY per million tokens, from the table in the source of https://platform.kimi.com/docs/pricing/chat, read 2026-12-07T12:18:39Z: input ¥13.00, output ¥68.00, cache hit ¥1.30, cache write with a 5-minute lifetime ¥13.00 and with a 1-hour lifetime ¥26.00. The platform caches a repeated request prefix by itself; a request without `cache_control` writes with the 5-minute lifetime. In the usage of a reply, `input_tokens` excludes the tokens read from the cache (`cache_read_input_tokens`) and those written to it (`cache_creation_input_tokens`, split by lifetime in `cache_creation`).

The cost of a record, in CNY: (`input_tokens` + 5-minute cache writes) x 13.00 + 1-hour cache writes x 26.00 + `cache_read_input_tokens` x 1.30 + `output_tokens` x 68.00, over 1,000,000. The 5-minute writes are `cache_creation_input_tokens` minus the 1-hour writes. The request sends no `cache_control`, so a 1-hour write is not expected; if one is reported, it is costed at its price. A missing field counts 0, and so do the 5-minute writes if the 1-hour writes exceed all writes. A record without a response costs 0, as the protocol says, except a call that ended without an HTTP status (a timeout or a lost connection): the platform may have generated and billed its reply, so it counts as the largest call assumed below, ¥0.311. Costs are summed in CNY, and no exchange rate enters a rule. For comparison only, 6.6686 CNY per USD, from the rates of the Australian dollar in table F11.1 of the Reserve Bank of Australia on 7 December 2026 (4.3866 CNY and 0.6578 USD). Thinking tokens are recorded in the usage of each reply and reported.

### Expected cost

At Claude Sonnet 5.5's mean P2 tokens per call (566 input and 121 output: 169,800 and 36,295 over 300 calls), a call costs ¥0.0156 before thinking, about what a Sonnet call costs (0.00234 USD, ¥0.0156 at the rate above). Kimi's tokens of the same image and prompt are not known: the platform gives no formula for the tokens of an image, only that a higher resolution uses more (https://platform.kimi.com/docs/guide/use-kimi-vision-model.md, read 2026-12-07). The trial and the run make at most 311 recorded calls: ¥4.85 (0.73 USD) without thinking, ¥15.4 (2.31 USD) at 500 thinking tokens per call, ¥26.0 at 1,000, which the trial check stops first. Rule 12 stops the run after the record that brings the cost above ¥23.00 (3.45 USD), and calls run one at a time, so no call is in flight then. Assuming a largest call of 3,000 input and 4,000 output tokens (¥0.31), at which a call without an HTTP status is counted, the most this amendment can spend is ¥23.31 (3.50 USD).

### Order, trial and resumption

After this amendment is on main and before the first call on a sample dish, the trial: the 10 trial dishes of amendment 1, in its order (`dish_1556575327` to `dish_1558031302`), then `dish_1556575327` a second time, 11 calls recorded in `eval/trial/kimi-k3.1-pro/p2/` and not scored. The trial report holds counts per status, the cost in CNY (the sum, the number of calls counted at ¥0.311, and the mean and largest per call with a reply), input tokens (every input token of a call, with the parts read from and written to the cache), output and thinking tokens (mean and largest), seconds per call (mean and largest), the projection below, and whether the two replies to `dish_1556575327` have equal content blocks. Nothing from the replies is read or shown.

Trial check: let C be the summed cost of the 11 trial records and m their mean cost per call that may have been billed: with a reply, or ended without an HTTP status. If C + 300 x m is above ¥23.00, or no trial call returned a reply, the trial ends with a pause (exit code 3) and its marker, and no sample dish is called until the owner decides. The check fires above a mean of about ¥0.0740 per call, about 860 thinking tokens at Sonnet's token counts. The trial changes no setting of this amendment, and apart from this check its statuses decide nothing about the run.

Then the run: the 300 dishes of `eval/sample_ids.txt` in its order (the file is sorted), recorded in `eval/raw/kimi-k3.1-pro/p2/`. Resumption as the protocol says: a dish with a record is never called again, and a dish without one is called when the run resumes. No record of another cell is reused. An invocation can be told to end between two calls when a named file appears, so that a long run can be ended without a stop; that end is not a stop or a pause, writes no marker and returns exit code 4, and the next invocation resumes.

### Stop rules

12. Cost: the summed cost of the records of this amendment, trial and run, in CNY as above. When a record brings it above ¥23.00, the run stops (exit code 2). The rule is also checked before the first call of each invocation, on the records already written.

13. Refusal by the platform: a call whose error has HTTP status 401, 403 or 429, the last after the retries above, was refused for the key, the account or its limits (balance, budget, rate or load), not for the dish (https://platform.kimi.com/docs/api/errors.md, read 2026-12-07). Its record is not written and the run stops (exit code 2); the dish is called when the run resumes, so such a refusal never counts in K or in rule 3.

Rule 12 takes the place of rule 1 for this cell, whose cost is in CNY; rule 1's sum in USD does not include this cell. Rule 2 does not apply: its thresholds, 804 and 1,269 tokens per call, were set for replies without thinking; the trial check and rule 12 bound the cost instead. Rule 3 holds as the protocol and amendment 2 state it, and so does the early end of amendment 2: when a record makes K greater than 15, the cell ends at once and makes no further call, in this invocation or after a resumption. No cell follows, so rule 6 does not apply. Rules 4, 5 and 7 to 11 were set for the local and phone cells and do not apply. With 11 calls, neither rule 3, which needs 20 completed calls, nor the early end can fire in the trial.

Rule 13 is checked on each call before its record is written. On each record, rule 12 is checked first, then rule 3, as the protocol orders rules 1 and 3. A stop or a pause writes the marker file as the protocol says, with the cost in CNY, and the run continues only after the owner decides. Its report holds counts per status, tokens and cost; nothing from the replies.

### The bar

The bar of amendment 1, unchanged, with N and K counted over this cell's records on sample dishes. D is the MAE of this cell minus the MAE of `claude-sonnet-5-5` with P2, each on its own `ok` dishes, and [L, U] is the 95% interval of D from the paired resamples of amendment 1 (`numpy.random.default_rng(20261123)`, 10,000 resamples of the 300 dishes in the order of `eval/sample_ids.txt`). M is 30 kcal. D, L and U are compared with M as computed, in 64-bit floats without rounding; the bounds are inclusive.

- Met: N is 300, K is at most 15, and U is at most M.
- Not met: K is above 15, whatever N is; or N is 300 and L is above M.
- Undecided: N is 300, K is at most 15, L is at most M and U is above M; or N is below 300 and K is at most 15 when the run ends.

The run ends when the cell has 300 records or has ended under amendment 2, or when the owner, after a stop or a pause, decides not to continue; that decision is recorded with its date. The bar is applied once the run has ended. If the cell meets the bar, whether the app offers the model is decided in `docs/DECISIONS.md` after the results have been seen. If it does not meet the bar, or the bar is undecided, the app does not offer it.

### What is reported

For the cell, what the protocol and amendment 1 list, except the server's memory, its differences from `claude-sonnet-5-5` with P2 on its own `ok` dishes and on the dishes `ok` in both, and its bar. Beside them, outside the bar: seconds per call (mean, median and 90th percentile of `elapsed_s`, as amendment 1 computes them), the share of records with `elapsed_s` at most 120 seconds, thinking tokens per reply (mean, median and 90th percentile, the same way), and the cost per call in CNY (mean) as rule 12 counts it, with the number of calls counted at ¥0.311 and the total cost of the trial and of the run. The input tokens of this cell are every input token of a call, `input_tokens` plus the tokens read from and written to the cache, since the platform caches a repeated prefix by itself; the two cache parts are reported beside them. For a cell with N below 300, amendment 2's rules for what is reported apply. The scoring of the cell is added to `score` before its results are written.

### Run files

The trial and the run each have a run file, `eval/trial/run-kimi.json` and `eval/raw/run-kimi.json`, written before the first call: the SDK version, the base URL, the request settings, the timeout, the interval between call starts, the prices with the time they were read, the limit of rule 12, and the SHA-256 of the protocol, `p2.txt`, `pool_ids.txt`, `sample_ids.txt` and the texts of amendments 1, 2, 3 and 5. A restart whose run file differs in any of these but the date refuses to start.

### What this amendment does not change

The protocol and amendments 1 to 4 for their cells: their records, scores and outcomes, the prompts, the images, the statuses, the metrics and the bootstrap draws, the bar with M = 30 kcal and its limit of 15 records not `ok`, and stop rules 1 to 11 as they apply to those cells. This cell's cost is computed apart from the protocol's cost in USD, whose function and prices are unchanged. Before the first call of the trial and of the run, the runner computes each published cell's counts per status, reasons, input and output tokens and cost in USD again from its records, with the scorer's code, and compares them with `eval/results/cells.tsv` (SHA-256 `61a0854df7ce778590d85802d3e5db8347a1c4fa44dd806c24edeb5ba8cb6ad3`) and `eval/results/cells_local.tsv` (SHA-256 `ef58b3cbf1fe85e8a66dd4ca388c9ea02351c59badb05cf8619fc8e9f3c2a33f`), the tables as they are when this amendment is registered; a table with another SHA-256, or one difference, refuses the start.

### Limits

- One reply per dish, sampled at the model's fixed temperature of 1.0, and thinking at effort `low` only; other efforts are not measured.
- Calls go from the owner's PC in Australia to the platform for mainland China, whose troubleshooting page recommends its international platform, platform.kimi.ai, outside mainland China (https://platform.kimi.com/docs/guide/troubleshooting.md, read 2026-12-07). The seconds per call describe this route, not a user in mainland China.
- The images are the dataset's 640 x 480 PNGs. The app sends JPEGs with a 1024 px long side, which may use more tokens, so the app's cost per call and its accuracy may differ.
- Nutrition5k has been public since 2021 and may be in the training data of any model measured here.
- This is one more comparison against the same bar, at 95% and with no correction for the added comparisons.
- The limits of the protocol hold.

### What is published

The records of the cell and of its trial (`eval/raw/kimi-k3.1-pro/p2/`, `eval/trial/kimi-k3.1-pro/p2/`), each with its thinking blocks as received, the two run files, the per-call rows and the result tables (`eval/results/`, `docs/evaluation-results.md`), whatever the result is.

### Reproduction

```
uv run --project eval python -m plate_eval run-kimi --trial --key-file <file>
uv run --project eval python -m plate_eval run-kimi --key-file <file>
uv run --project eval python -m plate_eval score
```

`run-kimi` needs a key of the mainland platform in a file outside the repository. It is added with the code of this amendment.

## Amendment 6: large meals, prompt P3 and a linear de-compression of the total

Registered: 2026-12-17 (UTC). The owner approved its cap of 3.50 USD on 2026-12-17.

### What had been seen

The results of the four registered cells and of the cells of amendments 1, 3 and 5 had been seen, with the per-call table `eval/results/per_call.tsv`. On the 295 valid calls of `claude-sonnet-5-5` with P2, an ordinary least squares fit of the predicted on the reference total gives predicted = 81.3 + 0.703 x reference (kcal): the model pulls totals toward the middle. Its signed mean error is +2.6 kcal over all valid calls, but it depends on the size of the dish. On the 250 valid dishes under 450 kcal the mean error is +27.3 kcal and the mean relative bias +23.2% (over those of at least 50 kcal). On the 26 from 450 to under 600 kcal they are -67.1 kcal and -13.0%, and 19 of the 26 are under-estimated. On the 19 of 600 kcal and more they are -226.9 kcal and -28.1%, and 17 of the 19 are under-estimated. The owner finds the app's totals of his own meals too low, and his meals are mostly of the large kind. While this amendment was written, after its guard margin of 15 kcal had been set, the de-compression below was computed for P2 on the committed records: cross-fitted on the sample, its MAE is 104.3 kcal, 12.0 kcal above P2's 92.3 kcal, and on the 45 valid sample dishes of at least 450 kcal its mean relative bias is -4.1%, against -19.4% for P2. The pool and L300 below were built from the dataset's public files without a model call. No reply to P3 and no reply to an image of the pool below had been produced.

### Question

On dishes of at least 450 kcal, does a prompt without "from a cafeteria" and with two sentences on portions and added fats (P3), or a linear de-compression of the total (dc), or both, reduce the under-estimate of Claude Sonnet 5.5 with P2, with an MAE on the sample at most 15 kcal above P2's and an MAE on L300 not above P2's? Four variants are compared on a new sample of large dishes, L300: P2, P2 with dc (P2+dc), P3 and P3 with dc (P3+dc). The decision below says which variant, if any, is adopted. Its use in the app is a later task with its own entry in `docs/DECISIONS.md`.

### L300

Pool: the dishes of `dish_ids/splits/depth_train_ids.txt` and `dish_ids/splits/depth_test_ids.txt` that have a total energy (`total_calories`, read from the two metadata files as the protocol reads them) of at least 450 kcal, are not in `eval/sample_ids.txt`, and have an overhead image `imagery/realsense_overhead/<dish_id>/rgb.png` that answers a HEAD request with status 200 and downloads as a PNG. `depth_train_ids.txt` is pinned by SHA-256 `d9702b71ade32b012fcb272f1f58b1d19178acd4536eccc651857760eab4bc30`; the other three reference files keep the protocol's SHA-256. The pool builder checks all four files and refuses other bytes; the scorer reads only the two metadata files and refuses other bytes of them.

Built on 2026-12-17 at 05:51 UTC with `python -m plate_eval build-large-pool`: the two splits list 3,265 dishes (2,758 and 507, none in both), each with a total energy. 552 have at least 450 kcal and 47 of them are in the sample. All 505 others are in the pool, and `eval/large_pool_excluded.tsv` has only its header. 470 come from the train split and 35 from the test split, and all have their total energy in the Cafe 1 file. Each image was downloaded: all 505 are PNG, 640 x 480, and their SHA-256 are in `eval/large_pool_images.tsv` (SHA-256 `752dfc84e756489c680593fa738b7b3e41f5f43f5567a6abe2fb36f996834cf4`). `eval/large_pool_ids.txt` lists the pool (SHA-256 `c7e0ce53bdc966015b4b199e2f99d93d01c4a6a581d5c440805513196014b4e2`). Total energy in the pool: 450.2 to 3,943.3 kcal, median 560.3 kcal.

L300: 300 dishes drawn without replacement with `random.Random(20261217).sample(sorted_pool, 300)`, the protocol's draw with its own seed, sorted as strings in `eval/large_sample_ids.txt` (SHA-256 `4d2012fc800dcc5f3802b6da24e276fd467a6506328cbb133f1764e76825c623`). `python -m plate_eval sample-large --check` redraws and compares. L300 holds 274 dishes of the train split and 26 of the test split. Their total energy runs from 450.2 to 1,324.1 kcal, with quartiles 499.8, 561.1 and 670.7 kcal (`statistics.quantiles`, inclusive method) and mean 616.3 kcal; 123 have at least 600 kcal.

### Prompt P3

`eval/prompts/p3.txt` (SHA-256 `70d59181a40625a61891537109f53f9d7331cab8f9b0361dfae08bec1a9eb006`): P2 without "from a cafeteria", with one line of two sentences added after its second line, the same JSON shape and the same limit of 20 items.

```
This is an overhead photo of one plate of food.
List every visible food on the plate, at most 20 items. For each item, estimate its weight in grams and its food energy in kilocalories (kcal).
Judge each portion's size from the plate, bowl and cutlery. Count cooking oil, butter, sauces, dressings and added sugar in each item's kcal.
Reply with only one JSON object in exactly this shape, and nothing else:
{"items": [{"name": "<food name>", "grams": <number>, "kcal": <number>}]}
Use an empty list if no food is visible.
```

Its stripped text has 521 characters, 125 more than P2's 396, which is 42 tokens at the protocol's 3 characters per token. Reasons: "from a cafeteria" describes the dataset, not the app's photos, and may suggest small cafeteria portions; the two sentences name the cues of a portion's size in an overhead photo and the energy a photo hides.

### dc

For one prompt, a and b are the intercept and slope of the ordinary least squares fit of the predicted on the reference total over that prompt's valid calls on the sample, in 64-bit floats. The crossing is a / (1 - b). A predicted total T stays T when T is at most the crossing and becomes (T - a) / b when T is above it. dc is the identity when b is at least 1, b is at most 0, a is at most 0, or the fit is undefined (fewer than two valid dishes with different references). It is continuous and increasing, and raises only totals above the crossing. With P2's fit (a = 81.2664, b = 0.702856) the crossing is 273.49 kcal, and totals of 450, 600 and 800 kcal become 524.62, 738.04 and 1,022.59 kcal. In the app each item's kcal would be multiplied by dc(T) / T, with its grams unchanged, so that the items add up to dc(T).

On L300 a dc variant uses the fit on all valid calls of its prompt on the sample. On the sample, which the fit has seen, it is cross-fitted: the 300 dishes in the order of `eval/sample_ids.txt` go into 10 folds by `numpy.random.default_rng(20261219).permutation(300) % 10`, 30 dishes each, and each dish's total is corrected by the fit on the valid calls of the other nine folds, so no fit corrects its own dish.

### Cells

All with `claude-sonnet-5-5` and the protocol's request. Three new cells, in run order:

- B: P2 on L300.
- C: P3 on L300.
- A: P3 on the sample.

P2 on the sample is the protocol's cell: its 300 records are reused and no dish of it is called again. B and C come first because the primary comparison is on L300: if the cap stops the run, they are the cells done.

### Request

As the protocol says for `claude-sonnet-5-5`, which is also what the app sends: `anthropic` 2.12.0 with `max_retries=0`, `POST https://api.anthropic.com/v1/messages`, `max_tokens` 600, `thinking` `{"type": "between_tools"}`, and one user message with the image block, then the prompt text. No system prompt, no tools, no `temperature`, no `output_config` and no fallbacks. The key is read from the environment variable `ANTHROPIC_API_KEY` and given to the SDK together with the base URL, so a base URL or another credential in the environment is not used; the run refuses to start if the key is empty or if `ANTHROPIC_CUSTOM_HEADERS` is set, which the SDK would send. The timeout is the protocol's 120 seconds, and retries follow the protocol. Up to 4 calls run at a time inside a cell, as the protocol says; the trial runs one call at a time.

### Images

The 640 x 480 PNG of each dish as downloaded, sent as the protocol says. Before the first call of the trial, its 10 images are downloaded and each must have the SHA-256 in `eval/large_pool_images.tsv`. Before the first call of the run, the 300 sample images must have the `image_sha256` of the same dish in `eval/raw/claude-sonnet-5-5/p2/`, as amendment 1 says, and the 300 images of L300 the SHA-256 in `eval/large_pool_images.tsv`. One mismatch or failed download refuses the start (exit code 2, no call made), and the owner decides.

### Response handling

As the protocol says for P2, with the step of amendment 3, which applies to every cell but `qwen3.5-4b-q4_k_m`. A reply to P3 has P2's shape and is judged by P2's rules. The statuses and the comparison of the response's `model` with `claude-sonnet-5-5` are the protocol's.

### Metrics

For each variant on each set, the protocol's definitions over the valid calls: mean relative bias (mean of error / reference, the primary metric), MAE, median relative error (median of error / reference), the share under-estimated (error below 0), the share within 20% and the share within 30%. The relative metrics use the dishes with a reference of at least 50 kcal, which is every dish of L300. A valid call is a call whose record has the protocol's status `ok` (parsed and valid); a call with any other status, `invalid`, `error`, `refusal` or `substituted`, is not valid, and as in the protocol only valid calls enter the metrics and the fit of dc. A dc variant has the statuses of its prompt's records and the corrected totals.

Intervals are 95% percentile intervals from paired resamples, taken as the protocol takes them. On the sample, the protocol's draws (`numpy.random.default_rng(20261123)`, 10,000 resamples of 300). On L300, `rng.integers(0, 300, size=(10000, 300))` with `rng = numpy.random.default_rng(20261218)`, over the dishes in the order of `eval/large_sample_ids.txt`. Row r of the draws of L300 goes with row r of the draws of the sample: for a dc variant on L300, row r fits dc again on the sample's row r and corrects the totals of L300's row r, so its interval carries the uncertainty of the fit. On the sample, a dc variant's resamples take its cross-fitted totals. Differences from P2 are computed per resample on the same draws, and the interval of a difference that includes 0 is reported as "not distinguished". A paired difference follows the first part of the protocol's rule, that differences use each cell's own `ok` dishes: each variant's value uses its own valid calls, so a dish valid for one prompt and not the other counts only in the value of the variant whose call is valid. The protocol's second table, on the dishes valid in both cells, is not produced for this amendment; the guard allows at most 15 calls per cell that are not valid, and the decision uses each cell's own valid calls. An interval excludes 0 when both its endpoints are strictly on the same side of 0; an endpoint equal to 0 counts as including 0.

### The guard

A variant other than P2 passes the guard when all of these hold:

- the cells it needs have 300 records each: B (P2 on L300) for every variant, and also A (P3 on the sample) and C (P3 on L300) for P3 and P3+dc;
- its MAE on the sample, cross-fitted for a dc variant, is at most 15 kcal above P2's MAE on the sample;
- its MAE on L300, over the corrected totals for a dc variant, is not above P2's MAE on L300, compared as computed. Reason: a variant can cut the mean bias while making each meal's error larger, and the user sees each meal's error; dividing by b, about 0.70, scales a dc variant's errors above the crossing by about 1.42;
- at most 15 of the 300 calls of its prompt on the sample are not valid (a failure share of at most 5%), and at most 15 of the 300 on L300.

### The decision

A variant qualifies when it passes the guard, the 95% interval of its mean relative bias on L300 minus P2's excludes 0, and its absolute mean relative bias on L300 is smaller than P2's. Among the qualifying variants, the one with the smallest absolute mean relative bias on L300 is adopted, unless a simpler qualifying variant is within 3 percentage points of it: then the first such variant in the order P3, P2+dc, P3+dc is adopted. A variant earlier in that order counts as simpler, and within 3 percentage points means that the two absolute mean relative biases differ by at most 0.03. If no variant qualifies, P2 stays. Values are compared as computed, in 64-bit floats without rounding; the bounds of 15 kcal, 15 calls and 3 percentage points are inclusive.

The run ends when the three cells A, B and C have 300 records each, or when the owner, after a stop or a pause, decides not to continue. That decision is recorded as `eval/raw/amendment-6-ended.txt`, which holds its UTC date as YYYY-MM-DD; the file is not among the files the run file hashes, so writing it changes no hash. If no decision to continue is recorded within 7 days of a stop or a pause, the run ends 7 days after it, and the file is written with that date. The decision is applied once the run has ended: the scorer treats the run as ended when A, B and C have 300 records each or the file exists. While a cell has fewer than 300 records and the file does not exist, the scorer reports the decision as pending; if the run ends with a cell short, the variants that need that cell fail the guard. The outcome is added to `docs/DECISIONS.md` as a dated update line. Adopting a variant in the app is a later task with its own decision.

### Cost

Prices of `claude-sonnet-5-5`, per million tokens: 2 USD input and 10 USD output, as the protocol read them on 2026-11-22 and as `Sources/Cost/Pricing.swift` has them. Just before the start of the trial and of the run, the price page (https://platform.claude.com/docs/en/about-claude/pricing) is read again, and the time of that reading in UTC and the two prices it shows are passed to the runner. The runner records them in the run file and refuses to start if the prices are not 2 and 10 or the reading is more than 24 hours old or later than the start; the owner then decides.

The cost of a record is the protocol's, from `usage` at these prices. A record without a response costs 0, except a call that ended without an HTTP status (a timeout or a lost connection), which may have been billed: it counts as 1,000 input and 600 output tokens, 0.0080 USD.

### Expected cost

From the committed records of P2 on the sample: 300 calls with 169,800 input and 36,295 output tokens, 0.7026 USD; 566 input tokens per call, 121 output tokens on average, and 142.7 on its 47 dishes of at least 450 kcal. P3 adds 42 input tokens (608 per call). At 143 output tokens on L300 and 121 on the sample:

| Calls | Input and output tokens per call | USD per call | USD |
| --- | --- | --- | --- |
| Trial, 11 x P3 | 608 and 143 | 0.002646 | 0.0291 |
| B, 300 x P2 | 566 and 143 | 0.002562 | 0.7686 |
| C, 300 x P3 | 608 and 143 | 0.002646 | 0.7938 |
| A, 300 x P3 | 608 and 121 | 0.002426 | 0.7278 |
| Total, 911 calls | | | 2.3193 |

If every call used 1,000 input and 600 output tokens, the 911 calls would cost 7.2880 USD; rule 14 stops the run before 3.50 USD. The key's workspace has the monthly spend limit of 5 USD that the protocol states, which this amendment's spending and any other use of the key in the same month share.

### Order, trial and resumption

After this amendment is on main and before the first call of the run, the trial: P3 on the first 10 dishes of the pool in sorted order that are not in L300 (`dish_1558114609`, `dish_1558115364`, `dish_1558116001`, `dish_1558116298`, `dish_1558372771`, `dish_1558375886`, `dish_1558379712`, `dish_1558379876`, `dish_1558636582`, `dish_1558640008`), then `dish_1558114609` a second time: 11 calls, one at a time, recorded in `eval/trial/amendment-6/large/p3/` and not scored. Its dishes are large like L300's and are in no scored cell. The trial report holds counts per status, the cost, input and output tokens and seconds per call (mean and largest), the trial check, and whether the two replies to `dish_1558114609` have equal content blocks. Nothing from the replies is read or shown.

Trial check: let C be the summed cost of the 11 trial records and m their mean cost per call that may have been billed: with a reply, or ended without an HTTP status. If C + 900 x m is above 3.50 USD, or no trial call returned a reply, the trial ends with a pause (exit code 3) and its marker, and no dish of the run is called until the owner decides. The check fires above a mean of about 0.00384 USD per call, about 263 output tokens at 608 input tokens. The trial changes no setting of this amendment.

Then the run: the cells B, C and A in this order, each over its dishes in sorted order, recorded in `eval/raw/amendment-6/large/p2/`, `eval/raw/amendment-6/large/p3/` and `eval/raw/amendment-6/original/p3/`. These folders lie apart from the protocol's model folders, whose `claude-sonnet-5-5/p2/` the app's tests read as exactly the protocol's 300 records. A cell is finished before the next starts. Resumption as the protocol says: a dish with a record is never called again, and a dish without one is called when the run resumes. No record of another cell is reused, except the protocol's P2 records on the sample as the cells above say.

### Stop rules

14. Cost: the summed cost of the records of this amendment, trial and run, in USD as above. Before each call, its worst case is reserved: 600 output tokens and 1,000 input tokens, or the most input tokens a record of this amendment has had if that is more, 0.0080 USD at 1,000. A call does not start when the cost, plus the worst cases reserved for the calls in flight, plus its own could be above 3.50 USD; the run then stops (exit code 2) once the calls in flight are recorded. The rule is also checked on the records before the first call of each invocation, and after each record: a cost above 3.50 USD stops the run. A call of this request uses about 608 input tokens, so the records of this amendment cost at most 3.50 USD; a crash after a reply and before its record is written can add up to one call per worker in flight, about 0.03 USD in all.

15. Refusal of the key: a call whose error has HTTP status 400, 401, 402, 403 or 429, the last after the protocol's retries, is treated as a refusal for the key, its permissions, its billing or its rate and spend limits, not for the dish. Its record is not written and the run stops (exit code 2); the dish is called when the run resumes, so such a refusal never counts in rule 3 or in the guard. Reason: a workspace's spend limit returns 400, and a usage tier's cap and rate limits return 429 (https://platform.claude.com/docs/en/api/errors, read 2026-12-17); the workspace's monthly limit, which the app's own calls with the same key may share, would end the run with replies that say nothing about the model. A 400 caused by one dish also stops the run without a record, and the owner decides; a 400 from the request's format would show in the trial first.

Rule 14 takes the place of rule 1 for these cells, and rule 1's sum does not include them. Rule 2 does not apply: P2's tokens per call are known from its records, and rule 14 and the trial check bound the cost. Rule 3 holds per cell as the protocol states it. The early end of amendment 2 does not apply: B is the baseline of every comparison on L300 and the guard counts over 300 records, so each cell is completed, at a cost that rule 14 bounds. Rules 4 to 13 were set for other cells and do not apply. Rule 15 is checked on each call before its record is written; on each record, rule 14 is checked first, then rule 3. A stop or a pause writes the marker file as the protocol says, with the cost in USD, and the run continues only after the owner decides. Its report holds counts per status, tokens and cost; nothing from the replies.

### What is reported

For P2 on the sample and for each new cell: counts per status, reasons, input and output tokens and cost, and the cost of the trial and of the run as rule 14 counts them. For each prompt, dc's a, b and crossing on the sample. For each variant on L300 and on the sample, the six metrics with their intervals, and their differences from P2 with intervals and verdicts. For each variant other than P2, the parts of the guard, whether it qualifies, and the decision. The per-call rows hold the corrected total beside the predicted one. The section "Amendment 6" of `docs/evaluation-results.md` and `eval/results/per_call_large.tsv`, `cells_large.tsv`, `variants_large.tsv`, `differences_large.tsv` and `decision_large.tsv` are written by `score`, to which the scoring of this amendment is added with its code.

### Run files

The trial and the run each have a run file, `eval/trial/run-amendment-6.json` and `eval/raw/run-amendment-6.json`, written before the first call: the SDK version, the base URL, the request settings, the timeout, the calls at a time, the prices with the date the protocol read them and the time of the reading before this start, the cap and the input bound of rule 14, and the SHA-256 of the protocol, `p2.txt`, `p3.txt`, `pool_ids.txt`, `sample_ids.txt`, `large_pool_ids.txt`, `large_pool_images.tsv`, `large_sample_ids.txt` and the texts of amendments 3 and 6. A restart whose run file differs in any of these but the date and the time of the price reading refuses to start. The scorer refuses to score the cells if any of these files has changed since the run.

### What this amendment does not change

The protocol and amendments 1 to 5 for their cells: their records, scores and outcomes, the prompts P1 and P2, the images, the statuses, the metrics and the bootstrap draws, the bar of amendment 1 and stop rules 1 to 13 as they apply to those cells. Since P2 on the sample is reused, before the first call of the trial and of the run the runner computes the published cells' counts again and compares them with `eval/results/cells.tsv` and `eval/results/cells_local.tsv`, with the SHA-256 and in the way amendment 5 states; a difference refuses the start. The app keeps P2 and no dc until a later decision.

### Limits

- L300 and the sample are plates from the cafeterias of Nutrition5k (every pool dish has its total energy in the Cafe 1 file), photographed by a fixed overhead camera. The owner's meals are not measured, so whether a variant helps with them is not shown here.
- L300 is chosen by the reference energy. A noisy estimate of a dish chosen for its large reference tends to fall below it, so part of P2's under-estimate on L300 comes from this choice; dishes that the app estimates as large are a different selection.
- dc is fitted on the sample, whose median is 245 kcal and which has 47 dishes of at least 450 kcal, and is applied to dishes of up to 1,324 kcal. Above the crossing it stretches the spread of the estimates by 1 / b (1.42 for P2), so it can raise the MAE; the guard checks the MAE on the sample and on L300.
- P3 changes two things at once, the words dropped and the sentences added, so their effects are not separated.
- One reply per dish, at the API's default sampling.
- The images are the dataset's 640 x 480 PNGs; the app sends JPEGs with a 1024 px long side, so its accuracy may differ.
- Nutrition5k has been public since 2021 and may be in the training data of any model measured here.
- Three variants are compared with P2 at 95%, with no correction for the added comparisons, and the 3 points of the rule for a simpler variant are a judgment, not a test.
- The limits of the protocol hold.

### What is published

The pool, its exclusions and the SHA-256 and size of its images, L300, P3, the records of the three cells A, B and C and of the trial, the two run files, the per-call rows and the result tables (`eval/results/`, `docs/evaluation-results.md`), whatever the result is. No image is committed.

### Reproduction

```
uv run --project eval python -m plate_eval build-large-pool
uv run --project eval python -m plate_eval sample-large --check
uv run --project eval python -m plate_eval run-large --dry-run
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-large --trial --prices-read-utc <time> --prices 2,10
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-large --prices-read-utc <time> --prices 2,10
uv run --project eval python -m plate_eval score
```

`<time>` is when the price page was read, in UTC, such as `2026-12-18T01:02:03Z`. `PLATE_TALLY_KEY` holds the key; the commands pass it to the runner in `ANTHROPIC_API_KEY` and print nothing of it. The runner locks its files with `fcntl`, so it runs on Linux or in WSL, from a checkout with the files' own line endings. It is added with the code of this amendment.

## Amendment 7: prompt P4 for small portions, and Claude Sonnet 5.6 and Claude Opus 5.6

Registered: 2026-12-23 (UTC). Its cap of 19.50 USD is within a budget the owner approved on 2026-12-18.

### What had been seen

The results of the cells of the protocol and of amendments 1, 3, 5 and 6 had been seen, with their per-call tables. With P3, Claude Sonnet 5.5's mean relative bias is -5.0% on L300 and +30.6% on the sample, against -13.2% and +15.7% with P2, and its MAE is 178.9 and 101.3 kcal (D053). P4 was written from these results. No reply to P4 had been produced, and no reply of Claude Sonnet 5.6 or Claude Opus 5.6 to an image of this study.

### Questions

1. Does P4, which is P3 with one line on small portions, cut Claude Sonnet 5.5's over-estimate on the sample and keep P3's gain on L300?
2. Does Claude Sonnet 5.6, sent the prompt that question 1 leaves to the app, estimate the dishes of L300 better than Claude Sonnet 5.5 with that prompt, without doing worse on the sample, at a price per meal the app can make its default?
3. Does Claude Opus 5.6 do so, judged in the same way?
4. If both do, which of the two may become the default?

### Prompt P4

`eval/prompts/p4.txt` (SHA-256 `78761cb7c62cf5d9cec14d5d992a674be776e43c90ec0c74f279edc3385ed3ef`): P3 with one line added after its third line, the same JSON shape and the same limit of 20 items.

```
This is an overhead photo of one plate of food.
List every visible food on the plate, at most 20 items. For each item, estimate its weight in grams and its food energy in kilocalories (kcal).
Judge each portion's size from the plate, bowl and cutlery. Count cooking oil, butter, sauces, dressings and added sugar in each item's kcal.
If the plate holds only a small portion, such as a side, a snack or a few bites, give it its small weight, and add fat only where the food was cooked in it or dressed with it.
Reply with only one JSON object in exactly this shape, and nothing else:
{"items": [{"name": "<food name>", "grams": <number>, "kcal": <number>}]}
Use an empty list if no food is visible.
```

Its stripped text has 697 characters, 176 more than P3's 521. Reason: P3 asks for oil, butter, sauces, dressings and added sugar in each item, which can add energy to a small item that has none. The new line keeps small portions small and counts fat only where the photo shows a reason for it.

### Cells

Stage 1, `claude-sonnet-5-5` with P4: D on the sample, then E on L300. Stage 2, `claude-sonnet-5-6` with X: F on L300, then G on the sample. Stage 3, `claude-opus-5-6` with X: H on L300, then I on the sample. X is P4 if stage 1 adopts it and P3 otherwise. Claude Sonnet 5.6 and Claude Opus 5.6 are the two candidates. Cells A and C of amendment 6 are reused as P3's, and D and E as P4's when X is P4. No dish of a reused cell is called again. The sample, L300, their images and the image checks are those of amendment 6.

### Request

Claude Sonnet 5.5: the request of amendment 6, with P4. Each candidate: the same SDK, endpoint, key handling and message, with its `model`, `max_tokens` 2,000, `output_config` `{"effort": "low"}` and no `thinking` field. There is no system prompt, no tools, no `temperature` and no fallbacks.

Reasons: both candidates refuse the `thinking` types `disabled` and `between_tools`, so they think adaptively. Effort `low` is their lowest effort and the nearest to Claude Sonnet 5.5's request without up-front thinking. Their thinking tokens are billed as output and count against `max_tokens`, and 2,000 is more than three times the longest reply with thinking in the study, 630 tokens (amendment 5).

The API adds a short note on the model's speed to the system prompt of both candidates, which is not billed and cannot be turned off. It answers a request to Claude Opus 5.6 with HTTP 400 when the key's workspace does not have the 30-day data retention the model requires; rule 15 then stops the run.

The timeout is the protocol's 120 seconds, and retries follow the protocol. Up to 4 calls run at a time inside a cell; a trial runs one call at a time.

### Response handling

As amendment 6 states. The text blocks are joined as the protocol says, so thinking blocks are never parsed; they stay in the record as received. The `model` of a response is compared with the model requested. Each attempt of a call records its own `elapsed_s` in the record's `attempts`, from the request to its answer, without the waits between attempts. The seconds are kept to the millisecond.

### Terms and bounds

Relative bias is a fraction of the reference energy, so 0.03 is 3 percentage points. A call is valid when its status is `ok`: amendment 6 keeps the protocol's statuses (`docs/evaluation-amendments.md` line 554, `docs/evaluation-protocol.md` line 62), and a dish without a record counts as not valid. Claude Sonnet 5.5 with X is cell A on the sample and cell C on L300 when X is P3, and cells D and E when X is P4. An interval that excludes 0 lies wholly above 0 or wholly below it; the clause on the absolute mean relative bias decides the direction.

A reply counts against the bound of 60 seconds by the attempt that returned it, as the record's `attempts` time it; earlier attempts and the waits between them do not count. A call that used up its retries without ending in a refusal of rule 15 (HTTP 429) has no reply: it is not valid and counts under the limit of 15. Amendment 6's records have no seconds per attempt, and the bound applies to F, G, H and I only.

A candidate's price per meal is the mean cost of every call of its two cells with a reply, valid or not, from the record's `usage` at the prices below, with the input tokens of each call raised by 622: the image tokens of the app's 1024 x 768 JPEG (1,036) minus those of the dataset's PNG (414). A call without `usage`, which ended without a reply, is left out of the price, and the scorer's output names it.

Values are compared as computed, in 64-bit floats. In the decisions these comparisons are strict: an interval that excludes 0, P4's absolute mean relative bias smaller than P3's, the upper end of a candidate's MAE minus Claude Sonnet 5.5's on L300 below 0, the upper end of Claude Opus 5.6's MAE minus Claude Sonnet 5.6's on L300 below 0, and a reply's attempt above 60 seconds. Every other bound of the decisions is inclusive: "at most", "at least" and "not above" include the bound.

### Metrics

Amendment 6's metrics, intervals and paired draws, with a cell in place of a variant. Each cell uses its own valid calls. Differences are computed per resample on the same draws, row r of the sample with row r of L300. No dc variant is computed.

### The prompt decision

P4 is adopted when all of these hold:

- D and E have 300 records each, and at most 15 of each are not valid;
- on the sample, the 95% interval of P4's mean relative bias minus P3's excludes 0, P4's absolute mean relative bias is smaller than P3's, and P4's MAE is not above P3's;
- on L300, the lower end of the 95% interval of P4's mean relative bias minus P3's is at least -0.03, and the upper end of the 95% interval of P4's MAE minus P3's is at most 10 kcal.

If P4 is adopted, X is P4. Otherwise X is P3 and the app keeps P3.

### The model decision

Each candidate is judged on its own against Claude Sonnet 5.5 with X. It qualifies when all of these hold:

- its two cells have 300 records each, at most 15 of each are not valid, and at most 3 of each are replies whose attempt took more than 60 seconds, the app's limit for a call to Anthropic;
- on L300, the upper end of the 95% interval of its MAE minus Claude Sonnet 5.5's with X is below 0, and its absolute mean relative bias is not above Claude Sonnet 5.5's;
- on the sample, the upper ends of the 95% intervals of its MAE minus Claude Sonnet 5.5's and of its mean relative bias minus Claude Sonnet 5.5's are at most 15 kcal and at most 0.12, and the lower end of the 95% interval of its own mean relative bias is at least -0.15.

Each of the three margins on the sample is the smallest round value that a model equal to Claude Sonnet 5.5 with X, or for the floor an unbiased model, fails at most about one time in ten. The rates are computed on the planned draws with the spread of cell A's errors and the correlation between the errors of Claude Haiku 5.5 and Claude Sonnet 5.5 with P2 on the sample, the protocol's cells: 0.642 for relative errors and 0.658 for absolute errors. The margin of 0.12 on the bias fails such a model 0.07 of the time (0.11 would fail it 0.12 of the time), the margin of 15 kcal on the MAE 0.10 of the time (10 kcal: 0.42), and the floor of -0.15 fails an unbiased model 0.05 of the time (-0.12: 0.17).

Its price per meal is defined under Terms and bounds. A candidate that qualifies at a price per meal of at most 0.020 USD may become the app's default. One that qualifies at a higher price may only be offered beside the default. A candidate whose stage ended short of its records, or was not run, does not qualify.

### The outcome for the app

It is decided when all three stages have ended. The comparison of the candidates with each other is the 95% interval of Claude Opus 5.6's MAE minus Claude Sonnet 5.6's on L300 (H minus F). It decides only when both qualify at a price per meal of at most 0.020 USD: Claude Opus 5.6 may become the default if the upper end is below 0, and Claude Sonnet 5.6 otherwise. H minus F is reported whenever both cells have records.

| Claude Sonnet 5.6 | Claude Opus 5.6 | Upper end of H minus F | May become the default | May be offered beside it |
|---|---|---|---|---|
| does not qualify | does not qualify | any | none, Claude Sonnet 5.5 stays | none |
| qualifies, at most 0.020 USD | does not qualify | any | Claude Sonnet 5.6 | none |
| qualifies, above 0.020 USD | does not qualify | any | none, Claude Sonnet 5.5 stays | Claude Sonnet 5.6 |
| does not qualify | qualifies, at most 0.020 USD | any | Claude Opus 5.6 | none |
| does not qualify | qualifies, above 0.020 USD | any | none, Claude Sonnet 5.5 stays | Claude Opus 5.6 |
| qualifies, at most 0.020 USD | qualifies, at most 0.020 USD | below 0 | Claude Opus 5.6 | Claude Sonnet 5.6 |
| qualifies, at most 0.020 USD | qualifies, at most 0.020 USD | 0 or above | Claude Sonnet 5.6 | Claude Opus 5.6 |
| qualifies, at most 0.020 USD | qualifies, above 0.020 USD | any | Claude Sonnet 5.6 | Claude Opus 5.6 |
| qualifies, above 0.020 USD | qualifies, at most 0.020 USD | any | Claude Opus 5.6 | Claude Sonnet 5.6 |
| qualifies, above 0.020 USD | qualifies, above 0.020 USD | any | none, Claude Sonnet 5.5 stays | Claude Sonnet 5.6 and Claude Opus 5.6 |

"Does not qualify" covers a candidate whose bullets fail, whose stage ended early or short, and whose stage was not run.

The use of a candidate in the app is a later task with its own entry in `docs/DECISIONS.md`.

### Early ends

After D, if D's counts or the sample bullet of the prompt decision fail, E is not called and X is P3. After F, if F's counts or the L300 bullet of the model decision fail, G is not called and Claude Sonnet 5.6 does not qualify. After H, if H's counts or the L300 bullet of the model decision fail, I is not called and Claude Opus 5.6 does not qualify. The end of stage 2, early or not, decides nothing about stage 3. The runner checks these with the scorer's code before the next cell's first call. A cell that is not called is not a stop.

### Cost

Prices per million input and output tokens (https://platform.claude.com/docs/en/about-claude/pricing, read 2026-12-22T05:16:45Z): Claude Sonnet 5.5 and Claude Sonnet 5.6 2 and 10 USD, Claude Opus 5.6 4 and 20 USD. Before each invocation the page is read again, as amendment 6 says. The runner refuses to start if the prices of the stage's model differ or the reading is more than 24 hours old.

The key's workspace has the monthly spend limit of 5 USD that the protocol states, which the app's own calls and amendment 6's run share. Before the stage 1 trial the owner raises it to at least 25 USD, which replaces the protocol's 5 USD for this run.

The cost of a record is from its `usage` at its model's prices. A call that ended without an HTTP status counts as 1,000 input tokens and the request's `max_tokens` of output: 0.0080 USD for Claude Sonnet 5.5, 0.0220 USD for Claude Sonnet 5.6 and 0.0440 USD for Claude Opus 5.6.

### Expected cost

From the records of P3: 613 input tokens per call, and 130.4 output tokens on average on the sample and 180.9 on L300. P4 adds about 67 input tokens. The candidates' thinking tokens are not known before their trials. At 300 per call the 1,833 calls cost 12.61 USD (trials 0.21, D 0.80, E 0.95, F 1.85, G 1.70, H 3.70, I 3.40); at 0 they cost 7.11 USD and at 1,000 they would cost 25.44 USD, above the cap. All calls fit under the cap up to about 676 thinking tokens per call. If every call were made twice with 1,000 input tokens, with Claude Sonnet 5.5 at P3's longest reply (508 tokens) and the candidates at 2,000, the calls would cost 89.30 USD. Rule 16 stops the run at 19.50 USD.

### Order, trials and resumption

Stage 1 trial: P4 with Claude Sonnet 5.5 on amendment 6's 10 trial dishes, then the first dish a second time. That is 11 calls, one at a time, recorded in `eval/trial/amendment-7/claude-sonnet-5-5/p4/` and not scored. Then D and E.

Stage 2 trial: X with Claude Sonnet 5.6 on the same 11, in `eval/trial/amendment-7/claude-sonnet-5-6/<X>/`. Then F and G.

Stage 3 trial: X with Claude Opus 5.6 on the same 11, in `eval/trial/amendment-7/claude-opus-5-6/<X>/`. Then H and I.

A stage can start once the stages before it have ended.

Trial check: let C be the cost of the amendment's records so far and m the stage trial's mean cost per call that may have been billed. If C + 600 x m is above 19.50 USD, or no trial call returned a reply, the trial ends with a pause (exit code 3) and its marker. The 600 calls are those of the stage itself: what a later stage would need is not counted. The trial report is amendment 6's, with each reply's thinking tokens. For a candidate its line on whether the two replies to the repeated dish are equal is expected to say no, since each thinking block carries its own signature; that line is not a failure and decides nothing.

Records are written to `eval/raw/amendment-7/<model>/<set>/<prompt>/<dish>.json`. A cell is finished before the next starts. Resumption is as the protocol says.

Each stage ends when its cells have 300 records each, when an early end leaves its second cell uncalled, or when the owner decides not to start it or, after a stop or a pause, not to continue it. That decision is recorded as `eval/raw/amendment-7-prompt-ended.txt` for stage 1, `eval/raw/amendment-7-sonnet-ended.txt` for stage 2 or `eval/raw/amendment-7-opus-ended.txt` for stage 3, which holds its UTC date as YYYY-MM-DD; these files are not among the files the run files hash. If no decision to continue is recorded within 7 days of a stop or a pause, the stage ends 7 days after it, and the file is written with that date. The runner does not count the 7 days: the file is written by hand, and until it exists the runner accepts a start with `--ack-halt`. After the 7 days such a start is not allowed. A stage that has ended makes no further call. A decision is pending until its stage has ended; then a cell with fewer than 300 records, such as one stopped by rule 3, 15 or 16, fails its counts. If stage 1 ends with D or E short, P4 is not adopted and X is P3: stages 2 and 3 then call the candidates with P3 and compare them with A and C.

If the money ends before stage 3, because rule 16 stopped an earlier stage or the check of the stage 3 trial paused the run, and the owner does not continue, stage 3 is not run: its file is written with the date of that decision, H and I have no records, and Claude Opus 5.6 does not qualify. If this happens before stage 2, the same holds for stage 2 and Claude Sonnet 5.6. The table under The outcome for the app then applies.

### Stop rules

16. Cost: rule 14 applied to the records of this amendment, trials and runs of the three stages, with a cap of 19.50 USD. Before each call its worst case is reserved at its model's prices: the larger of 1,000 and the most input tokens a record of the amendment has had, and the request's `max_tokens` of output.

A crash after a billed reply and before its record is written can leave up to 4 calls unrecorded, one per worker: at most 0.032 USD in stage 1 (4 x 0.0080 USD), 0.088 USD in stage 2 (4 x 0.0220 USD) and 0.176 USD in stage 3 (4 x 0.0440 USD), so at most about 19.68 USD is billed.

Rule 15 applies to every call of this amendment, and rule 3 holds per cell. Rules 1, 2 and 4 to 14 and the early end of amendment 2 do not apply. A stop or a pause writes the marker; its report holds counts per status, tokens and cost.

### What is reported

For each new cell: counts per status, tokens (with thinking tokens for the candidates), cost, and seconds per call (mean, median and 90th percentile of `elapsed_s`, retries and their waits included) with the count of replies whose attempt took more than 60 seconds. For each decision: the six metrics and the differences with their intervals, each bullet, the outcome, and each candidate's price per meal. Then H minus F and the outcome for the app. All of this is written by `score` to the section "Amendment 7" of `docs/evaluation-results.md` and to `eval/results/per_call_a7.tsv`, `cells_a7.tsv`, `differences_a7.tsv` and `decision_a7.tsv`.

### Run files

`eval/trial/run-amendment-7.json` and `eval/raw/run-amendment-7.json` are written before the first call. They hold amendment 6's entries with the three requests and their prices, the cap, and the SHA-256 of the protocol, P3, P4, the sample and L300 files and the texts of amendments 3, 6 and 7. A restart whose run file differs in any of these but the date and the price reading refuses to start. The runner also refuses every invocation while the date of this amendment's registration or of D059 is not filled in.

### What this amendment does not change

The protocol and amendments 1 to 6 for their cells, with their records and outcomes. Before the first call of each invocation, the runner recomputes the counts, tokens and cost of the published cells and compares them with `eval/results/cells.tsv` and `cells_local.tsv`, with the SHA-256 and in the way amendment 5 states, and with `cells_large.tsv` in the same way, with its SHA-256 `06df7d4285cbe1d86643a151eac967976e555951aae6fb702f582950be041cdf`. A difference refuses the start.

### Limits

- The prompt decision uses the sample on which P3's over-estimate was seen and from which P4 was written.
- Both candidates are measured at effort `low` only.
- One reply per dish, at the API's default sampling.
- The images are the dataset's 640 x 480 PNGs; the app sends JPEGs with a 1024 px long side.
- L300 is chosen by the reference energy (amendment 6).
- Nutrition5k may be in the training data of any of the three models.
- Four comparisons are made at 95%, with no correction: P4 with P3, each candidate with Claude Sonnet 5.5, and the candidates with each other. The decisions read 12 intervals: 3 for the prompt, 4 for each candidate and 1 between the candidates. With two candidates, the chance that at least one with no lower MAE than Claude Sonnet 5.5 on L300 passes that clause is at most about 5%, against 2.5% with one.
- The limits of the protocol hold.

### What is published

P4, the records of the new cells and trials, the run files, the per-call rows and the result tables, whatever the result is.

### Reproduction

```
uv run --project eval python -m plate_eval run-a7 --dry-run
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage prompt --trial --prices-read-utc <time> --prices 2,10
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage prompt --prices-read-utc <time> --prices 2,10
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage sonnet --trial --prices-read-utc <time> --prices 2,10
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage sonnet --prices-read-utc <time> --prices 2,10
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage opus --trial --prices-read-utc <time> --prices 4,20
env -u ANTHROPIC_BASE_URL ANTHROPIC_API_KEY="$PLATE_TALLY_KEY" uv run --project eval python -m plate_eval run-a7 --stage opus --prices-read-utc <time> --prices 4,20
uv run --project eval python -m plate_eval score
```
