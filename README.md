# 🦉 Zippto Night Owl — Profitability, Experiment & Gen AI Analytics

> **Executive Verdict:** Do not shut down Night Owl—fix the subsidy and store footprint. Every night order earns **+₹61.99 variable margin** on Control pricing, but Night Owl lost **₹6.32L over 8 weeks (-₹21.52/order)** due to a free-delivery subsidy whose lift decayed to **-0.03% by Week 16** and **4-store overcapacity in Gurugram & Hyderabad (83.8% of total losses)**. Ending free delivery and consolidating those two cities to 2 hubs flips Night Owl from **-₹41.2L/yr burn** to **+₹3.8L–₹9.6L/yr profit**.

## Live Submission Links
- **Live Streamlit Dashboard:** `<ADD_STREAMLIT_PUBLIC_URL>` *(Deploy `app/streamlit_app.py` on Streamlit Community Cloud; works immediately with pre-built compact `data/processed/zippto.duckdb`)*
- **Executive Report (3-Page PDF):** [report/Zippto_Night_Owl_Executive_Report.pdf](report/Zippto_Night_Owl_Executive_Report.pdf) *(Static 300-DPI charts in [report/assets/](report/assets/))*
- **SQL & Verification Pipeline:** [sql/01_raw_audit.sql](sql/01_raw_audit.sql) → [sql/02_staging_clean.sql](sql/02_staging_clean.sql) → [sql/03_mart_unit_economics.sql](sql/03_mart_unit_economics.sql) → [sql/04_business_questions.sql](sql/04_business_questions.sql)

---

## Verified 12-Question Answer Table

| # | Business Question | Verified Answer | SQL Reference |
| :-: | :--- | :--- | :--- |
| **1** | Cleaned delivered orders (all 16 weeks) | **316,981** | `sql/04_business_questions.sql` (`Q1`) |
| **2** | Net GMV by city since launch (ranked) | **1. Bengaluru:** ₹3,21,23,771.74 · **2. Mumbai:** ₹2,91,64,027.49 · **3. Gurugram:** ₹1,70,17,372.66 · **4. Hyderabad:** ₹1,68,15,852.52 | `sql/04_business_questions.sql` (`Q2`) |
| **3** | Share of post-launch orders that are night (%) | **16.89%** (`29,343 / 173,726`) | `sql/04_business_questions.sql` (`Q3`) |
| **4** | Average Order Value (GMV) since launch | **Night:** ₹475.08 · **Day:** ₹575.30 | `sql/04_business_questions.sql` (`Q4`) |
| **5** | On-time % (`delivered_minutes <= promised_minutes`) | **Night:** 80.31% · **Day:** 66.58% | `sql/04_business_questions.sql` (`Q5`) |
| **6** | Contribution margin / order since launch | **Night:** -₹21.52 · **Day:** +₹97.17 | `sql/04_business_questions.sql` (`Q6`) |
| **7** | City with most negative night CM / order | **Hyderabad (-₹52.14 / order)** | `sql/04_business_questions.sql` (`Q7`) |
| **8** | Night repeat rate (2+ night orders) | **85.72%** (`7,687 / 8,968`) | `sql/04_business_questions.sql` (`Q8`) |
| **9** | Refund rate (refunded GMV % of GMV) | **Night:** 2.72% · **Day:** 1.81% | `sql/04_business_questions.sql` (`Q9`) |
| **10** | Duplicate order rows removed | **3,702** (`1,133` exact + `2,569` cross-system) | `sql/04_business_questions.sql` (`Q10`) |
| **11** | Raw rows stamped in UTC | **102,224** (`100%` of `legacy_pos`) | `sql/04_business_questions.sql` (`Q11`) |
| **12** | Experiment night orders / assigned user & lift | **Free Delivery:** 0.7467 · **Control:** 0.6501 · **Lift:** **+14.85%** *(SRM p=0.339, Welch p=1.66e-10)* | `sql/04_business_questions.sql` (`Q12`) |

---

## Quickstart (Local Reproduction)
```bash
# 1. Unzip zippto_night_owl_v1.1.zip files into data/raw/
# 2. Install dependencies
pip install -r requirements.txt

# 3. Build compact DuckDB warehouse (<= 25 MB) & export verified answers
python -m src.build_db

# 4. Generate 300-DPI report charts & 3-page Executive Report PDF
python -m src.export_report_assets

# 5. Run lint & full test suite (data quality, Q1-Q12, simulator, AI guardrails, Streamlit AppTest)
ruff check .
pytest -v

# 6. Launch the 4-tab Streamlit Executive Dashboard + AI Analyst
streamlit run app/streamlit_app.py
```

## AI-Agent Documentation Map
See `AGENTS.md` and `docs/01_PROJECT_SPEC.md` through `docs/08_GIT_AND_DEPLOYMENT_GUIDE.md` for full specifications, data trap proofs, coding standards, and deployment instructions.
