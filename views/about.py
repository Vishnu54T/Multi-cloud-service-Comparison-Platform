"""
Module 9 - About Project
Beginner-friendly explanation of architecture, tech stack, formulas, API status, and limitations.
"""

from __future__ import annotations

import streamlit as st

from utils.config import APP_VERSION
from utils.ui_components import render_page_header


def render_about() -> None:
    render_page_header(
        "About This Project",
        f"Multi-Cloud Service Comparison Platform v{APP_VERSION} · B.Tech Computer Science Engineering (Cloud Technologies)",
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            """
            <div class="info-panel">
                <h4>Project Objective</h4>
                <p>Help students, developers, and small teams compare core cloud services across
                <b>Amazon Web Services (AWS)</b>, <b>Microsoft Azure</b>, and <b>Google Cloud Platform (GCP)</b>
                using transparent pricing sources, accurate cost estimation formulas, and strict
                rule-based recommendations.</p>
            </div>
            <div class="info-panel">
                <h4>Technology Stack</h4>
                <ul>
                    <li><b>Frontend & UI:</b> Streamlit + Custom CSS + Plotly</li>
                    <li><b>Backend & Processing:</b> Modular Python 3.12, Pandas, NumPy</li>
                    <li><b>Database:</b> SQLite (7 normalized tables with duplicate protection)</li>
                    <li><b>Live APIs:</b> Azure Retail Prices API, AWS S3 Bulk Price List API,
                        Google Cloud Billing Catalog API (key optional), ExchangeRate-API (USD→INR)</li>
                    <li><b>Reports & Testing:</b> ReportLab (PDF), Pandas (CSV), Pytest</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c2:
        st.markdown(
            """
            <div class="info-panel">
                <h4>Cost Calculation Formulas</h4>
                <ul>
                    <li><b>Compute:</b> (Hourly VM Price × Usage Hours) + (Block Storage GB × Regional SSD Rate) + Additional</li>
                    <li><b>Storage:</b> (Storage GB × Price/GB-mo) + (Retrieval GB × Retrieval Fee/GB) + Additional</li>
                    <li><b>Database:</b> (Hourly DB Price × Usage Hours) + (Allocated SSD GB × DB Storage Rate) + Additional</li>
                </ul>
                <p><small>Default full month = <b>730 hours</b> (24 × 365 ÷ 12). Charges are never double-counted.</small></p>
            </div>
            <div class="info-panel">
                <h4>Known Limitations (Honest Disclosure)</h4>
                <ul>
                    <li><b>SQLite Persistence on Cloud:</b> On Streamlit Community Cloud, local SQLite resets when the container restarts. For permanent multi-user history, use a hosted DB (e.g., Supabase/PostgreSQL).</li>
                    <li><b>AWS EC2/RDS Bulk JSON Size:</b> Regional bulk files are 30–300+ MB; only compact AWS S3 offers (~0.5 MB) sync live without credentials.</li>
                    <li><b>GCP API Key Required:</b> Live GCP Billing Catalog sync requires setting <code>GCP_API_KEY</code> in secrets.</li>
                    <li><b>Cost ≠ Performance:</b> Recommendations optimize estimated On-Demand cost under mandatory specs, not real CPU/network benchmarks.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("Modular Project Architecture")
    st.code(
        """Multi_Cloud_Service_Comparison/
├── app.py                   # Entry point & custom SaaS sidebar navigation
├── .streamlit/config.toml   # Theme configuration
├── assets/styles.css        # Unified navy/blue/white SaaS design system
├── database/                # SQLite schema & duplicate-safe DatabaseManager
├── data/                    # Clearly labeled baseline CSVs & seed loader
├── services/                # Live Azure, AWS S3, GCP, and USD->INR FX API clients
├── utils/                   # Cost calculator, recommendation engine, filters, normalizer
├── views/                   # 9 Streamlit page modules (avoids auto-sidebar duplication)
├── reports/                 # Pandas CSV & ReportLab PDF generator with vector charts
└── tests/                   # Automated Pytest unit & integration tests""",
        language="text",
    )
