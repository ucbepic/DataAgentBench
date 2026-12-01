# Datus Agent Tuned with DeepSeek Flash

Datus solved the 54 leaderboard questions five times each, using the official hints and question-specific prompts. On local re-scoring with the upstream validators the run scored **0.9750 dataset-macro Pass@1** and **264/270 individual trials**. All five runs of agnews Q3 and run 3 of googlelocal Q2 failed. The Google Local answer contains the integer `5` for the first business, where the validator looks for a decimal. The JSON retains the answer as delivered.

[Results JSON](datus_deepseek_v4_flash_tuned.json) · [Execution traces, prompts and code](datus_deepseek_v4_flash_tuned_evidence.tar.gz)

## Configuration and provenance

| Setting | Value |
| --- | --- |
| Agent | Datus Agent at `3981495a5724b2c108057a109bb5d56c2aefc689` with local changes. The evidence archive includes the tracked patch and additional source files. |
| Backbone | Requested API model `deepseek-v4-flash` for the chat agent and model-assisted stages. DeepSeek documents this alias as DeepSeek-V4.1-Flash-1017. The run recorded the requested alias. |
| Benchmark | Inputs prepared from `3ce514f0a601569ab2ac3569542152423794a461`. The graders and question inputs for these 54 queries were checked against upstream `f13e270845c63525a52a0d35536fb0cda93cdb00`. |
| Trials | One full batch, `batch-chat-1.5.i_dv97uk`, December 1, 2026. Five fresh trials per question, eight concurrent workers, 1,000-second limit per trial. Each trial had its own workspace and agent home. |
| Prompt and tools | Chat system template 1.5, `db_tools`, `bash_tools` and `filesystem_tools`. Official hints enabled for all questions. Frozen handwritten notes supplied for 37 of 54 questions. |
| Delivery | Source binding before chat, generic result handoff and result verification enabled. The runner could project requested columns or ask the agent to repair an incomplete delivery. Calculation audit, data profiling and the Datus native semantic model were disabled. |

We developed the prompts and harness over multiple benchmark runs and examined prior validation outcomes. An earlier full run on the submission date passed 255/270. All 270 submitted answers come from the single eight-worker batch identified above. The run flags and source fingerprints are recorded in `method/run-environment.json`. [Datus source baseline](https://github.com/Datus-ai/Datus-agent/commit/3981495a5724b2c108057a109bb5d56c2aefc689) · [DeepSeek model documentation](https://api-docs.deepseek.com/quick_start/pricing/)

## Benchmark-specific decisions for rubric review

We request the Tuned prompt and Hints labels. Several notes prescribe choices that can affect whether an answer passes. We highlight them for assessment under section 2.2 of the submission rubric. [Submission validity rubric](../SUBMISSION_RUBRIC.md)

| Question | What the agent received before solving it |
| --- | --- |
| agnews Q2 | The note supplies detailed category boundaries for ambiguous stories, including research funding, commercial partnerships and communication technology. These were refined after reviewing disagreements in earlier benchmark runs. |
| agnews Q4 | A task-specific stopping rule accepts the top region when it leads by at least three articles. A tie or a margin of one or two triggers a blind review. We selected this rule during benchmark development. |
| GITHUB_REPOS Q1 | The note supplies an interpretation of the denominator. It counts README file rows that join to non-null content, including separate files that share a blob. |
| PANCANCER_ATLAS Q1 | The note specifies the bare ICD-O code, including its suffix, as the grouping and reporting key. |
| music_brainz_20k Q3 and PATENTS Q2 | Earlier runs informed the title-only output instruction for music and the row-identity check for patents. The patents note also specifies the initialization of the recursive moving average. |
| Other notes | Examples include excluding agents with zero recorded transfers in crmarenapro Q8 and choosing a review-weighted mean in yelp Q1. The full text of every note appears below for review. |

For agnews Q2 and Q4, a task-specific preprocessing step ran once per trial, ten times total. It exported article IDs, titles and descriptions from the sanctioned MongoDB article store. The same model generated a vocabulary lexicon and classified a seeded, uniformly sampled set of 1,536 articles in 32 batches. The classifier fit TF-IDF features on that trial’s corpus, used the fresh judgments to estimate category proportions and generated first-pass labels. Earlier development explored fixed class sizes. The active call supplied the sampled proportions for the reported trials. Reviewers can inspect the call in `method/run/agnews_trial_classifier.py`, including which functions it imports from experimental modules. The per-trial evidence includes the lexicon prompt and response, sampled classifications and request metadata, training statistics, source and prediction hashes, the complete ID-to-label table, and the agent’s subsequent tool calls.

## How to inspect a scored answer

1. Find the row in the results JSON. Use its dataset spelling, query number and zero-based run number to open `trials/<dataset>/query<N>/run-<R>/` in the archive.
2. Compare the JSON answer with `answer.txt` and the last `runner_delivery` event in `trace.jsonl`. Earlier chat and tool events show the work that led to it. The archive includes saved system prompts, user messages retained in the session stores, and archived tool outputs and result snapshots where available. When present, the sibling JSONL files record source binding, report creation, column projection and delivery repair.
3. The workspace contains 269 result receipts across the batch. Of these, 75 name a CSV included beside the receipt. For googlelocal Q4 run 2, the runner used the final chat text directly. The primary trace includes the delivery event in all 270 cases.
4. In a clean directory, extract the archive and run `shasum -a 256 -c SHA256SUMS` to verify the published files. Host paths and local account names have been normalized in the public traces. No scorer explanations or reference-answer files are needed to inspect the delivery. The runner used a separate evaluator after delivery.

## Frozen question notes

These are the notes supplied for all 37 questions with a handwritten supplement. Each SHA-256 is the runner’s fingerprint over the note after trimming surrounding whitespace. The archive also includes the original note files under `method/notes/<lowercase dataset>/query<N>.md`. The archive checksum manifest covers their exact file bytes.

### agnews Q2

Runner SHA-256 `7f0c75ed7e510e3344d86ba4986a14cee89ca4af151455ebd60e8cd71e445fb1`

Bind the author to article metadata and match the text by article identifier. Establish the full set of distinct articles before classifying. Use the four documented categories. For mixed stories, state the main event as an actor, action, and what changed. Use the description to resolve a vague headline. Company names, industry, amounts, and regulatory involvement are context cues.

Use `news-work/predictions.csv` as the first-pass labels for this trial. It was trained from `news-work/articles.csv` and fresh text-only model judgments on a uniform corpus sample. Join the first-pass labels to the author cohort by article ID. Use the source headline and description to review uncertain, low-margin and competing interpretations. Derive the final count from reviewed source decisions, with exactly one label per article. The corpus distribution does not set the author's category mix.

- **Business** includes earnings, layoffs, sales of business units, mergers, acquisitions, and settlements of corporate lawsuits, even in technology or pharmaceuticals. A regulatory approval of a merger is still a merger story. A drug launch delay framed as a company or pipeline setback is Business. Classify procurement, corporate billing, or trade by the reported transaction or economic effect. A public oversight or diplomatic action can instead be World when it is the main event.
- **Science/Technology** includes research, discoveries, tests, engineering problems and fixes, and what a product or service enables. Concrete forecasts about how named technologies might work together or be used belong here even before launch. Restoring research institutions, scientific expertise, or the ability to conduct science belongs here when that work is the subject.
- An ordinary support call, customer-service encounter, or use of a phone is not itself a technology story. Require positive evidence that a system, technical capability, research question, or technology-mediated behavior is the main event before counting an ambiguous item as Science/Technology. Apply the same positive-evidence test to first-pass and revised labels.
- For a technical project's repair-cost story, identify the thing being repaired and what the lead says about the work. The recovery or repair of a scientific or engineering system can be the subject even when its cost is in the headline. Classify by what the headline and lead report as newly happening. A funded scientific or environmental study belongs in Science/Technology when the lead centers on the research question, the phenomenon being examined, or the scientific or technical work. Use World or Business as appropriate when the main event is a legislative budget dispute, a financing or procurement transaction, or the creation of an oversight or policy body. Review truncated text that leaves that distinction unclear.
- For a digital partnership, read the headline and the lead's main clause separately. A headline and main clause that announce interoperability of two existing user-facing services can establish a technical deployment even in a brief that omits implementation details. A background clause about commercial growth is context. Use Business when the main event is the sale, contract, ownership change, customer acquisition, or financial consequence itself. If both readings are plausible, record the strongest phrase for each and identify which one actually states the new event.
- **World** covers public decisions, political developments, and other public events when those events are the subject. Classify a report on an election result, official investigation, or political response by that event, even when the information appears online. If the headline and lead instead describe how online publishers or communities spread and then challenge information, the story is about the use and effect of a communication technology and belongs to **Science/Technology**. Read both parts of the lead before deciding. The political content of a rumor is context when its circulation and correction are the events described. Apply the same main-event test to public service decisions that also mention prices or staffing.
- **Sports** covers competition, results, teams, and athletes. Awards for innovation in a video game are Science/Technology when the game product is the subject.

Prepare one row per eligible ID containing its main event and a short verbatim phrase from the title or description before deciding the final label. Review the Science/Technology boundary in both directions, including concrete technical forecasts, research capability, engineering repairs, and technology-mediated events initially put in another class. In a close case, re-read the headline and lead from the source. Record the plausible alternative and the source clause that makes it secondary. Do not use assumed category proportions. Keep one final label per eligible ID and regenerate the submitted fraction from that file after any changes. Verify the numerator and the number of distinct eligible IDs. Keep the label table and any missing-text diagnostics as working evidence. For the final submission use the answer field with a scalar fraction and its decimal to at least six places. Reopen the submission to verify it contains the fraction, rather than a reference to the label table.

### agnews Q3

Runner SHA-256 `ed38ef87b023f7c934b0baa5129a75630618e03640433f4db2303a6f35e89cf1`

Select the full European publication cohort for the inclusive year range and join titles and descriptions by article ID. Classify each eligible article once using the four subject labels.

Use the eligible articles' text and annotations made from that text to make and validate category decisions. Select the classification rule before inspecting cohort counts. A predicted count must come from independent article-level decisions. Never choose a threshold to reproduce a category share, including the observed share of a labeled sample, the sum of model probabilities, a full-collection share, or any inferred cohort quota. Save a text-derived candidate before optional review.

## Classification rules

Identify the main event in the headline and lead before choosing a category. Extract the actor, action, and object or outcome. Use the lead to resolve a vague or figurative headline. For words such as bid, agreement, launch, trial, and award, name the thing being sought, agreed, launched, tested, or rewarded before choosing a category.

- **Business** covers earnings, financing, layoffs, negotiations to sell a business unit, spin-offs, mergers, acquisitions, corporate settlements, and commercial partnerships when the lead reports a transaction, customer acquisition, or market expansion. A company share-price reaction or commercial product delay belongs here when it is the reported change. Monetary and economic releases also belong here when the reported event is a change in the indicator, including initial jobless claims, industrial output, consumer prices or spending, construction spending, and trade volumes. A government release is a source, and a storm or conflict cited as the cause of an economic move is context. Regulator approval of a merger describes a merger.
- **Science/Technology** covers discoveries, research, clinical trials, experiments, engineering, and what a product or service does or newly enables. Joint development of a product, a software vulnerability warning or fix, a technical product launch, an interoperability or developer capability, and a test flight or innovation award belong here when the technical milestone is the reported change. A company name, launch price, prize, partner, grant or approval to conduct a study can be context for that milestone. Decisions about commercialization, actual sales, licensing transactions, and financial returns can instead be Business when they lead the story.
- **World** covers politics, diplomacy, conflict, public policy, disasters, and general public affairs. Poll results, election campaigns and their fundraising, asylum applications, and agreements to establish public security or peacekeeping forces belong here when those are the reported events. If the lead reports a market-price movement caused by a conflict, classify the price movement as Business. When it reports a public action or conflict, count financial numbers as details of that event unless they are the main change.
- **Sports** covers competition, results, bids to host a competition, athletes, and roster events, including an athlete signing for a team. Salary, transfer fees, or prize money are context for those events. Treat a standalone sale, financing, or sponsorship story as Business when the transaction itself is the main event.

For mixed articles, identify the source phrase that indicates the main event and compare the plausible categories. Company names, locations, monetary amounts, and a technology used only as a communication medium are weak cues on their own. Apply the same definitions to all years and regions. Do not set a label from the article ID, source-name pattern, or assumed category proportions.

## Review and delivery

For batched classification use the same rules in the first pass and the independent review. Prioritize Business versus Science/Technology and Business versus World. Sample both sides of the decision boundary, including confident Business predictions with a credible competing event and confident non-Business predictions with a credible Business event. Blind the reviewer to the first label and score. For disputed decisions record the action and its object, a short verbatim quote, and why the alternative event is secondary. Apply reviewed label changes by article ID. Use recurring errors to find more articles for review. A few corrections do not justify moving every article across a global score cutoff.

If training a classifier, reserve distinct article IDs for training, tuning, and final evaluation. A row used for training, pseudo-labeling, feature design, threshold choice, or a rule update is outside the final evaluation set. Check the disjoint ID sets before reporting validation. Choose and record any cutoff based on agreement with individual tuning labels, considering Business precision and recall. Then freeze the rule. Apply that exact rule to the untouched final split and the eligible cohort. Keep deliberately enriched boundary examples separate from random validation, and report Business false positives and false negatives from the final review. Once a candidate exists, recurring error patterns can guide review of additional source texts. Apply only evidence-backed article-level changes and count the final labels.

Save the candidate and its per-article evidence before optional iterations. Check that every eligible ID has exactly one label, derive annual Business counts from that same label file, and divide their sum by the number of calendar years in the inclusive window, including any zero years. Submit the quotient to at least four decimal places, along with enough counts to reproduce it.

### agnews Q4

Runner SHA-256 `fbd68fc2e13d43391f07f875059f101a7ee2e4a90394bcc7118f1a61453fb0cc`

Bind publication year and region to metadata and join titles and descriptions by article identifier. The place mentioned in the article helps interpret the event. Count the article in its metadata region. Assign one label per eligible article.

Start by joining the current trial's `news-work/predictions.csv` to the eligible 2015 metadata by `article_id`. Its classifier uses authorized titles and descriptions and a fresh text-only estimate of class proportions over the full corpus. Verify complete one-to-one coverage over all eligible 2015 articles, count the `World` rows by publication region, and save the complete ranking and answer.

Decision rule for review:
- **If the full-corpus calibrated classifier produces a unique top region leading the second-place region by at least 3 articles, accept and lock that unique top region directly without running manual label overrides.** Manual boundary overrides on a clear classifier lead introduce subjective noise and can flip a correct regional leader.
- Only when there is an exact tie or a 1–2 article margin between the top contending regions, run a symmetric blind source-text review (using `news-work/articles.csv`) of comparable boundary samples from both contending regions, presenting only shuffled temporary row numbers, titles, and descriptions (keeping region, initial label, and score hidden). Update only articles with clear text-backed errors, recalculate the ranking, and update the saved submission.

Put ONLY the single top region name in the submitted final answer (keep all counts and regional comparisons out of the final answer string, in working notes only).

### bookreview Q1

Runner SHA-256 `08d7f15fd6c7f6857fdbbf6a9b722ec3a47ab10c5c78a044050ad946885d9779`

Parse the publication year from the publication-date text in `books_info.details` and group books by publication decade. Join `books_info.book_id` to `review.purchase_id`. Check whether the keys match one-to-one and inspect unmatched keys on both sides. Verify that each matched review row maps to exactly one book and that the join preserves all legitimate reviews for books with multiple reviews.

Treat a book as rated if it has at least one valid rating. Retain decades with at least ten distinct rated books. For each retained decade, compute the arithmetic mean over all its valid review rows using `AVG(rating)` or floating-point `SUM(rating) / COUNT(rating)`. Each valid review has equal weight. Compare the decade means to find the highest.

### crmarenapro Q2

Runner SHA-256 `3a3d437c32b55ec6608488316d51d2470770b05d31054d012fc331a6a07d861f`

Read the full text of the applicable quote-compliance policies in `support.knowledge__kav`, and join the target `Quote` to all of its `QuoteLineItem` rows after stripping any leading `#` corruption on join keys. Verify discount units (`Discount` is stored as a percentage applied to pre-discount `UnitPrice`) against `TotalPrice = Quantity * UnitPrice * (1 - Discount/100)`.

When evaluating the Volume-Based Discounts policy against the quote line items:
- Check the tier thresholds on a **per-line unit quantity basis** as well as a dollar-amount basis. Because individual software unit prices are hundreds of dollars, compare how many quote lines empirically match their quantity-based discount tier versus the dollar-based reading; when the empirical line discounts align with the unit-quantity tiers, treat the policy's tier numbers as unit-quantity thresholds and check whether any line item's applied `Discount` exceeds its quantity-tier cap.
- Prioritize a confirmed pricing/discount violation over secondary product-bundle notes when answering which policy the quote violates.
- Return only the single violated knowledge article ID (or `None` if fully compliant).

### crmarenapro Q3

Runner SHA-256 `c560f1254185dfed914148dc6e0514fd1a4ec96b0d534f715e26371f45b63369`

Retrieve all tasks linked to the opportunity. Check ID formatting on both sides and confirm that the join retains all matching tasks. Use task subjects and descriptions to determine the stage represented by the assigned work. Include tasks marked Not Started in that comparison; status describes execution progress and is not itself an opportunity-stage label.

Map the work to the allowed stage labels in the working notes. If the task set spans stages, distinguish concrete deal-specific work from earlier supporting activities and from routine future reminders. Look for corroboration across tasks. Preparing a contract for approval alone does not establish that the deal is closed; use explicit evidence of completed closure for that label. Return only the supported stage label.

### crmarenapro Q7

Runner SHA-256 `16bedfb4e7cac92c9482df999b17402c5155b7197fdab57ba77108ff5bbab514`

Match the actual agent offer in the support conversation to its underlying order and product, then locate the applicable policy. Compare the offer date against the policy’s stated starting event and duration. Check the article for both product and offered remedy, and return only the requested identifier or None.

### crmarenapro Q8

Runner SHA-256 `fd377ea08fb12937ce5477e2b1f0e70b6619955dffc2fcb750e02d32097adcd6`

Derive complete quarter boundaries from the stated as-of date. From assignment history, count distinct handled cases per recipient, including initial assignments and transfer-ins. Separately count actual owner-to-owner transfer events in the window by the outgoing owner. Initial assignments are not transfers.

Build the outgoing-transfer aggregate only from actual changes between different owners in these four complete quarters. Join those observed counts to agents whose handled-case count is positive. Rank the remaining agents by observed outgoing-transfer count. The transfer aggregate defines which counts were observed. Leave out agents with no transfer record and submit only the selected agent ID.

### crmarenapro Q9

Runner SHA-256 `d5f21c3fe8eae6a093cd8b05e367d96084178a94005856a9a96f27b7e93d79e2`

Normalize `Case.accountid` and `Account.Id` using the documented corruption hints. Trim whitespace, strip the leading `#`, and trim again. Join cases with `closeddate IS NOT NULL` to `Account` on the normalized IDs and use `Account.ShippingState` as the state.

Anchor the past six quarters to the stated reference date. On the current trial's data, compare the six complete calendar quarters with the trailing 18 months as of that date and check whether the window choice affects the closure-time ranking. Measure elapsed time from case creation to closure and use the question's wording to choose the window and aggregation for the final ranking.

Retain every state with at least one qualifying closed case in the window. Do not impose an unrequested minimum count, such as requiring two or more cases per state. Return only the two-letter abbreviation of the top-ranked state.

### crmarenapro Q10

Runner SHA-256 `d21f8b4ab8e1a0028c3237c8f07f3cae022aa0f988b536543b4e790a257505f9`

Apply the case-handling policy in two steps: determine eligible agents using distinct assigned cases including transfers, then calculate the mean only on cases with a valid closing time and no transfer. Test opened-date and closed-date cohorts on the stated time window if the choice changes ranks. Cite the basis for the date used before submitting one ID.

### crmarenapro Q12

Runner SHA-256 `3373f4093dc5ba7d5a1db78e116d3fb4033e22214a99bf930dfe5cdb01023a0f`

Filter opportunities for April 2023 using the corresponding contract's `CompanySignedDate`. Apply the supplied Sales Cycle Policy to calculate the elapsed days from each qualifying opportunity's creation date to that company signing date, then average the durations per opportunity owner.

### crmarenapro Q13

Runner SHA-256 `7355244379b304707ab2f71c73d639da40ff4a15af2caeb60f19b02fff44e547`

Identify the source for orders and their quantities and unit prices, match only the relevant lines for each order, and sum the line values per responsible agent in the stated past-month window. Apply any separate opportunity policy only if it is shown to apply to the population being measured. Record why the chosen order date reflects when an order was made.

### DEPS_DEV_V1 Q1

Runner SHA-256 `8e81743efc4cb0eaa1410d5c88380597a574857a1acbacc87b6aceb4b644b366`

Keep the full package identity and rank at package and version grain. Use the source's verbatim `Name` as the package key. If both package and project-version sources represent an NPM name containing `>` as an eligible release, preserve the whole value and join it unchanged; registry-name syntax is not an eligibility filter. Determine latest among eligible releases using version order, then verify the full key that maps a package version to its GitHub project and count its stars. Sharing a GitHub project is compatible with being distinct packages.

Check the complete highest ranks and any tie at the cutoff in the calculation. Resolve a tie at the cutoff consistently by full package name after comparing star counts. Keep the complete tie set and excluded candidates in the working notes. Write the final answer as exactly five lines, with one complete package name and version per line. Reopen the final output and verify that it contains exactly the five selected pairs and no explanatory text.

### DEPS_DEV_V1 Q2

Runner SHA-256 `4499931bc2be517b0508d1f9a0d6ba7d4e2fa5cc8ca5353c7812995957cd9c08`

Filter the package records to NPM releases and join their full system, name, and version keys to the documented package-to-project mapping. Start from all mapped GitHub projects. Add a relation-subtype restriction only when the question or supplied source definition makes that restriction part of eligibility. Inspect what each subtype contributes near the cutoff before discarding mapped projects; source-repository and issue-tracker links may point to different projects.

Join each retained project to its own project record, use that record's exact MIT license identifier and GitHub fork count, and rank one row per project. Keep a trace of the package-version link, relation subtype, license, and fork count for each selected project.

### GITHUB_REPOS Q1

Runner SHA-256 `157569d6c3f4c6b407e74adce37ced261f51523eb212859af2313ce1cf1dce37`

Identify files named `README.md` at every directory depth by the last segment of `files.path`. Retrieve their text using `INNER JOIN contents ON files.id = contents.id` and keep only matches where `contents.content IS NOT NULL`. Use the count of these README file rows in repositories that do not use Python as the denominator. Count each file row once, including separate files that share the same content blob. Give the proportion as a decimal fraction and include the numerator and denominator.

### GITHUB_REPOS Q2

Runner SHA-256 `34738fb4741e8049519faf612f33abbc6ec39d0e6c6c51a7d6c06a7c5fa6e4f3`

Require evidence that the candidate is a real file at the file ID grain requested in the question. Apply the Swift path, non-binary, and repository eligibility checks before ranking. Use the authoritative copy-frequency description or field, keeping a representative path separate from actual file inventory. Check that the winner has a matching file row.

### GITHUB_REPOS Q3

Runner SHA-256 `baad3c017b0556c2651597385842c01e2a1312b99b291dd1463fbd73b5172968`

First extract the candidate set with `SELECT DISTINCT repo_name FROM artifacts_database.commits`. Restrict the `metadata_database` lookups on `languages` and `licenses` to those candidates so the metadata queries do not require an unrestricted cross-source join. Keep candidates meeting both conditions.

- `languages.language_description` contains the requested standalone language token among the repository's languages, regardless of which language is primary.
- `licenses.license` exactly matches the requested stored license identifier.

Deduplicate the qualifying `repo_name` values before joining them back to `artifacts_database.commits` so repeated metadata rows cannot multiply the commit count. Count commits whose full `commits.message` satisfies all conditions.
- `message IS NOT NULL AND message <> ''`
- Keep messages whose `LENGTH(message)` is strictly below the specified limit.
- Apply the specified prefix exclusions to `LOWER(message)` so capitalization does not change eligibility.

Return only the final integer count (or put it clearly first).

### GITHUB_REPOS Q4

Runner SHA-256 `b2b1e3fc5e4dca7f10c50ed1723d6efe1b2b5eabc47263c99d4aa2854658eac8`

Determine the primary language from the repository’s own language metadata and use actual commit records for the ranking. Check missing or ambiguous language records separately. Use the repository identity through the join and ensure the result includes only the requested names.

### googlelocal Q2

Runner SHA-256 `d15d4f5c75d4766da4d0ff014e29616504ed2de3d5fa21284a8e7fbe15f470eb`

Determine offering of massage therapy using factual business descriptions and categories. Join on the documented business key and average non-null review ratings per business. Filter on the unrounded mean. In final delivery put each business name directly beside its average.

### googlelocal Q3

Runner SHA-256 `8ccf79f8a4267768146eb3ae93574d51a6c815abdad2f0061a7dd022d3ab05ba`

Test whether at least one recorded weekday (Monday through Friday) has a local operating interval extending past 6:00 PM (18:00), handling mixed and overnight intervals cleanly. Rank eligible businesses by average review rating from the review table.

Output format requirement:
- Deliver every recorded schedule entry for each top-5 business, preserving the source weekday name, time notation, and `Closed` entries.
- Keep all seven days of a business's schedule inside a SINGLE operating-hours field using explicit `Weekday: Hours` pairs (for example, `Monday: 9AM–9PM; Tuesday: Closed; ...`).
- Do NOT split weekdays into separate table header columns (such as `| Monday | Tuesday | ... | Thursday |`), because each weekday name must appear directly adjacent to its recorded hours or `Closed` status on the business's own row.

### music_brainz_20k Q3

Runner SHA-256 `23a75709d2ad664d8a31229d9dac065e5f415ad875418eb88a3dce034ea9ad7d`

Use the dataset's entity-resolution hints to merge records of the same real-world song across sources. Normalize title variants, artist credits, and album and version annotations. Require positive identity evidence before merging. Missing or placeholder titles and artists supply no identity evidence. Duration can narrow the search but cannot justify a merge by itself. In a multi-record cluster, check that its nonempty titles, artists and versions remain compatible so that an incomplete record cannot bridge unrelated songs. Keep distinct remixes or recordings separate unless the source supports treating them as the same track.

1. Aggregate USD revenue once per sale across all stores and countries. Normalize each title and artist and produce a complete exact ranking of `(normalized_title, normalized_artist)` groups by USD revenue.
2. Build an inverted index of informative title tokens across all exact groups. Exclude tokens with document frequency greater than 100. Query fuzzy neighbors only for the top 100 exact groups. Also check high-revenue records with missing or malformed metadata for positive evidence linking them to a top-100 seed. Groups outside the top 100 remain eligible as neighbors of a seed. Convert the matching fields to plain Python lists or tuples before looping. Deduplicate unordered pairs with `(min(i, j), max(i, j))` so lower-index neighbors remain eligible. Never call `DataFrame.iloc` inside loops, run global all-N pairwise clustering with `for i in range(N)` or `itertools.combinations` over all records or groups, or call `SequenceMatcher` in nested loops over hundreds of thousands of pairs. Record the unique candidate count and fuzzy-pass runtime.
3. Checkpoint as soon as the bounded pass produces a defensible leader. Verify the leader's member `track_ids` and single-counted USD revenue against SQL, then immediately write and reopen a valid `result-submission.json`. Write the resolved song title as the complete answer in `result-submission.json`. Complete this before any optional refinement or verification of the other top-10 contenders.
4. Compare the leader's revenue lead over each challenger with that challenger's combined plausible unmatched revenue. Only if a challenger could overtake the leader, run at most one bounded review focused on that challenger. Keep the valid `result-submission.json` on disk until a replacement is ready. Never repeatedly rewrite global clustering scripts such as `fuzzy3` or `fuzzy4`.

### PANCANCER_ATLAS Q1

Runner SHA-256 `623e5d0084420ba8b221d719d968ef8a64ea3d245fba73d2e2ef9e94d638b40d`

Bind clinical and molecular records by confirmed patient identity. Keep eligible LGG records with valid IGF2 values. Select the source histology classification field from the clinical schema and annotations, exclude square-bracketed source annotations, and group by the bare ICD-O histology code. Distinct codes stay distinct even where their descriptions use the same display name. Apply the provided expression transformation to each valid measurement before taking the group average: AVG(LOG10(normalized_count + 1)).

Check for multiple valid expression samples per patient and verify that the join preserves the intended sample grain. Return exactly two columns, the bare code and its mean to at least four decimal places, as `code | mean`. Copy the complete source code verbatim, including any slash and behavior suffix; a numeric morphology prefix alone is incomplete. Read back the submitted rows and verify the mean immediately follows its code, with only the column separator and whitespace between them. Keep display names, parentheses and counts in the working notes.

### PANCANCER_ATLAS Q3

Runner SHA-256 `773ee8a117e1932518d5b1ec9327a3f35171ff5e787a77ad9191069919f97423`

Form the eligible clinical population of female BRCA patients with known histology first. Build a separate set of reliable `CDH1` mutation calls with one row per patient. Use the eligible clinical cohort as the base of a `LEFT JOIN` to that patient set. Keep every unmatched eligible clinical patient in the group with no reliable `CDH1` record, including patients absent from the molecular mutation table.

After excluding categories with low marginal counts, use floating-point arithmetic to recompute all row and column marginals, the grand total, and the expected cell frequencies from the retained table. Use these recomputed values to calculate the prescribed statistic.

### PATENTS Q2

Runner SHA-256 `fb66da2e8b9abebfdbaaf5555bee0f73226f2265e7da2a79c4ca8c5411e0c4ab`

Materialize a single eligible-patent cohort for the requested country. Select `cpc` in the same query as the cohort metadata, or carry SQLite's explicit `rowid` column; never re-fetch SQLite rows using 0-based pandas/CSV row indices as 1-based SQLite `rowid` values. Use actual grant dates and treat the requested grant window as inclusive at the start and exclusive at the end. Derive the group universe and all filing-year counts from this exact cohort. Check that every contributing patent belongs to the cohort before aggregating.

Use primary CPC classifications and map each primary CPC code to its three-character category code. Verify that the category symbol exists in `cpc_definition` with `level = 4`. Do not use `level = 7` main-group codes. Deduplicate by patent and level-4 category, and aggregate by that category. Apply the provided year-range and zero-fill hints to the eligible cohort. For each CPC group, initialize `EMA_0 = count_0` in the first filing year of that group's eligible-patent cohort. Compute the standard recursive EMA (`adjust=False`) in ascending filing year. From the following year onward, weight the current count by the requested smoothing factor and the previous EMA by its complement. Apply the given earliest-year tie rule. Compare the complete set of eligible group IDs with the submitted IDs and return one row per group as `titleFull | cpc_group | best_year`.

### PATENTS Q3

Runner SHA-256 `f6e6d586b2110af223c4bd96505e2f22b355db17697fc0e9cea65c95a58257c5`

Resolve citation direction using publication identifiers and citation lists. Determine the citing assignee and the primary CPC applicable to the citing publication, then look up the subclass-level full title. Check the classification hierarchy and output distinct assignee/title pairs.

### stockindex Q2

Runner SHA-256 `92f366e02e696ef9bf5e3cdfe2621dbda93a4ebcd3f434fbda319902e619fffa`

Verify which index symbols map to North American exchanges. Count strict close-above-open and strict close-below-open on the selected year’s actual trading days. Lead with the qualifying indices.

### stockindex Q3

Runner SHA-256 `7425c6c8f9c32ca67f75e6840b0c8243ae48c7f5dd004f5ca3e53d14c56f75a4`

Parse all observed trading date formats and compare invested capital with ending value using equal monthly contributions on observed trading dates. Test month-start and month-end conventions and document valuation cutoff and price currency if changing them affects the top five. Preserve actual contributed months per index. Include a supported country or region mapping for each result.

### stockmarket Q2

Runner SHA-256 `e12e8ecd5b1179ea91c13c581ddb263b7eb5bb087b9c2bd6338fed7f02c9b30b`

Confirm the ETF and listing exchange in the security metadata and apply the strictly-above threshold to adjusted closing prices for the requested year. Compute the total from the same distinct security list that you deliver.

If trades are split into one table per security, match the candidate symbols to the table inventory first. Inspect a small sample to establish the date format, then use one lightweight date-filtered aggregate per matched table in a single read-only connection. Combine the date coverage and maximum-price checks in that aggregate. Avoid a single UNION ALL across hundreds of tables or a separate full-history profiling pass. Report unmatched symbols and investigate unexpected date formats if the bounded checks find them.

This deliverable needs both the list and a scalar. Submit a text answer through the `answer` field of `result-submission.json`, with a visible `Total qualifying ETFs: <computed count>` line and the full list. An intermediate CSV is useful for checking the list, but a CSV receipt's `rows` field is metadata and is not part of the rendered answer. Before finishing, read back the submitted `answer` and confirm the visible total agrees with the number of distinct securities listed.

### stockmarket Q3

Runner SHA-256 `86421cd7356500f5d70f42cd1629b231b66e5566203e0bcdc54e5096bd5268d2`

Use the financial status and market definitions from the supplied description. Filter to NASDAQ-listed (`Listing Exchange = 'Q'` or `Market Category IN ('Q', 'G', 'S')` per the schema) financially troubled securities (deficient, delinquent, or both: `Financial Status IN ('D', 'E', 'G', 'H', 'J', 'K')`). Always read the complete eligible symbol list directly in Python or via `export_query` (never copy symbols from a truncated SQL preview) and scan every eligible symbol's table in `stocktrade_database` for 2008 trading dates. Retain valid zero volumes, and calculate the arithmetic average of non-null daily volumes per eligible security.

Output format requirement:
- Extract ONLY the short company name from the start of `Company Description` (the legal company name before the verb/description sentence — e.g. `Acme Corp.`, NOT the multi-sentence business summary).
- Report one security per line with ONLY two fields: the short company name followed immediately by its 2008 average daily trading volume (to at least two decimal places).
- Do NOT put the full company description prose, ticker symbol, status code, or trading-day count between the company name and the average volume.

### stockmarket Q4

Runner SHA-256 `ecc92459308da46e302836ef985b54bb8d368eaab3da7af3d487aaa573266166`

Verify NYSE and non-ETF status, then count higher and lower closes against the open on the requested trading dates. Equal prices count in neither category. For each stock, compute both counts and how many more up days than down days it had. Retain only stocks with a positive difference.

Make the primary ordering explicit in the working calculation. Use the question's comparative phrase to decide the ordering: the size of the surplus measures how much more often the price rose than fell, while the raw up-day count measures frequency of rises alone. If the question supplies a separate ranking measure, apply it explicitly. Record the effect of the alternative ordering and any cutoff ties in the analysis, then deliver one list of company names without symbols.

### stockmarket Q5

Runner SHA-256 `6c69c35b11709e842744b4aa8149c126b3430bfc0dffa212c28c59053c945316`

Select the NASDAQ Capital Market according to the listing metadata. Count valid trading days where the high-to-low range is strictly greater than the requested fraction of the low. Deliver the five company names in the answer itself.

### yelp Q1

Runner SHA-256 `e2f79b4dc347b470488fb809ae41473453b9d453b58506ac7dd7ba738f7d7b81`

Identify all businesses located in Indianapolis, Indiana from `business.description`. Join those businesses to the DuckDB `review` table by normalizing `business_id` (`businessid_<N>`) to `business_ref` (`businessref_<N>`).

- Compute the **review-weighted arithmetic mean** (`AVG(review.rating)` across all non-null rows in the `review` table belonging to those Indianapolis businesses) — do NOT take an unweighted average of per-business means.
- Report the exact average rating clearly (to two decimal places and full precision) at the start of the final answer.

### yelp Q2

Runner SHA-256 `9d98937b7ec5d235fd81dc26de41829a6b603ec6593458d271559b36e32998ab`

Identify every business's U.S. state from `business.description`. Join `business` to the DuckDB `review` table by normalizing `business_id` (`businessid_<N>`) to `business_ref` (`businessref_<N>`).

- Count reviews strictly from actual joined rows in the `review` table — do NOT use the precomputed `business.review_count` field, which does not match the recorded rows in `review`.
- For the winning U.S. state with the highest count of actual `review` rows, compute the review-weighted arithmetic mean (`AVG(review.rating)` across all non-null review rows belonging to businesses in that state).
- Start the final answer with the winning state name (and two-letter abbreviation) followed immediately by its average rating (rounded to two decimals and exact value), before any breakdown or commentary.

### yelp Q3

Runner SHA-256 `26415e1bbe8ad27e5e5070407799be78ccbe711317171f1b30f652d8f6dbcdb1`

Inventory all review date formats before selecting the year. Join distinct reviewed business IDs to business records using the documented prefix correspondence. Inspect the actual attribute encodings and count a business once when business parking or bike parking is affirmatively offered.

### yelp Q4

Runner SHA-256 `ad798f6bfde21ad705b2fc1fcb5cdfa994de4c82baa403f740bd407f5eb76fc7`

Verify the credit card attribute and parse the complete recorded categories, counting each eligible business once per category. Calculate the rating on the same selected business cohort. Check the difference between review-weighted and business-weighted means and record which interpretation is used.

### yelp Q5

Runner SHA-256 `2e6cbde6d76e15b89a6831ffd5713eb5eebf080b9aa18828a678a788aa4c7b90`

Extract each business's U.S. state from `business.description` and identify businesses that offer WiFi by parsing `attributes.WiFi` (treating normalized `'free'` and `'paid'` as offering WiFi, and excluding `'no'`, `None`, or missing). Count unique WiFi-offering businesses per state.

Join the WiFi-offering businesses in the winning state to the DuckDB `review` table by normalizing `business_id` (`businessid_<N>`) to `business_ref` (`businessref_<N>`), and compute the review-weighted arithmetic mean (`AVG(review.rating)` across all non-null review rows for those businesses).

Output format requirement:
- On the very first line of the final answer, put the winning state name and two-letter abbreviation IMMEDIATELY followed by its average rating (for example: `State (ST): 4.12`).
- Do NOT insert business lists, IDs, or long explanations between the state name and the average rating; place any supporting counts or business details after that opening line.

### yelp Q6

Runner SHA-256 `03291ef8b34ca2888d643302780e8ef34b8c9e307916fd7f2d57007cb523fafb`

Inspect the values of `user_database.review.date` and parse every text format that actually occurs. Filter the parsed dates to the half-open interval `[2016-01-01, 2016-07-01)` so the final day of June is included in full.

Group reviews in the window by business. Keep businesses whose in-window review count is `>= 5`, calculate their average rating from those reviews, and check all businesses at the maximum for a tie before reporting the result. Look up the qualifying business in the authorized business records and reproduce its full category list as stored, preserving every category when the field contains multiple values.
