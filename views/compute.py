"""
Module 2 - Compute Service Comparison
Compares Amazon EC2, Azure Virtual Machines, and Google Compute Engine.
Only compares compatible configurations; shows closest matches if exact spec is absent.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, convert_amount, currency_symbol, format_currency
from utils.config import HOURS_PER_MONTH_DEFAULT, PROVIDER_COLORS, REGIONS, TOOLTIPS
from utils.cost_calculator import calculate_compute_cost
from utils.filters import filter_pricing_df, find_closest_matches
from utils.ui_components import render_glossary_expander, render_page_header, style_plotly_fig


def _reset_compute_filters() -> None:
    st.session_state["cmp_providers"] = ["AWS", "Azure", "GCP"]
    st.session_state["cmp_region"] = "US East"
    st.session_state["cmp_os"] = "Linux"
    st.session_state["cmp_vcpu"] = "All"
    st.session_state["cmp_ram"] = "All"
    st.session_state["cmp_hours"] = HOURS_PER_MONTH_DEFAULT
    st.session_state["cmp_storage_gb"] = 50
    st.session_state["cmp_budget_usd"] = 100.0


def render_compute(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Compute Service Comparison",
        "Side-by-side comparison of Amazon EC2, Azure Virtual Machines, and Google Compute Engine.",
    )

    df = db.get_pricing_dataframe("Compute")
    if df.empty:
        st.warning("No compute pricing records found. Check the Pricing Information page.")
        return

    sym = currency_symbol(currency)
    region_options = ["All"] + list(REGIONS.keys())
    vcpu_options = ["All"] + sorted(int(v) for v in df["vcpu"].unique() if v > 0)
    ram_options = ["All"] + sorted(int(r) for r in df["ram_gb"].unique() if r > 0)

    # Filter Panel
    with st.container(border=True):
        st.markdown("#### Filter & Usage Configuration")
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            providers = st.multiselect(
                "Cloud Providers",
                ["AWS", "Azure", "GCP"],
                default=st.session_state.get("cmp_providers", ["AWS", "Azure", "GCP"]),
                key="cmp_providers",
            )
        with f2:
            region = st.selectbox(
                "Region",
                region_options,
                index=region_options.index(st.session_state.get("cmp_region", "US East"))
                if st.session_state.get("cmp_region", "US East") in region_options else 0,
                key="cmp_region",
                help=TOOLTIPS["Region"],
            )
        with f3:
            os_choice = st.selectbox(
                "Operating System",
                ["Linux", "Windows", "All"],
                key="cmp_os",
            )
        with f4:
            vcpu_choice = st.selectbox(
                "Exact vCPU",
                vcpu_options,
                key="cmp_vcpu",
                help=TOOLTIPS["vCPU"],
            )

        g1, g2, g3, g4, g5 = st.columns([1, 1, 1, 1, 0.7])
        with g1:
            ram_choice = st.selectbox(
                "Exact RAM (GiB)",
                ram_options,
                key="cmp_ram",
                help=TOOLTIPS["RAM"],
            )
        with g2:
            monthly_hours = st.number_input(
                "Monthly Usage Hours",
                min_value=1,
                max_value=744,
                value=int(st.session_state.get("cmp_hours", HOURS_PER_MONTH_DEFAULT)),
                step=10,
                key="cmp_hours",
                help="730 hours = 24/7 full month average.",
            )
        with g3:
            storage_gb = st.number_input(
                "OS / Block Storage (GB)",
                min_value=0,
                max_value=10000,
                value=int(st.session_state.get("cmp_storage_gb", 50)),
                step=10,
                key="cmp_storage_gb",
            )
        with g4:
            budget_usd = st.number_input(
                "Monthly Budget (USD)",
                min_value=1.0,
                max_value=50000.0,
                value=float(st.session_state.get("cmp_budget_usd", 100.0)),
                step=10.0,
                key="cmp_budget_usd",
            )
        with g5:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            st.button("Reset", on_click=_reset_compute_filters, width="stretch")

    # Filter compatible records
    filtered = filter_pricing_df(
        df,
        providers=providers,
        region=region,
        os_or_engine=os_choice,
        min_vcpu=None if vcpu_choice == "All" else float(vcpu_choice),
        max_vcpu=None if vcpu_choice == "All" else float(vcpu_choice),
        min_ram=None if ram_choice == "All" else float(ram_choice),
        max_ram=None if ram_choice == "All" else float(ram_choice),
    )

    is_closest_fallback = False
    if filtered.empty and (vcpu_choice != "All" or ram_choice != "All"):
        # Fallback to closest matching configuration in selected provider/region/OS
        base_pool = filter_pricing_df(df, providers=providers, region=region, os_or_engine=os_choice)
        if not base_pool.empty:
            t_cpu = float(vcpu_choice) if vcpu_choice != "All" else float(base_pool["vcpu"].median())
            t_ram = float(ram_choice) if ram_choice != "All" else float(base_pool["ram_gb"].median())
            filtered = find_closest_matches(base_pool, t_cpu, t_ram, limit=8)
            is_closest_fallback = True
            st.warning(
                f"No exact match found for **{vcpu_choice} vCPU / {ram_choice} GiB RAM** "
                f"in **{region}** ({os_choice}). Showing the **closest matching configurations** "
                f"with their exact spec differences explained below."
            )

    if filtered.empty:
        st.warning("No compute instances match the selected filters. Try clicking **Reset** or choosing Region = **All**.")
        return

    # Compute full monthly cost breakdown per row
    rows = []
    for _, r in filtered.iterrows():
        bd = calculate_compute_cost(
            hourly_price=float(r["price"]),
            monthly_hours=monthly_hours,
            storage_gb=storage_gb,
            storage_price_per_gb=float(r.get("storage_addon_per_gb") or 0.0),
            budget_usd=budget_usd,
        )
        rows.append({
            "provider": r["provider"],
            "service_name": r["service_name"],
            "sku_or_instance": r["sku_or_instance"],
            "vcpu": int(r["vcpu"]),
            "ram_gb": r["ram_gb"],
            "os_or_engine": r["os_or_engine"],
            "region_code": r["region_code"],
            "provider_region": r["provider_region"],
            "pricing_model": r["pricing_model"],
            "hourly_usd": float(r["price"]),
            "monthly_compute_usd": bd.monthly_compute_cost,
            "monthly_storage_usd": bd.monthly_storage_cost,
            "monthly_total_usd": bd.monthly_total_cost,
            "budget_status": "Within Budget" if bd.within_budget else "Over Budget",
            "budget_remaining_usd": bd.budget_remaining,
            "storage_rate_gb": float(r.get("storage_addon_per_gb") or 0.0),
            "source_name": r["source_name"],
            "retrieval_date": r["retrieval_date"],
            "data_status": r["data_status"],
            "spec_difference": r.get("spec_difference", "Exact match"),
            "assumptions": r.get("assumptions", ""),
        })

    result_df = pd.DataFrame(rows).sort_values("monthly_total_usd").reset_index(drop=True)
    result_df["label"] = result_df["provider"] + " · " + result_df["sku_or_instance"] + " (" + result_df["region_code"] + ")"

    # Save last comparison in session_state for the Reports module
    st.session_state["last_comparison"] = {
        "category": "Compute",
        "df": result_df,
        "requirements": {
            "Providers": ", ".join(providers),
            "Region": region,
            "Operating System": os_choice,
            "vCPU / RAM": f"{vcpu_choice} vCPU / {ram_choice} GiB RAM",
            "Monthly Usage": f"{monthly_hours} hours/month",
            "Attached Block Storage": f"{storage_gb} GB",
            "Monthly Budget": format_currency(budget_usd, currency, fx.usd_to_inr),
        },
        "recommendation": (
            f"Lowest estimated matching option: {result_df.iloc[0]['provider']} "
            f"{result_df.iloc[0]['sku_or_instance']} at "
            f"{format_currency(result_df.iloc[0]['monthly_total_usd'], currency, fx.usd_to_inr)}/mo "
            f"({result_df.iloc[0]['budget_status']})."
        ),
        "sources": sorted(result_df["source_name"].unique().tolist()),
        "assumptions": [
            f"Compute calculated at {monthly_hours} hrs/month (On-Demand pricing).",
            f"Optional OS/block storage calculated at {storage_gb} GB using each provider's regional SSD rate.",
            "Outbound internet egress, snapshots, load balancers, static IPs, and taxes/GST are excluded.",
        ],
    }

    # Suitable Service Recommendation Callout
    best = result_df.iloc[0]
    status_pill = "badge-api" if best["data_status"] == "API Retrieved" else "badge-sample"
    st.markdown(
        f"""
        <div class="rec-card">
            <div class="rec-title">Lowest-Cost {'Closest Match' if is_closest_fallback else 'Compatible Compute Option'}
                &nbsp;<span class="{status_pill}">{best['data_status']}</span>
            </div>
            <div class="rec-heading">{best['provider']} · {best['service_name']} ({best['sku_or_instance']})</div>
            <div style="color:#334155;font-size:0.9rem;">
                <b>{best['vcpu']} vCPU / {best['ram_gb']:g} GiB RAM</b> · {best['os_or_engine']} · {best['region_code']}
                &nbsp;|&nbsp; Estimated Total: <b>{format_currency(best['monthly_total_usd'], currency, fx.usd_to_inr)}/mo</b>
                &nbsp;|&nbsp; Budget Status: <b>{best['budget_status']}</b>
                ({format_currency(best['budget_remaining_usd'], currency, fx.usd_to_inr)} remaining)
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Save This Comparison to Dashboard History"):
        db.log_comparison(
            category="Compute",
            summary=f"{os_choice}, {vcpu_choice} vCPU/{ram_choice} GB, {monthly_hours}h, {storage_gb}GB disk",
            region_code=region,
            budget_usd=budget_usd,
            best_provider=str(best["provider"]),
            best_service=str(best["sku_or_instance"]),
            estimated_monthly_usd=float(best["monthly_total_usd"]),
        )
        st.success("Saved to Dashboard recent comparison activity!")

    # Interactive Visualizations
    c1, c2 = st.columns([1.25, 1.0])
    plot_df = result_df.head(12).copy()
    plot_df["compute_disp"] = plot_df["monthly_compute_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))
    plot_df["storage_disp"] = plot_df["monthly_storage_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))
    plot_df["total_disp"] = plot_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2))

    with c1:
        fig_total = px.bar(
            plot_df,
            x="label",
            y="total_disp",
            color="provider",
            color_discrete_map=PROVIDER_COLORS,
            text_auto=".2f",
            labels={"label": "Instance", "total_disp": f"Total Monthly ({sym})", "provider": "Provider"},
        )
        budget_line = convert_amount(budget_usd, currency, fx.usd_to_inr)
        fig_total.add_hline(
            y=budget_line,
            line_dash="dash",
            line_color="#DC2626",
            annotation_text=f"Budget ({sym}{budget_line:,.0f})",
            annotation_position="top right",
        )
        style_plotly_fig(fig_total, "Total Estimated Monthly Cost vs Budget", f"Est. Monthly ({sym})", height=380)
        fig_total.update_xaxes(tickangle=-25)
        st.plotly_chart(fig_total, width="stretch")

    with c2:
        melt_df = plot_df.melt(
            id_vars=["label"],
            value_vars=["compute_disp", "storage_disp"],
            var_name="Component",
            value_name="Cost",
        )
        melt_df["Component"] = melt_df["Component"].map({
            "compute_disp": "Compute Cost",
            "storage_disp": "Block Storage Cost",
        })
        fig_stack = px.bar(
            melt_df,
            x="label",
            y="Cost",
            color="Component",
            barmode="stack",
            color_discrete_map={"Compute Cost": "#2563EB", "Block Storage Cost": "#94A3B8"},
            labels={"label": "Instance", "Cost": f"Cost ({sym})"},
        )
        style_plotly_fig(fig_stack, "Cost Breakdown: Compute vs Storage", f"Cost ({sym})", height=380)
        fig_stack.update_xaxes(tickangle=-25)
        st.plotly_chart(fig_stack, width="stretch")

    # Detailed Table
    st.subheader("Detailed Compute Comparison Table")
    disp = pd.DataFrame({
        "Provider": result_df["provider"],
        "Service": result_df["service_name"],
        "Instance": result_df["sku_or_instance"],
        "vCPU": result_df["vcpu"],
        "RAM (GiB)": result_df["ram_gb"],
        "OS": result_df["os_or_engine"],
        "Region": result_df["region_code"],
        "Spec Match": result_df["spec_difference"],
        f"Hourly ({sym})": result_df["hourly_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 4)),
        f"Compute/mo ({sym})": result_df["monthly_compute_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"Storage/mo ({sym})": result_df["monthly_storage_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        f"Total/mo ({sym})": result_df["monthly_total_usd"].apply(lambda x: round(convert_amount(x, currency, fx.usd_to_inr), 2)),
        "Budget": result_df["budget_status"],
        "Status": result_df["data_status"],
        "Source": result_df["source_name"],
        "Retrieved": result_df["retrieval_date"],
    })
    st.dataframe(disp, width="stretch", hide_index=True)

    st.caption(
        "Note: Base VM prices do NOT include outbound internet egress, load balancers, snapshots, or GST/taxes. "
        "Block storage rates differ slightly by region and provider."
    )
    render_glossary_expander()
