# plate-tally

plate-tally is an iOS app for one person's daily use. It estimates the energy of a meal from a photo and shows the estimated daily energy expenditure next to it. It reports numbers only: no weight goal, no deficit, no advice.

## How it works

1. Photograph a meal. You can type what the dish is before the analysis starts (R29). The app resizes the photo to 1024 px on the long side and sends it, with that text, to a hosted model: Claude Opus 5.6 (Anthropic), the default, or Kimi K3.1 Pro (Moonshot AI), on Moonshot AI's platform for mainland China, chosen in settings (D032, D061). Each model gets the prompt it was measured with (D055).
2. The model lists the visible foods with gram weights.
3. You correct the list: names, grams and kcal. The energy of the meal is the sum of the items, added up on the device and marked as an estimate. A change of the grams scales the kcal of that item in proportion. There is no food table (D011). Energy can also be typed in kJ, and a converter turns the kJ or kcal on a label, per serving or per 100 g, into an item at 4.18 kJ per kcal (D018).
4. Expenditure comes from the Mifflin-St Jeor equation times one of five activity factors.

You pay for model calls, per call, with your own API key for the chosen model. The app shows the cost of each call, in USD for Claude Opus 5.6 and in CNY for Kimi K3.1 Pro, and enforces one daily call limit over both (default 30). Each key is stored only in the keychain and is sent only to its own provider's API as the request credential. There is no server and no account. The meals stay on the phone; Export in settings hands them, with a CSV of each day's totals, to the share sheet (D056), and Restore from file puts the meals of that export in place of those on the phone, after a reinstall or on a new phone (D057). Requirements are in [docs/SPEC.md](docs/SPEC.md).

## State

The app is installed through TestFlight. Milestones and open tasks are in [docs/TASKS.md](docs/TASKS.md), and the reason for each choice is in [docs/DECISIONS.md](docs/DECISIONS.md).

## Evaluation

Question: which model and prompt estimate the energy of a plate from one photo most accurately, at a price that suits daily use?

Claude Opus 5.6 with prompt P3 has the lowest error on both sets of dishes: 80.5 kcal on average on the sample and 157.7 kcal on L300, the large dishes. The app uses it by default, at 0.0079 USD per meal, about twice the price of Claude Sonnet 5.5 before it (D060, D061).

| Model | Prompt | MAE, sample (kcal) | Bias, sample | MAE, L300 (kcal) | Bias, L300 | Price per meal | In the app |
|---|---|---|---|---|---|---|---|
| Claude Opus 5.6 | P3 | 80.5 | +23.3% | 157.7 | +3.6% | 0.0079 USD | yes, the default |
| Kimi K3.1 Pro | P2 | 112.6 | +28.2% | | | 0.0247 CNY | yes, in settings |
| Claude Sonnet 5.5 | P3 | 101.3 | +30.6% | 178.9 | -5.0% | 0.0040 USD | until D061 |
| Claude Sonnet 5.5 | P4 | 99.8 | +29.3% | | | 0.0038 USD | no |
| Claude Sonnet 5.5 | P2 | 92.3 | +15.7% | 195.2 | -13.2% | 0.0039 USD | until D054 |
| Claude Sonnet 5.6 | P3 | | | 228.5 | +29.9% | 0.0043 USD | no |
| Claude Haiku 5.5 | P2 | 121.4 | +36.1% | | | 0.0002 USD | no |
| Qwen3.5-4B, on a PC | P2 | 109.1 | +3.8% | | | none | no |
| Gemma 4 E2B, on a PC | P2 | 199.8 | +87.1% | | | none | no |

The sample is 300 dishes of the Nutrition5k dataset, and L300 is 300 more of at least 450 kcal. MAE is the mean absolute error, and bias the mean relative bias over the dishes of at least 50 kcal. An empty cell was not measured. P2 asks for a list of every food, P3 adds the cues of a portion's size and the added fat and sugar, and P4 adds a line on small portions. The price for a Claude model is the mean over the sets it was measured on, with the image tokens of the app's photo; the price for Kimi K3.1 Pro is the mean of its measured calls, with the dataset's smaller images.

Limits: the plates come from cafeterias in California under a fixed overhead camera, with one reply per dish. The numbers do not carry over to phone photos or home cooking. Claude Opus 5.6 still under-estimates the largest meals, by about 17% from 671 to 1,324 kcal (D060), and over-estimates small ones: by 31% on average for the dishes of 86 to 245 kcal in the sample.

More: the [protocol](docs/evaluation-protocol.md), written before any call; its [amendments](docs/evaluation-amendments.md); the [results](docs/evaluation-results.md) with every interval; and the [decisions](docs/DECISIONS.md).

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
- Photos, and a dish description when you type one, leave the device and go to Anthropic, which keeps them for at least 30 days, or with Kimi K3.1 Pro chosen to Moonshot AI, whose terms let it use them to improve its service. See the privacy section of [docs/SPEC.md](docs/SPEC.md).

## Licence

MIT. See [LICENSE](LICENSE).
