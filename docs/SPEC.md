# Specification

The plan is in TASKS.md. The reasons behind choices are in DECISIONS.md (D001 to D030).

## Purpose

plate-tally is an iOS app for one person's daily use. It does two things.

1. It estimates the energy of a meal from a photo. A hosted model lists the foods, the user corrects the list, the app adds up the energy. The user can also make an item from the energy on a food label (R27).
2. It estimates daily energy expenditure and shows it next to the day's intake.

The app reports numbers only. It sets no weight goal, computes no deficit and gives no advice (D004).

## Scope

- Platform: iOS 26.0 or later, iPhone only, native SwiftUI (D010).
- Distribution: TestFlight, one user. Builds run on hosted macOS runners.
- Model: Claude Sonnet 5.5 (claude-sonnet-5-5), from Anthropic, with the item-list prompt the evaluation calls P2 (D001, D002, D009). The app calls one model and uses the measured prompt.
- Interface languages: Chinese (the default) and English, chosen in settings and applied at once. The three-part error texts (R26) are in English (D015).
- Out of scope: weight goals, deficit, advice, accounts, a server of our own, analytics, other vendors' models, a food table (D011).

## Requirements

### Analysis of a meal

- R1. The user takes a photo or picks one from the photo library.
- R2. Before sending, the app resizes the photo to 1024 px on the long side and re-encodes it as JPEG. A photo whose long side is under 1024 px is not enlarged.
- R3. The sent image carries no metadata (location, time, device).
- R4. One analysis is one request: the image and a fixed prompt. The app never sends the profile or past records.
- R5. The response must be a JSON object with one key, `items`: a list of at most 20 objects with exactly the keys `name`, `grams`, `kcal`. `name` is a string of 1 to 100 Unicode scalars after surrounding whitespace is removed. `grams` is a number from 1 to 2,000. `kcal` is a number from 0 to 5,000.
- R6. Validation rejects. Before parsing, a reply that begins with `<think>`, then only space, tab, LF or CR, then `</think>`, loses that block and any of those characters after it, once. Then surrounding whitespace and one surrounding code fence are removed. Nothing else is repaired, trimmed or guessed. A response that fails R5 is shown as an error with its reason code (D012, D026).
- R7. The app never retries on its own. A new call happens only when the user asks.
- R8. Each item keeps the kcal that the model gave for its grams. The meal's energy is the sum of its items. The app has no food table (D011).
- R9. The kcal of an item is the model's estimate until the user types another number. The screen marks the kcal of items, meals and the day as estimates with the sign ≈; a figure of exactly 0 shows as 0 kcal without it (D015). In the form of an existing item the sign stands before the energy until the user types in it.
- R10. The user can rename an item, change its grams or its kcal, delete it and add one. An added item needs a name, grams and kcal. Every edit recomputes the meal locally and makes no call. A change of the grams scales the kcal of the item in proportion, and a change whose scaled kcal fall outside the bounds is refused. An edit keeps the bounds of R5, the limit of 20 items included.
- R11. Saving stores the record: an id, date, time and items (name, grams, kcal). The meal total is the sum of its items. The photo is not stored.
- R12. The user can edit or delete a stored record. Totals follow.

### Expenditure and day view

- R13. The profile holds height (cm), weight (kg), sex (female or male) and age (years), plus one of four activity factors.
- R14. Estimated daily expenditure = REE times the activity factor, with REE from the Mifflin-St Jeor equation (see Energy).
- R15. The day view shows each meal, the day's intake and the estimated expenditure. It shows no difference between them and no target. The day view opens on today.
- R16. Expenditure is marked as an estimate with the sign ≈.

### Cost and limit

- R17. After each call whose response has `usage` fields the app shows its cost in USD, computed from those fields and the price table.
- R18. The app shows cost totals per day and per month.
- R19. The daily call limit defaults to 30 and is set in settings from 1 to 100. At the limit the app refuses a new analysis and says the limit and the count. Browsing and editing stay available.
- R20. The user types the API key in settings. The app stores it in the keychain. Without a key the app refuses an analysis and says that a key is missing.

### Non-functional

- R21. Only the analysis of a new photo needs the network. Energy, browsing and editing records, recomputation after edits and cost totals work offline.
- R22. The only network destination the app contacts is the Anthropic API. There is no analytics and no account. The measurement build (D027), a second app for the measurement of amendment 4, contacts only huggingface.co and the hosts under hf.co that it redirects to, for the two model files, and storage.googleapis.com, for the dish images, over Wi-Fi only.
- R23. The key is stored only in the keychain and is sent only to the Anthropic API. It is never written to a record, a log, a file or a build.
- R24. The Swift package builds and its tests pass on Linux, without network and without a key. No test and no CI job calls a paid API.
- R25. Energy is a pure function of its inputs. The same input gives the same output.
- R26. An error message states what happened, what was expected and what was seen.

### Energy on labels

- R27. A converter turns the energy on a food label into one item, at 4.18 kJ per kcal (D018). It takes the energy of a serving and its grams, or the energy per 100 g and the grams eaten, in kJ or kcal. The item joins the latest meal of today or starts a new meal at the current time. The item form also takes its energy in kJ. An item stores kcal without rounding, keeps the bounds of R5 and carries ≈ like every item (R9). A conversion makes no call.

### History

- R28. A history lists each day that has a meal, newest first, with its number of meals and its intake. A day opens in the day view. The history shows no expenditure, no difference and no target.

## Flow

```
photo -> resize 1024 px long side -> JPEG -> request to the model
      -> items with grams and kcal -> validation (R5, R6)
      -> user edits (local, no call)
      -> store record
```

A failed validation ends the flow at an error. Edits and the stored record need no network.

## Energy

Mifflin et al. 1990 (Am J Clin Nutr 51:241-247), kcal per day, weight w in kg, height h in cm, age a in years. The coefficients are the rounded form given in the abstract:

```
REE male   = 10 w + 6.25 h - 5 a + 5
REE female = 10 w + 6.25 h - 5 a - 161
```

Activity factors (D003):

| Choice   | Factor |
|----------|--------|
| At home  | 1.40   |
| Light    | 1.55   |
| Moderate | 1.75   |
| Heavy    | 2.00   |

Test vector: male, 70 kg, 175 cm, 30 years, Light. REE 1648.75. Expenditure 2555.5625.

Energy rejects a height, weight or age of 0 or below with an error that names the field and the value.

## Food data

The app has no food table. The energy of an item is the model's estimate or the number the user typed (D011).

## Cost

Cost of a call = input_tokens times input price plus output_tokens times output price, each price per million tokens, from the response's `usage` fields.

| Model             | Input USD per million | Output USD per million |
|-------------------|-----------------------|------------------------|
| Claude Sonnet 5.5 | 2.00                  | 10.00                  |

Source: vendor pricing page, read 2026-11-22. The prices live in one table in the Cost module with the date they were read.

- A call is costed, logged and counted against the daily limit when its response has a `usage` object with input_tokens and output_tokens, each 0 or more, whatever its status and whatever else is wrong with it. What is wrong is shown as an error with its reason code. A response without one is neither costed nor logged.
- A call counts against the daily limit from before its request leaves. When it ends without usage, such as after a timeout or a cancel, it stops counting.
- Day and month are local calendar day and month.

## Architecture

Logic lives in a Swift package at the repository root (Package.swift, Sources/, Tests/) with no UI code. Two SwiftUI app targets in App/ sit on top: the app, and the measurement build of amendment 4 (D027).

| Module     | Content                                                                   |
|------------|---------------------------------------------------------------------------|
| Core       | Shared types: food item, meal, limits, dates, errors, energy units, number fields, stored files. No dependencies. |
| Energy     | Mifflin-St Jeor, activity factors.                                        |
| Estimation | Request, JPEG check (R2, R3), reply parsing and validation (R5, R6).      |
| Ledger     | Meal records, daily totals, edit and recompute, the forms of an item and of the converter. |
| Cost       | Price table, per-call cost from usage, day and month totals, call limit.  |
| Tally      | State of the app: meals, call log and settings in their files, clock, one analysis, transport seam (D015). |
| PhoneRun   | The measurement build's logic: the cell's files and dishes, downloads, the order of calls, stop rules, records, run file, export manifest, screen texts. |

Every other module uses Core. Tally uses all the others but PhoneRun. PhoneRun uses Estimation, and only the measurement build links it.

The app target holds what needs the platform: the screens (day view, history of days, photo capture or pick, analysis, item list with editing, converter, settings for language, key, profile, activity factor and call limit), the design (D017), the string catalogs of the two languages, photo resizing and JPEG encoding, the HTTPS request through URLSession (no cache on disk, no cookie stored or sent, no redirect followed, 60 s for the whole call), and the keychain.

Build and release:

- The project file is generated in CI from a text spec, App/project.yml. It is never committed (D008). The generator is XcodeGen, pinned by version and checksum (D010).
- CI on Linux runs the repository checks and the package tests.
- CI on a hosted macOS runner builds the app and its tests for an iPhone simulator, archives the app for a device without signing, and runs the app's unit and UI tests and the package tests on the simulator (D016). A run started by hand can also sign both apps and check them, or upload them to TestFlight; a push never signs (D028).
- The same job builds the measurement build (App/PhoneRun, D027), a second app built to run amendment 4 on the author's phone, a measurement stopped before it ran (D029): it builds that app and its tests for the simulator, runs its unit and UI tests, checks the export its unit tests write with the PC importer, and archives it for a device without signing. The job fails when the llama binary in either unsigned archive differs from the device binary of the llama.cpp b12927 release.
- No model API key is ever in the repository, a workflow or a build (D007). Signing and upload use the team's App Store Connect key from the repository's secrets (D028).

## Privacy

Leaves the device, to the Anthropic API, once per analysis:

- the resized JPEG photo,
- the fixed prompt,
- the API key, as the credential of that request.

No profile, record or other setting is sent. The profile, activity factor, meal records, cost log, call limit and interface language are three files in Application Support. The system backs that folder up by default, and the app does not exclude the files, so the device's backups include them. The key is sent in no other request. Its keychain item is for this device only and does not move to a new device.

While the app is not active, a blank cover in the background colour lies over the analysis and the draft meal, the screens that show the photo, to keep the photo out of the picture of the screen that the system keeps for the app switcher.

What Anthropic does with the photo is governed by its terms for the API. This project has no control over it. Do not photograph anything you do not want sent.

The measurement build (D027) is a second app. It holds no key and no profile, meal or photo of the author's. When the author presses Start, it downloads the two model files of amendment 4 from huggingface.co, following a redirect only to a host under hf.co, and the 310 dish images of the trial and the sample from the public Nutrition5k bucket at storage.googleapis.com. It downloads over Wi-Fi only, not over a personal hotspot or a network in Low Data Mode; without such a network a download waits. Each request asks for one of these files and carries the headers the system adds by default, among them a user agent that names the app, its build number and the versions of the system's network library and kernel. These hosts see that, the phone's IP address and which files it asks for. The downloads, 3,831,772,502 bytes, stay in Application Support/PhoneRun/downloads, excluded from the device's backups, until the app is deleted. Its records and run file stay in Application Support/PhoneRun/run, which the backups include, and otherwise leave the phone only when the author exports them through the share sheet.
