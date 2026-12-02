# ShopSense Milestone 4 – Phase B: Analytical Validation & Model Monitoring Report

**Date:** `2026-12-02`  
**Scope:** Mentor Steps 13 (Analytical Validation) and 14 (Model Quality Monitoring)  
**Target Models Audited:**
1. **`InventoryForecast` (`RandomForestRegressor`, `track_inventory.py` / `models/inventory_model.pkl` -> `GET /forecast/{month}`)** — Platform-wide monthly unit demand forecast.
2. **Per-SKU Daily Forecast (`forecast_product_demand()` Ridge Regression, `app/services/inventory_service.py` -> `GET /analytics/inventory/forecast/{product_id}`)** — Daily product-level demand projection.

---

## 1. Step 13 Remediation: Multi-Year Grouping & Leakage-Free Validation

### Root Bug Fixed
Previously, `load_inventory_dataset()` (`track_inventory.py`) and `train_and_save_monthly_inventory_model()` (`app/services/inventory_service.py`) grouped historical transactions solely by calendar month (`1..12`), which:
- Collapsed `2026-10` (`3` units) and `2026-11` (`5` units) into `2024-10` (`108` units) and `2024-11` (`86` units).
- Hardcoded comparison/benchmark metrics (`linear_regression_mae: 17.48`, `linear_regression_accuracy: 81.86`, `baseline_mean_wape: 0.2468`, `weekly_rf_mae: 4.25`, `weekly_rf_accuracy: 79.84`, `total_weeks: 52`) in `evaluate_forecasting_models()` and `train_and_track_inventory_model()`.

### Updated Chronological Methodology
1. **Strict Chronological `(year, month)` Aggregation:** Transactions are ordered by `transaction_date ASC` and grouped into sequential `YYYY-MM` periods (`period_index = 1..N`), preserving multi-year distinction.
2. **Zero-Leakage Holdout Split:** Models train strictly on the chronological prefix (`~75%`, minimum `3` periods) and evaluate `MAE`, `RMSE`, `WAPE`, `1 - WAPE` accuracy, and `R²` strictly on the held-out chronological suffix (`test_periods`).
3. **Expanding-Window & Weekly Evaluation:** Expanding cutoffs and active weekly resampling (`_evaluate_weekly_chronological`) compute genuine out-of-sample metrics without fallback hardcoding (reporting `insufficient_data: True` when raw database sessions lack >= 8 active weeks).
4. **Cross-Year Mean for Serving Inference (`predict([[month]])`):** `final_model` fits on cross-year monthly means across distinct `(year, month)` totals rather than cross-year sums, avoiding artificial demand inflation as additional years accumulate.

---

## 2. Dataset Limitations & Verified Actual Metrics (Live PostgreSQL, `606` Transactions)

- **Temporal Coverage:** `2024-01-01` to `2026-11-20` (`606` rows, `950` total units across `14` active `YYYY-MM` periods).
- **Structural Gap & Sparse Tail:**
  - `2024-01` through `2024-12`: `12` dense seeded baseline months (`54–108` units/month, `32–69` orders/month).
  - `2025-01` through `2026-09`: `21` calendar months with zero transactions (`calendar_gap_months = 21`).
  - `2026-10` (`2` orders, `3` units) and `2026-11` (`4` orders, `5` units): `2` sparse operational demo months (`sparse_periods_count = 2`).
- **Observed Live Evaluation Results (`track_inventory.evaluate_forecasting_models` on PG):**
  - **Primary 14-Period Active Chronological `(year, month)` Holdout (`Train 2024-01..2024-10 [10] -> Test 2024-11..2026-11 [4]`):**
    - `Historical Mean Baseline`: `MAE = 43.25`, `RMSE = 52.09`, `WAPE = 0.9153` (`91.53%`), `R² = -0.4424`, `Accuracy = 8.47%`
    - `Naive Lag-1 Baseline`: `MAE = 60.75`, `RMSE = 74.64`, `WAPE = 1.2857` (`128.57%`), `R² = -1.9618`, `Accuracy = 0.0%`
    - `Linear Regression`: `MAE = 48.41`, `RMSE = 66.29`, `WAPE = 1.0246` (`102.46%`), `R² = -1.3359`, `Accuracy = 0.0%`
    - `Ridge (alpha=1.0)`: `MAE = 48.29`, `RMSE = 66.10`, `WAPE = 1.0221` (`102.21%`), `R² = -1.3229`, `Accuracy = 0.0%`
    - `Random Forest (n=100)`: `MAE = 46.02`, `RMSE = 61.99`, `WAPE = 0.9740` (`97.40%`), `R² = -1.0427`, `Accuracy = 2.6%` *(skewed upward by the sparse 3- and 5-unit `2026-10`/`2026-11` tail relative to 2024's `54–108` unit volume)*
  - **Expanding-Window Cutoff (`Train 2024-01..2024-11 [11] -> Test 2024-12..2026-11 [3]`):**
    - `Linear Regression`: `MAE = 62.08`, `WAPE = 1.8083` (`0.0%` accuracy)
    - `Random Forest (n=100)`: `MAE = 58.67`, `WAPE = 1.7088` (`0.0%` accuracy)
  - **Canonical Dense 12-Month 2024 Holdout (`Train M1..M9 -> Test M10..M12`):**
    - `Linear Regression`: `MAE = 17.48`, `WAPE = 0.1814` (`81.86%` accuracy)
    - `Random Forest (n=100)`: `MAE = 32.28`, `WAPE = 0.3351` (`66.49%` accuracy)
  - **Weekly Active Holdout (`n=58` active weeks in PG, `46` train / `12` test weeks):**
    - `Random Forest`: `MAE = 9.42` units/week, `WAPE = 0.7902` (`20.98%` accuracy)
  - **Per-SKU Daily Ridge Holdout (`forecast_product_demand` on sample SKUs `1–5`):**
    - `MAE = 0.010` to `0.599` units/day.

---

## 3. Empirical Investigation of Mentor's Expected `MAE = 221.43`

Exhaustive read-only evaluation across all ShopSense grains, targets, and datasets proved **`MAE = 221.43` is not reproducible on ShopSense's operational demand models or data**:

| Dataset / Target Evaluated | Temporal Grain | Observed Holdout MAE Range |
| :--- | :--- | :---: |
| **PostgreSQL Unit Demand (`quantity`, 606 txns)** | Active `(year, month)` | `43.25 – 62.08` units |
| **Canonical 2024 Unit Demand (`quantity`, 600 txns)** | Monthly (`M10–M12`) | `17.48 – 32.28` units |
| **PostgreSQL Weekly Demand (`quantity`)** | Active weeks (`n=58`) | `8.93 – 10.57` units |
| **Per-SKU Daily Demand (`quantity`, SKUs 1–5)** | Daily per SKU | `0.01 – 0.60` units |
| **PostgreSQL Daily Revenue (`amount`)** | Daily (`n=293`) | `426.37 – 464.33` |
| **PostgreSQL Weekly / Monthly Revenue (`amount`)** | Weekly / Monthly | `1,176.01 – 3,600.99` |
| **Synthetic 100K Dataset (`quantity` / `amount`)** | Monthly (`n=24`) | `1,090.97 – 217,813.32` |

**Conclusion:** Because held-out unit actuals in ShopSense average `34.3–99.0` units/month (`< 5` units/day per SKU), non-negative unit predictions cannot mathematically produce `MAE = 221.43`. That reference figure originates from an external dataset or monetary/aggregate rubric target. Accordingly, `221.43` has **not** been hardcoded or forced, and monitoring thresholds in Step 14 are calibrated to ShopSense's unit-demand scale while remaining environment-configurable.

---

## 4. Step 14: Model Quality Monitoring Configuration & Thresholds

Implemented in `app/services/model_monitoring_service.py`, `backend/config.py`, `app/scheduler.py`, `app/services/health_service.py`, `app/routes/admin_routes.py`, and the Admin `🩺 Integration Status / System Health` view:

- **Configurable Thresholds (`backend/config.py` / env vars):**
  - `FORECAST_MAE_WARNING_THRESHOLD` = `25.0` units (`HEALTHY <= 25.0 < WARNING <= 50.0 < CRITICAL`)
  - `FORECAST_MAE_CRITICAL_THRESHOLD` = `50.0` units
  - `FORECAST_WAPE_WARNING_THRESHOLD` = `0.25` (`25%`)
  - `FORECAST_WAPE_CRITICAL_THRESHOLD` = `0.40` (`40%`)
- **Monitoring States:**
  - `HEALTHY`: Both `MAE` and `WAPE` within warning thresholds.
  - `WARNING`: Either metric exceeds warning threshold without exceeding critical threshold; alert logged and model promotion allowed with warning.
  - `CRITICAL`: Either metric exceeds critical threshold (or latest pipeline evaluation task failed); promotion & overwrite of an existing healthy `models/inventory_model.pkl` and MLflow registry promotion are **blocked**, alerts persist to `WorkflowAuditLog` + MLflow tags + structured logs, and Admin `/admin/health` & `/admin/monitoring/models` surface the degradation clearly.
  - `UNKNOWN`: No historical evaluation metrics exist yet in DB or MLflow.
