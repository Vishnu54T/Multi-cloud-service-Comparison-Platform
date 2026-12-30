"""
Module 5 - Pricing Information & Live API Integration Center
Allows users to sync real pricing from Azure Retail Prices API,
AWS S3 Bulk Price List API, and Google Cloud Billing Catalog API (with key).
Shows complete data transparency, sources, update logs, and credential setup guide.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data.seed_data import seed_baseline_data
from database.db_manager import DatabaseManager
from services.aws_service import sync_all_aws_prices
from services.azure_service import sync_all_azure_prices
from services.fx_service import ExchangeRateInfo
from services.gcp_service import is_gcp_configured, sync_all_gcp_prices
from utils.ui_components import render_kpi_card, render_page_header


def render_pricing(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Pricing Information & Live API Sync",
        "Manage official cloud pricing API integrations, inspect data provenance, and audit update history.",
    )

    summary = db.get_dashboard_summary()
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Live API Records", str(summary["api_live_count"]), "Directly fetched from APIs")
    with k2:
        render_kpi_card("Manually Verified", str(summary["verified_count"]), "Checked against official list")
    with k3:
        render_kpi_card("Sample Reference", str(summary["sample_count"]), "Offline learning baseline")
    with k4:
        render_kpi_card(
            "USD → INR Rate",
            f"₹{fx.usd_to_inr:.2f}",
            "Live FX API" if fx.is_live else "Cached Fallback",
        )

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # Sync Buttons Panel
    st.subheader("Live Cloud Pricing Sync")
    sc1, sc2, sc3, sc4 = st.columns(4)

    with sc1:
        with st.container(border=True):
            st.markdown("**Microsoft Azure**")
            st.caption("Azure Retail Prices API\n(No API key required)")
            if st.button("Sync Azure Live Prices", width="stretch", type="primary"):
                with st.spinner("Querying Azure Retail Prices API (VMs, Blob, MySQL/PostgreSQL)..."):
                    res = sync_all_azure_prices(db)
                for cat, info in res.items():
                    if info["saved"] > 0:
                        st.success(f"{cat}: {info['message']}")
                    else:
                        st.warning(f"{cat}: {info['message']}")

    with sc2:
        with st.container(border=True):
            st.markdown("**Amazon Web Services**")
            st.caption("AWS Bulk JSON (S3 Live)\n(No credentials required)")
            if st.button("Sync AWS S3 Live Prices", width="stretch"):
                with st.spinner("Fetching official AWS S3 regional JSON offers..."):
                    res = sync_all_aws_prices(db)
                if res["Storage"]["saved"] > 0:
                    st.success(res["Storage"]["message"])
                else:
                    st.warning(res["Storage"]["message"])
                st.info(res["Compute"]["message"])

    with sc3:
        with st.container(border=True):
            st.markdown("**Google Cloud Platform**")
            key_state = "API Key Detected" if is_gcp_configured() else "API Key Not Set"
            st.caption(f"Cloud Billing Catalog API\n({key_state})")
            if st.button("Sync GCP Live Prices", width="stretch"):
                with st.spinner("Contacting Google Cloud Billing Catalog API..."):
                    res = sync_all_gcp_prices(db)
                if res["Storage"]["saved"] > 0:
                    st.success(res["Storage"]["message"])
                else:
                    st.info(res["Storage"]["message"])

    with sc4:
        with st.container(border=True):
            st.markdown("**Baseline Reference**")
            st.caption("Restore missing sample CSV rows (preserves live API data).")
            if st.button("Reload Reference CSVs", width="stretch"):
                counts = seed_baseline_data(db, force=True)
                st.success(f"Synced reference CSVs: {counts}")

    # Exchange Rate Source Note
    st.caption(f"**Currency Conversion Source:** {fx.source} · Last updated: `{fx.updated_at}`")

    # Setup guide for GCP & AWS optional credentials
    with st.expander("How to Configure Optional Live API Credentials (Secure Setup)", expanded=False):
        st.markdown(
            """
            #### 1. Google Cloud Billing Catalog API (`GCP_API_KEY`)
            1. Open the [Google Cloud Console](https://console.cloud.google.com/).
            2. Create or select a project and enable **Cloud Billing API**.
            3. Go to **APIs & Services → Credentials → Create Credentials → API key**.
            4. Restrict the key to **Cloud Billing API** for security.
            5. Store the key securely in `.env` (local) or `.streamlit/secrets.toml` (Streamlit Cloud):
            ```toml
            GCP_API_KEY = "your-restricted-api-key-here"
            ```
            *(Never commit `.env` or `secrets.toml` to GitHub!)*

            #### 2. AWS EC2 & RDS Live Pricing (`boto3` Optional)
            - AWS **S3** regional offer files are ~0.5 MB and already sync live **without credentials**.
            - AWS **EC2** and **RDS** regional JSON offer files are 30–300+ MB, so interactive web sync keeps the clearly labeled baseline dataset. For live automated EC2/RDS pulls, configure an IAM user with `pricing:GetProducts` permission and run a scheduled offline script.

            #### 3. Microsoft Azure
            - **Zero setup required.** The official Azure Retail Prices API (`https://prices.azure.com/api/retail/prices`) is public and unauthenticated.
            """
        )

    # Full Pricing Sources Table
    st.subheader("Registered Pricing Sources")
    sources_df = db.get_pricing_sources()
    st.dataframe(
        sources_df.rename(columns={
            "source_key": "Key",
            "provider_code": "Provider",
            "source_name": "Source Name",
            "source_url": "Endpoint URL",
            "auth_required": "Auth Required",
            "notes": "Notes",
        }),
        width="stretch",
        hide_index=True,
    )

    # Audit History
    st.subheader("Pricing Sync Audit History")
    hist_df = db.get_update_history(limit=25)
    if hist_df.empty:
        st.info("No update history logged yet.")
    else:
        st.dataframe(hist_df, width="stretch", hide_index=True)

    # Inspect Raw Database Records with Data Status Filter
    st.subheader("Browse Stored Pricing Records")
    status_filter = st.selectbox("Filter by Data Status", ["All", "API Retrieved", "Manually Verified", "Sample Reference"])
    all_df = db.get_pricing_dataframe()
    if status_filter != "All":
        all_df = all_df[all_df["data_status"] == status_filter]
    st.caption(f"Showing **{len(all_df)}** records.")
    st.dataframe(
        all_df[["provider", "category", "service_name", "sku_or_instance", "region_code", "price", "currency", "billing_unit", "data_status", "source_name", "retrieval_date"]],
        width="stretch",
        hide_index=True,
    )
