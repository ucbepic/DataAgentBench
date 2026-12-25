# [Leaderboard] openJiuwen DataSwarm Team GLM-5.3

## Configuration

- **Agent:** DataSwarm — an enterprise data agent application built on the JiuwenSwarm multi-agent foundation.
- **Backbone model:** GLM-5.3
- **Runs:** 5 trials (`0` through `4`) for all 54 queries
- **Dataset hints used:** Yes — formalized into the per-workspace semantic layer (terminology, metric definitions, database knowledge); `hints_in_prompt` is `false` in every trial (`db_description_withhint` is not appended to the prompt)
- **Tuned prompt:** Yes (`tuning_mode: finetuned`)
- **Maximum iterations:** 200
- **Reported Pass@1:** 0.9963 (269/270); dataset macro-average 0.9987

## Runtime notes

DataSwarm is an enterprise data agent application built on the JiuwenSwarm multi-agent foundation. For each trial, the agent works in a dedicated workspace seeded with a semantic layer of terminology, metric definitions, and database knowledge formalized from the dataset hints, plus semantic knowledge distilled from the characteristics of the databases. The corpus contains no answer values, no candidate enumerations, and no success or failure information, and every trial's `metadata.json` records the exact assets delivered.

Because the official validators match exact English tokens/aliases and exact numeric forms (correct conclusions phrased in Chinese, or a ratio rounded to too few decimal places, scored 0), the prompt includes fixed discipline notes, identical across all datasets and trials: the final answer must be written in English and contain only the requested answer; ratios/fractions must be stated as the exact fraction together with a full-precision decimal (never rounded to 2–3 decimals); the answer leads with the result; and numbers placed next to non-result entities must be rephrased so they cannot be mistaken for result rows. These are language and formatting discipline rules only — no dataset-specific facts. One wrinkle we disclose explicitly: the ratio-formatting sentence went through two revisions during the evaluation window, so it is not byte-identical across all trial groups (details and history in Special notes 2); every other part of the discipline notes is identical across all trials. The same boilerplate (all databases exposed as one read-only DuckDB; unattended-cost pre-authorization for the evaluation context) applies to every trial.

Each answer in `dataswarm_results.json` is the `final_answer.txt` from the corresponding trace. The trace archive includes trial headers and initial prompts, agent messages, tool calls and responses, and final answers.

## Changes over PR #145

This submission is an optimization of the PR #145 submission. The main changes:

1. The agent runtime's working language was unified to English end to end, keeping the model context consistent — this contributed significantly to run-to-run stability.
2. Rules that had been written for individual queries were removed and the main analysis flow was streamlined; only a small set of fine-tuned prompt notes remains (as required by the evaluation rules). Every prompt injected into the agent context — converted hints as well as the fine-tuned notes — is inside `dataswarm_traces.tar.gz`: each trial's `transcript.jsonl` starts with `trial_header.prompt`, the complete injected prompt.

## Special notes

1. The crmarenapro query 7 trials were re-run because of API rate limiting. The agnews queries 1–4 were run separately at the end because they involve heavy CPU-bound computation and place high demands on the machine; after repeated CPU-overload failures we throttled the compute rate and capped CPU threads, then re-ran queries 1–4.
2. History of the ratio-formatting note (disclosed so a prompt diff holds no surprises). The main run (49 queries) carried a one-line version ("give ratios as a decimal fraction, e.g., 0.33"). After the main run, an agnews q2 answer that was substantively correct (a fraction) would have been scored 0 purely for precision, so the note was strengthened and agnews re-run. The first, model-drafted version of the strengthened note illustrated the rule with example numbers that turned out to be agnews q2's actual values (16/111, 0.144144, ≈14.41%); we replaced them with neutral examples (3/8, 0.375000, 37.5000%), added an explicit "these example numbers illustrate the required format only" disclaimer, and re-ran agnews again — every submitted agnews trial uses the cleaned note. The crmarenapro q7 re-run (API rate limiting) took place while the earlier draft was still in place, so its five submitted prompts still contain those example numbers; since they are agnews values inside a ratio-formatting illustration and q7's answer is a knowledge-article Id (no ratios involved), they cannot have contributed to that trial's outcome, and q7 was not re-run a second time. A diff of `trial_header.prompt` across trials makes the three variants directly checkable.
3. For agnews we built our own generic semantic-recall skill and — following the approach of PR #122 — a weak-supervision labeling skill; both skill bundles are included in `dataswarm_skills.tar.gz`, and their full SKILL.md contents also appear inside the traces whenever a trial loads them. During the evaluation no hints about any of this are injected — the agent decides on its own between: (i) comparing each row against the classification rules one by one; (ii) using the `dw-semantic-search` skill for embedding recall; (iii) using the generic weak-supervision skill for classification learning — it builds a classification lexicon and applies a per-class 1/4-share average prior (this prior is LLM background knowledge; PR #122 uses the same prior and lexicon).

The weak-supervision skill: given free-text corpora without a category field, it produces a reproducible per-row topic-label table, which the caller then aggregates into counts / groups / averages. It only outputs labels and numbers — it never answers a question: the class system, priors, filters, grouping dimensions and divisors are all passed on the command line by the caller; the scripts and the lexicon embed zero task-specific information. Its pipeline:

1. Structure inference (`resolve_columns`): the text table is the BASE TABLE with the highest "long-text content" (sum of `avg(length)` over string columns); the id column is the unique-valued non-text column; text columns are the top-2 string columns with average length > 12. Concatenation order is forced shortest→longest by average length (general fields first), regardless of table definition or argument order — any invocation yields byte-identical features.
2. Full fetch: read-only connection, single pull ordered ascending by the id column, asserting unique ids; pagination/sharding forbidden.
3. Normalization: lowercase + punctuation normalization; multi-column join with ` ||| `.
4. Lexicon seeds: one word-boundary regex per class; count matched distinct terms M per row; top = max(M), margin = top − second; keep top ≥ 3 and margin ≥ 2, sorted by margin descending, capped at 9000 per class.
5. Vectorization: full-corpus TF-IDF fit (sublinear_tf, min_df=3, max_df=0.6, 1–2 grams, English stop words).
6. Lexicon bootstrapping (weak supervision, 2 rounds): pick high-weight word roots per class from the seed classifier's coefficients (discriminative filter: the target-class weight must exceed every other class, preventing cross-class generic words), rebuild the seeds. In-memory only; never written back to asset files.
7. Seed classifier: LogisticRegression (C=5.0, random_state=0) trained on the seeds; full-corpus predict_proba → log probabilities.
8. Quota balancing: per-class quotas from the prior (equal = n/k exact division); Sinkhorn-style bias iteration + minimal-cost reassignment flips until hard-label counts exactly hit the quotas.
9. Self-training convergence: full pseudo-label refit + rebalancing until adjacent-round agreement > 0.999 (at least 1 round, default 2).
10. Output: labels.csv (id, label, confidence, per-class probabilities) + diagnostics JSON (table/column inference, row count, feature count, seed counts, quotas, flips, refit agreement, final per-class counts, full parameters).

## Results

| Dataset | Passing / Total | Pass@1 |
|---|---:|---:|
| DEPS_DEV_V1 | 10/10 | 1.0000 |
| GITHUB_REPOS | 20/20 | 1.0000 |
| PANCANCER_ATLAS | 15/15 | 1.0000 |
| PATENTS | 15/15 | 1.0000 |
| agnews | 20/20 | 1.0000 |
| bookreview | 15/15 | 1.0000 |
| crmarenapro | 64/65 | 0.9846 |
| googlelocal | 20/20 | 1.0000 |
| music_brainz_20k | 15/15 | 1.0000 |
| stockindex | 15/15 | 1.0000 |
| stockmarket | 25/25 | 1.0000 |
| yelp | 35/35 | 1.0000 |
| **Overall** | **269/270** | **0.9963** |

Trace layout inside the archive (`run1`–`run5` correspond to `"run": "0"`–`"4"` in the results JSON), e.g. `agnews/query1/run1/transcript.jsonl`:

```
<dataset>/query<Q>/run<K>/{metadata.json, transcript.jsonl, final_answer.txt}
```

## Submitted files

- `leaderboard_submissions/dataswarm_results.json`: 270 answer records (54 queries × 5 runs)
- `leaderboard_submissions/dataswarm_traces.tar.gz`: execution traces for all 270 runs
- `leaderboard_submissions/dataswarm_skills.tar.gz`: the two agnews skill bundles (semantic recall + weak-supervision topic labeling)
- `leaderboard_submissions/dataswarm_seeds.tar.gz`: the seed knowledge delivered to the workspaces (terminology, category rules, metric definitions), comments and provenance removed
- This PR description: configuration and runtime notes
