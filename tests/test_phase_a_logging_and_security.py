"""
tests/test_phase_a_logging_and_security.py — Verification Suite for Phase A (Logging & Security).

Covers:
  1. Centralized logging directory/file creation, LOG_LEVEL & LOG_DIR configurability.
  2. RotatingFileHandler rollover bounds (max_bytes & backup_count).
  3. Sensitive value redaction (Bearer tokens, JWTs, passwords, DB URLs, secret keys).
  4. FastAPI HTTP request logging middleware (request ID, method, path, status, latency) with zero secret leaks.
  5. Unified SECRET_KEY / JWT_SECRET_KEY resolution and fail-closed production secret validation.
  6. ADMIN-only RBAC authorization on GET /analytics/pipeline/audit and POST /analytics/pipeline/run.
"""

import io
import logging
from unittest.mock import patch

import jwt
import pytest
import uvicorn.logging
from fastapi.testclient import TestClient

from app.core.config import (
    DEV_FALLBACK_JWT_SECRET,
    get_jwt_secret_key,
    resolve_jwt_secret,
)
from app.core.logging_config import (
    SecretRedactionFilter,
    get_request_id,
    redact_sensitive_text,
    setup_logging,
    shutdown_logging,
)
from app.core.security import create_access_token, decode_token, hash_password
from app.main import app
from app.models.user import User, UserRole
from backend.config import Settings


@pytest.fixture
def isolated_logging(tmp_path):
    """Ensure rotating file handlers created in tests are cleanly flushed and closed on teardown."""
    yield tmp_path
    shutdown_logging()


def _create_user_and_headers(
    db_session,
    email: str,
    role: str,
    vendor_id: int | None = None,
    customer_id: int | None = None,
) -> dict[str, str]:
    user = User(
        email=email,
        hashed_password=hash_password("StrongTestPass123!"),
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


# ── 1. Logging Creation, Config & Rotation ───────────────────────────────────

def test_01_setup_logging_creates_dir_and_writes_structured_file(isolated_logging):
    log_dir = isolated_logging / "logs"
    log_path = setup_logging(log_level="INFO", log_dir=log_dir, force=True)

    assert log_path is not None
    assert log_dir.is_dir()
    assert log_path.name == "shopsense.log"

    test_logger = logging.getLogger("shopsense.phase_a_test")
    test_logger.info("Centralized logging check active")
    shutdown_logging()

    content = log_path.read_text(encoding="utf-8")
    assert "[INFO]" in content
    assert "[req=-]" in content
    assert "shopsense.phase_a_test" in content
    assert "Centralized logging check active" in content


def test_02_rotating_file_handler_rolls_over_and_bounds_backups(isolated_logging):
    log_dir = isolated_logging / "rot_logs"
    log_path = setup_logging(
        log_level="INFO",
        log_dir=log_dir,
        max_bytes=220,
        backup_count=2,
        force=True,
    )
    assert log_path is not None

    rot_logger = logging.getLogger("shopsense.rotation_test")
    for idx in range(25):
        rot_logger.info("Rotation event line number=%02d payload=alpha-beta-gamma-delta", idx)

    shutdown_logging()

    assert (log_dir / "shopsense.log").exists()
    assert (log_dir / "shopsense.log.1").exists()
    assert (log_dir / "shopsense.log.2").exists()
    assert not (log_dir / "shopsense.log.3").exists()


def test_03_log_level_and_log_dir_env_configuration(isolated_logging, monkeypatch):
    env_dir = isolated_logging / "env_logs"
    monkeypatch.setenv("LOG_DIR", str(env_dir))
    monkeypatch.setenv("LOG_LEVEL", "WARNING")

    log_path = setup_logging(force=True)
    lvl_logger = logging.getLogger("shopsense.level_test")
    lvl_logger.info("Suppressed info message")
    lvl_logger.warning("Visible warning message")
    shutdown_logging()

    content = log_path.read_text(encoding="utf-8")
    assert "Suppressed info message" not in content
    assert "Visible warning message" in content


# ── 2. Secret Redaction & HTTP Middleware Logging ────────────────────────────

def test_04_secret_redaction_scrubs_tokens_passwords_and_db_urls(isolated_logging, caplog):
    log_dir = isolated_logging / "redact_logs"
    log_path = setup_logging(log_level="INFO", log_dir=log_dir, force=True)

    sample_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMiJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    raw = (
        f"Authorization: Bearer {sample_jwt} "
        f'password="SuperPassword987!" '
        f"refresh_token=raw-refresh-999 "
        f"SECRET_KEY=my-very-secret-key-value-12345 "
        f"postgresql://dbadmin:DbPassSecret55@localhost:5432/shopsense "
        f"token_version=3"
    )
    scrubbed = redact_sensitive_text(raw)
    assert sample_jwt not in scrubbed
    assert "SuperPassword987!" not in scrubbed
    assert "raw-refresh-999" not in scrubbed
    assert "my-very-secret-key-value-12345" not in scrubbed
    assert "DbPassSecret55" not in scrubbed
    assert "[REDACTED]" in scrubbed
    assert "token_version=3" in scrubbed
    # Redaction must be strictly idempotent across multi-stage filters/formatters
    assert redact_sensitive_text(scrubbed) == scrubbed

    sec_logger = logging.getLogger("shopsense.redact_test")
    with caplog.at_level(logging.INFO):
        sec_logger.info("Login attempt password=%s bearer=%s", "PlainPassABC!", f"Bearer {sample_jwt}")
        try:
            raise RuntimeError("Upstream failed with refresh_token=LeakTok777")
        except RuntimeError:
            sec_logger.exception("Unhandled error during auth call")

    shutdown_logging()
    file_text = log_path.read_text(encoding="utf-8")

    # Log messages in both caplog and rotating file must be scrubbed
    for target in (caplog.text, file_text):
        assert "PlainPassABC!" not in target
        assert sample_jwt not in target
        assert "[REDACTED]" in target

    # RedactingFormatter on file/console handlers must also scrub exception tracebacks cleanly without mangling brackets
    assert "LeakTok777" not in file_text
    assert "[REDACTED]]" not in file_text


def test_05_http_request_logging_middleware_logs_metadata_without_credentials(
    client, db_session, isolated_logging
):
    log_dir = isolated_logging / "http_logs"
    log_path = setup_logging(log_level="INFO", log_dir=log_dir, force=True)

    user_pwd = "MiddlewareSecretPwd123!"
    user = User(
        email="http_log_admin@shopsense.com",
        hashed_password=hash_password(user_pwd),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/auth/login",
        json={"email": "http_log_admin@shopsense.com", "password": user_pwd},
        headers={"X-Request-ID": "req-login-001"},
    )
    assert login_resp.status_code == 200
    assert login_resp.headers.get("X-Request-ID") == "req-login-001"
    tokens = login_resp.json()

    me_resp = client.get(
        "/auth/me?token=queryLeakSecret",
        headers={
            "Authorization": f"Bearer {tokens['access_token']}",
            "X-Enforce-Auth": "true",
            "X-Request-ID": "req-me-002",
        },
    )
    assert me_resp.status_code == 200
    assert me_resp.headers.get("X-Request-ID") == "req-me-002"

    # Auto-generated request ID when header absent
    live_resp = client.get("/health/live")
    assert live_resp.status_code == 200
    assert live_resp.headers.get("X-Request-ID")

    shutdown_logging()
    http_log = log_path.read_text(encoding="utf-8")

    assert "[req=req-login-001]" in http_log
    assert "POST /auth/login -> 200" in http_log
    assert "[req=req-me-002]" in http_log
    assert "GET /auth/me -> 200" in http_log
    assert "GET /health/live -> 200" in http_log
    assert " ms)" in http_log

    # Credentials, headers, query params, and token payloads must never appear in logs
    assert user_pwd not in http_log
    assert tokens["access_token"] not in http_log
    assert tokens["refresh_token"] not in http_log
    assert "queryLeakSecret" not in http_log


# ── 3. Unified SECRET_KEY / JWT_SECRET_KEY Resolution & Production Guard ─────

def test_06_secret_key_and_jwt_secret_key_unified_resolution(monkeypatch):
    strong_secret = "a-very-strong-production-secret-key-at-least-32-chars!"
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("SECRET_KEY", strong_secret)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shopsense")

    resolved = get_jwt_secret_key()
    assert resolved == strong_secret

    settings = Settings()
    assert settings.secret_key == strong_secret
    assert settings.jwt_secret_key == strong_secret

    # Tokens issued using unified config decode cleanly via JWT_SECRET_KEY
    tok = create_access_token(user_id=7, email="jwt@shopsense.com", role="ADMIN")
    decoded = jwt.decode(tok, strong_secret, algorithms=["HS256"])
    assert decoded["sub"] == "7"
    assert decode_token(tok, expected_type="access")["email"] == "jwt@shopsense.com"


def test_07_production_rejects_missing_default_or_short_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shopsense")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ValueError, match="JWT_SECRET_KEY.*SECRET_KEY.*required in production"):
        resolve_jwt_secret()

    with pytest.raises(ValueError, match="JWT_SECRET_KEY.*SECRET_KEY.*required in production"):
        Settings()

    # Known insecure dev default must be rejected in production
    monkeypatch.setenv("SECRET_KEY", DEV_FALLBACK_JWT_SECRET)
    with pytest.raises(ValueError, match="Insecure, placeholder, or short"):
        Settings()

    # Short secret (< 32 chars) must be rejected in production
    monkeypatch.setenv("SECRET_KEY", "too-short-secret")
    with pytest.raises(ValueError, match="Insecure, placeholder, or short"):
        Settings()


def test_08_development_preserves_safe_fallback_when_secrets_unset(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)

    assert resolve_jwt_secret() == DEV_FALLBACK_JWT_SECRET
    s = Settings(database_url="sqlite:///./test_shopsense.db", environment="development")
    assert s.secret_key == DEV_FALLBACK_JWT_SECRET
    assert s.jwt_secret_key == DEV_FALLBACK_JWT_SECRET


# ── 4. Pipeline Endpoint ADMIN RBAC Authorization ────────────────────────────

def test_09_pipeline_endpoints_reject_unauthenticated_and_non_admin_users(client, db_session):
    vendor_headers = _create_user_and_headers(
        db_session, email="vendor_pipe@shopsense.com", role=UserRole.VENDOR, vendor_id=1
    )
    customer_headers = _create_user_and_headers(
        db_session, email="customer_pipe@shopsense.com", role=UserRole.CUSTOMER, customer_id=1
    )
    admin_headers = _create_user_and_headers(
        db_session, email="admin_pipe@shopsense.com", role=UserRole.ADMIN
    )

    with patch("app.scheduler.run_analytical_pipeline") as mock_run:
        # 1. Unauthenticated callers blocked (401 on enforced loopback, 403 on remote IP)
        assert (
            client.get("/analytics/pipeline/audit", headers={"X-Enforce-Auth": "true"}).status_code
            == 401
        )
        assert (
            client.post("/analytics/pipeline/run", headers={"X-Enforce-Auth": "true"}).status_code
            == 401
        )

        remote_client = TestClient(app, client=("198.51.100.25", 44321))
        assert remote_client.get("/analytics/pipeline/audit").status_code == 403
        assert remote_client.post("/analytics/pipeline/run").status_code == 403

        # 2. VENDOR and CUSTOMER roles forbidden (403)
        for headers in (vendor_headers, customer_headers):
            assert client.get("/analytics/pipeline/audit", headers=headers).status_code == 403
            assert client.post("/analytics/pipeline/run", headers=headers).status_code == 403

        mock_run.assert_not_called()

        # 3. ADMIN authorized cleanly (200)
        mock_run.return_value = {
            "run_id": "pipeline-test-admin-01",
            "status": "SUCCESS",
            "tasks_succeeded": 5,
            "tasks_total": 5,
        }
        run_resp = client.post("/analytics/pipeline/run", headers=admin_headers)
        assert run_resp.status_code == 200
        assert run_resp.json()["run_id"] == "pipeline-test-admin-01"
        mock_run.assert_called_once()

        audit_resp = client.get("/analytics/pipeline/audit?limit=5", headers=admin_headers)
        assert audit_resp.status_code == 200
        assert isinstance(audit_resp.json(), list)


# ── 5. Uvicorn AccessFormatter Compatibility & Preserved Logging Contracts ────

def test_10_uvicorn_access_formatter_receives_original_five_arg_tuple(isolated_logging):
    setup_logging(
        log_level="INFO",
        log_dir=isolated_logging / "uvicorn_logs",
        log_file_name="shopsense.log",
        force=True,
    )

    msg_fmt = '%s - "%s %s HTTP/%s" %d'
    expected_args = ("127.0.0.1:48688", "GET", "/health/ready", "1.1", 200)

    uvicorn_access_logger = logging.getLogger("uvicorn.access")
    record = uvicorn_access_logger.makeRecord(
        name="uvicorn.access",
        level=logging.INFO,
        fn="h11_impl.py",
        lno=473,
        msg=msg_fmt,
        args=expected_args,
        exc_info=None,
    )

    # Third-party formatters (e.g. Uvicorn AccessFormatter) require original msg & 5-tuple args intact
    assert record.msg == msg_fmt
    assert isinstance(record.args, tuple)
    assert len(record.args) == 5
    assert record.args == expected_args
    assert hasattr(record, "request_id")

    formatter = uvicorn.logging.AccessFormatter(
        '%(levelprefix)s %(client_addr)s - "%(request_line)s" %(status_code)s',
        use_colors=False,
    )
    formatted = formatter.format(record)
    assert '127.0.0.1:48688 - "GET /health/ready HTTP/1.1" 200 OK' in formatted

    # End-to-end emission through a uvicorn.access StreamHandler must not raise ValueError
    stream = io.StringIO()
    access_handler = logging.StreamHandler(stream)
    access_handler.setFormatter(formatter)

    orig_handlers = list(uvicorn_access_logger.handlers)
    orig_propagate = uvicorn_access_logger.propagate
    orig_level = uvicorn_access_logger.level
    orig_raise = logging.raiseExceptions
    try:
        uvicorn_access_logger.handlers = [access_handler]
        uvicorn_access_logger.propagate = False
        uvicorn_access_logger.setLevel(logging.INFO)
        logging.raiseExceptions = True
        uvicorn_access_logger.info(msg_fmt, *expected_args)
    finally:
        uvicorn_access_logger.handlers = orig_handlers
        uvicorn_access_logger.propagate = orig_propagate
        uvicorn_access_logger.setLevel(orig_level)
        logging.raiseExceptions = orig_raise

    emitted = stream.getvalue()
    assert '127.0.0.1:48688 - "GET /health/ready HTTP/1.1" 200 OK' in emitted

    # Named dict formatting args for third-party loggers must likewise remain intact
    dict_logger = logging.getLogger("thirdparty.structured")
    dict_args = {"user": "alice", "token": "dictSecret999"}
    dict_record = dict_logger.makeRecord(
        name="thirdparty.structured",
        level=logging.INFO,
        fn="",
        lno=0,
        msg="User %(user)s token=%(token)s",
        args=dict_args,
        exc_info=None,
    )
    assert dict_record.args == dict_args
    assert dict_record.getMessage() == "User alice token=[REDACTED]"
    assert "dictSecret999" not in dict_record.getMessage()


def test_11_secret_redaction_preserves_args_and_scrubs_application_logs(isolated_logging, caplog):
    log_dir = isolated_logging / "app_redact_logs"
    log_path = setup_logging(
        log_level="INFO",
        log_dir=log_dir,
        log_file_name="shopsense.log",
        force=True,
    )
    assert log_path is not None

    sample_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI5OSJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    app_logger = logging.getLogger("shopsense.app_redact_regression")

    record = app_logger.makeRecord(
        name="shopsense.app_redact_regression",
        level=logging.INFO,
        fn="",
        lno=0,
        msg="Auth check password=%s db=%s",
        args=("AppSecretPass!77", "postgresql://postgres:PgPass99@db:5432/shopsense"),
        exc_info=None,
    )
    assert record.args == ("AppSecretPass!77", "postgresql://postgres:PgPass99@db:5432/shopsense")
    rendered = record.getMessage()
    assert "AppSecretPass!77" not in rendered
    assert "PgPass99" not in rendered
    assert "password=[REDACTED]" in rendered
    assert "postgresql://postgres:[REDACTED]@db:5432/shopsense" in rendered

    with caplog.at_level(logging.INFO):
        app_logger.info(
            "Login attempt password=%s auth=%s jwt=%s db=%s",
            "AppSecretPass!77",
            f"Bearer {sample_jwt}",
            sample_jwt,
            "postgresql://postgres:PgPass99@db:5432/shopsense",
        )

    shutdown_logging()
    file_text = log_path.read_text(encoding="utf-8")
    for output in (caplog.text, file_text):
        assert "AppSecretPass!77" not in output
        assert sample_jwt not in output
        assert "PgPass99" not in output
        assert "[REDACTED]" in output

    # SecretRedactionFilter on manual LogRecord must also scrub without wiping record.args
    manual_record = logging.LogRecord(
        name="shopsense.manual",
        level=logging.ERROR,
        pathname="",
        lineno=0,
        msg="Secret header authorization=%s",
        args=("Bearer manual-token-xyz",),
        exc_info=None,
    )
    manual_record.exc_text = "RuntimeError: password=TracePass123!"
    assert SecretRedactionFilter().filter(manual_record) is True
    assert manual_record.args == ("Bearer manual-token-xyz",)
    assert "manual-token-xyz" not in manual_record.getMessage()
    assert "TracePass123!" not in manual_record.exc_text
    assert "[REDACTED]" in manual_record.exc_text


def test_12_request_logging_propagates_and_resets_request_ids(client, isolated_logging):
    log_dir = isolated_logging / "req_id_logs"
    log_path = setup_logging(
        log_level="INFO",
        log_dir=log_dir,
        log_file_name="shopsense.log",
        force=True,
    )
    assert log_path is not None
    assert get_request_id() == "-"

    r1 = client.get("/health/live", headers={"X-Request-ID": "req-trace-abc123"})
    assert r1.status_code == 200
    assert r1.headers.get("X-Request-ID") == "req-trace-abc123"
    assert get_request_id() == "-"

    # Control characters / spaces must be sanitized cleanly before logging
    r2 = client.get("/health/live", headers={"X-Request-ID": "req bad!@/id_456"})
    assert r2.status_code == 200
    assert r2.headers.get("X-Request-ID") == "reqbadid_456"
    assert get_request_id() == "-"

    logging.getLogger("shopsense.post_req").info("Outside request context check")
    shutdown_logging()

    log_text = log_path.read_text(encoding="utf-8")
    assert "[req=req-trace-abc123]" in log_text
    assert "[req=reqbadid_456]" in log_text
    assert "[req=-] shopsense.post_req: Outside request context check" in log_text


def test_13_rotating_file_logging_works_with_custom_filename_and_rotation(isolated_logging):
    log_dir = isolated_logging / "rot_custom_logs"
    log_path = setup_logging(
        log_level="INFO",
        log_dir=log_dir,
        log_file_name="shopsense-backend.log",
        max_bytes=240,
        backup_count=2,
        force=True,
    )
    assert log_path == log_dir / "shopsense-backend.log"

    rot_logger = logging.getLogger("shopsense.rotation_regression")
    for idx in range(25):
        rot_logger.info(
            "Rotation check seq=%02d password=%s",
            idx,
            f"RotateSecret_{idx}",
        )

    shutdown_logging()

    assert (log_dir / "shopsense-backend.log").exists()
    assert (log_dir / "shopsense-backend.log.1").exists()
    assert (log_dir / "shopsense-backend.log.2").exists()
    assert not (log_dir / "shopsense-backend.log.3").exists()

    combined = "".join(
        (log_dir / name).read_text(encoding="utf-8")
        for name in ("shopsense-backend.log", "shopsense-backend.log.1", "shopsense-backend.log.2")
    )
    assert "[INFO] [req=-] shopsense.rotation_regression:" in combined
    assert "RotateSecret_" not in combined
    assert "password=[REDACTED]" in combined
