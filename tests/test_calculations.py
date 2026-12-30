"""Tests for cost calculation formulas and input validators."""

import pytest

from utils.cost_calculator import (
    calculate_compute_cost,
    calculate_database_cost,
    calculate_storage_cost,
)
from utils.validators import validate_budget, validate_storage_gb, validate_usage_hours


def test_compute_cost_standard_month():
    bd = calculate_compute_cost(
        hourly_price=0.0416,
        monthly_hours=730,
        storage_gb=50,
        storage_price_per_gb=0.08,
        additional_monthly_cost=5.0,
        budget_usd=50.0,
    )
    # 0.0416 * 730 = 30.368, 50 * 0.08 = 4.00, + 5.00 = 39.368 -> 39.37
    assert bd.monthly_compute_cost == pytest.approx(30.37, abs=0.01)
    assert bd.monthly_storage_cost == pytest.approx(4.00, abs=0.01)
    assert bd.monthly_additional_cost == pytest.approx(5.00, abs=0.01)
    assert bd.monthly_total_cost == pytest.approx(39.37, abs=0.01)
    assert bd.annual_total_cost == pytest.approx(39.368 * 12, abs=0.05)
    assert bd.within_budget is True
    assert bd.budget_remaining == pytest.approx(10.63, abs=0.01)


def test_compute_over_budget():
    bd = calculate_compute_cost(hourly_price=0.20, monthly_hours=730, budget_usd=100.0)
    assert bd.monthly_total_cost == pytest.approx(146.00, abs=0.01)
    assert bd.within_budget is False
    assert bd.budget_remaining == pytest.approx(-46.00, abs=0.01)


def test_compute_zero_hours():
    bd = calculate_compute_cost(hourly_price=0.10, monthly_hours=0, storage_gb=20, storage_price_per_gb=0.10)
    assert bd.monthly_compute_cost == 0.0
    assert bd.monthly_storage_cost == pytest.approx(2.00, abs=0.01)
    assert bd.hourly_cost == 0.0


def test_storage_cost_with_retrieval():
    bd = calculate_storage_cost(
        price_per_gb_month=0.0125,
        capacity_gb=1000,
        retrieval_gb=200,
        retrieval_price_per_gb=0.01,
        budget_usd=20.0,
    )
    assert bd.monthly_storage_cost == pytest.approx(12.50, abs=0.01)
    assert bd.monthly_retrieval_cost == pytest.approx(2.00, abs=0.01)
    assert bd.monthly_total_cost == pytest.approx(14.50, abs=0.01)
    assert bd.within_budget is True


def test_database_cost_no_double_counting():
    bd = calculate_database_cost(
        hourly_price=0.068,
        monthly_hours=730,
        storage_gb=100,
        storage_price_per_gb=0.115,
        budget_usd=70.0,
    )
    # 0.068 * 730 = 49.64; 100 * 0.115 = 11.50; total = 61.14
    assert bd.monthly_compute_cost == pytest.approx(49.64, abs=0.01)
    assert bd.monthly_storage_cost == pytest.approx(11.50, abs=0.01)
    assert bd.monthly_total_cost == pytest.approx(61.14, abs=0.01)
    assert bd.monthly_retrieval_cost == 0.0
    assert bd.within_budget is True


def test_validators():
    assert validate_budget(50)[0] is True
    assert validate_budget(0)[0] is False
    assert validate_budget(-10)[0] is False
    assert validate_usage_hours(730)[0] is True
    assert validate_usage_hours(800)[0] is False
    assert validate_storage_gb(0)[0] is True
    assert validate_storage_gb(-5)[0] is False
