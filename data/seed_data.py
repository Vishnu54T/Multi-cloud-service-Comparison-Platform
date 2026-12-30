"""
Seed loader that imports the baseline CSV datasets into SQLite.
Clearly marks records as 'Sample Reference' and NEVER overwrites
existing 'API Retrieved' or 'Manually Verified' prices.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict

import pandas as pd

from database.db_manager import DatabaseManager
from utils.config import (
    SAMPLE_COMPUTE_CSV,
    SAMPLE_DATABASE_CSV,
    SAMPLE_STORAGE_CSV,
)

logger = logging.getLogger(__name__)


def _csv_to_records(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        logger.warning("Baseline CSV not found: %s", csv_path)
        return []
    df = pd.read_csv(csv_path)
    df = df.fillna("")
    records = df.to_dict(orient="records")
    for r in records:
        r["source_key"] = "sample_reference"
    return records


def seed_baseline_data(db: DatabaseManager, force: bool = False) -> Dict[str, int]:
    """
    Populate SQLite from sample CSV files if empty (or if `force=True`).
    Even when `force=True`, live 'API Retrieved' prices are preserved.
    """
    if not force and db.get_record_count() > 0:
        return {"Compute": 0, "Storage": 0, "Database": 0}

    counts = {}
    for label, path in [
        ("Compute", SAMPLE_COMPUTE_CSV),
        ("Storage", SAMPLE_STORAGE_CSV),
        ("Database", SAMPLE_DATABASE_CSV),
    ]:
        recs = _csv_to_records(path)
        inserted = db.upsert_pricing_records(recs, prefer_live_over_sample=True)
        counts[label] = inserted

    total = sum(counts.values())
    if total > 0:
        db.log_update_history(
            provider_code="ALL",
            category="All",
            source_name="Sample Reference Dataset",
            status="Success",
            records_updated=total,
            message=f"Loaded baseline CSV reference records ({counts}).",
        )
    return counts
