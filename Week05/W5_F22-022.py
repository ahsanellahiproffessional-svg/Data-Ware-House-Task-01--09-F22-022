"""PakFreight Week 5 - The ETL Process (Python track).

Student: Ahsan Ellahi
Roll number: F22-022

The brief allows this lab in pandas instead of Power Query, marked the same
(TASKS.md, "The Python track"). This script is therefore submitted as
W5_F22-022.py instead of a .pbix file. No .pbix file has been fabricated.

Run from the submission folder (all paths are relative to this file):

    pip install pandas openpyxl
    python W5_F22-022.py

Staging boundary (the Python equivalent of Power Query "Enable load, off"):
  * INTERMEDIATE frames - never published: every per-source frame in FRAMES
    (Source, RenamedToContract, RemovedBlankRows, ...), the appended and
    deduplicated staging table, and AliasLookup.
  * PUBLISHED tables - the star: DimDate, DimCity, DimMode, DimStatus and
    DimRoute (imported unchanged from data/dims/, not rebuilt) plus the
    FactShipment table this pipeline produces in output/.

Order discipline: shape, then text, then type, then keys. Rename before
append, trim before deduplicate, convert tons before append.
"""

from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SOURCE = DATA / "source"          # night 1; night 2 is SOURCE / "night2"
DIMS = DATA / "dims"
OUTPUT = BASE / "output"

CONTRACT = ["ShipmentID", "ShipDate", "OriginRaw", "DestRaw",
            "WeightKG", "FreightCostPKR", "StatusRaw"]

RENAME = {
    "marine": {"Shipment_ID": "ShipmentID", "Ship_Date": "ShipDate",
               "Origin_Port": "OriginRaw", "Dest_Port": "DestRaw",
               "Weight_KG": "WeightKG", "Cost_PKR": "FreightCostPKR",
               "Status": "StatusRaw"},
    "road": {"trip_id": "ShipmentID", "trip_date": "ShipDate",
             "from_city": "OriginRaw", "to_city": "DestRaw",
             "weight_kg": "WeightKG", "cost_pkr": "FreightCostPKR",
             "status": "StatusRaw"},
    # Rail weight is renamed WeightTons, not WeightKG: naming it WeightKG
    # while it still holds tons would make the pipeline lie to its reader.
    "rail": {"Consignment No": "ShipmentID", "Dispatch Date": "ShipDate",
             "From Station": "OriginRaw", "To Station": "DestRaw",
             "Weight (Tons)": "WeightTons",
             "Freight Charges (PKR)": "FreightCostPKR", "Status": "StatusRaw"},
}
MODE = {"marine": 1, "rail": 2, "road": 3}
# Explicit formats, stated out loud. A bare pd.to_datetime on the marine
# dd/MM/yyyy strings guesses month-first and silently puts 10 of 12 rows in
# the wrong month. dayfirst=True is only a hint; the format is the contract.
DATE_FORMAT = {"marine": "%d/%m/%Y", "road": "%Y-%m-%d"}

# Every intermediate frame is kept here, keyed "<source>:<step name>", so any
# step can be inspected after the run - the applied-steps pane equivalent.
FRAMES = {}


# --------------------------------------------------------------------------
# Extract: land a faithful copy. Extract corrects nothing.
# --------------------------------------------------------------------------
def extract(src, name):
    """Read one source exactly as it arrives (junk rows included)."""
    if name == "rail":
        # header=None keeps the two title rows visible so the shaping steps
        # below are explicit, named steps rather than a hidden skiprows.
        return pd.read_excel(src / "rail_shipments.xlsx",
                             sheet_name="Rail", header=None)
    return pd.read_csv(src / f"{name}_shipments.csv", dtype=str,
                       keep_default_na=False)


# --------------------------------------------------------------------------
# Per-source transform steps. Each takes (df, name) and returns a new frame.
# --------------------------------------------------------------------------
def skipped_title_rows(df, name):
    """Rail only: drop the two title rows above the real header."""
    return df.iloc[2:].reset_index(drop=True)


def promoted_headers(df, name):
    """Rail only: row 3 of the sheet becomes the header row."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.iloc[0]]
    return df.iloc[1:].reset_index(drop=True)


def renamed_to_contract(df, name):
    """Rename into the seven-name contract BEFORE the append."""
    return df.rename(columns=RENAME[name])


def removed_blank_rows(df, name):
    """Road only: drop the blank line (dirt in any pipeline)."""
    ids = df["ShipmentID"].astype("string").str.strip()
    return df[ids.notna() & (ids != "")].copy()


def removed_total_row(df, name):
    """Road only: drop the TOTAL footer (a different grain, not a shipment)."""
    ids = df["ShipmentID"].astype("string").str.strip()
    return df[ids.str.upper() != "TOTAL"].copy()


def trimmed_text_columns(df, name):
    """Trim/clean text before anything compares values (dedup, lookups)."""
    df = df.copy()
    for col in ("OriginRaw", "DestRaw"):
        df[col] = (df[col].astype("string")
                   .str.replace(r"\s+", " ", regex=True).str.strip())
    # StatusRaw: collapse interior whitespace too ("In  Transit"), then trim.
    df["StatusRaw"] = (df["StatusRaw"].astype("string")
                       .str.replace(r"\s+", " ", regex=True).str.strip())
    if name != "rail":  # rail IDs are still bare integers at this point
        df["ShipmentID"] = df["ShipmentID"].astype("string").str.strip()
    return df


def normalised_status_case(df, name):
    """17 casing variants of three states become exactly three values."""
    df = df.copy()
    df["StatusRaw"] = df["StatusRaw"].str.title()  # Proper Case
    return df


def uppercased_shipment_ids(df, name):
    """rd-505 -> RD-505, so IDs compare equal to the star's business key."""
    df = df.copy()
    df["ShipmentID"] = df["ShipmentID"].str.upper()
    return df


def prefixed_rail_ids(df, name):
    """Rail only: 45012 -> RL-45012, the key the star stores."""
    df = df.copy()
    df["ShipmentID"] = "RL-" + df["ShipmentID"].astype(int).astype(str)
    return df


def parsed_dates_with_explicit_format(df, name):
    """Type dates with the format stated - never let pandas guess."""
    df = df.copy()
    if name == "rail":
        # Rail dates arrive as real Excel date values, not text, so there
        # is no locale to state; this only normalises them to datetime.
        df["ShipDate"] = pd.to_datetime(df["ShipDate"])
    else:
        df["ShipDate"] = pd.to_datetime(df["ShipDate"],
                                        format=DATE_FORMAT[name])
    return df


def converted_tons_to_kg(df, name):
    """Rail only: tons x 1,000, BEFORE the append (check 2 proves it)."""
    df = df.copy()
    df["WeightKG"] = (pd.to_numeric(df["WeightTons"]) * 1000).astype("int64")
    return df.drop(columns=["WeightTons"])


def set_measure_types(df, name):
    df = df.copy()
    df["WeightKG"] = pd.to_numeric(df["WeightKG"]).astype("int64")
    df["FreightCostPKR"] = pd.to_numeric(df["FreightCostPKR"]).astype("int64")
    return df


def added_mode_key(df, name):
    """ModeKey is assigned by source, per source, before the append -
    afterwards nothing records which file a row came through."""
    df = df.copy()
    df["ModeKey"] = MODE[name]
    return df[CONTRACT + ["ModeKey"]]


# The named step list per source. Road has the two junk filters; marine does
# not (a filter that removes nothing is worse than no filter); rail adds the
# title-row skip, header promotion, RL- prefix and tons conversion.
STEPS = {
    "marine": [
        ("Source", extract),
        ("RenamedToContract", renamed_to_contract),
        ("TrimmedTextColumns", trimmed_text_columns),
        ("NormalisedStatusCase", normalised_status_case),
        ("UppercasedShipmentIDs", uppercased_shipment_ids),
        ("ParsedDatesExplicitFormat", parsed_dates_with_explicit_format),
        ("SetMeasureTypes", set_measure_types),
        ("AddedModeKey", added_mode_key),
    ],
    "road": [
        ("Source", extract),
        ("RenamedToContract", renamed_to_contract),
        ("RemovedBlankRows", removed_blank_rows),
        ("RemovedTotalRow", removed_total_row),
        ("TrimmedTextColumns", trimmed_text_columns),
        ("NormalisedStatusCase", normalised_status_case),
        ("UppercasedShipmentIDs", uppercased_shipment_ids),
        ("ParsedDatesExplicitFormat", parsed_dates_with_explicit_format),
        ("SetMeasureTypes", set_measure_types),
        ("AddedModeKey", added_mode_key),
    ],
    "rail": [
        ("Source", extract),
        ("SkippedTitleRows", skipped_title_rows),
        ("PromotedHeaders", promoted_headers),
        ("RenamedToContract", renamed_to_contract),
        ("TrimmedTextColumns", trimmed_text_columns),
        ("NormalisedStatusCase", normalised_status_case),
        ("PrefixedRailIDs", prefixed_rail_ids),
        ("ParsedDatesExplicitFormat", parsed_dates_with_explicit_format),
        ("ConvertedTonsToKG", converted_tons_to_kg),
        ("SetMeasureTypes", set_measure_types),
        ("AddedModeKey", added_mode_key),
    ],
}


def run_source(src, name):
    df = None
    for step_name, fn in STEPS[name]:
        df = fn(src, name) if step_name == "Source" else fn(df, name)
        FRAMES[f"{name}:{step_name}"] = df.copy()
    return df


# --------------------------------------------------------------------------
# Combined steps: run once, on the appended table.
# --------------------------------------------------------------------------
def build_alias_lookup():
    """Split DimCity.RawAliases into rows: 23 spellings, 14 city keys.

    The Unknown row's empty alias list must be filtered out, or blank city
    names would match it and route to -1 without ever being counted.
    """
    dim_city = pd.read_csv(DIMS / "DimCity.csv", dtype={"RawAliases": "string"})
    out = (dim_city[["CityKey", "RawAliases"]]
           .assign(RawAliases=lambda d: d["RawAliases"].str.split(" | ",
                                                                  regex=False))
           .explode("RawAliases"))
    out["RawAliases"] = out["RawAliases"].str.strip()
    out = out[out["RawAliases"].notna() & (out["RawAliases"] != "")]
    return out.rename(columns={"RawAliases": "RawSpelling"}).reset_index(drop=True)


def check_alias_lookup(alias):
    """Check our built lookup against the provided file - never import it."""
    provided = pd.read_csv(DATA / "alias_lookup.csv")
    ours = set(zip(alias["RawSpelling"], alias["CityKey"]))
    theirs = set(zip(provided["RawSpelling"], provided["CityKey"]))
    assert ours == theirs, "built alias lookup differs from alias_lookup.csv"
    assert len(alias) == 23 and alias["CityKey"].nunique() == 14


def pipeline(src=SOURCE):
    """Run all seventeen steps against one source folder.

    Returns (fact, report) where report carries the staging row counts.
    """
    parts = {name: run_source(src, name) for name in ("marine", "rail", "road")}
    landed = {name: len(FRAMES[f"{name}:Source"]) if name != "rail"
              else len(FRAMES["rail:PromotedHeaders"]) for name in parts}

    fact = pd.concat(parts.values(), ignore_index=True)   # AppendedThreeSources
    FRAMES["combined:AppendedThreeSources"] = fact.copy()
    appended = len(fact)

    # Deduplicate on the business key, after trim and uppercase - never a
    # bare whole-row drop_duplicates. Two rows are duplicates when they
    # carry the same ShipmentID once text is canonicalised.
    fact = fact.drop_duplicates(subset=["ShipmentID"]).copy()
    FRAMES["combined:RemovedDuplicatesOnShipmentID"] = fact.copy()
    deduplicated = len(fact)

    alias = build_alias_lookup()                          # BuiltAliasLookup
    check_alias_lookup(alias)
    FRAMES["combined:BuiltAliasLookup"] = alias.copy()

    # Left outer merges: an unrecognised city is still a shipment that
    # happened. how="inner" would drop it and move the totals.
    for raw, key in (("OriginRaw", "OriginCityKey"),
                     ("DestRaw", "DestCityKey")):
        fact = fact.merge(alias.rename(columns={"RawSpelling": raw,
                                                "CityKey": key}),
                          on=raw, how="left")
        fact[key] = fact[key].fillna(-1).astype("int64")  # null -> Unknown -1
    FRAMES["combined:ConformedCityKeys"] = fact.copy()

    # Remaining star keys (lab step 9): DateKey, StatusKey, RouteKey.
    fact["DateKey"] = (fact["ShipDate"].dt.year * 10000
                       + fact["ShipDate"].dt.month * 100
                       + fact["ShipDate"].dt.day).astype("int64")
    dim_status = pd.read_csv(DIMS / "DimStatus.csv")
    fact = fact.merge(dim_status[["StatusName", "StatusKey"]],
                      left_on="StatusRaw", right_on="StatusName", how="left")
    fact["StatusKey"] = fact["StatusKey"].fillna(-1).astype("int64")
    fact = fact.drop(columns=["StatusName"])

    dim_route = pd.read_csv(DIMS / "DimRoute.csv")
    routes = dim_route[dim_route["RouteKey"] != -1][
        ["OriginCityKey", "DestCityKey", "RouteKey"]]
    fact = fact.merge(routes, on=["OriginCityKey", "DestCityKey"], how="left")
    fact["RouteKey"] = fact["RouteKey"].fillna(-1).astype("int64")

    fact = fact[["ShipmentID", "ShipDate", "DateKey", "OriginRaw", "DestRaw",
                 "OriginCityKey", "DestCityKey", "RouteKey", "ModeKey",
                 "StatusRaw", "StatusKey", "WeightKG", "FreightCostPKR"]]
    fact = fact.reset_index(drop=True)
    FRAMES["combined:FactShipment"] = fact.copy()

    report = {"landed": landed, "appended": appended,
              "deduplicated": deduplicated, "parts": parts}
    return fact, report


def minus_one_rows(fact):
    """Rows routed to the Unknown city member. COUNTED and REPORTED,
    never asserted: 0 is right on night 1 only because the alias map
    happens to cover all 23 spellings those files contain."""
    mask = (fact["OriginCityKey"] == -1) | (fact["DestCityKey"] == -1)
    unresolved = sorted(
        set(fact.loc[fact["OriginCityKey"] == -1, "OriginRaw"])
        | set(fact.loc[fact["DestCityKey"] == -1, "DestRaw"]))
    return int(mask.sum()), unresolved


def validate_star(fact):
    """Every fact key must resolve in its dimension (Unknown -1 included)."""
    dims = {name: pd.read_csv(DIMS / f"{name}.csv")
            for name in ("DimDate", "DimCity", "DimMode", "DimStatus",
                         "DimRoute")}
    checks = [("DateKey", dims["DimDate"]["DateKey"]),
              ("OriginCityKey", dims["DimCity"]["CityKey"]),
              ("DestCityKey", dims["DimCity"]["CityKey"]),
              ("ModeKey", dims["DimMode"]["ModeKey"]),
              ("StatusKey", dims["DimStatus"]["StatusKey"]),
              ("RouteKey", dims["DimRoute"]["RouteKey"])]
    for col, valid in checks:
        bad = sorted(set(fact[col]) - set(valid))
        assert not bad, f"{col} values not in dimension: {bad}"
    return {name: len(df) for name, df in dims.items()}


def main():
    OUTPUT.mkdir(exist_ok=True)
    lines = []

    def log(text=""):
        print(text)
        lines.append(text)

    # ---------------------------------------------------------- night 1
    fact, report = pipeline(SOURCE)
    log("PakFreight Week 5 ETL - Python track - Ahsan Ellahi (F22-022)")
    log(f"landed per source (extract log): {report['landed']} "
        f"total {sum(report['landed'].values())}")
    log(f"appended: {report['appended']}  after dedup: {report['deduplicated']}")

    # The eight T7 checks, as assertions. Checks 1-4 first: they catch what
    # reconciliation cannot. Check 6 is counted and printed, not asserted.
    for name, part in report["parts"].items():
        assert list(part.columns[:7]) == CONTRACT, name      # 1: 7 contract cols
    rail_kg = int(fact.loc[fact["ModeKey"] == 2, "WeightKG"].sum())
    assert rail_kg == 295_250                                # 2: tons converted
    assert fact["StatusRaw"].nunique() == 3                  # 3: not 17
    assert set(fact["ShipDate"].dt.month) == {2}             # 4: the locale
    assert int(fact["ShipDate"].dt.day.max()) == 13          # 4: latest day
    assert len(fact) == 34                                   # 5: fact rows
    assert int(fact["WeightKG"].sum()) == 578_650            # 7: weight total
    assert int(fact["FreightCostPKR"].sum()) == 4_808_000    # 8: cost total
    minus_one, unresolved = minus_one_rows(fact)             # 6: counted
    dim_rows = validate_star(fact)
    log("T7 night 1: checks 1-5, 7, 8 asserted PASS")
    log(f"  1 contract columns per query = 7")
    log(f"  2 rail subtotal = {rail_kg:,} kg")
    log(f"  3 distinct StatusRaw = {fact['StatusRaw'].nunique()} "
        f"{sorted(fact['StatusRaw'].unique())}")
    log(f"  4 latest ShipDate = {fact['ShipDate'].max().date()} "
        f"(all months = {sorted(set(fact['ShipDate'].dt.month))})")
    log(f"  5 FactShipment rows = {len(fact)}")
    log(f"  6 rows routed to Unknown (-1 city key) = {minus_one} {unresolved}")
    log(f"  7 SUM(WeightKG) = {int(fact['WeightKG'].sum()):,} kg")
    log(f"  8 SUM(FreightCostPKR) = PKR {int(fact['FreightCostPKR'].sum()):,}")
    log(f"  dimension rows (imported, not rebuilt): {dim_rows}")
    fact_out = fact.copy()
    fact_out["ShipDate"] = fact_out["ShipDate"].dt.strftime("%Y-%m-%d")
    fact_out.to_csv(OUTPUT / "FactShipment.csv", index=False)

    # ------------------------------------------- night 2: the refresh test
    # One changed source folder, nothing else. If this needs fixing by
    # hand, the pipeline is still a one-off.
    night2, report2 = pipeline(SOURCE / "night2")
    assert len(night2) == 35
    assert int(night2["WeightKG"].sum()) == 584_950
    assert int(night2["FreightCostPKR"].sum()) == 4_860_000
    assert night2["StatusRaw"].nunique() == 3
    assert int((night2["StatusRaw"] == "Delayed").sum()) == 5
    minus_one2, unresolved2 = minus_one_rows(night2)
    assert minus_one2 == 1
    validate_star(night2)
    log("T7 Part B refresh test (night2): 6/6 PASS")
    log(f"  rows = {len(night2)}  SUM(WeightKG) = "
        f"{int(night2['WeightKG'].sum()):,} kg  SUM(FreightCostPKR) = "
        f"PKR {int(night2['FreightCostPKR'].sum()):,}")
    log(f"  distinct StatusRaw = {night2['StatusRaw'].nunique()}  "
        f"Delayed rows = {int((night2['StatusRaw'] == 'Delayed').sum())}")
    log(f"  rows routed to Unknown (-1 city key) = {minus_one2} {unresolved2}")
    night2_out = night2.copy()
    night2_out["ShipDate"] = night2_out["ShipDate"].dt.strftime("%Y-%m-%d")
    night2_out.to_csv(OUTPUT / "FactShipment_night2.csv", index=False)

    (OUTPUT / "refresh_test_output.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    log("wrote output/FactShipment.csv")
    log("wrote output/FactShipment_night2.csv")


if __name__ == "__main__":
    main()
