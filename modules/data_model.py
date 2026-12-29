"""Connected MSME Business Intelligence Data Model & Legacy Compatibility Layer.

Four connected datasets:
1. Sales Transactions (`transaction_id`, `date`, `customer_id`, `product_id`,
   `quantity`, `unit_price`, `discount`, `payment_method`, `sales_channel`)
2. Customer Master (`customer_id`, `registration_date`, `customer_type`,
   `broad_location`, `preferred_channel`) — anonymous IDs, no mandatory PII
3. Product & Inventory Master (`product_id`, `product_name`, `category`,
   `current_stock`, `minimum_stock`, `selling_price`, `purchase_cost`,
   `lead_time_days`, `supplier_id`, `reorder_multiple`, `last_updated`)
4. Supplier Purchase Records (`purchase_id`, `date`, `supplier_id`, `product_id`,
   `ordered_quantity`, `received_quantity`, `purchase_cost`,
   `expected_delivery_date`, `purchase_status`)

Rules enforced:
- Never silently discard invalid rows; every validation returns a full report.
- Never derive `purchase_cost` from `selling_price`.
- Never invent real customer identities or fake transaction IDs for legacy CSVs.
- Never mix simulated demonstration data with real uploaded business data.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, TextIO

import numpy as np
import pandas as pd

from modules.analytics import REQUIRED_COLUMNS as LEGACY_COLUMNS
from modules.analytics import DataValidationError, validate_and_load_csv

TXN_COLUMNS: list[str] = [
    "transaction_id",
    "date",
    "customer_id",
    "product_id",
    "quantity",
    "unit_price",
    "discount",
    "payment_method",
    "sales_channel",
]

CUSTOMER_COLUMNS: list[str] = [
    "customer_id",
    "registration_date",
    "customer_type",
    "broad_location",
    "preferred_channel",
]

PRODUCT_COLUMNS: list[str] = [
    "product_id",
    "product_name",
    "category",
    "current_stock",
    "minimum_stock",
    "selling_price",
    "purchase_cost",
    "lead_time_days",
    "supplier_id",
    "reorder_multiple",
    "last_updated",
]

PURCHASE_COLUMNS: list[str] = [
    "purchase_id",
    "date",
    "supplier_id",
    "product_id",
    "ordered_quantity",
    "received_quantity",
    "purchase_cost",
    "expected_delivery_date",
    "purchase_status",
]

ANONYMOUS_CUSTOMER_ID = "ANONYMOUS"
VALID_PURCHASE_STATUSES: set[str] = {"Pending", "Ordered", "Partial", "Received", "Delayed", "Cancelled"}
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class ValidationReport:
    """Detailed validation summary that never silently drops rows."""

    dataset_name: str
    ok: bool
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    duplicate_rows: int
    missing_values_count: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    accepted_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    rejected_df: pd.DataFrame = field(default_factory=pd.DataFrame)


@dataclass
class DataBundle:
    """Unified connected data bundle powering all SmartStock AI pages."""

    mode: str  # "msme_4table" or "legacy_6col"
    is_simulated: bool
    transactions_df: pd.DataFrame
    customers_df: pd.DataFrame
    products_df: pd.DataFrame
    purchases_df: pd.DataFrame
    source_labels: dict[str, str]
    capabilities: dict[str, bool]
    warnings: list[str] = field(default_factory=list)

    @property
    def legacy_adapter_df(self) -> pd.DataFrame:
        """Build legacy-compatible view without summing stock across rows.

        Each product's latest row carries the authoritative `current_stock` and
        `lead_time_days` from `products_df` (never derived purchase cost, never
        summed stock). `revenue` is net sales after discounts.
        """
        if self.transactions_df.empty:
            return pd.DataFrame(columns=[*LEGACY_COLUMNS, "revenue", "gross_amount", "discount"])

        prod_info = {}
        if not self.products_df.empty:
            for r in self.products_df.itertuples(index=False):
                prod_info[str(r.product_id)] = {
                    "name": str(r.product_name),
                    "stock": int(r.current_stock),
                    "lead_time": int(r.lead_time_days),
                }

        tx = self.transactions_df.copy()
        tx["product"] = tx["product_id"].map(
            lambda pid: prod_info[str(pid)]["name"] if str(pid) in prod_info else str(pid)
        )
        tx["stock"] = tx["product_id"].map(
            lambda pid: prod_info[str(pid)]["stock"] if str(pid) in prod_info else 0
        )
        tx["lead_time_days"] = tx["product_id"].map(
            lambda pid: prod_info[str(pid)]["lead_time"] if str(pid) in prod_info else 0
        )
        tx["revenue"] = tx["net_amount"].round(2)
        tx = tx.sort_values("date", kind="mergesort").reset_index(drop=True)
        return tx[
            [
                "date",
                "product",
                "quantity",
                "unit_price",
                "stock",
                "lead_time_days",
                "revenue",
                "gross_amount",
                "discount",
            ]
        ]

    @property
    def dataset_signature(self) -> tuple[Any, ...]:
        """Hashable signature to detect when the active data changes."""
        min_d = self.transactions_df["date"].min().strftime("%Y-%m-%d") if not self.transactions_df.empty else ""
        max_d = self.transactions_df["date"].max().strftime("%Y-%m-%d") if not self.transactions_df.empty else ""
        return (
            self.mode,
            self.is_simulated,
            tuple(sorted(self.source_labels.items())),
            len(self.transactions_df),
            len(self.customers_df),
            len(self.products_df),
            len(self.purchases_df),
            min_d,
            max_d,
        )


def _read_raw_csv(source: str | Path | BinaryIO | TextIO) -> tuple[pd.DataFrame | None, str | None]:
    """Read raw CSV as strings to validate every cell without silent coercion."""
    try:
        if isinstance(source, (str, Path)):
            return pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig"), None

        if hasattr(source, "seek"):
            source.seek(0)
        raw = source.read()
        if isinstance(raw, bytes):
            if not raw.strip():
                return None, "The uploaded CSV file is empty."
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                return None, "File must be UTF-8 encoded CSV text."
        elif isinstance(raw, str):
            text = raw
        else:
            return None, "Unsupported file input type."

        if not text.strip():
            return None, "The uploaded CSV file is empty."
        return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False), None
    except pd.errors.EmptyDataError:
        return None, "The CSV file is empty (no columns or rows)."
    except pd.errors.ParserError as exc:
        return None, f"Malformed CSV format: {exc}"
    except OSError as exc:
        return None, f"Could not read CSV file: {exc}"


def _prepare_columns(raw_df: pd.DataFrame, required: list[str], dataset_name: str) -> tuple[pd.DataFrame | None, list[str], list[str]]:
    """Trim/lowercase headers and check required columns."""
    warnings: list[str] = []
    orig_cols = list(raw_df.columns)
    norm_cols = [str(c).strip().lower() for c in orig_cols]

    if len(norm_cols) != len(set(norm_cols)):
        return None, [f"{dataset_name}: duplicate column names detected after normalizing case/whitespace."], warnings

    if any(o != n for o, n in zip(orig_cols, norm_cols)):
        warnings.append(f"{dataset_name}: column names were trimmed/lowercased to match schema.")

    df = raw_df.copy()
    df.columns = norm_cols
    missing = [c for c in required if c not in df.columns]
    if missing:
        return (
            None,
            [
                f"{dataset_name}: missing mandatory column(s): {', '.join(missing)}.",
                f"Expected: {', '.join(required)}.",
                f"Found: {', '.join(orig_cols)}.",
            ],
            warnings,
        )
    extra = [c for c in df.columns if c not in required]
    if extra:
        warnings.append(f"{dataset_name}: extra column(s) ignored: {', '.join(extra)}.")
    return df, [], warnings


def _is_valid_iso_date(val: str) -> bool:
    if not _ISO_DATE_RE.match(val):
        return False
    return pd.notna(pd.to_datetime(val, format="%Y-%m-%d", errors="coerce"))


def _parse_int(val: str, min_val: int = 0) -> tuple[int | None, str | None]:
    if val == "":
        return None, "blank"
    try:
        f = float(val)
    except ValueError:
        return None, f"non-numeric '{val}'"
    if not np.isfinite(f) or math.floor(f) != f:
        return None, f"not a whole number '{val}'"
    iv = int(f)
    if iv < min_val:
        return None, f"must be >= {min_val} (got {iv})"
    return iv, None


def _parse_float(val: str, *, allow_blank: bool = False, min_val: float = 0.0, strict_gt: bool = False) -> tuple[float | None, str | None]:
    if val == "":
        return (np.nan, None) if allow_blank else (None, "blank")
    try:
        f = float(val)
    except ValueError:
        return None, f"non-numeric '{val}'"
    if not np.isfinite(f):
        return None, f"not finite '{val}'"
    if strict_gt and f <= min_val:
        return None, f"must be > {min_val} (got {f})"
    if not strict_gt and f < min_val:
        return None, f"must be >= {min_val} (got {f})"
    return round(f, 4), None


import math  # noqa: E402


def validate_products_csv(source: str | Path | BinaryIO | TextIO) -> ValidationReport:
    """Validate Product & Inventory Master CSV without silently dropping rows."""
    raw_df, read_err = _read_raw_csv(source)
    if read_err or raw_df is None:
        return ValidationReport("Products", False, 0, 0, 0, 0, 0, errors=[read_err or "Unreadable file."])

    df, col_errs, warnings = _prepare_columns(raw_df, PRODUCT_COLUMNS, "Products")
    if col_errs or df is None:
        return ValidationReport("Products", False, len(raw_df), 0, len(raw_df), 0, 0, errors=col_errs, warnings=warnings)

    total_rows = len(df)
    missing_values = int((df[PRODUCT_COLUMNS].apply(lambda s: s.str.strip() == "")).sum().sum())

    seen_ids: set[str] = set()
    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    dup_count = 0
    missing_cost_count = 0

    for idx, row in df.iterrows():
        csv_row = int(idx) + 2
        row_errs: list[str] = []

        pid = row["product_id"].strip()
        pname = row["product_name"].strip()
        cat = row["category"].strip() or "Uncategorized"
        sup = row["supplier_id"].strip()
        lu_str = row["last_updated"].strip()

        if not pid:
            row_errs.append("blank product_id")
        elif pid in seen_ids:
            dup_count += 1
            row_errs.append(f"duplicate product_id '{pid}'")
        if not pname:
            row_errs.append("blank product_name")
        if not sup:
            row_errs.append("blank supplier_id")

        cur_stock, e = _parse_int(row["current_stock"].strip(), 0)
        if e:
            row_errs.append(f"current_stock {e}")
        min_stock, e = _parse_int(row["minimum_stock"].strip(), 0)
        if e:
            row_errs.append(f"minimum_stock {e}")
        sell_price, e = _parse_float(row["selling_price"].strip(), allow_blank=False, min_val=0.0, strict_gt=True)
        if e:
            row_errs.append(f"selling_price {e}")
        buy_cost, e = _parse_float(row["purchase_cost"].strip(), allow_blank=True, min_val=0.0, strict_gt=True)
        if e:
            row_errs.append(f"purchase_cost {e}")
        lead_time, e = _parse_int(row["lead_time_days"].strip(), 0)
        if e:
            row_errs.append(f"lead_time_days {e}")
        reorder_mult, e = _parse_int(row["reorder_multiple"].strip(), 1)
        if e:
            row_errs.append(f"reorder_multiple {e}")
        if not _is_valid_iso_date(lu_str):
            row_errs.append(f"last_updated invalid date '{lu_str}' (use YYYY-MM-DD)")

        if row_errs:
            rej = row.to_dict()
            rej["_row_number"] = csv_row
            rej["_reason"] = "; ".join(row_errs)
            rejected_rows.append(rej)
            errors.append(f"Row {csv_row}: {'; '.join(row_errs)}")
        else:
            seen_ids.add(pid)
            if pd.isna(buy_cost):
                missing_cost_count += 1
            accepted_rows.append(
                {
                    "product_id": pid,
                    "product_name": pname,
                    "category": cat,
                    "current_stock": int(cur_stock),
                    "minimum_stock": int(min_stock),
                    "selling_price": round(float(sell_price), 2),
                    "purchase_cost": np.nan if pd.isna(buy_cost) else round(float(buy_cost), 2),
                    "lead_time_days": int(lead_time),
                    "supplier_id": sup,
                    "reorder_multiple": int(reorder_mult),
                    "last_updated": pd.Timestamp(lu_str),
                }
            )

    if missing_cost_count > 0:
        warnings.append(
            f"Products: {missing_cost_count} product(s) are missing purchase_cost. "
            "Purchase cost is NEVER derived from selling_price."
        )

    acc_df = pd.DataFrame(accepted_rows, columns=PRODUCT_COLUMNS)
    rej_df = pd.DataFrame(rejected_rows)
    return ValidationReport(
        dataset_name="Products",
        ok=len(errors) == 0 and not acc_df.empty,
        total_rows=total_rows,
        accepted_rows=len(acc_df),
        rejected_rows=len(rej_df),
        duplicate_rows=dup_count,
        missing_values_count=missing_values,
        errors=errors,
        warnings=warnings,
        accepted_df=acc_df,
        rejected_df=rej_df,
    )


def validate_customers_csv(source: str | Path | BinaryIO | TextIO) -> ValidationReport:
    """Validate anonymous Customer Master CSV (no mandatory names/phones/addresses)."""
    raw_df, read_err = _read_raw_csv(source)
    if read_err or raw_df is None:
        return ValidationReport("Customers", False, 0, 0, 0, 0, 0, errors=[read_err or "Unreadable file."])

    df, col_errs, warnings = _prepare_columns(raw_df, CUSTOMER_COLUMNS, "Customers")
    if col_errs or df is None:
        return ValidationReport("Customers", False, len(raw_df), 0, len(raw_df), 0, 0, errors=col_errs, warnings=warnings)

    total_rows = len(df)
    missing_values = int((df[CUSTOMER_COLUMNS].apply(lambda s: s.str.strip() == "")).sum().sum())

    seen_ids: set[str] = set()
    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    dup_count = 0

    for idx, row in df.iterrows():
        csv_row = int(idx) + 2
        row_errs: list[str] = []
        cid = row["customer_id"].strip()
        reg = row["registration_date"].strip()
        ctype = row["customer_type"].strip() or "Regular"
        loc = row["broad_location"].strip() or "Unspecified"
        ch = row["preferred_channel"].strip() or "Unspecified"

        if not cid:
            row_errs.append("blank customer_id")
        elif cid.upper() == ANONYMOUS_CUSTOMER_ID:
            row_errs.append(f"customer_id '{cid}' is reserved for anonymous transactions")
        elif cid in seen_ids:
            dup_count += 1
            row_errs.append(f"duplicate customer_id '{cid}'")

        if not _is_valid_iso_date(reg):
            row_errs.append(f"registration_date invalid date '{reg}' (use YYYY-MM-DD)")

        if row_errs:
            rej = row.to_dict()
            rej["_row_number"] = csv_row
            rej["_reason"] = "; ".join(row_errs)
            rejected_rows.append(rej)
            errors.append(f"Row {csv_row}: {'; '.join(row_errs)}")
        else:
            seen_ids.add(cid)
            accepted_rows.append(
                {
                    "customer_id": cid,
                    "registration_date": pd.Timestamp(reg),
                    "customer_type": ctype,
                    "broad_location": loc,
                    "preferred_channel": ch,
                }
            )

    acc_df = pd.DataFrame(accepted_rows, columns=CUSTOMER_COLUMNS)
    rej_df = pd.DataFrame(rejected_rows)
    return ValidationReport(
        dataset_name="Customers",
        ok=len(errors) == 0,
        total_rows=total_rows,
        accepted_rows=len(acc_df),
        rejected_rows=len(rej_df),
        duplicate_rows=dup_count,
        missing_values_count=missing_values,
        errors=errors,
        warnings=warnings,
        accepted_df=acc_df,
        rejected_df=rej_df,
    )


def validate_transactions_csv(
    source: str | Path | BinaryIO | TextIO,
    products_df: pd.DataFrame | None = None,
    customers_df: pd.DataFrame | None = None,
) -> ValidationReport:
    """Validate transaction-level sales CSV with full relationship checks."""
    raw_df, read_err = _read_raw_csv(source)
    if read_err or raw_df is None:
        return ValidationReport("Sales Transactions", False, 0, 0, 0, 0, 0, errors=[read_err or "Unreadable file."])

    df, col_errs, warnings = _prepare_columns(raw_df, TXN_COLUMNS, "Sales Transactions")
    if col_errs or df is None:
        return ValidationReport("Sales Transactions", False, len(raw_df), 0, len(raw_df), 0, 0, errors=col_errs, warnings=warnings)

    total_rows = len(df)
    missing_values = int((df[TXN_COLUMNS].apply(lambda s: s.str.strip() == "")).sum().sum())

    valid_products = set(products_df["product_id"].astype(str)) if (products_df is not None and not products_df.empty) else None
    valid_customers = set(customers_df["customer_id"].astype(str)) if (customers_df is not None and not customers_df.empty) else None

    seen_keys: set[tuple[str, str]] = set()
    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    dup_count = 0
    anon_count = 0

    for idx, row in df.iterrows():
        csv_row = int(idx) + 2
        row_errs: list[str] = []

        tid = row["transaction_id"].strip()
        d_str = row["date"].strip()
        raw_cid = row["customer_id"].strip()
        cid = ANONYMOUS_CUSTOMER_ID if (not raw_cid or raw_cid.upper() == ANONYMOUS_CUSTOMER_ID) else raw_cid
        pid = row["product_id"].strip()
        pay = row["payment_method"].strip() or "Unspecified"
        ch = row["sales_channel"].strip() or "Unspecified"

        if not tid:
            row_errs.append("blank transaction_id")
        if not _is_valid_iso_date(d_str):
            row_errs.append(f"date invalid '{d_str}' (use YYYY-MM-DD)")
        if not pid:
            row_errs.append("blank product_id")
        elif valid_products is not None and pid not in valid_products:
            row_errs.append(f"unknown product_id '{pid}'")

        if cid != ANONYMOUS_CUSTOMER_ID and valid_customers is not None and cid not in valid_customers:
            row_errs.append(f"unknown customer_id '{cid}'")

        qty, e = _parse_int(row["quantity"].strip(), 0)
        if e:
            row_errs.append(f"quantity {e}")
        uprice, e = _parse_float(row["unit_price"].strip(), allow_blank=False, min_val=0.0, strict_gt=True)
        if e:
            row_errs.append(f"unit_price {e}")
        disc, e = _parse_float(row["discount"].strip() or "0", allow_blank=False, min_val=0.0, strict_gt=False)
        if e:
            row_errs.append(f"discount {e}")

        if qty is not None and uprice is not None and disc is not None:
            gross = round(qty * uprice, 2)
            if disc > gross + 1e-6:
                row_errs.append(f"discount ₹{disc:.2f} exceeds gross line amount ₹{gross:.2f}")

        if tid and pid:
            key = (tid, pid)
            if key in seen_keys:
                dup_count += 1
                row_errs.append(f"duplicate transaction line ({tid}, {pid})")

        if row_errs:
            rej = row.to_dict()
            rej["_row_number"] = csv_row
            rej["_reason"] = "; ".join(row_errs)
            rejected_rows.append(rej)
            errors.append(f"Row {csv_row}: {'; '.join(row_errs)}")
        else:
            seen_keys.add((tid, pid))
            if cid == ANONYMOUS_CUSTOMER_ID:
                anon_count += 1
            gross_amt = round(int(qty) * float(uprice), 2)
            disc_amt = round(float(disc), 2)
            net_amt = round(max(0.0, gross_amt - disc_amt), 2)
            accepted_rows.append(
                {
                    "transaction_id": tid,
                    "date": pd.Timestamp(d_str),
                    "customer_id": cid,
                    "product_id": pid,
                    "quantity": int(qty),
                    "unit_price": round(float(uprice), 2),
                    "discount": disc_amt,
                    "gross_amount": gross_amt,
                    "net_amount": net_amt,
                    "payment_method": pay,
                    "sales_channel": ch,
                }
            )

    if anon_count > 0:
        warnings.append(
            f"Sales Transactions: {anon_count} row(s) had missing/anonymous customer_id "
            f"and are marked '{ANONYMOUS_CUSTOMER_ID}'."
        )

    out_cols = [*TXN_COLUMNS, "gross_amount", "net_amount"]
    acc_df = pd.DataFrame(accepted_rows, columns=out_cols)
    if not acc_df.empty:
        acc_df = acc_df.sort_values(["date", "transaction_id", "product_id"], kind="mergesort").reset_index(drop=True)
    rej_df = pd.DataFrame(rejected_rows)
    return ValidationReport(
        dataset_name="Sales Transactions",
        ok=len(errors) == 0 and not acc_df.empty,
        total_rows=total_rows,
        accepted_rows=len(acc_df),
        rejected_rows=len(rej_df),
        duplicate_rows=dup_count,
        missing_values_count=missing_values,
        errors=errors,
        warnings=warnings,
        accepted_df=acc_df,
        rejected_df=rej_df,
    )


def validate_purchases_csv(
    source: str | Path | BinaryIO | TextIO,
    products_df: pd.DataFrame | None = None,
) -> ValidationReport:
    """Validate Supplier Purchase Records CSV with product and supplier checks."""
    raw_df, read_err = _read_raw_csv(source)
    if read_err or raw_df is None:
        return ValidationReport("Supplier Purchases", False, 0, 0, 0, 0, 0, errors=[read_err or "Unreadable file."])

    df, col_errs, warnings = _prepare_columns(raw_df, PURCHASE_COLUMNS, "Supplier Purchases")
    if col_errs or df is None:
        return ValidationReport("Supplier Purchases", False, len(raw_df), 0, len(raw_df), 0, 0, errors=col_errs, warnings=warnings)

    total_rows = len(df)
    missing_values = int((df[PURCHASE_COLUMNS].apply(lambda s: s.str.strip() == "")).sum().sum())

    valid_products = set(products_df["product_id"].astype(str)) if (products_df is not None and not products_df.empty) else None
    valid_suppliers = set(products_df["supplier_id"].astype(str)) if (products_df is not None and not products_df.empty) else None

    seen_ids: set[str] = set()
    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    dup_count = 0
    missing_cost_count = 0
    supplier_mismatch_count = 0

    for idx, row in df.iterrows():
        csv_row = int(idx) + 2
        row_errs: list[str] = []

        pur_id = row["purchase_id"].strip()
        d_str = row["date"].strip()
        sup = row["supplier_id"].strip()
        pid = row["product_id"].strip()
        exp_str = row["expected_delivery_date"].strip()
        status = row["purchase_status"].strip()

        if not pur_id:
            row_errs.append("blank purchase_id")
        elif pur_id in seen_ids:
            dup_count += 1
            row_errs.append(f"duplicate purchase_id '{pur_id}'")

        if not _is_valid_iso_date(d_str):
            row_errs.append(f"date invalid '{d_str}' (use YYYY-MM-DD)")
        if not _is_valid_iso_date(exp_str):
            row_errs.append(f"expected_delivery_date invalid '{exp_str}' (use YYYY-MM-DD)")
        if not sup:
            row_errs.append("blank supplier_id")
        elif valid_suppliers is not None and sup not in valid_suppliers:
            supplier_mismatch_count += 1
            row_errs.append(f"invalid supplier_id '{sup}' (not found in Products master)")

        if not pid:
            row_errs.append("blank product_id")
        elif valid_products is not None and pid not in valid_products:
            row_errs.append(f"unknown product_id '{pid}'")

        ord_qty, e = _parse_int(row["ordered_quantity"].strip(), 0)
        if e:
            row_errs.append(f"ordered_quantity {e}")
        rec_qty, e = _parse_int(row["received_quantity"].strip(), 0)
        if e:
            row_errs.append(f"received_quantity {e}")
        buy_cost, e = _parse_float(row["purchase_cost"].strip(), allow_blank=True, min_val=0.0, strict_gt=True)
        if e:
            row_errs.append(f"purchase_cost {e}")

        if not status:
            row_errs.append("blank purchase_status")
        elif status not in VALID_PURCHASE_STATUSES:
            warnings.append(f"Row {csv_row}: unusual purchase_status '{status}' (expected one of {sorted(VALID_PURCHASE_STATUSES)}).")

        if row_errs:
            rej = row.to_dict()
            rej["_row_number"] = csv_row
            rej["_reason"] = "; ".join(row_errs)
            rejected_rows.append(rej)
            errors.append(f"Row {csv_row}: {'; '.join(row_errs)}")
        else:
            seen_ids.add(pur_id)
            if pd.isna(buy_cost):
                missing_cost_count += 1
            accepted_rows.append(
                {
                    "purchase_id": pur_id,
                    "date": pd.Timestamp(d_str),
                    "supplier_id": sup,
                    "product_id": pid,
                    "ordered_quantity": int(ord_qty),
                    "received_quantity": int(rec_qty),
                    "purchase_cost": np.nan if pd.isna(buy_cost) else round(float(buy_cost), 2),
                    "expected_delivery_date": pd.Timestamp(exp_str),
                    "purchase_status": status,
                }
            )

    if missing_cost_count > 0:
        warnings.append(f"Supplier Purchases: {missing_cost_count} row(s) are missing purchase_cost.")
    if supplier_mismatch_count > 0:
        warnings.append(f"Supplier Purchases: {supplier_mismatch_count} row(s) referenced unknown supplier_id values.")

    acc_df = pd.DataFrame(accepted_rows, columns=PURCHASE_COLUMNS)
    if not acc_df.empty:
        acc_df = acc_df.sort_values(["date", "purchase_id"], kind="mergesort").reset_index(drop=True)
    rej_df = pd.DataFrame(rejected_rows)
    return ValidationReport(
        dataset_name="Supplier Purchases",
        ok=len(errors) == 0,
        total_rows=total_rows,
        accepted_rows=len(acc_df),
        rejected_rows=len(rej_df),
        duplicate_rows=dup_count,
        missing_values_count=missing_values,
        errors=errors,
        warnings=warnings,
        accepted_df=acc_df,
        rejected_df=rej_df,
    )


def build_capabilities(
    mode: str,
    transactions_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    products_df: pd.DataFrame,
    purchases_df: pd.DataFrame,
) -> dict[str, bool]:
    """Determine which analytics modules are genuinely supported by loaded data."""
    has_tx = not transactions_df.empty
    has_valid_tids = (
        has_tx
        and "transaction_id" in transactions_df.columns
        and (transactions_df["transaction_id"].astype(str).str.strip() != "").any()
    )
    has_identified_cust = (
        has_tx
        and not customers_df.empty
        and (transactions_df["customer_id"].astype(str).str.upper() != ANONYMOUS_CUSTOMER_ID).any()
    )
    has_channels = (
        has_tx
        and (transactions_df["sales_channel"].astype(str).str.strip().isin(["", "Unspecified"]).eq(False)).any()
    )
    has_payments = (
        has_tx
        and (transactions_df["payment_method"].astype(str).str.strip().isin(["", "Unspecified"]).eq(False)).any()
    )
    has_categories = (
        not products_df.empty
        and (products_df["category"].astype(str).str.strip().isin(["", "Uncategorized"]).eq(False)).any()
    )
    has_purchase_costs = (
        not products_df.empty
        and products_df["purchase_cost"].notna().any()
    )
    return {
        "has_transactions": has_tx,
        "has_baskets": mode == "msme_4table" and bool(has_valid_tids),
        "has_customers": mode == "msme_4table" and bool(has_identified_cust),
        "has_channels": bool(has_channels),
        "has_payments": bool(has_payments),
        "has_purchases": mode == "msme_4table" and not purchases_df.empty,
        "has_categories": bool(has_categories),
        "has_purchase_costs": bool(has_purchase_costs),
    }


def make_msme_bundle(
    transactions_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    products_df: pd.DataFrame,
    purchases_df: pd.DataFrame,
    *,
    is_simulated: bool,
    source_labels: dict[str, str],
    warnings: list[str] | None = None,
) -> DataBundle:
    """Create a validated 4-table connected MSME DataBundle."""
    caps = build_capabilities("msme_4table", transactions_df, customers_df, products_df, purchases_df)
    return DataBundle(
        mode="msme_4table",
        is_simulated=is_simulated,
        transactions_df=transactions_df.copy(),
        customers_df=customers_df.copy(),
        products_df=products_df.copy(),
        purchases_df=purchases_df.copy(),
        source_labels=dict(source_labels),
        capabilities=caps,
        warnings=list(warnings or []),
    )


def migrate_legacy_csv_to_bundle(
    source: str | Path | BinaryIO | TextIO,
    source_label: str,
    *,
    is_simulated: bool = False,
) -> tuple[DataBundle, list[str]]:
    """Migrate a legacy 6-column CSV safely without inventing IDs or costs.

    Rules:
    - Does NOT invent transaction IDs (basket analysis stays disabled).
    - Marks customer_id as ANONYMOUS (customer analytics stays disabled).
    - Uses latest row per product for `current_stock` (never sums stock across rows!).
    - Leaves `purchase_cost` as NaN (NEVER derived from `selling_price`).
    """
    legacy_df, warnings = validate_and_load_csv(source)
    warnings = list(warnings)
    warnings.append(
        "Legacy 6-column CSV detected: customer IDs are marked ANONYMOUS, no transaction IDs "
        "were invented, and purchase_cost is left blank (never derived from selling_price). "
        "Customer, Basket, and Supplier analytics are disabled until the 4-table datasets are loaded."
    )

    tx_df = pd.DataFrame(
        {
            "transaction_id": "",
            "date": legacy_df["date"],
            "customer_id": ANONYMOUS_CUSTOMER_ID,
            "product_id": legacy_df["product"].astype(str),
            "quantity": legacy_df["quantity"].astype("int64"),
            "unit_price": legacy_df["unit_price"].astype("float64"),
            "discount": 0.0,
            "payment_method": "Unspecified",
            "sales_channel": "Unspecified",
            "gross_amount": legacy_df["revenue"].astype("float64"),
            "net_amount": legacy_df["revenue"].astype("float64"),
        }
    )

    latest_rows = legacy_df.groupby("product", as_index=False).last()
    products_df = pd.DataFrame(
        {
            "product_id": latest_rows["product"].astype(str),
            "product_name": latest_rows["product"].astype(str),
            "category": "Uncategorized",
            "current_stock": latest_rows["stock"].astype("int64"),
            "minimum_stock": 0,
            "selling_price": latest_rows["unit_price"].astype("float64").round(2),
            "purchase_cost": np.nan,  # NEVER derive from selling_price
            "lead_time_days": latest_rows["lead_time_days"].astype("int64"),
            "supplier_id": "Unspecified",
            "reorder_multiple": 1,
            "last_updated": latest_rows["date"],
        }
    )

    customers_df = pd.DataFrame(columns=CUSTOMER_COLUMNS)
    purchases_df = pd.DataFrame(columns=PURCHASE_COLUMNS)

    caps = build_capabilities("legacy_6col", tx_df, customers_df, products_df, purchases_df)
    bundle = DataBundle(
        mode="legacy_6col",
        is_simulated=is_simulated,
        transactions_df=tx_df,
        customers_df=customers_df,
        products_df=products_df,
        purchases_df=purchases_df,
        source_labels={"legacy_sales": source_label},
        capabilities=caps,
        warnings=warnings,
    )
    return bundle, warnings


def load_sample_msme_bundle(data_dir: Path) -> tuple[DataBundle, list[str]]:
    """Load the 4 simulated MSME demonstration CSV files."""
    prod_rep = validate_products_csv(data_dir / "sample_products.csv")
    cust_rep = validate_customers_csv(data_dir / "sample_customers.csv")
    if not prod_rep.ok:
        raise DataValidationError(prod_rep.errors, prod_rep.warnings)
    if not cust_rep.ok:
        raise DataValidationError(cust_rep.errors, cust_rep.warnings)

    tx_rep = validate_transactions_csv(
        data_dir / "sample_sales_transactions.csv",
        products_df=prod_rep.accepted_df,
        customers_df=cust_rep.accepted_df,
    )
    pur_rep = validate_purchases_csv(
        data_dir / "sample_purchases.csv",
        products_df=prod_rep.accepted_df,
    )
    if not tx_rep.ok:
        raise DataValidationError(tx_rep.errors, tx_rep.warnings)
    if not pur_rep.ok:
        raise DataValidationError(pur_rep.errors, pur_rep.warnings)

    all_warnings = prod_rep.warnings + cust_rep.warnings + tx_rep.warnings + pur_rep.warnings
    bundle = make_msme_bundle(
        transactions_df=tx_rep.accepted_df,
        customers_df=cust_rep.accepted_df,
        products_df=prod_rep.accepted_df,
        purchases_df=pur_rep.accepted_df,
        is_simulated=True,
        source_labels={
            "transactions": "data/sample_sales_transactions.csv (Simulated)",
            "customers": "data/sample_customers.csv (Simulated)",
            "products": "data/sample_products.csv (Simulated)",
            "purchases": "data/sample_purchases.csv (Simulated)",
        },
        warnings=all_warnings,
    )
    return bundle, all_warnings


def get_template_csv_bytes(kind: str) -> bytes:
    """Return UTF-8 CSV template bytes (header row only) for the requested dataset."""
    schema_map = {
        "transactions": TXN_COLUMNS,
        "customers": CUSTOMER_COLUMNS,
        "products": PRODUCT_COLUMNS,
        "purchases": PURCHASE_COLUMNS,
        "legacy": LEGACY_COLUMNS,
    }
    cols = schema_map[kind]
    return (",".join(cols) + "\n").encode("utf-8")

