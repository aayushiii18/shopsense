# ShopSense Deployment & Environment Setup Guide

This guide covers exact local deployment, production configuration, and pre-configured Docker Compose orchestration for **ShopSense (`1.0.0`)**.

**Related Docs:** [System Architecture](system_architecture.md) · [API Documentation](API_DOCUMENTATION.md) · [Operations Manual](operations_manual.md) · [Forecasting Validation Report](forecasting_validation_report.md) · [README](../README.md)

> ### Verification Transparency Statement
> - **Verified on Native Host:** Python `3.10.6`, PostgreSQL, Uvicorn (`127.0.0.1:8000`), Streamlit (`127.0.0.1:8501`), MLflow tracking (`127.0.0.1:5000`), non-Docker `ENVIRONMENT=production` startup & fail-closed secret enforcement, `/health/live`, `/health/ready`, `/forecast/1`, `/admin/health`, and `249 / 249` isolated regression tests passing (benchmark suites excluded).
> - **Statically Verified (Phase C):** YAML schema validation of `docker-compose.yml`, non-root `appuser` (`UID/GID 10001`) ownership & healthcheck definitions across `Dockerfile.backend` and `Dockerfile.dashboard`, pinned `requirements.txt` specs (with `python-multipart` & Linux `gunicorn`), and `.dockerignore` coverage.
> - **Docker Live Build & Container Runtime — `UNVERIFIED (DOCKER ENGINE UNAVAILABLE ON HOST)`:** Docker CLI, Docker Desktop, and WSL are **not installed** on this Windows workstation. Commands such as `docker compose config`, `docker compose up --build`, container networking, named-volume persistence across restarts, and multi-container startup have **not** been executed live and must be smoke-tested on a Docker-enabled host before production sign-off.

---

## 1. Prerequisites

### Native Host Execution (Verified)
- **Python:** `3.10+` (`3.10.6` verified)
- **PostgreSQL:** `15+` or `16` accessible over TCP
- **Memory & Storage:** Minimum `4 GB` RAM, `>= 500 MB` free disk for packages, MLflow artifacts, and rotating logs

### Containerized Execution (Pre-Configured Topology; Live Runtime Unverified)
- **Docker Engine** `20.10+` / Docker Desktop with **Docker Compose V2** (`docker compose`)
- Minimum `4 GB` RAM allocated to containers

---

## 2. Repository & Python Dependency Setup (Local Host)

```powershell
# 1. Clone repository on main branch
git clone https://github.com/aayushiii18/shopsense.git
cd "Retail Management Platform for Inventory Control and Sales Analytics"

# 2. Create and activate virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# Linux / macOS: python3 -m venv .venv && source .venv/bin/activate

# 3. Install bounded dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` pins compatible bounds for all runtime and CI dependencies, including `fastapi`, `uvicorn[standard]>=0.30.0`, `python-multipart` (required for `/etl/batches/upload`), `gunicorn` (Linux MLflow server marker), `sqlalchemy`, `psycopg2-binary`, `pydantic[email]`, `numpy`, `pandas!=2.3.0`, `scikit-learn`, `joblib`, `mlflow`, `apscheduler`, `streamlit`, `plotly`, `reportlab`, `openpyxl`, `requests`, `httpx`, `bcrypt`, `PyJWT[crypto]`, `pytest`, and `locust`.

---

## 3. PostgreSQL & Environment Variable Configuration

### A. Provision Database
```sql
CREATE DATABASE shopsense;
```

### B. Generate Strong Secrets & Populate `.env`
```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Configure `.env` (`ENVIRONMENT=production` recommended for real deployments; never commit `.env`):

```dotenv
ENVIRONMENT=production
LOG_LEVEL=INFO
LOG_DIR=./logs

POSTGRES_USER=postgres
POSTGRES_PASSWORD=<strong-postgres-password>
POSTGRES_DB=shopsense
POSTGRES_PORT=5432

# Local host PostgreSQL URL (Docker Compose overrides backend/dashboard internally to @db:5432)
DATABASE_URL=postgresql://postgres:<strong-postgres-password>@localhost:5432/shopsense
TEST_DATABASE_URL=sqlite:///./test_shopsense.db

# Networking
API_BASE_URL=http://127.0.0.1:8000
PUBLIC_API_URL=http://localhost:8000
MLFLOW_TRACKING_URI=http://127.0.0.1:5000
MLFLOW_UI_URL=http://localhost:5000

# Model Artifacts & Quality Thresholds
FORECAST_MODEL_PATH=models/inventory_model.pkl
RECOMMENDATION_MODEL_PATH=models/recommender.pkl
FORECAST_MAE_WARNING_THRESHOLD=25.0
FORECAST_MAE_CRITICAL_THRESHOLD=50.0
FORECAST_WAPE_WARNING_THRESHOLD=0.25
FORECAST_WAPE_CRITICAL_THRESHOLD=0.40

# Production Secrets (>= 32 random chars, MUST match if both are supplied)
SECRET_KEY=<64-hex-char-random-secret>
JWT_SECRET_KEY=<same-64-hex-char-random-secret>

# Root Administrator Bootstrap (>= 12 chars in production; default AdminSecure123! forbidden)
ADMIN_EMAIL=admin@shopsense.internal
ADMIN_PASSWORD=<strong-admin-password>
```

> **Production Enforcement Rules (`app/core/config.py`, `backend/config.py`, `docker_entrypoint.py`):**
> In `ENVIRONMENT=production` (or `prod`), startup fails closed if:
> 1. `DATABASE_URL` is missing or points to `sqlite://`.
> 2. `SECRET_KEY` and `JWT_SECRET_KEY` are both missing, shorter than `32` chars, match known insecure placeholders (`INSECURE_SECRET_DEFAULTS`), or disagree with each other.
> 3. `docker_entrypoint.py` starts without an `ADMIN_PASSWORD` of `>= 12` characters (or uses legacy defaults such as `AdminSecure123!`).

---

## 4. Database Initialization, Migrations & Admin Bootstrap (Local Host)

All initialization scripts are idempotent and preserve existing records:

```powershell
# 1. Create all 16 SQLAlchemy ORM tables + Phase 4 composite/date indexes
python create_tables.py

# 2. Apply incremental schema migrations safely
python migrate_milestone2.py
python migrate_stage4.py
python migrate_stage6.py
python migrate_stage7.py
python migrate_vendor_onboarding.py

# 3. Seed baseline catalog ONLY on an empty database (preserves existing data)
python seed_data.py

# 4. Initialize or verify the ADMIN account
python bootstrap_admin.py --email admin@shopsense.internal --password "<strong-admin-password>"

# 5. Build Daily Sales Mart warehouse aggregates
python -c "from app.database import SessionLocal; from app.services.etl import refresh_daily_sales_mart; db=SessionLocal(); print(refresh_daily_sales_mart(db, full_rebuild=True)); db.close()"
```

---

## 5. Starting Services Locally (Three-Process Stack)

**Terminal 1 — MLflow Tracking Server (`5000`):**
```powershell
python -m mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
```

**Terminal 2 — FastAPI Backend Server (`8000`):**
```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
*(Single worker recommended locally so `stockpilot_scheduler.lock` stays deterministic; pass `DISABLE_BACKGROUND_SCHEDULER=true` on extra API workers.)*

**Terminal 3 — Streamlit Dashboard (`8501`):**
```powershell
python -m streamlit run dashboard/dashboard.py --server.port 8501 --server.address 127.0.0.1 --server.headless true
```

*(Optional initial model training if `models/inventory_model.pkl` is absent: `python track_inventory.py`.)*

---

## 6. Post-Startup Health & Readiness Verification (Local Host)

```powershell
python -c "import requests; print({s: requests.get(u, timeout=3).json() if s not in ('ui','mlflow') else requests.get(u, timeout=3).status_code for s,u in [('live','http://127.0.0.1:8000/health/live'), ('ready','http://127.0.0.1:8000/health/ready'), ('ui','http://127.0.0.1:8501/_stcore/health'), ('mlflow','http://127.0.0.1:5000/api/2.0/mlflow/experiments/search?max_results=1')]})"
```

- **Streamlit UI (Login Page):** `http://127.0.0.1:8501`
- **Swagger UI / OpenAPI JSON:** `http://127.0.0.1:8000/docs` / `http://127.0.0.1:8000/openapi.json`
- **MLflow UI:** `http://127.0.0.1:5000`
- **Consistency Audit (12 invariants):** `python validate_consistency.py`

---

## 7. Docker Compose Deployment (`docker-compose.yml`)

> **Status Warning:** The Compose stack below was audited, hardened, and parsed statically in `tests/test_phase_c_docker_and_production.py`, **but has NOT been built or executed live on a Docker daemon (`UNVERIFIED`).** Execute the smoke checks below on a Docker-enabled host before relying on containers in production.

### Pre-Configured Services & Health Dependencies
| Service | Container | Non-Root User | Persistent Volumes | Readiness Probe | Startup Dependencies |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `db` | `shopsense-db` | `postgres` | `postgres_data:/var/lib/postgresql/data` | `pg_isready -U postgres -d shopsense` | — |
| `mlflow` | `shopsense-mlflow` | `10001:10001` (`appuser`) | `mlflow_data:/mlflow` | `curl -fsS http://localhost:5000/api/2.0/mlflow/experiments/search?max_results=1` | — |
| `backend` | `shopsense-backend` | `10001:10001` (`appuser`) | `models_data:/app/models`, `logs_data:/app/logs` | `curl -fsS http://localhost:8000/health/ready` | `db` + `mlflow` (`service_healthy`) |
| `dashboard` | `shopsense-dashboard` | `10001:10001` (`appuser`) | `models_data:/app/models:ro`, `logs_data:/app/logs` | `curl -fsS http://localhost:8501/_stcore/health` | `backend` (`service_healthy`) |

### Key Container Design Guarantees
- **Non-Root Volume Permissions:** Both `Dockerfile.backend` and `Dockerfile.dashboard` create `/app/models`, `/app/logs`, `/app/data`, `/mlflow`, and `/mlflow/artifacts` owned by `appuser:appuser` (`10001:10001`) before switching to `USER appuser`.
- **Lean Context (`.dockerignore`):** Excludes `tests/`, `benchmarks/`, `data/benchmarks/`, `*.db`, `*.pkl`, `logs/`, `mlruns/`, `.env*`, and `docs/`, while retaining runtime CSVs (`data/*.csv`). On clean bootstrap, `docker_entrypoint.py` calls `initialize_forecast_artifact()` to seed `FORECAST_MODEL_PATH` (`models/inventory_model.pkl`) cleanly if missing, and preserves it across restarts.
- **Secret Injection:** Compose enforces `${POSTGRES_PASSWORD:?...}`, `${ADMIN_PASSWORD:?...}`, `${SECRET_KEY:-${JWT_SECRET_KEY:?...}}`, and `${JWT_SECRET_KEY:-${SECRET_KEY:?...}}` cleanly with `ENVIRONMENT=${ENVIRONMENT:-production}` and `ALLOW_LEGACY_TEST_BYPASS=false`.

### Container Commands (Run on Target Docker Host)
```bash
# 1. Validate interpolated Compose definition cleanly with your populated .env
docker compose config

# 2. Build images and start the stack
docker compose up --build -d

# 3. Verify all 4 containers reach (healthy) status
docker compose ps
docker compose logs -f backend

# 4. Verify endpoints from host
curl -fsS http://localhost:8000/health/live
curl -fsS http://localhost:8000/health/ready
curl -fsS http://localhost:5000/api/2.0/mlflow/experiments/search?max_results=1
curl -fsS http://localhost:8501/_stcore/health

# 5. Verify restart persistence without losing postgres_data / mlflow_data / models_data / logs_data
docker compose restart backend mlflow

# 6. Safe stop (PRESERVES volumes; never pass -v unless intentionally wiping all data)
docker compose down
```

---

## 8. CI/CD Pipeline (`.github/workflows/ci.yml`)

Automated GitHub Actions workflow runs on `push` / `pull_request` to `main` on `ubuntu-latest` with Python `3.10` and `postgres:15-alpine`: compiles Python sources, executes schema setup & seed, runs `validate_consistency.py`, runs `pytest`, and verifies headless Streamlit `AppTest` renders cleanly with 0 exceptions.

---

## 9. Troubleshooting Startup & Container Issues

| Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| **`docker compose config` fails with missing variable error** | `.env` missing `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, or `SECRET_KEY`/`JWT_SECRET_KEY` | Populate strong values in `.env` from `.env.example`. Compose intentionally forbids insecure fallbacks. |
| **`Configuration Error` / `Startup aborted` on boot** | `ENVIRONMENT=production` with SQLite `DATABASE_URL`, `<32`-char secret, mismatched `SECRET_KEY`/`JWT_SECRET_KEY`, or default/short `ADMIN_PASSWORD` | Align `SECRET_KEY` & `JWT_SECRET_KEY` (`>=32` random chars), set PostgreSQL `DATABASE_URL`, and use a strong `ADMIN_PASSWORD` (`>=12` chars). |
| **`PermissionError` writing `/mlflow` on pre-existing named volume** | Upgrading from pre-Phase-C root-owned `shopsense-mlflow-data` volume | Recreate the empty/stale volume or `docker compose run --rm --user root mlflow chown -R 10001:10001 /mlflow` once. |
| **PostgreSQL port `5432` conflict** | Host PostgreSQL already bound on `5432` | Set `POSTGRES_PORT=5433` in `.env` before `docker compose up`. |
| **`stockpilot_scheduler.lock` conflict locally** | Running `pytest` while local Uvicorn holds APScheduler lock | Stop local Uvicorn first, or launch extra workers with `DISABLE_BACKGROUND_SCHEDULER=true`. |
| **Streamlit Admin Swagger link points to `backend:8000`** | `PUBLIC_API_URL` unset in browser-facing container env | Ensure `PUBLIC_API_URL=http://localhost:8000` (already defaulted in `docker-compose.yml`). |
