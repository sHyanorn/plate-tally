# Decisions

Each entry has a number, a date, the decision, the rationale and the alternatives. Entries are not rewritten. A change is a new entry that names the one it replaces.

## D001: Hosted multimodal model instead of on-device

Date: 2026-11-22

Decision: A hosted multimodal model lists the foods in the photo with gram weights. The app does not run a model on the device.

Rationale: A hosted model reads the whole plate and names several foods with portions in one call. There is no model to train, convert or ship inside the app. The price is a payment per call and photos that leave the device (see Privacy in SPEC.md). Whether the accuracy is enough is decided from the M0 numbers.

Alternatives: An on-device classifier or regressor, which needs training data and a conversion pipeline. Lookup in a food database by manual search only.

## D002: Anthropic's cheap tier and Sonnet class only

Date: 2026-11-22

Decision: The app calls Claude Haiku 5.5 or Claude Sonnet 5.5. No other vendor is used or measured. The choice between the two is made from the M0 numbers.

Rationale: One existing credit balance and one API shape. The evaluation's cost is capped at 3.50 USD by its stop rule; the key's workspace has a monthly spend limit of 5 USD. The cheap tier and the Sonnet class are the two models the evaluation measures.

Alternatives: Models from other vendors. A larger set of Anthropic models.

Update 2026-12-07: "No other vendor is used or measured." no longer holds: Kimi K3.1 Pro (Moonshot AI) was measured under amendment 5 (D031), and the app offers it as a second model (D032).

## D003: Mifflin-St Jeor with four activity factors

Date: 2026-11-22

Decision: Resting energy expenditure from the Mifflin-St Jeor equation, times one of four activity factors: 1.40 at home, 1.55 light, 1.75 moderate, 2.00 heavy.

Rationale: The equation is from Mifflin et al., Am J Clin Nutr 1990, 51:241-247. In that study the Harris-Benedict equation overestimated measured resting energy expenditure by 5%. The factors are physical activity levels, which the FAO report defines against basal metabolic rate, so their product with a resting value is an approximation. FAO/WHO/UNU 2001, Human energy requirements, Table 5.3, gives these ranges: sedentary or light activity lifestyle 1.40 to 1.69, active or moderately active 1.70 to 1.99, vigorous or vigorously active 2.00 to 2.40. The four factors sit inside those ranges: 1.40 and 1.55 in the first, 1.75 in the second, 2.00 in the third. The labels "At home" and "Heavy" are this app's own names; the FAO table labels are those quoted above. 1.40 is the lowest value of the sedentary or light range and 2.00 the lowest value of the vigorous range.

Alternatives: Harris-Benedict. Measured expenditure from wearables.

## D004: No goal or deficit function

Date: 2026-11-22

Decision: The app shows intake and estimated expenditure. It has no weight goal, no deficit and no advice.

Rationale: Both numbers are estimates with individual error. A target built on them would turn that error into an instruction. The app is for reading numbers.

Alternatives: A weight goal with a daily deficit. Advice text based on the day's totals.

## D005: Food data from USDA FoodData Central

Date: 2026-11-22

Decision: kcal per 100 g come from USDA FoodData Central, Foundation Foods and SR Legacy. Where no entry matches, the model's own kcal value is used and marked as an estimate.

Rationale: The data are in the public domain and published under CC0 1.0, so the table can be built and shipped without licence terms. Foundation Foods and SR Legacy are the data types used for kcal per 100 g. A marked fallback keeps the number visible without hiding that it is the model's.

Alternatives: Branded data (label values, not analysed samples). National tables of other countries (licence unchecked).

## D006: Evaluation registered before it is run

Date: 2026-11-22

Decision: The evaluation protocol lands in the repository before any paid call. Results are published whatever they are. After it lands the protocol is not edited. Changes are dated amendments in docs/evaluation-amendments.md, approved by the owner first.

Rationale: A fixed plan stops the choice of sample, prompt, metric or stop rule from following the results. Publishing every result stops a bad number from being dropped.

Alternatives: Tune prompts on the sample, then report the best run.

## D007: The user's own API key in the keychain, no backend

Date: 2026-11-22

Decision: The user types an Anthropic API key in settings. It is stored in the keychain. The app calls the API directly. There is no server of our own.

Rationale: No server to run or secure. The cost of each call is the user's own. No model API key ever sits in the repository, a workflow or a build.

Alternatives: A proxy server that holds the key and forwards requests.

## D008: Project file generated in CI, not committed

Date: 2026-11-22

Decision: The project file is generated in CI from a text spec. It is never committed.

Rationale: A generated project file holds strings and paths that the repository rules forbid. It also merges badly. The text spec is short.

Alternatives: A committed project file.

## D009: Claude Sonnet 5.5 with the item list; go

Date: 2026-11-23

Decision: The app calls Claude Sonnet 5.5 and asks for the item list, the form the evaluation calls P2. The project goes on to the gate and M1. This decision was made after the evaluation results had been seen.

Rationale: In the registered evaluation (docs/evaluation-results.md) this cell has the lowest MAE, 92.3 kcal (95% interval 82.0 to 103.1). Claude Haiku 5.5 with the same prompt has 121.4 kcal, and the paired difference is -29.1 kcal (-39.6 to -18.8). Against the total-only cells the MAE difference is not distinguished. The signed mean error of the chosen cell is 2.6 kcal (-12.6 to 17.3); the other three cells overestimate by 48 to 63 kcal on average. 1.7% of its calls were invalid. A single estimate is rough: 50.2% of the valid estimates with a reference of at least 50 kcal are within 30% of the reference and 33.5% within 20%. The app therefore lets the user correct the items and grams (R10). The item list is also what the app needs to match foods against the food table (R8). The mean cost of a call in the evaluation was 0.0023 USD; the app's larger image adds about 0.0012 USD at the list price.

The limits of the evaluation stay: cafeteria plates from California under a fixed overhead camera, 300 dishes, one call per dish with sampling at the API default, a reference computed from ingredient weights. The evaluation sent 640 x 480 PNG images (414 image tokens); the app sends 1024 px JPEGs (about 1,036 tokens), so cost and accuracy may differ. The evaluation scored the model's kcal values; the app computes matched items from the food table (R8). The numbers are not carried over to phone photos or home cooking.

Post hoc finding, not a registered result: 236 of the 237 invalid replies hold a valid JSON object after some prose, 211 of them from Claude Sonnet 5.5 with the total-only prompt and 21 from Claude Haiku 5.5 with it. The registered handling repairs nothing, so these replies count as invalid and the scores stand as registered. No rescoring was done. With the item prompt 4 of the 300 replies of Claude Sonnet 5.5 had this shape. The app keeps R6: such a reply is shown as an error, and a new call happens only when the user asks (R7).

Alternatives: Claude Haiku 5.5 with the item list, at about a twentieth of the cost per call (0.00012 USD against 0.0023 USD), with an MAE 29 kcal higher and an overestimate of 52 kcal on average. Claude Sonnet 5.5 with the total-only prompt: 70.3% failure share, so its MAE of 106.9 kcal rests on 89 dishes. An amendment that reads the object out of a reply with prose and publishes both scores; it would mainly change the total-only cells, which the app does not use. Stopping the project: no-go.

Update 2026-12-07: "The app calls Claude Sonnet 5.5" now reads: the app calls Claude Sonnet 5.5 by default, or Kimi K3.1 Pro when it is chosen in settings, each with P2 (D032).

Update 2026-12-23: Claude Opus 5.6 with P3 replaces Claude Sonnet 5.5 as the default (D061).

## D010: XcodeGen 2.48.0 on macos-26 with Xcode 26.6, iOS 26.0, iPhone only

Date: 2026-11-23

Decision: XcodeGen 2.48.0 (MIT licence) generates the project file from App/project.yml. The workflow downloads the release archive and checks its SHA-256 before it runs the tool. The macOS job uses the macos-26 runner and selects /Applications/Xcode_26.6.app. The deployment target is iOS 26.0 and the device family is iPhone. The build number is the run number of the workflow (github.run_number). The workflow passes it to xcodebuild as CURRENT_PROJECT_VERSION; the spec holds 1 as the default.

Rationale: The spec is 37 lines of YAML and meets D008. A checksum pins the bytes of the generator. The Homebrew formula has no versioned form, so a version there would float. The label macos-latest moves to a new macOS version over 1 to 2 months (runner-images README), so the job names macos-26. The image keeps one major Xcode per macOS version and replaces a patch release by the next, so the job names the minor version. Consequence: when the image drops Xcode 26.6, the Select Xcode step fails with the expected path and the installed list, and the fix is the XCODE_APP line in .github/workflows/ios-build.yml. Uploads since 2026-04-28 must be built with Xcode 26 or later and an iOS 26 SDK. The image has Xcode 26.6 with the iOS 26.5 SDK. Xcode 27 is a preview on its own runner label and is not used. 26.0 is the first iOS 26 release and the app needs no older system. A target of 27.0 needs the iOS 27 SDK, which only the Xcode 27 preview has. Signing and upload (G2.3) must stay in the same workflow file, because a new workflow file counts its runs from 1. A re-run of one run keeps its number.

Alternatives: Tuist, a larger tool than one target needs. XcodeGen from Homebrew, whose version follows the formula. The macos-latest label. The default Xcode of the image, which changes with the image. A committed project file (D008). A deployment target of 27.0 or of an older iOS.

Update 2026-12-04: App/project.yml also generates the measurement build of D027, the app target PlateTallyPhoneRun with its unit and UI test targets and its own scheme. It has the same deployment target, device family, Xcode and runner, and the workflow passes it the same build number, the run number. Its signing and upload at G1 go into the same workflow file, so the two apps share one counter of runs.

Update 2026-12-07: The build number is the run number and the attempt, such as 61.2 (D028).

Update 2026-12-11: App/project.yml no longer generates the measurement build: the project has one app target, its unit and UI test targets and one scheme (D034).

## D011: Food table postponed, items keep the energy of the model

Date: 2026-11-23

Decision: The app has no food table in M1. Every item keeps the kcal that the model gave for its grams, or the number the user typed, and the screen marks them as estimates. A change of the grams scales the kcal of the item in proportion. R8 to R11 and the Food data section of the SPEC say this. The matching rule, the table generator and the FoodData module are not built and move to M4. D005 stays as the choice of the data source (USDA Foundation Foods and SR Legacy, public domain) for a later table, and its decision to use a table is suspended. The sentences of D009 that match items against the food table (R8) no longer apply.

Rationale: A trial on the recorded replies of the chosen cell (docs/evaluation-results.md, D009) measured what a table would do. A table of 8,223 entries (USDA Foundation Foods of 2026-10-29 and SR Legacy of 2018-04) and a rule that matches equal word sets (plural endings folded; a second pass drops a few cut words such as sliced; no match when the candidate entries differ by more than 10% of their median) found an entry for 250 of the 1,062 items in the 295 valid replies (23.5%). For these items the kcal per 100 g of the model divided by the kcal per 100 g of the table has a median of 1.01, and a 10th to 90th percentile of 0.93 to 1.09. If the table values replace the model's, the total of a dish changes by 1.2 kcal on average (median 0.6, largest 7.9) on the 133 dishes with a match, and the matched items hold 5.1% of the kcal that the model reported. The registered mean absolute error is 92.3 kcal. On the items it matches the table agrees with the model, and no dish moves by more than 8 kcal.

Three limits. The numbers come from an analysis made after the results were seen; they are not a registered result, and the scripts of the analysis are not in the repository. The rule and its word lists were fitted on these replies, so 23.5% holds for this sample only. The comparison is between the table and the model's own numbers, not between either and the reference; the distance to the reference was not measured.

The sample is cafeteria plates, and the numbers are not carried over to phone photos or home cooking (D009). An English table cannot match names in other languages. Without a table the app has no data file to build and ship, and the numbers it shows are the ones the evaluation scored.

Alternatives: Build the table and the matching rule as in the trial. A looser rule, where every word of the name, cut words aside, occurs in the entry: 52.1% of the items matched, but for 80% of those the candidate entries differ by more than 10% of their median, so choosing one is a guess. A curated list from names to entries.

## D012: Request and reply handling

Date: 2026-11-23

Decision: The package builds one request and judges one reply.

Request: POST https://api.anthropic.com/v1/messages with the headers content-type and anthropic-version 2026-10-21. The app adds the key header (R23). The body holds the model claude-sonnet-5-5, max_tokens 600, thinking of type between_tools, and one user message: a base64 JPEG image block, then the text of the P2 prompt. There is no system prompt, no tool, no sampling parameter and no fallback. The prompt is a string constant in the Estimation module, and a test compares it with eval/prompts/p2.txt, the file the evaluation sent.

Image: Before the body is built the JPEG bytes are checked. Every APPn segment except the JFIF header and the ICC profile, and every comment, is dropped, and so is everything after the first end marker. The long side must be at most 1024 px. Bytes that are not a complete JPEG are an error. The Exif orientation goes with the rest, so the app must turn the pixels upright before it encodes them.

Reply: A status other than 200 is an error that gives the status and the type and message of the error body. A reply with the stop reason refusal or max_tokens is an error with that reason code and its text is not read. Otherwise the text blocks are joined and trimmed, one surrounding code fence is removed, and the text must be one JSON object that meets R5. The reason codes are http, bad_response, refusal, max_tokens, empty_text, not_json, not_object, wrong_keys, bad_value and too_many_items. A reply with prose before the object is not_json (D009). The usage of every reply that has one is returned with the result, so a failed call is costed.

Parser: The JSON text is read by a parser that follows RFC 8259 and adds nothing. It rejects a repeated key, as the evaluation did, and the values NaN and Infinity.

Toolchain: Package.swift uses tools version 6.0 and language mode 6, as App/project.yml does. The Linux CI job installs Swift 6.3.3 from swift.org and checks its SHA-256. The version was chosen to match Xcode 26.6; the macOS job prints the Swift version of Xcode.

Rationale: The request has the model, prompt and parameters of the evaluation (docs/evaluation-protocol.md); the image differs, as D009 says. Claude Sonnet 5.5 rejects thinking disabled, and between_tools turns off up-front thinking. Without a thinking parameter the model thinks by default, with an effect on output and cost that was not measured. A fallback would let another model answer, and the cost table has one model. The reason codes refusal, max_tokens, empty_text and not_json come from the registered handling of the evaluation, http and bad_response from the response itself, the others from R5. In the 300 recorded calls of this model and prompt output was 112.5 tokens at the median and 393 at most, so 600 has room.

The standard JSON readers are no basis for R6. On Linux the two of them disagree on a repeated key (one keeps the first, the other the last), and one reads a boolean as a number. Their behaviour on iOS cannot be tested here. One parser, built on the standard library's strings and numbers, does not depend on them.

R3 needs the segments gone from the bytes that are sent. The encoder of the app cannot be tested on Linux, and the package can.

The Linux runner image has its own Swift, which can be newer than that of Xcode 26.6 and accept code that Xcode rejects.

Alternatives: Leave thinking out. Request a fallback. Read the JSON with the standard readers. Hold the prompt as a package resource through a symbolic link into eval/, whose handling in Xcode cannot be tested here. Leave the metadata to the encoder of the app. Use the Swift of the runner image.

Update 2026-11-24: "The usage of every reply that has one is returned with the result, so a failed call is costed." now also holds for a status other than 200 and a broken envelope, and a token count below 0 is no usage. "It rejects a repeated key, as the evaluation did" now means a key with the same scalars (D019).

Update 2026-12-04: "Otherwise the text blocks are joined and trimmed" now has the step of amendment 3 between the join and the trim (D026).

## D013: Record formats

Date: 2026-11-23

Decision: Meal records and the call log are JSON files that the package defines. The package turns a ledger or a log into bytes and reads bytes back. The app decides where the file lives and writes it whole. Each file is an object with "version": 1 and one list, "meals" or "calls". The version is read first. A file of another version is refused with the version expected and the one seen, and a file that is not in the format is refused with the same three parts, as is a file that holds a meal id twice or an item outside the bounds of R5. Dates are local calendar values without a time zone: a day is 2026-11-23 and a time is 2026-11-23T12:30. The package reads no clock and no system calendar. The app gives an instant and a time zone to LocalDateTime(_:in:) once, at its boundary, and the conversion uses a fixed Gregorian calendar. A meal has an id given by the caller. Its total is the sum of its items and is not stored. An item stores name, grams and kcal; its energy per 100 g is derived. An edit returns a new meal, and a refused edit changes nothing. Grams equal to the current ones leave the item as it is, and a scaled kcal above 5000 by at most 1e-9 is set to 5000. A name is stored as typed and only its length is judged, as in a reply (R5). Meals of one minute keep the order in which they were added. Money is a Decimal and is stored as a string. The cost of a call is worked out when the call is logged and is read back as stored. A call that returns no usage, such as an HTTP error, is not logged and does not count against the daily limit.

Rationale: A version field turns a format change into a clear error, and reading it before anything else means that a newer file reports its version and not a missing field. Local calendar values keep a record on its day when the time zone changes. A fixed Gregorian calendar keeps the regional settings of the user, such as another year numbering or a 13th month, out of the stored day. The caller gives the id so that the package stays free of random numbers. A stored total or density could disagree with the items after an edit. Scaling can end one ulp off, so a restore at 5000 kcal would be refused and an unchanged weight would change the kcal. A file edited by hand meets the bounds of an edit. Decimal sums are exact. As a JSON number a Decimal would be read back by other readers as a binary fraction, so it is stored as a string. The reader accepts only ASCII digits with at most one decimal point that has a digit on each side, because Decimal(string:) reads a prefix and ignores the rest. A stored cost is not worked out again, so a later change of the price table cannot rewrite what a past call cost. A call without usage costs nothing, and the limit exists to bound spending.

Alternatives: Store instants (a change of time zone moves records between days). Store the total. Store the energy per 100 g with each item. Count every attempt against the limit. Work out the cost again on every read.

Update 2026-11-24: "A call that returns no usage, such as an HTTP error, is not logged and does not count against the daily limit." no longer holds: a call counts against the limit from before its request leaves and stops counting when it ends without usage, and an HTTP error that states its usage is logged and counted (D019).

## D014: Depth limit and line ends of the reply parser

Date: 2026-11-23

Decision: The reply parser rejects nesting deeper than 16 levels as not_json (StrictJSON.maxDepth). The lines of a fenced reply end at the scalar U+000A only, as in the evaluation. The depth limit is a rule beyond RFC 8259, to which D012 said the parser adds nothing. The line ends bring the fence rule in line with the evaluation, which D012 follows.

Rationale: The parser is recursive, so the nesting of a reply is the depth of the stack. A reply of enough open brackets can overflow the stack, and the process then dies instead of giving a reason code. RFC 8259 section 9 lets a parser limit the depth of nesting. A valid reply nests 3 levels: an object, a list, an object. 16 leaves a reply of the wrong shape room to reach the checks of R5 and get its reason code and place; a limit of 3 would give such a reply not_json. Swift reads the pair CR LF as one Character, so a split of the reply on Characters misses a line that ends with it. A fenced reply whose opening fence is followed by LF and whose closing fence follows a CR LF is valid in the evaluation, and was not_json here. The 300 recorded replies are judged as the evaluation judged them.

The parser and the evaluation still differ on four kinds of input, found by running both on generated replies. At the edge of a reply or a name, U+001C to U+001F are removed by the evaluation's str.strip() and kept by Foundation's whitespace set, so such a reply is not_json here and valid there, and a name that is one of them has length 1 here and 0 there. U+200B is the reverse: the evaluation keeps it and Foundation trims it. In the language word after an opening fence, the evaluation tests code points against \w and Swift tests Characters. A letter followed by a combining mark or a joiner (a with U+0301, x with U+200D), a circled letter (U+24B6) and a letter that Unicode 15.1, the data of Python 3.13, does not assign are part of the word here and the reply is valid, and there the first line is not a fence and the reply is not_json. An escape of a lone surrogate (U+D800 to U+DFFF) in a string is not_json here and accepted there. Nesting deeper than 16 levels is not_json here, and there it gets the reason code of R5 (not_object, wrong_keys, bad_value), or an uncaught RecursionError at 100,000 levels. None of the 1,200 recorded replies has any of these inputs.

Alternatives: No limit. A limit of 3. A parser with a stack of its own instead of recursion, which is more code for a reply the model does not produce. The whitespace set of the evaluation, which needs five scalars kept by hand for a difference that no recorded reply shows.

Update 2026-11-24: "In the language word after an opening fence, the evaluation tests code points against \w and Swift tests Characters." no longer holds: the word is judged one scalar at a time against \w, and the sentence after it holds only for a letter that Unicode 15.1 does not assign (D019).

## D015: App state, files, the transport seam and the languages

Date: 2026-11-23

Decision: A sixth module of the package, Tally, holds the state and the flow of the app: the settings (UserSettings), one analysis (Analysis.run) and the object that holds the meals, the call log and the settings (AppModel, observable, on the main actor). The app target holds what needs the platform: the screens, the photo encoder, the camera picker, the keychain and the URLSession transport.

The three files are meals.json, calls.json and settings.json in Application Support/PlateTally, in the format of D013. The settings file extends D013: version 1 and one object, "settings", in place of a list. A change to the meals or the settings is written whole, through a temporary file that replaces the old one, before the screens see it, and a failed write changes nothing. A ledger is checked with the rules of the reader before it is written, and one that fails is not written. The call log is the exception: a billed call is counted in memory first and written after. If that write fails, the screen says so once. The call stays in the count in memory and is stored by the next successful write of the log; if the app restarts first, it is lost from the count. A file that exists and cannot be read stops the start with the three-part error and is never overwritten. This narrows D013: the package reads no clock and draws no random number, except Tally, which draws the meal id (AppModel.draft) and reads the clock that the app supplies. Where D013 has the app write the files, the app now gives the folder, and Tally writes each file through FileStore in Core.

The key never enters the package. Tally defines Transport, a function from a request to a status and a body, and is told only whether a key exists (R20, R23). The app builds the transport on URLSession with the ephemeral configuration (no cache, no cookies) and a timeout of 60 s. It reads the key from the keychain, adds it as the x-api-key header just before the request leaves, and never retries (R7). The key is stored with the attribute for this device only (kSecAttrAccessibleWhenUnlockedThisDeviceOnly), so it is not synced and does not move to another device. Closing the analysis screen cancels the request. A request that times out, or is cancelled after it left the device, returns no usage, so the app neither costs nor counts it. A request that reached the API may still be billed; the app cannot see it.

The photo is redrawn at a scale of 1 with its orientation applied, at most 1024 px on the long side, and encoded as JPEG at quality 0.8, which the evaluation did not measure (it sent PNG); the package then drops the metadata (R2, R3). The photo is kept in memory only while its analysis or draft meal is on screen, and is never stored (R11).

The daily limit is 1 to 100, default 30. The profile has no default: it exists once sex is picked and height, weight and age are numbers above 0 (an age with a fraction counts as not set). The activity factor defaults to Light. A typed number is ASCII digits with at most one point or comma after the first digit; surrounding whitespace is ignored and nothing else is read. The expenditure and the energy of a day, a meal and an item in a list carry the sign ≈ (R9, R16), except a figure that is exactly 0, such as an empty day, which shows 0 kcal. A result of a conversion carries = (D018). The sign is the only mark of an estimate; no screen carries a sentence that says so.

The screens are in Chinese (Simplified) or English, from two string catalogs, Localizable and InfoPlist. The app starts in Chinese whatever the language of the device is. The choice is kept in the settings file and applies at once, without a restart: the screens take their locale from it, system alerts and dialogs included. The three-part error texts come from the package and stay in English. The camera permission text follows the language of the device; the camera and photo pickers are the system's and are not tested. Amounts and the grouping of numbers follow the region of the device.

Rationale: What the package holds is tested on Linux without a network or a key (R24). With the key out of the package, the code that handles it is in the app target: the keychain store, the settings screen and the transport. The order of the writes follows what the user would otherwise lose: a meal that was not written is not shown, and a call that was paid for is counted. A file that cannot be read is not overwritten, because writing the empty value would delete the records. The limit counts what returns usage (D013), so a call billed without a response is not counted, and the API may bill more calls in a day than the limit. A default sex would change the estimate without being seen. A number without a sign, an exponent or grouping has one meaning in every region. The error texts carry names and values from the package, which has no catalog.

Alternatives: The model in the app target, which Linux cannot test. The key in the package behind a keychain protocol. UserDefaults or SwiftData for the records, which would leave D013 unused. Writing the call log before counting the call. A default profile. The default URLSession configuration, which keeps a cache on disk. JPEG quality 1.0. The language of the device. Translated error texts.

Update 2026-11-24: "The app builds the transport on URLSession with the ephemeral configuration (no cache, no cookies) and a timeout of 60 s." no longer holds: the transport caches nothing on disk, stores and sends no cookie, gives the whole call 60 s and follows no redirect. "A request that times out, or is cancelled after it left the device, returns no usage, so the app neither costs nor counts it." holds once it has ended; until then it counts against the limit. "The limit counts what returns usage (D013)" now also counts a call in flight until it ends (D019).

Update 2026-12-07: "It reads the key from the keychain, adds it as the x-api-key header just before the request leaves" holds for the Anthropic key. A Kimi K3.1 Pro request carries the Kimi key, read from its own keychain item, as a bearer token in the Authorization header, and its whole call may take 120 s; a Sonnet call keeps 60 s (D032).

Update 2026-12-16: "an age with a fraction counts as not set" holds for a settings file that is read. Typed in settings, a value that the profile does not take, an age with a fraction included, is not saved, and the stored value stays (D045).

Update 2026-12-16: The zero exception now holds in the item form too (D049).

## D016: Tests of the app without a Mac

Date: 2026-11-23

Decision: Only the macOS job of CI (.github/workflows/ios-build.yml, D010) builds and runs the app. There is no local run. The job runs on a push to main that changes App/, Sources/, Package.swift or the workflow, and when started by hand. A change to Tests/ alone does not start it. It generates the project, builds the app and its two test targets once for an iPhone simulator on iOS 26 and archives the app for a device without signing. On the simulator it then runs the unit tests and the UI tests of the app, and the package tests. The package tests also run on Linux in the other job (.github/workflows/ci.yml).

The unit tests cover the photo (long side, pixels against points, upright orientation), the transport against a stub protocol inside the process, and the keychain store against the keychain of the simulator. The UI tests start the app with the argument -ui-test, which only debug builds read (App/Sources/UITestHarness.swift). The app then runs on a fresh folder, a clock fixed at 2026-11-23 12:30 in the time zone UTC, an in-memory key and a canned model reply after 2 s: an item list, a reply that is not JSON, or no network. A generated picture stands in for the library; the simulator has no camera, so the app offers none. The texts are English unless a test asks for Chinese. A launch argument (-ui-appearance) sets the colour scheme, because the appearance set through XCUIDevice did not reach the app.

The UI tests check the numbers and texts on each screen and keep a screenshot of each state in light and dark: the empty day, the day with meals and with a profile, the refusals without a key and at the limit, the choice of source, the analysis running, failed with its reason code and failed without network, the draft meal, the item form (opened, after a change of grams, in kJ), the stored meal and its delete confirmation, settings empty and filled, and the converter per serving and per 100 g. The day with meals is also kept at an accessibility text size, in light only. In Chinese they keep the day with meals, a stored meal, the refusal without a key, the delete confirmation, settings, and the converter per 100 g in light only. One test opens settings in Chinese, keeps it, switches the language to English, keeps the screen again in light and dark, and checks that the key field, the title of settings and the title of the day change at once. The screenshots, the test logs and the result bundle of the app tests are kept with the run for 7, 3 and 3 days.

Not covered: the app has never run on a device and has never called the model; every test answers with the canned reply or the stub. No test opens the camera or the real photo library, uses the keychain of a device or shows the layout on a device. The Release build is archived and never launched. No test reaches the screen that reports an unreadable file at the start. The language of the system pickers and of the camera permission is not tested.

Rationale: A canned reply, a fixed clock and a fixed time zone take the network, the date and the zone out of what a screenshot shows, and no test calls a paid API (R24). The screenshots are the only view of the screens before an install, so each state is kept in both colour schemes. A UI test runs in another process, so a harness inside the app binary is the direct way to replace the network and the key. Leaving it out of the Release build keeps R22 and R23 true for the build that is installed. The package tests run on the simulator as well as on Linux, because the Foundation of the platform can differ from that of Linux (D012).

Alternatives: Rendering the views to images in unit tests. A second app target for the tests. No UI tests, which leaves the screens unchecked until the first install. UI tests against the real API with a key, which R24 forbids.

Update 2026-11-24: "The unit tests cover the photo (long side, pixels against points, upright orientation), the transport against a stub protocol inside the process, and the keychain store against the keychain of the simulator." is no longer the whole list. The tests added to the package and the app are listed under Tests in D019.

Update 2026-12-04: The job now also starts on a push to main that changes eval/plate_eval/phone.py or the export fixture in eval/tests/fixtures/phone/. It builds the measurement build of D027 and its unit and UI test targets for the simulator, archives it for a device without signing, runs its tests, and checks the export zip its unit tests write with the PC importer's check mode (`python3 -m plate_eval.phone check`). Its UI tests start it with -ui-test, which only debug builds read (App/PhoneRun/PhoneRunHarness.swift): a fresh folder, a stand-in client, stand-in downloads, and memory, heat and battery readings set by launch arguments. Its unit tests run the downloader against a stub protocol and load missing model files through the client, so no test downloads a file or loads the model. The result bundle of its tests is kept with the run for 3 days. Not covered: the measurement build has never run on a device, downloaded a file or loaded the model, and its Release build is archived and never launched.

Update 2026-12-11: The update of 2026-12-04 no longer holds: the job does not start on a change of eval/plate_eval/phone.py or the export fixture, and it neither builds, archives nor tests the measurement build nor checks its export (D034).

Update 2026-12-16: The choice of source has no screen of its own any more and no screenshot; today with the buttons of D048 is kept in light, dark and Chinese, and at an accessibility text size in English and Chinese (D048).

Update 2026-12-16: The draft meal is also kept in Chinese and at an accessibility text size, its photo opened in light and dark, and the question of a delete from the day in light (D050).

Update 2026-12-16: Grams typed in a row are kept with the keys up in light and Chinese, and a stored meal with held grams in light (D051).

## D017: One accent colour and the price tag

Date: 2026-11-23

Decision: The base is neutral: canvas #F4F1EA, surfaces #FFFFFF and #E9E5DC, ink #14110F and #5E584F; in dark mode #0F0E0D, #1D1B19, #2B2825, #F7F4EE and #B0AAA0. One colour, moss #2F4F3E (#44705A in dark mode), marks the results of a screen: the intake of the day, the total of a meal and the results of a conversion. It also colours the text cursor, except in the result field of the converter, which is moss itself. The intake and the total are drawn as a price tag with a punched hole. The expenditure stands beside the intake on an outlined neutral block. Controls are ink on the neutral base. Errors are ink with an icon: the design has no alarm colour. Text is the rounded system font at a fixed size for each role (TextRole in App/Sources/Theme.swift), which scales with Dynamic Type; the reason code of a failed analysis is monospaced. At accessibility text sizes the intake and the expenditure stack. Cards have 28 pt corners, tags 32 pt, and buttons are fully round. A number rolls its digits when it changes and fades instead with Reduce Motion. The colours are defined in code, each with a light and a dark value. The app has no asset catalog, no image or font file and no third-party package. The day, meal, item, converter and settings screens draw their own title.

Rationale: Moss marks results and nothing else, so on the day screen the intake is the only coloured block. The expenditure stays neutral: it is an estimate from the profile, and nothing on the screen compares the two (R15, D004). Errors in ink leave the colour to results alone; an error is told by its icon and its three parts (R26). Colours in code keep each value next to its name in one file, App/Sources/Theme.swift, and need no generated asset symbols. Their values follow the traits of the view, so the colour scheme that a UI test sets reaches them (D016). A title drawn by the screen takes the rounded type of the design, and the UI tests find each screen by the identifier of its title.

Alternatives: The system's stock list and form. Several accent colours, one for each kind of number. A saturated accent. Photos of the meals on the cards of the day, which would need the photo stored (R11). Colour sets in an asset catalog.

Update 2026-12-07: Each app has one asset catalog, holding only its icon (M3.0): one 1024 px PNG without alpha, rendered from an SVG in App/Icons. The app's icon is its price tag, a moss card with the punched hole and two canvas bars in place of the label and the number, on the canvas colour. The measurement app's icon swaps the two colours. The colours of the screens stay in code.

Update 2026-12-11: The measurement app and its icon are removed (D034).

Update 2026-12-16: A meal card leads with its time and number of items and gives the names below in the second ink; at accessibility text sizes the card stacks, and the stacked intake and expenditure blocks are as high as their text (D049).

Update 2026-12-16: "The intake and the total are drawn as a price tag with a punched hole" holds for the total as a small tag with the hole, beside the save key of a draft or the title of a stored meal, in place of the large tag above the items (D050).

## D018: Energy converter and the factor 4.18

Date: 2026-11-23

Decision: A converter turns the energy on a food label into one item. Per serving it takes the energy of a serving and its grams; per 100 g it takes the energy per 100 g and the grams eaten. The energy can be typed in kJ or in kcal, and the other field shows it converted. The item joins the latest meal of today unless the user picks a new meal, which starts at the current time. The item form also takes its energy in kcal or kJ. The factor is 4.18 kJ per kcal, one constant in Core (EnergyUnit.kilojoulesPerKilocalorie). An item stores its kcal without rounding. The results of a conversion carry "=", and the item carries "≈" in every list, as every item does (R9, D015). A field that shows a computed number shows at most one decimal, a point and no grouping; a tag shows a whole number with the grouping of the region. The arithmetic and the rules of both forms are in the package (Core, Ledger) and tested on Linux.

Rationale: Standard 1.2.8 of the Australia New Zealand Food Standards Code requires the energy on a label in kJ; kcal are optional beside it. Schedule 11, section S11-2(4), of the same Code sets the equation from kJ to kcal for labels, and its factor is 4.18. With 4.184 kJ per kcal, 1000 kJ would be 239.0 kcal instead of 239.2, 0.1% less. "=" marks the defined conversion of a typed number; "≈" marks that the energy of an item stays an estimate. A kcal stored without rounding gives the typed number back: 1000 kJ are stored as 1000 / 4.18 kcal (239.2344...) and shown in kJ as 1000. A grouped number in an editable field would be read back wrongly, because the parser takes a comma as the decimal sign: "1,250" would be 1.25. An item above 5,000 kcal (R5) is refused with the existing error in kcal. In kJ that is above 20,900 kJ per item or per serving, and per 100 g it depends on the grams eaten. The forms need no error of their own.

Alternatives: 4.184 kJ per kcal. Storing kJ beside kcal. Rounding the stored kcal. A kJ field in the item form only, without a converter. Adding the item to a meal of the day that the day screen shows.

Update 2026-11-24: "An item above 5,000 kcal (R5) is refused with the existing error in kcal." no longer holds for a result above the bound by at most 1e-9, which is 5,000 kcal, as in the scaling of an item (D019).

Update 2026-12-18: "Per serving it takes the energy of a serving and its grams" and "The item joins the latest meal of today unless the user picks a new meal" no longer hold: per serving the grams are optional, and the item starts a new meal unless the user picks the latest meal of today (D058).

## D019: Billing by usage, the call in flight, scalars, the transport and the screens

Date: 2026-11-24

Decision: This entry changes D012 to D016 and D018. Each of them has an update line that quotes the sentence it changes.

Usage. Estimation.read(status:body:) reads the usage of a response first and on its own. A response whose usage has input_tokens and output_tokens, each 0 or more, gives a reply: the call is costed, logged and counted whatever the status and whatever else is wrong with the response, and what is wrong is a failure with its reason code, http included. A response without usage, or with a count below 0, throws.

The call in flight. AppModel counts an analysis against the daily limit on the main actor before its request leaves, and stops counting it when the outcome returns. A billed call is then in the log.

The call log. CallLog.encoded() checks every cost with the rule of the reader and throws when one fails it, as a ledger is checked (D015).

Scalars. The lines of a fence are compared scalar by scalar. The language word is judged one scalar at a time against \w of the evaluation: a letter, a scalar with a numeric value, or "_". A key is repeated when its scalars are. Two keys that differ only in normalisation still share one entry of the dictionary, so the object gets wrong_keys, as in the evaluation, and the message names one of the two.

The converter at the bound. A converted result above 5,000 kcal by at most 1e-9 is 5,000 kcal, through keepingTheBound, the function that the scaling of an item uses.

The transport. The session stores and sends no cookie, gives the whole call 60 s and follows no redirect. A 3xx is the final response, and the package reports it as http.

The text a field shows. ItemEditor.typeEnergy and EnergyConverter.type ignore a text equal to the one the field shows.

The capture flow. While the app is not active, the canvas covers it. It shows the alert of a call log that cannot be written, and the day shows that alert only while no capture flow is open.

Backups. The three files stay in Application Support (D015), and the app does not exclude them from the device's backups.

Screens. The bar of the day has the canvas behind it. The bar of the converter has 8 pt above the button alone and 18 pt above the tag of the result. Settings has a Done key above the keyboard, an existing string.

Tests. The package tests add a call in flight against the limit, two analyses at once with a limit of one, usage with a broken envelope or another status, a negative token count, a cost that the reader would refuse, a fence of U+1FEF, the word characters, keys that differ only in normalisation, a label of exactly 5,000 kcal in kJ and in kcal, and the shown text handed back to both forms. The unit tests of the app now turn a two-colour picture upright and send a picture that carries Exif, and they add a refused redirect and the cookie and timeout settings of the session. The UI tests add a focus on the energy of an item and on the converted field, an unwritable call log (-ui-calls-unwritable) and the edge of the converter bar with the keyboard up. The settings screenshot is taken after the Done key closes the keyboard.

Rationale: A response that states its tokens was billed, and the limit exists to bound spending (D013). Counted only when it returned, a call let a second analysis that overlapped it pass the limit. A token count of -1 gave a cost of -0.000002 USD, which the log wrote and the reader refused, so the app could not start again. Swift compares strings by canonical equivalence and the evaluation compares code points: three U+1FEF, which decomposes to the backtick, passed as a fence, and two keys that differ only in normalisation were a repeated key (not_json) where the evaluation sees wrong_keys. 1045 kJ per 100 g for 2,000 g eaten came out at 5000.000000000001 kcal, so the converter refused in kJ a label that it accepts in kcal. A followed redirect would carry the key, and with a 307 the photo, to another host in a second request (R4, R22, R23). The ephemeral configuration still keeps cookies in memory, and the timeout of a request bounds only the wait between two packets. The system keeps a picture of the screen for the app switcher, and the photo is never stored (R11). The files stay in the backups by the owner's choice, so the records are as private as the backups.

A text field hands its text back when it gains or loses the focus. Taken as typed, it stopped the energy of an item from following its grams (195 kcal at 150 g stayed 195 at 300 g, where 390 was expected) and turned 1250 typed kJ into 1249.8, the rounded kcal converted back. From the day, the alert of the call log closed the cover of the capture flow, and the draft meal was lost. With the keyboard up per serving on the iPhone 17 simulator and 18 pt above the button, the target menu of the converter ended at 489.3 pt and its bar began at 482.0 pt; with 8 pt the edge lies below the menu, which a UI test checks. The number pads of settings have no key that ends the typing, and the pad left only the top of the sex row in sight.

The costs. A call billed with an error counts against the limit as a good one does. A call in flight takes one place of the limit, and gives it back when it ends without usage. With two keys that differ only in normalisation the message names one of them, and Unicode data newer than that of the evaluation can still judge a word character differently. No test checks the picture of the screen that the system keeps. A 3xx is an error even where following it would have worked, and a call that needs more than 60 s in all fails. Pasting exactly the text a field shows is not taken as typed, so the energy of an item stays an estimate. The paddings of the converter bar hold on one simulator at the default text size; another screen or text size can put the edge on a row. The bar above the keyboard covers the age row while the weight is typed.

Alternatives: Count only what returns usage (D013). Let the reader take a negative cost. Compare the fence and the keys as Swift strings. Follow redirects to the same host only. The timeout of D015, per request. Leave the photo in the picture for the app switcher. Exclude the files from the backups with isExcludedFromBackup. Keep the alert of the call log on the day. One padding for the converter bar.

## D020: Measure two open-weight models that fit a phone (amendment 1)

Date: 2026-12-02

Decision: The evaluation gains two cells under amendment 1 of the protocol: Gemma 4 E2B (Google DeepMind) and Qwen3.5-4B (Qwen team, Alibaba Cloud), 4-bit GGUF files run by llama.cpp b12927 on the owner's PC, with P2 on the same 300 dishes. A cell qualifies when it has 300 records, at most 15 of them not ok (a failure share of at most 5%), and the upper end of the 95% interval of its MAE minus that of Claude Sonnet 5.5 with P2 is at most 30 kcal. The bar was set before any reply of the two models was seen; the results of the registered cells had been seen.

Rationale: An on-device model makes a call free, works offline and keeps the photo on the phone. The owner asked whether the app can work without a model API. 30 kcal is the gap by which Claude Haiku 5.5 with P2 trailed Claude Sonnet 5.5 with P2 (D009), rounded up.

Alternatives: Margins of 10 or 46 kcal. Other open-weight models of the two families. No measurement.

## D021: End a local cell once more than 15 of its records are not ok (amendment 2)

Date: 2026-12-03

Decision: Under amendment 2 of the protocol, a cell of amendment 1 ends as soon as more than 15 of its records on sample dishes are not ok. It makes no further call, and the outcome of the cell under the bar is "not met", as amendment 1 already defines it. The run goes on with the next cell, except when the ended cell has an error, refusal or substituted record and another cell follows it: then the run pauses before that cell starts and continues only after the owner decides (rule 6). The owner chose to end the Qwen3.5-4B cell early; the rule is written for both cells. It was set after the trial and before any call on a sample dish. Of the trial, the counts per status had been seen and, for the 11 invalid replies, their reason code, stop reason and content block types; no reply text had been read.

Rationale: In the trial, Gemma 4 E2B answered 11 of 11 calls ok and Qwen3.5-4B 11 of 11 invalid. Under amendment 1, invalid counts in no stop rule, so a cell that fails like this makes all 300 calls, although its outcome is fixed once more than 15 of its records are not ok; the remaining calls cannot change it. Rule 3 stops the run on errors, refusals and substitutions only after 20 completed calls, and a cell can now end at its 16th record. Rule 6 shows the owner their counts before the next cell starts, so a fault of the setup seen in a cell that ended is not carried into the next cell, whose records are never repeated. A cell that reaches 300 records with at most 15 not ok goes on to the next cell without a pause, as under amendment 1, even if some of them are errors.

The costs. An ended cell has records for its first N dishes only: its metrics are partial and rest on its ok dishes among them, and how many of the 300 dishes it would have answered ok is not measured. Rule 3 is never checked for a cell that ends before its 20th record. When the last cell ends with an error, refusal or substituted record and rule 3 does not stop the run, the run ends without a pause.

Alternatives: Run both cells to 300 records, as amendment 1 registered. Change the settings or the output handling of the Qwen3.5-4B cell, which asks another question and needs a new trial. A rule for the Qwen3.5-4B cell alone. The early end without rule 6.

## D022: Keep the hosted model; neither open-weight model met the bar

Date: 2026-12-03

Decision: The app keeps Claude Sonnet 5.5 with P2 (D009) and runs no model on the device (D001). Neither cell of amendment 1 met the bar, so neither qualifies. This decision was made after the results of amendments 1 and 2 had been seen.

Rationale: Gemma 4 E2B with P2 has 300 records, 6 of them not ok, and an MAE of 199.8 kcal (95% interval 173.5 to 227.9). Its MAE minus that of Claude Sonnet 5.5 with P2 is 107.5 kcal (82.2 to 134.8); the lower end is above the margin of 30 kcal. It overestimates: its signed mean error is 138.2 kcal (107.2 to 170.9), against 2.6 kcal for Claude Sonnet 5.5 with P2. Qwen3.5-4B ended under amendment 2 after 16 records, all invalid with reason not_json, so it has no MAE. Both ran on the owner's PC with greedy decoding, not on a phone (amendment 1, Limits).

Post hoc finding, not a registered result: each of the 16 replies of Qwen3.5-4B, and each of its 11 trial replies, begins with an empty thinking block, the tags `<think>` and `</think>` with only line breaks between them, followed by a fenced JSON object. The registered handling accepts one fence around the whole reply and repairs nothing else, so these replies are not_json. With the block removed, all 16 pass the P2 rules. No rescoring was done. The accuracy of the estimates of Qwen3.5-4B was not measured; under the bar the cell stays not met.

Alternatives: Gemma 4 E2B as an offline fallback, although it missed the bar. An amendment that keeps the empty thinking block out of the replies of Qwen3.5-4B, by a server setting or by the response handling, and runs it as a new cell from a new trial. Other open-weight models, or the sampling their model cards recommend. A measurement on the phone itself.

## D023: Measure Qwen3.5-4B again with a leading empty thinking block removed (amendment 3)

Date: 2026-12-03

Decision: Under amendment 3 of the protocol, Qwen3.5-4B is measured again as a new cell, `qwen3.5-4b-q4_k_m-a3`, from its own trial and on the 300 sample dishes, with the model files, runtime, flags, request settings, dishes, stop rules and bar of `qwen3.5-4b-q4_k_m` under amendments 1 and 2. The response handling gains one step: an empty thinking block at the start of a reply is removed before the text is stripped. The protocol says that a change of response handling after any call applies to all four registered cells, with the scores under the registered handling published beside; so the step applies to those four cells and to Gemma 4 E2B as well. It removes nothing from their records, so their scores stay as published. `qwen3.5-4b-q4_k_m` keeps the registered handling, its records and its outcome, not met, and D022 stands. The owner decided this after the results of amendments 1 and 2 and the post hoc finding of D022 had been seen, and before any kcal error of a reply of Qwen3.5-4B had been computed.

Rationale: D022 found that every reply of Qwen3.5-4B, in the run and in the trial, begins with an empty thinking block that the registered handling does not accept, and that without it all 16 run replies pass the P2 rules. The cell failed on the form of its replies, so the accuracy of its estimates, which the bar of amendment 1 compares with Claude Sonnet 5.5 with P2, was not measured; under the bar the cell is not met. The step removes only a block with nothing but whitespace between its tags; a block with text, or any other departure from the form of the prompt, still fails as registered. Records keep each reply as the server returned it, so the step can be checked on every record: none of the 1,511 records of the four registered cells and of Gemma 4 E2B contains `<think>`, so applying it to them, as the protocol's rule asks, changes no published score. `qwen3.5-4b-q4_k_m` is a cell of amendment 1, not one of the protocol's four; it has ended under amendment 2, and under the step it would no longer have ended. It keeps the registered handling, and its result under it stands beside the new cell.

The costs. The handling was chosen after the form of this model's replies had been seen. In amendment 1's trial its two replies to the same dish were equal byte for byte, so on the first 16 sample dishes its new replies can repeat the recorded ones, whose validity under the step is known; their errors are not. The model is measured twice against the same bar, the second time because the first failed on form, with no correction for the added comparison.

Alternatives: The step for the new cell only, which departs from the protocol's rule on a change of handling after a call. The step for every cell, under which the 16 run replies of `qwen3.5-4b-q4_k_m` would pass the P2 rules after their form had been seen and the cell would no longer have ended, so it would either resume at its 17th dish or stay at 16 records, undecided under the bar. A server setting in place of `--reasoning-format none` that keeps the block out of the reply text, a change of a flag of amendment 1 whose effect on this block is not verified. Rescoring those 16 replies with the step, which covers 16 dishes and so is at best undecided under the bar. No further measurement of Qwen3.5-4B, which leaves its accuracy unmeasured.

## D024: Plan an on-device model with Qwen3.5-4B; keep the hosted model until a measurement on the phone shows it works

Date: 2026-12-03

Decision: `qwen3.5-4b-q4_k_m-a3`, Qwen3.5-4B measured under amendment 3, met the bar of amendment 1, so it qualifies. An on-device model with Qwen3.5-4B is planned as milestone M5. Its first step is a plan; its deciding step is a measurement on the phone. Until a measurement on the phone shows that the model works there, the app keeps Claude Sonnet 5.5 with P2 (D009) and runs no model on the device (D001). D022 stands for the cells of amendment 1: neither met the bar, so neither qualifies. Its statement that the accuracy of Qwen3.5-4B was not measured holds for `qwen3.5-4b-q4_k_m` only; `qwen3.5-4b-q4_k_m-a3` measured it. This decision was made after the results of amendment 3 had been seen.

Rationale: `qwen3.5-4b-q4_k_m-a3` has 300 records, 1 of them not ok (max_tokens), and an MAE of 109.1 kcal (95% interval 95.2 to 123.9). Its MAE minus that of Claude Sonnet 5.5 with P2 is 16.8 kcal (6.0 to 28.4); the upper end is below the margin of 30 kcal. It underestimates: its signed mean error is -18.9 kcal (-37.9 to -0.02), against 2.6 kcal for Claude Sonnet 5.5 with P2. The step of amendment 3 removed an empty thinking block from 299 of its 300 records. An on-device model makes a call free, works offline and keeps the photo on the phone (D020). The bar was met on the PC of amendment 1, with its CPU build of llama.cpp b12927 and greedy decoding; there a call took 21.6 s on average and the server peaked at 5,638 MiB of memory. Nothing ran on a phone. Amendment 1's Limits list how the phone and the app can differ: GPU kernels that add numbers in another order, a conversion for another runtime, and the app's larger image, 768 image tokens for Qwen3.5-4B against 300. So the deciding step is a measurement on the phone, and the hosted model stays until then.

The costs. The step of amendment 3 was chosen after the form of this model's replies had been seen, and the model was measured twice against the same bar with no correction for the added comparison (amendment 3, Limits). Its MAE is 16.8 kcal above that of the hosted model. Until M5 decides, each analysis is still a paid call and the photo still goes to Anthropic.

Alternatives: Use Qwen3.5-4B in the app now, on the measurement on the PC alone. Keep only the hosted model, with no on-device milestone. Gemma 4 E2B, which did not meet the bar (D022).

## D025: Measure Qwen3.5-4B on the author's phone (amendment 4)

Date: 2026-12-03

Decision: Under amendment 4 of the protocol, Qwen3.5-4B is measured as a new cell, `qwen3.5-4b-q4_k_m-phone`, with the model files and settings of `qwen3.5-4b-q4_k_m-a3`, on the author's iPhone 18 Pro: the C client in `App/LocalModel/` linked with the device slice of the llama.cpp b12927 release, every layer of the model and the image encoder on the phone's GPU, in a measurement build of the app, from its own trial and on the 300 sample dishes, with the response handling of amendment 3 and the bar of amendment 1. Beside the bar and not part of it, a usability condition: 300 run records, at least 270 of them with a call of at most 60 seconds, loading the model not counted, and no end of the app's process in the foreground during a call of the run. Rules 7 and 8 replace rules 4 and 5, which were set for the PC, and rules 9 to 11 add pauses and waits for interrupted calls, heat and battery. The cell has one trial and one run, and only the export made after the run has ended is scored. The app offers the model only if the cell meets both the bar and the condition. Whether it does is decided in a later entry after the results have been seen. The owner set the 60-second limit after the seconds per call on the PC had been seen, and approved the amendment after the runner's smoke runs and before any call on a phone.

Rationale: D024 kept the hosted model until a measurement on the phone shows that the on-device model works. The PC cell met the bar, but the phone runs the model on its GPU, through the iOS build of llama.cpp and a C client in place of the server. On the runner's CPU, 5 of 8 replies differed from the PC's from one token on, with the same input, and a differing reply can change its kcal, so differing replies can move this cell across the bar in either direction: only this cell's records decide. Before the first call on the phone, the client files must give the 31 PC replies byte for byte on the PC, and the app's reply handling, which the build uses during the run for amendment 2's early end and rule 3, must give the scorer's status and reason for the 1,200 recorded P2 replies; the import checks every record again. Until the run has ended the screen shows only the progress count and the rule that holds or stops the calls, the owner can end the run only after a stop or a pause under the stop rules, and only the one complete export is scored, so no status, K or reply is seen before the run has ended.

The costs. One phone, one build, one run: the seconds, memory and heat describe this run. This is the third measurement of Qwen3.5-4B against the same bar, at 95% and with no correction for the added comparisons. The status and kcal error of every reply of `qwen3.5-4b-q4_k_m-a3` are public, so for each phone reply equal to the PC's they were known before the run. The build does not separate the system's termination for memory from a crash; both count against the condition. The app's own photos and image path are not measured.

Alternatives: Take the PC's result as the phone's. Measure on the hosted runner, whose CPU took 399 to 691 seconds a call and whose paravirtual GPU could not run the model. A pause after the trial for a report on the PC, after which the run could be dropped once the trial report had been seen. Rule 7 at 14,400 seconds, which would pause runs that can still meet the condition. Counting the model's load in the first call after each load.

## D026: Reply handling removes a leading empty thinking block, as amendment 3 does

Date: 2026-12-04

Decision: The package's reply handling has the step of amendment 3 for every reply, the hosted model's included. After the checks for refusal and max_tokens and before the trim, if the joined text begins at its first character with `<think>`, then zero or more of space (U+0020), tab (U+0009), LF (U+000A) and CR (U+000D), then `</think>`, that block and any of these four characters directly after it are removed, once. The text is compared one Unicode scalar at a time. A reply that holds only the block is empty_text. In D012, "Otherwise the text blocks are joined and trimmed" now has this step between the join and the trim. For each of the 1,200 recorded P2 replies of `claude-haiku-5-5`, `claude-sonnet-5-5`, `gemma-4-e2b-it-q4_0` and `qwen3.5-4b-q4_k_m-a3`, the package gives the scorer's status, reason code, predicted total and token counts. The 16 replies of `qwen3.5-4b-q4_k_m` are not compared: that cell keeps the registered handling.

Rationale: Amendment 4 gives the phone cell the step of amendment 3, and each of its reply texts begins with the empty block that ends the chat prompt (amendment 4, Response handling). Amendment 4 also has the measurement build derive the status of each record with the app's own reply handling, and makes no call on the phone until that handling gives the scorer's status and reason for these 1,200 replies. The scorer applies the step to every cell but `qwen3.5-4b-q4_k_m`, and it removed a block from 299 of the 300 replies of `qwen3.5-4b-q4_k_m-a3` (D024); without the step the package judges those 299 not_json. None of the 1,200 records of the hosted models contains `<think>`, so the step changes the judgement of none of their replies, and one handling serves every model. The evaluation matches the block with a regular expression over code points. Swift groups a scalar with the combining marks after it into one Character, and reads CR LF as one Character. A comparison on Characters would therefore keep a block with CR LF inside it, or one followed by a combining mark, which the evaluation removes.

The costs. A hosted reply that begins with an empty thinking block is now judged on the text after it; under D012's handling it was not_json. None of the recorded ones begins so. With the step the package accepts the 16 replies of `qwen3.5-4b-q4_k_m`, which the scorer judges not_json under the registered handling. The four kinds of input on which D014, as updated by D019, says the parser and the evaluation differ still differ. The 600 replies of the two local cells are judged as the evaluation judged them, so none of these differences changes a status or a total there.

Alternatives: The step for the on-device model only, which would judge a hosted reply that begins with the block differently from the evaluation. A comparison on Characters. The step after the trim, which would also remove a block after leading whitespace, a reply the evaluation keeps not_json.

## D027: The measurement build is a second app, built and archived unsigned beside the app

Date: 2026-12-04

Decision: The measurement build of amendment 4 (D025) is its own app target, `PlateTallyPhoneRun` in App/project.yml, with the bundle identifier `io.github.shyanorn.plate-tally.phone-run`, the display name PT Measure, its code in App/PhoneRun and the package's PhoneRun module, and its own scheme with a unit test and a UI test target. It links the PhoneRun and LocalModel products only; PhoneRun brings Core and Estimation. It links neither Tally, Cost, Ledger nor Energy, so it holds no code that calls the API or reads a key. The app's target, sources and scheme are unchanged and hold no compile condition for the measurement. Both apps link one XCFramework of llama.cpp b12927 with two sources: the device slice is the release's `ios-arm64` slice, merged unchanged and compared byte for byte after the merge, and the simulator slice is built in the job from the same commit with llama.cpp's own build-xcframework.sh. The iOS workflow builds both apps and their tests for the simulator, archives both for a device without signing, and fails when the llama binary in either unsigned archive differs from the release's device binary. It writes BuildInfo.json into the measurement app (the commit, the run number and attempt, `entitlement` false, and the SHA-256 of the release zip, of its device binary and of the two client files) and fails when the archived app holds another BuildInfo.json or another llama.cpp LICENSE. The job's limit is 60 minutes, up from 45. The measurement app downloads its files at Start, in the foreground: leaving the foreground stops the downloads, and a file cut off is fetched again from its first byte at the next Start.

Rationale: With one bundle identifier, which a compile condition on the app's target would give, installing the measurement build would replace the app on the author's phone, and the two model files, 3,707,660,704 bytes, would stay in the container the app then uses. As a second app the two are installed side by side, deleting the measurement app deletes its 3,831,772,502 bytes of downloads, and the increased memory limit of M5.8 can be given to its App ID alone. Amendment 4 names the bytes the phone runs: the release's device binary, SHA-256 `163c8b71e01b414047ae436cc44e5fff7d11eb9f8b513893556e0c94eafe71b5`, whose zip anyone can check against the release's digest. The release zip holds the device and macOS slices only, so the job builds the simulator slice from the same commit with the same script; the simulator builds and tests use it, and the phone never runs it. Signing for the phone may add a code signature to the binary, so amendment 4 rests the identity on the unsigned archive; every run checks both archives, and the run that uploads the measurement build at G1 must pass the check. Run 47279497994 on 55dfe05 took 32 minutes 25 seconds: building the simulator slice took 9 minutes 10 seconds of it, and the measurement app's build, archive, tests and export check 4 minutes 52 seconds. A cut download costs time, not correctness: each file is placed only after its SHA-256 matches, and the screen stays on while the app is in the foreground.

The costs. At G1 the measurement app needs a second App ID and app record in the author's developer account. Each run of the job takes about 5 minutes more. The tests of both apps run on the simulator slice built in the job, so the release's device binary runs in no test of CI. A cut model file starts again at the first of its 3,032,091,584 bytes.

Alternatives: One app target with a compile condition and a second XcodeGen include, which gives one bundle identifier, the replacement above and a condition in the app's entry. A second workflow file for the measurement build, whose run numbers would start again at 1 (D010). Linking llama.cpp for device builds only, with a client that is an empty stub on the simulator, so no simulator test reaches llama.cpp. Building both slices in the job, so the phone would run bytes that only this project's CI has seen, not the release's. Resuming a cut download, which saves time only.

Update 2026-12-11: The measurement app, the llama.cpp XCFramework that both apps linked, and the workflow steps that built, archived, tested and checked them are removed. The app links no llama.cpp (D034).

## D028: Signing and upload with the team's API key, only in runs started by hand

Date: 2026-12-07

Decision: The iOS workflow signs and uploads both apps when it is started by hand with the input `signing`. `none` runs the unsigned job unchanged. `export` also archives both apps signed, exports them for App Store Connect and checks the exports. `upload` also uploads both to TestFlight and waits up to 25 minutes in all for the processing state of both builds. A push to main has no inputs, so it runs `none` and never signs. Signing is automatic: xcodebuild gets the team from the repository variable DEVELOPMENT_TEAM and the team's App Store Connect API key (Admin role) from the secrets ASC_KEY_ID, ASC_ISSUER_ID and ASC_KEY_P8, with -allowProvisioningUpdates, and makes the certificates and profiles it needs. The key file is written under the runner's temporary folder with mode 600, after the last step that runs third-party code, and a step that always runs removes it. The build number is the run number and the attempt, such as 61.2, in every run. The export options are method app-store-connect, automatic signing, the team, the build number as built, and TestFlight internal testing only; the builds are for the author's phone and are never submitted for review. The measurement app's App ID has the increased memory limit and its target the entitlement (M5.8); the app has neither. Its BuildInfo.json says `entitlement` false in the unsigned archive and in the tests and true in the signed archive. The check of the exports fails unless both apps carry the run's build number and no get-task-allow, the measurement app carries the entitlement and that BuildInfo.json, and the app carries no increased memory limit. Both Info.plists keep ITSAppUsesNonExemptEncryption false: the app's only encryption is HTTPS through URLSession and the system's keychain, and the measurement app's is HTTPS; its CryptoKit calls compute SHA-256 digests only. The job's limit rises from 60 to 90 minutes.

Rationale: One workflow file keeps one counter of runs (D010). A re-run keeps its run number, so the run number alone would repeat when a failed upload is run again; with the attempt every upload of an app has a higher number than the one before. A push builds what was merged and needs no key, so no push gets one. Automatic signing with the API key keeps no certificate, profile or private signing key in the repository's secrets and leaves nothing to renew by hand. The export to a file lets the run check what it signs; the upload signs again with the same options. The unsigned archives and their check stay in every run, so the run that uploads the measurement build passes the check of amendment 4.

The costs. Any step after the key is written could use it with the Admin role, so those steps run only xcodebuild, the system's tools and this file's own scripts. An upload run takes the time of both signed archives, two exports per app and the processing wait on top of the unsigned job.

Alternatives: A distribution certificate and profiles kept in secrets with manual signing, renewed each year. A second workflow file for signing, which would count its runs from 1 (D010). Signing in every run, pushes included. The run number alone as the build number. fastlane, a larger tool than two xcodebuild commands need.

Update 2026-12-08: "The export options are method app-store-connect, automatic signing, the team, the build number as built, and TestFlight internal testing only; the builds are for the author's phone and are never submitted for review." now holds for the measurement app only. The app's builds are uploaded without TestFlight internal testing only, so they can go to an external TestFlight group and through Beta App Review (D033).

Update 2026-12-11: A run started by hand with `export` signs, exports and checks the app alone, and one with `upload` also uploads it. The check of the export reads the app's build number and get-task-allow; the checks of the measurement app's entitlement and BuildInfo.json, and of the app's lack of the increased memory limit, are removed with the measurement app, and the processing wait covers one build (D034).

Update 2026-12-16: A signed run revokes the development certificates its archive made before it ends, and the steps after the key is written also run .github/scripts/asc.py (D052).

## D029: Stop the measurement on the phone; the app calls the hosted model only

Date: 2026-12-07

Decision: The owner stopped the measurement of Qwen3.5-4B on his phone (amendment 4, D025) on 2026-12-07, before it ran. M5.9, M5.10 and M5.11 will not run. The app calls Claude Sonnet 5.5 with P2 only (D009) and runs no model on the device (D001). The plan of D024 ends here. The measurement app and the on-device code (App/PhoneRun, App/LocalModel, the package's PhoneRun module, their tests and their CI steps) stay in the repository, unused; the app still links LocalModel and calls it from no screen.

Rationale: After build 36.1 of the app was installed on his phone, the owner judged the hosted model good in use, and the model runs off the phone.

The costs. Whether Qwen3.5-4B works on the phone stays unmeasured, so the phone cell of amendment 4 has no records. Each analysis is still a paid call, and the photo still goes to Anthropic. CI still builds and tests the measurement app in every run (about 5 minutes, D027), and a run started by hand with `export` or `upload` still signs it, and with `upload` uploads it (D028).

Alternatives: Run the measurement as planned. Remove the measurement app and its CI steps now.

Update 2026-12-07: "The app calls Claude Sonnet 5.5 with P2 only (D009)" no longer holds: it calls Claude Sonnet 5.5 by default or Kimi K3.1 Pro, each a hosted model with P2, and still runs no model on the device (D032).

Update 2026-12-11: "The measurement app and the on-device code (App/PhoneRun, App/LocalModel, the package's PhoneRun module, their tests and their CI steps) stay in the repository, unused; the app still links LocalModel and calls it from no screen." no longer holds: they are removed, App/LocalModel keeps only the two client files and the chat prompt, and the app links no llama.cpp (D034).

## D030: Today on the start screen, a history in place of the date picker, the photo sources in a menu, and the meal time without shared glass

Date: 2026-12-07

Decision: The day view always opens on today. The date picker in its toolbar goes, and a calendar button in its place opens a history: one list of the days that have a meal, newest first, each with its date, its number of meals and its intake (R28). A tap on a day opens that day's view above the history, with its meals, which open and delete as on today; the row of today goes back to the start. A past day has no Add meal bar, because a new meal and the converter add to today. The history shows no expenditure and no difference (R15, D004). It is summed from the stored meals each time it is shown (`Ledger.dayTotals`), with no new field and no migration. Add meal opens a menu of the photo sources that grows out of the button: Take photo with a camera icon, only where the device has a camera, and Choose photo with a photo icon. While the key is missing or the daily limit is reached, the button shows the refusal as before (R19, R20). On the meal screen the date and time picker leaves the toolbar's shared glass: its own capsules show alone, and the delete button of a saved meal keeps its own circle.

Rationale: On build 36.1 the owner found two boxes at the top right and no list of past days. iOS 26 sets each toolbar item on a glass capsule, and the compact date picker draws its own grey capsule inside it. The picker showed one day at a time. Expenditure is not stored per day: it comes from the current profile, so a column of it would show the same figure on every row. The owner also found that the choice of photo source popped up abruptly and had no design: it was a dialog with no title attached to the whole screen, so it appeared apart from the button. The meal screen had the fault of the day view: the picker's date and time capsules sat inside a glass capsule shared with the delete button.

The costs. A given past day takes two taps and a scroll, where the picker took a date. A past day shows the expenditure of the current profile, as the picker's past days did.

Alternatives: A compact date picker without the glass beside a history button. Rows with the current expenditure, the same on every row, or with a difference, which D004 excludes. A chart. A sheet of the two photo sources.

Update 2026-12-16: "Add meal opens a menu of the photo sources that grows out of the button" no longer holds: today has buttons for the camera, the photo library and the converter, and no Add meal (D048).

Update 2026-12-16: A row of the history shows the date short, with the year when it is not the current one (D049).

## D031: Measure Kimi K3.1 Pro on Moonshot AI's mainland platform (amendment 5)

Date: 2026-12-07

Decision: Under amendment 5 of the protocol, Kimi K3.1 Pro (Moonshot AI) is measured as a new cell, `kimi-k3.1-pro`, with P2 on the 300 sample dishes, after its own trial of 11 calls. The calls go one at a time through the SDK of the registered run to the Messages-compatible endpoint of Moonshot AI's platform for mainland China, with effort low and max_tokens 4,000. The cell is judged by the bar of amendment 1 against Claude Sonnet 5.5 with P2, with amendment 2's early end and the reply handling of amendment 3. Its cost is counted in CNY at the platform's prices: the run stops once the records of the amendment cost more than ¥23.00 (rule 12), with a call that ended without an HTTP status counted as the largest call assumed, and no sample dish is called if the trial's cost plus 300 times its mean cost per call that may have been billed is above ¥23.00, or if no trial call returned a reply. A refusal by the platform for the key, the account or its limits stops the run without a record (rule 13), so it never counts against the model. The rules were set before any reply of this model to a Nutrition5k image or to P2 had been seen; the results of the cells of the protocol and of amendments 1 and 3 had been seen. The owner approved the spending cap of ¥23.31 from his balance on the platform and the platform's terms for the data sent. Until a later decision adds the model, the app calls Claude Sonnet 5.5 only (D009, D029). The app adds it only if the cell meets the bar; whether it does is decided after the results have been seen. The outcome of the cell is added below this entry as a dated update line.

Rationale: The owner asked for a second model API for people in mainland China, to be measured with Kimi on the mainland platform, where he has a balance. Of the three models its Messages endpoint serves, K3.1 Pro has the lowest prices per token. The endpoint takes requests in the Anthropic Messages format that the evaluation and the app already use. At Claude Sonnet 5.5's mean P2 tokens a call costs ¥0.0156 before thinking, about what a Sonnet call costs (0.00234 USD at 6.6686 CNY per USD). The model always thinks, and its thinking tokens are billed as output; how many it uses at effort low is not known before the trial, so the trial projects the cost of the run before any sample call. Effort low is the lowest the model allows. The protocol's 600 output tokens leave little room for thinking, and its rule 2 compares tokens per call with an estimate made for replies without thinking, which says nothing about this cell; rule 12 and the trial check bound the cost instead. The bar of amendment 1 is used unchanged, so this cell is judged as the open-weight cells were (D020). The cost is counted in CNY, the currency of the prices and of the owner's balance, so no exchange rate enters a rule.

The costs. One reply per dish, at the model's fixed temperature of 1.0 and effort low only. The calls go from the owner's PC in Australia to the platform for mainland China, so the seconds per call do not describe a user there. The platform gives no formula for the tokens of an image, and the app's 1024 px JPEG may use more than the evaluation's PNG. Moonshot AI's terms let it use the inputs and outputs of the calls to improve its service; the inputs here are public dataset images and the fixed prompt. This is one more comparison against the same bar, at 95% and with no correction for the added comparisons.

Alternatives: Moonshot AI's international platform, whose accounts, balances and keys are separate from the mainland platform's. Effort high or max, which think longer and cost more per call. Rule 1 in USD at a fixed exchange rate. Hosted models of other vendors in mainland China, which need other accounts. Adding the model to the app without a measurement.

Update 2026-12-07 (UTC): The cell met the bar of amendment 1. N is 300 and K is 0. D, the MAE of `kimi-k3.1-pro` minus that of Claude Sonnet 5.5 with P2, each on its own ok dishes, is 20.3 kcal, with the 95% interval [10.9, 29.9]; U is 29.897 kcal as computed, at most M = 30 kcal. Its MAE is 112.6 kcal (95% interval 99.9 to 125.6) and its signed mean error 40.8 kcal (23.3 to 58.3). The trial and the run cost ¥7.6464 (¥0.2292 and ¥7.4173, each rounded) of the ¥23.00 of rule 12, the run at 175.5 thinking tokens per reply on average, and no stop or pause fired. Whether the app offers the model is decided in a later entry, after these results (`docs/evaluation-results.md`, Amendment 5).

## D032: Offer Kimi K3.1 Pro as a second model; Claude Sonnet 5.5 stays the default

Date: 2026-12-07

Decision: The app offers Kimi K3.1 Pro (Moonshot AI), on Moonshot AI's platform for mainland China, as a second model beside Claude Sonnet 5.5, which stays the default. Settings has a model choice and the key field of the chosen model; each provider's key is its own keychain item and goes only to that provider. A Kimi call is the request of amendment 5: `kimi-k3.1-pro` at `https://api.moonshot.cn/anthropic/v1/messages`, the key as a bearer token in the `Authorization` header, `output_config` effort low, `max_tokens` 4,000 and no `thinking` field, with the same image, prompt P2 and reply handling as Sonnet's; its thinking blocks are ignored, and the call may take 120 s. Its cost is in CNY at the platform's prices read 2026-12-07T12:18:39Z, with the cache counts of its usage. Each call record holds its currency, records written before read as USD, and the totals show one line per currency. The daily call limit counts the calls to both models together. The request to Anthropic is unchanged, byte for byte. This decision was made after the results of amendment 5 had been seen.

Rationale: The owner asked for a second model API for people in mainland China (D031), and the cell met the bar of amendment 1: 300 records, none not valid, and its MAE is 20.3 kcal above Claude Sonnet 5.5's with P2, 95% interval [10.9, 29.9], so the upper end is within the margin of 30 kcal (`docs/evaluation-results.md`, Amendment 5). The app sends the measured request fields and prompt; a free-form endpoint or model id would call something unmeasured. The cost is shown in CNY because the platform bills in CNY, so the figure matches the bill without an exchange rate that changes every day. The call is given the evaluation's 120 s, since the app's 60 s for Sonnet (D015) would have ended 23 of the 300 calls of the run, the longest of which took 87.2 s (`eval/results/per_call_kimi.tsv`). Sonnet stays the default because its MAE is the lower one: 92.3 kcal against 112.6 kcal.

The costs. Kimi K3.1 Pro is less accurate than the default: its MAE is 20.3 kcal higher, 95% interval [10.9, 29.9], and the upper end of that interval, 29.897 kcal as computed, met the bar of 30 kcal with 0.1 kcal to spare. It overestimates: its signed mean error is 40.8 kcal (95% interval 23.3 to 58.3), 38.2 kcal above Sonnet's (95% interval of the difference 25.5 to 51.0). The measurement took one reply per dish, at the model's fixed temperature of 1.0 and effort low only. It sent the dataset's 640 x 480 PNGs; the app sends JPEGs with a 1024 px long side, and the platform gives no formula for the tokens of an image, so the app's cost per call and its accuracy may differ. In the run a call cost ¥0.0247 on average, with 175.5 thinking tokens per reply billed as output, against 0.002342 USD for a Sonnet call in the evaluation. The seconds per call (mean 29.2, median 25.2, 90th percentile 57.8) were measured from the owner's PC in Australia, not from mainland China. With Kimi chosen, the photo goes to Moonshot AI, whose terms let it use the inputs and outputs of the calls to improve its service and store personal information in China; the owner accepted these terms, and the privacy section of the specification states them. A user of both models needs a key of each, and the totals in two currencies are not added. This is one more comparison against the same bar, at 95% and with no correction for the added comparisons (D031).

Alternatives: Keep Claude Sonnet 5.5 as the only model. Make Kimi K3.1 Pro the default. Offer Moonshot AI's international platform as well, whose accounts and keys are separate. Show Kimi's cost in USD at a fixed exchange rate, or add the two currencies into one total. A free-form endpoint or model id. Effort high or max, which are not measured.

Update 2026-12-23: "Claude Sonnet 5.5, which stays the default" no longer holds: Claude Opus 5.6 replaces it (D061). Kimi K3.1 Pro stays the second model.

## D033: Upload the app for external TestFlight testing; the measurement app stays internal only

Date: 2026-12-08

Decision: The app's builds are uploaded without the export option TestFlight internal testing only, so a build can go to an external TestFlight group and through Beta App Review. The measurement app keeps the option, so its builds stay internal only. Each app has its own export options file in the workflow. This changes the part of D028 that says the export options include TestFlight internal testing only and that the builds are never submitted for review. The app is still not released on the App Store.

Rationale: The owner decided on 2026-12-08 to submit the app for Beta App Review in an external group. The option is fixed when a build is uploaded, so no build uploaded before this change can be offered to an external group.

Alternatives: Keep both apps internal only. Drop the option for both apps.

Update 2026-12-11: The measurement app is removed (D034). "Each app has its own export options file in the workflow" no longer holds: the workflow writes the app's options, without TestFlight internal testing only.

## D034: Remove the measurement app and the on-device model code

Date: 2026-12-11

Decision: The measurement app of D027 and the code of the on-device model leave the repository: the app target `PlateTallyPhoneRun` with its unit and UI test targets, its scheme and its icon (App/PhoneRun, App/PhoneRunUnitTests, App/PhoneRunUITests, App/Icons/PhoneRunIcon.svg), the package's PhoneRun module and its tests, the LocalModel package, which the app linked and embedded with the llama.cpp b12927 XCFramework, their steps in the iOS workflow, and the workflow of the smoke run (local-model-smoke.yml). The iOS workflow no longer starts on a change of eval/plate_eval/phone.py or of the export fixture. It builds, tests and archives one app; a run started by hand with `export` also signs and checks that app, and one with `upload` also uploads it; its evidence step records the bytes of the unsigned app. App/LocalModel keeps three files that nothing builds: the two client files and the chat prompt, which amendment 4 names by SHA-256 and the evaluation's tests read. eval/ is unchanged. `App/LocalModel/Fixtures/fixture.json`, which amendment 4 names for the prompt batches, was removed in a52123b and stays at f35f415; the amendments are registered text and do not change. This replaces the sentence of D029 that keeps the measurement app and the on-device code in the repository, and the parts of D010, D016, D017, D027, D028 and D033 that describe the measurement app. The record of the measurement stays in D024 to D029, amendment 4, the evaluation code and the commits before this entry.

Rationale: The measurement was stopped before it ran (D029), and no screen called LocalModel. In the unsigned archive of run 47996562895 on f35f415, llama.framework took 14,013,105 of the app's 15,240,571 bytes. Of that run's 40.0 minutes, five steps for llama.cpp and the measurement app took 925 s, 15.4 minutes: the checkout of llama.cpp 151 s, its simulator slice 447 s, the measurement app's build 54 s, its archive 59 s and its tests 214 s. A run started by hand also signed and uploaded the measurement app, which has no use.

The costs. A new measurement on the phone needs the code back from git history and a new build and upload of the measurement app. The check that the llama binary in the unsigned archive is the release's device binary goes with the code. The three files kept in App/LocalModel are not compiled by any build or test.

Alternatives: Keep the code unused, as D029 did. Keep the measurement app and drop only the LocalModel link from the app. Remove App/LocalModel whole and change the evaluation test that reads its files.

## D035: A meal has at least one item

Date: 2026-12-11

Decision: No meal without items is saved. The Save button of a draft is off while the draft has no items: after a reply with an empty list, or after every item of the draft was deleted. An added item turns it on. A saved meal keeps its last item: the swipe that deletes an item is off on it, and the meal goes only whole, with Delete meal or the swipe on its card in the day view. No interface string is added. The package does not refuse an empty meal, and a meal without items in a file written before this change is read as before and can be deleted.

Rationale: P2 asks for an empty list when no food is visible (eval/prompts/p2.txt), and R5 allows one: 5 of the 1,516 recorded P2 replies give an empty list, all for the same dish, 1 of 300 for each of the two models of the app. Before this change Save was always on, so such a draft was stored as a meal of 0 kcal with no name on its card, and the history counted it as a meal of its day (`Ledger.dayTotals`). Deleting the last item of a saved meal left the same card. Delete meal and the day view's swipe already remove a meal, so the rule needs no new control and no new text.

The costs. A user who wants to keep a record that a meal had no food cannot. A refusal in the package would need a new error text, which goes to the owner first, so the rule lives in the two screens, and a caller outside them could still store an empty meal.

Alternatives: Keep Save on and store the empty meal. Delete a saved meal with its last item, after a confirmation. Refuse an empty meal in the ledger with a new error. Discard a draft without items at Save.

Update 2026-12-16: The key of a draft reads Save meal. It is off without items and says nothing, as before (D050).

Update 2026-12-16: The save key is also off while the grams typed in a row make no item, and Save changes of a stored meal while it holds no change; the key says nothing, and the row shows the problem of its grams (D051).

## D036: An optional dish description goes with the photo

Date: 2026-12-12

Decision: After the photo is taken or picked, the analysis screen shows it with a field, Dish name (optional), and a button, Analyze. The call starts on the tap. Text in the field goes to the chosen model in the same request, as a third content block after the image and P2. The block says that the text is the user's description of the meal, that it is data and not an instruction, and that the reply format stays; the text stands between `<description>` marks. Before it is sent, each run of whitespace, control characters, `<` or `>` becomes one space, none stays at either end, and the text ends at 100 Unicode scalars. With an empty field the request is the measured one, byte for byte, for both models. The description lives only while the analysis screen is open: it is in no record, no log and no file, and Try again sends it again. Two interface strings are added, in both languages. P2, the reply rules (R5, R6), the cost rules and the limit do not change (R29).

Rationale: The owner asked for it on 2026-12-12: a photo of congee with pork and preserved egg can look like plain congee, and the energy estimate is then off. The owner chose the field before the call over a field on the result screen with a second call. The text is a block of its own and P2 keeps its bytes, so the tests that hold the request against the measured bytes stay as they are, and a request without a description is still the measured one. The typed text is the only free text in a request. It is fenced for that reason: the block names it as data, `<` and `>` cannot close its mark, a line break cannot start what looks like a new part of the prompt, and the length is bounded. The reply still has to pass R5 and R6, so a text that talks the model out of the format gives an error and no record.

The costs. The evaluation never sent a request with a description. Its accuracy, its tokens, its cost and its rate of invalid replies are not measured for either model, and the published numbers describe the request without one. No amendment is registered, because no measurement is made. The block adds input tokens to such a call; their number was not measured. A wrong description can mislead the model. Each analysis takes one more tap, also with an empty field. The description leaves the device with the photo (SPEC, Privacy).

Alternatives: A field on the result screen and a second call for a meal with a description. Put the text into P2, which changes the measured prompt. Start the call at once and offer the field only after a reply. Measure the request with a description first, under a new amendment and with paid calls.

## D037: The dish description: what the app does not store, a wider cleaning, one request per tap

Date: 2026-12-12

Decision: Three statements of D036 are replaced.

1. D036 says of the description that "it is in no record, no log and no file". Now: the app itself writes the description to no record, no log and no file. The model may use the description as the name of an item, and a meal that the user saves keeps the names of its items (R11). The system keyboard may learn the words typed into the field. The app leaves the keyboard's autocorrection and suggestions on and has no control over what the keyboard keeps.
2. D036 says that each run of whitespace, control characters, `<` or `>` becomes one space. Now 18 brackets that look like `<` or `>` become a space as well: U+2039, U+203A, U+2329, U+232A, U+276C, U+276D, U+276E, U+276F, U+2770, U+2771, U+27E8, U+27E9, U+3008, U+3009, U+FE64, U+FE65, U+FF1C and U+FF1E. Format characters (Unicode category Cf) are left out and leave no space. The rest of the cleaning and the limit of 100 Unicode scalars stay.
3. D036 says that the call starts on the tap. Now also: a tap sends one request at most. An analysis screen that left during its call and comes back sends nothing. It shows the field and Analyze again, and the next tap sends (R7, R29).

Rationale: 1. The stand-in model of the UI tests answers with the description as the name of its one item, and a hosted model can do the same, so "no record" promised more than the app controls. What the keyboard learns is the system's, in this field as in any other. 2. Chinese text has fullwidth forms of the two signs, U+FF1C and U+FF1E, and they and the other brackets can pass for the marks around the text when a model reads them. A zero width space or a mark that turns the direction of the text shows nothing and can hide what a text says. Neither can break the JSON of the request, which the tests of D036 hold; the wider cleaning is about what the model reads. 3. A screen that leaves cancels its call. Its task runs again when it comes back, and it sent the request a second time without a tap: a retry that nobody asked for (R7), and a second billed call. The count of the taps and the check that a tap is claimed once are in the package (`Attempts`), where a test holds them.

The costs. The list of brackets is not complete: Unicode has more signs that resemble the two. The category Cf also has a few visible signs, such as the Arabic number sign U+0600, and they are left out with the rest. An emoji joined from several by U+200D reaches the model as its parts, and a script that needs U+200C or U+200D between letters loses them. After a screen comes back, the user taps Analyze again; the call that the screen cancelled may have been billed by the provider and is not in the log when no reply came back. The tap is claimed before its request leaves, so a screen that leaves in between has sent nothing and waits for a tap all the same: one request at most, not exactly one. The keyboard keeps learning.

Alternatives: Turn the keyboard's autocorrection and suggestions off for the field, which also changes how Chinese is typed. Normalise the whole text (NFKC), which rewrites characters that are no brackets, such as fullwidth letters. Keep the second request when the screen comes back. Show the spinner when the screen comes back and send nothing, which leaves a screen that never ends.

## D038: A sedentary activity level, factor 1.25

Date: 2026-12-15

Decision: A fifth activity level, Sedentary, with the factor 1.25, comes first in the settings, before At home. D003's four factors and their stored names stay, so a saved choice reads as before, and Light stays the default. The label is the app's own name for the choice; it takes the word of the source's category. One interface string is added, in both languages (R13).

Rationale: The owner asked for it on 2026-12-15, for days spent mostly sitting or lying down. The lowest factor of D003, 1.40, is the lowest value of the FAO/WHO/UNU range for a sedentary or light activity lifestyle. The new factor is from the Institute of Medicine, Dietary Reference Intakes for Energy, Carbohydrate, Fiber, Fat, Fatty Acids, Cholesterol, Protein, and Amino Acids (National Academies Press, 2002/2005), chapter 5, Energy. Page 157 defines the sedentary category as a physical activity level (PAL) of at least 1.0 and below 1.4. Table 5-12 on page 161 gives the sedentary range as 1.0 to 1.39 and its PAL as 1.25. Page 158 says that energy expenditure in sedentary individuals reflects basal expenditure, the thermic effect of food and the activities required for independent living. The newer report, Dietary Reference Intakes for Energy (National Academies Press, 2023), sets its categories from approximate quartiles of PAL in doubly labeled water studies (chapter 7, page 147). Its lowest category, inactive, spans a PAL of at least 1.0 and below 1.53 and is headed PAL ~1.4 (Table 7-1, page 148), so 1.25 is inside its range and below its heading. PAL is total over basal expenditure, so, as in D003, its product with a resting value is an approximation.

The costs. 1.25 is below the ranges of FAO/WHO/UNU 2001 that D003 cites, whose lowest category starts at 1.40, and below the PAL that heads the lowest category of the 2023 report, which is the factor of At home. The factors now come from two sources. Five segments share the width that four had, so each label has less room on the settings screen.

Alternatives: Lower At home to 1.25, which changes D003 and the meaning of a saved choice. A factor typed by the user. Keep four levels.

## D039: The field for the dish description counts as the request does

Date: 2026-12-16

Decision: The field counted every Unicode scalar typed and stopped at 100 (R29). Now it counts as the cleaning before the request does (D036, D037): a format character takes no room, a run of whitespace, control characters or brackets takes the room of the one space it becomes, and none counts at either end. The field takes text until the text to send holds 100 Unicode scalars, and then it ends at the last scalar sent. The text sent and its limit stay as they are.

Rationale: D037 leaves format characters out of the text sent, and the field still counted them. A pasted run of 100 zero width spaces filled the field with nothing visible, and the dish name after it was cut off, so the request went without a description. With one count for both, what the field shows past the cleaning is what is sent, and the limit is reached by visible text only.

The costs. The field can hold more than 100 scalars when many of them are invisible or whitespace; the request leaves them out or joins them, as before. Each change in the field reads the whole text once.

Alternatives: Remove format characters from the field as they are typed, which changes text on the screen, such as an emoji joined by U+200D. Keep the count of the field and the gap, which typing alone does not reach.

## D040: The field for the dish description cuts its own text, after a composed character is chosen

Date: 2026-12-16

Decision: The field for the dish description is a UIKit text field that cuts its own text at the limit on each change and then hands the text to the screen. It was a SwiftUI text field whose bound text the screen cut after each change. Text that the keyboard is still composing, the marked text such as pinyin before a character is chosen, is not counted: the cut comes with the change that commits it, or when the typing ends. Text outside the marked part is counted at once. The field keeps the font, the colours and the outline of the design.

Rationale: A UI test that types 110 digits fast saw 103 in the SwiftUI field once in three runs, and the 103 stayed for 5 s (iOS build #62, 2026-12-12). The likely cause is the way back to the field: the cut set the bound text to the 100 characters that the field had shown before the key, so SwiftUI saw no change and did not update the field. A field that cuts itself has no way back: after each change the text on the screen and the text handed on are the same. A cut inside a composition ends it and loses what was typed for it, so the cut waits until the character is chosen.

The costs. The field is UIKit code in a SwiftUI screen, and its font and colours are set a second time in UIKit. While a character is composed at the limit, the field shows more than the limit until the character is chosen, and the chosen character is then cut. A cut moves the caret to the end of the text.

Alternatives: Cut the SwiftUI field one update later, which depends on when SwiftUI updates the field. Refuse a key at the limit in the delegate of the field, which the composition of a character does not pass through the same way.

## D041: The item form says why the meal refuses an item

Date: 2026-12-16

Decision: When the meal refuses the item of the form, such as a 21st item (R10), the form stays open with what was typed and shows the problem in its three parts under the fields, as it shows a problem of the fields. The next change of the form clears it. The text comes from the package in English (D015), so no interface string is added. Save stays on while the item itself is valid, and the Add item row stays on at 20 items.

Rationale: The review of d24b9b0 found that Save on a 21st item did nothing and said nothing (B01). The button follows the item alone, and the refusal of the meal was dropped without a word, which R26 does not allow. The owner chose on 2026-12-16 to show the problem in the form and to add no hint at the entry.

Alternatives: Turn Add item off at 20 items, or say at the entry that the meal is full, which needs a new string.

## D042: The item form closes only once the meal took the item

Date: 2026-12-16

Decision: The form of an item hands the changed meal to its screen and waits for the answer. On a stored meal the answer is the write of meals.json: the form closes after a successful write, and after a failed one it stays open with the values the user typed and shows the problem in its three parts. A draft keeps the meal in memory and always takes it. The alert "Could not save" of the meal screen stays for a change of the time and for a removed item. No interface string is added.

Rationale: The review of d24b9b0 found that a stored meal whose write failed closed the form all the same (B02). D015 keeps the old record when a write fails, which is right, but the 300 g the user had typed went with the form, and the alert came from a screen behind a sheet that was closing. The owner chose on 2026-12-16 that the sheet closes only after a successful write.

Alternatives: Keep closing the form and show the alert on the meal screen, which loses the input. Retry the write.

Update 2026-12-16: On a stored meal that holds typed grams, the change of the form joins them and the form closes; Save changes writes them all, and a refused write keeps them as typed (D051).

## D043: The converter refuses a meal of another day

Date: 2026-12-16

Decision: The converter fixes its target meal when it opens: the latest meal of today, or a new meal. When the item is added, the model checks that the target meal is of today. A meal of another day, which a converter left open past midnight still offers, is refused with a new error of the package, in English as D015 has it: "the meal is from another day: expected a meal of 2026-11-24, saw a meal of 2026-11-23". Nothing is written. The converter then shows the problem and moves its target to the latest meal of the new day, or to a new meal when it has none, so the user sees the new target before the next tap. The item is never moved to another meal without that tap. No interface string is added.

Rationale: The review of d24b9b0 found that a converter opened before midnight and used after it added the item to the meal of the day before (B03). The intake of today did not change, and R27 and D030 say that the converter adds to today. The owner chose on 2026-12-16 to refuse and show the new target rather than move the item without a word.

The costs. A converter used across midnight takes one more tap.

Alternatives: Add the item to the latest meal of the new day at once. Follow the clock in the menu while the converter is open, which changes the target under the user's finger.

Update 2026-12-18: The converter opens on a new meal, and after a refusal its target moves to a new meal (D058).

## D044: A failed analysis at the limit offers no new call

Date: 2026-12-16

Decision: The screen of a failed analysis offers Try again only while a new analysis may start. When the daily limit is reached, or the key of the chosen model is missing, it keeps the reason code, the message and the billed cost of the failed call, and in place of the button shows the refusal with the texts of the day's alert: Daily limit reached and the count of calls, or No API key. No interface string is added.

Rationale: The review of d24b9b0 found that with a limit of 1 a billed reply that was not JSON left Try again on the screen, and a tap on it was refused before any request left and replaced the code and "Billed $0.0035" with the refusal (B04). No call was sent and nothing was billed twice, but the screen offered a step that could only fail and lost what the user had paid for. The owner chose on 2026-12-16 to drop the button and keep the code and the cost.

Alternatives: Keep the button and show the refusal below the old failure. Disable the button, which says nothing about why.

## D045: A profile field saves blank or a value the profile takes

Date: 2026-12-16

Decision: The height, the weight and the age in settings are saved when the typing in the field ends: when the field loses focus, on the keyboard's Done, and when settings close by Done or by a swipe down. Nothing is written while a field is being typed in. The text is then saved only when it is blank, which unsets the value, or a value that the profile takes: a number above 0, and for the age a whole number above 0. Any other text, such as 0, 30.5 or a pasted word, stays in the field, the stored value stays, and a problem in its three parts under the profile card names the field once its typing has ended: "the age was not saved: expected a whole number above 0, or nothing, saw "0"". The rule is in the package (`UserSettings.take`). The text is in English, as D015 has it, so no interface string is added. The sex, the activity level and the rest of settings are saved as before.

Rationale: The review of d24b9b0 found that every key in these fields wrote the settings file at once, so an age changed to 0 was stored as 0 and 30.5 as no age (B07). Either way the profile ended, the expenditure of the day turned into Add profile, and nothing said which field was at fault. A check on each key alone was not enough: a value deleted key by key passes through blank, which unsets it by the same rule, so an age of 30 replaced by 0 still ended the profile. The test of the first fix found this on the simulator, and saving at the end of the typing closes it. D015's rule that an age with a fraction is no profile value stays; only the overwrite of a good value goes. The owner chose this on 2026-12-16.

The costs. A field can show text that is not the stored value until the user corrects or clears it; the next opening of settings shows the stored value. A value typed and not yet ended is not on the day until the field loses focus or settings close. A write that fails as settings close by a swipe has no screen left to show its alert.

Alternatives: Check each key and save it, which the first fix did and which unsets a value on its way through blank. Round an age with a fraction.

## D046: The meal of an analysis is at the time its call started

Date: 2026-12-16

Decision: The draft meal of an analysis takes the time at which its call started, the time that the call log records for it, in place of the time its reply came back. The user can change it on the meal screen as before. Nothing is read from the photo.

Rationale: The review of d24b9b0 found that a photo analysed at 23:59 whose reply came back at 00:01 made a meal of the next day, while its call counted on the first day (B10). R11 sets no default time of a meal; the moment the user asked for the analysis is the nearest to the meal that the app knows. The owner chose it on 2026-12-16.

Alternatives: The time of the reply, as before. The time the photo was taken, from its metadata, which the app drops (R3).

## D047: Per 100 g the add button of the converter names its meal

Date: 2026-12-16

Decision: Per 100 g the button at the bottom of the converter reads "Add to" and the target, as the target menu does: Add to Latest meal 12:05, or Add to New meal. Per serving it stays Add item, because the menu is in sight above it. The text reuses the menu's strings, so no interface string is added.

Rationale: The review of d24b9b0 found that per 100 g, with the keyboard up, the bar holds the result and the button and covers the row of the target menu, so the user could not see which meal the item would join before the tap (B11). The test of D019's spacing checked the per-serving layout only. The owner chose on 2026-12-16 to name the target on the button.

Alternatives: Move the target menu into the bar, which pushes the bar higher over the form. Lower the result tag, which D019 placed for the keyboard.

## D048: Today offers the camera, the photo library and the converter at once

Date: 2026-12-16

Decision: The bar at the bottom of today holds the ways to log a meal as buttons of their own: Take photo in the middle in the primary style with its camera icon, and Photos and Log by hand on either side in the quiet style. Without a camera, as on the simulator, only the two quiet buttons are there. In one row the two quiet buttons keep the width of their words and the camera takes the rest. When one row does not fit, and at every accessibility text size, the two quiet buttons share a row above the camera and their words shrink to fit it, so the bar never takes a third row over the meals. The menu of photo sources on Add meal goes, and so do the bar's kJ→kcal label and its spoken "Convert kJ to kcal". Log by hand opens the converter as it is (R27) and is always on. The two photo buttons check the key and the limit before any photo, as Add meal did, and show the same alerts (R19, R20). A photo still waits for the tap on Analyze (R29, D036). Each button speaks the text it shows, so Voice Control matches what is seen. Two interface strings are added in both languages, in the words the owner set on 2026-12-16: Photos (相册) and Log by hand (手动输入); Add meal, Choose photo and Convert kJ to kcal are removed. A launch argument of the UI tests, -ui-camera, shows the camera button on the simulator so a screenshot shows the bar of a phone.

Rationale: The review of d24b9b0 found that every photo took one more tap than needed, through the menu of D030, and that the converter's label kJ→kcal did not say it also logs a meal by hand (P01, P04). The owner logs nearly every meal from a photo and chose this change on 2026-12-16. The buttons stand by themselves, which also answers the fault that D030 fixed: the old dialog of sources appeared apart from its button.

The costs. Three buttons need more width than two, so in English at the default size the camera takes a row of its own below the two others. The converter stays the form behind Log by hand until a form of its own is made.

Alternatives: Keep the menu of D030. A camera button alone, with the library inside the camera screen. Icons without text, which the review advised against.

## D049: Meal cards lead with time and count, history dates show whole

Date: 2026-12-16

Decision: Three changes to the day and the history.

1. A meal card on a day leads with its time and its number of items, "12:05 · 3 items", with its energy at the side as before, and then the names of its items in the second ink on at most two lines. The time and the count are never cut; the names wrap below them. At accessibility text sizes the card stacks the time and count, the energy and the names, which wrap without a limit. Stacked at those sizes, the intake and the expenditure blocks are as high as their text, no longer the height that keeps them even side by side.
2. A row of the history shows its date short, without the weekday and with the month short, "Nov 21", and the year whenever it is not the current one, "Dec 31, 2025", in the form of the language ("2025年12月31日" in Chinese). The date wraps onto a second line or shrinks to 60% before it is cut, as the title of a day shrinks. VoiceOver reads the full date with the weekday. At accessibility text sizes the count of meals and the intake go below the date. The title of a past day keeps its full date.
3. The item form shows no sign ≈ before an energy of exactly 0, as the lists do (D015). Any other energy of an existing item keeps the sign until the user types in the field (R9).

One interface string is added in both languages, in the words the owner set on 2026-12-16: "%@ · %lld items" (one item, %lld 项).

Rationale: The review of d24b9b0 found that a card joined the names on one line, so lunch ended in "Bro…", and that at large text the blocks pushed breakfast off the first screen (P06). In English the history cut Wednesday, December 31, 2025 to "Wednesday, December 3…", which reads as another day and hides the year (P08, B05); the test read the spoken label, which held the year. An item of 0 kcal showed 0 kcal in a list and ≈ 0 in its form, and R9 said both (B06). The owner chose these changes on 2026-12-16. The owner also chose on 2026-12-16 not to add a line on a past day saying that its expenditure is estimated from the current profile (P09), so the sign ≈ stays the only mark of an estimate and D015's rule holds.

The costs. Cards are taller by a line when names wrap. The history row no longer shows the weekday; the owner saw it on 2026-12-16 and kept it so. No UI test can see that a text is cut, so the dates are checked on the screenshots.

Alternatives: Keep the names first and allow two lines. Keep the weekday in the history and wrap it.

## D050: The draft leads with its items, the total stays in sight, and a delete names its meal

Date: 2026-12-16

Decision: Three changes to the meal screens.

1. A draft lists its items first. Its photo is a small whole picture in the first row, beside the cost of its analysis in the words of a failed analysis, "Billed $0.0035". A tap opens the photo whole, as wide as the screen, in place; another tap closes it. The photo of 196 pt cut to fill the width and the large tag of the total go. The photo is still never stored (R11), and the cover over the draft while the app is not active stays.
2. The total of a meal is a small moss tag with the punched hole that stays in sight however the list scrolls: in a draft at the bottom beside the save key, which reads Save meal; on a stored meal beside its title, which no longer scrolls away. At accessibility text sizes the key goes below the total and the total below the title.
3. The question before a meal is deleted, from the swipe on the day and from the meal's own screen, names the meal under "Delete this meal?": its day as the day view and the history name it and its time as its card gives it, its first item and number of items, and its energy, "Today 12:05 PM · Rice, 3 items total · ≈ 391 kcal" or "Nov 21 7:30 PM · Noodle soup · ≈ 480 kcal". A meal of one item gives its name alone. A day of another year shows its year.

Four interface strings are added, drafts from the review in both languages: Save meal (保存这餐), the spoken labels of the photo, View photo (查看照片) and Collapse photo (收起照片), and the line of the delete, "%@ · %@, %lld items total · %@" (%@ · %@ 等 %lld 项 · %@). "Analysis cost" (分析费用) is removed; "Billed %@", "Total" and "Delete this meal?" are reused.

Rationale: The review of d24b9b0 found that the photo and the total stood above the items, so the sum of a long list was out of sight at its end, and that the photo of 196 pt already cut the top and bottom of the plate (P03). The draft and the item form both said Save (P02). The question of a delete said only "this meal" while it covered the date and time at the top of the screen, and nothing told two meals of a day apart (P12). The owner chose this change with A2 on 2026-12-16. The total beside the key is the figure that the key saves.

The costs. The photo is small until it is tapped. The title of a meal stays at the top and takes about 60 pt from the list. An empty draft and a full meal get no line of text: the key stays off as D035 has it and the form refuses as D041 has it, by the owner's rule of no explanatory sentences, so the review's lines for them are not added.

Alternatives: The photo opened in a sheet of its own. The large tag kept above the items. A delete question with the time alone.

Update 2026-12-16: While a stored meal holds typed grams or grams are typed in it, its total stands beside Save changes at the foot in place of beside its title (D051).

## D051: Grams are typed in place, and the meal is saved once

Date: 2026-12-16

Decision: Four changes to the rows of a meal and the key that saves it.

1. The grams of each row are a field of their own, a chip with the unit g under the item's name, with the item's energy at the end of the line. One tap opens the number keys with the old value selected, so the first digit replaces it. A tap on the name, the energy or the rest of the row opens the item's form as before. VoiceOver reads the row and its grams apart: "Rice, ≈ 195 kcal", then "Edit weight for Rice" and the grams the field holds.
2. The kcal of the row and the total of the meal follow each key. They scale from the grams and kcal of the item as it was when the typing of the row began, never from a figure on the screen, so a number typed key by key ends where it would if typed at once (D011, D013, R10). A text that makes no item, such as 2001 g or grams whose scaled energy is over 5,000 kcal, stays as typed, leaves the meal at the last valid grams, turns the save key off and shows the problem in its three parts under the row (R26). A blank text turns the key off and says nothing. Another row, the keys swiped away, the item's form, Add item and a delete end the typing with the last valid grams, so the rows keep their places.
3. While grams are typed a bar rides on the keys: Revert, which puts the item back as it was before the typing of this row and writes nothing, and under it the total of the meal beside the save key, Save meal on a draft and Save changes on a stored meal. One tap writes the meal once and then goes back to the day, from a draft and from a stored meal alike. A refused write keeps the grams as typed and says why in the alert "Could not save" (D042).
4. A stored meal holds typed grams in memory and writes nothing until Save changes. While it holds them, its total and Save changes stay at the foot in place of the total beside the title, an edit of the time, of the list or in an item's form joins them, and the back button gives way to Cancel. Cancel asks "Discard changes?" with the buttons of the draft's question, Discard and Keep editing, and Discard leaves the stored meal as it was. Without held grams an edit of a stored meal is written at once, as before (R12).

Four interface strings are added, drafts from the review in both languages: Save changes (保存修改), Revert (还原), Discard changes? (放弃修改？) and the spoken label of the grams, "Edit weight for %@" (修改%@的重量), without the number, which the field reads as its value. "Save meal", "Total", "Cancel", "Discard", "Keep editing" and "Could not save" are reused. "Discard this meal?" is not used on a stored meal, because there it would say that the meal goes. The review's "Enter a weight" (请填写重量), "Apply to draft" (应用到草稿) and its line on an energy typed by hand are not added. The item form keeps its key Save.

Rationale: The review of d24b9b0 found that a change of the grams alone took the whole item form, three taps and the old number deleted for each item, then the save of the meal, with the total out of sight and two keys that both read Save (P02). The total stood above the items, away from the key that saves it (P03). An item form that did not wait for the write could lose what was typed (P10, fixed by D042 and kept here). The owner chose this change with A4 on 2026-12-16. By the review's count one changed item of a draft takes 2 taps to the saved meal where it took 4, two items 3 where they took 7, and one item of a stored meal 2 where it took 3. Holding the grams of a stored meal until Save changes keeps a slip of the thumb out of meals.json, and Revert undoes it without a write.

The costs. A row is taller by the line of its grams. While grams are typed the bar on the keys has two rows, Revert above the total and the key, so fewer rows of a long meal are in sight. A stored meal with held grams has no back button until Save changes or Discard. The grams are a UIKit field, as the dish field is, so the whole text is selected after the tap that focuses it has placed the caret; the list therefore scrolls the row above the keys itself.

Alternatives: Keep the item form for grams and only rename its key. Turn off the time, the list and the item form of a stored meal while grams are held, as the review drew it. Write each valid key of a stored meal at once. Revert every held change of a stored meal at once. Stay on a stored meal after Save changes.

Update 2026-12-18: A row of an item without grams has no grams field, and a row of an item without a name has no name line; the grams field of such a row reads as Grams (D058).

## D052: A signed run revokes the development certificates it made

Date: 2026-12-16

Decision: Before the signed archive the iOS workflow lists the team's development certificates through the App Store Connect API, and after the last signing step a step that runs even when an earlier step failed revokes each development certificate that was not on that list. The token and the requests of the API are in one file, .github/scripts/asc.py, which the two steps and the step that reads the processing state import. In D028 xcodebuild still makes the certificates and profiles it needs, a run now revokes the development certificates it made, and the steps after the key is written run asc.py besides xcodebuild, the system's tools and the workflow's own scripts.

Rationale: The runner is new in each run and holds no private key of an earlier certificate, so each signed archive made a new development certificate and none was removed, until run 49875699980 failed on the account's limit of certificates and the owner revoked the old ones by hand on 2026-12-16.

Alternatives: A development certificate and its private key kept in the repository's secrets. Revoking every development certificate of the team in each run.

## D053: Measure large meals with prompt P3 and a linear de-compression of the total (amendment 6)

Date: 2026-12-17

Decision: Under amendment 6 of the protocol, Claude Sonnet 5.5 is measured on L300, 300 dishes of at least 450 kcal drawn from both depth splits of Nutrition5k outside the sample, with P2 and with P3, and on the sample with P3; P2 on the sample is the protocol's cell and its records are reused. P3 is P2 without "from a cafeteria", with one line on the cues of a portion's size and the oil, butter, sauces, dressings and added sugar in each item. dc keeps a total up to the point where the fit of predicted on reference total crosses the diagonal and inverts the fit above it; it is fitted per prompt on the sample and cross-fitted there in 10 folds. Four variants, P2, P2+dc, P3 and P3+dc, are compared by their mean relative bias on L300. A variant qualifies when its MAE on the sample is at most 15 kcal above P2's, its MAE on L300 is not above P2's, at most 15 of its calls are not valid on each set, its cells are complete, its bias differs from P2's (the 95% interval of the difference excludes 0) and is smaller in size. The qualifying variant with the smallest absolute bias is adopted, or a simpler one within 3 percentage points of it, in the order P3, P2+dc, P3+dc; with none, P2 stays. The calls are capped at 3.50 USD by rule 14, which reserves the worst case of each call before it starts. A trial of 11 calls with P3 on large dishes outside L300 projects the cost before the run. A refusal of the key (HTTP 400, 401, 402, 403 or 429) stops the run without a record (rule 15). The rules were set before any reply to P3 or to an image of the pool had been produced; the results of the protocol's cells and of amendments 1, 3 and 5 had been seen, and dc of P2 had been computed on the sample's records as the amendment states. The owner approved the cap of 3.50 USD on 2026-12-17. The app keeps P2 and no dc until a later decision adopts a variant. The outcome is added below this entry as a dated update line.

Rationale: The owner finds the app's totals of his meals too low, and his meals are mostly large. On the sample, Claude Sonnet 5.5 with P2 pulls totals toward the middle: the fit of predicted on reference total has slope 0.703 and intercept 81.3 kcal, so a signed mean error of +2.6 kcal over the 295 valid calls hides an under-estimate of 13.0% from 450 to 600 kcal and of 28.1% at 600 kcal and more. The sample has 45 valid dishes of at least 450 kcal, too few to judge a fix; L300 has 300 that no fit has seen. P3 tests whether the prompt pulls the totals down; dc corrects them in code, needs no new call and is a few lines in Swift. The guard bounds how much a fix for large dishes may raise the MAE on the sample and keeps it from raising the MAE on L300. The expected cost is 2.32 USD.

The costs. L300 is chosen by the reference energy, and dishes that the app estimates as large are a different selection. dc is fitted on a sample of mostly small dishes, and above its crossing it stretches the spread of the estimates by about 1.4. All plates come from the cafeterias of Nutrition5k; the owner's meals are not measured. P3 changes two things at once. Three variants are compared with P2 at 95% with no correction for the added comparisons. The calls use the monthly spend limit of the key's workspace, which the app's own calls may share.

Alternatives: P3 only, or dc only. A dc fitted on part of L300 and judged on the rest. A larger sample of all sizes in place of L300. Asking the user for the portion size. Another model. Keeping P2 as it is.

Update 2026-12-17: Cells A, B and C have 300 records each (292, 298 and 292 valid), and rule 14 counted 2.5671 USD, 0.0265 USD for the trial and 2.5406 USD for the run; P3 is adopted. On L300, P3's mean relative bias is -5.0% against P2's -13.2%, a difference of +8.2 percentage points with 95% interval [7.0%, 9.4%], and its MAE is 178.9 kcal against P2's 195.2 kcal; on the sample, its MAE is 101.3 kcal against P2's 92.3 kcal and its mean relative bias +30.6% against P2's +15.7%. P2+dc and P3+dc fail the guard's bullet on the MAE on L300, at 218.6 and 208.8 kcal against P2's 195.2 kcal, and P3+dc also fails the bullet on the MAE on the sample, at 19.0 kcal above P2's where at most 15 kcal is allowed.

## D054: The app sends prompt P3 (amendment 6)

Date: 2026-12-17

Decision: The app sends prompt P3, the text of `eval/prompts/p3.txt`, in place of P2, as amendment 6 decided (D053's update of 2026-12-17). `Sources/Estimation/Prompt.swift` holds its bytes, and a test compares them with the file. The rest of the request is unchanged, and dc is not ported. Kimi K3.1 Pro gets the same prompt as Claude Sonnet 5.5 (D032), so it is sent P3 too.

Rationale: On L300, P3's mean relative bias is -5.0% against P2's -13.2% (+8.2 percentage points, 95% interval [7.0%, 9.4%]), and its MAE is 178.9 kcal against 195.2 kcal. The cost is on the sample: the MAE rises by 9.1 kcal, from 92.3 to 101.3 kcal, and the mean relative bias from +15.7% to +30.6%, so small dishes are over-estimated more.

The costs. Amendment 6 measured P3 with Claude Sonnet 5.5 only; Kimi K3.1 Pro was measured with P2 (amendment 5), and its accuracy with P3 is not measured.

Alternatives: Keeping P2. P2+dc and P3+dc, which failed the guard: their MAE on L300 is above P2's, and P3+dc's MAE on the sample is more than 15 kcal above P2's.

Update 2026-12-18: "Kimi K3.1 Pro gets the same prompt as Claude Sonnet 5.5 (D032), so it is sent P3 too." no longer holds: Kimi K3.1 Pro is sent P2, the prompt amendment 5 measured (D055).

## D055: Kimi K3.1 Pro is sent P2, the prompt it was measured with

Date: 2026-12-18

Decision: Each model is sent the prompt it was measured with, P3 to Claude Sonnet 5.5 (amendment 6) and P2 to Kimi K3.1 Pro (amendment 5), until Kimi K3.1 Pro is measured with P3, so the Kimi request is the request of amendment 5 again, byte for byte. This replaces the sentence of D054 that sends Kimi K3.1 Pro P3 too, and a test compares the prompt in each model's request with its file.

Rationale: With P3 Kimi K3.1 Pro's estimates came from a request that no run measured. With P2 it already over-estimates by 40.8 kcal on average (D032), and P3 raised Claude Sonnet 5.5's mean relative bias on the sample from +15.7% to +30.6% (D053).

Alternatives: Sending Kimi K3.1 Pro P3 unmeasured, as D054 did, or measuring it with P3 first, which needs paid calls.

Update 2026-12-23: The app sends P3 to Claude Opus 5.6, which amendment 7 measured with it, and no longer calls Claude Sonnet 5.5 (D061).

## D056: Settings export the meals and a CSV of the daily totals

Date: 2026-12-18

Decision: A last group of settings, under the caption History, holds one row, Export, which opens the share sheet with two files named with the day of the export. plate-tally-meals-YYYY-MM-DD.json holds the bytes of meals.json, which the app's loader reads back as the same ledger. plate-tally-days-YYYY-MM-DD.csv has one row per day that has a meal, oldest first, with its date, its number of meals and its intake as the history gives them (R28), the intake as the shortest decimal that reads back as the same Double; no column holds text. The expenditure is left out, because the app keeps none per day: it computes it from the current profile, so a past day would get today's figure. The files are written when a target of the share sheet asks for them. One interface string is added in both languages: Export (导出); History (历史记录) is reused as the caption.

Rationale: The meals were only in Application Support/PlateTally/meals.json, so deleting the app deleted them, and nothing took them elsewhere. The owner chose an export in settings on 2026-12-18.

Alternatives: An export to the system's health store. One zip of both files. A CSV with a row per item.

## D057: Settings restore the meals from an exported file

Date: 2026-12-18

Decision: The History group of settings gets a second row under Export, Restore from file, which opens the system file picker for JSON files. The picked file is decoded as meals.json is at the start, so what the start refuses (other JSON, a CSV, an empty or cut file, another version) is refused with its message, and so is a file that cannot be read or holds no meals; nothing changes then. Otherwise a confirmation names the number of meals in the file and its first and last day, as the history names days, and says that they replace all meals on the phone. Replace writes them to meals.json through the same save as every change, which writes a new file and moves it over the old one. Five interface strings are added in both languages: Restore from file (从文件恢复), Replace all meals? (替换全部餐食？), the message with the count and the two days, Replace (替换) and Could not restore (无法恢复).

Rationale: The export of D056 could not be read back, so after a reinstall or on a new phone it restored nothing. The owner chose on 2026-12-18 a restore in settings that replaces the meals after a confirmation. A file without meals spans no days to name, and restoring it would only empty the log.

Alternatives: Adding the file's meals to those on the phone. Opening an export from the share sheet or the Files app.

## D058: Items typed by hand may leave out the name and the grams, and the converter starts on a new meal

Date: 2026-12-18

Decision: The converter and the item form take an item whose name or grams are blank: the name is stored as "" and the grams are left out of meals.json, while a typed name or typed grams keep the bounds of R5. Per 100 g the grams eaten stay required, because the kcal are the energy per 100 g times them; per serving the label gives the kcal. An item without a name shows no name in its row, its meal card or the question of a delete, which names the first item with a name or else the number of items; an item without grams has no grams field in its row, and grams typed in its form leave its kcal as they are, because it has no energy per gram to scale. The converter opens on New meal every time, with the latest meal of today one pick away in its menu. No interface string is added: a grams field without a name is read as Grams (重量（g）), and the English error for a bad name now expects "no name, or a name of 1 to 100 characters".

Rationale: The owner asked on 2026-12-18 that name and weight be optional when an item is typed by hand and that it go into a new meal by default. Files written before this change read and write back byte for byte. A build before this change refuses a file that holds an item without a name or grams: its start stops and leaves the file as it is, and its restore refuses the file.

Alternatives: A placeholder name such as Item. Remembering the last target of the converter.

## D059: Measure prompt P4, Claude Sonnet 5.6 and Claude Opus 5.6 (amendment 7)

Date: 2026-12-23

Decision: Under amendment 7 of the protocol, Claude Sonnet 5.5 is measured with P4 on the sample and on L300. P4 is P3 with one line that keeps small portions small. Claude Sonnet 5.6 and then Claude Opus 5.6 are measured at effort low, with the prompt the first stage leaves to the app, on L300 and on the sample. P4 is adopted when its cells on the sample (D) and on L300 (E) have 300 records each with at most 15 of each not valid, and it cuts the mean relative bias on the sample (the 95% interval of the difference from P3 excludes 0, its size is smaller, and its MAE is not above P3's) and keeps P3's gain on L300 (interval ends within 3 percentage points of bias and 10 kcal of MAE). Each new model is judged on its own and qualifies when its MAE on L300 is lower than Claude Sonnet 5.5's (95% interval of the difference below 0) with an absolute bias no larger, it stays within 15 kcal and 12 percentage points on the sample with the lower end of its own bias interval at least -15 percentage points, and each cell has at most 15 calls not valid and at most 3 replies over 60 s. At a price per meal of at most 0.020 USD with the app's image it may become the default; above that price the app may offer it beside the default. When both may become the default, Claude Sonnet 5.6 may, unless the 95% interval of Claude Opus 5.6's MAE minus Claude Sonnet 5.6's on L300 lies below 0; then Claude Opus 5.6 may, and the other may be offered beside it. The amendment's table gives every outcome. A new model whose stage ends short or is not run does not qualify. Each stage starts with a trial of 11 calls, and in each stage the cell that can settle its decision runs first. The calls are capped at 19.50 USD (rule 16). The rules were set before any reply to P4, and before any reply of Claude Sonnet 5.6 or Claude Opus 5.6 to an image of the study. The outcome is added below as a dated update line.

Rationale: With P3, Claude Sonnet 5.5's bias is -5.0% on L300 and +30.6% on the sample (D053). The owner finds his totals low and mostly eats large meals. A newer model may judge portions better. At 300 thinking tokens per call Claude Sonnet 5.6 costs 1.7 times and Claude Opus 5.6 3.4 times Claude Sonnet 5.5's price per meal, and the expected cost of the calls is 12.61 USD.

The costs. P4 is judged on the sample from which it was written. Both new models are measured at effort low only. Two of them at most double the chance that one passes by luck. Above about 676 thinking tokens per call the cap can leave Claude Opus 5.6 unmeasured. A dearer default raises what each meal costs its user. The calls use the monthly spend limit of the key's workspace, which the app's own calls share; the owner raises it to at least 25 USD for this run.

Alternatives: One new model instead of two. A larger model at twice Claude Opus 5.6's prices. A code correction of small totals. Kimi K3.1 Pro with P3. Keeping the app as it is.

Update 2026-12-23: P4 is not adopted, Claude Sonnet 5.6 does not qualify and Claude Opus 5.6 does (D060).

## D060: Amendment 7: P3 stays, Claude Sonnet 5.6 does not qualify, Claude Opus 5.6 may become the default

Date: 2026-12-23

Decision: The registered rules of amendment 7 decide three things (`docs/evaluation-results.md`, Amendment 7).

- P4 is not adopted and the app keeps P3. On the sample its mean relative bias differs from P3's by -1.3 percentage points, 95% interval [-4.3, 1.5], which does not exclude 0.
- Claude Sonnet 5.6 does not qualify. On L300 its MAE is 49.6 kcal above Claude Sonnet 5.5's, 95% interval [28.4, 70.5], and its mean relative bias is +29.9% against -5.0%.
- Claude Opus 5.6 qualifies and may become the default. Its MAE is 157.7 against 178.9 kcal on L300 (-21.2, 95% interval [-33.0, -9.2]) and 80.5 against 101.3 kcal on the sample (-20.9, [-28.9, -12.8]). Its mean relative bias is +3.6% on L300 and +23.3% on the sample. It costs 0.0079 USD per meal, under the bound of 0.020 USD.

The run: 1,233 calls, 33 of them trials, for 5.04 USD of the cap of 19.50 USD. The first start, at 2026-12-23T05:31Z, was stopped by HTTP 403 on its first call, because the network of the machine did not admit the key; it cost nothing and left no record of a call. The run then took place on GitHub Actions from 11:06Z to 11:18Z. Cells E (P4 on L300) and G (Claude Sonnet 5.6 on the sample) were not called: D failed the sample bullet and F the L300 bullet, and the registered early ends then skip the second cell. The run files keep the price readings of 05:31:22Z and 11:07:04Z only, since each is written once; the run's log, which is not in the repository, has one before each of its six commands, at 11:06:44Z, 11:07:04Z, 11:09:42Z, 11:10:11Z, 11:12:44Z and 11:13:07Z, all with the registered prices.

Rationale: The rules were registered before any of these replies (D059).

Beside the registered decision, the valid calls with P3 by quarter of the reference energy, 75 dishes each:

| Set | Reference (kcal) | MAE, Claude Opus 5.6 | MAE, Claude Sonnet 5.5 | Bias, Claude Opus 5.6 | Bias, Claude Sonnet 5.5 |
|---|---|---|---|---|---|
| L300 | 450 to 499 | 152.5 | 174.5 | +15.6% | +7.9% |
| L300 | 500 to 561 | 147.6 | 143.0 | +13.7% | +5.1% |
| L300 | 561 to 671 | 131.6 | 125.5 | +1.6% | -5.0% |
| L300 | 671 to 1,324 | 199.1 | 272.6 | -16.6% | -28.0% |
| the sample | 0 to 84 | 36.1 | 47.5 | +67.8% | +105.2% |
| the sample | 86 to 245 | 69.5 | 87.5 | +31.3% | +44.9% |
| the sample | 245 to 380 | 96.5 | 118.7 | +20.4% | +24.0% |
| the sample | 382 to 1,013 | 119.1 | 153.6 | -0.9% | -7.8% |

On L300 the lower MAE of Claude Opus 5.6 comes mostly from the largest quarter, where it still under-estimates by 16.6%. On the sample it has the lower MAE in every quarter, and the over-estimate is in the small dishes. The bias here counts every dish with a reference above 0, where the registered metric leaves out those below 50 kcal. These figures decide nothing and have no intervals here. The code that prints them, run from the root of the repository:

```python
import csv
def kcal(table, model, dishes):
    rows = csv.DictReader(open(f"eval/results/{table}.tsv"), delimiter="\t")
    return {r["dish_id"]: (float(r["ref_kcal"]), float(r["pred_kcal"] or "nan"), r["status"])
            for r in rows if (r["model"], r["set"], r["prompt"]) == (model, dishes, "p3")}
for dishes in ("large", "original"):
    cells = kcal("per_call_a7", "claude-opus-5-6", dishes), kcal("per_call_large", "claude-sonnet-5-5", dishes)
    order = sorted(cells[0], key=lambda d: (cells[0][d][0], d))
    for quarter in (order[i:i + 75] for i in range(0, 300, 75)):
        for cell in cells:
            ok = [cell[d][:2] for d in quarter if cell[d][2] == "ok"]
            bias = [p / r - 1 for r, p in ok if r]
            print(dishes, cell[quarter[0]][0], cell[quarter[-1]][0], sum(abs(p - r) for r, p in ok) / len(ok), sum(bias) / len(bias))
```

The costs. P4 on L300 and Claude Sonnet 5.6 on the sample stay unmeasured. The limits of amendment 7 hold: one reply per dish, effort low only, cafeteria plates under a fixed camera, and four comparisons at 95% with no correction.

Alternatives: None. The amendment fixes the outcome.

## D061: Claude Opus 5.6 replaces Claude Sonnet 5.5 in the app

Date: 2026-12-23

Decision: The app calls Claude Opus 5.6 where it called Claude Sonnet 5.5, and it is the default. This replaces the default model of D009 and D032. Kimi K3.1 Pro stays the other model; there is no third choice. The request is the measured one of amendment 7: `claude-opus-5-6`, prompt P3, `max_tokens` 2,000, `output_config` effort low and no `thinking` field, with 60 s for the call. A thinking block before the text is skipped, as in the evaluation. The price is 4 and 20 USD per million input and output tokens, read 2026-12-23 at https://platform.claude.com/docs/en/about-claude/pricing.

What older builds wrote stays valid. A settings file that names `claude-sonnet-5-5`, or no model, opens as Claude Opus 5.6 with the profile, limit and language kept. A logged call keeps its model, price and sum. An export holds meals only and restores as before. The Anthropic key is one keychain item per provider, so it is not typed again.

Rationale: Claude Opus 5.6 has the lower MAE on both sets, 21.2 kcal less on L300 and 20.9 kcal less on the sample, and less over-estimate on the sample, +23.3% against +30.6% (D060). Claude Sonnet 5.5 has no advantage left but its price, so keeping it as a third choice would add a setting without a use.

The costs. A meal costs 0.0079 USD against 0.0040 USD, 1.95 times as much, both computed as amendment 7 does, with the image tokens of the app's JPEG. No recorded reply of Claude Opus 5.6 had thinking tokens; a reply that thinks costs more. Anthropic must keep the photo and the reply for at least 30 days (`docs/SPEC.md`, Privacy). A key whose workspace has zero data retention gets HTTP 400. The app already shows the provider's sentence for it, which says that data retention must be enabled, so no message is added.

The way back is a new build with Claude Sonnet 5.5's request and name that reads `claude-opus-5-6` in a settings file as Claude Sonnet 5.5. An older build does not do it: once this build has saved the settings, an older one refuses the file at its start and leaves it as it is.

Alternatives: Keep Claude Sonnet 5.5. Offer both Claude models in settings.
