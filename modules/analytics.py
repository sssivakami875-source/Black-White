"""Data loading, strict CSV validation, and core sales analytics for SmartStock AI."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, TextIO

import numpy as np
import pandas as pd

REQUIRED_COLUMNS: list[str] = [
    "date",
    "product",
    "quantity",
    "unit_price",
    "stock",
    "lead_time_days",
]

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WEEKDAY_ORDER: list[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


class DataValidationError(Exception):
    """Raised when an uploaded or local CSV fails schema or value validation."""

    def __init__(self, errors: list[str], warnings: list[str] | None = None) -> None:
        self.errors = errors
        self.warnings = warnings or []
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class SalesKPIs:
    """High-level sales metrics for a filtered dataset."""

    total_revenue: float
    total_units: int
    avg_daily_revenue: float
    avg_daily_units: float
    weighted_avg_price: float
    num_days: int
    active_days: int
    num_products: int
    revenue_delta_pct: float | None
    units_delta_pct: float | None


def _format_row_examples(row_numbers: list[int], values: list[Any], limit: int = 5) -> str:
    """Format offending CSV row numbers (1-based, including header) concisely."""
    pairs = [f"row {row} ('{val}')" for row, val in zip(row_numbers[:limit], values[:limit])]
    extra = len(row_numbers) - limit
    suffix = f", and {extra} more" if extra > 0 else ""
    return ", ".join(pairs) + suffix


def _read_raw_csv(source: str | Path | BinaryIO | TextIO) -> pd.DataFrame:
    """Read raw CSV content as strings so validation can pinpoint exact bad inputs."""
    try:
        if isinstance(source, (str, Path)):
            return pd.read_csv(
                source,
                dtype=str,
                keep_default_na=False,
                encoding="utf-8-sig",
            )

        if hasattr(source, "seek"):
            source.seek(0)

        raw_bytes = source.read()
        if isinstance(raw_bytes, str):
            text = raw_bytes
        elif isinstance(raw_bytes, bytes):
            if not raw_bytes.strip():
                raise DataValidationError(["The uploaded CSV file is empty."])
            try:
                text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise DataValidationError(
                    [
                        "Could not read the file as UTF-8 text. Please export the CSV with UTF-8 encoding."
                    ]
                ) from exc
        else:
            raise DataValidationError(["Unsupported file input type."])

        if not text.strip():
            raise DataValidationError(["The uploaded CSV file is empty."])

        return pd.read_csv(
            io.StringIO(text),
            dtype=str,
            keep_default_na=False,
        )
    except DataValidationError:
        raise
    except pd.errors.EmptyDataError as exc:
        raise DataValidationError(["The CSV file is empty and contains no columns or rows."]) from exc
    except pd.errors.ParserError as exc:
        raise DataValidationError(
            [f"Malformed CSV format — please check commas, quotes, and line breaks. Details: {exc}"]
        ) from exc
    except FileNotFoundError as exc:
        raise DataValidationError([f"File not found: {source}"]) from exc
    except OSError as exc:
        raise DataValidationError([f"Could not read CSV file: {exc}"]) from exc


def validate_and_load_csv(
    source: str | Path | BinaryIO | TextIO,
) -> tuple[pd.DataFrame, list[str]]:
    """Load and validate a sales CSV file.

    Required columns:
        date (YYYY-MM-DD), product, quantity, unit_price, stock, lead_time_days

    Returns:
        Tuple of (validated DataFrame with computed `revenue` column, list of warnings).

    Raises:
        DataValidationError: When one or more blocking validation issues are found.
    """
    raw_df = _read_raw_csv(source)
    warnings: list[str] = []
    errors: list[str] = []

    if len(raw_df.columns) == 0:
        raise DataValidationError(["The CSV file has no header row or columns."])

    # Normalize surrounding whitespace and column casing gently with clear notices.
    original_cols = list(raw_df.columns)
    stripped_cols = [str(col).strip() for col in original_cols]
    lower_cols = [col.lower() for col in stripped_cols]

    if len(lower_cols) != len(set(lower_cols)):
        seen: set[str] = set()
        dups: list[str] = []
        for col in lower_cols:
            if col in seen and col not in dups:
                dups.append(col)
            seen.add(col)
        raise DataValidationError(
            [f"Duplicate column names detected after normalizing case/whitespace: {', '.join(dups)}."]
        )

    if any(orig != norm for orig, norm in zip(original_cols, lower_cols)):
        warnings.append(
            "Column names were trimmed/lowercased automatically to match the expected schema."
        )

    raw_df = raw_df.copy()
    raw_df.columns = lower_cols

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_cols:
        found_str = ", ".join(original_cols) if original_cols else "(none)"
        raise DataValidationError(
            [
                f"Missing required column(s): {', '.join(missing_cols)}.",
                f"Expected columns: {', '.join(REQUIRED_COLUMNS)}.",
                f"Found columns: {found_str}.",
            ],
            warnings=warnings,
        )

    extra_cols = [col for col in raw_df.columns if col not in REQUIRED_COLUMNS]
    if extra_cols:
        warnings.append(
            f"Extra column(s) ignored by analytics: {', '.join(extra_cols)}."
        )

    # Drop completely blank trailing lines silently, checking if anything remains.
    non_empty_mask = raw_df[REQUIRED_COLUMNS].apply(
        lambda col: col.str.strip() != ""
    ).any(axis=1)
    blank_count = int((~non_empty_mask).sum())
    if blank_count > 0:
        warnings.append(f"Skipped {blank_count} completely blank row(s).")
        raw_df = raw_df.loc[non_empty_mask].copy()

    if raw_df.empty:
        raise DataValidationError(
            ["The CSV contains headers, but no data rows."],
            warnings=warnings,
        )

    # CSV row numbers (header is row 1; first data row is row 2).
    csv_rows = pd.Series(raw_df.index + 2, index=raw_df.index)

    df = pd.DataFrame(index=raw_df.index)

    # 1. Validate `date` (strict YYYY-MM-DD + valid calendar date).
    date_str = raw_df["date"].str.strip()
    empty_date_mask = date_str == ""
    if empty_date_mask.any():
        bad_rows = csv_rows[empty_date_mask].tolist()
        errors.append(
            f"Column 'date' has {len(bad_rows)} blank value(s): "
            f"{_format_row_examples(bad_rows, [''] * len(bad_rows))}."
        )

    format_bad_mask = (~empty_date_mask) & (~date_str.str.match(_ISO_DATE_RE))
    if format_bad_mask.any():
        bad_rows = csv_rows[format_bad_mask].tolist()
        bad_vals = date_str[format_bad_mask].tolist()
        errors.append(
            f"Column 'date' must use YYYY-MM-DD format ({len(bad_rows)} invalid value(s)): "
            f"{_format_row_examples(bad_rows, bad_vals)}."
        )

    parsed_dates = pd.to_datetime(date_str, format="%Y-%m-%d", errors="coerce")
    calendar_bad_mask = (~empty_date_mask) & (~format_bad_mask) & parsed_dates.isna()
    if calendar_bad_mask.any():
        bad_rows = csv_rows[calendar_bad_mask].tolist()
        bad_vals = date_str[calendar_bad_mask].tolist()
        errors.append(
            f"Column 'date' contains {len(bad_rows)} invalid calendar date(s): "
            f"{_format_row_examples(bad_rows, bad_vals)}."
        )
    df["date"] = parsed_dates

    # 2. Validate `product` (non-empty string).
    product_str = raw_df["product"].str.strip()
    empty_product_mask = product_str == ""
    if empty_product_mask.any():
        bad_rows = csv_rows[empty_product_mask].tolist()
        errors.append(
            f"Column 'product' has {len(bad_rows)} blank value(s): "
            f"{_format_row_examples(bad_rows, [''] * len(bad_rows))}."
        )
    df["product"] = product_str

    # Helper for numeric columns.
    def _validate_numeric(
        col_name: str,
        *,
        must_be_int: bool,
        strictly_positive: bool = False,
    ) -> pd.Series:
        text_vals = raw_df[col_name].str.strip()
        blank_mask = text_vals == ""
        if blank_mask.any():
            bad_rows = csv_rows[blank_mask].tolist()
            errors.append(
                f"Column '{col_name}' has {len(bad_rows)} blank value(s): "
                f"{_format_row_examples(bad_rows, [''] * len(bad_rows))}."
            )

        num_vals = pd.to_numeric(text_vals, errors="coerce")
        non_numeric_mask = (~blank_mask) & num_vals.isna()
        if non_numeric_mask.any():
            bad_rows = csv_rows[non_numeric_mask].tolist()
            bad_vals = text_vals[non_numeric_mask].tolist()
            errors.append(
                f"Column '{col_name}' must contain numbers ({len(bad_rows)} invalid value(s)): "
                f"{_format_row_examples(bad_rows, bad_vals)}."
            )

        inf_mask = num_vals.notna() & (~np.isfinite(num_vals))
        if inf_mask.any():
            bad_rows = csv_rows[inf_mask].tolist()
            bad_vals = text_vals[inf_mask].tolist()
            errors.append(
                f"Column '{col_name}' must contain finite numbers ({len(bad_rows)} invalid value(s)): "
                f"{_format_row_examples(bad_rows, bad_vals)}."
            )

        finite_mask = num_vals.notna() & np.isfinite(num_vals)

        if strictly_positive:
            range_bad_mask = finite_mask & (num_vals <= 0)
            if range_bad_mask.any():
                bad_rows = csv_rows[range_bad_mask].tolist()
                bad_vals = text_vals[range_bad_mask].tolist()
                errors.append(
                    f"Column '{col_name}' must be greater than 0 ({len(bad_rows)} invalid value(s)): "
                    f"{_format_row_examples(bad_rows, bad_vals)}."
                )
        else:
            range_bad_mask = finite_mask & (num_vals < 0)
            if range_bad_mask.any():
                bad_rows = csv_rows[range_bad_mask].tolist()
                bad_vals = text_vals[range_bad_mask].tolist()
                errors.append(
                    f"Column '{col_name}' cannot be negative ({len(bad_rows)} invalid value(s)): "
                    f"{_format_row_examples(bad_rows, bad_vals)}."
                )

        if must_be_int:
            non_int_mask = finite_mask & (num_vals >= 0) & (np.floor(num_vals) != num_vals)
            if non_int_mask.any():
                bad_rows = csv_rows[non_int_mask].tolist()
                bad_vals = text_vals[non_int_mask].tolist()
                errors.append(
                    f"Column '{col_name}' must contain whole numbers ({len(bad_rows)} decimal value(s)): "
                    f"{_format_row_examples(bad_rows, bad_vals)}."
                )

        return num_vals

    quantity_vals = _validate_numeric("quantity", must_be_int=True)
    unit_price_vals = _validate_numeric("unit_price", must_be_int=False, strictly_positive=True)
    stock_vals = _validate_numeric("stock", must_be_int=True)
    lead_time_vals = _validate_numeric("lead_time_days", must_be_int=True)

    if errors:
        raise DataValidationError(errors=errors, warnings=warnings)

    df["quantity"] = quantity_vals.astype("int64")
    df["unit_price"] = unit_price_vals.astype("float64").round(4)
    df["stock"] = stock_vals.astype("int64")
    df["lead_time_days"] = lead_time_vals.astype("int64")
    df["revenue"] = (df["quantity"] * df["unit_price"]).round(2)

    # Preserve original within-date order so "stock left after that row" stays accurate.
    df["_row_order"] = np.arange(len(df))
    df = df.sort_values(["date", "_row_order"], kind="mergesort").reset_index(drop=True)

    dup_count = int(df.duplicated(subset=["date", "product"]).sum())
    if dup_count > 0:
        warnings.append(
            f"Detected {dup_count} additional transaction row(s) sharing the same date and product. "
            "Sales are summed and the last row's stock is used as ending stock."
        )

    df = df.drop(columns=["_row_order"])
    return df, warnings


def filter_sales_data(
    df: pd.DataFrame,
    start_date: pd.Timestamp | None = None,
    end_date: pd.Timestamp | None = None,
    products: list[str] | None = None,
) -> pd.DataFrame:
    """Filter validated sales data by inclusive date range and selected products."""
    filtered = df
    if start_date is not None:
        filtered = filtered.loc[filtered["date"] >= pd.Timestamp(start_date)]
    if end_date is not None:
        filtered = filtered.loc[filtered["date"] <= pd.Timestamp(end_date)]
    if products is not None:
        filtered = filtered.loc[filtered["product"].isin(products)]
    return filtered.copy()


def _pct_change(current: float, previous: float) -> float | None:
    """Safe percentage change returning None when the baseline is zero."""
    if previous == 0:
        return None
    return ((current - previous) / previous) * 100.0


def _calendar_span_days(df: pd.DataFrame) -> int:
    """Inclusive number of calendar days between min and max date."""
    if df.empty:
        return 0
    return int((df["date"].max() - df["date"].min()).days) + 1


def compute_sales_kpis(df: pd.DataFrame) -> SalesKPIs:
    """Compute core revenue, unit, and daily average KPIs with half-period deltas."""
    if df.empty:
        return SalesKPIs(
            total_revenue=0.0,
            total_units=0,
            avg_daily_revenue=0.0,
            avg_daily_units=0.0,
            weighted_avg_price=0.0,
            num_days=0,
            active_days=0,
            num_products=0,
            revenue_delta_pct=None,
            units_delta_pct=None,
        )

    total_revenue = float(df["revenue"].sum())
    total_units = int(df["quantity"].sum())
    num_days = _calendar_span_days(df)
    active_days = int(df.loc[df["quantity"] > 0, "date"].nunique())
    num_products = int(df["product"].nunique())

    avg_daily_revenue = total_revenue / num_days if num_days > 0 else 0.0
    avg_daily_units = total_units / num_days if num_days > 0 else 0.0
    weighted_avg_price = total_revenue / total_units if total_units > 0 else 0.0

    # Compare second half vs first half of the calendar span for momentum deltas.
    revenue_delta_pct: float | None = None
    units_delta_pct: float | None = None
    if num_days >= 2:
        daily = compute_daily_sales(df)
        midpoint = len(daily) // 2
        first_half = daily.iloc[:midpoint]
        second_half = daily.iloc[len(daily) - midpoint :]
        revenue_delta_pct = _pct_change(
            float(second_half["revenue"].sum()),
            float(first_half["revenue"].sum()),
        )
        units_delta_pct = _pct_change(
            float(second_half["units"].sum()),
            float(first_half["units"].sum()),
        )

    return SalesKPIs(
        total_revenue=round(total_revenue, 2),
        total_units=total_units,
        avg_daily_revenue=round(avg_daily_revenue, 2),
        avg_daily_units=round(avg_daily_units, 2),
        weighted_avg_price=round(weighted_avg_price, 2),
        num_days=num_days,
        active_days=active_days,
        num_products=num_products,
        revenue_delta_pct=round(revenue_delta_pct, 1) if revenue_delta_pct is not None else None,
        units_delta_pct=round(units_delta_pct, 1) if units_delta_pct is not None else None,
    )


def compute_daily_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sales by calendar day across a continuous date index."""
    if df.empty:
        return pd.DataFrame(columns=["date", "revenue", "units", "revenue_7d_ma", "units_7d_ma"])

    full_dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    daily = (
        df.groupby("date", as_index=True)
        .agg(revenue=("revenue", "sum"), units=("quantity", "sum"))
        .reindex(full_dates, fill_value=0)
        .reset_index()
        .rename(columns={"index": "date"})
    )
    daily["revenue"] = daily["revenue"].astype("float64").round(2)
    daily["units"] = daily["units"].astype("int64")
    daily["revenue_7d_ma"] = daily["revenue"].rolling(window=7, min_periods=1).mean().round(2)
    daily["units_7d_ma"] = daily["units"].rolling(window=7, min_periods=1).mean().round(2)
    return daily


def compute_daily_product_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily revenue and units per product over the full date span."""
    if df.empty:
        return pd.DataFrame(columns=["date", "product", "revenue", "units"])

    full_dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    products = sorted(df["product"].unique().tolist())
    grid = pd.MultiIndex.from_product([full_dates, products], names=["date", "product"])

    daily_prod = (
        df.groupby(["date", "product"], as_index=True)
        .agg(revenue=("revenue", "sum"), units=("quantity", "sum"))
        .reindex(grid, fill_value=0)
        .reset_index()
    )
    daily_prod["revenue"] = daily_prod["revenue"].astype("float64").round(2)
    daily_prod["units"] = daily_prod["units"].astype("int64")
    return daily_prod


def compute_product_performance(df: pd.DataFrame) -> pd.DataFrame:
    """Build per-product sales summary with half-period trend classification."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "product",
                "total_revenue",
                "revenue_share_pct",
                "total_units",
                "avg_daily_units",
                "avg_daily_revenue",
                "avg_unit_price",
                "latest_stock",
                "lead_time_days",
                "trend_pct",
                "trend_label",
            ]
        )

    num_days = _calendar_span_days(df)
    total_rev_all = float(df["revenue"].sum())

    # Half-period comparison for demand trend per product.
    full_dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    trend_map: dict[str, tuple[float | None, str]] = {}
    if len(full_dates) >= 6:
        mid_len = len(full_dates) // 2
        first_dates = set(full_dates[:mid_len])
        second_dates = set(full_dates[len(full_dates) - mid_len :])
        for product, grp in df.groupby("product"):
            u1 = float(grp.loc[grp["date"].isin(first_dates), "quantity"].sum())
            u2 = float(grp.loc[grp["date"].isin(second_dates), "quantity"].sum())
            pct = _pct_change(u2, u1)
            if pct is None:
                label = "Growing" if u2 > 0 else "Flat"
            elif pct >= 10.0:
                label = "Growing"
            elif pct <= -10.0:
                label = "Declining"
            else:
                label = "Steady"
            trend_map[str(product)] = (round(pct, 1) if pct is not None else None, label)
    else:
        for product in df["product"].unique():
            trend_map[str(product)] = (None, "Insufficient data")

    # Last row per product (preserving file order within date) gives latest stock & lead time.
    latest_rows = df.groupby("product", as_index=False).last()[
        ["product", "stock", "lead_time_days"]
    ].rename(columns={"stock": "latest_stock"})

    agg = (
        df.groupby("product", as_index=False)
        .agg(
            total_revenue=("revenue", "sum"),
            total_units=("quantity", "sum"),
            list_price=("unit_price", "mean"),
        )
        .merge(latest_rows, on="product", how="left")
    )

    agg["total_revenue"] = agg["total_revenue"].round(2)
    agg["revenue_share_pct"] = (
        (agg["total_revenue"] / total_rev_all * 100.0).round(1)
        if total_rev_all > 0
        else 0.0
    )
    agg["avg_daily_units"] = (
        (agg["total_units"] / num_days).round(2) if num_days > 0 else 0.0
    )
    agg["avg_daily_revenue"] = (
        (agg["total_revenue"] / num_days).round(2) if num_days > 0 else 0.0
    )
    agg["avg_unit_price"] = np.where(
        agg["total_units"] > 0,
        (agg["total_revenue"] / agg["total_units"]).round(2),
        agg["list_price"].round(2),
    )
    agg["trend_pct"] = agg["product"].map(lambda p: trend_map[str(p)][0])
    agg["trend_label"] = agg["product"].map(lambda p: trend_map[str(p)][1])

    agg = agg.drop(columns=["list_price"])
    agg = agg.sort_values(
        ["total_revenue", "total_units", "product"],
        ascending=[False, False, True],
    ).reset_index(drop=True)
    return agg


def get_best_and_least_sellers(product_df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Return best and least sellers by both revenue and units sold."""
    if product_df.empty:
        return {}

    by_rev = product_df.sort_values(
        ["total_revenue", "total_units", "product"],
        ascending=[False, False, True],
    )
    by_units = product_df.sort_values(
        ["total_units", "total_revenue", "product"],
        ascending=[False, False, True],
    )
    return {
        "best_by_revenue": by_rev.iloc[0].to_dict(),
        "least_by_revenue": by_rev.iloc[-1].to_dict(),
        "best_by_units": by_units.iloc[0].to_dict(),
        "least_by_units": by_units.iloc[-1].to_dict(),
    }


def compute_weekday_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Compute average daily revenue and units by day of week (Monday–Sunday)."""
    if df.empty:
        return pd.DataFrame(columns=["weekday", "avg_revenue", "avg_units"])

    daily = compute_daily_sales(df)
    daily["weekday"] = daily["date"].dt.day_name()
    weekday_df = (
        daily.groupby("weekday", as_index=False)
        .agg(avg_revenue=("revenue", "mean"), avg_units=("units", "mean"))
    )
    weekday_df["weekday"] = pd.Categorical(
        weekday_df["weekday"], categories=_WEEKDAY_ORDER, ordered=True
    )
    weekday_df = weekday_df.sort_values("weekday").reset_index(drop=True)
    weekday_df["avg_revenue"] = weekday_df["avg_revenue"].round(2)
    weekday_df["avg_units"] = weekday_df["avg_units"].round(2)
    return weekday_df

