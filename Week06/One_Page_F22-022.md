# Week 6 — Query Optimization & Data Quality: one page

**Ahsan Ellahi · F22-022 · Python track (pandas + openpyxl), in place of a .pbix as the brief allows**

March reconciles exactly: **1,284 staging rows = 1,200 loaded + 24 rejected + 60 deduplicated**, with
**SUM(WeightKG) = 17,542,050 kg** and **SUM(FreightCostPKR) = PKR 147,037,000**. Extract landed every
line untouched, including the road file's blank line and `TOTAL` footer; a named transform step then
removed those two structural rows (the footer, 4,487,200 kg / PKR 32,259,500, is a useful control
total — it equals the road file's numeric sums), leaving the 1,284-row staging table the identity is
proved on.

## What I rejected, and why no transform recovers it

24 rows went to `RejectLog`, each with its source file, source line, raw business key, reason,
offending field and value, and the full raw record, so it can be corrected at source and re-submitted:
9 rows whose weight is text (`approx 7000`, `see note`, `n/a`, `unknown`, `TBC`, `--`, and `1.2e4` —
scientific notation sitting in a numeric column), 6 whose date does not parse as a real March day
(`00/00/0000`, `32/03/2026`, `2026/13/04`, `31/02/2026`, `Mar-2026`), 5 with negative weight, and 4
with a blank ShipmentID. Trimming, casing, casting and conforming fix values that are correct in the
wrong form; none of them can recover a weight that was never recorded, a day that does not exist, or
a grain that has no key — any number I put there would be invented, and loading the 9 text-weight
rows at zero would pass both totals with 1,209 rows and nine non-shipments in the fact. Just as
important is what I did not reject: the 3 negative-cost rows (MR-2203, RD-5568, RD-5224) are credit
notes, real adjustments that load as negatives; rejecting them would overstate revenue by PKR 283,000.

## What I routed to Unknown, and why that is not the same decision

21 rows loaded against the Unknown member at −1: **14 on Unknown city** and **7 on Unknown status**.
The six unresolved origin spellings are Keti Bandar Jetty (3 rows), Kotri Junction (3), Wagah Border
(2), Taftan Crossing (2), Torkham Gate (2) and Chaman Border (2); the unresolved statuses are
`held at customs` (4), `RTO` (2) and `Hold` (1). These shipments are intact — real date, weight and
cost — and only a descriptive lookup failed, which is the opposite of a reject, where the row itself
cannot sit on the grain. Deleting the 14 city rows would have produced a cleaner-looking model and
silently removed 195,150 kg of freight PakFreight actually moved (1,186 rows, 17,346,900 kg). Routing
to Unknown keeps the measures in every total, publishes the failure as a number with the spellings
attached, and hands the source owners a list they can fix; I also did not add the border crossings to
DimCity, because inventing dimension members and provinces is not conforming. The same discipline
fixed the customer count: 46 registry rows are 40 businesses registered twice under second spellings,
so DimCustomer merges them (aliases kept) and the board's number becomes 40, with no fact row or
total moving. The shipped DimDate was February only, so I rebuilt it gapless at 90 rows for 2026 Q1.

## The index I would build, and what it costs on every load

DateKey first, CustomerKey second. ShipmentID is perfectly selective (1.0) but nobody filters a
dashboard by consignment; ModeKey is filtered everywhere but has 3 values and 660 rows on Road
(selectivity 0.0025), so an index lookup still reads a third of the table and the engine scans.
DateKey has 31 values, selectivity 0.0258 and about 38.7 rows per day, every page filters on it, and
the fact grows by date so new rows append at the end of the index. CustomerKey (40 values,
selectivity 0.0333, 30 rows each) is the strongest column a human actually slices by. The cost is
paid on write, on every load: one index entry maintained per inserted or updated fact row — 1,200
index-entry writes for a full March load with DateKey alone, 2,400 with both — which is why indexes
are chosen from the arithmetic, not sprayed. And a dashboard that takes minutes on 1,200 rows is
almost never short of indexes: descriptive text in the fact, both-direction relationships and per-row
ratio measures each explain it, and no index rescues any of them.
