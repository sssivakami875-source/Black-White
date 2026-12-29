"""Inventory health, coverage, risk classification, and reorder planning module.

Formulas:
- Daily demand: average daily units from the next-7-day same-weekday forecast
  (last 4 weeks, missing days counted as 0; safely adapts for short histories).
- Days of cover = current stock / daily demand.
    - If daily demand is 0 and current stock > 0 -> infinite cover (slow-moving).
    - If daily demand is 0 and current stock == 0 -> 0.0 days cover (no demand).
- Stockout risk: cover within lead time (daily demand > 0 and days of cover <= lead_time_days).
- Slow-moving: over 30 days of cover (days of cover > 30).
- Reorder quantity = daily demand * (lead_time_days + 10) - current stock,
  minimum 0, rounded up to whole units, and forced to 0 for slow-moving items.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from modules.forecasting import ForecastResult, forecast_next_7_days

SLOW_MOVING_DAYS_THRESHOLD = 30.0
REORDER_BUFFER_DAYS = 10


@dataclass(frozen=True)
class InventoryResult:
    """Computed inventory health table and summary KPIs."""

    inventory_df: pd.DataFrame
    total_products: int
    stockout_risk_count: int
    slow_moving_count: int
    reorder_needed_count: int
    total_reorder_units: int
    is_short_history: bool
    short_history_note: str | None
    history_days: int
    lookback_days: int


def compute_inventory_health(
    df: pd.DataFrame,
    forecast_result: ForecastResult | None = None,
    slow_moving_threshold: float = SLOW_MOVING_DAYS_THRESHOLD,
    buffer_days: int = REORDER_BUFFER_DAYS,
    products_df: pd.DataFrame | None = None,
) -> InventoryResult:
    """Compute stock coverage, stockout/slow-moving flags, and reorder quantities."""
    columns = [
        "product",
        "status",
        "current_stock",
        "daily_demand",
        "lead_time_days",
        "days_of_cover",
        "days_of_cover_display",
        "stockout_risk",
        "slow_moving",
        "target_stock",
        "reorder_qty_raw",
        "reorder_qty",
    ]
    if df.empty and (products_df is None or products_df.empty):
        return InventoryResult(
            inventory_df=pd.DataFrame(columns=columns),
            total_products=0,
            stockout_risk_count=0,
            slow_moving_count=0,
            reorder_needed_count=0,
            total_reorder_units=0,
            is_short_history=True,
            short_history_note="No sales data available to calculate inventory health.",
            history_days=0,
            lookback_days=0,
        )

    fc = forecast_result if forecast_result is not None else forecast_next_7_days(df)
    demand_map = dict(
        zip(
            fc.product_summary_df["product"].astype(str),
            fc.product_summary_df["avg_daily_forecast"].astype(float),
        )
    )

    # Prefer authoritative Product Master stock & lead times when available.
    if products_df is not None and not products_df.empty:
        latest_rows = (
            products_df[["product_name", "current_stock", "lead_time_days"]]
            .rename(columns={"product_name": "product"})
            .copy()
        )
    else:
        latest_rows = (
            df.groupby("product", as_index=False)
            .last()[["product", "stock", "lead_time_days"]]
            .rename(columns={"stock": "current_stock"})
        )

    rows: list[dict[str, object]] = []
    for rec in latest_rows.itertuples(index=False):
        product = str(rec.product)
        current_stock = int(rec.current_stock)
        lead_time = int(rec.lead_time_days)
        daily_demand = max(0.0, float(demand_map.get(product, 0.0)))

        if daily_demand > 0:
            days_of_cover = current_stock / daily_demand
            cover_display = f"{days_of_cover:.1f} d"
            stockout_risk = days_of_cover <= lead_time + 1e-9
            slow_moving = days_of_cover > slow_moving_threshold
        elif current_stock > 0:
            days_of_cover = float(np.inf)
            cover_display = "∞ (no demand)"
            stockout_risk = False
            slow_moving = True
        else:
            days_of_cover = 0.0
            cover_display = "0.0 d (no demand)"
            stockout_risk = False
            slow_moving = False

        target_stock = daily_demand * (lead_time + buffer_days)
        raw_reorder = max(0.0, target_stock - current_stock)

        if slow_moving or raw_reorder <= 1e-9:
            reorder_qty = 0
        else:
            reorder_qty = int(math.ceil(raw_reorder - 1e-9))

        if stockout_risk:
            status = "Stockout Risk"
        elif slow_moving:
            status = "Slow-Moving"
        elif daily_demand == 0 and current_stock == 0:
            status = "No Demand"
        else:
            status = "Healthy"

        rows.append(
            {
                "product": product,
                "status": status,
                "current_stock": current_stock,
                "daily_demand": round(daily_demand, 2),
                "lead_time_days": lead_time,
                "days_of_cover": round(days_of_cover, 2) if np.isfinite(days_of_cover) else np.inf,
                "days_of_cover_display": cover_display,
                "stockout_risk": bool(stockout_risk),
                "slow_moving": bool(slow_moving),
                "target_stock": round(target_stock, 1),
                "reorder_qty_raw": round(raw_reorder, 2) if not slow_moving else 0.0,
                "reorder_qty": reorder_qty,
            }
        )

    status_rank = {
        "Stockout Risk": 0,
        "Healthy": 1,
        "No Demand": 2,
        "Slow-Moving": 3,
    }
    inv_df = pd.DataFrame(rows)
    inv_df["_rank"] = inv_df["status"].map(status_rank).fillna(9)
    inv_df = (
        inv_df.sort_values(
            ["_rank", "days_of_cover", "reorder_qty", "product"],
            ascending=[True, True, False, True],
        )
        .drop(columns=["_rank"])
        .reset_index(drop=True)
    )

    return InventoryResult(
        inventory_df=inv_df,
        total_products=len(inv_df),
        stockout_risk_count=int(inv_df["stockout_risk"].sum()),
        slow_moving_count=int(inv_df["slow_moving"].sum()),
        reorder_needed_count=int((inv_df["reorder_qty"] > 0).sum()),
        total_reorder_units=int(inv_df["reorder_qty"].sum()),
        is_short_history=fc.is_short_history,
        short_history_note=fc.short_history_note,
        history_days=fc.num_history_days,
        lookback_days=fc.lookback_days,
    )
