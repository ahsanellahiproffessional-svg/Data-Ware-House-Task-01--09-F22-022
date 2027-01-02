# PakFreight Exception Report — April Monitoring Run

Ahsan Ellahi (F22-022)

## 1. The Breach
- **Breached KPI:** Cost per kg (alongside Delayed rate in **AMBER** and Unknown-key rate in **RED**; Load reject rate is **GREEN**).
- **Actual:** `PKR 8.3820/kg` (`PKR 147,037,000` across `17,542,050 kg` in March)
- **Target:** `PKR 8.31/kg` (February baseline `PKR 8.3090/kg`, held)
- **Variance:** `+0.0720/kg` vs target (`+0.0730/kg` or `+0.88%` month-on-month)
- **State:** **AMBER** (above the `8.31` target and the `8.35` amber threshold; below the `8.40` red threshold)

| KPI | Actual | Target | Variance | State |
| :--- | ---: | ---: | ---: | :--- |
| Cost per kg | 8.3820 | 8.31 | +0.0720 | AMBER |
| Delayed rate | 10.4167 | 10.00 | +0.4167 | AMBER |
| Unknown-key rate | 1.7500 | 1.00 | +0.7500 | RED |
| Load reject rate | 1.8692 | 2.00 | -0.1308 | GREEN |

---

## 2. The Cause & Reconciled Decomposition
Although **Marine** (`7.8354 -> 7.5337`, `-0.3017/kg`) and **Road** (`7.8674 -> 7.0659`, `-0.8014/kg`) both got cheaper in March, overall cost per kilogram rose by **`+0.0730/kg`** because **Rail**—which carries half of PakFreight's tonnage (`51.02% -> 51.01%`)—increased by **`+0.6634/kg`** (`8.7553 -> 9.4187`).

- **Rate Effect** (holding tonnage mix at February shares): **`+0.1243/kg`**
  - Rail: `0.5102 × (+0.6634) = +0.3385/kg`
  - Marine: `0.3569 × (-0.3017) = -0.1077/kg`
  - Road: `0.1329 × (-0.8014) = -0.1065/kg`
- **Mix Effect** (tonnage shift evaluated at March rates): **`-0.0513/kg`**
  - Freight volume shifted out of Marine (`-10.89 pp`) into cheaper Road (`+10.91 pp`), partially masking Rail's price increase.
- **Reconciliation:** `+0.1243 + (-0.0513) = +0.0730/kg` (reconciles to `8.3820 - 8.3090 = +0.0730/kg`).

### Why `share_mar × rate_mar − share_feb × rate_feb` Is Not an Explanation
Computing `share_mar × rate_mar − share_feb × rate_feb` fuses two distinct causes—unit rate change and tonnage share change—into a single column. Even though the mode figures sum to `+0.0730/kg`, that formula reports Road as contributing `+0.6645/kg` to the increase when Road's actual rate **fell** by `0.8014/kg` (`7.8674 -> 7.0659`). Road's positive number comes entirely from its tonnage share nearly doubling (`13.29% -> 24.20%`), not from a rate hike.

---

## 3. What Could Not Be Established (Volume Floor Refusal)
- **Lane-level month-on-month attribution** could not be established and is explicitly refused.
- `query_measure()` enforces a minimum volume floor of **10 shipments** per slice in both periods. February contains only `34` shipments across `20` lanes (`13` lanes carry a single shipment), so **0 lanes** meet the 10-shipment floor in both February and March. Any lane-level rate comparison is statistically unsupported, and the agent's stopping condition fired accordingly.

---

## 4. Kilograms You Could Not Place & Unknown-Key Axes
- **Unattributed Freight Volume:** **`195,150 kg`** across **`14` rows** with `RouteKey = -1`, carrying **`PKR 1,649,500`** (`1.11%` of March tonnage), could not be placed onto any lane.
- **Independent Failure Axes:** In March, **`14` rows** could not be attributed to a lane (`RouteKey = -1`) and **`7` rows** could not be classified by status (`StatusKey = -1`), with **`0` rows** in common. Those `7` status-unknown rows carry valid lanes and must not be added to the `14` lane-unknown rows—they are two separate failures on two different dimensions.
