"""
Module 1 - Dashboard (Home Page)
All metrics and charts are dynamically calculated from the SQLite database.
No fake live statistics.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import APP_TAGLINE, APP_TITLE, PROVIDER_COLORS, PROVIDERS
from utils.ui_components import (
    render_data_transparency_banner,
    render_kpi_card,
    render_provider_card,
    style_plotly_fig,
)


def render_dashboard(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    # Hero Banner
    st.markdown(
        f"""
        <div class="hero-card">
            <div class="hero-eyebrow">Cloud Technologies · Multi-Cloud Cost Analytics</div>
            <h1 class="hero-title">{APP_TITLE}</h1>
            <p class="hero-desc">
                {APP_TAGLINE} Evaluate real retail pricing alongside clearly labeled reference
                data, calculate accurate monthly budgets, and get transparent rule-based recommendations.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    summary = db.get_dashboard_summary()
    df = db.get_pricing_dataframe()
    sym = currency_symbol(currency)

    render_data_transparency_banner(
        summary["api_live_count"],
        summary["sample_count"],
        summary["last_updated"],
    )

    # KPI Row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Available Pricing Records",
            str(summary["total_records"]),
            f"{summary['api_live_count']} Live API · {summary['sample_count']} Reference",
        )
    with k2:
        render_kpi_card(
            "Services & Categories",
            f"{summary['total_services']} Services",
            f"Across {summary['total_categories']} categories & {summary['total_providers']} clouds",
        )
    with k3:
        render_kpi_card(
            "Lowest Monthly Compute",
            format_currency(summary["lowest_monthly_compute"], currency, fx.usd_to_inr),
            "730 hrs/mo entry VM (compute only)",
        )
    with k4:
        short_date = summary["last_updated"].split(" ")[0] if summary["last_updated"] != "Never" else "Never"
        render_kpi_card(
            "Last Pricing Retrieval",
            short_date,
            f"USD→INR: {fx.usd_to_inr:.2f} ({'Live FX' if fx.is_live else 'Cached'})",
        )

    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)

    # Provider Overview Cards
    st.subheader("Supported Cloud Providers")
    pcols = st.columns(3)
    for idx, pcode in enumerate(["AWS", "Azure", "GCP"]):
        p_df = df[df["provider"] == pcode] if not df.empty else pd.DataFrame()
        api_cnt = int((p_df["data_status"] == "API Retrieved").sum()) if not p_df.empty else 0
        with pcols[idx]:
            render_provider_card(pcode, len(p_df), api_cnt)

    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)

    # Interactive Charts Row
    if not df.empty:
        c1, c2 = st.columns([1.35, 1.0])

        with c1:
            # Standardized monthly cost comparison for equivalent 2 vCPU / 4 GB Linux Compute in US East
            comp_df = df[
                (df["category"] == "Compute")
                & (df["vcpu"] == 2)
                & (df["ram_gb"] == 4)
                & (df["os_or_engine"] == "Linux")
            ].copy()
            if not comp_df.empty:
                comp_df["est_monthly"] = comp_df["price"].apply(
                    lambda p: round(convert_amount(float(p) * 730, currency, fx.usd_to_inr), 2)
                )
                # Take lowest matching per provider + region for clarity
                agg = (
                    comp_df.groupby(["region_code", "provider"], as_index=False)["est_monthly"]
                    .min()
                )
                fig1 = px.bar(
                    agg,
                    x="region_code",
                    y="est_monthly",
                    color="provider",
                    barmode="group",
                    color_discrete_map=PROVIDER_COLORS,
                    text_auto=".0f",
                    labels={"region_code": "Region", "est_monthly": f"Monthly Cost ({sym})", "provider": "Provider"},
                )
                style_plotly_fig(fig1, "2 vCPU / 4 GiB Linux VM — Monthly Cost by Region", f"Est. Monthly ({sym})", height=350)
                st.plotly_chart(fig1, width="stretch")
            else:
                st.info("No matching 2 vCPU / 4 GiB Linux compute records available for chart.")

        with c2:
            cat_counts = df.groupby(["category", "provider"], as_index=False).size()
            cat_counts.rename(columns={"size": "records"}, inplace=True)
            fig2 = px.bar(
                cat_counts,
                x="category",
                y="records",
                color="provider",
                barmode="stack",
                color_discrete_map=PROVIDER_COLORS,
                labels={"category": "Service Category", "records": "Records", "provider": "Provider"},
            )
            style_plotly_fig(fig2, "Tracked Records by Service Category", "Count", height=350)
            st.plotly_chart(fig2, width="stretch")

        # Third chart: Lowest monthly cost snapshot across all 3 categories
        st.subheader("Estimated Monthly Entry Cost Snapshot")
        snap_rows = []
        for pcode in ["AWS", "Azure", "GCP"]:
            sub = df[df["provider"] == pcode]
            comp_sub = sub[sub["category"] == "Compute"]
            if not comp_sub.empty:
                snap_rows.append({
                    "Category": "Compute (Entry VM, 730h)",
                    "Provider": pcode,
                    "Cost": round(convert_amount(float(comp_sub["price"].min()) * 730, currency, fx.usd_to_inr), 2),
                })
            st_sub = sub[(sub["category"] == "Storage") & (sub["storage_class"] == "Standard")]
            if not st_sub.empty:
                snap_rows.append({
                    "Category": "Storage (100 GB Standard)",
                    "Provider": pcode,
                    "Cost": round(convert_amount(float(st_sub["price"].min()) * 100, currency, fx.usd_to_inr), 2),
                })
            db_sub = sub[sub["category"] == "Database"]
            if not db_sub.empty:
                snap_rows.append({
                    "Category": "Database (Entry DB, 730h)",
                    "Provider": pcode,
                    "Cost": round(convert_amount(float(db_sub["price"].min()) * 730, currency, fx.usd_to_inr), 2),
                })
        snap_df = pd.DataFrame(snap_rows)
        if not snap_df.empty:
            fig3 = px.bar(
                snap_df,
                x="Category",
                y="Cost",
                color="Provider",
                barmode="group",
                color_discrete_map=PROVIDER_COLORS,
                text_auto=".2f",
                labels={"Cost": f"Est. Monthly ({sym})"},
            )
            style_plotly_fig(fig3, "Lowest Available Entry Estimate per Category (Not Identical Specs)", f"Est. Monthly ({sym})", height=320)
            st.plotly_chart(fig3, width="stretch")

    # Quick Comparison Shortcuts
    st.subheader("Quick Actions")
    q1, q2, q3, q4 = st.columns(4)
    if q1.button("Compare Compute VMs", width="stretch", type="primary"):
        st.session_state["nav_page"] = "Compute Comparison"
        st.rerun()
    if q2.button("Compare Object Storage", width="stretch"):
        st.session_state["nav_page"] = "Storage Comparison"
        st.rerun()
    if q3.button("Open Cost Calculator", width="stretch"):
        st.session_state["nav_page"] = "Cloud Cost Calculator"
        st.rerun()
    if q4.button("Sync Live Pricing APIs", width="stretch"):
        st.session_state["nav_page"] = "Pricing Information"
        st.rerun()

    # Recent Activity
    st.subheader("Recent Comparison Activity")
    recent_df = db.get_recent_comparisons(limit=6)
    if recent_df.empty:
        st.info("No comparisons saved yet. Visit **Compute**, **Storage**, **Database**, or **Recommendations** and save a comparison to see activity here.")
    else:
        disp = recent_df.copy()
        disp["Est. Monthly"] = disp["estimated_monthly_usd"].apply(
            lambda x: format_currency(float(x), currency, fx.usd_to_inr) if pd.notna(x) else "—"
        )
        st.dataframe(
            disp[["category", "summary", "region_code", "best_provider", "best_service", "Est. Monthly", "created_at"]].rename(
                columns={
                    "category": "Category",
                    "summary": "Summary",
                    "region_code": "Region",
                    "best_provider": "Top Provider",
                    "best_service": "Service / SKU",
                    "created_at": "Timestamp (UTC)",
                }
            ),
            width="stretch",
            hide_index=True,
        )
