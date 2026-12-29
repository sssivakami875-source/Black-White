"""Demand forecasting and holdout backtest module for SmartStock AI.

Forecasting method:
- For each product, build a continuous daily unit-sales series over the observed
  date span, filling any missing dates with 0 units sold.
- To forecast each of the next 7 days, average the units sold on the same weekday
  across the last 4 weeks (the 28-day window ending on the latest history date),
  counting missing days as zero.
- Short-history fallback:
  - If 1–3 occurrences of that weekday exist in the available history (7–27 days),
    average over the available occurrences instead of dividing by 4.
  - If the weekday never appeared in the history (< 7 days), fall back safely to
    the product's overall observed daily average.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

_WEEKDAY_SHORT: dict[int, str] = {
    0: "Mon",
    1: "Tue",
    2: "Wed",
    3: "Thu",
    4: "Fri",
    5: "Sat",
    6: "Sun",
}


@dataclass(frozen=True)
class ForecastResult:
    """Output bundle for next-N-day per-product forecasts."""

    forecast_df: pd.DataFrame
    product_summary_df: pd.DataFrame
    total_next_units: float
    total_next_revenue: float
    history_start: pd.Timestamp | None
    history_end: pd.Timestamp | None
    lookback_start: pd.Timestamp | None
    lookback_end: pd.Timestamp | None
    num_history_days: int
    lookback_days: int
    weeks_in_lookback: int
    is_short_history: bool
    short_history_note: str | None


@dataclass(frozen=True)
class BacktestResult:
    """Holdout comparison between actual and predicted sales for the last N days."""

    available: bool
    message: str | None
    daily_comparison_df: pd.DataFrame
    total_daily_df: pd.DataFrame
    product_metrics_df: pd.DataFrame
    overall_actual_total: int
    overall_predicted_total: float
    overall_diff: float
    overall_mae_per_product_day: float
    overall_mae_daily_total: float
    overall_wape_pct: float | None
    train_start: pd.Timestamp | None
    train_end: pd.Timestamp | None
    holdout_start: pd.Timestamp | None
    holdout_end: pd.Timestamp | None
    train_days: int
    train_lookback_days: int
    train_weeks_in_lookback: int


def _build_continuous_daily_matrix(
    df: pd.DataFrame,
    products: list[str] | None = None,
) -> tuple[pd.DataFrame, list[str], pd.Timestamp, pd.Timestamp]:
    """Build daily units DataFrame indexed by continuous dates, missing days filled with 0."""
    global_start = df["date"].min()
    global_end = df["date"].max()
    all_products = sorted(products) if products is not None else sorted(df["product"].unique().tolist())

    full_dates = pd.date_range(global_start, global_end, freq="D")
    daily_units = (
        df.groupby(["date", "product"])["quantity"]
        .sum()
        .unstack(fill_value=0)
        .reindex(index=full_dates, fill_value=0)
        .reindex(columns=all_products, fill_value=0)
    )
    return daily_units, all_products, global_start, global_end


def _compute_latest_prices(df: pd.DataFrame, products: list[str]) -> dict[str, float]:
    """Return latest observed unit_price per product (for predicted revenue estimates)."""
    latest = df.groupby("product")["unit_price"].last().to_dict()
    return {p: float(latest.get(p, 0.0)) for p in products}


def _forecast_from_matrix(
    daily_units: pd.DataFrame,
    products: list[str],
    prices: dict[str, float],
    horizon_days: int = 7,
    lookback_weeks: int = 4,
) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp, int]:
    """Generate per-product forecasts from a continuous daily units matrix."""
    history_end = daily_units.index.max()
    lookback_window = lookback_weeks * 7
    lookback_start = max(daily_units.index.min(), history_end - pd.Timedelta(days=lookback_window - 1))
    lookback_df = daily_units.loc[lookback_start:history_end]
    lookback_days = len(lookback_df)
    lookback_weekdays = lookback_df.index.dayofweek

    forecast_dates = pd.date_range(history_end + pd.Timedelta(days=1), periods=horizon_days, freq="D")
    rows: list[dict[str, object]] = []

    for fdate in forecast_dates:
        wd = int(fdate.dayofweek)
        same_wd_df = lookback_df.loc[lookback_weekdays == wd]
        occurrences = len(same_wd_df)

        for product in products:
            if occurrences > 0:
                pred_units = float(same_wd_df[product].mean())
                if occurrences >= lookback_weeks:
                    method = f"Same-weekday avg ({occurrences} wks)"
                else:
                    method = f"Same-weekday avg ({occurrences} wk{'s' if occurrences > 1 else ''}, short history)"
            else:
                pred_units = float(lookback_df[product].mean())
                method = f"Overall daily avg ({lookback_days}d fallback)"

            pred_units = max(0.0, pred_units)
            rows.append(
                {
                    "date": fdate,
                    "weekday": fdate.day_name(),
                    "weekday_short": _WEEKDAY_SHORT[wd],
                    "product": product,
                    "predicted_units": round(pred_units, 2),
                    "predicted_revenue": round(pred_units * prices.get(product, 0.0), 2),
                    "occurrences_used": occurrences,
                    "method": method,
                }
            )

    forecast_df = pd.DataFrame(rows)
    return forecast_df, lookback_start, history_end, lookback_days


def forecast_next_7_days(
    df: pd.DataFrame,
    horizon_days: int = 7,
    lookback_weeks: int = 4,
) -> ForecastResult:
    """Forecast the next 7 days per product using the same-weekday average of the last 4 weeks."""
    if df.empty:
        empty_fc = pd.DataFrame(
            columns=[
                "date",
                "weekday",
                "weekday_short",
                "product",
                "predicted_units",
                "predicted_revenue",
                "occurrences_used",
                "method",
            ]
        )
        empty_sum = pd.DataFrame(
            columns=[
                "product",
                "avg_daily_forecast",
                "next_7d_units",
                "next_7d_revenue",
                "last_7d_actual_units",
                "change_vs_last_7d_pct",
                "min_weekday_samples",
                "method",
            ]
        )
        return ForecastResult(
            forecast_df=empty_fc,
            product_summary_df=empty_sum,
            total_next_units=0.0,
            total_next_revenue=0.0,
            history_start=None,
            history_end=None,
            lookback_start=None,
            lookback_end=None,
            num_history_days=0,
            lookback_days=0,
            weeks_in_lookback=0,
            is_short_history=True,
            short_history_note="No sales data available to generate a forecast.",
        )

    daily_units, products, history_start, history_end = _build_continuous_daily_matrix(df)
    prices = _compute_latest_prices(df, products)
    num_history_days = len(daily_units)

    forecast_df, lookback_start, lookback_end, lookback_days = _forecast_from_matrix(
        daily_units=daily_units,
        products=products,
        prices=prices,
        horizon_days=horizon_days,
        lookback_weeks=lookback_weeks,
    )
    weeks_in_lookback = lookback_days // 7
    is_short_history = num_history_days < (lookback_weeks * 7)

    short_history_note: str | None = None
    if num_history_days < 7:
        short_history_note = (
            f"Only {num_history_days} day(s) of history available (less than 1 week). "
            "Missing weekdays fall back to each product's overall observed daily average."
        )
    elif is_short_history:
        short_history_note = (
            f"Only {num_history_days} day(s) ({weeks_in_lookback} full week(s)) of history available "
            f"instead of the full {lookback_weeks * 7}-day window. Same-weekday averages use the "
            "available occurrences only (missing days within the span still count as 0)."
        )

    # Recent 7-day actuals for comparison (uses available trailing days up to 7).
    recent_window_start = max(history_start, history_end - pd.Timedelta(days=6))
    recent_7d = daily_units.loc[recent_window_start:history_end].sum()

    # Build per-product summary
    summary_rows: list[dict[str, object]] = []
    for product in products:
        p_fc = forecast_df.loc[forecast_df["product"] == product]
        next_units = float(p_fc["predicted_units"].sum())
        next_rev = float(p_fc["predicted_revenue"].sum())
        avg_daily = next_units / horizon_days if horizon_days > 0 else 0.0
        last_7d_actual = int(recent_7d.get(product, 0))
        min_samples = int(p_fc["occurrences_used"].min()) if not p_fc.empty else 0

        if num_history_days >= 7 and last_7d_actual > 0:
            change_pct: float | None = round(((next_units - last_7d_actual) / last_7d_actual) * 100.0, 1)
        else:
            change_pct = None

        if min_samples >= lookback_weeks:
            method_label = f"{lookback_weeks}-wk same-weekday avg"
        elif min_samples >= 1:
            method_label = f"{min_samples}-wk same-weekday avg"
        else:
            method_label = "Overall daily avg (fallback)"

        summary_rows.append(
            {
                "product": product,
                "avg_daily_forecast": round(avg_daily, 2),
                "next_7d_units": round(next_units, 1),
                "next_7d_revenue": round(next_rev, 2),
                "last_7d_actual_units": last_7d_actual,
                "change_vs_last_7d_pct": change_pct,
                "min_weekday_samples": min_samples,
                "method": method_label,
            }
        )

    product_summary_df = (
        pd.DataFrame(summary_rows)
        .sort_values(["next_7d_units", "product"], ascending=[False, True])
        .reset_index(drop=True)
    )

    return ForecastResult(
        forecast_df=forecast_df,
        product_summary_df=product_summary_df,
        total_next_units=round(float(forecast_df["predicted_units"].sum()), 1),
        total_next_revenue=round(float(forecast_df["predicted_revenue"].sum()), 2),
        history_start=history_start,
        history_end=history_end,
        lookback_start=lookback_start,
        lookback_end=lookback_end,
        num_history_days=num_history_days,
        lookback_days=lookback_days,
        weeks_in_lookback=weeks_in_lookback,
        is_short_history=is_short_history,
        short_history_note=short_history_note,
    )


def _safe_wape(abs_error_sum: float, actual_sum: float) -> float | None:
    """Compute Weighted Absolute Percentage Error (safe when actual sum is 0)."""
    if actual_sum <= 0:
        return None
    return round((abs_error_sum / actual_sum) * 100.0, 1)


def backtest_last_7_days(
    df: pd.DataFrame,
    holdout_days: int = 7,
    lookback_weeks: int = 4,
) -> BacktestResult:
    """Hide the last 7 days from the model and compare predicted vs actual units."""
    empty_daily = pd.DataFrame(
        columns=[
            "date",
            "weekday",
            "product",
            "actual_units",
            "predicted_units",
            "error",
            "abs_error",
            "occurrences_used",
            "method",
        ]
    )
    empty_total = pd.DataFrame(
        columns=["date", "weekday", "actual_units", "predicted_units", "error", "abs_error"]
    )
    empty_prod = pd.DataFrame(
        columns=["product", "actual_total", "predicted_total", "diff", "mae", "wape_pct"]
    )

    if df.empty:
        return BacktestResult(
            available=False,
            message="No sales data available for holdout validation.",
            daily_comparison_df=empty_daily,
            total_daily_df=empty_total,
            product_metrics_df=empty_prod,
            overall_actual_total=0,
            overall_predicted_total=0.0,
            overall_diff=0.0,
            overall_mae_per_product_day=0.0,
            overall_mae_daily_total=0.0,
            overall_wape_pct=None,
            train_start=None,
            train_end=None,
            holdout_start=None,
            holdout_end=None,
            train_days=0,
            train_lookback_days=0,
            train_weeks_in_lookback=0,
        )

    daily_units, products, history_start, history_end = _build_continuous_daily_matrix(df)
    num_days = len(daily_units)

    if num_days < holdout_days + 1:
        return BacktestResult(
            available=False,
            message=(
                f"Holdout validation requires at least {holdout_days + 1} calendar days "
                f"(found {num_days}). Upload a longer history to compare predicted vs actual "
                f"for the last {holdout_days} hidden days."
            ),
            daily_comparison_df=empty_daily,
            total_daily_df=empty_total,
            product_metrics_df=empty_prod,
            overall_actual_total=0,
            overall_predicted_total=0.0,
            overall_diff=0.0,
            overall_mae_per_product_day=0.0,
            overall_mae_daily_total=0.0,
            overall_wape_pct=None,
            train_start=history_start,
            train_end=None,
            holdout_start=None,
            holdout_end=history_end,
            train_days=0,
            train_lookback_days=0,
            train_weeks_in_lookback=0,
        )

    train_matrix = daily_units.iloc[:-holdout_days]
    actual_matrix = daily_units.iloc[-holdout_days:]
    train_start = train_matrix.index.min()
    train_end = train_matrix.index.max()
    holdout_start = actual_matrix.index.min()
    holdout_end = actual_matrix.index.max()
    train_days = len(train_matrix)

    # Strictly train on pre-holdout rows only.
    train_prices = _compute_latest_prices(df.loc[df["date"] <= train_end], products)
    pred_df, _, _, train_lookback_days = _forecast_from_matrix(
        daily_units=train_matrix,
        products=products,
        prices=train_prices,
        horizon_days=holdout_days,
        lookback_weeks=lookback_weeks,
    )
    train_weeks = train_lookback_days // 7

    # Join actuals onto predicted holdout rows.
    actual_long = (
        actual_matrix.reset_index()
        .rename(columns={"index": "date"})
        .melt(id_vars="date", var_name="product", value_name="actual_units")
    )
    comparison = pred_df.merge(actual_long, on=["date", "product"], how="left")
    comparison["actual_units"] = comparison["actual_units"].fillna(0).astype("int64")
    comparison["error"] = (comparison["predicted_units"] - comparison["actual_units"]).round(2)
    comparison["abs_error"] = comparison["error"].abs().round(2)
    comparison = comparison[
        [
            "date",
            "weekday",
            "product",
            "actual_units",
            "predicted_units",
            "error",
            "abs_error",
            "occurrences_used",
            "method",
        ]
    ].sort_values(["date", "product"]).reset_index(drop=True)

    # Aggregate daily totals across all products
    total_daily = (
        comparison.groupby(["date", "weekday"], as_index=False)
        .agg(
            actual_units=("actual_units", "sum"),
            predicted_units=("predicted_units", "sum"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    total_daily["predicted_units"] = total_daily["predicted_units"].round(2)
    total_daily["error"] = (total_daily["predicted_units"] - total_daily["actual_units"]).round(2)
    total_daily["abs_error"] = total_daily["error"].abs().round(2)

    # Per-product accuracy metrics
    prod_rows: list[dict[str, object]] = []
    for product in products:
        grp = comparison.loc[comparison["product"] == product]
        actual_sum = int(grp["actual_units"].sum())
        pred_sum = float(grp["predicted_units"].sum())
        abs_err_sum = float(grp["abs_error"].sum())
        prod_rows.append(
            {
                "product": product,
                "actual_total": actual_sum,
                "predicted_total": round(pred_sum, 1),
                "diff": round(pred_sum - actual_sum, 1),
                "mae": round(float(grp["abs_error"].mean()), 2),
                "wape_pct": _safe_wape(abs_err_sum, float(actual_sum)),
            }
        )
    product_metrics_df = (
        pd.DataFrame(prod_rows)
        .sort_values(["actual_total", "product"], ascending=[False, True])
        .reset_index(drop=True)
    )

    overall_actual = int(comparison["actual_units"].sum())
    overall_pred = round(float(comparison["predicted_units"].sum()), 1)
    overall_abs_err = float(comparison["abs_error"].sum())

    note: str | None = None
    if train_lookback_days < lookback_weeks * 7:
        note = (
            f"Only {train_days} pre-holdout day(s) ({train_weeks} full week(s)) were available "
            f"after hiding the last {holdout_days} days, so the backtest used fewer than "
            f"{lookback_weeks} weeks per weekday."
        )

    return BacktestResult(
        available=True,
        message=note,
        daily_comparison_df=comparison,
        total_daily_df=total_daily,
        product_metrics_df=product_metrics_df,
        overall_actual_total=overall_actual,
        overall_predicted_total=overall_pred,
        overall_diff=round(overall_pred - overall_actual, 1),
        overall_mae_per_product_day=round(float(comparison["abs_error"].mean()), 2),
        overall_mae_daily_total=round(float(total_daily["abs_error"].mean()), 2),
        overall_wape_pct=_safe_wape(overall_abs_err, float(overall_actual)),
        train_start=train_start,
        train_end=train_end,
        holdout_start=holdout_start,
        holdout_end=holdout_end,
        train_days=train_days,
        train_lookback_days=train_lookback_days,
        train_weeks_in_lookback=train_weeks,
    )
