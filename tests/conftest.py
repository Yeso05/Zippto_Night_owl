"""Pytest fixtures for Zippto Night Owl DuckDB verification."""

from __future__ import annotations

import json

import duckdb
import pytest

from src.config import DUCKDB_PATH, EXPECTED_ANSWERS_PATH


@pytest.fixture(scope="session")
def db_con() -> duckdb.DuckDBPyConnection:
    if not DUCKDB_PATH.exists():
        pytest.skip(f"{DUCKDB_PATH} not built yet. Run `python -m src.build_db` first.")
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    yield con
    con.close()


@pytest.fixture(scope="session")
def expected() -> dict:
    return json.loads(EXPECTED_ANSWERS_PATH.read_text(encoding="utf-8"))
