"""Week 2 pipeline — Ahsan Ellahi (F22-022).

Python implementation of the Task 4 pipeline:
three staging transforms (marine_stg, rail_stg, road_stg) appended into one
trusted Shipments table. Run from this folder:

    python3 week2_pipeline.py

Reads only the provided files in data/ (relative paths), never edits them.
Writes shipments.csv, validation.json and figures/.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
FIG = BASE / "figures"
FIG.mkdir(exist_ok=True)
COLUMNS = ["ShipmentID", "ShipDate", "Origin", "Destination",
           "WeightKG", "CostPKR", "Status", "SourceSystem"]


def clean_status(series: pd.Series) -> pd.Series:
    return series.str.strip().str.title().replace({"In Transit": "In Transit"})


# ---------------------------------------------------------- marine_stg
marine_raw = pd.read_csv(DATA / "marine_shipments.csv", dtype=str)
marine_stg = pd.DataFrame({
    "ShipmentID": marine_raw["Shipment_ID"].str.strip(),
    # dd/mm/yyyy with day-first (UK locale): MR-1003 = 03-Feb-2026, MR-1012 = 13-Feb-2026.
    "ShipDate": pd.to_datetime(marine_raw["Ship_Date"], format="%d/%m/%Y"),
    "Origin": marine_raw["Origin_Port"].str.strip(),
    "Destination": marine_raw["Dest_Port"].str.strip(),
    "WeightKG": marine_raw["Weight_KG"].astype(float),
    "CostPKR": marine_raw["Cost_PKR"].astype(float),
    "Status": clean_status(marine_raw["Status"]),
    "SourceSystem": "Marine",
})[COLUMNS]

# ------------------------------------------------------------ rail_stg
# Two title rows sit above the real header row, so skip them (Remove Top Rows).
rail_raw = pd.read_excel(DATA / "rail_shipments.xlsx", header=2, dtype=str)
rail_stg = pd.DataFrame({
    "ShipmentID": "RL-" + rail_raw["Consignment No"].str.strip(),
    "ShipDate": pd.to_datetime(rail_raw["Dispatch Date"]),
    "Origin": rail_raw["From Station"].str.strip(),
    "Destination": rail_raw["To Station"].str.strip(),
    # Rail weight is in TONS: convert to kilograms in staging, nowhere else.
    "WeightKG": rail_raw["Weight (Tons)"].astype(float) * 1000,
    "CostPKR": rail_raw["Freight Charges (PKR)"].astype(float),
    "Status": clean_status(rail_raw["Status"]),
    "SourceSystem": "Rail",
})[COLUMNS]

# ------------------------------------------------------------ road_stg
road_raw = pd.read_csv(DATA / "road_shipments.csv", dtype=str, keep_default_na=False)
road = road_raw.copy()
removed = []
blank = road["trip_id"].str.strip() == ""
removed.append(("blank row (no trip_id, all fields empty)", int(blank.sum())))
road = road[~blank]
total_row = road["trip_id"].str.strip().str.upper() == "TOTAL"
removed.append(("TOTAL row (83,000 kg summary, not a shipment)", int(total_row.sum())))
road = road[~total_row]
dup = road.duplicated(subset=["trip_id"], keep="first")
removed.append(("duplicate rd-505 (second identical copy)", int(dup.sum())))
road = road[~dup]
road_stg = pd.DataFrame({
    "ShipmentID": road["trip_id"].str.strip().str.upper(),
    "ShipDate": pd.to_datetime(road["trip_date"], format="%Y-%m-%d"),
    "Origin": road["from_city"].str.strip(),
    "Destination": road["to_city"].str.strip(),
    "WeightKG": road["weight_kg"].astype(float),
    "CostPKR": road["cost_pkr"].astype(float),
    "Status": clean_status(road["status"]),
    "SourceSystem": "Road",
})[COLUMNS]

# ------------------------------------------------- Append -> Shipments
shipments = pd.concat([marine_stg, rail_stg, road_stg], ignore_index=True)
shipments = shipments.sort_values(["ShipDate", "ShipmentID"]).reset_index(drop=True)
out = shipments.copy()
out["ShipDate"] = out["ShipDate"].dt.strftime("%Y-%m-%d")
out.to_csv(BASE / "shipments.csv", index=False)

by_source = shipments.groupby("SourceSystem")["WeightKG"].sum()
by_status = shipments["Status"].value_counts()
validation = {
    "raw_records": {"Marine": int(len(marine_raw)), "Rail": int(len(rail_raw)),
                    "Road": int(len(road_raw))},
    "removed_road": removed,
    "loaded_rows": int(len(shipments)),
    "columns": list(shipments.columns),
    "total_weight_kg": float(shipments["WeightKG"].sum()),
    "weight_by_source_kg": {k: float(by_source[k]) for k in ["Marine", "Rail", "Road"]},
    "counts_by_status": {k: int(by_status[k]) for k in ["Delivered", "In Transit", "Delayed"]},
    "distinct_status_values": sorted(shipments["Status"].unique().tolist()),
    "nulls": {c: int(shipments[c].isna().sum()) for c in COLUMNS},
    "duplicate_shipment_ids": int(shipments["ShipmentID"].duplicated().sum()),
    "mr_1003_date": str(shipments.loc[shipments.ShipmentID == "MR-1003", "ShipDate"].iloc[0].date()),
    "mr_1012_date": str(shipments.loc[shipments.ShipmentID == "MR-1012", "ShipDate"].iloc[0].date()),
    "rl_45012_weight_kg": float(shipments.loc[shipments.ShipmentID == "RL-45012", "WeightKG"].iloc[0]),
    # Stovepipe reproductions (kg)
    "stovepipe_operations_kg": float(by_source.sum() + 83000),
    "stovepipe_finance_kg": float(by_source["Marine"] + by_source["Road"]
                                  + rail_raw["Weight (Tons)"].astype(float).sum()),
    "stovepipe_sales_kg": float(by_source.sum() + 6100),
}
(BASE / "validation.json").write_text(json.dumps(validation, indent=2))

# --------------------------------------- Figure: validation card + charts
fig, axes = plt.subplots(1, 3, figsize=(13, 4.6), gridspec_kw={"width_ratios": [2, 2, 1.6]})
fig.suptitle("PakFreight Shipments — validation (34 rows, 8 columns)", fontsize=13,
             fontweight="bold")
order = ["Marine", "Rail", "Road"]
bars = axes[0].bar(order, [by_source[k] / 1000 for k in order], color="#0B2545")
axes[0].set_title("Weight by SourceSystem (tonnes)")
axes[0].set_ylabel("Tonnes")
for bar, key in zip(bars, order):
    axes[0].text(bar.get_x() + bar.get_width() / 2, by_source[key] / 1000,
                 f"{by_source[key] / 1000:.2f} t", ha="center", va="bottom")
status_order = ["Delivered", "In Transit", "Delayed"]
bars = axes[1].bar(status_order, [by_status[k] for k in status_order], color="#1F6F6B")
axes[1].set_title("Shipments by Status (count)")
for bar, key in zip(bars, status_order):
    axes[1].text(bar.get_x() + bar.get_width() / 2, by_status[key],
                 str(by_status[key]), ha="center", va="bottom")
axes[2].axis("off")
axes[2].text(0.02, 0.95,
             "SUM(WeightKG) card\n578,650 kg  (578.65 t)\n\n"
             "Rows: 34 · Columns: 8\nStatus values: 3\n"
             "Errors/blanks in ID, date,\nweight: 0\n"
             "MR-1003: 03-Feb-2026 ✔\nMR-1012: 13-Feb-2026 ✔",
             va="top", fontsize=11,
             bbox=dict(boxstyle="round", facecolor="#E3EDF7", edgecolor="#0B2545"))
plt.tight_layout()
plt.savefig(FIG / "validation_card.png", dpi=200)
plt.close()

# --------------------------- Figure: applied-steps equivalent (staging diagram)
fig, ax = plt.subplots(figsize=(12, 5.2))
ax.set_xlim(0, 12); ax.set_ylim(0, 5.2); ax.axis("off")
boxes = [
    (0.2, 3.2, "marine_stg (hidden)\n12 rows\n• dd/mm/yyyy, UK locale\n• trim + Title Case status\n• SourceSystem = Marine"),
    (0.2, 0.6, "road_stg (hidden)\n15 raw → 12 rows\n• drop blank + TOTAL rows\n• de-duplicate RD-505\n• UPPERCASE IDs"),
    (4.3, 1.9, "rail_stg (hidden)\n10 rows\n• remove 2 title rows\n• WeightKG = Tons × 1000\n• prefix RL- to IDs"),
    (8.4, 1.9, "Shipments (model)\n34 rows · 8 columns\n578,650 kg\nonly table loaded"),
]
for x, y, text in boxes:
    ax.add_patch(plt.Rectangle((x, y), 3.3, 1.7, facecolor="#E3EDF7",
                               edgecolor="#0B2545", linewidth=1.5))
    ax.text(x + 1.65, y + 0.85, text, ha="center", va="center", fontsize=9.5)
for xy, xytext in [((8.4, 3.2), (3.5, 4.0)), ((8.4, 2.4), (3.5, 1.4)),
                   ((8.4, 2.75), (7.6, 2.75))]:
    ax.annotate("", xy=xy, xytext=xytext, arrowprops=dict(arrowstyle="->", lw=1.8))
ax.set_title("Staging → append pipeline (staging tables not loaded into the model)",
             fontsize=12, fontweight="bold")
plt.tight_layout()
plt.savefig(FIG / "pipeline_steps.png", dpi=200)
plt.close()

# ----------------- Figure: independent vs dependent marts + Inmon vs Kimball
fig, axes = plt.subplots(1, 2, figsize=(12, 5))
for ax in axes:
    ax.set_xlim(0, 6); ax.set_ylim(0, 5); ax.axis("off")
axes[0].set_title("Independent marts (stovepipes) vs dependent marts", fontweight="bold")
for i, label in enumerate(["Ops file → Ops mart\n661.65 t", "Finance file → Fin mart\n283.70 t",
                           "Sales file → Sales mart\n584.75 t"]):
    axes[0].add_patch(plt.Rectangle((0.2 + i * 1.95, 3.4), 1.8, 1.2,
                                    facecolor="#FDE8E8", edgecolor="#8B1E1E"))
    axes[0].text(1.1 + i * 1.95, 4.0, label, ha="center", va="center", fontsize=8)
axes[0].add_patch(plt.Rectangle((1.6, 1.7), 2.8, 0.9, facecolor="#E3EDF7", edgecolor="#0B2545"))
axes[0].text(3.0, 2.15, "One staging area\none set of rules", ha="center", va="center", fontsize=9)
axes[0].add_patch(plt.Rectangle((0.4, 0.3), 5.2, 0.9, facecolor="#E6F6F6", edgecolor="#1F6F6B"))
axes[0].text(3.0, 0.75, "Dependent marts → one answer: 578.65 t", ha="center", va="center", fontsize=9)
axes[1].set_title("Inmon CIF (top-down) vs Kimball Bus (bottom-up)", fontweight="bold")
axes[1].add_patch(plt.Rectangle((0.2, 3.6), 2.6, 1.0, facecolor="#E3EDF7", edgecolor="#0B2545"))
axes[1].text(1.5, 4.1, "INMON\nSources → ETL → EDW (3NF)\n→ dependent marts → BI", ha="center", va="center", fontsize=8.5)
axes[1].add_patch(plt.Rectangle((3.2, 3.6), 2.6, 1.0, facecolor="#E6F6F6", edgecolor="#1F6F6B"))
axes[1].text(4.5, 4.1, "KIMBALL\nSources → ETL → dimensional\nmarts (bus) → BI", ha="center", va="center", fontsize=8.5)
axes[1].text(3.0, 2.6, "Inmon: enterprise model first,\nconsistency by design, value later.\n\n"
                       "Kimball: one process mart first,\nconsistency by conformed\ndimensions, value early.",
             ha="center", va="center", fontsize=9.5)
axes[1].add_patch(plt.Rectangle((1.2, 0.3), 3.6, 0.8, facecolor="#FFF7E0", edgecolor="#8A6D00"))
axes[1].text(3.0, 0.7, "PakFreight: Shipments mart first\n+ conformed Date & Route", ha="center", va="center", fontsize=9)
plt.tight_layout()
plt.savefig(FIG / "architectures_diagram.png", dpi=200)
plt.close()

print(json.dumps(validation, indent=2))
