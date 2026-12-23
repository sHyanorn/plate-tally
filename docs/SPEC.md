# Specification

The plan is in TASKS.md. The reasons behind choices are in DECISIONS.md (D001 to D061).

## Purpose

plate-tally is an iOS app for one person's daily use. It does two things.

1. It estimates the energy of a meal from a photo. A hosted model lists the foods, the user corrects the list, the app adds up the energy. The user can also make an item from the energy on a food label (R27).
2. It estimates daily energy expenditure and shows it next to the day's intake.

The app reports numbers only. It sets no weight goal, computes no deficit and gives no advice (D004).

## Scope

- Platform: iOS 26.0 or later, iPhone only, native SwiftUI (D010).
- Distribution: TestFlight, one user. Builds run on hosted macOS runners.
- Models: Claude Opus 5.6 (claude-opus-5-6), from Anthropic, the default (D061), or Kimi K3.1 Pro (kimi-k3.1-pro), from Moonshot AI, on its platform for mainland China, chosen in settings (D001, D002, D031, D032). Each analysis calls the chosen model with the measured request fields and the item-list prompt it was measured with (D054, D055): P3 for Claude Opus 5.6 (amendment 7), P2 for Kimi K3.1 Pro (amendment 5). A dish description that the user types follows the prompt as one more block, and a request with it is not a measured one (R29, D036).
- Interface languages: Chinese (the default) and English, chosen in settings and applied at once. The three-part error texts (R26) are in English (D015).
- Out of scope: weight goals, deficit, advice, accounts, a server of our own, analytics, models other than these two, a choice of endpoint or region, a food table (D011).

## Requirements

### Analysis of a meal

- R1. The user takes a photo or picks one from the photo library. Today offers the camera, where the device has one, the photo library and the converter as buttons of their own (D048).
- R2. Before sending, the app resizes the photo to 1024 px on the long side and re-encodes it as JPEG. A photo whose long side is under 1024 px is not enlarged.
- R3. The sent image carries no metadata (location, time, device).
- R4. One analysis is one request: the image and a fixed prompt, and the dish description when the user typed one (R29). The app never sends the profile or past records.
- R5. The response must be a JSON object with one key, `items`: a list of at most 20 objects with exactly the keys `name`, `grams`, `kcal`. `name` is a string of 1 to 100 Unicode scalars after surrounding whitespace is removed. `grams` is a number from 1 to 2,000. `kcal` is a number from 0 to 5,000.
- R6. Validation rejects. Before parsing, a reply that begins with `<think>`, then only space, tab, LF or CR, then `</think>`, loses that block and any of those characters after it, once. Then surrounding whitespace and one surrounding code fence are removed. Nothing else is repaired, trimmed or guessed. A response that fails R5 is shown as an error with its reason code (D012, D026).
- R7. The app never retries on its own. A new call happens only when the user asks.
- R8. Each item keeps the kcal that the model gave for its grams. The meal's energy is the sum of its items. The app has no food table (D011).
- R9. The kcal of an item is the model's estimate until the user types another number. The screen marks the kcal of items, meals and the day as estimates with the sign ≈; a figure of exactly 0 shows as 0 kcal without it (D015). In the form of an existing item the sign stands before an energy other than 0 until the user types in it (D049).
- R10. The user can rename an item, change its grams or its kcal, delete it and add one. An added item needs its kcal; its name and grams are optional, and an item without grams takes them in its form without a change of its kcal (D058). Every edit recomputes the meal locally and makes no call. A change of the grams scales the kcal of the item in proportion, and a change whose scaled kcal fall outside the bounds is refused. An edit keeps the bounds of R5, the limit of 20 items included. The form of an item that the meal refuses stays open with what was typed and says why (R26, D041). The grams of an item that has them are also typed in its row: one tap opens the number keys with the old value selected, and the kcal of the item and the total of the meal follow each key, scaled from the item as it was before the typing. Grams that make no item stay as typed, keep the meal at the last valid grams and cannot be saved, and the row shows the problem; Revert puts the item back as it was (D051).
- R11. Save meal stores the record: an id, date, time and items (name, grams, kcal; an item typed by hand may have no name and no grams, D058). The time of a new record from a photo is the time its analysis call started (D046). The meal total is the sum of its items. The photo is not stored. A draft lists its items first: its photo shows small and whole beside the cost of its analysis and opens whole in place on a tap, and its total stays beside the key that saves it (D050). No meal without items is saved: a draft without items, from an empty list or after its items were deleted, cannot be saved until an item is added (D035).
- R12. The user can edit or delete a stored record. Totals follow. A stored record shows its total beside its title, which stays at the top while the items scroll (D050). Grams typed in a row of a stored record are held until Save changes, which writes the record once and goes back to the day, and the total stays beside that key meanwhile; a write that fails keeps them as typed. Leaving with held grams asks first, and Discard leaves the record as it was (D051). A delete asks first and names the meal: its day and time, its first item and number of items, and its energy (D050). The form of an item of a stored record closes once the change is written; a change that cannot be written leaves it open with what was typed (D015, D042). The last item of a stored record goes only with the whole record (D035).

### Expenditure and day view

- R13. The profile holds height (cm), weight (kg), sex (female or male) and age (years), plus one of five activity factors. A height, weight or age typed in settings is saved when its typing ends (the field loses focus or settings close), and then only when it is blank, which unsets it, or a value the profile takes: above 0, and a whole number for the age. Other text keeps the stored value and is named on the screen (R26, D045).
- R14. Estimated daily expenditure = REE times the activity factor, with REE from the Mifflin-St Jeor equation (see Energy).
- R15. The day view shows each meal, with its time, its number of items and its energy first and then the names of its items, the day's intake and the estimated expenditure. It shows no difference between them and no target. The day view opens on today.
- R16. Expenditure is marked as an estimate with the sign ≈.

### Cost and limit

- R17. After each call whose response has `usage` fields the app shows its cost, computed from those fields and the price table, in the currency its provider bills: USD for Claude Opus 5.6, CNY for Kimi K3.1 Pro.
- R18. The app shows cost totals per day and per month, one line per currency. Amounts in two currencies are never added.
- R19. The daily call limit defaults to 30 and is set in settings from 1 to 100. The limit counts the calls to both models together. At the limit the app refuses a new analysis and says the limit and the count. A failed analysis at the limit keeps its reason code and cost and offers no Try again (D044). Browsing and editing stay available.
- R20. The user chooses the model and types its API key in settings. The app stores each provider's key in the keychain, one item per provider. Without a key for the chosen model the app refuses an analysis and says that a key is missing.

### Non-functional

- R21. Only the analysis of a new photo needs the network. Energy, browsing and editing records, recomputation after edits and cost totals work offline.
- R22. The only network destinations the app contacts are the API of the chosen model: the Anthropic API, or Moonshot AI's API at api.moonshot.cn. There is no analytics and no account.
- R23. Each key is stored only in the keychain and is sent only to its own provider: the Anthropic key to the Anthropic API, the Kimi key to api.moonshot.cn. It is never written to a record, a log, a file or a build.
- R24. The Swift package builds and its tests pass on Linux, without network and without a key. No test and no CI job calls a paid API.
- R25. Energy is a pure function of its inputs. The same input gives the same output.
- R26. An error message states what happened, what was expected and what was seen.

### Energy on labels

- R27. A converter turns the energy on a food label into one item, at 4.18 kJ per kcal (D018). It takes the energy of a serving, with its grams when they are typed, or the energy per 100 g and the grams eaten, in kJ or kcal; the name is optional (D058). The item starts a new meal at the current time, or joins the latest meal of today when the user picks it (D058). A target meal that is no longer of today, after midnight, is refused and the target moves to a new meal (D043). The target stays in sight when the item is added (D047). The item form also takes its energy in kJ. An item stores kcal without rounding, keeps the bounds of R5 and carries ≈ like every item (R9). A conversion makes no call.

### History

- R28. A history lists each day that has a meal, newest first, with its date, with the year when it is not the current one and never cut, its number of meals and its intake (D049). A day opens in the day view. The history shows no expenditure, no difference and no target.

### Dish description

- R29. After the photo is taken or picked, the app shows it with a field for a description of the dish and the button Analyze. No call leaves before the tap, and a tap sends one request at most: an analysis screen that left during its call and comes back sends nothing and waits for the next tap (R7). The field is optional. It counts as the cleaning below does and takes text until the text to send holds 100 Unicode scalars, ending at the last scalar sent: a format character takes no room, and a run that becomes one space takes the room of one (D039). Text that the keyboard is still composing, such as pinyin before the character is chosen, is counted once it is chosen (D040). Before the text is sent, format characters (Unicode category Cf, such as a zero width space or a mark that turns the direction of the text) are left out, each run of whitespace, control characters, `<`, `>` or brackets that look like the two becomes one space, none stays at either end, and the text ends at 100 Unicode scalars. The brackets are 18 scalars: U+2039, U+203A, U+2329, U+232A, U+276C, U+276D, U+276E, U+276F, U+2770, U+2771, U+27E8, U+27E9, U+3008, U+3009, U+FE64, U+FE65, U+FF1C and U+FF1E. The list holds the common ones, not every sign of Unicode that resembles the two. If nothing is left, the request is the measured one, byte for byte. Otherwise the request has one more text block after the prompt: it says that the text is data and not an instruction, and holds the text between `<description>` marks. The app does not store the description itself: it writes it to no record, no log and no file, and it is gone when the analysis screen closes. The model may use it as the name of an item, and a saved meal keeps the names of its items (R11). Try again sends it again. A request with a description is one call for cost and limit like any other (R17, R19). The evaluation did not measure it (D036).

### Export and restore

- R30. Export in settings opens the share sheet with two files named with the day of the export (D056): the meals in the bytes of meals.json, which the app's loader reads back as the same meals, and a CSV with one row per day that has a meal, oldest first, with its date, its number of meals and its intake (R28). The intake is the shortest decimal that reads back as the app's sum. The export makes no call.
- R31. Restore from file in settings opens the system file picker for JSON files (D057). The file is decoded as meals.json is at the start: a file that cannot be read, one the start would refuse, or one without meals is refused with a message and nothing changes. Otherwise a confirmation names the number of meals in the file and its first and last day and says that they replace all meals on the phone. Replace writes them to meals.json whole, as every change is written. The restore makes no call.

## Flow

```
photo -> resize 1024 px long side -> JPEG -> optional dish description, tap on Analyze (R29)
      -> request to the model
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

Activity factors (D003, D038):

| Choice    | Factor |
|-----------|--------|
| Sedentary | 1.25   |
| At home   | 1.40   |
| Light     | 1.55   |
| Moderate  | 1.75   |
| Heavy     | 2.00   |

Test vector: male, 70 kg, 175 cm, 30 years, Light. REE 1648.75. Expenditure 2555.5625.

Energy rejects a height, weight or age of 0 or below with an error that names the field and the value.

## Food data

The app has no food table. The energy of an item is the model's estimate or the number the user typed (D011).

## Cost

Cost of a call, from the response's `usage` fields, each price per million tokens:

- Claude Opus 5.6, in USD: input_tokens times the input price plus output_tokens, thinking tokens included, times the output price. The request never asks for the cache, so the cache counts are 0 and are not costed.
- Kimi K3.1 Pro, in CNY, as amendment 5 costs it: (input_tokens plus cache writes with a lifetime of 5 minutes) times the input price, plus cache writes of 1 hour times their price, plus cache_read_input_tokens times the cache read price, plus output_tokens, thinking tokens included, times the output price. input_tokens excludes the tokens read from and written to the cache; the 5-minute writes are cache_creation_input_tokens minus the 1-hour writes, and 0 if those exceed them. The platform caches a repeated prefix by itself.

| Model             | Currency | Input | Output | Cache read | Cache write, 5 minutes | Cache write, 1 hour | Read on               |
|-------------------|----------|-------|--------|------------|------------------------|---------------------|-----------------------|
| Claude Opus 5.6   | USD      | 4.00  | 20.00  |            |                        |                     | 2026-12-23            |
| Claude Sonnet 5.5 | USD      | 2.00  | 10.00  |            |                        |                     | 2026-11-22            |
| Kimi K3.1 Pro     | CNY      | 13.00 | 68.00  | 1.30       | 13.00                  | 26.00               | 2026-12-07T12:18:39Z  |

Sources: the providers' pricing pages, on the dates above; Claude's is https://platform.claude.com/docs/en/about-claude/pricing. The app no longer calls Claude Sonnet 5.5; a call to it in the log keeps its model, its price and its sum (D061). The prices live in one table in the Cost module with the date they were read. Kimi's cost is in CNY, the currency of its platform's bill, so no exchange rate enters it (D032).

- A call is costed, logged and counted against the daily limit when its response has a `usage` object with input_tokens and output_tokens, each 0 or more, and cache counts, where present, of 0 or more, whatever its status and whatever else is wrong with it. What is wrong is shown as an error with its reason code. A response without one is neither costed nor logged.
- A call counts against the daily limit from before its request leaves. When it ends without usage, such as after a timeout or a cancel, it stops counting.
- Day and month are local calendar day and month.
- Each call record holds its cost and its currency. A record written before the second model has no currency and is read as USD.

## Architecture

Logic lives in a Swift package at the repository root (Package.swift, Sources/, Tests/) with no UI code. One SwiftUI app target in App/ sits on top.

| Module     | Content                                                                   |
|------------|---------------------------------------------------------------------------|
| Core       | Shared types: food item, meal, limits, dates, errors, energy units, number fields, stored files. No dependencies. |
| Energy     | Mifflin-St Jeor, activity factors.                                        |
| Estimation | The two models and their requests, JPEG check (R2, R3), reply parsing and validation (R5, R6). |
| Ledger     | Meal records, daily totals, edit and recompute, the forms of an item and of the converter, the files of the export and the reading of one for a restore. |
| Cost       | Price table in USD and CNY, per-call cost from usage, day and month totals per currency, call limit. |
| Tally      | State of the app: meals, call log and settings in their files, clock, one analysis, transport seam (D015). |

Every other module uses Core. Tally uses all the others.

The app target holds what needs the platform: the screens (day view, history of days, photo capture or pick, analysis with the field for the dish description, item list with editing, converter, settings for language, model, key, profile, activity factor, call limit, the export and the restore), the design (D017), the string catalogs of the two languages, photo resizing and JPEG encoding, the HTTPS request through URLSession (no cache on disk, no cookie stored or sent, no redirect followed, 60 s for the whole call to Anthropic and 120 s to Moonshot AI), and the keychain, one item per provider.

Build and release:

- The project file is generated in CI from a text spec, App/project.yml. It is never committed (D008). The generator is XcodeGen, pinned by version and checksum (D010).
- CI on Linux runs the repository checks and the package tests.
- CI on a hosted macOS runner builds the app and its tests for an iPhone simulator, archives the app for a device without signing, and runs the app's unit and UI tests and the package tests on the simulator (D016). A run started by hand can also sign the app and check it, or upload it to TestFlight; a push never signs (D028). A signed run revokes the development certificates its archive made (D052).
- The measurement build of amendment 4 (D027), a second app, the LocalModel package that linked llama.cpp into both apps, and the package's PhoneRun module are removed (D034); the measurement they were built for was stopped before it ran (D029). D024 to D029, amendment 4 and the evaluation code keep the record. App/LocalModel keeps only the two client files and the chat prompt that amendment 4 names by SHA-256; nothing builds them.
- No model API key is ever in the repository, a workflow or a build (D007). Signing and upload use the team's App Store Connect key from the repository's secrets (D028).

## Privacy

Leaves the device, to the API of the chosen model (the Anthropic API, or Moonshot AI's at api.moonshot.cn), once per analysis:

- the resized JPEG photo,
- the fixed prompt,
- the dish description, when the user typed one (R29),
- that provider's API key, as the credential of that request.

No profile, record or other setting is sent. The app does not store the dish description. Two things are outside that: the model may use the description as the name of an item, which a saved meal keeps, and the system keyboard may learn the words typed into the field. The app leaves the keyboard's autocorrection and suggestions on and has no control over what the keyboard keeps. The profile, activity factor, model choice, meal records, cost log, call limit and interface language are three files in Application Support. The system backs that folder up by default, and the app does not exclude the files, so the device's backups include them. Export in settings writes a copy of the meals and a CSV of the daily totals to the temporary folder and hands them to the share sheet; the app sends them nowhere itself (R30). Restore from file reads the file the user picks and sends it nowhere (R31). A key is sent in no other request and never to the other provider. Each key's keychain item is for this device only and does not move to a new device.

While the app is not active, a blank cover in the background colour lies over the analysis and the draft meal, the screens that show the photo, to keep the photo out of the picture of the screen that the system keeps for the app switcher.

What the provider does with the photo and the description is governed by its terms for the API. This project has no control over it. Do not photograph or type anything you do not want sent.

With Claude Opus 5.6 chosen, Anthropic keeps the photo, the prompt, a typed dish description and the reply for at least 30 days and then deletes them, because the model requires it. It keeps them longer for a safety investigation or where the law requires it, up to 2 years for a call its safety systems flag. Automated safety systems check what is kept, and it trains no model without the account holder's permission. An account with Anthropic's standard retention already meets the requirement. A workspace with zero data retention gets HTTP 400, and the app shows Anthropic's sentence, "In order to access this model, your organization or workspace must have data retention enabled."; the setting is at https://platform.claude.com/data-controls/retention. Sources, all read 2026-12-23: https://support.claude.com/en/articles/15425695-covered-models, https://platform.claude.com/docs/en/manage-claude/api-and-data-retention and https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data.

With Kimi K3.1 Pro chosen, the photo, the prompt and a typed dish description go to Moonshot AI's platform for mainland China. Its model use agreement lets it use the inputs and outputs of the calls to improve its service (https://platform.kimi.com/docs/agreement/modeluse.md, version of 2026-08-24), and its privacy policy says that it stores personal information in China (https://platform.kimi.com/docs/agreement/userprivacy.md), both read 2026-12-07.

The measurement build of D027, a second app, is removed (D034).
