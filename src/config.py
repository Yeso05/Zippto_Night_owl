"""Centralized configuration, constants, and security allowlists for Zippto Night Owl."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
REPORT_DIR = PROJECT_ROOT / "report"

DUCKDB_PATH = PROCESSED_DATA_DIR / "zippto.duckdb"
ANSWERS_JSON_PATH = PROCESSED_DATA_DIR / "answers.json"
EXPECTED_ANSWERS_PATH = PROJECT_ROOT / "data" / "expected_answers.json"

# Canonical business rules (sourced from questions.md & cost_sheet.json)
LAUNCH_TIMESTAMP_IST = "2026-09-28 00:00:00"
NIGHT_START_HOUR_IST = 0
NIGHT_END_HOUR_EXCLUSIVE_IST = 4
POST_LAUNCH_DAYS = 56

GROSS_MARGIN_RATE = 0.22
PACKAGING_COST_INR = 7.0
NIGHT_STORE_COST_INR = 2300.0
STANDARD_NIGHT_DELIVERY_FEE_INR = 25.0
STANDARD_DAY_DELIVERY_FEE_INR = 15.0

CANONICAL_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")

# Approved semantic views for Streamlit UI and Grounded Gen AI Copilot
APPROVED_VIEWS = frozenset(
    {
        "vw_clean_orders",
        "vw_store_night_spine",
        "vw_night_unit_economics",
        "vw_city_night_summary",
        "vw_experiment_summary",
        "vw_weekly_experiment_trend",
    }
)
