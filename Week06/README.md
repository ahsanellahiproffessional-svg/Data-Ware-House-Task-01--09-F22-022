# Week 6 — Query Optimization & Data Quality

Ahsan Ellahi · F22-022

## Files

| File | What it is |
|---|---|
| `W6_Quality_F22-022.xlsx` | Workbook, T1–T7 complete; every self-check reads pass, T7 reads 10/10 |
| `W6_F22-022.py` | The dual-route pipeline (Python track, pandas + openpyxl, instead of a `.pbix` as the brief allows); every step named, ladder printed, ten checks asserted |
| `FactShipment_March.csv` | 1,200 rows — eight keys, three facts, no descriptive text |
| `RejectLog.csv` | 24 rows — source file, source line, raw business key, reason, offending field/value, full raw record |
| `DimCustomer.csv` | 40 conformed businesses + Unknown (−1), second registrations kept as alias IDs/names |
| `DimDate.csv` | 90 gapless rows, 2026-01-01 to 2026-03-31 (the shipped DimDate was February only) |
| `One_Page_F22-022.pdf` / `.md` | One page in my own words: rejects, Unknown routing, −1 counts and spellings, index and its write cost |

## How to re-run

Place the teacher's `data/` folder beside the script (or pass `--data`), then:

```
pip install pandas openpyxl
python W6_F22-022.py
```

It writes the four CSVs to the current folder (or `--out <folder>`), prints the
reconciliation ladder and asserts all ten T7 checks.

## Verified result

- Identity: **1,284 = 1,200 + 24 + 60**
- `SUM(WeightKG)` = **17,542,050 kg**; `SUM(FreightCostPKR)` = **PKR 147,037,000**
- Unknown city (−1): **14 rows** (Keti Bandar Jetty 3, Kotri Junction 3, Wagah Border 2,
  Taftan Crossing 2, Torkham Gate 2, Chaman Border 2); Unknown status (−1): **7 rows**
  (`held at customs` 4, `RTO` 2, `Hold` 1)
- 3 credit notes loaded as negatives (MR-2203, RD-5568, RD-5224)
- DimCustomer: 40 businesses + Unknown; DimDate: 90 rows

## Notes

- Extract lands every line untouched, including the road file's blank line and `TOTAL`
  footer (710 lines). A named transform step, `RemovedStructuralRows`, removes those two
  non-data rows, leaving the 708 road data rows and the 1,284-row staging table the
  identity is proved on. The footer total (4,487,200 kg / PKR 32,259,500) equals the road
  file's numeric sums and is kept as a control total.
- Weight is cast strictly: text in the weight column — including `1.2e4` — rejects rather
  than being silently skipped or reinterpreted. Rail tonnes are converted to kilograms
  per source, before the append, and the stripped `RL-` prefix is restored before
  deduplication on trimmed, upper-cased ShipmentID.
