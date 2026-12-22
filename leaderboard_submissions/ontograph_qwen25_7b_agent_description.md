# OnToGraPh catalog evaluation on DataAgentBench

Both entries use Qwen2.5-7B-Instruct Q4_K_M under local llama.cpp. One agent has access to a versioned OnToGraPh catalog derived from the same sanctioned dataset descriptions provided to both agents. The catalog retrieves documentation excerpts, and no benchmark-specific answer rules are embedded in the harness.

- Benchmark commit `bf0751f801daf90ccf8bcc2b7910313a5e66e4f6`
- OnToGraPh commit `5f668c46f4aee0d19cc0cf2c2194097fcdba8aba`
- Exact weight reference `ollama:qwen2.5:7b@sha256:2bada8a7450677000f678be90653b85d364de7db25eb5ea54136ada5f3933730`
- Dataset hints used: No
- Query-specific prompt tuning: No
- Coverage: 54 questions and 5 repetitions per arm
- Sampling temperature: 0.1. Seeds are matched across the two arms.
- Action budget: 8 tool turns and a separate final-answer turn.
- Data access: read-only sanctioned stores and local analysis over the rows retrieved during the current trial.
- Scoring: DataAgentBench validators applied offline after inference. Pass@1 is macro-averaged over datasets.

| Agent configuration | Trials | Final answers | Validator passes | Macro Pass@1 |
| --- | ---: | ---: | ---: | ---: |
| baseline | 270 | 137 | 6 | 3.33% |
| catalog | 270 | 96 | 1 | 0.56% |

Across matched trials, 0 baseline failures passed in the catalog arm and 5 baseline passes failed in the catalog arm.

Every catalog-arm trial received an initial catalog projection. The agent issued 0 additional catalog tool calls.

Each answers JSON file has a corresponding trace archive. The comparison JSON records the frozen configuration, source hashes and local validator summary.

The local HTTP client timeout increased from 95 to 600 seconds after 243 completed episodes. The recovery record verifies that the request parameters and agent logic stayed the same.
