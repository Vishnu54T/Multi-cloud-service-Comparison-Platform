"""
Module 10 - Report Generation (CSV & PDF)
Exports the user's latest comparison OR a full catalog comparison report.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from database.db_manager import DatabaseManager
from reports.report_generator import generate_csv_bytes, generate_pdf_report
from services.fx_service import ExchangeRateInfo
from utils.ui_components import render_page_header


def render_reports(db: DatabaseManager, currency: str, fx: ExchangeRateInfo) -> None:
    render_page_header(
        "Reports & Export Center",
        "Download professional CSV datasets and formatted academic/business PDF comparison reports.",
    )

    last_cmp = st.session_state.get("last_comparison")

    if last_cmp:
        st.success(
            f"Ready to export your latest **{last_cmp['category']}** comparison "
            f"(**{len(last_cmp['df'])}** records)."
        )
        export_mode = st.radio(
            "Choose Report Scope",
            ["Latest Selected Comparison", "Full Cloud Catalog (Compute + Storage + Database)"],
            horizontal=True,
        )
    else:
        st.info(
            "You have not run a filtered comparison in this session yet. "
            "Exporting the **Full Cloud Catalog** below — or visit Compute/Storage/Database/Recommendations first to export a custom comparison."
        )
        export_mode = "Full Cloud Catalog (Compute + Storage + Database)"

    if export_mode == "Latest Selected Comparison" and last_cmp:
        report_df = last_cmp["df"].copy()
        category = last_cmp["category"]
        requirements = last_cmp["requirements"]
        recommendation = last_cmp["recommendation"]
        sources = last_cmp["sources"]
        assumptions = last_cmp["assumptions"]
    else:
        raw_df = db.get_pricing_dataframe()
        # Normalize monthly estimate column for unified PDF display
        raw_df["monthly_total_usd"] = raw_df.apply(
            lambda r: round(float(r["price"]) * 730, 2)
            if r["billing_unit"] == "per hour"
            else round(float(r["price"]) * 100, 2),
            axis=1,
        )
        report_df = raw_df.sort_values(["category", "monthly_total_usd"]).reset_index(drop=True)
        category = "Full Catalog Overview"
        requirements = {
            "Providers": "AWS, Microsoft Azure, Google Cloud Platform",
            "Categories": "Compute (730h/mo), Storage (100 GB/mo), Database (730h/mo)",
            "Display Currency": f"{currency} (USD→INR = {fx.usd_to_inr:.2f})",
            "Total Records": str(len(report_df)),
        }
        recommendation = (
            "This report summarizes all pricing records currently stored in the SQLite database. "
            "Use the Compute, Storage, Database, or Recommendation modules for requirement-matched comparisons."
        )
        sources = sorted(report_df["source_name"].unique().tolist()) if not report_df.empty else []
        assumptions = [
            "Hourly Compute/Database prices are annualized to 730 hours/month (instance cost only).",
            "Object Storage prices are illustrated for 100 GB/month capacity (retrieval fees excluded).",
            "Live API Retrieved and Sample Reference records are explicitly labeled in the Data Status column.",
            "Outbound egress, load balancers, backups beyond free tier, and taxes/GST are excluded.",
        ]

    st.subheader("Report Preview")
    st.dataframe(report_df.head(15), width="stretch", hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("<div class='info-panel'><h4>CSV Export (Spreadsheet / Pandas)</h4><p>Download all rows and columns as a UTF-8 CSV file for Excel or further analysis.</p></div>", unsafe_allow_html=True)
        csv_bytes = generate_csv_bytes(report_df)
        st.download_button(
            label="Download CSV Comparison Report",
            data=csv_bytes,
            file_name=f"cloud_comparison_{category.lower().replace(' ', '_')}.csv",
            mime="text/csv",
            width="stretch",
        )

    with c2:
        st.markdown("<div class='info-panel'><h4>PDF Export (Academic / Business Format)</h4><p>Includes requirements table, recommendation box, comparison table, vector bar chart, sources, and assumptions.</p></div>", unsafe_allow_html=True)
        pdf_bytes = generate_pdf_report(
            title=f"Multi-Cloud Comparison Report - {category}",
            category=category,
            requirements=requirements,
            comparison_df=report_df,
            recommendation_text=recommendation,
            sources=sources,
            assumptions=assumptions,
            currency=currency,
            usd_to_inr=fx.usd_to_inr,
        )
        st.download_button(
            label="Download PDF Comparison Report",
            data=pdf_bytes,
            file_name=f"cloud_comparison_{category.lower().replace(' ', '_')}.pdf",
            mime="application/pdf",
            width="stretch",
            type="primary",
        )
