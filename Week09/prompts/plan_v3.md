Turn the question into a query plan.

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
