"""
SQLite Database Manager for the Multi-Cloud Service Comparison Platform.

Provides safe initialization, duplicate-free upsert operations, clean query
helpers returning Pandas DataFrames, update audit logging, and recent
comparison history tracking.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pandas as pd

from database.schema import SCHEMA_SQL
from utils.config import DB_PATH, PROVIDERS

logger = logging.getLogger(__name__)


def utc_now_str() -> str:
    """Return current UTC timestamp as a readable ISO-like string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class DatabaseManager:
    """Handles all SQLite read/write operations safely."""

    def __init__(self, db_path: Path | str = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_database()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_database(self) -> None:
        """Create tables and seed static provider/service/source metadata."""
        try:
            with self._connect() as conn:
                conn.executescript(SCHEMA_SQL)
                self._seed_static_metadata(conn)
                conn.commit()
        except sqlite3.Error as exc:
            logger.exception("Database initialization failed: %s", exc)
            raise

    def _seed_static_metadata(self, conn: sqlite3.Connection) -> None:
        for code, info in PROVIDERS.items():
            conn.execute(
                """
                INSERT OR IGNORE INTO cloud_providers (code, full_name, website_url, pricing_url)
                VALUES (?, ?, ?, ?)
                """,
                (code, info["full_name"], info["docs_url"], info["pricing_url"]),
            )
            services = [
                ("Compute", info["compute_service"], f"Virtual machine compute service by {info['full_name']}"),
                ("Storage", info["storage_service"], f"Object storage service by {info['full_name']}"),
                ("Database", info["database_service"], f"Managed relational database service by {info['full_name']}"),
            ]
            for category, sname, desc in services:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO cloud_services (provider_code, category, service_name, description)
                    VALUES (?, ?, ?, ?)
                    """,
                    (code, category, sname, desc),
                )

        default_sources = [
            ("azure_retail_api", "Azure", "Azure Retail Prices API",
             "https://prices.azure.com/api/retail/prices", 0,
             "Public official Azure REST API — no credentials required."),
            ("aws_bulk_pricing", "AWS", "AWS Price List Bulk API",
             "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json", 0,
             "Public official AWS JSON offer files — no AWS credentials required."),
            ("gcp_billing_catalog", "GCP", "Google Cloud Billing Catalog API",
             "https://cloudbilling.googleapis.com/v1/services", 1,
             "Requires a GCP API key restricted to Cloud Billing API."),
            ("sample_reference", "ALL", "Sample Reference Dataset",
             "", 0,
             "Local baseline dataset included for offline learning and demonstration."),
        ]
        for key, pcode, sname, url, auth, notes in default_sources:
            conn.execute(
                """
                INSERT OR IGNORE INTO pricing_sources
                    (source_key, provider_code, source_name, source_url, auth_required, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (key, pcode, sname, url, auth, notes),
            )

    def upsert_pricing_records(
        self,
        records: List[Dict[str, Any]],
        prefer_live_over_sample: bool = True,
    ) -> int:
        """
        Insert or update normalized pricing records without creating duplicates.

        If `prefer_live_over_sample` is True, an existing 'API Retrieved' record
        will NOT be overwritten by a 'Sample Reference' record.
        Returns the number of inserted/updated rows.
        """
        if not records:
            return 0

        count = 0
        with self._connect() as conn:
            source_map = {
                row["source_key"]: row["id"]
                for row in conn.execute("SELECT id, source_key FROM pricing_sources").fetchall()
            }

            for rec in records:
                price = float(rec.get("price", 0.0))
                if price < 0:
                    continue

                provider_code = str(rec["provider_code"]).strip()
                category = str(rec["category"]).strip()
                service_name = str(rec["service_name"]).strip()
                sku = str(rec["sku_or_instance"]).strip()
                region_code = str(rec["region_code"]).strip()
                provider_region = str(rec["provider_region"]).strip()
                vcpu = float(rec.get("vcpu") or 0)
                ram_gb = float(rec.get("ram_gb") or 0)
                storage_type = str(rec.get("storage_type") or "").strip()
                storage_class = str(rec.get("storage_class") or "").strip()
                os_or_engine = str(rec.get("os_or_engine") or "").strip()
                availability_mode = str(rec.get("availability_mode") or "").strip()
                features = str(rec.get("features") or "").strip()

                conn.execute(
                    """
                    INSERT INTO service_configurations (
                        provider_code, category, service_name, sku_or_instance,
                        region_code, provider_region, vcpu, ram_gb, storage_type,
                        storage_class, os_or_engine, availability_mode, features
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(
                        provider_code, category, service_name, sku_or_instance,
                        provider_region, os_or_engine, storage_class, availability_mode
                    ) DO UPDATE SET
                        region_code = excluded.region_code,
                        vcpu = CASE WHEN excluded.vcpu > 0 THEN excluded.vcpu ELSE service_configurations.vcpu END,
                        ram_gb = CASE WHEN excluded.ram_gb > 0 THEN excluded.ram_gb ELSE service_configurations.ram_gb END,
                        storage_type = CASE WHEN excluded.storage_type != '' THEN excluded.storage_type ELSE service_configurations.storage_type END,
                        features = CASE WHEN excluded.features != '' THEN excluded.features ELSE service_configurations.features END
                    """,
                    (
                        provider_code, category, service_name, sku,
                        region_code, provider_region, vcpu, ram_gb, storage_type,
                        storage_class, os_or_engine, availability_mode, features,
                    ),
                )

                cfg_row = conn.execute(
                    """
                    SELECT id FROM service_configurations
                    WHERE provider_code = ? AND category = ? AND service_name = ?
                      AND sku_or_instance = ? AND provider_region = ?
                      AND os_or_engine = ? AND storage_class = ? AND availability_mode = ?
                    """,
                    (
                        provider_code, category, service_name, sku,
                        provider_region, os_or_engine, storage_class, availability_mode,
                    ),
                ).fetchone()
                config_id = cfg_row["id"]

                pricing_model = str(rec.get("pricing_model") or "On-Demand").strip()
                billing_unit = str(rec.get("billing_unit") or "per hour").strip()
                currency = str(rec.get("currency") or "USD").strip().upper()
                new_status = str(rec.get("data_status") or "Sample Reference").strip()

                if prefer_live_over_sample and new_status == "Sample Reference":
                    existing = conn.execute(
                        """
                        SELECT data_status FROM pricing_records
                        WHERE config_id = ? AND pricing_model = ? AND billing_unit = ? AND currency = ?
                        """,
                        (config_id, pricing_model, billing_unit, currency),
                    ).fetchone()
                    if existing and existing["data_status"] in ("API Retrieved", "Manually Verified"):
                        continue

                source_key = rec.get("source_key", "sample_reference")
                source_id = source_map.get(source_key)

                conn.execute(
                    """
                    INSERT INTO pricing_records (
                        config_id, source_id, price, currency, billing_unit,
                        pricing_model, retrieval_price_per_gb, storage_addon_per_gb,
                        min_storage_days, data_transfer_note, assumptions,
                        source_name, source_url, retrieval_date, data_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(config_id, pricing_model, billing_unit, currency)
                    DO UPDATE SET
                        source_id = excluded.source_id,
                        price = excluded.price,
                        retrieval_price_per_gb = excluded.retrieval_price_per_gb,
                        storage_addon_per_gb = excluded.storage_addon_per_gb,
                        min_storage_days = excluded.min_storage_days,
                        data_transfer_note = excluded.data_transfer_note,
                        assumptions = excluded.assumptions,
                        source_name = excluded.source_name,
                        source_url = excluded.source_url,
                        retrieval_date = excluded.retrieval_date,
                        data_status = excluded.data_status
                    """,
                    (
                        config_id,
                        source_id,
                        price,
                        currency,
                        billing_unit,
                        pricing_model,
                        float(rec.get("retrieval_price_per_gb") or 0.0),
                        float(rec.get("storage_addon_per_gb") or 0.0),
                        int(rec.get("min_storage_days") or 0),
                        str(rec.get("data_transfer_note") or ""),
                        str(rec.get("assumptions") or ""),
                        str(rec.get("source_name") or "Sample Reference Dataset"),
                        str(rec.get("source_url") or ""),
                        str(rec.get("retrieval_date") or utc_now_str()),
                        new_status,
                    ),
                )
                count += 1

            conn.commit()
        return count

    def get_pricing_dataframe(self, category: Optional[str] = None) -> pd.DataFrame:
        """Return joined configuration + pricing records as a Pandas DataFrame."""
        query = """
            SELECT
                p.id AS pricing_id,
                c.provider_code AS provider,
                cp.full_name AS provider_full_name,
                c.category,
                c.service_name,
                c.sku_or_instance,
                c.region_code,
                c.provider_region,
                c.vcpu,
                c.ram_gb,
                c.storage_type,
                c.storage_class,
                c.os_or_engine,
                c.availability_mode,
                c.features,
                p.price,
                p.currency,
                p.billing_unit,
                p.pricing_model,
                p.retrieval_price_per_gb,
                p.storage_addon_per_gb,
                p.min_storage_days,
                p.data_transfer_note,
                p.assumptions,
                p.source_name,
                p.source_url,
                p.retrieval_date,
                p.data_status
            FROM pricing_records p
            JOIN service_configurations c ON p.config_id = c.id
            JOIN cloud_providers cp ON c.provider_code = cp.code
        """
        params: tuple[Any, ...] = ()
        if category:
            query += " WHERE c.category = ?"
            params = (category,)
        query += " ORDER BY c.category, c.provider_code, p.price ASC"

        with self._connect() as conn:
            return pd.read_sql_query(query, conn, params=params)

    def get_record_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM pricing_records").fetchone()
            return int(row["cnt"]) if row else 0

    def log_update_history(
        self,
        provider_code: str,
        category: str,
        source_name: str,
        status: str,
        records_updated: int,
        message: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pricing_update_history
                    (provider_code, category, source_name, status, records_updated, message, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (provider_code, category, source_name, status, records_updated, message, utc_now_str()),
            )
            conn.commit()

    def get_update_history(self, limit: int = 30) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                """
                SELECT provider_code, category, source_name, status, records_updated, message, updated_at
                FROM pricing_update_history
                ORDER BY id DESC
                LIMIT ?
                """,
                conn,
                params=(limit,),
            )

    def log_comparison(
        self,
        category: str,
        summary: str,
        region_code: str = "",
        budget_usd: Optional[float] = None,
        best_provider: str = "",
        best_service: str = "",
        estimated_monthly_usd: Optional[float] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO comparison_history
                    (category, summary, region_code, budget_usd, best_provider, best_service, estimated_monthly_usd, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    category,
                    summary,
                    region_code,
                    budget_usd,
                    best_provider,
                    best_service,
                    estimated_monthly_usd,
                    utc_now_str(),
                ),
            )
            conn.commit()

    def get_recent_comparisons(self, limit: int = 8) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                """
                SELECT category, summary, region_code, budget_usd, best_provider,
                       best_service, estimated_monthly_usd, created_at
                FROM comparison_history
                ORDER BY id DESC
                LIMIT ?
                """,
                conn,
                params=(limit,),
            )

    def get_pricing_sources(self) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                "SELECT source_key, provider_code, source_name, source_url, auth_required, notes FROM pricing_sources",
                conn,
            )

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Calculate real, live summary figures directly from SQLite tables."""
        with self._connect() as conn:
            total_records = conn.execute("SELECT COUNT(*) FROM pricing_records").fetchone()[0]
            total_services = conn.execute("SELECT COUNT(*) FROM cloud_services").fetchone()[0]
            categories = conn.execute("SELECT COUNT(DISTINCT category) FROM cloud_services").fetchone()[0]
            providers = conn.execute("SELECT COUNT(*) FROM cloud_providers").fetchone()[0]
            api_live_count = conn.execute(
                "SELECT COUNT(*) FROM pricing_records WHERE data_status = 'API Retrieved'"
            ).fetchone()[0]
            verified_count = conn.execute(
                "SELECT COUNT(*) FROM pricing_records WHERE data_status = 'Manually Verified'"
            ).fetchone()[0]
            sample_count = conn.execute(
                "SELECT COUNT(*) FROM pricing_records WHERE data_status = 'Sample Reference'"
            ).fetchone()[0]
            last_updated_row = conn.execute("SELECT MAX(retrieval_date) FROM pricing_records").fetchone()
            last_updated = last_updated_row[0] if last_updated_row and last_updated_row[0] else "Never"

            # Lowest estimated monthly compute price (730h)
            lowest_compute_row = conn.execute(
                """
                SELECT MIN(p.price * 730) FROM pricing_records p
                JOIN service_configurations c ON p.config_id = c.id
                WHERE c.category = 'Compute' AND p.billing_unit = 'per hour'
                """
            ).fetchone()
            lowest_monthly_compute = float(lowest_compute_row[0]) if lowest_compute_row and lowest_compute_row[0] is not None else 0.0

            # Lowest storage price per 100 GB/month
            lowest_storage_row = conn.execute(
                """
                SELECT MIN(p.price * 100) FROM pricing_records p
                JOIN service_configurations c ON p.config_id = c.id
                WHERE c.category = 'Storage' AND p.billing_unit = 'per GB/month'
                """
            ).fetchone()
            lowest_storage_100gb = float(lowest_storage_row[0]) if lowest_storage_row and lowest_storage_row[0] is not None else 0.0

            provider_counts_df = pd.read_sql_query(
                """
                SELECT c.provider_code AS provider, COUNT(*) AS count
                FROM pricing_records p
                JOIN service_configurations c ON p.config_id = c.id
                GROUP BY c.provider_code
                """,
                conn,
            )

        return {
            "total_records": int(total_records),
            "total_services": int(total_services),
            "total_categories": int(categories),
            "total_providers": int(providers),
            "api_live_count": int(api_live_count),
            "verified_count": int(verified_count),
            "sample_count": int(sample_count),
            "last_updated": last_updated,
            "lowest_monthly_compute": lowest_monthly_compute,
            "lowest_storage_100gb": lowest_storage_100gb,
            "provider_counts": dict(zip(provider_counts_df["provider"], provider_counts_df["count"])),
        }
