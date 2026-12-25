# 03 — Canonical Business Logic, Formulas & Golden Answers

## 1. Canonical Metric Definitions

| Metric | Canonical Formula | Notes |
| :--- | :--- | :--- |
| **Order Timestamp (IST)** | `legacy_pos`: `STRPTIME(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL '5 hours 30 minutes'`<br>`app`: `STRPTIME(created_at, '%Y-%m-%d %H:%M:%S')` | Evaluated before any date or hour filter. |
| **Since Launch Flag** | `created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'` | Exact 56-day post-launch period (`Weeks 9–16`). |
| **Night vs. Day** | `EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3` -> `'Night'`; else `'Day'` | No delivered orders exist in hours `04` or `05`. |
| **Refund Amount (`refund_amt`)** | `COALESCE(-r.gmv, 0.0)` joined on `REPLACE(r.order_id, '-R', '') = d.order_id` | Positive INR figure representing refunded GMV. |
| **Net GMV** | `gmv - refund_amt` (equivalently `gmv + COALESCE(r.gmv, 0.0)`) | Used in Q2. |
| **On-Time Flag** | `delivered_minutes <= promised_minutes` | Inclusive (`<=` matches "within the promised minutes"). |
| **Net Revenue** | `0.22 * (gmv - discount) + delivery_fee` | Exact wording from `cost_sheet.json`. |
| **Variable CM (Pre-Store)** | `net_revenue - rider_cost_per_order - 7.0` | Positive on every segment (`+₹61.99` Control night; `+₹37.26` Free Delivery night). |
| **Night Store Overhead** | `₹2,300.00 * COUNT(store_nights)` (`896 * 2300 = ₹20,60,800` total; `224 * 2300 = ₹5,15,200` per city) | Allocated strictly to Night orders (`₹70.23/order` overall). Day orders carry `₹0` night store cost. |
| **Contribution Margin / Order** | `(SUM(net_revenue) - SUM(rider_cost) - SUM(packaging_cost) - total_night_store_cost) / COUNT(orders)` | Computed via store-night spine for Night; `0` store cost for Day. |
| **Refund Rate (% GMV)** | `100.0 * SUM(refund_amt) / SUM(gmv)` | Used in Q9. Also track order refund rate `100.0 * COUNT(refunded) / COUNT(orders)` as secondary context. |
| **Experiment Lift (ITT)** | `night_orders / total_assigned_users` per arm; `100.0 * (free_rate - control_rate) / control_rate` | MUST start from `experiment_assignment` (`LEFT JOIN` night orders) so 0-order users stay in denominator. |

### Refund Treatment Sensitivity Note (Q6 & Q7)
`cost_sheet.json` explicitly specifies:
> *"Net revenue = 22% of (GMV - discount) + delivery fee."*

We use this exact specification as our **canonical primary formula** (Night CM = **-₹21.52**, Day CM = **+₹97.17**; Hyderabad worst at **-₹52.14**). In the Report Methodology and Dashboard tooltips, transparently disclose the sensitivity if refunds are deducted:
- Deducting 22% goods margin on refunds (`0.22 * (Net_GMV - discount) + delivery_fee`): Night **-₹24.36**, Day **+₹94.88** (Hyderabad still worst at **-₹54.67**).
- Deducting 100% of refunded GMV from net revenue: Night **-₹34.44**, Day **+₹86.76** (Hyderabad still worst at **-₹63.64**).
The executive verdict and city ranking remain **100% invariant** across all three conventions.

---

## 2. Verified Golden Answers (Q1–Q12)

| Q# | Metric | Verified Golden Value |
| :-: | :--- | :--- |
| **Q1** | Cleaned delivered orders (all 16 weeks) | **316,981** |
| **Q2** | Net GMV by city since launch (ranked) | **1. Bengaluru:** ₹3,21,23,771.74<br>**2. Mumbai:** ₹2,91,64,027.49<br>**3. Gurugram:** ₹1,70,17,372.66<br>**4. Hyderabad:** ₹1,68,15,852.52<br>*(Total: ₹9,51,21,024.41)* |
| **Q3** | Night order share since launch (%) | **16.89%** (`29,343 / 173,726`) |
| **Q4** | AOV (GMV) since launch | **Night:** ₹475.08 · **Day:** ₹575.30 |
| **Q5** | On-time % since launch | **Night:** 80.31% · **Day:** 66.58% |
| **Q6** | Contribution margin / order since launch | **Night:** -₹21.52 · **Day:** +₹97.17 |
| **Q7** | Most negative city CM / night order | **Hyderabad (-₹52.14)** *(Gurugram -₹50.65, Mumbai -₹9.41, Bengaluru -₹1.77)* |
| **Q8** | Night repeat rate (2+ night orders) | **85.72%** (`7,687 / 8,968`) |
| **Q9** | Refund rate (refunded GMV % of GMV) | **Night:** 2.72% · **Day:** 1.81% |
| **Q10** | Duplicate order rows removed | **3,702** |
| **Q11** | Raw rows stamped in UTC | **102,224** |
| **Q12** | Experiment night orders/user & % lift | **Free Delivery:** 0.7467 · **Control:** 0.6501 · **Lift:** **+14.85%** *(SRM p=0.3389, Welch p=1.66e-10)* |

---

## 3. Deep-Dive Business Findings (Beyond the 12 Questions)
1. **Week 9–16 Decay Curve (The Smoking Gun):**
   - Week 9 lift: **+36.57%** (`2,287` vs `1,659`)
   - Week 10: **+27.19%** -> Week 11: **+12.05%** -> Week 12: **+14.42%** -> Week 13: **+10.19%** -> Week 14: **+12.51%** -> Week 15: **+7.47%**
   - Week 16: **-0.03%** (`1,777` vs `1,761`) — **free-delivery lift completely vanished while paying Control grew +6.1%**.
2. **Zero Daytime Halo & Negative LTV Impact:**
   - Pre-launch orders/user were balanced (`3.4076` Free vs `3.4141` Control, p = 0.826).
   - Post-launch daytime orders/user show **no statistically significant halo** (`3.4539` vs `3.4213`, p = 0.275).
   - Total post-launch variable CM per assigned user is **significantly LOWER** in Free Delivery (`₹364.37` vs `₹371.84`, **-₹7.47/user**, p = 0.020).
3. **Dark-Store Break-Even Math:**
   - On Control pricing (`₹25` fee), average variable CM = **₹61.99/order**.
   - Store-night break-even volume = `₹2,300 / ₹61.99` = **37.1 orders/store-night**.
   - Scaled Control utilization: Bengaluru **42.6/night** (profitable: `+₹75.4K/8w`), Mumbai **36.7/night** (breakeven: `-₹6.1K/8w`), Hyderabad **21.5/night** (`-₹2.11L/8w`), Gurugram **21.1/night** (`-₹2.27L/8w`).
   - Gurugram + Hyderabad generate **83.8% of total actual night losses** (`-₹5.29L` of `-₹6.32L`).
4. **Ops Root Cause for Night Refunds:**
   - Night refund rate (`2.72%` GMV / `4.62%` orders) is **1.5× Day** (`1.81%` GMV / `2.99%` orders) despite far better on-time performance (`80.3%` vs `66.6%`).
   - Within Night, on-time orders have **2.71%** GMV refund rate vs **2.74%** for late orders — proving refunds stem from **night-shift picking/packing quality or stock damage**, not delivery speed.
5. **Hourly & Promo Economics:**
   - Hours `00:00–01:59` drive **71.8%** of night orders (`41.85%` in Hour 0, `29.98%` in Hour 1). However, Hours `02:00–03:59` still generate **+₹4.05L** in positive variable CM; closing at 02:00 ONLY saves money if the `₹2,300` store shift cost scales down proportionally (e.g., 50% shift savings = `₹10.30L` saved vs `₹4.05L` lost CM -> net `+₹6.25L` gain).
   - `NIGHT15` promo code (`5,317` orders, `₹59.82` avg discount, `₹3.18L` total discount) failed to lift AOV (`₹472.33` vs `₹475.68` non-promo).
