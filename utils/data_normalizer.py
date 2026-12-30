"""
Data normalization helpers to convert heterogeneous cloud API responses
(Azure, AWS, GCP) into one consistent dictionary format stored in SQLite.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from utils.config import DATA_STATUS_API, REGIONS


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def map_native_region_to_standard(provider: str, native_region: str) -> str:
    """Map provider-specific region code (e.g., 'eastus') to normalized name ('US East')."""
    native_lower = (native_region or "").strip().lower()
    for std_name, info in REGIONS.items():
        if info.get(provider, "").lower() == native_lower:
            return std_name
        if provider == "AWS" and info.get("aws_location", "").lower() == native_lower:
            return std_name
    return native_region


def normalize_pricing_record(
    *,
    provider_code: str,
    category: str,
    service_name: str,
    sku_or_instance: str,
    region_code: str,
    provider_region: str,
    price: float,
    billing_unit: str,
    source_key: str,
    source_name: str,
    source_url: str,
    data_status: str = DATA_STATUS_API,
    currency: str = "USD",
    pricing_model: str = "On-Demand",
    vcpu: float = 0.0,
    ram_gb: float = 0.0,
    storage_type: str = "",
    storage_class: str = "",
    os_or_engine: str = "N/A",
    availability_mode: str = "Single-AZ",
    features: str = "",
    retrieval_price_per_gb: float = 0.0,
    storage_addon_per_gb: float = 0.0,
    min_storage_days: int = 0,
    data_transfer_note: str = "Outbound internet egress billed separately",
    assumptions: str = "",
    retrieval_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a strictly typed normalized pricing record ready for SQLite upsert."""
    return {
        "provider_code": provider_code,
        "category": category,
        "service_name": service_name,
        "sku_or_instance": sku_or_instance,
        "region_code": region_code,
        "provider_region": provider_region,
        "vcpu": float(vcpu or 0),
        "ram_gb": float(ram_gb or 0),
        "storage_type": storage_type,
        "storage_class": storage_class,
        "os_or_engine": os_or_engine,
        "availability_mode": availability_mode,
        "features": features,
        "price": round(float(price), 6),
        "currency": currency.upper(),
        "billing_unit": billing_unit,
        "pricing_model": pricing_model,
        "retrieval_price_per_gb": round(float(retrieval_price_per_gb or 0), 6),
        "storage_addon_per_gb": round(float(storage_addon_per_gb or 0), 6),
        "min_storage_days": int(min_storage_days or 0),
        "data_transfer_note": data_transfer_note,
        "assumptions": assumptions,
        "source_key": source_key,
        "source_name": source_name,
        "source_url": source_url,
        "retrieval_date": retrieval_date or now_utc(),
        "data_status": data_status,
    }
