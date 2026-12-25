"""Statistical testing, experiment diagnostics, and CFO What-If Simulator engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from src.config import (
    CANONICAL_CITIES,
    GROSS_MARGIN_RATE,
    NIGHT_STORE_COST_INR,
    PACKAGING_COST_INR,
    POST_LAUNCH_DAYS,
)

DAYS_PER_WEEK = 7.0
WEEKS_IN_POST_PERIOD = POST_LAUNCH_DAYS / DAYS_PER_WEEK
DAYS_PER_MONTH_AVG = 365.0 / 12.0
DAYS_PER_YEAR = 365.0
Z_SCORE_95 = 1.96
SRM_ALPHA_THRESHOLD = 0.01

HOUR_LABELS = {
    0: "00:00–01:00",
    1: "01:00–02:00",
    2: "02:00–03:00",
    3: "03:00–04:00",
}


@dataclass(frozen=True)
class SimulatorParams:
    """Interactive levers for the Night Owl Path-to-Profitability Simulator."""

    night_delivery_fee_inr: float = 25.0
    free_delivery_mov_inr: float | None = None
    retire_night15_promo: bool = False
    stores_per_city: dict[str, int] | None = None
    consolidation_demand_drop_pct: float = 15.0
    close_after_2am: bool = False
    early_close_store_cost_savings_pct: float = 0.0
    preserve_actual_fees: bool = False
    refund_adjusted: bool = False


def get_city_control_shares(con: duckdb.DuckDBPyConnection) -> dict[str, float]:
    """Return exact per-city Control group shares of assigned customers."""
    rows = con.execute(
        """
        SELECT
            c.city,
            SUM(CASE WHEN e.experiment_group = 'control' THEN 1 ELSE 0 END) * 1.0 / COUNT(*)
                AS control_share
        FROM raw_experiment_assignment e
        JOIN raw_customers c ON e.customer_id = c.customer_id
        GROUP BY c.city
        ORDER BY c.city
        """
    ).fetchall()
    return {str(city): float(share) for city, share in rows}


def compute_unit_economics_waterfall(
    con: duckdb.DuckDBPyConnection,
    refund_adjusted: bool = False,
) -> pd.DataFrame:
    """Return per-order unit economics waterfall for Night and Day since launch."""
    df = con.execute(
        """
        WITH ord AS (
            SELECT
                period,
                COUNT(*) AS orders,
                AVG(gmv) AS aov,
                AVG(discount) AS avg_discount,
                AVG(0.22 * (gmv - discount)) AS goods_margin_canonical,
                AVG(0.22 * (net_gmv - discount)) AS goods_margin_refund_adj,
                AVG(delivery_fee) AS delivery_fee_per_order,
                AVG(net_revenue) AS net_rev_canonical,
                AVG(net_revenue_refund_adj) AS net_rev_refund_adj,
                AVG(rider_cost) AS rider_cost_per_order,
                AVG(packaging_cost) AS packaging_cost_per_order
            FROM vw_clean_orders
            WHERE since_launch = TRUE
            GROUP BY period
        ),
        fixed AS (
            SELECT 'Night' AS period, SUM(night_store_cost) AS total_store_cost
            FROM vw_store_night_spine
        )
        SELECT
            o.period,
            o.orders,
            o.aov,
            o.avg_discount,
            o.goods_margin_canonical,
            o.goods_margin_refund_adj,
            o.delivery_fee_per_order,
            o.net_rev_canonical,
            o.net_rev_refund_adj,
            o.rider_cost_per_order,
            o.packaging_cost_per_order,
            COALESCE(f.total_store_cost, 0.0) AS total_store_cost,
            COALESCE(f.total_store_cost, 0.0) / o.orders AS store_cost_per_order
        FROM ord o
        LEFT JOIN fixed f ON o.period = f.period
        ORDER BY o.period
        """
    ).df()

    if refund_adjusted:
        df["goods_margin_per_order"] = df["goods_margin_refund_adj"]
        df["net_revenue_per_order"] = df["net_rev_refund_adj"]
    else:
        df["goods_margin_per_order"] = df["goods_margin_canonical"]
        df["net_revenue_per_order"] = df["net_rev_canonical"]

    df["variable_cm_per_order"] = (
        df["net_revenue_per_order"] - df["rider_cost_per_order"] - df["packaging_cost_per_order"]
    )
    df["cm_per_order"] = df["variable_cm_per_order"] - df["store_cost_per_order"]
    df["total_cm"] = df["cm_per_order"] * df["orders"]
    return df[
        [
            "period",
            "orders",
            "aov",
            "avg_discount",
            "goods_margin_per_order",
            "delivery_fee_per_order",
            "net_revenue_per_order",
            "rider_cost_per_order",
            "packaging_cost_per_order",
            "variable_cm_per_order",
            "store_cost_per_order",
            "cm_per_order",
            "total_cm",
        ]
    ]


def get_city_night_summary(
    con: duckdb.DuckDBPyConnection,
    refund_adjusted: bool = False,
) -> pd.DataFrame:
    """Return city-level Night Owl P&L summary from the store-night spine."""
    rev_col = "total_net_revenue_refund_adj" if refund_adjusted else "total_net_revenue"
    df = con.execute(
        f"""
        SELECT
            city,
            COUNT(*) AS store_nights,
            SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
            SUM(night_orders) AS night_orders,
            SUM(night_orders) * 1.0 / COUNT(*) AS avg_orders_per_store_night,
            SUM(gross_gmv) / NULLIF(SUM(night_orders), 0) AS night_aov,
            SUM({rev_col}) / NULLIF(SUM(night_orders), 0) AS net_rev_per_order,
            SUM(total_rider_cost) / NULLIF(SUM(night_orders), 0) AS rider_cost_per_order,
            SUM(total_packaging_cost) / NULLIF(SUM(night_orders), 0) AS pkg_cost_per_order,
            SUM(night_store_cost) / NULLIF(SUM(night_orders), 0) AS store_cost_per_order,
            SUM({rev_col} - total_rider_cost - total_packaging_cost) AS total_variable_cm,
            SUM(night_store_cost) AS total_store_cost,
            SUM({rev_col} - total_rider_cost - total_packaging_cost - night_store_cost) AS total_cm,
            SUM({rev_col} - total_rider_cost - total_packaging_cost - night_store_cost)
                / NULLIF(SUM(night_orders), 0) AS cm_per_order
        FROM vw_store_night_spine
        GROUP BY city
        ORDER BY cm_per_order ASC
        """
    ).df()
    total_loss = float(df.loc[df["total_cm"] < 0, "total_cm"].sum())
    df["loss_share_pct"] = np.where(
        (df["total_cm"] < 0) & (total_loss < 0),
        100.0 * df["total_cm"] / total_loss,
        0.0,
    )
    return df


def get_store_night_utilization(
    con: duckdb.DuckDBPyConnection,
    refund_adjusted: bool = False,
) -> pd.DataFrame:
    """Return store-level post-launch night orders/night and CM across all 16 night hubs."""
    rev_col = "total_net_revenue_refund_adj" if refund_adjusted else "total_net_revenue"
    return con.execute(
        f"""
        SELECT
            city,
            store_id,
            SUM(night_orders) AS orders_8w,
            AVG(night_orders) AS orders_per_night,
            SUM({rev_col} - total_rider_cost - total_packaging_cost)
                / NULLIF(SUM(night_orders), 0) AS var_cm_per_order,
            SUM(night_store_cost) / NULLIF(SUM(night_orders), 0) AS store_cost_per_order,
            SUM({rev_col} - total_rider_cost - total_packaging_cost - night_store_cost)
                AS total_cm_8w,
            SUM({rev_col} - total_rider_cost - total_packaging_cost - night_store_cost)
                / NULLIF(SUM(night_orders), 0) AS cm_per_order
        FROM vw_store_night_spine
        GROUP BY city, store_id
        ORDER BY cm_per_order ASC, store_id ASC
        """
    ).df()


def get_hourly_night_breakdown(
    con: duckdb.DuckDBPyConnection,
    refund_adjusted: bool = False,
) -> pd.DataFrame:
    """Return post-launch Night Owl operational metrics by hour (00:00-03:59 IST)."""
    rev_col = "net_revenue_refund_adj" if refund_adjusted else "net_revenue"
    df = con.execute(
        f"""
        SELECT
            hour_ist,
            COUNT(*) AS night_orders,
            100.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS order_share_pct,
            AVG(gmv) AS aov,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END) AS refund_order_pct,
            100.0 * SUM(refund_amt) / SUM(gmv) AS refund_gmv_pct,
            AVG({rev_col} - rider_cost - packaging_cost) AS avg_variable_cm,
            SUM({rev_col} - rider_cost - packaging_cost) AS total_variable_cm
        FROM vw_clean_orders
        WHERE since_launch = TRUE AND is_night = TRUE
        GROUP BY hour_ist
        ORDER BY hour_ist
        """
    ).df()
    df["hour_label"] = df["hour_ist"].map(HOUR_LABELS)
    return df


def get_refund_ontime_diagnostic(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Compare refund rates by delivery timeliness for Night vs. Day since launch."""
    return con.execute(
        """
        SELECT
            period,
            is_on_time,
            COUNT(*) AS orders,
            100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END) AS refund_order_pct,
            100.0 * SUM(refund_amt) / SUM(gmv) AS refund_gmv_pct
        FROM vw_clean_orders
        WHERE since_launch = TRUE
        GROUP BY period, is_on_time
        ORDER BY period, is_on_time
        """
    ).df()


def compute_breakeven_orders_per_store_night(
    con: duckdb.DuckDBPyConnection,
    refund_adjusted: bool = False,
) -> float:
    """Compute orders/store-night needed to cover ₹2,300 store cost on Control pricing."""
    rev_col = "net_revenue_refund_adj" if refund_adjusted else "net_revenue"
    ctrl_var_cm = con.execute(
        f"""
        SELECT AVG({rev_col} - rider_cost - packaging_cost)
        FROM vw_clean_orders
        WHERE since_launch = TRUE
          AND is_night = TRUE
          AND experiment_group = 'control'
        """
    ).fetchone()[0]
    if not ctrl_var_cm or ctrl_var_cm <= 0:
        return 0.0
    return float(NIGHT_STORE_COST_INR / float(ctrl_var_cm))


def compute_experiment_rigor(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Compute SRM Chi-Square, Welch's t-test, 95% CI, and Pre/Post Daytime Halo."""
    df = con.execute(
        """
        SELECT
            e.customer_id,
            e.experiment_group,
            COALESCE(SUM(CASE WHEN o.since_launch = FALSE THEN 1 ELSE 0 END), 0) AS pre_orders,
            COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = FALSE THEN 1 ELSE 0 END), 0)
                AS post_day_orders,
            COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = TRUE THEN 1 ELSE 0 END), 0)
                AS post_night_orders,
            COALESCE(SUM(CASE WHEN o.since_launch = TRUE THEN o.variable_cm ELSE 0.0 END), 0.0)
                AS post_total_var_cm
        FROM raw_experiment_assignment e
        LEFT JOIN vw_clean_orders o ON e.customer_id = o.customer_id
        GROUP BY 1, 2
        """
    ).df()

    free = df[df["experiment_group"] == "free_delivery"]
    ctrl = df[df["experiment_group"] == "control"]

    n_free, n_ctrl = len(free), len(ctrl)
    expected = (n_free + n_ctrl) / 2.0
    srm_chi2, srm_p = stats.chisquare([n_free, n_ctrl], f_exp=[expected, expected])

    def _welch(col: str) -> dict[str, float]:
        a, b = free[col].to_numpy(dtype=float), ctrl[col].to_numpy(dtype=float)
        t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
        diff = float(a.mean() - b.mean())
        se = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
        ci_low, ci_high = diff - Z_SCORE_95 * se, diff + Z_SCORE_95 * se
        lift_pct = (diff / float(b.mean()) * 100.0) if b.mean() != 0 else 0.0
        return {
            "free_mean": float(a.mean()),
            "control_mean": float(b.mean()),
            "diff": diff,
            "lift_pct": lift_pct,
            "ci_95_low": ci_low,
            "ci_95_high": ci_high,
            "t_stat": float(t_stat),
            "p_value": float(p_val),
        }

    return {
        "n_free": n_free,
        "n_control": n_ctrl,
        "srm_chi2": float(srm_chi2),
        "srm_p_value": float(srm_p),
        "srm_balanced": bool(srm_p >= SRM_ALPHA_THRESHOLD),
        "night_orders": _welch("post_night_orders"),
        "pre_orders": _welch("pre_orders"),
        "post_day_orders": _welch("post_day_orders"),
        "post_total_var_cm": _welch("post_total_var_cm"),
    }


def _resolve_fee_array(base_df: pd.DataFrame, params: SimulatorParams) -> np.ndarray:
    """Compute simulated per-order delivery fee array under policy levers."""
    if params.preserve_actual_fees:
        return base_df["delivery_fee"].to_numpy(dtype=float)
    gmv = base_df["gmv"].to_numpy(dtype=float)
    if params.free_delivery_mov_inr is not None:
        return np.where(
            gmv >= params.free_delivery_mov_inr,
            0.0,
            params.night_delivery_fee_inr,
        )
    return np.full(len(base_df), params.night_delivery_fee_inr, dtype=float)


def simulate_night_pnl(
    night_orders_df: pd.DataFrame,
    params: SimulatorParams,
    use_control_steady_state: bool = True,
    city_control_shares: dict[str, float] | None = None,
    con: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, Any]:
    """Simulate 8-week, monthly, and annualized Night Owl P&L under executive policy levers."""
    stores_cfg = params.stores_per_city or {c: 4 for c in CANONICAL_CITIES}
    df = night_orders_df.copy()

    if params.close_after_2am:
        df = df[df["hour_ist"].isin([0, 1])].copy()

    if not params.preserve_actual_fees and use_control_steady_state and params.night_delivery_fee_inr > 0:
        base_df = df[df["experiment_group"] == "control"].copy()
        scaled_from_control = True
    else:
        base_df = df.copy()
        scaled_from_control = False

    shares: dict[str, float] = {}
    if scaled_from_control:
        if city_control_shares is not None:
            shares = city_control_shares
        elif con is not None:
            shares = get_city_control_shares(con)
        else:
            raise ValueError(
                "Exact city_control_shares or a DuckDB connection is required when "
                "scaling Control orders to full population."
            )

    gmv = base_df["gmv"].to_numpy(dtype=float)
    refund_amt = (
        base_df["refund_amt"].to_numpy(dtype=float)
        if (params.refund_adjusted and "refund_amt" in base_df.columns)
        else np.zeros(len(base_df), dtype=float)
    )
    discount = (
        np.zeros(len(base_df), dtype=float)
        if params.retire_night15_promo
        else base_df["discount"].to_numpy(dtype=float)
    )
    fee = _resolve_fee_array(base_df, params)

    net_rev = GROSS_MARGIN_RATE * ((gmv - refund_amt) - discount) + fee
    base_df["sim_var_cm"] = net_rev - base_df["rider_cost"].to_numpy(dtype=float) - PACKAGING_COST_INR

    city_rows = []
    for city in CANONICAL_CITIES:
        n_stores = int(stores_cfg.get(city, 4))
        sub = base_df[base_df["city"] == city]

        if n_stores == 0:
            city_rows.append(
                {
                    "city": city,
                    "active_stores": 0,
                    "sim_orders_8w": 0.0,
                    "orders_per_store_night": 0.0,
                    "sim_var_cm_8w": 0.0,
                    "sim_store_cost_8w": 0.0,
                    "sim_cm_8w": 0.0,
                    "annualized_cm": 0.0,
                    "sim_cm_per_order": 0.0,
                }
            )
            continue

        scale_factor = (1.0 / shares[city]) if scaled_from_control else 1.0
        demand_mult = 1.0 if n_stores >= 4 else (1.0 - params.consolidation_demand_drop_pct / 100.0)
        sim_orders = float(len(sub)) * scale_factor * demand_mult
        sim_var_cm = float(sub["sim_var_cm"].sum()) * scale_factor * demand_mult

        store_cost_mult = (
            1.0 - params.early_close_store_cost_savings_pct / 100.0
            if params.close_after_2am
            else 1.0
        )
        sim_store_cost = n_stores * POST_LAUNCH_DAYS * NIGHT_STORE_COST_INR * store_cost_mult
        sim_cm = sim_var_cm - sim_store_cost

        city_rows.append(
            {
                "city": city,
                "active_stores": n_stores,
                "sim_orders_8w": sim_orders,
                "orders_per_store_night": sim_orders / (n_stores * POST_LAUNCH_DAYS),
                "sim_var_cm_8w": sim_var_cm,
                "sim_store_cost_8w": sim_store_cost,
                "sim_cm_8w": sim_cm,
                "annualized_cm": sim_cm / POST_LAUNCH_DAYS * DAYS_PER_YEAR,
                "sim_cm_per_order": (sim_cm / sim_orders) if sim_orders > 0 else 0.0,
            }
        )

    city_df = pd.DataFrame(city_rows)
    total_cm_8w = float(city_df["sim_cm_8w"].sum())
    total_orders_8w = float(city_df["sim_orders_8w"].sum())

    return {
        "by_city": city_df,
        "total_orders_8w": total_orders_8w,
        "total_cm_8w": total_cm_8w,
        "monthly_cm": total_cm_8w / POST_LAUNCH_DAYS * DAYS_PER_MONTH_AVG,
        "annualized_cm": total_cm_8w / POST_LAUNCH_DAYS * DAYS_PER_YEAR,
        "cm_per_order": (total_cm_8w / total_orders_8w) if total_orders_8w > 0 else 0.0,
    }
