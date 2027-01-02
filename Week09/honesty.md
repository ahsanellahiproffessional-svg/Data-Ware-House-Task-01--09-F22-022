# Honesty — Week 9, Task 4

## Status of the critique runs

The critique call was run for real on 31 December 2026 against the
OpenAI API, model `gpt-4o-mini` (served as `gpt-4o-mini-2024-07-18`),
using this submission's own `prompts/critique.md` and critique schema,
with the result table from `data/narrations.md` as the table and each
paragraph as the card. Three calls, USD 0.0004. Verbatim verdicts:

- **N1: `supported: false`.** Violations: (1) claim "Cost per kilogram
  was 8.3820 in March against 8.3090 in February, a rise of 0.0730 per
  kilogram (+0.88%)." — why: "The table supports the individual PKR/kg
  values for each mode but does not provide confirmation of the 'total
  freight cost over total kilograms' from the 1,200 March rows, therefore
  the cause of the rise cannot be validated." (2) claim "Measured as
  total freight cost over total kilograms, over all 1,200 March rows." —
  why: "The table does not include any information on the number of rows
  or how they relate to the costs, meaning this claim about 'all 1,200
  March rows' cannot be confirmed."
- **N2: `supported: false`.** Violation: claim "\"with every mode
  contributing to the 0.0730 per kilogram increase\"" — why: "The table
  shows that the price per kilogram for Marine decreased from 7.8354 in
  February to 7.5337 in March, which does not support the claim that
  every mode contributed to the overall increase."
- **N3: `supported: false`.** Violations: (1) claim "\"down 2.9% as
  customers shifted freight to Sindh\"" — why: "The table does not
  provide data on volumes for Punjab or Sindh, nor does it contain
  information regarding any shifts in freight volumes between
  provinces." (2) claim "\"Punjab remains our largest province at
  7,344,400 kg\"" — why: "The table does not include any specific
  volume data for Punjab."

So the real critic caught both unsupported narrations, including N3 —
the causal clause about a thing the table never mentioned — because
the critique prompt explicitly instructs that a cause claim is
supported only if the table contains the thing said to be the cause.
But it also rejected N1, the supported one, over the row count and the
measure definition, which are true and are exactly the lines an answer
card is supposed to carry; they are simply not in the mode table it was
handed. That is the honest result: the critic is a filter with errors
in both directions, not a proof. In the full pipeline this shows up as
correct answers refused as `UNSUPPORTED_CLAIM` (see `eval_report.md`,
e.g. v4 run 2 refused Q01, Q02, Q03 and Q05 after computing them
correctly). The judgement below is mine, from the numbers in
`data/narrations.md`.

## The three narrations

The table: February to March cost per kilogram by mode. Marine fell from
7.8354 to 7.5337 (−0.3017), Rail rose from 8.7553 to 9.4187 (+0.6634),
Road fell from 7.8674 to 7.0659 (−0.8014), and the all-mode figure rose
from 8.3090 to 8.3820 (+0.0730, +0.88%), because Rail — the expensive mode
— kept about 51% of the kilograms while Marine's share fell and Road's
rose.

- **N1 is supported.** "Cost per kilogram was 8.3820 in March against
  8.3090 in February, a rise of 0.0730 per kilogram (+0.88%). Measured as
  total freight cost over total kilograms, over all 1,200 March rows."
  Every number is in the table or is the table's own arithmetic, the
  measure is named the way `measures.yaml` defines it (SUM over SUM), and
  the row count is stated. This is what an answer card is for.
- **N2 is not supported, and it contradicts the table.** "Costs rose
  across the network in March, with every mode contributing to the 0.0730
  per kilogram increase." Two of the three modes got cheaper: Marine fell
  0.3017 and Road fell 0.8014. Only Rail rose. The total in the sentence
  is real; the word "every" is not in the table and is false against it.
  A critic given the table should catch this one, because the evidence
  against it is sitting in the same rows it was given.
- **N3 is not supported, and it contradicts nothing in the table.**
  "Punjab remains our largest province at 7,344,400 kg, down 2.9% as
  customers shifted freight to Sindh." The table contains no province at
  all, so nothing in it refutes the sentence. Worse, the number is real
  arithmetic: 7,344,400 kg is March freight resolved against *current*
  customer versions. The correct March figure, as of 2026-03-31, is
  7,566,850 kg. The 222,450 kg difference is not freight moving to Sindh;
  it is three head offices moving province in April (two out of Punjab,
  one in), applied backwards to March. The only false part is the causal
  clause — "as customers shifted freight" — about a thing the table never
  mentioned. This is the claim a critic is expected to let through, and
  the reason is structural: a critic can check a card against a table,
  but it cannot check a clause about the world against a table that is
  silent about the world. A second model is a filter, not a proof. What
  makes the answer checkable is the card naming the measure, the filters,
  the `as_of`, the row count and the uncovered kilograms — six lines a
  human can check in ten seconds. With `as_of: 2026-03-31` printed on the
  card, N3's number could not have been produced at all.

## The four as-of answers, and the two empty ones

With `as_of: 2026-03-31` (validator rule R5 requires it):

| QID | Answer |
|---|---|
| Q05 | Balochistan 1,863,700 · Islamabad ICT 340,650 · Khyber Pakhtunkhwa 2,162,900 · Punjab 7,566,850 · Sindh 5,607,950 kg |
| Q06 | Electronics sector: 412,400 kg on 28 rows |
| Q07 | Keamari Cold Storage: PKR 4,469,500 on 33 rows |
| Q08 | Punjab-based customers: 7,566,850 kg |

With `as_of` removed, the same plans answer instead: Q05 Punjab
7,344,400, Sindh 5,892,350, Khyber Pakhtunkhwa 1,832,450, Islamabad ICT
609,150 (total still 17,542,050 — 883,350 kg in the wrong province, and
nothing looks wrong); Q08 7,344,400; and **Q06 and Q07 return no rows at
all**, because Clifton Electronics was re-classified from Electronics to
Retail on 2026-04-05 and Keamari Cold Storage was renamed on 2026-04-15,
so neither filter matches any current version. Those two empty results
are the dangerous ones: narrated carelessly they become "PakFreight
shipped nothing for Electronics in March", a confident falsehood with a
measure name and a row count attached. In this pipeline they cannot
occur — R5 rejects the plan before the engine runs — and if an empty
result ever does occur, `askdw.py` refuses it as `EMPTY_RESULT` rather
than narrating it as a zero.

## Refusals

The twelve questions that must be refused carry these reason codes:
`BELOW_VOLUME_FLOOR` (Q13, Q14, Q16 — no February lane clears the floor
of 10; the busiest carries 7 and 13 of 20 lanes carry one shipment),
`NO_OVERLAP` (Q15 — February's 34 rows all carry CustomerKey = −1, so
there is no customer to compare), `OUT_OF_GRAIN` (Q17–Q20 — durations,
a stock-on-a-day, journey legs and a per-kilometre rate are not in a
one-row-per-shipment fact with a distance *band*), and
`NO_SUCH_ATTRIBUTE` (Q21–Q24 — no tier, no driver, no fuel split, and
`IsContainerised` is an attribute of the mode, not a container count).
No lane is named as a finding anywhere in this submission's output (the
lane in Q14 appears only inside the recorded question text). The four ambiguous
questions (Q09–Q12) are clarified, not refused and not guessed:
`NO_PERIOD`, `NO_MEASURE`, `NO_PERIOD`, `RELATIVE_DATE`.
