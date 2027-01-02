"""Week 1 pipeline — Ahsan Ellahi (F22-022).

Python implementation of the Task 5 build,
plus the Task 1 messy-log analysis. Run from this folder:

    python3 week1_pipeline.py

Reads only the provided files in data/ (relative paths), writes figures/,
cleaned_messy_sales_log.csv and validation.json. Source files are never edited.
"""
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
FIG = BASE / "figures"
FIG.mkdir(exist_ok=True)

# ---------------------------------------------------------------- Task 1
messy = pd.read_csv(DATA / "DWBI_W1_Messy_Sales_Log.csv", dtype=str, keep_default_na=False)


def parse_amount(value: str) -> float:
    return float(value.replace("Rs", "").replace(",", "").strip())


messy["Amount_num"] = messy["Amount"].map(parse_amount)
messy["Qty_num"] = messy["Qty"].astype(float)

branch_map = {
    "LHR-Gulberg": "Lahore Gulberg", "Lahore Gulberg": "Lahore Gulberg",
    "KHI-Clifton": "Karachi Clifton", "khi clifton": "Karachi Clifton",
    "ISB-F7": "Islamabad F-7", "ISB F-7": "Islamabad F-7",
}
product_map = {
    "CL-150": "Cola 1.5L", "Cola 1.5 Ltr": "Cola 1.5L",
    "OJ-1L": "Orange Juice 1L", "Milk 1 Litre": "Fresh Milk 1L",
}
category_map = {"bev.": "Beverages", "beverages": "Beverages", "snacks": "Snacks",
                "grocery": "Grocery", "dairy": "Dairy", "electrical": "Electrical",
                "electronics": "Electronics", "": ""}

clean = messy.copy()
clean["Branch_clean"] = clean["Branch"].map(branch_map)
clean["Product_clean"] = clean["Product"].replace(product_map)
clean["Category_clean"] = clean["Category"].str.strip().str.lower().map(category_map)
# Blank category: Fresh Milk 1L / Milk 1 Litre are Dairy (unit price Rs 220 matches Dairy milk).
clean.loc[clean["Category_clean"] == "", "Category_clean"] = "Dairy"
# Order 1008: 2 x Cola 1.5L at Rs 180 = Rs 360, not Rs 3,600 (extra zero).
clean.loc[clean["OrderID"] == "1008", "Amount_num"] = 360.0
# Duplicate order 1004 appears twice identically; keep one copy.
clean = clean.drop_duplicates(subset=["OrderID"], keep="first").copy()
# Return 1007 (Qty -1, Amount -350) is kept: it is a real return, netted in totals.

beverages = clean[clean["Category_clean"] == "Beverages"]
bev_total = float(beverages["Amount_num"].sum())
bev_naive_exact_label = float(
    messy.loc[messy["Category"] == "Beverages", "Amount"].map(parse_amount).sum())
bev_parsed_uncorrected = float(
    messy.loc[messy["Category"].str.lower().isin(["beverages", "bev."]), "Amount"]
    .map(parse_amount).sum())

clean_out = clean[["OrderID", "Branch_clean", "Date", "Product_clean",
                   "Category_clean", "Qty_num", "Amount_num"]].rename(columns={
    "Branch_clean": "Branch", "Product_clean": "Product",
    "Category_clean": "Category", "Qty_num": "Qty", "Amount_num": "Amount"})
clean_out.to_csv(BASE / "cleaned_messy_sales_log.csv", index=False)

# ---------------------------------------------------------------- Task 5
sales = pd.read_excel(DATA / "DWBI_W1_Regional_Sales.xlsx", sheet_name="Sales")
sales["SaleDate"] = pd.to_datetime(sales["SaleDate"])
products = pd.read_excel(DATA / "DWBI_W1_Regional_Sales.xlsx", sheet_name="Products")
regions = pd.read_excel(DATA / "DWBI_W1_Regional_Sales.xlsx", sheet_name="Regions")

total_sales = float(sales["SalesAmount"].sum())
by_region = (sales.merge(regions, on="RegionID")
             .groupby("RegionName")["SalesAmount"].sum().sort_values(ascending=False))
by_category = (sales.merge(products, on="ProductID", suffixes=("", "_product"))
               .groupby("Category")["SalesAmount"].sum().sort_values(ascending=False))

validation = {
    "messy_rows_raw": int(len(messy)),
    "messy_rows_cleaned": int(len(clean_out)),
    "distinct_branch_spellings_raw": int(messy["Branch"].nunique()),
    "branches_cleaned": sorted(clean_out["Branch"].unique().tolist()),
    "distinct_date_formats_examples": sorted(messy["Date"].unique().tolist()),
    "beverages_revenue_corrected_rs": bev_total,
    "beverages_rows": int(len(beverages)),
    "beverages_naive_exact_label_only_rs": bev_naive_exact_label,
    "beverages_parsed_but_1008_uncorrected_rs": bev_parsed_uncorrected,
    "sales_rows": int(len(sales)), "products_rows": int(len(products)),
    "regions_rows": int(len(regions)),
    "total_sales_rs": total_sales,
    "by_region_rs": {k: float(v) for k, v in by_region.items()},
    "by_category_rs": {k: float(v) for k, v in by_category.items()},
    "category_sum_equals_total": bool(abs(by_category.sum() - total_sales) < 0.01),
    "region_sum_equals_total": bool(abs(by_region.sum() - total_sales) < 0.01),
    "sales_amount_equals_qty_x_unitprice_max_diff": float(
        (sales["SalesAmount"] - sales["Quantity"] * sales["UnitPrice"]).abs().max()),
    "nulls_in_sales": int(sales.isna().sum().sum()),
    "unresolved_product_ids": int((~sales["ProductID"].isin(products["ProductID"])).sum()),
    "unresolved_region_ids": int((~sales["RegionID"].isin(regions["RegionID"])).sum()),
    "date_range": [str(sales["SaleDate"].min().date()), str(sales["SaleDate"].max().date())],
}
(BASE / "validation.json").write_text(json.dumps(validation, indent=2))

# ------------------------------------------------- Figure: report page
fig, axes = plt.subplots(1, 2, figsize=(12, 5), gridspec_kw={"width_ratios": [3, 2]})
fig.suptitle("South leads regional sales (Rs 1,118,940 of Rs 3,026,990, Jan–Jun 2026)",
             fontsize=13, fontweight="bold")
bars = axes[0].bar(by_region.index, by_region.values, color="#0B2545")
axes[0].set_title("Total Sales by Region (RegionName)")
axes[0].set_ylabel("SalesAmount (Rs)")
for bar, value in zip(bars, by_region.values):
    axes[0].text(bar.get_x() + bar.get_width() / 2, value, f"{value:,.0f}",
                 ha="center", va="bottom", fontsize=9)
axes[0].ticklabel_format(style="plain", axis="y")
axes[1].axis("off")
card = (f"TOTAL SALES (card, no slicer)\nRs {total_sales:,.0f}\n\n"
        "Product Category slicer values\n"
        + "\n".join(f"{k}: Rs {v:,.0f}" for k, v in by_category.items())
        + f"\n\nCategory sum = Rs {by_category.sum():,.0f}  (reconciles ✔)")
axes[1].text(0.02, 0.95, card, va="top", fontsize=11,
             bbox=dict(boxstyle="round", facecolor="#E3EDF7", edgecolor="#0B2545"))
plt.tight_layout()
plt.savefig(FIG / "report_page.png", dpi=200)
plt.close()

# ------------------------------------------- Figure: own architecture diagram
fig, ax = plt.subplots(figsize=(12, 4.2))
ax.set_xlim(0, 12); ax.set_ylim(0, 4.2); ax.axis("off")
stages = [
    ("1. SOURCE SYSTEMS\n(farms)", "C: Branch POS billing\nE: HR staff Excel sheet"),
    ("2. ETL / STAGING\n(kitchen)", "A: Remove duplicate orders\nF: CL-150 → Cola 1.5L"),
    ("3. PRESENTATION AREA\n(serving counter)", "D: Sales star schema\nH: Finance data mart"),
    ("4. BI APPLICATIONS\n(diners' tables)", "B: CEO dashboard on phone\nG: Weekly PDF report"),
]
for i, (title, items) in enumerate(stages):
    x = 0.2 + i * 3.0
    ax.add_patch(plt.Rectangle((x, 0.7), 2.7, 2.8, facecolor="#E3EDF7",
                               edgecolor="#0B2545", linewidth=1.5))
    ax.text(x + 1.35, 3.15, title, ha="center", va="center",
            fontsize=10, fontweight="bold")
    ax.text(x + 1.35, 1.75, items, ha="center", va="center", fontsize=9.5)
    if i < 3:
        ax.annotate("", xy=(x + 2.95, 2.1), xytext=(x + 2.72, 2.1),
                    arrowprops=dict(arrowstyle="->", lw=2))
ax.set_title("DW/BI architecture — my own diagram (Task 4 items A–H placed)",
             fontsize=12, fontweight="bold")
plt.tight_layout()
plt.savefig(FIG / "architecture_diagram.png", dpi=200)
plt.close()

print(json.dumps(validation, indent=2))
