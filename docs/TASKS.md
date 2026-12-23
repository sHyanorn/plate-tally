# Tasks

## Working practices

- Write a plan before each milestone.
- One commit per task. Conventional Commits, in English.
- Check the task off here in the same commit.
- Record each decision in DECISIONS.md.
- A task is done when the checks in CLAUDE.md pass and the behaviour matches SPEC.md.

## M0 Accuracy evaluation

Question: which hosted model, if any, is accurate and cheap enough for daily use. The plan is in evaluation-protocol.md.

Registered before any paid call:

- [x] M0.1 Licence (MIT), repository rules, string check script and its tests.
- [x] M0.2 Specification, tasks, decisions.
- [x] M0.3 Evaluation protocol registered, with the evaluation code and its tests.

Run and decide:

- [x] M0.4 Run the evaluation. The evaluation's cost is capped at 3.50 USD by its stop rule; the key's workspace has a monthly spend limit of 5 USD.
- [x] M0.5 Score the raw records and publish the results.
- [x] M0.6 Decide the model and go or no-go. Record it in DECISIONS.md with its date, stating that the results had been seen.
- [x] M0.7 Measure two open-weight models chosen to fit a phone under amendments 1 to 3 (D020, D021, D023) and record the outcome (D022, D024).

## Gate

The half of G2 that needs no paid account comes first, so the build route is known to work early. M1 does not depend on the account. Signing and upload (G2.3) come after G1.

- [x] G1 Enrol in the platform's paid developer programme.
- [x] G2 Smoke test of the upload route: a minimal app built on a hosted macOS runner and uploaded to TestFlight.
  - [x] G2.1 Minimal app and its project spec.
  - [x] G2.2 Unsigned build and archive on a hosted macOS runner.
  - [x] G2.3 Signing and upload to TestFlight (needs G1). Export run 47780601019, upload run 47790666022: build 36.1 of both apps, both VALID.

## M1 Logic as a Swift package, tested on Linux

No UI code. Each module has tests that run on Linux without network. M1.4 (FoodData) and M1.7 (table generator) moved to M4 by D011.

- [x] M1.1 Core: food item, meal, limits, dates, errors.
- [x] M1.2 Energy: Mifflin-St Jeor, activity factors, the test vector in SPEC.md.
- [x] M1.3 Estimation: request building, response parsing and validation (R5, R6).
- [x] M1.5 Ledger: meal records, daily totals, edit and recompute.
- [x] M1.6 Cost: price table, per-call cost from usage, day and month totals, call limit.
- [x] M1.8 CI on Linux: repository checks and package tests.

## M2 Interface and CI

- [x] M2.1 Screen: capture or pick a photo, turn it upright, resize, JPEG, request.
- [x] M2.2 Screen: item list with editing.
- [x] M2.3 Screen: day view with intake and expenditure.
- [x] M2.4 Screen: settings for language, key, profile, activity factor and call limit.
- [x] M2.5 Extend App/project.yml with the Swift package and the screens.
- [x] M2.6 Extend the hosted macOS build in CI to build and test the screens (D016).
- [x] M2.7 Design: one accent colour and the price tag on the screens of the app (D017).
- [x] M2.8 Energy converter and kJ in the item form (R27, D018).

## M3 First installable build

- [x] M3.0 App icon. In build 36.1 of both apps (run 47790666022).
- [x] M3.1 Signing of the full app, reusing G2.3. Build 36.1 (run 47790666022).
- [x] M3.2 Upload of the full app to TestFlight from CI, reusing G2.3. Build 36.1, VALID (run 47790666022).
- [ ] M3.3 Beta test group.
- [x] M3.4 Install on the author's device. Build 36.1, installed on 2026-12-07.
- [ ] M3.5 First week of use: notes on errors, cost and corrections.
- [x] M3.6 Fixes after the first use of build 36.1 (D030).
  - [x] M3.6.1 Today on the start screen and a history of the days in place of the date picker (R28).
  - [x] M3.6.2 The photo source chosen from a menu on the Add meal button.
  - [x] M3.6.3 The time of a meal without the toolbar's shared glass.

## M4 Later ideas

Not commitments.

- Chinese food composition data. Check the licence first.
- A reference object in the photo for scale.
- Compare the model's list with weighed meals.
- A food table from USDA FoodData Central (Foundation Foods and SR Legacy, public domain) with name matching that returns no weak match, as postponed in D011. Checked on 2026-11-23 in the downloads of 2026-10-29 and 2018-04: SR Legacy has kcal in nutrient id 1008 for all 7,793 foods. Foundation Foods has it in id 2048 (Atwater specific factors) for 313 of 498 foods, in id 2047 (Atwater general factors) for 399, and in id 1008 for 135, of which 31 have only that one; 68 have none. Take 2048, else 2047, else 1008.

## M5 On-device model

Question: whether Qwen3.5-4B, which met the bar of D020 on a PC (D024), works on the author's phone. The app keeps the hosted model until a measurement on that phone shows it does.

Stopped on 2026-12-07 before the measurement on the phone ran; the app calls the hosted model only (D029). The measurement app and the on-device code were removed on 2026-12-11, except the client's two files and its prompt in App/LocalModel, which amendment 4 names by SHA-256; D024 to D029, amendment 4 and the evaluation keep the record (D034).

- [ ] M5.1 Plan of the milestone, ending in a measurement on that phone.
- [x] M5.2 Reply handling in the package: remove a leading empty thinking block (amendment 3), and judge the 1,200 recorded P2 replies of four cells as the evaluation did.
- [ ] M5.3 Local client: the llama.cpp b12927 calls in one C file, reproducing recorded replies of qwen3.5-4b-q4_k_m-a3 byte for byte on the PC.
- [ ] M5.4 Link llama.cpp b12927 in the app (the release XCFramework for the device, a simulator slice built from the same commit by its build script) and build it on the hosted macOS runner; record the size it adds and the SHA-256 of each slice.
- [x] M5.5 Smoke run on the hosted macOS runner: the CPU path on trial dishes, compared with the PC records (the runner's paravirtual GPU cannot run the model).
- [x] M5.6 Measurement build: model and image download with SHA-256 checks, the run with its stop rules and resumption, records in the format of eval/raw, export as one file.
- [x] M5.7 Amendment 4: the phone cell, its trial, bar, usability condition and stop rules, approved by the owner before the run.
- [x] M5.8 Increased memory limit capability in the App ID and the signing profiles (needs G1). The signed measurement app carries the entitlement and the app does not (runs 47780601019 and 47790666022).
- [ ] M5.9 Trial and run on the author's device; records into eval/trial and eval/raw (needs M3.2, M5.7 and M5.8). Stopped by the owner on 2026-12-07 (D029).
- [ ] M5.10 Score and publish the phone cell; record whether the app offers the model and which model is the default (DECISIONS). Stopped by the owner on 2026-12-07 (D029).
- [ ] M5.11 If offered: model choice in settings, download on Wi-Fi with resume and SHA-256 check, licence notices, refusals when the model cannot run. Stopped by the owner on 2026-12-07 (D029).

## M6 Second hosted model

Question: whether Kimi K3.1 Pro (Moonshot AI), on Moonshot AI's platform for mainland China, meets the bar of D020 against Claude Sonnet 5.5 with P2 (amendment 5, D031). The app adds it only if it does and a decision chooses it.

- [x] M6.1 Amendment 5 and D031, registered before any call with a key.
- [x] M6.2 Evaluation code of the cell: the request, the cost in CNY, rules 12 and 13, the trial check, and the check that the published cells keep their counts.
- [x] M6.3 Trial: 11 calls; records into eval/trial.
- [x] M6.4 Run on the 300 sample dishes; records into eval/raw.
- [x] M6.5 Score and publish the cell; record the outcome in DECISIONS.
- [x] M6.6 If the bar is met and a decision chooses it: the model in the app's settings.

## M7 Dish description

- [x] M7.1 An optional dish description goes with the photo: the photo waits for a tap on Analyze, the text follows the prompt as data, and a request without it stays the measured one (R29, D036).
- [x] M7.2 The dish description, made exact: what the app does not store, brackets that look like `<` and `>` and format characters in the cleaning, and one request per tap when the screen comes back (R29, D037).

## M8 Daily use

The review of d24b9b0 for daily use; the owner chose its changes A1, A2 with A4, and A5 on 2026-12-16.

- [x] M8.1 Today offers the camera, the photo library and the converter at once (A1, D048).
- [x] M8.2 Meal cards lead with time, count and energy; history dates show whole with the year; no ≈ before 0 in the item form (A5, D049).
- [x] M8.3 The draft leads with its items and a small photo, the meal total stays in sight beside the save key or the title, and the question of a delete names the meal (A4, D050).
- [x] M8.4 The grams of an item are typed in its row, with Revert, the total and the save key on the keys, and a stored meal holds them until Save changes (A2, D051).

## M9 Large meals

Question: whether prompt P3 or a linear de-compression of the total (dc) reduces Claude Sonnet 5.5's under-estimate of dishes of at least 450 kcal, with an MAE on the sample at most 15 kcal above P2's and an MAE on L300 not above P2's (amendment 6, D053).

- [x] M9.1 Amendment 6 and D053, with the pool of large dishes, L300 and P3, registered before any call.
- [x] M9.2 Evaluation code: dc, the run with rules 14 and 15 and the trial check, and the scoring with the guard and the decision.
- [x] M9.3 Trial: 11 calls of P3; records into eval/trial.
- [x] M9.4 Run of cells B, C and A; records into eval/raw.
- [x] M9.5 Score and publish; record the outcome in DECISIONS.
- [x] M9.6 If a variant is adopted: its prompt or dc in the app, with its own decision.

## M10 Export

- [x] M10.1 Export in settings: meals.json and a CSV of the daily totals through the share sheet (R30, D056).
- [x] M10.2 Restore from file in settings: an exported meals file replaces the meals after a confirmation (R31, D057).

## M11 Manual entry

- [x] M11.1 Items typed by hand may leave out the name, and per serving the grams; the converter starts on a new meal (R10, R27, D058).

## M12 Small portions, Claude Sonnet 5.6 and Claude Opus 5.6

Question: whether prompt P4 cuts Claude Sonnet 5.5's over-estimate on the sample and keeps P3's gain on L300, and whether Claude Sonnet 5.6 or Claude Opus 5.6, sent the prompt that question leaves to the app, estimates L300 better without doing worse on the sample, at a price per meal the app can make its default (amendment 7, D059).

- [x] M12.1 Amendment 7 and D059, with P4, registered before any call.
- [x] M12.2 Evaluation code: run-a7 with the three requests, rule 16, the trial checks and the early ends, and the scoring of every decision.
- [x] M12.3 Stage 1: trial of 11 calls of P4, then cells D and E; records into eval/trial and eval/raw. P4 is not adopted; E was not called.
- [x] M12.4 Stage 2: trial of 11 calls of Claude Sonnet 5.6, then cells F and G. It does not qualify; G was not called.
- [x] M12.5 Stage 3: trial of 11 calls of Claude Opus 5.6, then cells H and I. It qualifies at 0.0079 USD per meal.
- [x] M12.6 Score and publish; record the outcomes in DECISIONS. 1,233 calls, 5.04 USD (D060).
- [x] M12.7 If P4 is adopted or a new model qualifies: the change in the app, with its own decision. Claude Opus 5.6 replaces Claude Sonnet 5.5 (D061).
