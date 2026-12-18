# FinDA

[Answers](../finda_deepseek_flash.json) · [Execution traces](traces.tar.gz) · [System prompts](system_prompt.txt)

FinDA queries SQL databases (SQLite, DuckDB, PostgreSQL) and MongoDB collections, retrieves sanctioned documentation and in-database knowledge (`query_knowledge`), and passes saved results to an isolated Python Docker sandbox (`python-data:3.12`) for cross-database analysis.

## DataAgentBench results

| Metric | Local result |
|---|---:|
| Macro Pass@1 across 12 datasets | **75.30%** |
| Trials passed (54 questions × 5 runs) | 209/270 (77.41%) |
| Mean tokens per trial | 166,187 |
| Input cache hit rate | 94.44% |
| Mean uncached input + output / trial | 19,116 (8,660 + 10,456) |
| Mean LLM calls per trial | 11.13 |
| Mean time per trial | 74.82 s |

**Configuration.** FinDA used a single lightweight model, DeepSeek-V4.1-Flash-1214 (`deepseek-flash`), with thinking enabled and `reasoning_effort` set to `high` (run date: `2026-12-17`). Its prefix-stable append-only multi-turn loop preserves prompt prefixes across tool calls, achieving a 94.44% input cache hit rate across all 270 trials. Official dataset hints (`db_description_withhint.txt`) were enabled where available. **Tuned prompt: No** — all 270 trials shared a single general-purpose decision prompt (`3004` calls) and a generic fallback prompt on limit stops (`2` calls), with no dataset-specific or query-specific rules or conventions. Full prompts are in [system_prompt.txt](system_prompt.txt) and tool schemas are in `tool_schemas.json` inside [traces.tar.gz](traces.tar.gz).

| Dataset | Queries | Trials | Passed | Official Pass@1 |
|---|---:|---:|---:|---:|
| `DEPS_DEV_V1` | 2 | 10 | 5/10 | 50.00% |
| `GITHUB_REPOS` | 4 | 20 | 12/20 | 60.00% |
| `PANCANCER_ATLAS` | 3 | 15 | 10/15 | 66.67% |
| `PATENTS` | 3 | 15 | 10/15 | 66.67% |
| `agnews` | 4 | 20 | 10/20 | 50.00% |
| `bookreview` | 3 | 15 | 15/15 | 100.00% |
| `crmarenapro` | 13 | 65 | 51/65 | 78.46% |
| `googlelocal` | 4 | 20 | 12/20 | 60.00% |
| `music_brainz_20k` | 3 | 15 | 14/15 | 93.33% |
| `stockindex` | 3 | 15 | 14/15 | 93.33% |
| `stockmarket` | 5 | 25 | 22/25 | 88.00% |
| `yelp` | 7 | 35 | 34/35 | 97.14% |

**Verification.** Each trial is stored at `query_{dataset}/query{query}/logs/data_agent/run_{run}/` inside [traces.tar.gz](traces.tar.gz) alongside `tool_schemas.json` at the archive root, with local host paths redacted to `<PROJECT_ROOT>` and all submitted answers preserved.
