"""Unit tests for Stage 2 analytics, statistical rigor, and CFO What-If Simulator."""

from __future__ import annotations

import duckdb
import pandas as pd
import pytest

from src.analytics import (
    SimulatorParams,
    compute_breakeven_orders_per_store_night,
    compute_experiment_rigor,
    compute_unit_economics_waterfall,
    get_city_control_shares,
    get_city_night_summary,
    get_hourly_night_breakdown,
    get_refund_ontime_diagnostic,
    get_store_night_utilization,
    simulate_night_pnl,
)


def _load_night_orders(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        SELECT
            city,
            store_id,
            hour_ist,
            experiment_group,
            gmv,
            discount,
            delivery_fee,
            refund_amt,
            rider_cost,
            variable_cm
        FROM vw_clean_orders
        WHERE since_launch = TRUE AND is_night = TRUE
        """
    ).df()


def test_city_control_shares_exact(db_con: duckdb.DuckDBPyConnection) -> None:
    shares = get_city_control_shares(db_con)
    assert shares["Bengaluru"] == pytest.approx(0.4953, abs=0.0002)
    assert shares["Mumbai"] == pytest.approx(0.4947, abs=0.0002)
    assert shares["Gurugram"] == pytest.approx(0.5046, abs=0.0002)
    assert shares["Hyderabad"] == pytest.approx(0.5003, abs=0.0002)


def test_baseline_actual_simulation_matches_golden_cm(db_con: duckdb.DuckDBPyConnection) -> None:
    night_df = _load_night_orders(db_con)
    sim = simulate_night_pnl(
        night_df,
        SimulatorParams(preserve_actual_fees=True),
        use_control_steady_state=False,
    )
    assert sim["total_orders_8w"] == pytest.approx(29343.0, abs=1e-6)
    assert sim["total_cm_8w"] == pytest.approx(-631513.43, abs=1.00)
    assert sim["cm_per_order"] == pytest.approx(-21.52, abs=0.02)


def test_scenario1_end_free_delivery_matches_golden_cm(db_con: duckdb.DuckDBPyConnection) -> None:
    night_df = _load_night_orders(db_con)
    shares = get_city_control_shares(db_con)
    sim = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city={"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4},
        ),
        use_control_steady_state=True,
        city_control_shares=shares,
    )
    assert sim["total_cm_8w"] == pytest.approx(-368028.92, abs=1.00)


def test_scenario2_hub_consolidation_and_levers(db_con: duckdb.DuckDBPyConnection) -> None:
    night_df = _load_night_orders(db_con)
    shares = get_city_control_shares(db_con)
    stores_2hub = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}

    conservative = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=15.0,
        ),
        city_control_shares=shares,
    )
    assert conservative["total_cm_8w"] == pytest.approx(58217.09, abs=1.00)

    optimistic = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=0.0,
        ),
        city_control_shares=shares,
    )
    assert optimistic["total_cm_8w"] == pytest.approx(147171.08, abs=1.00)

    no_promo = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=15.0,
            retire_night15_promo=True,
        ),
        city_control_shares=shares,
    )
    assert no_promo["total_cm_8w"] > conservative["total_cm_8w"]

    mov_waiver = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            free_delivery_mov_inr=600.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=15.0,
        ),
        city_control_shares=shares,
    )
    assert mov_waiver["total_cm_8w"] < conservative["total_cm_8w"]

    early_fixed = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=15.0,
            close_after_2am=True,
            early_close_store_cost_savings_pct=0.0,
        ),
        city_control_shares=shares,
    )
    early_split = simulate_night_pnl(
        night_df,
        SimulatorParams(
            night_delivery_fee_inr=25.0,
            stores_per_city=stores_2hub,
            consolidation_demand_drop_pct=15.0,
            close_after_2am=True,
            early_close_store_cost_savings_pct=50.0,
        ),
        city_control_shares=shares,
    )
    assert early_fixed["total_cm_8w"] < conservative["total_cm_8w"]
    assert early_split["total_cm_8w"] > conservative["total_cm_8w"]


def test_zero_stores_edge_case(db_con: duckdb.DuckDBPyConnection) -> None:
    night_df = _load_night_orders(db_con)
    shares = get_city_control_shares(db_con)
    sim = simulate_night_pnl(
        night_df,
        SimulatorParams(stores_per_city={"Bengaluru": 0, "Mumbai": 0, "Gurugram": 0, "Hyderabad": 0}),
        city_control_shares=shares,
    )
    assert sim["total_orders_8w"] == 0.0
    assert sim["total_cm_8w"] == 0.0
    assert sim["cm_per_order"] == 0.0


def test_waterfall_and_operational_breakdowns(db_con: duckdb.DuckDBPyConnection) -> None:
    wf_canon = compute_unit_economics_waterfall(db_con, refund_adjusted=False).set_index("period")
    assert wf_canon.loc["Night", "cm_per_order"] == pytest.approx(-21.52, abs=0.02)
    assert wf_canon.loc["Day", "cm_per_order"] == pytest.approx(97.17, abs=0.02)

    wf_adj = compute_unit_economics_waterfall(db_con, refund_adjusted=True).set_index("period")
    assert wf_adj.loc["Night", "cm_per_order"] == pytest.approx(-24.36, abs=0.02)
    assert wf_adj.loc["Day", "cm_per_order"] == pytest.approx(94.88, abs=0.02)

    assert compute_breakeven_orders_per_store_night(db_con) == pytest.approx(37.10, abs=0.1)
    assert len(get_store_night_utilization(db_con)) == 16
    assert len(get_city_night_summary(db_con)) == 4
    assert list(get_hourly_night_breakdown(db_con)["hour_ist"]) == [0, 1, 2, 3]
    assert len(get_refund_ontime_diagnostic(db_con)) == 4


def test_experiment_rigor_invariants(db_con: duckdb.DuckDBPyConnection) -> None:
    rigor = compute_experiment_rigor(db_con)
    assert rigor["srm_balanced"] is True
    assert rigor["srm_p_value"] == pytest.approx(0.3389, abs=0.001)
    assert rigor["night_orders"]["lift_pct"] == pytest.approx(14.85, abs=0.05)
    assert rigor["night_orders"]["p_value"] < 1e-9
    assert rigor["pre_orders"]["p_value"] > 0.50
    assert rigor["post_day_orders"]["p_value"] > 0.10
    assert rigor["post_total_var_cm"]["diff"] == pytest.approx(-7.47, abs=0.05)
    assert rigor["post_total_var_cm"]["p_value"] < 0.05
