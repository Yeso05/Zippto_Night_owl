# AGENTS.md — Master Execution Contract for AI Coding Agents

Read this file **completely** before editing any code, SQL, tests, or documentation.

## 1. Mission Overview
You are building a **production-ready Data Analyst (Gen AI)** placement submission for the **Zippto Night Owl** case study: *"Are late-night (00:00–04:00 IST) orders making or losing money?"*

Over 10,000 candidates submit solutions to this brief. Your work must pass two gates:
1. **The 30-Second Accuracy Gate:** Every single one of the 12 mandatory business questions must be 100% mathematically verified, reproducible via SQL in DuckDB, and identical across SQL, `README.md`, Streamlit Dashboard, and the Executive Report PDF.
2. **The Top-1% Selection Gate:** Deliver a decisive, quantified CFO-vs-Growth verdict (backed by the Week 9–16 experiment decay discovery), an interactive Unit Economics What-If Simulator, automated `pytest` data-quality tests, and a **grounded, crash-proof Text-to-SQL Gen AI Analyst** restricted strictly to clean DuckDB mart views.

## 2. Mandatory Reading Order
Before writing code, read these specification files in order:
1. `docs/01_PROJECT_SPEC.md` — Deliverables, constraints, and evaluation criteria.
2. `docs/02_DATA_DICTIONARY_AND_TRAPS.md` — Exact schemas and the 5 verified data traps.
3. `docs/03_BUSINESS_LOGIC_AND_SQL.md` — Canonical formulas, golden answers, and edge-case rules.
4. `docs/04_ARCHITECTURE_AND_APP_SPEC.md` — DuckDB architecture, 4-tab Streamlit UI, and AI Copilot guardrails.
5. `docs/05_CODING_STANDARDS.md` — Python/SQL/Streamlit style, security, caching, and error handling.
6. `docs/06_CORRECTNESS_AND_QA.md` — Test invariants and pre-submission QA checklist.
7. `docs/07_EXECUTIVE_REPORT_SPEC.md` — 3-page Executive Memo PDF specification.
8. `docs/08_GIT_AND_DEPLOYMENT_GUIDE.md` — Atomic commit history and Streamlit Community Cloud deployment.

## 3. Non-Negotiable Constraints (Hard Guardrails)
1. **Never alter business definitions:**
   - **Night** = `00:00` to `03:59:59 IST` (`EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3`). Everything else is **Day**.
   - **Since launch** = `created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'`.
   - **Net revenue** = `0.22 * (gmv - discount) + delivery_fee` (per `cost_sheet.json`).
   - **Packaging cost** = `₹7.00 / delivered order`.
   - **Night store cost** = `₹2,300.00 / night-enabled store / night` across all 16 night-enabled stores and all 56 post-launch nights (`896` store-nights = `₹20,60,800`), joined via a full `date x night_enabled_store` spine.
2. **Exact Pipeline Order (NEVER REORDER):**
   - `Ingest raw CSVs with created_at AS VARCHAR` -> `Audit raw UTC & duplicates (Q10, Q11)` -> `Convert legacy_pos UTC -> IST (+05:30)` -> `Standardize 13 city spellings -> 4 canonical cities` -> `Deduplicate on order_id` -> `Exclude is_test = TRUE` -> `Link REFUNDED (-R) rows to parent DELIVERED order_id` -> `Compute Launch & Night flags` -> `Join Rider Cost & Store-Night Spine`.
3. **DuckDB CSV Gotcha:** Always load `orders.csv` with `created_at` forced to `VARCHAR` (never auto-inferred timestamp), otherwise DuckDB may parse/normalize `Z` timestamps and break Q11 (`102,224` UTC rows) or double-shift timezones.
4. **Never query raw tables from the UI or AI Copilot:** The Streamlit dashboard and AI Analyst must query **only** the cleaned mart views (`vw_*`) in read-only mode.
5. **Zero-Crash Gen AI Requirement:** The AI Analyst tab MUST work out-of-the-box with **zero API key** via 6 pre-validated, live-executed DuckDB preset queries, AND optionally support free-text natural language queries when `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured in environment / Streamlit Secrets.
6. **Single Source of Truth:** Never hardcode numbers manually in UI labels or markdown tables where they can drift. All UI metrics, `data/processed/answers.json`, and report tables must be computed from `data/processed/zippto.duckdb` and verified against `data/expected_answers.json` via `pytest`.
7. **Git Hygiene:** Raw CSVs (`data/raw/*.csv`) are `.gitignore`d (39 MB uncompressed). Commit the compact compiled `data/processed/zippto.duckdb` (or parquet views) ONLY if <= 25 MB, OR generate it automatically on app startup if missing, while keeping raw files out of Git.

## 4. Exact Execution Order for the AI Agent
Execute these stages sequentially. Do NOT move to the next stage until the verification gate passes.

### Stage 1: Environment & Data Ingestion Verification
- Ensure raw dataset files (`orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`, `cost_sheet.json`) exist in `data/raw/`.
- Run `python -m src.build_db` to create `data/processed/zippto.duckdb` and `data/processed/answers.json`.
- **Gate:** `pytest tests/test_data_quality.py tests/test_business_questions.py` must pass 100%.

### Stage 2: Deep Analytics & Simulator Engine (`src/analytics.py`)
- Verify/extend `src/analytics.py` to produce:
  - Unit economics waterfall (Night vs. Day, by City, by Store, by Hour `0–3`).
  - Exact per-city Control scaling shares from `raw_experiment_assignment` + `raw_customers` (Bengaluru `0.4953`, Mumbai `0.4947`, Gurugram `0.5046`, Hyderabad `0.5003`) instead of the approximate `2.0x` placeholder in `simulate_night_pnl`.
  - Experiment rigor: SRM Chi-Square test, Welch's t-test, 95% CI, Week 9–16 weekly decay table, Pre-vs-Post Daytime Halo check.
  - Interactive What-If Simulator supporting: delivery fee (`₹0–₹40`), `NIGHT15` promo toggle, active night stores per city (`0–4`), demand elasticity on hub consolidation (`0%–30%`), optional minimum order value (MOV) waiver threshold, and `02:00–04:00` early-close shift savings.
- **Gate:** Add unit tests in `tests/test_analytics.py` verifying baseline actual simulation matches `-₹6,31,513.43` 8-week night CM within `₹1.00`, and Scenario 1 (End Free Delivery) matches `-₹3,68,028.92`.

### Stage 3: Grounded Gen AI Analyst (`src/ai_analyst.py`)
- Complete the optional LLM provider integration (Google Gemini `google-genai` or OpenAI) in `answer_custom_question()` with strict schema prompt injection (only `vw_*` views), SQL extraction, read-only SQL guardrail validation (`validate_readonly_sql`), row limit enforcement (`LIMIT 100`), and execution against a read-only DuckDB connection.
- Keep all 6 preset executive prompts executing live SQL against DuckDB with zero external API dependency.
- **Gate:** `pytest tests/test_ai_guardrails.py` passes 100% (blocking DDL/DML, PRAGMA, ATTACH, COPY, raw table reads).

### Stage 4: 4-Tab Production Streamlit App (`app/streamlit_app.py` + `app/components/charts.py`)
- Polish all 4 tabs cleanly following `docs/04_ARCHITECTURE_AND_APP_SPEC.md`:
  1. **Executive Verdict & City P&L** (including Store-Level Utilization vs. `37.1` Break-Even chart)
  2. **Unit Economics & What-If Simulator** (including Night vs. Day Waterfall + Hourly Ops Diagnostic)
  3. **Experiment, Decay & Habit Analysis** (Week 9–16 Decay Curve + Pre/Post Daytime Halo comparison)
  4. **Ask Zippto AI + 12-Question Audit Trail** (Presets + Custom NL input + Official 12-Q SQL table + CSV export)
- Use minimalist dark executive aesthetic (near-black canvas `#09090B`, crisp typography, crimson `#E11D48` for losses, emerald `#10B981` for profit, subtle violet `#8B5CF6` accent).
- **Gate:** App launches cleanly via `streamlit run app/streamlit_app.py`, zero runtime warnings/exceptions, all charts render, all 12 Q&A numbers match `data/expected_answers.json`.

### Stage 5: 3-Page Executive Report PDF (`src/export_report_assets.py` -> `report/Zippto_Night_Owl_Executive_Report.pdf`)
- Generate high-resolution static charts from DuckDB data and compile a crisp 3-page Pyramid-Principle PDF report following `docs/07_EXECUTIVE_REPORT_SPEC.md`.
- **Gate:** PDF renders cleanly in exactly 3 pages with zero clipped tables/text and 100% matching numbers.

### Stage 6: Final QA & Packaging
- Run `make check` (`ruff check .`, `pytest -v`).
- Populate `README.md` with final live Streamlit & PDF links.
- Verify clean git status and follow `docs/08_GIT_AND_DEPLOYMENT_GUIDE.md`.
