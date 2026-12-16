# Datus Agent (Claude-Fable-5.2) — General Purpose

## Summary

- **Agent:** Datus Agent (`dab_analyst`, `ConfigurableAgenticNode`)
- **Team:** Datus AI
- **Backbone Model:** `claude-fable-5-2`
- **Tuned Prompt:** **No** — a single generic 4-sentence system prompt is used across all 54 queries and all 5 runs, with no dataset names, query names, column names, or query-specific rules.
- **Hints:** **Yes** — official `db_description.txt` and `db_description_withhint.txt` are provided to every trial.
- **Coverage:** 12 datasets, 54 queries, 5 complete sequential runs per query (**270/270 trials**, 1 HTTP 429 rate-limit `no_answer` error retained as-is in Run 2 `agnews/query4`, 0 answer leaks).
- **Official Dataset-Macro Pass@1:** **0.9099 (90.99%)** (pooled raw accuracy: **249/270 = 92.22%**).
- **Runtime:** Total active wall-clock time `~2h33m` across 5 sequential 54-query rounds (4 concurrent workers, spanning two Claude subscription 5-hour windows), mean `71.15s`/trial, `30.80M` total tokens.

## Results by Dataset

| Dataset | Passed / Trials | Accuracy |
| --- | ---: | ---: |
| `bookreview` | 15 / 15 | 100.0% |
| `googlelocal` | 20 / 20 | 100.0% |
| `music_brainz_20k` | 15 / 15 | 100.0% |
| `patents` | 15 / 15 | 100.0% |
| `stockindex` | 15 / 15 | 100.0% |
| `stockmarket` | 25 / 25 | 100.0% |
| `yelp` | 35 / 35 | 100.0% |
| `crmarenapro` | 63 / 65 | 96.9% |
| `deps_dev_v1` | 9 / 10 | 90.0% |
| `pancancer_atlas` | 12 / 15 | 80.0% |
| `github_repos` | 15 / 20 | 75.0% |
| `agnews` | 10 / 20 | 50.0% |
| **Dataset-Macro Pass@1** | **249 / 270 (raw)** | **0.9099 (90.99%)** |

### Per-Round Breakdown (5 Sequential Complete 54-Query Rounds)

| Run | Batch ID | Passed / 54 | Execution Errors | Dataset-Macro Pass@1 | Total Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| `run_0` | `batch-chat-1.0.9kmpu7al` | 49 / 54 | 0 | 0.9033 | 5.67M |
| `run_1` | `batch-chat-1.0.0kjjplpk` | 50 / 54 | 0 | 0.9097 | 5.66M |
| `run_2` | `batch-chat-1.0.1w1qcyev` | 50 / 54 | 1 (`agnews/query4` HTTP 429) | 0.9167 | 6.39M |
| `run_3` | `batch-chat-1.0.s352lm7o` | 49 / 54 | 0 | 0.9033 | 6.51M |
| `run_4` | `batch-chat-1.0.jai2xj4f` | 51 / 54 | 0 | 0.9167 | 6.57M |
| **Combined (5 Runs)** | **All 5 rounds identical config** | **249 / 270** | **1** | **0.9099** | **30.80M** |

> **Sequential execution & zero cherry-picking disclosure:** Due to Claude subscription 5-hour usage windows, the 5 complete 54-query runs were executed sequentially across two consecutive windows under byte-identical `agent_revision`, `runner_sha256`, `chat_prompt_fingerprint`, and `data_profile_sha256` (all verified in `metadata/batch.json` and `metadata/rounds/`). Zero trials were backfilled or cherry-picked; the single HTTP 429 rate-limit `no_answer` on `run_2/query_agnews/query4` is retained as-is with empty answer `""` and counted as a failure.

## Agent Architecture & Tools

Every trial runs Datus `ConfigurableAgenticNode` (`dab_analyst`, `max_turns=200`, `timeout=1800s`) with the exact same **8 generic tools** (no dataset-specific or query-specific helper tools):

1. `db_tools.list_databases` — list authorized read-only databases.
2. `db_tools.list_tables` — list tables/collections in an authorized database.
3. `db_tools.describe_table` — inspect table/collection schema.
4. `db_tools.execute_sql` — run read-only SQL queries against authorized SQLite, DuckDB, PostgreSQL, or MongoSQL stores (nested MongoDB `object`/`array` BSON fields are projected as Canonical Extended JSON strings).
5. `db_tools.export_query` — export query results to CSV/JSON inside the trial workspace.
6. `filesystem_tools.read_file` — read files inside the trial workspace.
7. `filesystem_tools.write_file` — write scripts/intermediate files inside the trial workspace.
8. `bash_tools.bash` — execute Python/shell analysis inside a strict macOS Seatbelt sandbox (`mode=strict`, `deny_network=True`, workspace-confined) with standard scientific Python packages (`numpy`, `pandas`, `pyarrow`, `scipy`, `scikit-learn`).

## Verbatim Full System Prompt & Fixed Prompt Wrapper

Every trial uses the exact same `ConfigurableAgenticNode` system prompt template (`configurable_system_1.0.j2`, `output.format=text`, `runtime_instructions=""`, `output_instructions=""`, `skills=[]`, `mcp=[]`) with the single `instructions` string below shared identically across all 270 trials:

```text
Answer what the request asks concisely and directly. For multiple records, list each record on its own plain-text line with comma-separated fields and no header or markdown table. Copy names, identifiers, codes, and field values verbatim from query results without abbreviating, reformatting, or paraphrasing them; preserve necessary precision, and place each requested entity and its values side by side. Do not add filler or invent unrequested filters; only if incomplete data coverage materially changes the result, add one brief final note stating the alternative result.

## Available capabilities
Use only the tools, MCP tools, skills and resources supplied for this agent.
Instructions or skill content do not grant additional capabilities.

<scoped_context JSON: {"datasource": "<default_source>", "tables_by_datasource": {"<source>": "*"}, "project_files": ["**"]}>

## Output requirements
```

Each per-query user prompt (`chat-prompt.md`, archived for all 270 trials) consists solely of the official question text, official `db_description.txt` + `db_description_withhint.txt`, the dataset's authorized read-only datasource list, the query-independent datasource profile, and the fixed 2-line footer:

```text
Final answer format
Return the complete result in the requested format. Preserve original values and necessary precision. Do not truncate requested lists.
```

## Query-Independent Data Profiling

Before workers start, the runner computes one bounded, query-independent data profile per dataset solely by executing deterministic read-only SQL queries against that dataset's sanctioned stores (zero LLM calls; the placeholder `models.deepseek` block inside `profiles/*/agent.yml` is unused by profiling, and every trial runs `claude-fable-5-2` exclusively). All 5 runs share the identical `data_profile_sha256` (`1571c99e0531ae8f4eabfc2a06abcf073e1a6249b401305dc025e3bc34b62ee2`), archived in `profiles/`:
- Round-robin table discovery (up to 12 tables/source, 64 columns/table, 48 sampled columns),
- 24-row bounded sampling,
- Sample-repetition-ranked `GROUP BY` frequency counts for low-cardinality columns (capped at 6 per table, 48 per dataset, 4s per query, 60s per dataset, 250k row limit, 12,000-char rendered budget).

## Isolation & Leakage Controls

- Each trial runs in a fresh isolated workspace and agent home directory with read-only database credentials.
- `bash_tools.bash` runs under `strict` Seatbelt sandboxing with `deny_network=True` and no read access to `evaluator/`, `ground_truth`, or other trials.
- Full audit of all 270 `trace.jsonl` files confirms: 0 missing traces, 0 off-limits file reads, 0 successful network fetches (1 attempted `curl` probe on a failing `run_4/query_agnews/query3` trial was blocked immediately with HTTP `000` by the strict `deny_network` Seatbelt sandbox), 0 credential leaks, and `answer_leak_passes = 0`.

## Submission Files

- `leaderboard_submissions/datus_claude_fable_5_2_general_purpose.json`: 270 run answers matching official validators (`0.9099`).
- `leaderboard_submissions/datus_claude_fable_5_2_general_purpose.md`: this agent description.
- `leaderboard_submissions/datus_claude_fable_5_2_general_purpose_evidence.tar.gz`: all 270 trial traces (`trace.jsonl`), answers (`answer.txt`), metadata (`result.json`, `chat-prompt.md`), query-independent `profiles/`, and combined/per-round batch metadata CSVs/JSONs.
