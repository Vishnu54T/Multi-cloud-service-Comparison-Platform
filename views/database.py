"""
Module 4 - Database Service Comparison
Compares Amazon RDS, Azure Database for MySQL/PostgreSQL, and Google Cloud SQL.
Never treats different database engines or HA modes as identical without warning.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import HOURS_PER_MONTH_DEFAULT, PROVIDER_COLORS, REGIONS, TOOLTIPS
from utils.cost_calculator import calculate_database_cost
from utils.filters import filter_pricing_df
from utils.ui_components import render_glossary_expander, render_page_header, style_plotly_fig


def _reset_db_filters() -> None:
    st.session_state["db_providers"] = ["AWS", "Azure", "GCP"]
    st.session_state["db_engine"] = "MySQL"
    st.session_state["db_region"] = "US East"
    st.session_state["db_ha"] = "Single-AZ"
    st.session_state["db_storage_gb"] = 50
    st.session_state["db_hours"] = HOURS_PER_MONTH_DEFAULT


def render_database(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Database Service Comparison",
        "Compare managed relational databases: Amazon RDS, Azure Database (MySQL/PostgreSQL), and Google Cloud SQL.",
    )

    df = db.get_pricing_dataframe("Database")
    if df.empty:
        st.warning("No database pricing records available.")
        return

    sym = currency_symbol(currency)
    region_options = ["All"] + list(REGIONS.keys())

    with st.container(border=True):
        st.markdown("#### Database Configuration")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            providers = st.multiselect(
                "Cloud Providers", ["AWS", "Azure", "GCP"],
                default=st.session_state.get("db_providers", ["AWS", "Azure", "GCP"]),
                key="db_providers",
            )
        with c2:
            engine = st.selectbox("Database Engine", ["MySQL", "PostgreSQL", "All"], key="db_engine")
        with c3:
            region = st.selectbox(
                "Region", region_options,
                index=region_options.index(st.session_state.get("db_region", "US East"))
                if st.session_state.get("db_region", "US East") in region_options else 0,
                key="db_region", help=TOOLTIPS["Region"],
            )
        with c4:
            ha_mode = st.selectbox(
                "Availability Mode", ["Single-AZ", "Multi-AZ", "All"], key="db_ha",
                help=TOOLTIPS["Single-AZ"] + " | " + TOOLTIPS["Multi-AZ"],
            )

        d1, d2, d3 = st.columns([1.2, 1.2, 0.7])
        with d1:
            storage_gb = st.number_input(
                "Allocated DB Storage (GB)", min_value=10, max_value=10000,
                value=int(st.session_state.get("db_storage_gb", 50)), step=10, key="db_storage_gb",
            )
        with d2:
            monthly_hours = st.number_input(
                "Monthly Usage Hours", min_value=1, max_value=744,
                value=int(st.session_state.get("db_hours", HOURS_PER_MONTH_DEFAULT)), step=10, key="db_hours",
            )
        with d3:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            st.button("Reset", on_click=_reset_db_filters, width="stretch")

    if engine == "All" or ha_mode == "All":
        st.info(
            "**Equivalence Note:** You are viewing mixed engines or availability modes. "
            "**Multi-AZ** deployments maintain a standby replica and cost roughly 2× Single-AZ."
        )

    filtered = filter_pricing_df(
        df, providers=providers, region=region, os_or_engine=engine, availability_mode=ha_mode
    )
    if filtered.empty:
        st.warning("No managed database instances match your selection. Try setting Availability = **All** or Region = **All**.")
        return

    rows = []
    for _, r in filtered.iterrows():
        bd = calculate_database_cost(
            hourly_price=float(r["price"]),
            monthly_hours=monthly_hours,
            storage_gb=storage_gb,
            storage_price_per_gb=float(r.get("storage_addon_per_gb") or 0.0),
        )
        rows.append({
            "provider": r["provider"],
            "service_name": r["service_name"],
            "sku_or_instance": r["sku_or_instance"],
            "os_or_engine": r["os_or_engine"],
            "vcpu": int(r["vcpu"]),
            "ram_gb": r["ram_gb"],
            "availability_mode": r["availability_mode"],
            "region_code": r["region_code"],
            "hourly_usd": float(r["price"]),
            "monthly_compute_usd": bd.monthly_compute_cost,
            "monthly_storage_usd": bd.monthly_storage_cost,
            "monthly_total_usd": bd.monthly_total_cost,
            "assumptions": r.get("assumptions", ""),
            "features": r.get("features", ""),
            "source_name": r["source_name"],
            "data_status": r["data_status"],
        })

    result_df = pd.DataFrame(rows).sort_values("monthly_total_usd").reset_index(drop=True)
    result_df["label"] = result_df["provider"] + " · " + result_df["sku_or_instance"] + " (" + result_df["availability_mode"] + ")"

    st.session_state["last_comparison"] = {
        "category": "Database",
        "df": result_df,
        "requirements": {
            "Providers": ", ".join(providers),
            "Engine": engine,
            "Availability": ha_mode,
            "Region": region,
            "Allocated Storage": f"{storage_gb} GB SSD",
            "Monthly Hours": f"{monthly_hours} hours/month",
        },
        "recommendation": (
            f"Lowest estimated database option: {result_df.iloc[0]['provider']} "
            f"{result_df.iloc[0]['service_name']} ({result_df.iloc[0]['sku_or_instance']}) at "
            f"{format_currency(result_df.iloc[0]['monthly_total_usd'], currency, fx.usd_to_inr)}/mo."
        ),
        "sources": sorted(result_df["source_name"].unique().tolist()),
        "assumptions": [
            "Automated backup allowances vary by provider (e.g., AWS/Azure include backup equal to DB storage; GCP bills backup storage separately).",
            "Read replicas, IOPS upgrades, cross-region failover, and outbound egress are excluded.",
        ],
    }

    best = result_df.iloc[0]
    st.markdown(
        f"""
        <div class="rec-card">
            <div class="rec-title">Lowest-Cost Matching Managed Database</div>
            <div class="rec-heading">{best['provider']} · {best['service_name']} ({best['sku_or_instance']})</div>
            <div style="color:#334155;font-size:0.9rem;">
                {best['os_or_engine']} · {best['vcpu']} vCPU / {best['ram_gb']:g} GiB RAM · {best['availability_mode']} · {best['region_code']}
                &nbsp;|&nbsp; Estimated Total: <b>{format_currency(best['monthly_total_usd'], currency, fx.usd_to_inr)}/mo</b>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    plot_df = result_df.head(12).copy()
    plot_df["tot_disp"] = plot_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))
    fig = px.bar(
        plot_df, x="label", y="tot_disp", color="provider",
        color_discrete_map=PROVIDER_COLORS, text_auto=".2f",
        labels={"label": "Database Configuration", "tot_disp": f"Total Monthly ({sym})"},
    )
    style_plotly_fig(fig, "Estimated Monthly Managed Database Cost (Instance + SSD Storage)", f"Monthly ({sym})", height=360)
    fig.update_xaxes(tickangle=-25)
    st.plotly_chart(fig, width="stretch")

    st.subheader("Database Comparison Table")
    disp = pd.DataFrame({
        "Provider": result_df["provider"],
        "Service": result_df["service_name"],
        "SKU": result_df["sku_or_instance"],
        "Engine": result_df["os_or_engine"],
        "vCPU": result_df["vcpu"],
        "RAM (GiB)": result_df["ram_gb"],
        "HA Mode": result_df["availability_mode"],
        "Region": result_df["region_code"],
        f"Instance/mo ({sym})": result_df["monthly_compute_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"SSD Storage/mo ({sym})": result_df["monthly_storage_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"Total/mo ({sym})": result_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        "Backup & Assumptions": result_df["assumptions"],
        "Status": result_df["data_status"],
    })
    st.dataframe(disp, width="stretch", hide_index=True)

    render_glossary_expander()
