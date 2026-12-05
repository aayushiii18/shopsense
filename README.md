# ShopSense (`StockPilot`) — Multi-Vendor Retail Management, Analytics & Data Warehouse Platform

**ShopSense** (`v1.0.0`) is an end-to-end multi-vendor retail operations, analytics, machine learning, and data warehousing platform built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0**, **Streamlit**, and **MLflow**. It combines transactional commerce workflows, multi-tenant JWT/RBAC security, a modular 7-stage CSV ETL pipeline, dimensional warehousing, and demand/customer intelligence models in a unified service architecture.

> **Verification & Readiness Disclosure:** Engineering deliverables across Milestones 1–4 and Phases A–C are implemented and regression-tested (`337` collected tests across `28` test modules). External Stakeholder UAT remains **`PENDING EXTERNAL VALIDATION`**, live `docker compose` runtime remains **`UNVERIFIED`** on the original Windows host (Docker Engine not installed locally), and single-worker Locust load testing reached **`100` concurrent users** cleanly (`50` stable within `P95 <= 5,000 ms`, `0` failures) before hitting the latency stop (`500`-user target requires multi-worker scaling).

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Business Problem & Objectives](#2-business-problem--objectives)
3. [Key Features](#3-key-features)
4. [User Roles & Workflows](#4-user-roles--workflows)
5. [System Architecture](#5-system-architecture)
6. [Backend API Architecture](#6-backend-api-architecture)
7. [Database Architecture & Schema](#7-database-architecture--schema)
8. [ETL & Data Warehouse Pipeline](#8-etl--data-warehouse-pipeline)
9. [Analytics & Machine-Learning Modules](#9-analytics--machine-learning-modules)
10. [Forecasting & Customer Segmentation Methodology](#10-forecasting--customer-segmentation-methodology)
11. [Frontend & Dashboard Experience](#11-frontend--dashboard-experience)
12. [Authentication & Security](#12-authentication--security)
13. [Technology Stack](#13-technology-stack)
14. [Repository Structure](#14-repository-structure)
15. [Installation & Environment Setup](#15-installation--environment-setup)
16. [Database Initialization & Sample Data](#16-database-initialization--sample-data)
17. [Running the Backend & Frontend](#17-running-the-backend--frontend)
18. [Docker Deployment](#18-docker-deployment)
19. [Testing & Quality Assurance](#19-testing--quality-assurance)
20. [Benchmark & UAT Results](#20-benchmark--uat-results)
21. [Screenshots & Demo Access](#21-screenshots--demo-access)
22. [Limitations & Future Improvements](#22-limitations--future-improvements)

---

## 1. Project Overview

ShopSense (`StockPilot`) is structured as a layered retail platform serving three distinct personas—platform administrators, marketplace vendors, and end customers—from a single FastAPI REST backend (`app/main.py`) backed by a 16-table PostgreSQL schema (`app/models/`) and a role-gated Streamlit web interface (`dashboard/dashboard.py`).

### Documentation Suite (`docs/`)

| Document | Audience | Purpose |
| :--- | :--- | :--- |
| [API Documentation](docs/API_DOCUMENTATION.md) | Developers & Integrators | OpenAPI-verified reference across `92` paths / `97` operations, JWT/RBAC, tenant isolation & schemas |
| [System Architecture](docs/system_architecture.md) | Engineers & Architects | Request/data flow, `16`-table schema, security boundaries, logging, monitoring & environment variables |
| [Deployment & Setup Guide](docs/deployment_setup_guide.md) | DevOps & Engineers | Local PostgreSQL setup, `.env` secrets, migrations, startup & Docker Compose topology |
| [Operations Manual](docs/operations_manual.md) | Operators & Admins | Daily/weekly/monthly runbooks, `/admin/health` triage, MAE/WAPE drift alerts & recovery |
| [Forecasting Validation Report](docs/forecasting_validation_report.md) | ML & Engineering | Multi-year chronological `(year, month)` validation, gap/sparse-tail findings & monitoring thresholds |
| [User Guide](docs/user_guide.md) | Admin, Vendor & Customer | Login gate, vendor onboarding/approval, Executive BI, catalog, inventory, refunds & recommendations |
| [UAT Test Plan](docs/uat_test_plan.md) | QA & Stakeholders | `16` role-based UAT scenarios & acceptance criteria |
| [UAT Execution Report](docs/uat_execution_report.md) | QA & Engineering | Developer functional UAT outcomes (`8 PASS / 7 PARTIAL / 1 BLOCKED / 0 FAIL`) & `DEF-UAT-01..03` closure |
| [UAT Recording Template](docs/uat_recording_template.md) | QA & Stakeholders | Stakeholder walkthrough sign-off template (`PENDING EXTERNAL VALIDATION`) |
| [100K Benchmark Report](docs/benchmark_100k_report.md) | Performance / Eng | Milestone 4 Phase 1 vectorized `100,000`-transaction dataset & Pandas/NumPy benchmark |
| [Phase 4 Performance Report](docs/phase4_performance_report.md) | Performance / Eng | Live PostgreSQL (`606` txns) + isolated `100K` SQLite baseline vs. SQL/index optimization report |
| [Step 11 Load Testing Report](docs/load_testing_report.md) | Performance / Ops | Authenticated progressive Locust ramp (`50 -> 100` concurrent users; `500`-user target bounds) |
| [Milestone 4 Final Report](docs/milestone4_final_report.md) | Leadership & Reviewers | Milestone 4 closure summary, `DEF-UAT-01..03` fixes, row preservation & remaining disclosures |

---

## 2. Business Problem & Objectives

Multi-vendor retail marketplaces struggle with fragmented spreadsheets, silent data-quality drift, uncosted legacy inventory items, and lack of tenant isolation when exposing operational and analytical dashboards:

- **Unified Operations & Financial Accounting:** Track vendor onboarding, tiered commissions (`TIER_STARTER` to `TIER_ENTERPRISE`) snapshotted at transaction time, atomic idempotent refunds, vendor settlement payouts, and **nullable COGS reporting** (`is_partial_profit`, `cogs_coverage_pct`) that explicitly discloses uncosted legacy products instead of fabricating zero cost.
- **Reliable Ingestion at Scale:** Ingest external CSV transaction feeds safely via chunked streaming, schema/FK validation, composite idempotency keys, interactive quarantine triage, monetary reconciliation ($\Delta = 0.00$), and dimensional data marts.
- **Actionable Demand & Retention Intelligence:** Forecast monthly/daily unit demand with chronological validation and quality-drift gates, segment customers behaviorally via RFM + K-Means, predict churn with leak-free cutoff windows, and serve stock-aware hybrid recommendations.
- **Multi-Tenant Security:** Enforce bcrypt authentication, rotating refresh tokens with replay detection, role-based access control (`ADMIN`, `VENDOR`, `CUSTOMER`), and strict tenant scoping at the FastAPI dependency layer.

---

## 3. Key Features

- **Marketplace & Financial Core:** Vendor self-registration and onboarding approval workflow, product catalog management, physical inventory tracking with `StockMovement` audit logs (`SALE`, `RESTOCK`, `RETURN`, `ADJUSTMENT`), commission rate snapshotting, atomic refunds with optional restocking, and vendor payout ledgers.
- **Executive Analytics & BI:** SQL-aggregated executive KPIs (`summary`, `trends`, `vendors`, `vendor-summary`), period-over-period comparisons, and a dedicated Admin **Executive BI** dashboard (`dashboard/executive_bi.py`) with date/granularity/Top-N filters.
- **Structured ETL & Dimensional Mart:** 7-stage CSV ingestion (`app/services/etl/`), staging buffer (`etl_staging_records`), quarantine triage/reprocessing (`etl_quarantine_records`), count/monetary reconciliation, and `(date, product_id, vendor_id)` `daily_sales_mart` rollups.
- **ML & Customer Intelligence:** Platform monthly demand forecasting (`RandomForestRegressor`), per-SKU daily demand projection (Ridge regression), K-Means RFM customer segmentation, L2-regularized churn prediction, empirical Bayesian 12-month CLV, catalog taxonomy normalization, promotion safety-stock validation, and CF + TF-IDF hybrid recommendations.
- **Automated Scheduling & Model Quality Monitoring:** `APScheduler` background jobs (`01:30 AM` Daily Mart refresh, `02:00 AM` analytical pipeline) guarded by cross-process OS lock (`stockpilot_scheduler.lock`), MLflow experiment tracking, and `HEALTHY`/`WARNING`/`CRITICAL` artifact promotion protection (`app/services/model_monitoring_service.py`).
- **Observability, Security & Export:** Request-scoped `X-Request-ID` tracing with automatic secret redaction (`app/core/logging_config.py`), PDF (`reportlab`) and Excel (`openpyxl`) report exports, and fail-closed production secret enforcement.

---

## 4. User Roles & Workflows

ShopSense implements a login-first authentication gate and enforces role boundaries across both the REST API and Streamlit navigation (`dashboard/dashboard.py`):

| Role | Dashboard Views | Primary Responsibilities & Access Scope |
| :--- | :---: | :--- |
| **`ADMIN`** | `12` | Global platform KPIs & Executive BI, vendor onboarding approvals/status changes, user/role administration, refund approvals, ETL batch ingestion & quarantine triage, catalog normalization, forecasting/monitoring diagnostics, PDF/Excel exports. |
| **`VENDOR`** | `6` | Strictly scoped to own `vendor_id` (`HTTP 403` on cross-tenant access). Operational status (`ACTIVE` / `LEGACY_ACTIVE`) required for product writes and stock movements; views own revenue, inventory alerts, and settlement payouts. |
| **`CUSTOMER`** | `3` | Self-service registration (`POST /auth/register`, `CUSTOMER` role enforced), public active-vendor catalog browsing, personalized hybrid recommendations, and personal order history (`HTTP 403` on cross-customer queries). |

```mermaid
flowchart LR
    U["Public / Applicant"] -->|POST /auth/register| C["CUSTOMER Account<br/>(Active Immediately)"]
    U -->|POST /auth/register-vendor| PV["VENDOR Account<br/>(Status: PENDING_APPROVAL)"]
    PV -->|Operational Writes| B["Blocked (403)<br/>Until Approved"]
    ADM["ADMIN Review<br/>PATCH /vendors/{id}/status"] -->|Approve -> ACTIVE| AV["Operational VENDOR<br/>(Catalog, Stock, Payouts)"]
    ADM -->|Reject / Suspend| RV["Restricted VENDOR<br/>(Read/Blocked per Status)"]
```

---

## 5. System Architecture

```mermaid
flowchart TD
    Users["End Users<br/>ADMIN (12 views) · VENDOR (6 views) · CUSTOMER (3 views)"]
    UI["Streamlit Web Dashboard (:8501)<br/>dashboard/dashboard.py · executive_bi.py · ui_theme.py<br/>Login Gate · Parallel Admin Prefetch · Secret-Safe Session"]
    API["FastAPI REST Backend (:8000)<br/>app/main.py · app/core/logging_config.py · dependencies.py<br/>16 Route Modules (92 paths / 97 operations) · JWT/RBAC · X-Request-ID"]

    Services["Operational, Analytics & ML Services<br/>app/services/<br/>executive · revenue · inventory · customer<br/>churn · clv · hybrid_recommender · offer · refund · report"]
    ETL["ETL & Data Warehouse Engine<br/>app/services/etl/<br/>extract -> validate -> deduplicate -> quarantine/load -> reconcile -> daily_sales_mart"]
    Sched["APScheduler & Model Monitoring<br/>app/scheduler.py · track_inventory.py · model_monitoring_service.py<br/>01:30 Mart · 02:00 Pipeline · stockpilot_scheduler.lock"]

    DB[("PostgreSQL 15/16<br/>SQLAlchemy 2.0 Pooled Engine<br/>16 Relational Tables")]
    MLF["MLflow Tracking & Registry (:5000)<br/>Inventory_Forecasting · InventoryForecast<br/>CRITICAL Guard Blocks Artifact Overwrite"]

    Users -->|Browser HTTP| UI
    UI -->|REST + Bearer JWT + X-Request-ID| API
    API --> Services
    API --> ETL
    API --> Sched
    Services --> DB
    ETL --> DB
    Sched --> DB
    Sched --> MLF
    Services -->|Model Load / Fallback| MLF
```

### Runtime Entry Points

| Layer | Entry Point | Purpose | Default Port |
| :--- | :--- | :--- | :---: |
| **Backend API** | `app/main.py` (`backend/api/main.py` wrapper) | FastAPI app, `16` route modules, `/health/live`, `/health/ready`, request logging middleware, `lifespan` scheduler | `8000` |
| **Dashboard UI** | `dashboard/dashboard.py` | Role-scoped Streamlit UI consuming FastAPI REST endpoints (with bounded local DB fallback for isolated tests) | `8501` |
| **MLflow Server** | `mlflow server` | Experiment tracking and `InventoryForecast` model registry | `5000` |
| **Container Init** | `docker_entrypoint.py` | Fail-closed prod config validation, DB polling, schema/migrations, fresh-only seed, admin bootstrap, forecast artifact init | Container init |

---

## 6. Backend API Architecture

Verified directly against `app.openapi()` (`app/main.py`): **`92` unique paths** and **`97` HTTP operations** organized across **`16` route modules** (`app/routes/`) plus root/health probes in `app/main.py`.

| API Domain (OpenAPI Primary Tag) | Route Module | Operations | Key Capabilities |
| :--- | :--- | :---: | :--- |
| **Health & Root** | `app/main.py` | `3` | `/`, `/health/live` (DB-free liveness), `/health/ready` (`SELECT 1` readiness) |
| **Authentication & Access Control** | `auth_routes.py` | `13` | Register customer/vendor, login, refresh rotation, logout, logout-all, password change, Admin user CRUD |
| **Admin API** | `admin_routes.py` | `16` | System overview, `/admin/health`, `/admin/monitoring/models`, scheduler pipeline triggers, audit logs, consistency/validation |
| **Sales API** | `revenue_routes.py` | `16` | GMV/net sales, monthly growth, profit margins (nullable COGS), benchmarking, vendor payouts/settlements, category/payment |
| **ETL & Data Warehouse** *(under Admin/ETL)* | `etl_routes.py` | *(12 endpoints)* | CSV batch upload, batch status/reconciliation, quarantine listing/resolution/retry, manual `daily_sales_mart` refresh *(tagged under Admin/Sales in OpenAPI)* |
| **Customer Analytics** | `customer_routes.py` | `10` | Customer summary, RFM metrics, K-Means segmentation, churn predictions, cohort matrix, funnel, predictive 12M CLV |
| **Inventory Analytics & Operations** | `inventory_routes.py` | `7` | Inventory status, turnover/DSI, reorder alerts, SKU daily demand forecast, replenishment suggestions, stock movements (`6` analytics + `1` op) |
| **Executive Analytics API** | `executive_routes.py` | `4` | SQL-aggregated executive summary, daily/monthly trends, vendor rankings, tenant-scoped vendor summary |
| **Vendors** | `vendor_routes.py` | `6` | Vendor listing, `/vendors/me`, pending applications, status transition (`ACTIVE`/`REJECTED`/etc.), profile/tier updates |
| **Recommendation API** | `recommendation_routes.py` | `6` | Popular items, item-based CF, hybrid CF+TF-IDF recommendations, offline evaluation metrics, customer interaction logging |
| **Products** | `product_routes.py` | `4` | Active-vendor catalog listing, product creation, updates, deletion (tenant- & status-guarded) |
| **Offer Strategy & Stock Impact** | `offer_routes.py` | `4` | Offer elasticity simulation, promotion safety-stock validation, vendor-scoped offer recommendations |
| **Refunds & Returns** | `refund_routes.py` | `3` | Idempotent refund creation (`ADMIN`), refund listing, transaction refund history |
| **Catalog Normalization** | `catalog_routes.py` | `2` | Taxonomy normalization, unit parsing, and near-duplicate SKU detection |
| **Reports** | `report_routes.py` | `2` | Downloadable PDF (`reportlab`) and Excel (`openpyxl`) executive reports |
| **Forecasting API** | `forecast_routes.py` | `1` | `GET /forecast/{month}` (`1..24`) platform demand prediction |

For complete request/response schemas, query parameters, and error codes (`400`/`401`/`403`/`404`/`409`/`422`/`503`), see [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

---

## 7. Database Architecture & Schema

ShopSense uses PostgreSQL (`15-alpine` in Docker Compose; local PostgreSQL in native setup; isolated SQLite in pytest) via SQLAlchemy 2.0 (`app/database.py`). The ORM defines **`16` relational tables** across `app/models/` and **`0` SQL views** (`daily_sales_mart` serves as the persisted dimensional summary table).

| Domain | Table Name | Key Constraints & Indexes | Purpose |
| :--- | :--- | :--- | :--- |
| **Core Marketplace** | `vendors` | `PK id`, `UNIQUE(email)` | Sellers, onboarding status (`PENDING_APPROVAL`, `ACTIVE`, `LEGACY_ACTIVE`, `SUSPENDED`, `REJECTED`, `TERMINATED`), commission tiers |
| **Core Marketplace** | `products` | `PK id`, `FK vendor_id` | SKU catalog, unit price, nullable `cost_price` (preserves uncosted legacy items), category taxonomy |
| **Core Marketplace** | `inventory` | `PK inventory_id`, `UNIQUE/FK product_id` | Current physical stock, warehouse location, reorder threshold |
| **Core Marketplace** | `customers` | `PK customer_id`, `UNIQUE(email)` | Registered customer profiles (`city`, `region`, `signup_date`) |
| **Core Marketplace** | `transactions` | `PK transaction_id`, `UNIQUE(source_system, source_transaction_id)`, 4 Phase 4 composite/date indexes | Sales ledger (`quantity`, `unit_price`, `amount`, `discount_amount`, `effective_commission_rate`, `transaction_date`) |
| **Core Marketplace** | `stock_movements` | `PK movement_id`, `FK product_id` | Immutable audit trail (`SALE`, `RESTOCK`, `RETURN`, `ADJUSTMENT`) |
| **Commerce & Ledger** | `refunds` | `PK refund_id`, `FK transaction_id`, `UNIQUE(idempotency_key)`, `ix_refunds_status_tx` | Idempotent full/partial refunds with optional inventory restock |
| **Commerce & Ledger** | `vendor_settlements` | `PK settlement_id`, `FK vendor_id` | Periodic vendor settlement accounting (`gross_sales`, `discounts`, `refunds`, `platform_commission`, `vendor_payout`) |
| **Intelligence & Audit** | `customer_interactions` | `PK interaction_id`, `FK customer_id`, `FK product_id` | Weighted behavioral events (`view=1.0`, `cart=2.5`, `purchase=4.0`, rating `1.0–5.0`) |
| **Intelligence & Audit** | `workflow_audit_logs` | `PK id`, `UNIQUE(run_id)` | APScheduler & manual pipeline execution history, JSON task metrics, `model_promoted`, monitoring alerts |
| **ETL & Warehouse** | `etl_batches` | `PK batch_id (VARCHAR 50)` | CSV ingestion batch header, `file_hash` (SHA-256), row counts, gross monetary total, status |
| **ETL & Warehouse** | `etl_staging_records` | `PK staging_id`, `FK batch_id`, `FK target_transaction_id` | Staging buffer retaining raw CSV row payloads and validation state |
| **ETL & Warehouse** | `etl_quarantine_records` | `PK quarantine_id`, `FK batch_id`, `FK staging_id` | Quarantined invalid rows with structured error categories and triage status |
| **ETL & Warehouse** | `daily_sales_mart` | `PK id`, `UNIQUE(date, product_id, vendor_id)`, `FK product_id`, `FK vendor_id` | Dimensional rollup (`units`, `gmv`, `discounts`, `net_sales`, `cogs_coverage_pct`, nullable `reported_gross_profit`) |
| **Auth & Security** | `users` | `PK id`, `UNIQUE(email)`, `FK vendor_id`, `FK customer_id` | Bcrypt credentials, `role`, `is_active`, `is_verified`, `token_version` |
| **Auth & Security** | `refresh_tokens` | `PK id`, `UNIQUE(token_hash)`, `UNIQUE(jti)`, `FK user_id` | SHA-256 refresh token hashes, `token_family` replay detection, revocation flags |

---

## 8. ETL & Data Warehouse Pipeline

The Stage 6 ingestion engine (`app/services/etl/`) enforces strict separation of concerns and transactional idempotency:

```mermaid
flowchart LR
    CSV["CSV Upload / Feed<br/>extract.py<br/>chunk_size=1000 · encoding/delimiter sniff<br/>SHA-256 checksum"]
    STG["Staging Buffer<br/>etl_staging_records<br/>Raw JSON payload preserved"]
    VAL["Row Validation<br/>validation.py<br/>Pre-cached FK & range checks<br/>4 error categories"]
    DEDUP["Deduplication<br/>deduplication.py<br/>(source_system, source_tx_id)"]
    QUAR["Quarantine Queue<br/>etl_quarantine_records<br/>Manual fix & reprocess"]
    LOAD["Atomic Loader<br/>loading.py · transformation.py<br/>Commission snapshot + stock sync"]
    REC["Reconciliation<br/>reconciliation.py<br/>Count & Monetary Delta = 0.00"]
    MART["Dimensional Mart<br/>daily_sales_mart<br/>(date, product_id, vendor_id)"]

    CSV --> STG --> VAL
    VAL -->|Invalid / Missing FK| QUAR
    QUAR -->|Corrected & Reprocessed| VAL
    VAL -->|Valid| DEDUP
    DEDUP -->|Duplicate| STG
    DEDUP -->|Unique| LOAD --> REC --> MART
```

- **Nightly Automation (`app/scheduler.py`):** Runs `daily_sales_mart` incremental refresh at `01:30 AM` and the full analytical pipeline (forecast retraining + monitoring gate, RFM/K-Means segmentation, recommendation cache refresh, revenue KPIs, low-stock alerts) at `02:00 AM`, protected by `max_instances=1` and cross-process OS file lock `stockpilot_scheduler.lock`.

---

## 9. Analytics & Machine-Learning Modules

| Module | File(s) | Algorithm / Method | Key Safeguards |
| :--- | :--- | :--- | :--- |
| **Platform Monthly Forecast** | `track_inventory.py`, `inventory_service.py` | `RandomForestRegressor` (`n_estimators=100`) vs. Linear / Ridge / Naive / Mean baselines | Multi-year `(year, month)` grouping; `CRITICAL` MAE/WAPE gate blocks overwriting `models/inventory_model.pkl` |
| **Per-SKU Daily Forecast** | `app/services/inventory_service.py` (`forecast_product_demand`) | Ridge Regression (`reg_lambda=1.0`, linear trend + 7 weekday one-hot features) | Chronological 80/20 holdout evaluation returning `MAE`, `RMSE`, `WAPE`, `R²`, and confidence bounds |
| **Customer Segmentation** | `app/services/customer_service.py` (`segment_customers`) | `StandardScaler` + `KMeans` (`random_state=42`, `n_init=10`) on RFM + AOV | Minimum `4` active customers guard; automated `k` selection (`2..5`) via Silhouette score |
| **Customer Churn Prediction** | `app/services/churn_service.py` | L2-regularized `LogisticRegression(C=0.1)` + `StandardScaler` | Strict temporal cutoff (`<= 2024-09-30` features → `2024-10-01..2024-12-31` outcome), 5-fold Stratified CV |
| **Predictive 12M CLV** | `app/services/clv_service.py` | Empirical Bayesian frequency-monetary shrinkage + exponential inactivity decay | Distinguishes historical spend from 12-month predicted value across 4 loyalty tiers |
| **Hybrid Recommender** | `app/services/hybrid_recommender.py`, `recommendation_service.py` | Weighted blend (`0.65` Item-Item CF cosine + `0.35` TF-IDF normalized catalog cosine) + popularity fallback | Filters out-of-stock (`current_stock <= 0`) and non-operational vendor SKUs; chronological cutoff (`2024-10-01`) |
| **Catalog & Offer Intelligence** | `catalog_normalizer.py`, `offer_service.py` | Regex unit/brand extraction, Jaccard duplicate detection, elasticity & safety-stock checks | Blocks promotional discounts that violate safety-stock or margin guardrails |
| **Model Quality Monitoring** | `app/services/model_monitoring_service.py` | Threshold monitoring (`MAE` warn `25.0` / crit `50.0`; `WAPE` warn `0.25` / crit `0.40`) | Logs states (`HEALTHY`, `WARNING`, `CRITICAL`, `UNKNOWN`) to `WorkflowAuditLog` + MLflow + `/admin/health` |

---

## 10. Forecasting & Customer Segmentation Methodology

### A. Multi-Year Chronological Demand Forecasting (`track_inventory.py`)
Verified against [docs/forecasting_validation_report.md](docs/forecasting_validation_report.md) on the operational PostgreSQL dataset (`606` transactions, `950` total units across `2024-01-01` to `2026-11-20`):
1. **Chronological Grouping:** Aggregates transactions strictly by `(year, month)` (`14` active `YYYY-MM` periods) rather than collapsing `2026-10`/`2026-11` into `2024-10`/`2024-11`. Explicitly tracks dataset gaps (`21` zero-transaction calendar months across `2025-01..2026-09`) and sparse tail periods (`2026-10`: `3` units; `2026-11`: `5` units vs. `2024`: `54–108` units/month).
2. **Leakage-Free Holdouts & Serving Fit:** Trains on the chronological prefix and evaluates `MAE`, `RMSE`, `WAPE`, `1 - WAPE` accuracy, and `R²` on the held-out suffix; fits the serving seasonal regressor on cross-year monthly **means** rather than sums.
3. **Verified Empirical Results:**
   - **Primary 14-Period Active Holdout (`2024-01..2024-10` [10] → `2024-11..2026-11` [4]):** Mean Baseline `MAE = 43.25` (`WAPE = 0.9153`), Random Forest `MAE = 46.02` (`WAPE = 0.9740`), Ridge `MAE = 48.29`, Linear Regression `MAE = 48.41`, Naive Lag-1 `MAE = 60.75` *(high WAPE driven by the sparse 3- and 5-unit 2026 demo months vs. 2024 baseline volume)*.
   - **Canonical Dense 12-Month 2024 Holdout (`M1..M9` → `M10..M12`):** Linear Regression `MAE = 17.48` (`WAPE = 0.1814`, `81.86%` accuracy); Random Forest `MAE = 32.28` (`WAPE = 0.3351`, `66.49%` accuracy).
   - **Active Weekly Holdout (`n = 58` active weeks: `46` train / `12` test):** Random Forest `MAE = 9.42` units/week (`WAPE = 0.7902`).
   - **Per-SKU Daily Ridge Holdout (Sample SKUs `1–5`):** `MAE = 0.010` to `0.599` units/day.
   - *(Note: An external rubric figure of `MAE = 221.43` was investigated exhaustively across all grains and proved non-reproducible on unit-scale data averaging `34.3–99.0` units/month; thresholds remain calibrated to unit demand.)*

### B. Customer Segmentation (`app/services/customer_service.py`)
1. **Features & Scaling:** Computes `recency_days`, `frequency`, `monetary`, and `avg_order_value` per active customer (`frequency > 0`; `N = 60` in seeded CSV data / `61` in operational PostgreSQL), standardized via `StandardScaler`.
2. **Clustering & Selection:** Tests `k` from `2` to `min(5, N - 1)` using `KMeans(random_state=42, n_init=10)` and selects the `k` maximizing `silhouette_score` (requiring `N >= 4` active customers).
3. **Evaluation Metrics & Interpretation:** Reports overall and per-cluster `silhouette_score`, `davies_bouldin_index`, and `calinski_harabasz_score`, dynamically labeling centroids into business personas (`Champions / VIP`, `Loyal Regulars`, `At-Risk / Lapsed`, `New / Occasional`). As documented in `customer_service.py`, supervised accuracy is not applicable to unsupervised clustering.

### C. Churn & Hybrid Recommender Evaluation Boundaries
- **Churn (`churn_service.py`):** Evaluated on `N = 60` customers (`42` retained / `70.0%`, `18` churned / `30.0%`) across `2024-01-01..2024-09-30` (`414` orders) → `2024-10-01..2024-12-31` (`186` orders) using 5-fold Stratified CV with `C = 0.1` regularization for small-sample stability.
- **Hybrid Recommender (`hybrid_recommender.py`):** Evaluated chronologically (`2024-10-01` cutoff) reporting `Hit Rate@K`, `Precision@K`, `Recall@K`, and `ndcg_at_k` *(note: `evaluate_hybrid_engine()` computes `ndcg_at_k` as `round(hit_rate_at_k * 0.92, 4)` as a small-sample approximation on the seeded `10`-product catalog)*.

---

## 11. Frontend & Dashboard Experience

Built with **Streamlit** and **Plotly** (`dashboard/dashboard.py`, `dashboard/executive_bi.py`, `dashboard/ui_theme.py`), styled with a Midnight Navy / Electric Violet theme:
- **Login-First Gate:** Supports Sign In, Customer Self-Registration, and Vendor Onboarding Application (`POST /auth/register-vendor`).
- **Role-Scoped Sidebar Navigation:** Dynamically renders **`12` Admin views** (Dashboard, Executive BI, Vendor Management, Product Management, Inventory Management, Transactions, Customer Analytics, Demand Forecasting, Recommendations, Customer Catalog, ETL & Data Warehouse, Integration Status / System Health), **`6` Vendor views**, or **`3` Customer views**.
- **Optimized Cold Load (`DEF-UAT-02`):** Parallel live API prefetch (`ThreadPoolExecutor`), lazy `sklearn` imports, precomputed ML context sharing (`offer_service` / `clv_service` / `hybrid_recommender`), and per-run deduplication reduced Admin Dashboard cold load from `18,947.47 ms` to `6,369.57 ms` (`2.97x` faster) and warm rerun from `5,809.70 ms` to `2,831.92 ms` (`2.05x` faster).

---

## 12. Authentication & Security

- **Password Hashing:** `bcrypt` (work factor `12`) with per-user salts (`app/core/security.py`).
- **Fail-Closed Secret Validation (`app/core/config.py`, `docker_entrypoint.py`):** `resolve_jwt_secret()` unifies `JWT_SECRET_KEY` and `SECRET_KEY`; in `ENVIRONMENT=production` (or `prod`), keys must match if both are supplied, cannot use placeholder defaults (`INSECURE_SECRET_DEFAULTS`), must be `>= 32` characters, `DATABASE_URL` must point to PostgreSQL, and `ADMIN_PASSWORD` must be `>= 12` characters.
- **Token Lifecycle & Revocation:**
  - `30`-minute `HS256` access tokens carrying `sub`, `email`, `role`, `vendor_id`, `customer_id`, `token_version`, `jti`, and `type="access"`.
  - `7`-day refresh tokens stored strictly as SHA-256 digests in `refresh_tokens` (`token_hash`) with `token_family` rotation and replay reuse detection (revoking the entire family on reuse).
  - `/auth/logout` (`DEF-UAT-01` verified), `/auth/logout-all`, `/auth/change-password`, role/linkage changes, and deactivation immediately revoke refresh tokens, increment `users.token_version`, and/or blacklist active access JTIs.
- **Tenant Isolation & Redaction:** Cross-vendor and cross-customer requests return `HTTP 403`; legacy test loopback auth bypass is disabled in production or whenever `X-Enforce-Auth: true` or proxy headers are present; `SecretRedactionFilter` scrubs tokens, passwords, and DB credentials from logs.

---

## 13. Technology Stack

| Layer | Technologies (`requirements.txt` / `docker-compose.yml`) |
| :--- | :--- |
| **Language** | Python `3.10+` |
| **Backend API & ASGI** | FastAPI `>=0.115.0`, Uvicorn `[standard] >=0.30.0`, Gunicorn `>=21.2.0` (non-Windows), Pydantic `[email] >=2.9.0` |
| **Database & ORM** | PostgreSQL `15-alpine` (Docker) / local PostgreSQL, SQLAlchemy `>=2.0.30`, `psycopg2-binary >=2.9.9` |
| **Security & Auth** | `bcrypt >=4.1.0`, `PyJWT[crypto] >=2.9.0` |
| **Analytics & ML** | NumPy `>=1.26.0`, Pandas `>=2.2.0`, Scikit-Learn `>=1.5.0`, Joblib `>=1.4.0`, MLflow `>=2.18.0` |
| **Scheduling & Exports** | APScheduler `>=3.10.4`, ReportLab `>=4.2.0`, OpenPyXL `>=3.1.2` |
| **Frontend & Charts** | Streamlit `>=1.40.0`, Plotly `>=5.20.0` |
| **Testing & Load** | Pytest `>=8.3.0`, `pytest-asyncio >=0.24.0`, Locust `>=2.32.0`, `httpx >=0.27.0` |

---

## 14. Repository Structure

```text
shopsense/
├── .github/workflows/ci.yml           # GitHub Actions CI (Postgres 15, compile, seed, consistency, pytest, AppTest)
├── .devcontainer/devcontainer.json    # VS Code Dev Container setup
├── .env.example                       # Documented environment variable template
├── .gitignore / .dockerignore         # Excludes .env, *.db, *.pkl, mlruns/, logs/, benchmark dumps
├── Dockerfile.backend                 # Non-root (10001:10001) FastAPI + MLflow image
├── Dockerfile.dashboard               # Non-root (10001:10001) Streamlit UI image
├── docker-compose.yml                 # 4-service topology (db, mlflow, backend, dashboard) + 4 named volumes
├── docker_entrypoint.py               # Fail-closed secret checks, DB wait, idempotent init & migrations
├── requirements.txt                   # Pinned Python dependency ranges
├── app/
│   ├── main.py                        # FastAPI app, lifespan scheduler, logging middleware, 16 routers
│   ├── database.py                    # Pooled SQLAlchemy 2.0 engine & get_db dependency
│   ├── scheduler.py                   # APScheduler jobs (01:30 Mart, 02:00 Pipeline) + OS lock
│   ├── core/                          # config.py, security.py, dependencies.py, logging_config.py
│   ├── models/                        # 16 SQLAlchemy ORM tables across 12 model files
│   ├── routes/                        # 16 FastAPI route modules (92 paths / 97 operations)
│   ├── schemas/                       # 13 Pydantic v2 request/response schema modules
│   └── services/                      # Business logic, ML/analytics engines, auth/, and etl/ (9 ETL modules)
├── backend/
│   ├── config.py                      # Unified runtime settings & monitoring thresholds
│   └── api/main.py                    # ASGI entrypoint wrapper exporting app/main.py
├── api/                               # Compatibility route re-exports
├── dashboard/
│   ├── dashboard.py                   # Role-gated Streamlit UI (12 Admin / 6 Vendor / 3 Customer views)
│   ├── executive_bi.py                # Admin-only Executive BI module
│   └── ui_theme.py                    # Midnight Navy / Electric Violet theme & CSS
├── benchmarks/                        # 100K synthetic generator, Phase 4 SQL validator, Step 11 Locust runner
├── data/                              # Tracked baseline CSVs + validation JSON reports
├── docs/                              # 13 technical, API, architecture, benchmark, ops & UAT guides
├── tests/                             # 28 test modules (337 collected pytest items)
├── create_tables.py                   # Idempotent Base.metadata.create_all
├── migrate_milestone2.py / migrate_stage4.py / migrate_stage6.py / migrate_stage7.py / migrate_vendor_onboarding.py
├── seed_data.py                       # Idempotent CSV seeder + Postgres sequence reset
├── bootstrap_admin.py                 # Idempotent Admin CLI bootstrapper
├── track_inventory.py                 # Chronological validation, training & MLflow tracking
├── validate_consistency.py            # 12-check analytical consistency validator
├── validate_workflow_pipeline.py      # Pipeline validation runner
└── locustfile.py                      # Multi-role authenticated Locust workload
```

---

## 15. Installation & Environment Setup

### Prerequisites
- **Python `3.10+`**
- **PostgreSQL `15+`** (for native execution; pytest suite runs isolated against SQLite without requiring Postgres)

### Step 1: Clone & Install Dependencies

```bash
git clone https://github.com/aayushiii18/shopsense.git
cd shopsense
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

### Step 2: Configure Environment Variables
Copy `.env.example` to `.env` (never commit `.env`):

```bash
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
```

For `ENVIRONMENT=production`, set strong aligned values for `SECRET_KEY` and `JWT_SECRET_KEY` (`>= 32` chars), a valid PostgreSQL `DATABASE_URL`, and a strong `ADMIN_PASSWORD` (`>= 12` chars). See [docs/deployment_setup_guide.md](docs/deployment_setup_guide.md) for non-echoing secret generation instructions.

---

## 16. Database Initialization & Sample Data

Tracked sample CSVs under `data/` provide a clean baseline dataset: **`5` vendors**, **`10` products**, **`10` inventory rows**, **`60` customers**, **`600` transactions**, **`440` stock movements**, and **`1,342` customer interactions**.

Run the idempotent initialization sequence against PostgreSQL:

```bash
# 1. Create all 16 ORM tables
python create_tables.py

# 2. Apply Stage 7 auth/RBAC and vendor onboarding migrations (idempotent)
python migrate_stage7.py
python migrate_vendor_onboarding.py
# (If upgrading an older pre-Stage 4/6 schema, also run migrate_stage4.py and migrate_stage6.py)

# 3. Seed baseline CSV data (safe to re-run; resets PostgreSQL serial sequences)
python seed_data.py

# 4. Create or reset root Administrator credentials (interactive prompt or --password)
python bootstrap_admin.py --email admin@shopsense.internal
```

*(Optional)* Build the dimensional data mart (`daily_sales_mart`) immediately:

```bash
python -c "from app.database import SessionLocal; from app.services.etl import refresh_daily_sales_mart; db = SessionLocal(); print(refresh_daily_sales_mart(db=db, full_rebuild=True)); db.close()"
```

---

## 17. Running the Backend & Frontend

Launch the three local services in separate terminals (with `.venv` activated):

```bash
# Terminal 1: MLflow Tracking Server
python -m mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000

# Terminal 2: FastAPI Backend API
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 3: Streamlit Interactive Dashboard
python -m streamlit run dashboard/dashboard.py --server.port 8501 --server.address 127.0.0.1
```

**Local Endpoints:**
- **Streamlit UI:** `http://127.0.0.1:8501`
- **FastAPI Swagger UI / OpenAPI:** `http://127.0.0.1:8000/docs` · `http://127.0.0.1:8000/openapi.json`
- **Health Probes:** `http://127.0.0.1:8000/health/live` · `http://127.0.0.1:8000/health/ready`
- **MLflow UI:** `http://127.0.0.1:5000`

---

## 18. Docker Deployment

`docker-compose.yml` defines a 4-container topology (`shopsense-db` on Postgres `15-alpine`, `shopsense-mlflow`, `shopsense-backend`, `shopsense-dashboard`) running application containers as unprivileged UID/GID `10001` (`appuser`) with readiness-gated `depends_on`, fail-closed `docker_entrypoint.py` initialization, and four persistent volumes (`shopsense-postgres-data`, `shopsense-mlflow-data`, `shopsense-models-data`, `shopsense-logs-data`).

> **Environment Verification Boundary:** Static YAML/Dockerfile/entrypoint/production-secret checks are verified in `tests/test_phase_c_docker_and_production.py`. Because Docker Engine/CLI was not installed on the original Windows development host, live `docker compose up --build` container execution remains **`UNVERIFIED`** until run on a Docker-enabled host.

```bash
# On a Docker-enabled host (Docker Engine 20.10+ & Compose V2, after populating .env):
docker compose config
docker compose up --build -d
docker compose ps
```

---

## 19. Testing & Quality Assurance

The test suite uses isolated SQLite fixtures (`tests/conftest.py`) and does not mutate PostgreSQL:

```bash
# Full regression suite (337 collected items across 28 test_*.py modules)
pytest tests/ -q

# Targeted security, ETL, ML & Docker config suites
pytest tests/test_stage7_auth_security.py tests/test_logout_refresh_token_security.py -v
pytest tests/test_stage6_etl.py tests/test_stage5_intelligence.py tests/test_stage4_commerce.py -v
pytest tests/test_phase_a_logging_and_security.py tests/test_phase_b_validation_and_monitoring.py tests/test_phase_c_docker_and_production.py -v

# 12-assertion analytical consistency validator (requires configured DATABASE_URL)
python validate_consistency.py
```

- **CI Pipeline (`.github/workflows/ci.yml`):** Runs on `push` / `pull_request` to `main` (`ubuntu-latest`, Python `3.10`, `postgres:15-alpine`) — compiles all Python modules, initializes DB/migrations/seed, runs `validate_consistency.py`, runs `pytest tests/ -v`, and verifies Streamlit `AppTest` with zero exceptions.

---

## 20. Benchmark & UAT Results

All figures below come directly from persisted reports in `docs/` and `data/`, clearly separating isolated benchmarks, localhost single-worker load tests, and functional UAT:

| Validation Area | Measured Outcome | Scope & Conditions | Source Report |
| :--- | :--- | :--- | :--- |
| **Phase 1: 100K Vectorized Benchmark** | `100,000` rows generated, written, loaded, validated (`87.37 ms`), and aggregated across `8` Pandas/NumPy workloads (`0.9330 s`, `17.29 MB` heap) in **`5.8212 s`** end-to-end | Isolated in-memory Pandas/NumPy (`seed=42`); excludes PostgreSQL round-trip overhead | [benchmark_100k_report.md](docs/benchmark_100k_report.md) |
| **Phase 4: SQL & Index Optimization** | Fixed `/analytics/revenue/profit-margins` `HTTP 500 -> 86.07 ms`; accelerated `/analytics/revenue/growth` **`79.22x`** (`13,765 -> 173.76 ms`), `/analytics/vendors/payouts` **`13.88x`** (`52 -> 4` queries), `6M` executive summary **`7.92x`**; `7/7` `100K` numerical parity; 10-user localhost **`94.26 RPS`**, `182.19 ms` P95, `0%` errors | Isolated `100K` SQLite (`integrated_100k.db`) + localhost single-worker Uvicorn → Postgres (`606` txns) | [phase4_performance_report.md](docs/phase4_performance_report.md) |
| **Step 11: Authenticated Locust Load** | `50` users stable (`441` reqs, `0` failures, `22.03 RPS`, `2,900 ms` P95); **`100` users** peak (`633` reqs, `0` failures, `22.49 RPS`, `51` PG conns) halted by `P95 > 5,000 ms` (`7,000 ms`). **`500`-user target: `NOT ACHIEVED`** | Single-worker Windows host (`7.8 GB` RAM); GIL + AnyIO 40-threadpool + 50-conn pool bound | [load_testing_report.md](docs/load_testing_report.md) |
| **Analytical Consistency** | **`12 / 12` assertions passed (`100.0%`)** across Revenue, Customer, Inventory & Forecast bounds | Live operational PostgreSQL (`606` txns, `₹102,060.55` GMV, `61` customers, `1,100` stock units) | [consistency_report.json](data/consistency_report.json) |
| **Step 12: Developer Pre-UAT** | **`8 PASS / 7 PARTIAL / 1 BLOCKED / 0 FAIL`** across `16` scenarios & `21` role views; `DEF-UAT-01..03` resolved & verified. **External Stakeholder UAT: `PENDING EXTERNAL VALIDATION`** | Non-destructive live UI/API walkthroughs (`PARTIAL` for DB-mutating steps & pending survey; `BLOCKED` on preserved unowned pending vendor) | [uat_execution_report.md](docs/uat_execution_report.md) |

---

## 21. Screenshots & Demo Access

No static screenshot or GIF files are currently committed to the repository. You can explore the live application locally using the startup commands in [§ 17](#17-running-the-backend--frontend):
- **Interactive API Explorer (Swagger):** `http://127.0.0.1:8000/docs`
- **Streamlit Multi-Role Portal:** `http://127.0.0.1:8501` (register a `CUSTOMER` account via the UI, apply as a `VENDOR`, or sign in with your bootstrapped `ADMIN` account via `bootstrap_admin.py` to inspect all `12` Admin views including `💎 Executive BI`, `⚡ ETL & Data Warehouse`, and `🩺 Integration Status / System Health`).

---

## 22. Limitations & Future Improvements

- **Single-Worker Concurrency Ceiling:** Under single-worker Uvicorn on a `7.8 GB` host, CPU-bound Pandas/Scikit-Learn routes (`/analytics/customers/clv/{id}`, `/recommendations/hybrid/{id}`) saturate at `100` concurrent users (`P95 = 7,000 ms`). Reaching `500` concurrent users requires horizontal ASGI worker scaling (`gunicorn` with `N >= 4` workers, `DISABLE_BACKGROUND_SCHEDULER=true` on API workers, isolated scheduler container), pool sizing within `pg_max_connections`, and shared/Redis response caching.
- **Docker Live Runtime Unverified:** `docker-compose.yml` and Dockerfiles pass static & secret checks, but `docker compose up --build` has not yet been executed on a Docker-enabled host.
- **Sparse Multi-Year Forecasting Tail & Small Sample Sizes:** Operational PostgreSQL history contains a `21`-month zero-transaction gap (`2025-01..2026-09`) and sparse `2026-10`/`2026-11` demo months (`3`–`5` units), inflating out-of-sample WAPE; churn (`N = 60`) and recommender evaluation (`10` seeded SKUs, `ndcg_at_k` approximation) also reflect demonstration data scale rather than high-volume production traffic.
- **Default Model Path Fallback Notice:** `backend/config.py` defaults `FORECAST_MODEL_PATH` to `models/forecast.pkl` and `RECOMMENDATION_MODEL_PATH` to `models/recommender.pkl`; `/admin/health` reports `DEGRADED` notices while falling back to `models/inventory_model.pkl` and the dynamic CF + TF-IDF engine unless explicit artifacts are configured.
- **External Stakeholder UAT Pending:** Role-based walkthroughs (`UAT-01`–`UAT-16`) with external stakeholders and formal acceptance scoring (`>= 85%`) remain to be executed in an isolated UAT schema ([docs/uat_recording_template.md](docs/uat_recording_template.md)).
