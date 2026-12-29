"""Business Intelligence analytics built on the connected 4-table MSME model.

Every insight is strictly gated on available data — never invents customer
identities, basket links, supplier delivery performance, or purchase costs.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd

from modules.data_model import ANONYMOUS_CUSTOMER_ID, DataBundle


def compute_transaction_summary(bundle: DataBundle) -> dict[str, Any]:
    """Gross sales, discounts, net sales, and distinct bill count."""
    tx = bundle.transactions_df
    if tx.empty:
        return {
            "gross_sales": 0.0,
            "total_discounts": 0.0,
            "net_sales": 0.0,
            "discount_pct": 0.0,
            "line_items": 0,
            "transactions": 0,
            "avg_bill_value": None,
            "avg_items_per_bill": None,
            "has_baskets": False,
        }

    gross = float(tx["gross_amount"].sum())
    disc = float(tx["discount"].sum())
    net = float(tx["net_amount"].sum())
    disc_pct = (disc / gross * 100.0) if gross > 0 else 0.0
    has_baskets = bool(bundle.capabilities.get("has_baskets", False))

    if has_baskets:
        n_bills = int(tx["transaction_id"].nunique())
        avg_bill = round(net / n_bills, 2) if n_bills > 0 else 0.0
        avg_items = round(float(tx["quantity"].sum()) / n_bills, 2) if n_bills > 0 else 0.0
    else:
        n_bills = 0
        avg_bill = None
        avg_items = None

    return {
        "gross_sales": round(gross, 2),
        "total_discounts": round(disc, 2),
        "net_sales": round(net, 2),
        "discount_pct": round(disc_pct, 2),
        "line_items": len(tx),
        "transactions": n_bills,
        "avg_bill_value": avg_bill,
        "avg_items_per_bill": avg_items,
        "has_baskets": has_baskets,
    }


def compute_customer_intelligence(bundle: DataBundle) -> dict[str, Any]:
    """New/returning, repeat rate, RFM segmentation, churn risk, and retention."""
    if not bundle.capabilities.get("has_customers", False):
        return {
            "available": False,
            "reason": (
                "Customer analytics require transaction-level data with non-anonymous "
                "customer_id values linked to the Customer Master dataset."
            ),
        }

    tx = bundle.transactions_df.copy()
    total_net = float(tx["net_amount"].sum())
    total_bills = int(tx["transaction_id"].nunique())

    anon_tx = tx.loc[tx["customer_id"] == ANONYMOUS_CUSTOMER_ID]
    id_tx = tx.loc[tx["customer_id"] != ANONYMOUS_CUSTOMER_ID]
    anon_bills = int(anon_tx["transaction_id"].nunique()) if not anon_tx.empty else 0
    id_bills = int(id_tx["transaction_id"].nunique()) if not id_tx.empty else 0

    if id_tx.empty:
        return {
            "available": False,
            "reason": "All loaded transactions are anonymous — no identified customer behaviour to analyse.",
        }

    as_of_date = tx["date"].max()

    # Bill-level aggregation per identified customer (never treating rows as separate visits!)
    bills_df = (
        id_tx.groupby(["customer_id", "transaction_id"], as_index=False)
        .agg(date=("date", "max"), bill_net=("net_amount", "sum"), units=("quantity", "sum"))
    )

    cust_agg = (
        bills_df.groupby("customer_id", as_index=False)
        .agg(
            last_date=("date", "max"),
            first_date=("date", "min"),
            frequency=("transaction_id", "nunique"),
            monetary=("bill_net", "sum"),
            total_units=("units", "sum"),
        )
    )
    cust_agg["recency_days"] = (as_of_date - cust_agg["last_date"]).dt.days.astype(int)
    cust_agg["monetary"] = cust_agg["monetary"].round(2)
    cust_agg["avg_bill"] = (cust_agg["monetary"] / cust_agg["frequency"]).round(2)

    if not bundle.customers_df.empty:
        cust_agg = cust_agg.merge(
            bundle.customers_df[["customer_id", "customer_type", "broad_location", "preferred_channel"]],
            on="customer_id",
            how="left",
        )

    # New/one-time (1 bill in dataset) vs Returning (>= 2 bills)
    cust_agg["is_returning"] = cust_agg["frequency"] >= 2
    active_count = len(cust_agg)
    returning_count = int(cust_agg["is_returning"].sum())
    new_count = active_count - returning_count
    repeat_rate = round((returning_count / active_count * 100.0) if active_count > 0 else 0.0, 1)

    id_rev = float(id_tx["net_amount"].sum())
    repeat_rev = float(cust_agg.loc[cust_agg["is_returning"], "monetary"].sum())
    repeat_rev_of_id_pct = round((repeat_rev / id_rev * 100.0) if id_rev > 0 else 0.0, 1)
    repeat_rev_of_total_pct = round((repeat_rev / total_net * 100.0) if total_net > 0 else 0.0, 1)

    # Safe quantile-based RFM scoring (handles small customer counts cleanly!)
    def _score_series(s: pd.Series, *, ascending_is_better: bool) -> pd.Series:
        if s.nunique() <= 1:
            return pd.Series(np.full(len(s), 3, dtype=int), index=s.index)
        ranked = s.rank(method="first", ascending=ascending_is_better)
        bins = min(4, s.nunique())
        scores = pd.qcut(ranked, q=bins, labels=False) + 1
        # Map 1..bins into roughly 1..4 so thresholds stay consistent
        if ascending_is_better:
            # Lower rank value is better when ascending_is_better=True (Recency)
            return ((bins - scores) + 1).astype(int)
        return scores.astype(int)

    cust_agg["r_score"] = _score_series(cust_agg["recency_days"], ascending_is_better=True)
    cust_agg["f_score"] = _score_series(cust_agg["frequency"], ascending_is_better=False)
    cust_agg["m_score"] = _score_series(cust_agg["monetary"], ascending_is_better=False)

    def _rfm_segment(row: pd.Series) -> str:
        r, f, m = int(row["r_score"]), int(row["f_score"]), int(row["m_score"])
        if int(row["frequency"]) == 1 and int(row["recency_days"]) <= 21:
            return "New / One-Time"
        if r >= 3 and f >= 3 and m >= 3:
            return "Champions"
        if r >= 3 and f >= 3:
            return "Loyal"
        if r <= 2 and f >= 3:
            return "At Risk"
        if int(row["recency_days"]) > 45:
            return "Dormant"
        return "Potential"

    def _churn_risk(row: pd.Series) -> str:
        rec = int(row["recency_days"])
        if rec >= 45:
            return "High (est.)"
        if rec >= 25:
            return "Medium (est.)"
        return "Low (est.)"

    cust_agg["rfm_segment"] = cust_agg.apply(_rfm_segment, axis=1)
    cust_agg["churn_risk"] = cust_agg.apply(_churn_risk, axis=1)
    cust_agg = cust_agg.sort_values(["monetary", "frequency"], ascending=[False, False]).reset_index(drop=True)

    # Monthly customer retention (only if >= 2 distinct calendar months)
    bills_df["month"] = bills_df["date"].dt.to_period("M").astype(str)
    months = sorted(bills_df["month"].unique().tolist())
    retention_rows: list[dict[str, Any]] = []
    if len(months) >= 2:
        month_sets = {m: set(bills_df.loc[bills_df["month"] == m, "customer_id"]) for m in months}
        for i in range(1, len(months)):
            prev_m, cur_m = months[i - 1], months[i]
            prev_set, cur_set = month_sets[prev_m], month_sets[cur_m]
            retained = len(prev_set & cur_set)
            rate = round((retained / len(prev_set) * 100.0) if prev_set else 0.0, 1)
            retention_rows.append(
                {
                    "period": f"{prev_m} → {cur_m}",
                    "prev_active": len(prev_set),
                    "retained": retained,
                    "retention_pct": rate,
                }
            )
    retention_df = pd.DataFrame(retention_rows)

    segment_df = (
        cust_agg.groupby("rfm_segment", as_index=False)
        .agg(customers=("customer_id", "count"), revenue=("monetary", "sum"))
        .sort_values("revenue", ascending=False)
        .reset_index(drop=True)
    )
    segment_df["revenue"] = segment_df["revenue"].round(2)

    return {
        "available": True,
        "as_of_date": as_of_date.strftime("%Y-%m-%d"),
        "active_identified": active_count,
        "registered_total": len(bundle.customers_df),
        "new_count": new_count,
        "returning_count": returning_count,
        "repeat_rate_pct": repeat_rate,
        "repeat_rev": round(repeat_rev, 2),
        "repeat_rev_of_id_pct": repeat_rev_of_id_pct,
        "repeat_rev_of_total_pct": repeat_rev_of_total_pct,
        "identified_bills": id_bills,
        "anonymous_bills": anon_bills,
        "total_bills": total_bills,
        "anonymous_bill_share_pct": round((anon_bills / total_bills * 100.0) if total_bills > 0 else 0.0, 1),
        "high_churn_count": int((cust_agg["churn_risk"] == "High (est.)").sum()),
        "rfm_df": cust_agg,
        "segment_df": segment_df,
        "retention_df": retention_df,
    }


def compute_market_basket(bundle: DataBundle, top_n: int = 15) -> dict[str, Any]:
    """Compute product combinations from distinct `transaction_id` baskets."""
    if not bundle.capabilities.get("has_baskets", False):
        return {
            "available": False,
            "reason": (
                "Market basket analysis requires distinct transaction_id values "
                "(not available in legacy 6-column CSVs — we never assume each row is one bill)."
            ),
        }

    tx = bundle.transactions_df
    prod_names = dict(zip(bundle.products_df["product_id"].astype(str), bundle.products_df["product_name"].astype(str)))

    basket_groups = tx.groupby("transaction_id")["product_id"].apply(lambda s: sorted(set(s.astype(str))))
    total_baskets = len(basket_groups)
    multi_item_baskets = int((basket_groups.apply(len) >= 2).sum())

    if multi_item_baskets == 0:
        return {
            "available": False,
            "reason": "No multi-product transactions found to compute product combinations.",
        }

    item_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for items in basket_groups:
        for item in items:
            item_counts[item] += 1
        if len(items) >= 2:
            for pair in combinations(items, 2):
                pair_counts[pair] += 1

    rows: list[dict[str, Any]] = []
    for (a, b), count in pair_counts.most_common(top_n):
        support = count / total_baskets
        conf_a_b = count / item_counts[a] if item_counts[a] > 0 else 0.0
        conf_b_a = count / item_counts[b] if item_counts[b] > 0 else 0.0
        prob_b = item_counts[b] / total_baskets if total_baskets > 0 else 0.0
        lift = (conf_a_b / prob_b) if prob_b > 0 else 0.0
        rows.append(
            {
                "product_a": prod_names.get(a, a),
                "product_b": prod_names.get(b, b),
                "pair_label": f"{prod_names.get(a, a)} + {prod_names.get(b, b)}",
                "baskets_together": count,
                "support_pct": round(support * 100.0, 1),
                "conf_a_to_b_pct": round(conf_a_b * 100.0, 1),
                "conf_b_to_a_pct": round(conf_b_a * 100.0, 1),
                "lift": round(lift, 2),
            }
        )

    return {
        "available": True,
        "total_baskets": total_baskets,
        "multi_item_baskets": multi_item_baskets,
        "multi_item_share_pct": round(multi_item_baskets / total_baskets * 100.0, 1),
        "avg_items_per_basket": round(float(basket_groups.apply(len).mean()), 2),
        "pairs_df": pd.DataFrame(rows),
    }


def compute_supplier_analytics(bundle: DataBundle) -> dict[str, Any]:
    """Compute supplier procurement cost, order history, and fill rate from actual POs."""
    if not bundle.capabilities.get("has_purchases", False):
        return {
            "available": False,
            "reason": (
                "Supplier analytics require the Supplier Purchase Records dataset. "
                "No supplier performance data is ever invented."
            ),
        }

    pur = bundle.purchases_df.copy()
    pur["line_spend"] = (
        pur["received_quantity"].astype(float) * pur["purchase_cost"].fillna(0.0).astype(float)
    ).round(2)
    pur["ordered_value"] = (
        pur["ordered_quantity"].astype(float) * pur["purchase_cost"].fillna(0.0).astype(float)
    ).round(2)
    pur["missing_cost"] = pur["purchase_cost"].isna()

    prod_names = dict(zip(bundle.products_df["product_id"].astype(str), bundle.products_df["product_name"].astype(str)))
    pur["product_name"] = pur["product_id"].map(lambda pid: prod_names.get(str(pid), str(pid)))

    sup_df = (
        pur.groupby("supplier_id", as_index=False)
        .agg(
            orders=("purchase_id", "nunique"),
            ordered_units=("ordered_quantity", "sum"),
            received_units=("received_quantity", "sum"),
            total_spend=("line_spend", "sum"),
            ordered_value=("ordered_value", "sum"),
            pending_orders=("purchase_status", lambda s: int((s == "Pending").sum())),
            partial_orders=("purchase_status", lambda s: int((s == "Partial").sum())),
            delayed_orders=("purchase_status", lambda s: int((s == "Delayed").sum())),
            received_orders=("purchase_status", lambda s: int((s == "Received").sum())),
            missing_cost_rows=("missing_cost", "sum"),
        )
    )
    sup_df["fill_rate_pct"] = np.where(
        sup_df["ordered_units"] > 0,
        (sup_df["received_units"] / sup_df["ordered_units"] * 100.0).round(1),
        0.0,
    )
    sup_df["total_spend"] = sup_df["total_spend"].round(2)
    sup_df["ordered_value"] = sup_df["ordered_value"].round(2)
    sup_df = sup_df.sort_values("total_spend", ascending=False).reset_index(drop=True)

    status_df = (
        pur.groupby("purchase_status", as_index=False)
        .agg(orders=("purchase_id", "nunique"), ordered_units=("ordered_quantity", "sum"))
        .sort_values("orders", ascending=False)
        .reset_index(drop=True)
    )

    pur["month"] = pur["date"].dt.to_period("M").astype(str)
    monthly_spend_df = (
        pur.groupby(["month", "supplier_id"], as_index=False)
        .agg(spend=("line_spend", "sum"))
        .sort_values(["month", "supplier_id"])
        .reset_index(drop=True)
    )

    total_ordered = int(pur["ordered_quantity"].sum())
    total_received = int(pur["received_quantity"].sum())
    return {
        "available": True,
        "total_orders": int(pur["purchase_id"].nunique()),
        "total_suppliers": int(pur["supplier_id"].nunique()),
        "total_ordered_units": total_ordered,
        "total_received_units": total_received,
        "overall_fill_rate_pct": round((total_received / total_ordered * 100.0) if total_ordered > 0 else 0.0, 1),
        "total_spend": round(float(pur["line_spend"].sum()), 2),
        "missing_cost_rows": int(pur["missing_cost"].sum()),
        "supplier_df": sup_df,
        "status_df": status_df,
        "monthly_spend_df": monthly_spend_df,
        "history_df": pur.sort_values(["date", "purchase_id"], ascending=[False, False]).reset_index(drop=True),
    }


def compute_category_breakdown(bundle: DataBundle) -> pd.DataFrame:
    """Product demand, discounts, and net sales grouped by product category."""
    if not bundle.capabilities.get("has_categories", False) or bundle.transactions_df.empty:
        return pd.DataFrame()
    merged = bundle.transactions_df.merge(
        bundle.products_df[["product_id", "category"]],
        on="product_id",
        how="left",
    )
    merged["category"] = merged["category"].fillna("Uncategorized")
    cat_df = (
        merged.groupby("category", as_index=False)
        .agg(
            units=("quantity", "sum"),
            gross_sales=("gross_amount", "sum"),
            discounts=("discount", "sum"),
            net_sales=("net_amount", "sum"),
        )
        .sort_values("net_sales", ascending=False)
        .reset_index(drop=True)
    )
    for col in ("gross_sales", "discounts", "net_sales"):
        cat_df[col] = cat_df[col].round(2)
    return cat_df


def compute_channel_breakdown(bundle: DataBundle) -> pd.DataFrame:
    """Sales channel comparison (e.g., In-Store vs Online)."""
    if not bundle.capabilities.get("has_channels", False) or bundle.transactions_df.empty:
        return pd.DataFrame()
    tx = bundle.transactions_df
    has_baskets = bool(bundle.capabilities.get("has_baskets", False))
    agg_dict: dict[str, Any] = {
        "units": ("quantity", "sum"),
        "net_sales": ("net_amount", "sum"),
        "discounts": ("discount", "sum"),
    }
    if has_baskets:
        agg_dict["transactions"] = ("transaction_id", "nunique")
    ch_df = tx.groupby("sales_channel", as_index=False).agg(**agg_dict)
    ch_df["net_sales"] = ch_df["net_sales"].round(2)
    ch_df["discounts"] = ch_df["discounts"].round(2)
    total_net = float(ch_df["net_sales"].sum())
    ch_df["share_pct"] = (ch_df["net_sales"] / total_net * 100.0).round(1) if total_net > 0 else 0.0
    if has_baskets:
        ch_df["avg_bill_value"] = np.where(
            ch_df["transactions"] > 0,
            (ch_df["net_sales"] / ch_df["transactions"]).round(2),
            0.0,
        )
    return ch_df.sort_values("net_sales", ascending=False).reset_index(drop=True)


def compute_payment_breakdown(bundle: DataBundle) -> pd.DataFrame:
    """Payment method breakdown (e.g., UPI, Cash, Card)."""
    if not bundle.capabilities.get("has_payments", False) or bundle.transactions_df.empty:
        return pd.DataFrame()
    tx = bundle.transactions_df
    agg_dict: dict[str, Any] = {
        "net_sales": ("net_amount", "sum"),
        "units": ("quantity", "sum"),
    }
    if bundle.capabilities.get("has_baskets", False):
        agg_dict["transactions"] = ("transaction_id", "nunique")
    pay_df = tx.groupby("payment_method", as_index=False).agg(**agg_dict)
    pay_df["net_sales"] = pay_df["net_sales"].round(2)
    return pay_df.sort_values("net_sales", ascending=False).reset_index(drop=True)


def compute_inventory_turnover(bundle: DataBundle) -> pd.DataFrame:
    """Estimated inventory turnover = units sold / current stock (annualized)."""
    if bundle.transactions_df.empty or bundle.products_df.empty:
        return pd.DataFrame()
    tx = bundle.transactions_df
    span_days = int((tx["date"].max() - tx["date"].min()).days) + 1
    if span_days < 7:
        return pd.DataFrame()

    sold = tx.groupby("product_id", as_index=False).agg(units_sold=("quantity", "sum"))
    turn_df = bundle.products_df[["product_id", "product_name", "category", "current_stock"]].merge(
        sold, on="product_id", how="left"
    )
    turn_df["units_sold"] = turn_df["units_sold"].fillna(0).astype(int)
    turn_df["est_turnover_period"] = np.where(
        turn_df["current_stock"] > 0,
        (turn_df["units_sold"] / turn_df["current_stock"]).round(2),
        np.nan,
    )
    turn_df["est_annual_turnover"] = np.where(
        turn_df["current_stock"] > 0,
        ((turn_df["units_sold"] / turn_df["current_stock"]) * (365.0 / span_days)).round(2),
        np.nan,
    )
    return turn_df.sort_values("est_annual_turnover", ascending=False, na_position="last").reset_index(drop=True)

