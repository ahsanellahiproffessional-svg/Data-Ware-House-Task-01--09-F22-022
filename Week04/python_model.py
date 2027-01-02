#!/usr/bin/env python3
"""Python semantic model for the PakFreight star schema (Week 4).

Implements in Python everything the lab build specifies: the six
relationships (many-to-one, single-direction, exactly one inactive),
five explicit measures, dimension filters (the slicer equivalent),
role-playing DimCity for origin/destination, and the province matrices.
Run: python3 python_model.py  -> writes output/model.json and a figure.
"""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data/star"

RELATIONSHIPS = [
    # fact column, dimension, dimension key, cardinality, cross-filter, active
    ("DateKey", "DimDate", "DateKey", "many-to-one", "single", True),
    ("OriginCityKey", "DimCity", "CityKey", "many-to-one", "single", True),
    ("DestCityKey", "DimCity", "CityKey", "many-to-one", "single", False),
    ("RouteKey", "DimRoute", "RouteKey", "many-to-one", "single", True),
    ("ModeKey", "DimMode", "ModeKey", "many-to-one", "single", True),
    ("StatusKey", "DimStatus", "StatusKey", "many-to-one", "single", True),
]
HIDDEN_KEYS = ["DateKey", "OriginCityKey", "DestCityKey", "RouteKey",
               "ModeKey", "StatusKey"]  # hidden from report view; ShipmentID visible
GRAIN = "One row per shipment leg dispatched by PakFreight."

def load(name):
    with open(DATA / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

FACT = load("FactShipment")
DIMS = {n: load(n) for n in ("DimCity", "DimDate", "DimMode", "DimRoute", "DimStatus")}

# --- five explicit measures (defined once, here) ---
def total_weight_kg(rows=FACT): return sum(float(r["WeightKG"]) for r in rows)
def total_freight_pkr(rows=FACT): return sum(float(r["FreightCostPKR"]) for r in rows)
def shipment_legs(rows=FACT): return sum(int(r["ShipmentCount"]) for r in rows)
def cost_per_kg(rows=FACT):
    """Ratio of sums, never the mean of row ratios."""
    w = total_weight_kg(rows)
    return total_freight_pkr(rows) / w if w else None
def avg_weight_per_shipment(rows=FACT):
    n = shipment_legs(rows)
    return total_weight_kg(rows) / n if n else None
MEASURES = {"Total Weight (kg)": total_weight_kg, "Total Freight (PKR)": total_freight_pkr,
            "Shipment Legs": shipment_legs, "Cost per KG": cost_per_kg,
            "Avg Weight per Shipment (kg)": avg_weight_per_shipment}

def filter_fact(**dimension_filters):
    """Slicer equivalent: filter fact rows by dimension attribute values,
    e.g. filter_fact(ModeName='Rail') or filter_fact(Province='Sindh')
    (province via the active origin-city relationship)."""
    rows = FACT
    lookups = {"ModeName": ("DimMode", "ModeKey", "ModeKey"),
               "StatusName": ("DimStatus", "StatusKey", "StatusKey"),
               "Province": ("DimCity", "CityKey", "OriginCityKey"),
               "MonthName": ("DimDate", "DateKey", "DateKey")}
    for attr, value in dimension_filters.items():
        dim, dim_key, fact_key = lookups[attr]
        keys = {r[dim_key] for r in DIMS[dim] if r[attr] == value}
        rows = [r for r in rows if r[fact_key] in keys]
    return rows

def matrix(row_attr, col_attr, role_key="OriginCityKey"):
    """WeightKG matrix; role_key switches DimCity origin/destination role
    (the inactive-relationship activation, in Python)."""
    city = {r["CityKey"]: r for r in DIMS["DimCity"]}
    mode = {r["ModeKey"]: r["ModeName"] for r in DIMS["DimMode"]}
    date = {r["DateKey"]: r for r in DIMS["DimDate"]}
    def val(r, attr):
        if attr == "Province": return city[r[role_key]]["Province"]
        if attr == "ModeName": return mode[r["ModeKey"]]
        if attr == "MonthName": return date[r["DateKey"]]["MonthName"]
        raise KeyError(attr)
    out = {}
    for r in FACT:
        out.setdefault(val(r, row_attr), {}).setdefault(val(r, col_attr), 0.0)
        out[val(r, row_attr)][val(r, col_attr)] += float(r["WeightKG"])
    return out

def main():
    assert len(RELATIONSHIPS) == 6
    assert sum(1 for r in RELATIONSHIPS if r[5]) == 5  # exactly one inactive
    for name, dim in DIMS.items():
        if name == "DimDate":
            continue  # date dimension is gapless calendar, no Unknown member
        assert any(int(r[next(iter(r))]) == -1 for r in dim), f"{name}: Unknown -1 row missing"
    cards = {name: fn() for name, fn in MEASURES.items()}
    assert cards["Total Weight (kg)"] == 578650
    assert cards["Total Freight (PKR)"] == 4808000
    assert round(cards["Cost per KG"], 4) == 8.3090
    by_mode = {m: total_weight_kg(filter_fact(ModeName=m))
               for m in ("Marine", "Rail", "Road")}
    result = {"grain": GRAIN, "relationships": [list(r) for r in RELATIONSHIPS],
              "hidden_keys": HIDDEN_KEYS, "cards": cards,
              "weight_kg_by_mode_filter": by_mode,
              "matrix_province_x_mode_origin": matrix("Province", "ModeName"),
              "matrix_province_x_mode_destination":
                  matrix("Province", "ModeName", role_key="DestCityKey"),
              "matrix_province_x_month": matrix("Province", "MonthName")}
    out = ROOT / "output"; out.mkdir(exist_ok=True)
    (out / "model.json").write_text(json.dumps(result, indent=2))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        m = result["matrix_province_x_month"]
        provinces = sorted(m); months = sorted({c for r in m.values() for c in r})
        fig, ax = plt.subplots(figsize=(8, 4.5))
        bottom = [0] * len(provinces)
        for mo in months:
            vals = [m[p].get(mo, 0) for p in provinces]
            ax.bar(provinces, vals, bottom=bottom, label=mo)
            bottom = [b + v for b, v in zip(bottom, vals)]
        ax.set_ylabel("WeightKG"); ax.legend(title="Month")
        ax.set_title("WeightKG by origin province and month (total 578,650 kg)")
        fig.tight_layout(); (ROOT / "figures").mkdir(exist_ok=True)
        fig.savefig(ROOT / "figures" / "province_month_matrix.png", dpi=200)
    except ImportError:
        pass
    print("Cards:", cards)
    print("Weight by mode filter:", by_mode)
    print("Model OK: 6 relationships (5 active), 5 measures, matrices total 578,650 kg")

if __name__ == "__main__":
    main()
