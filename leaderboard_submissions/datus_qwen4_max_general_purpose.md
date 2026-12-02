# Datus Agent with Qwen4-Max

Please evaluate **Datus Agent (Qwen4-Max)** for the General Purpose leaderboard. The Datus team used the official dataset hints. All 270 runs from one full evaluation are included. Local validation gives **82.07% dataset-macro Pass@1** and **222/270** passing trials. [Results JSON](datus_qwen4_max_general_purpose.json) · [Execution traces](datus_qwen4_max_general_purpose_evidence.tar.gz)

## Configuration

| Setting | Value |
| --- | --- |
| Agent / team | Datus Agent / Datus |
| Model | Alibaba Cloud DashScope, model ID `qwen4-max` |
| Requested leaderboard grouping | General Purpose |
| Dataset hints | Yes, including `db_description_withhint.txt` |
| Evaluation | 12 datasets, 54 queries, 5 independent trials per query |
| Scheduling | 5 concurrent trial workers, 1,000 seconds per trial |
| Dates | December 1–2, 2026 (UTC+8) |
| Benchmark revision | `3ce514f0a601569ab2ac3569542152423794a461` |
| Agent build | Local evaluation build based on `f12a719b5893c0df8ced7f27ede022f58fe7e55f` with uncommitted changes and Chat prompt 1.4 |
| Chat template fingerprint recorded by the runner | `d76fe714f9cc1410d53fd4e7e0f70363e09c9c1c4abd4c78c902df738cb10aa2` |

For each trial, the runner prepared a fresh workspace and Agent home, profiled the authorized data sources, and used Qwen4-Max to probe consequential source mappings. The main Chat agent received the question, official descriptions and hints, and evidence obtained during that trial. It could use read-only database and MongoDB tools, filesystem tools and network-isolated Bash. Available tools supported joining and classifying exported records. Text classification used the same Qwen4-Max model. Chat submitted text or a CSV through a structured delivery tool. The runner rendered the submitted result and invoked DAB's validator outside the agent session.

Earlier DAB runs informed development of the shared prompt, tools and runner, including guidance on join coverage, interpreting filters and reporting numeric results. The same general method was applied throughout this batch. Dataset configuration supplied the designated connections, descriptions and hints. Independent result verification and cross-model arbitration were disabled. The evidence archive contains the actual Chat prompts and the source-probe records used for this evaluation. [DAB validity rubric](https://github.com/ucbepic/DataAgentBench/blob/3ce514f0a601569ab2ac3569542152423794a461/SUBMISSION_RUBRIC.md)

## Results

The dataset-macro score before rounding is `0.820659340659`. The pooled pass rate is 82.22%. Of the 270 trials, 222 passed, 47 returned incorrect answers and one produced an empty answer. For `stockindex` query `3`, run `2`, DashScope's output content filter rejected generation during both the main turn and delivery repair. The JSON preserves its empty string, the archive includes both traces, and the trial counts as a non-pass.

One source-probe transcript ends while an SQL call is still in flight: `PATENTS` query `3`, run `2`. The probe hit its time budget. The follow-up report used seven observations from completed queries, and the final answer passed the validator. Both the interrupted probe and the report are included.

| Dataset | Passed / trials | Pass@1 |
| --- | ---: | ---: |
| bookreview | 15/15 | 100.00% |
| googlelocal | 20/20 | 100.00% |
| stockindex | 14/15 | 93.33% |
| music_brainz_20k | 13/15 | 86.67% |
| crmarenapro | 54/65 | 83.08% |
| DEPS_DEV_V1 | 9/10 | 90.00% |
| GITHUB_REPOS | 12/20 | 60.00% |
| PANCANCER_ATLAS | 10/15 | 66.67% |
| PATENTS | 11/15 | 73.33% |
| stockmarket | 24/25 | 96.00% |
| agnews | 10/20 | 50.00% |
| yelp | 30/35 | 85.71% |

Each answer is keyed by the official dataset name, query string and run string (`0`–`4`). The evidence archive's `trial-index.json` maps those keys to trace directories. All 270 final trace deliveries agree with the submitted answers. The 269 nonempty answers were also reconstructed from the agent's text or CSV submissions.
