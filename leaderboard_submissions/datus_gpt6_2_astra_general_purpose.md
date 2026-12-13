# Datus Agent (GPT-6.2-Astra, xhigh) — General Purpose

## Summary

- **Agent:** Datus Agent (`dab_analyst`, `ConfigurableAgenticNode`)
- **Team:** Datus AI
- **Backbone Model:** `gpt-6.2-astra` (`reasoning_effort=xhigh`)
- **Tuned Prompt:** **No** — a single generic 4-sentence system prompt is used across all 54 queries and all 5 runs, with no dataset names, query names, column names, or query-specific rules.
- **Hints:** **Yes** — official `db_description.txt` and `db_description_withhint.txt` are provided to every trial.
- **Coverage:** 12 datasets, 54 queries, 5 runs per query (**270/270 trials**, 0 execution errors, 0 empty answers, 0 answer leaks).
- **Official Dataset-Macro Pass@1:** **0.8802 (88.02%)** (pooled raw accuracy: **236/270 = 87.41%**).
- **Runtime:** Total wall-clock time `1h04m47s` (4 concurrent workers), mean `53.79s`/trial, `15.69M` total tokens.

## Results by Dataset

| Dataset | Passed / Trials | Accuracy |
| --- | ---: | ---: |
| `bookreview` | 15 / 15 | 100.0% |
| `deps_dev_v1` | 10 / 10 | 100.0% |
| `googlelocal` | 20 / 20 | 100.0% |
| `music_brainz_20k` | 15 / 15 | 100.0% |
| `patents` | 15 / 15 | 100.0% |
| `stockindex` | 15 / 15 | 100.0% |
| `stockmarket` | 25 / 25 | 100.0% |
| `yelp` | 35 / 35 | 100.0% |
| `crmarenapro` | 55 / 65 | 84.6% |
| `github_repos` | 15 / 20 | 75.0% |
| `pancancer_atlas` | 10 / 15 | 66.7% |
| `agnews` | 6 / 20 | 30.0% |
| **Dataset-Macro Pass@1** | **236 / 270 (raw)** | **0.8802 (88.02%)** |

## Agent Architecture & Tools

Every trial runs Datus `ConfigurableAgenticNode` (`dab_analyst`, `max_turns=200`, `timeout=1800s`) with the exact same **8 generic tools** (no dataset-specific or query-specific helper tools):

1. `db_tools.list_databases` — list authorized read-only databases.
2. `db_tools.list_tables` — list tables/collections in an authorized database.
3. `db_tools.describe_table` — inspect table/collection schema.
4. `db_tools.execute_sql` — run read-only SQL queries against authorized SQLite, DuckDB, PostgreSQL, or MongoSQL stores (nested MongoDB `object`/`array` BSON fields are projected as Canonical Extended JSON strings).
5. `db_tools.export_query` — export query results to CSV/JSON inside the trial workspace.
6. `filesystem_tools.read_file` — read files inside the trial workspace.
7. `filesystem_tools.write_file` — write scripts/intermediate files inside the trial workspace.
8. `bash_tools.bash` — execute Python/shell analysis inside a strict macOS Seatbelt sandbox (`mode=strict`, `deny_network=True`, workspace-confined).

## Verbatim System Prompt (`instructions`)

The exact, single `instructions` string shared identically by all 270 trials:

```text
Answer what the request asks concisely and directly. For multiple records, list each record on its own plain-text line with comma-separated fields and no header or markdown table. Copy names, identifiers, codes, and field values verbatim from query results without abbreviating, reformatting, or paraphrasing them; preserve necessary precision, and place each requested entity and its values side by side. Do not add filler, but if a material data-coverage or scope choice changes the result, add one brief final note stating the alternative result.
```

## Query-Independent Data Profiling

Before workers start, the runner computes one bounded, query-independent data profile per dataset solely by querying that dataset's sanctioned read-only stores (identical SHA-256 hash across all queries and runs of a dataset, archived in `profiles/`):
- Round-robin table discovery (up to 12 tables/source, 64 columns/table, 48 sampled columns),
- 24-row bounded sampling,
- Sample-repetition-ranked `GROUP BY` frequency counts for low-cardinality columns (capped at 6 per table, 48 per dataset, 4s per query, 60s per dataset, 250k row limit, 12,000-char rendered budget).

## Isolation & Leakage Controls

- Each trial runs in a fresh isolated workspace and agent home directory with read-only database credentials.
- `bash_tools.bash` runs under `strict` Seatbelt sandboxing with `deny_network=True` and no read access to `evaluator/`, `ground_truth`, or other trials.
- Full audit of all 270 `trace.jsonl` files confirms: 0 missing traces, 0 empty answers, 0 off-limits file reads, 0 network calls, and `answer_leak_passes = 0`.

## Submission Files

- `leaderboard_submissions/datus_gpt6_2_astra_general_purpose.json`: 270 run answers matching official validators (`0.8802`).
- `leaderboard_submissions/datus_gpt6_2_astra_general_purpose.md`: this agent description.
- `leaderboard_submissions/datus_gpt6_2_astra_general_purpose_evidence.tar.gz`: all 270 trial traces (`trace.jsonl`), answers (`answer.txt`), metadata (`result.json`, `chat-prompt.md`), query-independent `profiles/`, and batch summary CSVs.
