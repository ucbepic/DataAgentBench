# TSM (DLR) Core + DSH (DeepSeek-V4.1-Flash) — tuned submission

- **Agent:** TSM (DLR) Core + DSH
- **Backbone model:** DeepSeek-V4.1-Flash (API model alias `deepseek-flash`)
- **Hints:** Yes — hint-level facts from `db_description_withhint.txt` are restated inside the static L1/L2 semantic-layer sources; the `db_description_withhint.txt` file itself is not injected verbatim into the run prompt.
- **Tuned prompt: Yes** — same agent prompt (`AGENTS.md`), L1 (`L1/*.yaml`), L2 (`L2/*.jsonl`) and generic base rulebook (`sop_base.md`) as the base submission, **plus `sop.md`**: 54 per-question L3 notes (one per query, heading = question text verbatim). The full `sop.md` is included in `knowledge_l1_l2_sop_base_sop/` and every section is listed with its SHA256 in `dlr_tsm_deepseek_v41_flash_tuned_notes.md`.
- **Coverage:** all 12 datasets, 54 queries, 5 fresh trials per query (run IDs 0–4), 270 answers; every failing answer is included.
- **Local stratified Pass@1:** 0.9792 (mean over the 12 dataset pass rates); raw 265/270 = 0.9815.
- **Benchmark revision:** `baaf30a76ac6466f816e4171368d84237bf0ec4a`

## What differs from the base submission

The submission pair is designed as a controlled comparison (same model, same
harness, same data plane, same L1/L2/sop_base):

1. **L3 per-question notes**: `sop.md` (54 sections) is added to the knowledge
   bundle and served by `dlr_search_sop` in tuned mode. For each question the
   service returns the section whose title equals the normalized question (or a
   unique boundary-aligned prefix/suffix extension), as `match: exact`; the
   generic `sop_base` rulebook is attached alongside as `base`. No section is
   written for any other query.
2. **Sandbox image**: `python-data:3.12` additionally contains `scikit-learn==1.10.0`
   and `scipy==1.18.1` (installed at image build time from a package mirror; the
   runtime container still runs with `--network none`). This is general tooling;
   the agnews q3 L3 note's deterministic TF-IDF/LogisticRegression pipeline
   requires scikit-learn/scipy.
3. The 5 tuned rounds (r1–r5 -> run 0–4) are fresh trials collected with this
   configuration, not reused base trials.

## Architecture

Same as the base submission: a single ReAct data-analysis agent run headlessly
through `dsh` (DeepSeek Harness) with two local MCP servers:

1. **`semantic-core`** — the TSM (Three-level Semantic Modeling) service for this
   scenario package (`dlr-v2` template): `dlr_semantic_query` (L1 recall),
   `dlr_search_consensus` (L2 retrieval), `dlr_search_sop` (L3 retrieval; tuned
   tier returns the exact per-question section plus `base`), `get_pe_mapping`,
   `get_pas_relation`, `get_le_attrs`, `get_full_data_info`. `execute_sql` is
   disabled.
2. **`dab-tools`** — WSL Python MCP server: `query_db` (read-only SQL on
   SQLite/DuckDB/PostgreSQL, JSON find on MongoDB; single SELECT/WITH, explicit
   columns, no schema introspection, no writes, no table functions, only L1
   modeled tables), `execute_python` (pandas/pyarrow/scikit-learn/scipy in an
   isolated Docker container, `--network none`, AST guard banning database
   drivers/subprocess/network modules, `__RESULT__:` JSON contract),
   `return_answer` (the only submission channel). `list_db` is disabled.

Each trial is a new headless session. Data plane reads the sanctioned stores
only: SQLite/DuckDB files read-only; PostgreSQL and MongoDB loaded from the
sanctioned SQL/dumps. No web access; the Python sandbox has no network.

## Knowledge layer supplied to the agent

Included in `knowledge_l1_l2_sop_base_sop/` (identical to the base submission's
`knowledge_l1_l2_sop_base/` plus `sop.md`):

- **L1** (`L1/*.yaml`, 12 files): DLR modeling per dataset — logical/physical
  entities, ARCS anchors (A/R/S), public attribute views with observed format
  profiles, PAS relations. Schema-level and sanctioned hint-level facts only.
- **L2** (`L2/*.jsonl`, 12 files, 45 entries): Domain Consensus (`kid`,
  `knowledge`, `source_qids`) — terminology, storage/format facts, join facts,
  domain conventions.
- **L3-base** (`sop_base.md`): one generic, class-level rulebook (no dataset
  names, query text, values or thresholds).
- **L3 tuned** (`sop.md`, SHA256 `14cb9caceb68117aac8dde551398124e653003b13ac75be0e3181d5310d9e23c`):
  54 per-question methodology notes (question restatement/reading rules,
  data-location facts, pipelines, common pitfalls, output contracts). Section
  list and per-section hashes are in `dlr_tsm_deepseek_v41_flash_tuned_notes.md`.
  Format-only edit disclosure: headings were normalized before the runs
  (crmarenapro heading indentation removed; 13 crmarenapro headings rewritten to
  the whitespace-normalized verbatim `query.json` question text); section
  bodies were not edited.
- **Agent prompt** (`AGENTS.md`): generic operating contract, verbatim copy in
  each trace's `instructions.md`.

## Runtime notes

- Runs: 5 full passes over all 54 queries at concurrency 3 (r1–r5 -> run 0–4);
  30-minute per-trial timeout.
- Trial set r3 was stopped after 38 completed trials to add `scikit-learn` /
  `scipy` to the sandbox image; those 38 completed trials were kept and the
  remaining 16 trials (including agnews:3) were run with the updated image. No
  answer-quality retries, selection or best-of-five were used; all 270 trials in
  the answer JSON are the single submitted trial per (dataset, query, run).
- Local scoring uses each query's upstream `validate.py` verbatim.

## Integrity

- Answers are derived only from the sanctioned stores via the tools above.
- No agent read `ground_truth.csv` / `ground_truth.txt` / `validate.py`, prior
  submissions, benchmark answer artifacts or the external web; no offline gold
  data is included in the prompt or knowledge layer.
- Trace archive per run: `transcript.ndjson` (full dsh event stream),
  `tool_calls.jsonl`, `answer.txt`, `manifest.json`, `run_config.json`,
  `instructions.md`, `mcp_state.json`, `mcp_server.log`, `stderr.log`. It
  contains **no** grader result / `is_valid` fields, no validator output and no
  ground-truth files (`score.json` / `score.log` are intentionally excluded).
- Every `answer` in the submission JSON is the exact text submitted through
  `return_answer` (and matches `transcript.ndjson` / `answer.txt`).

## Submitted files

- `dlr_tsm_deepseek_v41_flash_tuned.json` — 270 answer records
  (`dataset`, `query`, `run`, `answer`)
- `dlr_tsm_deepseek_v41_flash_tuned_traces.tar.gz` — 270 run directories under
  `traces/<DATASET>/query<q>/run<0-4>/`
- `knowledge_l1_l2_sop_base_sop/` — L1 (`L1/*.yaml`), L2 (`L2/*.jsonl`),
  `sop_base.md`, `sop.md`, `AGENTS.md`, `README.md`
- `dlr_tsm_deepseek_v41_flash_tuned_agent_description.md` — this file
- `dlr_tsm_deepseek_v41_flash_tuned_notes.md` — every L3 note / section list
- `dlr_tsm_deepseek_v41_flash_tuned_SHA256SUMS.txt` — checksums of the above
