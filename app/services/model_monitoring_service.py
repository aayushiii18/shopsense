"""
app/services/model_monitoring_service.py — Reusable Forecasting Model Quality & Drift Monitoring.

Milestone 4, Phase B (Step 14):
  - Evaluates MAE and WAPE holdout metrics against configurable WARNING / CRITICAL thresholds.
  - Produces structured monitoring states (HEALTHY, WARNING, CRITICAL, UNKNOWN) and alert payloads.
  - Reads genuine historical model evaluations from WorkflowAuditLog and MLflow Registry/Tracking stores.
  - Guards production model artifacts from silent replacement when evaluations reach CRITICAL state.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy.orm import Session

from app.models.workflow_audit import WorkflowAuditLog
from backend.config import Settings

logger = logging.getLogger("shopsense.monitoring")

_ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_TRACKED_METRIC_KEYS = ("mae", "rmse", "wape", "r2", "forecast_accuracy")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_sqlite_path(raw_uri: str) -> str:
    raw_path = raw_uri[len("sqlite:///"):]
    if os.path.isabs(raw_path):
        return raw_path
    return os.path.abspath(os.path.join(_ROOT_DIR, raw_path))


def get_monitoring_thresholds(
    override_thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    Resolve active MAE and WAPE warning/critical thresholds from environment/Settings,
    applying validated explicit overrides when provided.
    """
    cfg = Settings(validate=False)
    thresholds = {
        "mae_warning": cfg.forecast_mae_warning_threshold,
        "mae_critical": cfg.forecast_mae_critical_threshold,
        "wape_warning": cfg.forecast_wape_warning_threshold,
        "wape_critical": cfg.forecast_wape_critical_threshold,
    }
    if override_thresholds:
        for key in ("mae_warning", "mae_critical", "wape_warning", "wape_critical"):
            if key in override_thresholds and override_thresholds[key] is not None:
                thresholds[key] = float(override_thresholds[key])

    for prefix in ("mae", "wape"):
        w = thresholds[f"{prefix}_warning"]
        c = thresholds[f"{prefix}_critical"]
        if w <= 0 or c <= 0 or w > c:
            raise ValueError(
                f"Invalid monitoring thresholds for {prefix.upper()}: warning={w}, critical={c}."
            )
    return thresholds


def _evaluate_metric_bound(
    metric_name: str,
    value: Optional[float],
    warn_limit: float,
    crit_limit: float,
    unit_label: str,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Compare a single non-negative error metric cleanly against warning & critical bounds."""
    if value is None:
        return "UNKNOWN", None

    numeric_val = float(value)
    if numeric_val > crit_limit:
        return "CRITICAL", {
            "metric": metric_name,
            "severity": "CRITICAL",
            "actual_value": round(numeric_val, 4),
            "threshold_value": crit_limit,
            "message": (
                f"{metric_name.upper()} ({numeric_val:.4f}{unit_label}) exceeded CRITICAL threshold "
                f"(> {crit_limit}{unit_label})."
            ),
        }
    if numeric_val > warn_limit:
        return "WARNING", {
            "metric": metric_name,
            "severity": "WARNING",
            "actual_value": round(numeric_val, 4),
            "threshold_value": warn_limit,
            "message": (
                f"{metric_name.upper()} ({numeric_val:.4f}{unit_label}) exceeded WARNING threshold "
                f"(> {warn_limit}{unit_label})."
            ),
        }
    return "HEALTHY", None


def evaluate_model_quality(
    metrics: Optional[Dict[str, Any]],
    model_name: str = "InventoryForecast",
    model_version: Optional[str] = None,
    run_id: Optional[str] = None,
    evaluated_at: Optional[str] = None,
    override_thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Evaluate forecasting metrics (MAE and WAPE) against active thresholds.

    Status rules:
      - CRITICAL: MAE > mae_critical OR WAPE > wape_critical (promotion blocked).
      - WARNING:  MAE > mae_warning OR WAPE > wape_warning (promotion allowed with alert).
      - HEALTHY:  MAE <= mae_warning AND WAPE <= wape_warning (at least one metric present).
      - UNKNOWN:  No MAE or WAPE metrics recorded yet.
    """
    thresholds = get_monitoring_thresholds(override_thresholds)
    clean_metrics: Dict[str, Any] = {}
    if isinstance(metrics, dict):
        for k in _TRACKED_METRIC_KEYS:
            val = metrics.get(k)
            if val is not None:
                try:
                    clean_metrics[k] = round(float(val), 4)
                except (TypeError, ValueError):
                    pass

    mae_val = clean_metrics.get("mae")
    wape_val = clean_metrics.get("wape")
    eval_ts = evaluated_at or _now_iso()

    if mae_val is None and wape_val is None:
        return {
            "status": "UNKNOWN",
            "model_name": model_name,
            "model_version": str(model_version) if model_version is not None else None,
            "run_id": run_id,
            "evaluated_at": eval_ts,
            "metrics": clean_metrics,
            "thresholds": thresholds,
            "alerts": [],
            "should_promote": False,
            "summary": "No forecasting evaluation metrics recorded yet.",
        }

    checks = [
        _evaluate_metric_bound("mae", mae_val, thresholds["mae_warning"], thresholds["mae_critical"], " units"),
        _evaluate_metric_bound("wape", wape_val, thresholds["wape_warning"], thresholds["wape_critical"], " ratio"),
    ]
    alerts = [alert for _, alert in checks if alert is not None]
    severities = [sev for sev, _ in checks if sev != "UNKNOWN"]

    if "CRITICAL" in severities:
        status = "CRITICAL"
    elif "WARNING" in severities:
        status = "WARNING"
    else:
        status = "HEALTHY"

    should_promote = status != "CRITICAL"
    if alerts:
        summary = " ".join(a["message"] for a in alerts)
    else:
        parts = []
        if mae_val is not None:
            parts.append(f"MAE={mae_val:.2f} (<= {thresholds['mae_warning']})")
        if wape_val is not None:
            parts.append(f"WAPE={wape_val:.4f} (<= {thresholds['wape_warning']})")
        summary = f"Model quality HEALTHY ({', '.join(parts)})."

    return {
        "status": status,
        "model_name": model_name,
        "model_version": str(model_version) if model_version is not None else None,
        "run_id": run_id,
        "evaluated_at": eval_ts,
        "metrics": clean_metrics,
        "thresholds": thresholds,
        "alerts": alerts,
        "should_promote": should_promote,
        "summary": summary,
    }


def extract_monitoring_from_audit_logs(
    db: Optional[Session],
    limit: int = 10,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Extract genuine historical forecasting evaluation entries persisted in WorkflowAuditLog.
    Returns (latest_raw_entry, recent_entries_list).
    """
    if db is None:
        return None, []

    try:
        rows = (
            db.query(WorkflowAuditLog)
            .order_by(WorkflowAuditLog.start_time.desc(), WorkflowAuditLog.id.desc())
            .limit(max(limit * 2, 20))
            .all()
        )
    except Exception as exc:
        logger.warning("Failed querying WorkflowAuditLog for monitoring: %s", type(exc).__name__)
        return None, []

    entries: List[Dict[str, Any]] = []
    for row in rows:
        details = row.task_details if isinstance(row.task_details, dict) else {}
        task = details.get("inventory_forecasting_retraining")
        if not isinstance(task, dict):
            continue
        t_details = task.get("details") if isinstance(task.get("details"), dict) else {}
        mon = t_details.get("monitoring") if isinstance(t_details.get("monitoring"), dict) else None
        metrics = t_details.get("metrics") or (mon.get("metrics") if mon else None)
        task_status = task.get("status")

        if task_status != "FAILED" and not isinstance(metrics, dict):
            continue

        ts_iso = (
            (mon.get("evaluated_at") if mon else None)
            or (row.end_time.isoformat() if row.end_time else None)
            or (row.start_time.isoformat() if row.start_time else None)
        )
        entries.append(
            {
                "source": "workflow_audit",
                "audit_run_id": row.run_id,
                "task_status": task_status,
                "error": task.get("error"),
                "mlflow_run_id": t_details.get("mlflow_run_id"),
                "model_name": t_details.get("registered_model") or (mon.get("model_name") if mon else "InventoryForecast"),
                "model_version": t_details.get("registered_version") or (mon.get("model_version") if mon else None),
                "model_promoted": t_details.get("model_promoted"),
                "evaluated_at": ts_iso,
                "metrics": metrics or {},
                "persisted_monitoring": mon,
            }
        )
        if len(entries) >= limit:
            break

    return (entries[0] if entries else None), entries


def _ms_to_utc_iso(ms_val: Optional[int]) -> Optional[str]:
    if ms_val is None:
        return None
    try:
        return datetime.fromtimestamp(float(ms_val) / 1000.0, tz=timezone.utc).isoformat()
    except Exception:
        return None


def inspect_mlflow_latest_evaluation(
    tracking_uri: Optional[str] = None,
    model_name: str = "InventoryForecast",
    timeout_seconds: float = 2.0,
) -> Optional[Dict[str, Any]]:
    """
    Read-only lookup of the latest genuine MLflow evaluation run and registered model version.
    Never fabricates records or imports heavy MLflow client dependencies unless HTTP fallback is unneeded.
    """
    cfg = Settings(validate=False)
    raw_uri = (
        tracking_uri
        if tracking_uri is not None
        else os.getenv("MLFLOW_TRACKING_URI") or cfg.mlflow_tracking_uri or ""
    ).strip()
    if not raw_uri:
        return None

    if raw_uri.startswith("sqlite:///"):
        abs_db = _resolve_sqlite_path(raw_uri)
        if not os.path.exists(abs_db):
            return None
        try:
            conn = sqlite3.connect(f"file:{abs_db}?mode=ro", uri=True, timeout=timeout_seconds)
            try:
                cur = conn.cursor()
                run_row = cur.execute(
                    """
                    SELECT r.run_uuid, r.status, r.end_time, r.start_time
                    FROM runs r
                    WHERE r.lifecycle_stage = 'active'
                      AND r.status = 'FINISHED'
                      AND EXISTS (SELECT 1 FROM metrics m WHERE m.run_uuid = r.run_uuid AND m.key IN ('mae', 'wape'))
                    ORDER BY COALESCE(r.end_time, r.start_time) DESC
                    LIMIT 1
                    """
                ).fetchone()
                if not run_row:
                    return None
                run_uuid, _, end_ms, start_ms = run_row
                metric_rows = cur.execute(
                    "SELECT key, value FROM metrics WHERE run_uuid = ? AND key IN ('mae', 'rmse', 'wape', 'r2', 'forecast_accuracy')",
                    (run_uuid,),
                ).fetchall()
                metrics = {str(k): float(v) for k, v in metric_rows}

                version_str: Optional[str] = None
                try:
                    mv_row = cur.execute(
                        """
                        SELECT version FROM model_versions
                        WHERE name = ? AND run_id = ?
                        ORDER BY version DESC LIMIT 1
                        """,
                        (model_name, run_uuid),
                    ).fetchone()
                    if not mv_row:
                        mv_row = cur.execute(
                            "SELECT MAX(version) FROM model_versions WHERE name = ?",
                            (model_name,),
                        ).fetchone()
                    if mv_row and mv_row[0] is not None:
                        version_str = str(mv_row[0])
                except sqlite3.OperationalError:
                    pass

                return {
                    "source": "mlflow_sqlite",
                    "mlflow_run_id": run_uuid,
                    "model_name": model_name,
                    "model_version": version_str,
                    "evaluated_at": _ms_to_utc_iso(end_ms or start_ms),
                    "metrics": metrics,
                }
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            logger.debug("MLflow SQLite inspection skipped/failed (%s)", type(exc).__name__)
            return None

    if raw_uri.startswith(("http://", "https://")):
        base = raw_uri.rstrip("/")
        try:
            rm_resp = requests.get(
                f"{base}/api/2.0/mlflow/registered-models/get",
                params={"name": model_name},
                timeout=timeout_seconds,
            )
            if rm_resp.status_code != 200:
                return None
            versions = rm_resp.json().get("registered_model", {}).get("latest_versions") or []
            if not versions:
                return None
            latest_mv = sorted(versions, key=lambda v: int(v.get("version", 0)))[-1]
            run_id = latest_mv.get("run_id")
            if not run_id:
                return None
            run_resp = requests.get(
                f"{base}/api/2.0/mlflow/runs/get",
                params={"run_id": run_id},
                timeout=timeout_seconds,
            )
            if run_resp.status_code != 200:
                return None
            run_obj = run_resp.json().get("run", {})
            raw_metrics = run_obj.get("data", {}).get("metrics", [])
            metrics = {m["key"]: float(m["value"]) for m in raw_metrics if m.get("key") in _TRACKED_METRIC_KEYS}
            info = run_obj.get("info", {})
            return {
                "source": "mlflow_http",
                "mlflow_run_id": run_id,
                "model_name": model_name,
                "model_version": str(latest_mv.get("version")),
                "evaluated_at": _ms_to_utc_iso(info.get("end_time") or info.get("start_time")),
                "metrics": metrics,
            }
        except Exception as exc:
            logger.debug("MLflow HTTP inspection skipped/failed (%s)", type(exc).__name__)
            return None

    return None


def _parse_iso_for_compare(ts: Optional[str]) -> float:
    if not ts:
        return 0.0
    try:
        clean = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def get_latest_model_monitoring_status(
    db: Optional[Session] = None,
    tracking_uri: Optional[str] = None,
    model_name: str = "InventoryForecast",
    override_thresholds: Optional[Dict[str, float]] = None,
    history_limit: int = 10,
) -> Dict[str, Any]:
    """
    Build comprehensive Admin monitoring report combining genuine WorkflowAuditLog records
    and MLflow tracking history without fabricating missing evaluations.
    """
    audit_latest, audit_history = extract_monitoring_from_audit_logs(db=db, limit=history_limit)
    mlflow_latest = inspect_mlflow_latest_evaluation(
        tracking_uri=tracking_uri,
        model_name=model_name,
    )

    chosen: Optional[Dict[str, Any]] = None
    if audit_latest and mlflow_latest:
        chosen = (
            audit_latest
            if _parse_iso_for_compare(audit_latest.get("evaluated_at"))
            >= _parse_iso_for_compare(mlflow_latest.get("evaluated_at"))
            else mlflow_latest
        )
    else:
        chosen = audit_latest or mlflow_latest

    if chosen and chosen.get("task_status") == "FAILED" and not chosen.get("metrics"):
        thresholds = get_monitoring_thresholds(override_thresholds)
        return {
            "status": "CRITICAL",
            "model_name": chosen.get("model_name", model_name),
            "model_version": chosen.get("model_version"),
            "run_id": chosen.get("mlflow_run_id") or chosen.get("audit_run_id"),
            "evaluated_at": chosen.get("evaluated_at"),
            "source": chosen.get("source"),
            "model_promoted": False,
            "metrics": {},
            "thresholds": thresholds,
            "alerts": [
                {
                    "metric": "pipeline_evaluation",
                    "severity": "CRITICAL",
                    "actual_value": None,
                    "threshold_value": None,
                    "message": f"Latest model evaluation task failed: {chosen.get('error') or 'unknown error'}.",
                }
            ],
            "should_promote": False,
            "summary": f"Latest model evaluation failed ({chosen.get('error') or 'unknown error'}); production model preserved.",
            "history": audit_history,
        }

    if chosen is None:
        report = evaluate_model_quality(
            metrics=None,
            model_name=model_name,
            override_thresholds=override_thresholds,
        )
        report["evaluated_at"] = None
        report["source"] = "none"
        report["model_promoted"] = None
        report["history"] = audit_history
        return report

    report = evaluate_model_quality(
        metrics=chosen.get("metrics"),
        model_name=chosen.get("model_name") or model_name,
        model_version=chosen.get("model_version"),
        run_id=chosen.get("mlflow_run_id") or chosen.get("audit_run_id"),
        evaluated_at=chosen.get("evaluated_at"),
        override_thresholds=override_thresholds,
    )
    report["source"] = chosen.get("source")
    report["model_promoted"] = chosen.get("model_promoted")
    report["history"] = audit_history
    return report
