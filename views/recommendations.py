"""
Module 7 - Cloud Recommendation Engine
Rule-based engine that enforces mandatory requirements BEFORE ranking by cost.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import HOURS_PER_MONTH_DEFAULT, PROVIDER_COLORS, REGIONS
from utils.recommendation_engine import UserRequirements, recommend_services
from utils.ui_components import render_page_header, style_plotly_fig


def render_recommendations(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Cloud Recommendations",
        "Rule-based recommendation engine: enforces all mandatory requirements first, then selects the lowest-cost fit within budget.",
    )

    df = db.get_pricing_dataframe()
    sym = currency_symbol(currency)

    with st.container(border=True):
        st.markdown("#### Enter Your Mandatory Requirements")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            category = st.selectbox("Service Category", ["Compute", "Storage", "Database"])
        with c2:
            providers = st.multiselect("Allowed Providers", ["AWS", "Azure", "GCP"], default=["AWS", "Azure", "GCP"])
        with c3:
            region = st.selectbox("Required Region", ["Any"] + list(REGIONS.keys()), index=0)
        with c4:
            budget_usd = st.number_input("Maximum Monthly Budget (USD)", min_value=1.0, max_value=50000.0, value=60.0, step=5.0)

        min_vcpu, min_ram, os_engine, st_class, retrieval_gb, ha_mode, hours = 0, 0, "Any", "Any", 0, "Any", HOURS_PER_MONTH_DEFAULT
        d1, d2, d3, d4 = st.columns(4)
        if category == "Compute":
            with d1:
                min_vcpu = st.selectbox("Minimum vCPU", [1, 2, 4], index=1)
            with d2:
                min_ram = st.selectbox("Minimum RAM (GiB)", [1, 2, 4, 8, 16], index=2)
            with d3:
                os_engine = st.selectbox("Operating System", ["Linux", "Windows", "Any"])
            with d4:
                storage_gb = st.number_input("OS/Block Storage (GB)", min_value=0, max_value=5000, value=40, step=10)
            hours = st.slider("Expected Monthly Usage Hours", min_value=10, max_value=744, value=HOURS_PER_MONTH_DEFAULT, step=10)
        elif category == "Storage":
            with d1:
                st_class = st.selectbox("Storage Class", ["Standard", "Infrequent Access", "Archive", "Any"])
            with d2:
                storage_gb = st.number_input("Required Storage (GB)", min_value=1, max_value=1000000, value=500, step=50)
            with d3:
                retrieval_gb = st.number_input("Monthly Retrieval (GB)", min_value=0, max_value=100000, value=25, step=5)
            with d4:
                st.caption("Minimum retention rules apply to Infrequent Access and Archive tiers.")
        else:
            with d1:
                os_engine = st.selectbox("Database Engine", ["MySQL", "PostgreSQL", "Any"])
            with d2:
                min_vcpu = st.selectbox("Minimum vCPU", [1, 2, 4], index=1)
            with d3:
                min_ram = st.selectbox("Minimum RAM (GiB)", [1, 2, 4, 8], index=2)
            with d4:
                ha_mode = st.selectbox("Availability Mode", ["Single-AZ", "Multi-AZ", "Any"])
            storage_gb = st.number_input("Allocated DB Storage (GB)", min_value=10, max_value=10000, value=50, step=10)

    req = UserRequirements(
        category=category,
        budget_usd=budget_usd,
        region_code=region,
        providers=providers,
        min_vcpu=float(min_vcpu),
        min_ram_gb=float(min_ram),
        storage_gb=float(storage_gb),
        monthly_hours=float(hours),
        os_or_engine=os_engine,
        storage_class=st_class,
        retrieval_gb=float(retrieval_gb),
        availability_mode=ha_mode,
    )

    result = recommend_services(df, req)

    if result.recommended:
        best = result.recommended
        status_pill = "badge-api" if best["data_status"] == "API Retrieved" else "badge-sample"
        st.markdown(
            f"""
            <div class="rec-card">
                <div class="rec-title">Recommended Best-Fit Service &nbsp;<span class="{status_pill}">{best['data_status']}</span></div>
                <div class="rec-heading">{best['provider']} · {best['service_name']} ({best['sku_or_instance']})</div>
                <div style="color:#1E293B;font-size:0.95rem;margin-top:4px;">
                    Estimated Monthly Cost: <b>{format_currency(best['monthly_total_cost'], currency, fx.usd_to_inr)}/mo</b>
                    &nbsp;|&nbsp; Budget Remaining: <b>{format_currency(best['budget_remaining'], currency, fx.usd_to_inr)}</b>
                    &nbsp;|&nbsp; Region: <b>{best['region_code']}</b>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(result.explanation)

        if st.button("Save Recommendation to Dashboard History", type="primary"):
            db.log_comparison(
                category="Recommendation",
                summary=f"{category}, budget ${budget_usd:.0f}/mo, min {min_vcpu}vCPU/{min_ram}GB, {os_engine}",
                region_code=region,
                budget_usd=budget_usd,
                best_provider=best["provider"],
                best_service=best["sku_or_instance"],
                estimated_monthly_usd=best["monthly_total_cost"],
            )
            st.success("Recommendation saved to Dashboard!")

        candidates = [best] + result.alternatives
        cand_df = pd.DataFrame(candidates)
        cand_df["label"] = cand_df["provider"] + " · " + cand_df["sku_or_instance"] + " (" + cand_df["region_code"] + ")"
        cand_df["cost_disp"] = cand_df["monthly_total_cost"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))

        st.session_state["last_comparison"] = {
            "category": f"Recommendation - {category}",
            "df": cand_df,
            "requirements": {
                "Category": category,
                "Allowed Providers": ", ".join(providers),
                "Region": region,
                "Budget": format_currency(budget_usd, currency, fx.usd_to_inr),
                "Min vCPU / RAM": f"{min_vcpu} / {min_ram} GiB" if category != "Storage" else "N/A",
                "Storage": f"{storage_gb} GB",
                "OS / Engine / Class": st_class if category == "Storage" else os_engine,
            },
            "recommendation": result.explanation,
            "sources": sorted(cand_df["source_name"].unique().tolist()),
            "assumptions": [
                "Recommendations rank compatible services by estimated On-Demand monthly cost only.",
                "Cost rankings are NOT live CPU/disk performance benchmarks.",
                "Egress, taxes, API request charges, and reserved discounts are excluded.",
            ],
        }

        fig = px.bar(
            cand_df, x="label", y="cost_disp", color="provider",
            color_discrete_map=PROVIDER_COLORS, text_auto=".2f",
            labels={"label": "Compatible Option", "cost_disp": f"Est. Monthly ({sym})"},
        )
        budget_disp = convert_amount(budget_usd, currency, fx.usd_to_inr)
        fig.add_hline(y=budget_disp, line_dash="dash", line_color="#DC2626", annotation_text="Max Budget")
        style_plotly_fig(fig, "Recommended Service vs Within-Budget Alternatives", f"Est. Monthly ({sym})", height=340)
        fig.update_xaxes(tickangle=-20)
        st.plotly_chart(fig, width="stretch")

        st.subheader("Top Compatible Options Within Budget")
        st.dataframe(
            pd.DataFrame({
                "Rank": range(1, len(cand_df) + 1),
                "Provider": cand_df["provider"],
                "Service": cand_df["service_name"],
                "SKU": cand_df["sku_or_instance"],
                "Region": cand_df["region_code"],
                "vCPU": cand_df["vcpu"].astype(int),
                "RAM (GiB)": cand_df["ram_gb"],
                f"Est. Monthly ({sym})": cand_df["cost_disp"],
                f"Budget Left ({sym})": cand_df["budget_remaining"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
                "Status": cand_df["data_status"],
            }),
            width="stretch",
            hide_index=True,
        )
    else:
        st.error(result.explanation)
        if result.over_budget_matches:
            st.subheader("Closest Compatible Options (Over Budget)")
            ob_df = pd.DataFrame(result.over_budget_matches)
            st.dataframe(
                pd.DataFrame({
                    "Provider": ob_df["provider"],
                    "Service": ob_df["service_name"],
                    "SKU": ob_df["sku_or_instance"],
                    "Region": ob_df["region_code"],
                    f"Est. Monthly ({sym})": ob_df["monthly_total_cost"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
                    f"Over Budget By ({sym})": ob_df["budget_remaining"].apply(lambda x: round(convert_amount(abs(x), currency, fx.usd_to_inr), 2)),
                    "Status": ob_df["data_status"],
                }),
                width="stretch",
                hide_index=True,
            )

    st.caption(f"Rejected incompatible options: **{result.rejected_count}**")
    for w in result.warnings:
        st.warning(w)
