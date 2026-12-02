"""
app/core/logging_config.py — Centralized Logging, Rotation & Secret Redaction for ShopSense.

Phase A (Step 15): Logging Framework.
Features:
  - Console stdout logging + RotatingFileHandler under configurable LOG_DIR/shopsense.log.
  - Environment-configurable LOG_LEVEL, LOG_DIR, LOG_MAX_BYTES, LOG_BACKUP_COUNT.
  - Defense-in-depth sensitive data redaction (Bearer tokens, JWTs, passwords, DB URLs, secrets).
  - Request correlation ID ContextVar for tracing HTTP request lifecycle safely.
  - Reconfiguration/test-safe setup avoiding duplicate or leaked file handles.
"""

from __future__ import annotations

import contextvars
import logging
import os
import re
import sys
import time
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from fastapi import Request

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_LOG_FORMAT = "%(asctime)s [%(levelname)s] [req=%(request_id)s] %(name)s: %(message)s"
_MANAGED_HANDLER_ATTR = "_shopsense_managed_handler"

_request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "shopsense_request_id", default="-"
)

# ── Sensitive Pattern Redaction ──────────────────────────────────────────────

_BEARER_PATTERN = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9\-._~+/]+=*")
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b")
_DB_URL_CREDS_PATTERN = re.compile(
    r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:@/\s]+):([^@/\s]+)@"
)
_KV_SECRET_PATTERN = re.compile(
    r"""(?ix)
    (?<![A-Za-z0-9_])
    (?P<key>
        ["']?
        (?:password|passwd|pwd|new_password|current_password|password_confirmation|
           hashed_password|secret|secret_key|jwt_secret_key|access_token|refresh_token|
           token|authorization|api_key|apikey|x-api-key|credential|private_key|
           cookie|set-cookie)
        ["']?
    )
    \s*(?P<sep>[:=])\s*
    (?P<val>"[^"\r\n]*"|'[^'\r\n]*'|\[REDACTED(?:_JWT)?\]|(?:Bearer|Basic)\s+\[REDACTED\]|(?:Bearer|Basic)\s+[A-Za-z0-9\-._~+/]+=*|[^\s,;}\])"']+)
    """
)


def redact_sensitive_text(text: str) -> str:
    """Scrub tokens, passwords, credentials, and URL secrets idempotently from log strings."""
    if not text:
        return text

    scrubbed = _DB_URL_CREDS_PATTERN.sub(r"\1:[REDACTED]@", text)

    def _mask_kv(match: re.Match) -> str:
        key = match.group("key")
        sep = match.group("sep")
        val = match.group("val")
        stripped = val.strip("\"' ")
        if stripped in ("[REDACTED]", "[REDACTED_JWT]", "Bearer [REDACTED]", "Basic [REDACTED]"):
            return match.group(0)
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            q = val[0]
            return f"{key}{sep} {q}[REDACTED]{q}" if sep == ":" else f"{key}{sep}{q}[REDACTED]{q}"
        return f"{key}{sep}[REDACTED]"

    scrubbed = _KV_SECRET_PATTERN.sub(_mask_kv, scrubbed)
    scrubbed = _BEARER_PATTERN.sub(lambda m: f"{m.group(1)} [REDACTED]", scrubbed)
    scrubbed = _JWT_PATTERN.sub("[REDACTED_JWT]", scrubbed)
    return scrubbed


_LOG_FACTORY_INSTALLED = False


class _RedactingLogRecord(logging.LogRecord):
    """LogRecord subclass that redacts rendered messages lazily without mutating msg or args."""

    def getMessage(self) -> str:
        return redact_sensitive_text(super().getMessage())


def _wrap_record_get_message(record: logging.LogRecord) -> None:
    """Ensure getMessage() redacts secrets lazily without consuming record.msg or record.args."""
    if isinstance(record, _RedactingLogRecord) or getattr(
        record, "_shopsense_get_message_wrapped", False
    ):
        return
    if type(record) is logging.LogRecord:
        record.__class__ = _RedactingLogRecord
        return

    orig_get_message = record.getMessage

    def _redacted_get_message() -> str:
        return redact_sensitive_text(orig_get_message())

    record.getMessage = _redacted_get_message  # type: ignore[method-assign]
    record._shopsense_get_message_wrapped = True  # type: ignore[attr-defined]


def _install_redacting_record_factory() -> None:
    """Wrap LogRecord creation once so all handlers receive request_id and safe lazy redaction."""
    global _LOG_FACTORY_INSTALLED
    if _LOG_FACTORY_INSTALLED:
        return

    prev_factory = logging.getLogRecordFactory()

    if prev_factory is logging.LogRecord:

        def _shopsense_record_factory(*args, **kwargs) -> logging.LogRecord:
            record = _RedactingLogRecord(*args, **kwargs)
            if not hasattr(record, "request_id"):
                record.request_id = _request_id_ctx.get("-")
            return record

    else:

        def _shopsense_record_factory(*args, **kwargs) -> logging.LogRecord:
            record = prev_factory(*args, **kwargs)
            if not hasattr(record, "request_id"):
                record.request_id = _request_id_ctx.get("-")
            _wrap_record_get_message(record)
            return record

    logging.setLogRecordFactory(_shopsense_record_factory)
    _LOG_FACTORY_INSTALLED = True


class RequestContextFilter(logging.Filter):
    """Attach active correlation request_id onto every LogRecord."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = _request_id_ctx.get("-")
        return True


class SecretRedactionFilter(logging.Filter):
    """Ensure rendered messages and cached tracebacks are redacted without consuming record.args."""

    def filter(self, record: logging.LogRecord) -> bool:
        _wrap_record_get_message(record)
        if isinstance(record.exc_text, str):
            record.exc_text = redact_sensitive_text(record.exc_text)
        return True


class RedactingFormatter(logging.Formatter):
    """Formatter applying final pass secret redaction across formatted messages & tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "request_id"):
            record.request_id = _request_id_ctx.get("-")
        return redact_sensitive_text(super().format(record))


# ── Request ID Helpers ───────────────────────────────────────────────────────

def get_request_id() -> str:
    """Return current correlation request ID or '-' outside HTTP requests."""
    return _request_id_ctx.get("-")


def _sanitize_request_id(raw_id: Optional[str]) -> str:
    """Validate incoming X-Request-ID or generate a compact safe correlation ID."""
    if raw_id:
        cleaned = re.sub(r"[^A-Za-z0-9._-]", "", raw_id.strip())[:64]
        if cleaned:
            return cleaned
    return uuid.uuid4().hex[:12]


async def http_request_logging_middleware(request: Request, call_next):
    """
    FastAPI HTTP middleware logging request ID, method, path, status code, and latency.
    Excludes query strings, headers, cookies, credentials, and request/response bodies.
    """
    req_id = _sanitize_request_id(request.headers.get("X-Request-ID"))
    ctx_token = _request_id_ctx.set(req_id)
    http_logger = logging.getLogger("shopsense.http")
    t0 = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        http_logger.error(
            "%s %s -> 500 (%.2f ms) error=%s",
            request.method,
            request.url.path,
            latency_ms,
            type(exc).__name__,
        )
        raise
    else:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        response.headers["X-Request-ID"] = req_id
        status_code = response.status_code
        log_fn = (
            http_logger.error
            if status_code >= 500
            else (http_logger.warning if status_code >= 400 else http_logger.info)
        )
        log_fn(
            "%s %s -> %d (%.2f ms)",
            request.method,
            request.url.path,
            status_code,
            latency_ms,
        )
        return response
    finally:
        _request_id_ctx.reset(ctx_token)


# ── Logging Initialization & Teardown ────────────────────────────────────────

def _resolve_log_level(raw_level: Optional[str]) -> int:
    name = (raw_level or os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    return getattr(logging, name, logging.INFO)


def _resolve_int_env(explicit: Optional[int], env_key: str, default: int, minimum: int = 1) -> int:
    if explicit is not None:
        return max(minimum, int(explicit))
    raw = os.getenv(env_key)
    if raw is not None:
        try:
            return max(minimum, int(raw))
        except ValueError:
            pass
    return default


def shutdown_logging() -> None:
    """Close and remove ShopSense-managed handlers cleanly (safe for Windows test teardown)."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _MANAGED_HANDLER_ATTR, False):
            root.removeHandler(handler)
            try:
                handler.flush()
                handler.close()
            except Exception:
                pass


def setup_logging(
    log_level: Optional[str] = None,
    log_dir: Optional[str | Path] = None,
    log_file_name: Optional[str] = None,
    max_bytes: Optional[int] = None,
    backup_count: Optional[int] = None,
    force: bool = False,
) -> Optional[Path]:
    """
    Initialize centralized console + rotating file logging with secret redaction.

    Preserves non-managed handlers (such as pytest's caplog handler) and avoids
    duplicate handler attachment unless force=True.
    """
    root = logging.getLogger()
    existing_managed = [h for h in root.handlers if getattr(h, _MANAGED_HANDLER_ATTR, False)]
    if existing_managed and not force:
        return None

    if existing_managed and force:
        shutdown_logging()

    level = _resolve_log_level(log_level)
    root.setLevel(level)
    _install_redacting_record_factory()

    formatter = RedactingFormatter(_DEFAULT_LOG_FORMAT)
    ctx_filter = RequestContextFilter()
    redaction_filter = SecretRedactionFilter()

    # Ensure root logger itself carries redaction/context filters for external handlers (e.g. caplog)
    for f in list(root.filters):
        if isinstance(f, (RequestContextFilter, SecretRedactionFilter)):
            root.removeFilter(f)
    root.addFilter(ctx_filter)
    root.addFilter(redaction_filter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(ctx_filter)
    console_handler.addFilter(redaction_filter)
    setattr(console_handler, _MANAGED_HANDLER_ATTR, True)
    root.addHandler(console_handler)

    resolved_dir = Path(log_dir or os.getenv("LOG_DIR") or (_PROJECT_ROOT / "logs"))
    file_name = (log_file_name or os.getenv("LOG_FILE_NAME") or "shopsense.log").strip() or "shopsense.log"
    resolved_max_bytes = _resolve_int_env(max_bytes, "LOG_MAX_BYTES", 5 * 1024 * 1024, minimum=128)
    resolved_backups = _resolve_int_env(backup_count, "LOG_BACKUP_COUNT", 5, minimum=1)

    log_path: Optional[Path] = resolved_dir / file_name
    try:
        resolved_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=str(log_path),
            maxBytes=resolved_max_bytes,
            backupCount=resolved_backups,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(ctx_filter)
        file_handler.addFilter(redaction_filter)
        setattr(file_handler, _MANAGED_HANDLER_ATTR, True)
        root.addHandler(file_handler)
    except OSError as exc:
        log_path = None
        logging.getLogger("shopsense.logging").warning(
            "File logging disabled (%s): %s", resolved_dir, type(exc).__name__
        )

    return log_path
