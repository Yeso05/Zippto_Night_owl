"""Headless integration tests for the 4-tab Streamlit executive dashboard."""

from __future__ import annotations

import os
import tempfile

import pytest
from streamlit.testing.v1 import AppTest

from src.config import DUCKDB_PATH, PROJECT_ROOT


def test_streamlit_app_renders_all_tabs_and_preserves_golden_audit(expected: dict) -> None:
    if not DUCKDB_PATH.exists():
        pytest.skip(f"{DUCKDB_PATH} not built yet.")

    os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=45)
    at.run()

    assert not at.exception
    assert len(at.metric) == 14
    assert len(at.dataframe) == 18

    # Verify sidebar & KPI metrics format cleanly with -₹ before numbers
    assert any("-₹6.32L" in e.value for e in at.error)
    metric_values = {m.label: m.value for m in at.metric}
    assert metric_values["Post-Launch Night Orders"] == "29,343"
    assert metric_values["Night CM / Order"] == "-₹21.52"
    assert metric_values["Night Repeat Rate"] == "85.72%"

    # Verify official 12-question audit summary dataframe matches expected_answers.json
    audit_df = at.dataframe[5].value
    assert list(audit_df["Q#"]) == [f"Q{i}" for i in range(1, 13)]
    q1_expected = f"{expected['questions']['Q1']['value']:,}"
    assert q1_expected in audit_df.loc[audit_df["Q#"] == "Q1", "Verified Answer"].iloc[0]
    assert "14.85%" in audit_df.loc[audit_df["Q#"] == "Q12", "Verified Answer"].iloc[0]

    # Verify refund sensitivity toggle updates Tab 1 CM/order without mutating Q1-Q12 audit
    at.sidebar.toggle[0].set_value(True).run()
    assert not at.exception
    toggled_metrics = {m.label: m.value for m in at.metric}
    assert toggled_metrics["Night CM / Order"] == "-₹24.36"
    toggled_audit = at.dataframe[5].value
    assert "-₹21.52" in toggled_audit.loc[toggled_audit["Q#"] == "Q6", "Verified Answer"].iloc[0]

    # Verify AI preset button executes cleanly
    at.button[1].click().run()
    assert not at.exception
