# Week 5 — Written Part

**Student:** Ahsan Ellahi · **Roll number:** F22-022 · **Track:** Python (pandas),
as allowed by the brief in place of a `.pbix` file.

## What makes two rows a duplicate, and why the test cannot run before the trim

Two rows are duplicates when they carry the same business key — the same
`ShipmentID` — once the text has been canonicalised. The test is therefore
`drop_duplicates(subset=["ShipmentID"])`, run on the combined table after
trim, clean and uppercase, never a bare whole-row comparison.

It cannot run before the trim because until then the comparison is between
raw spellings, not values. One trailing space or a lower-case `rd-505` makes
the same consignment compare as two different shipments. Night 1 hides this:
the two `RD-505` rows are byte-identical, so even deduplicating first still
gives 34 rows and 578,650 kg. Night 2 exposes it: the second `RD-508`
differs from the first by one trailing space in its status, and
dedup-before-trim loads 36 rows and 591,550 kg instead of 35 rows and
584,950 kg. The rule exists for the file nobody has seen yet, which is the
whole point of a pipeline that reruns at 02:00 unattended.

## What happens to a row whose city cannot be resolved, and why that is not "delete it"

The row is kept. City keys are assigned by a left-outer merge against the
alias lookup built from `DimCity.RawAliases` (23 spellings, 14 city keys);
a spelling that matches nothing leaves a null key, which is replaced with
`-1`, the Unknown member of `DimCity`, and the row is counted and reported
with the unresolved spelling named.

Deleting it would be a false statement about the business: the shipment
happened, its weight and cost are real, and removing it moves the totals
(578,650 kg on night 1) while making the dashboard look complete. Routing
to Unknown keeps the row in every grand total, shows it honestly as
Unknown in every breakdown, and logs it so the alias map can be extended
deliberately — with someone who knows whether the new spelling is its own
city or belongs to an existing one. Integrity is logging the rows you could
not fix, not dropping them quietly.

## The `-1` count, as a number, for both nights

- **Night 1 (`data/source/`): 0 rows** carry a `-1` city key. This was
  counted after the merges, not assumed: every origin and destination
  spelling in the 34 loaded rows matched the 23-spelling alias lookup, and
  the unresolved list printed empty. Zero is right here only because the
  alias map happens to cover these files, so the count is printed rather
  than asserted.
- **Night 2 (`data/source/night2/`): 1 row** carries a `-1` city key —
  `RD-513`, shipping from **Chaman Border**, which no alias resolves. The
  row stays in the fact table with `OriginCityKey = -1` (and
  `RouteKey = -1`), and its 6,300 kg and PKR 52,000 remain in the totals:
  35 rows, 584,950 kg, PKR 4,860,000, 3 distinct statuses, 5 Delayed rows.

## Refresh test evidence

The same pipeline was pointed at `data/source/night2/` with no step changed.
Before/after numbers are in `output/refresh_test_output.txt` and
`output/refresh_before_after.png`. As this is the Python track, that printed
output is the honest equivalent of the before-and-after screenshot; no
Power BI screenshot is claimed.
