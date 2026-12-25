"""Automated data quality invariants for the Zippto Night Owl pipeline."""

from __future__ import annotations

import duckdb

from src.config import CANONICAL_CITIES, NIGHT_STORE_COST_INR


def test_zero_duplicates_in_clean_orders(db_con: duckdb.DuckDBPyConnection) -> None:
    dupes = db_con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM stg_orders_clean"
    ).fetchone()[0]
    assert dupes == 0


def test_zero_test_orders_in_clean_orders(db_con: duckdb.DuckDBPyConnection) -> None:
    test_cnt = db_con.execute(
        "SELECT COUNT(*) FROM stg_orders_clean WHERE customer_id = 'C_TEST_QA' OR order_id LIKE 'T%'"
    ).fetchone()[0]
    assert test_cnt == 0


def test_only_canonical_cities(db_con: duckdb.DuckDBPyConnection) -> None:
    cities = {r[0] for r in db_con.execute("SELECT DISTINCT city FROM vw_clean_orders").fetchall()}
    assert cities == set(CANONICAL_CITIES)


def test_utc_to_ist_conversion_zero_midnight_leak_prelaunch(db_con: duckdb.DuckDBPyConnection) -> None:
    pre_midnight = db_con.execute(
        "SELECT COUNT(*) FROM vw_clean_orders WHERE since_launch = FALSE AND hour_ist < 6"
    ).fetchone()[0]
    assert pre_midnight == 0

    post_dead_hours = db_con.execute(
        "SELECT COUNT(*) FROM vw_clean_orders WHERE since_launch = TRUE AND hour_ist IN (4, 5)"
    ).fetchone()[0]
    assert post_dead_hours == 0


def test_refund_linkage_integrity(db_con: duckdb.DuckDBPyConnection) -> None:
    total_refunds = db_con.execute("SELECT COUNT(*) FROM stg_refunds").fetchone()[0]
    linked_refunds = db_con.execute(
        "SELECT COUNT(*) FROM vw_clean_orders WHERE is_refunded = TRUE"
    ).fetchone()[0]
    invalid_refund = db_con.execute(
        "SELECT COUNT(*) FROM vw_clean_orders WHERE refund_amt < 0 OR refund_amt > gmv + 1e-6"
    ).fetchone()[0]
    assert total_refunds == linked_refunds == 10005
    assert invalid_refund == 0


def test_store_night_spine_completeness(db_con: duckdb.DuckDBPyConnection) -> None:
    rows, total_cost = db_con.execute(
        "SELECT COUNT(*), SUM(night_store_cost) FROM vw_store_night_spine"
    ).fetchone()
    assert rows == 896
    assert abs(total_cost - 896 * NIGHT_STORE_COST_INR) < 1e-6


def test_experiment_itt_denominator(db_con: duckdb.DuckDBPyConnection) -> None:
    total_users = db_con.execute("SELECT SUM(assigned_users) FROM vw_experiment_summary").fetchone()[0]
    assert total_users == 42000
