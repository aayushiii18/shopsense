# ShopSense Technical Architecture & System Overview

**Platform:** ShopSense (StockPilot) — Multi-Vendor Retail Management, Analytics & Data Warehouse Platform  
**Version:** `1.0.0` (`backend/config.py`)  
**Milestone Coverage:** Milestones 1–4 (Stages 1–8 Core Platform + Phases 1–4 Performance & Executive BI + Phases A–C Logging, Multi-Year Chronological Validation, Model Quality Monitoring & Non-Root Container Hardening)  
**Related Docs:** [API Documentation](API_DOCUMENTATION.md) · [Deployment & Setup Guide](deployment_setup_guide.md) · [Operations Manual](operations_manual.md) · [Forecasting Validation Report](forecasting_validation_report.md) · [Milestone 4 Final Report](milestone4_final_report.md)

---

## 1. End-to-End Request & Data Flow Architecture

ShopSense follows a layered, service-oriented architecture:

**`User → Streamlit Dashboard → FastAPI Backend → Analytics / ML / ETL Services → PostgreSQL Database → MLflow Model Registry`**

```
┌────────────────────────────────────────────────────────────────────────────┐
│                                 End Users                                  │
│         ADMIN (Global Ops)  |  VENDOR (Tenant Store)  |  CUSTOMER          │
└───────────────────────────────────────┬────────────────────────────────────┘
                                        │ Browser HTTP (:8501) / API (:8000)
                                        ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                        Streamlit Web Application                           │
│   dashboard/dashboard.py + dashboard/executive_bi.py + dashboard/ui_theme  │
│   • Login-First Auth Gate (Sign In / Customer Register / Vendor Apply)     │
│   • Role-Scoped Views: ADMIN (12) | VENDOR (6) | CUSTOMER (3)              │
│   • Centralized logging initialized outside pytest -> shopsense-dashboard.log│
└───────────────────────────────────────┬────────────────────────────────────┘
                                        │ REST + Bearer JWT + X-Request-ID
                                        ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                           FastAPI Backend (ASGI)                           │
│       app/main.py + app/core/logging_config.py + app/core/dependencies     │
│   • HTTP Request Logging Middleware (Request ID, Method, Path, Latency)    │
│   • Fail-Closed Secret & RBAC / Multi-Tenant Isolation Guards              │
│   • 16 Router Modules (92 paths / 97 operations)                           │
└──────┬─────────────────────────────┬──────────────────────────┬────────────┘
       │                             │                          │
       ▼                             ▼                          ▼
┌─────────────────────┐  ┌─────────────────────────┐  ┌──────────────────────┐
│ Analytics, ML &     │  │   ETL & Data Warehouse  │  │ APScheduler & Model  │
│ Monitoring Services │  │   app/services/etl/     │  │ Quality Gate         │
│  app/services/      │  │ • extract (chunked CSV) │  │ • app/scheduler.py   │
│ • executive_service │  │ • validation & dedup    │  │   (01:30 Mart, 02:00  │
│ • revenue_service   │  │ • quarantine / reconcile│  │    Pipeline + OS lock│
│ • inventory_service │  │ • daily_mart_service    │  │ • track_inventory.py │
│ • customer / churn  │  │   (DailySalesMart)      │  │ • model_monitoring_  │
│ • clv / recommender │  │                         │  │   service.py         │
│ • health_service    │  └───────────┬─────────────┘  └──────────┬───────────┘
└──────┬──────────────┘              │                           │
       │                             │                           ▼
       │                             │              ┌──────────────────────────┐
       │                             │              │  MLflow Tracking &       │
       │                             │              │  Model Registry          │
       │                             │              │  • InventoryForecast     │
       │                             │              │  • Artifact Guard        │
       │                             │              │    (CRITICAL blocks      │
       │                             │              │     artifact overwrite)  │
       └─────────────────────────────┼──────────────┴──────────────────────────┘
                                     ▼
                    ┌─────────────────────────────────┐
                    │   PostgreSQL Relational DB      │
                    │  (SQLAlchemy 2.0 Pooled Engine, │
                    │   16 Core, Auth & Mart Tables)  │
                    └─────────────────────────────────┘
```

### Runtime Entry Points
| Layer | Entry Point | Purpose | Default Port |
| :--- | :--- | :--- | :---: |
| **Backend API** | `app/main.py` (`backend/api/main.py` alias) | FastAPI app, 16 routers, `/health/live`, `/health/ready`, request logging middleware, APScheduler lifespan | `8000` |
| **Dashboard UI** | `dashboard/dashboard.py` | Streamlit UI consuming FastAPI REST APIs (with bounded local DB/service fallbacks in offline/test harness mode) | `8501` |
| **MLflow Tracking** | `mlflow server` (`sqlite:///mlflow.db` or `sqlite:////mlflow/mlflow.db`) | Experiment tracking (`Inventory_Forecasting`), chronological metrics (`MAE`, `RMSE`, `WAPE`, `R2`), and model registry (`InventoryForecast`) | `5000` |
| **Container Init** | `docker_entrypoint.py` / `docker-entrypoint.sh` | Centralized logging init, fail-closed prod secret validation, DB wait, non-destructive `create_all`, migrations, fresh-only CSV seeding, admin bootstrap, forecast artifact init | Container init |

---

## 2. Database Schema & Relationships (16 ORM Tables)

Defined across `app/models/` and registered via `app/models/__init__.py`. Engine pooled in `app/database.py` (`pool_size=30`, `max_overflow=20`, `pool_pre_ping=True` on PostgreSQL; `check_same_thread=False` on SQLite tests).

| Table | Primary Key | Key Foreign Keys & Uniqueness | Role in Platform |
| :--- | :--- | :--- | :--- |
| `vendors` | `id` | `UNIQUE(email)` | Marketplace sellers (`PENDING_APPROVAL`, `ACTIVE`, `LEGACY_ACTIVE`, `SUSPENDED`, `REJECTED`, `TERMINATED`), commission tiers (`TIER_STARTER`, `TIER_STANDARD`, `TIER_PREFERRED`, `TIER_ENTERPRISE`), `commission_rate`, compliance, `owner_name`, `tax_id`. |
| `products` | `id` | `FK vendor_id -> vendors.id` | Product catalog (`price`, nullable `cost_price`, `category`, `parent_category`). Nullable `cost_price` enables honest COGS-coverage accounting. |
| `inventory` | `inventory_id` | `UNIQUE / FK product_id -> products.id` | Live physical stock (`current_stock`), `warehouse`, `reorder_level`. |
| `customers` | `customer_id` | `UNIQUE(email)` | Customer profiles (`name`, `email`, `city`, `region`, `signup_date`). |
| `transactions` | `transaction_id` | `FK product_id`, `FK vendor_id`, `FK customer_id` (nullable); `UNIQUE(source_system, source_transaction_id)` | Purchase ledger storing `quantity`, `unit_price`, `amount`, `discount_amount`, `effective_commission_rate`, `payment_method`, `payment_status`, `transaction_date`. Phase 4 indexes: `ix_transactions_transaction_date`, `ix_transactions_vendor_date`, `ix_transactions_product_date`, `ix_transactions_customer_date`. |
| `stock_movements` | `movement_id` | `FK product_id -> products.id` | Immutable audit trail for `SALE`, `RESTOCK`, `RETURN`, `ADJUSTMENT`. |
| `customer_interactions` | `interaction_id` | `FK customer_id -> customers.customer_id`, `FK product_id -> products.id` | Behavioral weights (`view=1.0`, `cart=2.5`, `purchase=4.0`, rating `1.0–5.0`) used for CF recommendations and churn signals. |
| `refunds` | `refund_id` | `FK transaction_id -> transactions.transaction_id`, `UNIQUE(idempotency_key)` | Idempotent full/partial refund records (`COMPLETED`, `REJECTED`, etc.) with optional restocking. Phase 4 composite index: `ix_refunds_status_tx(status, transaction_id)`. |
| `vendor_settlements` | `settlement_id` | `FK vendor_id -> vendors.id` | Periodic vendor settlement accounting (`gross_sales`, `discounts`, `refunds`, `net_sales`, `platform_commission`, `vendor_payout`). |
| `users` | `id` | `UNIQUE(email)`, `FK vendor_id`, `FK customer_id` | Auth credentials (`bcrypt` hash), `role` (`ADMIN`, `VENDOR`, `CUSTOMER`), `is_active`, `is_verified`, `token_version`. |
| `refresh_tokens` | `id` | `FK user_id -> users.id`, `UNIQUE(token_hash)`, `UNIQUE(jti)` | SHA-256 hashed refresh tokens with `token_family` replay detection and `is_revoked` flags. |
| `etl_batches` | `batch_id` | PK `VARCHAR(50)` | CSV ingestion batch header (`file_hash`, counts, `total_gross_value`, `status`). |
| `etl_staging_records` | `staging_id` | `FK batch_id`, `FK target_transaction_id -> transactions.transaction_id` | Raw staged CSV JSON rows with validation state. |
| `etl_quarantine_records` | `quarantine_id` | `FK batch_id`, `FK staging_id` | Invalid CSV rows queued for manual correction/reprocessing. |
| `daily_sales_mart` | `id` | `UNIQUE(date, product_id, vendor_id)`, `FK product_id`, `FK vendor_id` | Dimensional warehouse rollup with `cogs_coverage_pct` and nullable `reported_gross_profit`. |
| `workflow_audit_logs` | `id` | `UNIQUE(run_id)` | APScheduler & manual pipeline execution history (`SUCCESS`, `PARTIAL`, `FAILED`, JSON per-task metrics, `model_promoted`, and `monitoring` alerts). |

---

## 3. Security Boundaries, Secret Management & Logging Architecture

### Fail-Closed Secret & Production Boundaries (`app/core/config.py`, `backend/config.py`, `docker_entrypoint.py`)
- **Unified JWT Secret Resolution (`resolve_jwt_secret()`):** Unifies `JWT_SECRET_KEY` and `SECRET_KEY` across `app/core/security.py`, `backend/config.py`, and `docker-compose.yml`. In `production`/`prod`, both keys must match if both are supplied, must not appear in `INSECURE_SECRET_DEFAULTS`, and must be at least `32` characters long.
- **No Production Fallbacks:** In `production`/`prod`, `Settings.validate()` rejects missing `DATABASE_URL` or `sqlite://` URLs, `_is_legacy_test_client()` strictly disables loopback auth bypass, and `docker_entrypoint.validate_runtime_configuration()` enforces non-default `ADMIN_PASSWORD` (`>= 12` chars) before connecting to PostgreSQL.
- **Network & RBAC Boundaries:**
  - `require_admin`: Restricts `/admin/*`, `/auth/admin/*`, `/etl/*`, `/refunds/` creation, `/vendors/{id}/status`, `/analytics/pipeline/*`, and global `/analytics/executive/*` to `ADMIN`.
  - `require_vendor_or_admin` + `verify_vendor_tenant`: Scopes `VENDOR` requests strictly to `current_user.vendor_id` (`HTTP 403` on cross-tenant access).
  - `verify_customer_tenant`: Scopes customer churn/CLV/recommendation endpoints strictly to the owning `CUSTOMER` or `ADMIN`.
  - Operational vendor gate (`ACTIVE` / `LEGACY_ACTIVE`): Pending/rejected/suspended/terminated vendors cannot list/edit products or record stock movements.

### Password & Token Security (`app/core/security.py`)
- Passwords hashed with **bcrypt** (`BCRYPT_ROUNDS=12`).
- Access JWTs (`HS256`, default `30` min) and SHA-256 hashed refresh tokens (`7` days) with refresh token family reuse detection, access `jti` blacklisting (`_REVOKED_ACCESS_JTIS`), and `users.token_version` invalidation on password change, logout-all, role/tenant changes, or deactivation.

### Centralized Logging & Secret Scrubbing (`app/core/logging_config.py`)
- Initializes console (`stdout`) + rotating file logging (`RotatingFileHandler` under `LOG_DIR`, default `./logs/shopsense.log`, `5 MB` max bytes x `5` backups; customizable via `LOG_FILE_NAME`, `LOG_LEVEL`, `LOG_MAX_BYTES`, `LOG_BACKUP_COUNT`).
- `SecretRedactionFilter` & `RedactingFormatter` idempotently redact Bearer tokens, JWT strings, passwords, `SECRET_KEY`/`JWT_SECRET_KEY` values, and PostgreSQL/SQLAlchemy passwords in logs and tracebacks.
- `http_request_logging_middleware` binds per-request `X-Request-ID` context and logs HTTP method, path, status, and duration without logging headers, query secrets, or credentials.

---

## 4. Analytics, ETL, Scheduler & Model Monitoring Architecture

### Executive Analytics Engine & BI Dashboard (`app/services/executive_service.py`, `dashboard/executive_bi.py`)
- SQL-aggregated executive KPIs (`summary`, `trends`, `vendors`, `vendor-summary`) enforcing nullable COGS disclosure (`is_partial_profit`, `cogs_coverage_pct`, `coverage_status`) without fabricating missing unit costs.

### ETL & Data Warehouse (`app/services/etl/`)
- Modular streaming pipeline: `extract.py` -> `validation.py` -> `deduplication.py` (`(source_system, source_transaction_id)`) -> `quarantine.py` -> `transformation.py` / `loading.py` -> `reconciliation.py` -> `daily_mart_service.py`.

### Forecasting Validation, Monitoring & Promotion Protection (Phase B)
- **Multi-Year Chronological Validation (`track_inventory.py`, [Forecasting Validation Report](forecasting_validation_report.md)):**
  - `load_inventory_dataset()` aggregates transactions chronologically by distinct `(year, month)` periods (`YYYY-MM`) rather than collapsing `2026-10`/`2026-11` into `2024-10`/`2024-11`, preserving multi-year history and tracking `calendar_gap_months` / `sparse_periods_count`.
  - Computes leakage-free chronological holdout metrics (`MAE`, `RMSE`, `WAPE`, `1 - WAPE` accuracy, `R²`) alongside expanding-window stability runs and active weekly holdouts (`_evaluate_weekly_chronological()`). Cross-year monthly **means** fit the serving seasonal regressor without cross-year sum inflation.
- **Model Quality Monitoring & Artifact Guard (`app/services/model_monitoring_service.py`):**
  - Evaluates forecasting error against configurable unit-scale thresholds (`FORECAST_MAE_WARNING_THRESHOLD=25.0`, `CRITICAL=50.0`; `FORECAST_WAPE_WARNING_THRESHOLD=0.25`, `CRITICAL=0.40`).
  - Produces structured states (`HEALTHY`, `WARNING`, `CRITICAL`, `UNKNOWN`), logs alerts to `WorkflowAuditLog` + MLflow tags/metrics, surfaces monitoring status on `GET /admin/monitoring/models`, `GET /admin/health` (`forecasting_api`), and the Admin `🩺 Integration Status / System Health` dashboard view.
  - **Promotion Protection:** When evaluation reaches `CRITICAL`, `train_and_track_inventory_model(block_critical_overwrite=True)` blocks overwriting an existing production `models/inventory_model.pkl` artifact and skips new registry version promotion (`model_promoted=False`).

### Scheduler (`app/scheduler.py`)
- Uses `APScheduler` `BackgroundScheduler` protected by cross-process OS advisory lock (`stockpilot_scheduler.lock`):
  - **`01:30 AM`:** Daily Sales Mart refresh (`DAILY_MART_CRON_HOUR`/`MINUTE`).
  - **`02:00 AM`:** Full analytical pipeline (Forecast retraining + monitoring gate, Customer RFM & K-Means clustering, Recommendation similarity matrix refresh, Revenue KPIs, Low-stock alerts) persisted to `workflow_audit_logs`.

---

## 5. ML Models, Locations, Inputs/Outputs & Fallback Behavior

| Model / Engine | Location & Config Reference | Purpose | Inputs | Outputs | Runtime & Monitoring Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Monthly Demand Forecast (`RandomForestRegressor`)** | Config default `FORECAST_MODEL_PATH = models/forecast.pkl` (`backend/config.py`); container default `models/inventory_model.pkl`; MLflow registered name `InventoryForecast` | Monthly platform demand prediction (`GET /forecast/{month}`, `1..24`) | Month integer `[[month]]` | `forecast`, `units_predicted`, `model_name="RandomForest"` | `inventory_service.predict_monthly_demand` tries `FORECAST_MODEL_PATH` -> `models/inventory_model.pkl` -> MLflow Registry -> on-demand trainer. Setting `FORECAST_MODEL_PATH=models/inventory_model.pkl` loads directly without path fallback warning; `/admin/health` also checks live `model_monitoring` state (`v13` historical run is `WARNING` under MAE `34.95`). |
| **Product Daily Demand Forecast (Ridge Regression)** | `app/services/inventory_service.py` (`forecast_product_demand`) | Per-SKU daily projection (`GET /analytics/inventory/forecast/{product_id}`) | Historical daily qty per SKU (`trend` + 7 weekday one-hot features) | Daily `predicted_demand`, CI bounds, chronological 80/20 `mae`, `rmse`, `wape`, `r2` | Computed dynamically in memory (`numpy.linalg.solve`, `reg_lambda=1.0`). |
| **Collaborative Filtering & Hybrid Recommender** | Config `RECOMMENDATION_MODEL_PATH = models/recommender.pkl`; `recommendation_service.py`, `hybrid_recommender.py` | Personalized & cold-start top-N recommendations | `customer_interactions` + `transactions` implicit weights; TF-IDF normalized catalog text | Ranked active-vendor in-stock SKUs + holdout `Precision@K`, `Recall@K`, `Hit Rate`, `NDCG@K` | Computed dynamically in memory with cold-start popularity fallback; `/admin/health` reports `DEGRADED ("dynamic CF/TF-IDF engine")` when `.pkl` is absent. |
| **Customer Churn (`LogisticRegression`)** | `app/services/churn_service.py` | Churn probability & retention drivers | Pre-cutoff features (`<= 2024-09-30`); outcome window `2024-10-01`..`2024-12-31` | Churn probability, feature weights, 5-fold CV ROC-AUC / F1 | Trained in memory (`C=0.1`, `StandardScaler`), cached in `_CHURN_CACHE`. |
| **Customer Segmentation (`KMeans`) & CLV** | `customer_service.py`, `clv_service.py` | RFM clusters & 12-month Bayesian CLV | RFM & order tenure metrics | Cluster labels, `silhouette_score`, predicted 12M CLV bounds | Computed dynamically in memory with small-dataset guards. |

---

## 6. Containerized Service Topology (`docker-compose.yml` — Static Validation Complete / Live Runtime UNVERIFIED)

> **Verification Boundary:** Container definitions were hardened and statically validated in Phase C (`tests/test_phase_c_docker_and_production.py`, `yaml.safe_load`), but Docker CLI / Engine is not installed on this Windows host, so multi-container live builds and runtime remain **UNVERIFIED**.

| Service | Container | Non-Root User | Persistent Volume Mounts | Health Probe & Dependencies |
| :--- | :--- | :---: | :--- | :--- |
| `db` | `shopsense-db` | `postgres` (Alpine) | `postgres_data:/var/lib/postgresql/data` | `pg_isready` (`start_period: 10s`) |
| `mlflow` | `shopsense-mlflow` | `10001:10001` (`appuser`) | `mlflow_data:/mlflow` | `curl -fsS http://localhost:5000/api/2.0/mlflow/experiments/search?max_results=1` |
| `backend` | `shopsense-backend` | `10001:10001` (`appuser`) | `models_data:/app/models`, `logs_data:/app/logs` | `curl -fsS http://localhost:8000/health/ready` · waits for `db` + `mlflow` (`service_healthy`) |
| `dashboard` | `shopsense-dashboard` | `10001:10001` (`appuser`) | `models_data:/app/models:ro`, `logs_data:/app/logs` | `curl -fsS http://localhost:8501/_stcore/health` · waits for `backend` (`service_healthy`) |

---

## 7. Performance Benchmarks & Validation Summary

* **Phase 1 Vectorized 100K Benchmark:** `100,000` synthetic rows processed in `0.933 s` across 8 Pandas/NumPy workloads ([benchmark_100k_report.md](benchmark_100k_report.md)).
* **Phase 4 SQL/Relational 100K Optimizations:** Eliminated `/analytics/revenue/profit-margins` SQL variable crash (`86.07 ms`), accelerated `/analytics/revenue/growth` `79.22x` (`173.76 ms`), `/analytics/vendors/payouts` `13.88x` (`379.62 ms`), and 6-month executive summary `7.92x` ([phase4_performance_report.md](phase4_performance_report.md)).
* **Load Testing & UAT:** Reached `100` concurrent users (`50` stable, `0` failures; `500`-user target stopped on 1-worker host; [load_testing_report.md](load_testing_report.md)); Developer UAT completed (`8 PASS / 7 PARTIAL / 1 BLOCKED / 0 FAIL`, `DEF-UAT-01..03` resolved; External Stakeholder UAT pending; [milestone4_final_report.md](milestone4_final_report.md)).

---

## 8. Environment Variables Reference (`app/core/config.py`, `backend/config.py`, `app/core/logging_config.py`)

| Variable | Default / Fallback | Required in Prod? | Purpose |
| :--- | :--- | :---: | :--- |
| `ENVIRONMENT` / `ENV` | `development` (`production` in Docker) | **Recommended (`production`)** | Enforces PostgreSQL `DATABASE_URL`, strong secrets, and disables legacy test bypasses. |
| `DATABASE_URL` | Dev fallback `sqlite:///./test_shopsense.db` | **Yes (PostgreSQL)** | Primary SQLAlchemy database URL (`postgres://` normalized to `postgresql://`). |
| `SECRET_KEY` / `JWT_SECRET_KEY` | Dev fallback only when non-prod | **Yes (`>= 32` chars, aligned)** | Unified HS256 signing key; mismatched or placeholder values fail closed in production. |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `admin@shopsense.internal` / dev-only | **Yes (`>= 12` chars in prod)** | Root admin bootstrap credentials (`bootstrap_admin.py` / `docker_entrypoint.py`). |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `postgres` / required in Compose / `shopsense` | **Yes (Compose)** | Postgres container credentials & database name. |
| `API_BASE_URL` / `PUBLIC_API_URL` | `http://127.0.0.1:8000` / `http://localhost:8000` | For Dashboard | Internal backend API URL vs browser-facing Swagger docs link. |
| `MLFLOW_TRACKING_URI` / `MLFLOW_UI_URL` | `sqlite:///./mlflow.db` / `http://127.0.0.1:5000` | Optional | MLflow tracking backend (`http://mlflow:5000` inside Compose) and browser UI link. |
| `FORECAST_MODEL_PATH` | `models/forecast.pkl` (`models/inventory_model.pkl` in Docker) | Recommended | Active serialized forecast model path. |
| `RECOMMENDATION_MODEL_PATH` / `RECOMMENDER_MODEL_PATH` | `models/recommender.pkl` | Optional | Optional serialized recommender artifact path. |
| `FORECAST_MAE_WARNING_THRESHOLD` / `CRITICAL` | `25.0` / `50.0` | Optional | Unit-demand MAE monitoring thresholds (`0 < warning <= critical`). |
| `FORECAST_WAPE_WARNING_THRESHOLD` / `CRITICAL` | `0.25` / `0.40` | Optional | WAPE monitoring ratio thresholds (`0 < warning <= critical`). |
| `LOG_LEVEL` / `LOG_DIR` / `LOG_FILE_NAME` | `INFO` / `./logs` (`/app/logs` in Docker) / `shopsense.log` | Optional | Centralized console + rotating file logging configuration (`LOG_MAX_BYTES`, `LOG_BACKUP_COUNT`). |
| `ALLOW_LEGACY_TEST_BYPASS` | Unset (`false` in Compose) | `false` in Prod | Explicitly disables test loopback bypass when `false`. |
| `DISABLE_BACKGROUND_SCHEDULER` / `DAILY_MART_CRON_HOUR` / `MINUTE` | `false` / `1` / `30` | Optional | Controls APScheduler execution and nightly mart refresh schedule. |
