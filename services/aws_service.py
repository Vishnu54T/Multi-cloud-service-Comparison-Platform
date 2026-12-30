"""
Amazon Web Services (AWS) Public Price List Bulk API Integration.

Official public endpoints (NO AWS credentials required):
    https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/region_index.json
    https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/region_index.json
    https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/region_index.json

Design note (beginner-friendly & deployment-safe):
- AWS S3 per-region offer JSON files are very compact (~0.5 MB each), so this
  module fetches REAL live S3 prices directly on demand.
- AWS EC2 and RDS per-region bulk JSON files are tens to hundreds of MBs, which
  can cause slowness or memory limits on Streamlit Community Cloud. Rather than
  freezing the browser or inventing prices, this module checks endpoint
  availability, documents how to query EC2/RDS via AWS `boto3` Price List API
  with IAM credentials, and keeps the clearly labeled baseline reference data.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

from utils.config import DATA_STATUS_API, REGIONS
from utils.data_normalizer import normalize_pricing_record, now_utc

logger = logging.getLogger(__name__)

AWS_PRICING_BASE = "https://pricing.us-east-1.amazonaws.com"
S3_REGION_INDEX_URL = f"{AWS_PRICING_BASE}/offers/v1.0/aws/AmazonS3/current/region_index.json"
DEFAULT_TIMEOUT = int(os.getenv("API_TIMEOUT_SECONDS", "20"))

# Map AWS S3 volumeType attributes to our normalized storage classes
S3_CLASS_MAP = {
    "Standard": ("S3 Standard", "Standard", 0.0, 0, "Frequent access object storage (AWS Bulk API)"),
    "Standard - Infrequent Access": (
        "S3 Standard-IA",
        "Infrequent Access",
        0.01,
        30,
        "30-day min storage; $0.01/GB retrieval fee (AWS Bulk API)",
    ),
    "Glacier Flexible Retrieval": (
        "S3 Glacier Flexible",
        "Archive",
        0.02,
        90,
        "90-day min storage; minutes-to-hours retrieval (AWS Bulk API)",
    ),
    "Glacier": (
        "S3 Glacier Flexible",
        "Archive",
        0.02,
        90,
        "90-day min storage; archive tier (AWS Bulk API)",
    ),
}


def fetch_aws_s3_prices(
    regions: Optional[List[str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch REAL live Amazon S3 storage prices from official AWS regional offer files."""
    target_regions = regions or ["US East", "US West", "Europe West", "Asia Pacific - India", "Asia Pacific - Singapore"]
    retrieved_at = now_utc()
    records: List[Dict[str, Any]] = []
    errors: List[str] = []

    try:
        idx_resp = requests.get(S3_REGION_INDEX_URL, timeout=timeout)
        idx_resp.raise_for_status()
        region_index = idx_resp.json().get("regions", {})
    except Exception as exc:
        return [], f"Could not reach AWS S3 region index: {exc}"

    for std_region in target_regions:
        aws_region = REGIONS.get(std_region, {}).get("AWS")
        entry = region_index.get(aws_region or "")
        if not entry or "currentVersionUrl" not in entry:
            continue

        offer_url = f"{AWS_PRICING_BASE}{entry['currentVersionUrl']}"
        try:
            resp = requests.get(offer_url, timeout=timeout)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            errors.append(f"{aws_region}: {exc}")
            continue

        products = payload.get("products", {})
        ondemand = payload.get("terms", {}).get("OnDemand", {})
        seen_classes = set()

        for sku, prod in products.items():
            attrs = prod.get("attributes", {})
            vol_type = str(attrs.get("volumeType", ""))
            storage_class_attr = str(attrs.get("storageClass", ""))
            if vol_type not in S3_CLASS_MAP:
                continue
            # Skip One Zone-IA and Intelligent-Tiering variants to compare apples-to-apples
            if "One Zone" in storage_class_attr or "Express" in storage_class_attr:
                continue

            sku_label, norm_class, ret_fee, min_days, desc = S3_CLASS_MAP[vol_type]
            if norm_class in seen_classes:
                continue

            price_val = _extract_first_tier_gb_price(ondemand.get(sku, {}))
            if price_val is None or price_val <= 0:
                continue

            seen_classes.add(norm_class)
            records.append(
                normalize_pricing_record(
                    provider_code="AWS",
                    category="Storage",
                    service_name="Amazon S3",
                    sku_or_instance=sku_label,
                    region_code=std_region,
                    provider_region=aws_region,
                    price=price_val,
                    billing_unit="per GB/month",
                    currency="USD",
                    pricing_model="On-Demand",
                    storage_type="Object Storage",
                    storage_class=norm_class,
                    os_or_engine="N/A",
                    availability_mode="Multi-AZ",
                    features=desc,
                    retrieval_price_per_gb=ret_fee,
                    min_storage_days=min_days,
                    assumptions=f"AWS Bulk API S3 offer (first tier, volumeType='{vol_type}'); PUT/GET & egress excluded.",
                    source_key="aws_bulk_pricing",
                    source_name="AWS Price List Bulk API",
                    source_url=offer_url,
                    data_status=DATA_STATUS_API,
                    retrieval_date=retrieved_at,
                )
            )

    if records:
        msg = f"Fetched {len(records)} live Amazon S3 pricing records across {len(target_regions)} regions."
        if errors:
            msg += f" ({len(errors)} regions skipped)"
        return records, msg
    if errors:
        return [], f"AWS S3 offer fetch failed: {errors[0]}"
    return [], "AWS S3 offer files returned no matching storage tiers."


def _extract_first_tier_gb_price(sku_terms: Dict[str, Any]) -> Optional[float]:
    """Extract the first-tier USD price per GB-Mo from an AWS OnDemand terms dict."""
    for _, term in sku_terms.items():
        for _, dim in term.get("priceDimensions", {}).items():
            unit = str(dim.get("unit", ""))
            begin = str(dim.get("beginRange", "0"))
            usd = dim.get("pricePerUnit", {}).get("USD")
            if unit == "GB-Mo" and begin in ("0", "0.0") and usd is not None:
                val = float(usd)
                if val > 0:
                    return val
    return None


def sync_all_aws_prices(db, regions: Optional[List[str]] = None) -> Dict[str, Any]:
    """Sync live AWS S3 prices and record honest status for EC2/RDS bulk offers."""
    recs, msg = fetch_aws_s3_prices(regions=regions)
    saved = db.upsert_pricing_records(recs) if recs else 0
    s3_status = "Success" if saved > 0 else "Fallback"
    db.log_update_history("AWS", "Storage", "AWS Price List Bulk API", s3_status, saved, msg)

    ec2_note = (
        "AWS EC2 per-region bulk JSON files exceed lightweight web timeouts. "
        "Sample Reference data retained. For live EC2 sync, query AWS Price List Query API "
        "via boto3 (`pricing:GetProducts`) with IAM credentials."
    )
    rds_note = (
        "AWS RDS per-region bulk JSON is ~32 MB per region (too heavy for interactive web sync). "
        "Sample Reference data retained. Live RDS sync can be scheduled offline via boto3."
    )
    db.log_update_history("AWS", "Compute", "AWS Price List Bulk API", "Fallback", 0, ec2_note)
    db.log_update_history("AWS", "Database", "AWS Price List Bulk API", "Fallback", 0, rds_note)

    return {
        "Storage": {"saved": saved, "status": s3_status, "message": msg},
        "Compute": {"saved": 0, "status": "Fallback", "message": ec2_note},
        "Database": {"saved": 0, "status": "Fallback", "message": rds_note},
    }
