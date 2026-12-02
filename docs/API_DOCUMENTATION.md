# ShopSense REST API Documentation

**Service Title:** `ShopSense Analytics Platform`  
**API Version:** `1.0.0` (`app/main.py`, `backend/config.py`)  
**Specification Coverage:** `92` unique paths / `97` registered HTTP operations verified directly against live `app.openapi()`  
**Related Guides:** [System Architecture](system_architecture.md) · [Deployment & Setup Guide](deployment_setup_guide.md) · [Operations Manual](operations_manual.md) · [Forecasting Validation Report](forecasting_validation_report.md) · [README](../README.md)

---

## 1. Base URLs, Interactive Docs & Request Tracing

| Environment | API Base URL | Interactive Swagger UI | ReDoc | OpenAPI JSON |
| :--- | :--- | :--- | :--- | :--- |
| **Local Host (Uvicorn)** | `http://127.0.0.1:8000` | `http://127.0.0.1:8000/docs` | `http://127.0.0.1:8000/redoc` | `http://127.0.0.1:8000/openapi.json` |
| **Docker Compose (Host Exposed)** | `http://localhost:8000` | `http://localhost:8000/docs` | `http://localhost:8000/redoc` | `http://localhost:8000/openapi.json` |
| **Docker Compose (Internal DNS)** | `http://backend:8000` | — | — | — |

### Request Tracing & Secret Redaction Middleware (`app/core/logging_config.py`)
- Every HTTP request passes through `http_request_logging_middleware`.
- Supplying `X-Request-ID: <id>` propagates your correlation ID in logs and echoes `X-Request-ID` in the HTTP response headers (if omitted, the API generates a short correlation ID automatically).
- Request logs record method, path, status code, and latency in milliseconds cleanly while redacting Bearer tokens, JWTs, passwords, secret keys, and database credentials.

---

## 2. Authentication, JWT Lifecycle, RBAC & Tenant Isolation

### Cryptographic Model (`app/core/security.py`, `app/core/config.py`)
- **Signing Key Resolution:** Unified across `JWT_SECRET_KEY` and `SECRET_KEY`. In `ENVIRONMENT=production` (or `prod`), keys must match if both are supplied, must not be placeholders, and must be at least `32` characters long (startup aborts otherwise).
- **Algorithm:** `HS256` (`JWT_ALGORITHM`).
- **Access Token:** Default lifetime `30` minutes (`ACCESS_TOKEN_EXPIRE_MINUTES`). Carries claims `sub` (`user_id`), `email`, `role`, `vendor_id`, `customer_id`, `token_version`, `jti`, and `type="access"`. Sent via HTTP header:
  ```http
  Authorization: Bearer <access_token>
  ```
- **Refresh Token:** Default lifetime `7` days (`REFRESH_TOKEN_EXPIRE_DAYS`). Only a **SHA-256 digest** is persisted in PostgreSQL (`refresh_tokens.token_hash`). Presenting a revoked refresh token triggers **replay reuse detection** and revokes every token in its `token_family`.
- **Session Revocation:** Calling `/auth/logout`, `/auth/logout-all`, `/auth/change-password`, changing a user's `role` or `vendor_id` linkage, or setting `is_active=false` increments `users.token_version` and/or blacklists the calling access `jti` (`_REVOKED_ACCESS_JTIS`), rejecting previously issued tokens cleanly with `HTTP 401`.

### RBAC & Tenant Isolation Rules (`app/core/dependencies.py`)
| Guard Dependency | Who Is Allowed | Enforcement Behavior |
| :--- | :--- | :--- |
| Public / No Guard | Anyone | Operational metrics & probes without user ownership requirements. |
| `get_optional_user` | Anyone (token optional) | Returns `None` if unauthenticated; validates token if `Authorization: Bearer ...` is passed. Public catalog routes hide unapproved/non-operational vendors (`PENDING_APPROVAL`, `REJECTED`, `SUSPENDED`, `TERMINATED`) unless caller is `ADMIN` or the owning `VENDOR`. |
| `require_authenticated_user` / `get_current_user` | Any active `ADMIN`, `VENDOR`, or `CUSTOMER` | Rejects missing/invalid/expired tokens (`401`), inactive accounts (`403`), or non-loopback unauthenticated callers (`403`). Legacy test loopback bypass is **strictly disabled** when `ENVIRONMENT` is `production`/`prod`, outside `pytest`/explicit test mode, or when `X-Enforce-Auth: true` or forwarded proxy headers exist. |
| `require_admin` | `ADMIN` only | Returns `HTTP 403 Forbidden` for `VENDOR` or `CUSTOMER`. |
| `require_vendor_or_admin` + `verify_vendor_tenant` | `ADMIN` or owning `VENDOR` | `VENDOR` queries scope strictly to `current_user.vendor_id`; requesting another `vendor_id` returns `HTTP 403`. `CUSTOMER` returns `HTTP 403`. Catalog writes and stock movements additionally require vendor operational status (`ACTIVE` or `LEGACY_ACTIVE`). |
| `verify_customer_tenant` | `ADMIN` or owning `CUSTOMER` | `CUSTOMER` accessing another `customer_id` (or `VENDOR` accessing customer-private endpoints) returns `HTTP 403 Forbidden`. |

---

## 3. Standard Error Format & HTTP Status Codes

| Status Code | Meaning | Standard JSON Shape |
| :---: | :--- | :--- |
| **`400`** | Business rule or query validation error (e.g., invalid date format, non-CSV upload, empty file, invalid stock movement) | `{"detail": "<actionable explanation>"}` |
| **`401`** | Missing, invalid, expired, or revoked Bearer JWT (`WWW-Authenticate: Bearer`) or bad login credentials | `{"detail": "..."}` |
| **`403`** | RBAC role denial, cross-tenant `vendor_id`/`customer_id` access, inactive user, unapproved vendor action, or remote unauthenticated call | `{"detail": "..."}` |
| **`404`** | Requested entity (`vendor_id`, `product_id`, `refund_id`, `batch_id`, `record_id`, `customer_id`) does not exist (or hidden unapproved vendor product) | `{"detail": "..."}` |
| **`409`** | Resource conflict (duplicate email, duplicate idempotency mismatch) | `{"detail": "..."}` |
| **`422`** | FastAPI / Pydantic request schema or parameter type/bound failure (`HTTPValidationError`) | `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` |
| **`503`** | Service readiness failure on `GET /health/ready` when PostgreSQL is unreachable | `{"detail": {"status": "NOT_READY", "database": "UNAVAILABLE", "timestamp": "..."}}` |

---

## 4. Health & Infrastructure Endpoints (`3` operations)

| Method | Path | Auth | Response (`200`) | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | `application/json` | Root liveness banner (`{"status": "ok", "message": "ShopSense API is running."}`). |
| `GET` | `/health/live` | Public | `application/json` | Process liveness probe (performs zero DB calls). Returns `status="UP"`, `service`, `version`, `timestamp`. |
| `GET` | `/health/ready` | Public | `application/json` (`503` if DB down) | Database readiness probe executing `SELECT 1`. Used as container `HEALTHCHECK` in `Dockerfile.backend` & `docker-compose.yml`. |

#### Example: `GET /health/ready`
```json
{
  "status": "READY",
  "database": "HEALTHY",
  "timestamp": "2026-12-02T12:09:49.187537+00:00"
}
```

---

## 5. Authentication & User Administration (`13` operations)

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Public | Body: `UserRegisterRequest` (`email*`, `password*`, `customer_id`) | `201` `UserResponse` (`role="CUSTOMER"`) |
| `POST` | `/auth/register-vendor` | Public | Body: `VendorRegisterRequest` (`owner_name*`, `business_name*`, `email*`, `phone*`, `category*`, `tax_id`, `address`, `password*`, `password_confirmation*`) | `201` `VendorRegisterResponse` (`vendor_status="PENDING_APPROVAL"`) |
| `POST` | `/auth/login` | Public | Body: `UserLoginRequest` (`email*`, `password*`) | `200` `TokenResponse` |
| `POST` | `/auth/refresh` | Public (Refresh JWT) | Body: `RefreshTokenRequest` (`refresh_token*`) | `200` `TokenResponse` (rotated pair) |
| `GET` | `/auth/me` | Authenticated | — | `200` `UserResponse` |
| `POST` | `/auth/logout` | Authenticated | Body: `RefreshTokenRequest` (`refresh_token*`) | `200` `MessageResponse` |
| `POST` | `/auth/logout-all` | Authenticated | — | `200` `MessageResponse` |
| `POST` | `/auth/change-password` | Authenticated | Body: `ChangePasswordRequest` (`current_password*`, `new_password*`) | `200` `MessageResponse` (increments `token_version`) |
| `POST` | `/auth/admin/users` | `ADMIN` | Body: `AdminCreateUserRequest` (`email*`, `password*`, `role*`, `vendor_id`, `customer_id`, `is_active=true`, `is_verified=true`) | `201` `UserResponse` |
| `GET` | `/auth/admin/users` | `ADMIN` | Query: `role`, `skip=0`, `limit=50` | `200` `array[UserResponse]` |
| `GET` | `/auth/admin/users/{user_id}` | `ADMIN` | Path: `user_id*` (int) | `200` `UserResponse` |
| `PATCH` | `/auth/admin/users/{user_id}/status` | `ADMIN` | Path: `user_id*`; Body: `AdminUpdateUserStatusRequest` (`is_active`, `is_verified`) | `200` `UserResponse` |
| `PATCH` | `/auth/admin/users/{user_id}/role` | `ADMIN` | Path: `user_id*`; Body: `AdminUpdateUserRoleRequest` (`role*`, `vendor_id`, `customer_id`) | `200` `UserResponse` |

#### Example: `POST /auth/login`
```json
// Request
{
  "email": "admin@shopsense.internal",
  "password": "<your-admin-password>"
}

// Response (200 OK — TokenResponse)
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 1800,
  "user_id": 1,
  "email": "admin@shopsense.internal",
  "role": "ADMIN",
  "vendor_id": null,
  "customer_id": null
}
```

---

## 6. Admin Overview, Diagnostics & Model Monitoring (`4` operations)

All routes under `/admin/*` require `ADMIN` privileges (`require_admin`).

| Method | Path | Auth | Parameters | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/admin/overview` | `ADMIN` | — | `200` `AdminOverviewResponse` |
| `GET` | `/admin/stats` | `ADMIN` | — | `200` `AdminStatsResponse` |
| `GET` | `/admin/health` | `ADMIN` | — | `200` `IntegrationStatusResponse` (7 component diagnostics + `model_monitoring`) |
| `GET` | `/admin/monitoring/models` | `ADMIN` | — | `200` JSON monitoring status (`status`, `metrics`, `thresholds`, `alerts`, `should_promote`, `history`) |

#### Example: `GET /admin/monitoring/models`
```json
{
  "status": "WARNING",
  "model_name": "InventoryForecast",
  "model_version": "13",
  "run_id": "cb4a4c5275d140b1b6c54bd67d24f98a",
  "evaluated_at": "2026-11-29T20:30:35.352461",
  "metrics": {
    "mae": 34.95,
    "rmse": 36.0023,
    "wape": 0.353,
    "r2": -16.3594,
    "forecast_accuracy": 64.7
  },
  "thresholds": {
    "mae_warning": 25.0,
    "mae_critical": 50.0,
    "wape_warning": 0.25,
    "wape_critical": 0.4
  },
  "alerts": [
    {
      "metric": "mae",
      "severity": "WARNING",
      "actual_value": 34.95,
      "threshold_value": 25.0,
      "message": "MAE (34.9500 units) exceeded WARNING threshold (> 25.0 units)."
    }
  ],
  "should_promote": true,
  "source": "workflow_audit"
}
```

---

## 7. Vendor Onboarding & Governance (`6` operations)

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/vendors/` | `ADMIN` | Body: `VendorCreate` (`name*`, `owner_name`, `email*`, `phone*`, `address`, `tax_id`, `business_type`, `category`, `commission_tier='TIER_STANDARD'`) | `201` `VendorResponse` |
| `GET` | `/vendors/` | `ADMIN` | Query: `skip=0`, `limit=100` (max `500`), `status` | `200` `array[VendorResponse]` |
| `GET` | `/vendors/me` | `VENDOR` (own profile; allows pending/rejected/suspended) | — | `200` `VendorResponse` |
| `GET` | `/vendors/{vendor_id}` | `ADMIN` or owning `VENDOR` (`verify_vendor_tenant`) | Path: `vendor_id*` (int) | `200` `VendorResponse` |
| `PUT` | `/vendors/{vendor_id}` | `ADMIN` or owning `VENDOR` (`verify_vendor_tenant`; blocked if `TERMINATED`) | Path: `vendor_id*`; Body: `VendorUpdate` | `200` `VendorResponse` |
| `PUT` | `/vendors/{vendor_id}/status` | `ADMIN` | Path: `vendor_id*`; Body: `VendorStatusUpdate` (`status*`, `verification_notes`, `compliance_status`, `commission_tier`) | `200` `VendorResponse` |

#### Example: `PUT /vendors/{vendor_id}/status`
```json
// Request
{
  "status": "ACTIVE",
  "commission_tier": "TIER_PREFERRED",
  "compliance_status": "VERIFIED",
  "verification_notes": "GSTIN verified and approved for catalog listing."
}

// Response (200 OK — VendorResponse)
{
  "id": 7,
  "name": "Apex Electronics",
  "owner_name": "Rohan Mehta",
  "email": "ops@apexelectronics.example",
  "phone": "+91-9876543210",
  "status": "ACTIVE",
  "commission_tier": "TIER_PREFERRED",
  "commission_rate": 0.1,
  "compliance_status": "VERIFIED",
  "verification_notes": "GSTIN verified and approved for catalog listing.",
  "created_at": "2026-11-25T11:45:00"
}
```

---

## 8. Product Catalog & Taxonomy Normalization (`6` operations)

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/products/` | `get_optional_user` *(filters out non-operational vendors unless `ADMIN` or owning `VENDOR`)* | Query: `skip=0`, `limit=100` (max `500`), `vendor_id` | `200` `array[ProductResponse]` |
| `POST` | `/products/` | `get_current_user` + `verify_vendor_tenant` + active vendor check | Body: `ProductCreate` (`name*`, `description`, `price*`, `cost_price`, `category`, `parent_category`, `vendor_id*`) | `201` `ProductResponse` |
| `GET` | `/products/{product_id}` | `get_optional_user` *(404 for unapproved vendor SKUs to public/customers)* | Path: `product_id*` (int) | `200` `ProductResponse` |
| `PUT` | `/products/{product_id}` | `get_current_user` + `verify_vendor_tenant` + active vendor check | Path: `product_id*`; Body: `ProductUpdate` | `200` `ProductResponse` |
| `GET` | `/catalog/normalize` | Public | — | `200` `CatalogNormalizationSummaryResponse` |
| `GET` | `/catalog/normalize/{product_id}` | Public | Path: `product_id*` (int) | `200` `NormalizedCatalogItem` |

---

## 9. Inventory Operations & Demand Forecasting (`8` operations)

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/analytics/inventory/status` | `require_vendor_or_admin` *(tenant-scoped for `VENDOR`)* | — | `200` Stock & valuation list |
| `GET` | `/analytics/inventory/movements` | `require_vendor_or_admin` *(tenant-scoped for `VENDOR`)* | Query: `product_id`, `movement_type`, `limit=100` (`1..1000`) | `200` Movement audit history |
| `POST` | `/inventory/movements` | `ADMIN` or owning operational `VENDOR` | Body: `StockMovementCreate` (`product_id*`, `movement_type*`, `quantity*`, `source_warehouse`, `target_warehouse`, `reference_id`, `notes`) | `201` Created stock movement JSON |
| `GET` | `/analytics/inventory/turnover` | Public | Query: `days=365` (`7..1095`) | `200` Turnover ratio, DSI & velocity tiers |
| `GET` | `/analytics/inventory/low-stock` | Public | — | `200` Low-stock items & depletion days |
| `GET` | `/analytics/inventory/replenishment` | Public | Query: `lead_time_days=5` (`1..60`), `service_level=0.95` (`0.5..0.999`) | `200` Reorder point & safety stock items |
| `GET` | `/analytics/inventory/forecast/{product_id}` | Public | Path: `product_id*` (int); Query: `forecast_days=14` (`1..90`) | `200` Daily SKU forecast, CI bounds & chronological holdout `mae`/`rmse`/`wape`/`r2` |
| `GET` | `/forecast/{month}` | Public | Path: `month*` (int `1..24`; `400` out of range) | `200` `ForecastResponse` (`month`, `forecast`, `units_predicted`, `model_name`) |

#### Example: `GET /forecast/1`
```json
{
  "month": 1,
  "forecast": 64.12,
  "units_predicted": 64,
  "model_name": "RandomForest"
}
```

#### Example: `POST /inventory/movements`
```json
// Request
{
  "product_id": 3,
  "movement_type": "RESTOCK",
  "quantity": 25,
  "target_warehouse": "Mumbai-Hub-1",
  "notes": "Q4 replenishment PO-8821"
}

// Response (201 Created)
{
  "movement_id": 621,
  "product_id": 3,
  "movement_type": "RESTOCK",
  "quantity": 25,
  "source_warehouse": null,
  "target_warehouse": "Mumbai-Hub-1",
  "reference_id": null,
  "notes": "Q4 replenishment PO-8821",
  "created_at": "2026-12-02T12:15:00"
}
```

---

## 10. Executive Analytics API (`4` operations)

| Method | Path | Auth | Parameters | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/analytics/executive/summary` | `ADMIN` | Query: `start_date`, `end_date` (`YYYY-MM-DD`), `vendor_id` (`>=1`), `top_n=10` (`1..100`) | `200` `ExecutiveSummaryResponse` |
| `GET` | `/analytics/executive/trends` | `ADMIN` | Query: `granularity='monthly'` (`monthly`/`daily`), `start_date`, `end_date`, `vendor_id` (`>=1`) | `200` `ExecutiveTrendsResponse` |
| `GET` | `/analytics/executive/vendors` | `ADMIN` | Query: `start_date`, `end_date`, `skip=0`, `limit=25` (`1..100`) | `200` `ExecutiveVendorProductDrilldownResponse` |
| `GET` | `/analytics/executive/vendor-summary` | `require_vendor_or_admin` + `verify_vendor_tenant` | Query: `vendor_id`, `start_date`, `end_date`, `top_n=10` (`1..100`) | `200` `ExecutiveVendorTenantSummaryResponse` (`404` if vendor missing) |

#### Example: `GET /analytics/executive/summary?start_date=2024-01-01&end_date=2024-12-31` (abbreviated `ExecutiveSummaryResponse`)
```json
{
  "generated_at": "2026-12-02T12:16:00+00:00",
  "filters": {"start_date": "2024-01-01", "end_date": "2024-12-31", "is_filtered": true, "vendor_id": null},
  "financials": {
    "gross_sales_gmv": 87725.58,
    "discounts_total": 0.0,
    "refunds_total": 0.0,
    "net_sales": 87725.58,
    "total_transactions": 600,
    "total_units_sold": 942,
    "avg_order_value": 146.21,
    "has_cost_data": true,
    "cost_coverage_complete": false,
    "is_partial_profit": true,
    "cogs_coverage_pct": 64.5,
    "coverage_status": "PARTIAL_COGS_COVERAGE"
  },
  "inventory_health": {"total_skus": 14, "healthy_skus": 12, "low_stock_skus": 2, "critical_out_of_stock_skus": 0}
}
```

---

## 11. Sales, Revenue & Scheduled Pipeline Endpoints (`16` operations)

| Method | Path | Auth | Parameters | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/analytics/revenue` | Public | — | `200` `TotalRevenueResponse` |
| `GET` | `/analytics/revenue/total` | Public | — | `200` `TotalRevenueSummaryResponse` |
| `GET` | `/analytics/revenue/by-vendor` | `require_vendor_or_admin` *(tenant-scoped)* | — | `200` `array[VendorRevenueItem]` |
| `GET` | `/analytics/revenue/by-product` | Public | — | `200` `array[ProductRevenueItem]` |
| `GET` | `/analytics/top-selling-product` | Public | — | `200` `TopSellingProductResponse` (`404` if empty) |
| `GET` | `/analytics/summary` | Public | — | `200` `AnalyticsSummaryResponse` |
| `GET` | `/analytics/transactions` | `get_current_user` *(filtered for `VENDOR`/`CUSTOMER`)* | Query: `skip=0`, `limit=200` (`1..1000`) | `200` `array[TransactionListItem]` |
| `GET` | `/analytics/vendor-performance` | `require_vendor_or_admin` *(tenant-scoped)* | — | `200` `array[VendorPerformanceItem]` |
| `GET` | `/analytics/revenue/growth` | Public | — | `200` `RevenueGrowthResponse` |
| `GET` | `/analytics/revenue/benchmarking` | `ADMIN` | — | `200` `VendorBenchmarkResponse` |
| `GET` | `/analytics/revenue/profit-margins` | Public | — | `200` `ProfitMarginResponse` (honest nullable COGS coverage) |
| `GET` | `/analytics/revenue/by-category` | Public | — | `200` `CategoryRevenueResponse` |
| `GET` | `/analytics/revenue/by-region` | Public | — | `200` `RegionalRevenueResponse` |
| `GET` | `/analytics/vendors/payouts` | `require_vendor_or_admin` *(tenant-scoped; `403` on other `vendor_id`)* | Query: `vendor_id` | `200` `VendorSettlementResponse` |
| `GET` | `/analytics/pipeline/audit` | `ADMIN` | Query: `limit=10` (`1..100`) | `200` Recent `WorkflowAuditLog` entries |
| `POST` | `/analytics/pipeline/run` | `ADMIN` | — | `200` Executed pipeline run summary & monitoring payload |

---

## 12. Customer Intelligence, Churn, Cohorts & CLV (`10` operations)

| Method | Path | Auth | Parameters | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/analytics/customers` | Public | — | `200` `CustomerMetricsResponse` |
| `GET` | `/analytics/customers/summary` | Public | — | `200` Customer base summary JSON |
| `GET` | `/analytics/customers/rfm` | Public | — | `200` Recency-Frequency-Monetary metrics |
| `GET` | `/analytics/customers/segments` | Public | Query: `n_clusters` (optional int) | `200` K-Means segments & silhouette score |
| `GET` | `/analytics/customers/churn` | Public | — | `200` `CustomerChurnResponse` |
| `GET` | `/analytics/customers/churn/{customer_id}` | `get_current_user` + `verify_customer_tenant` | Path: `customer_id*` (int) | `200` `SingleCustomerChurnResponse` |
| `GET` | `/analytics/customers/cohorts` | Public | — | `200` `CohortRetentionMatrixResponse` |
| `GET` | `/analytics/customers/clv` | Public | — | `200` `CustomerCLVResponse` |
| `GET` | `/analytics/customers/clv/{customer_id}` | `get_current_user` + `verify_customer_tenant` | Path: `customer_id*` (int) | `200` `SingleCustomerCLVResponse` |
| `GET` | `/analytics/customers/conversion-funnel` | Public | — | `200` `ConversionFunnelResponse` |

---

## 13. Recommendations Engine (`6` operations)

| Method | Path | Auth | Parameters | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/recommend/{customer_id}` | `get_current_user` + `verify_customer_tenant` | Path: `customer_id*` (int) | `200` `SingleRecommendationResponse` |
| `GET` | `/recommendations/customer/{customer_id}` | `get_current_user` + `verify_customer_tenant` | Path: `customer_id*`; Query: `top_n=5` (`1..20`), `exclude_purchased=true` | `200` Personalized CF recommendations JSON |
| `GET` | `/recommendations/popular` | Public | Query: `top_n=5` (`1..20`) | `200` Popularity cold-start items |
| `GET` | `/recommendations/evaluation` | Public | Query: `k=5` (`1..10`) | `200` Offline `Precision@K` & `Recall@K` |
| `GET` | `/recommendations/hybrid/evaluation` | Public | Query: `k=5` (`1..10`), `holdout_date='2024-10-01'` | `200` `RecommendationEvaluationResponse` |
| `GET` | `/recommendations/hybrid/{customer_id}` | `get_current_user` + `verify_customer_tenant` | Path: `customer_id*`; Query: `top_n=5` (`1..20`), `alpha=0.6`, `exclude_interacted=true` | `200` `HybridRecommendationResponse` |

---

## 14. Refunds, Offer Strategy & Analytical Reports (`9` operations)

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/refunds/` | `ADMIN` | Body: `RefundCreate` (`transaction_id*`, `amount*`, `idempotency_key*`, `reason`, `restock_inventory=false`, `returned_quantity=0`) | `201` `RefundResponse` |
| `GET` | `/refunds/{refund_id}` | `get_current_user` *(tenant-checked for `VENDOR`/`CUSTOMER`)* | Path: `refund_id*` (int) | `200` `RefundResponse` |
| `GET` | `/refunds/transaction/{transaction_id}` | `get_current_user` *(tenant-checked for `VENDOR`/`CUSTOMER`)* | Path: `transaction_id*` (int) | `200` `array[RefundResponse]` |
| `GET` | `/offers/strategy` | Public | Query: `limit=20` (`1..100`) | `200` `OfferStrategyResponse` |
| `POST` | `/offers/stock-impact` | Public | Body: `StockImpactRequest` (`product_id*`, `discount_pct*`, `forecast_horizon_days=30`, `confirmed_replenishment=0`) | `200` `StockImpactResponse` |
| `GET` | `/offers/stock-impact/{product_id}` | Public | Path: `product_id*`; Query: `discount_pct=10.0` (`1..50`), `horizon_days=30` (`7..90`), `confirmed_replenishment=0` | `200` `StockImpactResponse` |
| `GET` | `/offers/elasticity/{product_id}` | Public | Path: `product_id*` (int) | `200` Price elasticity resolution JSON |
| `GET` | `/reports/pdf` | Public | — | `200` Binary PDF download (`application/pdf`) |
| `GET` | `/reports/excel` | Public | — | `200` Binary Excel `.xlsx` download |

---

## 15. ETL & Data Warehouse Operations (`12` operations)

Every route under `/etl/*` requires **`ADMIN`** privileges (`require_admin` at router level).

| Method | Path | Auth | Parameters / Request Body | Success Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/etl/batches/upload` | `ADMIN` | `multipart/form-data`: `file*` (`.csv` upload), `source_system='CSV_INGEST'`, `chunk_size=1000`, `sync_inventory=false` | `201` `ETLBatchResponse` |
| `GET` | `/etl/batches` | `ADMIN` | Query: `status`, `source_system`, `limit=50`, `offset=0` | `200` `ETLBatchListResponse` |
| `GET` | `/etl/batches/{batch_id}` | `ADMIN` | Path: `batch_id*` (str) | `200` `ETLBatchResponse` |
| `GET` | `/etl/batches/{batch_id}/records` | `ADMIN` | Path: `batch_id*`; Query: `status`, `limit=100`, `offset=0` | `200` `ETLStagingListResponse` |
| `GET` | `/etl/batches/{batch_id}/reconciliation` | `ADMIN` | Path: `batch_id*` (str) | `200` Monetary & row-count reconciliation audit |
| `POST` | `/etl/batches/{batch_id}/reprocess` | `ADMIN` | Path: `batch_id*` (str) | `200` Reprocess result JSON |
| `GET` | `/etl/quarantine` | `ADMIN` | Query: `batch_id`, `resolution_status`, `error_category`, `limit=50`, `offset=0` | `200` `ETLQuarantineListResponse` |
| `GET` | `/etl/quarantine/{record_id}` | `ADMIN` | Path: `record_id*` (int) | `200` `ETLQuarantineRecordResponse` |
| `POST` | `/etl/quarantine/{record_id}/reprocess` | `ADMIN` | Path: `record_id*` (int); Body: `QuarantineReprocessRequest` (`corrected_data`) | `200` Reprocess status JSON |
| `POST` | `/etl/marts/daily-sales/refresh` | `ADMIN` | Body: `DailySalesMartRefreshRequest` (`start_date`, `end_date`, `full_rebuild=false`) | `200` Mart upsert summary JSON |
| `GET` | `/etl/marts/daily-sales` | `ADMIN` | Query: `start_date`, `end_date`, `vendor_id`, `product_id`, `category`, `limit=100`, `offset=0` | `200` `DailySalesMartQueryResponse` |
| `GET` | `/etl/quality-report` | `ADMIN` | — | `200` Catalog & warehouse quality audit JSON |

#### Example: `POST /etl/batches/upload` (`multipart/form-data`, requires `python-multipart`)
```bash
curl -X POST "http://127.0.0.1:8000/etl/batches/upload" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -F "file=@transactions_dec.csv" \
  -F "source_system=POS_STORE_1" \
  -F "chunk_size=1000" \
  -F "sync_inventory=true"
```
```json
// Response (201 Created — ETLBatchResponse)
{
  "batch_id": "batch-20261202-pos-01",
  "source_system": "POS_STORE_1",
  "original_filename": "transactions_dec.csv",
  "file_size_bytes": 18420,
  "status": "COMPLETED",
  "total_records": 250,
  "staged_records": 250,
  "committed_records": 248,
  "duplicate_records": 2,
  "quarantined_records": 0,
  "failed_records": 0,
  "total_gross_value": 41250.0
}
```
