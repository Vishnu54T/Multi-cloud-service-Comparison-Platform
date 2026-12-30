"""
Module 3 - Cloud Storage Comparison
Compares Amazon S3, Azure Blob Storage, and Google Cloud Storage.
Clearly distinguishes Standard, Infrequent Access, and Archive tiers.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import PROVIDER_COLORS, REGIONS, STORAGE_CLASSES, TOOLTIPS
from utils.cost_calculator import calculate_storage_cost
from utils.filters import filter_pricing_df
from utils.ui_components import render_glossary_expander, render_page_header, style_plotly_fig


def _reset_storage_filters() -> None:
    st.session_state["st_providers"] = ["AWS", "Azure", "GCP"]
    st.session_state["st_region"] = "US East"
    st.session_state["st_class"] = "Standard"
    st.session_state["st_cap_gb"] = 500
    st.session_state["st_ret_gb"] = 50
    st.session_state["st_budget_usd"] = 25.0


def render_storage(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Cloud Storage Comparison",
        "Compare Amazon S3, Azure Blob Storage, and Google Cloud Storage across tiers and regions.",
    )

    df = db.get_pricing_dataframe("Storage")
    if df.empty:
        st.warning("No storage pricing records available.")
        return

    sym = currency_symbol(currency)
    region_options = ["All"] + list(REGIONS.keys())
    class_options = ["Standard", "Infrequent Access", "Archive", "All"]

    with st.container(border=True):
        st.markdown("#### Storage Requirements")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            providers = st.multiselect(
                "Cloud Providers", ["AWS", "Azure", "GCP"],
                default=st.session_state.get("st_providers", ["AWS", "Azure", "GCP"]),
                key="st_providers",
            )
        with c2:
            region = st.selectbox(
                "Region", region_options,
                index=region_options.index(st.session_state.get("st_region", "US East"))
                if st.session_state.get("st_region", "US East") in region_options else 0,
                key="st_region", help=TOOLTIPS["Region"],
            )
        with c3:
            st_class = st.selectbox(
                "Storage Class", class_options, key="st_class", help=TOOLTIPS["Storage Class"],
            )
        with c4:
            capacity_gb = st.number_input(
                "Storage Capacity (GB)", min_value=1, max_value=1000000,
                value=int(st.session_state.get("st_cap_gb", 500)), step=50, key="st_cap_gb",
            )

        d1, d2, d3 = st.columns([1.2, 1.2, 0.7])
        with d1:
            retrieval_gb = st.number_input(
                "Expected Monthly Data Retrieval (GB)", min_value=0, max_value=1000000,
                value=int(st.session_state.get("st_ret_gb", 50)), step=10, key="st_ret_gb",
                help=TOOLTIPS["Retrieval Charge"],
            )
        with d2:
            budget_usd = st.number_input(
                "Monthly Budget (USD)", min_value=1.0, max_value=50000.0,
                value=float(st.session_state.get("st_budget_usd", 25.0)), step=5.0, key="st_budget_usd",
            )
        with d3:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            st.button("Reset", on_click=_reset_storage_filters, width="stretch")

    # Clear tier education cards (no false equivalence!)
    with st.expander("Storage Class Differences (Why Not All Tiers Are Equivalent)", expanded=False):
        tcols = st.columns(3)
        for idx, (key, info) in enumerate(STORAGE_CLASSES.items()):
            with tcols[idx]:
                st.markdown(f"**{info['label']}**")
                st.caption(info["examples"])
                st.write(info["description"])

    filtered = filter_pricing_df(df, providers=providers, region=region, storage_class=st_class)
    if filtered.empty:
        st.warning("No storage tiers match the selected filters. Try selecting Region = **All** or clicking **Reset**.")
        return

    rows = []
    for _, r in filtered.iterrows():
        bd = calculate_storage_cost(
            price_per_gb_month=float(r["price"]),
            capacity_gb=capacity_gb,
            retrieval_gb=retrieval_gb,
            retrieval_price_per_gb=float(r.get("retrieval_price_per_gb") or 0.0),
            budget_usd=budget_usd,
        )
        rows.append({
            "provider": r["provider"],
            "service_name": r["service_name"],
            "sku_or_instance": r["sku_or_instance"],
            "storage_class": r["storage_class"],
            "availability_mode": r["availability_mode"],
            "region_code": r["region_code"],
            "price_per_gb": float(r["price"]),
            "retrieval_rate": float(r.get("retrieval_price_per_gb") or 0.0),
            "min_storage_days": int(r.get("min_storage_days") or 0),
            "monthly_storage_usd": bd.monthly_storage_cost,
            "monthly_retrieval_usd": bd.monthly_retrieval_cost,
            "monthly_total_usd": bd.monthly_total_cost,
            "budget_status": "Within Budget" if bd.within_budget else "Over Budget",
            "budget_remaining_usd": bd.budget_remaining,
            "data_transfer_note": r.get("data_transfer_note", ""),
            "source_name": r["source_name"],
            "retrieval_date": r["retrieval_date"],
            "data_status": r["data_status"],
        })

    result_df = pd.DataFrame(rows).sort_values("monthly_total_usd").reset_index(drop=True)
    result_df["label"] = result_df["provider"] + " · " + result_df["sku_or_instance"] + " (" + result_df["region_code"] + ")"

    st.session_state["last_comparison"] = {
        "category": "Storage",
        "df": result_df,
        "requirements": {
            "Providers": ", ".join(providers),
            "Region": region,
            "Storage Class": st_class,
            "Capacity": f"{capacity_gb} GB",
            "Monthly Retrieval": f"{retrieval_gb} GB",
            "Monthly Budget": format_currency(budget_usd, currency, fx.usd_to_inr),
        },
        "recommendation": (
            f"Lowest estimated storage option: {result_df.iloc[0]['provider']} "
            f"{result_df.iloc[0]['sku_or_instance']} ({result_df.iloc[0]['region_code']}) at "
            f"{format_currency(result_df.iloc[0]['monthly_total_usd'], currency, fx.usd_to_inr)}/mo."
        ),
        "sources": sorted(result_df["source_name"].unique().tolist()),
        "assumptions": [
            f"Estimated using {capacity_gb} GB stored and {retrieval_gb} GB retrieved per month.",
            "API request fees (PUT/GET/LIST), outbound internet egress, and early deletion penalties are excluded.",
            "Redundancy differs across providers: AWS S3 Standard is Multi-AZ; Azure LRS & GCS Regional are single-region.",
        ],
    }

    best = result_df.iloc[0]
    status_pill = "badge-api" if best["data_status"] == "API Retrieved" else "badge-sample"
    st.markdown(
        f"""
        <div class="rec-card">
            <div class="rec-title">Lowest-Cost Matching Storage Tier &nbsp;<span class="{status_pill}">{best['data_status']}</span></div>
            <div class="rec-heading">{best['provider']} · {best['service_name']} — {best['sku_or_instance']}</div>
            <div style="color:#334155;font-size:0.9rem;">
                Class: <b>{best['storage_class']}</b> · Redundancy: <b>{best['availability_mode']}</b> · Region: <b>{best['region_code']}</b>
                &nbsp;|&nbsp; Total: <b>{format_currency(best['monthly_total_usd'], currency, fx.usd_to_inr)}/mo</b>
                &nbsp;|&nbsp; Min Retention: <b>{best['min_storage_days']} days</b>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Save Storage Comparison to History"):
        db.log_comparison(
            category="Storage",
            summary=f"{capacity_gb} GB {st_class}, {retrieval_gb} GB retrieval/mo",
            region_code=region,
            budget_usd=budget_usd,
            best_provider=str(best["provider"]),
            best_service=str(best["sku_or_instance"]),
            estimated_monthly_usd=float(best["monthly_total_usd"]),
        )
        st.success("Saved to Dashboard recent comparison activity!")

    plot_df = result_df.head(12).copy()
    plot_df["st_disp"] = plot_df["monthly_storage_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))
    plot_df["ret_disp"] = plot_df["monthly_retrieval_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))
    plot_df["tot_disp"] = plot_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))

    g1, g2 = st.columns(2)
    with g1:
        fig1 = px.bar(
            plot_df, x="label", y="tot_disp", color="provider",
            color_discrete_map=PROVIDER_COLORS, text_auto=".2f",
            labels={"label": "Storage Tier", "tot_disp": f"Est. Monthly ({sym})"},
        )
        style_plotly_fig(fig1, "Estimated Monthly Storage Cost (Storage + Retrieval)", f"Monthly ({sym})", height=360)
        fig1.update_xaxes(tickangle=-25)
        st.plotly_chart(fig1, width="stretch")
    with g2:
        melt = plot_df.melt(id_vars=["label"], value_vars=["st_disp", "ret_disp"], var_name="Part", value_name="Cost")
        melt["Part"] = melt["Part"].map({"st_disp": "Capacity Storage", "ret_disp": "Data Retrieval"})
        fig2 = px.bar(
            melt, x="label", y="Cost", color="Part", barmode="stack",
            color_discrete_map={"Capacity Storage": "#0284C7", "Data Retrieval": "#F59E0B"},
        )
        style_plotly_fig(fig2, "Cost Split: Storage Capacity vs Retrieval Fees", f"Cost ({sym})", height=360)
        fig2.update_xaxes(tickangle=-25)
        st.plotly_chart(fig2, width="stretch")

    st.subheader("Detailed Storage Comparison Table")
    disp = pd.DataFrame({
        "Provider": result_df["provider"],
        "Service": result_df["service_name"],
        "Storage Tier": result_df["sku_or_instance"],
        "Class": result_df["storage_class"],
        "Redundancy": result_df["availability_mode"],
        "Region": result_df["region_code"],
        f"Rate/GB-mo ({sym})": result_df["price_per_gb"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 5)),
        f"Retrieval/GB ({sym})": result_df["retrieval_rate"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 4)),
        f"Storage/mo ({sym})": result_df["monthly_storage_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"Retrieval/mo ({sym})": result_df["monthly_retrieval_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"Total/mo ({sym})": result_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        "Min Days": result_df["min_storage_days"],
        "Status": result_df["data_status"],
        "Source": result_df["source_name"],
    })
    st.dataframe(disp, width="stretch", hide_index=True)

    render_glossary_expander()
