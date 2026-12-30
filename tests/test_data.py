"""Tests for SQLite database, deduplication, live-over-sample priority, filters, and CSV/PDF exports."""

from pathlib import Path

from data.seed_data import seed_baseline_data
from database.db_manager import DatabaseManager
from reports.report_generator import generate_csv_bytes, generate_pdf_report
from utils.config import DATA_STATUS_API, DATA_STATUS_SAMPLE
from utils.data_normalizer import normalize_pricing_record
from utils.filters import filter_pricing_df, find_closest_matches


def test_database_seed_and_no_duplicates(tmp_path: Path):
    db = DatabaseManager(tmp_path / "test.db")
    counts1 = seed_baseline_data(db, force=True)
    total1 = db.get_record_count()
    assert total1 > 50
    assert counts1["Compute"] > 0 and counts1["Storage"] > 0 and counts1["Database"] > 0

    # Re-seeding must NOT duplicate rows
    seed_baseline_data(db, force=True)
    assert db.get_record_count() == total1


def test_live_api_record_not_overwritten_by_sample(tmp_path: Path):
    db = DatabaseManager(tmp_path / "test_prio.db")
    live = normalize_pricing_record(
        provider_code="Azure",
        category="Compute",
        service_name="Azure Virtual Machines",
        sku_or_instance="Standard_B2s",
        region_code="US East",
        provider_region="eastus",
        price=0.0416,
        billing_unit="per hour",
        os_or_engine="Linux",
        vcpu=2,
        ram_gb=4,
        source_key="azure_retail_api",
        source_name="Azure Retail Prices API",
        source_url="https://prices.azure.com/api/retail/prices",
        data_status=DATA_STATUS_API,
    )
    sample = dict(live, price=0.9999, data_status=DATA_STATUS_SAMPLE, source_key="sample_reference")

    db.upsert_pricing_records([live])
    db.upsert_pricing_records([sample], prefer_live_over_sample=True)

    df = db.get_pricing_dataframe("Compute")
    assert len(df) == 1
    assert df.iloc[0]["price"] == 0.0416
    assert df.iloc[0]["data_status"] == DATA_STATUS_API


def test_filters_and_closest_match(tmp_path: Path):
    db = DatabaseManager(tmp_path / "test_filters.db")
    seed_baseline_data(db, force=True)
    df = db.get_pricing_dataframe("Compute")

    filtered = filter_pricing_df(df, providers=["AWS"], region="US East", os_or_engine="Linux")
    assert not filtered.empty
    assert set(filtered["provider"].unique()) == {"AWS"}
    assert set(filtered["region_code"].unique()) == {"US East"}

    closest = find_closest_matches(filtered, target_vcpu=3, target_ram=10, limit=3)
    assert len(closest) == 3
    assert "spec_difference" in closest.columns


def test_csv_and_pdf_generation(tmp_path: Path):
    db = DatabaseManager(tmp_path / "test_reports.db")
    seed_baseline_data(db, force=True)
    df = db.get_pricing_dataframe("Compute").head(6).copy()
    df["monthly_total_usd"] = df["price"] * 730

    csv_bytes = generate_csv_bytes(df)
    assert len(csv_bytes) > 100
    assert b"provider" in csv_bytes

    pdf_bytes = generate_pdf_report(
        title="Test Report",
        category="Compute",
        requirements={"Region": "US East", "Budget": "$100"},
        comparison_df=df,
        recommendation_text="Recommended option is AWS t3.micro.",
        sources=["Sample Reference Dataset"],
        assumptions=["730 hours/month"],
        currency="USD",
        usd_to_inr=93.0,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500
