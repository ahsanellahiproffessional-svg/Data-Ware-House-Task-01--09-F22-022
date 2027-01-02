# Week 5 — The ETL Process

**Student:** Ahsan Ellahi
**Roll number:** F22-022
**Track:** Python (pandas). The brief allows the lab in pandas instead of
Power Query, marked the same (TASKS.md, "The Python track"), so the pipeline
is submitted as `W5_F22-022.py` instead of a `.pbix` file. No `.pbix` file
has been fabricated, and there is no Power BI screenshot: the refresh-test
evidence is the script's printed output (`output/refresh_test_output.txt`)
and `output/refresh_before_after.png`, generated from the actual run.

## Contents

| File | What it is |
|---|---|
| `W5_ETL_F22-022.xlsx` | The seven-task workbook (T1–T7), filled in the cream cells only. All self-checks pass; T7 reads 8/8 and the refresh test 6/6. |
| `W5_F22-022.py` | The rerunnable ETL pipeline: named `STEPS` list per source, explicit date formats, `drop_duplicates(subset=["ShipmentID"])`, left-outer alias merges with nulls filled to `-1`, the eight T7 checks as assertions, and the `-1` count printed for both nights. |
| `W5_F22-022_written.md` | The written part: the duplicate rule, the unresolved-city rule, and the `-1` counts. |
| `data/source/` | The three dirty source files, unmodified (37 rows landed). |
| `data/source/night2/` | The refresh-test files. |
| `data/dims/` | The five Week 4 dimensions, imported unchanged — not rebuilt. |
| `data/alias_lookup.csv` | Provided 23-row alias map, used only to check the lookup built from `DimCity.RawAliases` — not imported as the lookup. |
| `output/FactShipment.csv` | Night 1 fact table: 34 rows, 578,650 kg, PKR 4,808,000. |
| `output/FactShipment_night2.csv` | Refresh-test fact table: 35 rows, 584,950 kg, PKR 4,860,000. |
| `output/refresh_test_output.txt` | Printed checks from the run, both nights. |
| `output/refresh_before_after.png` | Before/after refresh summary (Python-track equivalent of the screenshot). |

## How to run

All paths are relative to the script; nothing is hard-coded to one machine.

```bash
pip install pandas openpyxl
python W5_F22-022.py
```

The script runs night 1, asserts checks 1–5, 7 and 8, prints check 6 (the
`-1` count), validates every fact key against its dimension, then points the
same pipeline at `data/source/night2/` with no other change and asserts the
six refresh numbers. Any failure stops the run with an assertion error.

## Staging boundary

Intermediate frames (per-source steps, the appended/deduplicated staging
table, `AliasLookup`) are kept in the `FRAMES` dictionary for inspection and
are never published — the Python equivalent of Power Query "Enable load,
off". The published star is the five imported dimensions plus
`FactShipment`.
