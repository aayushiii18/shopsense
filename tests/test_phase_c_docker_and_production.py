"""
tests/test_phase_c_docker_and_production.py — Verification Suite for Phase C (Step 16: Docker & Production Hardening).

Covers:
  1. Unified SECRET_KEY / JWT_SECRET_KEY validation & production mismatch rejection.
  2. Entrypoint fail-closed enforcement of mandatory production secrets (no insecure fallback).
  3. Idempotent forecast artifact initialization & preservation across restarts.
  4. docker-compose.yml structure: non-root UID 10001, persistent volumes, ready probes, depends_on health conditions.
  5. Dockerfile.backend & Dockerfile.dashboard permissions, non-root USER, and readiness HEALTHCHECKs.
  6. requirements.txt completeness (python-multipart, numpy, joblib, uvicorn>=0.30.0) & valid specifiers.
  7. .dockerignore exclusions vs required runtime sources/CSVs.
  8. Multipart ETL route dependency availability and prod mode dependency guard.
"""

from pathlib import Path
from unittest import mock

import joblib
import pytest
import yaml
from packaging.requirements import Requirement
from sklearn.dummy import DummyRegressor
from starlette.requests import Request

import docker_entrypoint
from app.core.config import INSECURE_SECRET_DEFAULTS, resolve_jwt_secret
from app.core.dependencies import _is_legacy_test_client
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.user import User, UserRole
from backend.config import Settings

ROOT = Path(__file__).resolve().parent.parent


def _read_text(rel_path: str) -> str:
    return (ROOT / rel_path).read_text(encoding="utf-8")


# ── 1. Production Secrets & Entrypoint Fail-Closed Validation ────────────────

def test_01_production_rejects_mismatched_and_placeholder_secrets(monkeypatch):
    strong_a = "prod-secret-alpha-0123456789abcdef-strong-key"
    strong_b = "prod-secret-beta-fedcba9876543210-strong-key"

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://shopuser:strongpass@db:5432/shopsense")
    monkeypatch.setenv("SECRET_KEY", strong_a)
    monkeypatch.setenv("JWT_SECRET_KEY", strong_b)

    with pytest.raises(ValueError, match="different values"):
        resolve_jwt_secret(validate=True)

    with pytest.raises(ValueError, match="different values"):
        Settings()

    # Placeholder from .env.example must also be rejected in production
    placeholder = "change-me-generate-a-random-32-plus-character-secret-key"
    assert placeholder in INSECURE_SECRET_DEFAULTS
    monkeypatch.setenv("SECRET_KEY", placeholder)
    monkeypatch.setenv("JWT_SECRET_KEY", placeholder)
    with pytest.raises(ValueError, match="Insecure, placeholder, or short"):
        Settings()

    # Identical strong secrets resolve cleanly across both keys
    monkeypatch.setenv("SECRET_KEY", strong_a)
    monkeypatch.setenv("JWT_SECRET_KEY", strong_a)
    s = Settings()
    assert s.secret_key == strong_a
    assert s.jwt_secret_key == strong_a
    assert s.is_production() is True


def test_02_entrypoint_validates_mandatory_production_admin_and_app_secrets(monkeypatch):
    strong_secret = "prod-secret-validated-0123456789abcdef-key-32chars"
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://shopuser:strongpass@db:5432/shopsense")
    monkeypatch.setenv("SECRET_KEY", strong_secret)
    monkeypatch.setenv("JWT_SECRET_KEY", strong_secret)

    # Missing ADMIN_PASSWORD fails closed
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="ADMIN_PASSWORD.*required in production"):
        docker_entrypoint.validate_runtime_configuration()

    # Hardcoded legacy dev default AdminSecure123! fails closed in production
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminSecure123!")
    with pytest.raises(ValueError, match="Insecure or short.*ADMIN_PASSWORD"):
        docker_entrypoint.validate_runtime_configuration()

    # Short ADMIN_PASSWORD fails closed in production
    monkeypatch.setenv("ADMIN_PASSWORD", "ShortPwd1!")
    with pytest.raises(ValueError, match="Insecure or short.*ADMIN_PASSWORD"):
        docker_entrypoint.validate_runtime_configuration()

    # Valid production credentials pass
    monkeypatch.setenv("ADMIN_PASSWORD", "StrongProdAdminPass#2026!")
    monkeypatch.setenv("FORECAST_MODEL_PATH", "models/inventory_model.pkl")
    cfg = docker_entrypoint.validate_runtime_configuration()
    assert cfg.is_production() is True
    assert cfg.forecast_model_path == "models/inventory_model.pkl"


def test_03_entrypoint_forecast_artifact_bootstrap_and_restart_preservation(db_session, tmp_path):
    target_model = tmp_path / "models" / "inventory_model.pkl"
    settings = Settings(
        database_url="sqlite:///./test_shopsense.db",
        environment="development",
        forecast_model_path=str(target_model),
    )

    # First startup: missing artifact is bootstrapped cleanly
    with mock.patch("track_inventory.train_and_track_inventory_model") as mock_train:
        def _fake_train(db, register, local_save_path, block_critical_overwrite):
            m = DummyRegressor(strategy="constant", constant=77.0)
            m.fit([[1], [2]], [77.0, 77.0])
            joblib.dump(m, local_save_path)
            return {"run_id": "run-boot-1", "model_version": "1"}

        mock_train.side_effect = _fake_train
        created_path = docker_entrypoint.initialize_forecast_artifact(db=db_session, settings=settings)
        assert Path(created_path).exists()
        assert mock_train.call_count == 1

    # Subsequent container restart: existing model artifact is preserved without retraining
    custom_model = DummyRegressor(strategy="constant", constant=123.0)
    custom_model.fit([[1]], [123.0])
    joblib.dump(custom_model, target_model)

    with mock.patch("track_inventory.train_and_track_inventory_model") as mock_train_restart:
        preserved_path = docker_entrypoint.initialize_forecast_artifact(db=db_session, settings=settings)
        assert preserved_path == str(target_model.resolve())
        mock_train_restart.assert_not_called()
        loaded = joblib.load(target_model)
        assert float(loaded.predict([[1]])[0]) == 123.0


def test_04_prod_environment_disables_legacy_test_bypass(monkeypatch):
    for env_val in ("production", "prod", "PRODUCTION"):
        monkeypatch.setenv("ENVIRONMENT", env_val)
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/analytics/overview",
            "headers": [],
            "client": ("127.0.0.1", 50000),
        }
        req = Request(scope)
        assert _is_legacy_test_client(req) is False


# ── 2. Docker Compose & Dockerfile Static Hardening Verification ─────────────

def test_05_docker_compose_hardening_secrets_volumes_permissions_and_health():
    compose_raw = _read_text("docker-compose.yml")
    compose = yaml.safe_load(compose_raw)

    assert "version" not in compose, "Obsolete top-level 'version' attribute should be omitted."
    services = compose["services"]
    assert {"db", "mlflow", "backend", "dashboard"}.issubset(services.keys())

    # Top-level persistent volumes for DB, MLflow, Models & Logs
    volumes = compose["volumes"]
    assert {"postgres_data", "mlflow_data", "models_data", "logs_data"}.issubset(volumes.keys())

    # No insecure fallback strings anywhere in compose definition
    for forbidden in (
        "shopsense-dev-insecure-key-change-in-production",
        ":-postgrespassword",
        ":-AdminSecure123!",
    ):
        assert forbidden not in compose_raw, f"Insecure Compose fallback found: {forbidden}"

    # Non-root UID 10001 on mlflow, backend, dashboard
    for svc_name in ("mlflow", "backend", "dashboard"):
        assert services[svc_name].get("user") == "10001:10001"

    # MLflow service mounts /mlflow and validates API readiness
    mlflow_svc = services["mlflow"]
    assert "mlflow_data:/mlflow" in mlflow_svc["volumes"]
    mlflow_hc = " ".join(mlflow_svc["healthcheck"]["test"])
    assert "/api/2.0/mlflow/experiments/search" in mlflow_hc

    # Backend waits for healthy DB & healthy MLflow, uses /health/ready, mounts models & logs
    backend_svc = services["backend"]
    assert backend_svc["depends_on"]["db"]["condition"] == "service_healthy"
    assert backend_svc["depends_on"]["mlflow"]["condition"] == "service_healthy"
    assert "http://localhost:8000/health/ready" in " ".join(backend_svc["healthcheck"]["test"])
    assert "models_data:/app/models" in backend_svc["volumes"]
    assert "logs_data:/app/logs" in backend_svc["volumes"]

    b_env = backend_svc["environment"]
    assert b_env["ENVIRONMENT"] == "${ENVIRONMENT:-production}"
    assert b_env["FORECAST_MODEL_PATH"] == "${FORECAST_MODEL_PATH:-models/inventory_model.pkl}"
    assert b_env["LOG_DIR"] == "/app/logs"
    assert b_env["ALLOW_LEGACY_TEST_BYPASS"] == "false"
    # Unified SECRET_KEY / JWT_SECRET_KEY wiring without insecure fallback
    assert "JWT_SECRET_KEY:?" in str(b_env["SECRET_KEY"])
    assert "SECRET_KEY:?" in str(b_env["JWT_SECRET_KEY"])

    # Dashboard waits for healthy backend and mounts models (:ro) & logs
    dash_svc = services["dashboard"]
    assert dash_svc["depends_on"]["backend"]["condition"] == "service_healthy"
    assert "http://localhost:8501/_stcore/health" in " ".join(dash_svc["healthcheck"]["test"])
    assert "models_data:/app/models:ro" in dash_svc["volumes"]
    assert "logs_data:/app/logs" in dash_svc["volumes"]
    d_env = dash_svc["environment"]
    assert d_env["ENVIRONMENT"] == "${ENVIRONMENT:-production}"
    assert d_env["API_BASE_URL"] == "http://backend:8000"
    assert d_env["FORECAST_MODEL_PATH"] == "${FORECAST_MODEL_PATH:-models/inventory_model.pkl}"
    assert "JWT_SECRET_KEY:?" in str(d_env["SECRET_KEY"])
    assert "SECRET_KEY:?" in str(d_env["JWT_SECRET_KEY"])


def test_06_dockerfiles_non_root_permissions_and_readiness_healthchecks():
    be_df = _read_text("Dockerfile.backend")
    dash_df = _read_text("Dockerfile.dashboard")

    assert "FROM python:3.10-slim" in be_df
    assert "USER appuser" in be_df
    assert "10001" in be_df
    assert "/mlflow/artifacts" in be_df
    assert "/app/models" in be_df
    assert "/app/logs" in be_df
    assert "chown -R appuser:appuser" in be_df
    assert "http://localhost:8000/health/ready" in be_df
    assert "http://localhost:8000/docs" not in be_df
    assert "ENVIRONMENT=production" in be_df
    assert "FORECAST_MODEL_PATH=models/inventory_model.pkl" in be_df

    assert "FROM python:3.10-slim" in dash_df
    assert "USER appuser" in dash_df
    assert "10001" in dash_df
    assert "/app/logs" in dash_df
    assert "http://localhost:8501/_stcore/health" in dash_df
    assert "ENVIRONMENT=production" in dash_df
    assert "FORECAST_MODEL_PATH=models/inventory_model.pkl" in dash_df


# ── 3. Requirements, Multipart & .dockerignore Verification ──────────────────

def test_07_requirements_completeness_pins_and_multipart_support(client, db_session):
    req_lines = [
        line.strip()
        for line in _read_text("requirements.txt").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    parsed = [Requirement(line) for line in req_lines]
    by_name = {r.name.lower(): r for r in parsed}

    required_pkgs = {
        "fastapi",
        "uvicorn",
        "python-multipart",
        "gunicorn",
        "sqlalchemy",
        "psycopg2-binary",
        "pydantic",
        "python-dotenv",
        "numpy",
        "pandas",
        "scikit-learn",
        "joblib",
        "mlflow",
        "apscheduler",
        "streamlit",
        "plotly",
        "reportlab",
        "openpyxl",
        "requests",
        "httpx",
        "bcrypt",
        "pyjwt",
        "pytest",
        "pytest-asyncio",
        "locust",
    }
    assert required_pkgs.issubset(by_name.keys())

    # Every package must carry explicit version bounds
    for name, req in by_name.items():
        assert len(req.specifier) >= 1, f"{name} in requirements.txt must declare explicit version bounds"

    # uvicorn lower bound must satisfy streamlit >=0.30.0 constraint
    assert ">=0.30.0" in str(by_name["uvicorn"].specifier)
    assert "!=2.3.0" in str(by_name["pandas"].specifier)

    # Confirm multipart ETL route is registered and parses multipart/form-data cleanly at runtime
    assert "/etl/batches/upload" in app.openapi()["paths"]
    admin = User(
        email="multipart_admin@shopsense.com",
        hashed_password=hash_password("PhaseCAdminPass123!"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    tok = create_access_token(
        user_id=admin.id,
        email=admin.email,
        role=admin.role,
        token_version=admin.token_version or 1,
    )
    resp = client.post(
        "/etl/batches/upload",
        files={"file": ("not_csv.txt", b"hello", "text/plain")},
        data={"source_system": "DOCKER_VERIFY"},
        headers={"Authorization": f"Bearer {tok}", "X-Enforce-Auth": "true"},
    )
    assert resp.status_code == 400
    assert "Only CSV files" in resp.json()["detail"]


def test_08_dockerignore_excludes_bloat_and_retains_runtime_assets():
    ignore_lines = {
        line.strip()
        for line in _read_text(".dockerignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for expected in (
        "tests/",
        "benchmarks/",
        "data/benchmarks/",
        "*.db",
        ".env",
        "logs/",
        "models/*.pkl",
        "mlruns/",
        "docs/",
        "locustfile.py",
        "run_performance_tests.py",
    ):
        assert expected in ignore_lines, f"Missing '{expected}' in .dockerignore"

    # Runtime directories must NOT be ignored
    for runtime_keep in ("app/", "backend/", "dashboard/", "data/", "docker_entrypoint.py"):
        assert runtime_keep not in ignore_lines
