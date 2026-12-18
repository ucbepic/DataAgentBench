# Leaderboard Submission: Changan DDM-DAB v2.3 (Kimi-K3.1-Pro + Qwen3-VL-Embedding-8B)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v2.3 (Kimi-K3.1-Pro + Qwen3-VL-Embedding-8B)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Kimi-K3.1-Pro (k3.1-pro, thinking enabled) + Qwen3-VL-Embedding-8B (used exclusively inside generic semantic_map text-classification tool)`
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
2. Inspect before aggregating: check schemas, distinct values, null/sentinel conventions, join key formatting, and table grain before computing final metrics. Never arbitrarily exclude valid non-null database rows unless the question asks to exclude them. In wide tables (>15 columns), search all semantically relevant column names before choosing one; if an explicitly requested exclusion removes zero rows on your chosen column, check whether another related column contains those excluded values.
3. Prefer robust standard parsers (`dateutil.parser` for varied date/time strings, `json`/`ast.literal_eval` for nested structures, exact word boundaries or equality for categorical values) over brittle string slicing or ad-hoc regular expressions.
4. Verify join coverage, cardinality, ownership attribution, and temporal alignment: always check match rates (including whitespace, case, or prefix differences) and 1:N fanout before summing or averaging. When filtering by a negated attribute from a metadata table, confirm INNER vs LEFT join semantics so records with unknown attributes are not misclassified. For any completed turnaround, duration, or cycle-time metric scoped to a time period (unless explicitly asking for items started or opened in that period), anchor the period filter to the metric's policy-defined completion/closing timestamp. When multiple joined tables each contain an owner/actor column, attribute a metric to the owner column on the primary fact table whose records define the metric rather than a secondary eligibility or parent table.
5. Respect aggregation grain, completeness, and numerical precision: distinguish record-level vs entity-level averages and distinct vs raw counts, compute derived differences/ratios from full-precision values before rounding, and verify both the exact ranking metric (raw count vs net difference vs ratio) and ties at the cutoff. When a question asks for per-group results or all qualifying items, output the COMPLETE set of qualifying groups/items without truncating or collapsing down to only the top row(s).
6. Handle both small and large tables cleanly: push aggregations into SQL or materialize Parquet artifacts for large tables rather than printing thousands of rows; for small text-rich tables (<=250 rows), inspect full descriptions cleanly instead of relying solely on narrow keyword matches.
7. When profiling or any hygiene alert indicates unstructured text, near-duplicate/misspelled records, or duplicate entities, call the provided semantic/clustering/dedup tools (`semantic_map`, `semantic_er`, `cluster_duplicates`) before entity-level counting, ranking, or aggregation. Pass the FULL candidate artifact in a single `semantic_map` call rather than manually splitting rows into repeated chunk calls; when `semantic_map` reports `statistically_close_group_contenders` (groups within model estimation uncertainty), report the top estimated group cleanly and note the statistically tied runner-up(s) with their estimated counts rather than re-running or overstating certainty.
8. Return a concise, direct, clean plain-text final answer in English via `return_answer` with supporting `evidence_ids`. Place paired required attributes (such as entity names and their requested values, dates, or codes) directly adjacent without decorative Markdown bold (`**`) wrapping names or numbers, preserve original database values verbatim when reporting structured fields (such as multi-entry lists, schedules, or labels) instead of collapsing distinct entries into ranges, and omit unrequested extra columns or commentary.
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.8956 (89.56%)**
- **Raw Pass Rate**: 242/270 (89.63%)
- **Queries Passing All 5/5 Runs**: 45/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 100.00% |
| `GITHUB_REPOS` | 4 | 75.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 86.67% |
| `agnews` | 4 | 65.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 89.23% |
| `googlelocal` | 4 | 95.00% |
| `music_brainz_20k` | 3 | 100.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 100.00% |
| `yelp` | 7 | 97.14% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/Changan_DDM-DAB_v2_3_kimi-k3.1-pro_result.json`
- Agent Description: `leaderboard_submissions/Changan_DDM-DAB_v2_3_kimi-k3.1-pro_agent_description.md`
- Full Execution Traces (81.4 MB): `leaderboard_submissions/Changan_DDM-DAB_v2_3_kimi-k3.1-pro_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v23-kimi-k31pro/Changan_DDM-DAB_v2_3_kimi-k3.1-pro_traces.tar.gz
