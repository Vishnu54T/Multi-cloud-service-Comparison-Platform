"""
Reusable filtering and closest-match helpers shared across comparison pages.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import pandas as pd


def filter_pricing_df(
    df: pd.DataFrame,
    *,
    providers: Optional[List[str]] = None,
    category: Optional[str] = None,
    region: Optional[str] = None,
    os_or_engine: Optional[str] = None,
    storage_class: Optional[str] = None,
    min_vcpu: Optional[float] = None,
    max_vcpu: Optional[float] = None,
    min_ram: Optional[float] = None,
    max_ram: Optional[float] = None,
    availability_mode: Optional[str] = None,
    price_range: Optional[Tuple[float, float]] = None,
) -> pd.DataFrame:
    """Apply active filters safely without mutating the original DataFrame."""
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()
    if providers:
        out = out[out["provider"].isin(providers)]
    if category and category != "All":
        out = out[out["category"] == category]
    if region and region != "All":
        out = out[out["region_code"] == region]
    if os_or_engine and os_or_engine != "All":
        out = out[out["os_or_engine"] == os_or_engine]
    if storage_class and storage_class != "All":
        out = out[out["storage_class"] == storage_class]
    if availability_mode and availability_mode != "All":
        out = out[out["availability_mode"] == availability_mode]
    if min_vcpu is not None:
        out = out[out["vcpu"] >= min_vcpu]
    if max_vcpu is not None:
        out = out[out["vcpu"] <= max_vcpu]
    if min_ram is not None:
        out = out[out["ram_gb"] >= min_ram]
    if max_ram is not None:
        out = out[out["ram_gb"] <= max_ram]
    if price_range is not None:
        lo, hi = price_range
        out = out[(out["price"] >= lo) & (out["price"] <= hi)]

    return out.reset_index(drop=True)


def find_closest_matches(
    df: pd.DataFrame,
    target_vcpu: float,
    target_ram: float,
    limit: int = 6,
) -> pd.DataFrame:
    """
    When an exact vCPU/RAM configuration is unavailable, find the closest
    alternatives sorted by normalized distance and explain the difference.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()
    v_den = max(target_vcpu, 1.0)
    r_den = max(target_ram, 1.0)
    out["_dist"] = (
        ((out["vcpu"] - target_vcpu).abs() / v_den)
        + ((out["ram_gb"] - target_ram).abs() / r_den)
    )

    def _diff_note(row: pd.Series) -> str:
        dv = float(row["vcpu"]) - target_vcpu
        dr = float(row["ram_gb"]) - target_ram
        parts = []
        if dv != 0:
            parts.append(f"{dv:+.0f} vCPU")
        if dr != 0:
            parts.append(f"{dr:+.1f} GiB RAM" if dr % 1 else f"{dr:+.0f} GiB RAM")
        return ", ".join(parts) if parts else "Exact match"

    out["spec_difference"] = out.apply(_diff_note, axis=1)
    return out.sort_values(["_dist", "price"]).drop(columns=["_dist"]).head(limit).reset_index(drop=True)
