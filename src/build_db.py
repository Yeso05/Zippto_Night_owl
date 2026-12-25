"""Build the Zippto Night Owl DuckDB warehouse and export verified Q1-Q12 answers.

Usage:
    python -m src.build_db
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import duckdb

from src.config import (
    ANSWERS_JSON_PATH,
    DUCKDB_PATH,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    SQL_DIR,
)

REQUIRED_RAW_FILES = (
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
)


def _check_raw_files(raw_dir: Path) -> None:
    missing = [f for f in REQUIRED_RAW_FILES if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing raw dataset files in {raw_dir}: {missing}. "
            "Unzip zippto_night_owl_v1.1.zip into data/raw/ first."
        )


def parse_question_queries(sql_path: Path) -> dict[str, str]:
    """Parse tagged `-- Q<N>:` blocks from sql/04_business_questions.sql."""
    text = sql_path.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*(Q\d+):[^\n]*\n(.*?)(?=(?:--\s*Q\d+:)|\Z)", re.DOTALL)
    queries: dict[str, str] = {}
    for match in pattern.finditer(text):
        q_id = match.group(1).strip()
        sql = match.group(2).strip().rstrip(";")
        queries[q_id] = sql
    if len(queries) != 12:
        raise ValueError(f"Expected 12 tagged question queries, found {len(queries)}.")
    return queries


def ingest_raw_tables(con: duckdb.DuckDBPyConnection, raw_dir: Path) -> None:
    """Ingest raw CSVs/JSON into DuckDB while preserving created_at as VARCHAR."""
    orders_path = (raw_dir / "orders.csv").as_posix()
    # CRITICAL: Force created_at to VARCHAR so DuckDB does not auto-parse mixed UTC/IST strings.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_orders AS
        SELECT * FROM read_csv(
            '{orders_path}',
            header = true,
            types = {{
                'order_id': 'VARCHAR',
                'customer_id': 'VARCHAR',
                'store_id': 'VARCHAR',
                'rider_id': 'VARCHAR',
                'city': 'VARCHAR',
                'created_at': 'VARCHAR',
                'source_system': 'VARCHAR',
                'status': 'VARCHAR',
                'gmv': 'DOUBLE',
                'discount': 'DOUBLE',
                'delivery_fee': 'DOUBLE',
                'promo_code': 'VARCHAR',
                'promised_minutes': 'INTEGER',
                'delivered_minutes': 'DOUBLE',
                'is_test': 'BOOLEAN'
            }}
        );
        """
    )

    for tbl, fname in [
        ("raw_customers", "customers.csv"),
        ("raw_stores", "stores.csv"),
        ("raw_riders", "riders.csv"),
        ("raw_experiment_assignment", "experiment_assignment.csv"),
        ("raw_cost_rider_by_hour", "cost_rider_by_hour.csv"),
    ]:
        fpath = (raw_dir / fname).as_posix()
        con.execute(f"CREATE OR REPLACE TABLE {tbl} AS SELECT * FROM read_csv_auto('{fpath}');")

    cost_sheet = json.loads((raw_dir / "cost_sheet.json").read_text(encoding="utf-8"))
    con.execute(
        """
        CREATE OR REPLACE TABLE raw_cost_sheet AS
        SELECT
            ?::DOUBLE AS gross_margin_on_goods,
            ?::DOUBLE AS packaging_cost_per_order,
            ?::DOUBLE AS night_store_cost_per_store_per_night_inr
        """,
        [
            float(cost_sheet["gross_margin_on_goods"]),
            float(cost_sheet["packaging_cost_per_order"]),
            float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
        ],
    )


def run_sql_file(con: duckdb.DuckDBPyConnection, sql_path: Path) -> None:
    """Execute all statements in a SQL file sequentially."""
    con.execute(sql_path.read_text(encoding="utf-8"))


def export_question_answers(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Execute Q1-Q12 queries and return JSON-serializable results + SQL text."""
    queries = parse_question_queries(SQL_DIR / "04_business_questions.sql")
    output: dict[str, Any] = {}
    for q_id, sql in queries.items():
        rel = con.execute(sql)
        cols = [desc[0] for desc in rel.description]
        rows = [dict(zip(cols, row, strict=False)) for row in rel.fetchall()]
        output[q_id] = {"sql": sql, "rows": rows}
    return output


def compact_warehouse(db_path: Path) -> None:
    """Rebuild DuckDB without raw_orders so the committed artifact stays <= 25 MB."""
    compact_tmp = db_path.with_suffix(".compact.tmp")
    if compact_tmp.exists():
        compact_tmp.unlink()

    tables_to_copy = (
        "raw_audit_summary",
        "raw_customers",
        "raw_stores",
        "raw_riders",
        "raw_experiment_assignment",
        "raw_cost_rider_by_hour",
        "raw_cost_sheet",
        "stg_orders_clean",
        "stg_refunds",
    )
    dst = duckdb.connect(str(compact_tmp))
    try:
        src_uri = db_path.as_posix()
        dst.execute(f"ATTACH '{src_uri}' AS src_db (READ_ONLY)")
        for tbl in tables_to_copy:
            dst.execute(f"CREATE TABLE {tbl} AS SELECT * FROM src_db.{tbl}")
        dst.execute("DETACH src_db")
        # Recreate stg_delivered_orders view & semantic vw_* views cleanly without raw_orders.
        staging_sql = (SQL_DIR / "02_staging_clean.sql").read_text(encoding="utf-8")
        view_idx = staging_sql.find("CREATE OR REPLACE VIEW stg_delivered_orders AS")
        if view_idx == -1:
            raise ValueError("Expected stg_delivered_orders view in 02_staging_clean.sql")
        dst.execute(staging_sql[view_idx:])
        run_sql_file(dst, SQL_DIR / "03_mart_unit_economics.sql")
    finally:
        dst.close()

    db_path.unlink()
    compact_tmp.replace(db_path)


def build_warehouse(
    raw_dir: Path = RAW_DATA_DIR,
    db_path: Path = DUCKDB_PATH,
    answers_path: Path = ANSWERS_JSON_PATH,
    keep_raw: bool = False,
) -> dict[str, Any]:
    """End-to-end deterministic DuckDB build pipeline."""
    _check_raw_files(raw_dir)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        ingest_raw_tables(con, raw_dir)
        run_sql_file(con, SQL_DIR / "01_raw_audit.sql")
        run_sql_file(con, SQL_DIR / "02_staging_clean.sql")
        run_sql_file(con, SQL_DIR / "03_mart_unit_economics.sql")
        answers = export_question_answers(con)
        answers_path.write_text(json.dumps(answers, indent=2, default=str) + "\n", encoding="utf-8")
    finally:
        con.close()

    if not keep_raw:
        compact_warehouse(db_path)
    return answers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Zippto Night Owl DuckDB warehouse.")
    parser.add_argument(
        "--keep-raw",
        action="store_true",
        help="Keep 340k-row raw_orders table in zippto.duckdb (increases size above 25 MB).",
    )
    args = parser.parse_args()
    results = build_warehouse(keep_raw=args.keep_raw)
    size_mb = DUCKDB_PATH.stat().st_size / (1024 * 1024)
    print(f"Built DuckDB warehouse at {DUCKDB_PATH} ({size_mb:.2f} MiB)")
    print(f"Exported {len(results)} verified business question results to {ANSWERS_JSON_PATH}")
