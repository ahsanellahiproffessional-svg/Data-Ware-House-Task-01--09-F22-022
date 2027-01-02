"""
test_gold_plans.py — deterministic checks that need no model.

1. The eight numeric gold questions, as hand-written plans, validate clean
   and execute to the Expected values in questions_gold.csv.
2. Removing as_of from Q05-Q08 is caught by validator rule R5 every time
   (and, for the record, what the engine would have answered instead).
3. The three completed measures behave as measures.yaml declares
   (delayed_rate denominator = rows; unknown_key_rate counts a row once).
4. Rules R6/R7 refuse the February customer comparison and February lane
   ranking shapes.

Run:  python test_gold_plans.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine
import validate as V

DATA = os.path.join(HERE, "data")


def plan(measure, month="2026-03", group_by=None, filters=None, as_of=None,
         compare_to=None):
    return {"measure": measure, "period": {"month": month},
            "compare_to": compare_to, "group_by": group_by or [],
            "filters": filters or [], "as_of": as_of,
            "order_by": None, "limit": None}


GOLD_PLANS = {
    "Q01": (plan("total_cost"), 147037000),
    "Q02": (plan("total_kg", filters=[{"field": "DimMode.ModeName",
                                       "op": "=", "value": "Rail"}]),
            8947750),
    "Q03": (plan("cost_per_kg"), 8.3820),
    "Q04": (plan("cost_per_kg", group_by=["DimMode.ModeName"]),
            {"Marine": 7.5337, "Rail": 9.4187, "Road": 7.0659}),
    "Q05": (plan("total_kg", group_by=["DimCustomer.HQProvince"],
                 as_of="2026-03-31"),
            {"Balochistan": 1863700, "Islamabad ICT": 340650,
             "Khyber Pakhtunkhwa": 2162900, "Punjab": 7566850,
             "Sindh": 5607950}),
    "Q06": (plan("total_kg",
                 filters=[{"field": "DimCustomer.Sector", "op": "=",
                           "value": "Electronics"}],
                 as_of="2026-03-31"), 412400),
    "Q07": (plan("total_cost",
                 filters=[{"field": "DimCustomer.CustomerName", "op": "=",
                           "value": "Keamari Cold Storage"}],
                 as_of="2026-03-31"), 4469500),
    "Q08": (plan("total_kg",
                 filters=[{"field": "DimCustomer.HQProvince", "op": "=",
                           "value": "Punjab"}],
                 as_of="2026-03-31"), 7566850),
}


def value_of(result):
    if not result["group_by"]:
        return result["rows"][0]["value"]
    field = result["group_by"][0]
    return {r[field]: r["value"] for r in result["rows"]}


def close(got, expected):
    if isinstance(expected, dict):
        return (set(got) == set(expected) and
                all(close(got[k], expected[k]) for k in expected))
    if isinstance(expected, float):
        return got is not None and abs(got - expected) < 0.00005
    return got == expected


def main():
    wh = engine.load_warehouse(DATA)
    contract = V.load_contract(DATA)
    failures = []

    for qid, (p, expected) in GOLD_PLANS.items():
        violations = V.validate(p, contract, wh["measures"])
        result = engine.execute(p, wh)
        got = value_of(result)
        ok = not violations and close(got, expected)
        print(f"{qid}: {'OK ' if ok else 'FAIL'} got={got} "
              f"expected={expected} violations={[v.code for v in violations]}")
        if not ok:
            failures.append(qid)

    print("\nas_of removed (validator must catch all four):")
    for qid in ("Q05", "Q06", "Q07", "Q08"):
        p = dict(GOLD_PLANS[qid][0], as_of=None)
        codes = [v.code for v in V.validate(p, contract, wh["measures"])]
        would = value_of(engine.execute(p, wh))
        ok = "R5_AS_OF_REQUIRED" in codes
        print(f"{qid}: {'OK ' if ok else 'FAIL'} codes={codes} "
              f"engine-without-as_of={would}")
        if not ok:
            failures.append(qid + "-asof")

    print("\ncompleted measures (March):")
    for measure, expected in (("shipment_count", 1200),
                              ("delayed_rate", 10.4167),
                              ("unknown_key_rate", 1.7500)):
        p = plan(measure)
        violations = V.validate(p, contract, wh["measures"])
        got = value_of(engine.execute(p, wh))
        ok = not violations and close(got, expected)
        print(f"{measure}: {'OK ' if ok else 'FAIL'} got={got} "
              f"expected={expected}")
        if not ok:
            failures.append(measure)

    print("\nterminal rules:")
    cases = {
        "R6 Feb-Mar customer comparison": plan(
            "cost_per_kg", group_by=["DimCustomer.CustomerName"],
            as_of="2026-03-31", compare_to={"month": "2026-02"}),
        "R7 February lane ranking": plan(
            "cost_per_kg", month="2026-02",
            group_by=["DimRoute.RouteName"]),
        "R7 lane change Feb->Mar": plan(
            "cost_per_kg", group_by=["DimRoute.RouteName"],
            compare_to={"month": "2026-02"}),
    }
    for name, p in cases.items():
        codes = [v.code for v in V.validate(p, contract, wh["measures"])]
        ok = any(c in V.TERMINAL_CODES for c in codes)
        print(f"{name}: {'OK ' if ok else 'FAIL'} codes={codes}")
        if not ok:
            failures.append(name)

    if failures:
        print(f"\nFAILED: {failures}")
        return 1
    print("\nAll deterministic checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
