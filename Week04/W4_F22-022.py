#!/usr/bin/env python3
"""
PakFreight Week 4 - Dimensional Modeling (star against snowflake)
Student: Ahsan Ellahi (F22-022)

Python implementation of the dimensional-model checks.
It loads the six supplied star tables, derives the snowflaked DimCity split,
counts joins, does the storage arithmetic, specifies the relationship
register, and reconciles the model against the 13 Week 4 checks.

Run from this folder:
    python3 W4_F22-022.py

All paths are relative to this script. Outputs are written to output/
and figures/. The script fails loudly if any check does not pass.
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
STAR = DATA / "star"
SNOWFLAKE_CHECK = DATA / "snowflake_check"
OUTPUT = BASE / "output"
FIGURES = BASE / "figures"

PROVINCES = ["Sindh", "Punjab", "Balochistan", "Khyber Pakhtunkhwa", "Islamabad ICT"]
MODES = ["Marine", "Rail", "Road"]

# T4 relationship register, specified before any tool is opened.
# Exactly one relationship is inactive: the second city role.
RELATIONSHIPS = [
    {"one_side": "DimDate[DateKey]", "many_side": "FactShipment[DateKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "Yes",
     "why": "Only date relationship; time intelligence needs it active."},
    {"one_side": "DimCity[CityKey]", "many_side": "FactShipment[OriginCityKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "Yes",
     "why": "Primary city role; province filters default to origin."},
    {"one_side": "DimCity[CityKey]", "many_side": "FactShipment[DestCityKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "No",
     "why": "Second role on the same table; activated per measure with "
            "USERELATIONSHIP so only one active path exists."},
    {"one_side": "DimRoute[RouteKey]", "many_side": "FactShipment[RouteKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "Yes",
     "why": "Corridor and distance band describe the route, independently "
            "of the city dimension."},
    {"one_side": "DimMode[ModeKey]", "many_side": "FactShipment[ModeKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "Yes",
     "why": "Mode slicers filter fact measures in one direction only."},
    {"one_side": "DimStatus[StatusKey]", "many_side": "FactShipment[StatusKey]",
     "cardinality": "* : 1", "cross_filter": "Single", "active": "Yes",
     "why": "Delivery-state filtering; DisplayOrder controls visual sort."},
]

# T1 hop count. A join is one join operation beyond FactShipment itself.
# The snowflake splits DimCity -> DimProvince -> DimCountry; every other
# dimension is unchanged, so only questions reading province or country change.
HOP_COUNT = [
    ("Total weight by month", "DimDate", 1, 1),
    ("Total weight by origin city", "DimCity", 1, 1),
    ("Total weight by province", "DimCity (origin role)", 1, 2),
    ("Total weight by country", "DimCity (origin role)", 1, 3),
    ("Total cost by province, by month", "DimCity (origin role), DimDate", 2, 3),
    ("Total weight by mode and status", "DimMode, DimStatus", 2, 2),
    ("Cost per kg by corridor", "DimRoute", 1, 1),
    ("Weight by destination province, by mode",
     "DimCity (destination role), DimMode", 2, 3),
]


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def load_star():
    tables = {}
    for name in ["FactShipment", "DimCity", "DimDate", "DimRoute",
                 "DimMode", "DimStatus"]:
        tables[name] = read_csv(STAR / f"{name}.csv")
    return tables


def build_snowflake(dim_city):
    """Split flat DimCity into DimCity -> DimProvince -> DimCountry.

    Province keys are minted in the order used in the workbook. Note the
    design caveat recorded in the README: Region on the flat DimCity is a
    city-level attribute (Multan and Faisalabad are Central, Sukkur is
    Central, Quetta is West), so it is not functionally dependent on
    Province. Moving one RegionName onto DimProvince therefore collapses
    those city-level values to a single province-level region. That loss
    is itself an argument for keeping the star flat here.
    """
    province_order = [
        ("Sindh", "South"), ("Balochistan", "South"), ("Punjab", "North"),
        ("Islamabad ICT", "North"), ("Khyber Pakhtunkhwa", "North"),
    ]
    province_key = {name: i + 1 for i, (name, _) in enumerate(province_order)}
    dim_province = [
        {"ProvinceKey": province_key[name], "ProvinceName": name,
         "RegionName": region, "CountryKey": 1}
        for name, region in province_order
    ]
    dim_province.append({"ProvinceKey": -1, "ProvinceName": "Unknown",
                         "RegionName": "Unknown", "CountryKey": -1})
    dim_country = [
        {"CountryKey": 1, "CountryName": "Pakistan", "RegionGroup": "South Asia"},
        {"CountryKey": -1, "CountryName": "Unknown", "RegionGroup": "Unknown"},
    ]
    dim_city_snowflaked = [
        {
            "CityKey": int(row["CityKey"]),
            "CityName": row["CityName"],
            "ProvinceKey": province_key.get(row["Province"], -1),
            "IsPortCity": row["IsPortCity"],
            "FacilityType": row["FacilityType"],
        }
        for row in dim_city
    ]
    return dim_city_snowflaked, dim_province, dim_country


def storage_arithmetic(dim_city, dim_province):
    """T3: province/region information held three ways.

    Model from the brief: 2 bytes per character, 4 bytes per integer key.
    Only province and region information is counted.

    - Flat, raw: province and region text written on every city row.
      At 15 rows this is 422 bytes, i.e. 422/15 bytes per row on average,
      which is the rate scaled to larger row counts.
    - Flat, encoded: each distinct province/region string stored once in
      a dictionary (162 bytes: the distinct strings are Sindh, Balochistan,
      Punjab, Islamabad ICT, Khyber Pakhtunkhwa, Unknown, South, North,
      Central and West - 81 characters at 2 bytes), plus two 4-byte
      pointers per row.
    - Snowflaked: one 4-byte ProvinceKey per city row, plus DimProvince
      itself (province names, region names and its two keys = 232 bytes).

    Central finding: at 15 rows the snowflake is LARGER. The saving
    (encoded - snowflaked) is -10 bytes. Once encoded, the saving is
    exactly 4 bytes per city row (two pointers become one), which the
    fixed cost of DimProvince must first repay.
    """
    raw_bytes_at_15 = 2 * sum(
        len(row["Province"]) + len(row["Region"]) for row in dim_city
    )
    distinct_strings = {row["Province"] for row in dim_city} | {
        row["Region"] for row in dim_city
    }
    dictionary_bytes = 2 * sum(len(s) for s in distinct_strings)
    dim_province_bytes = (
        2 * sum(len(r["ProvinceName"]) + len(r["RegionName"])
                for r in dim_province)
        + 4 * 2 * len(dim_province)  # ProvinceKey and CountryKey per row
    )
    assert raw_bytes_at_15 == 422, raw_bytes_at_15
    assert dictionary_bytes == 162, dictionary_bytes
    assert dim_province_bytes == 232, dim_province_bytes

    rows = []
    for n in [15, 1000, 100000, 5000000, 50000000]:
        flat_raw = round(n * raw_bytes_at_15 / 15)
        flat_encoded = dictionary_bytes + 8 * n
        snowflaked = dim_province_bytes + 4 * n
        saving = flat_encoded - snowflaked
        fact_bytes = n * 100 * 40  # fact ~100x dimensions, ~40 bytes/row
        rows.append({
            "dim_city_rows": n,
            "flat_raw_bytes": flat_raw,
            "flat_encoded_bytes": flat_encoded,
            "snowflaked_bytes": snowflaked,
            "saving_encoded_minus_snow_bytes": saving,
            "snow_smaller": "yes" if saving > 0 else "NO - bigger!",
            "fact_table_bytes": fact_bytes,
            "saving_as_percent_of_fact": saving / fact_bytes * 100,
        })
    return rows, {
        "raw_bytes_at_15_rows": raw_bytes_at_15,
        "dictionary_bytes": dictionary_bytes,
        "dim_province_bytes": dim_province_bytes,
        "per_row_saving_once_encoded_bytes": 4,
    }


def province_matrix(fact, dim_city, dim_mode, role_key):
    province_by_key = {int(r["CityKey"]): r["Province"] for r in dim_city}
    mode_by_key = {int(r["ModeKey"]): r["ModeName"] for r in dim_mode}
    matrix = {p: {m: 0 for m in MODES} for p in PROVINCES}
    for row in fact:
        matrix[province_by_key[int(row[role_key])]][
            mode_by_key[int(row["ModeKey"])]
        ] += int(row["WeightKG"])
    return matrix


def province_month_matrix(fact, dim_city, dim_date):
    """Lab report matrix: WeightKG by origin Province by MonthName."""
    province_by_key = {int(r["CityKey"]): r["Province"] for r in dim_city}
    month_by_key = {int(r["DateKey"]): r["MonthName"] for r in dim_date}
    matrix = defaultdict(int)
    for row in fact:
        matrix[(province_by_key[int(row["OriginCityKey"])],
                month_by_key[int(row["DateKey"])])] += int(row["WeightKG"])
    return [
        {"Province": province, "MonthName": "February",
         "WeightKG": matrix.get((province, "February"), 0)}
        for province in PROVINCES
    ]


def reconcile(tables, origin_matrix):
    fact = tables["FactShipment"]
    dim_city = tables["DimCity"]
    province_by_key = {int(r["CityKey"]): r["Province"] for r in dim_city}

    # Blank rows: count fact keys with no matching dimension row,
    # per dimension (these would surface as blank members in a model).
    key_map = [
        ("DateKey", "DimDate", "DateKey"),
        ("OriginCityKey", "DimCity", "CityKey"),
        ("DestCityKey", "DimCity", "CityKey"),
        ("RouteKey", "DimRoute", "RouteKey"),
        ("ModeKey", "DimMode", "ModeKey"),
        ("StatusKey", "DimStatus", "StatusKey"),
    ]
    unmatched = 0
    for fact_key, dim_name, dim_key in key_map:
        valid = {int(r[dim_key]) for r in tables[dim_name]}
        unmatched += sum(1 for r in fact if int(r[fact_key]) not in valid)

    checks = [
        ("Relationships in the model", 6, len(RELATIONSHIPS)),
        ("Relationships with cardinality * : 1", 6,
         sum(1 for r in RELATIONSHIPS if r["cardinality"] == "* : 1")),
        ("Relationships with cross-filter Single", 6,
         sum(1 for r in RELATIONSHIPS if r["cross_filter"] == "Single")),
        ("Active relationships", 5,
         sum(1 for r in RELATIONSHIPS if r["active"] == "Yes")),
        ("Inactive relationships", 1,
         sum(1 for r in RELATIONSHIPS if r["active"] == "No")),
        ("Rows in FactShipment", 34, len(fact)),
        ("SUM of WeightKG", 578650, sum(int(r["WeightKG"]) for r in fact)),
        ("SUM of FreightCostPKR", 4808000,
         sum(int(r["FreightCostPKR"]) for r in fact)),
        ("Blank rows across all five dimensions", 0, unmatched),
        ("Distinct origin provinces in the fact", 4,
         len({province_by_key[int(r["OriginCityKey"])] for r in fact})),
        ("WeightKG for Sindh origins", 484350,
         sum(origin_matrix["Sindh"].values())),
        ("WeightKG for Punjab origins", 44100,
         sum(origin_matrix["Punjab"].values())),
        ("WeightKG for Balochistan origins", 44100,
         sum(origin_matrix["Balochistan"].values())),
    ]
    return [
        {"check": name, "expected": expected, "actual": actual,
         "result": "pass" if actual == expected else "FAIL"}
        for name, expected, actual in checks
    ]


def make_figures(storage_rows, origin_matrix):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        print("matplotlib not available; skipping figures")
        return

    FIGURES.mkdir(parents=True, exist_ok=True)
    labels = [f"{r['dim_city_rows']:,}" for r in storage_rows]
    x = range(len(storage_rows))
    fig, axis = plt.subplots(figsize=(8.5, 4.6))
    axis.plot(x, [r["flat_raw_bytes"] for r in storage_rows],
              marker="o", label="Flat, raw")
    axis.plot(x, [r["flat_encoded_bytes"] for r in storage_rows],
              marker="o", label="Flat, encoded")
    axis.plot(x, [r["snowflaked_bytes"] for r in storage_rows],
              marker="o", label="Snowflaked (incl. DimProvince)")
    axis.set_yscale("log")
    axis.set_xticks(list(x), labels)
    axis.set_xlabel("Rows in DimCity")
    axis.set_ylabel("Bytes for province/region information (log scale)")
    axis.set_title("Week 4 T3 - storage three ways\n"
                   "At 15 rows the snowflake is larger: saving = -10 bytes")
    axis.grid(True, which="both", alpha=0.3)
    axis.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "storage_three_ways.png", dpi=200)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(7.5, 4.4))
    values = [[origin_matrix[p][m] for m in MODES] for p in PROVINCES]
    image = axis.imshow(values, cmap="Blues")
    axis.set_xticks(range(len(MODES)), MODES)
    axis.set_yticks(range(len(PROVINCES)), PROVINCES)
    axis.set_title("WeightKG by origin province and mode (total 578,650 kg)")
    for i, row in enumerate(values):
        for j, value in enumerate(row):
            axis.text(j, i, f"{value:,}", ha="center", va="center",
                      fontsize=8, color="white" if value > 150000 else "black")
    fig.colorbar(image, ax=axis, shrink=0.85, label="WeightKG")
    fig.tight_layout()
    fig.savefig(FIGURES / "province_mode_matrix.png", dpi=200)
    plt.close(fig)


def main():
    tables = load_star()
    fact, dim_city = tables["FactShipment"], tables["DimCity"]

    dim_city_snow, dim_province, dim_country = build_snowflake(dim_city)
    storage_rows, storage_constants = storage_arithmetic(dim_city, dim_province)
    origin_matrix = province_matrix(fact, dim_city, tables["DimMode"],
                                    "OriginCityKey")
    destination_matrix = province_matrix(fact, dim_city, tables["DimMode"],
                                         "DestCityKey")
    month_matrix = province_month_matrix(fact, dim_city, tables["DimDate"])
    checks = reconcile(tables, origin_matrix)

    hop_rows = [
        {"question": q, "dimensions_touched": dims, "star_joins": star,
         "snowflake_joins": snow,
         "changed": "YES" if star != snow else "no"}
        for q, dims, star, snow in HOP_COUNT
    ]
    star_total = sum(r["star_joins"] for r in hop_rows)
    snow_total = sum(r["snowflake_joins"] for r in hop_rows)
    changed = sum(1 for r in hop_rows if r["changed"] == "YES")
    assert (star_total, snow_total, changed) == (11, 16, 4)

    # Cross-check the derived snowflake against the supplied check files.
    # These files were used only to verify the derivation, not as its source.
    snowflake_matches_check_files = None
    if SNOWFLAKE_CHECK.exists():
        def normalised(rows):
            return sorted(tuple(sorted((k, str(v)) for k, v in r.items()))
                          for r in rows)
        snowflake_matches_check_files = (
            normalised(dim_city_snow)
            == normalised(read_csv(SNOWFLAKE_CHECK / "DimCity_Snowflaked.csv"))
            and normalised(dim_province)
            == normalised(read_csv(SNOWFLAKE_CHECK / "DimProvince.csv"))
            and normalised(dim_country)
            == normalised(read_csv(SNOWFLAKE_CHECK / "DimCountry.csv"))
        )

    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "hop_count.csv",
              ["question", "dimensions_touched", "star_joins",
               "snowflake_joins", "changed"], hop_rows)
    write_csv(OUTPUT / "DimProvince.csv",
              ["ProvinceKey", "ProvinceName", "RegionName", "CountryKey"],
              dim_province)
    write_csv(OUTPUT / "DimCountry.csv",
              ["CountryKey", "CountryName", "RegionGroup"], dim_country)
    write_csv(OUTPUT / "DimCity_Snowflaked.csv",
              ["CityKey", "CityName", "ProvinceKey", "IsPortCity",
               "FacilityType"], dim_city_snow)
    write_csv(OUTPUT / "storage_arithmetic.csv",
              ["dim_city_rows", "flat_raw_bytes", "flat_encoded_bytes",
               "snowflaked_bytes", "saving_encoded_minus_snow_bytes",
               "snow_smaller", "fact_table_bytes",
               "saving_as_percent_of_fact"], storage_rows)
    write_csv(OUTPUT / "relationship_register.csv",
              ["one_side", "many_side", "cardinality", "cross_filter",
               "active", "why"], RELATIONSHIPS)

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
    write_csv(OUTPUT / "matrix_province_month.csv",
              ["Province", "MonthName", "WeightKG"], month_matrix)
    write_csv(OUTPUT / "reconciliation.csv",
              ["check", "expected", "actual", "result"], checks)

    total_weight = sum(int(r["WeightKG"]) for r in fact)
    total_cost = sum(int(r["FreightCostPKR"]) for r in fact)
    verification = {
        "student": "Ahsan Ellahi",
        "roll_number": "F22-022",
        "verdict": "Flatten - keep Province and Region as columns on DimCity",
        "hop_count": {"star_total": star_total, "snowflake_total": snow_total,
                      "extra_joins": snow_total - star_total,
                      "questions_changed": changed},
        "dim_country_rows_excluding_unknown": 1,
        "dim_province_rows_excluding_unknown": 5,
        "storage_constants": storage_constants,
        "storage_rows": storage_rows,
        "saving_at_15_rows_bytes":
            storage_rows[0]["saving_encoded_minus_snow_bytes"],
        "saving_at_50m_rows_percent_of_fact":
            storage_rows[-1]["saving_as_percent_of_fact"],
        "fact_rows": len(fact),
        "total_weight_kg": total_weight,
        "total_freight_pkr": total_cost,
        "cost_per_kg": round(total_cost / total_weight, 4),
        "origin_province_totals_kg": {
            p: sum(origin_matrix[p].values()) for p in PROVINCES
        },
        "destination_province_totals_kg": {
            p: sum(destination_matrix[p].values()) for p in PROVINCES
        },
        "snowflake_matches_supplied_check_files": snowflake_matches_check_files,
        "checks_passing": f"{sum(1 for c in checks if c['result'] == 'pass')} / 13",
        "checks": checks,
    }
    (OUTPUT / "verification.json").write_text(
        json.dumps(verification, indent=2) + "\n", encoding="utf-8"
    )
    make_figures(storage_rows, origin_matrix)

    print("PakFreight Week 4 dimensional modeling - Ahsan Ellahi (F22-022)")
    print(f"Hop count: star {star_total} joins, snowflake {snow_total} joins, "
          f"{changed} of 8 questions change")
    print("Storage (DimCity rows: flat raw / flat encoded / snowflaked / saving):")
    for row in storage_rows:
        print(f"  {row['dim_city_rows']:>10,}: {row['flat_raw_bytes']:,} / "
              f"{row['flat_encoded_bytes']:,} / {row['snowflaked_bytes']:,} / "
              f"{row['saving_encoded_minus_snow_bytes']:,} bytes "
              f"({row['saving_as_percent_of_fact']:.4f}% of fact)")
    print("Finding: at 15 rows the snowflake is LARGER by 10 bytes "
          "(saving = -10); per-row saving once encoded is 4 bytes.")
    print(f"FactShipment: {len(fact)} rows, {total_weight:,} kg, "
          f"PKR {total_cost:,}, cost per kg {total_cost / total_weight:.4f}")
    print("Origin province totals (kg):", verification["origin_province_totals_kg"])
    for check in checks:
        print(f"  [{check['result']}] {check['check']}: "
              f"expected {check['expected']}, actual {check['actual']}")
    print(f"Reconciliation: {verification['checks_passing']}")
    assert all(c["result"] == "pass" for c in checks), "Reconciliation failed"
    assert storage_rows[0]["saving_encoded_minus_snow_bytes"] == -10


if __name__ == "__main__":
    main()
