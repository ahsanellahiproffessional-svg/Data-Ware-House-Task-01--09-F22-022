# Week 2 submission — Ahsan Ellahi (F22-022)

## Contents
- `DWBI_W2_F22-022.md` — the written document (Tasks 1, 2, 3, 4, 5). The brief allows
  `.pdf` **or** `.md`; this is the `.md` form.
- `PakFreight_Activity_F22-022.xlsx` — the completed Data Detective workbook. Only the
  yellow cells were filled; staging sheets use formulas, not typed values. Every check
  on the Reconcile sheet turns ✔ (verified by recalculation).
- `week2_pipeline.py` — runnable Python implementation of the Task 4 pipeline
  (marine_stg / rail_stg / road_stg → Shipments). Run from this folder:
  `python3 week2_pipeline.py` (needs pandas, openpyxl, matplotlib). It reads only
  `data/` (relative paths), never edits source files, and regenerates `shipments.csv`,
  `validation.json` and `figures/`.
- `shipments.csv` — the single trusted table: 34 rows, 8 columns, 578,650 kg.
- `figures/pipeline_steps.png` — staging pipeline-steps diagram.
- `figures/validation_card.png` — SUM(WeightKG) card, weight by SourceSystem, counts
  by Status.
- `figures/architectures_diagram.png` — independent vs dependent marts; Inmon vs Kimball.
- `data/` — the provided source files, unchanged.


## Verified headline numbers
- Shipments: **34 rows, 8 columns, 578,650 kg (578.65 t)**.
- By source: Marine 206,500 kg (12 rows) · Rail 295,250 kg (10) · Road 76,900 kg (12 of
  15 raw; duplicate rd-505, blank row and TOTAL row removed).
- By status: Delivered 22 · In Transit 8 · Delayed 4. MR-1003 = 03-Feb-2026,
  MR-1012 = 13-Feb-2026, RL-45012 = 32,500 kg.
- Stovepipes reproduced: Operations 661,650 kg · Finance 283,695.25 kg · Sales
  584,750 kg.
