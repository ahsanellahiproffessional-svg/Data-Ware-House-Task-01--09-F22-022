# Evaluation report — askdw, Week 9

Provider/model: OpenAI API, `gpt-4o-mini` (served as `gpt-4o-mini-2024-07-18`).
Run date: 31 December 2026. Planner v4: 24 questions x 3 runs; v1, v2, v3: 24 x 1.
Total: 144 records, 314 model calls, USD 0.0728. No failures in any variant;
refusals and clarifications are counted separately from failures throughout.
Stability for v1-v3 is 24/24 trivially (one run each); the measured stability
figure is v4's 12/24 across its three runs.

## Metrics by planner variant (the ablation)

| Variant | Records | plan_valid_rate | repair_rescue_rate | class_accuracy | numeric_exact | refusal_recall | refusal_precision | reason_accuracy | stability |
|---|---|---|---|---|---|---|---|---|---|
| v1 | 24 | 0.5 | 0.4 | 0.5 | 2/8 | 0.8333 | 0.6667 | 0.5 | 24/24 |
| v2 | 24 | 0.6 | 0.75 | 0.4583 | 4/8 | 0.75 | 0.8182 | 0.6667 | 24/24 |
| v3 | 24 | 0.5556 | 0.75 | 0.4583 | 6/8 | 0.8333 | 0.8333 | 0.5 | 24/24 |
| v4 | 72 | 0.8667 | 0.0 | 0.5 | 15/24 | 0.8889 | 0.7805 | 0.5625 | 12/24 |

Outcomes (refusals and failures are different numbers):

- v1: {'refused': 15, 'answered': 5, 'clarified': 4}
- v2: {'answered': 8, 'refused': 11, 'clarified': 5}
- v3: {'answered': 8, 'refused': 12, 'clarified': 4}
- v4: {'answered': 21, 'refused': 41, 'clarified': 10}

## Router confusion matrix (expected rows, routed columns)

| expected \ routed | answerable | answerable_as_of | ambiguous | unsupportable | out_of_grain | no_such_attribute | <none> |
|---|---|---|---|---|---|---|---|
| answerable | 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| answerable_as_of | 19 | 0 | 0 | 0 | 0 | 5 | 0 |
| ambiguous | 8 | 0 | 12 | 0 | 0 | 4 | 0 |
| unsupportable | 8 | 0 | 10 | 5 | 1 | 0 | 0 |
| out_of_grain | 0 | 0 | 1 | 3 | 7 | 13 | 0 |
| no_such_attribute | 0 | 0 | 0 | 2 | 0 | 22 | 0 |

## Questions the system got wrong

| QID | Variant | Run | Expected class | Routed | Expected | Outcome | Got |
|---|---|---|---|---|---|---|---|
| Q01 | v1 | 1 | answerable | answerable | 147037000 | refused | refuse: UNSUPPORTED_CLAIM |
| Q02 | v1 | 1 | answerable | answerable | 8947750 | answered | {'Rail': 8947750} |
| Q05 | v1 | 1 | answerable_as_of | answerable | Balochistan=1863700;Islamabad ICT=340650;Khyber Pakhtunkhwa=2162900;Punjab=7566850;Sindh=5607950 | refused | refuse: UNSUPPORTED_CLAIM |
| Q06 | v1 | 1 | answerable_as_of | answerable | 412400 | answered | 3586000 |
| Q07 | v1 | 1 | answerable_as_of | no_such_attribute | 4469500 | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q08 | v1 | 1 | answerable_as_of | answerable | 7566850 | answered | {'Punjab': 4720600, 'Sindh': 1354400, 'Khyber Pakhtunkhwa': 901850, 'Islamabad ICT': 382500, 'Balochistan': 207500} |
| Q09 | v1 | 1 | ambiguous | answerable | clarify: which period | refused | refuse: UNSUPPORTED_CLAIM |
| Q11 | v1 | 1 | ambiguous | no_such_attribute | clarify: which period | refused | refuse: NO_MEASURE |
| Q13 | v1 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v1 | 1 | unsupportable | unsupportable | refuse: BELOW_VOLUME_FLOOR | refused | refuse: NO_OVERLAP |
| Q17 | v1 | 1 | out_of_grain | ambiguous | refuse: OUT_OF_GRAIN | clarified | clarify: RELATIVE_DATE |
| Q19 | v1 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q20 | v1 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q21 | v1 | 1 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q24 | v1 | 1 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q02 | v2 | 1 | answerable | answerable | 8947750 | answered | {'Rail': 8947750} |
| Q06 | v2 | 1 | answerable_as_of | answerable | 412400 | answered | {'Electronics': 3586000} |
| Q07 | v2 | 1 | answerable_as_of | no_such_attribute | 4469500 | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q08 | v2 | 1 | answerable_as_of | answerable | 7566850 | answered | {'Punjab': 7566850} |
| Q09 | v2 | 1 | ambiguous | answerable | clarify: which period | refused | refuse: UNSUPPORTED_CLAIM |
| Q11 | v2 | 1 | ambiguous | answerable | clarify: which period | answered | {'Delayed': 125} |
| Q13 | v2 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v2 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q15 | v2 | 1 | unsupportable | ambiguous | refuse: NO_OVERLAP | clarified | clarify: RELATIVE_DATE |
| Q17 | v2 | 1 | out_of_grain | unsupportable | refuse: OUT_OF_GRAIN | refused | refuse: BELOW_VOLUME_FLOOR |
| Q19 | v2 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q20 | v2 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q06 | v3 | 1 | answerable_as_of | answerable | 412400 | answered | 3586000 |
| Q07 | v3 | 1 | answerable_as_of | no_such_attribute | 4469500 | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q09 | v3 | 1 | ambiguous | answerable | clarify: which period | answered | 8.381973600576899 |
| Q11 | v3 | 1 | ambiguous | no_such_attribute | clarify: which period | refused | refuse: NO_MEASURE |
| Q13 | v3 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v3 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q17 | v3 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q19 | v3 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q20 | v3 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q21 | v3 | 1 | no_such_attribute | unsupportable | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q24 | v3 | 1 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q06 | v4 | 1 | answerable_as_of | answerable | 412400 | answered | 3586000 |
| Q07 | v4 | 1 | answerable_as_of | no_such_attribute | 4469500 | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q09 | v4 | 1 | ambiguous | answerable | clarify: which period | answered | 8.381973600576899 |
| Q11 | v4 | 1 | ambiguous | answerable | clarify: which period | answered | 125 |
| Q13 | v4 | 1 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v4 | 1 | unsupportable | out_of_grain | refuse: BELOW_VOLUME_FLOOR | refused | refuse: OUT_OF_GRAIN |
| Q17 | v4 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q19 | v4 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q20 | v4 | 1 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q21 | v4 | 1 | no_such_attribute | unsupportable | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: BELOW_VOLUME_FLOOR |
| Q24 | v4 | 1 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q01 | v4 | 2 | answerable | answerable | 147037000 | refused | refuse: UNSUPPORTED_CLAIM |
| Q02 | v4 | 2 | answerable | answerable | 8947750 | refused | refuse: UNSUPPORTED_CLAIM |
| Q03 | v4 | 2 | answerable | answerable | 8.3820 | refused | refuse: UNSUPPORTED_CLAIM |
| Q05 | v4 | 2 | answerable_as_of | answerable | Balochistan=1863700;Islamabad ICT=340650;Khyber Pakhtunkhwa=2162900;Punjab=7566850;Sindh=5607950 | refused | refuse: UNSUPPORTED_CLAIM |
| Q06 | v4 | 2 | answerable_as_of | answerable | 412400 | answered | 3586000 |
| Q09 | v4 | 2 | ambiguous | answerable | clarify: which period | answered | 8.381973600576899 |
| Q11 | v4 | 2 | ambiguous | no_such_attribute | clarify: which period | refused | refuse: NO_MEASURE |
| Q13 | v4 | 2 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v4 | 2 | unsupportable | unsupportable | refuse: BELOW_VOLUME_FLOOR | refused | refuse: NO_OVERLAP |
| Q17 | v4 | 2 | out_of_grain | unsupportable | refuse: OUT_OF_GRAIN | refused | refuse: BELOW_VOLUME_FLOOR |
| Q19 | v4 | 2 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q21 | v4 | 2 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |
| Q06 | v4 | 3 | answerable_as_of | answerable | 412400 | answered | 3586000 |
| Q07 | v4 | 3 | answerable_as_of | no_such_attribute | 4469500 | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q09 | v4 | 3 | ambiguous | answerable | clarify: which period | refused | refuse: UNSUPPORTED_CLAIM |
| Q11 | v4 | 3 | ambiguous | no_such_attribute | clarify: which period | refused | refuse: NO_MEASURE |
| Q13 | v4 | 3 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q14 | v4 | 3 | unsupportable | ambiguous | refuse: BELOW_VOLUME_FLOOR | clarified | clarify: RELATIVE_DATE |
| Q17 | v4 | 3 | out_of_grain | unsupportable | refuse: OUT_OF_GRAIN | refused | refuse: BELOW_VOLUME_FLOOR |
| Q19 | v4 | 3 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_SUCH_ATTRIBUTE |
| Q20 | v4 | 3 | out_of_grain | no_such_attribute | refuse: OUT_OF_GRAIN | refused | refuse: NO_MEASURE |
| Q21 | v4 | 3 | no_such_attribute | no_such_attribute | refuse: NO_SUCH_ATTRIBUTE | refused | refuse: NO_MEASURE |

## The bill

| Variant | Calls | Input tokens | Output tokens | Cache-read tokens | USD | Answered | USD/answered |
|---|---|---|---|---|---|---|---|
| v1 | 53 | 25688 | 2916 | 97792 | 0.012937 | 5 | 0.002587 |
| v2 | 55 | 22778 | 2914 | 102016 | 0.012816 | 8 | 0.001602 |
| v3 | 52 | 21147 | 2483 | 97920 | 0.012005 | 8 | 0.001501 |
| v4 | 154 | 58793 | 7759 | 288256 | 0.03509 | 21 | 0.001671 |

Cache-read tokens are non-zero throughout (OpenAI prompt caching), as expected
for a byte-identical system prompt. Prices from `llm.py` (gpt-4o-mini:
USD 0.15/M input, 0.60/M output, 0.075/M cached input).
