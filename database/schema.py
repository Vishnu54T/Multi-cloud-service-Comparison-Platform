"""
SQLite database schema definitions for the Multi-Cloud Service Comparison Platform.

Tables:
1. cloud_providers       - AWS, Azure, GCP metadata
2. cloud_services        - EC2, S3, RDS, Azure VMs, Blob, Azure DB, GCE, GCS, Cloud SQL
3. pricing_sources       - Official API endpoints or baseline dataset sources
4. service_configurations- Normalized hardware/tier specs per provider
5. pricing_records       - Normalized pricing entries with source, date, and status
6. pricing_update_history- Audit log of every API sync or dataset load
7. comparison_history    - Recent user comparisons shown on Dashboard
"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cloud_providers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,           -- 'AWS', 'Azure', 'GCP'
    full_name TEXT NOT NULL,
    website_url TEXT,
    pricing_url TEXT
);

CREATE TABLE IF NOT EXISTS cloud_services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_code TEXT NOT NULL,
    category TEXT NOT NULL,              -- 'Compute', 'Storage', 'Database'
    service_name TEXT NOT NULL,
    description TEXT,
    UNIQUE(provider_code, category, service_name),
    FOREIGN KEY (provider_code) REFERENCES cloud_providers(code)
);

CREATE TABLE IF NOT EXISTS pricing_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key TEXT NOT NULL UNIQUE,     -- e.g. 'azure_retail_api', 'aws_bulk_ec2', 'baseline_csv'
    provider_code TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT,
    auth_required INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS service_configurations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_code TEXT NOT NULL,
    category TEXT NOT NULL,              -- 'Compute', 'Storage', 'Database'
    service_name TEXT NOT NULL,
    sku_or_instance TEXT NOT NULL,
    region_code TEXT NOT NULL,           -- Normalized region e.g. 'US East'
    provider_region TEXT NOT NULL,       -- Native code e.g. 'us-east-1', 'eastus', 'us-central1'
    vcpu REAL DEFAULT 0,
    ram_gb REAL DEFAULT 0,
    storage_type TEXT DEFAULT '',        -- e.g. 'SSD / EBS', 'Standard', 'Infrequent Access', 'Archive'
    storage_class TEXT DEFAULT '',       -- Normalized class for Storage
    os_or_engine TEXT DEFAULT '',        -- 'Linux', 'Windows', 'MySQL', 'PostgreSQL', 'N/A'
    availability_mode TEXT DEFAULT '',   -- 'Single-AZ', 'Multi-AZ', 'LRS', 'Regional', etc.
    features TEXT DEFAULT '',
    UNIQUE(provider_code, category, service_name, sku_or_instance, provider_region, os_or_engine, storage_class, availability_mode)
);

CREATE TABLE IF NOT EXISTS pricing_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    config_id INTEGER NOT NULL,
    source_id INTEGER,
    price REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    billing_unit TEXT NOT NULL,          -- 'per hour', 'per GB/month'
    pricing_model TEXT NOT NULL DEFAULT 'On-Demand',
    retrieval_price_per_gb REAL DEFAULT 0,
    storage_addon_per_gb REAL DEFAULT 0, -- Default OS disk/storage assumption where applicable
    min_storage_days INTEGER DEFAULT 0,
    data_transfer_note TEXT DEFAULT '',
    assumptions TEXT DEFAULT '',
    source_name TEXT NOT NULL,
    source_url TEXT DEFAULT '',
    retrieval_date TEXT NOT NULL,        -- ISO timestamp YYYY-MM-DD HH:MM:SS
    data_status TEXT NOT NULL,           -- 'API Retrieved', 'Manually Verified', 'Sample Reference'
    UNIQUE(config_id, pricing_model, billing_unit, currency),
    FOREIGN KEY (config_id) REFERENCES service_configurations(id) ON DELETE CASCADE,
    FOREIGN KEY (source_id) REFERENCES pricing_sources(id)
);

CREATE TABLE IF NOT EXISTS pricing_update_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_code TEXT NOT NULL,
    category TEXT NOT NULL,
    source_name TEXT NOT NULL,
    status TEXT NOT NULL,                -- 'Success', 'Partial', 'Fallback', 'Error'
    records_updated INTEGER NOT NULL DEFAULT 0,
    message TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comparison_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,              -- 'Compute', 'Storage', 'Database', 'Calculator', 'Recommendation'
    summary TEXT NOT NULL,
    region_code TEXT DEFAULT '',
    budget_usd REAL,
    best_provider TEXT DEFAULT '',
    best_service TEXT DEFAULT '',
    estimated_monthly_usd REAL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_config_lookup
    ON service_configurations(category, provider_code, region_code);
CREATE INDEX IF NOT EXISTS idx_pricing_status
    ON pricing_records(data_status, retrieval_date);
"""
