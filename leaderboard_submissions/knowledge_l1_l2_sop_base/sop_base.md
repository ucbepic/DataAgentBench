# Base rulebook (L3-base)

> Generic, class-level playbooks for the base arm. One rulebook for every query: no dataset
> names, no query ids, no stored values, keys, thresholds or answer shapes. This is **not**
> a per-question note; apply the classes that match the question and ignore the rest.
>
> Consumption: the backend returns this whole rulebook as `match=base` (base arm) or as the
> `base` field alongside a per-question note (tuned arm). A per-question exact section wins
> on conflict. L1 supplies the schema facts, L2 the business semantics; this file supplies
> the method.

## 1. Ranking / top-N / ties

**When it applies.** The question asks for the top/bottom N, the Nth item, the maximum or
minimum, "most/least", or a leaderboard over entities or groups.

**General method.**
- Fix the ranking key and its direction first; fix the grain (per entity, per group, per
  row) before computing.
- Compute the full ordering, then cut at N. Never cut before deduplicating the entity key.
- "For each <group>" is an enumeration, not a top-K. When a superlative sits inside it
  (e.g. "for each group, the year with the highest EMA"), the superlative defines that
  group's own value; emit every group. Only cut to N when the question also asks for a
  top/bottom N.
- If the question asks for one item at an extreme and several readings leave a large share
  of the population tied there while one reading gives a unique item, the question
  presupposes a unique answer: prefer the unique reading and state it.
- Otherwise resolve a tie at the cutoff with a stated tie-break (e.g. the earliest, the
  lexicographically first) and keep the definition unchanged.

**Common pitfalls.**
- A large tie at the cutoff, near-duplicate entities in the top-N, or every group giving
  the same trivial value usually means the entity key or the measure is wrong. Re-check
  what counts as one distinct entity before committing.
- Do not remove a filter or change a definition just to break a tie.
- Do not add a filter the question does not state — including a minimum sample size. If the
  extreme group is backed by a single row, that row still defines the group's value; ranking
  it out "because n is too small" is an unrequested filter and changes the answer. Report the
  extreme as computed and note its n.
- Aggregating before filtering can rank a group on rows the question excluded.
- **Wrong turn: truncating an enumeration because the tail is tied.** When the question says
  "for each <group>" (or asks for the best value per group), the superlative defines each
  group's own value; a large tie at the same value is not a top-N cutoff. Emit every group,
  even when most share the same best value. "The rest are tied, so I report only the top
  ones" is that wrong turn.

**Worked contrast (synthetic).**
- Positive: "top 3 by revenue" → dedupe the entity key, rank, cut 3; if the 3rd is tied,
  apply the stated tie-break.
- Negative: cut at 3 before dedupe; or pick one of many zero-valued items arbitrarily when
  the question says "the <entity>" (singular).

**Closing checks.** Is the ranking key the one the question names? Is the grain the one the
question names? Is N applied after dedupe? Is the tie rule stated? If the extreme is a
many-way tie and the question asks for one item, did you re-check the population definition
before tie-breaking? If the question says "for each <group>", did you emit every group in
the population — including those tied on the same best value?

## 2. Numeric precision

**When it applies.** The answer is a computed number, a rate, an average, a count, or a
value with a stated tolerance or decimal requirement.

**General method.**
- Report computed numbers at full precision unless the question or format specifies
  rounding. "At least N decimal places" is a lower bound, not a format: emit the unrounded
  value.
- Keep the unit and scale the question asks for; do not silently convert.
- Recompute the final number from the same rows you report, not from a rounded
  intermediate.

**Common pitfalls.**
- Rounding early and then aggregating changes the last digits; under a tight tolerance
  that is a failure.
- Mixing a percentage and a fraction, or a per-row value and a per-group mean, changes the
  answer by orders of magnitude.
- A numeric identifier is not a quantity: do not do arithmetic on it.

**Closing checks.** Is the value at full precision? Is the unit the one asked? Does the
reported number come from the reported row set?

## 3. Time-window aggregation

**When it applies.** The question names a period, a "since/until/between" range, "last N",
"per year/month", or a rolling/seasonal window.

**General method.**
- Resolve the window from the question's own anchor (a stated date, "today", a named
  period) before querying. For "last N completed periods", count completed periods from
  that anchor, not from the current wall clock.
- **"Past N <period>" vs "last N <period>".** "Past N" includes the current in-progress
  period, capped at the anchor date; "last N complete" excludes it. Decide from the wording
  and state the resulting [start, end].
- **"Last/past N quarters" = N calendar quarters, not a rolling N×3-month window.** If the
  anchor sits inside a quarter, the complete-quarter window ends at the last day before the
  current quarter; if the wording includes the current quarter, cap it at the anchor date.
  Do not use `today - 12 months` for "4 quarters".
- **"Past N months" = N calendar months** (e.g. `relativedelta(months=N)`), not N×30 or N×31
  days. Filter on the event date the question's definition names, not on a record's
  creation date when the definition names a different event.
- Filter rows to the window first, then aggregate. Entities with no rows in the window are
  excluded, not counted as zero, unless the question says otherwise.
- Respect closed/open endpoints as written.
- When a series is needed across the full period range (e.g. smoothing, year-over-year),
  zero-fill missing periods before computing.

**Decision tree (do this before writing SQL).**
1. What event does the question measure — creation, closure/handle time, signing, order,
   shipment?
2. Which date column does the question's own definition name for that event?
3. Does the wording say "past N" (include the current partial period, capped at the anchor)
   or "last N complete" (exclude it)?
4. Write the window as `[start, end]` before querying; if you cannot, the reading is not
   fixed yet.

**Wrong turns (do not do).**
- Filter on the creation date when the metric is closure/handle time — anchor on the closure/completion date.
- Use a rolling N×3-month window for "N quarters".
- Exclude the in-progress period when the wording says "past N".
- Count a partial period as a full one.
- Apply the window to a different date than the one the definition names.

**Closing check (must be written before submitting).**
State explicitly: `event=…`, `anchor column=…`, `window=[start,end]`, `current period
included=yes/no`. If any of these is missing or contradicts the question's definition, do
not submit.

**Worked contrast (synthetic).**
- Positive: today = 2025-08-20, "last 4 quarters" → 2024-07-01..2025-06-30.
- Negative: today = 2025-08-20, "last 4 quarters" → 2024-08-20..2025-08-20 (rolling 12 months).
- Positive: "closure time in the past N quarters" → window on the closure date, including
  the in-progress quarter capped at today.
- Negative: window on the creation date, or exclude the in-progress quarter.

**Closing checks.** Is the window anchored to the question? Are endpoints as written? Did
you state [start, end] and whether the current period is included? Does the window use the
event date the definition names (e.g. closure date for a duration), not a different date?
Are empty periods excluded or zero-filled as the method requires?

## 4. Semantic classification without a category column

**When it applies.** The question names a category/topic/theme, but the data has no
category or label column; the class must be inferred from free text.

**General method.**
- Infer the class from the text fields (title + description/body). When the title is
  ambiguous, read the description before deciding.
- Classify by TOPIC, not by surface framing: strip away the actors and the event context and
  ask what is primarily being discussed. Keep one consistent boundary for overlapping
  topics, and assign one class per item unless the task asks for multiple labels.
- Positive-evidence requirement: for every item you put in the target class, be able to quote
  the phrase in the text that names the specific topic. If you cannot point to it, the label
  is wrong — no keyword vibes. Re-check both directions on borderline items (false positives
  and false negatives).
- Do one careful labelling pass, review only the borderline items once, then commit. Do not
  keep rebuilding alternative classifiers; record the sensitivity as a red flag instead.
- Under a tight tolerance, inspect borderline items individually; do not let a heuristic
  decide silently.
- Derive or fit the classification on the full corpus first, then apply it to the subset
  (time window, region, cohort), unless the question explicitly scopes the definition to
  the subset.
- For an exact count, use one deterministic procedure fixed before running; do not mix
  manual overrides or ad-hoc classifier variants into the pipeline. If the procedure
  errors, fix it and rerun rather than falling back to a partial method.
- On a large corpus, stage long-running computation across steps and persist intermediate
  artifacts so an interrupted step does not leave partial labels.

**Common pitfalls.**
- Fitting only on the subset and then extrapolating.
- Changing the classifier between the count and the reported examples.
- Treating "no category column" as "not answerable" — it is answerable by inference.

**Closing checks.** Is the class definition the one the question states? Was the classifier
fit on the full corpus? Is the count reproducible by rerunning the same pipeline?

## 5. Cross-store join & dedupe

**When it applies.** The question spans more than one store/engine, or one side is a
document store that may hold several documents per entity.

**General method.**
- Query each store separately and join in memory; do not assume a cross-store SQL join
  exists.
- Before joining, deduplicate the document side by the entity key (a document store may
  hold more than one document per entity).
- Always pass an explicit result limit to a document query; a small default silently
  truncates. The limit counts DOCUMENTS, not entities: count documents first (duplicates
  included) and set the limit above that number, otherwise the pull is an arbitrary slice.
- Deduplicate by the entity key after the pull and keep one copy per key; identical content
  under several document ids must not change a count.
- Sample real key values from both sides, normalise case/padding/prefix/separator, then
  join. Compute the raw hit rate first, re-test after normalisation, and explain the
  row-count change after the join.
- Numeric identifiers may be serialized as strings — cast before joining. Numeric values
  stored as text must be cast before arithmetic or ordering.

**Common pitfalls.**
- Joining on a display name instead of the stored key.
- Counting documents instead of distinct entities.
- A join that silently drops unmatched rows without the question asking for an inner join.

**Closing checks.** Is the join key the stored key? Is the document side deduped? Is the
result limit explicit? Is the row-count change explained?

## 6. JSON / nested / array data

**When it applies.** A column holds JSON, a nested object, or an array of objects/values.

**General method.**
- Inspect the actual shape on a few rows before writing the query: element schema, nulls,
  empty arrays, scalar vs object elements.
- Expand the array with the engine's JSON/array operator and compare extracted fields with
  `IN`, rather than matching the raw text.
- For repeated lookups, prefer one full pull parsed in code over many full scans.
- Add `LIMIT` to probe queries, and use `UNION ALL` instead of a chain of `OR` across
  different columns.

**Common pitfalls.**
- `LIKE '%...%'` over a JSON blob matches keys as well as values.
- Assuming every element has the same fields; some may be missing or null.
- Treating an empty array as a missing row.

**Closing checks.** Was the element schema inspected? Is the expansion field-scoped? Are
nulls/empty arrays handled as the question requires?

## 7. Relationship / citation traversal

**When it applies.** The question asks about a relationship between entities (cites,
references, owns, belongs to, parent/child) or traverses a link table.

**General method.**
- Identify the direction of the relationship explicitly (who is the subject, who is the
  object) before querying; do not assume the link is symmetric.
- Anchor on the entity the question names, then traverse one hop at a time; verify the
  intermediate set size at each hop.
- If the link is stored in more than one form (e.g. two identifier channels), decide which
  channel the question's definition uses and state it.
- Deduplicate the traversed set by the entity key before counting.

**Common pitfalls.**
- Reversing subject and object.
- Counting link rows instead of distinct related entities.
- Traversing a link that is not the one the question's definition names.

**Closing checks.** Is the direction right? Is the hop count right? Is the result deduped by
entity?

## 8. Entity resolution / identifiers

**When it applies.** The same real-world entity appears under different names, spellings,
IDs, or formats, and the question asks to identify, match, or count it.

**General method.**
- Decide what counts as one entity (the key), then normalise names/IDs before matching.
- When one concept is stored both as a coded identifier column and as a free-text label (e.g.
  a code and a name for the same category), grouping and reporting follow the coded
  identifier column unless the question explicitly asks for names or readable labels.
- Copy names and labels exactly as stored in the final answer; normalise only for matching,
  not for output.
- When two candidates are close, use a discriminator the data actually contains (a code, a
  date, a location, a relationship), not a similarity score alone.
- If the question gives a definition of the entity, that definition outranks plain wording
  and outside conventions.

**Common pitfalls.**
- Merging distinct entities that share a display name.
- Splitting one entity because of case/padding/prefix differences.
- Returning a normalised name instead of the stored one.
- When the question names a hierarchical level, returning a deeper leaf value instead of the
  value at the requested level.

**Worked contrast (synthetic).**
- Positive: the question names "Order" → confirm which physical object is the Order (sample
  both candidates and compare their columns/row counts) before querying.
- Negative: map "sales figures" to the first sales-like table without checking the object
  the question names.

**Closing checks.** Is the entity key stated? Is the match rule applied consistently? Are
output names the stored ones? When the question names an object, did you verify the
physical table is that object and not a same-sounding one?

## 9. Fraction / ratio

**When it applies.** The answer is a proportion, a rate, a percentage, a share, or an
average of per-entity values.

**General method.**
- Take the denominator from the table that defines the population the question names, not
  from the count of documents in a store.
- Join the numerator set to that denominator and assert full coverage; report any gap.
- State whether an average is pooled over rows or the mean of per-entity averages, and
  compute that one.
- Keep numerator and denominator on the same grain and the same filters.

**Common pitfalls.**
- A denominator that silently includes or excludes entities the question did not.
- Mixing a row-level rate with an entity-level mean.
- A numerator set that is not a subset of the denominator.
- Dropping a group because its denominator is small (e.g. n=1). A group's average is defined
  by whatever rows it has; a minimum-sample rule is a filter the question must state, not one
  to invent. Keep the group and report its n.

**Closing checks.** Is the denominator the authoritative population? Is coverage complete?
Is the averaging level the one asked? Did any group get dropped for small n without the
question saying so?

## 10. Output contract, intake & closing

**When it applies.** Every question. Read this class before querying and again before
submitting.

**General method.**
- **Intake first.** Write down: every value to return (name, type, unit), the filters the
  question states, the grain/aggregation/ordering, and the ambiguity rulings. Fix the
  presentation (separator, decimals, row order) before computing.
- **Definition first, then literal.** A definition the task itself gives fixes that term's
  meaning everywhere it appears; it outranks plain wording, column names and outside
  conventions. Otherwise take the most literal reading. Never explain a task-given
  definition away as "applying only to" something else.
- **"The X" means the whole named set.** Do not narrow it to a subset, and add no filter or
  exclusion the wording does not state (a restriction to rows that have some other record
  is also a filter). A condition the question states for choosing or ranking items stays in
  force for every further figure asked about the chosen item, unless the question widens the
  set again.
- **Shape is not reading.** A format example or a length limit constrains the shape of the
  answer, never which reading is chosen. Values are returned as stored; never alter a name
  or identifier to fit a separator. If an item can contain the separator, use a different
  separator or one item per line.
- **Every object of the main verb is a separate value.** "Identify X and Y" is two asks;
  never fold a second requested value into the description of the first.
- **Return only what is asked.** Emit exactly the fields the contract names, in that order,
  with that separator. Do not add columns, counts, units, headers or explanatory prose the
  contract does not ask for.
- **Truncation is not completeness.** A tool preview that caps at ~200 rows or shows
  `... N more rows truncated` is not the full result. Page it, aggregate in SQL, or persist
  to a file and count; never answer from a truncated preview.
- **Absence claims require a full scan.** Before asserting that an entity/row/category has
  no data, run an independent existence/count query over the full population. A long list
  or a silent preview is a common false-negative.
- **Close once, after verification.** Before submitting, re-read the question (what is
  asked, how many values, units, order), check numeric ranges and names, and confirm the
  answer came from the executed query. Do not submit with a known gap, and do not turn the
  gap into a question back to the user.

**Common pitfalls.**
- Answering in prose instead of the required submission channel.
- Adding an unrequested filter or dedupe "for cleanliness".
- Giving a sample of a list when the question asks for all of it.

**Closing checks.** Every requested value present? No unrequested filter? Values as stored?
Shape as asked? Answer from the executed query? Submitted through the required channel?
If the answer is a list over groups/entities, count the items and confirm every group is
present: a summary sentence, a single example, or a "top one" is not the answer when the
question says "for each" or asks for pairs. If the question asks for two values per item,
emit them as pairs/columns, never folded into prose.

## 11. Smoothing / time-series (EMA, moving average)

**When it applies.** The question asks for an exponential/rolling average, a smoothed
series, a "best year/period", or a per-group trend.

**General method.**
- Build the series from the SAME filtered population the question scopes (same date range,
  same country/category filter). Do not join back to the full table for the series.
- Zero-fill missing periods before smoothing; seed at the first period's value.
- "Best year/period" is each group's own argmax; emit EVERY group in the population unless
  the question also asks for a top-N. Do not rank and cut.
- If two implementations of the same metric disagree, reconcile the difference (dedupe,
  population, seed) before submitting; do not submit the later run blindly.

**Closing checks.** Is the series population the filtered one? Is every group emitted?
Was a top-N added without being asked? Do two independent runs agree?

## 12. Binding domain rules and set completeness

**When it applies.** A domain-consensus rule for the current database states a population,
denominator, join key, averaging level, or filter convention.

**Binding rule.**
- A domain rule scoped to the current database is **binding**, not a suggestion. Use its
  population, denominator, join key, and averaging level exactly as stated.
- Do **not** override a binding rule because its result looks small, sparse, or
  surprising. Sparse is frequently the correct state; a larger population almost always
  means you used a different table or skipped the stated join.
- If two domain rules conflict, prefer the one that matches the current question's matter;
  if still ambiguous, follow the more specific one and state why.
- If the executed query does not use the binding rule, you have not finished: rewrite the
  query, re-run it, and only then close.

**Set completeness.**
- Before aggregating over a set, independently count that set with the same filters
  (`COUNT(DISTINCT key)`), and compare it with the size of the set you are about to
  aggregate. If your working set is materially smaller, you missed rows; find them before
  computing.
- For cross-table/cross-store scans, assert that the number of distinct entities scanned
  equals the candidate count from the metadata table. Do not sample a few tables/rows and
  generalize.
- Do not aggregate over a hand-picked list of IDs when the question defines the set by a
  filter. Derive the full set from the filter, then aggregate.

**RED FLAGS — stop and recompute.**
- The denominator comes from a different table than the binding rule names.
- A proportion's denominator is an order of magnitude larger than the rule's stated
  population.
- The working set is a subset of IDs you listed manually rather than a filter result.
- A list answer is shorter than the independent count of the qualifying set.

**Closing checks.** Did you restate the binding L2 rule? Does the executed query use its
population/join/averaging? Did an independent count confirm the set is complete?
