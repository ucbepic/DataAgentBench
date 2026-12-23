# Leaderboard Submission: Changan DDM-DAB v4.2 (Qwen4-35B-A3B, 2-Branch Judge)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v4.2 (Qwen4-35B-A3B, 2-Branch Judge)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Qwen4-35B-A3B (thinking enabled, 3B-active MoE; 2 parallel independent worker branches + same-model evidence-audited judge) + Qwen3-VL-Embedding-8B (dense embedding engine inside generic semantic_map)`
- **Track**: General-Purpose (**Tuned prompt**: No — byte-identical domain-agnostic base prompt across all 54 queries)
- **Dataset Hints Used**: Yes (`db_description_withhint.txt`)
- **Trials**: 5 runs × 54 queries = 270 trials (`packaged=270`)
- **Rubric Self-Audit**: `0` violations across all 270 traces (strict `--unshare-net` bubblewrap sandbox, read-only mounts of sanctioned stores only)

## Architecture Summary (100% General-Purpose)
`DDM-DAB v4.2` is a general-purpose, two-branch evidence-audited data agent built on top of our previously merged general-purpose baselines (`PR #171` and `PR #175`/`#181`), with **zero dataset-specific prompts or query-specific tools**:
1. **Question-Blind Topological Profiler**: Inspects only the sanctioned stores at runtime (without seeing `query.json`) to summarize schemas, surface low-cardinality value counts (`<=12` distinct values on non-wide tables), collapse homogeneous table families, detect hygiene anomalies (whitespace, sentinel strings, ID prefixes, near-duplicate strings), and surface cross-table candidate joins.
2. **Unified Heterogeneous Read-Only Data Bus**: Supports SQLite, DuckDB, PostgreSQL, and MongoDB with SHA-256 evidence receipts, automatic Parquet materialization (`>25` rows), mechanical join coverage/fanout probing (`probe_join`), parallel family scanning (`scan_table_family`), and network-isolated Python execution (`execute_python` via `--unshare-net` bubblewrap).
3. **Generic Semantic & Entity-Resolution Operators**: Cascaded text classification (`semantic_map`, optionally assisted by `Qwen3-VL-Embedding-8B` dense embeddings over in-trial sanctioned text only, with stratified calibration, 5-fold OOF PPI bias correction, and active learning) and deterministic full-table fuzzy clustering (`cluster_duplicates`).
4. **2-Branch Parallel Execution + Same-Model Evidence-Audited Judge**: Each trial runs two independent isolated worker branches (Branch A & Branch B) in fresh sandboxes using the same backbone model (`Qwen4-35B-A3B`) and byte-identical general-purpose system prompt. A fresh, same-model Evidence Judge (seeing zero worker chain-of-thought—only the question, official descriptions/hints, question-blind manifest, and both branches' executed queries/code, receipts, and candidate answers) compares both derivations on universal data-engineering criteria and emits a cleanly formatted final answer grounded strictly in the winning branch's receipts. Every LLM call and tool call from Branch A, Branch B, and the Judge is transparently recorded in each trial's `trace.json`.
5. **Prompt Continuity**: Rules 1–7 of the base system prompt are verbatim from our merged `PR #171`; Rule 8 merges our merged `PR #171` Rule 8 with our merged `PR #181` Rule 6 (clean paired-attribute formatting and precision preservation). Zero benchmark-tuned rules.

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
8. Return the final answer only via `return_answer` (with supporting `evidence_ids`) in clean, concise plain-text English: provide only what the question asks for, preserve original database values verbatim instead of collapsing or abbreviating entries, place paired required attributes directly adjacent separated only by concise punctuation (such as `: ` or ` | `) with no filler words, parenthetical IDs, or commentary in between, report computed fractions or decimals to at least 4 decimal places (alongside exact `a/b` when applicable) unless the question specifies fewer, and return the complete answer without truncating.
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.7863 (78.63%)**
- **Raw Pass Rate**: 215/270 (79.63%)
- **Queries Passing All 5/5 Runs**: 32/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 80.00% |
| `GITHUB_REPOS` | 4 | 40.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 53.33% |
| `agnews` | 4 | 50.00% |
| `bookreview` | 3 | 93.33% |
| `crmarenapro` | 13 | 80.00% |
| `googlelocal` | 4 | 90.00% |
| `music_brainz_20k` | 3 | 100.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 96.00% |
| `yelp` | 7 | 94.29% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/changan_ddm_dab_v4_2_qwen4_35b_result.json`
- Agent Description: `leaderboard_submissions/changan_ddm_dab_v4_2_qwen4_35b_agent_description.md`
- Full Execution Traces (110.8 MB): `leaderboard_submissions/changan_ddm_dab_v4_2_qwen4_35b_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v4-2-qwen4-35b/changan_ddm_dab_v4_2_qwen4_35b_traces.tar.gz
