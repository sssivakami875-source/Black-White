"""SmartStock AI — Sales and inventory analytics app for small businesses.

Active pages:
- Overview: landing snapshot with KPI cards, inventory status, forecast total, sales trend, and top 3 actions
- Sales: revenue, units, daily averages, best & least sellers, trend charts
- Forecast: next-7-day same-weekday average forecast (last 4 weeks) + 7-day holdout backtest
- Inventory: stock coverage, stockout risk, slow-moving flags, and reorder quantity planning
- Recommendations: rule-based actions computed from the loaded data only
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from modules.analytics import (
    REQUIRED_COLUMNS,
    DataValidationError,
    compute_daily_product_sales,
    compute_daily_sales,
    compute_product_performance,
    compute_sales_kpis,
    compute_weekday_sales,
    filter_sales_data,
    get_best_and_least_sellers,
    validate_and_load_csv,
)
from modules.forecasting import (
    backtest_last_7_days,
    forecast_next_7_days,
)
from modules.inventory import (
    REORDER_BUFFER_DAYS,
    SLOW_MOVING_DAYS_THRESHOLD,
    compute_inventory_health,
)
from modules.recommendations import (
    Recommendation,
    generate_recommendations,
)
from modules.advanced_forecasting import (
    MIN_HISTORY_DAYS,
    AdvancedForecastResult,
    run_advanced_forecast,
)
from modules.assistant import (
    EXAMPLE_QUESTIONS,
    answer_question,
)
from modules.purchase_planner import (
    PLANNER_BUFFER_DAYS,
    build_purchase_plan,
    compute_stuck_cash_recovery,
    get_default_purchase_prices,
)
from modules.data_model import (
    DataBundle,
    load_sample_msme_bundle,
    migrate_legacy_csv_to_bundle,
)
from modules.bi_analytics import (
    compute_category_breakdown,
    compute_channel_breakdown,
    compute_inventory_turnover,
    compute_payment_breakdown,
    compute_transaction_summary,
)
from modules.ui_pages import (
    render_customer_basket_page,
    render_data_management_page,
    render_supplier_analytics_page,
)

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
SAMPLE_CSV_PATH = DATA_DIR / "sample_sales.csv"

BRAND_PRIMARY = "#0F766E"
BRAND_SECONDARY = "#0EA5E9"
COLOR_GROWING = "#059669"
COLOR_STEADY = "#64748B"
COLOR_DECLINING = "#DC2626"
COLOR_FLAT = "#94A3B8"

TREND_COLOR_MAP: dict[str, str] = {
    "Growing": COLOR_GROWING,
    "Steady": COLOR_STEADY,
    "Declining": COLOR_DECLINING,
    "Flat": COLOR_FLAT,
    "Insufficient data": COLOR_FLAT,
}

INVENTORY_STATUS_COLORS: dict[str, str] = {
    "Stockout Risk": COLOR_DECLINING,
    "Healthy": COLOR_GROWING,
    "Slow-Moving": "#D97706",
    "No Demand": COLOR_FLAT,
}

URGENCY_COLORS: dict[str, str] = {
    "Urgent": COLOR_DECLINING,
    "High": "#EA580C",
    "Medium": "#D97706",
    "Low": BRAND_PRIMARY,
}

NAV_PLANNER = "Smart Purchase Planner"
NAV_OVERVIEW = "Overview"
NAV_SALES = "Sales"
NAV_CUSTOMERS = "Customer & Basket BI"
NAV_SUPPLIERS = "Supplier Analytics"
NAV_FORECASTING = "Forecasting"
NAV_INVENTORY = "Inventory"
NAV_RECOMMENDATIONS = "Recommendations"
NAV_ASK = "Ask SmartStock"
NAV_DATA = "Data Management"

NAV_OPTIONS = [
    NAV_PLANNER,
    NAV_OVERVIEW,
    NAV_SALES,
    NAV_CUSTOMERS,
    NAV_SUPPLIERS,
    NAV_FORECASTING,
    NAV_INVENTORY,
    NAV_RECOMMENDATIONS,
    NAV_ASK,
    NAV_DATA,
]

NAV_LABELS = {
    NAV_PLANNER: "Smart Purchase Planner",
    NAV_OVERVIEW: "Overview",
    NAV_SALES: "Sales",
    NAV_CUSTOMERS: "Customer & Basket BI",
    NAV_SUPPLIERS: "Supplier Analytics",
    NAV_FORECASTING: "Forecast",
    NAV_INVENTORY: "Inventory",
    NAV_RECOMMENDATIONS: "Recommendations",
    NAV_ASK: "Ask SmartStock",
    NAV_DATA: "Data Management",
}


def inject_custom_css() -> None:
    """Apply lightweight, theme-friendly custom styling."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
        }
        .smartstock-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.3rem 0.75rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            margin-top: 0.25rem;
        }
        .badge-simulated {
            background-color: rgba(245, 158, 11, 0.14);
            color: #B45309;
            border: 1px solid rgba(245, 158, 11, 0.45);
        }
        .badge-uploaded {
            background-color: rgba(5, 150, 105, 0.14);
            color: #047857;
            border: 1px solid rgba(5, 150, 105, 0.4);
        }
        .badge-error {
            background-color: rgba(220, 38, 38, 0.12);
            color: #B91C1C;
            border: 1px solid rgba(220, 38, 38, 0.4);
        }
        .spotlight-card {
            border: 1px solid rgba(148, 163, 184, 0.32);
            border-radius: 0.75rem;
            padding: 0.9rem 1.05rem;
            height: 100%;
            background-color: rgba(148, 163, 184, 0.05);
        }
        .spotlight-label {
            font-size: 0.74rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            font-weight: 600;
            opacity: 0.72;
            margin-bottom: 0.25rem;
        }
        .spotlight-product {
            font-size: 1.02rem;
            font-weight: 700;
            margin-bottom: 0.15rem;
            line-height: 1.25;
        }
        .spotlight-metric {
            font-size: 0.88rem;
            font-weight: 600;
        }
        .spotlight-sub {
            font-size: 0.78rem;
            opacity: 0.7;
            margin-top: 0.15rem;
        }
        .error-panel {
            border: 1px solid rgba(220, 38, 38, 0.45);
            background-color: rgba(220, 38, 38, 0.07);
            border-radius: 0.75rem;
            padding: 1rem 1.25rem;
            margin: 0.75rem 0 1.25rem 0;
        }
        .rec-card {
            border: 1px solid rgba(148, 163, 184, 0.3);
            border-radius: 0.65rem;
            padding: 0.9rem 1.1rem;
            margin-bottom: 0.75rem;
            background-color: rgba(148, 163, 184, 0.04);
        }
        .rec-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.5rem;
            margin-bottom: 0.45rem;
        }
        .rec-tag {
            display: inline-block;
            padding: 0.15rem 0.55rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        .rec-product {
            font-size: 1rem;
            font-weight: 700;
        }
        .rec-line {
            font-size: 0.9rem;
            line-height: 1.45;
            margin: 0.2rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def load_sample_data(csv_path_str: str) -> tuple[pd.DataFrame, list[str]]:
    """Load and cache the bundled simulated sample dataset."""
    return validate_and_load_csv(Path(csv_path_str))


def read_sample_csv_bytes() -> bytes:
    """Return raw sample CSV bytes for template downloads."""
    return SAMPLE_CSV_PATH.read_bytes()


def fmt_currency(value: float) -> str:
    """Format a rupee value cleanly."""
    return f"₹{value:,.2f}"


def fmt_int(value: int | float) -> str:
    """Format an integer count with thousands separators."""
    return f"{int(round(value)):,}"


def render_validation_errors(filename: str, errors: list[str], warnings: list[str]) -> None:
    """Display a clear, actionable CSV validation error report."""
    safe_filename = html.escape(filename)
    st.markdown(
        f"""
        <div class="error-panel">
            <strong>Unable to load uploaded file:</strong> <code>{safe_filename}</code><br/>
            <span style="opacity:0.85; font-size:0.9rem;">
                Fix the issue(s) below and re-upload your CSV, or remove the uploaded file in the sidebar
                to return to the simulated sample dataset.
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.subheader("Validation Errors")
    for idx, msg in enumerate(errors, start=1):
        st.error(f"**{idx}.** {msg}")

    if warnings:
        with st.expander("Additional notices"):
            for warn in warnings:
                st.warning(warn)

    with st.expander("Required CSV Format Reference", expanded=True):
        st.markdown(
            """
            Your CSV file must include these exact columns (UTF-8 encoded):
            - `date` — sale date in `YYYY-MM-DD` format (e.g., `2026-12-28`)
            - `product` — non-empty product name (e.g., `Amul Toned Milk (1L)`)
            - `quantity` — whole number `>= 0` (units sold)
            - `unit_price` — number `> 0` (price per unit)
            - `stock` — whole number `>= 0` (stock remaining after that row)
            - `lead_time_days` — whole number `>= 0` (supplier replenishment time in days)
            """
        )
        if SAMPLE_CSV_PATH.exists():
            st.download_button(
                label="Download valid sample CSV template",
                data=read_sample_csv_bytes(),
                file_name="sample_sales.csv",
                mime="text/csv",
            )


def render_spotlight_card(
    label: str,
    product: str,
    metric_text: str,
    sub_text: str,
    accent_color: str,
) -> None:
    """Render a compact highlight card for best/least sellers."""
    st.markdown(
        f"""
        <div class="spotlight-card" style="border-top: 3px solid {accent_color};">
            <div class="spotlight-label">{html.escape(label)}</div>
            <div class="spotlight-product">{html.escape(product)}</div>
            <div class="spotlight-metric" style="color: {accent_color};">{html.escape(metric_text)}</div>
            <div class="spotlight-sub">{html.escape(sub_text)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def build_daily_trend_chart(daily_df: pd.DataFrame, metric: str) -> go.Figure:
    """Create daily sales bar + 7-day moving average line chart."""
    is_rev = metric == "Revenue"
    y_col = "revenue" if is_rev else "units"
    ma_col = "revenue_7d_ma" if is_rev else "units_7d_ma"
    y_title = "Revenue (₹)" if is_rev else "Units Sold"
    hover_fmt = "₹%{y:,.2f}" if is_rev else "%{y:,}"

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=daily_df["date"],
            y=daily_df[y_col],
            name=f"Daily {metric}",
            marker_color="rgba(14, 165, 233, 0.35)",
            marker_line_color="rgba(14, 165, 233, 0.65)",
            marker_line_width=0.5,
            hovertemplate=f"%{{x|%b %d, %Y}}<br>Daily {metric}: {hover_fmt}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=daily_df["date"],
            y=daily_df[ma_col],
            name="7-day avg",
            mode="lines",
            line=dict(color=BRAND_PRIMARY, width=2.8),
            hovertemplate=f"%{{x|%b %d, %Y}}<br>7-day avg: {hover_fmt}<extra></extra>",
        )
    )
    fig.update_layout(
        height=350,
        margin=dict(l=10, r=10, t=20, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(title=y_title, gridcolor="rgba(148,163,184,0.2)"),
        xaxis=dict(title="", showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    if is_rev:
        fig.update_yaxes(tickprefix="₹")
    return fig


def build_product_bar_chart(product_df: pd.DataFrame, metric: str) -> go.Figure:
    """Create horizontal bar chart ranking products colored by trend direction."""
    is_rev = metric == "Revenue"
    x_col = "total_revenue" if is_rev else "total_units"
    x_title = "Total Revenue (₹)" if is_rev else "Total Units Sold"

    chart_df = product_df.sort_values(x_col, ascending=True).copy()
    fig = px.bar(
        chart_df,
        x=x_col,
        y="product",
        orientation="h",
        color="trend_label",
        color_discrete_map=TREND_COLOR_MAP,
        category_orders={"product": chart_df["product"].tolist()},
        labels={x_col: x_title, "product": "", "trend_label": "Trend"},
        custom_data=["revenue_share_pct", "avg_daily_units", "trend_pct"],
    )
    if is_rev:
        fig.update_traces(
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Revenue: ₹%{x:,.2f} (%{customdata[0]:.1f}% share)<br>"
                "Avg daily units: %{customdata[1]:.2f}<extra></extra>"
            )
        )
        fig.update_xaxes(tickprefix="₹")
    else:
        fig.update_traces(
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Units sold: %{x:,}<br>"
                "Avg daily units: %{customdata[1]:.2f}<extra></extra>"
            )
        )

    fig.update_layout(
        height=max(320, len(chart_df) * 38 + 70),
        margin=dict(l=10, r=15, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=""),
        xaxis=dict(gridcolor="rgba(148,163,184,0.2)"),
        yaxis=dict(showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def build_weekday_chart(weekday_df: pd.DataFrame, metric: str) -> go.Figure:
    """Create bar chart showing average daily sales by weekday."""
    is_rev = metric == "Revenue"
    y_col = "avg_revenue" if is_rev else "avg_units"
    y_title = "Avg Revenue (₹)" if is_rev else "Avg Units"

    fig = px.bar(
        weekday_df,
        x="weekday",
        y=y_col,
        labels={"weekday": "", y_col: y_title},
        color_discrete_sequence=[BRAND_PRIMARY],
    )
    if is_rev:
        fig.update_traces(hovertemplate="<b>%{x}</b><br>Avg Revenue: ₹%{y:,.2f}<extra></extra>")
        fig.update_yaxes(tickprefix="₹")
    else:
        fig.update_traces(hovertemplate="<b>%{x}</b><br>Avg Units: %{y:.2f}<extra></extra>")

    fig.update_layout(
        height=320,
        margin=dict(l=10, r=10, t=20, b=10),
        xaxis=dict(showgrid=False, tickangle=-20),
        yaxis=dict(gridcolor="rgba(148,163,184,0.2)"),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def build_product_trends_chart(
    daily_prod_df: pd.DataFrame,
    metric: str,
    selected_products: list[str],
    smoothing: str,
) -> go.Figure:
    """Create multi-line product sales trend chart."""
    is_rev = metric == "Revenue"
    y_col = "revenue" if is_rev else "units"
    y_title = "Revenue (₹)" if is_rev else "Units Sold"

    plot_df = daily_prod_df.loc[daily_prod_df["product"].isin(selected_products)].copy()
    if smoothing == "Weekly totals":
        plot_df = (
            plot_df.set_index("date")
            .groupby("product")[y_col]
            .resample("W")
            .sum()
            .reset_index()
        )
    elif smoothing == "7-day moving avg":
        plot_df = plot_df.sort_values(["product", "date"])
        plot_df[y_col] = (
            plot_df.groupby("product")[y_col]
            .transform(lambda s: s.rolling(7, min_periods=1).mean())
            .round(2)
        )

    fig = px.line(
        plot_df,
        x="date",
        y=y_col,
        color="product",
        labels={"date": "", y_col: y_title, "product": "Product"},
        color_discrete_sequence=px.colors.qualitative.Safe,
    )
    fig.update_traces(line=dict(width=2.2))
    if is_rev:
        fig.update_yaxes(tickprefix="₹")
    fig.update_layout(
        height=380,
        margin=dict(l=10, r=10, t=20, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5, title=""),
        yaxis=dict(gridcolor="rgba(148,163,184,0.2)"),
        xaxis=dict(showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def render_sales_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render the full Sales analytics dashboard."""
    # Header with clear simulated vs uploaded badge
    badge_class = "badge-simulated" if is_simulated else "badge-uploaded"
    badge_text = (
        "SIMULATED DATA — Sample grocery dataset"
        if is_simulated
        else f"UPLOADED DATA — {source_label}"
    )
    st.title("Sales Overview")
    st.markdown(
        f'<span class="smartstock-badge {badge_class}">{html.escape(badge_text)}</span>',
        unsafe_allow_html=True,
    )
    if is_simulated:
        st.caption(
            "Currently displaying **simulated** 60-day grocery sales for 8 products (including "
            "low-stock, slow-moving, and declining items). Upload your own CSV in the sidebar anytime."
        )

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    if df.empty:
        st.info("No records match your current date/product filters. Adjust the filters in the sidebar.")
        return

    kpis = compute_sales_kpis(df)
    product_df = compute_product_performance(df)
    sellers = get_best_and_least_sellers(product_df)
    daily_df = compute_daily_sales(df)
    weekday_df = compute_weekday_sales(df)
    daily_prod_df = compute_daily_product_sales(df)

    # KPI Row
    st.markdown("### Key Metrics")
    delta_note = (
        "2nd half vs 1st half of selected period"
        if kpis.num_days >= 2
        else "Single day selected"
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Total Revenue",
        fmt_currency(kpis.total_revenue),
        delta=f"{kpis.revenue_delta_pct:+.1f}%" if kpis.revenue_delta_pct is not None else None,
        help=f"Sum of quantity × unit_price. Delta compares {delta_note}.",
    )
    c2.metric(
        "Total Units Sold",
        fmt_int(kpis.total_units),
        delta=f"{kpis.units_delta_pct:+.1f}%" if kpis.units_delta_pct is not None else None,
        help=f"Total quantity sold. Delta compares {delta_note}.",
    )
    c3.metric(
        "Avg Daily Revenue",
        fmt_currency(kpis.avg_daily_revenue),
        help=f"Total revenue divided by {kpis.num_days} calendar day(s) in the selected range.",
    )
    c4.metric(
        "Avg Daily Units",
        f"{kpis.avg_daily_units:,.1f}",
        help=f"Total units divided by {kpis.num_days} calendar day(s) in the selected range.",
    )
    st.caption(
        f"Range: **{df['date'].min().strftime('%Y-%m-%d')}** to "
        f"**{df['date'].max().strftime('%Y-%m-%d')}** ({kpis.num_days} calendar day(s), "
        f"{kpis.active_days} day(s) with sales) · "
        f"**{kpis.num_products}** product(s) · "
        f"Weighted avg price: **{fmt_currency(kpis.weighted_avg_price)}** · "
        f"KPI deltas compare the 2nd half vs 1st half of the selected range."
    )

    # Best & Least Sellers
    st.markdown("### Best & Least Sellers")
    best_rev = sellers["best_by_revenue"]
    best_units = sellers["best_by_units"]
    least_rev = sellers["least_by_revenue"]
    least_units = sellers["least_by_units"]

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        render_spotlight_card(
            label="Best Seller · Revenue",
            product=str(best_rev["product"]),
            metric_text=fmt_currency(float(best_rev["total_revenue"])),
            sub_text=f"{fmt_int(best_rev['total_units'])} units · {best_rev['revenue_share_pct']:.1f}% share",
            accent_color=COLOR_GROWING,
        )
    with s2:
        render_spotlight_card(
            label="Best Seller · Units",
            product=str(best_units["product"]),
            metric_text=f"{fmt_int(best_units['total_units'])} units",
            sub_text=f"{best_units['avg_daily_units']:.1f}/day · {fmt_currency(float(best_units['total_revenue']))}",
            accent_color=BRAND_PRIMARY,
        )
    with s3:
        render_spotlight_card(
            label="Least Seller · Revenue",
            product=str(least_rev["product"]),
            metric_text=fmt_currency(float(least_rev["total_revenue"])),
            sub_text=f"{fmt_int(least_rev['total_units'])} units · {least_rev['revenue_share_pct']:.1f}% share",
            accent_color=COLOR_DECLINING,
        )
    with s4:
        render_spotlight_card(
            label="Least Seller · Units",
            product=str(least_units["product"]),
            metric_text=f"{fmt_int(least_units['total_units'])} units",
            sub_text=f"{least_units['avg_daily_units']:.2f}/day · {fmt_currency(float(least_units['total_revenue']))}",
            accent_color="#D97706",
        )

    # Trend Charts
    st.markdown("### Sales Trends")
    metric_choice = st.radio(
        "Display metric",
        options=["Revenue", "Units"],
        horizontal=True,
        label_visibility="collapsed",
    )

    st.markdown(f"#### Daily {metric_choice} & 7-Day Moving Average")
    st.plotly_chart(build_daily_trend_chart(daily_df, metric_choice), width="stretch")

    col_left, col_right = st.columns([1.35, 1])
    with col_left:
        st.markdown(f"#### Product Ranking ({metric_choice})")
        st.caption("Bars are colored by 2nd-half vs 1st-half unit demand trend.")
        st.plotly_chart(build_product_bar_chart(product_df, metric_choice), width="stretch")
    with col_right:
        st.markdown(f"#### Avg Daily {metric_choice} by Weekday")
        st.caption("Reveals weekly demand peaks across the selected period.")
        st.plotly_chart(build_weekday_chart(weekday_df, metric_choice), width="stretch")

    st.markdown(f"#### Product {metric_choice} Over Time")
    ctrl_l, ctrl_r = st.columns([2, 1])
    all_products_sorted = product_df["product"].tolist()
    with ctrl_l:
        trend_products = st.multiselect(
            "Products to compare",
            options=all_products_sorted,
            default=all_products_sorted,
            key="trend_product_picker",
        )
    with ctrl_r:
        smoothing = st.selectbox(
            "Aggregation / smoothing",
            options=["7-day moving avg", "Weekly totals", "Daily raw"],
            index=0,
        )

    if trend_products:
        st.plotly_chart(
            build_product_trends_chart(daily_prod_df, metric_choice, trend_products, smoothing),
            width="stretch",
        )
    else:
        st.info("Select at least one product above to plot product trends.")

    # Summary Table
    st.markdown("### Product Sales Summary")
    display_df = product_df[
        [
            "product",
            "total_revenue",
            "revenue_share_pct",
            "total_units",
            "avg_daily_units",
            "avg_unit_price",
            "trend_pct",
            "trend_label",
            "latest_stock",
            "lead_time_days",
        ]
    ].copy()
    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        column_config={
            "product": st.column_config.TextColumn("Product", width="medium"),
            "total_revenue": st.column_config.NumberColumn("Total Revenue", format="₹%.2f"),
            "revenue_share_pct": st.column_config.NumberColumn("Rev Share", format="%.1f%%"),
            "total_units": st.column_config.NumberColumn("Units Sold", format="%d"),
            "avg_daily_units": st.column_config.NumberColumn("Avg Units/Day", format="%.2f"),
            "avg_unit_price": st.column_config.NumberColumn("Avg Price", format="₹%.2f"),
            "trend_pct": st.column_config.NumberColumn("Demand Trend", format="%+.1f%%"),
            "trend_label": st.column_config.TextColumn("Status"),
            "latest_stock": st.column_config.NumberColumn("Latest Stock", format="%d"),
            "lead_time_days": st.column_config.NumberColumn("Lead Time (d)", format="%d"),
        },
    )

    csv_export = display_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Product Summary CSV",
        data=csv_export,
        file_name="smartstock_sales_summary.csv",
        mime="text/csv",
    )

    with st.expander("Preview filtered raw rows"):
        if is_simulated:
            st.caption("Showing rows from the **simulated** sample dataset (`data/sample_sales.csv`).")
        preview_df = df.copy()
        preview_df["date"] = preview_df["date"].dt.strftime("%Y-%m-%d")
        st.dataframe(preview_df, width="stretch", hide_index=True)


def _render_source_badge(is_simulated: bool, source_label: str) -> None:
    """Render the simulated vs uploaded data pill badge."""
    badge_class = "badge-simulated" if is_simulated else "badge-uploaded"
    badge_text = (
        "SIMULATED DATA — Sample grocery dataset"
        if is_simulated
        else f"UPLOADED DATA — {source_label}"
    )
    st.markdown(
        f'<span class="smartstock-badge {badge_class}">{html.escape(badge_text)}</span>',
        unsafe_allow_html=True,
    )


def build_forecast_timeline_chart(
    df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    product_choice: str,
    lookback_days: int = 28,
) -> go.Figure:
    """Plot recent daily actual units alongside the next-7-day forecast."""
    history_end = df["date"].max()
    hist_start = max(df["date"].min(), history_end - pd.Timedelta(days=lookback_days - 1))
    full_hist_dates = pd.date_range(hist_start, history_end, freq="D")

    if product_choice == "All products (total)":
        hist_series = (
            df.loc[df["date"] >= hist_start]
            .groupby("date")["quantity"]
            .sum()
            .reindex(full_hist_dates, fill_value=0)
        )
        fc_series = (
            forecast_df.groupby("date")["predicted_units"]
            .sum()
            .sort_index()
        )
    else:
        hist_series = (
            df.loc[(df["date"] >= hist_start) & (df["product"] == product_choice)]
            .groupby("date")["quantity"]
            .sum()
            .reindex(full_hist_dates, fill_value=0)
        )
        fc_series = (
            forecast_df.loc[forecast_df["product"] == product_choice]
            .set_index("date")["predicted_units"]
            .sort_index()
        )

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=hist_series.index,
            y=hist_series.values,
            name="Actual (last 4 wks)",
            mode="lines+markers",
            line=dict(color=BRAND_SECONDARY, width=2.2),
            marker=dict(size=5),
            hovertemplate="%{x|%a, %b %d}<br>Actual: %{y:,} units<extra></extra>",
        )
    )

    if not fc_series.empty:
        # Connect last actual point to first forecast point visually.
        conn_x = [hist_series.index[-1]] + fc_series.index.tolist()
        conn_y = [float(hist_series.values[-1])] + fc_series.values.tolist()
        fig.add_trace(
            go.Scatter(
                x=conn_x,
                y=conn_y,
                name="Forecast (next 7d)",
                mode="lines+markers",
                line=dict(color=BRAND_PRIMARY, width=2.8, dash="dash"),
                marker=dict(size=7, symbol="diamond"),
                hovertemplate="%{x|%a, %b %d}<br>Forecast: %{y:,.1f} units<extra></extra>",
            )
        )
        fig.add_shape(
            type="line",
            x0=history_end.strftime("%Y-%m-%d"),
            x1=history_end.strftime("%Y-%m-%d"),
            y0=0,
            y1=1,
            yref="paper",
            line=dict(color="rgba(100,116,139,0.7)", width=1.5, dash="dot"),
        )
        fig.add_annotation(
            x=history_end.strftime("%Y-%m-%d"),
            y=1,
            yref="paper",
            text="Forecast starts",
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            xshift=6,
            font=dict(size=11, color="rgba(100,116,139,0.95)"),
        )

    fig.update_layout(
        height=360,
        margin=dict(l=10, r=10, t=25, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(title="Units", rangemode="tozero", gridcolor="rgba(148,163,184,0.2)"),
        xaxis=dict(title="", showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def build_backtest_comparison_chart(
    total_daily_df: pd.DataFrame,
    daily_comp_df: pd.DataFrame,
    product_choice: str,
) -> go.Figure:
    """Grouped bar chart comparing hidden holdout Actual vs Predicted units."""
    if product_choice == "All products (total)":
        plot_df = total_daily_df.copy()
    else:
        plot_df = (
            daily_comp_df.loc[daily_comp_df["product"] == product_choice]
            .sort_values("date")
            .copy()
        )

    x_labels = [
        f"{d.strftime('%b %d')}<br>({w[:3]})"
        for d, w in zip(plot_df["date"], plot_df["weekday"])
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=x_labels,
            y=plot_df["actual_units"],
            name="Actual (hidden)",
            marker_color=BRAND_SECONDARY,
            hovertemplate="<b>%{x}</b><br>Actual: %{y:,} units<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=x_labels,
            y=plot_df["predicted_units"],
            name="Predicted",
            marker_color=BRAND_PRIMARY,
            hovertemplate="<b>%{x}</b><br>Predicted: %{y:,.1f} units<extra></extra>",
        )
    )
    fig.update_layout(
        barmode="group",
        height=340,
        margin=dict(l=10, r=10, t=25, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(title="Units", rangemode="tozero", gridcolor="rgba(148,163,184,0.2)"),
        xaxis=dict(title="", showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def build_days_of_cover_chart(inv_df: pd.DataFrame, cap_at_35: bool = True) -> go.Figure:
    """Horizontal bar chart of days of cover vs lead time and slow-moving threshold."""
    plot_df = inv_df.copy()
    cap_val = 35.0
    if cap_at_35:
        plot_df["cover_plot"] = plot_df["days_of_cover"].apply(
            lambda v: cap_val if (not np.isfinite(v) or v > cap_val) else float(v)
        )
        plot_df["bar_label"] = plot_df["days_of_cover_display"]
    else:
        max_finite = plot_df.loc[np.isfinite(plot_df["days_of_cover"]), "days_of_cover"].max()
        fallback_inf = max(float(max_finite) * 1.05, 35.0) if pd.notna(max_finite) else 35.0
        plot_df["cover_plot"] = plot_df["days_of_cover"].apply(
            lambda v: fallback_inf if not np.isfinite(v) else float(v)
        )
        plot_df["bar_label"] = plot_df["days_of_cover_display"]

    # Sort so most urgent (lowest cover) appear at the top.
    plot_df = plot_df.sort_values(["days_of_cover", "product"], ascending=[False, True])

    fig = go.Figure()
    for status in ["Stockout Risk", "Healthy", "No Demand", "Slow-Moving"]:
        grp = plot_df.loc[plot_df["status"] == status]
        if grp.empty:
            continue
        fig.add_trace(
            go.Bar(
                y=grp["product"],
                x=grp["cover_plot"],
                name=status,
                orientation="h",
                marker_color=INVENTORY_STATUS_COLORS[status],
                text=grp["bar_label"],
                textposition="outside",
                customdata=np.stack(
                    [
                        grp["current_stock"].astype(str),
                        grp["daily_demand"].map(lambda v: f"{v:.2f}"),
                        grp["lead_time_days"].astype(str),
                    ],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    "Days of cover: %{text}<br>"
                    "Stock: %{customdata[0]} units<br>"
                    "Daily demand: %{customdata[1]}/day<br>"
                    "Lead time: %{customdata[2]} days<extra></extra>"
                ),
            )
        )

    # Lead time markers per product
    fig.add_trace(
        go.Scatter(
            y=plot_df["product"],
            x=plot_df["lead_time_days"],
            name="Lead time (days)",
            mode="markers",
            marker=dict(color="#1E293B", symbol="line-ns-open", size=14, line=dict(width=2.5)),
            hovertemplate="<b>%{y}</b><br>Lead time threshold: %{x} days<extra></extra>",
        )
    )

    fig.add_vline(
        x=SLOW_MOVING_DAYS_THRESHOLD,
        line_dash="dash",
        line_color="#D97706",
        annotation_text="30d slow-moving",
        annotation_position="top left",
    )

    x_range = [0, cap_val * 1.24] if cap_at_35 else None
    fig.update_layout(
        height=max(330, len(plot_df) * 40 + 80),
        margin=dict(l=10, r=25, t=28, b=10),
        barmode="overlay",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(
            title="Days of Cover" + (" (capped at 35d for readability)" if cap_at_35 else ""),
            range=x_range,
            gridcolor="rgba(148,163,184,0.2)",
        ),
        yaxis=dict(showgrid=False, categoryorder="array", categoryarray=plot_df["product"].tolist()),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def build_reorder_qty_chart(inv_df: pd.DataFrame) -> go.Figure:
    """Horizontal bar chart of positive suggested reorder quantities."""
    reorder_df = inv_df.loc[inv_df["reorder_qty"] > 0].sort_values(
        ["reorder_qty", "product"], ascending=[True, True]
    )
    fig = px.bar(
        reorder_df,
        x="reorder_qty",
        y="product",
        orientation="h",
        color="status",
        color_discrete_map=INVENTORY_STATUS_COLORS,
        labels={"reorder_qty": "Suggested Reorder Units", "product": "", "status": "Status"},
        text="reorder_qty",
        custom_data=["current_stock", "target_stock", "lead_time_days"],
    )
    fig.update_traces(
        textposition="outside",
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Reorder qty: %{x:,} units<br>"
            "Current stock: %{customdata[0]:,} units<br>"
            "Target stock (LT+10d): %{customdata[1]:.1f} units<br>"
            "Lead time: %{customdata[2]} days<extra></extra>"
        ),
    )
    fig.update_layout(
        height=max(300, len(reorder_df) * 42 + 70),
        margin=dict(l=10, r=25, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=""),
        xaxis=dict(gridcolor="rgba(148,163,184,0.2)"),
        yaxis=dict(showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def render_forecast_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render the 7-day demand forecast and holdout backtest page."""
    st.title("Demand Forecast")
    _render_source_badge(is_simulated, source_label)

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    forecast_res = forecast_next_7_days(df)
    backtest_res = backtest_last_7_days(df)

    # Clear on-screen explanation of method
    with st.expander("How this forecast works", expanded=True):
        st.markdown(
            """
            - **Model:** For each product and each of the next **7 days**, predicted units equal the
              **average sales on the same weekday across the last 4 weeks** (28-day window).
            - **Missing days = zero:** A continuous daily calendar is built across the dataset, so any day
              without a row for a product counts as **0 units sold**.
            - **Short history safety:** If fewer than 4 weeks are available (7–27 days), the model averages
              only the observed occurrences of that weekday rather than dividing by 4. If fewer than 7 days
              exist, unseen weekdays fall back to the product's overall daily average.
            - **Backtest validation:** The **last 7 calendar days are completely hidden** from the model,
              forecast from the earlier history only, and then compared against actual sales.
              We report **MAE** (average daily unit error) and **WAPE** (total absolute error ÷ total actual
              sales, which avoids divide-by-zero issues on slow-moving items with 0-sale days).
            """
        )

    if forecast_res.is_short_history and forecast_res.short_history_note:
        st.warning(f"Short history notice: {forecast_res.short_history_note}")

    if df.empty:
        st.info("No data available to forecast.")
        return

    # KPI Row
    st.markdown("### Forecast Snapshot")
    last_7d_total = int(forecast_res.product_summary_df["last_7d_actual_units"].sum())
    delta_7d = (
        f"{((forecast_res.total_next_units - last_7d_total) / last_7d_total) * 100.0:+.1f}%"
        if forecast_res.num_history_days >= 7 and last_7d_total > 0
        else None
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Next 7-Day Forecast",
        f"{forecast_res.total_next_units:,.1f} units",
        delta=delta_7d,
        help="Sum of predicted units across all products for the next 7 days. Delta compares vs trailing 7 actual days.",
    )
    c2.metric(
        "Est. 7-Day Revenue",
        fmt_currency(forecast_res.total_next_revenue),
        help="Predicted units × latest observed unit price per product.",
    )
    if backtest_res.available:
        c3.metric(
            "Backtest MAE (Total/Day)",
            f"{backtest_res.overall_mae_daily_total:.1f} units",
            help="Average absolute error in total store units sold per day across the 7 hidden days.",
        )
        c4.metric(
            "Backtest WAPE",
            f"{backtest_res.overall_wape_pct:.1f}%" if backtest_res.overall_wape_pct is not None else "N/A",
            help="Sum of |predicted - actual| ÷ total actual units across all product-days in the hidden 7-day window. Lower is better.",
        )
    else:
        c3.metric("Backtest MAE", "N/A", help="Requires at least 8 calendar days of history.")
        c4.metric("Backtest WAPE", "N/A", help="Requires at least 8 calendar days of history.")

    if forecast_res.lookback_start is not None and forecast_res.lookback_end is not None:
        st.caption(
            f"History span: **{forecast_res.history_start.strftime('%Y-%m-%d')}** to "
            f"**{forecast_res.history_end.strftime('%Y-%m-%d')}** ({forecast_res.num_history_days} day(s)) · "
            f"Forecast lookback window: **{forecast_res.lookback_start.strftime('%Y-%m-%d')}** to "
            f"**{forecast_res.lookback_end.strftime('%Y-%m-%d')}** ({forecast_res.lookback_days} day(s))."
        )

    # Next 7 Days Forecast Section
    st.markdown("### Next 7 Days Forecast")
    product_options = ["All products (total)"] + sorted(df["product"].unique().tolist())
    fc_choice = st.selectbox(
        "Inspect product forecast",
        options=product_options,
        index=0,
        key="forecast_product_choice",
    )
    st.plotly_chart(
        build_forecast_timeline_chart(df, forecast_res.forecast_df, fc_choice),
        width="stretch",
    )

    st.markdown("#### 7-Day Forecast by Product")
    fc_summary = forecast_res.product_summary_df[
        [
            "product",
            "avg_daily_forecast",
            "next_7d_units",
            "last_7d_actual_units",
            "change_vs_last_7d_pct",
            "next_7d_revenue",
            "method",
        ]
    ].copy()
    st.dataframe(
        fc_summary,
        width="stretch",
        hide_index=True,
        column_config={
            "product": st.column_config.TextColumn("Product", width="medium"),
            "avg_daily_forecast": st.column_config.NumberColumn("Avg Daily Forecast", format="%.2f"),
            "next_7d_units": st.column_config.NumberColumn("Next 7d Units", format="%.1f"),
            "last_7d_actual_units": st.column_config.NumberColumn("Last 7d Actual", format="%d"),
            "change_vs_last_7d_pct": st.column_config.NumberColumn("vs Last 7d", format="%+.1f%%"),
            "next_7d_revenue": st.column_config.NumberColumn("Est. 7d Revenue", format="₹%.2f"),
            "method": st.column_config.TextColumn("Method Used"),
        },
    )
    st.download_button(
        label="Download 7-Day Forecast CSV",
        data=forecast_res.forecast_df.assign(
            date=forecast_res.forecast_df["date"].dt.strftime("%Y-%m-%d")
        ).to_csv(index=False).encode("utf-8"),
        file_name="smartstock_forecast_7d.csv",
        mime="text/csv",
    )

    with st.expander("View day-by-day forecast table"):
        daily_fc_view = forecast_res.forecast_df[
            ["date", "weekday", "product", "predicted_units", "predicted_revenue", "occurrences_used", "method"]
        ].copy()
        daily_fc_view["date"] = daily_fc_view["date"].dt.strftime("%Y-%m-%d")
        st.dataframe(daily_fc_view, width="stretch", hide_index=True)

    # Holdout Backtest Section
    st.divider()
    st.markdown("### Backtest: Last 7 Days (Actual vs Predicted)")
    if not backtest_res.available:
        st.info(backtest_res.message or "Not enough history for backtesting.")
    else:
        st.caption(
            f"Training window (visible to model): **{backtest_res.train_start.strftime('%Y-%m-%d')}** to "
            f"**{backtest_res.train_end.strftime('%Y-%m-%d')}** ({backtest_res.train_days} day(s), "
            f"last {backtest_res.train_lookback_days}d used) · "
            f"Hidden test window: **{backtest_res.holdout_start.strftime('%Y-%m-%d')}** to "
            f"**{backtest_res.holdout_end.strftime('%Y-%m-%d')}** (7 days)."
        )
        if backtest_res.message:
            st.warning(backtest_res.message)

        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Hidden 7d Actual", f"{backtest_res.overall_actual_total:,} units")
        b2.metric("Hidden 7d Predicted", f"{backtest_res.overall_predicted_total:,.1f} units")
        b3.metric(
            "Total Error (Pred − Act)",
            f"{backtest_res.overall_diff:+,.1f} units",
        )
        b4.metric(
            "MAE (Product-Day)",
            f"{backtest_res.overall_mae_per_product_day:.2f} units",
            help="Average absolute daily error across every product × holdout day.",
        )

        bt_choice = st.selectbox(
            "Compare actual vs predicted for",
            options=product_options,
            index=0,
            key="backtest_product_choice",
        )
        st.plotly_chart(
            build_backtest_comparison_chart(
                backtest_res.total_daily_df,
                backtest_res.daily_comparison_df,
                bt_choice,
            ),
            width="stretch",
        )

        st.markdown("#### Holdout Accuracy by Product")
        st.dataframe(
            backtest_res.product_metrics_df,
            width="stretch",
            hide_index=True,
            column_config={
                "product": st.column_config.TextColumn("Product", width="medium"),
                "actual_total": st.column_config.NumberColumn("Actual 7d", format="%d"),
                "predicted_total": st.column_config.NumberColumn("Predicted 7d", format="%.1f"),
                "diff": st.column_config.NumberColumn("Pred − Actual", format="%+.1f"),
                "mae": st.column_config.NumberColumn("MAE (units/d)", format="%.2f"),
                "wape_pct": st.column_config.NumberColumn("WAPE", format="%.1f%%"),
            },
        )

        with st.expander("View day-by-day actual vs predicted table"):
            comp_view = backtest_res.daily_comparison_df[
                ["date", "weekday", "product", "actual_units", "predicted_units", "error", "abs_error", "method"]
            ].copy()
            comp_view["date"] = comp_view["date"].dt.strftime("%Y-%m-%d")
            st.dataframe(comp_view, width="stretch", hide_index=True)

    # Separate Advanced Forecast section at the bottom of the Forecast page
    render_advanced_forecast_section(df, is_simulated)


def build_advanced_forecast_chart(res: AdvancedForecastResult) -> go.Figure:
    """Plot recent actuals, final 7-day actual vs predicted, and next 7 days with 80% range."""
    fig = go.Figure()

    recent = res.recent_actuals_df
    final_df = res.final_7d_df
    future_df = res.future_7d_df

    # Recent actual sales
    fig.add_trace(
        go.Scatter(
            x=recent["date"],
            y=recent["actual_units"],
            name="Actual units",
            mode="lines+markers",
            line=dict(color=BRAND_SECONDARY, width=2.1),
            marker=dict(size=5),
            hovertemplate="%{x|%a, %b %d}<br>Actual: %{y:,.1f} units<extra></extra>",
        )
    )

    # Final 7-day holdout predicted (selected method, trained strictly before final 7 days)
    fig.add_trace(
        go.Scatter(
            x=final_df["date"],
            y=final_df["predicted_units"],
            name="Final 7d predicted (estimate)",
            mode="lines+markers",
            line=dict(color="#D97706", width=2.4, dash="dot"),
            marker=dict(size=6, symbol="square"),
            hovertemplate="%{x|%a, %b %d}<br>Holdout predicted (est.): %{y:,.2f} units<extra></extra>",
        )
    )

    # Shaded 80% range for next 7 days
    fig.add_trace(
        go.Scatter(
            x=future_df["date"].tolist() + future_df["date"].tolist()[::-1],
            y=future_df["upper_80"].tolist() + future_df["lower_80"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(15, 118, 110, 0.16)",
            line=dict(color="rgba(15, 118, 110, 0)"),
            hoverinfo="skip",
            name="Likely 80% range (estimate)",
        )
    )

    # Next 7-day forecast line connected smoothly from last actual point
    conn_x = [recent["date"].iloc[-1]] + future_df["date"].tolist()
    conn_y = [float(recent["actual_units"].iloc[-1])] + future_df["predicted_units"].tolist()
    fig.add_trace(
        go.Scatter(
            x=conn_x,
            y=conn_y,
            name="Next 7d forecast (estimate)",
            mode="lines+markers",
            line=dict(color=BRAND_PRIMARY, width=2.8, dash="dash"),
            marker=dict(size=7, symbol="diamond"),
            hovertemplate="%{x|%a, %b %d}<br>Forecast (est.): %{y:,.2f} units<extra></extra>",
        )
    )

    split_test = (final_df["date"].iloc[0] - pd.Timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S")
    split_future = recent["date"].iloc[-1].strftime("%Y-%m-%d")
    fig.add_shape(
        type="line",
        x0=split_test,
        x1=split_test,
        y0=0,
        y1=1,
        yref="paper",
        line=dict(color="rgba(217, 119, 6, 0.55)", width=1.2, dash="dot"),
    )
    fig.add_annotation(
        x=split_test,
        y=1,
        yref="paper",
        text="Final 7d test",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        xshift=4,
        font=dict(size=10, color="#B45309"),
    )
    fig.add_shape(
        type="line",
        x0=split_future,
        x1=split_future,
        y0=0,
        y1=1,
        yref="paper",
        line=dict(color="rgba(15, 118, 110, 0.65)", width=1.4, dash="dot"),
    )
    fig.add_annotation(
        x=split_future,
        y=1,
        yref="paper",
        text="Next 7d forecast",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        xshift=4,
        font=dict(size=10, color=BRAND_PRIMARY),
    )

    fig.update_layout(
        height=380,
        margin=dict(l=10, r=10, t=30, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5),
        yaxis=dict(title="Units (estimates for predictions)", rangemode="tozero", gridcolor="rgba(148,163,184,0.2)"),
        xaxis=dict(title="", showgrid=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def render_advanced_forecast_section(df: pd.DataFrame, is_simulated: bool) -> None:
    """Render the separate Advanced Forecast section at the bottom of the Forecast page."""
    st.divider()
    st.markdown("## Advanced Forecast (Separate Section)")
    st.caption(
        "Compares **3 forecasting methods** per product using rolling 7-day backtests strictly "
        "before the untouched final 7 days. **All forecast, range, and stockout values below are estimates.** "
        "This section does not alter the standard Forecast, Inventory, Reorder, or Recommendations calculations."
    )
    if is_simulated:
        st.warning(
            "**Simulated data notice:** These estimates are calculated from the bundled simulated grocery dataset."
        )
    st.info(
        "**Demand note:** Past stockouts can hide true demand (recorded sales drop to 0 or stay capped "
        "when stock runs out), so historical figures may understate real customer interest."
    )

    if df.empty:
        st.info("No sales data available for Advanced Forecast.")
        return

    product_list = sorted(df["product"].unique().tolist())
    selected_product = st.selectbox(
        "Select product for Advanced Forecast",
        options=product_list,
        index=0,
        key="adv_forecast_product_choice",
    )

    res = run_advanced_forecast(df, selected_product)
    if not res.available:
        st.warning(
            res.message
            or f"Advanced Forecast requires at least {MIN_HISTORY_DAYS} calendar days of history."
        )
        return

    if res.all_zero_sales:
        st.caption(
            f"**{selected_product}** has **zero recorded sales** across all {res.history_days} days; "
            "all estimated forecasts remain 0."
        )

    # Key summary metrics (all labeled as estimates)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        "Selected Method",
        res.selected_method or "N/A",
        help=res.selection_reason or "",
    )
    m2.metric(
        "Final 7d MAE (Est. Error)",
        f"{res.final_7d_mae:.2f} units/d",
        help="Mean Absolute Error on the untouched final 7 days (never used to select or tune the method).",
    )
    m3.metric(
        "Next 7d Total (Estimate)",
        f"{res.future_7d_total:,.1f} units",
        help="Estimated sum of predicted units over the next 7 days (never negative).",
    )
    if res.stockout_available and res.stockout_chance_pct is not None:
        m4.metric(
            f"Stockout Chance ({res.lead_time_days}d, Est.)",
            f"{res.stockout_chance_pct:.1f}%",
            help=res.stockout_note or "",
        )
    else:
        m4.metric(
            f"Stockout Chance ({res.lead_time_days}d)",
            "Unavailable",
            help=res.stockout_note or "Lead time exceeds 7-day forecast horizon.",
        )

    st.caption(
        f"**Selection note:** {res.selection_reason} · "
        f"Current stock: **{res.current_stock:,}** units · "
        f"Lead time: **{res.lead_time_days}** day(s) · "
        f"Rolling backtest windows used: **{res.rolling_window_count}** (before the final 7 hidden days)."
    )
    if not res.stockout_available and res.stockout_note:
        st.info(res.stockout_note)
    elif res.stockout_note and res.sim_median_lt_demand is not None:
        st.caption(
            f"{res.stockout_note} Estimated lead-time demand: median **{res.sim_median_lt_demand:.1f}** units, "
            f"90th percentile **{res.sim_p90_lt_demand:.1f}** units."
        )

    st.markdown(f"**Suggested Action (estimate-based):** {res.suggested_action}")

    # Method comparison table
    st.markdown("#### Method Comparison (Rolling 7-Day Backtest MAE)")
    st.dataframe(
        res.method_comparison_df,
        width="stretch",
        hide_index=True,
        column_config={
            "Method": st.column_config.TextColumn("Method", width="medium"),
            "Complexity": st.column_config.NumberColumn("Simplicity Rank", format="%d"),
            "Avg Rolling MAE (units/d)": st.column_config.NumberColumn(
                "Avg Rolling MAE (est. error)", format="%.2f"
            ),
            "Windows": st.column_config.NumberColumn("7d Windows", format="%d"),
            "Selected": st.column_config.CheckboxColumn("Selected"),
        },
    )

    # Chart: actual vs predicted + next 7 days with likely 80% range
    st.markdown(f"#### Actual vs Predicted & Next 7-Day Estimate ({selected_product})")
    st.caption(
        "Shaded band shows the **likely 80% range (estimate)** derived from out-of-sample backtest errors. "
        "All predicted demand values are clipped at 0 or higher."
    )
    st.plotly_chart(build_advanced_forecast_chart(res), width="stretch")

    # Detailed estimate table
    with st.expander("View next 7-day forecast estimates & 80% range"):
        f_view = res.future_7d_df.copy()
        f_view["date"] = f_view["date"].dt.strftime("%Y-%m-%d")
        st.dataframe(
            f_view,
            width="stretch",
            hide_index=True,
            column_config={
                "date": st.column_config.TextColumn("Date"),
                "weekday": st.column_config.TextColumn("Weekday"),
                "predicted_units": st.column_config.NumberColumn("Forecast (Est.)", format="%.2f"),
                "lower_80": st.column_config.NumberColumn("80% Low (Est.)", format="%.2f"),
                "upper_80": st.column_config.NumberColumn("80% High (Est.)", format="%.2f"),
            },
        )


def render_inventory_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render inventory health, coverage, risk flags, and reorder quantity planning."""
    st.title("Inventory & Reorder Planning")
    _render_source_badge(is_simulated, source_label)

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    forecast_res = forecast_next_7_days(df)
    inv_res = compute_inventory_health(df, forecast_result=forecast_res)

    with st.expander("How stock status & reorder quantities are calculated", expanded=True):
        st.markdown(
            f"""
            - **Daily Demand:** Average daily forecast over the next 7 days (same-weekday average of the last 4 weeks, missing days = 0).
            - **Days of Cover:** `Current Stock ÷ Daily Demand` (shown as `∞` when stock > 0 and daily demand is 0).
            - **Stockout Risk:** Cover is **within lead time** (`Days of Cover ≤ Lead Time Days`, when daily demand > 0).
            - **Slow-Moving:** Cover is **over {int(SLOW_MOVING_DAYS_THRESHOLD)} days** (including items with stock on hand and 0 daily demand).
            - **Reorder Quantity:** `max(0, Daily Demand × (Lead Time + {REORDER_BUFFER_DAYS}) − Current Stock)`, rounded up to whole units, and **0 for slow-moving items**.
            """
        )

    if inv_res.is_short_history and inv_res.short_history_note:
        st.warning(f"Short history notice: {inv_res.short_history_note}")

    if inv_res.inventory_df.empty:
        st.info("No inventory data available.")
        return

    # KPI Row
    st.markdown("### Inventory Health Snapshot")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Stockout Risk",
        f"{inv_res.stockout_risk_count} / {inv_res.total_products}",
        help="Products whose days of cover are at or below their supplier lead time.",
    )
    k2.metric(
        "Slow-Moving",
        f"{inv_res.slow_moving_count} / {inv_res.total_products}",
        help=f"Products with over {int(SLOW_MOVING_DAYS_THRESHOLD)} days of stock cover.",
    )
    k3.metric(
        "Products to Reorder",
        f"{inv_res.reorder_needed_count}",
        help="Non-slow-moving products with a suggested reorder quantity > 0.",
    )
    k4.metric(
        "Total Reorder Units",
        fmt_int(inv_res.total_reorder_units),
        help=f"Sum of suggested reorder quantities (target = lead time + {REORDER_BUFFER_DAYS} days).",
    )
    st.caption(
        f"Current stock reflects the **latest row per product** as of **{df['date'].max().strftime('%Y-%m-%d')}**. "
        f"Daily demand uses the **{inv_res.lookback_days}-day** lookback forecast."
    )

    # Visual Charts
    col_l, col_r = st.columns([1.25, 1])
    with col_l:
        st.markdown("### Days of Cover vs Lead Time")
        cap_axis = st.checkbox(
            "Cap axis at 35 days (easier to inspect at-risk items)",
            value=True,
        )
        st.plotly_chart(
            build_days_of_cover_chart(inv_res.inventory_df, cap_at_35=cap_axis),
            width="stretch",
        )
    with col_r:
        st.markdown("### Suggested Reorder Quantities")
        st.caption(f"Target stock = daily demand × (lead time + {REORDER_BUFFER_DAYS}d). Slow-moving items = 0.")
        if inv_res.reorder_needed_count > 0:
            st.plotly_chart(
                build_reorder_qty_chart(inv_res.inventory_df),
                width="stretch",
            )
        else:
            st.success("All non-slow-moving products have enough stock for their target cover window.")

    # Filter & Table
    st.markdown("### Inventory Health Table")
    status_filter = st.radio(
        "Filter products",
        options=["All", "Stockout Risk", "Reorder Needed", "Healthy", "Slow-Moving"],
        horizontal=True,
    )
    table_df = inv_res.inventory_df.copy()
    if status_filter == "Reorder Needed":
        table_df = table_df.loc[table_df["reorder_qty"] > 0]
    elif status_filter != "All":
        table_df = table_df.loc[table_df["status"] == status_filter]

    display_inv = table_df[
        [
            "product",
            "status",
            "current_stock",
            "daily_demand",
            "lead_time_days",
            "days_of_cover_display",
            "stockout_risk",
            "slow_moving",
            "target_stock",
            "reorder_qty",
        ]
    ].copy()
    st.dataframe(
        display_inv,
        width="stretch",
        hide_index=True,
        column_config={
            "product": st.column_config.TextColumn("Product", width="medium"),
            "status": st.column_config.TextColumn("Status"),
            "current_stock": st.column_config.NumberColumn("Current Stock", format="%d"),
            "daily_demand": st.column_config.NumberColumn("Daily Demand", format="%.2f"),
            "lead_time_days": st.column_config.NumberColumn("Lead Time (d)", format="%d"),
            "days_of_cover_display": st.column_config.TextColumn("Days of Cover"),
            "stockout_risk": st.column_config.CheckboxColumn("Stockout Risk"),
            "slow_moving": st.column_config.CheckboxColumn("Slow-Moving"),
            "target_stock": st.column_config.NumberColumn("Target Stock", format="%.1f"),
            "reorder_qty": st.column_config.NumberColumn("Reorder Qty", format="%d"),
        },
    )

    st.download_button(
        label="Download Inventory Plan CSV",
        data=inv_res.inventory_df.to_csv(index=False).encode("utf-8"),
        file_name="smartstock_inventory_plan.csv",
        mime="text/csv",
    )


def render_recommendation_card(rec: Recommendation, rank: int | None = None) -> None:
    """Render a simple card showing urgency, problem, actual numbers, and action."""
    color = URGENCY_COLORS.get(rec.urgency, BRAND_PRIMARY)
    prefix = f"#{rank} · " if rank is not None else ""
    st.markdown(
        f"""
        <div class="rec-card" style="border-left: 4px solid {color};">
            <div class="rec-header">
                <span class="rec-tag" style="background-color: {color}1F; color: {color}; border: 1px solid {color}66;">
                    {html.escape(prefix + rec.urgency)}
                </span>
                <span class="rec-tag" style="background-color: rgba(100,116,139,0.12); color: inherit; border: 1px solid rgba(100,116,139,0.35);">
                    {html.escape(rec.category)}
                </span>
                <span class="rec-product">{html.escape(rec.product)}</span>
            </div>
            <div class="rec-line"><strong>Problem:</strong> {html.escape(rec.problem)}</div>
            <div class="rec-line"><strong>Numbers:</strong> {html.escape(rec.numbers)}</div>
            <div class="rec-line"><strong>Action:</strong> {html.escape(rec.action)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_overview_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render simple landing overview page with KPIs, inventory status, forecast total, sales trend, and top 3 actions."""
    st.title("Overview")
    _render_source_badge(is_simulated, source_label)
    if is_simulated:
        st.caption(
            "Showing **simulated** 60-day Indian grocery data (8 products). "
            "Upload your own CSV in the sidebar anytime."
        )

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    if df.empty:
        st.info("No data available to display.")
        return

    kpis = compute_sales_kpis(df)
    daily_df = compute_daily_sales(df)
    fc_res = forecast_next_7_days(df)
    inv_res = compute_inventory_health(df, forecast_result=fc_res)
    rec_res = generate_recommendations(df, forecast_result=fc_res, inventory_result=inv_res)

    # KPI Cards
    st.markdown("### Key Metrics")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Total Revenue",
        fmt_currency(kpis.total_revenue),
        delta=f"{kpis.revenue_delta_pct:+.1f}%" if kpis.revenue_delta_pct is not None else None,
        help="Total revenue across the loaded date range. Delta compares 2nd half vs 1st half.",
    )
    c2.metric(
        "Total Units Sold",
        fmt_int(kpis.total_units),
        delta=f"{kpis.units_delta_pct:+.1f}%" if kpis.units_delta_pct is not None else None,
        help="Total units sold across the loaded date range.",
    )
    c3.metric(
        "Avg Daily Revenue",
        fmt_currency(kpis.avg_daily_revenue),
        help=f"Total revenue divided by {kpis.num_days} calendar day(s).",
    )
    c4.metric(
        "Avg Daily Units",
        f"{kpis.avg_daily_units:,.1f}",
        help=f"Total units divided by {kpis.num_days} calendar day(s).",
    )

    # Inventory Status & Forecast Total
    col_inv, col_fc = st.columns(2)
    with col_inv:
        st.markdown("### Inventory Status")
        i1, i2, i3 = st.columns(3)
        healthy_count = int((inv_res.inventory_df["status"] == "Healthy").sum())
        i1.metric("Stockout Risk", f"{inv_res.stockout_risk_count} / {inv_res.total_products}")
        i2.metric("Healthy", f"{healthy_count} / {inv_res.total_products}")
        i3.metric("Slow-Moving", f"{inv_res.slow_moving_count} / {inv_res.total_products}")
        st.caption(
            f"**{inv_res.reorder_needed_count}** product(s) need reordering · "
            f"Total suggested reorder: **{fmt_int(inv_res.total_reorder_units)} units**."
        )

    with col_fc:
        st.markdown("### Forecast Total (Next 7 Days)")
        f1, f2 = st.columns(2)
        f1.metric("Predicted Units", f"{fc_res.total_next_units:,.1f}")
        f2.metric("Est. Revenue", fmt_currency(fc_res.total_next_revenue))
        st.caption(
            f"Based on the same-weekday average of the last **{fc_res.lookback_days}** day(s) "
            "(missing days counted as 0)."
        )

    # Sales Trend
    st.markdown("### Sales Trend (Daily Revenue)")
    st.plotly_chart(build_daily_trend_chart(daily_df, "Revenue"), width="stretch")

    # Top 3 Actions
    st.markdown("### Top 3 Actions")
    st.caption(
        "Rule-based actions calculated from your loaded sales, forecast, and inventory data, "
        "ranked most urgent first."
    )
    if rec_res.recommendations:
        for idx, rec in enumerate(rec_res.recommendations[:3], start=1):
            render_recommendation_card(rec, rank=idx)
        if rec_res.total_count > 3:
            st.caption(
                f"Showing top 3 of **{rec_res.total_count}** total actions. "
                "Open **Recommendations** in the sidebar to see the full list."
            )
    else:
        st.success("No urgent restock, slow-moving, or weekly sales drop actions right now.")


def render_recommendations_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render rule-based recommendations ordered from most urgent to least urgent."""
    st.title("Recommendations")
    _render_source_badge(is_simulated, source_label)
    st.caption(
        "Deterministic, **rule-based recommendations** calculated directly from your loaded data "
        "(no external APIs or paid services). Rules check: restock needs, slow-moving stock "
        "(> 30 days cover), and weekly sales falls of **20% or more**."
    )

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    fc_res = forecast_next_7_days(df)
    inv_res = compute_inventory_health(df, forecast_result=fc_res)
    rec_res = generate_recommendations(df, forecast_result=fc_res, inventory_result=inv_res)

    if fc_res.is_short_history and fc_res.short_history_note:
        st.warning(f"Short history notice: {fc_res.short_history_note}")
    if not rec_res.weekly_comparison_available and rec_res.weekly_comparison_note:
        st.info(rec_res.weekly_comparison_note)

    # Summary Counts
    st.markdown("### Action Summary")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Actions", rec_res.total_count)
    m2.metric("Urgent Restock", rec_res.urgent_count)
    m3.metric("Sales Drops (≥20%)", rec_res.sales_drop_count)
    m4.metric("Slow-Moving", rec_res.slow_moving_count)

    if not rec_res.recommendations:
        st.success("No rule-based actions triggered for the current dataset.")
        return

    # Category filter
    filter_choice = st.radio(
        "Filter by type",
        options=["All", "Restock", "Sales Drop", "Slow-Moving"],
        horizontal=True,
    )
    visible_recs = [
        r for r in rec_res.recommendations
        if filter_choice == "All" or r.category == filter_choice
    ]

    st.markdown(f"### Prioritized Actions ({len(visible_recs)})")
    if not visible_recs:
        st.info(f"No **{filter_choice}** recommendations right now.")
    else:
        for idx, rec in enumerate(visible_recs, start=1):
            render_recommendation_card(rec, rank=idx)

    st.download_button(
        label="Download Recommendations CSV",
        data=rec_res.recommendations_df.to_csv(index=False).encode("utf-8"),
        file_name="smartstock_recommendations.csv",
        mime="text/csv",
    )


def render_ask_smartstock_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
) -> None:
    """Render the keyword- and product-matched Ask SmartStock chat page."""
    st.title("Ask SmartStock")
    _render_source_badge(is_simulated, source_label)
    st.caption(
        "Ask questions in plain English using **keyword and product matching** — no external AI or API keys. "
        "Every answer is calculated directly from the loaded data using the app's existing functions. "
        f"Stock is as of **{df['date'].max().strftime('%Y-%m-%d')}** (latest date in the file). "
        "Forecasts are **estimates**."
    )

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    # Reset chat history cleanly if the loaded dataset changes.
    dataset_sig = (
        source_label,
        is_simulated,
        len(df),
        df["date"].min().strftime("%Y-%m-%d") if not df.empty else "",
        df["date"].max().strftime("%Y-%m-%d") if not df.empty else "",
    )
    if st.session_state.get("ask_dataset_sig") != dataset_sig:
        st.session_state["ask_dataset_sig"] = dataset_sig
        st.session_state["ask_messages"] = []

    if "ask_messages" not in st.session_state:
        st.session_state["ask_messages"] = []

    # Clickable example questions
    st.markdown("#### Example Questions")
    pending_prompt: str | None = None
    row1 = st.columns(3)
    row2 = st.columns(3)
    all_cols = row1 + row2
    for idx, q_text in enumerate(EXAMPLE_QUESTIONS):
        with all_cols[idx]:
            if st.button(q_text, key=f"ask_example_{idx}", width="stretch"):
                pending_prompt = q_text

    ctrl_l, ctrl_r = st.columns([4, 1])
    with ctrl_r:
        if st.button("Clear chat", key="ask_clear_chat", width="stretch"):
            st.session_state["ask_messages"] = []
            pending_prompt = None

    # Handle chat input box
    typed_prompt = st.chat_input(
        "Ask about sales report, stock availability, best/least sellers, 7-day forecast, reorders, or marketing..."
    )
    active_prompt = typed_prompt if typed_prompt else pending_prompt

    if active_prompt:
        st.session_state["ask_messages"].append({"role": "user", "content": active_prompt})
        reply = answer_question(active_prompt, df, is_simulated=is_simulated)
        st.session_state["ask_messages"].append({"role": "assistant", "content": reply.markdown})

    # Render conversation history
    if not st.session_state["ask_messages"]:
        with st.chat_message("assistant"):
            st.markdown(
                "Click any example question above or type your own below. "
                "I can answer questions about your **sales report**, **stock availability**, "
                "**best & least sellers**, **7-day demand estimates**, **reorders**, and "
                "**marketing ideas to try**."
            )
    else:
        for msg in st.session_state["ask_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])


def render_purchase_planner_page(
    df: pd.DataFrame,
    is_simulated: bool,
    source_label: str,
    warnings: list[str],
    bundle: DataBundle | None = None,
) -> None:
    """Render the cash-constrained Smart Purchase Planner page."""
    st.title("Smart Purchase Planner")
    _render_source_badge(is_simulated, source_label)
    st.info(
        "This is a **recommended plan based on estimates**, not the best possible plan. "
        "Confirm final supplier prices and stock counts before placing an order."
    )
    if is_simulated:
        st.caption(
            "Currently using **SIMULATED DEMONSTRATION DATA** (4-table MSME Indian grocery model). "
            "Upload your own CSVs in **Data Management** anytime."
        )

    if warnings:
        with st.expander(f"Data import notices ({len(warnings)})"):
            for warn in warnings:
                st.warning(warn)

    if df.empty:
        st.info("No sales data available to build a purchase plan.")
        return

    products_df = bundle.products_df if (bundle is not None and not bundle.products_df.empty) else None
    purchases_df = bundle.purchases_df if (bundle is not None and not bundle.purchases_df.empty) else None
    is_pur_sim = bundle.is_simulated if (bundle is not None and purchases_df is not None) else None

    fc_res = forecast_next_7_days(df)
    inv_res = compute_inventory_health(df, forecast_result=fc_res, products_df=products_df)

    if fc_res.is_short_history and fc_res.short_history_note:
        st.warning(f"Short history notice: {fc_res.short_history_note}")

    ds_tag = f"{'sim' if is_simulated else 'up'}_{hash(source_label) & 0xFFFF}_{len(df)}_{len(products_df) if products_df is not None else 0}"

    # 1. INPUT: Cash Budget
    st.markdown("### 1. Cash Budget")
    cash_budget = st.number_input(
        "Cash budget available (₹)",
        min_value=0.0,
        value=10000.0,
        step=500.0,
        format="%.2f",
        key=f"planner_budget_{ds_tag}",
        help="Total cash available to spend right now. Spending will never exceed this amount.",
    )

    # 2. PURCHASE COST (actual procurement cost only — NEVER derived from selling_price!)
    st.markdown("### 2. Purchase Costs (Editable)")
    st.caption(
        "Uses actual `purchase_cost` from matching **Supplier Purchase Records** or **Product Master**. "
        "**Selling price is never used as a substitute for purchase cost**, and uploaded sales are never "
        "mixed with simulated sample purchases."
    )
    default_price_df = get_default_purchase_prices(
        df,
        is_sales_simulated=is_simulated,
        products_df=products_df,
        purchase_df=purchases_df,
        is_purchase_simulated=is_pur_sim,
    )
    edited_price_df = st.data_editor(
        default_price_df,
        width="stretch",
        hide_index=True,
        disabled=["product", "selling_price", "source"],
        key=f"planner_prices_{ds_tag}",
        column_config={
            "product": st.column_config.TextColumn("Product", width="medium"),
            "selling_price": st.column_config.NumberColumn("Selling Price", format="₹%.2f"),
            "purchase_price": st.column_config.NumberColumn(
                "Purchase Cost (Editable)",
                min_value=0.01,
                step=1.0,
                format="₹%.2f",
            ),
            "source": st.column_config.TextColumn("Cost Source", width="medium"),
        },
    )

    sell_price_map = dict(
        zip(
            default_price_df["product"].astype(str),
            default_price_df["selling_price"].astype(float),
        )
    )
    price_map: dict[str, float | None] = {}
    for rec in edited_price_df.itertuples(index=False):
        prod_name = str(rec.product)
        val = rec.purchase_price
        if pd.notna(val) and float(val) > 0:
            price_map[prod_name] = float(val)
        else:
            price_map[prod_name] = None

    missing_entered = [p for p, v in price_map.items() if v is None]
    if missing_entered:
        st.warning(
            f"**Missing procurement cost ({len(missing_entered)} product(s)):** "
            f"{', '.join(sorted(missing_entered))}. "
            "These items are excluded from budget allocation until you enter an actual purchase cost above."
        )

    # 3. UNLOCK STUCK MONEY (slow-moving items)
    st.markdown("### 3. Unlock Stuck Money (Slow-Moving Items)")
    slow_items_df = inv_res.inventory_df.loc[inv_res.inventory_df["slow_moving"]].copy()
    expected_units_map: dict[str, int] = {}
    discount_pct_map: dict[str, float] = {}
    total_recovered = 0.0
    total_pnl: float | None = 0.0
    include_recovered = False

    if slow_items_df.empty:
        st.info("No slow-moving items (> 30 days of cover) found in the loaded dataset.")
    else:
        st.caption(
            "Enter how many units of each slow-moving item you expect to sell and any discount %. "
            "Recovered cash = `units × selling price × (1 − discount)`, capped at current stock."
        )
        for idx, rec in enumerate(slow_items_df.itertuples(index=False)):
            prod_name = str(rec.product)
            stock = int(rec.current_stock)
            buy_disp = (
                fmt_currency(float(price_map[prod_name]))
                if price_map.get(prod_name) is not None
                else "Missing"
            )
            c_prod, c_units, c_disc = st.columns([2.2, 1.1, 1.1])
            with c_prod:
                st.markdown(
                    f"**{prod_name}**  \n"
                    f"Stock: **{stock:,}** units · Cover: **{rec.days_of_cover_display}** · "
                    f"Sell: **{fmt_currency(sell_price_map.get(prod_name, 0.0))}** · "
                    f"Cost: **{buy_disp}**"
                )
            with c_units:
                expected_units_map[prod_name] = int(
                    st.number_input(
                        "Units expected to sell",
                        min_value=0,
                        max_value=max(stock, 0),
                        value=0,
                        step=1,
                        key=f"slow_units_{ds_tag}_{idx}",
                    )
                )
            with c_disc:
                discount_pct_map[prod_name] = float(
                    st.number_input(
                        "Discount %",
                        min_value=0.0,
                        max_value=100.0,
                        value=0.0,
                        step=1.0,
                        format="%.1f",
                        key=f"slow_disc_{ds_tag}_{idx}",
                    )
                )

        recovery_df, total_recovered, total_pnl = compute_stuck_cash_recovery(
            inv_res.inventory_df,
            price_map=price_map,
            sell_price_map=sell_price_map,
            expected_units_map=expected_units_map,
            discount_pct_map=discount_pct_map,
        )

        st.dataframe(
            recovery_df[
                [
                    "product",
                    "current_stock",
                    "units_to_sell",
                    "discount_pct",
                    "effective_sell_price",
                    "recovered_cash",
                    "est_cost",
                    "profit_or_loss",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "product": st.column_config.TextColumn("Product", width="medium"),
                "current_stock": st.column_config.NumberColumn("Stock", format="%d"),
                "units_to_sell": st.column_config.NumberColumn("Units to Sell", format="%d"),
                "discount_pct": st.column_config.NumberColumn("Discount", format="%.1f%%"),
                "effective_sell_price": st.column_config.NumberColumn("Sale Price After Disc.", format="₹%.2f"),
                "recovered_cash": st.column_config.NumberColumn("Recovered Cash", format="₹%.2f"),
                "est_cost": st.column_config.NumberColumn("Purchase Cost", format="₹%.2f"),
                "profit_or_loss": st.column_config.NumberColumn("Profit / Loss", format="₹%+.2f"),
            },
        )
        if total_pnl is None:
            pnl_txt = "N/A (missing purchase cost on one or more items)"
        else:
            pnl_label = "profit" if total_pnl > 0 else ("loss" if total_pnl < 0 else "break-even")
            pnl_txt = f"**{fmt_currency(total_pnl)}** ({pnl_label})"
        st.caption(
            f"Total estimated recovered cash: **{fmt_currency(total_recovered)}** · "
            f"Profit/loss on those units: {pnl_txt}."
        )
        include_recovered = st.checkbox(
            f"Add recovered cash ({fmt_currency(total_recovered)}) to cash budget",
            value=False,
            key=f"planner_add_recovered_{ds_tag}",
        )

    # 4. ALLOCATE
    plan = build_purchase_plan(
        df=df,
        cash_budget=cash_budget,
        purchase_price_map=price_map,
        recovered_cash=total_recovered,
        include_recovered_cash=include_recovered,
        forecast_result=fc_res,
        inventory_result=inv_res,
        buffer_days=PLANNER_BUFFER_DAYS,
        is_simulated=is_simulated,
        products_df=products_df,
    )

    st.divider()
    st.markdown("### 4. Recommended Purchase Plan (Estimated)")
    st.caption(
        f"**Need rule:** forecast demand for `(lead time + {PLANNER_BUFFER_DAYS} days) − current stock`, "
        "rounded up, minimum `0` (slow-moving items skipped). "
        "**Allocation rule:** first buy up to lead-time demand minus stock for items with cover ≤ lead time "
        "(lowest cover first), then spend leftover cash on remaining needs (lowest cover first). Whole units only."
    )

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(
        "Effective Budget",
        fmt_currency(plan.effective_budget),
        help=(
            f"Base budget {fmt_currency(plan.base_budget)}"
            + (f" + recovered cash {fmt_currency(plan.recovered_cash_total)}" if plan.recovered_cash_included else "")
        ),
    )
    m2.metric("Total Money Needed", fmt_currency(plan.total_money_needed))
    m3.metric("Shortfall", fmt_currency(plan.shortfall))
    m4.metric("Amount Spent", fmt_currency(plan.amount_spent))
    m5.metric("Cash Left", fmt_currency(plan.cash_left))

    # Buying List
    st.markdown("#### Buying List")
    if plan.buying_list_df.empty:
        st.info("No whole units can be bought with the current budget and known purchase costs.")
    else:
        st.dataframe(
            plan.buying_list_df[
                [
                    "product",
                    "priority",
                    "days_of_cover_display",
                    "lead_time_days",
                    "units_needed",
                    "buy_qty",
                    "purchase_price",
                    "spend",
                    "reason",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "product": st.column_config.TextColumn("Product", width="medium"),
                "priority": st.column_config.TextColumn("Priority"),
                "days_of_cover_display": st.column_config.TextColumn("Cover"),
                "lead_time_days": st.column_config.NumberColumn("LT (d)", format="%d"),
                "units_needed": st.column_config.NumberColumn("Need", format="%d"),
                "buy_qty": st.column_config.NumberColumn("Buy Qty", format="%d"),
                "purchase_price": st.column_config.NumberColumn("Purchase Cost", format="₹%.2f"),
                "spend": st.column_config.NumberColumn("Spend", format="₹%.2f"),
                "reason": st.column_config.TextColumn("Reason", width="large"),
            },
        )

    # What Must Wait
    st.markdown("#### What Must Wait")
    if plan.waiting_list_df.empty:
        st.success("Every non-slow-moving need with a known cost is funded — nothing has to wait.")
    else:
        st.dataframe(
            plan.waiting_list_df[
                [
                    "product",
                    "priority",
                    "units_needed",
                    "buy_qty",
                    "waiting_qty",
                    "waiting_cost",
                    "reason",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "product": st.column_config.TextColumn("Product", width="medium"),
                "priority": st.column_config.TextColumn("Priority"),
                "units_needed": st.column_config.NumberColumn("Need", format="%d"),
                "buy_qty": st.column_config.NumberColumn("Bought", format="%d"),
                "waiting_qty": st.column_config.NumberColumn("Waiting", format="%d"),
                "waiting_cost": st.column_config.NumberColumn("Cost Needed", format="₹%.2f"),
                "reason": st.column_config.TextColumn("Reason", width="large"),
            },
        )

    if not plan.skipped_slow_df.empty:
        with st.expander(f"Skipped slow-moving items ({len(plan.skipped_slow_df)})"):
            st.dataframe(
                plan.skipped_slow_df[["product", "current_stock", "days_of_cover_display", "reason"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "product": st.column_config.TextColumn("Product", width="medium"),
                    "current_stock": st.column_config.NumberColumn("Stock", format="%d"),
                    "days_of_cover_display": st.column_config.TextColumn("Cover"),
                    "reason": st.column_config.TextColumn("Reason", width="large"),
                },
            )

    # Copyable Supplier Order
    st.markdown("#### Copyable Supplier Order")
    st.caption("Use the copy icon in the top-right corner of the box below.")
    st.code(plan.supplier_order_text, language="text")
    st.download_button(
        label="Download Supplier Order (.txt)",
        data=plan.supplier_order_text.encode("utf-8"),
        file_name="smartstock_supplier_order.txt",
        mime="text/plain",
    )


def _render_sales_bi_extras(bundle: DataBundle) -> None:
    """Append transaction-level, discount, category, channel, and payment BI when available."""
    tx_sum = compute_transaction_summary(bundle)
    st.divider()
    st.markdown("### Transaction & Discount Summary")
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Gross Sales", fmt_currency(tx_sum["gross_sales"]))
    t2.metric("Total Discounts", fmt_currency(tx_sum["total_discounts"]), help=f"{tx_sum['discount_pct']:.1f}% of gross sales")
    t3.metric("Net Sales", fmt_currency(tx_sum["net_sales"]))
    if tx_sum["has_baskets"]:
        t4.metric(
            "Transactions (Bills)",
            f"{tx_sum['transactions']:,}",
            help=f"Avg bill: {fmt_currency(tx_sum['avg_bill_value'])} · {tx_sum['avg_items_per_bill']:.2f} units/bill",
        )
    else:
        t4.metric("Transactions (Bills)", "N/A", help="Legacy 6-column CSV has no transaction_id.")

    cat_df = compute_category_breakdown(bundle)
    ch_df = compute_channel_breakdown(bundle)
    pay_df = compute_payment_breakdown(bundle)

    if not cat_df.empty or not ch_df.empty:
        col_a, col_b = st.columns(2)
        with col_a:
            if not cat_df.empty:
                st.markdown("#### Demand by Category")
                fig_cat = px.bar(
                    cat_df, x="category", y="net_sales", color="category",
                    labels={"category": "Category", "net_sales": "Net Sales (₹)"},
                )
                fig_cat.update_yaxes(tickprefix="₹")
                fig_cat.update_layout(height=300, showlegend=False, margin=dict(l=10, r=10, t=15, b=10), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig_cat, width="stretch")
        with col_b:
            if not ch_df.empty:
                st.markdown("#### Sales Channel Comparison")
                st.dataframe(
                    ch_df, width="stretch", hide_index=True,
                    column_config={
                        "net_sales": st.column_config.NumberColumn("Net Sales", format="₹%.2f"),
                        "discounts": st.column_config.NumberColumn("Discounts", format="₹%.2f"),
                        "share_pct": st.column_config.NumberColumn("Share", format="%.1f%%"),
                        "avg_bill_value": st.column_config.NumberColumn("Avg Bill", format="₹%.2f"),
                    },
                )
    if not pay_df.empty:
        st.markdown("#### Payment Methods")
        st.dataframe(
            pay_df, width="stretch", hide_index=True,
            column_config={"net_sales": st.column_config.NumberColumn("Net Sales", format="₹%.2f")},
        )


def _render_inventory_turnover_extra(bundle: DataBundle) -> None:
    """Append estimated inventory turnover when sufficient data exists."""
    turn_df = compute_inventory_turnover(bundle)
    if turn_df.empty:
        return
    st.divider()
    st.markdown("### Estimated Inventory Turnover")
    st.caption("Estimated as `units sold ÷ current stock` (annualized). Uses ending stock snapshot.")
    st.dataframe(
        turn_df[["product_name", "category", "units_sold", "current_stock", "est_turnover_period", "est_annual_turnover"]],
        width="stretch",
        hide_index=True,
        column_config={
            "product_name": st.column_config.TextColumn("Product", width="medium"),
            "est_turnover_period": st.column_config.NumberColumn("Turnover (Period)", format="%.2f×"),
            "est_annual_turnover": st.column_config.NumberColumn("Est. Annualized", format="%.1f×"),
        },
    )


def _get_default_bundle() -> tuple[DataBundle, list[str]]:
    """Load and cache the 4-table simulated demonstration MSME bundle."""
    return load_sample_msme_bundle(DATA_DIR)


def main() -> None:
    st.set_page_config(
        page_title="SmartStock AI",
        page_icon="📦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()

    if "active_bundle" not in st.session_state:
        default_bundle, _ = _get_default_bundle()
        st.session_state["active_bundle"] = default_bundle

    # Sidebar: Brand & Navigation
    with st.sidebar:
        st.markdown("## SmartStock AI")
        st.caption("MSME sales, inventory & BI analytics")
        st.divider()

        page = st.radio(
            "Navigation",
            options=NAV_OPTIONS,
            format_func=lambda key: NAV_LABELS[key],
            index=0,
        )
        st.divider()

        st.markdown("### Quick Legacy Upload")
        st.caption("For the 4-table MSME system, templates, or manual billing, open **Data Management**.")
        uploaded_legacy = st.file_uploader(
            "Upload legacy 6-column CSV",
            type=["csv"],
            help=(
                "Optional backward-compatibility upload: "
                "date, product, quantity, unit_price, stock, lead_time_days."
            ),
        )

    # Sidebar legacy upload overrides session bundle cleanly (never mixed with sample data).
    bundle: DataBundle = st.session_state["active_bundle"]
    validation_errors: list[str] = []
    warnings: list[str] = list(bundle.warnings)
    source_label = (
        "4-Table MSME Dataset (Simulated)"
        if bundle.is_simulated and bundle.mode == "msme_4table"
        else ", ".join(bundle.source_labels.values())
    )

    if uploaded_legacy is not None:
        sig_key = f"legacy::{uploaded_legacy.name}::{uploaded_legacy.size}"
        if st.session_state.get("sidebar_legacy_sig") != sig_key:
            try:
                leg_bundle, leg_warns = migrate_legacy_csv_to_bundle(
                    uploaded_legacy, source_label=uploaded_legacy.name, is_simulated=False
                )
                st.session_state["active_bundle"] = leg_bundle
                st.session_state["sidebar_legacy_sig"] = sig_key
                bundle = leg_bundle
                warnings = leg_warns
                source_label = uploaded_legacy.name
            except DataValidationError as exc:
                validation_errors = exc.errors
                warnings = exc.warnings
                source_label = uploaded_legacy.name
    elif st.session_state.get("sidebar_legacy_sig"):
        # User cleared the quick legacy uploader — return cleanly to sample 4-table bundle.
        default_bundle, _ = _get_default_bundle()
        st.session_state["active_bundle"] = default_bundle
        st.session_state.pop("sidebar_legacy_sig", None)
        bundle = default_bundle
        warnings = list(bundle.warnings)
        source_label = "4-Table MSME Dataset (Simulated)"

    with st.sidebar:
        if validation_errors:
            st.error(f"Legacy upload failed ({len(validation_errors)} issue(s)).")
        elif bundle.is_simulated:
            st.markdown(
                '<span class="smartstock-badge badge-simulated">SIMULATED DEMONSTRATION DATA</span>',
                unsafe_allow_html=True,
            )
        else:
            st.success(f"Active: **{'4-Table Uploaded' if bundle.mode == 'msme_4table' else 'Legacy CSV'}**")

    if validation_errors:
        st.title("SmartStock AI")
        render_validation_errors(source_label, validation_errors, warnings)
        return

    df = bundle.legacy_adapter_df
    is_simulated = bundle.is_simulated

    def _apply_bundle(new_bundle: DataBundle) -> None:
        st.session_state["active_bundle"] = new_bundle
        st.session_state.pop("sidebar_legacy_sig", None)

    def _reset_sample() -> None:
        default_bundle, _ = _get_default_bundle()
        st.session_state["active_bundle"] = default_bundle
        st.session_state.pop("sidebar_legacy_sig", None)

    # Sidebar Filters (for Sales page)
    filtered_df = df
    if page == NAV_SALES and not df.empty:
        min_date = df["date"].min().date()
        max_date = df["date"].max().date()
        all_products = sorted(df["product"].unique().tolist())

        with st.sidebar:
            st.divider()
            st.markdown("### Filters")
            date_selection: Any = st.date_input(
                "Date range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
            )
            if isinstance(date_selection, tuple) and len(date_selection) == 2:
                start_d, end_d = date_selection
            elif isinstance(date_selection, tuple) and len(date_selection) == 1:
                start_d = end_d = date_selection[0]
            else:
                start_d = end_d = date_selection

            selected_products = st.multiselect(
                "Products",
                options=all_products,
                default=all_products,
            )

        filtered_df = filter_sales_data(
            df,
            start_date=pd.Timestamp(start_d),
            end_date=pd.Timestamp(end_d),
            products=selected_products,
        )
    elif page not in (NAV_DATA, NAV_SALES) and not df.empty:
        with st.sidebar:
            st.divider()
            st.caption(
                f"Using full date range up to **{df['date'].max().strftime('%Y-%m-%d')}** "
                "so stock, forecasts, and BI stay accurate."
            )

    # Route to selected page
    if page == NAV_PLANNER:
        render_purchase_planner_page(df, is_simulated, source_label, warnings, bundle=bundle)
    elif page == NAV_OVERVIEW:
        render_overview_page(df, is_simulated, source_label, warnings)
    elif page == NAV_SALES:
        render_sales_page(filtered_df, is_simulated, source_label, warnings)
        _render_sales_bi_extras(bundle)
    elif page == NAV_CUSTOMERS:
        render_customer_basket_page(bundle)
    elif page == NAV_SUPPLIERS:
        render_supplier_analytics_page(bundle)
    elif page == NAV_FORECASTING:
        render_forecast_page(df, is_simulated, source_label, warnings)
    elif page == NAV_INVENTORY:
        render_inventory_page(df, is_simulated, source_label, warnings)
        _render_inventory_turnover_extra(bundle)
    elif page == NAV_RECOMMENDATIONS:
        render_recommendations_page(df, is_simulated, source_label, warnings)
    elif page == NAV_ASK:
        render_ask_smartstock_page(df, is_simulated, source_label, warnings)
    else:
        render_data_management_page(bundle, DATA_DIR, _apply_bundle, _reset_sample)


if __name__ == "__main__":
    main()

