"""
docker_entrypoint.py — ShopSense container initialization and lifecycle manager.

Stage 8 + Phase C (Step 16): Container Deployment, Production Secret Validation & Volume Init.

Responsibilities:
1. Initialize centralized logging cleanly (stdout + rotating log file under LOG_DIR).
2. Fail-closed validation of production configuration & secrets before startup.
3. Wait for database connectivity with retry backoff.
4. Ensure database schema exists idempotently (never drops or modifies existing data).
5. Run Stage 7 & Vendor Onboarding schema migration checks.
6. If fresh database (0 vendors): seed baseline demonstration catalog.
7. Initialize daily sales mart aggregates if empty.
8. Bootstrap administrative account idempotently (rejecting default credentials in production).
9. Initialize forecasting artifact at FORECAST_MODEL_PATH if missing (preserving existing artifacts).
10. Execute target application process cleanly as PID 1 via os.execvp.
"""

import logging
import os
import sys
import time
from sqlalchemy import text

from app.core.config import get_jwt_secret_key, is_production_environment
from app.core.logging_config import setup_logging
from backend.config import get_settings

logger = logging.getLogger("docker_entrypoint")

_INSECURE_ADMIN_PASSWORDS: frozenset[str] = frozenset(
    {
        "adminsecure123!",
        "admin123",
        "password",
        "changeme",
        "admin",
        "12345678",
    }
)
_MIN_PROD_ADMIN_PASSWORD_LENGTH = 12


def validate_runtime_configuration():
    """
    Validate runtime settings and production secrets fail-closed before connecting or seeding.
    Raises ValueError in production when DATABASE_URL (or POSTGRES_HOST + POSTGRES_PASSWORD),
    SECRET_KEY/JWT_SECRET_KEY, ADMIN_PASSWORD, or DB pool bounds are invalid or insecure.
    """
    settings = get_settings(reload=True)
    get_jwt_secret_key()

    from app.database import resolve_db_pool_config

    resolve_db_pool_config()

    if is_production_environment(settings.environment):
        admin_pwd = (os.getenv("ADMIN_PASSWORD") or "").strip()
        if not admin_pwd:
            raise ValueError(
                "Configuration Error: 'ADMIN_PASSWORD' is required in production. "
                "Silent fallback to default credentials is forbidden."
            )
        if (
            admin_pwd.lower() in _INSECURE_ADMIN_PASSWORDS
            or len(admin_pwd) < _MIN_PROD_ADMIN_PASSWORD_LENGTH
        ):
            raise ValueError(
                "Configuration Error: Insecure or short (< 12 chars) 'ADMIN_PASSWORD' is forbidden in production."
            )

    return settings


def _resolve_admin_bootstrap_credentials() -> tuple[str, str]:
    admin_email = (os.getenv("ADMIN_EMAIL") or "admin@shopsense.internal").strip().lower()
    admin_password = (os.getenv("ADMIN_PASSWORD") or "").strip()

    if is_production_environment():
        if (
            not admin_password
            or admin_password.lower() in _INSECURE_ADMIN_PASSWORDS
            or len(admin_password) < _MIN_PROD_ADMIN_PASSWORD_LENGTH
        ):
            raise ValueError(
                "Configuration Error: Strong non-default 'ADMIN_PASSWORD' (>= 12 chars) is required in production."
            )
        return admin_email, admin_password

    if not admin_password:
        logger.warning(
            "ADMIN_PASSWORD not set in non-production environment; using development bootstrap credential."
        )
        admin_password = "AdminSecure123!"
    return admin_email, admin_password


def wait_for_database(max_retries: int = 30, delay_seconds: int = 2) -> bool:
    """Poll database until connection succeeds or retries exhausted."""
    from app.database import engine

    logger.info("Verifying database connectivity...")
    for attempt in range(1, max_retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1;"))
            logger.info("Database connection established successfully.")
            return True
        except Exception as e:
            logger.warning(
                "Database unavailable (attempt %d/%d): %s. Retrying in %ds...",
                attempt,
                max_retries,
                e,
                delay_seconds,
            )
            time.sleep(delay_seconds)

    logger.error("Failed to connect to database after %d attempts. Exiting.", max_retries)
    sys.exit(1)


def initialize_forecast_artifact(db, settings=None) -> str:
    """
    Ensure the configured FORECAST_MODEL_PATH exists in persistent storage without
    overwriting an existing operational model artifact on restart.
    """
    cfg = settings or get_settings(reload=True)
    target_rel = cfg.forecast_model_path or "models/inventory_model.pkl"
    root_dir = os.path.dirname(os.path.abspath(__file__))
    target_abs = target_rel if os.path.isabs(target_rel) else os.path.abspath(os.path.join(root_dir, target_rel))

    if os.path.exists(target_abs):
        logger.info("Preserving existing forecasting model artifact at '%s'.", target_rel)
        return target_abs

    os.makedirs(os.path.dirname(target_abs), exist_ok=True)
    logger.info("Forecasting model artifact missing at '%s'; bootstrapping initial artifact...", target_rel)
    try:
        from track_inventory import train_and_track_inventory_model

        res = train_and_track_inventory_model(
            db=db,
            register=True,
            local_save_path=target_abs,
            block_critical_overwrite=True,
        )
        logger.info(
            "Bootstrapped tracked forecasting artifact at '%s' (MLflow run=%s, version=%s).",
            target_rel,
            res.get("run_id"),
            res.get("model_version"),
        )
    except Exception as exc:
        logger.warning(
            "MLflow-tracked model bootstrap fell back to local trainer (%s): %s",
            type(exc).__name__,
            exc,
        )
        from app.services.inventory_service import train_and_save_monthly_inventory_model

        train_and_save_monthly_inventory_model(db=db, model_path=target_abs)
        logger.info("Bootstrapped local forecasting artifact at '%s'.", target_rel)

    return target_abs


def initialize_database(settings=None):
    """Ensure all schema tables, migrations, baseline data, and model artifacts exist safely."""
    from app.database import Base, SessionLocal, engine
    import app.models  # Registers all ORM models
    from app.models.etl import DailySalesMart
    from app.models.vendor import Vendor
    from bootstrap_admin import bootstrap_admin_user
    from migrate_stage7 import run_migration as run_stage7_migration
    from migrate_vendor_onboarding import run_migration as run_vendor_onboarding_migration

    logger.info("Verifying database tables (create_all)...")
    Base.metadata.create_all(bind=engine)
    logger.info("Base tables verified.")

    logger.info("Executing Stage 7 & vendor onboarding migration checks...")
    try:
        run_stage7_migration()
        run_vendor_onboarding_migration()
        logger.info("Stage 7 and vendor onboarding migrations verified.")
    except Exception as e:
        logger.warning("Migration check returned: %s", e)

    db = SessionLocal()
    try:
        vendor_count = db.query(Vendor).count()
        if vendor_count == 0:
            logger.info("Fresh database detected (0 vendors). Seeding baseline demonstration dataset...")
            import seed_data

            seed_data.seed_vendors(db)
            seed_data.seed_products(db)
            seed_data.seed_inventory(db)
            seed_data.seed_customers(db)
            seed_data.seed_transactions(db)
            seed_data.seed_stock_movements(db)
            seed_data.seed_customer_interactions(db)
            logger.info("Baseline catalog seeded successfully.")
        else:
            logger.info(
                "Existing database detected (%d vendors). Preserving all historical business records.",
                vendor_count,
            )

        try:
            mart_count = db.query(DailySalesMart).count()
            if mart_count == 0:
                logger.info("Daily sales mart is empty. Building analytical aggregates...")
                from app.services.etl import refresh_daily_sales_mart

                refresh_daily_sales_mart(db=db, full_rebuild=True)
                logger.info("Daily sales mart initialized.")
            else:
                logger.info("Daily sales mart contains %d records.", mart_count)
        except Exception as e:
            logger.warning("Daily sales mart check returned: %s", e)

        admin_email, admin_password = _resolve_admin_bootstrap_credentials()
        logger.info("Verifying administrative account for '%s'...", admin_email)
        try:
            bootstrap_admin_user(email=admin_email, password=admin_password, force=False, db=db)
        except Exception as e:
            logger.warning("Admin bootstrap notice: %s", e)

        initialize_forecast_artifact(db=db, settings=settings)

    finally:
        db.close()


def main():
    setup_logging()
    try:
        settings = validate_runtime_configuration()
    except Exception as exc:
        logger.error("Startup aborted due to invalid configuration: %s", exc)
        sys.exit(1)

    wait_for_database()
    initialize_database(settings=settings)

    if len(sys.argv) > 1:
        cmd = sys.argv[1:]
        logger.info("Executing application command: %s", " ".join(cmd))
        os.execvp(cmd[0], cmd)
    else:
        logger.info("No command specified. Launching default FastAPI Uvicorn server...")
        import uvicorn

        uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))


if __name__ == "__main__":
    main()
