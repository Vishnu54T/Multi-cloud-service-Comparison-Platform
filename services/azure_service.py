"""
Microsoft Azure Retail Prices API Integration.

Official public endpoint (no authentication required):
    https://prices.azure.com/api/retail/prices

Supports:
- Pagination via `NextPageLink`
- Filtering by serviceName, armRegionName, armSkuName, priceType
- Extraction of Compute (Virtual Machines), Storage (Blob Storage),
  and Database (Azure Database for MySQL / PostgreSQL)
- Strict handling of timeouts, HTTP errors, and invalid JSON
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

from utils.config import DATA_STATUS_API, REGIONS
from utils.data_normalizer import normalize_pricing_record, now_utc

logger = logging.getLogger(__name__)

AZURE_API_URL = "https://prices.azure.com/api/retail/prices"
DEFAULT_TIMEOUT = int(os.getenv("API_TIMEOUT_SECONDS", "15"))

# Known Azure VM specs we sync so hardware comparisons are always accurate
AZURE_VM_SPECS: Dict[str, Dict[str, Any]] = {
    "Standard_B1s": {"vcpu": 1, "ram_gb": 1, "storage_class": "General Purpose",
                     "features": "Burstable entry-level VM (Azure Retail API)"},
    "Standard_B2s": {"vcpu": 2, "ram_gb": 4, "storage_class": "General Purpose",
                     "features": "Burstable BS series VM (Azure Retail API)"},
    "Standard_D2s_v5": {"vcpu": 2, "ram_gb": 8, "storage_class": "General Purpose",
                        "features": "General-purpose Intel Dsv5 series (Azure Retail API)"},
    "Standard_D4s_v5": {"vcpu": 4, "ram_gb": 16, "storage_class": "General Purpose",
                        "features": "Production balanced Dsv5 VM (Azure Retail API)"},
    "Standard_F4s_v2": {"vcpu": 4, "ram_gb": 8, "storage_class": "Compute Optimized",
                        "features": "Compute-optimized Fsv2 series (Azure Retail API)"},
}

AZURE_DB_SPECS: Dict[str, Dict[str, Any]] = {
    "Standard_B1ms": {"vcpu": 1, "ram_gb": 2},
    "Standard_B2s": {"vcpu": 2, "ram_gb": 4},
    "Standard_D2ds_v4": {"vcpu": 2, "ram_gb": 8},
}


def _fetch_paginated(
    odata_filter: str,
    max_pages: int = 3,
    timeout: int = DEFAULT_TIMEOUT,
) -> List[Dict[str, Any]]:
    """Query Azure Retail Prices API and follow NextPageLink pagination safely."""
    items: List[Dict[str, Any]] = []
    next_url: Optional[str] = AZURE_API_URL
    params: Optional[Dict[str, str]] = {"$filter": odata_filter}
    pages = 0

    while next_url and pages < max_pages:
        resp = requests.get(next_url, params=params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict) or "Items" not in payload:
            raise ValueError("Unexpected JSON structure from Azure Retail Prices API.")
        items.extend(payload.get("Items", []))
        next_url = payload.get("NextPageLink")
        params = None  # NextPageLink already contains query parameters
        pages += 1

    return items


def fetch_azure_vm_prices(
    regions: Optional[List[str]] = None,
    skus: Optional[List[str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch live Azure Virtual Machine On-Demand pricing for Linux & Windows."""
    target_regions = regions or list(REGIONS.keys())
    target_skus = skus or list(AZURE_VM_SPECS.keys())
    retrieved_at = now_utc()
    records: List[Dict[str, Any]] = []
    errors: List[str] = []

    for std_region in target_regions:
        arm_region = REGIONS.get(std_region, {}).get("Azure")
        if not arm_region:
            continue
        ssd_addon = 0.080 if "India" in std_region else (0.082 if "Europe" in std_region else (0.085 if "Singapore" in std_region else 0.075))

        for sku in target_skus:
            odata_filter = (
                f"serviceName eq 'Virtual Machines' and "
                f"armRegionName eq '{arm_region}' and "
                f"armSkuName eq '{sku}' and "
                f"priceType eq 'Consumption'"
            )
            try:
                items = _fetch_paginated(odata_filter, max_pages=2, timeout=timeout)
            except Exception as exc:
                errors.append(f"{arm_region}/{sku}: {exc}")
                continue

            spec = AZURE_VM_SPECS.get(sku, {"vcpu": 0, "ram_gb": 0, "storage_class": "General Purpose", "features": ""})
            for item in items:
                meter_name = str(item.get("meterName", ""))
                product_name = str(item.get("productName", ""))
                unit = str(item.get("unitOfMeasure", ""))
                price = float(item.get("retailPrice") or 0.0)

                # Exclude Spot and Low Priority meters to keep apples-to-apples On-Demand
                if "Spot" in meter_name or "Low Priority" in meter_name:
                    continue
                if "Hour" not in unit or price <= 0:
                    continue

                os_name = "Windows" if "Windows" in product_name else "Linux"
                records.append(
                    normalize_pricing_record(
                        provider_code="Azure",
                        category="Compute",
                        service_name="Azure Virtual Machines",
                        sku_or_instance=sku,
                        region_code=std_region,
                        provider_region=arm_region,
                        price=price,
                        billing_unit="per hour",
                        currency=str(item.get("currencyCode", "USD")),
                        pricing_model="On-Demand",
                        vcpu=spec["vcpu"],
                        ram_gb=spec["ram_gb"],
                        storage_type="Managed Disk SSD",
                        storage_class=spec["storage_class"],
                        os_or_engine=os_name,
                        availability_mode="Single-AZ",
                        features=f"{spec['features']} · {product_name}",
                        storage_addon_per_gb=ssd_addon,
                        assumptions=f"Azure Retail Prices API On-Demand meter ({meter_name}); Standard SSD disk assumed at ${ssd_addon:.3f}/GB-mo",
                        source_key="azure_retail_api",
                        source_name="Azure Retail Prices API",
                        source_url=AZURE_API_URL,
                        data_status=DATA_STATUS_API,
                        retrieval_date=retrieved_at,
                    )
                )

    if records:
        msg = f"Fetched {len(records)} live Azure VM pricing records."
        if errors:
            msg += f" ({len(errors)} skipped due to network/API errors)"
        return records, msg
    if errors:
        return [], f"Azure VM API request failed: {errors[0]}"
    return [], "Azure VM API returned no matching Consumption items."


def fetch_azure_storage_prices(
    regions: Optional[List[str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch live Azure Blob Storage LRS tier prices (Hot, Cool, Archive)."""
    target_regions = regions or ["US East", "Asia Pacific - India", "Europe West"]
    retrieved_at = now_utc()
    records: List[Dict[str, Any]] = []
    errors: List[str] = []

    tier_map = {
        "Hot LRS Data Stored": ("Hot LRS", "Standard", 0.0, 0, "Frequently accessed LRS tier"),
        "Cool LRS Data Stored": ("Cool LRS", "Infrequent Access", 0.01, 30, "30-day min retention; read fee applies"),
        "Archive LRS Data Stored": ("Archive LRS", "Archive", 0.02, 180, "180-day min retention; rehydration required"),
    }

    for std_region in target_regions:
        arm_region = REGIONS.get(std_region, {}).get("Azure")
        if not arm_region:
            continue
        odata_filter = (
            f"serviceName eq 'Storage' and "
            f"armRegionName eq '{arm_region}' and "
            f"productName eq 'General Block Blob v2' and "
            f"priceType eq 'Consumption'"
        )
        try:
            items = _fetch_paginated(odata_filter, max_pages=3, timeout=timeout)
        except Exception as exc:
            errors.append(f"{arm_region}: {exc}")
            continue

        seen_tiers = set()
        for item in items:
            meter = str(item.get("meterName", ""))
            tier_min = float(item.get("tierMinimumUnits") or 0)
            price = float(item.get("retailPrice") or 0)
            unit = str(item.get("unitOfMeasure", ""))
            if meter not in tier_map or meter in seen_tiers or tier_min > 0 or price <= 0 or "GB/Month" not in unit:
                continue

            seen_tiers.add(meter)
            sku_label, norm_class, retrieval_fee, min_days, desc = tier_map[meter]
            records.append(
                normalize_pricing_record(
                    provider_code="Azure",
                    category="Storage",
                    service_name="Azure Blob Storage",
                    sku_or_instance=sku_label,
                    region_code=std_region,
                    provider_region=arm_region,
                    price=price,
                    billing_unit="per GB/month",
                    currency=str(item.get("currencyCode", "USD")),
                    pricing_model="On-Demand",
                    storage_type="Object Storage",
                    storage_class=norm_class,
                    os_or_engine="N/A",
                    availability_mode="LRS",
                    features=f"{desc} (Azure Retail API)",
                    retrieval_price_per_gb=retrieval_fee,
                    min_storage_days=min_days,
                    assumptions=f"Azure Retail API meter: {meter} (first tier); transaction & egress fees excluded.",
                    source_key="azure_retail_api",
                    source_name="Azure Retail Prices API",
                    source_url=AZURE_API_URL,
                    data_status=DATA_STATUS_API,
                    retrieval_date=retrieved_at,
                )
            )

    if records:
        return records, f"Fetched {len(records)} live Azure Blob Storage pricing records."
    if errors:
        return [], f"Azure Storage API failed: {errors[0]}"
    return [], "Azure Storage API returned no matching Blob v2 LRS tiers."


def fetch_azure_database_prices(
    regions: Optional[List[str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch live Azure Database for MySQL / PostgreSQL Flexible Server compute pricing."""
    target_regions = regions or ["US East", "Asia Pacific - India"]
    retrieved_at = now_utc()
    records: List[Dict[str, Any]] = []
    errors: List[str] = []

    service_targets = [
        ("Azure Database for MySQL", "MySQL"),
        ("Azure Database for PostgreSQL", "PostgreSQL"),
    ]

    for std_region in target_regions:
        arm_region = REGIONS.get(std_region, {}).get("Azure")
        if not arm_region:
            continue
        db_storage_addon = 0.125 if "India" in std_region else 0.115

        for svc_name, engine in service_targets:
            odata_filter = (
                f"serviceName eq '{svc_name}' and "
                f"armRegionName eq '{arm_region}' and "
                f"priceType eq 'Consumption'"
            )
            try:
                items = _fetch_paginated(odata_filter, max_pages=3, timeout=timeout)
            except Exception as exc:
                errors.append(f"{svc_name}/{arm_region}: {exc}")
                continue

            seen = set()
            for item in items:
                product = str(item.get("productName", ""))
                sku = str(item.get("armSkuName", ""))
                unit = str(item.get("unitOfMeasure", ""))
                price = float(item.get("retailPrice") or 0)
                if "Flexible Server" not in product or "Hour" not in unit or price <= 0:
                    continue
                if sku not in AZURE_DB_SPECS or sku in seen:
                    continue
                # Azure Flexible Server sometimes prices by vCore instead of instance
                meter = str(item.get("meterName", ""))
                if "vCore" in meter and "B" not in sku:
                    continue
                seen.add(sku)
                spec = AZURE_DB_SPECS[sku]
                records.append(
                    normalize_pricing_record(
                        provider_code="Azure",
                        category="Database",
                        service_name=svc_name,
                        sku_or_instance=sku,
                        region_code=std_region,
                        provider_region=arm_region,
                        price=price,
                        billing_unit="per hour",
                        currency=str(item.get("currencyCode", "USD")),
                        pricing_model="On-Demand",
                        vcpu=spec["vcpu"],
                        ram_gb=spec["ram_gb"],
                        storage_type="Managed SSD",
                        storage_class="Managed DB",
                        os_or_engine=engine,
                        availability_mode="Single-AZ",
                        features=f"Flexible Server {engine} ({product})",
                        storage_addon_per_gb=db_storage_addon,
                        assumptions=f"Azure Retail API meter: {meter}; DB storage assumed at ${db_storage_addon:.3f}/GB-mo",
                        source_key="azure_retail_api",
                        source_name="Azure Retail Prices API",
                        source_url=AZURE_API_URL,
                        data_status=DATA_STATUS_API,
                        retrieval_date=retrieved_at,
                    )
                )

    if records:
        return records, f"Fetched {len(records)} live Azure Database pricing records."
    if errors:
        return [], f"Azure Database API failed: {errors[0]}"
    return [], "Azure Database API returned no matching Flexible Server instance meters (baseline reference retained)."


def sync_all_azure_prices(db, regions: Optional[List[str]] = None) -> Dict[str, Any]:
    """Run Azure VM, Storage, and Database live syncs and persist to SQLite."""
    results: Dict[str, Any] = {}
    for category, fn in [
        ("Compute", fetch_azure_vm_prices),
        ("Storage", fetch_azure_storage_prices),
        ("Database", fetch_azure_database_prices),
    ]:
        recs, msg = fn(regions=regions)
        saved = db.upsert_pricing_records(recs) if recs else 0
        status = "Success" if saved > 0 else "Fallback"
        db.log_update_history("Azure", category, "Azure Retail Prices API", status, saved, msg)
        results[category] = {"saved": saved, "status": status, "message": msg}
    return results
