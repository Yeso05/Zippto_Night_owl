"""Golden regression tests verifying all 12 SQL business questions match expected_answers.json."""

from __future__ import annotations

import duckdb
import pytest

from src.build_db import parse_question_queries
from src.config import SQL_DIR


def _run_q(db_con: duckdb.DuckDBPyConnection, q_id: str) -> list[dict]:
    queries = parse_question_queries(SQL_DIR / "04_business_questions.sql")
    rel = db_con.execute(queries[q_id])
    cols = [d[0] for d in rel.description]
    return [dict(zip(cols, row, strict=False)) for row in rel.fetchall()]


def test_q1_cleaned_delivered_orders(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    rows = _run_q(db_con, "Q1")
    assert rows[0]["cleaned_delivered_orders"] == expected["questions"]["Q1"]["value"]


def test_q2_net_gmv_by_city_ranked(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    rows = _run_q(db_con, "Q2")
    exp_ranked = expected["questions"]["Q2"]["ranked"]
    assert [r["city"] for r in rows] == [e["city"] for e in exp_ranked]
    for r, e in zip(rows, exp_ranked, strict=True):
        assert r["net_gmv"] == pytest.approx(e["net_gmv"], abs=0.05)


def test_q3_night_share(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    row = _run_q(db_con, "Q3")[0]
    assert row["night_orders"] == expected["questions"]["Q3"]["night_orders"]
    assert row["night_share_pct"] == pytest.approx(expected["questions"]["Q3"]["night_share_pct"], abs=0.01)


def test_q4_aov(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    by_p = {r["period"]: r["aov_gmv"] for r in _run_q(db_con, "Q4")}
    assert by_p["Night"] == pytest.approx(expected["questions"]["Q4"]["night_aov"], abs=0.02)
    assert by_p["Day"] == pytest.approx(expected["questions"]["Q4"]["day_aov"], abs=0.02)


def test_q5_on_time_pct(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    by_p = {r["period"]: r["on_time_pct"] for r in _run_q(db_con, "Q5")}
    assert by_p["Night"] == pytest.approx(expected["questions"]["Q5"]["night_on_time_pct"], abs=0.02)
    assert by_p["Day"] == pytest.approx(expected["questions"]["Q5"]["day_on_time_pct"], abs=0.02)


def test_q6_contribution_margin(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    by_p = {r["period"]: r for r in _run_q(db_con, "Q6")}
    assert by_p["Night"]["cm_per_order"] == pytest.approx(expected["questions"]["Q6"]["night_cm_per_order"], abs=0.02)
    assert by_p["Day"]["cm_per_order"] == pytest.approx(expected["questions"]["Q6"]["day_cm_per_order"], abs=0.02)


def test_q7_worst_city_night_cm(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    rows = _run_q(db_con, "Q7")
    assert rows[0]["city"] == expected["questions"]["Q7"]["worst_city"]
    assert rows[0]["cm_per_order"] == pytest.approx(expected["questions"]["Q7"]["worst_city_cm_per_order"], abs=0.02)
    q6_night_tot = {r["period"]: r["total_cm"] for r in _run_q(db_con, "Q6")}["Night"]
    assert sum(r["total_cm"] for r in rows) == pytest.approx(q6_night_tot, abs=0.10)


def test_q8_night_repeat_rate(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    row = _run_q(db_con, "Q8")[0]
    assert row["repeat_rate_pct"] == pytest.approx(expected["questions"]["Q8"]["repeat_rate_pct"], abs=0.02)


def test_q9_refund_rate(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    by_p = {r["period"]: r["refund_gmv_pct"] for r in _run_q(db_con, "Q9")}
    assert by_p["Night"] == pytest.approx(expected["questions"]["Q9"]["night_refund_gmv_pct"], abs=0.02)
    assert by_p["Day"] == pytest.approx(expected["questions"]["Q9"]["day_refund_gmv_pct"], abs=0.02)


def test_q10_and_q11_raw_audit(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    assert _run_q(db_con, "Q10")[0]["duplicate_order_rows_removed"] == expected["questions"]["Q10"]["value"]
    assert _run_q(db_con, "Q11")[0]["raw_utc_rows"] == expected["questions"]["Q11"]["value"]


def test_q12_experiment_lift(db_con: duckdb.DuckDBPyConnection, expected: dict) -> None:
    row = _run_q(db_con, "Q12")[0]
    exp12 = expected["questions"]["Q12"]
    assert row["free_delivery_orders_per_user"] == pytest.approx(exp12["free_delivery_orders_per_user"], abs=0.0005)
    assert row["control_orders_per_user"] == pytest.approx(exp12["control_orders_per_user"], abs=0.0005)
    assert row["lift_pct"] == pytest.approx(exp12["lift_pct"], abs=0.05)
