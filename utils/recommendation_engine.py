"""
Rule-based Cloud Recommendation Engine.

Strict decision rules:
1. HARD FILTER first: Reject any service that fails mandatory user requirements
   (region, OS/engine, storage class, minimum vCPU, minimum RAM).
2. Calculate accurate estimated monthly cost using `utils.cost_calculator`.
3. Separate options into:
   - Suitable & Within Budget (ranked lowest cost first)
   - Suitable but Over Budget (shown transparently if nothing fits budget)
4. Always explain WHY the recommended option was chosen and how it differs
   from the cheapest raw option when the cheapest option failed requirements.
5. Never claim a cost recommendation is a performance benchmark.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from utils.config import HOURS_PER_MONTH_DEFAULT
from utils.cost_calculator import (
    calculate_compute_cost,
    calculate_database_cost,
    calculate_storage_cost,
)


@dataclass
class UserRequirements:
    category: str = "Compute"            # 'Compute', 'Storage', 'Database'
    budget_usd: float = 100.0
    region_code: str = "Any"
    providers: List[str] = field(default_factory=lambda: ["AWS", "Azure", "GCP"])
    min_vcpu: float = 2.0
    min_ram_gb: float = 4.0
    storage_gb: float = 50.0
    monthly_hours: float = HOURS_PER_MONTH_DEFAULT
    os_or_engine: str = "Linux"          # 'Linux', 'Windows', 'MySQL', 'PostgreSQL', 'Any'
    storage_class: str = "Standard"      # For Storage category
    retrieval_gb: float = 0.0            # For Storage category
    availability_mode: str = "Any"       # For Database category


@dataclass
class RecommendationResult:
    recommended: Optional[Dict[str, Any]]
    alternatives: List[Dict[str, Any]]
    over_budget_matches: List[Dict[str, Any]]
    rejected_count: int
    cheapest_overall: Optional[Dict[str, Any]]
    explanation: str
    warnings: List[str] = field(default_factory=list)


def _estimate_row_cost(row: pd.Series, req: UserRequirements) -> Dict[str, Any]:
    """Compute monthly estimate dictionary for a single pricing row."""
    if req.category == "Compute":
        bd = calculate_compute_cost(
            hourly_price=float(row["price"]),
            monthly_hours=req.monthly_hours,
            storage_gb=req.storage_gb,
            storage_price_per_gb=float(row.get("storage_addon_per_gb") or 0.0),
            budget_usd=req.budget_usd,
        )
    elif req.category == "Storage":
        bd = calculate_storage_cost(
            price_per_gb_month=float(row["price"]),
            capacity_gb=req.storage_gb,
            retrieval_gb=req.retrieval_gb,
            retrieval_price_per_gb=float(row.get("retrieval_price_per_gb") or 0.0),
            budget_usd=req.budget_usd,
        )
    else:
        bd = calculate_database_cost(
            hourly_price=float(row["price"]),
            monthly_hours=req.monthly_hours,
            storage_gb=req.storage_gb,
            storage_price_per_gb=float(row.get("storage_addon_per_gb") or 0.0),
            budget_usd=req.budget_usd,
        )

    return {
        "provider": row["provider"],
        "service_name": row["service_name"],
        "sku_or_instance": row["sku_or_instance"],
        "region_code": row["region_code"],
        "provider_region": row["provider_region"],
        "vcpu": float(row.get("vcpu") or 0),
        "ram_gb": float(row.get("ram_gb") or 0),
        "os_or_engine": row.get("os_or_engine", "N/A"),
        "storage_class": row.get("storage_class", ""),
        "availability_mode": row.get("availability_mode", ""),
        "unit_price": float(row["price"]),
        "billing_unit": row["billing_unit"],
        "monthly_compute_cost": bd.monthly_compute_cost,
        "monthly_storage_cost": bd.monthly_storage_cost,
        "monthly_retrieval_cost": bd.monthly_retrieval_cost,
        "monthly_total_cost": bd.monthly_total_cost,
        "annual_total_cost": bd.annual_total_cost,
        "budget_remaining": bd.budget_remaining,
        "within_budget": bool(bd.within_budget) if bd.within_budget is not None else True,
        "formula_text": bd.formula_text,
        "source_name": row.get("source_name", ""),
        "retrieval_date": row.get("retrieval_date", ""),
        "data_status": row.get("data_status", "Sample Reference"),
        "features": row.get("features", ""),
        "assumptions": row.get("assumptions", ""),
    }


def recommend_services(df: pd.DataFrame, req: UserRequirements) -> RecommendationResult:
    """Apply strict rule-based filtering and ranking to recommend the best-fit option."""
    if df is None or df.empty:
        return RecommendationResult(
            recommended=None,
            alternatives=[],
            over_budget_matches=[],
            rejected_count=0,
            cheapest_overall=None,
            explanation="No pricing records are available for this category.",
            warnings=["Load baseline data or sync pricing APIs first."],
        )

    cat_df = df[df["category"] == req.category].copy()
    if cat_df.empty:
        return RecommendationResult(
            recommended=None,
            alternatives=[],
            over_budget_matches=[],
            rejected_count=0,
            cheapest_overall=None,
            explanation=f"No {req.category} pricing records found.",
        )

    # Track the raw cheapest option across the category (even if it fails requirements)
    all_priced = [_estimate_row_cost(row, req) for _, row in cat_df.iterrows()]
    cheapest_overall = min(all_priced, key=lambda x: x["monthly_total_cost"]) if all_priced else None

    # Apply mandatory hard requirement filters
    compatible: List[Dict[str, Any]] = []
    rejected = 0
    for _, row in cat_df.iterrows():
        if req.providers and row["provider"] not in req.providers:
            rejected += 1
            continue
        if req.region_code and req.region_code != "Any" and row["region_code"] != req.region_code:
            rejected += 1
            continue

        if req.category in ("Compute", "Database"):
            if float(row.get("vcpu") or 0) < req.min_vcpu:
                rejected += 1
                continue
            if float(row.get("ram_gb") or 0) < req.min_ram_gb:
                rejected += 1
                continue
            if req.os_or_engine and req.os_or_engine != "Any" and row.get("os_or_engine") != req.os_or_engine:
                rejected += 1
                continue
            if req.category == "Database" and req.availability_mode and req.availability_mode != "Any":
                if row.get("availability_mode") != req.availability_mode:
                    rejected += 1
                    continue
        elif req.category == "Storage":
            if req.storage_class and req.storage_class != "Any" and row.get("storage_class") != req.storage_class:
                rejected += 1
                continue

        compatible.append(_estimate_row_cost(row, req))

    compatible.sort(key=lambda x: (x["monthly_total_cost"], x["provider"], x["sku_or_instance"]))
    within_budget = [x for x in compatible if x["within_budget"]]
    over_budget = [x for x in compatible if not x["within_budget"]]

    warnings: List[str] = [
        "Recommendations are based on estimated cost and configuration requirements only — not live performance benchmarks."
    ]

    if not compatible:
        return RecommendationResult(
            recommended=None,
            alternatives=[],
            over_budget_matches=[],
            rejected_count=rejected,
            cheapest_overall=cheapest_overall,
            explanation=(
                f"No {req.category} services met all mandatory requirements "
                f"(rejected {rejected} incompatible options). Try lowering minimum vCPU/RAM, "
                f"changing region to 'Any', or switching OS/engine."
            ),
            warnings=warnings,
        )

    if within_budget:
        best = within_budget[0]
        alts = within_budget[1:6]
        reason = (
            f"**{best['provider']} {best['service_name']} ({best['sku_or_instance']})** in "
            f"**{best['region_code']}** is the lowest-cost service that satisfies **every** "
            f"mandatory requirement and stays within your **${req.budget_usd:,.2f}/mo** budget "
            f"(estimated **${best['monthly_total_cost']:,.2f}/mo**, leaving "
            f"**${best['budget_remaining']:,.2f}** remaining)."
        )
        if cheapest_overall and (
            cheapest_overall["provider"] != best["provider"]
            or cheapest_overall["sku_or_instance"] != best["sku_or_instance"]
            or cheapest_overall["region_code"] != best["region_code"]
        ):
            reason += (
                f" Although **{cheapest_overall['provider']} {cheapest_overall['sku_or_instance']}** "
                f"(${cheapest_overall['monthly_total_cost']:,.2f}/mo in {cheapest_overall['region_code']}) "
                f"is cheaper overall, it was **not selected** because it did not satisfy one or more "
                f"of your mandatory requirements (region, OS/engine, storage class, vCPU, or RAM)."
            )
        if best["data_status"] == "Sample Reference":
            warnings.append("The top recommendation uses Sample Reference pricing. Verify live pricing before purchasing.")
        return RecommendationResult(
            recommended=best,
            alternatives=alts,
            over_budget_matches=over_budget[:5],
            rejected_count=rejected,
            cheapest_overall=cheapest_overall,
            explanation=reason,
            warnings=warnings,
        )

    # Compatible options exist, but ALL exceed user's budget
    closest = over_budget[0]
    gap = closest["monthly_total_cost"] - req.budget_usd
    warnings.append(
        f"Every compatible option exceeds your ${req.budget_usd:,.2f}/mo budget. "
        f"The closest match is ${gap:,.2f}/mo over budget."
    )
    return RecommendationResult(
        recommended=None,
        alternatives=[],
        over_budget_matches=over_budget[:5],
        rejected_count=rejected,
        cheapest_overall=cheapest_overall,
        explanation=(
            f"{len(over_budget)} compatible {req.category} options met your technical requirements, "
            f"but **none** fit inside your **${req.budget_usd:,.2f}/mo** budget. "
            f"The closest compatible option is **{closest['provider']} {closest['sku_or_instance']}** "
            f"at **${closest['monthly_total_cost']:,.2f}/mo** (**${gap:,.2f}** above budget)."
        ),
        warnings=warnings,
    )
