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
