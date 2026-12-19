# [Leaderboard] [General Purpose] AiWork.DataAgent (GPT-6.3 Astra High) — 91.0150% stratified Pass@1 with hints

AiWork.DataAgent builds on the open-source [QwenPaw-Data](https://github.com/agentscope-ai/QwenPaw-Data) runtime. An analysis contract records what the question means. A trial workspace preserves the evidence behind the calculation. Two separate review contexts examine the proposed sources and the resulting answer. See the [architecture overview](agent_description.md#architecture).

The five evaluation rounds produced **270 answers** for **54 queries**. The mean of the 12 dataset pass rates is **91.0150%**.

### Submitted artifacts

| Artifact | Contents |
|---|---|
| [Agent description](agent_description.md) | Configuration, architecture, prompt classification and per-dataset results |
| [System prompt](system_prompt.txt) | Exact system message shared by the solver and both reviewers |
| [Review prompts](review_prompts.md) | Fixed review instructions, evidence limits and message digests |
| [Tool protocol](tool_protocol.md) | Solver function definitions, schema retrieval, profiling and delivery rules |
| [`aiwork_dataagent_submission.json`](../aiwork_dataagent_submission.json) | One record per trial with `dataset`, `query`, `run` and `answer` |
| [`trace.tar.xz`](../../trace.tar.xz) | One complete archive containing `traces.jsonl` with 270 records |
