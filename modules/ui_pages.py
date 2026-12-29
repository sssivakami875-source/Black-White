"""UI pages for the upgraded MSME BI Data System:
- Data Management (4-table CSV upload, legacy migration, templates, manual multi-product billing)
- Customer & Basket BI (RFM, repeat rate, churn risk, retention, market basket analysis)
- Supplier Analytics (purchase spend, fill rate, status breakdown, order history)
"""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path
from typing import Callable

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.bi_analytics import (
    compute_customer_intelligence,
    compute_market_basket,
    compute_supplier_analytics,
)
from modules.data_model import (
    ANONYMOUS_CUSTOMER_ID,
    CUSTOMER_COLUMNS,
    PRODUCT_COLUMNS,
    PURCHASE_COLUMNS,
    TXN_COLUMNS,
    VALID_PURCHASE_STATUSES,
    DataBundle,
    ValidationReport,
    get_template_csv_bytes,
    make_msme_bundle,
    migrate_legacy_csv_to_bundle,
    validate_customers_csv,
    validate_products_csv,
    validate_purchases_csv,
    validate_transactions_csv,
)
from modules.analytics import DataValidationError

BRAND_PRIMARY = "#0F766E"
BRAND_SECONDARY = "#0EA5E9"


def _fmt_inr(val: float) -> str:
    return f"₹{val:,.2f}"


def _render_badge(is_simulated: bool, label: str) -> None:
    css = "badge-simulated" if is_simulated else "badge-uploaded"
    text = f"SIMULATED DEMONSTRATION DATA — {label}" if is_simulated else f"UPLOADED BUSINESS DATA — {label}"
    st.markdown(f'<span class="smartstock-badge {css}">{html.escape(text)}</span>', unsafe_allow_html=True)


def _render_validation_report(rep: ValidationReport) -> None:
    """Display full validation metrics without silently hiding rejected rows."""
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Rows", rep.total_rows)
    c2.metric("Accepted", rep.accepted_rows)
    c3.metric("Rejected", rep.rejected_rows)
    c4.metric("Duplicates", rep.duplicate_rows)
    c5.metric("Missing Cells", rep.missing_values_count)

    for w in rep.warnings:
        st.warning(w)
    if rep.errors:
        st.error(f"**{rep.dataset_name}:** {len(rep.errors)} validation issue(s) found.")
        with st.expander(f"View validation errors ({len(rep.errors)})", expanded=True):
            for err in rep.errors[:25]:
                st.markdown(f"- {err}")
            if len(rep.errors) > 25:
                st.caption(f"...and {len(rep.errors) - 25} more error(s).")
    if not rep.rejected_df.empty:
        with st.expander(f"Preview rejected rows ({len(rep.rejected_df)})"):
            st.dataframe(rep.rejected_df, width="stretch", hide_index=True)
    if not rep.accepted_df.empty:
        with st.expander(f"Preview accepted rows ({min(20, len(rep.accepted_df))} of {len(rep.accepted_df)})"):
            prev = rep.accepted_df.head(20).copy()
            for col in prev.columns:
                if pd.api.types.is_datetime64_any_dtype(prev[col]):
                    prev[col] = prev[col].dt.strftime("%Y-%m-%d")
            st.dataframe(prev, width="stretch", hide_index=True)


def render_data_management_page(
    bundle: DataBundle,
    data_dir: Path,
    apply_bundle_cb: Callable[[DataBundle], None],
    reset_sample_cb: Callable[[], None],
) -> None:
    """Render the Data Management page for uploads, templates, validation, and manual entry."""
    st.title("Data Management")
    _render_badge(bundle.is_simulated, "4-Table MSME Model" if bundle.mode == "msme_4table" else "Legacy 6-Col CSV")
    st.info(
        "**Note on POS integration:** SmartStock AI does **not** connect automatically to POS systems. "
        "Export CSV files from your billing software and upload them below, or enter records manually."
    )

    tab_upload, tab_templates, tab_manual, tab_status = st.tabs(
        ["Upload CSVs", "Templates & Sample Data", "Manual Entry & Billing", "Active Datasets"]
    )

    # --- TAB 1: UPLOAD CSVs ---
    with tab_upload:
        upload_mode = st.radio(
            "Choose upload format",
            options=["4-Table Connected MSME Datasets", "Legacy 6-Column Sales CSV"],
            horizontal=True,
        )
        if upload_mode == "4-Table Connected MSME Datasets":
            st.caption(
                "Upload your real business CSVs separately. **Simulated sample data is never mixed "
                "with real uploaded records.** Preview and validation reports appear before importing."
            )
            u1, u2 = st.columns(2)
            with u1:
                prod_file = st.file_uploader("1. Product & Inventory Master CSV", type=["csv"], key="dm_up_prod")
                cust_file = st.file_uploader("2. Customer Master CSV (optional)", type=["csv"], key="dm_up_cust")
            with u2:
                tx_file = st.file_uploader("3. Sales Transactions CSV", type=["csv"], key="dm_up_tx")
                pur_file = st.file_uploader("4. Supplier Purchases CSV (optional)", type=["csv"], key="dm_up_pur")

            prod_rep = validate_products_csv(prod_file) if prod_file else None
            cust_rep = validate_customers_csv(cust_file) if cust_file else None

            prod_ref = prod_rep.accepted_df if (prod_rep and not prod_rep.accepted_df.empty) else None
            cust_ref = cust_rep.accepted_df if (cust_rep and not cust_rep.accepted_df.empty) else None

            tx_rep = validate_transactions_csv(tx_file, products_df=prod_ref, customers_df=cust_ref) if tx_file else None
            pur_rep = validate_purchases_csv(pur_file, products_df=prod_ref) if pur_file else None

            for rep in [prod_rep, cust_rep, tx_rep, pur_rep]:
                if rep is not None:
                    st.markdown(f"#### Validation Report — {rep.dataset_name}")
                    _render_validation_report(rep)

            can_import = (
                prod_rep is not None and not prod_rep.accepted_df.empty
                and tx_rep is not None and not tx_rep.accepted_df.empty
            )
            has_any_rejection = any(
                rep is not None and rep.rejected_rows > 0
                for rep in [prod_rep, cust_rep, tx_rep, pur_rep]
            )
            if has_any_rejection:
                st.warning(
                    "One or more uploaded files contain rejected rows. Review the validation report above. "
                    "Rejected rows are **never silently discarded**."
                )
            allow_partial = False
            if can_import and has_any_rejection:
                allow_partial = st.checkbox(
                    "Import ONLY the accepted valid rows (I have reviewed the rejected rows above)",
                    value=False,
                    key="dm_allow_partial",
                )

            if can_import:
                ready = (not has_any_rejection) or allow_partial
                if st.button("Apply Validated 4-Table Dataset", type="primary", disabled=not ready, key="dm_apply_4"):
                    acc_cust = cust_rep.accepted_df if (cust_rep and not cust_rep.accepted_df.empty) else pd.DataFrame(columns=CUSTOMER_COLUMNS)
                    acc_pur = pur_rep.accepted_df if (pur_rep and not pur_rep.accepted_df.empty) else pd.DataFrame(columns=PURCHASE_COLUMNS)
                    all_warns = []
                    src_labels = {
                        "products": prod_file.name,
                        "transactions": tx_file.name,
                    }
                    if cust_file:
                        src_labels["customers"] = cust_file.name
                    if pur_file:
                        src_labels["purchases"] = pur_file.name
                    for rep in [prod_rep, cust_rep, tx_rep, pur_rep]:
                        if rep is not None:
                            all_warns.extend(rep.warnings)
                    new_bundle = make_msme_bundle(
                        transactions_df=tx_rep.accepted_df,
                        customers_df=acc_cust,
                        products_df=prod_rep.accepted_df,
                        purchases_df=acc_pur,
                        is_simulated=False,
                        source_labels=src_labels,
                        warnings=all_warns,
                    )
                    apply_bundle_cb(new_bundle)
                    st.success("Loaded validated 4-table business dataset! All pages now use your uploaded data.")
                    st.rerun()
            elif prod_file or tx_file or cust_file or pur_file:
                st.info("Upload at least valid **Products** and **Sales Transactions** CSVs to import a 4-table dataset.")

        else:
            st.caption(
                "Backward compatibility for the legacy 6-column format: "
                "`date, product, quantity, unit_price, stock, lead_time_days`. "
                "Customer, Basket, and Supplier analytics stay disabled because legacy CSVs do not contain those IDs."
            )
            leg_file = st.file_uploader("Upload Legacy 6-Column CSV", type=["csv"], key="dm_up_legacy")
            if leg_file is not None:
                try:
                    leg_bundle, leg_warns = migrate_legacy_csv_to_bundle(
                        leg_file, source_label=leg_file.name, is_simulated=False
                    )
                    for w in leg_warns:
                        st.warning(w)
                    st.metric("Accepted Rows", len(leg_bundle.transactions_df))
                    st.dataframe(leg_bundle.legacy_adapter_df.head(15), width="stretch", hide_index=True)
                    if st.button("Apply Legacy 6-Column Dataset", type="primary", key="dm_apply_legacy"):
                        apply_bundle_cb(leg_bundle)
                        st.success(f"Loaded legacy dataset **{leg_file.name}**.")
                        st.rerun()
                except DataValidationError as exc:
                    for err in exc.errors:
                        st.error(err)

        st.divider()
        if st.button("Reset to Simulated Demonstration Data (4 Tables)", key="dm_reset_sim"):
            reset_sample_cb()
            st.success("Reset to simulated 4-table demonstration dataset.")
            st.rerun()

    # --- TAB 2: TEMPLATES & SAMPLE DATA ---
    with tab_templates:
        st.markdown("#### Ready-Made Blank CSV Templates")
        st.caption("Download header-only CSV files to fill from Excel or your billing software.")
        t_cols = st.columns(4)
        tpl_specs = [
            ("transactions", "Sales Transactions", "template_sales_transactions.csv"),
            ("customers", "Customer Master", "template_customers.csv"),
            ("products", "Product & Inventory", "template_products.csv"),
            ("purchases", "Supplier Purchases", "template_purchases.csv"),
        ]
        for col, (kind, label, fname) in zip(t_cols, tpl_specs):
            with col:
                st.download_button(
                    f"Template: {label}",
                    data=get_template_csv_bytes(kind),
                    file_name=fname,
                    mime="text/csv",
                    width="stretch",
                )

        st.divider()
        st.markdown("#### Simulated Demonstration Sample CSVs")
        st.warning("All downloadable sample files below contain **SIMULATED DEMONSTRATION DATA** only.")
        s_cols = st.columns(4)
        sample_specs = [
            ("sample_sales_transactions.csv", "Sample Transactions"),
            ("sample_customers.csv", "Sample Customers"),
            ("sample_products.csv", "Sample Products"),
            ("sample_purchases.csv", "Sample Purchases"),
        ]
        for col, (fname, label) in zip(s_cols, sample_specs):
            fpath = data_dir / fname
            with col:
                if fpath.exists():
                    st.download_button(
                        label,
                        data=fpath.read_bytes(),
                        file_name=fname,
                        mime="text/csv",
                        width="stretch",
                    )

    # --- TAB 3: MANUAL ENTRY & MULTI-PRODUCT BILLING ---
    with tab_manual:
        if bundle.mode != "msme_4table":
            st.warning(
                "Manual 4-table entry requires an active 4-table dataset (not legacy 6-col mode). "
                "Upload a 4-table dataset or reset to the simulated sample dataset first."
            )
        else:
            st.markdown("#### Create a Bill (Multi-Product Transaction)")
            st.caption("Add multiple products to **one bill** saved under the same `transaction_id`.")

            prod_options = bundle.products_df["product_id"].astype(str).tolist()
            prod_name_map = dict(zip(bundle.products_df["product_id"].astype(str), bundle.products_df["product_name"].astype(str)))
            prod_price_map = dict(zip(bundle.products_df["product_id"].astype(str), bundle.products_df["selling_price"].astype(float)))
            cust_options = [ANONYMOUS_CUSTOMER_ID] + sorted(bundle.customers_df["customer_id"].astype(str).tolist())

            if "dm_bill_items" not in st.session_state:
                st.session_state["dm_bill_items"] = []

            next_tid = f"TXN-M-{len(bundle.transactions_df['transaction_id'].unique()) + 1:04d}"
            bh1, bh2, bh3, bh4 = st.columns(4)
            with bh1:
                bill_tid = st.text_input("Transaction ID", value=next_tid, key="dm_bill_tid")
            with bh2:
                bill_date = st.date_input("Bill Date", value=date.today(), key="dm_bill_date")
            with bh3:
                bill_cust = st.selectbox("Customer", options=cust_options, index=0, key="dm_bill_cust")
            with bh4:
                bill_channel = st.selectbox("Channel", options=["In-Store", "Online"], key="dm_bill_channel")

            bill_pay = st.selectbox("Payment Method", options=["UPI", "Cash", "Card"], key="dm_bill_pay")

            # Add one product line to draft bill
            with st.form("dm_add_bill_line", clear_on_submit=False):
                l1, l2, l3, l4 = st.columns([2, 1, 1, 1])
                with l1:
                    sel_pid = st.selectbox(
                        "Product",
                        options=prod_options,
                        format_func=lambda pid: f"{pid} — {prod_name_map.get(pid, pid)}",
                    )
                with l2:
                    line_qty = st.number_input("Qty", min_value=1, value=1, step=1)
                with l3:
                    line_price = st.number_input(
                        "Unit Price (₹)",
                        min_value=0.01,
                        value=float(prod_price_map.get(sel_pid, 10.0)),
                        step=1.0,
                    )
                with l4:
                    line_disc = st.number_input("Line Discount (₹)", min_value=0.0, value=0.0, step=1.0)
                add_line = st.form_submit_button("Add Product to Bill")
                if add_line:
                    gross = round(line_qty * line_price, 2)
                    if line_disc > gross:
                        st.error(f"Discount ({_fmt_inr(line_disc)}) cannot exceed line gross ({_fmt_inr(gross)}).")
                    else:
                        st.session_state["dm_bill_items"].append(
                            {
                                "product_id": sel_pid,
                                "product_name": prod_name_map.get(sel_pid, sel_pid),
                                "quantity": int(line_qty),
                                "unit_price": round(float(line_price), 2),
                                "discount": round(float(line_disc), 2),
                                "gross_amount": gross,
                                "net_amount": round(gross - line_disc, 2),
                            }
                        )

            draft = st.session_state["dm_bill_items"]
            if draft:
                draft_df = pd.DataFrame(draft)
                st.dataframe(draft_df, width="stretch", hide_index=True)
                bill_total = float(draft_df["net_amount"].sum())
                st.markdown(f"**Final Bill Total (after discounts): {_fmt_inr(bill_total)}**")
                bc1, bc2 = st.columns(2)
                with bc1:
                    if st.button("Save Bill to Sales Transactions", type="primary", key="dm_save_bill"):
                        tid_clean = bill_tid.strip()
                        if not tid_clean:
                            st.error("Transaction ID cannot be blank.")
                        elif tid_clean in set(bundle.transactions_df["transaction_id"].astype(str)):
                            st.error(f"Transaction ID `{tid_clean}` already exists. Use a unique ID.")
                        else:
                            # Combine duplicate product lines inside same bill? Reject clearly instead!
                            pids_in_bill = [x["product_id"] for x in draft]
                            if len(pids_in_bill) != len(set(pids_in_bill)):
                                st.error("Duplicate product lines found in the same bill. Clear and re-add combined quantities.")
                            else:
                                new_rows = pd.DataFrame(
                                    [
                                        {
                                            "transaction_id": tid_clean,
                                            "date": pd.Timestamp(bill_date),
                                            "customer_id": bill_cust,
                                            "product_id": item["product_id"],
                                            "quantity": item["quantity"],
                                            "unit_price": item["unit_price"],
                                            "discount": item["discount"],
                                            "gross_amount": item["gross_amount"],
                                            "net_amount": item["net_amount"],
                                            "payment_method": bill_pay,
                                            "sales_channel": bill_channel,
                                        }
                                        for item in draft
                                    ]
                                )
                                updated_tx = pd.concat([bundle.transactions_df, new_rows], ignore_index=True)
                                new_bundle = make_msme_bundle(
                                    transactions_df=updated_tx,
                                    customers_df=bundle.customers_df,
                                    products_df=bundle.products_df,
                                    purchases_df=bundle.purchases_df,
                                    is_simulated=bundle.is_simulated,
                                    source_labels=bundle.source_labels,
                                    warnings=bundle.warnings,
                                )
                                apply_bundle_cb(new_bundle)
                                st.session_state["dm_bill_items"] = []
                                st.success(f"Saved bill **{tid_clean}** ({len(new_rows)} item(s), {_fmt_inr(bill_total)}).")
                                st.rerun()
                with bc2:
                    if st.button("Clear Draft Bill", key="dm_clear_bill"):
                        st.session_state["dm_bill_items"] = []
                        st.rerun()

            st.divider()
            col_c, col_p, col_po = st.columns(3)

            # Manual Customer Registration (Anonymous ID only!)
            with col_c:
                st.markdown("#### Register Customer")
                with st.form("dm_add_cust", clear_on_submit=True):
                    cid = st.text_input("Anonymous Customer ID", placeholder="CUST-041")
                    c_reg = st.date_input("Registration Date", value=date.today())
                    c_type = st.selectbox("Type", ["Regular", "Occasional", "Wholesale", "New"])
                    c_loc = st.text_input("Broad Location (optional)", value="North Zone")
                    c_ch = st.selectbox("Preferred Channel", ["In-Store", "Online"])
                    if st.form_submit_button("Save Customer"):
                        cid_s = cid.strip()
                        if not cid_s or cid_s.upper() == ANONYMOUS_CUSTOMER_ID:
                            st.error("Enter a valid non-reserved customer ID.")
                        elif cid_s in set(bundle.customers_df["customer_id"].astype(str)):
                            st.error(f"Customer ID `{cid_s}` already exists.")
                        else:
                            new_c = pd.DataFrame(
                                [{
                                    "customer_id": cid_s,
                                    "registration_date": pd.Timestamp(c_reg),
                                    "customer_type": c_type,
                                    "broad_location": c_loc.strip() or "Unspecified",
                                    "preferred_channel": c_ch,
                                }]
                            )
                            new_bundle = make_msme_bundle(
                                transactions_df=bundle.transactions_df,
                                customers_df=pd.concat([bundle.customers_df, new_c], ignore_index=True),
                                products_df=bundle.products_df,
                                purchases_df=bundle.purchases_df,
                                is_simulated=bundle.is_simulated,
                                source_labels=bundle.source_labels,
                                warnings=bundle.warnings,
                            )
                            apply_bundle_cb(new_bundle)
                            st.success(f"Registered customer `{cid_s}`.")
                            st.rerun()

            # Manual Product & Inventory Entry
            with col_p:
                st.markdown("#### Add Product / Stock")
                with st.form("dm_add_prod", clear_on_submit=True):
                    pid = st.text_input("Product ID", placeholder="P013")
                    pname = st.text_input("Product Name", placeholder="Toor Dal (1kg)")
                    pcat = st.text_input("Category", value="Staples")
                    pstock = st.number_input("Current Stock", min_value=0, value=20, step=1)
                    pmin = st.number_input("Minimum Stock", min_value=0, value=10, step=1)
                    psell = st.number_input("Selling Price (₹)", min_value=0.01, value=150.0, step=1.0)
                    pbuy = st.number_input("Purchase Cost (₹, 0 = leave missing)", min_value=0.0, value=120.0, step=1.0)
                    plt = st.number_input("Lead Time (days)", min_value=0, value=3, step=1)
                    psup = st.text_input("Supplier ID", value="SUP-001")
                    if st.form_submit_button("Save Product"):
                        pid_s, pname_s, psup_s = pid.strip(), pname.strip(), psup.strip()
                        if not pid_s or not pname_s or not psup_s:
                            st.error("Product ID, name, and supplier ID are required.")
                        elif pid_s in set(bundle.products_df["product_id"].astype(str)):
                            st.error(f"Product ID `{pid_s}` already exists.")
                        else:
                            new_p = pd.DataFrame(
                                [{
                                    "product_id": pid_s,
                                    "product_name": pname_s,
                                    "category": pcat.strip() or "Uncategorized",
                                    "current_stock": int(pstock),
                                    "minimum_stock": int(pmin),
                                    "selling_price": round(float(psell), 2),
                                    "purchase_cost": float("nan") if pbuy <= 0 else round(float(pbuy), 2),
                                    "lead_time_days": int(plt),
                                    "supplier_id": psup_s,
                                    "reorder_multiple": 1,
                                    "last_updated": pd.Timestamp(date.today()),
                                }]
                            )
                            new_bundle = make_msme_bundle(
                                transactions_df=bundle.transactions_df,
                                customers_df=bundle.customers_df,
                                products_df=pd.concat([bundle.products_df, new_p], ignore_index=True),
                                purchases_df=bundle.purchases_df,
                                is_simulated=bundle.is_simulated,
                                source_labels=bundle.source_labels,
                                warnings=bundle.warnings,
                            )
                            apply_bundle_cb(new_bundle)
                            st.success(f"Added product `{pid_s}` ({pname_s}).")
                            st.rerun()

            # Manual Supplier Purchase Entry
            with col_po:
                st.markdown("#### Log Supplier Purchase")
                with st.form("dm_add_po", clear_on_submit=True):
                    po_id = st.text_input("Purchase ID", placeholder="PO-0050")
                    po_date = st.date_input("Order Date", value=date.today())
                    po_pid = st.selectbox("Product", options=prod_options)
                    po_sup = st.text_input("Supplier ID", value="SUP-001")
                    po_ord = st.number_input("Ordered Qty", min_value=1, value=20, step=1)
                    po_rec = st.number_input("Received Qty", min_value=0, value=20, step=1)
                    po_cost = st.number_input("Purchase Cost / unit (₹)", min_value=0.0, value=100.0, step=1.0)
                    po_exp = st.date_input("Expected Delivery", value=date.today())
                    po_status = st.selectbox("Status", options=sorted(VALID_PURCHASE_STATUSES))
                    if st.form_submit_button("Save Purchase Order"):
                        po_s = po_id.strip()
                        if not po_s or not po_sup.strip():
                            st.error("Purchase ID and Supplier ID are required.")
                        elif po_s in set(bundle.purchases_df["purchase_id"].astype(str)):
                            st.error(f"Purchase ID `{po_s}` already exists.")
                        else:
                            new_po = pd.DataFrame(
                                [{
                                    "purchase_id": po_s,
                                    "date": pd.Timestamp(po_date),
                                    "supplier_id": po_sup.strip(),
                                    "product_id": po_pid,
                                    "ordered_quantity": int(po_ord),
                                    "received_quantity": int(po_rec),
                                    "purchase_cost": float("nan") if po_cost <= 0 else round(float(po_cost), 2),
                                    "expected_delivery_date": pd.Timestamp(po_exp),
                                    "purchase_status": po_status,
                                }]
                            )
                            new_bundle = make_msme_bundle(
                                transactions_df=bundle.transactions_df,
                                customers_df=bundle.customers_df,
                                products_df=bundle.products_df,
                                purchases_df=pd.concat([bundle.purchases_df, new_po], ignore_index=True),
                                is_simulated=bundle.is_simulated,
                                source_labels=bundle.source_labels,
                                warnings=bundle.warnings,
                            )
                            apply_bundle_cb(new_bundle)
                            st.success(f"Saved purchase order `{po_s}`.")
                            st.rerun()

    # --- TAB 4: ACTIVE DATASETS ---
    with tab_status:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Sales Lines", f"{len(bundle.transactions_df):,}")
        c2.metric("Customers", f"{len(bundle.customers_df):,}")
        c3.metric("Products", f"{len(bundle.products_df):,}")
        c4.metric("Purchase POs", f"{len(bundle.purchases_df):,}")

        st.markdown("#### Enabled Analytics Capabilities")
        caps_rows = [
            {"Capability": k, "Available": bool(v)}
            for k, v in bundle.capabilities.items()
        ]
        st.dataframe(pd.DataFrame(caps_rows), width="stretch", hide_index=True)

        for label, frame in [
            ("Product & Inventory Master", bundle.products_df),
            ("Customer Master (Anonymous)", bundle.customers_df),
            ("Sales Transactions (Preview)", bundle.transactions_df.head(50)),
            ("Supplier Purchase Records", bundle.purchases_df),
        ]:
            with st.expander(f"{label} ({len(frame)} rows)"):
                if frame.empty:
                    st.info("No records loaded.")
                else:
                    show = frame.copy()
                    for col in show.columns:
                        if pd.api.types.is_datetime64_any_dtype(show[col]):
                            show[col] = show[col].dt.strftime("%Y-%m-%d")
                    st.dataframe(show, width="stretch", hide_index=True)


def render_customer_basket_page(bundle: DataBundle) -> None:
    """Render Customer Intelligence (RFM, repeat rate, churn risk) & Market Basket BI."""
    st.title("Customer & Basket BI")
    _render_badge(bundle.is_simulated, "Connected MSME Data" if bundle.mode == "msme_4table" else "Legacy CSV")

    cust_res = compute_customer_intelligence(bundle)
    basket_res = compute_market_basket(bundle)

    st.markdown("## Customer Intelligence")
    if not cust_res["available"]:
        st.info(cust_res["reason"])
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Active Identified", f"{cust_res['active_identified']} / {cust_res['registered_total']}")
        c2.metric("Repeat Purchase Rate", f"{cust_res['repeat_rate_pct']:.1f}%")
        c3.metric("Repeat Revenue Share", f"{cust_res['repeat_rev_of_id_pct']:.1f}%", help=f"{cust_res['repeat_rev_of_total_pct']:.1f}% of all net sales incl. anonymous")
        c4.metric("High Churn Risk (Est.)", f"{cust_res['high_churn_count']}")
        st.caption(
            f"New/one-time: **{cust_res['new_count']}** · Returning (≥2 bills): **{cust_res['returning_count']}** · "
            f"Anonymous bills: **{cust_res['anonymous_bills']:,}** of **{cust_res['total_bills']:,}** "
            f"({cust_res['anonymous_bill_share_pct']:.1f}%). As of **{cust_res['as_of_date']}**. "
            "Churn risk bands are rule-based **estimates** from recency."
        )

        col_l, col_r = st.columns(2)
        with col_l:
            fig_seg = px.bar(
                cust_res["segment_df"],
                x="rfm_segment",
                y="revenue",
                color="rfm_segment",
                text="customers",
                labels={"rfm_segment": "RFM Segment", "revenue": "Net Spend (₹)"},
            )
            fig_seg.update_yaxes(tickprefix="₹")
            fig_seg.update_layout(
                height=320,
                showlegend=False,
                margin=dict(l=10, r=10, t=20, b=10),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
            )
            st.markdown("#### RFM Segment Revenue")
            st.plotly_chart(fig_seg, width="stretch")

        with col_r:
            st.markdown("#### Monthly Customer Retention")
            if not cust_res["retention_df"].empty:
                st.dataframe(
                    cust_res["retention_df"],
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "period": st.column_config.TextColumn("Transition"),
                        "prev_active": st.column_config.NumberColumn("Prior Active", format="%d"),
                        "retained": st.column_config.NumberColumn("Retained", format="%d"),
                        "retention_pct": st.column_config.NumberColumn("Retention", format="%.1f%%"),
                    },
                )
            else:
                st.info("Need at least 2 calendar months of identified customer bills for retention.")

        with st.expander("Customer RFM & Churn-Risk Table"):
            rfm_show = cust_res["rfm_df"].copy()
            rfm_show["last_date"] = rfm_show["last_date"].dt.strftime("%Y-%m-%d")
            st.dataframe(
                rfm_show,
                width="stretch",
                hide_index=True,
                column_config={
                    "monetary": st.column_config.NumberColumn("Net Spend", format="₹%.2f"),
                    "avg_bill": st.column_config.NumberColumn("Avg Bill", format="₹%.2f"),
                },
            )

    st.divider()
    st.markdown("## Market Basket Analysis (Product Combinations)")
    if not basket_res["available"]:
        st.info(basket_res["reason"])
    else:
        b1, b2, b3 = st.columns(3)
        b1.metric("Total Baskets (Bills)", f"{basket_res['total_baskets']:,}")
        b2.metric("Multi-Item Baskets", f"{basket_res['multi_item_baskets']:,} ({basket_res['multi_item_share_pct']:.1f}%)")
        b3.metric("Avg Items / Basket", f"{basket_res['avg_items_per_basket']:.2f}")

        pairs_df = basket_res["pairs_df"]
        fig_pairs = px.bar(
            pairs_df.head(10).sort_values("baskets_together", ascending=True),
            x="baskets_together",
            y="pair_label",
            orientation="h",
            color_discrete_sequence=[BRAND_PRIMARY],
            labels={"baskets_together": "Baskets Bought Together", "pair_label": ""},
        )
        fig_pairs.update_layout(
            height=360,
            margin=dict(l=10, r=15, t=20, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_pairs, width="stretch")

        st.dataframe(
            pairs_df,
            width="stretch",
            hide_index=True,
            column_config={
                "pair_label": st.column_config.TextColumn("Product Pair", width="large"),
                "baskets_together": st.column_config.NumberColumn("Baskets", format="%d"),
                "support_pct": st.column_config.NumberColumn("Support", format="%.1f%%"),
                "conf_a_to_b_pct": st.column_config.NumberColumn("Conf A→B", format="%.1f%%"),
                "conf_b_to_a_pct": st.column_config.NumberColumn("Conf B→A", format="%.1f%%"),
                "lift": st.column_config.NumberColumn("Lift", format="%.2f"),
            },
        )


def render_supplier_analytics_page(bundle: DataBundle) -> None:
    """Render Supplier Purchasing Cost, Fill Rate, and Order History."""
    st.title("Supplier Analytics")
    _render_badge(bundle.is_simulated, "Supplier Purchase Records" if bundle.mode == "msme_4table" else "Legacy CSV")

    sup_res = compute_supplier_analytics(bundle)
    if not sup_res["available"]:
        st.info(sup_res["reason"])
        return

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Suppliers", f"{sup_res['total_suppliers']}")
    s2.metric("Total Purchase Orders", f"{sup_res['total_orders']}")
    s3.metric("Overall Fill Rate", f"{sup_res['overall_fill_rate_pct']:.1f}%")
    s4.metric("Total Received Spend", _fmt_inr(sup_res["total_spend"]))

    if sup_res["missing_cost_rows"] > 0:
        st.warning(f"{sup_res['missing_cost_rows']} purchase row(s) are missing `purchase_cost` and excluded from spend totals.")
    st.caption(
        "Delivery performance uses actual `ordered_quantity`, `received_quantity`, and `purchase_status` "
        "records (no delivery delay days are invented without actual delivery timestamps)."
    )

    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("#### Procurement Spend by Supplier")
        fig_sup = px.bar(
            sup_res["supplier_df"],
            x="supplier_id",
            y="total_spend",
            color="supplier_id",
            labels={"supplier_id": "Supplier", "total_spend": "Spend (₹)"},
        )
        fig_sup.update_yaxes(tickprefix="₹")
        fig_sup.update_layout(
            height=320,
            showlegend=False,
            margin=dict(l=10, r=10, t=20, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_sup, width="stretch")

    with col_r:
        st.markdown("#### Orders by Status")
        fig_stat = px.bar(
            sup_res["status_df"],
            x="purchase_status",
            y="orders",
            color_discrete_sequence=[BRAND_SECONDARY],
            labels={"purchase_status": "Status", "orders": "Orders"},
        )
        fig_stat.update_layout(
            height=320,
            margin=dict(l=10, r=10, t=20, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_stat, width="stretch")

    st.markdown("#### Supplier Performance Summary")
    st.dataframe(
        sup_res["supplier_df"],
        width="stretch",
        hide_index=True,
        column_config={
            "total_spend": st.column_config.NumberColumn("Received Spend", format="₹%.2f"),
            "ordered_value": st.column_config.NumberColumn("Ordered Value", format="₹%.2f"),
            "fill_rate_pct": st.column_config.NumberColumn("Fill Rate", format="%.1f%%"),
        },
    )

    with st.expander("Full Purchase Order History"):
        hist = sup_res["history_df"].copy()
        hist["date"] = hist["date"].dt.strftime("%Y-%m-%d")
        hist["expected_delivery_date"] = hist["expected_delivery_date"].dt.strftime("%Y-%m-%d")
        st.dataframe(
            hist,
            width="stretch",
            hide_index=True,
            column_config={
                "purchase_cost": st.column_config.NumberColumn("Unit Cost", format="₹%.2f"),
                "line_spend": st.column_config.NumberColumn("Received Spend", format="₹%.2f"),
                "ordered_value": st.column_config.NumberColumn("Ordered Value", format="₹%.2f"),
            },
        )

