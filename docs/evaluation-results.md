# Evaluation results

Protocol: [evaluation-protocol.md](evaluation-protocol.md)

Reference energies are from Nutrition5k (Thames et al., CVPR 2021), released under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), data at https://github.com/google-research-datasets/Nutrition5k. `eval/results/per_call.tsv` repeats them for each dish. The selection of 300 dishes is the only change to the data.

## Headline

MAE in kcal on valid calls with its 95% percentile interval, the share of sampled dishes without a valid call, and the mean cost of a call. A cell with fewer records than sampled dishes is partial and has no failure share.

| Model | Prompt | MAE (kcal) | Failure share | Mean cost per call (USD) |
|---|---|---|---|---|
| claude-haiku-5-5 | p1 | 115.0 [103.8, 126.8] | 7.0% | 0.000061 |
| claude-haiku-5-5 | p2 | 121.4 [108.2, 135.3] | 0.0% | 0.000120 |
| claude-sonnet-5-5 | p1 | 106.9 [86.9, 129.2] | 70.3% | 0.001895 |
| claude-sonnet-5-5 | p2 | 92.3 [82.0, 103.1] | 1.7% | 0.002342 |

## Calls and cost

| Model | Prompt | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted | Failure share | Input tokens | Output tokens | Cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | p1 | 300 | 300 | 279 | 21 | 0 | 0 | 0 | 7.0% | 153600 | 6114 | 0.0184 |
| claude-haiku-5-5 | p2 | 300 | 300 | 300 | 0 | 0 | 0 | 0 | 0.0% | 169800 | 38025 | 0.0360 |
| claude-sonnet-5-5 | p1 | 300 | 300 | 89 | 211 | 0 | 0 | 0 | 70.3% | 153600 | 26121 | 0.5684 |
| claude-sonnet-5-5 | p2 | 300 | 300 | 295 | 5 | 0 | 0 | 0 | 1.7% | 169800 | 36295 | 0.7026 |

## Metrics

Value and 95% percentile interval from 10,000 bootstrap resamples of the 300 dishes. Metrics use the valid calls; a dish without a record counts as not valid. MAPE, relative bias and the within-share metrics also need a reference of at least 50 kcal. Ratios are shown as percentages.

| Model | Prompt | MAE (kcal) | Signed mean error (kcal) | Median absolute error (kcal) | MAPE | Mean relative bias | Within 20% | Within 30% |
|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | p1 | 115.0 [103.8, 126.8] | 63.1 [46.5, 78.9] | 83.1 [75.0, 103.9] | 58.2% [51.1%, 65.9%] | 46.1% [37.6%, 55.0%] | 26.1% [20.7%, 31.7%] | 39.4% [33.2%, 45.6%] |
| claude-haiku-5-5 | p2 | 121.4 [108.2, 135.3] | 52.4 [33.8, 70.8] | 79.3 [67.6, 99.6] | 56.8% [49.8%, 64.4%] | 36.1% [27.1%, 45.1%] | 26.3% [21.0%, 31.7%] | 37.8% [31.9%, 43.6%] |
| claude-sonnet-5-5 | p1 | 106.9 [86.9, 129.2] | 48.1 [16.8, 75.3] | 81.6 [64.8, 105.2] | 49.0% [38.5%, 61.5%] | 35.3% [22.0%, 49.9%] | 29.3% [19.4%, 39.3%] | 50.0% [39.1%, 61.0%] |
| claude-sonnet-5-5 | p2 | 92.3 [82.0, 103.1] | 2.6 [-12.6, 17.3] | 63.7 [53.0, 75.5] | 41.3% [36.3%, 46.8%] | 15.7% [9.0%, 22.8%] | 33.5% [27.8%, 39.3%] | 50.2% [44.1%, 56.3%] |

## Differences

Each cell uses its own valid dishes. Paired bootstrap on the same dish draws. The verdict is not distinguished when the interval contains 0.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| p2 minus p1 (claude-haiku-5-5) | MAE (kcal) | 6.4 | [-4.3, 17.0] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Signed mean error (kcal) | -10.8 | [-24.5, 3.1] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Median absolute error (kcal) | -3.8 | [-22.7, 10.0] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | MAPE | -1.4% | [-7.0%, 4.3%] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Mean relative bias | -10.1% | [-16.4%, -3.6%] | negative |
| p2 minus p1 (claude-haiku-5-5) | Within 20% | 0.2% | [-6.0%, 6.3%] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Within 30% | -1.6% | [-7.9%, 4.6%] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | MAE (kcal) | -14.6 | [-32.9, 2.2] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | Signed mean error (kcal) | -45.5 | [-69.4, -20.1] | negative |
| p2 minus p1 (claude-sonnet-5-5) | Median absolute error (kcal) | -17.9 | [-40.4, -4.6] | negative |
| p2 minus p1 (claude-sonnet-5-5) | MAPE | -7.7% | [-17.7%, 1.1%] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | Mean relative bias | -19.6% | [-31.3%, -8.6%] | negative |
| p2 minus p1 (claude-sonnet-5-5) | Within 20% | 4.2% | [-6.0%, 14.2%] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | Within 30% | 0.2% | [-10.3%, 10.8%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | MAE (kcal) | -8.1 | [-25.4, 11.0] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Signed mean error (kcal) | -15.0 | [-40.3, 8.8] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Median absolute error (kcal) | -1.4 | [-23.6, 20.1] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | MAPE | -9.2% | [-19.3%, 1.3%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Mean relative bias | -10.8% | [-22.7%, 1.7%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Within 20% | 3.1% | [-6.6%, 13.2%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Within 30% | 10.6% | [-0.1%, 21.3%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | MAE (kcal) | -29.1 | [-39.6, -18.8] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Signed mean error (kcal) | -49.8 | [-61.5, -38.3] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Median absolute error (kcal) | -15.6 | [-33.7, -2.5] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | MAPE | -15.5% | [-21.8%, -9.4%] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Mean relative bias | -20.4% | [-27.4%, -13.4%] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Within 20% | 7.1% | [0.6%, 13.8%] | positive |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Within 30% | 12.4% | [5.3%, 19.5%] | positive |

## Differences on common dishes

The same differences with both cells restricted to the dishes that are valid in both, on the same dish draws.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| p2 minus p1 (claude-haiku-5-5) | MAE (kcal) | 0.8 | [-8.9, 10.3] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Signed mean error (kcal) | -5.8 | [-17.5, 6.4] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Median absolute error (kcal) | -6.1 | [-23.8, 8.8] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | MAPE | -0.8% | [-6.5%, 5.0%] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Mean relative bias | -8.0% | [-14.3%, -1.6%] | negative |
| p2 minus p1 (claude-haiku-5-5) | Within 20% | 0.4% | [-5.8%, 6.6%] | not distinguished |
| p2 minus p1 (claude-haiku-5-5) | Within 30% | -1.2% | [-7.5%, 5.1%] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | MAE (kcal) | -11.0 | [-21.0, -1.3] | negative |
| p2 minus p1 (claude-sonnet-5-5) | Signed mean error (kcal) | -24.1 | [-34.6, -13.8] | negative |
| p2 minus p1 (claude-sonnet-5-5) | Median absolute error (kcal) | -24.9 | [-43.1, -7.0] | negative |
| p2 minus p1 (claude-sonnet-5-5) | MAPE | -4.9% | [-11.6%, 1.8%] | not distinguished |
| p2 minus p1 (claude-sonnet-5-5) | Mean relative bias | -10.2% | [-17.0%, -3.3%] | negative |
| p2 minus p1 (claude-sonnet-5-5) | Within 20% | 13.6% | [2.5%, 25.0%] | positive |
| p2 minus p1 (claude-sonnet-5-5) | Within 30% | 7.4% | [-2.2%, 17.5%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | MAE (kcal) | -16.8 | [-28.6, -5.3] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Signed mean error (kcal) | -25.9 | [-37.5, -14.4] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Median absolute error (kcal) | -33.2 | [-55.0, 5.1] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | MAPE | -5.2% | [-10.9%, 0.4%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Mean relative bias | -7.2% | [-13.3%, -1.1%] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Within 20% | 6.1% | [-3.7%, 16.0%] | not distinguished |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p1) | Within 30% | 14.6% | [5.0%, 24.7%] | positive |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | MAE (kcal) | -29.1 | [-39.6, -18.9] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Signed mean error (kcal) | -51.3 | [-63.0, -39.9] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Median absolute error (kcal) | -16.7 | [-34.8, -2.4] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | MAPE | -16.0% | [-22.4%, -9.8%] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Mean relative bias | -21.0% | [-28.0%, -13.9%] | negative |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Within 20% | 7.0% | [0.4%, 13.7%] | positive |
| claude-sonnet-5-5 minus claude-haiku-5-5 (p2) | Within 30% | 12.5% | [5.4%, 19.5%] | positive |

Run date 2026-11-23, sample size 300.

## Amendment 1: two open-weight models

The cells of [amendment 1](evaluation-amendments.md) and [amendment 3](evaluation-amendments.md), each model with p2 on the same 300 dishes and bootstrap draws, run with llama.cpp b12927 on a PC. The bar: at most 15 records not valid, and the upper end of the 95% interval of the MAE minus that of claude-sonnet-5-5 p2 at most 30.0 kcal. Amendment 1 defines met, not met and undecided; the bar of a cell is applied once the run of its amendment has ended, and before that it is pending. Under [amendment 2](evaluation-amendments.md) a cell ends once more than 15 of its records are not valid; once the run of its amendment has ended, its bar is not met.

| Model | Records | Not valid | MAE (kcal) | MAE minus claude-sonnet-5-5 p2 (kcal) | Bar |
|---|---|---|---|---|---|
| gemma-4-e2b-it-q4_0 | 300 | 6 | 199.8 [173.5, 227.9] | 107.5 [82.2, 134.8] | not met |
| qwen3.5-4b-q4_k_m (partial) | 16 | 16 | not computed | not computed | not met |
| qwen3.5-4b-q4_k_m-a3 | 300 | 1 | 109.1 [95.2, 123.9] | 16.8 [6.0, 28.4] | met |

`qwen3.5-4b-q4_k_m` ended under amendment 2 after 16 records, 16 not valid.

`qwen3.5-4b-q4_k_m-a3` is Qwen3.5-4B under [amendment 3](evaluation-amendments.md): the model files, the other server flags and the request settings of `qwen3.5-4b-q4_k_m`, with an empty thinking block at the start of a reply removed before the text is stripped. A block was removed from 299 of its 300 records; under the registered handling each of these 299 records would not be valid.

The same step applies to the four registered cells and to `gemma-4-e2b-it-q4_0`, as the protocol requires for a change of response handling. It removed a block from 0 of their 1,500 records, so their scores under it equal those under the registered handling.

### Calls, time and memory

Seconds per call over the calls made (mean, median, 90th percentile) and the peak resident memory of the server, on the PC that ran the cells.

| Model | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted | Failure share | Input tokens | Output tokens | Seconds per call | Peak memory (MiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma-4-e2b-it-q4_0 | 300 | 300 | 294 | 6 | 0 | 0 | 0 | 2.0% | 123600 | 37520 | 13.3, 13.1, 17.2 | 5111 |
| qwen3.5-4b-q4_k_m (partial) | 300 | 16 | 0 | 16 | 0 | 0 | 0 | n/a | 6672 | 654 | 18.9, 18.1, 21.4 | 5596 |
| qwen3.5-4b-q4_k_m-a3 | 300 | 300 | 299 | 1 | 0 | 0 | 0 | 0.3% | 125100 | 24417 | 21.6, 21.1, 26.1 | 5638 |

### Metrics

| Model | Prompt | MAE (kcal) | Signed mean error (kcal) | Median absolute error (kcal) | MAPE | Mean relative bias | Within 20% | Within 30% |
|---|---|---|---|---|---|---|---|---|
| gemma-4-e2b-it-q4_0 | p2 | 199.8 [173.5, 227.9] | 138.2 [107.2, 170.9] | 124.8 [96.5, 151.4] | 105.5% [85.3%, 128.6%] | 87.1% [65.7%, 111.3%] | 22.3% [17.3%, 27.5%] | 32.0% [26.4%, 37.9%] |
| qwen3.5-4b-q4_k_m (partial) | p2 | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m-a3 | p2 | 109.1 [95.2, 123.9] | -18.9 [-37.9, -0.0] | 63.1 [46.7, 78.9] | 44.9% [39.4%, 51.3%] | 3.8% [-4.2%, 12.3%] | 33.3% [27.5%, 39.0%] | 46.4% [40.4%, 52.5%] |

Resamples without a value, left out of the interval: qwen3.5-4b-q4_k_m p2 mae 10000; qwen3.5-4b-q4_k_m p2 signed_mean_error 10000; qwen3.5-4b-q4_k_m p2 median_abs_error 10000; qwen3.5-4b-q4_k_m p2 mape 10000; qwen3.5-4b-q4_k_m p2 mean_relative_bias 10000; qwen3.5-4b-q4_k_m p2 within_20 10000; qwen3.5-4b-q4_k_m p2 within_30 10000.

### Differences from claude-sonnet-5-5 p2

Each cell uses its own valid dishes, on the same dish draws.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | MAE (kcal) | 107.5 | [82.2, 134.8] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | 135.6 | [107.7, 165.7] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | 61.1 | [32.7, 89.1] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | MAPE | 64.3% | [44.6%, 86.5%] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Mean relative bias | 71.4% | [51.3%, 94.4%] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Within 20% | -11.2% | [-18.5%, -4.1%] | negative |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Within 30% | -18.2% | [-26.0%, -10.4%] | negative |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | MAE (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Signed mean error (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Median absolute error (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | MAPE | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Mean relative bias | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Within 20% | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Within 30% | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | MAE (kcal) | 16.8 | [6.0, 28.4] | positive |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | -21.4 | [-35.5, -7.0] | negative |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | -0.6 | [-15.9, 13.7] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | MAPE | 3.7% | [-2.1%, 9.4%] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Mean relative bias | -11.9% | [-19.1%, -4.7%] | negative |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Within 20% | -0.1% | [-7.8%, 7.4%] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Within 30% | -3.8% | [-11.7%, 3.8%] | not distinguished |

Resamples without a value, left out of the interval: qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mae 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) signed_mean_error 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) median_abs_error 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mape 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mean_relative_bias 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) within_20 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) within_30 10000.

### Differences from claude-sonnet-5-5 p2 on common dishes

On the dishes valid in both cells. Not part of the bar.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | MAE (kcal) | 108.1 | [82.5, 136.0] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | 140.0 | [111.9, 170.5] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | 61.9 | [33.9, 90.3] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | MAPE | 65.2% | [45.1%, 88.1%] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Mean relative bias | 73.2% | [52.8%, 96.5%] | positive |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Within 20% | -10.8% | [-18.0%, -3.6%] | negative |
| gemma-4-e2b-it-q4_0 minus claude-sonnet-5-5 (p2) | Within 30% | -17.5% | [-25.4%, -9.7%] | negative |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | MAE (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Signed mean error (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Median absolute error (kcal) | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | MAPE | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Mean relative bias | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Within 20% | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) (partial) | Within 30% | not computed | not computed | not computed |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | MAE (kcal) | 13.3 | [2.9, 24.3] | positive |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | -17.2 | [-30.7, -3.4] | negative |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | -2.1 | [-18.8, 11.5] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | MAPE | 2.9% | [-3.0%, 8.7%] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Mean relative bias | -10.5% | [-17.6%, -3.5%] | negative |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Within 20% | 0.8% | [-6.9%, 8.4%] | not distinguished |
| qwen3.5-4b-q4_k_m-a3 minus claude-sonnet-5-5 (p2) | Within 30% | -2.7% | [-10.6%, 5.0%] | not distinguished |

Resamples without a value, left out of the interval: qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mae 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) signed_mean_error 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) median_abs_error 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mape 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) mean_relative_bias 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) within_20 10000; qwen3.5-4b-q4_k_m minus claude-sonnet-5-5 (p2) within_30 10000.

Run date 2026-12-03 for amendments 1, 2 and 3, sample size 300.

## Amendment 5: Kimi K3.1 Pro

The cell of [amendment 5](evaluation-amendments.md), `kimi-k3.1-pro` (Moonshot AI) with p2 on the same 300 dishes and bootstrap draws, called on Moonshot AI's platform for mainland China with effort low. The bar of amendment 1: 300 records, at most 15 of them not valid, and the upper end of the 95% interval of the MAE minus that of claude-sonnet-5-5 p2 at most 30.0 kcal; amendment 1 defines met, not met and undecided. The bar is applied once the run has ended, and before that it is pending. Under [amendment 2](evaluation-amendments.md) the cell ends once more than 15 of its records are not valid; its bar is then not met.

| Model | Records | Not valid | MAE (kcal) | MAE minus claude-sonnet-5-5 p2 (kcal) | Bar |
|---|---|---|---|---|---|
| kimi-k3.1-pro | 300 | 0 | 112.6 [99.9, 125.6] | 20.3 [10.9, 29.9] | met |

### Calls, time and cost

Input tokens are every input token of a call, those read from the cache and written to it included, since the platform caches a repeated prefix by itself. Thinking tokens per reply over the 300 replies that report them, and seconds per call over the calls made, from the owner's PC in Australia: mean, median and 90th percentile. Within 120 s: the records whose call took at most 120 seconds.

| Model | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted | Failure share | Input tokens | Read from the cache | Written to the cache | Output tokens | Thinking tokens per reply | Seconds per call | Within 120 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kimi-k3.1-pro | 300 | 300 | 300 | 0 | 0 | 0 | 0 | 0.0% | 182100 | 0 | 153600 | 74264 | 175.5, 154.5, 311.1 | 29.2, 25.2, 57.8 | 300 (100.0%) |

Cost in CNY at the platform's prices read 2026-12-07T12:18:39Z, as rule 12 counts it: a call that ended without an HTTP status counts 0.311 CNY.

| Part | Records | Counted at the largest call | Cost (CNY) | Mean cost per call (CNY) |
|---|---|---|---|---|
| Trial | 11 | 0 | 0.2292 | 0.0208 |
| Run | 300 | 0 | 7.4173 | 0.0247 |
| Trial and run | 311 | 0 | 7.6464 | 0.0246 |

### Metrics

| Model | Prompt | MAE (kcal) | Signed mean error (kcal) | Median absolute error (kcal) | MAPE | Mean relative bias | Within 20% | Within 30% |
|---|---|---|---|---|---|---|---|---|
| kimi-k3.1-pro | p2 | 112.6 [99.9, 125.6] | 40.8 [23.3, 58.3] | 67.3 [54.7, 86.1] | 50.8% [44.7%, 57.4%] | 28.2% [20.0%, 36.6%] | 27.5% [22.3%, 33.0%] | 43.9% [38.1%, 50.0%] |

### Differences from claude-sonnet-5-5 p2

Each cell uses its own valid dishes, on the same dish draws.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | MAE (kcal) | 20.3 | [10.9, 29.9] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | 38.2 | [25.5, 51.0] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | 3.6 | [-8.0, 19.0] | not distinguished |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | MAPE | 9.5% | [4.2%, 15.0%] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Mean relative bias | 12.5% | [6.0%, 19.1%] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Within 20% | -6.0% | [-12.5%, 0.3%] | not distinguished |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Within 30% | -6.3% | [-13.2%, 0.8%] | not distinguished |

### Differences from claude-sonnet-5-5 p2 on common dishes

On the dishes valid in both cells. Not part of the bar.

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | MAE (kcal) | 20.1 | [10.7, 29.7] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Signed mean error (kcal) | 40.4 | [27.9, 53.2] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Median absolute error (kcal) | 3.3 | [-8.2, 19.6] | not distinguished |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | MAPE | 9.9% | [4.5%, 15.5%] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Mean relative bias | 13.2% | [6.6%, 19.8%] | positive |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Within 20% | -5.8% | [-12.4%, 0.4%] | not distinguished |
| kimi-k3.1-pro minus claude-sonnet-5-5 (p2) | Within 30% | -6.2% | [-13.2%, 0.8%] | not distinguished |

Run date 2026-12-07, sample size 300.

## Amendment 6: large meals

The cells of [amendment 6](evaluation-amendments.md): `claude-sonnet-5-5` with p3 on the sample (A), and with p2 (B) and p3 (C) on L300, 300 dishes of at least 450 kcal from both depth splits. The p2 records of the protocol are reused on the sample. dc is the linear de-compression of a total, fitted per prompt on its valid calls on the sample. The primary metric is the mean relative bias on L300. A variant passes the guard when B and its own cells (A and C for p3 and p3+dc) have 300 records each, its MAE on the sample is at most 15 kcal above p2's, with dc cross-fitted in 10 folds there, its MAE on L300 is not above p2's, and at most 15 of its calls are not valid on each set. It qualifies when it passes the guard, the 95% interval of its mean relative bias minus p2's on L300 excludes 0, and its absolute mean relative bias is smaller than p2's. The decision is the qualifying variant with the smallest absolute mean relative bias, or a simpler qualifying one within 3 percentage points of it (simplest first: p3, p2+dc, p3+dc); with none, p2 stays. Intervals are 95% percentile intervals of 10,000 paired resamples.

### Calls and cost

| Set | Prompt | Sampled | Recorded | Valid | Invalid | Error | Refusal | Substituted | Input tokens | Output tokens | Cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| the sample | p2 | 300 | 300 | 295 | 5 | 0 | 0 | 0 | 169800 | 36295 | 0.7026 |
| L300 | p2 | 300 | 300 | 298 | 2 | 0 | 0 | 0 | 169800 | 53149 | 0.8711 |
| L300 | p3 | 300 | 300 | 292 | 8 | 0 | 0 | 0 | 183900 | 54261 | 0.9104 |
| the sample | p3 | 300 | 300 | 292 | 8 | 0 | 0 | 0 | 183900 | 39127 | 0.7591 |

p2 on the sample is the protocol's cell. Rule 14 counted 0.0265 USD for the trial and 2.5406 USD for the run, 2.5671 USD of the cap of 3.50 USD.

### Linear de-compression

OLS of predicted on reference kcal over the valid calls on the sample. A total above the crossing a / (1 - b) becomes (total - a) / b; one at or below it stays.

| Prompt | a (kcal) | b | Crossing (kcal) |
|---|---|---|---|
| p2 | 81.3 | 0.703 | 273.5 |
| p3 | 101.4 | 0.739 | 389.1 |

### Metrics on L300

| Variant | Mean relative bias | MAE (kcal) | Median relative error | Under-estimated | Within 20% | Within 30% |
|---|---|---|---|---|---|---|
| p2 | -13.2% [-17.2%, -9.1%] | 195.2 [178.7, 212.3] | -18.9% [-23.1%, -16.1%] | 70.1% [64.9%, 75.3%] | 36.6% [31.1%, 42.0%] | 52.0% [46.3%, 57.7%] |
| p2+dc | 4.1% [-6.1%, 16.0%] | 218.6 [194.3, 252.6] | -5.5% [-14.2%, 6.5%] | 54.0% [43.8%, 65.1%] | 32.6% [27.8%, 40.7%] | 51.3% [44.3%, 56.6%] |
| p3 | -5.0% [-9.1%, -0.8%] | 178.9 [162.4, 196.1] | -10.3% [-14.8%, -6.1%] | 61.3% [55.6%, 66.9%] | 40.1% [34.5%, 45.8%] | 57.5% [51.9%, 63.3%] |
| p3+dc | 6.0% [-3.3%, 17.4%] | 208.8 [182.5, 244.5] | -0.7% [-10.2%, 9.6%] | 51.7% [41.2%, 62.0%] | 34.9% [28.3%, 41.9%] | 53.4% [46.3%, 60.3%] |

Differences from p2 on L300, paired:

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| p2+dc minus p2 | Mean relative bias | 17.3% | [8.7%, 28.1%] | positive |
| p2+dc minus p2 | MAE (kcal) | 23.4 | [6.4, 54.4] | positive |
| p2+dc minus p2 | Median relative error | 13.4% | [5.9%, 24.1%] | positive |
| p2+dc minus p2 | Under-estimated | -16.1% | [-26.0%, -6.4%] | negative |
| p2+dc minus p2 | Within 20% | -4.0% | [-9.8%, 3.7%] | not distinguished |
| p2+dc minus p2 | Within 30% | -0.7% | [-7.4%, 4.0%] | not distinguished |
| p3 minus p2 | Mean relative bias | 8.2% | [7.0%, 9.4%] | positive |
| p3 minus p2 | MAE (kcal) | -16.3 | [-23.7, -9.0] | negative |
| p3 minus p2 | Median relative error | 8.6% | [6.2%, 11.2%] | positive |
| p3 minus p2 | Under-estimated | -8.8% | [-12.6%, -5.3%] | negative |
| p3 minus p2 | Within 20% | 3.5% | [-1.2%, 8.4%] | not distinguished |
| p3 minus p2 | Within 30% | 5.5% | [0.8%, 10.2%] | positive |
| p3+dc minus p2 | Mean relative bias | 19.3% | [11.3%, 29.4%] | positive |
| p3+dc minus p2 | MAE (kcal) | 13.6 | [-8.0, 46.7] | not distinguished |
| p3+dc minus p2 | Median relative error | 18.2% | [9.8%, 27.9%] | positive |
| p3+dc minus p2 | Under-estimated | -18.4% | [-28.6%, -9.2%] | negative |
| p3+dc minus p2 | Within 20% | -1.6% | [-9.4%, 5.3%] | not distinguished |
| p3+dc minus p2 | Within 30% | 1.4% | [-6.2%, 7.8%] | not distinguished |

### Metrics on the sample

| Variant | Mean relative bias | MAE (kcal) | Median relative error | Under-estimated | Within 20% | Within 30% |
|---|---|---|---|---|---|---|
| p2 | 15.7% [9.0%, 22.8%] | 92.3 [82.0, 103.1] | 10.4% [1.5%, 16.5%] | 40.3% [34.7%, 45.9%] | 33.5% [27.8%, 39.3%] | 50.2% [44.1%, 56.3%] |
| p2+dc | 24.0% [16.7%, 31.6%] | 104.3 [91.5, 117.5] | 14.4% [5.7%, 22.0%] | 36.9% [31.4%, 42.6%] | 33.1% [27.4%, 38.9%] | 47.1% [40.9%, 53.2%] |
| p3 | 30.6% [22.7%, 38.7%] | 101.3 [90.6, 112.6] | 24.9% [13.1%, 30.6%] | 34.2% [28.9%, 39.7%] | 28.2% [22.7%, 33.9%] | 42.4% [36.3%, 48.4%] |
| p3+dc | 34.7% [26.6%, 43.1%] | 111.2 [98.6, 124.1] | 26.6% [14.7%, 34.4%] | 30.5% [25.3%, 35.8%] | 28.6% [23.2%, 34.3%] | 40.0% [34.1%, 46.1%] |

Differences from p2 on the sample, paired:

| Comparison | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|
| p2+dc minus p2 | Mean relative bias | 8.3% | [6.9%, 9.8%] | positive |
| p2+dc minus p2 | MAE (kcal) | 12.0 | [5.9, 18.4] | positive |
| p2+dc minus p2 | Median relative error | 4.1% | [1.9%, 9.0%] | positive |
| p2+dc minus p2 | Under-estimated | -3.4% | [-5.5%, -1.4%] | negative |
| p2+dc minus p2 | Within 20% | -0.4% | [-4.0%, 3.3%] | not distinguished |
| p2+dc minus p2 | Within 30% | -3.1% | [-6.0%, -0.4%] | negative |
| p3 minus p2 | Mean relative bias | 14.8% | [11.9%, 18.0%] | positive |
| p3 minus p2 | MAE (kcal) | 9.1 | [3.0, 15.2] | positive |
| p3 minus p2 | Median relative error | 14.5% | [8.5%, 19.2%] | positive |
| p3 minus p2 | Under-estimated | -6.1% | [-9.5%, -2.8%] | negative |
| p3 minus p2 | Within 20% | -5.2% | [-11.3%, 0.7%] | not distinguished |
| p3 minus p2 | Within 30% | -7.8% | [-13.5%, -2.4%] | negative |
| p3+dc minus p2 | Mean relative bias | 19.0% | [15.8%, 22.3%] | positive |
| p3+dc minus p2 | MAE (kcal) | 19.0 | [10.9, 27.1] | positive |
| p3+dc minus p2 | Median relative error | 16.2% | [10.2%, 22.3%] | positive |
| p3+dc minus p2 | Under-estimated | -9.9% | [-13.6%, -6.3%] | negative |
| p3+dc minus p2 | Within 20% | -4.8% | [-11.0%, 1.2%] | not distinguished |
| p3+dc minus p2 | Within 30% | -10.2% | [-16.2%, -4.3%] | negative |

### Guard and decision

| Variant | MAE minus p2's on the sample (kcal) | MAE on L300 (kcal) | Minus p2's on L300 (kcal) | Not valid on the sample | Not valid on L300 | Guard | Mean relative bias on L300 | Minus p2's (95% interval) | Qualifies |
|---|---|---|---|---|---|---|---|---|---|
| p2+dc | 12.0 | 218.6 | 23.4 | 5 | 2 | fails | 4.1% | [8.7%, 28.1%] | no |
| p3 | 9.1 | 178.9 | -16.3 | 8 | 8 | passes | -5.0% | [7.0%, 9.4%] | yes |
| p3+dc | 19.0 | 208.8 | 13.6 | 8 | 8 | fails | 6.0% | [11.3%, 29.4%] | no |

p2's MAE on L300 is 195.2 kcal.

Decision: adopt p3.

Run date 2026-12-17.

## Amendment 7: prompt P4, Claude Sonnet 5.6 and Claude Opus 5.6

The cells of [amendment 7](evaluation-amendments.md): `claude-sonnet-5-5` with P4 on the sample (D) and on L300 (E), then `claude-sonnet-5-6` with X on L300 (F) and on the sample (G), then `claude-opus-5-6` with X on L300 (H) and on the sample (I). X is P4 if the prompt decision adopts it and P3 otherwise. A and C are amendment 6's P3 cells of `claude-sonnet-5-5`. The metrics are amendment 6's; intervals are 95% percentile intervals of 10,000 paired resamples.

### Calls and cost

| Cell | Model | Set | Prompt | Recorded | Valid | Invalid | Error | Refusal | Substituted | Input tokens | Output tokens | Thinking tokens | Cost (USD) | Seconds mean / median / p90 | Above 60 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D | `claude-sonnet-5-5` | the sample | p4 | 300 | 294 | 6 | 0 | 0 | 0 | 200400 | 38046 | 0 | 0.7813 | 1.6 / 1.5 / 2.3 | 0 |
| E | `claude-sonnet-5-5` | L300 | p4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a | 0.0000 | n/a / n/a / n/a | 0 |
| F | `claude-sonnet-5-6` | L300 | p3 | 300 | 299 | 1 | 0 | 0 | 0 | 184500 | 55934 | 2419 | 0.9283 | 1.9 / 1.9 / 2.4 | 0 |
| G | `claude-sonnet-5-6` | the sample | p3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a | 0.0000 | n/a / n/a / n/a | 0 |
| H | `claude-opus-5-6` | L300 | p3 | 300 | 300 | 0 | 0 | 0 | 0 | 184500 | 51545 | 0 | 1.7689 | 2.1 / 2.1 / 2.9 | 0 |
| I | `claude-opus-5-6` | the sample | p3 | 300 | 299 | 1 | 0 | 0 | 0 | 184500 | 35606 | 0 | 1.4501 | 1.8 / 1.7 / 2.6 | 0 |

Rule 16 counted 0.1136 USD for the trials and 4.9286 USD for the runs, 5.0422 USD of the cap of 19.50 USD.

### Metrics

| Cell | Set | Model | Prompt | Mean relative bias | MAE (kcal) | Median relative error | Under-estimated | Within 20% | Within 30% |
|---|---|---|---|---|---|---|---|---|---|
| A | the sample | `claude-sonnet-5-5` | p3 | 30.6% [22.7%, 38.7%] | 101.3 [90.6, 112.6] | 24.9% [13.1%, 30.6%] | 34.2% [28.9%, 39.7%] | 28.2% [22.7%, 33.9%] | 42.4% [36.3%, 48.4%] |
| D | the sample | `claude-sonnet-5-5` | p4 | 29.3% [21.9%, 37.1%] | 99.8 [89.4, 110.6] | 23.6% [15.3%, 29.7%] | 33.0% [27.7%, 38.4%] | 27.7% [22.2%, 33.2%] | 42.2% [36.2%, 48.3%] |
| C | L300 | `claude-sonnet-5-5` | p3 | -5.0% [-9.1%, -0.8%] | 178.9 [162.4, 196.1] | -10.3% [-14.8%, -6.1%] | 61.3% [55.6%, 66.9%] | 40.1% [34.5%, 45.8%] | 57.5% [51.9%, 63.3%] |
| E (partial) | L300 | `claude-sonnet-5-5` | p4 | n/a | n/a | n/a | n/a | n/a | n/a |
| F | L300 | `claude-sonnet-5-6` | p3 | 29.9% [24.9%, 34.9%] | 228.5 [207.9, 249.7] | 25.2% [18.7%, 30.8%] | 24.7% [20.0%, 29.8%] | 35.5% [30.1%, 41.0%] | 48.8% [43.1%, 54.7%] |
| G (partial) | the sample | `claude-sonnet-5-6` | p3 | n/a | n/a | n/a | n/a | n/a | n/a |
| H | L300 | `claude-opus-5-6` | p3 | 3.6% [-0.2%, 7.5%] | 157.7 [142.5, 173.2] | 0.3% [-4.0%, 4.2%] | 49.3% [43.7%, 55.0%] | 49.0% [43.3%, 55.0%] | 65.0% [59.7%, 70.3%] |
| I | the sample | `claude-opus-5-6` | p3 | 23.3% [16.9%, 30.2%] | 80.5 [71.2, 90.0] | 13.9% [10.1%, 18.0%] | 30.8% [25.5%, 36.0%] | 40.8% [34.9%, 46.8%] | 54.6% [48.5%, 60.6%] |

Differences, paired:

| Comparison | Set | Metric | Difference | 95% interval | Verdict |
|---|---|---|---|---|---|
| D minus A | the sample | Mean relative bias | -1.3% | [-4.3%, 1.5%] | not distinguished |
| D minus A | the sample | MAE (kcal) | -1.5 | [-5.2, 2.1] | not distinguished |
| D minus A | the sample | Median relative error | -1.3% | [-5.4%, 4.5%] | not distinguished |
| D minus A | the sample | Under-estimated | -1.3% | [-4.2%, 1.6%] | not distinguished |
| D minus A | the sample | Within 20% | -0.5% | [-4.2%, 3.1%] | not distinguished |
| D minus A | the sample | Within 30% | -0.2% | [-3.8%, 3.5%] | not distinguished |
| E minus C | L300 | Mean relative bias | n/a | n/a | n/a |
| E minus C | L300 | MAE (kcal) | n/a | n/a | n/a |
| E minus C | L300 | Median relative error | n/a | n/a | n/a |
| E minus C | L300 | Under-estimated | n/a | n/a | n/a |
| E minus C | L300 | Within 20% | n/a | n/a | n/a |
| E minus C | L300 | Within 30% | n/a | n/a | n/a |
| F minus C | L300 | Mean relative bias | 34.9% | [32.5%, 37.2%] | positive |
| F minus C | L300 | MAE (kcal) | 49.6 | [28.4, 70.5] | positive |
| F minus C | L300 | Median relative error | 35.5% | [30.9%, 39.9%] | positive |
| F minus C | L300 | Under-estimated | -36.6% | [-42.2%, -31.0%] | negative |
| F minus C | L300 | Within 20% | -4.6% | [-13.1%, 4.0%] | not distinguished |
| F minus C | L300 | Within 30% | -8.7% | [-16.5%, -0.7%] | negative |
| G minus A | the sample | Mean relative bias | n/a | n/a | n/a |
| G minus A | the sample | MAE (kcal) | n/a | n/a | n/a |
| G minus A | the sample | Median relative error | n/a | n/a | n/a |
| G minus A | the sample | Under-estimated | n/a | n/a | n/a |
| G minus A | the sample | Within 20% | n/a | n/a | n/a |
| G minus A | the sample | Within 30% | n/a | n/a | n/a |
| H minus C | L300 | Mean relative bias | 8.6% | [6.2%, 11.0%] | positive |
| H minus C | L300 | MAE (kcal) | -21.2 | [-33.0, -9.2] | negative |
| H minus C | L300 | Median relative error | 10.6% | [7.2%, 14.1%] | positive |
| H minus C | L300 | Under-estimated | -12.0% | [-17.2%, -6.9%] | negative |
| H minus C | L300 | Within 20% | 8.9% | [3.2%, 14.7%] | positive |
| H minus C | L300 | Within 30% | 7.5% | [1.9%, 13.0%] | positive |
| I minus A | the sample | Mean relative bias | -7.2% | [-12.8%, -1.6%] | negative |
| I minus A | the sample | MAE (kcal) | -20.9 | [-28.9, -12.8] | negative |
| I minus A | the sample | Median relative error | -11.0% | [-15.3%, -1.4%] | negative |
| I minus A | the sample | Under-estimated | -3.5% | [-8.6%, 1.7%] | not distinguished |
| I minus A | the sample | Within 20% | 12.6% | [6.1%, 19.1%] | positive |
| I minus A | the sample | Within 30% | 12.2% | [5.6%, 18.8%] | positive |
| H minus F | L300 | Mean relative bias | -26.3% | [-28.6%, -24.0%] | negative |
| H minus F | L300 | MAE (kcal) | -70.8 | [-88.1, -53.4] | negative |
| H minus F | L300 | Median relative error | -24.9% | [-28.7%, -20.6%] | negative |
| H minus F | L300 | Under-estimated | 24.6% | [19.7%, 29.7%] | positive |
| H minus F | L300 | Within 20% | 13.5% | [6.3%, 20.7%] | positive |
| H minus F | L300 | Within 30% | 16.2% | [9.8%, 22.5%] | positive |

### The prompt decision

| Part | Value | Bound | Holds |
|---|---|---|---|
| D records | 300 | 300 | yes |
| D not valid | 6 | at most 15 | yes |
| E records | 0 | 300 | no |
| E not valid | 300 | at most 15 | no |
| sample bullet |  | D minus A's mean relative bias excludes 0, D's is smaller in size, D's MAE is not above A's | no |
| L300 bullet |  | E minus C: low of the mean relative bias at least -0.03, high of the MAE at most 10 kcal | no |

Decision: p4 is not adopted, E was not called; X is p3.

### The model decision on `claude-sonnet-5-6`

| Part | Value | Bound | Holds |
|---|---|---|---|
| F records | 300 | 300 | yes |
| F not valid | 1 | at most 15 | yes |
| F above 60 s | 0 | at most 3 | yes |
| G records | 0 | 300 | no |
| G not valid | 300 | at most 15 | no |
| G above 60 s | 0 | at most 3 | yes |
| L300 bullet |  | F minus C: high of the MAE below 0; F's mean relative bias not above C's in size | no |
| sample bullet |  | G minus A: high of the MAE at most 15 kcal, high of the mean relative bias at most 0.12; low of G's own mean relative bias at least -0.15 | no |
| price per meal (USD) | 0.0043 | at most 0.020 for the default | yes |

Decision: claude-sonnet-5-6 does not qualify, G was not called.

### The model decision on `claude-opus-5-6`

| Part | Value | Bound | Holds |
|---|---|---|---|
| H records | 300 | 300 | yes |
| H not valid | 0 | at most 15 | yes |
| H above 60 s | 0 | at most 3 | yes |
| I records | 300 | 300 | yes |
| I not valid | 1 | at most 15 | yes |
| I above 60 s | 0 | at most 3 | yes |
| L300 bullet |  | H minus C: high of the MAE below 0; H's mean relative bias not above C's in size | yes |
| sample bullet |  | I minus A: high of the MAE at most 15 kcal, high of the mean relative bias at most 0.12; low of I's own mean relative bias at least -0.15 | yes |
| price per meal (USD) | 0.0079 | at most 0.020 for the default | yes |

Decision: claude-opus-5-6 qualifies at 0.0079 USD per meal.

### The outcome for the app

| Part | Value | Bound | Holds |
|---|---|---|---|
| H minus F: high of the MAE | -53.3798 | below 0 for claude-opus-5-6 before claude-sonnet-5-6 when both could be the default | yes |

The app: claude-opus-5-6 may become the default.

Run date 2026-12-23.
