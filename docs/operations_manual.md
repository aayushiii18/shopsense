# ShopSense Operations & Administration Manual

This manual provides operational runbooks, cadence schedules, monitoring playbooks, and recovery procedures for administrators operating **ShopSense (`1.0.0`)**.

**Related Docs:** [System Architecture](system_architecture.md) · [API Documentation](API_DOCUMENTATION.md) · [Deployment & Setup Guide](deployment_setup_guide.md) · [Forecasting Validation Report](forecasting_validation_report.md) · [Milestone 4 Final Report](milestone4_final_report.md)

---

## 1. Operational Cadence (Daily, Weekly & Monthly)

### Daily Operations (Automated + Operator Verification)
1. **Nightly Automated Jobs (`app/scheduler.py`):**
   - **`01:30 AM` (`daily_sales_mart_refresh`):** Idempotently refreshes `daily_sales_mart` (`DAILY_MART_CRON_HOUR`/`MINUTE`).
   - **`02:00 AM` (`daily_analytical_pipeline`):** Runs forecasting evaluation/retraining + quality monitoring gate, customer RFM & K-Means clustering, item similarity refresh, revenue KPI check, and low-stock alert scan; records `SUCCESS`, `PARTIAL`, or `FAILED` in `workflow_audit_logs`.
2. **Morning Verification (5 min):**
   - Query `GET /admin/health` (or view **Admin -> Integration Status / System Health**) and `GET /admin/monitoring/models`.
   - Confirm `workflow_audit_logs` latest status is `SUCCESS` and review any low-stock alerts (`GET /analytics/inventory/low-stock`).
   - Inspect ETL batch status (`GET /etl/batches`) and clear pending rows in `etl_quarantine_records` (`GET /etl/quarantine`).

### Weekly Operations
1. **Forecasting & Drift Review:** Review `GET /admin/monitoring/models` history across the past 7 pipeline runs (`MAE`, `RMSE`, `WAPE`, `R²`, `model_promoted`). Verify whether sparse/gapped recent months or true demand shifts caused `WARNING`/`CRITICAL` breaches.
2. **Vendor Onboarding Queue & Catalog Audit:** Process `PENDING_APPROVAL` vendor applications (**Vendor Management -> Pending Applications**) and review `/catalog/normalize` duplicate candidates.
3. **Database Logical Backup & Log Rotation Check:** Run `pg_dump` compressed archive and confirm rotating logs under `LOG_DIR` are rolling cleanly within bounds.

### Monthly Operations
1. **Consistency Invariant Audit:** Run `python validate_consistency.py` against PostgreSQL cleanly (`12/12` checks, target `>= 99.0%`).
2. **Settlement & Refund Reconciliation:** Review `/analytics/vendors/payouts`, `/etl/quality-report`, and refund completeness (`/refunds/*`).
3. **Credential Hygiene & Backup Restore Drill:** Verify backup restore cleanly into a temporary recovery DB and rotate any temporary credentials/tokens (`POST /auth/logout-all` if needed for security events).

---

## 2. Service Startup, Restart & Graceful Shutdown

### Standard Local Startup Sequence
Start services bottom-up:
1. **PostgreSQL:** Verify TCP reachability on configured `DATABASE_URL` port (`5432`).
2. **MLflow (`5000`):** `python -m mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000`
3. **FastAPI (`8000`):** `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
4. **Streamlit (`8501`):** `python -m streamlit run dashboard/dashboard.py --server.port 8501 --server.address 127.0.0.1 --server.headless true`

### Graceful Shutdown
- Terminate **Streamlit -> FastAPI -> MLflow**.
- FastAPI `lifespan` (`shutdown_event()`) cleanly stops APScheduler and releases `stockpilot_scheduler.lock`. If Uvicorn was terminated ungracefully (`SIGKILL`), confirm no backend Python PID remains running before removing any stale `stockpilot_scheduler.lock`.

---

## 3. Centralized Logging, Rotation & Secret Redaction

Configured in [app/core/logging_config.py](../app/core/logging_config.py) and initialized via `setup_logging()` at FastAPI startup (`app/main.py`), `docker_entrypoint.py`, CLI scripts, and Streamlit (`dashboard/dashboard.py` outside `pytest`):

- **Outputs:** Console (`stdout`) + rotating file (`RotatingFileHandler`).
- **Environment Controls:**
  - `LOG_LEVEL` (default `INFO`): `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.
  - `LOG_DIR` (default `./logs`; `/app/logs` inside Docker containers mapped to `logs_data`).
  - `LOG_FILE_NAME` (default `shopsense.log`; Docker separates `shopsense-backend.log` and `shopsense-dashboard.log` to avoid multi-container file lock contention).
  - `LOG_MAX_BYTES` (default `5242880` = `5 MB`) and `LOG_BACKUP_COUNT` (default `5`, retaining `.1`..`.5`).
- **Correlation & Scrubbing:** HTTP middleware echoes `X-Request-ID` in headers and formats `[req=<id>]` per log line. `SecretRedactionFilter` and `RedactingFormatter` scrub Bearer tokens, JWT strings, passwords, `SECRET_KEY`/`JWT_SECRET_KEY`, and PostgreSQL passwords before console or file emission.

---

## 4. Health Monitoring & Component Diagnostics

| Endpoint | Auth | Healthy Response | Purpose |
| :--- | :---: | :--- | :--- |
| `GET /health/live` | Public | `HTTP 200` `{"status": "UP"}` | Zero-DB process liveness check. |
| `GET /health/ready` | Public | `HTTP 200` `{"status": "READY"}` / `503` | Executes `SELECT 1` DB readiness probe. |
| `GET /admin/health` | `ADMIN` | `IntegrationStatusResponse` | Deep 7-component check + `model_monitoring`. |
| `GET /admin/monitoring/models` | `ADMIN` | Monitoring report JSON | Latest `InventoryForecast` metrics, thresholds, alerts & history. |

### Interpreting `/admin/health` States (`HEALTHY`, `DEGRADED`, `UNAVAILABLE`)
1. **Database:** `UNAVAILABLE` on connection error; `DEGRADED` if `SELECT 1` latency exceeds `1000 ms`.
2. **Sales API:** Verifies route registration and queries transaction count + GMV.
3. **Forecasting API (`check_forecasting_api_health()`):**
   - Evaluates configured `FORECAST_MODEL_PATH` (`backend/config.py` default `models/forecast.pkl`; container default `models/inventory_model.pkl`) by running `joblib.load` + `.predict([[1]])`.
   - Incorporates `model_monitoring_service.get_latest_model_monitoring_status()` — **any `WARNING` or `CRITICAL` monitoring status sets `Forecasting API` to `DEGRADED`** even when the `.pkl` file loads cleanly.
   - If `models/forecast.pkl` is absent locally while `models/inventory_model.pkl` exists, reports `DEGRADED` fallback active (`FORECAST_MODEL_PATH=models/inventory_model.pkl` removes the path fallback).
   - `UNAVAILABLE` if no valid `.pkl` loads cleanly.
4. **Recommendation API:** `HEALTHY` if `RECOMMENDATION_MODEL_PATH` (`models/recommender.pkl`) exists and loads; `DEGRADED` when absent (normal default operation using dynamic in-memory CF + TF-IDF from DB).
5. **MLflow:** Probes HTTP `/api/2.0/mlflow/experiments/search?max_results=1` and `/registered-models/search?max_results=1` (2.0s timeout), or opens SQLite read-only (`sqlite:///...`).
6. **Automated Workflows:** Reads scheduler status and latest `workflow_audit_logs` record (`SUCCESS`, `PARTIAL`, `FAILED`).
7. **Backend Application:** Confirms API process responsiveness and uptime.

---

## 5. Forecasting Validation, MAE/WAPE Alerts & MLflow Governance

See [Forecasting Validation Report](forecasting_validation_report.md) for full statistical analysis and empirical results.

### Chronological Validation & Thresholds (`app/services/model_monitoring_service.py`, `track_inventory.py`)
- Transactions are grouped chronologically by distinct `(year, month)` (`YYYY-MM`) rather than collapsed across years.
- Configurable environment thresholds (`backend/config.py`):
  - `FORECAST_MAE_WARNING_THRESHOLD` = `25.0` units (`HEALTHY <= 25.0 < WARNING <= 50.0 < CRITICAL`)
  - `FORECAST_MAE_CRITICAL_THRESHOLD` = `50.0` units
  - `FORECAST_WAPE_WARNING_THRESHOLD` = `0.25` (`25%`)
  - `FORECAST_WAPE_CRITICAL_THRESHOLD` = `0.40` (`40%`)
- **Alert & Promotion Guard:**
  - **`HEALTHY`:** `MAE <= 25.0` and `WAPE <= 0.25`; model promoted and saved cleanly.
  - **`WARNING`:** Logged at `WARNING` level; promotion permitted with visible alert badge (currently observed on live historical `InventoryForecast` `v13`: `MAE=34.95`, `WAPE=0.353`).
  - **`CRITICAL`:** Logged at `ERROR` level; **`train_and_track_inventory_model(block_critical_overwrite=True)` refuses to overwrite an existing production `models/inventory_model.pkl` or register a new `InventoryForecast` version** (`model_promoted=false`).

### Manual Retraining & Stress Testing
```powershell
# Chronological evaluation + MLflow tracking (respects CRITICAL promotion guard)
python track_inventory.py

# Isolated 100-run scheduler & fault-injection stress test (uses SQLite in data/, preserves PostgreSQL)
python validate_workflow_pipeline.py
```

---

## 6. ETL Quarantine, Account Governance & Backups

### Bulk ETL & Quarantine Triage (`ADMIN`)
1. `POST /etl/batches/upload` ingests `.csv` in chunks (`1000` default) and deduplicates via `(source_system, source_transaction_id)`.
2. Inspect failures via `GET /etl/quarantine` or **Streamlit -> ETL & Data Warehouse -> Quarantine Management**, correct payload values, and trigger `POST /etl/quarantine/{record_id}/reprocess`.
3. Verify zero monetary discrepancy via `GET /etl/batches/{batch_id}/reconciliation`.

### User Session Revocation & Vendor Onboarding (`ADMIN`)
- Revoke compromised credentials immediately via `PATCH /auth/admin/users/{user_id}/status` (`is_active=false`) or user-initiated `POST /auth/logout-all` / `POST /auth/change-password`.
- Root admin password reset CLI:
  ```powershell
  python bootstrap_admin.py --email admin@shopsense.internal --password "<NewStrongPassword123!>" --force
  ```
- Review vendor applications in **Vendor Management -> Pending Applications** (`PUT /vendors/{id}/status` -> `ACTIVE` or `REJECTED` with mandatory feedback; ongoing `SUSPENDED` / `TERMINATED` controls).

### PostgreSQL Backups & Restore (`pg_dump` / `pg_restore`)
```bash
# Non-destructive logical compressed backup
pg_dump -U postgres -h localhost -F c -f shopsense_backup_$(date +%Y%m%d_%H%M).dump shopsense

# Verify restore into clean scratch DB before promoting
pg_restore -U postgres -h localhost -d shopsense_restore --no-owner shopsense_backup_YYYYMMDD_HHMM.dump
```
*(Docker equivalent when Compose stack is running: `docker compose exec -T db pg_dump -U postgres -F c shopsense > backup.dump`.)*

---

## 7. Incident Escalation & Safe Recovery Playbook

| Severity | Trigger Condition | Immediate Action | Recovery Verification |
| :--- | :--- | :--- | :--- |
| **SEV-1 (Outage)** | `/health/ready` returns `503` or FastAPI crashes on startup (`Configuration Error`) | Check PostgreSQL reachability and `LOG_DIR/shopsense*.log`; in prod verify aligned `SECRET_KEY`/`JWT_SECRET_KEY`, PG `DATABASE_URL`, and `ADMIN_PASSWORD`. Never fall back to SQLite or insecure secrets. | Confirm `GET /health/ready` = `200 READY` and `GET /admin/health` shows `Database: HEALTHY`. |
| **SEV-2 (Model / Pipeline Fault)** | `GET /admin/monitoring/models` shows `CRITICAL`, or `workflow_audit_logs` status `FAILED` / `PARTIAL` | Inspect `workflow_audit_logs` per-task errors and recent transactions (`sparse_periods_count`, `calendar_gap_months`). Production `models/inventory_model.pkl` remains protected automatically (`model_promoted=false`). Restore last healthy MLflow model version (`load_registered_inventory_model(version=...)`) if needed. | Re-run `POST /analytics/pipeline/run` cleanly after root cause fix; confirm `GET /forecast/1` succeeds. |
| **SEV-3 (Degraded Subsystems)** | Stale `stockpilot_scheduler.lock`, MLflow offline, or ETL `PARTIALLY_COMPLETED` | Verify no rogue Python worker holds lock (`stop_scheduler()` runs on clean SIGTERM); restart MLflow; triage quarantined CSV rows via `/etl/quarantine`. | Confirm `python validate_consistency.py` = `12/12` checks (`100.0%`). |

---

## 8. Current Operational Limitations & Open Items

1. **Docker Live Runtime (`UNVERIFIED`):** `docker-compose.yml`, Dockerfiles, `requirements.txt`, and `docker_entrypoint.py` were updated and statically validated in Phase C, **but Docker Engine/CLI and WSL are not installed on this Windows host**. Live multi-container image builds, volume ownership, networking, and restart persistence must be verified on a Docker-enabled host.
2. **External Stakeholder UAT (`PENDING EXTERNAL VALIDATION`):** Developer functional UAT closed `DEF-UAT-01..03`, while external business stakeholder sign-off against the `>= 85%` satisfaction target remains pending ([uat_execution_report.md](uat_execution_report.md)).
3. **500 Concurrent User Load Target (`NOT ACHIEVED ON 1-WORKER HOST`):** Authenticated Locust load tests verified `50` stable users cleanly and reached `100` concurrent users (`P95` spike above SLA); horizontal scaling behind multi-worker Gunicorn/Uvicorn + reverse proxy (`DISABLE_BACKGROUND_SCHEDULER=true` on worker replicas) is required for `500` concurrent users ([load_testing_report.md](load_testing_report.md)).
4. **Operational Forecasting Dataset Span:** Live PostgreSQL (`606` transactions) covers dense `2024` baseline months (`12`), a `21`-month zero-transaction gap (`2025-01..2026-09`), and `2` sparse recent months (`2026-10`, `2026-11`), inflating live chronological holdout error into `CRITICAL` (`MAE=46.02`, `WAPE=0.974`) and protecting historical `v13` (`MAE=34.95` `WARNING`) until denser ongoing transaction history accumulates.

---

## 9. Isolated Performance Benchmarks (Safety Rule)

Never seed synthetic benchmark volume into live operational PostgreSQL tables. Always run isolated benchmark scripts:
```powershell
python benchmarks/run_100k_benchmark.py
python benchmarks/phase4_performance_validation.py --mode baseline --rebuild-db
python benchmarks/phase4_performance_validation.py --mode optimized --rebuild-db
```
