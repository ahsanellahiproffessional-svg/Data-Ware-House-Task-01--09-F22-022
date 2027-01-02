# PakFreight Week 4 — Dimensional Modeling

**Student:** Ahsan Ellahi
**Roll number:** F22-022
**Verdict:** **Flatten.** Keep Province and Region as columns on DimCity;
do not snowflake.

## Contents

| File | What it is |
|---|---|
| `W4_Schema_F22-022.xlsx` | Completed workbook, all seven tasks. Every self-check passes; T7 reads **13 / 13** |
| `python_model.py` | Python semantic model: six relationships (5 active, 1 inactive), five explicit measures, dimension filters, role-playing DimCity, province matrices; writes `output/model.json` and `figures/province_month_matrix.png` |
| `W4_F22-022.py` | Python implementation: hop count, snowflake split, storage arithmetic, relationship register and the 13 reconciliation checks |
| `data/star/` | Supplied six unlinked star tables |
| `data/Shipments_Unified.csv` | Supplied Week 2 output, for reference |
| `data/snowflake_check/` | Supplied snowflake tables, used only to verify the derived split in T2 |
| `output/` | Generated `DimProvince`, `DimCountry`, `DimCity_Snowflaked`, `hop_count.csv`, `storage_arithmetic.csv`, `relationship_register.csv`, province matrices, `reconciliation.csv`, `verification.json` |
| `figures/` | Storage three ways; WeightKG by origin province and mode |


## How to run

```bash
python3 W4_F22-022.py
python3 python_model.py
```

All paths are relative to the script. It writes to `output/` and `figures/`
and fails if any reconciliation check does not pass. Only the Python standard
library is required; matplotlib is used for the figures if available.

## Verified results

### T1 — Hop count

Star **11** joins, snowflake **16** joins across the eight questions; exactly
**4** questions change (the ones reading province or country). The snowflake
needs 5 more joins in total, which on its own says nothing about speed:
join count is not cost, because it ignores query frequency, row volume,
selectivity, compression and caching.

### T2 — Snowflake split

`DimProvince` 5 rows + Unknown, `DimCountry` **1** real row (Pakistan) +
Unknown, `DimCity` 15 rows with Province and Region replaced by
`ProvinceKey`. The derived tables match the supplied check files exactly.

Caveat recorded in the workbook: Region on the flat DimCity is a city-level
attribute (Multan, Faisalabad and Sukkur are Central; Quetta is West), so it
is not functionally dependent on Province. Moving one `RegionName` onto
DimProvince collapses those city-level values — a further argument for
keeping the star flat here.

### T3 — Storage arithmetic

Model: 2 bytes per character, 4 bytes per integer key, province/region
information only. Flat raw scales at 422 bytes per 15 rows; flat encoded is
162 dictionary bytes (the distinct province/region strings) plus two 4-byte
pointers per row; snowflaked is one 4-byte ProvinceKey per row plus
DimProvince itself at 232 bytes.

| DimCity rows | Flat, raw | Flat, encoded | Snowflaked | Saving (encoded − snow) |
|---:|---:|---:|---:|---:|
| 15 | 422 | 282 | 292 | **−10 (snowflake is larger)** |
| 1,000 | 28,133 | 8,162 | 4,232 | 3,930 |
| 100,000 | 2,813,333 | 800,162 | 400,232 | 399,930 |
| 5,000,000 | 140,666,667 | 40,000,162 | 20,000,232 | 19,999,930 |
| 50,000,000 | 1,406,666,667 | 400,000,162 | 200,000,232 | 199,999,930 |

**Central finding: at 15 rows the snowflake is larger, not smaller — the
saving is −10 bytes** once DimProvince itself is counted. Once encoded, the
saving is exactly **4 bytes per city row** (two pointers become one). Against
a fact table of roughly 100× the dimension at 40 bytes per row, the saving is
−0.0167% of the fact table at 15 rows and about **0.1000%** even at
50 million dimension rows. Storage is worth paying a join for only when a
dimension is huge with wide, high-cardinality text that will not compress,
storage or memory is genuinely under pressure, and the sub-dimension is
rarely queried.

### T4–T6 — Register and verdicts

- Relationships: 6, all `* : 1`, all Single, **5 active, 1 inactive** (the
  destination city role, activated per measure with `USERELATIONSHIP` —
  answer 1, chosen so there is one conformed DimCity and the register and T7
  stay consistent).
- Cross-filter (T5): **4 Single, 2 Measure-level, 0 Both**. The two
  measure-level cases are greying out unused modes and counting distinct
  cities (`DISTINCTCOUNT`), neither of which justifies changing the model.
- When to snowflake (T6): **2 Flatten, 3 Snowflake, 1 Bridge** — outrigger
  (case 1), huge wide-text dimension (case 2), separately owned
  sub-dimension (case 3), multi-valued hazard classes needing a bridge
  (case 4); Province/Region on 15 rows and diagram tidiness both flatten.

### T7 — Reconciliation

| Check | Result |
|---|---|
| Relationships / `* : 1` / Single | 6 / 6 / 6 |
| Active / inactive | 5 / 1 |
| FactShipment rows | 34 |
| SUM(WeightKG) | **578,650 kg** |
| SUM(FreightCostPKR) | **PKR 4,808,000** |
| Blank rows across all five dimensions | 0 |
| Distinct origin provinces | 4 |
| Sindh / Punjab / Balochistan origins | 484,350 / 44,100 / 44,100 kg |
| Reconciliation | **13 / 13 pass** |

Punjab and Balochistan origins both totalling 44,100 kg is a genuine
coincidence in the data, verified from the fact table. Only four provinces
ship *from* anywhere; five receive (Khyber Pakhtunkhwa receives 61,900 kg).
