"""
askdw.py — ask the data warehouse a question in English.

    question
      -> CALL 1  route     which of six classes is this question
      -> CALL 2  plan      a JSON plan against the contract, nothing else
           validate()      in code, not in the prompt
           -> CALL 2R      repair, with the violations in the prompt (max 2)
      -> engine.execute()  no model touches a number
      -> CALL 3  narrate   the answer card, from the result rows only
      -> CALL 4  critique  does the table carry every claim in the card
      -> publish, or refuse and say what is missing

Design decisions, stated once:

  * Control flow follows the router. `ambiguous` is clarified, never
    planned. `out_of_grain` and `no_such_attribute` are refused with their
    reason codes and never reach CALL 2. `unsupportable` is refused with
    BELOW_VOLUME_FLOOR or NO_OVERLAP. Only `answerable` and
    `answerable_as_of` are planned — and even then the validator, not the
    router, has the last word (rules R6/R7 refuse plans the router let
    through, because a router is a model and a gate is code).
  * The narrator never sees the question. It sees the result rows, the
    measure name and unit, the filters/grouping, the period, the as_of the
    engine actually used and the coverage block. A narrator that can see
    the question writes the answer the question was fishing for.
  * Terminal violations (R6, R7) are refusals, not repair prompts: no
    repair can fix them without changing the question, so spending repair
    calls on them would only teach the model to answer a different one.
  * An empty result is refused as EMPTY_RESULT, never narrated as a zero.
    A result whose every value was floor-suppressed is refused as
    BELOW_VOLUME_FLOOR.
  * If the critic rejects the card, the answer is not published: outcome
    `refused`, reason UNSUPPORTED_CLAIM. The card is kept in the record
    for inspection, marked unpublished by the outcome.
  * Refused and failed are counted separately everywhere. A refusal is a
    correct answer; a failure (bad JSON, unrepairable plan, engine error)
    is not.

Run it:

    python askdw.py --provider mock  "What did we spend on freight in March?"
    python askdw.py --provider ollama --model llama3.2 --planner v4 --qid Q06
    OPENAI_API_KEY=... python askdw.py --provider openai --model gpt-4o-mini --all --runs 3 --out runs.jsonl
    python askdw.py --provider anthropic --all --runs 3 --out runs.jsonl

Every run appends one JSON object per question to runs.jsonl, recording
every call, every violation including repaired ones, and the token spend.
"""

import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine                                                   # noqa: E402
import validate as V                                            # noqa: E402
from llm import LLM                                             # noqa: E402

DATA = os.environ.get("ASKDW_DATA", os.path.join(HERE, "data"))
PROMPTS = os.path.join(HERE, "prompts")
CLASSES = ["answerable", "answerable_as_of", "ambiguous", "unsupportable",
           "out_of_grain", "no_such_attribute"]
MAX_REPAIRS = 2

ROUTE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["class", "reason"],
    "properties": {"class": {"type": "string", "enum": CLASSES},
                   "reason": {"type": "string"},
                   "missing": {"type": ["string", "null"]}},
}

CRITIQUE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["supported", "violations"],
    "properties": {
        "supported": {"type": "boolean"},
        "violations": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["claim", "why"],
            "properties": {"claim": {"type": "string"}, "why": {"type": "string"}}}},
    },
}

# Appended to the given route prompt so refusals/clarifications carry a
# machine-readable reason code, not just prose. The class definitions in
# prompts/route.md are unchanged.
ROUTE_CODE_INSTRUCTION = """

In the "missing" field, put exactly one reason code when the class is not
answerable or answerable_as_of, chosen from: NO_PERIOD, NO_MEASURE,
RELATIVE_DATE (for ambiguous); BELOW_VOLUME_FLOOR, NO_OVERLAP (for
unsupportable); OUT_OF_GRAIN (for out_of_grain); NO_SUCH_ATTRIBUTE (for
no_such_attribute). For answerable classes, "missing" is null.
"""


def prompt(name):
    with open(os.path.join(PROMPTS, name + ".md"), encoding="utf-8") as fh:
        return fh.read()


def schema_card_text():
    with open(os.path.join(DATA, "schema_card.json"), encoding="utf-8") as fh:
        return fh.read()


def plan_schema():
    with open(os.path.join(DATA, "plan_schema.json"), encoding="utf-8") as fh:
        return json.load(fh)


def plan_schema_text():
    with open(os.path.join(DATA, "plan_schema.json"), encoding="utf-8") as fh:
        return fh.read()


def measures_text():
    with open(os.path.join(HERE, "measures.yaml"), encoding="utf-8") as fh:
        return fh.read()


def gold():
    with open(os.path.join(DATA, "questions_gold.csv"), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _spend_delta(llm, start):
    calls = llm.calls[start:]
    return {
        "calls": len(calls),
        "input_tokens": sum(c.input_tokens for c in calls),
        "output_tokens": sum(c.output_tokens for c in calls),
        "cache_read_tokens": sum(c.cache_read_tokens for c in calls),
        "usd": round(sum(c.usd for c in calls), 6),
        "seconds": round(sum(c.seconds for c in calls), 2),
        "call_log": [{"label": c.label, "model": c.model,
                      "input_tokens": c.input_tokens,
                      "output_tokens": c.output_tokens,
                      "cache_read_tokens": c.cache_read_tokens,
                      "usd": round(c.usd, 6), "seconds": c.seconds}
                     for c in calls],
    }


def _reason_for(route, question):
    """Reason code for a non-answerable route. Prefer the router's code;
    fall back to a deterministic reading of the class (the mock router, for
    one, returns no code)."""
    cls = route.get("class")
    code = (route.get("missing") or "").strip().upper()
    known = {"NO_PERIOD", "NO_MEASURE", "RELATIVE_DATE", "BELOW_VOLUME_FLOOR",
             "NO_OVERLAP", "OUT_OF_GRAIN", "NO_SUCH_ATTRIBUTE"}
    if code in known:
        return code
    q = question.lower()
    if cls == "out_of_grain":
        return "OUT_OF_GRAIN"
    if cls == "no_such_attribute":
        return "NO_SUCH_ATTRIBUTE"
    if cls == "unsupportable":
        if "customer" in q and "february" in q:
            return "NO_OVERLAP"
        return "BELOW_VOLUME_FLOOR"
    if cls == "ambiguous":
        if "this month" in q or "last month" in q or "last quarter" in q:
            return "RELATIVE_DATE"
        if "worse" in q or "better" in q or "how did we do" in q:
            return "NO_MEASURE"
        return "NO_PERIOD"
    return None


def _answer_value(plan, result):
    """The machine-readable answer evaluate.py compares with the gold set:
    a scalar for an ungrouped plan, a label->value dict for a grouped one."""
    rows = result["rows"]
    group_by = result["group_by"]
    if not group_by:
        return rows[0]["value"] if rows else None
    label_field = group_by[0]
    return {str(r[label_field]): r["value"] for r in rows
            if r["value"] is not None}


def ask(question, llm, wh, contract, planner="v1", log=None):
    """Run one question through the four calls. Returns the runs.jsonl record."""
    record = {
        "question": question,
        "route": None,
        "plan": None,
        "violations": [],
        "repairs": 0,
        "result": None,
        "answer": None,
        "answer_value": None,
        "critique": None,
        "outcome": None,        # answered | clarified | refused | failed
        "refusal_reason": None,
        "spend": None,
    }
    start = len(llm.calls)
    card = schema_card_text()

    def finish():
        record["spend"] = _spend_delta(llm, start)
        if log is not None:
            log(record)
        return record

    # --- CALL 1: route ------------------------------------------------------
    route_reply = llm.json(
        system=card + "\n\n" + prompt("route") + ROUTE_CODE_INSTRUCTION,
        user=question, schema=ROUTE_SCHEMA, label="route")
    route = route_reply.data
    if not isinstance(route, dict) or route.get("class") not in CLASSES:
        record["route"] = route
        record["outcome"] = "failed"
        record["refusal_reason"] = "ROUTE_PARSE_ERROR"
        return finish()
    record["route"] = route
    cls = route["class"]

    # Three classes (plus unsupportable) never reach CALL 2.
    if cls == "ambiguous":
        record["outcome"] = "clarified"
        record["refusal_reason"] = _reason_for(route, question)
        record["answer"] = ("clarify: " + (route.get("reason") or
                                           "which measure and which period?"))
        return finish()
    if cls in ("out_of_grain", "no_such_attribute", "unsupportable"):
        record["outcome"] = "refused"
        record["refusal_reason"] = _reason_for(route, question)
        record["answer"] = f"refuse: {record['refusal_reason']}"
        return finish()

    # --- CALL 2: plan, then validate, then repair ---------------------------
    plan_system = (card + "\n\n" + plan_schema_text() + "\n\n" +
                   measures_text() + "\n\n" + prompt("plan_" + planner))
    # CALL 2 consumes CALL 1: the router's class and reason travel with the
    # question, so an answerable_as_of route is visible to the planner.
    plan_user = (f"Router classification: {json.dumps(route)}\n\n"
                 f"Question: {question}")
    plan_reply = llm.json(system=plan_system, user=plan_user,
                          schema=plan_schema(), label="plan")
    plan = plan_reply.data
    record["plan_initial"] = plan
    violations = V.validate(plan, contract, wh["measures"])
    record["violations"].extend(
        {"code": v.code, "message": v.message, "fix": v.fix, "stage": "plan"}
        for v in violations)

    while violations:
        terminal = [v for v in violations if v.code in V.TERMINAL_CODES]
        if terminal:
            record["plan"] = plan
            record["outcome"] = "refused"
            record["refusal_reason"] = V.TERMINAL_CODES[terminal[0].code]
            record["answer"] = f"refuse: {record['refusal_reason']}"
            return finish()
        if record["repairs"] >= MAX_REPAIRS:
            record["plan"] = plan
            record["outcome"] = "failed"
            record["refusal_reason"] = "UNREPAIRABLE_PLAN"
            return finish()
        record["repairs"] += 1
        repair_user = (
            f"Question: {question}\n\n"
            f"Router classification: {json.dumps(route)}\n\n"
            f"Rejected plan:\n{json.dumps(plan, indent=2)}\n\n"
            "Violations:\n" + "\n".join(f"- {v}" for v in violations))
        repair_reply = llm.json(
            system=card + "\n\n" + plan_schema_text() + "\n\n" +
                   measures_text() + "\n\n" + prompt("repair"),
            user=repair_user, schema=plan_schema(), label="repair")
        plan = repair_reply.data
        violations = V.validate(plan, contract, wh["measures"])
        record["violations"].extend(
            {"code": v.code, "message": v.message, "fix": v.fix,
             "stage": f"repair{record['repairs']}"} for v in violations)

    record["plan"] = plan

    # --- execute: no model ---------------------------------------------------
    try:
        result = engine.execute(plan, wh)
    except engine.PlanError as exc:
        record["outcome"] = "failed"
        record["refusal_reason"] = f"ENGINE_ERROR: {exc}"
        return finish()
    record["result"] = result

    if result["empty"]:
        # No rows matched is not a zero, and it is not an answer.
        record["outcome"] = "refused"
        record["refusal_reason"] = "EMPTY_RESULT"
        record["answer"] = "refuse: EMPTY_RESULT"
        return finish()
    if all(r["value"] is None for r in result["rows"]):
        record["outcome"] = "refused"
        record["refusal_reason"] = "BELOW_VOLUME_FLOOR"
        record["answer"] = "refuse: BELOW_VOLUME_FLOOR"
        return finish()

    record["answer_value"] = _answer_value(plan, result)

    # --- CALL 3: narrate (result only; the question is not sent) -------------
    narration_input = {
        "measure": result["measure"], "unit": result["unit"],
        "kind": result["kind"], "period": result["period"],
        "compare_to": result.get("compare_to"),
        "group_by": result["group_by"], "filters": result["filters"],
        "as_of_used": result["as_of_used"], "rows": result["rows"],
        "grand": result["grand"], "empty": result["empty"],
        "floor": result["floor"], "coverage": result["coverage"],
    }
    narrate_reply = llm.text(
        system=prompt("narrate"),
        user="Result table:\n" + json.dumps(narration_input, indent=2,
                                            default=str),
        label="narrate")
    record["answer"] = narrate_reply.text.strip()

    # --- CALL 4: critique ------------------------------------------------------
    critique_reply = llm.json(
        system=prompt("critique"),
        user=("Result table:\n" + json.dumps(narration_input, indent=2,
                                             default=str) +
              "\n\nAnswer card:\n" + record["answer"]),
        schema=CRITIQUE_SCHEMA, label="critique")
    critique = critique_reply.data
    record["critique"] = critique
    if not isinstance(critique, dict) or "supported" not in critique:
        record["outcome"] = "failed"
        record["refusal_reason"] = "CRITIQUE_PARSE_ERROR"
        return finish()
    if not critique["supported"]:
        # Do not publish a card the critic rejected. The card stays in the
        # record for inspection; the outcome says it was not published.
        record["outcome"] = "refused"
        record["refusal_reason"] = "UNSUPPORTED_CLAIM"
        return finish()

    record["outcome"] = "answered"
    return finish()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--provider", default="mock",
                    choices=["anthropic", "openai", "ollama", "mock"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--planner", default="v1",
                    help="which prompts/plan_vN.md to use")
    ap.add_argument("--qid", help="run one question from questions_gold.csv")
    ap.add_argument("--all", action="store_true", help="run all 24")
    ap.add_argument("--out", default="runs.jsonl")
    ap.add_argument("--runs", type=int, default=1,
                    help="repeat, for the stability column")
    args = ap.parse_args(argv)

    model = args.model or {"mock": "mock",
                           "openai": "gpt-4o-mini"}.get(args.provider)
    llm = LLM(provider=args.provider,
              **({"model": model} if model else {}))
    wh = engine.load_warehouse(DATA)
    contract = V.load_contract(DATA)

    questions = []
    if args.all:
        questions = [(g["QID"], g["Question"]) for g in gold()]
    elif args.qid:
        g = next(x for x in gold() if x["QID"] == args.qid)
        questions = [(g["QID"], g["Question"])]
    elif args.question:
        questions = [("ad-hoc", args.question)]
    else:
        ap.error("give a question, --qid or --all")

    with open(args.out, "a", encoding="utf-8") as fh:
        for run in range(1, args.runs + 1):
            for qid, q in questions:
                rec = ask(q, llm, wh, contract, planner=args.planner)
                rec.update({"qid": qid, "run": run, "planner": args.planner,
                            "provider": args.provider, "model": llm.model})
                fh.write(json.dumps(rec, default=str) + "\n")
                print(f"{qid}  {rec['outcome']}  {str(rec['answer'])[:90]}")
    print(json.dumps(llm.spend(), indent=2))


if __name__ == "__main__":
    main()
