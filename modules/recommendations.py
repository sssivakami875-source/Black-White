"""Deterministic, rule-based recommendations module for SmartStock AI.

Uses only the loaded sales, forecast, and inventory data — no language models
and no external APIs.

Rules (ordered most urgent first):
1. Urgent Restock (priority 1): Stockout risk (days of cover <= lead_time_days).
2. Weekly Sales Drop (priority 2): Last 7 calendar days fell by 20% or more vs
   the previous 7 calendar days (requires >= 14 days of history; missing days = 0).
3. Slow-Moving (priority 3): Over 30 days of stock cover (including stock on
   hand with zero daily demand).
4. Planned Restock (priority 4): Healthy non-slow-moving items whose target
   stock exceeds current stock (reorder_qty > 0).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from modules.forecasting import ForecastResult, forecast_next_7_days
from modules.inventory import (
    REORDER_BUFFER_DAYS,
    SLOW_MOVING_DAYS_THRESHOLD,
    InventoryResult,
    compute_inventory_health,
)

WEEKLY_DROP_THRESHOLD_PCT = -20.0


@dataclass(frozen=True)
class Recommendation:
    """Single actionable rule-based recommendation."""

    priority: int
    urgency: str
    category: str
    product: str
    problem: str
    numbers: str
    action: str


@dataclass(frozen=True)
class RecommendationsResult:
    """Ordered list of rule-based recommendations and summary counts."""

    recommendations: list[Recommendation]
    recommendations_df: pd.DataFrame
    total_count: int
    urgent_count: int
    restock_count: int
    sales_drop_count: int
    slow_moving_count: int
    weekly_comparison_available: bool
    weekly_comparison_note: str | None


def _compute_weekly_sales_changes(df: pd.DataFrame) -> tuple[pd.DataFrame, bool, str | None]:
    """Compare last 7 calendar days vs previous 7 calendar days per product (missing days = 0)."""
    if df.empty:
        return pd.DataFrame(), False, "No sales data available to compare weekly sales."

    global_start = df["date"].min()
    global_end = df["date"].max()
    num_days = int((global_end - global_start).days) + 1

    if num_days < 14:
        return (
            pd.DataFrame(),
            False,
            (
                f"Weekly sales drop check requires at least 14 calendar days of data "
                f"(found {num_days})."
            ),
        )

    last_start = global_end - pd.Timedelta(days=6)
    prev_start = global_end - pd.Timedelta(days=13)
    prev_end = global_end - pd.Timedelta(days=7)

    products = sorted(df["product"].unique().tolist())
    latest_rows = (
        df.groupby("product", as_index=False)
        .last()[["product", "stock", "unit_price"]]
    )
    stock_map = dict(zip(latest_rows["product"].astype(str), latest_rows["stock"].astype(int)))

    last_df = df.loc[(df["date"] >= last_start) & (df["date"] <= global_end)]
    prev_df = df.loc[(df["date"] >= prev_start) & (df["date"] <= prev_end)]

    last_units = last_df.groupby("product")["quantity"].sum().to_dict()
    prev_units = prev_df.groupby("product")["quantity"].sum().to_dict()
    last_rev = last_df.groupby("product")["revenue"].sum().to_dict()
    prev_rev = prev_df.groupby("product")["revenue"].sum().to_dict()

    rows: list[dict[str, object]] = []
    for product in products:
        u_last = int(last_units.get(product, 0))
        u_prev = int(prev_units.get(product, 0))
        r_last = round(float(last_rev.get(product, 0.0)), 2)
        r_prev = round(float(prev_rev.get(product, 0.0)), 2)
        change_pct = ((u_last - u_prev) / u_prev) * 100.0 if u_prev > 0 else None

        rows.append(
            {
                "product": product,
                "prev_7d_units": u_prev,
                "last_7d_units": u_last,
                "unit_diff": u_last - u_prev,
                "prev_7d_revenue": r_prev,
                "last_7d_revenue": r_last,
                "weekly_change_pct": round(change_pct, 1) if change_pct is not None else None,
                "current_stock": stock_map.get(product, 0),
                "prev_window": f"{prev_start.strftime('%Y-%m-%d')} to {prev_end.strftime('%Y-%m-%d')}",
                "last_window": f"{last_start.strftime('%Y-%m-%d')} to {global_end.strftime('%Y-%m-%d')}",
            }
        )

    return pd.DataFrame(rows), True, None


def generate_recommendations(
    df: pd.DataFrame,
    forecast_result: ForecastResult | None = None,
    inventory_result: InventoryResult | None = None,
    weekly_drop_threshold_pct: float = WEEKLY_DROP_THRESHOLD_PCT,
) -> RecommendationsResult:
    """Generate rule-based recommendations ordered from most urgent to least urgent."""
    empty_cols = ["priority", "urgency", "category", "product", "problem", "numbers", "action"]
    if df.empty:
        return RecommendationsResult(
            recommendations=[],
            recommendations_df=pd.DataFrame(columns=empty_cols),
            total_count=0,
            urgent_count=0,
            restock_count=0,
            sales_drop_count=0,
            slow_moving_count=0,
            weekly_comparison_available=False,
            weekly_comparison_note="No sales data available.",
        )

    fc = forecast_result if forecast_result is not None else forecast_next_7_days(df)
    inv = inventory_result if inventory_result is not None else compute_inventory_health(df, fc)

    latest_price_map = df.groupby("product")["unit_price"].last().to_dict()
    weekly_df, weekly_ok, weekly_note = _compute_weekly_sales_changes(df)

    items: list[tuple[tuple[int, float, str], Recommendation]] = []

    # 1. Restock — Urgent stockout risk (priority 1) and planned reorder (priority 4)
    for row in inv.inventory_df.itertuples(index=False):
        product = str(row.product)
        stock = int(row.current_stock)
        daily_demand = float(row.daily_demand)
        lead_time = int(row.lead_time_days)
        cover_display = str(row.days_of_cover_display)
        cover_val = float(row.days_of_cover)
        target_stock = float(row.target_stock)
        reorder_qty = int(row.reorder_qty)
        is_stockout_risk = bool(row.stockout_risk)
        is_slow_moving = bool(row.slow_moving)
        unit_price = float(latest_price_map.get(product, 0.0))

        if is_stockout_risk:
            rec = Recommendation(
                priority=1,
                urgency="Urgent",
                category="Restock",
                product=product,
                problem=(
                    f"Stock is likely to run out before supplier delivery "
                    f"(cover {cover_display} vs {lead_time} d lead time)."
                ),
                numbers=(
                    f"Stock: {stock:,} units | Daily demand: {daily_demand:.2f}/day | "
                    f"Cover: {cover_display} | Lead time: {lead_time} d | "
                    f"Target ({lead_time + REORDER_BUFFER_DAYS} d): {target_stock:.1f} units | "
                    f"Reorder qty: {reorder_qty:,} units"
                ),
                action=(
                    f"Order {reorder_qty:,} units now to cover the {lead_time}-day lead time "
                    f"plus a {REORDER_BUFFER_DAYS}-day buffer."
                ),
            )
            sort_key = (1, cover_val if np.isfinite(cover_val) else 9999.0, product)
            items.append((sort_key, rec))
        elif is_slow_moving:
            # 3. Slow-moving (priority 3)
            stock_value = stock * unit_price
            rec = Recommendation(
                priority=3,
                urgency="Medium",
                category="Slow-Moving",
                product=product,
                problem=(
                    f"Excess stock on hand — over {int(SLOW_MOVING_DAYS_THRESHOLD)} days of cover "
                    f"at current demand."
                ),
                numbers=(
                    f"Stock: {stock:,} units (est. ₹{stock_value:,.2f} at ₹{unit_price:,.2f}/unit) | "
                    f"Daily demand: {daily_demand:.2f}/day | Cover: {cover_display} | Reorder qty: 0"
                ),
                action=(
                    "Pause reordering (keep reorder at 0). Consider a small discount, bundle offer, "
                    "or better shelf placement to clear excess stock."
                ),
            )
            neg_cover = -cover_val if np.isfinite(cover_val) else -1e9
            sort_key = (3, neg_cover, product)
            items.append((sort_key, rec))
        elif reorder_qty > 0:
            # 4. Planned restock for healthy items needing replenishment (priority 4)
            rec = Recommendation(
                priority=4,
                urgency="Low",
                category="Restock",
                product=product,
                problem=(
                    f"Stock is healthy today, but below the {lead_time + REORDER_BUFFER_DAYS}-day "
                    f"target level."
                ),
                numbers=(
                    f"Stock: {stock:,} units | Daily demand: {daily_demand:.2f}/day | "
                    f"Cover: {cover_display} | Target: {target_stock:.1f} units | "
                    f"Reorder qty: {reorder_qty:,} units"
                ),
                action=(
                    f"Schedule a reorder of {reorder_qty:,} units in your next supplier cycle."
                ),
            )
            sort_key = (4, cover_val if np.isfinite(cover_val) else 9999.0, product)
            items.append((sort_key, rec))

    # 2. Weekly sales falls of 20% or more (priority 2)
    if weekly_ok and not weekly_df.empty:
        for row in weekly_df.itertuples(index=False):
            pct = row.weekly_change_pct
            if pct is None or float(pct) > weekly_drop_threshold_pct:
                continue
            product = str(row.product)
            u_prev = int(row.prev_7d_units)
            u_last = int(row.last_7d_units)
            u_diff = int(row.unit_diff)
            r_prev = float(row.prev_7d_revenue)
            r_last = float(row.last_7d_revenue)
            stock = int(row.current_stock)
            pct_val = float(pct)

            rec = Recommendation(
                priority=2,
                urgency="High",
                category="Sales Drop",
                product=product,
                problem=(
                    f"Weekly sales dropped {abs(pct_val):.1f}% compared to the previous 7 days "
                    f"(threshold: 20% or more)."
                ),
                numbers=(
                    f"Units: {u_prev:,} → {u_last:,} ({u_diff:+,}, {pct_val:+.1f}%) | "
                    f"Revenue: ₹{r_prev:,.2f} → ₹{r_last:,.2f} | "
                    f"Current stock: {stock:,} units"
                ),
                action=(
                    "Check pricing, stockouts, product freshness, and display visibility. "
                    "Hold off on extra stock increases until weekly sales recover."
                ),
            )
            # Steepest percentage drop first
            sort_key = (2, pct_val, product)
            items.append((sort_key, rec))

    items.sort(key=lambda pair: pair[0])
    recs = [pair[1] for pair in items]

    rec_df = pd.DataFrame(
        [
            {
                "priority": r.priority,
                "urgency": r.urgency,
                "category": r.category,
                "product": r.product,
                "problem": r.problem,
                "numbers": r.numbers,
                "action": r.action,
            }
            for r in recs
        ],
        columns=empty_cols,
    )

    return RecommendationsResult(
        recommendations=recs,
        recommendations_df=rec_df,
        total_count=len(recs),
        urgent_count=sum(1 for r in recs if r.urgency == "Urgent"),
        restock_count=sum(1 for r in recs if r.category == "Restock"),
        sales_drop_count=sum(1 for r in recs if r.category == "Sales Drop"),
        slow_moving_count=sum(1 for r in recs if r.category == "Slow-Moving"),
        weekly_comparison_available=weekly_ok,
        weekly_comparison_note=weekly_note,
    )
