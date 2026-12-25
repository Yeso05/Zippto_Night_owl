"""Grounded, crash-proof Text-to-SQL Gen AI Analyst over read-only DuckDB mart views.

Design principles:
1. Works with ZERO API key via 6 live-executed DuckDB executive presets.
2. Optionally translates custom natural-language questions via Gemini or OpenAI when
   an API key is configured in environment / .env / Streamlit Secrets.
3. Every SQL query (preset or LLM-generated) passes strict read-only AST/regex
   guardrails and only queries approved semantic views (vw_*).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pandas as pd
from dotenv import load_dotenv

from src.config import APPROVED_VIEWS

if TYPE_CHECKING:
    import duckdb

MAX_RESULT_ROWS = 100
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
LLM_TIMEOUT_SECONDS = 25

FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|MERGE|"
    r"ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|CALL|LOAD|INSTALL|"
    r"EXEC|EXECUTE|READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|"
    r"READ_NDJSON|READ_TEXT|READ_BLOB|PARQUET_SCAN|CSV_SCAN|ICEBERG_SCAN|"
    r"DELTA_SCAN|GLOB|DUCKDB_TABLES|DUCKDB_VIEWS|DUCKDB_COLUMNS|"
    r"DUCKDB_DATABASES|DUCKDB_SETTINGS|GETENV"
    r")\b",
    re.IGNORECASE,
)

QUOTED_TABLE_REF_PATTERN = re.compile(r"\b(?:FROM|JOIN)\s+['\"]", re.IGNORECASE)
TABLE_REF_PATTERN = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_.]*)", re.IGNORECASE)
CTE_NAME_PATTERN = re.compile(
    r"(?:WITH(?:\s+RECURSIVE)?|,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(",
    re.IGNORECASE,
)
INLINE_FROM_CLAUSE_PATTERN = re.compile(
    r"\b(?:EXTRACT|TRIM|SUBSTRING)\s*\([^()]*\)",
    re.IGNORECASE,
)
TRAILING_LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+)(?:\s+OFFSET\s+\d+)?\s*$", re.IGNORECASE)

VIEW_SCHEMA_CONTEXT = """
Approved DuckDB semantic views (ONLY query these views — never raw_* or stg_* tables):

1. vw_clean_orders (316,981 cleaned delivered orders across 16 weeks: 2026-08-03 to 2026-11-22 IST)
   Columns:
   - order_id (VARCHAR), customer_id (VARCHAR), store_id (VARCHAR), rider_id (VARCHAR)
   - city (VARCHAR: 'Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')
   - created_at_ist (TIMESTAMP), order_date_ist (DATE), hour_ist (INTEGER 0..23), week_num (INTEGER 1..16)
   - since_launch (BOOLEAN: TRUE for >= 2026-09-28 00:00:00 IST, Weeks 9-16)
   - is_night (BOOLEAN: TRUE for hour_ist BETWEEN 0 AND 3)
   - period (VARCHAR: 'Night' or 'Day')
   - experiment_group (VARCHAR: 'free_delivery' or 'control')
   - promo_code (VARCHAR: NULL, 'SAVE15', 'NIGHT15')
   - gmv (DOUBLE), discount (DOUBLE), delivery_fee (DOUBLE), refund_amt (DOUBLE)
   - is_refunded (BOOLEAN), net_gmv (DOUBLE = gmv - refund_amt)
   - promised_minutes (INTEGER), delivered_minutes (DOUBLE), is_on_time (BOOLEAN)
   - net_revenue (DOUBLE = 0.22*(gmv-discount)+delivery_fee), net_revenue_refund_adj (DOUBLE)
   - rider_cost (DOUBLE), packaging_cost (DOUBLE = 7.0), variable_cm (DOUBLE), night_enabled (BOOLEAN)

2. vw_store_night_spine (896 rows = 16 night-enabled stores x 56 post-launch nights)
   Columns: store_id, city, night_date, night_orders, gross_gmv, refunded_gmv, net_gmv,
            total_discount, total_delivery_fee, total_net_revenue, total_net_revenue_refund_adj,
            total_rider_cost, total_packaging_cost, total_variable_cm, night_store_cost (2300.0),
            store_night_cm (total_variable_cm - night_store_cost)

3. vw_night_unit_economics (2 rows: 'Day' vs 'Night' post-launch unit economics)
   Columns: period, orders, gross_gmv, refunded_gmv, net_gmv, aov, on_time_pct, refund_gmv_pct,
            net_revenue_per_order, rider_cost_per_order, packaging_cost_per_order,
            store_cost_per_order, total_cm, cm_per_order, cm_per_order_refund_adj

4. vw_city_night_summary (4 rows: post-launch Night Owl summary by city)
   Columns: city, store_nights, zero_order_store_nights, night_orders, avg_orders_per_store_night,
            night_aov, net_rev_per_order, rider_cost_per_order, pkg_cost_per_order,
            store_cost_per_order, total_variable_cm, total_store_cost, total_cm, cm_per_order

5. vw_experiment_summary (2 rows: Intent-to-Treat summary over all 42,000 assigned users)
   Columns: experiment_group, assigned_users, total_night_orders, night_orders_per_user,
            pre_orders_per_user, post_day_orders_per_user, total_post_var_cm_per_user,
            night_conversion_pct

6. vw_weekly_experiment_trend (8 rows: week_num 9..16 experiment decay trend)
   Columns: week_num, control_orders, free_delivery_orders, control_orders_per_user,
            free_orders_per_user, lift_pct
""".strip()


@dataclass(frozen=True)
class PresetQuestion:
    """Pre-verified executive question backed by live DuckDB SQL."""

    id: str
    label: str
    sql: str
    insight_template: str


PRESET_QUESTIONS: tuple[PresetQuestion, ...] = (
    PresetQuestion(
        id="store_breakeven",
        label="Which night stores are losing the most cash, and how close are they to break-even?",
        sql=(
            "SELECT city, store_id, SUM(night_orders) AS orders_8w, "
            "ROUND(AVG(night_orders), 2) AS orders_per_night, "
            "ROUND(SUM(store_night_cm), 2) AS total_cm_8w, "
            "ROUND(SUM(store_night_cm) / NULLIF(SUM(night_orders), 0), 2) AS cm_per_order "
            "FROM vw_store_night_spine "
            "GROUP BY city, store_id "
            "ORDER BY cm_per_order ASC LIMIT 20"
        ),
        insight_template=(
            "All 8 stores in Hyderabad and Gurugram average 22–24 orders/night—far below the "
            "37.1 orders/store-night break-even threshold on Control pricing—driving 83.8% of total "
            "night losses. Meanwhile, SBEN01 in Bengaluru is already profitable even with free delivery."
        ),
    ),
    PresetQuestion(
        id="weekly_decay",
        label="Did the free-delivery lift hold over time, or did it decay (Weeks 9–16)?",
        sql=(
            "SELECT week_num, control_orders, free_delivery_orders, "
            "ROUND(control_orders_per_user, 4) AS ctrl_ord_per_user, "
            "ROUND(free_orders_per_user, 4) AS free_ord_per_user, "
            "ROUND(lift_pct, 2) AS lift_pct "
            "FROM vw_weekly_experiment_trend "
            "ORDER BY week_num LIMIT 20"
        ),
        insight_template=(
            "The free-delivery lift collapsed from +36.57% in launch Week 9 down to -0.03% in Week 16, "
            "while paying Control volume grew organically (1,659 -> 1,761). Free delivery created a "
            "novelty spike, not a lasting habit."
        ),
    ),
    PresetQuestion(
        id="night15_promo",
        label="How much did the NIGHT15 promo code cost, and did it lift AOV?",
        sql=(
            "SELECT COALESCE(promo_code, 'NO_PROMO') AS promo, "
            "COUNT(*) AS night_orders, "
            "ROUND(AVG(gmv), 2) AS avg_gmv, "
            "ROUND(AVG(discount), 2) AS avg_discount, "
            "ROUND(SUM(discount), 2) AS total_discount_inr, "
            "ROUND(AVG(variable_cm), 2) AS avg_variable_cm "
            "FROM vw_clean_orders "
            "WHERE since_launch = TRUE AND is_night = TRUE "
            "GROUP BY 1 ORDER BY night_orders DESC LIMIT 10"
        ),
        insight_template=(
            "NIGHT15 was redeemed on 5,317 night orders costing ₹3.18L in discounts (₹59.82/order), "
            "yet failed to lift basket size (₹472.33 vs ₹475.68 without promo) while cutting variable CM "
            "from ₹51.21 to ₹37.41 per order."
        ),
    ),
    PresetQuestion(
        id="refund_root_cause",
        label="Are higher night refunds caused by late riders or warehouse picking defects?",
        sql=(
            "SELECT period, is_on_time, COUNT(*) AS orders, "
            "ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refund_order_pct, "
            "ROUND(100.0 * SUM(refund_amt) / SUM(gmv), 2) AS refund_gmv_pct "
            "FROM vw_clean_orders "
            "WHERE since_launch = TRUE "
            "GROUP BY 1, 2 ORDER BY 1, 2 LIMIT 10"
        ),
        insight_template=(
            "Night refund rate is virtually identical for on-time orders (2.71% GMV) and late orders "
            "(2.74% GMV)—and 50% higher than daytime despite better 80.3% on-time delivery. This rules "
            "out rider delays and points to night-shift picking accuracy or stock damage."
        ),
    ),
    PresetQuestion(
        id="city_control_economics",
        label="How profitable is each city's night orders on Control pricing (₹25 fee)?",
        sql=(
            "SELECT city, experiment_group, COUNT(*) AS night_orders, "
            "ROUND(AVG(gmv), 2) AS aov, "
            "ROUND(AVG(delivery_fee), 2) AS avg_fee, "
            "ROUND(AVG(variable_cm), 2) AS variable_cm_per_order, "
            "ROUND(SUM(variable_cm), 2) AS total_variable_cm "
            "FROM vw_clean_orders "
            "WHERE since_launch = TRUE AND is_night = TRUE "
            "GROUP BY 1, 2 ORDER BY city, experiment_group LIMIT 20"
        ),
        insight_template=(
            "Every city generates ₹61–₹63 in variable CM per night order on Control pricing (vs. ~₹37 "
            "on Free Delivery). Restoring the ₹25 fee immediately flips Bengaluru profitable (+₹75.4K/8w) "
            "and brings Mumbai to near-breakeven."
        ),
    ),
    PresetQuestion(
        id="hourly_night_breakdown",
        label="How do night order volume and variable margin break down by hour (00:00–03:59)?",
        sql=(
            "SELECT hour_ist, COUNT(*) AS night_orders, "
            "ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_pct, "
            "ROUND(AVG(gmv), 2) AS aov, "
            "ROUND(AVG(variable_cm), 2) AS avg_variable_cm, "
            "ROUND(SUM(variable_cm), 2) AS total_variable_cm "
            "FROM vw_clean_orders "
            "WHERE since_launch = TRUE AND is_night = TRUE "
            "GROUP BY hour_ist ORDER BY hour_ist LIMIT 10"
        ),
        insight_template=(
            "Hours 00:00–01:59 capture 71.8% of night orders, but Hours 02:00–03:59 still contribute "
            "+₹4.05L in positive variable CM. Only close 02:00–04:00 if the ₹2,300 dark-store shift cost "
            "can be reduced proportionally."
        ),
    ),
)


def extract_sql_from_response(raw_text: str) -> str:
    """Extract clean SQL text from an LLM response (handles markdown code fences)."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", raw_text, flags=re.DOTALL | re.IGNORECASE)
    candidate = fenced.group(1).strip() if fenced else raw_text.strip()
    match = re.search(r"\b(WITH|SELECT)\b", candidate, flags=re.IGNORECASE)
    if match:
        candidate = candidate[match.start() :]
    return candidate.strip()


def validate_readonly_sql(sql: str) -> str:
    """Validate that SQL is a safe, single-statement SELECT/WITH query over vw_* views only.

    Raises:
        ValueError: If the SQL violates any security or schema boundary guardrail.
    """
    cleaned = re.sub(r"--[^\n]*", "", sql).strip()
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.DOTALL).strip()
    cleaned = cleaned.rstrip(";").strip()

    if not cleaned:
        raise ValueError("Empty SQL query.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not allowed.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise ValueError("Only read-only SELECT or WITH queries are permitted.")
    if FORBIDDEN_SQL_KEYWORDS.search(cleaned):
        raise ValueError("Query contains forbidden SQL keyword.")
    if QUOTED_TABLE_REF_PATTERN.search(cleaned):
        raise ValueError("Quoted or file-path table references are not permitted.")

    scan_target = INLINE_FROM_CLAUSE_PATTERN.sub(" ", cleaned)
    cte_names = {m.group(1).lower() for m in CTE_NAME_PATTERN.finditer(cleaned)}
    referenced = {m.group(1).lower() for m in TABLE_REF_PATTERN.finditer(scan_target)}
    disallowed = {
        tbl for tbl in referenced if tbl not in APPROVED_VIEWS and tbl not in cte_names
    }
    if disallowed:
        raise ValueError(
            f"Disallowed table/view reference(s): {sorted(disallowed)}. "
            f"Only approved semantic views are allowed: {sorted(APPROVED_VIEWS)}"
        )

    limit_match = TRAILING_LIMIT_PATTERN.search(cleaned)
    if limit_match:
        if int(limit_match.group(1)) > MAX_RESULT_ROWS:
            cleaned = TRAILING_LIMIT_PATTERN.sub(f"LIMIT {MAX_RESULT_ROWS}", cleaned)
    else:
        cleaned = f"{cleaned} LIMIT {MAX_RESULT_ROWS}"
    return cleaned


def run_safe_query(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[str, pd.DataFrame]:
    """Validate and execute a read-only SQL query against DuckDB."""
    safe_sql = validate_readonly_sql(sql)
    df = con.execute(safe_sql).df()
    return safe_sql, df


def _resolve_secret(env_var: str) -> str:
    """Resolve API key from environment, .env file, or Streamlit secrets safely."""
    load_dotenv(override=False)
    val = os.getenv(env_var, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        secret_val = st.secrets.get(env_var, "")
        return str(secret_val).strip() if secret_val else ""
    except Exception:
        return ""


def has_llm_key() -> bool:
    """Return True if an optional Gemini or OpenAI API key is configured."""
    return bool(_resolve_secret("GEMINI_API_KEY") or _resolve_secret("OPENAI_API_KEY"))


def _call_gemini(prompt: str, api_key: str) -> str:
    """Invoke Google Gemini via google-genai SDK."""
    from google import genai
    from google.genai import types

    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (resp.text or "").strip()


def _call_openai(prompt: str, api_key: str) -> str:
    """Invoke OpenAI Chat Completions REST API using stdlib urllib."""
    model = os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SECONDS) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return str(payload["choices"][0]["message"]["content"]).strip()


def _default_llm_caller(prompt: str) -> str:
    """Dispatch prompt to Gemini (primary) or OpenAI (fallback)."""
    gemini_key = _resolve_secret("GEMINI_API_KEY")
    if gemini_key:
        return _call_gemini(prompt, gemini_key)
    openai_key = _resolve_secret("OPENAI_API_KEY")
    if openai_key:
        return _call_openai(prompt, openai_key)
    raise RuntimeError("No LLM API key configured.")


def _build_sql_prompt(question: str) -> str:
    """Construct strict read-only DuckDB Text-to-SQL prompt."""
    return (
        "You are Zippto's senior analytics SQL assistant writing read-only DuckDB SQL.\n"
        "Rules:\n"
        "- Return ONLY a single valid DuckDB SELECT or WITH query.\n"
        "- Query ONLY the approved semantic views listed below.\n"
        "- Never reference raw_* or stg_* tables, PRAGMA, COPY, or file functions.\n"
        "- Include LIMIT 100 or smaller.\n"
        "- Use exact canonical city names: 'Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad'.\n\n"
        f"{VIEW_SCHEMA_CONTEXT}\n\n"
        f"User question: {question.strip()}\n"
        "Return ONLY SQL inside a ```sql``` block."
    )


def _build_synthesis_prompt(question: str, safe_sql: str, df: pd.DataFrame) -> str:
    """Construct strict grounded narrative prompt from live query results."""
    preview = df.head(30).to_string(index=False) if not df.empty else "(no rows returned)"
    return (
        "You are Zippto's CFO/Growth Data Analyst.\n"
        "Summarize the answer to the user's question in 2-4 crisp bullet points or sentences "
        "STRICTLY grounded in the DuckDB SQL output below. Do NOT invent any numbers outside the "
        "query result. Format INR amounts clearly.\n\n"
        f"Question: {question.strip()}\n"
        f"Executed SQL:\n{safe_sql}\n\n"
        f"Result table ({len(df)} rows):\n{preview}"
    )


def answer_custom_question(
    con: duckdb.DuckDBPyConnection,
    question: str,
    llm_caller: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Generate, validate, and execute DuckDB SQL for a custom natural-language prompt."""
    if not question or not question.strip():
        return {
            "status": "empty_question",
            "answer": "Please enter an analytical question about Zippto Night Owl.",
            "sql": None,
            "data": pd.DataFrame(),
        }

    if llm_caller is None and not has_llm_key():
        return {
            "status": "no_api_key",
            "answer": (
                "Custom natural-language queries require GEMINI_API_KEY (or OPENAI_API_KEY) "
                "in Streamlit Secrets / .env. All 6 instant executive presets above run live "
                "against DuckDB right now with zero API dependency."
            ),
            "sql": None,
            "data": pd.DataFrame(),
        }

    caller = llm_caller or _default_llm_caller
    try:
        raw_sql_response = caller(_build_sql_prompt(question))
        candidate_sql = extract_sql_from_response(raw_sql_response)
    except Exception as exc:
        return {
            "status": "error",
            "answer": (
                f"LLM provider unavailable ({type(exc).__name__}). "
                "Please use the 6 live executive presets above or check your API key/quota."
            ),
            "sql": None,
            "data": pd.DataFrame(),
        }

    try:
        safe_sql, df = run_safe_query(con, candidate_sql)
    except ValueError as exc:
        return {
            "status": "guardrail_blocked",
            "answer": f"Generated SQL was blocked by the read-only guardrail: {exc}",
            "sql": candidate_sql,
            "data": pd.DataFrame(),
        }
    except Exception as exc:
        return {
            "status": "error",
            "answer": f"Query execution failed cleanly ({type(exc).__name__}): {exc}",
            "sql": candidate_sql,
            "data": pd.DataFrame(),
        }

    try:
        grounded_answer = caller(_build_synthesis_prompt(question, safe_sql, df))
    except Exception:
        grounded_answer = (
            f"Query executed successfully against DuckDB and returned {len(df)} row(s)."
        )

    return {
        "status": "ok",
        "answer": grounded_answer,
        "sql": safe_sql,
        "data": df,
    }
