# Multi-Cloud Service Comparison Platform

A centralized, interactive web application for comparing **Compute**, **Storage**, and **Database** services across **Amazon Web Services (AWS)**, **Microsoft Azure**, and **Google Cloud Platform (GCP)**.

Built as a **Level 2.5** B.Tech Computer Science Engineering (**Cloud Technologies**) project with **Streamlit**, **Plotly**, **Pandas**, **SQLite**, **ReportLab**, **Pytest**, and real official cloud pricing API integrations.

---

## Key Features

- **Unified SaaS Dashboard:** Real KPIs calculated dynamically from SQLite, provider overview cards, interactive Plotly charts, quick comparison shortcuts, and recent comparison history.
- **Compute Comparison (`EC2` vs `Azure VMs` vs `Compute Engine`):** Filter by provider, region, OS (`Linux`/`Windows`), vCPU, RAM, monthly usage hours, attached block storage, and budget. Shows closest matching specs if an exact match is unavailable.
- **Storage Comparison (`S3` vs `Azure Blob` vs `Cloud Storage`):** Compares `Standard (Hot)`, `Infrequent Access (Cool)`, and `Archive (Cold)` tiers including capacity, retrieval fees, minimum retention days, and clear feature differences.
- **Database Comparison (`RDS` vs `Azure Database` vs `Cloud SQL`):** Compares `MySQL` and `PostgreSQL` across `Single-AZ` and `Multi-AZ` modes with storage & backup assumptions clearly stated.
- **Centralized Cloud Cost Calculator:** Hourly, daily, monthly, and annual estimates with budget validation, interactive breakdown donut chart, exact formula display, and explicit included/excluded charges.
- **Rule-Based Recommendation Engine:** Enforces mandatory technical requirements *first*, then ranks compatible services by estimated monthly cost within budget. Explains why a cheaper raw option was rejected if it failed mandatory specs.
- **Official Cloud Pricing APIs & Data Transparency:**
  - **Microsoft Azure:** Live **Azure Retail Prices API** (`VMs`, `Blob Storage`, `MySQL`/`PostgreSQL`) — *no credentials required*.
  - **AWS:** Live **AWS Price List Bulk API** for **Amazon S3** regional JSON offers (~0.5 MB) — *no credentials required*.
  - **Google Cloud:** **Cloud Billing Catalog API** integration ready — requires optional `GCP_API_KEY`.
  - **Currency Conversion:** Live **USD → INR** conversion via `open.er-api.com` (with clearly labeled cached fallback if offline).
  - Every record is explicitly tagged as `API Retrieved`, `Manually Verified`, or `Sample Reference`.
- **CSV & PDF Report Generation:** Download filtered or full-catalog datasets as CSV or formatted academic/business PDF reports featuring a vector bar chart, requirements table, recommendation box, sources, and assumptions.
- **Automated Testing:** 19 unit & integration tests covering calculations, recommendation rules, SQLite deduplication, live-over-sample priority, filters, API pagination/failures, currency formatting, and CSV/PDF export.

---

## Project Folder Structure

```text
Multi_Cloud_Service_Comparison/
├── app.py                     # Main Streamlit entry point & custom sidebar navigation
├── .streamlit/config.toml     # Theme configuration (Navy / Blue / White)
├── assets/
│   └── styles.css             # Custom SaaS styling (cards, badges, sidebar, layout)
├── database/
│   ├── __init__.py
│   ├── schema.py              # 7 normalized SQLite tables
│   └── db_manager.py          # Duplicate-safe upserts, queries, history & KPIs
├── data/
│   ├── seed_data.py           # Baseline CSV loader (never overwrites live API data)
│   ├── sample_compute.csv     # Baseline Sample Reference compute dataset
│   ├── sample_storage.csv     # Baseline Sample Reference storage dataset
│   └── sample_database.csv    # Baseline Sample Reference database dataset
├── services/
│   ├── __init__.py
│   ├── azure_service.py       # Live Azure Retail Prices API (pagination + filters)
│   ├── aws_service.py         # Live AWS S3 regional bulk JSON API
│   ├── gcp_service.py         # GCP Billing Catalog API (uses GCP_API_KEY)
│   └── fx_service.py          # Live USD -> INR exchange rate service
├── utils/
│   ├── __init__.py
│   ├── config.py              # Shared constants, region map, tooltips, paths
│   ├── data_normalizer.py     # Unified schema normalizer for API responses
│   ├── cost_calculator.py     # Pure compute / storage / database formulas
│   ├── recommendation_engine.py # Hard-filter + cost-ranking engine
│   ├── filters.py             # Filtering + closest-match finder
│   ├── validators.py          # Input validation helpers
│   └── ui_components.py       # Reusable cards, badges, glossary & Plotly styling
├── views/                     # 9 UI pages (named views/ to prevent duplicate auto-sidebar)
│   ├── __init__.py
│   ├── dashboard.py
│   ├── compute.py
│   ├── storage.py
│   ├── database.py
│   ├── cost_calculator.py
│   ├── recommendations.py
│   ├── pricing.py
│   ├── reports.py
│   └── about.py
├── reports/
│   ├── __init__.py
│   └── report_generator.py    # Pandas CSV & ReportLab PDF generator
├── tests/
│   ├── test_calculations.py
│   ├── test_recommendations.py
│   ├── test_data.py
│   └── test_services.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Quick Start (Run Locally)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```
*(On Windows, if `python` points to another environment, use `py -m pip install -r requirements.txt`.)*

### 2. Optional: Configure GCP API Key
Copy `.env.example` to `.env` if you want live Google Cloud Storage SKU sync:
```bash
GCP_API_KEY=your-restricted-cloud-billing-api-key
```
*(The app works completely without any API key using live Azure + AWS S3 APIs and clearly labeled Sample Reference data.)*

### 3. Run the Application
```bash
streamlit run app.py
```
*(Or on Windows: `py -m streamlit run app.py`)*

### 4. Run Automated Tests
```bash
pytest -v
```
*(Or on Windows: `py -m pytest -v`)*

---

## Cost Calculation Formulas

| Category | Formula |
| --- | --- |
| **Compute** | `(Hourly VM Price × Usage Hours) + (Block Storage GB × Regional SSD Rate) + Additional` |
| **Storage** | `(Capacity GB × Price/GB-mo) + (Retrieved GB × Retrieval Fee/GB) + Additional` |
| **Database** | `(Hourly DB Price × Usage Hours) + (Allocated SSD GB × DB Storage Rate) + Additional` |

- Default full month = **730 hours** (`24 × 365 ÷ 12`).
- Annual estimate = `Monthly Total × 12`.
- Excluded charges (always noted in UI & PDF): outbound internet egress, load balancers, static IPs, snapshots/extended backups, API request fees (PUT/GET), early deletion penalties, Reserved/Savings discounts, and taxes/GST.

---

## Deploy to Streamlit Community Cloud

1. Push this project folder to a **GitHub** repository (ensure `.env` and `.streamlit/secrets.toml` are NOT committed — they are listed in `.gitignore`).
2. Go to [https://share.streamlit.io/](https://share.streamlit.io/) and sign in with GitHub.
3. Click **New app**, select your repository, branch (`main`), and main file path `app.py`.
4. *(Optional)* Open **Advanced settings → Secrets** and add:
   ```toml
   GCP_API_KEY = "your-restricted-key"
   ```
5. Click **Deploy**.

> **Important SQLite Note:** On hosted infrastructure like Streamlit Community Cloud, local SQLite (`data/cloud_comparison.db`) is automatically created and seeded on startup, **but** any newly synced live API records or comparison history will reset when the app container restarts/sleeps. For permanent multi-user persistence in production, swap the database layer for a hosted PostgreSQL database (e.g., Supabase or Neon).

---

## Honest Limitations

- **AWS EC2 & RDS Bulk JSON Size:** Official AWS regional bulk offer files for EC2 and RDS range from ~32 MB to hundreds of MBs, so interactive web sync fetches **live AWS S3 prices** (~0.5 MB/region) while keeping clearly labeled Sample Reference data for EC2/RDS.
- **GCP Authentication:** Live Google Cloud Billing Catalog sync requires an API key (`GCP_API_KEY`) restricted to the Cloud Billing API. Without it, GCP uses Sample Reference data.
- **Cost ≠ Performance:** The recommendation engine ranks compatible services purely by estimated On-Demand monthly cost and does not run live CPU/disk/network benchmarks.
- **Live Deployment Status:** This repository is prepared and ready for Streamlit Community Cloud deployment, and has **not** yet been publicly deployed to a remote URL.
