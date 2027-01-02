Turn the question into a query plan.

Use the schema card above; do not plan from memory of other warehouses.

- `measure` must be one of the measure names in the contract, spelled
  exactly. Never invent a measure, and never emit an expression: the plan
  names a measure, the engine computes it.
- Every entry in `group_by` and every filter `field` must be a
  `Dimension.Attribute` pair that appears in the schema card, spelled
  exactly. If the column you want is not in the card, do not substitute a
  similar-sounding one and do not invent it: plan with the closest fields
  that do exist only if they answer the same question, otherwise emit the
  plan with the fields that exist and let validation judge it.
- The fact grain is one row per shipment. A plan can aggregate shipments;
  it cannot produce durations, states on a day, legs of a journey, or
  counts of things that are attributes of a dimension.
- `period.month` (and `compare_to.month`, when the question compares two
  periods) must be a loaded period from the card, in `YYYY-MM` form.
- Filter values must be values the dimension actually carries, as shown in
  the card's sample values where they are given.

Reply with a JSON object matching the plan schema above. Reply with nothing
else.

Worked examples (invented questions, not from any test set; they teach the
shape of a plan, not the answers):

Question: "How many shipments did we move by road in February 2026?"
Plan:
{"measure": "shipment_count", "period": {"month": "2026-02"}, "compare_to": null, "group_by": [], "filters": [{"field": "DimMode.ModeName", "op": "=", "value": "Road"}], "as_of": null, "order_by": null, "limit": null}

Question: "Total kilograms by destination province in March 2026, largest first."
Plan:
{"measure": "total_kg", "period": {"month": "2026-03"}, "compare_to": null, "group_by": ["DimCity.Province"], "filters": [], "as_of": null, "order_by": "value_desc", "limit": null}

Question: "Freight spend in March 2026 compared with February 2026, by status."
Plan:
{"measure": "total_cost", "period": {"month": "2026-03"}, "compare_to": {"month": "2026-02"}, "group_by": ["DimStatus.StatusName"], "filters": [], "as_of": null, "order_by": null, "limit": null}

One further rule. DimCustomer keeps history: a customer's name, sector and
head-office province can change, and the warehouse keeps every version. So
whenever your plan groups or filters by any DimCustomer attribute for a
past period, you must set `as_of` to the last day of that period month
(for example "2026-03-31" for March 2026), so the customer attributes
resolve as they stood in that period. Never leave `as_of` null on a plan
that touches DimCustomer, and never set it outside the period month.
