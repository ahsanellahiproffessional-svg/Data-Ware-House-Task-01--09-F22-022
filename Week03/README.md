# PakFreight Week 3 — Fact & Dimension Tables

**Student:** Ahsan Ellahi
**Roll number:** F22-022
**Grain:** One row per shipment leg dispatched by PakFreight.

## Contents

| File | What it is |
|---|---|
| `W3_Star_F22-022.xlsx` | Completed workbook, all seven tasks. T7 reads **13 / 13** |
| `python_model.py` | Python semantic model: six relationships (5 active, 1 inactive), five explicit measures, dimension filters, role-playing DimCity, province matrices; writes `output/model.json` and `figures/province_month_matrix.png` |
| `W3_F22-022.py` | Python implementation: builds the star schema from the supplied data and runs the 13 reconciliation checks |
| `data/Shipments_Unified.csv` | Supplied Week 2 output (34 rows) |
| `data/raw_locations.csv` | Supplied 23 raw location strings |
| `output/` | Generated tables: `DimCity`, `DimRoute`, `DimMode`, `DimStatus`, `DimDate`, `FactShipment`, the conforming map, origin/destination matrices, `reconciliation.csv`, `verification.json` |
| `figures/province_mode_matrix.png` | WeightKG by province and mode, origin role and destination role |


## How to run

```bash
python3 W3_F22-022.py
python3 python_model.py
```

All paths are relative to the script. It writes to `output/` and `figures/`
and fails if any reconciliation check does not pass. Only the Python standard
library is required; matplotlib is used for the figure if available.

## Verified results

Every number below is computed by `W3_F22-022.py` from the supplied data and
also reconciles inside the workbook (T7, 13 / 13).

| Check | Result |
|---|---|
| Raw location strings conformed | 23 → 14 cities + Unknown; 5 strings map to Karachi |
| Raw origin–destination pairs | 30 → 20 conformed routes + Unknown (conform first, dedupe second) |
| DimDate | 28 rows (12 days with shipments, 16 quiet days) |
| FactShipment | 34 rows, 10 columns, no descriptive text |
| Total WeightKG | **578,650 kg** |
| Total FreightCostPKR | **PKR 4,808,000** |
| Cost per KG | **PKR 8.3090** (ratio of sums); 8.0604 is the wrong average-of-ratios |
| Sindh / Marine | 169,000 kg |
| Punjab / Road | 44,100 kg |
| Sindh, all modes (origin) | 484,350 kg |
| Origin province totals | Sindh 484,350; Punjab 44,100; Balochistan 44,100; Islamabad ICT 6,100; Khyber Pakhtunkhwa 0 |
| Destination province totals | Punjab 388,800; Sindh 85,950; Khyber Pakhtunkhwa 61,900; Islamabad ICT 22,000; Balochistan 20,000 |
| Fact rows on an Unknown (-1) key | 0 |
| Reconciliation | **13 / 13 pass** |

The Khyber Pakhtunkhwa origin row reads zero because PakFreight shipped
61,900 kg *into* Peshawar and Abbottabad and nothing out of them. The
destination matrix (the `USERELATIONSHIP` role) shows the 61,900 kg.

## Design decisions recorded in the workbook

- Gwadar is in **Balochistan**, not Sindh; Islamabad is **Islamabad ICT**, not
  Punjab. Karachi Port, Port Qasim, Karachi Cantt, Pipri Marshalling Yard and
  Karachi are five facilities in one city (CityKey 1).
- Conforming-map attributes are city-level attributes of the conformed city,
  matching the workbook design in which DimCity is derived from the map.
- Ratios are never stored: Discount_Percent, Cost_Per_Tonne_KM and
  AverageWeightPerShipment are derived from stored components.
- `ShipmentID` stays in the fact table as a degenerate dimension.
- Role-playing dimension: the destination question is answered by joining
  DimCity on DestCityKey, keeping one conformed DimCity. A second physical
  role table would read more clearly but creates a second copy of the
  conforming map that can drift.
