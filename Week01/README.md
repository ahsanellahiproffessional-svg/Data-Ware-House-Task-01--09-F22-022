# Week 1 submission — Ahsan Ellahi (F22-022)

## Contents
- `DWBI_W1_F22-022.md` — the written document (Tasks 1–5, heading per task). The brief
  allows `.pdf` **or** `.md`; this is the `.md` form.
- `week1_pipeline.py` — runnable Python implementation of the Task 5 build and the
  Task 1 analysis. Run from this folder: `python3 week1_pipeline.py`
  (needs pandas, openpyxl, matplotlib). It reads only `data/` (relative paths) and
  regenerates `figures/`, `cleaned_messy_sales_log.csv` and `validation.json`.
- `figures/report_page.png` — Python report page: Total Sales by Region (RegionName), Total
  Sales card (Rs 3,026,990) and Product Category slicer values.
- `figures/architecture_diagram.png` — my own DW/BI architecture diagram (Task 4).
- `cleaned_messy_sales_log.csv`, `validation.json` — cleaned log and machine-checked
  validation results.
- `data/` — the provided source files, unchanged.


## Verified headline numbers
- Beverages revenue (messy log, corrected): **Rs 6,320** (13 rows; order 1008 corrected
  Rs 3,600 → Rs 360).
- Regional sales total: **Rs 3,026,990**; South Rs 1,118,940 · Central Rs 943,410 ·
  North Rs 637,340 · West Rs 327,300. Category and region sums both reconcile to the total.
