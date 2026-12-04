"""
tests/test_phase_b_validation_and_monitoring.py — Verification Suite for Phase B (Steps 13 & 14).

Covers:
  1. Multi-year chronological (year, month) aggregation without calendar-month collapsing or sum inflation.
  2. Leakage-free chronological holdout evaluation and exact MAE, RMSE, WAPE, R² calculation (zero hardcoding).
  3. Configurable MAE & WAPE monitoring threshold boundaries and validation rules.
  4. CRITICAL degradation guard blocking replacement of healthy production model artifacts + audit persistence.
  5. Failed model evaluation handling in WorkflowAuditLog and model monitoring service.
  6. RBAC protection (ADMIN only) on GET /admin/monitoring/models and /admin/health integration.
  7. Admin Integration Status console rendering genuine model metrics, version, timestamp, and alert state.
"""

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import joblib
import pytest
from sklearn.dummy import DummyRegressor

from app.core.security import create_access_token, hash_password
from app.models.product import Product
from app.models.transaction import Transaction
from app.models.user import User, UserRole
from app.models.vendor import Vendor
from app.models.workflow_audit import WorkflowAuditLog
from app.scheduler import run_analytical_pipeline
from app.services import health_service, inventory_service, model_monitoring_service

DASHBOARD_PATH = Path(__file__).resolve().parent.parent / "dashboard" / "dashboard.py"
from backend.config import Settings
import track_inventory


def _admin_headers(db_session, email: str, role: str, vendor_id=None, customer_id=None) -> dict:
    user = User(
        email=email,
        hashed_password=hash_password("PhaseBTestPass123!"),
        role=role,
        vendor_id=vendor_id,
        customer_id=customer_id,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        vendor_id=user.vendor_id,
        customer_id=user.customer_id,
        token_version=user.token_version or 1,
    )
    return {"Authorization": f"Bearer {token}", "X-Enforce-Auth": "true"}


def _seed_multiyear_transactions(db_session):
    v = Vendor(name="Forecast Vendor", email="fc_v@test.com", phone="9999999991", status="ACTIVE")
    db_session.add(v)
    db_session.flush()
    p = Product(name="Forecast SKU", price=100.0, category="Electronics", vendor_id=v.id)
    db_session.add(p)
    db_session.flush()

    # 2024 full year (12 months): 2024-10=100, 2024-11=90
    for m in range(1, 13):
        qty = 100 if m == 10 else (90 if m == 11 else 50 + m * 2)
        db_session.add(
            Transaction(
                product_id=p.id,
                vendor_id=v.id,
                quantity=qty,
                unit_price=100.0,
                amount=float(qty * 100),
                transaction_date=datetime(2024, m, 15, 10, 0, 0),
            )
        )
    # 2025 overlapping calendar months (2025-10=20, 2025-11=30) must NOT collapse into 2024-10/11
    for m, qty in ((10, 20), (11, 30)):
        db_session.add(
            Transaction(
                product_id=p.id,
                vendor_id=v.id,
                quantity=qty,
                unit_price=100.0,
                amount=float(qty * 100),
                transaction_date=datetime(2025, m, 15, 10, 0, 0),
            )
        )
    db_session.commit()
    return v, p


# ── Step 13: Multi-Year Grouping, Chronological Holdout & Metric Correctness ─

def test_01_multi_year_period_grouping_prevents_collapsing_and_sum_inflation(db_session, tmp_path):
    _seed_multiyear_transactions(db_session)

    df, info = track_inventory.load_inventory_dataset(db=db_session)
    assert info["data_source"] == "database"
    assert info["has_multi_year_data"] is True
    assert info["distinct_years"] == [2024, 2025]
    assert info["period_count"] == 14
    assert info["has_calendar_gaps"] is True
    assert info["calendar_gap_months"] == 9  # 2025-01..2025-09 missing

    # Distinct years must remain separate periods (never 100+20 = 120!)
    assert info["monthly_demand"]["2024-10"] == 100.0
    assert info["monthly_demand"]["2025-10"] == 20.0
    assert info["monthly_demand"]["2024-11"] == 90.0
    assert info["monthly_demand"]["2025-11"] == 30.0
    assert info["calendar_month_avg_demand"][10] == 60.0  # mean(100, 20)
    assert info["calendar_month_avg_demand"][11] == 60.0  # mean(90, 30)

    # Serving fallback model must average rather than sum across years
    tmp_model_path = tmp_path / "avg_model.pkl"
    mdl = inventory_service.train_and_save_monthly_inventory_model(
        db=db_session,
        model_path=str(tmp_model_path),
    )
    pred_oct = float(mdl.predict([[10]])[0])
    assert pred_oct < 95.0, f"Multi-year sum inflation occurred: predicted {pred_oct}"


def test_02_chronological_holdout_metric_formulas_and_dynamic_outputs(db_session):
    m = track_inventory._compute_regression_metrics([10.0, 20.0, 30.0], [12.0, 18.0, 33.0])
    assert m["mae"] == pytest.approx(2.3333, abs=1e-4)
    assert m["rmse"] == pytest.approx(2.3805, abs=1e-4)
    assert m["wape"] == pytest.approx(7.0 / 60.0, abs=1e-4)
    assert m["forecast_accuracy_pct"] == pytest.approx((1.0 - 7.0 / 60.0) * 100.0, abs=0.02)
    assert m["r2"] > 0.90

    # Seed two distinct database shapes -> metrics must reflect real data rather than hardcoded constants
    _seed_multiyear_transactions(db_session)
    eval_res = track_inventory.evaluate_forecasting_models(db=db_session)
    split_meta = eval_res["split_metadata"]
    assert split_meta["split_method"] == "chronological_year_month_holdout"
    assert split_meta["total_periods"] == 14
    assert split_meta["test_range"].endswith("2025-11")
    # Previously hardcoded LR MAE was 17.48; multi-year sparse tail yields materially higher genuine error
    assert eval_res["holdout_comparison"]["Linear Regression"]["mae"] != 17.48
    assert eval_res["holdout_comparison"]["Random Forest (n=100)"]["mae"] > 30.0


# ── Step 14: Threshold Boundaries, Config Validation & Guarded Promotion ─────

def test_03_monitoring_threshold_boundaries_and_config_validation(monkeypatch):
    # Env var threshold override & validation
    monkeypatch.setenv("FORECAST_MAE_WARNING_THRESHOLD", "12.5")
    monkeypatch.setenv("FORECAST_MAE_CRITICAL_THRESHOLD", "30.0")
    monkeypatch.setenv("FORECAST_WAPE_WARNING_THRESHOLD", "0.15")
    monkeypatch.setenv("FORECAST_WAPE_CRITICAL_THRESHOLD", "0.35")

    s = Settings(database_url="sqlite:///./test_shopsense.db", environment="development")
    assert s.forecast_mae_warning_threshold == 12.5
    assert s.forecast_mae_critical_threshold == 30.0
    assert s.forecast_wape_warning_threshold == 0.15
    assert s.forecast_wape_critical_threshold == 0.35

    # Invalid warning > critical must fail cleanly
    with pytest.raises(ValueError, match="cannot exceed"):
        Settings(
            database_url="sqlite:///./test_shopsense.db",
            environment="development",
            forecast_mae_warning_threshold=40.0,
            forecast_mae_critical_threshold=20.0,
        )

    t = {"mae_warning": 25.0, "mae_critical": 50.0, "wape_warning": 0.25, "wape_critical": 0.40}

    # Boundary equality <= warning -> HEALTHY
    h = model_monitoring_service.evaluate_model_quality(
        {"mae": 25.0, "wape": 0.25}, model_version="5", override_thresholds=t
    )
    assert h["status"] == "HEALTHY"
    assert h["should_promote"] is True
    assert h["alerts"] == []

    # MAE > warning and <= critical -> WARNING
    w1 = model_monitoring_service.evaluate_model_quality(
        {"mae": 25.01, "wape": 0.20}, model_version="5", override_thresholds=t
    )
    assert w1["status"] == "WARNING"
    assert w1["should_promote"] is True
    assert w1["alerts"][0]["metric"] == "mae"

    # WAPE > warning and <= critical -> WARNING
    w2 = model_monitoring_service.evaluate_model_quality(
        {"mae": 10.0, "wape": 0.2501}, model_version="5", override_thresholds=t
    )
    assert w2["status"] == "WARNING"
    assert w2["alerts"][0]["metric"] == "wape"

    # MAE == critical -> still WARNING; > critical -> CRITICAL (promotion blocked)
    w_edge = model_monitoring_service.evaluate_model_quality(
        {"mae": 50.0, "wape": 0.40}, model_version="5", override_thresholds=t
    )
    assert w_edge["status"] == "WARNING"
    assert w_edge["should_promote"] is True

    c1 = model_monitoring_service.evaluate_model_quality(
        {"mae": 50.01, "wape": 0.10}, model_version="5", override_thresholds=t
    )
    assert c1["status"] == "CRITICAL"
    assert c1["should_promote"] is False
    assert c1["alerts"][0]["severity"] == "CRITICAL"

    c2 = model_monitoring_service.evaluate_model_quality(
        {"mae": 5.0, "wape": 0.4001}, model_version="5", override_thresholds=t
    )
    assert c2["status"] == "CRITICAL"
    assert c2["should_promote"] is False

    u = model_monitoring_service.evaluate_model_quality(None, override_thresholds=t)
    assert u["status"] == "UNKNOWN"
    assert u["should_promote"] is False


def test_04_critical_degradation_blocks_artifact_overwrite_and_persists_alert(
    db_session, tmp_path, monkeypatch
):
    _seed_multiyear_transactions(db_session)

    # Existing healthy deployed production model artifact
    prod_pkl = tmp_path / "prod_inventory_model.pkl"
    healthy_baseline = DummyRegressor(strategy="constant", constant=77.0).fit([[1], [2]], [77.0, 77.0])
    joblib.dump(healthy_baseline, prod_pkl)
    baseline_sha = hashlib.sha256(prod_pkl.read_bytes()).hexdigest()

    mlflow_uri = f"sqlite:///{(tmp_path / 'mon_mlflow.db').as_posix()}"

    # Tight thresholds force CRITICAL state on the multi-year test split
    res = track_inventory.train_and_track_inventory_model(
        db=db_session,
        tracking_uri=mlflow_uri,
        experiment_name="Test_Monitoring",
        model_name="TestMonForecast",
        n_estimators=10,
        local_save_path=str(prod_pkl),
        override_thresholds={
            "mae_warning": 5.0,
            "mae_critical": 10.0,
            "wape_warning": 0.10,
            "wape_critical": 0.20,
        },
        block_critical_overwrite=True,
    )

    assert res["monitoring"]["status"] == "CRITICAL"
    assert res["model_promoted"] is False
    assert res["model_version"] is None
    # Existing healthy model artifact must remain untouched
    assert hashlib.sha256(prod_pkl.read_bytes()).hexdigest() == baseline_sha
    assert joblib.load(prod_pkl).predict([[6]])[0] == 77.0

    # Pipeline execution persists monitoring status & alerts into WorkflowAuditLog
    monkeypatch.setenv("MLFLOW_TRACKING_URI", mlflow_uri)
    monkeypatch.setenv("FORECAST_MAE_WARNING_THRESHOLD", "5.0")
    monkeypatch.setenv("FORECAST_MAE_CRITICAL_THRESHOLD", "10.0")
    with patch("track_inventory.train_and_track_inventory_model") as mock_train:
        mock_train.return_value = res
        report = run_analytical_pipeline(db=db_session)

    inv_details = report["task_details"]["inventory_forecasting_retraining"]["details"]
    assert inv_details["monitoring"]["status"] == "CRITICAL"
    assert inv_details["model_promoted"] is False

    latest_mon = model_monitoring_service.get_latest_model_monitoring_status(
        db=db_session,
        tracking_uri=mlflow_uri,
        model_name="TestMonForecast",
    )
    assert latest_mon["status"] == "CRITICAL"
    assert latest_mon["evaluated_at"] is not None
    assert len(latest_mon["alerts"]) >= 1
    assert len(latest_mon["history"]) >= 1


def test_05_failed_evaluation_reported_honestly(db_session, tmp_path):
    db_session.add(
        WorkflowAuditLog(
            run_id="pipeline-failed-mon-01",
            start_time=datetime(2026, 12, 1, 2, 0, 0),
            end_time=datetime(2026, 12, 1, 2, 0, 5),
            status="FAILED",
            total_rows_processed=0,
            task_details={
                "inventory_forecasting_retraining": {
                    "status": "FAILED",
                    "error": "Database read failure during holdout split",
                    "details": {},
                }
            },
        )
    )
    db_session.commit()

    mon = model_monitoring_service.get_latest_model_monitoring_status(
        db=db_session,
        tracking_uri=f"sqlite:///{(tmp_path / 'absent.db').as_posix()}",
    )
    assert mon["status"] == "CRITICAL"
    assert mon["model_promoted"] is False
    assert mon["should_promote"] is False
    assert "Database read failure" in mon["summary"]


def test_06_admin_monitoring_endpoint_rbac_and_health_integration(client, db_session, tmp_path, monkeypatch):
    mlflow_uri = f"sqlite:///{(tmp_path / 'api_mon_mlflow.db').as_posix()}"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", mlflow_uri)

    # Seed genuine audit monitoring payload
    db_session.add(
        WorkflowAuditLog(
            run_id="pipeline-healthy-api-01",
            start_time=datetime.now(timezone.utc).replace(tzinfo=None),
            end_time=datetime.now(timezone.utc).replace(tzinfo=None),
            status="SUCCESS",
            total_rows_processed=600,
            task_details={
                "inventory_forecasting_retraining": {
                    "status": "SUCCESS",
                    "details": {
                        "mlflow_run_id": "run-abc-123",
                        "registered_model": "InventoryForecast",
                        "registered_version": "99",
                        "model_promoted": True,
                        "metrics": {"mae": 18.2, "rmse": 20.4, "wape": 0.19, "r2": 0.42, "forecast_accuracy": 81.0},
                    },
                }
            },
        )
    )
    db_session.commit()

    cust_h = _admin_headers(db_session, "cust_mon@test.com", UserRole.CUSTOMER, customer_id=1)
    vend_h = _admin_headers(db_session, "vend_mon@test.com", UserRole.VENDOR, vendor_id=1)
    admin_h = _admin_headers(db_session, "admin_mon@test.com", UserRole.ADMIN)

    assert client.get("/admin/monitoring/models", headers={"X-Enforce-Auth": "true"}).status_code == 401
    assert client.get("/admin/monitoring/models", headers=cust_h).status_code == 403
    assert client.get("/admin/monitoring/models", headers=vend_h).status_code == 403

    mon_resp = client.get("/admin/monitoring/models", headers=admin_h)
    assert mon_resp.status_code == 200
    mon_data = mon_resp.json()
    assert mon_data["status"] == "HEALTHY"
    assert mon_data["model_version"] == "99"
    assert mon_data["metrics"]["mae"] == 18.2
    assert mon_data["metrics"]["wape"] == 0.19
    assert mon_data["evaluated_at"] is not None

    health_resp = client.get("/admin/health", headers=admin_h)
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert len(health_data["components"]) == 7
    assert health_data["model_monitoring"]["status"] == "HEALTHY"
    assert health_data["components"]["forecasting_api"]["details"]["model_monitoring"]["model_version"] == "99"


def test_07_admin_integration_status_ui_renders_monitoring_metrics_and_alerts():
    from streamlit.testing.v1 import AppTest

    now_iso = datetime.now(timezone.utc).isoformat()
    report_with_monitoring = {
        "overall_status": "DEGRADED",
        "status": "degraded",
        "database": "connected",
        "system_name": "ShopSense",
        "version": "1.0.0",
        "timestamp": now_iso,
        "model_monitoring": {
            "status": "CRITICAL",
            "model_name": "InventoryForecast",
            "model_version": "13",
            "model_promoted": False,
            "evaluated_at": "2026-12-01T02:00:00+00:00",
            "metrics": {"mae": 58.67, "rmse": 61.1, "wape": 0.45, "r2": -2.1, "forecast_accuracy": 55.0},
            "thresholds": {"mae_warning": 25.0, "mae_critical": 50.0, "wape_warning": 0.25, "wape_critical": 0.40},
            "alerts": [{"metric": "mae", "severity": "CRITICAL", "message": "MAE exceeded critical bound"}],
            "summary": "MAE (58.6700 units) exceeded CRITICAL threshold (> 50.0 units).",
        },
        "components": {
            "database": {"name": "Database", "status": "HEALTHY", "message": "OK", "last_checked": now_iso, "latency_ms": 1.0, "details": {}},
            "sales_api": {"name": "Sales API", "status": "HEALTHY", "message": "OK", "last_checked": now_iso, "latency_ms": 1.0, "details": {}},
            "forecasting_api": {"name": "Forecasting API", "status": "DEGRADED", "message": "CRITICAL drift", "last_checked": now_iso, "latency_ms": 1.0, "details": {}},
            "recommendation_api": {"name": "Recommendation API", "status": "DEGRADED", "message": "Dynamic", "last_checked": now_iso, "latency_ms": 1.0, "details": {}},
            "mlflow": {"name": "MLflow", "status": "HEALTHY", "message": "OK", "last_checked": now_iso, "latency_ms": 1.0, "details": {"experiments_count": 2, "registered_models_count": 1}},
            "automated_workflows": {"name": "Automated Workflows", "status": "HEALTHY", "message": "OK", "last_checked": now_iso, "latency_ms": 1.0, "details": {"scheduler_running": True, "latest_result": "SUCCESS", "last_execution": now_iso}},
            "backend_application": {"name": "Backend Application", "status": "HEALTHY", "message": "OK", "last_checked": now_iso, "latency_ms": 0.5, "details": {}},
        },
    }

    with patch("app.services.health_service.get_system_health", return_value=report_with_monitoring):
        at = AppTest.from_file(DASHBOARD_PATH)
        at.session_state["auth_user"] = {"id": 1, "email": "admin@shopsense.com", "role": "ADMIN"}
        at.run(timeout=60)
        at.radio[0].set_value("🩺 Integration Status / System Health").run(timeout=60)

        assert len(at.exception) == 0
        # 7-component dataframe contract remains intact
        assert len(at.dataframe[-1].value) == 7

        metric_strs = [f"{m.label}: {m.value}" for m in at.metric]
        assert any("58.67 units" in ms for ms in metric_strs), f"Metrics: {metric_strs}"
        assert any("45.0%" in ms for ms in metric_strs), f"Metrics: {metric_strs}"
        assert any("InventoryForecast v13 (Blocked)" in ms for ms in metric_strs), f"Metrics: {metric_strs}"
        assert any("2026-12-01 02:00:00 UTC" in ms for ms in metric_strs), f"Metrics: {metric_strs}"
        assert any("CRITICAL" in e.value for e in at.error)
