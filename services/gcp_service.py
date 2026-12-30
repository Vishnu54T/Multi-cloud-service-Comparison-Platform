"""
Google Cloud Billing Catalog API Integration.

Official API Documentation:
    https://cloud.google.com/billing/docs/how-to/catalog-api

Endpoint:
    https://cloudbilling.googleapis.com/v1/services

Authentication:
    Requires a Google Cloud API key restricted to the "Cloud Billing API".
    Configure securely via environment variable `GCP_API_KEY` (in `.env`)
    OR in Streamlit secrets (`.streamlit/secrets.toml`).
    NEVER hardcode API keys in source code.

When no API key is configured, this module explains the exact setup steps
and leaves the clearly labeled baseline reference dataset intact.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

from utils.config import DATA_STATUS_API
from utils.data_normalizer import normalize_pricing_record, now_utc

logger = logging.getLogger(__name__)

GCP_SERVICES_URL = "https://cloudbilling.googleapis.com/v1/services"
DEFAULT_TIMEOUT = int(os.getenv("API_TIMEOUT_SECONDS", "15"))

# Well-known Google Cloud Billing Service IDs
GCP_SERVICE_IDS = {
    "Compute": "6F81-5844-456A",   # Compute Engine
    "Storage": "95FF-2EF5-5EA1",   # Cloud Storage
    "Database": "9662-B51E-5089",  # Cloud SQL
}


def get_gcp_api_key() -> str:
    """Safely read GCP_API_KEY from environment variables or Streamlit secrets."""
    key = os.getenv("GCP_API_KEY", "").strip()
    if key:
        return key
    try:
        import streamlit as st
        if "GCP_API_KEY" in st.secrets:
            return str(st.secrets["GCP_API_KEY"]).strip()
    except Exception:
        pass
    return ""


def is_gcp_configured() -> bool:
    return bool(get_gcp_api_key())


def fetch_gcp_service_skus(
    service_id: str,
    api_key: str,
    max_pages: int = 2,
    timeout: int = DEFAULT_TIMEOUT,
) -> List[Dict[str, Any]]:
    """Fetch paginated SKUs for a specific GCP Billing service ID."""
    url = f"{GCP_SERVICES_URL}/{service_id}/skus"
    skus: List[Dict[str, Any]] = []
    page_token: Optional[str] = None
    pages = 0

    while pages < max_pages:
        params: Dict[str, Any] = {"key": api_key, "currencyCode": "USD", "pageSize": 500}
        if page_token:
            params["pageToken"] = page_token
        resp = requests.get(url, params=params, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        skus.extend(data.get("skus", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
        pages += 1
    return skus


def _extract_unit_price_usd(sku: Dict[str, Any]) -> float:
    """Convert GCP PricingInfo Money (units + nanos) to float USD."""
    pricing_info = sku.get("pricingInfo", [])
    if not pricing_info:
        return 0.0
    expr = pricing_info[0].get("pricingExpression", {})
    tiers = expr.get("tieredRates", [])
    if not tiers:
        return 0.0
    # Prefer first non-zero tier when tier 0 is a free allowance
    for tier in tiers:
        unit_price = tier.get("unitPrice", {})
        units = float(unit_price.get("units", 0) or 0)
        nanos = float(unit_price.get("nanos", 0) or 0)
        val = units + nanos / 1e9
        if val > 0:
            return val
    return 0.0


def fetch_gcp_storage_prices(timeout: int = DEFAULT_TIMEOUT) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch live Google Cloud Storage standard/nearline/archive SKUs when API key is set."""
    api_key = get_gcp_api_key()
    if not api_key:
        return (
            [],
            "GCP_API_KEY not configured. Set GCP_API_KEY in .env or Streamlit secrets to enable live "
            "Google Cloud Billing Catalog API sync. Using clearly labeled Sample Reference data.",
        )

    retrieved_at = now_utc()
    try:
        skus = fetch_gcp_service_skus(GCP_SERVICE_IDS["Storage"], api_key, max_pages=3, timeout=timeout)
    except Exception as exc:
        return [], f"GCP Billing Catalog API request failed: {exc}"

    region_lookup = {
        "us-central1": "US East",
        "us-west1": "US West",
        "europe-west1": "Europe West",
        "asia-south1": "Asia Pacific - India",
        "asia-southeast1": "Asia Pacific - Singapore",
    }

    records: List[Dict[str, Any]] = []
    seen = set()
    for sku in skus:
        desc = str(sku.get("description", ""))
        regions = sku.get("serviceRegions", [])
        if len(regions) != 1 or regions[0] not in region_lookup:
            continue
        region = regions[0]
        std_region = region_lookup[region]

        if "Standard Storage" in desc and "Regional" not in desc and "Multi" not in desc:
            sku_label, norm_class, ret_fee, min_days = "Standard Regional", "Standard", 0.0, 0
        elif "Nearline Storage" in desc and "Multi" not in desc and "Dual" not in desc:
            sku_label, norm_class, ret_fee, min_days = "Nearline Regional", "Infrequent Access", 0.01, 30
        elif "Archive Storage" in desc and "Multi" not in desc and "Dual" not in desc:
            sku_label, norm_class, ret_fee, min_days = "Archive Regional", "Archive", 0.05, 365
        else:
            continue

        key = (region, sku_label)
        if key in seen:
            continue
        price = _extract_unit_price_usd(sku)
        if price <= 0 or price > 1.0:
            continue
        seen.add(key)

        records.append(
            normalize_pricing_record(
                provider_code="GCP",
                category="Storage",
                service_name="Google Cloud Storage",
                sku_or_instance=sku_label,
                region_code=std_region,
                provider_region=region,
                price=price,
                billing_unit="per GB/month",
                storage_type="Object Storage",
                storage_class=norm_class,
                os_or_engine="N/A",
                availability_mode="Regional",
                features=f"{desc} (GCP Billing Catalog API)",
                retrieval_price_per_gb=ret_fee,
                min_storage_days=min_days,
                assumptions=f"GCP SKU: {sku.get('skuId', '')}; operations & egress excluded.",
                source_key="gcp_billing_catalog",
                source_name="Google Cloud Billing Catalog API",
                source_url=f"{GCP_SERVICES_URL}/{GCP_SERVICE_IDS['Storage']}/skus",
                data_status=DATA_STATUS_API,
                retrieval_date=retrieved_at,
            )
        )

    if records:
        return records, f"Fetched {len(records)} live Google Cloud Storage SKU records."
    return [], "Connected to GCP Catalog API, but no matching regional storage SKUs were parsed."


def sync_all_gcp_prices(db) -> Dict[str, Any]:
    """Attempt GCP Billing Catalog API sync; gracefully fallback if key missing."""
    recs, msg = fetch_gcp_storage_prices()
    saved = db.upsert_pricing_records(recs) if recs else 0
    status = "Success" if saved > 0 else "Fallback"
    db.log_update_history("GCP", "Storage", "Google Cloud Billing Catalog API", status, saved, msg)
    if not is_gcp_configured():
        for cat in ("Compute", "Database"):
            db.log_update_history(
                "GCP", cat, "Google Cloud Billing Catalog API", "Fallback", 0,
                "GCP_API_KEY not configured; Sample Reference dataset retained."
            )
    return {
        "Storage": {"saved": saved, "status": status, "message": msg},
        "Compute": {
            "saved": 0,
            "status": "Fallback",
            "message": "GCP Compute Engine API SKU prices are split per-vCPU & per-RAM; configure GCP_API_KEY to extend live SKU assembly. Sample Reference dataset retained.",
        },
        "Database": {
            "saved": 0,
            "status": "Fallback",
            "message": "GCP Cloud SQL live sync requires GCP_API_KEY. Sample Reference dataset retained.",
        },
    }
