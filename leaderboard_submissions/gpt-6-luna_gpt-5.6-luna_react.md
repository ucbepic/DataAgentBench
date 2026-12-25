# [Leaderboard] gpt-6-luna/gpt-5.6-luna react: 58.0% pass@1

- **Agent name:** gpt-6-luna/gpt-5.6-luna react
- **Team:** Microcosm
- **Backbone LLM:** gpt-6-luna (main loop), gpt-5.6-luna (adversarial reviewer)
- **Dataset hints:** No (`use_hints=false`; only the task's own `db_description` file is given, as in the stock scaffold)
- **Tuned prompt:** No. The main-loop prompt is the stock `DataAgent` prompt; nothing is tuned per dataset or per query
- **Coverage:** 54 queries x 5 runs = 270 trials, all completed (every trial ended with `return_answer`)
- **Pass@1:** 58.0% (mean over the 12 datasets of each dataset's average per-query pass rate). Per trial: 169 of 270 valid = 62.6%. Local estimate with the official validators.
- **Max iterations:** 100 for the main loop, 20 steps for the reviewer, at most 2 restarts

## Architecture

The stock `common_scaffold` `DataAgent` (tools `list_db`, `query_db`, `execute_python`, `return_answer`) is
wrapped in a ReAct loop with a review stage, and extended with three deterministic helpers. Nothing in
`common_scaffold/` is modified.

1. **Main loop (gpt-6-luna, Responses API).** Solves the question with the stock tools and calls `return_answer`.
2. **Adversarial reviewer (gpt-5.6-luna).** Receives the original question, the answer and a digest of the
   work. It has the same read-only database tools and up to 20 steps to find concrete, demonstrable evidence
   that the answer is wrong (requirements, source choice, join grain, uniqueness, value formats, boundaries,
   aggregation, grounding, output form). It ends with a verdict `ok` or `compromised` (claim + evidence).
   A verdict without evidence is downgraded to `ok`.
3. **Restart.** On `compromised`, the whole cycle restarts with a fresh conversation; only the reviewer's
   findings (not the previous answer) are carried over. At most 2 restarts; the last answer is returned as is.

Deterministic helpers (no LLM, computed from the task's own databases at run time, no dataset- or
query-specific knowledge); the same helpers are available to the reviewer:

- **`sql_hints`**: when a SQL query fails, the error is extended with a schema check: unknown tables and
  columns with the closest real names, tables that live in another database of the task, and PostgreSQL
  mixed-case identifiers that need double quotes.
- **`verify_join`**: a tool that probes a candidate join between two key columns (same or different
  databases, SQL or MongoDB): match rate, fan-out on each side, and the key normalisation under which keys match.
- **`profile`**: a data profile of the SQL databases appended to the first user message: row counts,
  low-cardinality values, numeric/date ranges, JSON-like text columns, code-versus-name columns and
  checked candidate join keys. Recomputed in every run, nothing is cached between runs.

Other settings: every database query is cancelled after 180 s (the agent gets an error and continues);
`execute_python` output that lacks the `__RESULT__` marker is returned as plain text instead of failing.
Tokens are rate-limited on the client side to the deployment quota.

The three helpers are derived from the Cartographer and `verify_join` / `check_sql` components of
[LabRat](https://github.com/esagduyu/labrat) (AGPL-3.0, Ege Sagduyu), reimplemented to work on this
benchmark's SQLite/DuckDB/PostgreSQL/MongoDB clients.

## Results

| Dataset | Queries | Pass@1 | Valid trials |
|---|---:|---:|---:|
| DEPS_DEV_V1 | 2 | 0.0% | 0/10 |
| GITHUB_REPOS | 4 | 60.0% | 12/20 |
| PANCANCER_ATLAS | 3 | 66.7% | 10/15 |
| PATENTS | 3 | 20.0% | 3/15 |
| agnews | 4 | 30.0% | 6/20 |
| bookreview | 3 | 100.0% | 15/15 |
| crmarenapro | 13 | 76.9% | 50/65 |
| googlelocal | 4 | 80.0% | 16/20 |
| music_brainz_20k | 3 | 46.7% | 7/15 |
| stockindex | 3 | 100.0% | 15/15 |
| stockmarket | 5 | 56.0% | 14/25 |
| yelp | 7 | 60.0% | 21/35 |
| **Mean over datasets (Pass@1)** | 54 | **58.0%** | |
| Mean over all trials | 54 | 62.6% | 169/270 |

## Notes

- No ground truth, `validate.py`, `queries.json`, other agents' results or network resources are read by the
  agent. Trace matches for `git clone` / `raw.githubusercontent` / `kaggle` appear only in `GITHUB_REPOS/q1`
  and come from README text stored in the database itself.
- Traces for each trial (`llm_calls.jsonl`, `llm_calls_validator.jsonl`, `tool_calls.jsonl`, `final_agent.json`,
  `execute_python_artifacts.jsonl`) are in `traces/<dataset>/q<id>/run<k>/` inside `gpt-6-luna_gpt-5.6-luna_react_traces.tar.xz`.
- Single worker, sequential runs; mean 22 LLM calls and 144 s per trial.
- During the run one trial (`PATENTS/q3`, run 0) exceeded 8 hours on a single SQLite query; the process was
  stopped, the 180 s query timeout was added, and the run was resumed with the same output directory (finished
  trials were kept). Trial `PATENTS/q3` run 0 was then re-run from scratch.
