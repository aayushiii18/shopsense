# ShopSense Deployment & Environment Setup Guide

This guide covers exact local deployment, production configuration, and pre-configured Docker Compose orchestration for **ShopSense (`1.0.0`)**.

**Related Docs:** [System Architecture](system_architecture.md) · [API Documentation](API_DOCUMENTATION.md) · [Operations Manual](operations_manual.md) · [Forecasting Validation Report](forecasting_validation_report.md) · [README](../README.md)

> ### Verification Transparency Statement
> - **Verified on Native Host:** Python `3.10.6`, PostgreSQL, Uvicorn (`127.0.0.1:8000`), Streamlit (`127.0.0.1:8501`), MLflow tracking (`127.0.0.1:5000`), non-Docker `ENVIRONMENT=production` startup & fail-closed secret enforcement, `/health/live`, `/health/ready`, `/forecast/1`, `/admin/health`, and isolated regression tests.
> - **Statically Verified (Phase C & Pre-Deployment Remediation):** YAML schema validation of `docker-compose.yml`, MLflow `--serve-artifacts` HTTP artifact proxy (`mlflow-artifacts:/`) + `--workers 1`, safe percent-encoded `POSTGRES_HOST`/`POSTGRES_PASSWORD` URL construction (`build_postgresql_url`), bounded combined PostgreSQL pool sizing (`backend` `35` + `dashboard` `10` = `45` `< 100`), configurable `POSTGRES_HOST_PORT`, `deploy.resources` limits/reservations, non-root `appuser` (`UID/GID 10001`) ownership & healthcheck definitions across `Dockerfile.backend` and `Dockerfile.dashboard`, pinned `requirements.txt` specs, and `.dockerignore` coverage.
> - **Docker Live Build & Container Runtime — `UNVERIFIED (DOCKER ENGINE UNAVAILABLE ON HOST)`:** Docker CLI, Docker Desktop, and WSL2 are **not installed** on this Windows workstation. Commands such as `docker compose config`, `docker compose up --build`, live container networking, artifact HTTP uploads, named-volume persistence across restarts, and multi-container startup have **not** been executed live and must be smoke-tested on a Docker-enabled host before production sign-off.

---

## 1. Prerequisites

### Native Host Execution (Verified)
- **Python:** `3.10+` (`3.10.6` verified)
- **PostgreSQL:** `15+` or `16` accessible over TCP
- **Memory & Storage:** Minimum `4 GB` total RAM (`>= 1 GB` free headroom recommended), `>= 2 GB` free disk for virtual environment packages, MLflow artifacts, and rotating logs

### Containerized Execution (Pre-Configured Topology; Live Runtime Unverified)
- **Container Runtime:** **Docker Engine `20.10+`** with **Docker Compose V2** (`docker compose`) on Linux, or **Docker Desktop** on Windows/macOS.
- **Windows 11 Home / WSL2 Prerequisite:** Windows 11 Home does **not** include the native Hyper-V desktop VM role; Docker Desktop requires the **WSL 2 backend** (`Virtual Machine Platform` + `Windows Subsystem for Linux`), CPU hardware virtualization (`VT-x`/`AMD-V`) and SLAT enabled in BIOS/UEFI firmware.
- **Host RAM Recommendation:** **`>= 16 GB` total host RAM recommended** for running Docker Desktop/WSL2 plus all four containers alongside a browser and IDE (containers alone require **`>= 4 GB` RAM**; machines with `8 GB` total RAM and `< 1 GB` free headroom are **not recommended** for full daily container development and require a tight `%USERPROFILE%\.wslconfig` cap, e.g. `memory=3584MB`, `processors=2`, `swap=4GB`, plus closing host browsers/IDEs).
- **Disk Space:** **`10–20 GB` free NVMe/SSD space recommended** for two built `python:3.10-slim` images containing the `25`-package ML stack (`scikit-learn`, `mlflow`, `pandas`, `numpy`, `streamlit`, `plotly`, `reportlab`), `postgres:15-alpine`, BuildKit cache, WSL2 `ext4.vhdx` virtual disk growth, and named persistent volumes (`.dockerignore` keeps the build context transfer lean at `~1.16 MB` / `125` files).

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

### A. Provision Database (Native Host Execution Only)
*(When using Docker Compose, `shopsense-db` initializes `POSTGRES_DB=shopsense` automatically inside its isolated `shopsense-postgres-data` volume—see § 7.)*
```sql
CREATE DATABASE shopsense;
```

### B. Generate Strong Secrets Directly Into `.env` (Non-Echoing)
Copy `.env.example` to `.env` cleanly and populate required secrets **without printing values to terminal scrollback** or committing `.env` to Git (`.env` and `.env.*` are excluded in `.gitignore` and `.dockerignore`):

```powershell
# 1. Create .env from template if it does not already exist
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

# 2. Populate matching SECRET_KEY/JWT_SECRET_KEY, URL-safe POSTGRES_PASSWORD, and ADMIN_PASSWORD cleanly without echoing values
python -c "import getpass, pathlib, secrets; p = pathlib.Path('.env'); lines = p.read_text(encoding='utf-8').splitlines(); admin_pw = getpass.getpass('Enter strong ADMIN_PASSWORD (>=12 chars): '); assert len(admin_pw) >= 12; app_secret = secrets.token_hex(32); pg_pw = secrets.token_urlsafe(24); updates = {'SECRET_KEY': app_secret, 'JWT_SECRET_KEY': app_secret, 'POSTGRES_PASSWORD': pg_pw, 'ADMIN_PASSWORD': admin_pw}; out = [f'{k}={updates[k]}' if '=' in l and not l.strip().startswith('#') and (k := l.split('=',1)[0].strip()) in updates else l for l in lines]; p.write_text('\n'.join(out) + '\n', encoding='utf-8'); print({k: len(v) for k, v in updates.items()})"

# 3. Restrict file ACLs on Windows (Linux/macOS: chmod 600 .env)
icacls .env /inheritance:r /grant:r "$($env:USERNAME):(R,W)"
```

*(Note: Keep `DATABASE_URL` in `.env` pointed at your native host DB if you also run ShopSense locally. Inside Docker Compose, `backend` and `dashboard` safely construct a percent-encoded `@db:5432` URL via `backend.config.build_postgresql_url()` from `POSTGRES_HOST=db` and `POSTGRES_PASSWORD`, so reserved URI characters in `POSTGRES_PASSWORD`—such as `@`, `:`, `/`, `#`, `?`, `%`, `&`—are safely handled when containers run.)*

Key `.env` variables:

```dotenv
ENVIRONMENT=production
LOG_LEVEL=INFO
LOG_DIR=./logs

POSTGRES_USER=postgres
POSTGRES_PASSWORD=<strong-postgres-password>
POSTGRES_DB=shopsense
POSTGRES_PORT=5432
# Host-exposed Docker port (use 5433 when native Windows PostgreSQL occupies 5432):
POSTGRES_HOST_PORT=5433

# Local host PostgreSQL URL (Docker Compose assembles @db:5432 inside containers safely via URL.create):
DATABASE_URL=postgresql://postgres:<strong-postgres-password>@localhost:5432/shopsense
TEST_DATABASE_URL=sqlite:///./test_shopsense.db

# Networking
API_BASE_URL=http://127.0.0.1:8000
PUBLIC_API_URL=http://localhost:8000
MLFLOW_TRACKING_URI=http://127.0.0.1:5000
MLFLOW_UI_URL=http://localhost:5000

# ML Model Artifacts & Quality Thresholds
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
> 1. Neither `DATABASE_URL` nor `POSTGRES_HOST` + non-empty `POSTGRES_PASSWORD` is configured, or `DATABASE_URL` points to `sqlite://`.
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

> **Status Warning:** The Compose stack below was audited, remediated, and statically validated in `tests/test_phase_c_docker_and_production.py`, **but has NOT been built or executed live on a Docker daemon (`UNVERIFIED`).** Execute the smoke checks below on a Docker-enabled host before relying on containers in production.

### Pre-Configured Services, Resource Bounds & Health Dependencies
| Service | Container | Non-Root User | Persistent Volumes | Resource Limits (`CPU` / `Mem` / `Resv`) | Readiness Probe & Startup Dependencies |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `db` | `shopsense-db` | `postgres` | `postgres_data:/var/lib/postgresql/data` | `1.0` CPU · `512M` (`128M` resv) | `pg_isready -U postgres -d shopsense` (host port `${POSTGRES_HOST_PORT:-${POSTGRES_PORT:-5432}}`) |
| `mlflow` | `shopsense-mlflow` | `10001:10001` (`appuser`) | `mlflow_data:/mlflow` | `1.0` CPU · `768M` (`256M` resv) | `curl -fsS http://localhost:5000/api/2.0/mlflow/experiments/search?max_results=1` (`--workers 1`) |
| `backend` | `shopsense-backend` | `10001:10001` (`appuser`) | `models_data:/app/models`, `logs_data:/app/logs` | `1.5` CPU · `1536M` (`512M` resv) | `curl -fsS http://localhost:8000/health/ready` · waits for `db` + `mlflow` (`service_healthy`) |
| `dashboard` | `shopsense-dashboard` | `10001:10001` (`appuser`) | `models_data:/app/models:ro`, `logs_data:/app/logs` | `1.0` CPU · `1024M` (`256M` resv) | `curl -fsS http://localhost:8501/_stcore/health` · waits for `backend` (`service_healthy`) |

### Container Architecture & Configuration Details

1. **MLflow Artifact Persistence & Single-Worker SQLite Safety:**
   - `shopsense-mlflow` launches `mlflow server` with `--backend-store-uri sqlite:////mlflow/mlflow.db --serve-artifacts --default-artifact-root mlflow-artifacts:/ --artifacts-destination /mlflow/artifacts --workers 1`.
   - Using `mlflow-artifacts:/` HTTP artifact proxying ensures `shopsense-backend` (`MLFLOW_TRACKING_URI=http://mlflow:5000`) streams logged MLflow model artifacts over HTTP directly into `shopsense-mlflow`'s persistent `shopsense-mlflow-data` (`/mlflow/artifacts`) volume rather than writing into `backend`'s ephemeral filesystem, while keeping `mlflow.db` isolated to a single owning container (`1` Gunicorn worker avoids Linux default `4`-worker SQLite write-lock contention and cuts container RAM).
   - Fast API `/forecast/{month}` inference artifacts (`models/inventory_model.pkl`) persist separately in `shopsense-models-data` (`/app/models`, `rw` on `backend`, `:ro` on `dashboard`).
2. **PostgreSQL Connection Pool Sizing (`app/database.py`):**
   - Native host runs retain `DB_POOL_SIZE=30` + `DB_MAX_OVERFLOW=20` (`50` max connections/worker).
   - In Docker Compose, `backend` sets `DB_POOL_SIZE=${BACKEND_DB_POOL_SIZE:-20}` + `DB_MAX_OVERFLOW=${BACKEND_DB_MAX_OVERFLOW:-15}` (`35` max) and `dashboard` (which only touches PostgreSQL in offline fallback paths) sets `DB_POOL_SIZE=${DASHBOARD_DB_POOL_SIZE:-5}` + `DB_MAX_OVERFLOW=${DASHBOARD_DB_MAX_OVERFLOW:-5}` (`10` max), alongside `DB_POOL_TIMEOUT=30` and `DB_POOL_RECYCLE=1800`.
   - Combined Docker pool ceiling is **`45` connections (`< 50%` of PostgreSQL default `max_connections=100`)**, leaving `55` connections free for health probes, admin maintenance, or future worker scaling.
3. **Host Port `5432` Collision & Safe `DATABASE_URL` Construction:**
   - On Windows hosts running native PostgreSQL on `5432`, set `POSTGRES_HOST_PORT=5433` in `.env` (already suggested in `.env.example`). Container-to-container traffic keeps `POSTGRES_HOST=db` and `POSTGRES_PORT=5432` internally.
   - Instead of raw string interpolation in YAML, containers receive `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`, and `backend.config.build_postgresql_url()` builds a RFC-safe percent-encoded URL via `sqlalchemy.engine.URL.create`.
4. **Fresh Docker Volume Isolation:**
   - `.dockerignore` excludes `models/*.pkl`, `*.db`, `mlruns/`, `tests/`, `benchmarks/`, `logs/`, and `.env*` while keeping runtime seed CSVs (`data/*.csv`). Starting Compose with fresh named volumes (`shopsense-postgres-data`, `shopsense-mlflow-data`, `shopsense-models-data`, `shopsense-logs-data`) cleanly seeds demo baseline data and initializes an isolated model/MLflow store **without altering native Windows PostgreSQL or host files**.
5. **Resource Profiles (`Dev/Smoke` vs. `Production`) & Compose Non-Swarm Scope:**
   - **Development / Smoke-Test Profile (Compose Defaults):** Reserves `1,152 MiB` and caps total container memory at **`3,840 MiB` (`3.75 GiB`)** across `db` (`512M` / `1.0` CPU), `mlflow` (`768M` / `1.0` CPU), `backend` (`1536M` / `1.5` CPU), and `dashboard` (`1024M` / `1.0` CPU), matching a `4 GB+` Docker VM allocation (on `8 GB` laptops, pair with `%USERPROFILE%\.wslconfig` `memory=3584MB` and close host browsers/IDEs).
   - **Production Scale Profile (Env Overrides):** On dedicated `16 GB+` Docker hosts handling concurrent users, large ETL uploads, or multi-worker Uvicorn/Gunicorn (`DISABLE_BACKGROUND_SCHEDULER=true` on extra workers), raise limits via `.env` (e.g., `DB_MEM_LIMIT=1G`, `MLFLOW_MEM_LIMIT=1G`, `BACKEND_MEM_LIMIT=2G`, `BACKEND_CPU_LIMIT=2.0`, `DASHBOARD_MEM_LIMIT=1536M`, and scale `BACKEND_DB_POOL_SIZE` cleanly within `pg_max_connections`).
   - **Standalone Compose vs. Swarm Limitation:** In standalone **Docker Compose V2** (non-Swarm mode), Docker Engine enforces `deploy.resources.limits` (`memory`/`cpus`) and `reservations` on Linux/WSL2 hosts where cgroup limits are enabled, whereas Swarm-only `deploy` keys (`replicas`, `placement`, `update_config`, `restart_policy`) are ignored outside Swarm mode.
6. **Non-Root Volume Permissions & Secrets:**
   - Both `Dockerfile.backend` and `Dockerfile.dashboard` pre-create `/app/models`, `/app/logs`, `/app/data`, `/mlflow`, and `/mlflow/artifacts` owned by `appuser:appuser` (`10001:10001`) before `USER appuser`, and Compose enforces `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, `SECRET_KEY`, and `JWT_SECRET_KEY` fail-closed.

### Container Commands (Run on Target Docker Host)
```bash
# 0. Check whether port 5432 is already in use on host before launch (set POSTGRES_HOST_PORT=5433 if busy)
# PowerShell: Get-NetTCPConnection -State Listen -LocalPort 5432

# 1. Validate interpolated Compose definition silently without printing secrets to terminal
docker compose config --quiet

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

# 5. Verify MLflow artifact proxy & restart persistence without losing postgres_data / mlflow_data / models_data / logs_data
docker compose exec backend python track_inventory.py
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
| **`docker compose config` fails with missing variable error** | `.env` missing `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, or `SECRET_KEY`/`JWT_SECRET_KEY` | Populate strong values directly into `.env` using the non-echoing command in § 3B. Compose intentionally forbids insecure fallbacks. |
| **`Configuration Error` / `Startup aborted` on boot** | `ENVIRONMENT=production` with SQLite `DATABASE_URL`, `<32`-char secret, mismatched `SECRET_KEY`/`JWT_SECRET_KEY`, invalid `DB_POOL_*`, or default/short `ADMIN_PASSWORD` | Align `SECRET_KEY` & `JWT_SECRET_KEY` (`>=32` random chars), configure `POSTGRES_HOST`/`POSTGRES_PASSWORD` (or PostgreSQL `DATABASE_URL`), verify `DB_POOL_SIZE >= 1`, and use a strong `ADMIN_PASSWORD` (`>=12` chars). |
| **Container `backend` cannot log MLflow artifacts or `MLflow` hits SQLite lock** | Old Compose command without `--serve-artifacts --default-artifact-root mlflow-artifacts:/ --workers 1` | Ensure `docker-compose.yml` uses `--serve-artifacts --default-artifact-root mlflow-artifacts:/ --artifacts-destination /mlflow/artifacts --workers 1` cleanly. |
| **`PermissionError` writing `/mlflow` on pre-existing named volume** | Upgrading from pre-Phase-C root-owned `shopsense-mlflow-data` volume | Recreate the empty/stale volume or `docker compose run --rm --user root mlflow chown -R 10001:10001 /mlflow` once. |
| **PostgreSQL host port `5432` conflict** | Native host PostgreSQL (e.g., Windows `postgresql-x64-18`) already bound on `5432` | Set `POSTGRES_HOST_PORT=5433` in `.env` before `docker compose up` (container network internally still uses `db:5432`). |
| **`stockpilot_scheduler.lock` conflict locally** | Running `pytest` while local Uvicorn holds APScheduler lock | Stop local Uvicorn first, or launch extra workers with `DISABLE_BACKGROUND_SCHEDULER=true`. |
| **Streamlit Admin Swagger link points to `backend:8000`** | `PUBLIC_API_URL` unset in browser-facing container env | Ensure `PUBLIC_API_URL=http://localhost:8000` (already defaulted in `docker-compose.yml`). |
