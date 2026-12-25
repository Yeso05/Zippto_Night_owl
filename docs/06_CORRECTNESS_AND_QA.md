# 06 — Correctness Verification & QA Protocol

## 1. Automated Verification Invariants (`pytest`)
Run `pytest -v` after every change. The test suite enforces three layers of correctness:

### Layer A: Data Quality Tests (`tests/test_data_quality.py`)
1. `stg_orders_clean` has **0 duplicate `order_id`s**.
2. `stg_orders_clean` has **0 test orders** (`is_test = TRUE` or `customer_id = 'C_TEST_QA'`).
3. `stg_delivered_orders` contains **only the 4 canonical cities** (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`) and **0 nulls** in `city`, `created_at_ist`, `gmv`, `rider_cost`.
4. Pre-launch (`< 2026-09-28`) has **0 delivered orders** in hours `00–05` IST (proves UTC->IST conversion had zero leaks).
5. Post-launch has **0 delivered orders** in hours `04–05` IST.
6. 100% of clean refunds (`10,005`) link to a clean delivered parent order, with `0 <= refund_amt <= gmv`.
7. `vw_store_night_spine` contains exactly `896` rows (`16 stores × 56 nights`), totaling `₹20,60,800` in night store cost.
8. `vw_experiment_summary` covers all `42,000` assigned users (Intent-to-Treat denominator check).

### Layer B: Golden Business Question Tests (`tests/test_business_questions.py`)
- Executes every query in `sql/04_business_questions.sql` and compares against `data/expected_answers.json`:
  - Exact integer equality for counts (`Q1 = 316,981`, `Q10 = 3,702`, `Q11 = 102,224`).
  - Tight floating-point tolerance (`abs <= 0.05` for INR/percentages, `<= 0.0005` for orders/user) for `Q2–Q9`, `Q12`.
- Reconciliation invariant: `SUM(Q2 city Net GMV) == Total Post-Launch Net GMV (₹95,121,024.41)`.
- Reconciliation invariant: `SUM(Q7 city total night CM) == Q6 total night CM (-₹631,513.43)`.

### Layer C: AI Security Guardrail Tests (`tests/test_ai_guardrails.py`)
- Verifies safe `SELECT`/`WITH` queries on `vw_*` views pass.
- Verifies `DROP TABLE`, `DELETE`, `PRAGMA`, `COPY TO`, `READ_CSV`, multi-statement injection (`; DROP`), and raw table queries (`FROM raw_orders`) are blocked with `ValueError`.
- Verifies all 6 preset executive queries execute cleanly against `zippto.duckdb` and return non-empty results.

## 2. Pre-Submission Incognito QA Checklist
Before submitting URLs:
- [ ] GitHub repository is **Public** and was created **after** the problem brief unlocked.
- [ ] `pytest -v` passes with 0 failures and `ruff check .` passes with 0 errors.
- [ ] Every number in `README.md`, Streamlit App (Tabs 1–4), and `report/Zippto_Night_Owl_Executive_Report.pdf` matches `data/processed/answers.json` to 2 decimal places.
- [ ] Open **GitHub URL**, **Streamlit Live URL**, and **Report PDF URL** in a fresh **Incognito** window:
  - [ ] Zero sign-in walls or permission errors.
  - [ ] Streamlit cold-starts in `< 5 seconds` and all 4 tabs + 6 AI presets execute with zero errors.
  - [ ] PDF renders cleanly on 3 pages with legible charts and complete 12-question SQL table.
