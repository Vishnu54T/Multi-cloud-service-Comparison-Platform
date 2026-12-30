"""
Module 6 - Centralized Cloud Cost Calculator
Uses pure reusable calculation functions from `utils.cost_calculator`.
Shows hourly, daily, monthly, annual estimates, budget remaining, and
explicit included/excluded charge breakdowns (no double-counting).
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import HOURS_PER_MONTH_DEFAULT
from utils.cost_calculator import (
    calculate_compute_cost,
    calculate_database_cost,
    calculate_storage_cost,
)
from utils.ui_components import render_kpi_card, render_page_header, style_plotly_fig
from utils.validators import validate_budget, validate_storage_gb, validate_usage_hours


def render_cost_calculator(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Cloud Cost Calculator",
        "Estimate hourly, daily, monthly, and annual costs with transparent formula breakdowns.",
    )

    sym = currency_symbol(currency)
    df = db.get_pricing_dataframe()
    if df.empty:
        st.warning("No pricing data loaded yet.")
        return

    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            category = st.selectbox("Service Category", ["Compute", "Storage", "Database"])
        cat_df = df[df["category"] == category].copy()
        providers = sorted(cat_df["provider"].unique().tolist())
        with c2:
            provider = st.selectbox("Cloud Provider", providers)
        prov_df = cat_df[cat_df["provider"] == provider].copy()
        regions = sorted(prov_df["region_code"].unique().tolist())
        with c3:
            region = st.selectbox("Region", regions)

        reg_df = prov_df[prov_df["region_code"] == region].copy().reset_index(drop=True)
        if category in ("Compute", "Database"):
            reg_df["display_opt"] = (
                reg_df["sku_or_instance"]
                + " · " + reg_df["vcpu"].astype(int).astype(str) + " vCPU / "
                + reg_df["ram_gb"].astype(str) + " GiB · "
                + reg_df["os_or_engine"]
                + " (" + reg_df["availability_mode"] + ")"
            )
        else:
            reg_df["display_opt"] = (
                reg_df["sku_or_instance"] + " · " + reg_df["storage_class"]
                + " (" + reg_df["availability_mode"] + ")"
            )

        selected_label = st.selectbox("Select Service Configuration", reg_df["display_opt"].tolist())
        selected = reg_df[reg_df["display_opt"] == selected_label].iloc[0]

        p1, p2, p3, p4 = st.columns(4)
        if category in ("Compute", "Database"):
            with p1:
                hours = st.number_input("Monthly Usage Hours", min_value=0, max_value=744, value=HOURS_PER_MONTH_DEFAULT, step=10)
            with p2:
                storage_gb = st.number_input("Attached / Allocated Storage (GB)", min_value=0, max_value=50000, value=50, step=10)
            with p3:
                extra_usd = st.number_input("Additional Charges (USD/mo)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0)
            with p4:
                budget_usd = st.number_input("Monthly Budget (USD)", min_value=1.0, max_value=100000.0, value=100.0, step=10.0)
            retrieval_gb = 0.0
        else:
            with p1:
                storage_gb = st.number_input("Storage Capacity (GB)", min_value=0, max_value=1000000, value=500, step=50)
            with p2:
                retrieval_gb = st.number_input("Monthly Data Retrieval (GB)", min_value=0, max_value=1000000, value=50, step=10)
            with p3:
                extra_usd = st.number_input("Additional Charges (USD/mo)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0)
            with p4:
                budget_usd = st.number_input("Monthly Budget (USD)", min_value=1.0, max_value=100000.0, value=50.0, step=5.0)
            hours = HOURS_PER_MONTH_DEFAULT

    # Validate inputs
    for ok, msg in [
        validate_budget(budget_usd),
        validate_storage_gb(storage_gb),
        validate_usage_hours(hours),
    ]:
        if not ok:
            st.error(msg)
            return

    if category == "Compute":
        bd = calculate_compute_cost(
            hourly_price=float(selected["price"]),
            monthly_hours=hours,
            storage_gb=storage_gb,
            storage_price_per_gb=float(selected.get("storage_addon_per_gb") or 0.0),
            additional_monthly_cost=extra_usd,
            budget_usd=budget_usd,
        )
    elif category == "Storage":
        bd = calculate_storage_cost(
            price_per_gb_month=float(selected["price"]),
            capacity_gb=storage_gb,
            retrieval_gb=retrieval_gb,
            retrieval_price_per_gb=float(selected.get("retrieval_price_per_gb") or 0.0),
            additional_monthly_cost=extra_usd,
            budget_usd=budget_usd,
        )
    else:
        bd = calculate_database_cost(
            hourly_price=float(selected["price"]),
            monthly_hours=hours,
            storage_gb=storage_gb,
            storage_price_per_gb=float(selected.get("storage_addon_per_gb") or 0.0),
            additional_monthly_cost=extra_usd,
            budget_usd=budget_usd,
        )

    # KPI Row
    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Effective Hourly", format_currency(bd.hourly_cost, currency, fx.usd_to_inr, 4), selected["data_status"])
    with k2:
        render_kpi_card("Daily Estimate", format_currency(bd.daily_cost, currency, fx.usd_to_inr), "30-day average")
    with k3:
        render_kpi_card("Monthly Estimate", format_currency(bd.monthly_total_cost, currency, fx.usd_to_inr), f"{selected['provider']} {selected['sku_or_instance']}")
    with k4:
        render_kpi_card("Annual Estimate", format_currency(bd.annual_total_cost, currency, fx.usd_to_inr), "12 × Monthly")
    with k5:
        status_label = "Remaining" if bd.within_budget else "Over Budget"
        render_kpi_card(
            f"Budget {status_label}",
            format_currency(abs(bd.budget_remaining or 0), currency, fx.usd_to_inr),
            f"Target: {format_currency(budget_usd, currency, fx.usd_to_inr)}/mo",
        )

    if bd.within_budget:
        st.success(f"Within budget! Formula: `{bd.formula_text}`")
    else:
        st.error(f"Exceeds budget by {format_currency(abs(bd.budget_remaining or 0), currency, fx.usd_to_inr)}/mo. Formula: `{bd.formula_text}`")

    # Cost Breakdown Chart + Included/Excluded Details
    c_left, c_right = st.columns([1.05, 1.0])
    with c_left:
        labels, values = [], []
        if bd.monthly_compute_cost > 0:
            labels.append("Compute / Instance")
            values.append(round(convert_amount(bd.monthly_compute_cost, currency, fx.usd_to_inr), 2))
        if bd.monthly_storage_cost > 0:
            labels.append("Storage")
            values.append(round(convert_amount(bd.monthly_storage_cost, currency, fx.usd_to_inr), 2))
        if bd.monthly_retrieval_cost > 0:
            labels.append("Data Retrieval")
            values.append(round(convert_amount(bd.monthly_retrieval_cost, currency, fx.usd_to_inr), 2))
        if bd.monthly_additional_cost > 0:
            labels.append("Additional")
            values.append(round(convert_amount(bd.monthly_additional_cost, currency, fx.usd_to_inr), 2))

        fig = go.Figure(data=[go.Pie(
            labels=labels, values=values, hole=0.55,
            marker=dict(colors=["#2563EB", "#0EA5E9", "#F59E0B", "#64748B"]),
            textinfo="label+percent",
        )])
        style_plotly_fig(fig, f"Monthly Cost Breakdown ({sym})", "", height=320)
        st.plotly_chart(fig, width="stretch")

    with c_right:
        st.markdown("<div class='info-panel'><h4>Included Charges</h4>", unsafe_allow_html=True)
        for item in bd.included_charges:
            st.markdown(f"- {item}")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown("<div class='info-panel'><h4>Excluded Charges (Not in Estimate)</h4>", unsafe_allow_html=True)
        for item in bd.excluded_charges:
            st.markdown(f"- {item}")
        st.markdown(
            f"<small style='color:#64748B;'>Source: {selected['source_name']} ({selected['data_status']}) · Retrieved: {selected['retrieval_date']}</small></div>",
            unsafe_allow_html=True,
        )
