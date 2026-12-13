# Datus Agent + OSI Semantic Models (GPT-6.2-Astra, xhigh) — Tuned

## Summary

- **Agent:** Datus Agent (`dab_analyst`, `ConfigurableAgenticNode`) + Native Datus OSI Semantic Models (`dosi-engine 0.2.2`)
- **Team:** Datus AI
- **Backbone Model:** `gpt-6.2-astra` (`reasoning_effort=xhigh`)
- **Tuned Prompt:** **Yes** — strictly **dataset-level** OSI Semantic Models (28 validated YAML files across the 12 datasets) and whole-dataset domain semantics. **Zero per-query rules, zero per-query notes, zero query-specific entities, and zero custom benchmark tools.**
- **Hints:** **Yes** — official `db_description.txt` and `db_description_withhint.txt` are provided to every trial.
- **Coverage:** 12 datasets, 54 queries, 5 runs per query (**270/270 trials**, 0 execution errors, 0 empty answers, 0 answer leaks).
- **Official Dataset-Macro Pass@1:** **0.9200 (92.00%)** (pooled raw accuracy: **248/270 = 91.85%**).
- **Runtime:** Total wall-clock time `52m13s` (4 concurrent workers), mean `44.84s`/trial, `14.34M` total tokens.

## Results by Dataset

| Dataset | Passed / Trials | Accuracy |
| --- | ---: | ---: |
| `bookreview` | 15 / 15 | 100.0% |
| `deps_dev_v1` | 10 / 10 | 100.0% |
| `googlelocal` | 20 / 20 | 100.0% |
| `music_brainz_20k` | 15 / 15 | 100.0% |
| `patents` | 15 / 15 | 100.0% |
| `stockindex` | 15 / 15 | 100.0% |
| `stockmarket` | 25 / 25 | 100.0% |
| `yelp` | 35 / 35 | 100.0% |
| `crmarenapro` | 60 / 65 | 92.3% |
| `pancancer_atlas` | 13 / 15 | 86.7% |
| `github_repos` | 15 / 20 | 75.0% |
| `agnews` | 10 / 20 | 50.0% |
| **Dataset-Macro Pass@1** | **248 / 270 (raw)** | **0.9200 (92.00%)** |

## Agent Architecture & Tools

Every trial runs Datus `ConfigurableAgenticNode` (`dab_analyst`, `max_turns=200`, `timeout=1800s`) with the exact same **8 generic tools** used in our General Purpose submission (no task-specific helper tools):

1. `db_tools.list_databases`
2. `db_tools.list_tables`
3. `db_tools.describe_table`
4. `db_tools.execute_sql` (read-only SQLite, DuckDB, PostgreSQL, and MongoSQL with Canonical Extended JSON projection for nested BSON `object`/`array` columns)
5. `db_tools.export_query`
6. `filesystem_tools.read_file`
7. `filesystem_tools.write_file`
8. `bash_tools.bash` (`strict` Seatbelt sandbox, `deny_network=True`, standard Python 3.12 with `pandas`, `numpy`, `pyarrow`, `scikit-learn`, `scipy`)

## Verbatim System Prompt (`instructions`)

Identical across all 270 trials (same generic 4-sentence reporting discipline as our General Purpose submission):

```text
Answer what the request asks concisely and directly. For multiple records, list each record on its own plain-text line with comma-separated fields and no header or markdown table. Copy names, identifiers, codes, and field values verbatim from query results without abbreviating, reformatting, or paraphrasing them; preserve necessary precision, and place each requested entity and its values side by side. Do not add filler, but if a material data-coverage or scope choice changes the result, add one brief final note stating the alternative result.
```

## Dataset-Level Datus OSI Semantic Models (Strictly Whole-Dataset, Zero Per-Query Rules)

For each of the 12 datasets, we offline-generated one native OSI `0.2.0.dev0` Semantic Model YAML per authorized datasource (**28 YAML files total**, all validated by `dosi-engine 0.2.2` and included verbatim in `semantic_models/` inside the evidence archive):

1. **Automated Schema, Data-Quality & Cross-Source Profiling** (connecting solely to sanctioned read-only stores, with no access to `query.json` or `evaluator/`):
   - Cold-start table discovery and complete low-cardinality enum collection (up to 32 distinct values),
   - Format & data-quality signals: leading/trailing whitespace, mixed leading punctuation prefixes (e.g., `#`), null-like placeholder tokens (e.g., `[Not Applicable]`), and top-level JSON keys for stringified JSON fields,
   - Cross-datasource key overlap profiling (`observed_cross_datasource_relationships`) comparing exact vs normalized (`ltrim(trim(col), '#')`) overlaps across authorized stores (e.g., 14 cross-store edges discovered across `crmarenapro`'s 6 databases).
2. **Whole-Dataset Domain Semantics** (added only at dataset/table/field/metric level for 4 multi-source datasets, verified by automated tests to contain zero query IDs, zero query-specific entities, and zero per-query rules):
   - **`crmarenapro`**: 6-store Salesforce CRM entity map, universal ID normalization (`ltrim(trim(col), '#')`), table descriptions for `Quote`, `QuoteLineItem`, `PricebookEntry`, `ProductCategory`, `ProductCategoryProduct`, `knowledge__kav` (evaluating all applicable policy articles quantitatively), `Case`, `casehistory__c`, `User`, plus standard OSI `metrics` (`total_quote_line_value`, `total_cases`).
   - **`pancancer_atlas`**: TCGA PanCancer Atlas clinical/molecular barcode linkage (`bcr_patient_barcode`), bracketed missing-value tokens, and the objective granularity hierarchy between fine-grained WHO/ICD-O-3 standard morphology codes (`icd_o_3_histology`) and coarse-grained group names (`histological_type`).
   - **`github_repos`**: Table-role overview distinguishing full repository metadata tables (`files`, `commits`, `languages`, `licenses`) from sampled content tables (`sample_files`, `sample_contents`).
   - **`agnews`**: Standard 4-topic AG News definitions (World, Sports, Business, Science/Technology) and general large-scale unlabeled text classification guidance (seed labels from definitions + lightweight local TF-IDF classifier via `scikit-learn` validated on a sample).
3. **Runtime Delivery**: Each dataset's validated OSI YAML bundle has one fixed `semantic_models_sha256` across all queries and runs of that dataset; authorized YAML files are staged read-only in the trial workspace (`subject/semantic_models/...`) and a bounded 12,000-char summary is injected alongside the query-independent `data_profile`.

## Isolation & Leakage Controls

- Fresh isolated workspace and agent home per trial; `bash_tools.bash` runs under `strict` Seatbelt sandboxing with `deny_network=True`.
- Full audit of all 270 `trace.jsonl` files confirms: 0 missing traces, 0 empty answers, 0 execution errors, 0 off-limits file reads, 0 network calls, and `answer_leak_passes = 0`.

## Submission Files

- `leaderboard_submissions/datus_gpt6_2_astra_tuned.json`: 270 run answers matching official validators (`0.9200`).
- `leaderboard_submissions/datus_gpt6_2_astra_tuned.md`: this agent description.
- `leaderboard_submissions/datus_gpt6_2_astra_tuned_evidence.tar.gz`: all 270 trial traces (`trace.jsonl`), answers (`answer.txt`), metadata (`result.json`, `chat-prompt.md`), query-independent `profiles/`, **all 28 validated OSI Semantic Model YAMLs (`semantic_models/`)**, and batch summary CSVs.
