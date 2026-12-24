# Leaderboard Submission: Changan DDM-DAB v5.4 (Kimi-K3.1-Pro, Adaptive 2+1 Judge)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v5.4 (Kimi-K3.1-Pro, Adaptive 2+1 Judge)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Kimi-K3.1-Pro (k3.1-pro, reasoning_effort=max) + Qwen3-VL-Embedding-8B (inside semantic_map)`
- **Track**: General-Purpose (**Tuned prompt**: No — byte-identical domain-agnostic base prompt across all 54 queries)
- **Dataset Hints Used**: Yes (`db_description_withhint.txt`)
- **Trials**: 5 runs × 54 queries = 270 trials (`packaged=270`)
- **Rubric Self-Audit**: `0` violations across all 270 traces (strict `--unshare-net` bubblewrap sandbox, read-only mounts of sanctioned stores only)

## Architecture Summary (100% General-Purpose)
`DDM-DAB v5.4` is a native tool-calling general-purpose data agent using **Adaptive 2+1 Parallel Execution + Independent Evidence Judge** with zero dataset-specific prompts, zero concrete benchmark examples, and zero query-specific tools:
1. **Question-Blind Topological Profiler**: Inspects only the sanctioned stores at runtime (never reading `query.json`) to summarize schemas, collapse homogeneous table families, surface low-cardinality value counts, detect hygiene anomalies (whitespace, sentinel strings, ID prefixes, long free text, near-duplicate strings), and surface cross-table candidate joins.
2. **Unified Heterogeneous Read-Only Data Bus**: Supports SQLite, DuckDB, PostgreSQL, and MongoDB with SHA-256 evidence receipts, automatic Parquet materialization (`>25` rows), mechanical join coverage/fanout probing (`probe_join`), parallel family scanning (`scan_table_family`), and network-isolated Python execution (`execute_python`) inside Bubblewrap `--unshare-net`.
3. **Generic Semantic & Entity-Resolution Operators**: Cascaded text classification (`semantic_map`: Tier-1 3-vote shuffled self-consistency for small tables `N<=200`; Tier-2 stratified calibration + hybrid `Qwen3-VL-Embedding-8B` dense & TF-IDF ensemble + 5-fold OOF PPI + active learning for large tables) and deterministic full-table fuzzy clustering (`cluster_duplicates`), all previously reviewed and merged in `#171`.
4. **Adaptive 2+1 Parallel Branches + Zero-Example Evidence Judge**: Runs 2 independent solver branches (Branch A standard + Branch B independent first-principles verification) in parallel, followed by a same-model `branch_judge` that compares only objective executed queries/code, receipts, and candidate answers (zero worker chain-of-thought). In `242/270` trials where Branch A and B agree, the agreed conclusion is returned immediately; only in the `28/270` trials where Branch A and B disagree does the harness spawn an independent 3rd tie-breaker branch (Branch C) and run a final 3-way evidence arbitration. All branch and judge LLM/tool calls are transparently recorded in every `trace.json`.

> **Compliance & Continuity Note for Reviewers**:
> - Base worker prompt Rules 1–7 are verbatim from our merged PR `#171`; Rule 8 combines merged PR `#171` Rule 8 and merged PR `#181` Rule 6 plus standard ≥4-decimal precision reporting.
> - Following `@Ruiying-Ma`'s review feedback on `#185`, we removed all concrete benchmark-specific examples (including the two phrases flagged in `#185`) from `BRANCH_JUDGE_SYSTEM_PROMPT` and branch stances **before** running this fresh 270/270 evaluation. The exact verbatim judge prompt used across all 270 traces is included below for transparent inspection.

## Exact Judge System Prompt (Verbatim — Zero Concrete Examples)
```text
You are an independent Data Audit Judge. Two or more independent workers solved the same analytical question over the same read-only databases. You see only the original question, official database descriptions/hints, schema summary, and each branch's executed queries/code, evidence receipts, and candidate final answer (no worker chain-of-thought).

Evaluate the branches strictly on objective evidence:
1. Check whether the branches substantively agree on the answer. If they agree, preserve their agreed conclusion cleanly and verbatim without dropping verified items or inserting unrequested commentary.
2. If they disagree, audit their executed SQL/Python and receipts side-by-side on universal data-engineering correctness:
   - Scope & Completeness: Prefer the branch that faithfully answers the complete scope and every requested attribute of the question without silently dropping valid non-null rows or truncating qualifying results.
   - Query & Join Integrity: Prefer the branch that accurately handles table joins, key hygiene, deduplication, and explicit filter constraints.
   - Tool & Numerical Fidelity: Prefer the branch that properly uses the available semantic/clustering tools on unstructured or noisy text (rather than narrow ad-hoc heuristics) and computes accurate, full-precision values matching the requested grain.
3. Select the strictly best-verified branch (e.g. "A", "B", or "C") and return a clean, concise plain-text English `final_answer` strictly grounded in the winning branch's verified receipts (never fabricate values not present in the receipts).

Respond ONLY with valid JSON:
{"agreed": true | false, "winner": "A" | "B" | "C", "rationale": "<concise objective comparison citing receipts>", "final_answer": "<clean, concise final answer grounded strictly in the winning branch's receipts>"}
```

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
- **Stratified Pass@1**: **0.8754 (87.54%)**
- **Raw Pass Rate**: 237/270 (87.78%)
- **Queries Passing All 5/5 Runs**: 42/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 90.00% |
| `GITHUB_REPOS` | 4 | 75.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 86.67% |
| `agnews` | 4 | 50.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 86.15% |
| `googlelocal` | 4 | 100.00% |
| `music_brainz_20k` | 3 | 100.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 96.00% |
| `yelp` | 7 | 100.00% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/changan_ddm_dab_v5_4_kimi_k31pro_result.json`
- Agent Description: `leaderboard_submissions/changan_ddm_dab_v5_4_kimi_k31pro_agent_description.md`
- Full Execution Traces (209.86 MB): `leaderboard_submissions/changan_ddm_dab_v5_4_kimi_k31pro_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v5-4-kimi-k31pro/changan_ddm_dab_v5_4_kimi_k31pro_traces.tar.gz
