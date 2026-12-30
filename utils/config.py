"""
Central configuration, constants, region mappings, and glossary tooltips
for the Multi-Cloud Service Comparison Platform.

Keeping shared settings in one place makes the codebase easier for
beginners to understand and update.
"""

from pathlib import Path

# ------------------------------------------------------------------
# Paths (deployment-safe using pathlib relative to project root)
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
DB_PATH = DATA_DIR / "cloud_comparison.db"
STYLES_PATH = ASSETS_DIR / "styles.css"

SAMPLE_COMPUTE_CSV = DATA_DIR / "sample_compute.csv"
SAMPLE_STORAGE_CSV = DATA_DIR / "sample_storage.csv"
SAMPLE_DATABASE_CSV = DATA_DIR / "sample_database.csv"

# ------------------------------------------------------------------
# Application Metadata
# ------------------------------------------------------------------
APP_NAME = "CloudCompare"
APP_TITLE = "Multi-Cloud Service Comparison Platform"
APP_TAGLINE = "Compare compute, storage, and database services across AWS, Microsoft Azure, and Google Cloud."
APP_VERSION = "2.5.0"

# ------------------------------------------------------------------
# Provider Branding & Metadata
# ------------------------------------------------------------------
PROVIDERS = {
    "AWS": {
        "full_name": "Amazon Web Services",
        "short_name": "AWS",
        "color": "#EA580C",       # Accessible amber-orange
        "soft_bg": "#FFF7ED",
        "border": "#FED7AA",
        "compute_service": "Amazon EC2",
        "storage_service": "Amazon S3",
        "database_service": "Amazon RDS",
        "pricing_url": "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json",
        "docs_url": "https://aws.amazon.com/pricing/",
    },
    "Azure": {
        "full_name": "Microsoft Azure",
        "short_name": "Azure",
        "color": "#0284C7",       # Azure sky blue
        "soft_bg": "#F0F9FF",
        "border": "#BAE6FD",
        "compute_service": "Azure Virtual Machines",
        "storage_service": "Azure Blob Storage",
        "database_service": "Azure Database",
        "pricing_url": "https://prices.azure.com/api/retail/prices",
        "docs_url": "https://azure.microsoft.com/en-us/pricing/",
    },
    "GCP": {
        "full_name": "Google Cloud Platform",
        "short_name": "GCP",
        "color": "#16A34A",       # Accessible emerald green
        "soft_bg": "#F0FDF4",
        "border": "#BBF7D0",
        "compute_service": "Google Compute Engine",
        "storage_service": "Google Cloud Storage",
        "database_service": "Google Cloud SQL",
        "pricing_url": "https://cloudbilling.googleapis.com/v1/services",
        "docs_url": "https://cloud.google.com/pricing",
    },
}

PROVIDER_COLORS = {k: v["color"] for k, v in PROVIDERS.items()}

# ------------------------------------------------------------------
# Standardized Regions mapped to each provider's native region codes
# ------------------------------------------------------------------
REGIONS = {
    "US East": {
        "display": "US East (Virginia / Iowa)",
        "AWS": "us-east-1",
        "Azure": "eastus",
        "GCP": "us-central1",
        "aws_location": "US East (N. Virginia)",
    },
    "US West": {
        "display": "US West (Oregon / Washington)",
        "AWS": "us-west-2",
        "Azure": "westus2",
        "GCP": "us-west1",
        "aws_location": "US West (Oregon)",
    },
    "Europe West": {
        "display": "Europe West (Ireland / Netherlands / Belgium)",
        "AWS": "eu-west-1",
        "Azure": "westeurope",
        "GCP": "europe-west1",
        "aws_location": "EU (Ireland)",
    },
    "Asia Pacific - India": {
        "display": "Asia Pacific - India (Mumbai / Pune)",
        "AWS": "ap-south-1",
        "Azure": "centralindia",
        "GCP": "asia-south1",
        "aws_location": "Asia Pacific (Mumbai)",
    },
    "Asia Pacific - Singapore": {
        "display": "Asia Pacific - Singapore",
        "AWS": "ap-southeast-1",
        "Azure": "southeastasia",
        "GCP": "asia-southeast1",
        "aws_location": "Asia Pacific (Singapore)",
    },
}

# Storage classes with plain-English explanations (no false equivalence)
STORAGE_CLASSES = {
    "Standard": {
        "label": "Standard (Hot)",
        "description": "Best for frequently accessed data such as websites, mobile app media, and active backups. Highest monthly storage cost, lowest retrieval cost.",
        "examples": "S3 Standard · Azure Blob Hot · GCS Standard",
    },
    "Infrequent Access": {
        "label": "Infrequent Access (Cool)",
        "description": "Best for data accessed less than once a month (reports, older logs). Lower storage fee, but charges apply per GB retrieved and minimum storage durations may apply.",
        "examples": "S3 Standard-IA · Azure Blob Cool · GCS Nearline",
    },
    "Archive": {
        "label": "Archive (Cold)",
        "description": "Lowest storage price for long-term compliance and backups rarely read. Retrieval takes minutes to hours and carries higher retrieval fees plus minimum retention periods.",
        "examples": "S3 Glacier Flexible · Azure Blob Archive · GCS Archive",
    },
}

# Data status labels (strict transparency between live API and baseline data)
DATA_STATUS_API = "API Retrieved"
DATA_STATUS_VERIFIED = "Manually Verified"
DATA_STATUS_SAMPLE = "Sample Reference"

# Default currency fallback (only used if live FX endpoint is unreachable)
DEFAULT_USD_TO_INR_FALLBACK = 93.00
DEFAULT_FX_FALLBACK_SOURCE = "Cached reference rate (93.00 INR/USD — live FX API unavailable)"
HOURS_PER_MONTH_DEFAULT = 730  # Industry standard: 24 * 365 / 12 = 730 hours

# Glossary tooltips for beginners
TOOLTIPS = {
    "vCPU": "Virtual CPU — a slice of a physical server processor assigned to your cloud machine.",
    "RAM": "Memory in GiB (gigabytes) available to running programs and databases.",
    "Region": "The physical geographic location of the cloud data center hosting your service. Regions differ in price and latency.",
    "Pricing Model": "On-Demand / Pay-As-You-Go means you pay only while the resource runs, with no long-term commitment.",
    "Storage Class": "Defines how quickly and cheaply you can access stored files. Hot costs more to store but less to read; Archive is the opposite.",
    "Egress": "Outbound data transfer leaving the cloud provider's data center to the internet, which is usually billed separately.",
    "Retrieval Charge": "Extra fee per GB read back from Infrequent Access or Archive storage classes.",
    "Single-AZ": "Single Availability Zone — runs in one data center building. Lower cost, suitable for development or non-critical apps.",
    "Multi-AZ": "Multiple Availability Zones — keeps a synchronized standby copy in another building for high availability (higher cost).",
    "API Retrieved": "Price fetched directly from the official cloud provider pricing API during a sync.",
    "Manually Verified": "Price checked against the official cloud provider pricing calculator or published list, stored locally as a reference.",
    "Sample Reference": "Illustrative baseline dataset included so the app works offline and for learning. Always verify before real production purchases.",
}
