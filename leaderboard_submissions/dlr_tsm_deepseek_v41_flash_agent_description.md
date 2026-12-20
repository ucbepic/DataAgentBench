# TSM (DLR) Core + DSH (DeepSeek-V4.1-Flash) — DataAgentBench submission

- **Agent:** TSM (DLR) Core + DSH
- **Backbone model:** DeepSeek-V4.1-Flash (API model alias `deepseek-flash`)
- **Hints:** Yes — hint-level facts from `db_description_withhint.txt` are restated inside the static L1/L2 semantic-layer sources; the `db_description_withhint.txt` file itself is not injected verbatim into the run prompt.
- **Tuned prompt: No** — one scenario-wide agent prompt (`AGENTS.md`), one scenario-wide static semantic layer (L1 DLR YAML + L2 consensus), and one generic, class-level base rulebook (`sop_base.md`) are shared by all 54 queries. There are no per-question notes in this submission (`sop.md` is excluded; it is reserved for a separate tuned submission).
- **Coverage:** all 12 datasets, 54 queries, 5 fresh trials per query (run IDs 0–4), 270 answers; every failing answer is included.
- **Local stratified Pass@1:** 0.8052 (mean over the 12 dataset pass rates); raw 224/270 = 0.8296.
- **Benchmark revision:** `baaf30a76ac6466f816e4171368d84237bf0ec4a`

## Architecture

TSM (DLR) Core + DSH is a single ReAct data-analysis agent run headlessly through `dsh`
(DeepSeek Harness) with two local MCP servers:

1. **`semantic-core`** — the TSM (Three-level Semantic Modeling) service for this
   scenario package (`dlr-v2` template):
   - `dlr_semantic_query` (L1 semantic recall over logical/physical entities and
     attributes; no physical table names returned)
   - `dlr_search_consensus` (L2 domain consensus retrieval)
   - `dlr_search_sop` (L3 retrieval; in this base submission it returns only the
     generic class-level `sop_base` rulebook)
   - `get_pe_mapping` (second hop: unified PE anchor JSON with source database/table,
     attributes, joins, read hints)
   - `get_pas_relation` (LE→LE relation / join key)
   - `get_le_attrs`, `get_full_data_info` (attribute and drill-down views)
   - `execute_sql` is disabled for this scenario.
2. **`dab-tools`** — the data plane, provided by a WSL Python MCP server:
   - `query_db(db_name, query)` — read-only SQL on SQLite/DuckDB/PostgreSQL, or a
     JSON find spec on MongoDB; restricted by a query guard (single read-only
     SELECT/WITH, explicit columns, no schema introspection, no writes, no table
     functions, only tables modeled in L1 as PEs);
   - `execute_python(code)` — pandas/pyarrow in an isolated Docker container
     (`python-data:3.12`, `--network none`, AST guard banning database drivers,
     subprocess, network modules, etc.), with `__RESULT__:` JSON output contract;
   - `return_answer(answer)` — the only submission channel.
   - `list_db` is disabled and the agent must resolve every table/column through
     the L1 `get_pe_mapping` contract before calling `query_db`.

Each trial is a new headless session (fresh session ID, no carry-over). The data
plane reads the sanctioned stores only: SQLite/DuckDB files as read-only, PostgreSQL
and MongoDB instances loaded from the sanctioned SQL/dumps. There is no web access
and the Python sandbox has no network.

## Knowledge layer supplied to the agent

All three layers are static, scenario-wide, and shared by every query; there are no
per-question notes in this base submission. They are included in
`knowledge_l1_l2_sop_base/`:

- **L1** (`L1/*.yaml`, 12 files): DLR modeling per dataset — logical entities,
  physical entities (tables/collections), ARCS anchors (A/R/S), public attribute
  views (with observed format profiles), and PAS relations. Schema-level facts plus
  hint-level descriptions taken from the sanctioned `db_description.txt` /
  `db_description_withhint.txt`. No instance-level answer values, row sets or
  query ids.
- **L2** (`L2/*.jsonl`, 12 files, 45 entries): Domain Consensus
  (`kid`, `knowledge`, `source_qids`) — terminology, join facts, storage formats and
  domain conventions (e.g., which columns are plural, how a metric is defined).
  Restates sanctioned hint facts and schema/profile facts; no gold answers.
- **L3-base** (`sop_base.md`): one generic, class-level rulebook (ranking/ties,
  precision, time windows, classification, cross-store joins, JSON/array data,
  relationship traversal, entity resolution/identifiers, ratios, output contract,
  EMA, binding rules). It contains no dataset names, query text, values or thresholds.
- **Agent prompt** (`AGENTS.md`): the generic operating contract for tool use,
  intake, precedence, verification and submission.

`instructions.md` inside each trace is the verbatim copy of `AGENTS.md` used at
run time. The knowledge layer is queried dynamically through the `semantic-core`
MCP tools; its contents are disclosed in full in the submitted knowledge bundle.

## Runtime notes

- Runs: 5 full passes over all 54 queries at concurrency 3 (r1–r5 mapped to run
  0–4); 30-minute per-trial timeout; average trial ≈ 132 s.
- One infrastructure interruption occurred during trial set r3 (the background
  runner was stopped for host memory pressure after 37/54 trials). The round was
  resumed after clearing stale locks; completed trials were not re-run and no
  answer-quality retries, selection or best-of-five were used. All 270 trials in the
  answer JSON are the single submitted trial per (dataset, query, run).
- Local scoring uses each query's upstream `validate.py` verbatim.

## Integrity

- Answers are derived only from the sanctioned stores via the tools above.
- No agent read `ground_truth.csv` / `ground_truth.txt` / `validate.py`, prior
  submissions, benchmark answer artifacts or the external web; no offline gold data
  is included in the prompt or knowledge layer.
- The trace archive contains, for every run: `transcript.ndjson` (full dsh event
  stream), `tool_calls.jsonl`, `answer.txt`, `manifest.json`, `run_config.json`,
  `instructions.md`, `mcp_state.json`, `mcp_server.log`, `stderr.log`.
  It contains **no** grader result / `is_valid` fields, no validator output and no
  ground-truth files (`score.json` / `score.log` are intentionally excluded).
- Every `answer` in the submission JSON is the exact text submitted through
  `return_answer` (and matches `transcript.ndjson` / `answer.txt`).

## Submitted files

- `dlr_tsm_deepseek_v41_flash.json` — 270 answer records
  (`dataset`, `query`, `run`, `answer`)
- `dlr_tsm_deepseek_v41_flash_traces.tar.gz` — 270 run directories under
  `traces/<DATASET>/query<q>/run<0-4>/`
- `knowledge_l1_l2_sop_base/` — full L1 (`L1/*.yaml`), L2 (`L2/*.jsonl`),
  `sop_base.md`, and `AGENTS.md`
- `dlr_tsm_deepseek_v41_flash_SHA256SUMS.txt` — checksums of the above
