"""
app/core/config.py — Centralized security & JWT configuration for ShopSense.

Stage 7 + Phase A: Authentication, JWT Security & Environment Secret Validation.
Unifies SECRET_KEY and JWT_SECRET_KEY across backend settings, Docker Compose, CI,
and runtime auth modules while forbidding insecure fallback secrets in production.
"""

import logging
import os
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("shopsense.config")

DEV_FALLBACK_JWT_SECRET: str = (
    "shopsense-insecure-default-key-change-in-production-stage7-jwt-secret-token"
)
MIN_PRODUCTION_SECRET_LENGTH: int = 32

INSECURE_SECRET_DEFAULTS: frozenset[str] = frozenset(
    {
        DEV_FALLBACK_JWT_SECRET,
        "shopsense-dev-insecure-key-change-in-production",
        "replace-with-a-secure-32-byte-hex-secret-in-production",
        "replace-with-a-secure-random-key-at-least-32-characters-long",
        "change-me-generate-a-random-32-plus-character-secret-key",
        "changeme",
        "secret",
        "default",
        "insecure",
    }
)

_DEV_FALLBACK_WARNED = False


def is_production_environment(environment: Optional[str] = None) -> bool:
    """Return True when runtime environment is production/prod."""
    env = (
        environment
        if environment is not None
        else os.getenv("ENVIRONMENT") or os.getenv("ENV") or "development"
    )
    return str(env).strip().lower() in {"production", "prod"}


def is_insecure_secret(secret: Optional[str]) -> bool:
    """Return True if secret is empty, a known placeholder/default, or shorter than minimum production entropy."""
    if not secret or not secret.strip():
        return True
    cleaned = secret.strip()
    if cleaned in INSECURE_SECRET_DEFAULTS or cleaned.lower() in INSECURE_SECRET_DEFAULTS:
        return True
    return len(cleaned) < MIN_PRODUCTION_SECRET_LENGTH


def validate_secret_value(secret: Optional[str], environment: Optional[str] = None) -> str:
    """
    Validate a resolved signing secret against the target environment.
    Raises ValueError in production if missing, placeholder, or shorter than 32 chars.
    """
    is_prod = is_production_environment(environment)
    cleaned = (secret or "").strip()

    if not cleaned:
        if is_prod:
            raise ValueError(
                "Configuration Error: 'JWT_SECRET_KEY' or 'SECRET_KEY' is required in production. "
                "Silent fallback to an insecure default secret is strictly forbidden."
            )
        return DEV_FALLBACK_JWT_SECRET

    if is_prod and is_insecure_secret(cleaned):
        raise ValueError(
            "Configuration Error: Insecure, placeholder, or short (< 32 chars) "
            "'JWT_SECRET_KEY'/'SECRET_KEY' is forbidden in production."
        )

    return cleaned


def resolve_jwt_secret(
    jwt_secret_override: Optional[str] = None,
    secret_override: Optional[str] = None,
    environment: Optional[str] = None,
    validate: bool = True,
) -> str:
    """
    Resolve canonical JWT/application secret from JWT_SECRET_KEY and SECRET_KEY.

    Precedence & consistency rules:
      1. Explicit non-empty overrides or env vars (JWT_SECRET_KEY vs SECRET_KEY).
      2. If both are provided cleanly and differ, prefer a non-placeholder key (or JWT_SECRET_KEY) and warn.
      3. In non-production, fall back with a single warning to DEV_FALLBACK_JWT_SECRET if neither is set.
      4. When validate=True in production, reject missing, default placeholder, or short (< 32 chars) secrets cleanly.
    """
    global _DEV_FALLBACK_WARNED

    jwt_raw = (
        jwt_secret_override
        if jwt_secret_override is not None
        else os.getenv("JWT_SECRET_KEY", "")
    ).strip()
    app_raw = (
        secret_override
        if secret_override is not None
        else os.getenv("SECRET_KEY", "")
    ).strip()

    is_prod = is_production_environment(environment)
    chosen: Optional[str] = None
    if jwt_raw and app_raw:
        if jwt_raw != app_raw:
            if validate and is_prod:
                raise ValueError(
                    "Configuration Error: Both 'JWT_SECRET_KEY' and 'SECRET_KEY' are configured "
                    "in production with different values. Align both or configure only one."
                )
            if is_insecure_secret(jwt_raw) and not is_insecure_secret(app_raw):
                logger.warning(
                    "JWT_SECRET_KEY is weak/default while SECRET_KEY is strong; using SECRET_KEY."
                )
                chosen = app_raw
            else:
                logger.warning(
                    "Both JWT_SECRET_KEY and SECRET_KEY are set with different values; using JWT_SECRET_KEY."
                )
                chosen = jwt_raw
        else:
            chosen = jwt_raw
    elif jwt_raw:
        chosen = jwt_raw
    elif app_raw:
        chosen = app_raw

    if chosen is None:
        if is_production_environment(environment):
            if validate:
                raise ValueError(
                    "Configuration Error: 'JWT_SECRET_KEY' or 'SECRET_KEY' is required in production. "
                    "Silent fallback to an insecure default secret is strictly forbidden."
                )
            return ""
        if not _DEV_FALLBACK_WARNED:
            logger.warning(
                "Neither JWT_SECRET_KEY nor SECRET_KEY is configured; using development-only fallback secret."
            )
            _DEV_FALLBACK_WARNED = True
        return DEV_FALLBACK_JWT_SECRET

    if not validate:
        return chosen

    return validate_secret_value(chosen, environment=environment)


def get_jwt_secret_key() -> str:
    """Dynamically resolve the active JWT signing secret respecting environment rules."""
    return resolve_jwt_secret()


# Module-level canonical exports (non-crashing in dev/CI; validates in prod when evaluated)
try:
    JWT_SECRET_KEY: str = resolve_jwt_secret()
except ValueError:
    JWT_SECRET_KEY = ""
SECRET_KEY: str = JWT_SECRET_KEY
JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

# Security & Password Configuration
BCRYPT_ROUNDS: int = int(os.getenv("BCRYPT_ROUNDS", "12"))
