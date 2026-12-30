"""Tests for the rule-based recommendation engine."""

import pandas as pd
import pytest

from utils.recommendation_engine import UserRequirements, recommend_services


@pytest.fixture
def sample_compute_df():
    return pd.DataFrame([
        {
            "provider": "GCP", "category": "Compute", "service_name": "GCE",
            "sku_or_instance": "e2-micro", "region_code": "US East", "provider_region": "us-central1",
            "vcpu": 2, "ram_gb": 1, "os_or_engine": "Linux", "storage_class": "General Purpose",
            "availability_mode": "Single-AZ", "price": 0.0084, "billing_unit": "per hour",
            "storage_addon_per_gb": 0.10, "retrieval_price_per_gb": 0.0,
            "source_name": "Sample", "retrieval_date": "2026-12-01", "data_status": "Sample Reference",
            "features": "", "assumptions": "",
        },
        {
            "provider": "GCP", "category": "Compute", "service_name": "GCE",
            "sku_or_instance": "e2-medium", "region_code": "US East", "provider_region": "us-central1",
            "vcpu": 2, "ram_gb": 4, "os_or_engine": "Linux", "storage_class": "General Purpose",
            "availability_mode": "Single-AZ", "price": 0.0335, "billing_unit": "per hour",
            "storage_addon_per_gb": 0.10, "retrieval_price_per_gb": 0.0,
            "source_name": "Sample", "retrieval_date": "2026-12-01", "data_status": "Sample Reference",
            "features": "", "assumptions": "",
        },
        {
            "provider": "AWS", "category": "Compute", "service_name": "EC2",
            "sku_or_instance": "t3.medium", "region_code": "US East", "provider_region": "us-east-1",
            "vcpu": 2, "ram_gb": 4, "os_or_engine": "Linux", "storage_class": "General Purpose",
            "availability_mode": "Single-AZ", "price": 0.0416, "billing_unit": "per hour",
            "storage_addon_per_gb": 0.08, "retrieval_price_per_gb": 0.0,
            "source_name": "Sample", "retrieval_date": "2026-12-01", "data_status": "API Retrieved",
            "features": "", "assumptions": "",
        },
        {
            "provider": "Azure", "category": "Compute", "service_name": "Azure VM",
            "sku_or_instance": "Standard_B2s", "region_code": "Asia Pacific - India", "provider_region": "centralindia",
            "vcpu": 2, "ram_gb": 4, "os_or_engine": "Windows", "storage_class": "General Purpose",
            "availability_mode": "Single-AZ", "price": 0.0528, "billing_unit": "per hour",
            "storage_addon_per_gb": 0.08, "retrieval_price_per_gb": 0.0,
            "source_name": "Sample", "retrieval_date": "2026-12-01", "data_status": "API Retrieved",
            "features": "", "assumptions": "",
        },
    ])


def test_rejects_cheapest_if_ram_too_low(sample_compute_df):
    """Engine must NOT recommend e2-micro (1 GiB RAM) when user needs 4 GiB RAM."""
    req = UserRequirements(
        category="Compute",
        budget_usd=60.0,
        region_code="US East",
        min_vcpu=2,
        min_ram_gb=4,
        storage_gb=40,
        os_or_engine="Linux",
    )
    res = recommend_services(sample_compute_df, req)
    assert res.recommended is not None
    assert res.recommended["sku_or_instance"] == "e2-medium"
    assert res.cheapest_overall["sku_or_instance"] == "e2-micro"
    assert "not selected" in res.explanation.lower()


def test_enforces_region_and_os(sample_compute_df):
    req = UserRequirements(
        category="Compute",
        budget_usd=100.0,
        region_code="Asia Pacific - India",
        min_vcpu=2,
        min_ram_gb=4,
        storage_gb=20,
        os_or_engine="Windows",
    )
    res = recommend_services(sample_compute_df, req)
    assert res.recommended is not None
    assert res.recommended["provider"] == "Azure"
    assert res.recommended["os_or_engine"] == "Windows"


def test_over_budget_returns_none_with_closest(sample_compute_df):
    req = UserRequirements(
        category="Compute",
        budget_usd=10.0,
        region_code="US East",
        min_vcpu=2,
        min_ram_gb=4,
        storage_gb=50,
        os_or_engine="Linux",
    )
    res = recommend_services(sample_compute_df, req)
    assert res.recommended is None
    assert len(res.over_budget_matches) == 2
    assert "above budget" in res.explanation.lower()
