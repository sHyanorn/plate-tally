# plate-tally

plate-tally is an iOS app for one person's daily use. It estimates the energy of a meal from a photo and shows the estimated daily energy expenditure next to it. It reports numbers only: no weight goal, no deficit, no advice.

## How it works

1. Photograph a meal. You can type what the dish is before the analysis starts (R29). The app resizes the photo to 1024 px on the long side and sends it, with that text, to a hosted model: Claude Sonnet 5.5 (Anthropic), the default, or Kimi K3.1 Pro (Moonshot AI), on Moonshot AI's platform for mainland China, chosen in settings (D032). Each model gets the prompt it was measured with (D055).
2. The model lists the visible foods with gram weights.
3. You correct the list: names, grams and kcal. The energy of the meal is the sum of the items, added up on the device and marked as an estimate. A change of the grams scales the kcal of that item in proportion. There is no food table (D011). Energy can also be typed in kJ, and a converter turns the kJ or kcal on a label, per serving or per 100 g, into an item at 4.18 kJ per kcal (D018).
4. Expenditure comes from the Mifflin-St Jeor equation times one of five activity factors.

You pay for model calls, per call, with your own API key for the chosen model. The app shows the cost of each call, in USD for Claude Sonnet 5.5 and in CNY for Kimi K3.1 Pro, and enforces one daily call limit over both (default 30). Each key is stored only in the keychain and is sent only to its own provider's API as the request credential. There is no server and no account. The meals stay on the phone; Export in settings hands them, with a CSV of each day's totals, to the share sheet (D056), and Restore from file puts the meals of that export in place of those on the phone, after a reinstall or on a new phone (D057). Requirements are in [docs/SPEC.md](docs/SPEC.md).

## State

M0, the accuracy evaluation, is complete. The protocol was registered before any call, and the run is scored in [docs/evaluation-results.md](docs/evaluation-results.md). The lowest mean absolute error is 92.3 kcal (95% interval 82.0 to 103.1), from Claude Sonnet 5.5 with the prompt that lists every food, P2, with 1.7% of calls invalid. D009 chose that model and prompt and decided to go on. Amendment 6 then measured a second prompt, P3, with Claude Sonnet 5.5 only; the app sends P3 to that model and P2 to Kimi K3.1 Pro (D053, D054, D055). On 300 dishes of at least 450 kcal, P3's mean relative bias is -5.0% against P2's -13.2%, and its MAE 178.9 kcal against 195.2 kcal. On the 300 dishes of M0 its MAE is 101.3 kcal against 92.3 kcal, and its mean relative bias +30.6% against +15.7%, so it over-estimates small dishes more. The plates are from California cafeterias under a fixed overhead camera, so the numbers do not carry over to phone photos or home cooking.

To answer whether the app can work without a model API, 4-bit files of two open-weight models were then run on a PC's CPU with the same prompt and dishes (D020, D021, D023). Each was judged by one accuracy criterion: at most 15 of the 300 calls not valid, and the upper end of the 95% interval of its MAE minus Claude Sonnet 5.5's at most 30 kcal. Qwen3.5-4B (Qwen team, Alibaba Cloud) meets the criterion under amendment 3 of the protocol: 299 of its 300 calls were valid, and its MAE of 109.1 kcal (95% interval 95.2 to 123.9) is 16.8 kcal above Claude Sonnet 5.5's (95% interval of the difference 6.0 to 28.4). So its estimates are accurate enough on these 300 dishes, on a PC; that does not mean it runs on a phone, and it never ran on one. Amendment 3 removes an empty thinking block at the start of a reply. It was added after the model's first run, whose 16 replies all failed on that block, had been seen (D022), so the model was tested twice, with no statistical adjustment for the second test. Gemma 4 E2B (Google DeepMind) does not meet the criterion: its MAE is 107.5 kcal above Claude Sonnet 5.5's (95% interval 82.2 to 134.8). An on-device model with Qwen3.5-4B was planned as M5 (D024); its measurement on a phone was stopped on 2026-12-07 before it ran, and the app runs no model on the device (D029). The measurement app and the on-device code were then removed, except the client's two files and its prompt in App/LocalModel, which amendment 4 names by SHA-256 (D034).

For people in mainland China, Kimi K3.1 Pro (Moonshot AI) was measured under amendment 5 on Moonshot AI's platform for mainland China, against the same criterion (D031). It meets it: all 300 calls were valid, and its MAE of 112.6 kcal (95% interval 99.9 to 125.6) is 20.3 kcal above Claude Sonnet 5.5's (95% interval of the difference 10.9 to 29.9), so the upper end was within the 30 kcal by 0.1 kcal. It overestimates, by 40.8 kcal on average (95% interval 23.3 to 58.3). The app offers it as a second model in settings, and Claude Sonnet 5.5 stays the default (D032).

M1 and M2 are done. The Swift package (Core, Energy, Estimation, Ledger, Cost, Tally) holds the logic, and CI builds and tests it on Linux. The app (App/) has the day with intake and expenditure, a history of the days with meals, the analysis of a photo, the items of a meal with their edits, a converter from label energy to an item, and settings, in Chinese and English. Only CI compiles it and runs its tests, on a hosted macOS runner (.github/workflows/ios-build.yml): it builds the app for an iPhone simulator, runs its unit and UI tests there and archives it for a device without signing. Build 36.1 of the app was installed on the author's phone through TestFlight internal testing on 2026-12-07; in the app's tests a canned reply stands in for the model. The same workflow, started by hand, signs the app and uploads it to TestFlight (D028), and its builds can go to an external TestFlight group after Beta App Review (D033). The plan is in [docs/TASKS.md](docs/TASKS.md), the reasons are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Evaluation

The models the app calls were chosen from measured accuracy and cost (D009, D032). The evaluation ran 2 models and 2 prompts on 300 dishes of the Nutrition5k dataset, 1,200 calls. The protocol was written before any call was made and is in [docs/evaluation-protocol.md](docs/evaluation-protocol.md). Amendment 1 added two open-weight models with the prompt that lists every food, run on a PC (D020). Amendment 2 ends a model's run once more than 15 of its calls are not valid (D021); Qwen3.5-4B ended after 16, so the two made 316 calls. Both amendments were approved before the first of these calls. Amendment 3 ran Qwen3.5-4B again on the 300 dishes (D023). Amendment 5 ran Kimi K3.1 Pro on the 300 dishes after a trial of 11 calls, with its cost in CNY (D031). Amendment 6 measured dishes of at least 450 kcal, which Claude Sonnet 5.5 under-estimates, with a second prompt, P3, and a correction of large totals (D053); the app sends P3 to Claude Sonnet 5.5 (D054). Amendment 7 is registered to measure P4, a prompt that keeps small portions small, with Claude Sonnet 5.5, and then Claude Sonnet 5.6 and Claude Opus 5.6 (D059); it has not run yet. The amendments are in [docs/evaluation-amendments.md](docs/evaluation-amendments.md). The results are in [docs/evaluation-results.md](docs/evaluation-results.md).

## Checks

Python 3 and uv are required, and Swift 6.3.3 from swift.org for the two Swift commands, which need no network. No check calls a paid API. The last command below prints the planned requests and the estimated cost, with no network call and no key.

```
python3 scripts/check_strings.py
python3 -m unittest discover -s scripts -p "test_*.py"
uv run --project eval ruff check eval scripts
uv run --project eval ruff format --check eval scripts
uv run --project eval pytest eval/tests
swift build
swift test
uv run --project eval python -m plate_eval run --dry-run
```

These commands build the Swift package, not the app. The app builds and its tests run in CI on a hosted macOS runner.

## Limits

- The hosted model can misname foods and misjudge portions. You correct the list.
- The evaluation uses plates from a few select cafeterias in California, USA (the dataset README's words). It says nothing about Chinese home cooking.
- The evaluation sends 640 x 480 PNG images (414 image tokens). The app sends JPEGs with a 1024 px long side (about 1,036 tokens at 4:3). The image part of the app's input is about 2.5 times the evaluation's, so its cost per call is higher and its accuracy may differ.
- Kimi K3.1 Pro was measured with one reply per dish at effort low, on the same 640 x 480 PNGs, from a PC in Australia. With the app's JPEGs its tokens, cost per call and accuracy can differ, and from mainland China its seconds per call.
- Gemma 4 E2B and Qwen3.5-4B ran on a PC's CPU, with one greedy reply per dish. On a phone, or with the sampling their model cards recommend, their replies can differ.
- Expenditure is an estimate from a population equation (R2 = 0.71 in the sample of 498 adults that derived it; Mifflin et al. 1990, cited in docs/SPEC.md). A person's own value can differ.
- The evaluation sent no dish description. A request with one has one more block than the measured request, and its accuracy and cost were not measured (D036).
- Photos, and a dish description when you type one, leave the device and go to Anthropic, or with Kimi K3.1 Pro chosen to Moonshot AI, whose terms let it use them to improve its service. See the privacy section of [docs/SPEC.md](docs/SPEC.md).

## Licence

MIT. See [LICENSE](LICENSE).
