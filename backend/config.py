"""
backend/config.py — Centralized Production Configuration for ShopSense.

Milestone 4, Step 1: Production Configuration.

Attributes:
- PROJECT_NAME: 'ShopSense'
- VERSION: '1.0.0'
- DATABASE_URL: Loaded from DATABASE_URL environment variable
- FORECAST_MODEL_PATH: 'models/forecast.pkl'
- RECOMMENDATION_MODEL_PATH / RECOMMENDER_MODEL_PATH: 'models/recommender.pkl'
- MAX_RECORDS: 100000
"""

import os
import logging
from typing import Any, Dict, Optional
from dotenv import load_dotenv
from sqlalchemy.engine import URL

from app.core.config import (
    DEV_FALLBACK_JWT_SECRET,
    resolve_jwt_secret,
    validate_secret_value,
)

# Ensure .env is loaded if present
load_dotenv()

logger = logging.getLogger("backend.config")


def build_postgresql_url(
    username: str,
    password: str,
    host: str = "localhost",
    port: int | str = 5432,
    database: str = "shopsense",
) -> str:
    """
    Build a percent-encoded PostgreSQL SQLAlchemy URL cleanly from components.
    Safely escapes reserved URI characters (such as '@', ':', '/', '#', '?', '%')
    in credentials or database names without manual string interpolation.
    """
    clean_host = (host or "").strip()
    if not clean_host:
        raise ValueError("Configuration Error: PostgreSQL 'host' cannot be empty.")

    try:
        port_num = int(port)
    except (TypeError, ValueError):
        raise ValueError(
            f"Configuration Error: Invalid POSTGRES_PORT '{port}'. Must be an integer between 1 and 65535."
        )
    if port_num < 1 or port_num > 65535:
        raise ValueError(
            f"Configuration Error: Invalid POSTGRES_PORT '{port_num}'. Must be between 1 and 65535."
        )

    url_obj = URL.create(
        drivername="postgresql",
        username=(username or "postgres").strip() or "postgres",
        password=password if password is not None else "",
        host=clean_host,
        port=port_num,
        database=(database or "shopsense").strip() or "shopsense",
    )
    return url_obj.render_as_string(hide_password=False)


class Settings:
    """
    Centralized configuration manager for the ShopSense platform.
    Supports environment variable loading, strict production validation, and multi-environment awareness.
    """

    def __init__(
        self,
        project_name: Optional[str] = None,
        version: Optional[str] = None,
        database_url: Optional[str] = None,
        forecast_model_path: Optional[str] = None,
        recommendation_model_path: Optional[str] = None,
        max_records: Optional[int] = None,
        environment: Optional[str] = None,
        secret_key: Optional[str] = None,
        jwt_secret_key: Optional[str] = None,
        api_base_url: Optional[str] = None,
        mlflow_tracking_uri: Optional[str] = None,
        forecast_mae_warning_threshold: Optional[float] = None,
        forecast_mae_critical_threshold: Optional[float] = None,
        forecast_wape_warning_threshold: Optional[float] = None,
        forecast_wape_critical_threshold: Optional[float] = None,
        validate: bool = True,
    ):
        # 1. Environment & Mode
        self.environment = (
            environment
            or os.getenv("ENVIRONMENT")
            or os.getenv("ENV")
            or "development"
        ).strip().lower()

        # 2. Core Project Metadata
        self.project_name = (
            project_name
            if project_name is not None
            else os.getenv("PROJECT_NAME") or "ShopSense"
        ).strip()

        self.version = (
            version
            if version is not None
            else os.getenv("VERSION") or os.getenv("APP_VERSION") or "1.0.0"
        ).strip()

        # 3. Model Paths
        self.forecast_model_path = (
            forecast_model_path
            if forecast_model_path is not None
            else os.getenv("FORECAST_MODEL_PATH") or "models/forecast.pkl"
        ).strip()

        self.recommendation_model_path = (
            recommendation_model_path
            if recommendation_model_path is not None
            else os.getenv("RECOMMENDATION_MODEL_PATH") or os.getenv("RECOMMENDER_MODEL_PATH") or "models/recommender.pkl"
        ).strip()
        self.recommender_model_path = self.recommendation_model_path

        # 4. Record Limits
        raw_max_records = (
            max_records
            if max_records is not None
            else os.getenv("MAX_RECORDS") or os.getenv("MAXIMUM_RECORDS") or 100000
        )
        try:
            self.max_records = int(raw_max_records)
        except (ValueError, TypeError):
            raise ValueError(
                f"Configuration Error: Invalid MAX_RECORDS '{raw_max_records}'. Must be a valid integer."
            )

        # 5. Database URL Resolution (explicit URL or discrete POSTGRES_HOST component assembly)
        raw_db_url = database_url if database_url is not None else os.getenv("DATABASE_URL")
        if raw_db_url:
            raw_db_url = raw_db_url.strip()
            # Normalize postgres:// to postgresql:// for modern SQLAlchemy compatibility
            if raw_db_url.startswith("postgres://"):
                raw_db_url = raw_db_url.replace("postgres://", "postgresql://", 1)
        elif database_url is None:
            pg_host = (os.getenv("POSTGRES_HOST") or os.getenv("DB_HOST") or "").strip()
            if pg_host:
                pg_password = os.getenv("POSTGRES_PASSWORD")
                if pg_password is None or not str(pg_password).strip():
                    if self.environment in ("production", "prod"):
                        raise ValueError(
                            "Configuration Error: 'DATABASE_URL' or non-empty 'POSTGRES_PASSWORD' "
                            "is required in production when 'POSTGRES_HOST' is configured."
                        )
                    pg_password = ""
                pg_user = (os.getenv("POSTGRES_USER") or "postgres").strip()
                pg_port = os.getenv("POSTGRES_PORT") or os.getenv("DB_PORT") or 5432
                pg_db = (os.getenv("POSTGRES_DB") or "shopsense").strip()
                raw_db_url = build_postgresql_url(
                    username=pg_user,
                    password=pg_password,
                    host=pg_host,
                    port=pg_port,
                    database=pg_db,
                )
        self.database_url = raw_db_url

        # 6. Ancillary System Settings (unified SECRET_KEY / JWT_SECRET_KEY resolution)
        self._explicit_secret_key = (
            secret_key if secret_key is not None else os.getenv("SECRET_KEY", "")
        ).strip()
        self._explicit_jwt_secret_key = (
            jwt_secret_key if jwt_secret_key is not None else os.getenv("JWT_SECRET_KEY", "")
        ).strip()
        resolved_secret = resolve_jwt_secret(
            jwt_secret_override=jwt_secret_key,
            secret_override=secret_key,
            environment=self.environment,
            validate=False,
        )
        self.secret_key = resolved_secret
        self.jwt_secret_key = resolved_secret
        self.api_base_url = (
            api_base_url
            or os.getenv("API_BASE_URL")
            or "http://127.0.0.1:8000"
        ).rstrip("/")
        self.mlflow_tracking_uri = (
            mlflow_tracking_uri
            or os.getenv("MLFLOW_TRACKING_URI")
            or "sqlite:///./mlflow.db"
        )

        # 6b. Model Quality Monitoring Thresholds (Step 14 — unit-demand scale defaults)
        self.forecast_mae_warning_threshold = self._parse_float_setting(
            forecast_mae_warning_threshold,
            "FORECAST_MAE_WARNING_THRESHOLD",
            default=25.0,
        )
        self.forecast_mae_critical_threshold = self._parse_float_setting(
            forecast_mae_critical_threshold,
            "FORECAST_MAE_CRITICAL_THRESHOLD",
            default=50.0,
        )
        self.forecast_wape_warning_threshold = self._parse_float_setting(
            forecast_wape_warning_threshold,
            "FORECAST_WAPE_WARNING_THRESHOLD",
            default=0.25,
        )
        self.forecast_wape_critical_threshold = self._parse_float_setting(
            forecast_wape_critical_threshold,
            "FORECAST_WAPE_CRITICAL_THRESHOLD",
            default=0.40,
        )

        # 7. Uppercase property aliases matching specification
        self.PROJECT_NAME = self.project_name
        self.VERSION = self.version
        self.DATABASE_URL = self.database_url
        self.FORECAST_MODEL_PATH = self.forecast_model_path
        self.RECOMMENDATION_MODEL_PATH = self.recommendation_model_path
        self.RECOMMENDER_MODEL_PATH = self.recommender_model_path
        self.MAX_RECORDS = self.max_records
        self.ENVIRONMENT = self.environment
        self.SECRET_KEY = self.secret_key
        self.JWT_SECRET_KEY = self.jwt_secret_key
        self.FORECAST_MAE_WARNING_THRESHOLD = self.forecast_mae_warning_threshold
        self.FORECAST_MAE_CRITICAL_THRESHOLD = self.forecast_mae_critical_threshold
        self.FORECAST_WAPE_WARNING_THRESHOLD = self.forecast_wape_warning_threshold
        self.FORECAST_WAPE_CRITICAL_THRESHOLD = self.forecast_wape_critical_threshold

        if validate:
            self.validate()

    @staticmethod
    def _parse_float_setting(explicit: Optional[float], env_key: str, default: float) -> float:
        raw = explicit if explicit is not None else os.getenv(env_key, default)
        try:
            return float(raw)
        except (ValueError, TypeError):
            raise ValueError(
                f"Configuration Error: Invalid {env_key} '{raw}'. Must be a valid number."
            )

    def is_production(self) -> bool:
        """Return True if running in a production environment."""
        return self.environment in ("production", "prod")

    def validate(self) -> None:
        """
        Validate all configuration invariants.
        Raises ValueError with clear, actionable diagnostics on invalid settings.
        """
        # Validate Project Name
        if not self.project_name:
            raise ValueError("Configuration Error: 'PROJECT_NAME' cannot be empty.")

        # Validate Version
        if not self.version:
            raise ValueError("Configuration Error: 'VERSION' cannot be empty.")

        # Validate Record Limits
        if self.max_records <= 0:
            raise ValueError(
                f"Configuration Error: 'MAX_RECORDS' must be a positive integer (> 0), got {self.max_records}."
            )

        # Validate Model Paths
        if not self.forecast_model_path:
            raise ValueError("Configuration Error: 'FORECAST_MODEL_PATH' cannot be empty.")
        if not self.recommendation_model_path:
            raise ValueError("Configuration Error: 'RECOMMENDATION_MODEL_PATH' cannot be empty.")

        # Validate Database URL
        if self.is_production():
            if not self.database_url:
                raise ValueError(
                    "Configuration Error: 'DATABASE_URL' environment variable is required in production. "
                    "Silent fallback to SQLite is strictly forbidden in production."
                )
            if self.database_url.startswith("sqlite"):
                raise ValueError(
                    "Configuration Error: SQLite database URL is not permitted in production. "
                    "A production PostgreSQL database URL must be configured via 'DATABASE_URL'."
                )
        else:
            if not self.database_url:
                # In non-production, fallback to SQLite with an explicit warning
                fallback = os.getenv("TEST_DATABASE_URL", "sqlite:///./test_shopsense.db")
                logger.warning(
                    "DATABASE_URL not configured in environment. Using non-production fallback: %s. "
                    "Notice: Silent fallback is disabled in production.",
                    fallback,
                )
                self.database_url = fallback
                self.DATABASE_URL = fallback

        # Validate Secret Key strictly in production (after DATABASE_URL invariants)
        if (
            self.is_production()
            and self._explicit_secret_key
            and self._explicit_jwt_secret_key
            and self._explicit_secret_key != self._explicit_jwt_secret_key
        ):
            raise ValueError(
                "Configuration Error: Both 'JWT_SECRET_KEY' and 'SECRET_KEY' are configured "
                "in production with different values. Align both or configure only one."
            )
        validated_secret = validate_secret_value(self.secret_key, environment=self.environment)
        if not self.secret_key and not self.is_production():
            validated_secret = DEV_FALLBACK_JWT_SECRET
        self.secret_key = validated_secret
        self.jwt_secret_key = validated_secret
        self.SECRET_KEY = validated_secret
        self.JWT_SECRET_KEY = validated_secret

        # Validate Model Monitoring Thresholds (0 < warning <= critical)
        for label, warn_val, crit_val in (
            ("FORECAST_MAE", self.forecast_mae_warning_threshold, self.forecast_mae_critical_threshold),
            ("FORECAST_WAPE", self.forecast_wape_warning_threshold, self.forecast_wape_critical_threshold),
        ):
            if warn_val <= 0 or crit_val <= 0:
                raise ValueError(
                    f"Configuration Error: '{label}_WARNING_THRESHOLD' and '{label}_CRITICAL_THRESHOLD' must be > 0."
                )
            if warn_val > crit_val:
                raise ValueError(
                    f"Configuration Error: '{label}_WARNING_THRESHOLD' ({warn_val}) cannot exceed "
                    f"'{label}_CRITICAL_THRESHOLD' ({crit_val})."
                )

    def __getitem__(self, key: str) -> Any:
        """Support dictionary-style access (e.g., settings['DATABASE_URL'])."""
        k = key.lower()
        if hasattr(self, k):
            return getattr(self, k)
        if hasattr(self, key):
            return getattr(self, key)
        raise KeyError(f"Unknown configuration key: {key}")

    def to_dict(self) -> Dict[str, Any]:
        """Return configuration as a dictionary, masking sensitive credentials."""
        masked_db = self.database_url
        if masked_db and "@" in masked_db:
            prefix, host_part = masked_db.rsplit("@", 1)
            if "://" in prefix:
                scheme, userinfo = prefix.split("://", 1)
                if ":" in userinfo:
                    user_part = userinfo.split(":", 1)[0]
                    masked_db = f"{scheme}://{user_part}:******@{host_part}"
            elif ":" in prefix:
                scheme_user = prefix.split(":", 1)[0]
                masked_db = f"{scheme_user}:******@{host_part}"

        return {
            "PROJECT_NAME": self.project_name,
            "VERSION": self.version,
            "DATABASE_URL": masked_db,
            "FORECAST_MODEL_PATH": self.forecast_model_path,
            "RECOMMENDATION_MODEL_PATH": self.recommendation_model_path,
            "MAX_RECORDS": self.max_records,
            "ENVIRONMENT": self.environment,
            "IS_PRODUCTION": self.is_production(),
            "FORECAST_MAE_WARNING_THRESHOLD": self.forecast_mae_warning_threshold,
            "FORECAST_MAE_CRITICAL_THRESHOLD": self.forecast_mae_critical_threshold,
            "FORECAST_WAPE_WARNING_THRESHOLD": self.forecast_wape_warning_threshold,
            "FORECAST_WAPE_CRITICAL_THRESHOLD": self.forecast_wape_critical_threshold,
        }


# ── Global Singleton & Factory Functions ────────────────────────────────────

_settings_instance: Optional[Settings] = None


def get_settings(reload: bool = False, **kwargs) -> Settings:
    """Return singleton Settings instance, reloading if requested."""
    global _settings_instance
    if _settings_instance is None or reload or kwargs:
        _settings_instance = Settings(**kwargs)
    return _settings_instance


def load_config(reload: bool = False, **kwargs) -> Settings:
    """Alias for get_settings()."""
    return get_settings(reload=reload, **kwargs)


# ── Module-Level Canonical Constants ─────────────────────────────────────────
# Direct imports: from backend.config import PROJECT_NAME, VERSION, ...

PROJECT_NAME = "ShopSense"
VERSION = "1.0.0"
FORECAST_MODEL_PATH = "models/forecast.pkl"
RECOMMENDER_MODEL_PATH = "models/recommender.pkl"
RECOMMENDATION_MODEL_PATH = "models/recommender.pkl"
MAX_RECORDS = 100000

# Resolve active DATABASE_URL from environment or settings
try:
    settings = get_settings()
    DATABASE_URL = settings.database_url
except Exception:
    # Safe fallback if loaded in isolated testing harness with missing required env
    DATABASE_URL = os.getenv("DATABASE_URL")
    settings = None
