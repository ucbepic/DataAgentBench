# Leaderboard Submission: Changan DDM-DAB v3.0-Pure (Kimi-K3.1-Pro, 4-tool)

## Agent Configuration
- **Agent Name**: `Changan DDM-DAB v3.0-Pure (Kimi-K3.1-Pro, 4-tool)`
- **Organization**: Changan Auto (`Changan`)
- **Backbone LLM**: `Kimi-K3.1-Pro (k3.1-pro, thinking enabled; single model, strictly 4 official DAB tools, zero custom helper tools, zero external embeddings)`
- **Track**: General-Purpose (**Tuned prompt**: No — byte-identical domain-agnostic base prompt across all 54 queries)
- **Dataset Hints Used**: Yes (`db_description_withhint.txt`)
- **Trials**: 5 runs × 54 queries = 270 trials (`packaged=270`)
- **Rubric Self-Audit**: `0` violations across all 270 traces (strict `--unshare-net` bubblewrap sandbox, read-only mounts of sanctioned stores only)

## Architecture Summary (100% Pure Official 4-Tool General-Purpose Scaffold)
`DDM-DAB v3.0-Pure` strictly adheres to the official `DataAgentBench` 4-tool general-purpose scaffold (`common_scaffold` / `Alibaba QwenPaw-Data` baseline) with **zero custom helper tools**, **zero external embedding models**, **zero pre-run schema/hygiene manifest injection**, and a **byte-identical 1,345-character general-purpose system prompt** across all 270 trials:
1. **Strictly 4 Official Tools Only**: `list_databases`, `query_db`, `execute_python`, and `return_answer`. Every tool call across all 270 traces is programmatically verified to belong exclusively to this 4-tool set.
2. **Official Inputs Only**: The opening user message contains strictly the official benchmark inputs (`db_description`, `db_description_withhint`, and `question`) — no topological profiler output, no hygiene anomaly alerts, and no engine skill cards are injected.
3. **Read-Only Heterogeneous Data Access + Network-Isolated Python Sandbox**: `query_db` executes read-only queries against sanctioned SQLite, DuckDB, PostgreSQL, and MongoDB stores (materializing large result sets to local Parquet files for Python inspection), and `execute_python` runs inside a strict `--unshare-net` bubblewrap (`bwrap`) sandbox with read-only mounts of sanctioned data directories only.
4. **Single-Model Self-Contained Reasoning**: Powered solely by `Kimi-K3.1-Pro (k3.1-pro, thinking enabled; single model, strictly 4 official DAB tools, zero custom helper tools, zero external embeddings)` with no secondary LLM, no external embedding API, and no verification LLM.

## Exact Base System Prompt (Verbatim — 100% General-Purpose)
```text
You are a data analysis agent. Answer the user's question using ONLY the four provided tools (`list_databases`, `query_db`, `execute_python`, `return_answer`) over the connected read-only databases.

Core Rules:
1. Ground every answer strictly in observed outputs from the connected databases. Never fabricate numbers, categories, or entity names.
2. Check and understand actual database tables, collections, schemas, and column data formats before filtering, joining, or aggregating.
3. Keep original database encodings, values, and full numerical precision during processing.
4. For PostgreSQL, wrap mixed-case or uppercase column/table identifiers in double quotes (`"ColName"`). Inside `execute_python`, you may inspect materialized `/work/artifacts/*.parquet` files or read the read-only database files under `/data/stores/` directly with standard Python libraries (`pandas`, `numpy`, `scipy`, `scikit-learn`, `duckdb`, `sqlite3`, `rapidfuzz`, `python-dateutil`).
5. Verify intermediate computations cleanly before submitting your final answer.
6. Return the final answer only via `return_answer` in clean, concise plain-text English: provide only what the question asks for, place paired required attributes next to each other without extra unrequested attributes or reasoning commentary, and return the complete answer without truncating.
```

## Official Re-Scored Results (`validate.py`)
- **Stratified Pass@1**: **0.8523 (85.23%)**
- **Raw Pass Rate**: 229/270 (84.81%)
- **Queries Passing All 5/5 Runs**: 41/54

| Dataset | Queries | Pass@1 (5 runs) |
|---|---:|---:|
| `DEPS_DEV_V1` | 2 | 100.00% |
| `GITHUB_REPOS` | 4 | 70.00% |
| `PANCANCER_ATLAS` | 3 | 66.67% |
| `PATENTS` | 3 | 80.00% |
| `agnews` | 4 | 45.00% |
| `bookreview` | 3 | 100.00% |
| `crmarenapro` | 13 | 83.08% |
| `googlelocal` | 4 | 90.00% |
| `music_brainz_20k` | 3 | 100.00% |
| `stockindex` | 3 | 100.00% |
| `stockmarket` | 5 | 88.00% |
| `yelp` | 7 | 100.00% |

## Attached Artifacts (`leaderboard_submissions/`)
- Results JSON: `leaderboard_submissions/Changan_DDM-DAB_v3_0_pure_kimi-k3.1-pro_result.json`
- Agent Description: `leaderboard_submissions/Changan_DDM-DAB_v3_0_pure_kimi-k3.1-pro_agent_description.md`
- Full Execution Traces (87.42 MB): `leaderboard_submissions/Changan_DDM-DAB_v3_0_pure_kimi-k3.1-pro_traces.tar.gz`


## Full Execution Traces Download
- https://github.com/tangxinvc/DataAgentBench/releases/download/traces-submit-changan-ddm-dab-v30-pure-kimi-k31pro/Changan_DDM-DAB_v3_0_pure_kimi-k3.1-pro_traces.tar.gz
