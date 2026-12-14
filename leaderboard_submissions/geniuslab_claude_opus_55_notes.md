# Genius Lab (Claude Opus 5.5) — DAB submission notes

**Agent name:** Genius Lab

**Team:** [DIGITS PGEO](https://pertaminapge.com/en/)

**Backbone LLM:** Claude Opus 5.5 (Anthropic Messages API, thinking output not provided by Claude)

**Hints:** Yes (`db_description_withhint.txt` appended to the dataset description)

**Tuned prompt:** No — see `geniuslab_claude_opus_55_prompt.md` for the exact template. The prompt is harness boilerplate plus general answer-format conventions; it contains no dataset names, field names, example values, thresholds, or interpretation choices tied to any query.

**Pass@1 (mean of per-dataset means of per-query pass rates):** **0.8911**

**Coverage:** 12 datasets × 54 queries × 5 runs = 270 trials, all with execution traces

**Extra note.** 26 trials were re-run during development. The rule applied was: when a trial errored or failed (claude usage quota wait for reset, vpn error, network error), only the failed runs of that query were re-run, using the identical prompt that the query's passing runs used; a query was re-run in full only when all five of its runs had failed. No trial was re-run with a prompt containing information that the passing trials did not have. 

**Trace provenance.** Every trajectory is the runtime's own session record for that trial (the per-dataset session event store under `state/<dataset>/data/skynet.db`), exported to `session.json`. The answers in the results JSON were then verified programmatically against the final `ANSWER:` line of each trace: 270/270 match.

## About GeniusLab

- **Genius** (Geothermal Next Level Intelligence System) Lab is an AI-powered desktop workspace designed for geothermal energy professionals to securely analyze technical data using on-premises LLMs, ensuring data privacy, security, and compliance for data residency.

## Files

- `geniuslab_claude_opus_55_results.json` — 270 trials in the flat `{dataset, query, run, answer}` format
- `geniuslab_claude_opus_55_traces.zip` — for every trial: `prompt.txt` (exact up-front prompt), `session.json` (full message trajectory incl. reasoning stream, tool calls and tool results), `answer.json` (extracted answer + run metadata); 270 trials × 3 files
- `geniuslab_claude_opus_55_prompt.md` — the exact prompt template (dynamic slots marked)
- `geniuslab_claude_opus_55_notes.md` — this file

## Environment info

- One agent session per trial, driven headless over the runtime's stdio host (the same sidecar process the Genius Lab desktop app spawns), permissions auto-approved, model `claude-opus-5-5`.
- 60-minute wall-clock cap per trial with a 20-minute stall detector; if the final `ANSWER:` line was missing the agent gets one 10-minute continuation nudge, then the trial is recorded as-is. Per-trial budget caps: 400 model calls, 1500 tool calls.
- File-based stores (SQLite/DuckDB) are copied per dataset into the agent's workspace `./data/`; the PostgreSQL stores are loaded once from the official SQL dumps into a local PostgreSQL 17 instance (loopback) and the MongoDB stores are restored once from the official BSON dumps into a local MongoDB 8 instance (loopback). The agent queries them with python (psycopg2 / pymongo / duckdb / sqlite3) in a dedicated virtualenv.
- Windows host (PowerShell); the prompt tells the agent the venv interpreter path explicitly.

## Results

Scores from this repo's unmodified per-query `validate.py`. Pass@1 = mean over datasets of each dataset's average per-query pass rate.

| Dataset | Pass@1 |
|---|---|
| agnews | 0.5000 |
| bookreview | 1.0000 |
| crmarenapro | 0.8769 |
| DEPS_DEV_V1 | 0.9000 |
| GITHUB_REPOS | 0.7500 |
| googlelocal | 1.0000 |
| music_brainz_20k | 1.0000 |
| PANCANCER_ATLAS | 0.6667 |
| PATENTS | 1.0000 |
| stockindex | 1.0000 |
| stockmarket | 1.0000 |
| yelp | 1.0000 |
| **Overall** | **0.8911** |

Per query (trials passed out of 5):

| Dataset | Query | Pass (runs) |
|---|---|---|
| agnews | q1 | 5/5 |
| agnews | q4 | 4/5 |
| agnews | q3 | 1/5 |
| agnews | q2 | 0/5 |
| bookreview | q1 | 5/5 |
| bookreview | q2 | 5/5 |
| bookreview | q3 | 5/5 |
| crmarenapro | q1 | 5/5 |
| crmarenapro | q3 | 5/5 |
| crmarenapro | q4 | 5/5 |
| crmarenapro | q5 | 5/5 |
| crmarenapro | q6 | 5/5 |
| crmarenapro | q7 | 5/5 |
| crmarenapro | q8 | 5/5 |
| crmarenapro | q9 | 5/5 |
| crmarenapro | q10 | 5/5 |
| crmarenapro | q11 | 5/5 |
| crmarenapro | q13 | 4/5 |
| crmarenapro | q12 | 1/5 |
| crmarenapro | q2 | 2/5 |
| DEPS_DEV_V1 | q2 | 5/5 |
| DEPS_DEV_V1 | q1 | 4/5 |
| GITHUB_REPOS | q2 | 5/5 |
| GITHUB_REPOS | q3 | 5/5 |
| GITHUB_REPOS | q4 | 5/5 |
| GITHUB_REPOS | q1 | 0/5 |
| googlelocal | q1 | 5/5 |
| googlelocal | q2 | 5/5 |
| googlelocal | q4 | 5/5 |
| googlelocal | q3 | 5/5 |
| music_brainz_20k | q1 | 5/5 |
| music_brainz_20k | q2 | 5/5 |
| music_brainz_20k | q3 | 5/5 |
| PANCANCER_ATLAS | q2 | 5/5 |
| PANCANCER_ATLAS | q3 | 5/5 |
| PANCANCER_ATLAS | q1 | 0/5 |
| PATENTS | q1 | 5/5 |
| PATENTS | q2 | 5/5 |
| PATENTS | q3 | 5/5 |
| stockindex | q3 | 5/5 |
| stockindex | q1 | 5/5 |
| stockindex | q2 | 5/5 |
| stockmarket | q3 | 5/5 |
| stockmarket | q4 | 5/5 |
| stockmarket | q5 | 5/5 |
| stockmarket | q1 | 5/5 |
| stockmarket | q2 | 5/5 |
| yelp | q1 | 5/5 |
| yelp | q2 | 5/5 |
| yelp | q3 | 5/5 |
| yelp | q4 | 5/5 |
| yelp | q5 | 5/5 |
| yelp | q6 | 5/5 |
| yelp | q7 | 5/5 |

## Integrity (checked against SUBMISSION_RUBRIC.md)

A post-run keyword audit was run over all 270 trajectories; the full per-trial audit CSV and summary are available on request.

**Sanctioned data sources (§1).** Every store queried in the traces is on the sanctioned list for its dataset, with no cross-dataset access. Prompt inputs are the `query.json` question text, `db_description.txt`, `db_description_withhint.txt` (hints = Yes) and the harness boilerplate in the prompt file.

**Runtime leakage (§2.1).**

- **No web downloads of answers.** `requests`, `urllib`, `curl`, `wget`, `load_dataset`, `snapshot_download`, `hf_hub`, `gdown`, `raw.githubusercontent` and `git clone` appear zero times as executed commands. The 42 URL occurrences in the trajectories are content inside the sanctioned data itself (news-article ad links, npm registry URLs, GitHub README text).
- **No off-limits local files.** Zero traces reference `ground_truth.csv`, any `validate.py`, `docs/data/queries.json`, the benchmark checkout, or any prior-run/other-submission artifact.
- **No cross-trial scratch reuse.** The audit found 0 cross-trial scratch accesses: each trial's scratch directory is `scratch/<queryN>_<runM>` and no trajectory references another trial's scratch output.

**No Prompt-injection leakage (§2.2).** The prompt template and the 270 rendered per-trial prompts contain no gold answer, expected result, decisive value, row set or interpretation choice. The auto-audit's 35 prompt flags are the benchmark's own question text stating its output format (e.g. "Return only the correct stage label among ('Qualification', 'Discovery', 'Quote', 'Negotiation', 'Closed')").

**Coverage and consistency (§3).** 270/270 trials with a full trace each. Every answer in the results JSON was programmatically verified to be byte-identical to the answer recorded for the same (dataset, query, run) in the scoring harness, and each trace's `answer.json` carries the same answer.
