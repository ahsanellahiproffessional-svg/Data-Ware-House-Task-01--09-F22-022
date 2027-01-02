#!/usr/bin/env python3
"""
PakFreight Week 3 - Fact and Dimension Tables
Student: Ahsan Ellahi (F22-022)

Python implementation of the star-schema build.
It builds the same star schema from the provided data only:

    FactShipment (34 rows) + DimCity, DimRoute, DimMode, DimStatus, DimDate

Grain: One row per shipment leg dispatched by PakFreight.

Run from this folder:
    python3 W3_F22-022.py

All paths are relative to this script. Outputs are written to output/
and figures/. The script fails loudly if any of the 13 reconciliation
checks does not pass.
"""

import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"
FIGURES = BASE / "figures"

# ---------------------------------------------------------------------------
# Editorial conforming decisions (T4). Every raw location string supplied in
# data/raw_locations.csv is mapped explicitly; nothing is fuzzy-matched.
# Attributes are city-level attributes of the conformed city, matching the
# workbook design in which DimCity is derived from this map.
# raw string -> (conformed city, province, region, is port city, facility type)
# ---------------------------------------------------------------------------
CONFORMING_MAP = {
    "Karachi Port": ("Karachi", "Sindh", "South", "Yes", "Sea Port + Rail Hub"),
    "Port Qasim": ("Karachi", "Sindh", "South", "Yes", "Sea Port + Rail Hub"),
    "Gwadar Port": ("Gwadar", "Balochistan", "South", "Yes", "Sea Port"),
    "Karachi Cantt": ("Karachi", "Sindh", "South", "Yes", "Sea Port + Rail Hub"),
    "Pipri Marshalling Yard": ("Karachi", "Sindh", "South", "Yes", "Sea Port + Rail Hub"),
    "Lahore": ("Lahore", "Punjab", "North", "No", "Dry Port"),
    "Karachi": ("Karachi", "Sindh", "South", "Yes", "Sea Port + Rail Hub"),
    "Multan": ("Multan", "Punjab", "Central", "No", "Inland Depot"),
    "Islamabad": ("Islamabad", "Islamabad ICT", "North", "No", "Dry Port"),
    "Quetta": ("Quetta", "Balochistan", "West", "No", "Inland Depot"),
    "Faisalabad": ("Faisalabad", "Punjab", "Central", "No", "Dry Port"),
    "Rawalpindi": ("Rawalpindi", "Punjab", "North", "No", "Rail Hub"),
    "Lahore Dry Port": ("Lahore", "Punjab", "North", "No", "Dry Port"),
    "Faisalabad Dry Port": ("Faisalabad", "Punjab", "Central", "No", "Dry Port"),
    "Sialkot Dry Port": ("Sialkot", "Punjab", "North", "No", "Dry Port"),
    "Peshawar": ("Peshawar", "Khyber Pakhtunkhwa", "North", "No", "Inland Depot"),
    "Islamabad Dry Port": ("Islamabad", "Islamabad ICT", "North", "No", "Dry Port"),
    "Hyderabad": ("Hyderabad", "Sindh", "South", "No", "Inland Depot"),
    "Peshawar Cantt": ("Peshawar", "Khyber Pakhtunkhwa", "North", "No", "Inland Depot"),
    "Sukkur": ("Sukkur", "Sindh", "Central", "No", "Inland Depot"),
    "Sialkot": ("Sialkot", "Punjab", "North", "No", "Dry Port"),
    "Gujranwala": ("Gujranwala", "Punjab", "North", "No", "Inland Depot"),
    "Abbottabad": ("Abbottabad", "Khyber Pakhtunkhwa", "North", "No", "Inland Depot"),
}

# Surrogate keys are minted once and then kept stable. Karachi is key 1.
CITY_ORDER = [
    "Karachi", "Gwadar", "Lahore", "Multan", "Islamabad", "Quetta",
    "Faisalabad", "Rawalpindi", "Sialkot", "Peshawar", "Hyderabad",
    "Sukkur", "Gujranwala", "Abbottabad",
]

# Route attributes are editorial dimension attributes (corridor and distance
# band). The route rows themselves are derived from the conformed city pairs
# in the fact source; this table only supplies the descriptive attributes and
# the stable key order used in the workbook.
ROUTE_ATTRIBUTES = {
    ("Karachi", "Lahore"): (1, "North-South Trunk", "1,000-1,500 km"),
    ("Karachi", "Faisalabad"): (2, "North-South Trunk", "1,000-1,500 km"),
    ("Gwadar", "Quetta"): (3, "Makran-Balochistan", "500-1,000 km"),
    ("Karachi", "Multan"): (4, "North-South Trunk", "500-1,000 km"),
    ("Karachi", "Sialkot"): (5, "North-South Trunk", "1,000-1,500 km"),
    ("Karachi", "Peshawar"): (6, "North-South Trunk", "over 1,500 km"),
    ("Gwadar", "Karachi"): (7, "Coastal", "500-1,000 km"),
    ("Karachi", "Islamabad"): (8, "North-South Trunk", "1,000-1,500 km"),
    ("Karachi", "Hyderabad"): (9, "Sindh Local", "under 500 km"),
    ("Karachi", "Rawalpindi"): (10, "North-South Trunk", "1,000-1,500 km"),
    ("Karachi", "Sukkur"): (11, "Sindh Local", "500-1,000 km"),
    ("Lahore", "Islamabad"): (12, "Punjab-North", "under 500 km"),
    ("Lahore", "Faisalabad"): (13, "Punjab Local", "under 500 km"),
    ("Multan", "Lahore"): (14, "Punjab Local", "under 500 km"),
    ("Islamabad", "Peshawar"): (15, "Punjab-North", "under 500 km"),
    ("Lahore", "Sialkot"): (16, "Punjab Local", "under 500 km"),
    ("Quetta", "Karachi"): (17, "Makran-Balochistan", "500-1,000 km"),
    ("Faisalabad", "Multan"): (18, "Punjab Local", "under 500 km"),
    ("Lahore", "Gujranwala"): (19, "Punjab Local", "under 500 km"),
    ("Rawalpindi", "Abbottabad"): (20, "Punjab-North", "under 500 km"),
}

DIM_MODE = [
    (1, "Marine", "PakFreight Shipping Ltd", "Heavy (10-25 t)", "Low cost / slow", "Yes"),
    (2, "Rail", "Pakistan Railways Freight", "Bulk (25-35 t)", "Medium cost / medium", "Partial"),
    (3, "Road", "PakFreight Trucking", "Light (5-8 t)", "High cost / fast", "No"),
    (-1, "Unknown", "Unknown", "Unknown", "Unknown", "Unknown"),
]

DIM_STATUS = [
    (1, "Delivered", "Yes", "No", 1),
    (2, "In Transit", "No", "No", 2),
    (3, "Delayed", "No", "Yes", 3),
    (-1, "Unknown", "No", "Yes", 99),
]

PROVINCES = ["Sindh", "Punjab", "Balochistan", "Khyber Pakhtunkhwa", "Islamabad ICT"]
MODES = ["Marine", "Rail", "Road"]


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_dim_city(raw_locations):
    """Conform 23 raw strings into 14 cities plus the -1 Unknown row."""
    raw_strings = [row["RawLocationString"] for row in raw_locations]
    assert len(raw_strings) == 23, len(raw_strings)
    assert set(raw_strings) == set(CONFORMING_MAP), (
        set(raw_strings) ^ set(CONFORMING_MAP)
    )

    aliases = defaultdict(list)
    city_attributes = {}
    for raw in raw_strings:
        city, province, region, is_port, facility = CONFORMING_MAP[raw]
        aliases[city].append(raw)
        attributes = (province, region, is_port, facility)
        if city in city_attributes:
            assert city_attributes[city] == attributes, (city, attributes)
        city_attributes[city] = attributes

    assert set(aliases) == set(CITY_ORDER)
    dim_city = []
    for key, city in enumerate(CITY_ORDER, start=1):
        province, region, is_port, facility = city_attributes[city]
        dim_city.append({
            "CityKey": key,
            "CityName": city,
            "Province": province,
            "Region": region,
            "IsPortCity": is_port,
            "FacilityType": facility,
            "RawAliases": " | ".join(aliases[city]),
        })
    dim_city.append({
        "CityKey": -1, "CityName": "Unknown", "Province": "Unknown",
        "Region": "Unknown", "IsPortCity": "No", "FacilityType": "Unknown",
        "RawAliases": "",
    })
    conforming_rows = [
        {
            "RawLocationString": raw,
            "ConformedCityName": CONFORMING_MAP[raw][0],
            "Province": CONFORMING_MAP[raw][1],
            "Region": CONFORMING_MAP[raw][2],
            "IsPortCity": CONFORMING_MAP[raw][3],
            "FacilityType": CONFORMING_MAP[raw][4],
        }
        for raw in raw_strings
    ]
    return dim_city, conforming_rows


def build_dim_date():
    """Gapless calendar dimension: all 28 days of February 2026."""
    rows = []
    current = date(2026, 2, 1)
    while current <= date(2026, 2, 28):
        # DayNumber follows the supplied convention: Sunday = 1 ... Saturday = 7.
        day_number = current.isoweekday() % 7 + 1
        rows.append({
            "DateKey": current.year * 10000 + current.month * 100 + current.day,
            "FullDate": current.isoformat(),
            "Year": current.year,
            "Quarter": (current.month - 1) // 3 + 1,
            "MonthNumber": current.month,
            "MonthName": current.strftime("%B"),
            "DayOfMonth": current.day,
            "DayNumber": day_number,
            "DayName": current.strftime("%A"),
            "IsWeekend": "Yes" if current.weekday() >= 5 else "No",
            # 5 February 2026 is Kashmir Day, as specified in the lab guide.
            "IsHoliday": "Yes" if current == date(2026, 2, 5) else "No",
        })
        current += timedelta(days=1)
    return rows


def build_model(shipments, dim_city):
    city_key = {row["CityName"]: row["CityKey"] for row in dim_city}
    mode_key = {row[1]: row[0] for row in DIM_MODE}
    status_key = {row[1]: row[0] for row in DIM_STATUS}

    def conformed_city(raw):
        # Unmapped strings land on Unknown (-1): visible and countable,
        # never silently dropped. In the supplied data this never happens.
        entry = CONFORMING_MAP.get(raw)
        return entry[0] if entry else None

    def lookup_city_key(raw):
        city = conformed_city(raw)
        return city_key.get(city, -1) if city else -1

    # DimRoute is built AFTER conforming: 30 raw pairs collapse to
    # 20 conformed origin-destination routes.
    raw_pairs = {(row["Origin"], row["Destination"]) for row in shipments}
    conformed_pairs = {
        (conformed_city(row["Origin"]), conformed_city(row["Destination"]))
        for row in shipments
    }
    assert conformed_pairs == set(ROUTE_ATTRIBUTES), (
        conformed_pairs ^ set(ROUTE_ATTRIBUTES)
    )
    dim_route = []
    route_key = {}
    for (origin, destination), (key, corridor, band) in sorted(
        ROUTE_ATTRIBUTES.items(), key=lambda item: item[1][0]
    ):
        route_key[(origin, destination)] = key
        dim_route.append({
            "RouteKey": key,
            "OriginCityKey": city_key[origin],
            "DestCityKey": city_key[destination],
            "RouteName": f"{origin} -> {destination}",
            "Corridor": corridor,
            "DistanceBand": band,
        })
    dim_route.append({
        "RouteKey": -1, "OriginCityKey": -1, "DestCityKey": -1,
        "RouteName": "Unknown", "Corridor": "Unknown",
        "DistanceBand": "Unknown",
    })

    fact = []
    for row in shipments:
        ship_date = date.fromisoformat(row["ShipDate"])
        origin_city = conformed_city(row["Origin"])
        dest_city = conformed_city(row["Destination"])
        fact.append({
            "DateKey": ship_date.year * 10000 + ship_date.month * 100 + ship_date.day,
            "OriginCityKey": lookup_city_key(row["Origin"]),
            "DestCityKey": lookup_city_key(row["Destination"]),
            "RouteKey": route_key.get((origin_city, dest_city), -1),
            "ModeKey": mode_key.get(row["SourceSystem"], -1),
            "StatusKey": status_key.get(row["Status"], -1),
            # ShipmentID is a degenerate dimension: kept in the fact for
            # traceability, joining to no dimension table.
            "ShipmentID": row["ShipmentID"],
            "WeightKG": int(row["WeightKG"]),
            "FreightCostPKR": int(row["CostPKR"]),
            "ShipmentCount": 1,
        })
    return fact, dim_route, len(raw_pairs), len(conformed_pairs)


def province_mode_matrix(fact, dim_city, role_key):
    """Weight by province (given city role) and mode.

    role_key='OriginCityKey' answers the origin question; using
    'DestCityKey' answers the destination question with the same
    conformed DimCity as a role-playing dimension.
    """
    province_by_key = {row["CityKey"]: row["Province"] for row in dim_city}
    mode_by_key = {row[0]: row[1] for row in DIM_MODE}
    matrix = {province: {mode: 0 for mode in MODES} for province in PROVINCES}
    for row in fact:
        province = province_by_key[row[role_key]]
        mode = mode_by_key[row["ModeKey"]]
        matrix[province][mode] += row["WeightKG"]
    return matrix


def reconcile(fact, dim_city, dim_route, dim_date, origin_matrix):
    total_weight = sum(row["WeightKG"] for row in fact)
    total_cost = sum(row["FreightCostPKR"] for row in fact)
    unknown_key_rows = sum(
        1 for row in fact
        for key in ("OriginCityKey", "DestCityKey", "RouteKey", "ModeKey", "StatusKey")
        if row[key] == -1
    )
    checks = [
        ("Row count of FactShipment", 34, len(fact)),
        ("Grand total, WeightKG", 578650, total_weight),
        ("Grand total, FreightCostPKR", 4808000, total_cost),
        ("Shipment legs (SUM of Count)", 34,
         sum(row["ShipmentCount"] for row in fact)),
        ("Distinct ShipmentID values", 34,
         len({row["ShipmentID"] for row in fact})),
        ("Rows in DimCity (excluding Unknown)", 14,
         sum(1 for row in dim_city if row["CityKey"] > 0)),
        ("Rows in DimRoute (excluding Unknown)", 20,
         sum(1 for row in dim_route if row["RouteKey"] > 0)),
        ("Rows in DimDate", 28, len(dim_date)),
        ("WeightKG for Sindh / Marine", 169000,
         origin_matrix["Sindh"]["Marine"]),
        ("WeightKG for Punjab / Road", 44100,
         origin_matrix["Punjab"]["Road"]),
        ("WeightKG for Sindh, all modes", 484350,
         sum(origin_matrix["Sindh"].values())),
        ("Fact rows pointing at an Unknown key (-1)", 0, unknown_key_rows),
        ("Cost per KG, grand total", 8.31,
         round(total_cost / total_weight, 2)),
    ]
    results = []
    for name, expected, actual in checks:
        passed = abs(actual - expected) <= 0.005 if isinstance(expected, float) \
            else actual == expected
        results.append({
            "check": name, "expected": expected, "actual": actual,
            "result": "pass" if passed else "FAIL",
        })
    return results


def make_figures(origin_matrix, destination_matrix):
    """Figures are illustrative; the verified numbers do not depend on them."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        print("matplotlib not available; skipping figures")
        return

    FIGURES.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for axis, matrix, title in [
        (axes[0], origin_matrix, "Origin province x mode (active role)"),
        (axes[1], destination_matrix, "Destination province x mode (USERELATIONSHIP role)"),
    ]:
        values = [[matrix[p][m] for m in MODES] for p in PROVINCES]
        image = axis.imshow(values, cmap="Blues")
        axis.set_xticks(range(len(MODES)), MODES)
        axis.set_yticks(range(len(PROVINCES)), PROVINCES)
        axis.set_title(title, fontsize=10)
        for i, row in enumerate(values):
            for j, value in enumerate(row):
                axis.text(j, i, f"{value:,}", ha="center", va="center",
                          fontsize=8,
                          color="white" if value > 150000 else "black")
        fig.colorbar(image, ax=axis, shrink=0.85, label="WeightKG")
    fig.suptitle("PakFreight Week 3 - WeightKG by province and mode (total 578,650 kg)")
    fig.tight_layout()
    fig.savefig(FIGURES / "province_mode_matrix.png", dpi=200)
    plt.close(fig)


def main():
    shipments = read_csv(DATA / "Shipments_Unified.csv")
    raw_locations = read_csv(DATA / "raw_locations.csv")

    dim_city, conforming_rows = build_dim_city(raw_locations)
    dim_date = build_dim_date()
    fact, dim_route, raw_pair_count, conformed_route_count = build_model(
        shipments, dim_city
    )
    dim_mode = [
        {"ModeKey": r[0], "ModeName": r[1], "Carrier": r[2],
         "TonnageClass": r[3], "CostProfile": r[4], "IsContainerised": r[5]}
        for r in DIM_MODE
    ]
    dim_status = [
        {"StatusKey": r[0], "StatusName": r[1], "IsClosed": r[2],
         "IsException": r[3], "DisplayOrder": r[4]}
        for r in DIM_STATUS
    ]

    origin_matrix = province_mode_matrix(fact, dim_city, "OriginCityKey")
    destination_matrix = province_mode_matrix(fact, dim_city, "DestCityKey")
    checks = reconcile(fact, dim_city, dim_route, dim_date, origin_matrix)

    # T3 proof: average of a ratio versus ratio of two sums.
    wrong = sum(int(r["CostPKR"]) / int(r["WeightKG"]) for r in shipments) / len(shipments)
    right = (sum(int(r["CostPKR"]) for r in shipments)
             / sum(int(r["WeightKG"]) for r in shipments))

    shipment_days = Counter(row["ShipDate"] for row in shipments)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "conforming_map.csv",
              ["RawLocationString", "ConformedCityName", "Province", "Region",
               "IsPortCity", "FacilityType"], conforming_rows)
    write_csv(OUTPUT / "DimCity.csv",
              ["CityKey", "CityName", "Province", "Region", "IsPortCity",
               "FacilityType", "RawAliases"], dim_city)
    write_csv(OUTPUT / "DimRoute.csv",
              ["RouteKey", "OriginCityKey", "DestCityKey", "RouteName",
               "Corridor", "DistanceBand"], dim_route)
    write_csv(OUTPUT / "DimMode.csv",
              ["ModeKey", "ModeName", "Carrier", "TonnageClass",
               "CostProfile", "IsContainerised"], dim_mode)
    write_csv(OUTPUT / "DimStatus.csv",
              ["StatusKey", "StatusName", "IsClosed", "IsException",
               "DisplayOrder"], dim_status)
    write_csv(OUTPUT / "DimDate.csv",
              ["DateKey", "FullDate", "Year", "Quarter", "MonthNumber",
               "MonthName", "DayOfMonth", "DayNumber", "DayName",
               "IsWeekend", "IsHoliday"], dim_date)
    write_csv(OUTPUT / "FactShipment.csv",
              ["DateKey", "OriginCityKey", "DestCityKey", "RouteKey",
               "ModeKey", "StatusKey", "ShipmentID", "WeightKG",
               "FreightCostPKR", "ShipmentCount"], fact)

    def matrix_rows(matrix):
        rows = []
        for province in PROVINCES:
            row = {"Province": province}
            row.update(matrix[province])
            row["Total"] = sum(matrix[province].values())
            rows.append(row)
        total = {"Province": "Grand total"}
        for mode in MODES:
            total[mode] = sum(matrix[p][mode] for p in PROVINCES)
        total["Total"] = sum(total[m] for m in MODES)
        rows.append(total)
        return rows

    write_csv(OUTPUT / "matrix_origin_province_mode.csv",
              ["Province"] + MODES + ["Total"], matrix_rows(origin_matrix))
    write_csv(OUTPUT / "matrix_destination_province_mode.csv",
              ["Province"] + MODES + ["Total"], matrix_rows(destination_matrix))
    write_csv(OUTPUT / "reconciliation.csv",
              ["check", "expected", "actual", "result"], checks)

    verification = {
        "student": "Ahsan Ellahi",
        "roll_number": "F22-022",
        "grain": "One row per shipment leg dispatched by PakFreight.",
        "raw_location_strings": len(raw_locations),
        "conformed_cities_excluding_unknown": 14,
        "karachi_aliases": sum(
            1 for r in conforming_rows if r["ConformedCityName"] == "Karachi"
        ),
        "raw_origin_destination_pairs": raw_pair_count,
        "conformed_routes_excluding_unknown": conformed_route_count,
        "dim_date_rows": len(dim_date),
        "days_with_shipments": len(shipment_days),
        "quiet_days": len(dim_date) - len(shipment_days),
        "fact_rows": len(fact),
        "total_weight_kg": sum(r["WeightKG"] for r in fact),
        "total_freight_pkr": sum(r["FreightCostPKR"] for r in fact),
        "cost_per_kg_ratio_of_sums": round(right, 4),
        "cost_per_kg_average_of_ratios_wrong": round(wrong, 4),
        "origin_province_totals_kg": {
            p: sum(origin_matrix[p].values()) for p in PROVINCES
        },
        "destination_province_totals_kg": {
            p: sum(destination_matrix[p].values()) for p in PROVINCES
        },
        "checks_passing": f"{sum(1 for c in checks if c['result'] == 'pass')} / 13",
        "checks": checks,
    }
    (OUTPUT / "verification.json").write_text(
        json.dumps(verification, indent=2) + "\n", encoding="utf-8"
    )

    make_figures(origin_matrix, destination_matrix)

    print("PakFreight Week 3 star schema - Ahsan Ellahi (F22-022)")
    print(f"Raw location strings: {len(raw_locations)} -> 14 cities + Unknown")
    print(f"Raw origin-destination pairs: {raw_pair_count} -> "
          f"{conformed_route_count} conformed routes + Unknown")
    print(f"FactShipment: {len(fact)} rows, "
          f"{verification['total_weight_kg']:,} kg, "
          f"PKR {verification['total_freight_pkr']:,}")
    print(f"Cost per KG: {right:.4f} (ratio of sums) vs {wrong:.4f} "
          f"(average of ratios, wrong)")
    print("Origin province totals (kg):", verification["origin_province_totals_kg"])
    print("Destination province totals (kg):",
          verification["destination_province_totals_kg"])
    for check in checks:
        print(f"  [{check['result']}] {check['check']}: "
              f"expected {check['expected']}, actual {check['actual']}")
    print(f"Reconciliation: {verification['checks_passing']}")
    assert all(c["result"] == "pass" for c in checks), "Reconciliation failed"


if __name__ == "__main__":
    main()
