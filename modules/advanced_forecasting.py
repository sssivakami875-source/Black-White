"""Advanced per-product 7-day forecasting with rolling model selection.

Completely separate from `modules/forecasting.py` so existing Forecast,
Inventory, Reorder, and Recommendation calculations remain unchanged.

Methods compared (ordered simplest -> most complex):
1. 7-day moving average
2. Weekday average of the last 4 weeks (28 days)
3. scikit-learn Ridge regression (trend, weekday one-hot, lag 1, lag 7, prev 7d mean)

Leakage prevention:
- The final 7 calendar days are held out completely and never used to select
  or tune a method.
- Rolling 7-day backtest windows (up to 4) run strictly on earlier data.
- Each prediction uses only strictly earlier observations (Ridge uses recursive
  multi-step predictions and a scaler fitted strictly on the training split).
- Lowest average rolling MAE wins; if another method is within 5% of the best
  MAE, the simpler method is selected.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

MIN_HISTORY_DAYS = 42
HORIZON_DAYS = 7
MAX_ROLLING_WINDOWS = 4
MIN_TRAIN_DAYS = 14
SIMPLICITY_TOLERANCE = 0.05
BOOTSTRAP_RUNS = 1000
BOOTSTRAP_SEED = 42

METHOD_MA7 = "7-day moving average"
METHOD_WEEKDAY4 = "Weekday avg (last 4 weeks)"
METHOD_RIDGE = "Ridge regression"

# Ordered from simplest to most complex for the 5% tie-breaker rule.
METHODS_ORDERED: list[str] = [METHOD_MA7, METHOD_WEEKDAY4, METHOD_RIDGE]


@dataclass(frozen=True)
class AdvancedForecastResult:
    """Result bundle for one product's advanced forecast analysis."""

    available: bool
    message: str | None
    product: str
    history_days: int
    current_stock: int
    lead_time_days: int
    # Backtest comparison across the 3 methods (rolling windows strictly before final 7 days)
    method_comparison_df: pd.DataFrame
    rolling_window_count: int
    selected_method: str | None
    selected_rolling_mae: float | None
    selection_reason: str | None
    # Untouched final 7-day holdout evaluation for the selected method
    final_7d_mae: float | None
    final_7d_df: pd.DataFrame
    # Next 7-day forecast with empirical 80% range from backtest errors
    future_7d_df: pd.DataFrame
    future_7d_total: float
    # Stockout chance during lead time (block bootstrap of consecutive backtest errors)
    stockout_available: bool
    stockout_chance_pct: float | None
    stockout_note: str | None
    sim_median_lt_demand: float | None
    sim_p90_lt_demand: float | None
    suggested_action: str
    # Extra recent actuals for plotting context
    recent_actuals_df: pd.DataFrame
    all_zero_sales: bool


def _build_product_daily_series(
    df: pd.DataFrame,
    product: str,
) -> tuple[pd.Series, int, int]:
    """Return continuous daily unit series (missing days = 0), latest stock, and lead time."""
    global_start = df["date"].min()
    global_end = df["date"].max()
    full_dates = pd.date_range(global_start, global_end, freq="D")

    prod_df = df.loc[df["product"] == product]
    daily = (
        prod_df.groupby("date")["quantity"]
        .sum()
        .reindex(full_dates, fill_value=0)
        .astype("float64")
    )
    if prod_df.empty:
        return daily, 0, 0
    latest_row = prod_df.iloc[-1]
    return daily, int(latest_row["stock"]), int(latest_row["lead_time_days"])


def _predict_ma7(train: pd.Series, horizon: int = HORIZON_DAYS) -> np.ndarray:
    """Forecast constant level equal to the mean of the last 7 training days."""
    window = train.iloc[-7:] if len(train) >= 7 else train
    level = max(0.0, float(window.mean())) if len(window) > 0 else 0.0
    return np.full(horizon, level, dtype="float64")


def _predict_weekday4(
    train: pd.Series,
    future_dates: pd.DatetimeIndex,
) -> np.ndarray:
    """Forecast each day using the same-weekday average of the last 28 training days."""
    lookback = train.iloc[-28:] if len(train) >= 28 else train
    fallback = max(0.0, float(lookback.mean())) if len(lookback) > 0 else 0.0
    weekdays = lookback.index.dayofweek

    preds = np.empty(len(future_dates), dtype="float64")
    for i, fdate in enumerate(future_dates):
        same_wd = lookback.loc[weekdays == fdate.dayofweek]
        val = float(same_wd.mean()) if len(same_wd) > 0 else fallback
        preds[i] = max(0.0, val)
    return preds


def _make_ridge_features(
    day_idx: int,
    weekday: int,
    history_buf: list[float],
) -> np.ndarray:
    """Build single-row Ridge feature vector strictly from prior observations."""
    lag_1 = history_buf[day_idx - 1]
    lag_7 = history_buf[day_idx - 7]
    prev_7_mean = float(np.mean(history_buf[day_idx - 7 : day_idx]))
    wd_one_hot = [1.0 if weekday == wd else 0.0 for wd in range(1, 7)]
    return np.array([float(day_idx), *wd_one_hot, lag_1, lag_7, prev_7_mean], dtype="float64")


def _predict_ridge(
    train: pd.Series,
    future_dates: pd.DatetimeIndex,
) -> np.ndarray:
    """Fit Ridge regression strictly on `train` and recursively predict `future_dates`."""
    values = train.to_numpy(dtype="float64")
    n = len(values)

    # Constant or zero-sales series: return clipped last value safely.
    if n < 10 or float(np.std(values)) < 1e-12:
        level = max(0.0, float(values[-1])) if n > 0 else 0.0
        return np.full(len(future_dates), level, dtype="float64")

    x_rows: list[np.ndarray] = []
    y_rows: list[float] = []
    history_list = values.tolist()
    train_weekdays = train.index.dayofweek

    for t in range(7, n):
        x_rows.append(_make_ridge_features(t, int(train_weekdays[t]), history_list))
        y_rows.append(values[t])

    x_train = np.vstack(x_rows)
    y_train = np.asarray(y_rows, dtype="float64")

    scaler = StandardScaler()
    x_train_scaled = scaler.fit_transform(x_train)
    model = Ridge(alpha=10.0)
    model.fit(x_train_scaled, y_train)

    # Recursive multi-step forecast — uses only earlier observations and earlier predictions.
    buf = history_list.copy()
    preds = np.empty(len(future_dates), dtype="float64")
    for h, fdate in enumerate(future_dates):
        day_idx = n + h
        x_next = _make_ridge_features(day_idx, int(fdate.dayofweek), buf).reshape(1, -1)
        x_next_scaled = scaler.transform(x_next)
        pred_val = max(0.0, float(model.predict(x_next_scaled)[0]))
        preds[h] = pred_val
        buf.append(pred_val)
    return preds


def _predict_with_method(
    method: str,
    train: pd.Series,
    future_dates: pd.DatetimeIndex,
) -> np.ndarray:
    """Dispatch prediction to one of the three supported methods."""
    if method == METHOD_MA7:
        return _predict_ma7(train, len(future_dates))
    if method == METHOD_WEEKDAY4:
        return _predict_weekday4(train, future_dates)
    if method == METHOD_RIDGE:
        return _predict_ridge(train, future_dates)
    raise ValueError(f"Unknown forecasting method: {method}")


def _build_rolling_windows(dev_length: int) -> list[tuple[int, int]]:
    """Return chronological (val_start, val_end) 7-day rolling windows strictly inside `dev`."""
    windows: list[tuple[int, int]] = []
    for k in range(1, MAX_ROLLING_WINDOWS + 1):
        val_end = dev_length - (k - 1) * HORIZON_DAYS
        val_start = val_end - HORIZON_DAYS
        if val_start < MIN_TRAIN_DAYS:
            break
        windows.append((val_start, val_end))
    windows.reverse()
    return windows


def _select_best_method(avg_maes: dict[str, float]) -> tuple[str, str]:
    """Pick lowest MAE; if another method is within 5%, pick the simpler one."""
    best_mae = min(avg_maes.values())
    if best_mae <= 1e-12:
        eligible = [m for m in METHODS_ORDERED if avg_maes[m] <= 1e-12]
        chosen = eligible[0]
        raw_best = min(avg_maes, key=lambda m: avg_maes[m])
        if chosen == raw_best:
            return chosen, f"Tied at 0.00 MAE; picked simplest method ({chosen})."
        return chosen, f"Within 5% of best MAE; picked simpler method ({chosen})."

    threshold = best_mae * (1.0 + SIMPLICITY_TOLERANCE)
    raw_best = min(avg_maes, key=lambda m: avg_maes[m])
    eligible = [m for m in METHODS_ORDERED if avg_maes[m] <= threshold + 1e-12]
    chosen = eligible[0]
    if chosen == raw_best:
        return chosen, f"Lowest average rolling MAE ({avg_maes[chosen]:.2f})."
    return (
        chosen,
        f"MAE {avg_maes[chosen]:.2f} is within 5% of best ({raw_best}: {best_mae:.2f}), "
        "so the simpler method was selected.",
    )


def _estimate_stockout_chance(
    future_preds: np.ndarray,
    error_blocks: list[np.ndarray],
    current_stock: int,
    lead_time_days: int,
) -> tuple[bool, float | None, str, float | None, float | None]:
    """Block-bootstrap consecutive backtest errors (1,000 runs, fixed seed)."""
    if lead_time_days > HORIZON_DAYS:
        return (
            False,
            None,
            (
                f"Stockout chance is unavailable because lead time ({lead_time_days} days) "
                f"is longer than the {HORIZON_DAYS}-day forecast horizon."
            ),
            None,
            None,
        )
    if lead_time_days <= 0:
        return (
            True,
            0.0,
            "Lead time is 0 days (instant replenishment assumed).",
            0.0,
            0.0,
        )
    if not error_blocks:
        return (
            False,
            None,
            "Stockout chance is unavailable because no backtest error blocks were generated.",
            None,
            None,
        )

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    n_blocks = len(error_blocks)
    max_offset = HORIZON_DAYS - lead_time_days  # inclusive upper bound for consecutive slice
    base_lt_preds = future_preds[:lead_time_days]

    sim_totals = np.empty(BOOTSTRAP_RUNS, dtype="float64")
    for i in range(BOOTSTRAP_RUNS):
        block = error_blocks[int(rng.integers(0, n_blocks))]
        offset = int(rng.integers(0, max_offset + 1))
        err_slice = block[offset : offset + lead_time_days]
        sim_daily = np.maximum(0.0, base_lt_preds + err_slice)
        sim_totals[i] = float(sim_daily.sum())

    stockout_pct = float(np.mean(sim_totals > current_stock) * 100.0)
    median_demand = float(np.median(sim_totals))
    p90_demand = float(np.quantile(sim_totals, 0.90))
    note = (
        f"Estimated from {BOOTSTRAP_RUNS:,} simulated {lead_time_days}-day demand runs "
        f"(fixed seed {BOOTSTRAP_SEED}) resampling consecutive backtest errors."
    )
    return True, round(stockout_pct, 1), note, round(median_demand, 1), round(p90_demand, 1)


def _build_suggested_action(
    stockout_available: bool,
    stockout_chance_pct: float | None,
    future_7d_total: float,
    current_stock: int,
    lead_time_days: int,
) -> str:
    """Return a concise one-line suggested action based on estimated risk."""
    if not stockout_available or stockout_chance_pct is None:
        return (
            f"Review stock manually — lead time ({lead_time_days} d) exceeds the 7-day forecast."
        )
    if stockout_chance_pct >= 50.0:
        return (
            f"High estimated stockout chance ({stockout_chance_pct:.0f}%) — prioritize reordering now."
        )
    if stockout_chance_pct >= 20.0:
        return (
            f"Moderate estimated stockout chance ({stockout_chance_pct:.0f}%) — consider reordering soon."
        )
    if future_7d_total <= 1e-9 and current_stock > 0:
        return (
            "Zero estimated demand over the next 7 days — hold off on reordering and review stock."
        )
    return (
        f"Low estimated stockout chance ({stockout_chance_pct:.0f}%) — continue regular monitoring."
    )


def run_advanced_forecast(df: pd.DataFrame, product: str) -> AdvancedForecastResult:
    """Run rolling method selection, final 7-day test, future forecast, and stockout simulation."""
    empty_df = pd.DataFrame()
    if df.empty or product not in set(df["product"].unique()):
        return AdvancedForecastResult(
            available=False,
            message="No sales data found for the selected product.",
            product=product,
            history_days=0,
            current_stock=0,
            lead_time_days=0,
            method_comparison_df=empty_df,
            rolling_window_count=0,
            selected_method=None,
            selected_rolling_mae=None,
            selection_reason=None,
            final_7d_mae=None,
            final_7d_df=empty_df,
            future_7d_df=empty_df,
            future_7d_total=0.0,
            stockout_available=False,
            stockout_chance_pct=None,
            stockout_note=None,
            sim_median_lt_demand=None,
            sim_p90_lt_demand=None,
            suggested_action="Upload valid sales data to see an estimated action.",
            recent_actuals_df=empty_df,
            all_zero_sales=True,
        )

    series, current_stock, lead_time_days = _build_product_daily_series(df, product)
    history_days = len(series)
    all_zero = bool(float(series.sum()) == 0.0)

    if history_days < MIN_HISTORY_DAYS:
        return AdvancedForecastResult(
            available=False,
            message=(
                f"Advanced Forecast requires at least {MIN_HISTORY_DAYS} calendar days of history "
                f"(found {history_days}). Upload a longer dataset to compare all 3 methods with "
                "rolling backtests and a separate final 7-day test."
            ),
            product=product,
            history_days=history_days,
            current_stock=current_stock,
            lead_time_days=lead_time_days,
            method_comparison_df=empty_df,
            rolling_window_count=0,
            selected_method=None,
            selected_rolling_mae=None,
            selection_reason=None,
            final_7d_mae=None,
            final_7d_df=empty_df,
            future_7d_df=empty_df,
            future_7d_total=0.0,
            stockout_available=False,
            stockout_chance_pct=None,
            stockout_note=None,
            sim_median_lt_demand=None,
            sim_p90_lt_demand=None,
            suggested_action=f"Add at least {MIN_HISTORY_DAYS - history_days} more day(s) of history.",
            recent_actuals_df=empty_df,
            all_zero_sales=all_zero,
        )

    # Strictly hold out final 7 days — NEVER passed to rolling selection or tuning.
    dev_series = series.iloc[:-HORIZON_DAYS]
    final_test_series = series.iloc[-HORIZON_DAYS:]
    rolling_windows = _build_rolling_windows(len(dev_series))

    method_window_maes: dict[str, list[float]] = {m: [] for m in METHODS_ORDERED}
    method_error_blocks: dict[str, list[np.ndarray]] = {m: [] for m in METHODS_ORDERED}

    for val_start, val_end in rolling_windows:
        train_slice = dev_series.iloc[:val_start]
        val_slice = dev_series.iloc[val_start:val_end]
        for method in METHODS_ORDERED:
            preds = _predict_with_method(method, train_slice, val_slice.index)
            errors = val_slice.to_numpy(dtype="float64") - preds
            method_window_maes[method].append(float(np.mean(np.abs(errors))))
            method_error_blocks[method].append(errors)

    avg_maes = {m: float(np.mean(method_window_maes[m])) for m in METHODS_ORDERED}
    selected_method, selection_reason = _select_best_method(avg_maes)

    # Build comparison table
    comp_rows: list[dict[str, object]] = []
    for idx, method in enumerate(METHODS_ORDERED, start=1):
        comp_rows.append(
            {
                "Method": method,
                "Complexity": idx,
                "Avg Rolling MAE (units/d)": round(avg_maes[method], 2),
                "Windows": len(method_window_maes[method]),
                "Selected": method == selected_method,
            }
        )
    method_comparison_df = pd.DataFrame(comp_rows)

    # Evaluate selected method ONCE on the untouched final 7 days (trained strictly on dev_series).
    final_preds = _predict_with_method(selected_method, dev_series, final_test_series.index)
    final_actuals = final_test_series.to_numpy(dtype="float64")
    final_errors = final_actuals - final_preds
    final_7d_mae = float(np.mean(np.abs(final_errors)))

    final_7d_df = pd.DataFrame(
        {
            "date": final_test_series.index,
            "weekday": final_test_series.index.day_name(),
            "actual_units": np.round(final_actuals, 2),
            "predicted_units": np.round(final_preds, 2),
            "error": np.round(final_errors, 2),
        }
    )

    # Fit selected method on full observed history to forecast the next 7 days (always >= 0).
    last_date = series.index.max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=HORIZON_DAYS, freq="D")
    future_preds = np.maximum(0.0, _predict_with_method(selected_method, series, future_dates))

    # Empirical 80% range & block bootstrap use strictly out-of-sample backtest errors
    # (rolling windows + untouched final 7-day errors — all historical relative to next 7 days).
    all_error_blocks = [*method_error_blocks[selected_method], final_errors]
    all_residuals = np.concatenate(all_error_blocks)
    q10 = float(np.quantile(all_residuals, 0.10))
    q90 = float(np.quantile(all_residuals, 0.90))

    lower_80 = np.maximum(0.0, future_preds + q10)
    upper_80 = np.maximum(lower_80, future_preds + q90)

    future_7d_df = pd.DataFrame(
        {
            "date": future_dates,
            "weekday": future_dates.day_name(),
            "predicted_units": np.round(future_preds, 2),
            "lower_80": np.round(lower_80, 2),
            "upper_80": np.round(upper_80, 2),
        }
    )
    future_7d_total = round(float(future_preds.sum()), 1)

    stockout_avail, stockout_pct, stockout_note, med_lt, p90_lt = _estimate_stockout_chance(
        future_preds=future_preds,
        error_blocks=all_error_blocks,
        current_stock=current_stock,
        lead_time_days=lead_time_days,
    )
    action = _build_suggested_action(
        stockout_available=stockout_avail,
        stockout_chance_pct=stockout_pct,
        future_7d_total=future_7d_total,
        current_stock=current_stock,
        lead_time_days=lead_time_days,
    )

    recent_slice = series.iloc[-28:]
    recent_actuals_df = pd.DataFrame(
        {
            "date": recent_slice.index,
            "actual_units": recent_slice.to_numpy(dtype="float64"),
        }
    )

    return AdvancedForecastResult(
        available=True,
        message=None,
        product=product,
        history_days=history_days,
        current_stock=current_stock,
        lead_time_days=lead_time_days,
        method_comparison_df=method_comparison_df,
        rolling_window_count=len(rolling_windows),
        selected_method=selected_method,
        selected_rolling_mae=round(avg_maes[selected_method], 2),
        selection_reason=selection_reason,
        final_7d_mae=round(final_7d_mae, 2),
        final_7d_df=final_7d_df,
        future_7d_df=future_7d_df,
        future_7d_total=future_7d_total,
        stockout_available=stockout_avail,
        stockout_chance_pct=stockout_pct,
        stockout_note=stockout_note,
        sim_median_lt_demand=med_lt,
        sim_p90_lt_demand=p90_lt,
        suggested_action=action,
        recent_actuals_df=recent_actuals_df,
        all_zero_sales=all_zero,
    )

