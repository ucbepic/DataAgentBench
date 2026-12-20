# TSM (DLR) Core + DSH base knowledge layer (L1 / L2 / L3-base)

This directory contains the complete, static knowledge layer used by the
TSM (DLR) Core + DSH base submission. The same files are used for all 54 queries; there are
no per-question notes.

- `L1/*.yaml` — 12 DLR `dlr-v2` modeling files: logical entities, physical
  entities (table/collection), A/R/S anchors, public attributes with observed
  format profiles, PAS relations. Schema-level and sanctioned hint-level facts
  only; no answer values or row sets.
- `L2/*.jsonl` — 12 Domain Consensus files (45 entries): `kid`, `knowledge`,
  `source_qids`. Terminology, storage/format facts, join facts and domain
  conventions.
- `sop_base.md` — generic, class-level base rulebook (no dataset names, values,
  thresholds or per-query text).
- `AGENTS.md` — generic agent operating contract (identical to the
  `instructions.md` copied into each trace).

Hint-level facts from `db_description_withhint.txt` are restated in L1/L2;
the withhint file itself is not injected verbatim. The tuned submission
separately adds `sop.md` (per-question conventions) on top of these files.
