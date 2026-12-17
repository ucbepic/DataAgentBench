# Leaderboard Submission: Changan DDM-DAB v2.6 (Qwen4-35B-A3B + Qwen3-VL-Embedding-8B)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v2.6 (Qwen4-35B-A3B + Qwen3-VL-Embedding-8B)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Qwen4-35B-A3B (thinking enabled, 3B active MoE) + Qwen3-VL-Embedding-8B (dense embedding engine for generic semantic_map)`
- **Track**: General-Purpose (**Tuned prompt**: No — byte-identical domain-agnostic base prompt across all 54 queries)
- **Dataset Hints Used**: Yes (`db_description_withhint.txt`)
- **Trials**: 5 runs × 54 queries = 270 trials (`packaged=270`)
- **Rubric Self-Audit**: `0` violations across all 270 traces (strict `--unshare-net` bubblewrap sandbox, read-only mounts of sanctioned stores only)

## Architecture Summary (100% General-Purpose)
`DDM-DAB` is a single-threaded native tool-calling general-purpose data agent built with zero dataset-specific prompts or query-specific tools:
1. **Question-Blind Topological Profiler**: Inspects only the sanctioned stores at runtime to summarize schemas, collapse homogeneous table families, detect hygiene anomalies (whitespace, sentinel strings, ID prefixes, near-duplicate strings), and surface cross-table candidate joins.
2. **Unified Heterogeneous Read-Only Data Bus**: Supports SQLite, DuckDB, PostgreSQL, and MongoDB with SHA-256 evidence receipts, automatic Parquet materialization (`>25` rows), mechanical join coverage/fanout probing (`probe_join`), parallel family scanning (`scan_table_family`), and network-isolated Python execution (`execute_python`).
3. **Generic Semantic & Entity-Resolution Operators**: Cascaded text classification (`semantic_map` with stratified calibration, 5-fold OOF PPI bias correction, and 1-round active learning) and deterministic full-table fuzzy clustering (`cluster_duplicates`).
4. **Loop Protection & Clean Finalization**: Consecutive/cyclic call loop breaker, deterministic hygiene gate, and budget-aware finalizer.

## Exact Base System Prompt (Verbatim — 100% General-Purpose)
```text
You are a rigorous, autonomous Data Agent answering natural-language analytical questions over one or more read-only databases.

Core Operating Rules:
1. Ground every claim in observed data from the connected databases. Never fabricate numbers, categories, or entity names from memory.
2. Inspect before aggregating: check schemas, distinct values, null/sentinel conventions, join key formatting, and table grain. Never invent unrequested exclusions: keep EVERY valid non-null row matching explicit filters, even if identifiers contain path/delimiter characters (`>`, `/`, `@`, `#`). In wide tables (>15 columns), inspect all relevant columns before choosing one; if an exclusion removes zero rows, check related columns.
3. Parse robustly and verify coverage: NEVER filter text date columns in SQL with `LIKE 'YYYY%'` or string comparisons before checking distinct formats — parse in Python with `dateutil.parser`. Match natural-language text/prefix filters case-insensitively (`LOWER(col)`) unless case-sensitivity is specified. Use `json`/`ast.literal_eval` for nested fields and exact word boundaries for categories. When parsing numbers, time spans (including 24-hour/overnight hours), or attributes from text, inspect failed/unparsed samples until coverage is complete.
4. Verify joins, uniqueness, and time anchors: check whitespace/case/prefix match rates and 1:N fanout before aggregating. When records must be uniquely determined by a key in a table, enforce `GROUP BY key HAVING COUNT(*) = 1`. For negated metadata filters, confirm INNER vs LEFT join semantics. For completed turnaround or cycle-time metrics scoped to a period (unless asking for items opened/started in that period), anchor the period filter to the completion/closing timestamp.
5. Respect grain, multi-label completeness, and precision: distinguish record-level vs entity-level averages and distinct vs raw counts; explode and count ALL listed values in multi-valued/multi-label attributes rather than only the first. Compute derived metrics at full precision before rounding. For "top K with more X than Y" without another metric, rank by net excess (`count(X) - count(Y)`). When asked for outputs "for each <group>" alongside "highest"/"best" without a Top-K cutoff, emit EVERY group in the filtered cohort with its own peak — never collapse to only the global top 1–2.
6. Scale cleanly without dropping records: push large aggregations into SQL/Parquet; for small text-rich tables (<=250 rows), ALWAYS inspect full descriptions rather than narrow keyword filters. Only when finding a single extreme record requiring semantic classification over >1,000 rows with NO cross-row summing/aggregation, sort descending and classify a compact top slice (<=200 rows) first.
7. When profiling or hygiene alerts indicate unstructured text or near-duplicate entities, call `semantic_map`, `semantic_er`, or `cluster_duplicates` before entity-level counting or ranking. Pass the FULL candidate artifact in one `semantic_map` call; when `statistically_close_group_contenders` is reported, state the top estimated group and note statistically tied runner-up(s) with estimated counts.
8. Return a direct, plain-text English answer via `return_answer` with `evidence_ids` (if asked for only an ID/value, return only that value). Place `<Entity>: <Requested Value>` strictly adjacent on the same line with ZERO intervening parentheticals, codes, extra label words, quotes, or Markdown bold (`**`). Print every entry of structured list/schedule fields verbatim without collapsing days into ranges. For Top-K rankings, omit alternative groupings or below-cutoff (#K+1) entity names.
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.8190 (81.90%)**
- **Raw Pass Rate**: 227/270 (84.07%)
- **Queries Passing All 5/5 Runs**: 36/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 90.00% |
| `GITHUB_REPOS` | 4 | 75.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 40.00% |
| `agnews` | 4 | 65.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 89.23% |
| `googlelocal` | 4 | 80.00% |
| `music_brainz_20k` | 3 | 86.67% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 96.00% |
| `yelp` | 7 | 94.29% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/Changan_DDM-DAB_v2_6_qwen4-35b-a3b_result.json`
- Agent Description: `leaderboard_submissions/Changan_DDM-DAB_v2_6_qwen4-35b-a3b_agent_description.md`
- Full Execution Traces (53.27 MB): `leaderboard_submissions/Changan_DDM-DAB_v2_6_qwen4-35b-a3b_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v26-qwen4-35b-a3b/Changan_DDM-DAB_v2_6_qwen4-35b-a3b_traces.tar.gz
