"""
Reusable UI components and Plotly chart styling helpers.
Ensures a cohesive SaaS look across every page in the platform.
"""

from __future__ import annotations

import html
from typing import Optional

import plotly.graph_objects as go
import streamlit as st

from utils.config import PROVIDER_COLORS, PROVIDERS, STYLES_PATH, TOOLTIPS


def load_css() -> None:
    """Inject the custom SaaS stylesheet into Streamlit."""
    if STYLES_PATH.exists():
        css = STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, badge_text: Optional[str] = None) -> None:
    """Render a consistent header block at the top of each module page."""
    badge_html = ""
    if badge_text:
        cls = "badge-api" if "API" in badge_text else ("badge-verified" if "Verified" in badge_text else "badge-sample")
        badge_html = f'<span class="{cls}" style="margin-left:10px;vertical-align:middle;">{html.escape(badge_text)}</span>'
    st.markdown(
        f"""
        <div class="page-header">
            <h1>{html.escape(title)}{badge_html}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, subtext: str = "") -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{html.escape(label)}</div>
            <div class="kpi-value">{html.escape(value)}</div>
            <div class="kpi-sub">{html.escape(subtext)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_provider_card(provider_code: str, record_count: int, api_count: int) -> None:
    info = PROVIDERS[provider_code]
    cls = provider_code.lower()
    if api_count > 0:
        status_badge = f'<span class="badge-api">{api_count} Live API</span>'
    else:
        status_badge = '<span class="badge-sample">Reference Data</span>'

    st.markdown(
        f"""
        <div class="provider-card {cls}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <p class="provider-name">{html.escape(info['full_name'])}</p>
                {status_badge}
            </div>
            <div class="provider-meta">
                <b>{record_count}</b> pricing records tracked across Compute, Storage, and Database.
            </div>
            <div class="provider-chip-row">
                <span class="chip">{html.escape(info['compute_service'])}</span>
                <span class="chip">{html.escape(info['storage_service'])}</span>
                <span class="chip">{html.escape(info['database_service'])}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge_html(status: str) -> str:
    if status == "API Retrieved":
        return '<span class="badge-api">API Retrieved</span>'
    if status == "Manually Verified":
        return '<span class="badge-verified">Manually Verified</span>'
    return '<span class="badge-sample">Sample Reference</span>'


def render_data_transparency_banner(api_count: int, sample_count: int, last_updated: str) -> None:
    """Clearly inform users about live API vs reference baseline pricing."""
    if api_count > 0 and sample_count > 0:
        st.info(
            f"**Data Transparency:** Showing **{api_count} live API-retrieved** price records "
            f"alongside **{sample_count} Sample Reference** records (used where live API keys "
            f"or region offers are unavailable). Last update: `{last_updated}`."
        )
    elif api_count > 0:
        st.success(
            f"**Live Pricing Active:** All **{api_count}** records were retrieved directly from "
            f"official cloud pricing APIs. Last update: `{last_updated}`."
        )
    else:
        st.warning(
            f"**Reference Dataset Active:** Currently showing **{sample_count} Sample Reference** "
            f"records (no live API sync run yet). Open **Pricing Information** to sync live "
            f"prices from official Azure/AWS endpoints. Last loaded: `{last_updated}`."
        )


def render_glossary_expander() -> None:
    """Beginner-friendly glossary explaining cloud computing terms used on the page."""
    with st.expander("Cloud Terms Explained (Beginner Glossary)", expanded=False):
        cols = st.columns(2)
        items = list(TOOLTIPS.items())
        for idx, (term, definition) in enumerate(items):
            with cols[idx % 2]:
                st.markdown(f"**{term}:** {definition}")


def style_plotly_fig(fig: go.Figure, title: str = "", y_title: str = "", height: int = 360) -> go.Figure:
    """Apply clean SaaS styling consistently to every Plotly chart."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#0F172A", family="Inter, sans-serif"), x=0.01),
        height=height,
        margin=dict(l=18, r=18, t=48 if title else 24, b=28),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", color="#334155", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, title_text=""),
        xaxis=dict(showgrid=False, linecolor="#CBD5E1"),
        yaxis=dict(showgrid=True, gridcolor="#F1F5F9", zerolinecolor="#CBD5E1", title=y_title),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#FFFFFF", font_size=12),
    )
    return fig


def get_provider_color(provider_code: str) -> str:
    return PROVIDER_COLORS.get(provider_code, "#64748B")
