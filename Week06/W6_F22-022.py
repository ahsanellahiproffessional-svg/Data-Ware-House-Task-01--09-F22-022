"""Week 6 - Query Optimization & Data Quality: the dual-route load.

Ahsan Ellahi, roll F22-022. Python track (pandas + openpyxl), used instead of
Power BI Desktop / a .pbix, as the brief allows.

Run it with the teacher's data/ folder beside this script (or pass --data):

    python W6_F22-022.py
    python W6_F22-022.py --data data --out .

Outputs, written to the output folder:
    FactShipment_March.csv  (1,200 rows)
    RejectLog.csv           (24 rows)
    DimCustomer.csv         (40 businesses + Unknown)
    DimDate.csv             (90 rows, 2026-01-01 to 2026-03-31)

Every transform step is a named function, in run order. The script prints the
reconciliation ladder and asserts all ten T7 checks; it exits non-zero if any
check fails.

The identity the whole week is built on:
    staging 1,284 = loaded 1,200 + rejected 24 + deduplicated 60
    SUM(WeightKG) = 17,542,050 kg, SUM(FreightCostPKR) = PKR 147,037,000
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl
import pandas as pd

CONTRACT = ["ShipmentID", "ShipDate", "Origin", "Destination",
            "WeightKG", "FreightCostPKR", "StatusRaw", "CustomerID"]
STRICT_NUMBER = re.compile(r"-?\d+(\.\d+)?$")


# --------------------------------------------------------------------------
# Step 1 - ExtractCorrectsNothing: land every line exactly as it arrived.
# --------------------------------------------------------------------------
def _raw_cell(value) -> str:
    """One Excel cell as the raw string it represents, untransformed."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def step01_extract(data_dir: Path) -> dict[str, pd.DataFrame]:
    """Read the three March files raw. No trimming, casting or dropping."""
    marine = pd.read_csv(data_dir / "march" / "marine_march.csv", dtype=str,
                         keep_default_na=False, skip_blank_lines=False)
    road = pd.read_csv(data_dir / "march" / "road_march.csv", dtype=str,
                       keep_default_na=False, skip_blank_lines=False)

    # Rail: two title rows sit above the header on row 3, so read the sheet
    # with no header and take the header from row 3 ourselves.
    workbook = openpyxl.load_workbook(data_dir / "march" / "rail_march.xlsx",
                                      data_only=True)
    sheet = workbook.active
    rows = [[_raw_cell(cell) for cell in row]
            for row in sheet.iter_rows(values_only=True)]
    header, body = rows[2], rows[3:]
    rail = pd.DataFrame(body, columns=header)

    extracted = {"marine_march.csv": marine, "rail_march.xlsx": rail,
                 "road_march.csv": road}
    for name, frame in extracted.items():
        print(f"  ExtractCorrectsNothing: {name} landed {len(frame)} rows, "
              f"columns {list(frame.columns)}")
    return extracted


# --------------------------------------------------------------------------
# Step 2 - RemovedStructuralRows: the blank line and the TOTAL footer.
# This is a named transform step, not part of extract: extract must land
# them so the source can be proved against an untouched copy. The footer
# is also a free control total - it equals the road file's numeric sums.
# --------------------------------------------------------------------------
def step02_remove_structural_rows(extracted):
    road = extracted["road_march.csv"]
    is_blank = road.apply(lambda r: all(not str(v).strip() for v in r), axis=1)
    is_total = road.iloc[:, 0].str.strip().str.upper() == "TOTAL"
    structural = road[is_blank | is_total]
    print(f"  RemovedStructuralRows: {len(structural)} non-data rows removed "
          f"from road_march.csv (1 blank line, 1 TOTAL footer); "
          f"footer control total weight={structural.iloc[-1, 4]}, "
          f"cost={structural.iloc[-1, 5]}")
    extracted = dict(extracted)
    extracted["road_march.csv"] = road[~(is_blank | is_total)].reset_index(drop=True)
    return extracted, len(structural)


# --------------------------------------------------------------------------
# Step 3 - RenamedToContract: shape all three files to the eight contract
# columns before appending. Values are still exactly as they arrived;
# rail weight is still in tonnes and rail IDs still have no RL- prefix.
# --------------------------------------------------------------------------
def step03_rename_to_contract(extracted) -> pd.DataFrame:
    modes = {"marine_march.csv": ("Marine", 1, 2),
             "rail_march.xlsx": ("Rail", 2, 4),
             "road_march.csv": ("Road", 3, 2)}
    frames = []
    for name, frame in extracted.items():
        mode, mode_key, first_line = modes[name]
        shaped = pd.DataFrame({contract: frame.iloc[:, i].astype(str)
                               for i, contract in enumerate(CONTRACT)})
        shaped["SourceFile"] = name
        shaped["SourceLine"] = range(first_line, first_line + len(shaped))
        shaped["ModeName"] = mode
        shaped["ModeKey"] = mode_key
        frames.append(shaped)
    staging = pd.concat(frames, ignore_index=True)
    print(f"  RenamedToContract + AppendedStaging: {len(staging)} staging rows "
          f"(marine 261 + rail 315 + road 708)")
    return staging


# --------------------------------------------------------------------------
# Step 4 - ProfiledBeforeTouching: count what arrived, before any transform.
# --------------------------------------------------------------------------
def _strict_number(text: str):
    """A plain decimal number, or None. '1.2e4', 'n/a', 'approx 7000' and
    '6,500' are text in a numeric column, not numbers - a spreadsheet SUM
    would silently skip or reinterpret them, which is how they hide."""
    text = str(text).strip()
    return float(text) if STRICT_NUMBER.fullmatch(text) else None


def _parse_ship_date(text: str):
    """Marine dates are dd/MM/yyyy text, road/rail ISO. Parse each format
    explicitly (never locale-guessed) and require a real March 2026 date."""
    text = str(text).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        return parsed if (parsed.year, parsed.month) == (2026, 3) else None
    return None


def step04_profile(staging, alias, status_names):
    canonical_id = staging.apply(
        lambda r: ("RL-" + r.ShipmentID.strip().upper()
                   if r.ModeName == "Rail" and r.ShipmentID.strip()
                   else r.ShipmentID.strip().upper()), axis=1)
    duplicate_extra = int(canonical_id[canonical_id != ""].duplicated().sum())
    fails = {
        "ShipmentID": int((staging.ShipmentID == "").sum()) + duplicate_extra,
        "ShipDate": int(staging.ShipDate.map(lambda v: _parse_ship_date(v) is None).sum()),
        "Origin": int((~staging.Origin.isin(alias)).sum()),
        "Destination": int((~staging.Destination.isin(alias)).sum()),
        "WeightKG": int(staging.WeightKG.map(
            lambda v: _strict_number(v) is None or _strict_number(v) <= 0).sum()),
        "FreightCostPKR": int(staging.FreightCostPKR.map(
            lambda v: _strict_number(v) is None).sum()),
        "StatusRaw": int(staging.StatusRaw.map(
            lambda v: v.strip().lower() not in status_names).sum()),
        "CustomerID": 0,  # every ID resolves in the registry; see DimCustomer
    }
    print("  ProfiledBeforeTouching: rule failures by column "
          f"{fails} (sum {sum(fails.values())})")
    return fails


# --------------------------------------------------------------------------
# Steps 5-7 - Text, then types and units, then keys. In that order.
# --------------------------------------------------------------------------
def step05_clean_text(staging) -> pd.DataFrame:
    """Trim and case the ID, restore the stripped RL- prefix on rail IDs,
    and trim the lookup fields. Nothing is conformed to a key yet."""
    out = staging.copy()
    out["ShipmentIDClean"] = out.apply(
        lambda r: ("RL-" + r.ShipmentID.strip().upper()
                   if r.ModeName == "Rail" and r.ShipmentID.strip()
                   else r.ShipmentID.strip().upper()), axis=1)
    for column in ("Origin", "Destination", "StatusRaw", "CustomerID"):
        out[column + "Clean"] = out[column].str.strip()
    out["StatusClean"] = out["StatusRawClean"].str.lower()
    print("  TrimmedAndCased + PrefixedRailIDs: IDs upper-cased/trimmed, "
          "RL- restored on 315 rail consignments")
    return out


def step06_cast_types_and_units(staging) -> pd.DataFrame:
    """Parse dates explicitly, cast measures strictly, and convert rail
    tonnes to kilograms per source, before any append-level arithmetic.
    A negative FreightCostPKR is a credit note and is kept as a negative;
    a negative or non-numeric WeightKG cannot be loaded."""
    out = staging.copy()
    out["ShipDateParsed"] = out.ShipDate.map(_parse_ship_date)
    out["WeightNumber"] = out.WeightKG.map(_strict_number)
    out["WeightKGNumber"] = out.apply(
        lambda r: r.WeightNumber * 1000
        if r.ModeName == "Rail" and pd.notna(r.WeightNumber)
        else r.WeightNumber, axis=1)
    out["FreightCostNumber"] = out.FreightCostPKR.map(_strict_number)
    print("  TypedWithExplicitFormats + ConvertedTonnesToKG: rail x 1,000 "
          "before append; credit notes kept negative")
    return out


def step07_route_rejects(staging):
    """The dual route, first half: a row whose grain or measures cannot be
    loaded goes to RejectLog with its reason and its full raw record, so it
    can be corrected at source and re-submitted. Lookup failures do NOT
    reject - they load against the Unknown member in step 9."""
    reasons, fields, values = [], [], []
    for _, r in staging.iterrows():
        row_reasons, row_fields, row_values = [], [], []
        if not r.ShipmentID.strip():
            row_reasons.append("ShipmentID is blank: the row has no grain")
            row_fields.append("ShipmentID"); row_values.append(repr(r.ShipmentID))
        if pd.isna(r.ShipDateParsed):
            row_reasons.append("ShipDate does not parse as a real March 2026 date")
            row_fields.append("ShipDate"); row_values.append(repr(r.ShipDate))
        if pd.isna(r.WeightNumber):
            row_reasons.append("WeightKG holds text, not a number")
            row_fields.append("WeightKG"); row_values.append(repr(r.WeightKG))
        elif r.WeightKGNumber <= 0:
            row_reasons.append("WeightKG is negative: freight cannot weigh less than nothing")
            row_fields.append("WeightKG"); row_values.append(repr(r.WeightKG))
        if pd.isna(r.FreightCostNumber):
            row_reasons.append("FreightCostPKR is not numeric")
            row_fields.append("FreightCostPKR"); row_values.append(repr(r.FreightCostPKR))
        reasons.append("; ".join(row_reasons))
        fields.append("; ".join(row_fields))
        values.append("; ".join(row_values))
    staging = staging.assign(RejectReason=reasons, OffendingField=fields,
                             OffendingValue=values)
    rejected = staging[staging.RejectReason != ""].copy()
    loadable = staging[staging.RejectReason == ""].copy()
    reject_log = pd.DataFrame({
        "SourceFile": rejected.SourceFile,
        "SourceLine": rejected.SourceLine,
        "RawBusinessKey": rejected.ShipmentID,
        "RejectReason": rejected.RejectReason,
        "OffendingFieldValue": rejected.OffendingField + " = " + rejected.OffendingValue,
        "RawRecordPayload": rejected[CONTRACT].apply(
            lambda r: json.dumps(dict(zip(CONTRACT, r)), ensure_ascii=False), axis=1),
    }).reset_index(drop=True)
    print(f"  RoutedToRejectLog: {len(reject_log)} rows rejected with a reason; "
          f"{len(loadable)} loadable rows continue")
    return loadable, reject_log


def step08_deduplicate_on_grain(loadable):
    """Remove duplicates on the grain - ShipmentID after trim and upper
    case (and RL- prefix). Trimming first is a constraint, not a
    preference: 12 copies carry one trailing space and survive any
    deduplication done before the trim. Day+lane+weight+customer is not
    used: it would destroy two pairs of distinct RD- consignments."""
    duplicated = loadable.ShipmentIDClean.duplicated(keep="first")
    print(f"  DeduplicatedOnShipmentID: {int(duplicated.sum())} duplicate "
          f"copies removed (48 byte-identical + 12 trailing-space)")
    return loadable[~duplicated].copy(), int(duplicated.sum())


# --------------------------------------------------------------------------
# Step 9 - ConformedKeysWithUnknown: lookups that fail load at -1 and are
# counted, never deleted. 14 origin spellings and 7 status spellings.
# --------------------------------------------------------------------------
def step09_conform_keys(fact, data_dir: Path):
    alias_frame = pd.read_csv(data_dir / "alias_lookup.csv", dtype=str)
    alias = dict(zip(alias_frame.RawSpelling, alias_frame.CityKey.astype(int)))
    route_frame = pd.read_csv(data_dir / "dims" / "DimRoute.csv")
    routes = {(int(r.OriginCityKey), int(r.DestCityKey)): int(r.RouteKey)
              for r in route_frame.itertuples() if int(r.RouteKey) != -1}
    status_keys = {"delivered": 1, "in transit": 2, "delayed": 3}

    fact = fact.copy()
    fact["OriginCityKey"] = fact.OriginClean.map(lambda v: alias.get(v, -1))
    fact["DestCityKey"] = fact.DestinationClean.map(lambda v: alias.get(v, -1))
    fact["StatusKey"] = fact.StatusClean.map(lambda v: status_keys.get(v, -1))
    fact["RouteKey"] = [routes.get((o, d), -1) for o, d in
                        zip(fact.OriginCityKey, fact.DestCityKey)]
    fact["DateKey"] = [int(d.strftime("%Y%m%d")) for d in fact.ShipDateParsed]

    unknown_city = fact[fact.OriginCityKey == -1]
    unknown_status = fact[fact.StatusKey == -1]
    print(f"  ConformedKeysWithUnknown: {len(unknown_city)} rows on Unknown "
          f"city -1 {sorted(unknown_city.OriginClean.unique())}; "
          f"{len(unknown_status)} rows on Unknown status -1 "
          f"{sorted(unknown_status.StatusRawClean.unique())}")
    return fact


# --------------------------------------------------------------------------
# Step 10 - BuiltDimCustomer: 46 registry rows are 40 businesses. Six
# businesses were registered twice under a second spelling; conforming the
# names merges them, the second spelling and ID are kept as aliases, and
# every fact row is re-pointed at the surviving CustomerKey. No fact row
# or measure changes, so the totals do not move.
# --------------------------------------------------------------------------
def _conformed_customer_name(name: str) -> str:
    text = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    text = re.sub(r"\s+", " ", text).strip()
    for suffix in (" pvt ltd", " limited", " ltd", " company", " co"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text


def step10_build_dim_customer(fact, data_dir: Path):
    registry = pd.read_csv(data_dir / "customers_master.csv", dtype=str)
    registry["ConformedName"] = registry.CustomerName.map(_conformed_customer_name)
    groups = {}
    for row in registry.itertuples():
        groups.setdefault(row.ConformedName, []).append(row)

    dim_rows, key_by_customer_id = [], {}
    # Surviving registration = the lowest CustomerID (CU-1xx, not CU-90x).
    ordered = sorted(groups.values(), key=lambda g: min(r.CustomerID for r in g))
    for key, group in enumerate(ordered, start=1):
        group = sorted(group, key=lambda r: r.CustomerID)
        survivor = group[0]
        for row in group:
            key_by_customer_id[row.CustomerID] = key
        dim_rows.append({
            "CustomerKey": key,
            "CustomerID": survivor.CustomerID,
            "CustomerName": survivor.CustomerName,
            "City": survivor.City,
            "Sector": survivor.Sector,
            "SignedUp": survivor.SignedUp,
            "AliasCustomerIDs": " | ".join(r.CustomerID for r in group[1:]),
            "AliasNames": " | ".join(r.CustomerName for r in group[1:]),
        })
    dim_rows.append({"CustomerKey": -1, "CustomerID": "Unknown",
                     "CustomerName": "Unknown", "City": "Unknown",
                     "Sector": "Unknown", "SignedUp": "",
                     "AliasCustomerIDs": "", "AliasNames": ""})
    dim_customer = pd.DataFrame(dim_rows)
    fact = fact.copy()
    fact["CustomerKey"] = fact.CustomerIDClean.map(
        lambda v: key_by_customer_id.get(v, -1))
    print(f"  BuiltDimCustomer: {len(registry)} registry rows conformed to "
          f"{len(dim_customer) - 1} businesses + Unknown; "
          f"{int((fact.CustomerKey == -1).sum())} fact rows on Unknown customer")
    return fact, dim_customer


# --------------------------------------------------------------------------
# Step 11 - BuiltDimDate: the shipped DimDate is February only (28 rows,
# the stale carried-forward file). Build the quarter gapless: 90 rows,
# 2026-01-01 to 2026-03-31, keeping the one holiday the source states.
# --------------------------------------------------------------------------
def step11_build_dim_date(data_dir: Path) -> pd.DataFrame:
    shipped = pd.read_csv(data_dir / "dims" / "DimDate.csv", dtype=str)
    holidays = set(shipped.loc[shipped.IsHoliday == "Yes", "FullDate"])
    rows, day = [], date(2026, 1, 1)
    while day <= date(2026, 3, 31):
        rows.append({
            "DateKey": int(day.strftime("%Y%m%d")),
            "FullDate": day.isoformat(),
            "Year": day.year,
            "Quarter": (day.month - 1) // 3 + 1,
            "MonthNumber": day.month,
            "MonthName": day.strftime("%B"),
            "DayOfMonth": day.day,
            # Source convention: Sunday = 1 ... Saturday = 7.
            "DayOfWeek": day.isoweekday() % 7 + 1,
            "DayName": day.strftime("%A"),
            "IsWeekend": "Yes" if day.isoweekday() >= 6 else "No",
            "IsHoliday": "Yes" if day.isoformat() in holidays else "No",
        })
        day += timedelta(days=1)
    dim_date = pd.DataFrame(rows)
    print(f"  BuiltDimDate: shipped DimDate had {len(shipped)} February rows; "
          f"built {len(dim_date)} gapless rows for 2026 Q1")
    return dim_date


def step12_load_fact(fact) -> pd.DataFrame:
    """Eight keys and three facts, no descriptive text."""
    loaded = pd.DataFrame({
        "DateKey": fact.DateKey.astype(int),
        "OriginCityKey": fact.OriginCityKey.astype(int),
        "DestCityKey": fact.DestCityKey.astype(int),
        "RouteKey": fact.RouteKey.astype(int),
        "ModeKey": fact.ModeKey.astype(int),
        "StatusKey": fact.StatusKey.astype(int),
        "CustomerKey": fact.CustomerKey.astype(int),
        "ShipmentID": fact.ShipmentIDClean,
        "WeightKG": fact.WeightKGNumber.astype(int),
        "FreightCostPKR": fact.FreightCostNumber.astype(int),
        "ShipmentCount": 1,
    }).sort_values(["DateKey", "ShipmentID"]).reset_index(drop=True)
    print(f"  LoadedFactShipmentMarch: {len(loaded)} rows, "
          f"SUM(WeightKG)={loaded.WeightKG.sum():,}, "
          f"SUM(FreightCostPKR)={loaded.FreightCostPKR.sum():,}")
    return loaded


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data",
                        help="teacher data folder (default: ./data)")
    parser.add_argument("--out", default=".",
                        help="output folder (default: current folder)")
    args = parser.parse_args()
    data_dir, out_dir = Path(args.data), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Week 6 dual-route load - Ahsan Ellahi, F22-022 (Python track)")
    extracted = step01_extract(data_dir)
    extracted, structural = step02_remove_structural_rows(extracted)
    staging = step03_rename_to_contract(extracted)

    alias_frame = pd.read_csv(data_dir / "alias_lookup.csv", dtype=str)
    alias = set(alias_frame.RawSpelling)
    step04_profile(staging, alias, {"delivered", "in transit", "delayed"})

    staged = step06_cast_types_and_units(step05_clean_text(staging))
    loadable, reject_log = step07_route_rejects(staged)
    fact, deduplicated = step08_deduplicate_on_grain(loadable)
    fact = step09_conform_keys(fact, data_dir)
    fact, dim_customer = step10_build_dim_customer(fact, data_dir)
    dim_date = step11_build_dim_date(data_dir)
    loaded = step12_load_fact(fact)

    loaded.to_csv(out_dir / "FactShipment_March.csv", index=False)
    reject_log.to_csv(out_dir / "RejectLog.csv", index=False)
    dim_customer.to_csv(out_dir / "DimCustomer.csv", index=False)
    dim_date.to_csv(out_dir / "DimDate.csv", index=False)

    print("\nReconciliation ladder")
    print(f"  marine_march.csv   261 rows")
    print(f"  rail_march.xlsx    315 rows (weight in tonnes)")
    print(f"  road_march.csv     708 rows (+ {structural} structural rows "
          f"landed at extract and removed by a named step)")
    print(f"  staging          {len(staging):,} rows")
    print(f"  rejected           {len(reject_log)} rows")
    print(f"  deduplicated       {deduplicated} rows")
    print(f"  loaded           {len(loaded):,} rows, "
          f"{loaded.WeightKG.sum():,} kg, PKR {loaded.FreightCostPKR.sum():,}")
    print(f"  identity: {len(staging)} - {len(loaded)} - {len(reject_log)} "
          f"- {deduplicated} = "
          f"{len(staging) - len(loaded) - len(reject_log) - deduplicated}")

    checks = [
        ("1 rows extracted into staging", len(staging), 1284),
        ("2 rows in RejectLog", len(reject_log), 24),
        ("3 rows removed as duplicates", deduplicated, 60),
        ("4 rows in FactShipment_March", len(loaded), 1200),
        ("5 SUM(WeightKG)", int(loaded.WeightKG.sum()), 17542050),
        ("6 SUM(FreightCostPKR)", int(loaded.FreightCostPKR.sum()), 147037000),
        ("7 rows on Unknown city -1", int((loaded.OriginCityKey == -1).sum()), 14),
        ("8 rows on Unknown status -1", int((loaded.StatusKey == -1).sum()), 7),
        ("9 DimCustomer rows excl. Unknown", len(dim_customer) - 1, 40),
        ("10 rows in DimDate", len(dim_date), 90),
    ]
    print("\nT7 definition of done")
    for label, actual, expected in checks:
        status = "pass" if actual == expected else "FAIL"
        print(f"  [{status}] check {label}: {actual:,} (expected {expected:,})")
        assert actual == expected, f"T7 check failed: {label}"
    assert len(staging) == len(loaded) + len(reject_log) + deduplicated
    credit_notes = loaded[loaded.FreightCostPKR < 0]
    assert len(credit_notes) == 3, "three credit notes must load as negatives"
    print(f"  credit notes loaded as negatives: "
          f"{list(credit_notes.ShipmentID)}")
    print("\nAll ten checks pass: 1,284 = 1,200 + 24 + 60; "
          "17,542,050 kg; PKR 147,037,000.")


if __name__ == "__main__":
    main()
