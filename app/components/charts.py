"""Reusable dark-theme Plotly charts for the Zippto Night Owl Executive Dashboard."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BG_TRANSPARENT = "rgba(0,0,0,0)"
GRID_COLOR = "rgba(255,255,255,0.08)"
TEXT_COLOR = "#FAFAFA"
MUTED_COLOR = "#A1A1AA"
CRIMSON = "#E11D48"
EMERALD = "#10B981"
VIOLET = "#8B5CF6"
SKY = "#38BDF8"
ZINC = "#71717A"


def _fmt_inr(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format INR currency cleanly with sign preceding the rupee symbol."""
    sign = "-" if val < 0 else ("+" if signed and val > 0 else "")
    return f"{sign}₹{abs(val):,.{decimals}f}"


def _fmt_lakhs(val: float, signed: bool = False) -> str:
    """Format INR in Lakhs cleanly with sign preceding the rupee symbol."""
    return f"{_fmt_inr(val / 1e5, decimals=2, signed=signed)}L"


def _apply_exec_layout(fig: go.Figure, title: str, height: int = 400) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=TEXT_COLOR)),
        paper_bgcolor=BG_TRANSPARENT,
        plot_bgcolor=BG_TRANSPARENT,
        font=dict(color=TEXT_COLOR, family="Inter, sans-serif", size=12),
        height=height,
        margin=dict(l=24, r=24, t=56, b=32),
        xaxis=dict(gridcolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
        yaxis=dict(gridcolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def plot_city_night_cm(city_df: pd.DataFrame) -> go.Figure:
    """Horizontal bar chart of Night Contribution Margin per Order by city."""
    df = city_df.sort_values("cm_per_order", ascending=True)
    colors = [CRIMSON if v < 0 else EMERALD for v in df["cm_per_order"]]
    fig = go.Figure(
        go.Bar(
            x=df["cm_per_order"],
            y=df["city"],
            orientation="h",
            marker_color=colors,
            text=[
                f"{_fmt_inr(cm)}/ord  ({_fmt_lakhs(tot, signed=True)})"
                for cm, tot in zip(df["cm_per_order"], df["total_cm"], strict=True)
            ],
            textposition="auto",
            insidetextfont=dict(color=TEXT_COLOR),
        )
    )
    fig.add_vline(x=0, line_dash="dash", line_color=MUTED_COLOR)
    fig = _apply_exec_layout(fig, "Night CM per Order & 8-Week Total P&L by City (INR)")
    fig.update_xaxes(title_text="Contribution Margin per Night Order (₹)")
    return fig


def plot_store_utilization(store_df: pd.DataFrame, breakeven_orders: float) -> go.Figure:
    """Bar chart of all 16 night-enabled stores vs. Control break-even volume."""
    df = store_df.sort_values("orders_per_night", ascending=True)
    colors = [EMERALD if cm >= 0 else CRIMSON for cm in df["cm_per_order"]]
    labels = [f"{sid} ({city[:3].upper()})" for sid, city in zip(df["store_id"], df["city"], strict=True)]
    fig = go.Figure(
        go.Bar(
            x=df["orders_per_night"],
            y=labels,
            orientation="h",
            marker_color=colors,
            text=[
                f"{opn:.1f}/night ({_fmt_inr(cm, signed=True)})"
                for opn, cm in zip(df["orders_per_night"], df["cm_per_order"], strict=True)
            ],
            textposition="outside",
        )
    )
    fig.add_vline(
        x=breakeven_orders,
        line_dash="dash",
        line_color=VIOLET,
        line_width=2,
        annotation_text=f"Control Break-Even: {breakeven_orders:.1f}/night",
        annotation_position="top right",
        annotation_font=dict(color=VIOLET, size=12),
    )
    fig = _apply_exec_layout(fig, "Dark-Store Night Utilization vs. Break-Even Threshold", height=440)
    max_x = max(float(df["orders_per_night"].max()), breakeven_orders) * 1.3
    fig.update_xaxes(title_text="Avg Night Orders / Store-Night", range=[0, max_x])
    return fig


def plot_unit_economics_waterfall(waterfall_df: pd.DataFrame) -> go.Figure:
    """Side-by-side per-order unit economics waterfall for Night vs. Day."""
    wf = waterfall_df.set_index("period")
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Night Owl (00:00–03:59 IST)", "Daytime (06:00–23:59 IST)"),
        horizontal_spacing=0.10,
    )
    steps = [
        "Goods Margin (22%)",
        "Delivery Fee",
        "Rider Cost",
        "Packaging",
        "Store Overhead",
        "CM / Order",
    ]
    for col_idx, period in enumerate(["Night", "Day"], start=1):
        row = wf.loc[period]
        vals = [
            float(row["goods_margin_per_order"]),
            float(row["delivery_fee_per_order"]),
            -float(row["rider_cost_per_order"]),
            -float(row["packaging_cost_per_order"]),
            -float(row["store_cost_per_order"]),
            float(row["cm_per_order"]),
        ]
        measures = ["relative", "relative", "relative", "relative", "relative", "total"]
        fig.add_trace(
            go.Waterfall(
                name=period,
                orientation="v",
                measure=measures,
                x=steps,
                y=vals,
                text=[
                    _fmt_inr(v, signed=(i < 5))
                    for i, v in enumerate(vals)
                ],
                textposition="outside",
                increasing=dict(marker=dict(color=EMERALD)),
                decreasing=dict(marker=dict(color=CRIMSON)),
                totals=dict(marker=dict(color=CRIMSON if row["cm_per_order"] < 0 else SKY)),
                connector=dict(line=dict(color="rgba(255,255,255,0.22)", width=1)),
                showlegend=False,
            ),
            row=1,
            col=col_idx,
        )
    fig = _apply_exec_layout(fig, "Per-Order Unit Economics Bridge: Night vs. Day (INR)", height=430)
    fig.update_yaxes(title_text="₹ per Delivered Order", range=[-45, 165], gridcolor=GRID_COLOR)
    fig.update_xaxes(gridcolor=GRID_COLOR)
    return fig


def plot_hourly_ops_diagnostic(hourly_df: pd.DataFrame) -> go.Figure:
    """Hourly Night Owl volume alongside on-time % and refund % GMV."""
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=hourly_df["hour_label"],
            y=hourly_df["night_orders"],
            name="Night Orders",
            marker_color=VIOLET,
            opacity=0.85,
            text=[
                f"{int(n):,}<br>({s:.1f}%)"
                for n, s in zip(hourly_df["night_orders"], hourly_df["order_share_pct"], strict=True)
            ],
            textposition="outside",
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=hourly_df["hour_label"],
            y=hourly_df["on_time_pct"],
            name="On-Time %",
            mode="lines+markers",
            line=dict(color=EMERALD, width=3),
            marker=dict(size=8),
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=hourly_df["hour_label"],
            y=hourly_df["refund_gmv_pct"],
            name="Refund % GMV",
            mode="lines+markers",
            line=dict(color=CRIMSON, width=3, dash="dot"),
            marker=dict(size=8),
        ),
        secondary_y=True,
    )
    fig = _apply_exec_layout(fig, "Hourly Night Volume, On-Time SLA & Refund Rate (00:00–03:59 IST)")
    fig.update_yaxes(title_text="Night Orders (8 Weeks)", secondary_y=False, range=[0, 15500])
    fig.update_yaxes(title_text="Rate (%)", secondary_y=True, range=[0, 100], showgrid=False)
    return fig


def plot_simulator_city_pnl(city_df: pd.DataFrame) -> go.Figure:
    """Bar chart of simulated 8-week Contribution Margin by city."""
    colors = [EMERALD if v >= 0 else CRIMSON for v in city_df["sim_cm_8w"]]
    fig = go.Figure(
        go.Bar(
            x=city_df["city"],
            y=city_df["sim_cm_8w"],
            marker_color=colors,
            text=[
                f"{_fmt_lakhs(v, signed=True)}<br>({opn:.1f}/store-night)"
                for v, opn in zip(city_df["sim_cm_8w"], city_df["orders_per_store_night"], strict=True)
            ],
            textposition="auto",
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color=MUTED_COLOR)
    fig = _apply_exec_layout(fig, "Simulated 8-Week Night Contribution Margin by City", height=360)
    fig.update_yaxes(title_text="8-Week Contribution Margin (₹)")
    return fig


def plot_weekly_decay(weekly_df: pd.DataFrame) -> go.Figure:
    """Dual-axis chart showing Week 9-16 order rates and Free-Delivery lift decay."""
    weeks = [f"Wk {int(w)}" for w in weekly_df["week_num"]]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=weeks,
            y=weekly_df["lift_pct"],
            name="Free-Delivery Lift %",
            marker_color=[CRIMSON if v < 5 else "rgba(225, 29, 72, 0.45)" for v in weekly_df["lift_pct"]],
            text=[
                f"{v:+.2f}%" if abs(v) < 1 else f"{v:+.1f}%"
                for v in weekly_df["lift_pct"]
            ],
            textposition="outside",
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=weeks,
            y=weekly_df["free_orders_per_user"],
            name="Free Delivery (Orders/User)",
            mode="lines+markers",
            line=dict(color=VIOLET, width=3),
            marker=dict(size=8),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=weeks,
            y=weekly_df["control_orders_per_user"],
            name="Control ₹25 Fee (Orders/User)",
            mode="lines+markers",
            line=dict(color=SKY, width=3),
            marker=dict(size=8),
        ),
        secondary_y=False,
    )
    fig.add_hline(y=0, line_dash="dash", line_color=MUTED_COLOR, secondary_y=True)
    fig = _apply_exec_layout(fig, "The Smoking Gun: Free-Delivery Lift Decay (Weeks 9–16)", height=420)
    fig.update_yaxes(title_text="Night Orders / Assigned User", secondary_y=False, range=[0.05, 0.13])
    fig.update_yaxes(title_text="Weekly Lift (%)", secondary_y=True, range=[-8, 46], showgrid=False)
    return fig


def plot_halo_and_ltv(rigor: dict[str, Any]) -> go.Figure:
    """Two-panel chart comparing Pre/Post order frequency and Total Variable CM/User."""
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            "Order Frequency Balance & Daytime Halo",
            "Total Post-Launch Variable CM / User (₹)",
        ),
        horizontal_spacing=0.12,
    )
    metrics = ["Pre-Launch Total", "Post-Launch Day", "Post-Launch Night"]
    keys = ["pre_orders", "post_day_orders", "night_orders"]
    free_vals = [rigor[k]["free_mean"] for k in keys]
    ctrl_vals = [rigor[k]["control_mean"] for k in keys]

    fig.add_trace(
        go.Bar(
            x=metrics,
            y=free_vals,
            name="Free Delivery",
            marker_color=VIOLET,
            text=[f"{v:.2f}" for v in free_vals],
            textposition="outside",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            x=metrics,
            y=ctrl_vals,
            name="Control (₹25)",
            marker_color=SKY,
            text=[f"{v:.2f}" for v in ctrl_vals],
            textposition="outside",
        ),
        row=1,
        col=1,
    )

    cm_free = rigor["post_total_var_cm"]["free_mean"]
    cm_ctrl = rigor["post_total_var_cm"]["control_mean"]
    fig.add_trace(
        go.Bar(
            x=["Free Delivery", "Control (₹25)"],
            y=[cm_free, cm_ctrl],
            marker_color=[CRIMSON, EMERALD],
            text=[_fmt_inr(cm_free), _fmt_inr(cm_ctrl)],
            textposition="outside",
            showlegend=False,
        ),
        row=1,
        col=2,
    )
    fig = _apply_exec_layout(fig, "Zero Daytime Halo & Net Value Destruction (-₹7.47/User, p=0.020)", height=390)
    fig.update_yaxes(title_text="Orders / Assigned User", row=1, col=1, range=[0, 4.1], gridcolor=GRID_COLOR)
    fig.update_yaxes(title_text="8-Week Variable CM / User (₹)", row=1, col=2, range=[320, 390], gridcolor=GRID_COLOR)
    return fig


def plot_ai_result_if_applicable(df: pd.DataFrame) -> go.Figure | None:
    """Create a clean bar chart for custom AI query results when shape fits."""
    if df.empty or len(df) < 2 or len(df) > 25:
        return None
    cat_cols = [c for c in df.columns if df[c].dtype == "object" or str(df[c].dtype) == "string"]
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not cat_cols or not num_cols:
        return None

    x_col = cat_cols[0]
    y_col = num_cols[-1]
    vals = df[y_col].astype(float)
    colors = [CRIMSON if v < 0 else VIOLET for v in vals]
    fig = go.Figure(
        go.Bar(
            x=df[x_col].astype(str),
            y=vals,
            marker_color=colors,
            text=[f"{v:,.2f}" for v in vals],
            textposition="outside",
        )
    )
    return _apply_exec_layout(fig, f"{y_col} by {x_col}", height=340)
