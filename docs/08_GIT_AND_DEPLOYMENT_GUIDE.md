# 08 — Git Workflow & Public Deployment Guide

## 1. Repository Creation & Atomic Commit Plan
Create a brand-new **public** GitHub repository (`zippto-night-owl`) **after** the problem brief unlocks. Use clean, atomic commits rather than a single giant commit:

1. `chore: initialize repository structure, agent specs, and dependencies`
2. `feat(sql): add raw audit, UTC/IST cleaning, and unit economics DuckDB pipeline`
3. `test: add pytest data quality, golden 12-question, and SQL guardrail suites`
4. `feat(analytics): add statistical experiment tests, decay curve, and What-If simulator`
5. `feat(ai): add grounded read-only Text-to-SQL copilot with cached executive presets`
6. `feat(app): build 4-tab Streamlit executive dashboard and interactive charts`
7. `docs(report): add 3-page Executive Report PDF and update README with live links`

## 2. Handling Data Size on GitHub & Streamlit Community Cloud
- Do NOT commit raw `data/raw/orders.csv` (36.9 MB) directly. Instead:
  - Keep `data/raw/*.csv` in `.gitignore`.
  - After running `python -m src.build_db`, check `data/processed/zippto.duckdb` size (if > 20 MB, drop the `raw_orders` table in a deployment-only copy or export compact ZSTD Parquet files for the `vw_*` views so the deployed artifact stays `< 8 MB` and cold-starts in `< 2 seconds`).

## 3. Deploying to Streamlit Community Cloud (Free & Public)
1. Push your `main` branch to GitHub (confirm repo visibility = **Public**).
2. Go to `https://share.streamlit.io` -> **New app** -> select your repo, branch `main`, main file path `app/streamlit_app.py`.
3. Optional (for live custom NL queries in Tab 4): In **App Settings -> Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your-key-here"
   ```
   *(Even without a key, all 6 live DuckDB executive presets work immediately with zero errors.)*
4. Click **Deploy** and test the public URL in an **Incognito browser window**.

## 4. Public Report Link
- Commit `report/Zippto_Night_Owl_Executive_Report.pdf` to the public repo (direct GitHub blob/raw link works publicly), and optionally upload a copy to Google Drive set to *"Anyone with the link can view"* as a backup link in `README.md`.
