"""
Pure, unit-testable cost calculation engine for Compute, Storage, and Database.

Important principles:
- Never double-count storage or any other fee.
- Use category-specific formulas clearly documented for beginners.
- Explicitly list what IS included and what is EXCLUDED in every estimate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from utils.config import HOURS_PER_MONTH_DEFAULT


@dataclass
class CostBreakdown:
    """Structured result returned by every cost calculation function."""

    category: str
    hourly_cost: float
    daily_cost: float
    monthly_compute_cost: float
    monthly_storage_cost: float
    monthly_retrieval_cost: float
    monthly_additional_cost: float
    monthly_total_cost: float
    annual_total_cost: float
    budget_usd: float | None = None
    budget_remaining: float | None = None
    within_budget: bool | None = None
    included_charges: List[str] = field(default_factory=list)
    excluded_charges: List[str] = field(default_factory=list)
    formula_text: str = ""


def _finalize_budget(total_monthly: float, budget_usd: float | None):
    if budget_usd is None or budget_usd <= 0:
        return None, None
    remaining = round(float(budget_usd) - total_monthly, 2)
    return remaining, remaining >= 0


def calculate_compute_cost(
    hourly_price: float,
    monthly_hours: float = HOURS_PER_MONTH_DEFAULT,
    storage_gb: float = 0.0,
    storage_price_per_gb: float = 0.0,
    additional_monthly_cost: float = 0.0,
    budget_usd: float | None = None,
) -> CostBreakdown:
    """
    Compute formula:
        Compute cost = Hourly compute price * Monthly usage hours
        Storage cost = Storage price per GB/mo * Required storage (GB)
        Total monthly = Compute cost + Storage cost + Additional charges
    """
    hourly = max(0.0, float(hourly_price))
    hours = max(0.0, float(monthly_hours))
    gb = max(0.0, float(storage_gb))
    st_rate = max(0.0, float(storage_price_per_gb))
    extra = max(0.0, float(additional_monthly_cost))

    compute_mo = hourly * hours
    storage_mo = gb * st_rate
    total_mo = compute_mo + storage_mo + extra
    effective_hourly = total_mo / hours if hours > 0 else 0.0
    daily = total_mo / 30.0
    annual = total_mo * 12.0

    budget_rem, within = _finalize_budget(total_mo, budget_usd)

    included = [f"VM compute ({hours:.0f} hrs/mo × ${hourly:.4f}/hr)"]
    if gb > 0 and st_rate > 0:
        included.append(f"Attached OS/block storage ({gb:.0f} GB × ${st_rate:.4f}/GB-mo)")
    if extra > 0:
        included.append(f"Additional user-entered charges (${extra:.2f}/mo)")

    excluded = [
        "Outbound internet data transfer (egress)",
        "Load balancers, static/elastic IP addresses, and DNS",
        "Snapshots/backups, monitoring logs, and taxes/GST",
        "Reserved Instance or Savings Plan discounts (On-Demand used)",
    ]

    return CostBreakdown(
        category="Compute",
        hourly_cost=round(effective_hourly, 4),
        daily_cost=round(daily, 2),
        monthly_compute_cost=round(compute_mo, 2),
        monthly_storage_cost=round(storage_mo, 2),
        monthly_retrieval_cost=0.0,
        monthly_additional_cost=round(extra, 2),
        monthly_total_cost=round(total_mo, 2),
        annual_total_cost=round(annual, 2),
        budget_usd=budget_usd,
        budget_remaining=budget_rem,
        within_budget=within,
        included_charges=included,
        excluded_charges=excluded,
        formula_text=(
            f"(${hourly:.4f}/hr × {hours:.0f}h) + "
            f"({gb:.0f} GB × ${st_rate:.4f}/GB) + ${extra:.2f} = ${total_mo:.2f}/mo"
        ),
    )


def calculate_storage_cost(
    price_per_gb_month: float,
    capacity_gb: float,
    retrieval_gb: float = 0.0,
    retrieval_price_per_gb: float = 0.0,
    additional_monthly_cost: float = 0.0,
    budget_usd: float | None = None,
) -> CostBreakdown:
    """
    Object Storage formula:
        Storage cost = Price per GB/month * Capacity (GB)
        Retrieval cost = Retrieval price per GB * Data retrieved (GB)
        Total monthly = Storage cost + Retrieval cost + Additional charges
    """
    rate = max(0.0, float(price_per_gb_month))
    cap = max(0.0, float(capacity_gb))
    ret_gb = max(0.0, float(retrieval_gb))
    ret_rate = max(0.0, float(retrieval_price_per_gb))
    extra = max(0.0, float(additional_monthly_cost))

    storage_mo = rate * cap
    retrieval_mo = ret_gb * ret_rate
    total_mo = storage_mo + retrieval_mo + extra
    hourly = total_mo / HOURS_PER_MONTH_DEFAULT
    daily = total_mo / 30.0
    annual = total_mo * 12.0

    budget_rem, within = _finalize_budget(total_mo, budget_usd)

    included = [f"Object storage capacity ({cap:.0f} GB × ${rate:.5f}/GB-mo)"]
    if ret_gb > 0 and ret_rate > 0:
        included.append(f"Data retrieval ({ret_gb:.0f} GB × ${ret_rate:.4f}/GB)")
    if extra > 0:
        included.append(f"Additional user-entered charges (${extra:.2f}/mo)")

    excluded = [
        "PUT / GET / LIST API request charges",
        "Outbound internet egress fees beyond provider free tier",
        "Early deletion penalties (minimum storage duration rules)",
        "Cross-region replication & taxes/GST",
    ]

    return CostBreakdown(
        category="Storage",
        hourly_cost=round(hourly, 5),
        daily_cost=round(daily, 2),
        monthly_compute_cost=0.0,
        monthly_storage_cost=round(storage_mo, 2),
        monthly_retrieval_cost=round(retrieval_mo, 2),
        monthly_additional_cost=round(extra, 2),
        monthly_total_cost=round(total_mo, 2),
        annual_total_cost=round(annual, 2),
        budget_usd=budget_usd,
        budget_remaining=budget_rem,
        within_budget=within,
        included_charges=included,
        excluded_charges=excluded,
        formula_text=(
            f"({cap:.0f} GB × ${rate:.5f}/GB) + "
            f"({ret_gb:.0f} GB × ${ret_rate:.4f}/GB) + ${extra:.2f} = ${total_mo:.2f}/mo"
        ),
    )


def calculate_database_cost(
    hourly_price: float,
    monthly_hours: float = HOURS_PER_MONTH_DEFAULT,
    storage_gb: float = 20.0,
    storage_price_per_gb: float = 0.0,
    additional_monthly_cost: float = 0.0,
    budget_usd: float | None = None,
) -> CostBreakdown:
    """
    Managed Database formula:
        DB compute cost = Hourly instance price * Monthly usage hours
        DB storage cost = DB storage price per GB/mo * Allocated storage (GB)
        Total monthly = DB compute + DB storage + Additional charges
    """
    hourly = max(0.0, float(hourly_price))
    hours = max(0.0, float(monthly_hours))
    gb = max(0.0, float(storage_gb))
    st_rate = max(0.0, float(storage_price_per_gb))
    extra = max(0.0, float(additional_monthly_cost))

    compute_mo = hourly * hours
    storage_mo = gb * st_rate
    total_mo = compute_mo + storage_mo + extra
    effective_hourly = total_mo / hours if hours > 0 else 0.0
    daily = total_mo / 30.0
    annual = total_mo * 12.0

    budget_rem, within = _finalize_budget(total_mo, budget_usd)

    included = [f"Managed DB instance ({hours:.0f} hrs/mo × ${hourly:.4f}/hr)"]
    if gb > 0 and st_rate > 0:
        included.append(f"Allocated SSD storage ({gb:.0f} GB × ${st_rate:.4f}/GB-mo)")
    if extra > 0:
        included.append(f"Additional charges (${extra:.2f}/mo)")

    excluded = [
        "Backup storage beyond provider free allowance (varies by provider)",
        "Provisioned IOPS beyond baseline SSD throughput",
        "Read replicas, cross-region failover, and outbound egress",
        "Taxes/GST and extended support fees",
    ]

    return CostBreakdown(
        category="Database",
        hourly_cost=round(effective_hourly, 4),
        daily_cost=round(daily, 2),
        monthly_compute_cost=round(compute_mo, 2),
        monthly_storage_cost=round(storage_mo, 2),
        monthly_retrieval_cost=0.0,
        monthly_additional_cost=round(extra, 2),
        monthly_total_cost=round(total_mo, 2),
        annual_total_cost=round(annual, 2),
        budget_usd=budget_usd,
        budget_remaining=budget_rem,
        within_budget=within,
        included_charges=included,
        excluded_charges=excluded,
        formula_text=(
            f"(${hourly:.4f}/hr × {hours:.0f}h) + "
            f"({gb:.0f} GB × ${st_rate:.4f}/GB) + ${extra:.2f} = ${total_mo:.2f}/mo"
        ),
    )
