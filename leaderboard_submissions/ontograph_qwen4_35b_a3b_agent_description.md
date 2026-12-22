# OnToGraPh paired catalog evaluation on DataAgentBench

This submission reports a new matched run with local Qwen4-35B-A3B (Q4_K_M). Both configurations cover all 54 questions across 12 datasets, with five runs per question and 270 trials per configuration. Each answers JSON has a corresponding trace archive with 270 JSONL traces.

| Configuration | Passed trials | Macro Pass@1 |
| --- | ---: | ---: |
| Qwen4 without catalog | 79/270 | 24.39% |
| Qwen4 with OnToGraPh catalog | 83/270 | 27.12% |

The catalog arm scored **2.73 percentage points higher** under the pinned DAB validators. Of the 270 matched pairs, 17 passed only with the catalog, 13 passed only in the baseline, 66 passed in both, and 174 failed in both. Each arm produced a final answer in all 270 trials.

## Configuration

- Both arms used the same local Qwen4-35B-A3B Q4_K_M model, matched seeds, temperature 0.1, and up to 12 tool turns followed by a reserved final-answer turn if needed. The inference server used llama.cpp with a reasoning budget of 160 tokens per call. The same SQL, schema inspection, and local computation tools were available in both arms. DuckDB statements had a 25-second wall limit in both arms.
- The first metadata action inspects the chosen database schema in both arms. In the catalog arm the model also generates a search phrase and the action returns up to four entries from a versioned OnToGraPh catalog built from the same sanctioned dataset descriptions. The audit verified all **270 model-issued catalog lookups**, the returned versions and definitions, and their inclusion in the next model request. The baseline uses schema inspection without the catalog.
- Dataset hint files were disabled. The prompts and tools were generic across questions. The catalog indexed verbatim documentation from the sanctioned dataset descriptions. The model saw each question, its documentation, and the sanctioned stores for that dataset. The official validators were applied offline after inference.
- Benchmark revision `bf0751f801daf90ccf8bcc2b7910313a5e66e4f6`. OnToGraPh catalog engine revision `5f668c46f4aee0d19cc0cf2c2194097fcdba8aba`. Model weights `ggml-org/Qwen4-35B-A3B-GGUF` at revision `3491e7cd686ae33d406931faf76db98fc6cb9c06`, with shard hashes in the comparison JSON.

## Files

- `ontograph_qwen4_35b_a3b_baseline.json` and `ontograph_qwen4_35b_a3b_catalog.json` contain the submitted answers. The corresponding `_traces.tar.gz` archives contain all **540 traces**. Every submitted answer was checked against its trace.
- `ontograph_qwen4_35b_a3b_comparison.json` records the frozen configuration and paired validator summary. `ontograph_qwen4_35b_a3b_lookup_audit.json` records coverage, query evidence, and catalog delivery.

The [Qwen2.5 7B run](https://github.com/ucbepic/DataAgentBench/pull/182) remains a separate experiment with a different model and catalog interface.
