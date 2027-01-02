#!/usr/bin/env python3
"""
Week 7 - Integration, History & OLAP (PakFreight)
Ahsan Ellahi, roll F22-022.  Python (pandas-free) track: standard library
plus openpyxl for the rail workbook.  No .pbix is produced; this script is
the submitted pipeline (see README.md).

Four April sources in (marine CSV, rail XLSX, road CSV, ShaheenEx courier
JSON), five tables out (FactShipment_April, RejectLog_April, DimCustomer
Type 2, DimDate extended to April, FactShipment_FebToApril), plus the two
grown dimensions DimMode and DimRoute.  February and March fact rows are
carried forward byte-for-byte in value: loading April must not move a
published number, and March Punjab must still read 7,566,850 kg.

Every transform step is named (Step 01 ... Step 14).  The script is
idempotent: it always rebuilds from the provided data/ folder and
overwrites its outputs, so a second run still produces 1,700 April rows
and 47 DimCustomer rows, never 3,400 / 53.

Usage (relative paths only):
    python3 W7_F22-022.py [--data-dir data] [--output-dir .]
Defaults: data/ beside this script; outputs beside this script.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    import openpyxl
except ImportError:  # pragma: no cover
    sys.exit("openpyxl is required for rail_april.xlsx: pip install openpyxl")

CAPACITY_KG = {"Marine": 25_000, "Rail": 35_000, "Road": 8_000, "Courier": 8_000}
MODE_KEY = {"Marine": 1, "Rail": 2, "Road": 3, "Courier": 4}
APRIL_START, APRIL_END = date(2026, 4, 1), date(2026, 4, 30)
FACT_COLUMNS = ["ShipmentKey", "DateKey", "OriginCityKey", "DestCityKey",
                "RouteKey", "ModeKey", "StatusKey", "CustomerKey",
                "ShipmentID", "WeightKG", "FreightCostPKR"]


# ---------------------------------------------------------------- helpers
def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def as_number(value):
    """Return float(value) for a genuinely numeric cell, else None.

    Text such as 'approx 7000', 'TBC', '--', '7.2 kg', 'see invoice',
    blank and JSON null are not numbers and must not be guessed at.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
        return float(value.strip())
    return None


def as_int_if_whole(value):
    number = float(value)
    return int(number) if number.is_integer() else number


def parse_ship_date(value, source):
    """Step: parse each source's date form; truncate timestamps to the day."""
    if isinstance(value, datetime):
        return value.date()
    if not isinstance(value, str):
        return None
    text = value.strip()
    formats = {"Marine": ["%d/%m/%Y"], "Road": ["%Y-%m-%d"],
               "Rail": ["%d/%m/%Y", "%Y-%m-%d"]}.get(source, [])
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    if source == "Courier":
        try:  # booked_at carries a +05:00 offset; keep the local day
            return datetime.fromisoformat(text).date()
        except ValueError:
            return None
    return None


# ------------------------------------------------- Step 01-04: extract/shape
def extract_marine(data_dir):
    """Step 01 - Extract marine_april.csv unchanged (kg, dd/MM/yyyy text)."""
    rows = []
    for line, raw in enumerate(read_csv(data_dir / "april" / "marine_april.csv"), start=2):
        rows.append({
            "SourceMode": "Marine", "SourceFile": "april/marine_april.csv",
            "SourceLocator": f"line {line}",
            "ShipmentID_raw": raw["Shipment_ID"], "ShipDate_raw": raw["Ship_Date"],
            "OriginCity_raw": raw["Origin_Port"], "DestCity_raw": raw["Dest_Port"],
            "Weight_raw": raw["Weight_KG"], "Weight_unit": "kg",
            "FreightCostPKR_raw": raw["Cost_PKR"], "Status_raw": raw["Status"],
            "CustomerID_raw": raw["Customer_Ref"],
        })
    return rows


def extract_rail(data_dir):
    """Step 02 - Extract rail_april.xlsx: skip 2 title rows, keep METRIC TONNES.

    The RL- prefix is missing in the file; restoring it is a transform
    (Step 06), not an extract correction, so staging keeps the bare number.
    """
    workbook = openpyxl.load_workbook(
        data_dir / "april" / "rail_april.xlsx", data_only=True, read_only=True)
    sheet = workbook.active
    rows = []
    header = None
    for line, values in enumerate(sheet.iter_rows(values_only=True), start=1):
        if line <= 2:
            continue  # title rows are structural, not consignments
        if line == 3:
            header = list(values)
            continue
        raw = dict(zip(header, values))
        rows.append({
            "SourceMode": "Rail", "SourceFile": "april/rail_april.xlsx",
            "SourceLocator": f"Consignments row {line}",
            "ShipmentID_raw": raw["consignment_no"], "ShipDate_raw": raw["date"],
            "OriginCity_raw": raw["from_station"], "DestCity_raw": raw["to_station"],
            "Weight_raw": raw["net_tons"], "Weight_unit": "metric tonnes",
            "FreightCostPKR_raw": raw["freight_charges"],
            "Status_raw": raw["consignment_status"],
            "CustomerID_raw": raw["customer_code"],
        })
    workbook.close()
    return rows


def extract_road(data_dir):
    """Step 03 - Extract road_april.csv; drop 2 structural rows at extract.

    The blank line and the TOTAL footer are not shipments (no ID, date or
    customer; loading the footer would double-count the file).  The footer
    is kept only as a control total and checked against the rows above it.
    """
    rows, structural = [], 0
    footer = None
    for line, raw in enumerate(read_csv(data_dir / "april" / "road_april.csv"), start=2):
        if not any((value or "").strip() for value in raw.values()):
            structural += 1
            continue
        if (raw["trip_id"] or "").strip().upper() == "TOTAL":
            structural += 1
            footer = raw
            continue
        rows.append({
            "SourceMode": "Road", "SourceFile": "april/road_april.csv",
            "SourceLocator": f"line {line}",
            "ShipmentID_raw": raw["trip_id"], "ShipDate_raw": raw["trip_date"],
            "OriginCity_raw": raw["from_city"], "DestCity_raw": raw["to_city"],
            "Weight_raw": raw["weight_kg"], "Weight_unit": "kg",
            "FreightCostPKR_raw": raw["cost_pkr"], "Status_raw": raw["status"],
            "CustomerID_raw": raw["customer_id"],
        })
    if footer is not None:
        weight = sum(as_number(r["Weight_raw"]) or 0 for r in rows)
        cost = sum(as_number(r["FreightCostPKR_raw"]) or 0 for r in rows)
        assert weight == float(footer["weight_kg"]), "road TOTAL weight control failed"
        assert cost == float(footer["cost_pkr"]), "road TOTAL cost control failed"
    return rows, structural


def extract_courier(data_dir):
    """Step 04 - Extract courier_april.json: flatten nested objects only.

    Grams stay grams, status stays an integer code and booked_at stays a
    timestamp until the transform layer.  The locator keeps both the array
    index and the consignment ID, because an index alone breaks if the
    carrier re-issues the file in a different order.
    """
    payload = json.loads((data_dir / "april" / "courier_april.json")
                         .read_text(encoding="utf-8"))
    rows = []
    for index, raw in enumerate(payload["consignments"]):
        rows.append({
            "SourceMode": "Courier", "SourceFile": "april/courier_april.json",
            "SourceLocator": f"consignments[{index}] ({raw.get('consignment') or 'blank ID'})",
            "ShipmentID_raw": raw.get("consignment"),
            "ShipDate_raw": raw.get("booked_at"),
            "OriginCity_raw": (raw.get("pickup") or {}).get("city"),
            "DestCity_raw": (raw.get("dropoff") or {}).get("city"),
            "Weight_raw": raw.get("weight_grams"), "Weight_unit": "grams",
            "FreightCostPKR_raw": (raw.get("charge") or {}).get("amount"),
            "Status_raw": raw.get("status_code"),
            "CustomerID_raw": (raw.get("customer") or {}).get("ref"),
        })
    return rows


# ------------------------------------------------------- reference lookups
def build_lookups(data_dir):
    """Step 05 - Load conformed lookups (alias map, customer registry)."""
    city_key = {row["RawSpelling"]: int(row["CityKey"])
                for row in read_csv(data_dir / "alias_lookup.csv")}
    dim_customer = read_csv(data_dir / "carryforward" / "DimCustomer.csv")
    # Duplicate registry rows (CU-901..CU-906) are the same 40 businesses:
    # each duplicate name appears in the canonical row's RawAliases.
    alias_name_to_id = {}
    for row in dim_customer:
        if row["CustomerID"]:
            for alias in row["RawAliases"].split(" | "):
                alias_name_to_id[alias] = row["CustomerID"]
    canonical_customer = {row["CustomerID"]: row["CustomerID"]
                          for row in dim_customer if row["CustomerID"]}
    for row in read_csv(data_dir / "customers_master.csv"):
        if row["CustomerID"] not in canonical_customer:
            assert row["CustomerName"] in alias_name_to_id, row
            canonical_customer[row["CustomerID"]] = alias_name_to_id[row["CustomerName"]]
    return city_key, canonical_customer, dim_customer


# ------------------------------------------------------------- transforms
def transform_row(row, city_key, canonical_customer):
    """Steps 06-09 - Conform one staging row onto the nine-column contract."""
    # Step 06: ShipmentID - trim, upper case, restore the rail RL- prefix.
    raw_id = "" if row["ShipmentID_raw"] is None else str(row["ShipmentID_raw"]).strip().upper()
    if row["SourceMode"] == "Rail" and raw_id and not raw_id.startswith("RL-"):
        raw_id = "RL-" + raw_id
    row["ShipmentID"] = raw_id
    # Step 07: ShipDate - parse the source format, truncate to the day.
    row["ShipDate"] = parse_ship_date(row["ShipDate_raw"], row["SourceMode"])
    # Step 08: WeightKG - unit conversion lives here, in the transform
    # layer (rail tonnes x1000, courier grams /1000), never in extract,
    # so a re-run can never convert an already-converted value twice.
    weight = as_number(row["Weight_raw"])
    if weight is not None:
        if row["Weight_unit"] == "metric tonnes":
            weight *= 1000
        elif row["Weight_unit"] == "grams":
            weight /= 1000
    row["WeightKG"] = weight
    row["FreightCostPKR"] = as_number(row["FreightCostPKR_raw"])
    # Step 09: conform city / status / customer; unresolved -> Unknown -1.
    row["OriginCityKey"] = city_key.get(row["OriginCity_raw"], -1)
    row["DestCityKey"] = city_key.get(row["DestCity_raw"], -1)
    status_text = str(row["Status_raw"]).strip().lower()
    row["StatusKey"] = {"delivered": 1, "in transit": 2, "delayed": 3,
                        "1": 1, "2": 2, "3": 3}.get(status_text, -1)
    customer_raw = row["CustomerID_raw"]
    customer_raw = customer_raw.strip() if isinstance(customer_raw, str) else customer_raw
    row["CustomerID"] = canonical_customer.get(customer_raw)  # None -> Unknown
    return row


def reject_reason(row):
    """Step 10 - Reject only what cannot be loaded at all.

    A negative cost is a credit note and loads; a negative weight cannot
    exist and rejects.  Unresolved city/status/customer lookups are NOT
    rejects: they route to the Unknown member at -1 and are counted.
    """
    if not row["ShipmentID"]:
        return "BLANK_SHIPMENT_ID", "ShipmentID is blank; the row has no grain identity."
    if row["ShipDate"] is None or not (APRIL_START <= row["ShipDate"] <= APRIL_END):
        return ("INVALID_OR_OUT_OF_PERIOD_DATE",
                f"ShipDate {row['ShipDate_raw']!r} does not parse to a date in April 2026.")
    if row["WeightKG"] is None:
        return ("WEIGHT_NOT_NUMERIC",
                f"Weight {row['Weight_raw']!r} ({row['Weight_unit']}) is text/null, not a number.")
    if row["WeightKG"] <= 0:
        return ("WEIGHT_NOT_POSITIVE",
                f"Weight {row['WeightKG']:,.0f} kg is not greater than zero.")
    if row["WeightKG"] > CAPACITY_KG[row["SourceMode"]]:
        return ("WEIGHT_OVER_MODE_CAPACITY",
                f"Weight {row['WeightKG']:,.0f} kg exceeds the {row['SourceMode']} "
                f"limit of {CAPACITY_KG[row['SourceMode']]:,} kg.")
    if row["FreightCostPKR"] is None:
        return ("COST_BLANK_OR_NOT_NUMERIC",
                f"FreightCostPKR {row['FreightCostPKR_raw']!r} is blank or text.")
    return None


def raw_record_json(row):
    """The contract-shaped raw values, in source units, for re-submission."""
    def plain(value):
        return value.isoformat() if isinstance(value, (date, datetime)) else value
    return json.dumps({
        "ShipmentID": plain(row["ShipmentID_raw"]),
        "ShipDate": plain(row["ShipDate_raw"]),
        "OriginCity": row["OriginCity_raw"], "DestCity": row["DestCity_raw"],
        "Weight": plain(row["Weight_raw"]), "WeightUnit": row["Weight_unit"],
        "FreightCostPKR": plain(row["FreightCostPKR_raw"]),
        "Status": plain(row["Status_raw"]), "CustomerID": row["CustomerID_raw"],
        "SourceMode": row["SourceMode"],
    }, ensure_ascii=False, sort_keys=True)


# ------------------------------------------------------------ dimensions
def build_dim_customer(data_dir, dim_customer_carryforward):
    """Step 11 - DimCustomer as Type 2: ValidFrom/ValidTo/RowIsCurrent.

    All six effective-dated April changes get a new version row with a new
    surrogate CustomerKey and the same CustomerID (47 rows, 41 current).
    The old version is closed the day before the effective date, so March
    facts keep pointing at the old key and published March province totals
    do not move.  Rebuilt from the carry-forward file on every run, so a
    second run cannot append a second set of versions.
    """
    city_province = {row["CityName"]: row["Province"]
                     for row in read_csv(data_dir / "dims" / "DimCity.csv")
                     if row["CityName"] != "Unknown"}
    changes = read_csv(data_dir / "customer_changes.csv")
    by_id = {row["CustomerID"]: dict(row) for row in dim_customer_carryforward
             if row["CustomerID"]}
    unknown = next(dict(row) for row in dim_customer_carryforward
                   if row["CustomerKey"] == "-1")
    next_key = max(int(row["CustomerKey"]) for row in by_id.values()) + 1
    new_versions = []
    for change in changes:
        old = by_id[change["CustomerID"]]
        effective = datetime.strptime(change["EffectiveDate"], "%Y-%m-%d").date()
        old["ValidTo"] = (effective - timedelta(days=1)).isoformat()
        old["RowIsCurrent"] = "No"
        new = dict(old)
        new["CustomerKey"] = str(next_key)
        next_key += 1
        new["ValidFrom"] = effective.isoformat()
        new["ValidTo"] = "9999-12-31"
        new["RowIsCurrent"] = "Yes"
        if change["Attribute"] == "City":
            new["HQCity"] = change["NewValue"]
            new["HQProvince"] = city_province[change["NewValue"]]
        elif change["Attribute"] == "Sector":
            new["Sector"] = change["NewValue"]
        elif change["Attribute"] == "CustomerName":
            new["CustomerName"] = change["NewValue"]
            if change["NewValue"] not in new["RawAliases"]:
                new["RawAliases"] = new["RawAliases"] + " | " + change["NewValue"]
        new_versions.append(new)
    rows = []
    for row in list(by_id.values()) + new_versions:
        row.setdefault("ValidFrom", row["SignedUp"])
        row.setdefault("ValidTo", "9999-12-31")
        row.setdefault("RowIsCurrent", "Yes")
        rows.append(row)
    unknown.update({"ValidFrom": "", "ValidTo": "9999-12-31", "RowIsCurrent": "Yes"})
    rows.append(unknown)
    rows.sort(key=lambda r: (int(r["CustomerKey"]) == -1, int(r["CustomerKey"])))
    columns = ["CustomerKey", "CustomerID", "CustomerName", "HQCity", "HQProvince",
               "Sector", "SignedUp", "RawAliases", "ValidFrom", "ValidTo", "RowIsCurrent"]
    return [{column: row.get(column, "") for column in columns} for row in rows]


def customer_key_lookup(dim_customer_rows):
    """CustomerID + shipment date -> CustomerKey (the Type 2 lookup)."""
    versions = defaultdict(list)
    for row in dim_customer_rows:
        if row["CustomerID"]:
            versions[row["CustomerID"]].append(row)

    def lookup(customer_id, ship_date):
        if not customer_id:
            return -1
        for version in versions[customer_id]:
            valid_from = version["ValidFrom"] or "1900-01-01"
            if valid_from <= ship_date.isoformat() <= version["ValidTo"]:
                return int(version["CustomerKey"])
        raise AssertionError(f"no DimCustomer version for {customer_id} on {ship_date}")

    return lookup


def build_dim_date(data_dir):
    """Step 12 - Extend DimDate from Q1 (90 rows) through April (120 rows)."""
    rows = read_csv(data_dir / "dims" / "DimDate.csv")
    existing = {row["FullDate"] for row in rows}
    day = date(2026, 4, 1)
    while day <= APRIL_END:
        if day.isoformat() not in existing:
            rows.append({
                "DateKey": day.strftime("%Y%m%d"), "FullDate": day.isoformat(),
                "Year": day.year, "Quarter": 2, "MonthNumber": day.month,
                "MonthName": day.strftime("%B"), "DayOfMonth": day.day,
                # DayOfWeek follows the carried-forward convention: Sunday=1.
                "DayOfWeek": day.isoweekday() % 7 + 1,
                "DayName": day.strftime("%A"),
                "IsWeekend": "Yes" if day.isoweekday() >= 6 else "No",
                "IsHoliday": "No",
            })
        day += timedelta(days=1)
    rows.sort(key=lambda r: r["FullDate"])
    return rows


def build_dim_mode(data_dir):
    """Step 13a - DimMode grows by insert: Courier is a new mode, not a change."""
    rows = read_csv(data_dir / "dims" / "DimMode.csv")
    if not any(row["ModeName"] == "Courier" for row in rows):
        unknown = [row for row in rows if row["ModeKey"] == "-1"]
        rows = [row for row in rows if row["ModeKey"] != "-1"] + [{
            "ModeKey": "4", "ModeName": "Courier",
            "Carrier": "ShaheenEx Courier Services",
            "TonnageClass": "Parcel / subcontracted truck (up to 8 t)",
            "CostProfile": "High cost / fast", "IsContainerised": "No",
        }] + unknown
    return rows


def build_dim_route(data_dir, april_rows):
    """Step 13b - DimRoute grows by insert: four April lanes Week 4 never saw.

    Lanes are added only for resolved city pairs; the 18 rows with an
    unresolved city stay on RouteKey -1 because their lane is unknown,
    not because a lane is missing.
    """
    rows = read_csv(data_dir / "dims" / "DimRoute.csv")
    city_name = {int(row["CityKey"]): row["CityName"]
                 for row in read_csv(data_dir / "dims" / "DimCity.csv")}
    lanes = {(int(row["OriginCityKey"]), int(row["DestCityKey"])): int(row["RouteKey"])
             for row in rows if row["RouteKey"] != "-1"}
    corridor = {(12, 3): ("North-South Trunk", "500-1,000 km"),
                (11, 1): ("Sindh Local", "under 500 km"),
                (3, 4): ("Punjab Local", "under 500 km"),
                (9, 3): ("Punjab Local", "under 500 km")}
    missing = sorted({(row["OriginCityKey"], row["DestCityKey"]) for row in april_rows
                      if -1 not in (row["OriginCityKey"], row["DestCityKey"])
                      and (row["OriginCityKey"], row["DestCityKey"]) not in lanes})
    unknown = [row for row in rows if row["RouteKey"] == "-1"]
    rows = [row for row in rows if row["RouteKey"] != "-1"]
    next_key = max(lanes.values()) + 1
    for origin, dest in missing:
        name, band = corridor.get((origin, dest), ("April lane", "under 500 km"))
        rows.append({
            "RouteKey": str(next_key), "OriginCityKey": str(origin),
            "DestCityKey": str(dest),
            "RouteName": f"{city_name[origin]} -> {city_name[dest]}",
            "Corridor": name, "DistanceBand": band,
        })
        lanes[(origin, dest)] = next_key
        next_key += 1
    return rows + unknown, lanes


# ------------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    script_dir = Path(__file__).resolve().parent
    parser.add_argument("--data-dir", type=Path, default=script_dir / "data")
    parser.add_argument("--output-dir", type=Path, default=script_dir)
    args = parser.parse_args()
    data_dir, output_dir = args.data_dir, args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    marine = extract_marine(data_dir)
    rail = extract_rail(data_dir)
    road, structural = extract_road(data_dir)
    courier = extract_courier(data_dir)
    staging = marine + rail + road + courier
    print("Ladder - as extracted (source units; SUM skips text/null cells):")
    for name, part, unit in [("marine_april.csv", marine, "kg"),
                             ("rail_april.xlsx", rail, "metric tonnes"),
                             ("road_april.csv", road, "kg"),
                             ("courier_april.json", courier, "grams")]:
        weight = sum(as_number(r["Weight_raw"]) or 0 for r in part)
        cost = sum(as_number(r["FreightCostPKR_raw"]) or 0 for r in part)
        print(f"  {name:<20} rows={len(part):>5}  SUM(weight)={weight:>14,.2f} {unit}"
              f"  SUM(cost)=PKR {cost:>13,.0f}")
    print(f"  structural rows removed at extract (road blank + TOTAL): {structural}")
    print(f"  staging, all four appended: {len(staging)} rows")

    city_key, canonical_customer, dim_customer_cf = build_lookups(data_dir)
    for row in staging:
        transform_row(row, city_key, canonical_customer)

    # Step 10 (applied): split rejects from loadable rows.
    rejects, loadable = [], []
    for row in staging:
        reason = reject_reason(row)
        if reason:
            rejects.append((row, reason))
        else:
            loadable.append(row)

    # Step 14a: same ShipmentID twice in the same file (after trim/upper)
    # is one shipment filed twice - keep the first occurrence.
    seen, after_same_id, removed_same_id = set(), [], []
    for row in loadable:
        key = (row["SourceMode"], row["ShipmentID"])
        if key in seen:
            removed_same_id.append(row)
        else:
            seen.add(key)
            after_same_id.append(row)

    # Step 14b: cross-carrier duplicates.  The business key (date, lane,
    # weight, customer, cost) is scoped to Road-vs-Courier pairs only:
    # ShaheenEx sub-contracts PakFreight trucks, so the same consignment
    # is filed by both carriers and the courier copy is removed.  The
    # same key inside one mode is two genuine shipments and both load.
    def business_key(row):
        return (row["ShipDate"], row["OriginCityKey"], row["DestCityKey"],
                row["WeightKG"], row["CustomerID"], row["FreightCostPKR"])

    road_keys = {business_key(row) for row in after_same_id
                 if row["SourceMode"] == "Road" and row["CustomerID"]}
    april, removed_cross = [], []
    for row in after_same_id:
        if (row["SourceMode"] == "Courier" and row["CustomerID"]
                and business_key(row) in road_keys):
            removed_cross.append(row)
        else:
            april.append(row)
    removed = removed_same_id + removed_cross
    print(f"  rejected: {len(rejects)}  removed same-ID: {len(removed_same_id)}"
          f"  removed cross-carrier: {len(removed_cross)}  loaded: {len(april)}")
    assert len(staging) - len(april) - len(rejects) - len(removed) == 0, "identity failed"

    # Dimensions first, because April keys depend on them.
    dim_customer = build_dim_customer(data_dir, dim_customer_cf)
    dim_date = build_dim_date(data_dir)
    dim_mode = build_dim_mode(data_dir)
    dim_route, lanes = build_dim_route(data_dir, april)
    lookup_customer_key = customer_key_lookup(dim_customer)

    feb = read_csv(data_dir / "carryforward" / "FactShipment_Feb.csv")
    march = read_csv(data_dir / "carryforward" / "FactShipment_March.csv")
    next_shipment_key = max(int(row["ShipmentKey"]) for row in feb + march) + 1

    april_sorted = sorted(april, key=lambda r: (r["ShipDate"], MODE_KEY[r["SourceMode"]],
                                                r["ShipmentID"]))
    april_fact = []
    for row in april_sorted:
        april_fact.append({
            "ShipmentKey": next_shipment_key,
            "DateKey": int(row["ShipDate"].strftime("%Y%m%d")),
            "OriginCityKey": row["OriginCityKey"], "DestCityKey": row["DestCityKey"],
            "RouteKey": lanes.get((row["OriginCityKey"], row["DestCityKey"]), -1),
            "ModeKey": MODE_KEY[row["SourceMode"]], "StatusKey": row["StatusKey"],
            "CustomerKey": lookup_customer_key(row["CustomerID"], row["ShipDate"]),
            "ShipmentID": row["ShipmentID"],
            "WeightKG": as_int_if_whole(row["WeightKG"]),
            "FreightCostPKR": as_int_if_whole(row["FreightCostPKR"]),
        })
        next_shipment_key += 1

    reject_rows = [{
        "RejectID": index + 1, "SourceFile": row["SourceFile"],
        "SourceLocator": row["SourceLocator"],
        "ShipmentID_Raw": "" if row["ShipmentID_raw"] is None else row["ShipmentID_raw"],
        "ReasonCode": code, "ReasonDetail": detail,
        "RawRecord": raw_record_json(row),
    } for index, (row, (code, detail)) in enumerate(rejects)]

    integrated = [{column: row[column] for column in FACT_COLUMNS} for row in feb + march]
    integrated += april_fact

    write_csv(output_dir / "FactShipment_April.csv", FACT_COLUMNS, april_fact)
    write_csv(output_dir / "RejectLog_April.csv",
              ["RejectID", "SourceFile", "SourceLocator", "ShipmentID_Raw",
               "ReasonCode", "ReasonDetail", "RawRecord"], reject_rows)
    write_csv(output_dir / "DimCustomer.csv", list(dim_customer[0]), dim_customer)
    write_csv(output_dir / "FactShipment_FebToApril.csv", FACT_COLUMNS, integrated)
    write_csv(output_dir / "DimDate.csv", list(dim_date[0]), dim_date)
    write_csv(output_dir / "DimMode.csv", list(dim_mode[0]), dim_mode)
    write_csv(output_dir / "DimRoute.csv", list(dim_route[0]), dim_route)

    # ------------------------------------------------ twelve checks (T8)
    def total(rows, column):
        return sum(float(row[column]) for row in rows)

    province_by_customer_key = {int(row["CustomerKey"]): row["HQProvince"]
                                for row in dim_customer}
    march_punjab = sum(float(row["WeightKG"]) for row in march
                       if province_by_customer_key[int(row["CustomerKey"])] == "Punjab")
    checks = [
        ("1 staging rows", len(staging), 1805),
        ("2 RejectLog_April rows", len(reject_rows), 35),
        ("3 duplicates removed", len(removed), 70),
        ("4 FactShipment_April rows", len(april_fact), 1700),
        ("5 April SUM(WeightKG)", total(april_fact, "WeightKG"), 17_915_700),
        ("6 April SUM(FreightCostPKR)", total(april_fact, "FreightCostPKR"), 158_037_000),
        ("7 April Unknown city rows",
         sum(1 for r in april_fact if -1 in (r["OriginCityKey"], r["DestCityKey"])), 18),
        ("8 April Unknown status rows",
         sum(1 for r in april_fact if r["StatusKey"] == -1), 9),
        ("9 April Unknown customer rows",
         sum(1 for r in april_fact if r["CustomerKey"] == -1), 11),
        ("10 DimCustomer rows (all versions)", len(dim_customer), 47),
        ("11 DimDate rows", len(dim_date), 120),
        ("12 Punjab, March, integrated model", march_punjab, 7_566_850),
    ]
    print("\nT8 checks:")
    for name, actual, expected in checks:
        status = "pass" if actual == expected else "FIX"
        print(f"  check {name:<38} actual={actual:>14,.0f} expected={expected:>14,.0f} {status}")
        assert actual == expected, f"check failed: {name}"

    # Extra guards from the lab definition of done.
    assert len(integrated) == 2934
    assert total(integrated, "WeightKG") == 36_036_400
    assert total(integrated, "FreightCostPKR") == 309_882_000
    assert sum(1 for r in april_fact if float(r["FreightCostPKR"]) < 0) == 3
    assert sum(1 for r in integrated if int(r["CustomerKey"]) == -1) == 45
    assert sum(1 for r in dim_customer if r["RowIsCurrent"] == "Yes") == 41
    assert len({r["CustomerID"] for r in dim_customer if r["CustomerID"]}) == 40
    assert Counter(r["SourceMode"] for r in april) == {
        "Marine": 240, "Rail": 300, "Road": 700, "Courier": 460}
    print("\nIdentity: 1,805 = 1,700 + 35 + 70.  Feb-Apr: 2,934 rows, "
          "36,036,400 kg, PKR 309,882,000.  All 12 checks pass.")


if __name__ == "__main__":
    main()
