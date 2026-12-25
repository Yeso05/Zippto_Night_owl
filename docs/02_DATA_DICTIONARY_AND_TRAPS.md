# 02 — Data Dictionary & Verified Data Traps

All numbers below were directly audited against `zippto_night_owl_v1.1.zip` (39.4 MB uncompressed).

## 1. File Inventory & Schemas

### `orders.csv` (340,249 raw rows × 15 columns)
| Column | Raw Type | Nulls | Notes & Anomalies |
| :--- | :--- | :---: | :--- |
| `order_id` | VARCHAR | 0 | Format `O#######` (delivered/cancelled), `O#######-R` (refund), `T#######` (test). Contains **3,702 duplicate `order_id` rows**. |
| `customer_id` | VARCHAR | 0 | `C######` for real users; `C_TEST_QA` for all 917 raw test rows. |
| `store_id` | VARCHAR | 0 | 100% valid FKs to `stores.csv` (`S{CITY}{00..06}`). |
| `rider_id` | VARCHAR | 0 | 100% valid FKs to `riders.csv`. |
| `city` | VARCHAR | 0 | **13 messy spellings** mapping cleanly to 4 canonical cities. |
| `created_at` | VARCHAR | 0 | **Mixed timezones/formats!** `app`: `YYYY-MM-DD HH:MM:SS` (IST, 238,025 rows). `legacy_pos`: `YYYY-MM-DDTHH:MM:SSZ` (UTC, 102,224 rows). |
| `source_system` | VARCHAR | 0 | Exactly two values: `app` (238,025) and `legacy_pos` (102,224). |
| `status` | VARCHAR | 0 | `DELIVERED` (321,328), `REFUNDED` (10,128), `CANCELLED` (8,793). |
| `gmv` | DOUBLE | 0 | Positive for DELIVERED/CANCELLED (`₹1.00` for test orders; `>= ₹74` for real orders). **Negative** for REFUNDED (`-₹24.55` to `-₹3,166.67`). |
| `discount` | DOUBLE | 0 | `0.0` when no promo; 15% of GMV capped at `₹75.00` for `SAVE15` (day) and `NIGHT15` (night). Always `0.0` on REFUNDED rows. |
| `delivery_fee` | DOUBLE | 0 | Day = `₹15.00`. Night Control = `₹25.00`. Night Free Delivery = `₹0.00`. Refund = `₹0.00`. |
| `promo_code` | VARCHAR | 280,899 | `NULL`, `SAVE15` (day only), or `NIGHT15` (night only). |
| `promised_minutes` | INTEGER | 0 | `10` (Day) or `15` (Night). |
| `delivered_minutes` | DOUBLE | 18,921 | Integer values (`4` to `27`) for all DELIVERED rows; `NULL` for all CANCELLED and REFUNDED rows. |
| `is_test` | BOOLEAN | 0 | `TRUE` for 917 raw rows (`900` after deduplication: `870` DELIVERED, `30` CANCELLED, `0` REFUNDED). |

### Dimension & Reference Files
- **`customers.csv`** (42,000 rows): `customer_id`, `city`, `signup_date`. 100% referential match to `experiment_assignment.csv` and all non-test orders.
- **`stores.csv`** (28 rows): `store_id`, `city`, `night_enabled`. Exactly **7 stores per city**; **4 per city (`16` total)** have `night_enabled = TRUE` (`00–03`), `3` per city (`12` total) have `night_enabled = FALSE` (`04–06`).
- **`riders.csv`** (240 rows): `rider_id`, `city` (60 riders per city). 100% city match with orders.
- **`experiment_assignment.csv`** (42,000 rows): `customer_id`, `experiment_group` (`free_delivery`: 21,098; `control`: 20,902), `assigned_at` (all `2026-09-28`).
- **`cost_rider_by_hour.csv`** (24 rows): `hour` (0–23 IST), `rider_cost_per_order`:
  - Hours `00–03`: **₹58.00**
  - Hours `04–05`, `22–23`: **₹42.00**
  - Hours `06–21`: **₹34.00**
- **`cost_sheet.json`**:
  - `gross_margin_on_goods`: `0.22`
  - `packaging_cost_per_order`: `7.0`
  - `night_store_cost_per_store_per_night_inr`: `2300.0`
  - `notes`: *"Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."*

---

## 2. The 5 Verified Data Traps (Must Handle Explicitly)

### Trap 1: Cross-System Duplicates (3,702 vs. 1,133 Exact)
- Blind full-row deduplication removes only **1,133** rows and leaves **2,569** silent duplicates!
- Why? The same `order_id` was recorded once in `app` (IST timestamp, possibly messy city spelling like `mumbai`) and once in `legacy_pos` (UTC `Z` timestamp, canonical city `Mumbai`).
- Once `created_at` is converted to IST and `city` is standardized, all **3,702** duplicate `order_id` rows are 100% identical across all business columns (`3,477` DELIVERED, `123` REFUNDED, `102` CANCELLED; `17` of which have `is_test = TRUE`).
- **Rule:** Deduplicate deterministically on `order_id` using `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END)` and report **3,702** for Q10 (with full breakdown in documentation).

### Trap 2: Mixed UTC / IST Timestamps (102,224 UTC Rows)
- Every single `source_system = 'legacy_pos'` row (102,224 rows) ends in `Z` and is stamped in UTC.
- Every `source_system = 'app'` row (238,025 rows) has format `YYYY-MM-DD HH:MM:SS` in IST.
- **CRITICAL DuckDB Ingestion Rule:** Force `created_at` to `VARCHAR` during CSV loading (`types={'created_at': 'VARCHAR'}` in `read_csv`). Never let auto-detection convert mixed strings into timestamps.
- **Verification Proof:** After adding `+ INTERVAL '5 hours 30 minutes'` to `legacy_pos` rows, pre-launch (Weeks 1–8) has **0** orders during hours `00–05`, and post-launch has **0** orders during hours `04–05`. Date window is exact: `2026-08-03 06:00:31` to `2026-11-22 23:59:33` IST (112 days = 16 weeks).

### Trap 3: Refund Linkage & 6-Hour Lag
- Refunds are separate negative-GMV rows (`status = 'REFUNDED'`, `10,005` unique rows after dedup) with `order_id = <parent_order_id> || '-R'`.
- Every single refund matches a unique clean DELIVERED parent order (`10,005 / 10,005`, zero orphan refunds, zero refunds on cancelled/test orders).
- **Hidden Trap:** Every refund row's `created_at_ist` is **exactly +6.0 hours** after the parent delivered order!
  - If you filter refunds by `refund.created_at_ist >= '2026-09-28'`, pre-launch orders from late evening Sep 27 leak into post-launch (`₹18,95,997.19` instead of the true `₹18,82,781.03`).
  - If you classify Day vs. Night using the refund's timestamp, night orders refunded 6 hours later look like daytime refunds (`06:00–09:59`)!
- **Rule:** ALWAYS strip `-R` (`REPLACE(order_id, '-R', '')`) and `LEFT JOIN` refunds onto the parent `DELIVERED` order so refunds inherit the parent order's launch flag, period (Day/Night), city, and store.

### Trap 4: Test Orders (917 Raw / 900 Deduped) & 13 City Spellings
- Exclude `is_test = TRUE` (also identifiable by `customer_id = 'C_TEST_QA'`, `order_id LIKE 'T%'`, `gmv = 1.0`).
- Map all 13 city variants cleanly (and cross-validate against `stores.city` which has 0 mismatches):
  - `Bengaluru`, `bengaluru`, `Bangalore`, `BLR` -> **`Bengaluru`**
  - `Mumbai`, `mumbai`, `Bombay` -> **`Mumbai`**
  - `Gurugram`, `gurugram`, `Gurgaon` -> **`Gurugram`**
  - `Hyderabad`, `hyderabad`, `Hyd` -> **`Hyderabad`**

### Trap 5: Night Store Overhead Spine
- Post-launch covers **56 calendar nights** (`2026-09-28` through `2026-11-22` inclusive) across **16 night-enabled stores** (`4` per city) = **896 store-nights**.
- Even though every store-night in this dataset had at least 10 orders (min = 10 in Gurugram, max = 66 in Bengaluru), Q6 explicitly requires *"including store-nights with no orders"*.
- **Rule:** Always generate the full calendar spine (`range(DATE '2026-09-28', DATE '2026-11-23', INTERVAL 1 DAY) CROSS JOIN night_enabled_stores`) and `LEFT JOIN` aggregated night orders so the pipeline remains mathematically exact even if zero-order store-nights occur in future data or filtered simulations.
