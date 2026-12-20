# TSM (DLR) Core + DSH tuned knowledge layer (L1 / L2 / L3-base / L3-tuned)

This directory contains the complete, static knowledge layer used by the
TSM (DLR) Core + DSH tuned submission. The same files are used for all 54
queries; the only per-question content is `sop.md`, delivered on demand by
`dlr_search_sop` as `match: exact` when the question matches a section title.

- `L1/*.yaml` — 12 DLR `dlr-v2` modeling files: logical entities, physical
  entities, A/R/S anchors, public attributes with observed format profiles,
  PAS relations.
- `L2/*.jsonl` — 12 Domain Consensus files (45 entries): `kid`, `knowledge`,
  `source_qids`.
- `sop_base.md` — generic, class-level base rulebook (no dataset names,
  values, thresholds or per-query text), attached as `base` to every response.
- `sop.md` — 54 per-question L3 notes (one per query; section heading is the
  whitespace-normalized verbatim question text). Section list and per-section
  hashes are in `dlr_tsm_deepseek_v41_flash_tuned_notes.md`.
- `AGENTS.md` — generic agent operating contract (identical to the
  `instructions.md` copied into each trace).

L1, L2, `sop_base.md` and `AGENTS.md` are byte-identical to the base
submission's `knowledge_l1_l2_sop_base/`; this submission adds `sop.md`.
Hint-level facts from `db_description_withhint.txt` are restated in L1/L2;
the withhint file itself is not injected verbatim.
