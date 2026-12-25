# 07 — 3-Page Executive Report Specification

Export as **`report/Zippto_Night_Owl_Executive_Report.pdf`** (and optionally mirror to a public Google Doc link). Structure strictly using the **Pyramid Principle** (Decision first, evidence second, audit trail third).

## Page 1 — Executive Decision Memo (CFO vs. Growth Settled)
- **Header:** `ZIPPTO NIGHT OWL — EXECUTIVE PROFITABILITY & EXPERIMENT MEMO` | Date & Author.
- **3-Line Headline Verdict (Callout Box):**
  > **Do not shut down Night Owl—fix the subsidy and store footprint.** Every night order generates **+₹61.99 variable margin** on standard ₹25 pricing, proving real demand, but Night Owl lost **₹6.32L over 8 weeks (-₹21.52/order)** because: (1) free delivery's lift decayed to **-0.03% by Week 16** with zero daytime halo, and (2) **Gurugram & Hyderabad** run 4 under-utilized dark stores each (**83.8% of total losses**). Ending free delivery and consolidating those two cities to 2 night hubs flips Night Owl from **-₹41.2L/yr burn** to **+₹3.8L–₹9.6L/yr profit**.
- **CFO vs. Growth Scorecard (Compact 2-Column Table):**
  - **Where CFO Is Right:** `-₹21.52` night CM/order (`-₹6.32L` burn in 8w), Hyderabad `-₹52.14` & Gurugram `-₹50.65`, night AOV 17.4% smaller (`₹475` vs `₹575`), refund rate 1.5× Day (`2.72%` vs `1.81%`), free delivery cut total customer variable CM by `-₹7.47/user` (p=0.020).
  - **Where Growth Is Right (and Wrong):** Organic night demand is sticky (`85.72%` repeat rate; paying Control grew `1,659 -> 1,761` orders/wk) and variable-margin positive (`+₹61.99/order`). **Where Growth is wrong:** the `+14.85%` aggregate lift was a launch novelty spike (`+36.6%` Wk 9 -> `-0.03%` Wk 16) with no daytime halo (p=0.275).
- **3 Quantified Action Levers (Table with Annualized P&L Impact):**
  1. **Restore ₹25 Night Delivery Fee immediately:** Cuts 8-week loss `-₹6.32L -> -₹3.68L` (**+₹17.2L/yr**); flips Bengaluru profitable (`+₹7.90/order`) and Mumbai near-breakeven (`-₹0.74/order`).
  2. **Consolidate Gurugram & Hyderabad from 4 -> 2 Night Hubs (or Pause):** Pushes utilization past the **37.1 orders/store-night** break-even threshold; flips Night Owl to **+₹3.8L/yr** (at conservative 15% demand drop) or **+₹9.6L/yr** (0% drop).
  3. **Retire `NIGHT15` Promo (`₹3.18L` spent, zero AOV lift) & Fix Night Picking Defects:** Night refunds are identical for on-time (`2.71%`) vs. late (`2.74%`) deliveries — operational picking audit recovers `~₹1.3L` GMV leakage.

## Page 2 — Visual Evidence, Experiment Rigor & Data Audit Log
- **Visual 1:** Night vs. Day Unit Economics Waterfall (`GMV -> Net Rev -> Rider -> Pkg -> Store -> CM`).
- **Visual 2:** City-by-City Night Margin & Store Utilization vs. `37.1` Break-Even Line.
- **Visual 3:** Week 9–16 Free-Delivery Lift Decay Curve (`+36.6%` -> `-0.03%`).
- **Compact Data Quality & Methodology Box:**
  - Raw rows: `340,249` -> `-3,702` duplicate `order_id`s (`1,133` exact + `2,569` cross-system) -> `-900` test orders -> `-8,661` cancelled -> `-10,005` refund rows linked via `-R` parent ID -> **`316,981` clean delivered orders**.
  - `102,224` `legacy_pos` UTC rows shifted `+05:30` IST (verified 0 pre-launch midnight orders).
  - Canonical margin per `cost_sheet.json`; sensitivity footnote confirming Hyderabad remains worst and verdict holds under refund-adjusted margin (`-₹24.36/order`).

## Page 3 — Mandatory 12-Question Answer & SQL Verification Table
- Full clean table with columns: **Q# | Business Question | Verified Answer | SQL Logic / Query Reference (`sql/04_business_questions.sql`)**.
- Every value must match `data/processed/answers.json` identically.
