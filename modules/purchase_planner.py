"""Smart Purchase Planner / Optimiser — cash-constrained restock plan.

Upgraded for the connected 4-table MSME Business Intelligence Data System:
- Uses actual `purchase_cost` values from Product Master or matching Supplier
  Purchase Records.
- NEVER derives supplier `purchase_cost` from `selling_price`.
- Clearly identifies products with missing procurement costs and excludes them
  from allocation until an actual purchase cost is entered.
- Uses integer paise internally so total spending NEVER exceeds available cash.
- Never mixes uploaded real sales data with simulated sample purchases.
- This is a recommended plan based on estimates, not the best possible plan.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from modules.forecasting import ForecastResult, forecast_next_7_days
from modules.inventory import InventoryResult, compute_inventory_health

PLANNER_BUFFER_DAYS = 7


@dataclass(frozen=True)
class PurchasePlanResult:
    """Full output of the Smart Purchase Planner allocation."""

    effective_budget: float
    base_budget: float
    recovered_cash_total: float
    recovered_cash_included: bool
    total_money_needed: float
    shortfall: float
    amount_spent: float
    cash_left: float
    buying_list_df: pd.DataFrame
    waiting_list_df: pd.DataFrame
    skipped_slow_df: pd.DataFrame
    missing_cost_products: list[str] = field(default_factory=list)
    full_plan_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    supplier_order_text: str = ""


def _to_paise(amount: float) -> int:
    return int(round(max(0.0, float(amount)) * 100))


def _from_paise(paise: int) -> float:
    return round(paise / 100.0, 2)


def _ceil_non_negative(value: float) -> int:
    if value <= 1e-9:
        return 0
    return int(math.ceil(value - 1e-9))


def get_default_purchase_prices(
    df: pd.DataFrame,
    is_sales_simulated: bool,
    products_df: pd.DataFrame | None = None,
    purchase_df: pd.DataFrame | None = None,
    is_purchase_simulated: bool | None = None,
) -> pd.DataFrame:
    """Return editable actual purchase costs with explicit source labels.

    Priority (NEVER derives purchase_cost from selling_price!):
    1. Latest `purchase_cost` from matching Supplier Purchase Records (`purchase_df`,
       only when `is_purchase_simulated == is_sales_simulated`).
    2. `purchase_cost` from Product & Inventory Master (`products_df`).
    3. Otherwise `NaN` with source `"Missing purchase cost (enter actual rate)"`.
    """
    if products_df is not None and not products_df.empty:
        prod_rows = products_df[["product_id", "product_name", "selling_price", "purchase_cost"]].copy()
    else:
        latest = df.groupby("product", as_index=False).last()
        prod_rows = pd.DataFrame(
            {
                "product_id": latest["product"].astype(str),
                "product_name": latest["product"].astype(str),
                "selling_price": latest["unit_price"].astype(float),
                "purchase_cost": np.nan,
            }
        )

    can_use_purchases = (
        purchase_df is not None
        and not purchase_df.empty
        and {"product_id", "purchase_cost"}.issubset(purchase_df.columns)
        and is_purchase_simulated is not None
        and (bool(is_sales_simulated) == bool(is_purchase_simulated))
    )
    latest_po_cost: dict[str, float] = {}
    if can_use_purchases and purchase_df is not None:
        valid_po = purchase_df.loc[purchase_df["purchase_cost"].notna() & (purchase_df["purchase_cost"] > 0)].copy()
        if "date" in valid_po.columns:
            valid_po = valid_po.sort_values("date")
        for r in valid_po.itertuples(index=False):
            latest_po_cost[str(r.product_id)] = round(float(r.purchase_cost), 2)

    rows: list[dict[str, object]] = []
    for rec in prod_rows.itertuples(index=False):
        pid = str(rec.product_id)
        pname = str(rec.product_name)
        sell_price = round(float(rec.selling_price), 2)
        master_cost = rec.purchase_cost

        if pid in latest_po_cost:
            buy_cost: float | None = latest_po_cost[pid]
            source = "Supplier Purchase Records (latest)"
        elif pd.notna(master_cost) and float(master_cost) > 0:
            buy_cost = round(float(master_cost), 2)
            source = "Product Master (actual cost)"
        else:
            buy_cost = np.nan
            source = "Missing purchase cost — enter actual rate"

        rows.append(
            {
                "product": pname,
                "selling_price": sell_price,
                "purchase_price": buy_cost,
                "source": source,
            }
        )
    return pd.DataFrame(rows).sort_values("product").reset_index(drop=True)


def compute_stuck_cash_recovery(
    inv_df: pd.DataFrame,
    price_map: dict[str, float | None],
    sell_price_map: dict[str, float],
    expected_units_map: dict[str, int],
    discount_pct_map: dict[str, float],
) -> tuple[pd.DataFrame, float, float | None]:
    """Compute recovered cash and profit/loss for slow-moving items.

    Profit/loss is `None` (NaN per row) whenever actual purchase_cost is missing
    — never substituted with selling price.
    """
    slow_df = inv_df.loc[inv_df["slow_moving"]].copy()
    if slow_df.empty:
        return (
            pd.DataFrame(
                columns=[
                    "product",
                    "current_stock",
                    "selling_price",
                    "purchase_price",
                    "units_to_sell",
                    "discount_pct",
                    "effective_sell_price",
                    "recovered_cash",
                    "est_cost",
                    "profit_or_loss",
                ]
            ),
            0.0,
            0.0,
        )

    rows: list[dict[str, object]] = []
    total_recovered_paise = 0
    total_pnl_paise = 0
    has_missing_cost_for_sold = False

    for rec in slow_df.itertuples(index=False):
        product = str(rec.product)
        stock = max(0, int(rec.current_stock))
        sell_price = max(0.0, float(sell_price_map.get(product, 0.0)))
        raw_buy = price_map.get(product)
        buy_valid = raw_buy is not None and pd.notna(raw_buy) and float(raw_buy) > 0
        buy_price = float(raw_buy) if buy_valid else np.nan

        req_units = int(expected_units_map.get(product, 0))
        units_sold = min(max(0, req_units), stock)
        discount = min(max(0.0, float(discount_pct_map.get(product, 0.0))), 100.0)

        eff_sell_price = sell_price * (1.0 - discount / 100.0)
        recovered_paise = _to_paise(units_sold * eff_sell_price)
        total_recovered_paise += recovered_paise

        if buy_valid:
            cost_paise = _to_paise(units_sold * float(buy_price))
            pnl_paise = recovered_paise - cost_paise
            total_pnl_paise += pnl_paise
            est_cost_val: float = _from_paise(cost_paise)
            pnl_val: float = _from_paise(pnl_paise)
        else:
            if units_sold > 0:
                has_missing_cost_for_sold = True
            est_cost_val = np.nan
            pnl_val = np.nan

        rows.append(
            {
                "product": product,
                "current_stock": stock,
                "selling_price": round(sell_price, 2),
                "purchase_price": round(float(buy_price), 2) if buy_valid else np.nan,
                "units_to_sell": units_sold,
                "discount_pct": round(discount, 1),
                "effective_sell_price": round(eff_sell_price, 2),
                "recovered_cash": _from_paise(recovered_paise),
                "est_cost": est_cost_val,
                "profit_or_loss": pnl_val,
            }
        )

    total_pnl: float | None = None if has_missing_cost_for_sold else _from_paise(total_pnl_paise)
    return pd.DataFrame(rows), _from_paise(total_recovered_paise), total_pnl


def build_purchase_plan(
    df: pd.DataFrame,
    cash_budget: float,
    purchase_price_map: dict[str, float | None],
    recovered_cash: float = 0.0,
    include_recovered_cash: bool = False,
    forecast_result: ForecastResult | None = None,
    inventory_result: InventoryResult | None = None,
    buffer_days: int = PLANNER_BUFFER_DAYS,
    is_simulated: bool = True,
    products_df: pd.DataFrame | None = None,
) -> PurchasePlanResult:
    """Allocate limited cash using actual `purchase_cost` only (never substitutes selling price)."""
    base_budget_paise = _to_paise(cash_budget)
    recovered_paise = _to_paise(recovered_cash) if include_recovered_cash else 0
    effective_budget_paise = base_budget_paise + recovered_paise

    fc = forecast_result if forecast_result is not None else forecast_next_7_days(df)
    inv = inventory_result if inventory_result is not None else compute_inventory_health(
        df, fc, products_df=products_df
    )

    items: dict[str, dict[str, object]] = {}
    missing_cost_products: list[str] = []

    for rec in inv.inventory_df.itertuples(index=False):
        product = str(rec.product)
        stock = max(0, int(rec.current_stock))
        daily_demand = max(0.0, float(rec.daily_demand))
        lead_time = max(0, int(rec.lead_time_days))
        cover_val = float(rec.days_of_cover)
        cover_disp = str(rec.days_of_cover_display)
        is_slow = bool(rec.slow_moving)
        is_urgent = bool(rec.stockout_risk)

        raw_price = purchase_price_map.get(product)
        cost_missing = raw_price is None or pd.isna(raw_price) or float(raw_price) <= 0

        if is_slow:
            lt_need = 0
            total_need = 0
        else:
            lt_need = _ceil_non_negative(daily_demand * lead_time - stock)
            total_need = _ceil_non_negative(daily_demand * (lead_time + buffer_days) - stock)
            lt_need = min(lt_need, total_need)

        if cost_missing and not is_slow and total_need > 0:
            missing_cost_products.append(product)
        elif cost_missing and not is_slow and total_need == 0:
            missing_cost_products.append(product)

        price_paise = _to_paise(float(raw_price)) if not cost_missing else 0

        items[product] = {
            "product": product,
            "current_stock": stock,
            "daily_demand": round(daily_demand, 2),
            "lead_time_days": lead_time,
            "days_of_cover": cover_val,
            "days_of_cover_display": cover_disp,
            "slow_moving": is_slow,
            "stockout_risk": is_urgent,
            "cost_missing": cost_missing,
            "price_paise": price_paise,
            "purchase_price": _from_paise(price_paise) if not cost_missing else np.nan,
            "lt_need": lt_need,
            "units_needed": total_need,
            "buy_p1": 0,
            "buy_p2": 0,
        }

    remaining_paise = effective_budget_paise

    # Pass 1: Urgent items (cover <= lead time) WITH actual purchase_cost, lowest cover first.
    urgent_products = sorted(
        [
            p for p, d in items.items()
            if (not d["slow_moving"]) and (not d["cost_missing"]) and d["stockout_risk"] and int(d["lt_need"]) > 0
        ],
        key=lambda p: (float(items[p]["days_of_cover"]), p),
    )
    for p in urgent_products:
        d = items[p]
        price_p = int(d["price_paise"])
        affordable = remaining_paise // price_p
        qty = min(int(d["lt_need"]), max(0, affordable))
        if qty > 0:
            d["buy_p1"] = qty
            remaining_paise -= qty * price_p

    # Pass 2: Remaining needs WITH actual purchase_cost, lowest cover first.
    rest_products = sorted(
        [
            p for p, d in items.items()
            if (not d["slow_moving"]) and (not d["cost_missing"]) and (int(d["units_needed"]) - int(d["buy_p1"])) > 0
        ],
        key=lambda p: (float(items[p]["days_of_cover"]), p),
    )
    for p in rest_products:
        d = items[p]
        need_left = int(d["units_needed"]) - int(d["buy_p1"])
        price_p = int(d["price_paise"])
        affordable = remaining_paise // price_p
        qty = min(need_left, max(0, affordable))
        if qty > 0:
            d["buy_p2"] = qty
            remaining_paise -= qty * price_p

    total_needed_paise = 0
    total_spent_paise = 0
    all_rows: list[dict[str, object]] = []

    for p, d in items.items():
        cost_missing = bool(d["cost_missing"])
        price_p = int(d["price_paise"])
        price_inr = np.nan if cost_missing else _from_paise(price_p)
        units_needed = int(d["units_needed"])
        lt_need = int(d["lt_need"])
        buy_p1 = int(d["buy_p1"])
        buy_p2 = int(d["buy_p2"])
        buy_total = buy_p1 + buy_p2
        waiting = units_needed - buy_total
        cover_disp = str(d["days_of_cover_display"])
        lt = int(d["lead_time_days"])
        is_slow = bool(d["slow_moving"])
        is_urgent = bool(d["stockout_risk"])

        line_need_paise = 0 if cost_missing else units_needed * price_p
        line_spend_paise = 0 if cost_missing else buy_total * price_p
        line_wait_paise = 0 if cost_missing else waiting * price_p

        total_needed_paise += line_need_paise
        total_spent_paise += line_spend_paise

        if is_slow:
            priority = "Skipped (Slow-Moving)"
            reason = f"Slow-moving ({cover_disp} cover > 30 d) — skipped to avoid tying up cash."
        elif cost_missing and units_needed > 0:
            priority = "Missing Cost"
            reason = "Missing purchase_cost — enter actual supplier rate (never derived from selling price)."
        elif cost_missing and units_needed == 0:
            priority = "No Need (Missing Cost)"
            reason = f"Stock covers LT + {buffer_days} d ({cover_disp}); purchase_cost is missing."
        elif units_needed == 0:
            priority = "No Need"
            reason = f"Current stock covers lead time + {buffer_days} d ({cover_disp})."
        elif is_urgent and waiting == 0:
            priority = "1 · Urgent"
            reason = f"Cover {cover_disp} ≤ {lt} d LT — fully funded up to LT + {buffer_days} d."
        elif is_urgent and buy_total > 0:
            priority = "1 · Urgent (Partial)"
            if buy_p1 < lt_need:
                reason = (
                    f"Cover {cover_disp} ≤ {lt} d LT — bought max affordable toward LT gap; "
                    f"{waiting:,} unit(s) wait."
                )
            else:
                reason = (
                    f"Cover {cover_disp} ≤ {lt} d LT — covered LT gap first; "
                    f"{waiting:,} buffer unit(s) wait."
                )
        elif is_urgent and buy_total == 0:
            priority = "1 · Urgent (Unfunded)"
            reason = f"Cover {cover_disp} ≤ {lt} d LT — budget below 1 unit (₹{price_inr:,.2f})."
        elif waiting == 0:
            priority = "2 · Next"
            reason = f"Below LT + {buffer_days} d target ({cover_disp} cover) — funded after urgent items."
        elif buy_total > 0:
            priority = "2 · Next (Partial)"
            reason = (
                f"Funded {buy_total:,} of {units_needed:,} needed with remaining cash; "
                f"{waiting:,} unit(s) wait."
            )
        else:
            priority = "3 · Waiting"
            reason = (
                f"Waits — cash used on lower-cover items "
                f"(needs ₹{_from_paise(line_wait_paise):,.2f})."
            )

        all_rows.append(
            {
                "product": p,
                "priority": priority,
                "stockout_risk": is_urgent,
                "slow_moving": is_slow,
                "cost_missing": cost_missing,
                "current_stock": int(d["current_stock"]),
                "daily_demand": float(d["daily_demand"]),
                "lead_time_days": lt,
                "days_of_cover": float(d["days_of_cover"]),
                "days_of_cover_display": cover_disp,
                "units_needed": units_needed,
                "buy_lt_pass": buy_p1,
                "buy_buffer_pass": buy_p2,
                "buy_qty": buy_total,
                "waiting_qty": waiting,
                "purchase_price": price_inr,
                "spend": np.nan if cost_missing else _from_paise(line_spend_paise),
                "waiting_cost": np.nan if cost_missing else _from_paise(line_wait_paise),
                "reason": reason,
            }
        )

    assert total_spent_paise <= effective_budget_paise, (
        f"Budget invariant violated: spent {total_spent_paise} > budget {effective_budget_paise}"
    )

    cash_left_paise = effective_budget_paise - total_spent_paise
    shortfall_paise = max(0, total_needed_paise - effective_budget_paise)

    full_df = pd.DataFrame(all_rows)
    if not full_df.empty:
        full_df = full_df.sort_values(
            ["slow_moving", "cost_missing", "stockout_risk", "days_of_cover", "product"],
            ascending=[True, True, False, True, True],
        ).reset_index(drop=True)

    buying_df = full_df.loc[full_df["buy_qty"] > 0].copy().reset_index(drop=True)
    waiting_df = full_df.loc[full_df["waiting_qty"] > 0].copy().reset_index(drop=True)
    skipped_slow_df = full_df.loc[full_df["slow_moving"]].copy().reset_index(drop=True)

    latest_date = df["date"].max().strftime("%Y-%m-%d") if not df.empty else "N/A"
    sim_tag = " [SIMULATED DEMONSTRATION DATA]" if is_simulated else ""
    order_lines = [
        f"SmartStock AI — Draft Supplier Order{sim_tag}",
        f"Based on stock as of: {latest_date} (ESTIMATED PLAN — confirm supplier prices before ordering)",
        "-" * 68,
    ]
    if buying_df.empty:
        order_lines.append("No items can be ordered with the current budget and known purchase costs.")
    else:
        for idx, r in enumerate(buying_df.itertuples(index=False), start=1):
            order_lines.append(
                f"{idx}. {r.product} — Qty: {int(r.buy_qty):,} | "
                f"Purchase Cost: ₹{float(r.purchase_price):,.2f} | "
                f"Line Total: ₹{float(r.spend):,.2f}"
            )
    order_lines.extend(
        [
            "-" * 68,
            f"Total Units to Order : {int(buying_df['buy_qty'].sum()) if not buying_df.empty else 0:,}",
            f"Order Total          : ₹{_from_paise(total_spent_paise):,.2f}",
            f"Cash Left in Budget  : ₹{_from_paise(cash_left_paise):,.2f}",
        ]
    )
    if missing_cost_products:
        order_lines.append(
            f"Excluded (missing purchase_cost): {', '.join(sorted(missing_cost_products))}"
        )
    if shortfall_paise > 0:
        order_lines.append(
            f"Remaining Shortfall  : ₹{_from_paise(shortfall_paise):,.2f} "
            "(for items with known purchase costs)"
        )

    return PurchasePlanResult(
        effective_budget=_from_paise(effective_budget_paise),
        base_budget=_from_paise(base_budget_paise),
        recovered_cash_total=_from_paise(recovered_paise),
        recovered_cash_included=bool(include_recovered_cash),
        total_money_needed=_from_paise(total_needed_paise),
        shortfall=_from_paise(shortfall_paise),
        amount_spent=_from_paise(total_spent_paise),
        cash_left=_from_paise(cash_left_paise),
        buying_list_df=buying_df,
        waiting_list_df=waiting_df,
        skipped_slow_df=skipped_slow_df,
        missing_cost_products=sorted(missing_cost_products),
        full_plan_df=full_df,
        supplier_order_text="\n".join(order_lines),
    )
