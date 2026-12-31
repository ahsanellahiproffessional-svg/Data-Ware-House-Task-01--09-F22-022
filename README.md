# Data Warehouse — Weekly Assignments (Weeks 01–09)

**Ahsan Ellahi**
**Roll No.: F22-022**

This repository contains the weekly practical work for the Data Warehouse course: dimensional modelling, ETL pipelines, data-quality audits, a semantic layer, automated BI reporting, and a question-answering system over the warehouse. All implementations are in **Python** (with SQL where the brief asks for it), run on the data provided for each week, and every headline number is verified by running the code.

## Contents

| Week | Topic | ZIP file | What's inside |
|---|---|---|---|
| 1 | Data Warehousing Fundamentals & OLTP vs. OLAP | `Data Ware House week 01.zip` | Data-quality audit of the sales file, OLTP/OLAP classification, architecture placements, and a Python report page with relationships, filters and a Total Sales card (Rs 3,026,990). |
| 2 | Star & Snowflake Schema Design | `Data Ware House week 02.zip` | PakFreight grain and measures, stovepipe reconciliation, and a Python staging pipeline producing the February fact table: 34 rows, 578,650 kg. Workbook with reconcile checks included. |
| 3 | Slowly Changing Dimensions & the Star Schema | `Data Ware House week 03.zip` | Conformed dimensions (23 city strings → 14 cities + Unknown; 30 lane pairs → 20 routes), Python semantic model with relationships and explicit measures, cost per kg 8.3090, and a workbook passing 13/13 checks. |
| 4 | Schema Design: Star vs. Snowflake | `Data Ware House week 04.zip` | Join counts (star 11 vs. snowflake 16), storage comparison (snowflake is 10 bytes larger), relationship design, Python model, and a workbook with all self-checks passing. |
| 5 | ETL Pipeline & Data Cleaning | `Data Ware House week 05.zip` | Python ETL pipeline with refresh test: 34 rows, 578,650 kg, PKR 4,808,000, all 8 final checks passing; night-2 refresh verified separately. |
| 6 | Data Quality Audits & Referential Integrity | `Data Ware House week 06.zip` | March load with reject log: ladder 1,284 = 1,200 loaded + 24 rejected + 60 duplicates; 17,542,050 kg, PKR 147,037,000; unknown-member rows preserved and counted. |
| 7 | Integration: Type 2 Dimensions & History | `Data Ware House week 07.zip` | April integration with Type 2 DimCustomer (47 versions), identity 1,805 = 1,700 + 35 rejects + 70 duplicates, 12/12 checks passing, as-of province analysis. |
| 8 | Automated BI Reporting & Variance Analysis | `week8_agentic_bi_submission.zip` | KPI scorecard from a YAML measure contract (cost per kg 8.3820 AMBER, delayed rate 10.4167%, unknown-key rate 1.7500% RED), rate/mix decomposition, exception report, and a volume-floor refusal. |
| 9 | Ask the Warehouse | `week9_submission.zip` | Four-call question-answering system (route → plan → validate/repair → engine → narrate → critique), completed measure contract, three validator rules for as-of customer attributes, four planner prompt variants measured on a 24-question gold set with a real model (OpenAI gpt-4o-mini, 31 December 2026), and an honesty report. |

## How to run

1. Download the ZIP file for the week you want to view.
2. Unzip it into a folder of your choice.
3. Open the README inside the unzipped folder first — it explains that week's contents and how to run the work.
4. Run the Python scripts from within that folder, following the instructions in its README. File paths are relative, so each folder runs from any location.

## Rules followed

- Work is based on the data provided for each week's tasks; no invented data.
- Every measure is defined once and computed from the data, never copied from the brief.
- Rows the warehouse cannot attribute sit on the Unknown member (−1), are counted, and are reported — nothing is dropped silently.
- Random seeds are set where randomness is used, so results are reproducible.
