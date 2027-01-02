# Week 7 — Integration, History & OLAP

**Ahsan Ellahi · Roll number F22-022**

## Tool used

Python track, as allowed by the brief: `W7_F22-022.py` (standard library plus
`openpyxl` for the rail workbook). No `.pbix` is submitted; the `.py` file is
the pipeline deliverable. Every transform step is named (Step 01–14), the
ladder is printed, and the twelve T8 checks are asserted.

## How to run

```bash
pip install openpyxl
python3 W7_F22-022.py
```

Relative paths only: the script reads the provided `data/` folder beside it
and writes its CSV outputs beside it (`--data-dir` / `--output-dir` override
both). It is idempotent — it always rebuilds from `data/` and overwrites its
outputs, so a second run still produces 1,700 April rows and 47 DimCustomer
rows, never 3,400 / 53.

## Files

| File | Contents |
|---|---|
| `W7_Integration_F22-022.xlsx` | All eight tasks; T8 reads **12 / 12** |
| `W7_F22-022.py` | The integrated load: four sources in, five tables out |
| `FactShipment_April.csv` | 1,700 rows; 17,915,700 kg; PKR 158,037,000 |
| `RejectLog_April.csv` | 35 rows, each with source, locator, reason and raw record |
| `DimCustomer.csv` | Type 2: 47 rows, 41 current, 6 expired, 40 distinct CustomerIDs |
| `FactShipment_FebToApril.csv` | 2,934 rows; 36,036,400 kg; PKR 309,882,000 |
| `DimDate.csv` | 120 rows, gapless Q1 + April |
| `DimMode.csv` | Courier added: 4 modes + Unknown |
| `DimRoute.csv` | 24 lanes + Unknown (4 April lanes added by insert) |
| `W7_WriteUp_F22-022.pdf` | One-page write-up |
| `data/` | The provided source data, unchanged, so the script re-runs as submitted |

## Verified numbers

- Identity: **1,805 = 1,700 loaded + 35 rejected + 70 duplicates removed**
  (55 same-ID within a file + 15 Road/Courier cross-carrier copies; the 2 road
  structural rows — blank line and TOTAL footer — are removed at extract,
  before staging).
- April by mode: Marine 240, Rail 300, Road 700, Courier 460 rows.
- Unknown members in April, admitted not deleted: city **18**, status **9**,
  customer **11** (45 Unknown-customer rows Feb–Apr, including February's 34,
  which had no customer column).
- Three credit notes load as negative costs.
- March Punjab, read off the integrated model, still reads **7,566,850 kg**:
  March facts keep pointing at the old DimCustomer keys.
- Profile rule failures sum to 74 = 35 rejected + 38 routed to Unknown + 1
  same-ID duplicate (an unresolved-city rail copy) removed before loading.

## Notes on judgement calls

- The de-duplication business key (date, lane, weight, customer, cost) is
  scoped to Road-vs-Courier pairs only; the 9 same-mode pairs sharing it are
  genuine shipments and load.
- CU-140's rename is Type 1 in production (same business, same premises), but
  the build creates the Type 2 version the brief specifies so DimCustomer
  holds the expected 47 rows; no number moves either way.
- Two quoted T4 wrong totals do not reconcile exactly with the provided data
  (the 1,710-row cost total, and the 1,691-row weight gap, which recomputes
  to 34,550 kg rather than 33,550 kg). The workbook gives the diagnosis and
  the recomputed figures rather than repeating the quoted ones.
