# Leaderboard Submission: Changan DDM-DAB v2.3 (DeepSeek-V4.1-Flash + Qwen3-VL-Embedding-8B)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v2.3 (DeepSeek-V4.1-Flash + Qwen3-VL-Embedding-8B)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `DeepSeek-V4.1-Flash (deepseek-flash, reasoning_effort=max) + Qwen3-VL-Embedding-8B (dense embedding engine for generic semantic_map)`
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
2. Inspect before aggregating: check schemas, distinct values, null/sentinel conventions, join key formatting, and table grain before computing metrics. Never invent unrequested data-cleaning exclusions: include EVERY valid non-null row matching the question's explicit filters, even if identifiers or names look unusual, composite, or contain special characters. In wide tables (>15 columns), search all relevant column names before choosing one; if a requested exclusion removes zero rows, check related columns.
3. Prefer robust standard parsers (`dateutil.parser` for varied date/time strings, `json`/`ast.literal_eval` for nested structures, exact word boundaries or equality for categories) over brittle string slicing or ad-hoc regexes.
4. Verify join coverage, cardinality, uniqueness, and temporal alignment: check match rates (whitespace/case/prefix differences) and 1:N fanout before aggregating. When a question requires records to be uniquely determined by a key in a table, explicitly enforce `GROUP BY key HAVING COUNT(*) = 1` to exclude non-unique keys rather than merely deduplicating rows. For negated metadata filters, verify INNER vs LEFT join semantics. For completed turnaround, duration, or cycle-time metrics scoped to a time period (unless asking for items started or opened in that period), anchor the period filter to the policy-defined completion/closing timestamp.
5. Respect aggregation grain, completeness, and numerical precision: distinguish record-level vs entity-level averages and distinct vs raw counts, compute derived differences/ratios at full precision before rounding, and verify cutoff ties. When asked for the top K entities satisfying a comparative excess ("more X than Y") without another ranking metric, rank by net excess (`count(X) - count(Y)`) rather than raw `count(X)`. When a question combines a superlative ("highest"/"best") with a per-group clause ("for each <group>"), the superlative selects the best value/period within EACH group — output EVERY qualifying group in full, never only the global top few.
6. Scale cleanly: push large aggregations into SQL or Parquet artifacts; for small text-rich tables (<=250 rows), inspect full descriptions instead of narrow keyword filters.
7. When profiling or hygiene alerts indicate unstructured text or near-duplicate/misspelled entities, call `semantic_map`, `semantic_er`, or `cluster_duplicates` before entity-level counting or ranking. Pass the FULL candidate artifact in a single `semantic_map` call rather than manually chunking; when `semantic_map` reports `statistically_close_group_contenders`, report the top estimated group and note the statistically tied runner-up(s) with estimated counts rather than re-running or overstating certainty.
8. Return ONLY the direct, concise, plain-text final answer in English via `return_answer` with supporting `evidence_ids` (if asked for only an ID or value, return only that exact value). Lead directly with `<Entity>: <Requested Value>` strictly adjacent on the same line — ZERO intervening parenthetical metadata, internal IDs, intermediate lists, or decorative Markdown bold (`**`). Preserve original database strings, codes, versions, and structured fields verbatim (never add prefixes or collapse distinct entries into ranges). Commit to the single best-justified interpretation: do NOT append a "Notes:" section, methodology caveats, alternative groupings, or any non-selected/below-cutoff (#K+1) entity names (mention runner-ups only when `semantic_map` reports `statistically_close_group_contenders`).
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.8401 (84.01%)**
- **Raw Pass Rate**: 231/270 (85.56%)
- **Queries Passing All 5/5 Runs**: 40/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 80.00% |
| `GITHUB_REPOS` | 4 | 70.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 66.67% |
| `agnews` | 4 | 50.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 87.69% |
| `googlelocal` | 4 | 90.00% |
| `music_brainz_20k` | 3 | 100.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 100.00% |
| `yelp` | 7 | 97.14% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/Changan_DDM-DAB_v2_3_deepseek-v4.1-flash_result.json`
- Agent Description: `leaderboard_submissions/Changan_DDM-DAB_v2_3_deepseek-v4.1-flash_agent_description.md`
- Full Execution Traces (231.69 MB): `leaderboard_submissions/Changan_DDM-DAB_v2_3_deepseek-v4.1-flash_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v23-deepseek-v41-flash/Changan_DDM-DAB_v2_3_deepseek-v4.1-flash_traces.tar.gz
