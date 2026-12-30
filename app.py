"""
Multi-Cloud Service Comparison Platform - Main Application Entry Point

Run locally with:
    py -m streamlit run app.py

This file handles:
- Page configuration & custom SaaS theme loading
- Loading `.env` securely (if present)
- Safe SQLite initialization & baseline dataset seeding
- Cached live USD -> INR exchange rate lookup
- Clean custom sidebar navigation to all 9 application modules
"""

from __future__ import annotations

import logging

import streamlit as st
from dotenv import load_dotenv

from data.seed_data import seed_baseline_data
from database.db_manager import DatabaseManager
from services.fx_service import ExchangeRateInfo, fetch_usd_to_inr
from utils.config import APP_NAME, APP_VERSION
from utils.ui_components import load_css
from views.about import render_about
from views.compute import render_compute
from views.cost_calculator import render_cost_calculator
from views.dashboard import render_dashboard
from views.database import render_database
from views.pricing import render_pricing
from views.recommendations import render_recommendations
from views.reports import render_reports
from views.storage import render_storage

# Load optional environment variables from .env (never commit secrets!)
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

st.set_page_config(
    page_title="Multi-Cloud Service Comparison Platform",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_ITEMS = [
    ("Dashboard", "🏠"),
    ("Compute Comparison", "🖥️"),
    ("Storage Comparison", "💾"),
    ("Database Comparison", "🗄️"),
    ("Cloud Cost Calculator", "🧮"),
    ("Cloud Recommendations", "✨"),
    ("Pricing Information", "🔄"),
    ("Reports", "📄"),
    ("About Project", "ℹ️"),
]


@st.cache_resource(show_spinner=False)
def get_db_manager() -> DatabaseManager:
    """Create and seed SQLite database once per server session."""
    db = DatabaseManager()
    seed_baseline_data(db, force=False)
    return db


@st.cache_data(ttl=3600, show_spinner=False)
def get_fx_rate() -> ExchangeRateInfo:
    """Cache live USD->INR exchange rate for 1 hour to minimize external calls."""
    return fetch_usd_to_inr()


def main() -> None:
    load_css()
    db = get_db_manager()
    fx = get_fx_rate()

    if "nav_page" not in st.session_state:
        st.session_state["nav_page"] = "Dashboard"

    # ---------------- Custom Navy SaaS Sidebar ----------------
    with st.sidebar:
        st.markdown(
            f"""
            <div class="brand-box">
                <div class="brand-title">☁️ {APP_NAME}</div>
                <div class="brand-sub">AWS · Azure · GCP Analytics</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Navigation buttons with active state highlight
        for page_name, icon in NAV_ITEMS:
            is_active = st.session_state["nav_page"] == page_name
            if st.button(
                f"{icon}  {page_name}",
                key=f"nav_{page_name}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                st.session_state["nav_page"] = page_name
                st.rerun()

        st.markdown("<hr style='border-color:rgba(148,163,184,0.2);margin:14px 0;'>", unsafe_allow_html=True)

        currency = st.selectbox(
            "Display Currency",
            ["USD", "INR"],
            index=0,
            key="display_currency",
            help="Source prices are stored in USD. INR uses live ExchangeRate-API (or labeled cached fallback).",
        )

        fx_label = "Live FX" if fx.is_live else "Cached FX"
        st.markdown(
            f"""
            <div style="font-size:0.75rem;color:#94A3B8;margin-top:6px;line-height:1.45;">
                1 USD = <b style="color:#E2E8F0;">₹{fx.usd_to_inr:.2f}</b> ({fx_label})<br/>
                Version <b style="color:#E2E8F0;">v{APP_VERSION}</b>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ---------------- Render Active Page ----------------
    page = st.session_state["nav_page"]
    try:
        if page == "Dashboard":
            render_dashboard(db, currency, fx)
        elif page == "Compute Comparison":
            render_compute(db, currency, fx)
        elif page == "Storage Comparison":
            render_storage(db, currency, fx)
        elif page == "Database Comparison":
            render_database(db, currency, fx)
        elif page == "Cloud Cost Calculator":
            render_cost_calculator(db, currency, fx)
        elif page == "Cloud Recommendations":
            render_recommendations(db, currency, fx)
        elif page == "Pricing Information":
            render_pricing(db, currency, fx)
        elif page == "Reports":
            render_reports(db, currency, fx)
        elif page == "About Project":
            render_about()
        else:
            render_dashboard(db, currency, fx)
    except Exception as exc:
        logging.exception("Error rendering page '%s': %s", page, exc)
        st.error(
            f"Something went wrong while loading **{page}**. "
            f"Details: `{exc}`. Please try refreshing or resetting filters."
        )


if __name__ == "__main__":
    main()
