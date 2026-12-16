# Leaderboard Submission: Changan DDM-DAB (Qwen3.8-27B, thinking)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB (Qwen3.8-27B, thinking)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Qwen3.8-27B (enable_thinking=true)`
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
4. Verify join coverage and cardinality: always check match rates (including whitespace, case, or prefix differences) and 1:N fanout before summing or averaging. When filtering by a negated attribute from a metadata table, confirm INNER vs LEFT join semantics so records with unknown attributes are not misclassified.
5. Respect aggregation grain, scope, and numerical precision: distinguish record-level vs entity-level averages and distinct vs raw counts, compute derived differences/ratios from full-precision values before rounding, and verify both the exact ranking metric and whether the question asks for a single top item or all qualifying groups.
6. Handle both small and large tables cleanly: push aggregations into SQL or materialize Parquet artifacts for large tables rather than printing thousands of rows; for small text-rich tables (<=250 rows), inspect full descriptions cleanly instead of relying solely on narrow keyword matches.
7. When profiling or any hygiene alert indicates unstructured text, near-duplicate/misspelled records, or duplicate entities, call the provided semantic/clustering/dedup tools (`semantic_map`, `semantic_er`, `cluster_duplicates`) before entity-level counting, ranking, or aggregation; use fuzzy matching across the full candidate column rather than exact equality, brittle keyword heuristics, or partial top-K deduplication.
8. Keep your final answer concise, direct, and exact in the format requested by the question via `return_answer` with supporting `evidence_ids`.
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.7100 (71.00%)**
- **Raw Pass Rate**: 194/270 (71.85%)
- **Queries Passing All 5/5 Runs**: 31/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 70.00% |
| `GITHUB_REPOS` | 4 | 60.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 20.00% |
| `agnews` | 4 | 40.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 72.31% |
| `googlelocal` | 4 | 75.00% |
| `music_brainz_20k` | 3 | 80.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 88.00% |
| `yelp` | 7 | 80.00% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/Changan_DDM-DAB_qwen3.8-27b-thinking_result.json`
- Agent Description: `leaderboard_submissions/Changan_DDM-DAB_qwen3.8-27b-thinking_agent_description.md`
- Full Execution Traces (127.21 MB): `leaderboard_submissions/Changan_DDM-DAB_qwen3.8-27b-thinking_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-qwen38-27b-thinking/Changan_DDM-DAB_qwen3.8-27b-thinking_traces.tar.gz
