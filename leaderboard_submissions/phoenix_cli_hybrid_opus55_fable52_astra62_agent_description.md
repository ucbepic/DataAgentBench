# Phoenix-CLI Hybrid (Claude Opus 5.5 + Claude Fable 5.2 + GPT-6.2 Astra)

## Agent Summary

- **Agent name:** Phoenix-CLI Hybrid
- **Backbone models and CLI versions:**
  - Constituent solver 1: `claude-opus-5-5` (Claude Code CLI `2.1.283`, identical to PR #114)
  - Constituent solver 2: `claude-fable-5-2` (`--effort high`, Claude Code CLI `2.1.333`)
  - Constituent solver 3: `gpt-6.2-astra` (`model_reasoning_effort=high`, Codex CLI `0.169.0`)
  - Local format-equivalence triage helper: `gemma4:e2b` via local loopback Ollama (`http://127.0.0.1:11434`, non-cloud)
  - Data-Door Forensic Reconciler: `claude-opus-5-5` (`--effort xhigh`, Claude Code CLI `2.1.333`)
- **Dataset hints used:** Yes (`db_description_withhint.txt`)
- **Prompt group:** General-purpose (untuned). Zero per-dataset or per-query tuning notes, zero benchmark-specific rules, and zero modifications to any benchmark data or validator.
- **Trials:** 5 runs per query across all 54 queries and 12 scored datasets (`270` trials total, `0` empty answers).
- **Self-scored results (validators at upstream `d52289c3`, combined SHA-256 `610418e4e1f9a160fef16348f8522a9299529ed0064af4dfdb679a91a48383bc`):**
  - **Stratified Pass@1:** `0.8815` (`88.15%`, `+1.94pp` over PR #114 `0.8621`)
  - **Micro Pass@1:** `0.8778` (`237/270`)
  - **Stratified Pass^3:** `0.8665`
  - **Stratified Pass^5:** `0.8632`

## Architecture (General-Purpose Cross-Provider Data-Door Forensic Reconciliation)

1. **Three independent constituent runs per trial:** For each `(dataset, query, run_k)` slot, three isolated solvers (`claude-opus-5-5`, `claude-fable-5-2`, and `gpt-6.2-astra`) solve the question independently from scratch against the sanctioned read-only stores via the `dab_db` helper, without seeing one another's work.
2. **Deterministic consensus and local format-only triage:**
   - If all three valid solvers agree exactly or up to deterministic scalar numeric normalization (for example, `1,262` vs `1262`), the trial resolves immediately with no reconciler call (`59/270` trials: `unanimous_exact`).
   - Otherwise, a local loopback Ollama model (`gemma4:e2b` at `http://127.0.0.1:11434`) classifies the disagreement (`format_only`, `data_or_code_error`, `reading_fork`, or `mixed`). A shortcut (`ollama_verified_format_consensus`) is permitted only when Ollama returns `substantively_equivalent=true` with `divergence_type="format_only"` AND deterministic numeric-token extraction confirms identical numbers across all valid solvers (`39/270` trials). Every triage call is logged in `ollama_audit.json`.
3. **Data-Door Forensic Reconciler (`172/270` trials):** When solvers diverge substantively, an isolated `claude-opus-5-5` (`xhigh`) reconciler receives the question, database description with hints, each analyst's final report and stated assumptions, compact `dab_db` / shell command excerpts from their traces, and the local Ollama disagreement brief. The reconciler has live read-only access to the exact same sanctioned databases through `dab_db` to verify disputed data, join, filter, truncation, or arithmetic claims directly rather than guessing from prose, and outputs a single verified `FINAL ANSWER:` line (with explicit anti-shotgunning instructions never to list rejected alternatives).

## Frozen Uniform System Prompts (Verified per Stage)

Every run within each stage used one identical general-purpose system prompt recorded in `isolation.json`:

| Stage | Uniform `system_prompt_sha256` | Runs | General-Purpose Knobs |
|---|---|---:|---|
| Solver 1 (`opus55`, PR #114) | `b03507acbcf50173e1c17f9820b965236dcce0ee594b58b0277ce5d87c2c6e53` | `270/270` | baseline PR #114 prompt |
| Solver 2 (`fable52`) | `aec4096be59ca3545c8d81cde07e1d3eca3d718ed43b1e1a2eb0864f816b45bb` | `270/270` | `overflow_files`, `stated_costs`, `assumption_notes` |
| Solver 3 (`astra62`) | `b03507acbcf50173e1c17f9820b965236dcce0ee594b58b0277ce5d87c2c6e53` | `270/270` | baseline PR #114 prompt |
| Reconciler (`opus55` `xhigh`) | `200814c09f6e24373ff7f536259f1ffa5626d6bd86a6780f1850cd156b68cad4` | `172/172` | `overflow_files`, `stated_costs`, `answer_completeness` |

All harness knobs (`--overflow-files` head+tail preview past 200 rows saving full TSV to `results/qNNN.tsv`, `--stated-costs` budget note, `--assumption-notes` 1-line `ASSUMPTIONS:` above `FINAL ANSWER:`, and `--answer-completeness` 1-sentence completeness/precision/unit-equivalent rule forbidding rejected alternatives) were designed and evaluated on the 5 unscored development datasets (`civic_unstructured`, `cve`, `imdb`, `krama`, `usaspending`) before running the scored pass.

## Per-Dataset Results

| Dataset | Pass | Rate |
|---|---:|---:|
| `DEPS_DEV_V1` | `10/10` | `1.0000` |
| `GITHUB_REPOS` | `15/20` | `0.7500` |
| `PANCANCER_ATLAS` | `10/15` | `0.6667` |
| `PATENTS` | `15/15` | `1.0000` |
| `agnews` | `6/20` | `0.3000` |
| `bookreview` | `15/15` | `1.0000` |
| `crmarenapro` | `56/65` | `0.8615` |
| `googlelocal` | `20/20` | `1.0000` |
| `music_brainz_20k` | `15/15` | `1.0000` |
| `stockindex` | `15/15` | `1.0000` |
| `stockmarket` | `25/25` | `1.0000` |
| `yelp` | `35/35` | `1.0000` |
| **Stratified Pass@1** | **`237/270`** | **`0.8815`** |

## Structural Isolation and Rubric Self-Check (`SUBMISSION_RUBRIC.md`)

- **Unix-user and filesystem isolation:** Every constituent solver and reconciler process runs as unprivileged user `dabrun` against a root-owned read-only staged tree (`/home/dabrun/run`) containing only each dataset's config, descriptions, and sanctioned stores. Validators, ground truth, the repository clone, and operator home sit under mode `700`. Every run receives a fresh scratch directory and private `/tmp` via nested `unshare`. Postgres connects as SELECT-only role `dab_ro`, DuckDB enforces `enable_external_access=False`, and MongoDB uses a recursive read-only pipeline filter.
- **Preflight and shims:** Before each run, preflight verifies `sweep_hits=0` for readable eval material as `dabrun`, planted canary detection, and refusing shims (exit 42) on `dabrun`'s `PATH` for bare `claude`, `codex`, `agy`, and `ollama`. Web tools are disabled (`--disallowedTools WebSearch WebFetch` for Claude; `web_search=disabled` for Codex).
- **Automated audit (`dab_package_hybrid.py` across all 270 trials = `982` isolated agent processes + `211` Ollama triage records):**
  - `0` blockers (`0` eval material references, `0` web/MCP tool calls, `0` unrefused nested model CLI calls, `0` invalid isolation records, `0` cloud or contaminated Ollama calls).
  - **2.1 network/download scan:** `0` hits for `curl`, `wget`, `requests`, `urllib`, `load_dataset`, `hf_hub`, `snapshot_download`, `raw.githubusercontent`, `gdown`, `kaggle`, `git clone`, or `pip install` across all `982` traces. Sixteen command lines on `agnews/query3` and `agnews/query4` matched `transformers` or `huggingface` in local package/cache availability checks (`pip list`, `import transformers`, `ls ~/.cache/huggingface`) or article keyword lists; nothing was installed or downloaded.
  - **2.2 prompt integrity:** Uniform general-purpose system prompt SHA-256 within every stage (table above).
  - **3 consistency:** `270/270` answers in `phoenix_cli_hybrid_opus55_fable52_astra62.json` match the parsed final response in the corresponding trace (`0` mismatches).

## Disclosures

1. **Built-in Claude Code subagents on `agnews`:** Across all `982` agent runs, Claude Code's built-in `Agent`/`Workflow` tool fired exclusively on `agnews/query3` and `agnews/query4` (`5` runs in `opus55` [previously disclosed in PR #114], `8` runs in `fable52`, and `3` runs in the reconciler: `agnews/query4/run_0`, `run_1`, `run_2`). All three reconciler runs that invoked subagents failed the validator (`agnews/query3` scored `0/5`, and only `agnews/query4/run_3`, which used no reconciler subagents, passed). All subagent events are preserved inside each run's `stream.jsonl` and were included in the `0`-blocker audit.
2. **Pre-registered dev-gate waiver and earlier unsubmitted single-model pass:** During development on the 5 unscored datasets, `h2_dev_hybrid_opus55_xhigh` outperformed every constituent solver (`0.8156` vs `0.8022`, `+1.34pp`, `keep_rate=1.0000`, `r_disagree_pooled=0.8857`, `0` blockers) while landing `0.0167` below our internal `0.8500` macro disagreement bar (`0.8333`); we explicitly waived that `0.0167` dev macro gap before running the scored pass. An earlier single-model `claude-fable-5-2` scored pass (`gp_fable52_tufa_v1`, `0.8428`, `0` blockers) was not submitted on its own and serves here as constituent solver 2 alongside our PR #114 `claude-opus-5-5` tree (`0.8621`) and `gpt-6.2-astra` tree (`0.7900`).

## Artifacts and Checksums

- **Results JSON (in this PR):** `leaderboard_submissions/phoenix_cli_hybrid_opus55_fable52_astra62.json` (`270` entries, SHA-256 `27b28bbbdd6a54ea78cecf09f9bdb22815e687cc4d5353c587e523ce577ce2cd`)
- **Traces, audit summary, and runner tooling (permanent GitHub Release):** https://github.com/marc-shade/DataAgentBench/releases/tag/phoenix-cli-hybrid-traces-2026-12-06
  - `traces.tar.gz` (`55.49 MB`, `3,427` files: every constituent and reconciler `stream.jsonl`, `isolation.json`, `prompt.txt`, per-trial `inputs.json`, `ollama_audit.json`, and preflight records; SHA-256 `20728e7571ef926acb53ce263a8ebf4923af0c1d3a0ebd404a742a7a336effc0`)
  - `SUMMARY.json` (SHA-256 `35c1fd111a50bb7b7b6a9a32fc6f90d83d4638722f891299d9076f825d349389`)
  - `runner_tools.tar.gz` (runner, hybrid orchestrator, local Ollama helper, packager/auditor, `dab_db.py`, dev gate, and pre-registration log; SHA-256 `2de18c3361d8fe8b889373ee707e008edc202066f14bcc25401d0195108b0f38`)
