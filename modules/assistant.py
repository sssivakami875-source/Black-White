"""Keyword- and product-based Q&A helper for the Ask SmartStock chat page.

No external AI, no language models, and no API keys.
Every number comes directly from the app's existing functions on the loaded data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from modules.analytics import (
    compute_product_performance,
    compute_sales_kpis,
    get_best_and_least_sellers,
)
from modules.forecasting import forecast_next_7_days
from modules.inventory import compute_inventory_health
from modules.recommendations import generate_recommendations

EXAMPLE_QUESTIONS: list[str] = [
    "Give me a sales report",
    "Which items are in stock, low, or out of stock?",
    "What are the best and least selling items?",
    "Predict next 7 days' demand for all products",
    "What should I reorder and how much?",
    "Give me marketing ideas and bundles to try",
]

_CAPABILITIES_TEXT = (
    "Here is what you can ask me:\n"
    "- **Sales report** — total revenue, units, average daily sales, and recent trend\n"
    "- **Availability** — which items are in stock, low, or out of stock (with quantities)\n"
    "- **Best & least sellers** — by units sold and by revenue\n"
    "- **Prediction (estimate)** — next 7 days' demand for one product or all products\n"
    "- **Reorder** — what to order and how much\n"
    "- **Marketing** — top sellers, slow/falling items, and offer/bundle ideas to try\n\n"
    "You can also name a product from your loaded data, e.g. *\"Predict next 7 days for Amul Toned Milk\"* "
    "or *\"Is Aashirvaad Atta in stock?\"*."
)

# Words that represent query intent/grammar rather than product names.
_STOP_WORDS: set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "do", "does",
    "for", "from", "give", "got", "has", "have", "how", "i", "if", "in", "is", "it",
    "list", "me", "more", "most", "much", "many", "my", "need", "needs", "next",
    "no", "not", "of", "on", "or", "our", "please", "should", "show", "some",
    "tell", "than", "that", "the", "their", "them", "there", "these", "this",
    "those", "to", "us", "was", "we", "were", "what", "whats", "which", "who",
    "will", "with", "would", "you", "your", "about", "any", "all", "everything",
    "every", "each", "overall", "total", "right", "now", "today", "currently",
    "current", "latest", "recent", "past", "last", "week", "weekly", "weeks",
    "day", "days", "daily", "month", "sales", "sale", "sell", "selling", "sold",
    "seller", "sellers", "revenue", "money", "earnings", "report", "summary",
    "overview", "units", "unit", "average", "avg", "trend", "trends", "status",
    "performance", "stock", "stocks", "inventory", "available", "availability",
    "left", "remaining", "low", "out", "running", "run", "shortage", "healthy",
    "best", "top", "highest", "least", "worst", "lowest", "bottom", "biggest",
    "smallest", "popular", "slow", "moving", "slowmoving", "falling", "fall",
    "drop", "dropping", "decline", "declining", "predict", "prediction",
    "predicted", "forecast", "forecasted", "demand", "expected", "future",
    "upcoming", "estimate", "estimated", "order", "orders", "reorder", "restock",
    "buy", "purchase", "replenish", "quantity", "qty", "supplier", "marketing",
    "market", "promote", "promotion", "promo", "offer", "offers", "bundle",
    "bundles", "discount", "discounts", "campaign", "clearance", "clear",
    "boost", "idea", "ideas", "try", "suggest", "suggested", "suggestion",
    "suggestions", "item", "items", "product", "products", "sku", "skus",
    "goods", "one", "only", "help", "hi", "hello", "hey", "ask", "example",
    "examples", "check", "know", "want", "find", "get", "see", "like", "make",
}

# Generic packaging / unit words ignored when matching partial product tokens.
_UNIT_NOISE: set[str] = {
    "kg", "g", "gm", "l", "ml", "pack", "box", "jar", "bottle", "loaf", "ct",
    "pcs", "pc", "1kg", "5kg", "1l", "2l", "500g", "400g", "250g", "200g",
    "100g", "1g", "10g", "250ml", "500ml", "12ct", "fresh", "toned", "organic",
    "free", "range",
}


@dataclass(frozen=True)
class AssistantReply:
    """Structured reply returned by `answer_question`."""

    intent: str
    markdown: str
    matched_products: list[str]


def _normalize(text: str) -> str:
    """Lowercase text and keep only alphanumeric characters and single spaces."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _base_name(product: str) -> str:
    """Remove parenthetical pack sizes such as `(1L)` or `(5kg)`."""
    return re.sub(r"\([^)]*\)", "", product).strip()


def _distinctive_tokens(product: str) -> set[str]:
    """Return meaningful lowercase tokens identifying a product."""
    tokens = _normalize(_base_name(product)).split()
    return {t for t in tokens if len(t) >= 3 and t not in _UNIT_NOISE and t not in _STOP_WORDS}


def _match_products(query: str, products: list[str]) -> tuple[list[str], list[str]]:
    """Match mentioned product names from the loaded dataset.

    Returns:
        (matched_products, unmatched_candidate_terms)
    """
    norm_q = _normalize(query)
    q_tokens = set(norm_q.split())

    # 1. Exact full or base name match (handles multi-word names cleanly).
    exact_matches: list[str] = []
    for prod in products:
        norm_full = _normalize(prod)
        norm_base = _normalize(_base_name(prod))
        if (norm_full and f" {norm_full} " in f" {norm_q} ") or (
            norm_base and f" {norm_base} " in f" {norm_q} "
        ):
            exact_matches.append(prod)
    if exact_matches:
        return exact_matches, []

    # 2. Score by overlap of distinctive tokens (works for any uploaded CSV).
    scored: list[tuple[int, str]] = []
    matched_tokens: set[str] = set()
    for prod in products:
        p_tokens = _distinctive_tokens(prod)
        overlap = p_tokens & q_tokens
        if overlap:
            scored.append((len(overlap), prod))
            matched_tokens |= overlap

    if scored:
        best_score = max(s for s, _ in scored)
        best_matches = [prod for s, prod in scored if s == best_score]
        return best_matches, []

    # 3. No product matched — check if the user appears to have named an unknown product.
    unknown_candidates = [
        t for t in q_tokens
        if len(t) >= 3 and not t.isdigit() and t not in _STOP_WORDS and t not in _UNIT_NOISE
    ]
    return [], sorted(unknown_candidates)


def _detect_intent(norm_q: str) -> str:
    """Classify the question using deterministic keyword rules."""
    tokens = set(norm_q.split())

    def _has_any(*phrases: str) -> bool:
        padded = f" {norm_q} "
        for phrase in phrases:
            if " " in phrase:
                if f" {phrase} " in padded:
                    return True
            elif phrase in tokens:
                return True
        return False

    # Marketing first so phrases like "items that sell most + bundle offers" route here.
    if _has_any(
        "marketing", "promote", "promotion", "promo", "offer", "offers",
        "bundle", "bundles", "discount", "discounts", "campaign",
        "clearance", "clear stock", "boost sales", "sell more",
        "idea", "ideas",
    ):
        return "marketing"

    # Best and least selling items
    if _has_any(
        "best", "least", "worst", "top selling", "top seller", "top sellers",
        "lowest selling", "highest selling", "most sold", "most selling",
        "slowest selling", "bottom", "highest revenue", "lowest revenue",
        "best selling", "least selling", "best seller", "least seller",
    ):
        return "best_least"

    # Prediction / next 7 days forecast
    if _has_any(
        "predict", "prediction", "predicted", "forecast", "forecasted",
        "next 7", "next seven", "next week", "upcoming", "expected demand",
        "future demand", "demand for", "estimate",
    ):
        return "forecast"

    # Reorder / purchasing
    if _has_any(
        "reorder", "restock", "replenish", "what to order", "how much to order",
        "need to order", "should order", "should i order", "order", "buy", "purchase",
    ):
        return "reorder"

    # Availability / stock levels
    if _has_any(
        "available", "availability", "in stock", "out of stock", "low stock",
        "stock", "stocks", "inventory", "how many left", "left", "remaining",
        "running out", "run out", "shortage",
    ):
        return "availability"

    # Sales report / summary / revenue / trend
    if _has_any(
        "sales report", "sales summary", "report", "summary", "revenue",
        "total sales", "units sold", "average daily", "avg daily", "daily sales",
        "recent trend", "trend", "sales", "performance",
    ):
        return "sales_report"

    if _has_any("hi", "hello", "hey", "help", "what can i ask", "what can you ask", "examples"):
        return "help"

    return "unknown"


def _fmt_inr(val: float) -> str:
    return f"₹{val:,.2f}"


def _footer_note(is_simulated: bool, latest_date_str: str | None = None, includes_forecast: bool = False) -> str:
    notes: list[str] = []
    if latest_date_str:
        notes.append(f"Stock is as of **{latest_date_str}** (latest date in the file).")
    if includes_forecast:
        notes.append("All forecast figures are **estimates**.")
    if is_simulated:
        notes.append("Data source: **simulated** sample dataset (`data/sample_sales.csv`).")
    if not notes:
        return ""
    return "\n\n---\n" + " ".join(f"*{n}*" for n in notes)


def _unknown_product_reply(
    unknown_terms: list[str],
    products: list[str],
    is_simulated: bool,
) -> AssistantReply:
    terms_text = ", ".join(f"`{t}`" for t in unknown_terms)
    prod_list = ", ".join(f"**{p}**" for p in products)
    msg = (
        f"I couldn't find {terms_text} in the loaded dataset.\n\n"
        f"**Available products ({len(products)}):** {prod_list}\n\n"
        + _CAPABILITIES_TEXT
        + _footer_note(is_simulated)
    )
    return AssistantReply(intent="unknown_product", markdown=msg, matched_products=[])


def _answer_sales_report(
    df: pd.DataFrame,
    matched_products: list[str],
    is_simulated: bool,
) -> AssistantReply:
    kpis = compute_sales_kpis(df)
    prod_df = compute_product_performance(df)
    rec_res = generate_recommendations(df)
    date_min = df["date"].min().strftime("%Y-%m-%d")
    date_max = df["date"].max().strftime("%Y-%m-%d")

    if len(matched_products) == 1:
        p = matched_products[0]
        row = prod_df.loc[prod_df["product"] == p].iloc[0]
        trend_txt = (
            f"{row['trend_pct']:+.1f}% ({row['trend_label']})"
            if pd.notna(row["trend_pct"])
            else str(row["trend_label"])
        )
        msg = (
            f"**Sales Report — {p}** (`{date_min}` to `{date_max}`, {kpis.num_days} days)\n\n"
            f"- **Total Revenue:** {_fmt_inr(float(row['total_revenue']))} ({row['revenue_share_pct']:.1f}% of store)\n"
            f"- **Total Units Sold:** {int(row['total_units']):,} units\n"
            f"- **Average Daily Sales:** {row['avg_daily_units']:.2f} units/day "
            f"({_fmt_inr(float(row['avg_daily_revenue']))}/day)\n"
            f"- **Weighted Avg Price:** {_fmt_inr(float(row['avg_unit_price']))}\n"
            f"- **Recent Trend (2nd half vs 1st half):** {trend_txt}\n"
            f"- **Latest Stock:** {int(row['latest_stock']):,} units"
            + _footer_note(is_simulated, latest_date_str=date_max)
        )
        return AssistantReply(intent="sales_report", markdown=msg, matched_products=matched_products)

    rev_delta = f"{kpis.revenue_delta_pct:+.1f}%" if kpis.revenue_delta_pct is not None else "N/A"
    unit_delta = f"{kpis.units_delta_pct:+.1f}%" if kpis.units_delta_pct is not None else "N/A"
    growing = int((prod_df["trend_label"] == "Growing").sum())
    declining = int((prod_df["trend_label"] == "Declining").sum())
    steady = int((prod_df["trend_label"] == "Steady").sum())

    lines = [
        f"**Sales Report** (`{date_min}` to `{date_max}`, {kpis.num_days} calendar days, {kpis.num_products} products)\n",
        f"- **Total Revenue:** {_fmt_inr(kpis.total_revenue)}",
        f"- **Total Units Sold:** {kpis.total_units:,} units",
        f"- **Average Daily Sales:** {_fmt_inr(kpis.avg_daily_revenue)}/day · {kpis.avg_daily_units:,.1f} units/day",
        f"- **Weighted Avg Price:** {_fmt_inr(kpis.weighted_avg_price)}",
        f"- **Recent Trend (2nd half vs 1st half):** Revenue {rev_delta} · Units {unit_delta}",
        f"- **Product Momentum:** {growing} growing, {steady} steady, {declining} declining",
    ]
    if rec_res.sales_drop_count > 0:
        drops = [r.product for r in rec_res.recommendations if r.category == "Sales Drop"]
        lines.append(
            f"- **Weekly Drops (≥20% vs previous 7 days):** {', '.join(drops)}"
        )
    msg = "\n".join(lines) + _footer_note(is_simulated, latest_date_str=date_max)
    return AssistantReply(intent="sales_report", markdown=msg, matched_products=[])


def _answer_availability(
    df: pd.DataFrame,
    matched_products: list[str],
    is_simulated: bool,
) -> AssistantReply:
    latest_date = df["date"].max().strftime("%Y-%m-%d")
    inv_res = compute_inventory_health(df)
    inv_df = inv_res.inventory_df

    if len(matched_products) == 1:
        p = matched_products[0]
        row = inv_df.loc[inv_df["product"] == p].iloc[0]
        stock = int(row["current_stock"])
        if stock == 0:
            state = "Out of Stock"
        elif bool(row["stockout_risk"]):
            state = "Low Stock (Stockout Risk)"
        elif bool(row["slow_moving"]):
            state = "In Stock (Slow-Moving / Excess)"
        else:
            state = "In Stock (Healthy)"
        msg = (
            f"**Availability — {p}**\n\n"
            f"- **Status:** {state}\n"
            f"- **Quantity on Hand:** {stock:,} units\n"
            f"- **Days of Cover (estimate):** {row['days_of_cover_display']}\n"
            f"- **Lead Time:** {int(row['lead_time_days'])} days"
            + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
        )
        return AssistantReply(intent="availability", markdown=msg, matched_products=matched_products)

    out_of_stock = inv_df.loc[inv_df["current_stock"] == 0]
    low_stock = inv_df.loc[(inv_df["current_stock"] > 0) & inv_df["stockout_risk"]]
    healthy = inv_df.loc[(inv_df["current_stock"] > 0) & (~inv_df["stockout_risk"]) & (~inv_df["slow_moving"])]
    slow = inv_df.loc[(inv_df["current_stock"] > 0) & inv_df["slow_moving"]]

    def _fmt_rows(sub: pd.DataFrame) -> str:
        if sub.empty:
            return "- None"
        return "\n".join(
            f"- **{r.product}** — {int(r.current_stock):,} units "
            f"(cover: {r.days_of_cover_display}, lead time: {int(r.lead_time_days)} d)"
            for r in sub.itertuples(index=False)
        )

    msg = (
        f"**Stock Availability** ({inv_res.total_products} products)\n\n"
        f"**Out of Stock ({len(out_of_stock)})**\n{_fmt_rows(out_of_stock)}\n\n"
        f"**Low Stock / Stockout Risk ({len(low_stock)})**\n{_fmt_rows(low_stock)}\n\n"
        f"**In Stock — Healthy ({len(healthy)})**\n{_fmt_rows(healthy)}\n\n"
        f"**In Stock — Slow-Moving / Excess ({len(slow)})**\n{_fmt_rows(slow)}"
        + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
    )
    return AssistantReply(intent="availability", markdown=msg, matched_products=[])


def _answer_best_least(
    df: pd.DataFrame,
    is_simulated: bool,
) -> AssistantReply:
    prod_df = compute_product_performance(df)
    sellers = get_best_and_least_sellers(prod_df)
    date_min = df["date"].min().strftime("%Y-%m-%d")
    date_max = df["date"].max().strftime("%Y-%m-%d")

    bu = sellers["best_by_units"]
    lu = sellers["least_by_units"]
    br = sellers["best_by_revenue"]
    lr = sellers["least_by_revenue"]

    msg = (
        f"**Best & Least Selling Items** (`{date_min}` to `{date_max}`)\n\n"
        f"**By Units Sold**\n"
        f"- **Best Seller:** {bu['product']} — {int(bu['total_units']):,} units "
        f"({bu['avg_daily_units']:.2f}/day, {_fmt_inr(float(bu['total_revenue']))})\n"
        f"- **Least Seller:** {lu['product']} — {int(lu['total_units']):,} units "
        f"({lu['avg_daily_units']:.2f}/day, {_fmt_inr(float(lu['total_revenue']))})\n\n"
        f"**By Revenue**\n"
        f"- **Best Seller:** {br['product']} — {_fmt_inr(float(br['total_revenue']))} "
        f"({br['revenue_share_pct']:.1f}% share, {int(br['total_units']):,} units)\n"
        f"- **Least Seller:** {lr['product']} — {_fmt_inr(float(lr['total_revenue']))} "
        f"({lr['revenue_share_pct']:.1f}% share, {int(lr['total_units']):,} units)"
        + _footer_note(is_simulated, latest_date_str=date_max)
    )
    return AssistantReply(intent="best_least", markdown=msg, matched_products=[])


def _answer_forecast(
    df: pd.DataFrame,
    matched_products: list[str],
    is_simulated: bool,
) -> AssistantReply:
    fc_res = forecast_next_7_days(df)
    latest_date = df["date"].max().strftime("%Y-%m-%d")
    short_line = (
        f"\n\n> *Short history notice:* {fc_res.short_history_note}"
        if fc_res.is_short_history and fc_res.short_history_note
        else ""
    )

    if len(matched_products) == 1:
        p = matched_products[0]
        s_row = fc_res.product_summary_df.loc[fc_res.product_summary_df["product"] == p].iloc[0]
        d_rows = fc_res.forecast_df.loc[fc_res.forecast_df["product"] == p].sort_values("date")
        daily_lines = "\n".join(
            f"- {r.date.strftime('%Y-%m-%d')} ({r.weekday_short}): **{r.predicted_units:.1f}** units (est.)"
            for r in d_rows.itertuples(index=False)
        )
        msg = (
            f"**Next 7-Day Demand Estimate — {p}**\n\n"
            f"- **Total Estimated Units:** {s_row['next_7d_units']:.1f} units\n"
            f"- **Average Daily Estimate:** {s_row['avg_daily_forecast']:.2f} units/day\n"
            f"- **Estimated 7-Day Revenue:** {_fmt_inr(float(s_row['next_7d_revenue']))}\n"
            f"- **Last 7 Days Actual:** {int(s_row['last_7d_actual_units']):,} units\n"
            f"- **Method:** {s_row['method']} (last {fc_res.lookback_days} d, missing days = 0)\n\n"
            f"**Day-by-Day Estimates**\n{daily_lines}"
            + short_line
            + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
        )
        return AssistantReply(intent="forecast", markdown=msg, matched_products=matched_products)

    rows_txt = "\n".join(
        f"- **{r.product}** — **{r.next_7d_units:.1f}** units (est.), "
        f"{_fmt_inr(float(r.next_7d_revenue))}, last 7d actual: {int(r.last_7d_actual_units):,}"
        for r in fc_res.product_summary_df.itertuples(index=False)
    )
    msg = (
        f"**Next 7-Day Demand Estimate — All Products**\n\n"
        f"- **Total Estimated Units:** {fc_res.total_next_units:,.1f} units\n"
        f"- **Total Estimated Revenue:** {_fmt_inr(fc_res.total_next_revenue)}\n"
        f"- **Method:** Same-weekday average of the last {fc_res.lookback_days} day(s) (missing days = 0)\n\n"
        f"**By Product (estimates)**\n{rows_txt}"
        + short_line
        + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
    )
    return AssistantReply(intent="forecast", markdown=msg, matched_products=[])


def _answer_reorder(
    df: pd.DataFrame,
    matched_products: list[str],
    is_simulated: bool,
) -> AssistantReply:
    latest_date = df["date"].max().strftime("%Y-%m-%d")
    inv_res = compute_inventory_health(df)
    inv_df = inv_res.inventory_df

    if len(matched_products) == 1:
        p = matched_products[0]
        row = inv_df.loc[inv_df["product"] == p].iloc[0]
        reason = (
            "Slow-moving (> 30 days cover), so reorder is set to **0**."
            if bool(row["slow_moving"])
            else (
                "Urgent stockout risk — cover is within lead time."
                if bool(row["stockout_risk"])
                else (
                    "Below target stock (lead time + 10 days)."
                    if int(row["reorder_qty"]) > 0
                    else "Sufficient stock on hand."
                )
            )
        )
        msg = (
            f"**Reorder Plan — {p}**\n\n"
            f"- **Suggested Reorder Quantity:** **{int(row['reorder_qty']):,} units**\n"
            f"- **Reason:** {reason}\n"
            f"- **Current Stock:** {int(row['current_stock']):,} units · "
            f"Cover (est.): {row['days_of_cover_display']} · Lead Time: {int(row['lead_time_days'])} d\n"
            f"- **Daily Demand (est.):** {row['daily_demand']:.2f}/day · "
            f"Target Stock: {row['target_stock']:.1f} units"
            + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
        )
        return AssistantReply(intent="reorder", markdown=msg, matched_products=matched_products)

    urgent = inv_df.loc[inv_df["stockout_risk"] & (inv_df["reorder_qty"] > 0)]
    planned = inv_df.loc[(~inv_df["stockout_risk"]) & (inv_df["reorder_qty"] > 0)]
    paused = inv_df.loc[inv_df["slow_moving"]]

    def _fmt_reorder(sub: pd.DataFrame) -> str:
        if sub.empty:
            return "- None"
        return "\n".join(
            f"- **{r.product}** — order **{int(r.reorder_qty):,} units** "
            f"(stock: {int(r.current_stock):,}, cover: {r.days_of_cover_display}, LT: {int(r.lead_time_days)} d)"
            for r in sub.itertuples(index=False)
        )

    paused_txt = (
        "\n".join(
            f"- **{r.product}** — order **0 units** (slow-moving, cover: {r.days_of_cover_display})"
            for r in paused.itertuples(index=False)
        )
        if not paused.empty
        else "- None"
    )

    msg = (
        f"**Reorder Plan** — Total suggested: **{inv_res.total_reorder_units:,} units** "
        f"across **{inv_res.reorder_needed_count}** product(s)\n\n"
        f"**Order Now — Stockout Risk ({len(urgent)})**\n{_fmt_reorder(urgent)}\n\n"
        f"**Schedule Next Cycle — Below Target ({len(planned)})**\n{_fmt_reorder(planned)}\n\n"
        f"**Do Not Reorder — Slow-Moving ({len(paused)})**\n{paused_txt}"
        + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
    )
    return AssistantReply(intent="reorder", markdown=msg, matched_products=[])


def _answer_marketing(
    df: pd.DataFrame,
    is_simulated: bool,
) -> AssistantReply:
    latest_date = df["date"].max().strftime("%Y-%m-%d")
    prod_df = compute_product_performance(df)
    inv_res = compute_inventory_health(df)
    rec_res = generate_recommendations(df, inventory_result=inv_res)

    top_by_units = prod_df.sort_values(["total_units", "total_revenue"], ascending=False).head(3)
    slow_df = inv_res.inventory_df.loc[inv_res.inventory_df["slow_moving"]]
    falling_df = prod_df.loc[prod_df["trend_label"] == "Declining"].sort_values("trend_pct")
    weekly_drops = [r for r in rec_res.recommendations if r.category == "Sales Drop"]

    top_lines = "\n".join(
        f"- **{r.product}** — {int(r.total_units):,} units, {_fmt_inr(float(r.total_revenue))} "
        f"({r.revenue_share_pct:.1f}% rev share)"
        for r in top_by_units.itertuples(index=False)
    )
    slow_lines = (
        "\n".join(
            f"- **{r.product}** — {int(r.current_stock):,} units left, cover: {r.days_of_cover_display}"
            for r in slow_df.itertuples(index=False)
        )
        if not slow_df.empty
        else "- None currently over 30 days of cover."
    )
    falling_lines_list: list[str] = []
    for r in falling_df.itertuples(index=False):
        falling_lines_list.append(
            f"- **{r.product}** — {r.trend_pct:+.1f}% (2nd half vs 1st half)"
        )
    for r in weekly_drops:
        falling_lines_list.append(
            f"- **{r.product}** — weekly drop: {r.numbers}"
        )
    falling_lines = "\n".join(falling_lines_list) if falling_lines_list else "- None flagged as declining."

    # Build concrete, grounded offer/bundle ideas clearly labeled as ideas to try.
    ideas: list[str] = []
    top_names = top_by_units["product"].tolist()
    anchor = top_names[0] if top_names else None
    if not slow_df.empty and anchor:
        for slow_prod in slow_df["product"].tolist()[:2]:
            ideas.append(
                f"- **Combo bundle (idea to try):** Pair slow-moving **{slow_prod}** with top seller "
                f"**{anchor}** at a small combined discount to help move excess stock."
            )
    if not slow_df.empty:
        ideas.append(
            "- **Clearance display (idea to try):** Pause reorders on slow-moving items and test a "
            "limited-time markdown or checkout-counter placement."
        )
    if not falling_df.empty:
        drop_names = ", ".join(f"**{p}**" for p in falling_df["product"].tolist()[:2])
        ideas.append(
            f"- **Win-back promo (idea to try):** Test a short multi-buy offer or refreshed shelf tag "
            f"for {drop_names} and track whether weekly units recover."
        )
    if anchor:
        ideas.append(
            f"- **Traffic driver (idea to try):** Keep top seller **{anchor}** well-stocked and "
            "featured prominently to bring repeat shoppers into the store."
        )

    msg = (
        "**Marketing Insights (from loaded data)**\n\n"
        f"**Items That Sell Most (Top by Units)**\n{top_lines}\n\n"
        f"**Slow-Moving Items (> 30 days cover)**\n{slow_lines}\n\n"
        f"**Falling Items**\n{falling_lines}\n\n"
        f"**Suggested Offers & Bundles — Ideas to Try (not guaranteed results)**\n"
        + "\n".join(ideas)
        + _footer_note(is_simulated, latest_date_str=latest_date, includes_forecast=True)
    )
    return AssistantReply(intent="marketing", markdown=msg, matched_products=[])


def answer_question(
    question: str,
    df: pd.DataFrame,
    is_simulated: bool,
) -> AssistantReply:
    """Answer a user question using keyword/product matching and existing app functions."""
    if df.empty:
        return AssistantReply(
            intent="empty",
            markdown="No sales data is currently loaded. Upload a valid CSV to ask questions.",
            matched_products=[],
        )

    q_clean = question.strip()
    if not q_clean:
        return AssistantReply(
            intent="help",
            markdown=_CAPABILITIES_TEXT + _footer_note(is_simulated),
            matched_products=[],
        )

    products = sorted(df["product"].unique().tolist())
    norm_q = _normalize(q_clean)
    intent = _detect_intent(norm_q)
    matched_products, unknown_terms = _match_products(q_clean, products)

    # For product-scoped intents, explicitly tell the user when a named product doesn't exist.
    product_scoped_intents = {"forecast", "reorder", "availability", "sales_report"}
    if intent in product_scoped_intents and not matched_products and unknown_terms:
        # Ignore harmless generic words when user asks "what about ..." without naming a product
        if intent == "sales_report" and all(t in {"store", "shop", "business", "company", "week", "period"} for t in unknown_terms):
            pass
        elif intent in {"forecast", "availability", "reorder"} and all(
            t in {"seven", "period", "soon", "now", "asap", "plan", "list", "check", "enough"}
            for t in unknown_terms
        ):
            pass
        else:
            return _unknown_product_reply(unknown_terms, products, is_simulated)

    if intent == "marketing":
        return _answer_marketing(df, is_simulated)
    if intent == "best_least":
        return _answer_best_least(df, is_simulated)
    if intent == "forecast":
        return _answer_forecast(df, matched_products, is_simulated)
    if intent == "reorder":
        return _answer_reorder(df, matched_products, is_simulated)
    if intent == "availability":
        return _answer_availability(df, matched_products, is_simulated)
    if intent == "sales_report":
        return _answer_sales_report(df, matched_products, is_simulated)
    if intent == "help":
        return AssistantReply(
            intent="help",
            markdown=_CAPABILITIES_TEXT + _footer_note(is_simulated),
            matched_products=[],
        )

    # Completely unknown question — explain clearly and show what can be asked.
    if unknown_terms and not matched_products:
        note = (
            "I don't recognize that question (no matching topic or product found in the loaded data)."
        )
    else:
        note = "I'm not sure what you'd like to check from that message."

    msg = f"{note}\n\n{_CAPABILITIES_TEXT}" + _footer_note(is_simulated)
    return AssistantReply(intent="unknown", markdown=msg, matched_products=[])
