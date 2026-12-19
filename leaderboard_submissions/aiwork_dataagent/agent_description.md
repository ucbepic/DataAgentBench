# AiWork.DataAgent on DataAgentBench

- **Agent name** — AiWork.DataAgent, `v2.8.9rc708`
- **Backbone LLM** — `gpt-6.3-astra` with high reasoning effort
- **Hints** — Yes. Each trial received the official dataset hints.
- **Tuned prompt** — No
- **Coverage** — 12 datasets, 54 queries, 5 runs per query, 270 trials
- **Stratified Pass@1** — **0.91014957 (91.0150%)**

### Architecture

AiWork.DataAgent extends the open-source [QwenPaw-Data](https://github.com/agentscope-ai/QwenPaw-Data) framework. QwenPaw-Data supplies the agent runtime and tool interfaces. AiWork connects planning, execution and review through a record that belongs to one trial. It keeps the solver’s interpretation, the observations that support it and the final answer distinct. The same model serves as solver and reviewer, with a different context for each review.

#### 1. Semantic modeling and source binding

A question can refer to an entity that appears in many records. The planner makes that distinction explicit in a structured **analysis contract**. It records the entity, the eligible population, what one observation represents, the requested measure and the output requirements. The runtime checks quoted definitions against the supplied text and records their locations.

The planner also names candidate attributes. A character-trigram index searches the live schema and returns matching database, table and field locations. This gives the solver a set of hypotheses to check. The contract carries the chosen interpretation into the final review, where the reviewer can compare it with the original wording.

#### 2. Relational reasoning and evidence provenance

The solver tests those hypotheses against records in the assigned databases. For example, a one-to-many join can give more weight to entities with more related records. If the question asks for an average per entity, the solver can compare row counts with distinct entity counts before and after the join. The contract tells the reviewer which unit the calculation should preserve.

`QueryDBTool` saves complete results in the trial workspace. `ExecTool` runs the solver’s Python code and records hashes of the script and output. The solver can retain observations for review, stage computed text, or assemble text from exact source cells. For cell references, the runtime records which file, row and field supplied each referenced span of text. This lets a reviewer trace a reported value back to its source.

#### 3. Two-stage review and decision authority

The two reviews have different information boundaries. **Source review** receives the request and live schema names before execution. It identifies competing interpretations without seeing the solver’s plan. **Submission review** receives the original specification, schema, source assessment, plan contract, selected observations and first eligible draft. It checks whether the observations justify the interpretation as well as the calculation.

An objection returns control to the solver. The solver evaluates the original and proposed conclusions against the same evidence, then keeps or revises the answer. The reviewer cannot edit the answer. The runtime checks any staged text for exact agreement before delivery and records the first successful submission.

See the [review prompts and message construction](review_prompts.md) and the [tool protocol and function definitions](tool_protocol.md) for the full instructions, parameter schemas and trace checks.

### Results

Each dataset contributes one twelfth of the stratified score. Seven datasets passed every trial. Of the 33 failed trials, 26 came from `crmarenapro` and `agnews`.

| Dataset | Queries | Passing trials | Dataset Pass@1 |
|---|---:|---:|---:|
| `bookreview` | 3 | 15/15 | 1.0000 |
| `DEPS_DEV_V1` | 2 | 10/10 | 1.0000 |
| `music_brainz_20k` | 3 | 15/15 | 1.0000 |
| `PANCANCER_ATLAS` | 3 | 15/15 | 1.0000 |
| `PATENTS` | 3 | 15/15 | 1.0000 |
| `stockmarket` | 5 | 25/25 | 1.0000 |
| `yelp` | 7 | 35/35 | 1.0000 |
| `googlelocal` | 4 | 19/20 | 0.9500 |
| `stockindex` | 3 | 14/15 | 0.9333 |
| `GITHUB_REPOS` | 4 | 15/20 | 0.7500 |
| `crmarenapro` | 13 | 48/65 | 0.7385 |
| `agnews` | 4 | 11/20 | 0.5500 |

### Notes

- The AiWork CLI coordinated five rounds with five concurrent trials and `store=false`. Each trial used a fresh workspace and conversation. The solver and both reviewers used the same [system prompt](system_prompt.txt) throughout. Its SHA-256 digest matches the `system_sha256` field in all 270 traces.
- The submitted results were evaluated using the official DataAgentBench validators.
