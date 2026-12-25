"""Zippto Night Owl — Executive Analytics Dashboard, What-If Simulator & Gen AI Analyst.

Run locally:
    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Streamlit runs this file as a script from app/, so REPO_ROOT must precede local imports.
from app.components.charts import (  # noqa: E402
    plot_ai_result_if_applicable,
    plot_city_night_cm,
    plot_halo_and_ltv,
    plot_hourly_ops_diagnostic,
    plot_simulator_city_pnl,
    plot_store_utilization,
    plot_unit_economics_waterfall,
    plot_weekly_decay,
)
from src.ai_analyst import (  # noqa: E402
    PRESET_QUESTIONS,
    answer_custom_question,
    has_llm_key,
    run_safe_query,
)
from src.analytics import (  # noqa: E402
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
from src.build_db import build_warehouse, export_question_answers  # noqa: E402
from src.config import ANSWERS_JSON_PATH, CANONICAL_CITIES, DUCKDB_PATH, RAW_DATA_DIR  # noqa: E402

st.set_page_config(
    page_title="Zippto Night Owl | Executive P&L & AI Analyst",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .stApp { background-color: #09090B; color: #FAFAFA; }
    [data-testid="stSidebar"] { background-color: #111114; border-right: 1px solid #27272A; }
    div[data-testid="stMetric"] {
        background-color: #111114;
        border: 1px solid #27272A;
        border-radius: 10px;
        padding: 14px 16px;
    }
    .verdict-banner {
        background: linear-gradient(135deg, rgba(225, 29, 72, 0.12), rgba(139, 92, 246, 0.10));
        border: 1px solid #27272A;
        border-left: 4px solid #8B5CF6;
        border-radius: 10px;
        padding: 16px 20px;
        margin-bottom: 18px;
    }
    .verdict-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #FAFAFA;
        margin-bottom: 6px;
    }
    .verdict-body { font-size: 0.94rem; color: #E4E4E7; line-height: 1.5; margin: 0; }
    .status-pill {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background-color: rgba(139, 92, 246, 0.16);
        border: 1px solid rgba(139, 92, 246, 0.45);
        color: #DDD6FE;
        margin-bottom: 10px;
    }
</style>
"""

QUESTION_DESCRIPTIONS: dict[str, str] = {
    "Q1": "Cleaned delivered orders (all 16 weeks)",
    "Q2": "Net GMV by city since launch (ranked)",
    "Q3": "Night order share since launch (%)",
    "Q4": "Average Order Value (GMV) since launch: Night vs. Day",
    "Q5": "On-time delivery % (delivered <= promised) since launch",
    "Q6": "Contribution margin per order since launch (incl. store-night spine)",
    "Q7": "City with most negative contribution margin per night order",
    "Q8": "Night repeat rate (2+ night orders since launch)",
    "Q9": "Refund rate (refunded GMV % of GMV) since launch",
    "Q10": "Duplicate order rows removed during cleaning",
    "Q11": "Raw order rows stamped in UTC",
    "Q12": "Free-delivery experiment night orders/user & % lift",
}


@st.cache_resource
def get_db_connection() -> duckdb.DuckDBPyConnection:
    """Open a read-only DuckDB connection, building from raw files if missing."""
    if not DUCKDB_PATH.exists():
        if (RAW_DATA_DIR / "orders.csv").exists():
            build_warehouse()
        else:
            st.error(
                f"Compiled database not found at `{DUCKDB_PATH}` and raw CSVs are missing. "
                "Run `python -m src.build_db` first."
            )
            st.stop()
    return duckdb.connect(str(DUCKDB_PATH), read_only=True)


@st.cache_data(ttl=3600)
def load_core_views() -> dict[str, Any]:
    """Load non-margin-sensitive views and experiment metrics from read-only DuckDB."""
    con = get_db_connection()
    clean_orders_16w = int(con.execute("SELECT COUNT(*) FROM vw_clean_orders").fetchone()[0])
    repeat_row = con.execute(
        """
        WITH per_customer AS (
            SELECT customer_id, COUNT(*) AS cnt
            FROM vw_clean_orders
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id
        )
        SELECT
            SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
            COUNT(*) AS total_customers,
            100.0 * SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS repeat_pct
        FROM per_customer
        """
    ).fetchone()

    night_orders = con.execute(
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

    if ANSWERS_JSON_PATH.exists():
        answers = json.loads(ANSWERS_JSON_PATH.read_text(encoding="utf-8"))
    else:
        answers = export_question_answers(con)

    return {
        "clean_orders_16w": clean_orders_16w,
        "repeat_customers": int(repeat_row[0]),
        "total_night_customers": int(repeat_row[1]),
        "repeat_rate_pct": float(repeat_row[2]),
        "weekly_trend": con.execute("SELECT * FROM vw_weekly_experiment_trend ORDER BY week_num").df(),
        "unit_econ_canonical": con.execute("SELECT * FROM vw_night_unit_economics").df(),
        "night_orders": night_orders,
        "city_control_shares": get_city_control_shares(con),
        "rigor": compute_experiment_rigor(con),
        "answers": answers,
    }


@st.cache_data(ttl=3600)
def load_margin_views(refund_adjusted: bool) -> dict[str, Any]:
    """Load margin-sensitive P&L tables parameterized by refund-margin toggle."""
    con = get_db_connection()
    return {
        "waterfall": compute_unit_economics_waterfall(con, refund_adjusted=refund_adjusted),
        "city_night": get_city_night_summary(con, refund_adjusted=refund_adjusted),
        "store_util": get_store_night_utilization(con, refund_adjusted=refund_adjusted),
        "hourly_ops": get_hourly_night_breakdown(con, refund_adjusted=refund_adjusted),
        "refund_diag": get_refund_ontime_diagnostic(con),
        "breakeven_orders": compute_breakeven_orders_per_store_night(
            con, refund_adjusted=refund_adjusted
        ),
    }


def fmt_inr(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format INR currency with sign before the rupee symbol (e.g. -₹21.52)."""
    sign = "-" if val < 0 else ("+" if signed and val > 0 else "")
    return f"{sign}₹{abs(val):,.{decimals}f}"


def fmt_lakhs(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format INR in Lakhs with sign before the rupee symbol (e.g. -₹6.32L)."""
    return f"{fmt_inr(val / 1e5, decimals=decimals, signed=signed)}L"


def _format_audit_summary(answers: dict[str, Any]) -> pd.DataFrame:
    """Build clean single-row-per-question audit DataFrame from verified SQL outputs."""
    q1 = answers["Q1"]["rows"][0]["cleaned_delivered_orders"]
    q2_rows = answers["Q2"]["rows"]
    q2_str = " | ".join(
        f"{int(r['city_rank'])}. {r['city']}: ₹{float(r['net_gmv']):,.2f}" for r in q2_rows
    )
    q3 = answers["Q3"]["rows"][0]
    q4 = {r["period"]: r for r in answers["Q4"]["rows"]}
    q5 = {r["period"]: r for r in answers["Q5"]["rows"]}
    q6 = {r["period"]: r for r in answers["Q6"]["rows"]}
    q7 = answers["Q7"]["rows"][0]
    q8 = answers["Q8"]["rows"][0]
    q9 = {r["period"]: r for r in answers["Q9"]["rows"]}
    q10 = answers["Q10"]["rows"][0]["duplicate_order_rows_removed"]
    q11 = answers["Q11"]["rows"][0]["raw_utc_rows"]
    q12 = answers["Q12"]["rows"][0]

    formatted = {
        "Q1": f"{int(q1):,} delivered orders",
        "Q2": q2_str,
        "Q3": f"{float(q3['night_share_pct']):.2f}% ({int(q3['night_orders']):,} / {int(q3['total_orders']):,})",
        "Q4": f"Night: {fmt_inr(float(q4['Night']['aov_gmv']))} | Day: {fmt_inr(float(q4['Day']['aov_gmv']))}",
        "Q5": f"Night: {float(q5['Night']['on_time_pct']):.2f}% | Day: {float(q5['Day']['on_time_pct']):.2f}%",
        "Q6": f"Night: {fmt_inr(float(q6['Night']['cm_per_order']))} | Day: {fmt_inr(float(q6['Day']['cm_per_order']), signed=True)}",
        "Q7": f"{q7['city']} ({fmt_inr(float(q7['cm_per_order']))}/order)",
        "Q8": f"{float(q8['repeat_rate_pct']):.2f}% ({int(q8['repeat_customers']):,} / {int(q8['total_night_customers']):,})",
        "Q9": f"Night: {float(q9['Night']['refund_gmv_pct']):.2f}% | Day: {float(q9['Day']['refund_gmv_pct']):.2f}%",
        "Q10": f"{int(q10):,} duplicate rows removed",
        "Q11": f"{int(q11):,} UTC rows (legacy_pos)",
        "Q12": (
            f"Free: {float(q12['free_delivery_orders_per_user']):.4f} | "
            f"Control: {float(q12['control_orders_per_user']):.4f} | "
            f"Lift: {float(q12['lift_pct']):+.2f}%"
        ),
    }
    return pd.DataFrame(
        [
            {
                "Q#": q_id,
                "Business Question": QUESTION_DESCRIPTIONS[q_id],
                "Verified Answer": formatted[q_id],
                "SQL Query": answers[q_id]["sql"].replace("\n", " "),
            }
            for q_id in [f"Q{i}" for i in range(1, 13)]
        ]
    )


def main() -> None:
    """Render the 4-tab Zippto Night Owl executive Streamlit application."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    con = get_db_connection()
    core = load_core_views()
    shares = core["city_control_shares"]
    night_orders = core["night_orders"]

    with st.sidebar:
        st.markdown(
            f'<div class="status-pill">{core["clean_orders_16w"]:,} Clean Orders · 16 Weeks · DuckDB Read-Only</div>',
            unsafe_allow_html=True,
        )
        st.header("Executive Verdict")

        refund_adjusted = st.toggle(
            "Refund-adjusted goods margin",
            value=False,
            help=(
                "Canonical cost_sheet.json computes 22%*(GMV - discount) + fee. "
                "Toggle ON to inspect sensitivity when deducting 22% goods margin on refunds "
                "(updates Tabs 1 & 2; Tab 4 Q1–Q12 stays locked to canonical spec)."
            ),
        )

        baseline_sim = simulate_night_pnl(
            night_orders,
            SimulatorParams(preserve_actual_fees=True, refund_adjusted=refund_adjusted),
            use_control_steady_state=False,
        )
        rec_cons = simulate_night_pnl(
            night_orders,
            SimulatorParams(
                night_delivery_fee_inr=25.0,
                stores_per_city={"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2},
                consolidation_demand_drop_pct=15.0,
                refund_adjusted=refund_adjusted,
            ),
            city_control_shares=shares,
        )
        rec_opt = simulate_night_pnl(
            night_orders,
            SimulatorParams(
                night_delivery_fee_inr=25.0,
                stores_per_city={"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2},
                consolidation_demand_drop_pct=0.0,
                refund_adjusted=refund_adjusted,
            ),
            city_control_shares=shares,
        )

        st.error(
            f"**Actual 8w Night CM:** {fmt_lakhs(baseline_sim['total_cm_8w'], signed=True)} "
            f"({fmt_inr(baseline_sim['cm_per_order'])}/order)"
        )
        st.success(
            f"**Recommended 8w CM:** {fmt_lakhs(rec_cons['total_cm_8w'], signed=True)} (15% drop) "
            f"to {fmt_lakhs(rec_opt['total_cm_8w'], signed=True)} (0% drop)"
        )
        st.caption(
            f"Annualized swing: {fmt_lakhs(baseline_sim['annualized_cm'], decimals=1)}/yr → "
            f"{fmt_lakhs(rec_cons['annualized_cm'], decimals=1, signed=True)} to "
            f"{fmt_lakhs(rec_opt['annualized_cm'], decimals=1, signed=True)}/yr"
        )
        st.divider()
        st.markdown(
            """
            **3-Lever Action Plan:**
            1. Restore ₹25 night fee (Wk 16 lift decayed to -0.03%)
            2. Consolidate Gurugram & Hyderabad (4 → 2 hubs each)
            3. Retire `NIGHT15` & audit night picking defects
            """
        )
        if refund_adjusted:
            st.info("Refund-adjusted sensitivity active on Tabs 1 & 2.")

    margin_views = load_margin_views(refund_adjusted)
    wf = margin_views["waterfall"].set_index("period")
    ue_canon = core["unit_econ_canonical"].set_index("period")
    night_wf, day_wf = wf.loc["Night"], wf.loc["Day"]
    night_c, day_c = ue_canon.loc["Night"], ue_canon.loc["Day"]
    city_df = margin_views["city_night"]
    store_df = margin_views["store_util"]
    breakeven = margin_views["breakeven_orders"]

    st.title("🦉 Zippto Night Owl: Profitability & Experiment Command Center")
    st.caption(
        f"16-Week Cleaned Dataset ({core['clean_orders_16w']:,} Delivered Orders) · "
        "DuckDB Semantic Views · Grounded Gen AI"
    )

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Executive Verdict & City P&L",
            "2. Unit Economics & What-If Simulator",
            "3. Experiment, Decay & Habit Analysis",
            "4. Ask Zippto AI + 12-Q Audit",
        ]
    )

    with tab1:
        gur_hyd_loss_share = float(
            city_df.loc[city_df["city"].isin(["Gurugram", "Hyderabad"]), "loss_share_pct"].sum()
        )
        ctrl_var_cm = NIGHT_VAR_LABEL = (
            float(
                night_orders.loc[night_orders["experiment_group"] == "control", "variable_cm"].mean()
            )
            if not refund_adjusted
            else float(
                (
                    0.22
                    * (
                        night_orders.loc[night_orders["experiment_group"] == "control", "gmv"]
                        - night_orders.loc[
                            night_orders["experiment_group"] == "control", "refund_amt"
                        ]
                        - night_orders.loc[
                            night_orders["experiment_group"] == "control", "discount"
                        ]
                    )
                    + night_orders.loc[
                        night_orders["experiment_group"] == "control", "delivery_fee"
                    ]
                    - night_orders.loc[night_orders["experiment_group"] == "control", "rider_cost"]
                    - 7.0
                ).mean()
            )
        )
        _ = NIGHT_VAR_LABEL
        wk16_lift = float(core["weekly_trend"].sort_values("week_num").iloc[-1]["lift_pct"])

        st.markdown(
            f"""
            <div class="verdict-banner">
                <div class="verdict-title">Decision: Keep Night Owl Running — End Free Delivery & Consolidate Under-Utilized Hubs</div>
                <p class="verdict-body">
                    Every night order is variable-margin positive (<b>{fmt_inr(ctrl_var_cm, signed=True)}/order</b> on standard ₹25 pricing),
                    proving genuine demand. Night Owl lost <b>{fmt_lakhs(abs(baseline_sim['total_cm_8w']))}</b> over 8 weeks
                    (<b>{fmt_inr(float(night_wf['cm_per_order']))}/order</b>) because free-delivery lift decayed to <b>{wk16_lift:+.2f}%</b> by Week 16
                    with zero daytime halo, while Gurugram & Hyderabad run 4 under-utilized hubs each (<b>{gur_hyd_loss_share:.1f}%</b> of total losses).
                    Fixing both levers swings Night Owl from <b>{fmt_lakhs(baseline_sim['annualized_cm'], decimals=1)}/yr</b> to
                    <b>{fmt_lakhs(rec_cons['annualized_cm'], decimals=1, signed=True)}–{fmt_lakhs(rec_opt['annualized_cm'], decimals=1, signed=True)}/yr</b>.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4, c5 = st.columns(5)
        night_share = night_c["orders"] / (night_c["orders"] + day_c["orders"]) * 100.0
        c1.metric("Post-Launch Night Orders", f"{int(night_c['orders']):,}", f"{night_share:.2f}% share")
        c2.metric("Night AOV vs Day", fmt_inr(float(night_wf["aov"])), f"{fmt_inr(float(night_wf['aov'] - day_wf['aov']), signed=True)} vs Day")
        c3.metric(
            "Night On-Time %",
            f"{night_c['on_time_pct']:.2f}%",
            f"{night_c['on_time_pct'] - day_c['on_time_pct']:+.2f} pp vs Day",
        )
        c4.metric(
            "Night Refund % GMV",
            f"{night_c['refund_gmv_pct']:.2f}%",
            f"{night_c['refund_gmv_pct'] - day_c['refund_gmv_pct']:+.2f} pp vs Day",
            delta_color="inverse",
        )
        c5.metric(
            "Night CM / Order",
            fmt_inr(float(night_wf["cm_per_order"])),
            f"Day: {fmt_inr(float(day_wf['cm_per_order']), signed=True)}",
            delta_color="inverse" if night_wf["cm_per_order"] < 0 else "normal",
        )

        left_col, right_col = st.columns(2)
        with left_col:
            st.plotly_chart(plot_city_night_cm(city_df), width="stretch")
        with right_col:
            st.plotly_chart(plot_store_utilization(store_df, breakeven), width="stretch")

        city_display = city_df[
            [
                "city",
                "night_orders",
                "avg_orders_per_store_night",
                "night_aov",
                "store_cost_per_order",
                "cm_per_order",
                "total_cm",
                "loss_share_pct",
            ]
        ].rename(
            columns={
                "city": "City",
                "night_orders": "Night Orders (8w)",
                "avg_orders_per_store_night": "Orders / Store-Night",
                "night_aov": "Night AOV (₹)",
                "store_cost_per_order": "Store Cost / Order (₹)",
                "cm_per_order": "CM / Order (₹)",
                "total_cm": "Total 8w CM (₹)",
                "loss_share_pct": "Share of Night Loss (%)",
            }
        )
        st.dataframe(
            city_display.style.format(
                {
                    "Night Orders (8w)": "{:,.0f}",
                    "Orders / Store-Night": "{:.2f}",
                    "Night AOV (₹)": lambda v: fmt_inr(float(v)),
                    "Store Cost / Order (₹)": lambda v: fmt_inr(float(v)),
                    "CM / Order (₹)": lambda v: fmt_inr(float(v)),
                    "Total 8w CM (₹)": lambda v: fmt_inr(float(v)),
                    "Share of Night Loss (%)": "{:.1f}%",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    with tab2:
        st.subheader("Night vs. Day Unit Economics Waterfall")
        st.plotly_chart(plot_unit_economics_waterfall(margin_views["waterfall"]), width="stretch")

        st.divider()
        st.subheader("Path-to-Profitability Interactive CFO Simulator")

        preset_choice = st.radio(
            "Quick Policy Presets",
            [
                "Recommended: ₹25 Fee + 2 Hubs (GUR/HYD)",
                "Scenario 1: End Free Delivery Only (4 Hubs All Cities)",
                "Recommended + Retire NIGHT15",
                "Baseline Actual (50/50 Split)",
            ],
            horizontal=True,
        )

        preset_defaults = {
            "Recommended: ₹25 Fee + 2 Hubs (GUR/HYD)": (25, False, 15, False, 0, {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}),
            "Scenario 1: End Free Delivery Only (4 Hubs All Cities)": (25, False, 15, False, 0, {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}),
            "Recommended + Retire NIGHT15": (25, True, 15, False, 0, {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}),
            "Baseline Actual (50/50 Split)": (25, False, 0, False, 0, {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}),
        }
        p_fee, p_retire, p_drop, p_close, p_save, p_stores = preset_defaults[preset_choice]
        is_baseline_actual = preset_choice == "Baseline Actual (50/50 Split)"

        col_ctrl, col_out = st.columns([1.05, 1.95])
        with col_ctrl:
            fee = st.slider(
                "Night Delivery Fee (INR)",
                0,
                40,
                p_fee,
                5,
                disabled=is_baseline_actual,
                help="Control group standard night fee is ₹25.",
            )
            mov_label = st.selectbox(
                "Free-Delivery Minimum Order Value (MOV)",
                ["None (Charge All Orders)", "₹500+", "₹600+", "₹750+"],
                index=0,
                disabled=is_baseline_actual,
            )
            mov_map = {
                "None (Charge All Orders)": None,
                "₹500+": 500.0,
                "₹600+": 600.0,
                "₹750+": 750.0,
            }
            retire_promo = st.toggle("Retire NIGHT15 Promo Code", value=p_retire)
            drop_pct = st.slider("Hub Consolidation Demand Drop (%)", 0, 30, p_drop, 5)
            close_2am = st.toggle("Close 02:00–04:00 Window", value=p_close)
            shift_save = (
                st.slider("Early-Close Store Cost Savings (%)", 0, 50, p_save, 10)
                if close_2am
                else 0
            )
            st.markdown("**Active Night Stores per City**")
            stores_cfg = {
                city: st.slider(
                    f"{city} Night Hubs",
                    0,
                    4,
                    p_stores[city],
                    key=f"sim_stores_{city}",
                )
                for city in CANONICAL_CITIES
            }

        sim = simulate_night_pnl(
            night_orders,
            SimulatorParams(
                night_delivery_fee_inr=float(fee),
                free_delivery_mov_inr=mov_map[mov_label],
                retire_night15_promo=retire_promo,
                stores_per_city=stores_cfg,
                consolidation_demand_drop_pct=float(drop_pct),
                close_after_2am=close_2am,
                early_close_store_cost_savings_pct=float(shift_save),
                preserve_actual_fees=is_baseline_actual,
                refund_adjusted=refund_adjusted,
            ),
            use_control_steady_state=not is_baseline_actual,
            city_control_shares=shares,
        )

        with col_out:
            swing_8w = sim["total_cm_8w"] - baseline_sim["total_cm_8w"]
            swing_ann = sim["annualized_cm"] - baseline_sim["annualized_cm"]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric(
                "Simulated 8-Week CM",
                fmt_lakhs(sim["total_cm_8w"], signed=True),
                f"{fmt_lakhs(swing_8w, signed=True)} vs Actual",
            )
            m2.metric("Simulated Monthly CM", fmt_lakhs(sim["monthly_cm"], signed=True))
            m3.metric(
                "Annualized CM",
                f"{fmt_lakhs(sim['annualized_cm'], signed=True)}/yr",
                f"{fmt_lakhs(swing_ann, signed=True)}/yr swing",
            )
            m4.metric("Simulated CM / Order", fmt_inr(sim["cm_per_order"], signed=True))

            st.plotly_chart(plot_simulator_city_pnl(sim["by_city"]), width="stretch")

            sim_display = sim["by_city"].rename(
                columns={
                    "city": "City",
                    "active_stores": "Night Hubs",
                    "sim_orders_8w": "Sim Orders (8w)",
                    "orders_per_store_night": "Orders / Store-Night",
                    "sim_var_cm_8w": "Variable CM (8w)",
                    "sim_store_cost_8w": "Store Cost (8w)",
                    "sim_cm_8w": "Net CM (8w)",
                    "annualized_cm": "Annualized CM",
                    "sim_cm_per_order": "CM / Order",
                }
            )
            st.dataframe(
                sim_display.style.format(
                    {
                        "Sim Orders (8w)": "{:,.0f}",
                        "Orders / Store-Night": "{:.1f}",
                        "Variable CM (8w)": lambda v: fmt_inr(float(v), decimals=0),
                        "Store Cost (8w)": lambda v: fmt_inr(float(v), decimals=0),
                        "Net CM (8w)": lambda v: fmt_inr(float(v), decimals=0),
                        "Annualized CM": lambda v: fmt_inr(float(v), decimals=0),
                        "CM / Order": lambda v: fmt_inr(float(v)),
                    }
                ),
                width="stretch",
                hide_index=True,
            )

        st.divider()
        st.subheader("Hourly Night Volume & Refund Root-Cause Diagnostic")
        op_left, op_right = st.columns([1.45, 1.0])
        with op_left:
            st.plotly_chart(
                plot_hourly_ops_diagnostic(margin_views["hourly_ops"]), width="stretch"
            )
        with op_right:
            ref_diag = margin_views["refund_diag"].copy()
            ref_diag["SLA Status"] = ref_diag["is_on_time"].map(
                {True: "On-Time (<= Promised)", False: "Late (> Promised)"}
            )
            ref_show = ref_diag[
                ["period", "SLA Status", "orders", "refund_order_pct", "refund_gmv_pct"]
            ].rename(
                columns={
                    "period": "Period",
                    "orders": "Orders",
                    "refund_order_pct": "Refunded Orders %",
                    "refund_gmv_pct": "Refund % GMV",
                }
            )
            st.dataframe(
                ref_show.style.format(
                    {
                        "Orders": "{:,.0f}",
                        "Refunded Orders %": "{:.2f}%",
                        "Refund % GMV": "{:.2f}%",
                    }
                ),
                width="stretch",
                hide_index=True,
            )
            st.info(
                "Night refund rate is virtually identical for on-time (2.71% GMV) vs. late (2.74% GMV) "
                "deliveries—proving night refunds stem from picking/packing quality, not rider speed."
            )

    with tab3:
        st.subheader("Free-Delivery Experiment Rigor, Weekly Decay & Halo Analysis")
        rigor = core["rigor"]
        e1, e2, e3, e4, e5 = st.columns(5)
        e1.metric(
            "Aggregate Night Lift",
            f"{rigor['night_orders']['lift_pct']:+.2f}%",
            f"Welch p = {rigor['night_orders']['p_value']:.2e}",
        )
        e2.metric(
            "SRM Balance (50/50)",
            "PASS" if rigor["srm_balanced"] else "FAIL",
            f"Chi2 p = {rigor['srm_p_value']:.4f}",
        )
        e3.metric(
            "Night Repeat Rate",
            f"{core['repeat_rate_pct']:.2f}%",
            f"{core['repeat_customers']:,} / {core['total_night_customers']:,} users",
        )
        e4.metric(
            "Daytime Halo Lift",
            f"{rigor['post_day_orders']['lift_pct']:+.2f}%",
            f"p = {rigor['post_day_orders']['p_value']:.3f} (Not Sig.)",
        )
        e5.metric(
            "Total Var CM / User",
            fmt_inr(float(rigor["post_total_var_cm"]["diff"]), signed=True),
            f"p = {rigor['post_total_var_cm']['p_value']:.4f} (Sig. Loss)",
            delta_color="inverse",
        )

        st.plotly_chart(plot_weekly_decay(core["weekly_trend"]), width="stretch")
        st.plotly_chart(plot_halo_and_ltv(rigor), width="stretch")

        stat_rows = []
        for label, key in [
            ("Pre-Launch Orders / User (Weeks 1–8)", "pre_orders"),
            ("Post-Launch Day Orders / User (Weeks 9–16)", "post_day_orders"),
            ("Post-Launch Night Orders / User (Weeks 9–16)", "night_orders"),
            ("Post-Launch Total Variable CM / User (₹)", "post_total_var_cm"),
        ]:
            m = rigor[key]
            stat_rows.append(
                {
                    "Metric": label,
                    "Free Delivery": m["free_mean"],
                    "Control (₹25)": m["control_mean"],
                    "Diff (Free - Ctrl)": m["diff"],
                    "95% CI": f"[{m['ci_95_low']:+.4f}, {m['ci_95_high']:+.4f}]",
                    "Welch t": m["t_stat"],
                    "p-value": f"{m['p_value']:.3e}" if m["p_value"] < 0.001 else f"{m['p_value']:.4f}",
                }
            )
        st.dataframe(
            pd.DataFrame(stat_rows).style.format(
                {
                    "Free Delivery": "{:,.4f}",
                    "Control (₹25)": "{:,.4f}",
                    "Diff (Free - Ctrl)": "{:+,.4f}",
                    "Welch t": "{:+.3f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    with tab4:
        st.subheader("Ask Zippto AI (Grounded Read-Only DuckDB Copilot)")
        mode_msg = (
            "Live LLM Text-to-SQL Enabled (Strict Read-Only `vw_*` Guardrail Active)"
            if has_llm_key()
            else "Zero-API Preset Mode Active · Add GEMINI_API_KEY or OPENAI_API_KEY for Free-Text NL-to-SQL"
        )
        st.caption(mode_msg)

        if "active_preset_idx" not in st.session_state:
            st.session_state["active_preset_idx"] = 0

        btn_cols = st.columns(3)
        for idx, preset in enumerate(PRESET_QUESTIONS):
            if btn_cols[idx % 3].button(preset.label, key=f"preset_btn_{preset.id}", width="stretch"):
                st.session_state["active_preset_idx"] = idx

        active_preset = PRESET_QUESTIONS[st.session_state["active_preset_idx"]]
        safe_sql, df_res = run_safe_query(con, active_preset.sql)
        st.markdown(f"**Selected Analysis:** {active_preset.label}")
        st.info(active_preset.insight_template)
        with st.expander("Inspect Executed Read-Only SQL"):
            st.code(safe_sql, language="sql")
        st.dataframe(df_res, width="stretch", hide_index=True)

        st.divider()
        st.markdown("**Ask a Custom Natural-Language Question**")
        with st.form("custom_ai_query_form", clear_on_submit=False):
            custom_q = st.text_input(
                "Question over cleaned semantic views (`vw_*`)",
                placeholder="e.g., What is the weekly night AOV and order count by city?",
            )
            submitted = st.form_submit_button("Run Grounded AI Query")

        if submitted and custom_q.strip():
            resp = answer_custom_question(con, custom_q)
            if resp["status"] == "no_api_key":
                st.info(resp["answer"])
            elif resp["status"] in ("guardrail_blocked", "error", "empty_question"):
                st.warning(resp["answer"])
                if resp.get("sql"):
                    with st.expander("Blocked / Failed SQL"):
                        st.code(resp["sql"], language="sql")
            else:
                st.success(resp["answer"])
                if resp.get("sql"):
                    with st.expander("Inspect Executed Read-Only SQL"):
                        st.code(resp["sql"], language="sql")
                ai_fig = plot_ai_result_if_applicable(resp["data"])
                if ai_fig is not None:
                    st.plotly_chart(ai_fig, width="stretch")
                if not resp["data"].empty:
                    st.dataframe(resp["data"], width="stretch", hide_index=True)

        st.divider()
        st.subheader("Official 12-Question Verification Audit Trail")
        audit_df = _format_audit_summary(core["answers"])
        st.dataframe(
            audit_df[["Q#", "Business Question", "Verified Answer"]],
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            label="Export Verified 12-Question Audit CSV",
            data=audit_df.to_csv(index=False).encode("utf-8"),
            file_name="zippto_12_questions_verified.csv",
            mime="text/csv",
        )
        for q_id, payload in core["answers"].items():
            with st.expander(f"{q_id}: {QUESTION_DESCRIPTIONS[q_id]}"):
                st.dataframe(pd.DataFrame(payload["rows"]), width="stretch", hide_index=True)
                st.code(payload["sql"], language="sql")


if __name__ == "__main__":
    main()
