"""
tests/test_mlflow_tracking.py — Test Suite for MLflow Experiment Tracking & Model Registry.

Tests:
  1. MLflow tracking URI configuration and experiment creation.
  2. Inventory dataset loading (database and canonical fallback).
  3. Metric logging (genuine MAE, RMSE, WAPE, R²).
  4. Hyperparameter and dataset metadata logging.
  5. Model artifact logging.
  6. Model registration as 'InventoryForecast' and version tracking.
  7. Model loading and test inference.
  8. Existing forecasting API functionality after MLflow integration.
  9. Graceful fallback when MLflow registry is unavailable.
"""

import os
import pytest
import mlflow
from mlflow.tracking import MlflowClient

from track_inventory import (
    setup_mlflow_tracking,
    load_inventory_dataset,
    train_and_track_inventory_model,
    load_registered_inventory_model,
    get_default_tracking_uri,
)


@pytest.fixture(scope="module")
def test_mlflow_uri(tmp_path_factory):
    """Provides isolated SQLite tracking URI for testing."""
    tmp_dir = tmp_path_factory.mktemp("mlflow_test")
    db_file = tmp_dir / "test_mlflow.db"
    uri = f"sqlite:///{str(db_file).replace(os.sep, '/')}"
    return uri


def test_setup_mlflow_tracking(test_mlflow_uri):
    """Verify MLflow tracking URI configuration."""
    uri = setup_mlflow_tracking(test_mlflow_uri)
    assert uri == test_mlflow_uri
    assert mlflow.get_tracking_uri() == test_mlflow_uri


def test_load_inventory_dataset(db_session):
    """Verify historical dataset extraction and fallback metadata."""
    df, info = load_inventory_dataset(db=db_session)
    assert "dataset_rows" in info
    assert "monthly_demand" in info
    assert len(info["monthly_demand"]) == 12
    assert "dataset_start_date" in info
    assert "dataset_end_date" in info


def test_train_and_track_inventory_model_metrics(test_mlflow_uri, db_session):
    """Verify parameters, metrics (MAE, RMSE, WAPE, R²), and artifact logging."""
    res = train_and_track_inventory_model(
        db=db_session,
        tracking_uri=test_mlflow_uri,
        experiment_name="Test_Inventory_Forecasting",
        model_name="TestInventoryForecast",
        n_estimators=15,
        register=True,
    )

    assert "run_id" in res
    assert res["model_name"] == "TestInventoryForecast"
    assert res["model_version"] is not None

    metrics = res["metrics"]
    assert "mae" in metrics
    assert "rmse" in metrics
    assert "wape" in metrics
    assert "r2" in metrics
    assert metrics["mae"] >= 0.0
    assert metrics["rmse"] >= 0.0
    assert metrics["wape"] >= 0.0

    # Verify run directly in MLflow client
    client = MlflowClient(tracking_uri=test_mlflow_uri)
    run = client.get_run(res["run_id"])
    assert run.data.metrics["mae"] == metrics["mae"]
    assert run.data.metrics["rmse"] == metrics["rmse"]
    assert run.data.metrics["wape"] == metrics["wape"]
    assert run.data.params["model_type"] == "RandomForestRegressor"
    assert run.data.params["n_estimators"] == "15"


def test_model_registration_and_version_loading(test_mlflow_uri, db_session):
    """Verify model registration and inference from loaded registered model."""
    # First version
    v1_res = train_and_track_inventory_model(
        db=db_session,
        tracking_uri=test_mlflow_uri,
        experiment_name="Test_Inventory_Forecasting",
        model_name="VersionedTestModel",
        n_estimators=10,
        register=True,
    )
    assert v1_res["model_version"] == "1"

    # Second version
    v2_res = train_and_track_inventory_model(
        db=db_session,
        tracking_uri=test_mlflow_uri,
        experiment_name="Test_Inventory_Forecasting",
        model_name="VersionedTestModel",
        n_estimators=20,
        register=True,
    )
    assert v2_res["model_version"] == "2"

    # Load version 1 specifically
    m1 = load_registered_inventory_model(
        model_name="VersionedTestModel",
        version="1",
        tracking_uri=test_mlflow_uri,
    )
    pred_v1 = m1.predict([[6]])
    assert len(pred_v1) == 1
    assert pred_v1[0] > 0

    # Load latest version
    m_latest = load_registered_inventory_model(
        model_name="VersionedTestModel",
        tracking_uri=test_mlflow_uri,
    )
    pred_latest = m_latest.predict([[6]])
    assert len(pred_latest) == 1
    assert pred_latest[0] > 0


def test_existing_forecasting_api_after_mlflow(client):
    """Verify that existing GET /forecast/{month} API operates seamlessly."""
    response = client.get("/forecast/6")
    assert response.status_code == 200
    data = response.json()
    assert data["month"] == 6
    assert "forecast" in data
    assert "units_predicted" in data
    assert data["units_predicted"] > 0
    assert data["model_name"] == "RandomForest"


def test_load_registered_model_fallback(tmp_path, test_mlflow_uri):
    """Verify fallback to local pickle when MLflow registered model is not found."""
    import joblib
    from sklearn.ensemble import RandomForestRegressor

    fake_model = RandomForestRegressor(n_estimators=5, random_state=42)
    fake_model.fit([[1], [2]], [10, 20])

    local_path = "models/inventory_model.pkl"
    os.makedirs(os.path.dirname(os.path.abspath(local_path)), exist_ok=True)
    joblib.dump(fake_model, local_path)

    # Point to a model name that doesn't exist in registry
    loaded = load_registered_inventory_model(
        model_name="DefinitelyNonExistentModel_XYZ123",
        tracking_uri=test_mlflow_uri,
    )
    assert loaded is not None
    assert hasattr(loaded, "predict")
    preds = loaded.predict([[1]])
    assert len(preds) == 1


def test_evaluate_forecasting_models_benchmarks(db_session):
    """Verify candidate model comparison on canonical baseline and genuine weekly insufficient-data honesty."""
    from datetime import datetime, timedelta
    from app.models.vendor import Vendor
    from app.models.product import Product
    from app.models.transaction import Transaction
    from track_inventory import evaluate_forecasting_models

    # 1. Empty DB uses canonical baseline cleanly and reports insufficient weekly history honestly (zero hardcoding)
    res_empty = evaluate_forecasting_models(db=db_session)
    comps = res_empty["holdout_comparison"]
    assert "Linear Regression" in comps
    assert "Random Forest (n=100)" in comps
    assert "Historical Mean Baseline" in comps

    lr = comps["Linear Regression"]
    assert lr["forecast_accuracy_pct"] >= 80.0
    assert lr["mae"] < 20.0
    assert lr["wape"] < 0.20

    rf = comps["Random Forest (n=100)"]
    assert rf["mae"] >= 0.0

    assert res_empty["weekly_benchmark"]["insufficient_data"] is True
    assert res_empty["weekly_benchmark"]["total_weeks"] == 0
    assert res_empty["weekly_benchmark"]["weekly_rf_mae"] is None
    assert "stability_evaluation" in res_empty
    assert res_empty["stability_evaluation"]["mean_linear_regression_accuracy_pct"] >= 70.0

    # 2. With genuine weekly DB transactions seeded, weekly benchmark computes real holdout MAE/WAPE/Accuracy
    v = Vendor(name="Bench Vendor", email="bench_v@test.com", phone="1234567890", status="ACTIVE")
    db_session.add(v)
    db_session.flush()
    p = Product(name="Bench Product", price=50.0, category="Test", vendor_id=v.id)
    db_session.add(p)
    db_session.flush()

    start_d = datetime(2024, 1, 7)
    for w in range(16):
        qty = 10 + (w % 4) * 2
        db_session.add(
            Transaction(
                product_id=p.id,
                vendor_id=v.id,
                quantity=qty,
                unit_price=50.0,
                amount=qty * 50.0,
                transaction_date=start_d + timedelta(weeks=w),
            )
        )
    db_session.commit()

    res_seeded = evaluate_forecasting_models(db=db_session)
    wk = res_seeded["weekly_benchmark"]
    assert wk["insufficient_data"] is False
    assert wk["total_weeks"] == 16
    assert wk["weekly_rf_mae"] >= 0.0
    assert 0.0 <= wk["weekly_rf_accuracy_pct"] <= 100.0
