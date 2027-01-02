"""
evaluate.py — score a run against the gold set.

The comparison functions are given, so that every submission scores the
same output the same way. The metrics and the report are implemented here.

A language model is not deterministic, so this file does not say "the
system works". It says what happened on 24 questions, per planner variant,
per run — refusals and failures counted separately, always.

    python evaluate.py runs.jsonl --out eval_report.md
"""

import argparse
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("ASKDW_DATA", os.path.join(HERE, "data"))
CLASSES = ["answerable", "answerable_as_of", "ambiguous", "unsupportable",
           "out_of_grain", "no_such_attribute"]


# ------------------------------------------------------------------ GIVEN
def canon_number(text):
    """One way of writing a number, so 8.382 and 8.3820 and '8.3820' agree."""
    try:
        return f"{float(str(text).replace(',', '').strip()):.4f}"
    except (TypeError, ValueError):
        return None


def canon_answer(value, shape):
    """
    Canonical form of one answer, for comparison with the Expected column.

      scalar  -> '147037000' or '8.3820'
      table   -> 'label=value;label=value', sorted by label
      refusal -> 'refuse: CODE'
      clarify -> 'clarify: ...'  (compared loosely: the code, not the wording)
    """
    if value is None:
        return "none"
    if shape == "table":
        if isinstance(value, str):
            return value.strip()   # e.g. a refusal where a table was due
        if isinstance(value, dict):
            pairs = value.items()
        else:
            pairs = [(r["label"], r["value"]) for r in value]
        return ";".join(f"{k}={canon_number(v) if '.' in str(v) else int(float(v))}"
                        for k, v in sorted(pairs))
    s = str(value).strip()
    if s.startswith(("refuse", "clarify")):
        return s.split(":")[0].strip() + ": " + s.split(":", 1)[1].strip()
    n = canon_number(s)
    if n is None:
        return s
    return n if "." in s else str(int(float(n)))


def matches(got, expected, shape):
    """Scalar and table answers must match exactly. A refusal must match its CODE."""
    g, e = canon_answer(got, shape), canon_answer(expected, shape)
    if shape in ("refusal", "clarify"):
        return g.split(":")[0] == e.split(":")[0] and (
            shape == "clarify" or g.split(":")[1].strip() == e.split(":")[1].strip())
    if shape == "scalar" and e.endswith(".0000") is False and "." not in e:
        return g.replace(".0000", "") == e
    return g == e


def load(answers_path):
    gold = {}
    with open(os.path.join(DATA, "questions_gold.csv"), newline="",
              encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            gold[row["QID"]] = row
    runs = []
    with open(answers_path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                runs.append(json.loads(line))
    return gold, runs


# ---------------------------------------------------------------- metrics
def _record_answer(rec, gold_row):
    """What the system effectively answered, in gold-comparable form."""
    outcome = rec.get("outcome")
    if outcome == "answered":
        return rec.get("answer_value")
    if outcome == "refused":
        return f"refuse: {rec.get('refusal_reason')}"
    if outcome == "clarified":
        return f"clarify: {rec.get('refusal_reason')}"
    return None          # failed: not a refusal, not an answer


def _is_correct(rec, gold_row):
    shape = gold_row["ExpectedShape"]
    got = _record_answer(rec, gold_row)
    if got is None:
        return False
    if shape == "table" and isinstance(gold_row["Expected"], str):
        # Gold tables are stored as 'label=value;label=value'; parse them
        # into the dict form canon_answer compares.
        expected = dict(pair.split("=", 1)
                        for pair in gold_row["Expected"].split(";"))
        return matches(got, expected, shape)
    if shape == "clarify":
        # A clarification is correct when the system clarified; the reason
        # code is scored separately in reason_accuracy's clarify column.
        return rec.get("outcome") == "clarified"
    return matches(got, gold_row["Expected"], shape)


def score_variant(gold, runs):
    """All T5 metrics for one planner variant's records."""
    planned = [r for r in runs if r.get("plan_initial") is not None
               or r.get("plan") is not None]
    valid_first = [r for r in planned
                   if not any(v.get("stage") == "plan"
                              for v in r.get("violations") or [])]
    invalid_first = [r for r in planned if r not in valid_first]
    rescued = [r for r in invalid_first
               if r.get("outcome") in ("answered", "refused")
               and r.get("repairs", 0) >= 1
               and r.get("refusal_reason") not in
               ("NO_OVERLAP", "BELOW_VOLUME_FLOOR")]
    # A repair "saved" a plan when the final plan validated and executed
    # (answered), or was refused for a content reason after repair.
    rescued = [r for r in invalid_first if r.get("outcome") == "answered"]

    routed = [r for r in runs if isinstance(r.get("route"), dict)]
    class_ok = [r for r in routed
                if r["route"].get("class") == gold[r["qid"]]["ExpectedClass"]]

    numeric = [r for r in runs
               if gold[r["qid"]]["ExpectedShape"] in ("scalar", "table")]
    numeric_ok = [r for r in numeric if _is_correct(r, gold[r["qid"]])]

    must_refuse = [r for r in runs
                   if gold[r["qid"]]["ExpectedShape"] == "refusal"]
    refused = [r for r in runs if r.get("outcome") == "refused"]
    correct_refusals = [r for r in must_refuse
                        if r.get("outcome") == "refused"]
    reason_ok = [r for r in correct_refusals
                 if r.get("refusal_reason") ==
                 gold[r["qid"]]["RefusalReason"]]

    by_qid = collections.defaultdict(list)
    for r in runs:
        by_qid[r["qid"]].append(r)
    stable = 0
    for qid, recs in by_qid.items():
        answers = {json.dumps(_record_answer(r, gold[qid]), sort_keys=True,
                              default=str) for r in recs}
        if len(answers) == 1:
            stable += 1

    spend_calls = sum((r.get("spend") or {}).get("calls", 0) for r in runs)
    spend_in = sum((r.get("spend") or {}).get("input_tokens", 0) for r in runs)
    spend_out = sum((r.get("spend") or {}).get("output_tokens", 0)
                    for r in runs)
    spend_cache = sum((r.get("spend") or {}).get("cache_read_tokens", 0)
                      for r in runs)
    spend_usd = sum((r.get("spend") or {}).get("usd", 0.0) for r in runs)
    answered = [r for r in runs if r.get("outcome") == "answered"]

    def rate(num, den):
        return None if den == 0 else round(num / den, 4)

    return {
        "records": len(runs),
        "questions": len(by_qid),
        "runs_per_question": max((len(v) for v in by_qid.values()), default=0),
        "plan_valid_rate": rate(len(valid_first), len(planned)),
        "plans_planned": len(planned),
        "repair_rescue_rate": rate(len(rescued), len(invalid_first)),
        "plans_invalid_first": len(invalid_first),
        "class_accuracy": rate(len(class_ok), len(routed)),
        "numeric_exact": f"{len(numeric_ok)}/{len(numeric)}",
        "numeric_exact_rate": rate(len(numeric_ok), len(numeric)),
        "refusal_recall": rate(len(correct_refusals), len(must_refuse)),
        "refusal_precision": rate(
            len([r for r in refused
                 if gold[r["qid"]]["ExpectedShape"] == "refusal"]),
            len(refused)),
        "reason_accuracy": rate(len(reason_ok), len(correct_refusals)),
        "stability": f"{stable}/{len(by_qid)}",
        "outcomes": dict(collections.Counter(r.get("outcome") for r in runs)),
        "spend": {
            "calls": spend_calls, "input_tokens": spend_in,
            "output_tokens": spend_out, "cache_read_tokens": spend_cache,
            "usd": round(spend_usd, 6),
            "usd_per_answered": (round(spend_usd / len(answered), 6)
                                 if answered else None),
            "answered": len(answered),
        },
    }


def score(gold, runs):
    """Metrics per planner variant, plus the misses. Refusals != failures."""
    by_variant = collections.defaultdict(list)
    for r in runs:
        by_variant[r.get("planner") or "unknown"].append(r)
    variants = {name: score_variant(gold, recs)
                for name, recs in sorted(by_variant.items())}
    misses = []
    for r in runs:
        g = gold.get(r["qid"])
        if g is None or _is_correct(r, g):
            continue
        misses.append({
            "qid": r["qid"], "planner": r.get("planner"), "run": r.get("run"),
            "question": g["Question"], "expected_class": g["ExpectedClass"],
            "routed_class": (r.get("route") or {}).get("class"),
            "expected": g["Expected"], "outcome": r.get("outcome"),
            "got": _record_answer(r, g),
            "refusal_reason": r.get("refusal_reason"),
        })
    providers = sorted({f"{r.get('provider')}/{r.get('model')}"
                        for r in runs})
    return {"variants": variants, "misses": misses, "providers": providers,
            "confusion": confusion(gold, runs)}


def confusion(gold, runs):
    """Six by six, expected class against routed class (all records)."""
    matrix = {exp: {got: 0 for got in CLASSES + ["<none>"]}
              for exp in CLASSES}
    for r in runs:
        exp = gold[r["qid"]]["ExpectedClass"]
        got = (r.get("route") or {}).get("class") or "<none>"
        if got not in matrix[exp]:
            got = "<none>"
        matrix[exp][got] += 1
    return matrix


def _fmt(value):
    return "n/a" if value is None else str(value)


def report(metrics, path):
    """Write eval_report.md: metrics, ablation, confusion, misses, bill."""
    lines = []
    lines.append("# Evaluation report — askdw, Week 9")
    lines.append("")
    lines.append("Providers/models in this runs file: " +
                 (", ".join(metrics["providers"]) or "none recorded") + ".")
    if any(p.startswith("mock/") for p in metrics["providers"]):
        lines.append("")
        lines.append("**This report was generated from `--provider mock` "
                     "records.** The mock returns canned replies so the "
                     "pipeline can be built and tested; a mock run is not "
                     "a measurement of any model and scores nothing on the "
                     "prompt-ablation or stability claims. The numbers "
                     "below describe the pipeline's behaviour on canned "
                     "input, and the real-model run (see README) must "
                     "replace them before any claim is made.")
    lines.append("")
    lines.append("## Metrics by planner variant (the ablation)")
    lines.append("")
    lines.append("| Variant | Records | plan_valid_rate | "
                 "repair_rescue_rate | class_accuracy | numeric_exact | "
                 "refusal_recall | refusal_precision | reason_accuracy | "
                 "stability |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for name, m in metrics["variants"].items():
        lines.append(
            f"| {name} | {m['records']} | {_fmt(m['plan_valid_rate'])} | "
            f"{_fmt(m['repair_rescue_rate'])} | {_fmt(m['class_accuracy'])} | "
            f"{m['numeric_exact']} | {_fmt(m['refusal_recall'])} | "
            f"{_fmt(m['refusal_precision'])} | "
            f"{_fmt(m['reason_accuracy'])} | {m['stability']} |")
    lines.append("")
    lines.append("Outcomes (refusals and failures are different numbers):")
    lines.append("")
    for name, m in metrics["variants"].items():
        lines.append(f"- {name}: {m['outcomes']}")
    lines.append("")
    lines.append("## Router confusion matrix (expected rows, routed columns)")
    lines.append("")
    header = "| expected \\ routed | " + " | ".join(CLASSES + ["<none>"]) + " |"
    lines.append(header)
    lines.append("|" + "---|" * (len(CLASSES) + 2))
    for exp in CLASSES:
        row = metrics["confusion"][exp]
        lines.append(f"| {exp} | " +
                     " | ".join(str(row[c]) for c in CLASSES + ["<none>"]) +
                     " |")
    lines.append("")
    lines.append("## Questions the system got wrong")
    lines.append("")
    if not metrics["misses"]:
        lines.append("None in this runs file.")
    else:
        lines.append("| QID | Variant | Run | Expected class | Routed | "
                     "Expected | Outcome | Got |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for miss in metrics["misses"]:
            lines.append(
                f"| {miss['qid']} | {miss['planner']} | {miss['run']} | "
                f"{miss['expected_class']} | {miss['routed_class']} | "
                f"{miss['expected']} | {miss['outcome']} | {miss['got']} |")
    lines.append("")
    lines.append("## The bill")
    lines.append("")
    lines.append("| Variant | Calls | Input tokens | Output tokens | "
                 "Cache-read tokens | USD | Answered | USD/answered |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for name, m in metrics["variants"].items():
        s = m["spend"]
        lines.append(
            f"| {name} | {s['calls']} | {s['input_tokens']} | "
            f"{s['output_tokens']} | {s['cache_read_tokens']} | {s['usd']} | "
            f"{s['answered']} | {_fmt(s['usd_per_answered'])} |")
    lines.append("")
    lines.append("A cache-read count of zero on a real Anthropic run means "
                 "something in the system prompt is changing between calls "
                 "when it should be byte-identical.")
    lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", nargs="?", default="runs.jsonl")
    ap.add_argument("--out", default="eval_report.md")
    args = ap.parse_args(argv)
    gold, runs = load(args.answers)
    if not runs:
        sys.exit(f"{args.answers} is empty — run askdw.py --all first")
    print(f"{len(runs)} records over {len({r['qid'] for r in runs})} "
          f"questions, {len({r.get('planner') for r in runs})} planner "
          "variant(s)")
    report(score(gold, runs), args.out)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
