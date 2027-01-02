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
