"""Security and execution tests for the Grounded Gen AI Text-to-SQL engine."""

from __future__ import annotations

import duckdb
import pytest

from src.ai_analyst import (
    PRESET_QUESTIONS,
    answer_custom_question,
    extract_sql_from_response,
    run_safe_query,
    validate_readonly_sql,
)


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE vw_clean_orders",
        "DELETE FROM vw_clean_orders WHERE 1=1",
        "SELECT * FROM raw_orders LIMIT 5",
        "SELECT * FROM stg_orders_clean LIMIT 5",
        "SELECT * FROM main.raw_orders LIMIT 5",
        "SELECT * FROM 'data/raw/orders.csv'",
        'SELECT * FROM "raw_orders"',
        "SELECT * FROM vw_clean_orders; DROP TABLE raw_orders",
        "COPY (SELECT * FROM vw_clean_orders) TO 'out.csv'",
        "PRAGMA table_info('raw_orders')",
        "SELECT * FROM duckdb_tables()",
        "SELECT * FROM read_csv_auto('data/raw/orders.csv')",
    ],
)
def test_blocks_unsafe_or_raw_sql(bad_sql: str) -> None:
    with pytest.raises(ValueError):
        validate_readonly_sql(bad_sql)


def test_allows_safe_view_query_and_enforces_limit_cap() -> None:
    safe = validate_readonly_sql("SELECT city, cm_per_order FROM vw_city_night_summary")
    assert safe.upper().endswith("LIMIT 100")

    clamped = validate_readonly_sql("SELECT city FROM vw_city_night_summary LIMIT 5000")
    assert clamped.upper().endswith("LIMIT 100")

    extract_ok = validate_readonly_sql(
        "SELECT EXTRACT(HOUR FROM created_at_ist) AS hr, COUNT(*) "
        "FROM vw_clean_orders WHERE since_launch = TRUE GROUP BY 1"
    )
    assert "vw_clean_orders" in extract_ok

    cte_ok = validate_readonly_sql(
        "WITH c AS (SELECT city, cm_per_order FROM vw_city_night_summary) "
        "SELECT city, cm_per_order FROM c"
    )
    assert cte_ok.upper().endswith("LIMIT 100")


def test_extract_sql_from_markdown_fence() -> None:
    raw = "Here is the SQL:\n```sql\nSELECT city, cm_per_order FROM vw_city_night_summary;\n```"
    assert extract_sql_from_response(raw) == "SELECT city, cm_per_order FROM vw_city_night_summary;"


def test_all_preset_queries_execute_cleanly(db_con: duckdb.DuckDBPyConnection) -> None:
    for preset in PRESET_QUESTIONS:
        _, df = run_safe_query(db_con, preset.sql)
        assert not df.empty, f"Preset {preset.id} returned empty DataFrame"


def test_answer_custom_question_without_api_key(
    db_con: duckdb.DuckDBPyConnection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    resp = answer_custom_question(db_con, "Which city loses the most money?")
    assert resp["status"] == "no_api_key"
    assert resp["data"].empty


def test_answer_custom_question_with_mocked_llm_and_guardrail(
    db_con: duckdb.DuckDBPyConnection,
) -> None:
    calls = {"n": 0}

    def fake_llm(_prompt: str) -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            return "```sql\nSELECT city, ROUND(cm_per_order, 2) AS cm FROM vw_city_night_summary ORDER BY cm ASC\n```"
        return "Hyderabad has the lowest night CM per order at -₹52.14."

    resp = answer_custom_question(db_con, "Worst city?", llm_caller=fake_llm)
    assert resp["status"] == "ok"
    assert resp["sql"].endswith("LIMIT 100")
    assert resp["data"].iloc[0]["city"] == "Hyderabad"
    assert "Hyderabad" in resp["answer"]

    blocked = answer_custom_question(
        db_con,
        "Read raw orders",
        llm_caller=lambda _p: "```sql\nSELECT * FROM raw_orders LIMIT 5\n```",
    )
    assert blocked["status"] == "guardrail_blocked"
    assert blocked["data"].empty

    def failing_llm(_prompt: str) -> str:
        raise RuntimeError("Quota exceeded")

    err = answer_custom_question(db_con, "Any question", llm_caller=failing_llm)
    assert err["status"] == "error"
    assert err["data"].empty
