"""
validate.py — the gate between a model's plan and the warehouse.

Four rules were given as worked examples (R1-R4): a measure that does not
exist, a column that does not exist, a month that is not loaded, a grouping
the contract does not allow.

Three rules were found by running the eight numeric gold questions and
comparing every answer with the Expected column (R5-R7). All three are about
plans that are perfectly schema-valid and answer the wrong question:

  R5  AS_OF_REQUIRED — a plan that reads a DimCustomer attribute for a past
      period must say which version of the customer it means. Without
      as_of, the engine resolves March freight against the current (May)
      customer versions: Q05/Q08 move 883,350 kg between provinces while
      the total stays right to the kilogram, and Q06/Q07 return no rows at
      all because the sector and the name they filter on were changed in
      April. A prompt can ask for as_of; only this gate can refuse a plan
      that forgot it, every time, including the run where the model was
      reasoning hardest about something else.

  R6  CUSTOMER_NOT_ATTRIBUTED — February's 34 fact rows all carry
      CustomerKey = -1. Any plan that groups or filters February (or a
      February comparison) by a customer attribute is asking the warehouse
      to attribute freight it never attributed. The join succeeds and
      returns one "Unknown" bucket, which a narrator can dress up as a
      customer answer. This cannot live in a prompt because the failure is
      silent: nothing in the result looks wrong, so there is no signal for
      a model (or a reader) to notice. It is terminal — no repair can fix
      it without changing the question — so askdw turns it into a refusal
      with reason NO_OVERLAP instead of spending repair calls on it.

  R7  BELOW_VOLUME_FLOOR — cost_per_kg at lane grain (DimRoute) in, or
      compared against, February. February has 20 lanes, 13 of them
      carrying exactly one shipment, and the busiest carries 7, so no lane
      clears the measure's floor of 10 in February and none clears it in
      both months. The engine would suppress every February lane value,
      but a plan that ranks lanes still invites the narrator to name one.
      The floor number itself stays in measures.yaml/engine; this rule
      only refuses the shape of question the floor makes unanswerable, so
      the refusal happens before any lane can be named. Terminal, like R6.

Every rule returns a list of Violation. An empty list means the plan runs.
"""

import calendar
import json
import os
from dataclasses import dataclass

VERSIONED_DIMENSIONS = {"DimCustomer"}      # dimensions that keep history

# Violations no repair call can fix without changing the question asked.
# askdw maps these to refusals instead of spending repair calls on them.
TERMINAL_CODES = {
    "R6_CUSTOMER_NOT_ATTRIBUTED": "NO_OVERLAP",
    "R7_BELOW_VOLUME_FLOOR": "BELOW_VOLUME_FLOOR",
}


@dataclass
class Violation:
    code: str
    message: str
    fix: str = ""

    def __str__(self):
        return f"[{self.code}] {self.message}" + (f"  Fix: {self.fix}" if self.fix else "")


def load_contract(data_dir="data"):
    with open(os.path.join(data_dir, "schema_card.json"), encoding="utf-8") as fh:
        card = json.load(fh)
    with open(os.path.join(data_dir, "plan_schema.json"), encoding="utf-8") as fh:
        plan_schema = json.load(fh)
    fields = {}
    for dim in card["dimensions"]:
        for attr in dim["attributes"]:
            fields[f"{dim['name']}.{attr}"] = dim
    return {"card": card, "plan_schema": plan_schema, "fields": fields}


def referenced_fields(plan):
    """Every Dimension.Attribute the plan touches, in group_by and in filters."""
    out = list(plan.get("group_by") or [])
    out += [f["field"] for f in (plan.get("filters") or []) if isinstance(f, dict)]
    return out


def _months(plan):
    out = []
    for key in ("period", "compare_to"):
        block = plan.get(key)
        if isinstance(block, dict) and block.get("month"):
            out.append(block["month"])
    return out


def _month_end(month):
    year, mon = int(month[:4]), int(month[5:7])
    return f"{year:04d}-{mon:02d}-{calendar.monthrange(year, mon)[1]:02d}"


# ============================================================ RULES: GIVEN (4)
def r1_measure_exists(plan, contract, measures):
    name = plan.get("measure")
    if name not in measures:
        defined = ", ".join(sorted(measures)) or "none"
        return [Violation("R1_NO_SUCH_MEASURE",
                          f"{name!r} is not defined in measures.yaml",
                          f"use one of: {defined}")]
    return []


def r2_fields_exist(plan, contract, measures):
    bad = []
    for field in referenced_fields(plan):
        if field not in contract["fields"]:
            dim = field.split(".")[0] if "." in field else field
            known = sorted(k for k in contract["fields"] if k.startswith(dim + "."))
            bad.append(Violation(
                "R2_NO_SUCH_FIELD",
                f"{field!r} is not in this warehouse",
                f"attributes on {dim}: {', '.join(a.split('.')[1] for a in known) or 'none'}"))
    return bad


def r3_period_is_loaded(plan, contract, measures):
    loaded = contract["card"]["loaded_periods"]
    out = []
    for key in ("period", "compare_to"):
        block = plan.get(key)
        if block and block.get("month") not in loaded:
            out.append(Violation(
                "R3_PERIOD_NOT_LOADED",
                f"{key} is {block.get('month')!r}, which is not loaded",
                f"loaded periods: {', '.join(loaded)}"))
    return out


def r4_grouping_is_allowed(plan, contract, measures):
    spec = measures.get(plan.get("measure"))
    if not spec:
        return []
    allowed = set(spec.get("by") or [])
    out = []
    for field in plan.get("group_by") or []:
        dim = field.split(".")[0]
        if dim not in allowed and dim != "DimOriginCity":
            out.append(Violation(
                "R4_GROUPING_NOT_ALLOWED",
                f"{plan['measure']} may not be grouped by {dim}",
                f"the contract allows: {', '.join(sorted(allowed))}"))
    if len(plan.get("group_by") or []) > 2:
        out.append(Violation("R4_TOO_MANY_GROUPS",
                             "at most two grouping levels", "drop one"))
    return out


# ============================================================= RULES: FOUND
def r5_as_of_required(plan, contract, measures):
    """DimCustomer attributes in a past period need an as_of in that period.

    DimCustomer is effective-dated: six customers changed in April 2026, so
    resolving a February/March question against current versions answers
    with May's description of the customer. The as_of must fall inside the
    period month; the month-end date is the convention the gold answers use
    (2026-03-31 for March). An as_of after the period is the same mistake
    with a date attached, so it is rejected too.
    """
    customer_fields = [f for f in referenced_fields(plan)
                       if f.split(".")[0] in VERSIONED_DIMENSIONS]
    if not customer_fields:
        return []
    months = _months(plan)
    if not months:
        return []
    # With a comparison, one as_of cannot resolve two different months
    # correctly unless it sits in the earlier one; R6 refuses the February
    # customer comparison outright, so here we anchor on the main period.
    month = months[0]
    as_of = plan.get("as_of")
    fix = (f"set as_of to {_month_end(month)} (the last day of {month}) so "
           f"customer attributes resolve as they stood in that period")
    if not as_of:
        return [Violation(
            "R5_AS_OF_REQUIRED",
            f"plan reads {', '.join(sorted(set(customer_fields)))} for "
            f"{month} with as_of null; the engine would use current customer "
            f"versions, which describe April/May, not {month}",
            fix)]
    if not (f"{month}-01" <= as_of <= _month_end(month)):
        return [Violation(
            "R5_AS_OF_OUTSIDE_PERIOD",
            f"as_of {as_of} is outside the period {month}; customer versions "
            f"in force on that date are not the versions {month} freight "
            f"was shipped under",
            fix)]
    return []


def r6_customer_not_attributed(plan, contract, measures):
    """No customer attribution exists in February (CustomerKey = -1 on all
    34 rows), so a customer breakdown/filter touching February — including
    a February-to-March customer comparison — has no answer. Terminal."""
    customer_fields = [f for f in referenced_fields(plan)
                       if f.split(".")[0] in VERSIONED_DIMENSIONS]
    if not customer_fields:
        return []
    if "2026-02" not in _months(plan):
        return []
    return [Violation(
        "R6_CUSTOMER_NOT_ATTRIBUTED",
        "February fact rows all carry CustomerKey = -1; no February freight "
        "is attributed to a customer, so "
        f"{', '.join(sorted(set(customer_fields)))} cannot be answered for "
        "2026-02 or compared against it",
        "no repair: refuse with NO_OVERLAP, or re-ask for March only")]


def r7_lane_below_volume_floor(plan, contract, measures):
    """cost_per_kg at lane grain in/against February is below the floor.

    February's busiest lane carries 7 shipments, under cost_per_kg's floor
    of 10, and no lane clears the floor in both months. Ranking or naming
    February lanes by cost per kilogram ranks single observations. The
    floor value stays in measures.yaml; this rule refuses the question
    shape before a lane can be named. Terminal."""
    if plan.get("measure") != "cost_per_kg":
        return []
    lane_fields = [f for f in referenced_fields(plan)
                   if f.split(".")[0] == "DimRoute"]
    if not lane_fields:
        return []
    if "2026-02" not in _months(plan):
        return []
    return [Violation(
        "R7_BELOW_VOLUME_FLOOR",
        "cost_per_kg by lane for 2026-02 (or compared against it) is below "
        "the volume floor: February's busiest lane carries 7 shipments and "
        "13 of its 20 lanes carry exactly one, so no lane clears the floor "
        "in both months",
        "no repair: refuse with BELOW_VOLUME_FLOOR, or aggregate to mode "
        "or corridor instead of lane")]


GIVEN_RULES = [r1_measure_exists, r2_fields_exist, r3_period_is_loaded,
               r4_grouping_is_allowed]
YOUR_RULES = [r5_as_of_required, r6_customer_not_attributed,
              r7_lane_below_volume_floor]


def validate(plan, contract, measures):
    """Every violation, not just the first. A repair call fixes more in one go."""
    if not isinstance(plan, dict):
        return [Violation("R0_NOT_AN_OBJECT", "the model did not return a JSON object")]
    unknown = set(plan) - set(contract["plan_schema"]["properties"])
    if unknown:
        return [Violation("R0_UNKNOWN_KEYS",
                          f"keys not in plan_schema.json: {sorted(unknown)}",
                          "emit only the documented keys")]
    out = []
    for rule in GIVEN_RULES + YOUR_RULES:
        out += rule(plan, contract, measures)
    return out
