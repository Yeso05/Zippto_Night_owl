# 04 — System Architecture, Dashboard UX & Grounded Gen AI Spec

## 1. Layered Analytics Architecture
```text
Raw Files (data/raw/)
   │
   ▼  src/build_db.py (DuckDB ingestion with created_at AS VARCHAR)
sql/01_raw_audit.sql       --> raw_audit_summary (Q10, Q11)
sql/02_staging_clean.sql   --> stg_orders_clean, stg_delivered_orders, stg_refunds
sql/03_mart_unit_economics --> Semantic Layer (READ-ONLY VIEWS for UI & AI):
                                 1. vw_clean_orders
                                 2. vw_store_night_spine
                                 3. vw_night_unit_economics
                                 4. vw_city_night_summary
                                 5. vw_experiment_summary
                                 6. vw_weekly_experiment_trend
sql/04_business_questions  --> Verified Q1–Q12 -> data/processed/answers.json
   │
   ├──▶ tests/ (pytest automated assertions against expected_answers.json)
   ├──▶ app/streamlit_app.py (4-Tab Executive BI + Simulator + Grounded AI Copilot)
   └──▶ src/export_report_assets.py -> report/Zippto_Night_Owl_Executive_Report.pdf
```

## 2. Visual Design System (Executive Minimalist Dark)
Keep the dashboard crisp, scannable, and executive-ready:
- **Theme:** Pure dark slate/black canvas (`#09090B` background, `#111114` cards, `#27272A` 1px borders, `#FAFAFA` primary text, `#A1A1AA` muted labels).
- **Semantic Accents Only:**
  - Loss / Risk: Crimson `#E11D48`
  - Profit / Positive: Emerald `#10B981`
  - Highlight / AI: Subtle Violet `#8B5CF6`
  - Neutral Comparison (Day / Control): Cool Zinc `#71717A` / `#38BDF8`
- **No Chart Clutter:** Transparent Plotly backgrounds, minimal horizontal gridlines (`rgba(255,255,255,0.06)`), direct data labels on bars, formatted INR (`₹`) currency.

## 3. 4-Tab Streamlit Dashboard Specification

### Global Sidebar
- Dataset status pill (`316,981` clean orders · `16` weeks · `DuckDB Read-Only`).
- Quick executive summary card (Actual 8-week Night CM `-₹6.32L` -> Recommended `+₹1.47L` / `+₹0.58L` conservative).
- Refund sensitivity toggle (`Canonical cost_sheet.json` vs `Refund-adjusted goods margin`) that updates Tab 1 & Tab 2 transparently while keeping Tab 4's official Q1–Q12 audit locked to canonical spec.

### Tab 1: Executive Verdict & City P&L
- **Top Verdict Banner:** Clear 2-sentence headline settling CFO vs. Growth (*"Night Owl demand is structurally viable (+₹61.99 variable CM on Control), but loses ₹6.32L over 8 weeks due to a dead free-delivery subsidy and 4-store overcapacity in Gurugram & Hyderabad."*).
- **5 KPI Metric Cards (Night vs. Day delta):** Post-Launch Orders (`29,343` / `16.9%`), AOV (`₹475` vs `₹575`), On-Time % (`80.3%` vs `66.6%`), Refund % GMV (`2.72%` vs `1.81%`), Contribution Margin/Order (`-₹21.52` vs `+₹97.17`).
- **2 Side-by-Side Visuals:**
  - *Left:* City Night Contribution Margin per Order & Total 8-Week Loss (highlighting Hyderabad `-₹52.14` and Gurugram `-₹50.65` driving 83.8% of burn).
  - *Right:* Store-Level Utilization vs. Break-Even Line (`37.1 orders/store-night` on Control pricing across all 16 night stores, showing `SBEN01` already profitable).

### Tab 2: Unit Economics & "Path to Profitability" Simulator
- **Night vs. Day Unit Economics Waterfall:** Step-by-step build from `GMV` -> `Gross Goods Margin (22% net of discount)` -> `+ Delivery Fee` -> `- Rider Cost (₹58)` -> `- Packaging (₹7)` -> `- Store Overhead (₹70.23)` -> `Contribution Margin (-₹21.52)`.
- **Interactive CFO What-If Simulator (Live Recalculation):**
  - Slider 1: **Night Delivery Fee** (`₹0` to `₹40`, default `₹25`, with optional Free-Delivery MOV threshold e.g. `₹600+` or `None`).
  - Slider 2: **Active Night Stores per City** (independent selectors `0–4` for Bengaluru, Mumbai, Gurugram, Hyderabad).
  - Slider 3: **Hub Consolidation Demand Drop Assumption** (`0%` to `30%`, default `15%` when reducing stores in a city).
  - Toggle 4: **Retire `NIGHT15` Promo Code** (`On/Off`).
  - Toggle 5: **Close `02:00–04:00` Window** (`On/Off`) + **Proportional Store Cost Savings %** (`0%` fixed shift vs `50%` split shift).
  - **Live Output Panel:** Shows Baseline vs. Simulated **8-Week CM**, **Monthly CM**, **Annualized P&L Swing (₹ Lakhs)**, **CM/Order**, and **City-by-City P&L table**.
- **Hourly Volume & Ops Diagnostic:** Bar/line showing orders (`00:00` to `03:59`) alongside refund rate vs. on-time rate (proving picking defects, not rider delays).

### Tab 3: Experiment, Decay & Habit Analysis (Growth's Thesis)
- **Experiment Scorecard:** Free Delivery (`0.7467`) vs. Control (`0.6501`), Lift (`+14.85%`), SRM badge (`Balanced · p=0.339`), Welch t-test badge (`p = 1.66e-10`), Night Repeat Rate (`85.72%`).
- **Hero Chart — Week 9 to Week 16 Lift Decay Curve:** Dual-axis line chart showing weekly night orders/user (Free vs. Control) and % lift collapsing from **`+36.57%` in Week 9 -> `-0.03%` in Week 16**.
- **Pre-vs-Post Daytime Halo & Total LTV Card:** Bar comparison of Pre-Launch Orders (`3.41` vs `3.41`), Post-Launch Day Orders (`3.45` vs `3.42`, `p=0.275` — not significant), and Total Variable CM/User (`₹364.37` vs `₹371.84`, `-₹7.47`, `p=0.020` — statistically significant loss).

### Tab 4: Ask Zippto AI + 12-Question Audit Trail
- **Grounded Gen AI Analyst (`src/ai_analyst.py`):**
  - 6 clickable **Instant Executive Presets** (executed live on read-only DuckDB, zero API key needed).
  - **Custom Natural-Language Query Input:** When `GEMINI_API_KEY` (or `OPENAI_API_KEY`) is configured, sends strict schema context (`vw_*` views only) to generate DuckDB SQL, validates via `validate_readonly_sql()`, executes on a read-only connection, and renders: (1) grounded summary, (2) expandable `Inspect Executed SQL`, (3) live dataframe + optional chart.
  - If no API key is configured, displays a clean banner explaining that all 6 live SQL presets work immediately and shows how to add a key in Streamlit Secrets.
- **Official 12-Question Verification Table:** Loaded dynamically from DuckDB / `answers.json`, with expandable exact SQL query per question and CSV download button.
