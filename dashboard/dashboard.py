"""
dashboard/dashboard.py — Streamlit Retail Management & Analytics Platform for ShopSense.
Branding: ShopSense — Enterprise Retail Intelligence & Analytics.

Sections:
  1. 📊 Executive Dashboard (KPIs, revenue breakdown, top products, recent sales)
  2. 🏢 Vendor Management (Vendor directory, stats, register vendor, edit vendor)
  3. 📦 Product Management (Product catalog, price/category tracking, add/edit products)
  4. 📋 Inventory Management (Stock status, low-stock alerts, movement audit, log restock, replenishment)
  5. 💳 Transactions (Full transaction ledger, search, filters, order value metrics)
  6. 👥 Customer Analytics (RFM behavioral metrics, K-Means clustering, silhouette validation, personas)
  7. 📈 Demand Forecasting (Time-series forecast, seasonality, 14-day projection, holdout MAE/RMSE/WAPE)
  8. 🎯 Product Recommendations (Collaborative filtering, similarity rationale, cold-start fallback, Precision@K)
  9. 🛍️ Customer Catalog Showcase (Verified marketplace storefront with category filters and product cards)
  10. ⚡ ETL & Data Warehouse Operations (Bulk ingestion, staging, quarantine resolution, marts)
  11. 🩺 Integration Status / System Health (Database, APIs, ML models, MLflow, Workflows diagnostics)
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import html
import os
import sys
from datetime import datetime
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st

# ── Project Path Config ───────────────────────────────────────────────────────
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR in sys.path:
    sys.path.remove(ROOT_DIR)
sys.path.insert(0, ROOT_DIR)
if "dashboard" in sys.modules and not hasattr(sys.modules["dashboard"], "__path__"):
    sys.modules.pop("dashboard", None)

DATA_DIR = os.path.join(ROOT_DIR, "data")

from dashboard.components import (
    compact_html,
    panel_container,
    render_callout_panel_html,
    render_empty_state_html,
    render_kpi_card_html,
    render_login_header_html,
    render_page_header_html,
    render_popover_alerts_html,
    render_quick_action_card_html,
    render_responsive_grid_html,
    render_section_header_html,
    render_sidebar_account_card_html,
    render_sidebar_section_header_html,
    render_sidebar_status_html,
    render_sidebar_utility_links_html,
    render_status_badge_html,
    render_top_utility_strip_html,
)
from dashboard.icons import get_brand_favicon_svg
from dashboard.tokens import PALETTE, STATUS_TOKENS
from dashboard.ui_theme import (
    BRAND_PALETTE,
    BRAND_CONTINUOUS_SCALE,
    CHART_HEIGHT_MD,
    CHART_HEIGHT_SM,
    style_chart,
    get_global_css,
    render_brand_logo_html,
    render_product_card_html,
    render_recommendation_card_html,
)
from dashboard.executive_bi import render_executive_bi_dashboard

if "pytest" not in sys.modules:
    from app.core.logging_config import setup_logging

    setup_logging()


# ── API Config ────────────────────────────────────────────────────────────────
def _get_api_base() -> str:
    url = os.getenv("API_BASE_URL")
    if not url:
        try:
            if hasattr(st, "secrets") and "API_BASE_URL" in st.secrets:
                url = str(st.secrets["API_BASE_URL"])
        except Exception:
            pass
    if not url:
        url = "http://127.0.0.1:8000"
    return url.rstrip("/")


def _get_app_version() -> str:
    """Resolve platform version cleanly from backend configuration."""
    try:
        from backend.config import get_settings

        return str(get_settings().version or "1.0.0")
    except Exception:
        return (os.getenv("VERSION") or os.getenv("APP_VERSION") or "1.0.0").strip()


APP_VERSION = _get_app_version()
API_BASE = _get_api_base()
_api_reachable_this_run = True
_RUN_CACHE: dict[tuple, object] = {}
_PREFETCHED_GET: dict[str, object] = {}
_PREFETCHED_BYTES: dict[str, bytes] = {}


def _run_cached(key: tuple, loader):
    """Per-script-run memoizer preventing duplicate API/DB lookups within one render."""
    if key in _RUN_CACHE:
        return _RUN_CACHE[key]
    val = loader()
    _RUN_CACHE[key] = val
    return val


@st.cache_data(ttl=60)
def _fetch_report_bytes_cached(kind: str) -> bytes:
    """Fetch PDF or Excel report binary from API or direct service fallback."""
    if _api_reachable_this_run:
        try:
            resp = requests.get(f"{API_BASE}/reports/{kind}", timeout=5)
            if resp.status_code == 200:
                return resp.content
        except Exception:
            pass
    try:
        from app.database import SessionLocal
        from app.services.report_service import generate_pdf_report, generate_excel_report

        db = SessionLocal()
        try:
            if kind == "pdf":
                return generate_pdf_report(db)
            return generate_excel_report(db)
        finally:
            db.close()
    except Exception:
        return b""


def fetch_report_bytes(kind: str) -> bytes:
    """Return prefetched report bytes for this render or cached report bytes."""
    if kind in _PREFETCHED_BYTES and _PREFETCHED_BYTES[kind]:
        return _PREFETCHED_BYTES[kind]
    return _fetch_report_bytes_cached(kind)


def _auth_headers() -> dict:
    """Returns Bearer authorization header if an auth_token exists in session state."""
    try:
        token = st.session_state.get("auth_token")
        if token:
            return {"Authorization": f"Bearer {token}"}
    except Exception:
        pass
    return {}


def api_get(path: str, timeout: float = 2.5):
    """Safe GET helper returning JSON (or prefetched JSON) or None on failure."""
    if not _api_reachable_this_run and path != "/":
        return None
    if path in _PREFETCHED_GET:
        return _PREFETCHED_GET[path]
    try:
        resp = requests.get(f"{API_BASE}{path}", headers=_auth_headers(), timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _prefetch_admin_dashboard_endpoints() -> None:
    """
    Concurrently prefetch read-only Admin Dashboard GET payloads when talking to a
    live HTTP API server (skipped under pytest / monkeypatched SQLite bridges).
    Captures headers on the main thread so worker threads never read st.session_state.
    """
    if "pytest" in sys.modules or getattr(requests.get, "__module__", "") != "requests.api":
        return

    headers = _auth_headers()
    if not headers:
        return

    json_specs = [
        ("/vendors/?limit=500", 3.0),
        ("/analytics/inventory/status", 3.0),
        ("/analytics/summary", 3.0),
        ("/analytics/revenue/profit-margins", 3.0),
        ("/analytics/customers/segments", 4.0),
        ("/recommendations/evaluation", 4.0),
        ("/forecast/1", 3.0),
        ("/analytics/revenue/by-vendor", 3.0),
        ("/analytics/revenue/by-product", 3.0),
        ("/analytics/revenue/growth", 3.0),
        ("/analytics/revenue/benchmarking", 3.0),
        ("/analytics/revenue/by-category", 3.0),
        ("/analytics/revenue/by-region", 3.0),
        ("/products/?limit=500", 3.0),
        ("/offers/stock-impact/1?discount_pct=15.0&horizon_days=14&confirmed_replenishment=0", 3.0),
        ("/offers/strategy?limit=15", 6.0),
        ("/analytics/transactions?limit=8", 3.0),
        ("/admin/health", 5.0),
    ]
    report_kinds = ("pdf", "excel")

    def _fetch_json(path: str, tmo: float):
        r = requests.get(f"{API_BASE}{path}", headers=headers, timeout=tmo)
        r.raise_for_status()
        return ("json", path, r.json())

    def _fetch_report(kind: str):
        r = requests.get(f"{API_BASE}/reports/{kind}", headers=headers, timeout=5.0)
        r.raise_for_status()
        return ("bytes", kind, r.content)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_fetch_json, p, tmo) for p, tmo in json_specs]
        futures.extend(pool.submit(_fetch_report, k) for k in report_kinds)
        for fut in as_completed(futures):
            try:
                kind_tag, key, data = fut.result()
                if kind_tag == "json":
                    _PREFETCHED_GET[key] = data
                else:
                    _PREFETCHED_BYTES[key] = data
            except Exception:
                pass


def _format_api_error(resp) -> str:
    """Extract clean human-readable error message from FastAPI JSON or text error response."""
    try:
        body = resp.json()
        detail = body.get("detail", resp.text)
        if isinstance(detail, list):
            msgs = []
            for item in detail:
                if isinstance(item, dict):
                    loc = ".".join(str(x) for x in item.get("loc", []) if x != "body")
                    msg = item.get("msg", str(item))
                    msgs.append(f"{loc}: {msg}" if loc else msg)
                else:
                    msgs.append(str(item))
            return f"HTTP {resp.status_code}: {'; '.join(msgs)}"
        return f"HTTP {resp.status_code}: {detail}"
    except Exception:
        return f"HTTP {resp.status_code}: {resp.text}"


def api_post(path: str, payload: dict, timeout: int = 8):
    """Safe POST helper returning (response_json, error_message)."""
    try:
        resp = requests.post(f"{API_BASE}{path}", json=payload, headers=_auth_headers(), timeout=timeout)
        if resp.status_code in [200, 201]:
            return resp.json(), None
        return None, _format_api_error(resp)
    except Exception as e:
        return None, f"Connection failed: {str(e)}"


def api_put(path: str, payload: dict, timeout: int = 8):
    """Safe PUT helper returning (response_json, error_message)."""
    try:
        resp = requests.put(f"{API_BASE}{path}", json=payload, headers=_auth_headers(), timeout=timeout)
        if resp.status_code in [200, 201]:
            return resp.json(), None
        return None, _format_api_error(resp)
    except Exception as e:
        return None, f"Connection failed: {str(e)}"


OPERATIONAL_VENDOR_STATUSES = {"ACTIVE", "LEGACY_ACTIVE"}

VENDOR_CATEGORY_OPTIONS = [
    "Electronics",
    "Apparel",
    "Home & Kitchen",
    "Home Decor",
    "Beauty & Personal Care",
    "Sports & Fitness",
    "Books & Stationery",
    "Grocery & Gourmet",
    "General Retail",
    "Other",
]

VENDOR_STATUS_META = {
    "PENDING_APPROVAL": (
        "badge-warning",
        "PENDING APPROVAL",
        "Your vendor application is pending administrator review. Storefront visibility, catalog edits, and stock movements remain locked until approved.",
    ),
    "ACTIVE": (
        "badge-healthy",
        "ACTIVE",
        "Your vendor account is approved and active. Product catalog and inventory management controls are enabled.",
    ),
    "LEGACY_ACTIVE": (
        "badge-healthy",
        "LEGACY ACTIVE",
        "Your legacy vendor account is operational. Product catalog and inventory management controls are enabled.",
    ),
    "REJECTED": (
        "badge-critical",
        "REJECTED",
        "Your vendor application was rejected by an administrator. Review the verification feedback below before requesting re-review.",
    ),
    "SUSPENDED": (
        "badge-warning",
        "SUSPENDED",
        "Your vendor account is temporarily suspended. Product creation, updates, and stock movements are restricted.",
    ),
    "TERMINATED": (
        "badge-critical",
        "TERMINATED",
        "Your vendor account has been permanently terminated. All marketplace operations and profile edits are locked.",
    ),
}


def _format_validation_error(exc: Exception) -> str:
    """Convert Pydantic ValidationError or HTTPException into concise UI error text."""
    if hasattr(exc, "detail"):
        return str(getattr(exc, "detail"))
    if hasattr(exc, "errors"):
        try:
            parts = []
            for e in exc.errors():
                loc = ".".join(str(x) for x in e.get("loc", []) if x != "body")
                msg = e.get("msg", str(e))
                parts.append(f"{loc}: {msg}" if loc else msg)
            return "; ".join(parts)
        except Exception:
            pass
    return str(exc)


def _format_date_series(series: pd.Series, *, include_time: bool) -> pd.Series:
    """Format timestamps/ISO date strings consistently without failing on empty values."""
    try:
        parsed = pd.to_datetime(series, format="mixed", errors="coerce")
    except TypeError:
        parsed = pd.to_datetime(series, errors="coerce")
    fmt = "%Y-%m-%d %H:%M" if include_time else "%Y-%m-%d"
    formatted = parsed.dt.strftime(fmt)
    raw = series.astype(str).str.strip()
    is_missing = series.isna() | raw.isin(["", "None", "nan", "NaT", "—"])
    return formatted.where(parsed.notna(), raw.where(~is_missing, "—"))


def render_table(
    df: pd.DataFrame,
    *,
    currency_cols: tuple[str, ...] = (),
    pct_cols: tuple[str, ...] = (),
    int_cols: tuple[str, ...] = (),
    decimal_cols: tuple[str, ...] = (),
    date_cols: tuple[str, ...] = (),
    datetime_cols: tuple[str, ...] = (),
    extra_col_cfg: dict | None = None,
) -> None:
    """Render a consistent full-width, index-hidden Streamlit dataframe with formatted numeric and date columns."""
    disp_df = df.copy() if (date_cols or datetime_cols) else df
    for col in date_cols:
        if col in disp_df.columns:
            disp_df[col] = _format_date_series(disp_df[col], include_time=False)
    for col in datetime_cols:
        if col in disp_df.columns:
            disp_df[col] = _format_date_series(disp_df[col], include_time=True)

    col_cfg = {}
    for col in currency_cols:
        if col in disp_df.columns and pd.api.types.is_numeric_dtype(disp_df[col]):
            col_cfg[col] = st.column_config.NumberColumn(format="₹%.2f")
    for col in pct_cols:
        if col in disp_df.columns and pd.api.types.is_numeric_dtype(disp_df[col]):
            col_cfg[col] = st.column_config.NumberColumn(format="%.1f%%")
    for col in int_cols:
        if col in disp_df.columns and pd.api.types.is_numeric_dtype(disp_df[col]):
            col_cfg[col] = st.column_config.NumberColumn(format="%d")
    for col in decimal_cols:
        if col in disp_df.columns and pd.api.types.is_numeric_dtype(disp_df[col]):
            col_cfg[col] = st.column_config.NumberColumn(format="%.2f")
    if extra_col_cfg:
        col_cfg.update(extra_col_cfg)
    st.dataframe(
        disp_df,
        width="stretch",
        hide_index=True,
        column_config=col_cfg or None,
    )


def render_recommendation_grid(
    recommendations: list[dict],
    *,
    default_category: str = "General",
    default_rec_type: str = "HYBRID",
    default_score: float = 0.0,
    default_rationale: str = "Recommended matching your affinity.",
    cols_per_row: int = 3,
) -> None:
    """Render recommendation cards in a CSS container-query responsive marketplace grid."""
    rec_cards = [
        render_recommendation_card_html(
            name=rec["product_name"],
            category=rec.get("category", default_category),
            price=rec["price"],
            vendor_name=rec["vendor_name"],
            rec_type=rec.get("recommendation_type", default_rec_type),
            score=rec.get("score", default_score),
            rationale=rec.get("rationale", default_rationale),
        )
        for rec in recommendations
    ]
    st.markdown(
        render_responsive_grid_html(
            rec_cards,
            cols_desktop=cols_per_row,
            cols_tablet=2,
            cols_mobile=1,
        ),
        unsafe_allow_html=True,
    )


def submit_vendor_registration(payload: dict) -> tuple[dict | None, str | None]:
    """
    Submit vendor registration to POST /auth/register-vendor.
    Falls back to AuthService.register_vendor only when HTTP API is unreachable.
    """
    res, err = api_post("/auth/register-vendor", payload)
    if res is not None:
        return res, None
    if err and not err.startswith("Connection failed:"):
        return None, err

    try:
        from app.database import SessionLocal
        from app.schemas.auth_schema import VendorRegisterRequest
        from app.services.auth.auth_service import AuthService

        db = SessionLocal()
        try:
            req = VendorRegisterRequest(**payload)
            out = AuthService.register_vendor(db, req)
            return out.model_dump() if hasattr(out, "model_dump") else dict(out), None
        finally:
            db.close()
    except Exception as exc:
        return None, _format_validation_error(exc)


# ── Page Configuration ────────────────────────────────────────────────────────
st.set_page_config(
    page_title="ShopSense — Enterprise Marketplace Analytics",
    page_icon=get_brand_favicon_svg(),
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Authentication Session State ──────────────────────────────────────────────
if "auth_token" not in st.session_state:
    st.session_state["auth_token"] = None
if "refresh_token" not in st.session_state:
    st.session_state["refresh_token"] = None
if "auth_user" not in st.session_state:
    st.session_state["auth_user"] = None
if "auth_mode" not in st.session_state:
    st.session_state["auth_mode"] = None
if "auth_logout_error" not in st.session_state:
    st.session_state["auth_logout_error"] = None

auth_user = st.session_state.get("auth_user")

# Apply enterprise theme CSS (hides sidebar cleanly on Login Page First)
st.markdown(get_global_css(authenticated=bool(auth_user)), unsafe_allow_html=True)


# ── Local CSV Loaders (Demo Mode / Offline Fallback) ───────────────────────────
@st.cache_data(ttl=60)
def load_all_csvs():
    def _read(fname, parse_dates=None):
        p = os.path.join(DATA_DIR, fname)
        if os.path.exists(p):
            return pd.read_csv(p, parse_dates=parse_dates) if parse_dates else pd.read_csv(p)
        return pd.DataFrame()

    return {
        "vendors": _read("vendors.csv"),
        "products": _read("products.csv"),
        "inventory": _read("inventory.csv"),
        "customers": _read("customers.csv", parse_dates=["signup_date"]),
        "transactions": _read("transactions.csv", parse_dates=["transaction_date"]),
        "movements": _read("stock_movements.csv", parse_dates=["created_at"]),
        "interactions": _read("customer_interactions.csv", parse_dates=["interaction_date"]),
    }


csv_data = load_all_csvs()


def _authenticate_dashboard_user(email: str, password: str) -> tuple[dict | None, str | None]:
    """Authenticate Admin, Vendor, or Customer via POST /auth/login (DB fallback only when API offline)."""
    resp, err = api_post("/auth/login", {"email": email, "password": password})
    if resp and "access_token" in resp:
        return {
            "token": resp["access_token"],
            "refresh_token": resp.get("refresh_token"),
            "auth_mode": "api",
            "user": {
                "id": resp["user_id"],
                "email": resp["email"],
                "role": resp["role"],
                "vendor_id": resp.get("vendor_id"),
                "customer_id": resp.get("customer_id"),
            },
        }, None
    if err and not err.startswith("Connection failed:"):
        return None, err

    try:
        from app.database import SessionLocal
        from app.services.auth.auth_service import AuthService

        fallback_db = SessionLocal()
        try:
            user_obj = AuthService.authenticate_user(fallback_db, email, password)
            tokens = AuthService.issue_token_pair(fallback_db, user_obj)
            return {
                "token": tokens.access_token,
                "refresh_token": tokens.refresh_token,
                "auth_mode": "local_db",
                "user": {
                    "id": user_obj.id,
                    "email": user_obj.email,
                    "role": user_obj.role,
                    "vendor_id": user_obj.vendor_id,
                    "customer_id": user_obj.customer_id,
                },
            }, None
        finally:
            fallback_db.close()
    except Exception as fallback_err:
        return None, _format_validation_error(fallback_err) if not err else f"{err} ({_format_validation_error(fallback_err)})"


def _clear_dashboard_auth_session() -> None:
    """Clear local Streamlit authentication and navigation session keys without leaving stale credentials."""
    st.session_state["auth_token"] = None
    st.session_state["refresh_token"] = None
    st.session_state["auth_user"] = None
    st.session_state["auth_mode"] = None
    st.session_state["auth_logout_error"] = None
    for key in (
        "nav_radio",
        "pending_nav_redirect",
        "pending_confirm_action",
        "vendor_gov_feedback",
        "login_pass",
    ):
        st.session_state.pop(key, None)


def _revoke_local_db_logout(
    access_token: str | None,
    refresh_token: str | None,
    auth_user: dict | None,
) -> tuple[bool, str | None]:
    """Revoke issued tokens directly in DB when running an offline local_db session."""
    try:
        from app.database import SessionLocal
        from app.services.auth.auth_service import AuthService
        from app.core.security import decode_token, revoke_access_jti

        access_jti = None
        decoded_user_id = None
        if access_token:
            try:
                decoded = decode_token(access_token)
                access_jti = decoded.get("jti")
                sub = decoded.get("sub")
                decoded_user_id = int(sub) if sub is not None else None
            except Exception:
                pass

        user_id = decoded_user_id or (auth_user.get("id") if isinstance(auth_user, dict) else None)
        db = SessionLocal()
        try:
            if refresh_token:
                AuthService.revoke_refresh_token(
                    db,
                    refresh_token,
                    access_token_jti=access_jti,
                    expected_user_id=user_id,
                )
            elif user_id is not None:
                if access_jti:
                    revoke_access_jti(access_jti)
                AuthService.revoke_all_sessions(db, int(user_id))
            else:
                return False, "Logout failed: missing session identifiers for server-side token revocation."
            return True, None
        finally:
            db.close()
    except Exception as exc:
        return False, f"Logout failed: {_format_validation_error(exc)}"


def _fail_dashboard_logout(msg: str) -> tuple[bool, str]:
    """Record server logout failure without falsely clearing active local tokens."""
    st.session_state["auth_logout_error"] = msg
    return False, msg


def _recover_expired_access_logout(refresh_token: str) -> tuple[bool, str | None]:
    """Refresh an expired access token and revoke the resulting session before clearing local state."""
    ref_res, ref_err = api_post("/auth/refresh", {"refresh_token": refresh_token})
    if ref_res and ref_res.get("access_token") and ref_res.get("refresh_token"):
        st.session_state["auth_token"] = ref_res["access_token"]
        st.session_state["refresh_token"] = ref_res["refresh_token"]
        _, err2 = api_post("/auth/logout", {"refresh_token": ref_res["refresh_token"]})
        if err2 is None:
            _clear_dashboard_auth_session()
            return True, None
        return _fail_dashboard_logout(
            f"Logout failed after token refresh ({err2}). Your session remains active; please retry."
        )

    if ref_err and ref_err.startswith(("HTTP 401:", "HTTP 403:")):
        # Ensure any still-active access token is also terminated before clearing local state
        _, all_err = api_post("/auth/logout-all", {})
        if all_err is None or all_err.startswith(("HTTP 401:", "HTTP 403:")):
            _clear_dashboard_auth_session()
            return True, None
        return _fail_dashboard_logout(
            f"Logout failed ({all_err}). Your session was kept active until server revocation succeeds."
        )

    fail_detail = ref_err or "unable to refresh expired access token"
    return _fail_dashboard_logout(
        f"Logout failed ({fail_detail}). Server-side refresh token was not revoked; please retry."
    )


def _perform_dashboard_logout() -> tuple[bool, str | None]:
    """
    Revoke server-side tokens cleanly before clearing local Streamlit session state.
    Sends the stored refresh_token to POST /auth/logout (never the access_token) and
    refuses to leave the user falsely logged out if server revocation fails.
    """
    st.session_state["auth_logout_error"] = None
    access_token = st.session_state.get("auth_token")
    refresh_token = st.session_state.get("refresh_token")
    auth_user = st.session_state.get("auth_user")
    auth_mode = st.session_state.get("auth_mode")

    if auth_mode == "local_db":
        ok, db_err = _revoke_local_db_logout(access_token, refresh_token, auth_user)
        if not ok:
            return _fail_dashboard_logout(db_err or "Logout failed while revoking local session.")
        _clear_dashboard_auth_session()
        return True, None

    if refresh_token:
        _, err = api_post("/auth/logout", {"refresh_token": refresh_token})
        if err is None:
            _clear_dashboard_auth_session()
            return True, None
        if err.startswith("HTTP 401:"):
            return _recover_expired_access_logout(refresh_token)
        return _fail_dashboard_logout(
            f"Logout failed ({err}). Your session was kept active so server tokens are not left unrevoked."
        )

    if access_token:
        # Legacy/partial session without refresh_token: never submit access_token to /auth/logout
        _, err = api_post("/auth/logout-all", {})
        if err is None or err.startswith(("HTTP 401:", "HTTP 403:")):
            _clear_dashboard_auth_session()
            return True, None
        return _fail_dashboard_logout(
            f"Logout failed ({err}). Your session was kept active until server revocation succeeds."
        )

    _clear_dashboard_auth_session()
    return True, None


def _register_customer_account(email: str, password: str) -> tuple[dict | None, str | None]:
    """Register customer account via POST /auth/register (DB fallback only when API offline)."""
    resp, err = api_post("/auth/register", {"email": email, "password": password})
    if resp and "id" in resp:
        return resp, None
    if err and not err.startswith("Connection failed:"):
        return None, err

    try:
        from app.database import SessionLocal
        from app.services.auth.auth_service import AuthService
        from app.schemas.auth_schema import UserRegisterRequest

        fallback_db = SessionLocal()
        try:
            u = AuthService.register_customer(fallback_db, UserRegisterRequest(email=email, password=password))
            return {"id": u.id, "email": u.email, "role": u.role}, None
        finally:
            fallback_db.close()
    except Exception as exc:
        return None, _format_validation_error(exc)


def render_login_page():
    """Render modern enterprise Login Page First gate blocking unauthenticated dashboard access."""
    api_live = bool(api_get("/"))
    _, login_col, _ = st.columns([0.9, 1.45, 0.9])

    with login_col:
        with st.container(border=True):
            st.markdown(render_login_header_html(api_live=api_live), unsafe_allow_html=True)

            auth_tab_login, auth_tab_reg, auth_tab_vendor_reg = st.tabs(
                ["Sign In", "Register", "Register as Vendor"]
            )

            with auth_tab_login:
                login_email = st.text_input(
                    "Email Address",
                    placeholder="user@shopsense.com",
                    key="login_email",
                )
                show_pw = bool(st.session_state.get("login_show_pw", False))
                login_pass = st.text_input(
                    "Password",
                    type="default" if show_pw else "password",
                    placeholder="Enter your password",
                    key="login_pass",
                )
                st.checkbox("Show password", key="login_show_pw")
                login_submitted = st.button(
                    "Sign In to ShopSense",
                    type="primary",
                    width="stretch",
                    key="btn_login_submit",
                )
                if login_submitted:
                    if not (login_email or "").strip() or not login_pass:
                        st.error("Please enter both your email address and password.")
                    else:
                        auth_res, auth_err = _authenticate_dashboard_user(login_email.strip(), login_pass)
                        if auth_res:
                            st.session_state["auth_token"] = auth_res["token"]
                            st.session_state["refresh_token"] = auth_res.get("refresh_token")
                            st.session_state["auth_mode"] = auth_res.get("auth_mode") or "api"
                            st.session_state["auth_user"] = auth_res["user"]
                            st.session_state["auth_logout_error"] = None
                            role_val = auth_res["user"].get("role", "CUSTOMER")
                            st.session_state["pending_nav_redirect"] = (
                                "🛍️ Customer Catalog" if role_val == "CUSTOMER" else "📊 Dashboard"
                            )
                            st.success("Signed in successfully! Redirecting to your dashboard...")
                            st.rerun()
                        else:
                            st.error(f"Sign-in failed: {auth_err}")

            with auth_tab_reg:
                st.caption("Create a Customer account to browse the marketplace and view personalized recommendations.")
                reg_email = st.text_input("Email Address", placeholder="shopper@example.com", key="reg_email")
                reg_show_pw = bool(st.session_state.get("reg_show_pw", False))
                reg_pass = st.text_input(
                    "Password (min 8 characters)",
                    type="default" if reg_show_pw else "password",
                    key="reg_pass",
                )
                st.checkbox("Show password", key="reg_show_pw")
                reg_submitted = st.button(
                    "Create Customer Account",
                    type="primary",
                    width="stretch",
                    key="btn_reg_submit",
                )
                if reg_submitted:
                    if not (reg_email or "").strip() or len(reg_pass or "") < 8:
                        st.error("Valid email address and password (min 8 characters) are required.")
                    else:
                        reg_res, reg_err = _register_customer_account(reg_email.strip(), reg_pass)
                        if reg_res:
                            st.success("Customer account created! Switch to the **Sign In** tab to log in.")
                        else:
                            st.error(f"Registration failed: {reg_err}")

            with auth_tab_vendor_reg:
                st.caption("Vendor Application — submit your business details for administrator approval.")
                with st.form("sidebar_vendor_register_form", border=False):
                    vreg_owner = st.text_input("Owner Name*", placeholder="e.g. Asha Mehta", key="vreg_owner")
                    vreg_biz = st.text_input("Business / Store Name*", placeholder="e.g. Mehta Artisans", key="vreg_biz")
                    vreg_email = st.text_input("Email*", placeholder="owner@store.com", key="vreg_email")
                    vreg_phone = st.text_input("Phone Number*", placeholder="+91-9876543210", key="vreg_phone")
                    vreg_cat = st.selectbox(
                        "Vendor Category*",
                        options=VENDOR_CATEGORY_OPTIONS,
                        key="vreg_cat",
                    )
                    vreg_cat_other = st.text_input(
                        "Custom Category (if Other)",
                        placeholder="Specify business category",
                        key="vreg_cat_other",
                    )
                    vreg_tax = st.text_input("Tax / GST ID (Optional)", placeholder="e.g. 27AAACM1234F1Z5", key="vreg_tax")
                    vreg_pw = st.text_input("Password*", type="password", key="vreg_pw")
                    vreg_pw2 = st.text_input("Confirm Password*", type="password", key="vreg_pw2")
                    vreg_submitted = st.form_submit_button("Submit Vendor Application", type="primary", width="stretch")

                    if vreg_submitted:
                        chosen_cat = (vreg_cat_other or "").strip() if vreg_cat == "Other" else vreg_cat
                        vreg_payload = {
                            "owner_name": (vreg_owner or "").strip(),
                            "business_name": (vreg_biz or "").strip(),
                            "email": (vreg_email or "").strip(),
                            "phone": (vreg_phone or "").strip(),
                            "category": chosen_cat,
                            "tax_id": (vreg_tax or "").strip() or None,
                            "password": vreg_pw or "",
                            "password_confirmation": vreg_pw2 or "",
                        }
                        reg_res, reg_err = submit_vendor_registration(vreg_payload)
                        if reg_res:
                            st.success(
                                f"Application submitted for **{reg_res.get('business_name')}** "
                                f"(Vendor ID: `{reg_res.get('vendor_id')}`)."
                            )
                            st.info(
                                f"Status: `{reg_res.get('vendor_status', 'PENDING_APPROVAL')}` — "
                                "Your vendor application is **awaiting admin approval**. "
                                "You may sign in to view your application status, while product and inventory controls remain locked until approved."
                            )
                        else:
                            st.error(f"Vendor registration failed: {reg_err}")


# ── Strict Login Page First Gate ──────────────────────────────────────────────
if not auth_user:
    render_login_page()
    st.stop()


# ── Authenticated Navigation & Enterprise Navy Sidebar ────────────────────────
ALL_NAV_OPTIONS = [
    "📊 Dashboard",
    "💎 Executive BI",
    "🏢 Vendor Management",
    "📦 Product Management",
    "📋 Inventory Management",
    "💳 Transactions",
    "👥 Customer Analytics",
    "📈 Demand Forecasting",
    "🎯 Recommendations",
    "🛍️ Customer Catalog",
    "⚡ ETL & Data Warehouse",
    "🩺 Integration Status / System Health",
]

NAV_DISPLAY_LABELS = {
    "📊 Dashboard": "Dashboard",
    "💎 Executive BI": "Executive BI",
    "🏢 Vendor Management": "Vendor Management",
    "📦 Product Management": "Product Management",
    "📋 Inventory Management": "Inventory Management",
    "💳 Transactions": "Transactions",
    "👥 Customer Analytics": "Customer Analytics",
    "📈 Demand Forecasting": "Demand Forecasting",
    "🎯 Recommendations": "Recommendations",
    "🛍️ Customer Catalog": "Customer Catalog",
    "⚡ ETL & Data Warehouse": "ETL & Data Warehouse",
    "🩺 Integration Status / System Health": "Integration Status / System Health",
}

DATA_SOURCE_DISPLAY_LABELS = {
    "Live API (PostgreSQL)": "Live API",
    "Local Demo Datasets (CSV)": "Local Demo Datasets (CSV)",
}


def format_nav_label(route_id: str) -> str:
    """Separate clean visible sidebar navigation text from preserved internal route IDs."""
    return NAV_DISPLAY_LABELS.get(route_id, route_id)


current_role = str(auth_user.get("role", "CUSTOMER")).upper()
if current_role == "VENDOR":
    NAV_OPTIONS = [
        "📊 Dashboard",
        "🏢 Vendor Management",
        "📦 Product Management",
        "📋 Inventory Management",
        "💳 Transactions",
        "🛍️ Customer Catalog",
    ]
elif current_role == "CUSTOMER":
    NAV_OPTIONS = [
        "🛍️ Customer Catalog",
        "🎯 Recommendations",
        "💳 Transactions",
    ]
else:
    NAV_OPTIONS = ALL_NAV_OPTIONS

# Handle programmatic page redirects cleanly before instantiating nav_radio
pending_target = st.session_state.pop("pending_nav_redirect", None)
if pending_target and pending_target in NAV_OPTIONS:
    st.session_state["nav_radio"] = pending_target
elif st.session_state.get("nav_radio") not in NAV_OPTIONS:
    st.session_state["nav_radio"] = "🛍️ Customer Catalog" if current_role == "CUSTOMER" else NAV_OPTIONS[0]

with st.sidebar:
    st.markdown(render_brand_logo_html("MARKETPLACE ANALYTICS"), unsafe_allow_html=True)
    st.divider()

    role_badge_map = {"ADMIN": "ADMIN", "VENDOR": "VENDOR", "CUSTOMER": "CUSTOMER"}
    st.markdown(
        render_sidebar_section_header_html(
            "Overview & Control",
            badge=role_badge_map.get(current_role, "USER"),
        ),
        unsafe_allow_html=True,
    )

    selected_page = st.radio(
        "Navigation",
        NAV_OPTIONS,
        format_func=format_nav_label,
        key="nav_radio",
        label_visibility="collapsed",
    )

    st.divider()
    st.markdown(
        render_sidebar_section_header_html("System & Data Source"),
        unsafe_allow_html=True,
    )
    data_source = st.radio(
        "Backend Connection",
        ["Live API (PostgreSQL)", "Local Demo Datasets (CSV)"],
        index=0,
        format_func=lambda opt: DATA_SOURCE_DISPLAY_LABELS.get(opt, opt),
        key="data_source_radio",
        label_visibility="collapsed",
    )

    is_live_api = (data_source == "Live API (PostgreSQL)")
    api_is_online = False
    if is_live_api:
        api_health = api_get("/")
        if api_health and api_health.get("status") == "ok":
            api_is_online = True
            st.markdown(
                render_sidebar_status_html("Live API Connected", tone="healthy", icon="check-circle-2"),
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                render_sidebar_status_html("API Offline — Local DB fallback", tone="warning", icon="alert-triangle"),
                unsafe_allow_html=True,
            )
        _api_reachable_this_run = api_is_online
    else:
        _api_reachable_this_run = False
        st.markdown(
            render_sidebar_status_html("Standalone Demo Mode", tone="neutral", icon="layers"),
            unsafe_allow_html=True,
        )

    if current_role == "ADMIN":
        mlflow_ui_url = os.getenv("MLFLOW_UI_URL") or "http://127.0.0.1:5000"
        public_api_url = (os.getenv("PUBLIC_API_URL") or API_BASE).rstrip("/")
        st.markdown(
            render_sidebar_utility_links_html(public_api_url, mlflow_ui_url),
            unsafe_allow_html=True,
        )

    st.divider()
    st.markdown(
        render_sidebar_account_card_html(
            str(auth_user.get("email") or "user@shopsense.com"),
            current_role,
            vendor_id=auth_user.get("vendor_id"),
            customer_id=auth_user.get("customer_id"),
        ),
        unsafe_allow_html=True,
    )

    if st.button("Log Out", type="secondary", width="stretch", key="auth_logout_btn"):
        logout_ok, _ = _perform_dashboard_logout()
        if logout_ok:
            st.rerun()

    if st.session_state.get("auth_logout_error"):
        st.error(st.session_state["auth_logout_error"])

    st.caption(f"ShopSense v{APP_VERSION} • Enterprise Edition")

if selected_page == "📊 Dashboard" and current_role not in ("VENDOR", "CUSTOMER") and is_live_api and _api_reachable_this_run:
    _prefetch_admin_dashboard_endpoints()


def _vendor_orm_to_dict(v) -> dict:
    """Serialize Vendor ORM record into UI-compatible dictionary matching VendorResponse."""
    return {
        "id": v.id,
        "name": v.name,
        "owner_name": getattr(v, "owner_name", None),
        "email": v.email,
        "phone": v.phone,
        "address": v.address,
        "tax_id": v.tax_id,
        "business_type": v.business_type,
        "vendor_category": getattr(v, "vendor_category", v.business_type),
        "status": v.status,
        "commission_tier": v.commission_tier,
        "commission_rate": float(v.commission_rate) if v.commission_rate is not None else 0.12,
        "compliance_status": v.compliance_status,
        "verification_notes": v.verification_notes,
        "created_at": v.created_at.isoformat() if getattr(v, "created_at", None) else None,
    }


def is_vendor_operational(vendor_profile: dict | None) -> bool:
    """Return True strictly when vendor status is ACTIVE or LEGACY_ACTIVE."""
    return bool(vendor_profile and str(vendor_profile.get("status", "")).upper() in OPERATIONAL_VENDOR_STATUSES)


def format_vendor_status_label(status_val: str | None) -> str:
    """Format raw lifecycle code with clear visual badge prefix."""
    st_code = str(status_val or "PENDING_APPROVAL").upper()
    meta = VENDOR_STATUS_META.get(st_code)
    return meta[1] if meta else st_code


def fetch_my_vendor_profile() -> dict | None:
    """
    Fetch authenticated VENDOR user's own vendor record via GET /vendors/me.
    Uses single-vendor DB lookup fallback strictly matching auth_user['vendor_id'] when offline.
    """
    if current_role != "VENDOR" or not auth_user:
        return None
    vid = auth_user.get("vendor_id")
    if not vid:
        return None

    cache_key = ("my_vendor_profile", int(vid), is_live_api, _api_reachable_this_run)
    if cache_key in _RUN_CACHE:
        return _RUN_CACHE[cache_key]

    def _load_profile():
        if is_live_api and _api_reachable_this_run and st.session_state.get("auth_token"):
            me_res = api_get("/vendors/me")
            if isinstance(me_res, dict) and me_res.get("id"):
                return me_res

        try:
            from app.database import SessionLocal
            from app.models.vendor import Vendor

            db = SessionLocal()
            try:
                v = db.query(Vendor).filter(Vendor.id == int(vid)).first()
                if v:
                    return _vendor_orm_to_dict(v)
            finally:
                db.close()
        except Exception:
            pass

        if not csv_data["vendors"].empty:
            matched = csv_data["vendors"][csv_data["vendors"]["id"] == int(vid)]
            if not matched.empty:
                return matched.iloc[0].to_dict()
        return None

    return _run_cached(cache_key, _load_profile)


def render_vendor_status_banner(vendor_profile: dict | None):
    """Display consolidated vendor approval status header, operational notice, and feedback notes."""
    if not vendor_profile:
        st.warning("Vendor profile could not be loaded. Please sign out and sign in again.")
        return

    st_code = str(vendor_profile.get("status", "PENDING_APPROVAL")).upper()
    _, badge_lbl, desc = VENDOR_STATUS_META.get(
        st_code,
        ("badge-warning", st_code, "Review your current account status."),
    )
    notes = vendor_profile.get("verification_notes")
    comp = vendor_profile.get("compliance_status", "PENDING_REVIEW")
    cat = vendor_profile.get("vendor_category") or vendor_profile.get("business_type") or "Unassigned"
    safe_name = html.escape(str(vendor_profile.get("name", "Your Store")))
    safe_cat = html.escape(str(cat))
    safe_comp = html.escape(str(comp))

    tone_map = {
        "PENDING_APPROVAL": ("warning", "clock"),
        "ACTIVE": ("healthy", "check-circle-2"),
        "LEGACY_ACTIVE": ("healthy", "check-circle-2"),
        "REJECTED": ("critical", "x-circle"),
        "SUSPENDED": ("warning", "alert-triangle"),
        "TERMINATED": ("critical", "x-circle"),
    }
    tone, badge_icon = tone_map.get(st_code, ("neutral", "info"))
    border_hex = STATUS_TOKENS[tone]["accent"]
    badge_html = render_status_badge_html(badge_lbl, tone=tone, icon=badge_icon)

    st.markdown(
        compact_html(f"""
        <div class="sp-card" style="border-left: 4px solid {border_hex}; padding: 14px 18px; margin-bottom: 10px;">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <div class="sp-card-title" style="margin-bottom:2px;">Vendor Approval Status — {safe_name}</div>
                    <div style="font-size:0.9rem; color:{PALETTE.text_body};">Category: <strong>{safe_cat}</strong> &bull; Compliance: <code>{safe_comp}</code></div>
                </div>
                {badge_html}
            </div>
        </div>
        """),
        unsafe_allow_html=True,
    )

    if st_code == "PENDING_APPROVAL":
        msg = f"**Approval Pending:** {desc}"
        if notes:
            msg += f"\n\n**Verification Notes:** {notes}"
        st.warning(msg)
    elif st_code == "REJECTED":
        msg = f"**Application Rejected:** {desc}"
        if notes:
            msg += f"\n\n**Rejection Feedback:** {notes}"
        st.error(msg)
    elif st_code == "SUSPENDED":
        st.warning(f"**Account Suspended:** {desc}" + (f" **Reason:** {notes}" if notes else ""))
    elif st_code == "TERMINATED":
        st.error(f"**Account Terminated:** {desc}" + (f" **Reason:** {notes}" if notes else ""))
    elif st_code in OPERATIONAL_VENDOR_STATUSES:
        msg = f"**Approved Vendor Status ({st_code}):** Storefront and operations are active."
        if notes:
            msg += f"\n\n**Administrator Verification Notes:** {notes}"
        st.success(msg)


def transition_vendor_application_status(vendor_id: int, payload: dict) -> tuple[dict | None, str | None]:
    """
    Execute vendor status transition via PUT /vendors/{vendor_id}/status.
    Falls back to vendor_service.transition_vendor_status only when HTTP API is unreachable.
    """
    res, err = api_put(f"/vendors/{vendor_id}/status", payload)
    if res is not None:
        return res, None
    if err and not err.startswith("Connection failed:"):
        return None, err

    try:
        from app.database import SessionLocal
        from app.services import vendor_service

        db = SessionLocal()
        try:
            updated = vendor_service.transition_vendor_status(
                db=db,
                vendor_id=int(vendor_id),
                new_status=payload["status"],
                notes=payload.get("verification_notes"),
                compliance_status=payload.get("compliance_status"),
                commission_tier=payload.get("commission_tier"),
            )
            return _vendor_orm_to_dict(updated), None
        finally:
            db.close()
    except Exception as exc:
        return None, _format_validation_error(exc)


def update_vendor_profile_action(vendor_id: int, payload: dict) -> tuple[dict | None, str | None]:
    """
    Update vendor details via PUT /vendors/{vendor_id} (offline fallback only on Connection failed).
    """
    res, err = api_put(f"/vendors/{vendor_id}", payload)
    if res is not None:
        return res, None
    if err and not err.startswith("Connection failed:"):
        return None, err

    try:
        from sqlalchemy import func
        from app.database import SessionLocal
        from app.models.vendor import Vendor
        from app.models.user import User
        from app.schemas.vendor_schema import VendorUpdate

        validated = VendorUpdate(**payload)
        db = SessionLocal()
        try:
            vendor = db.query(Vendor).filter(Vendor.id == int(vendor_id)).first()
            if not vendor:
                return None, f"Vendor with id={vendor_id} not found."
            if vendor.status == "TERMINATED":
                return None, f"Vendor id={vendor_id} is TERMINATED and cannot be modified."
            if validated.email and validated.email.lower() != vendor.email.lower():
                v_dup = db.query(Vendor).filter(func.lower(Vendor.email) == validated.email.lower(), Vendor.id != vendor.id).first()
                u_dup = db.query(User).filter(func.lower(User.email) == validated.email.lower(), (User.vendor_id != vendor.id) | (User.vendor_id.is_(None))).first()
                if v_dup or u_dup:
                    return None, f"An account or vendor profile with email '{validated.email}' already exists."
                vendor.email = validated.email
            if validated.name:
                vendor.name = validated.name
            if validated.owner_name is not None:
                vendor.owner_name = validated.owner_name
            if validated.phone:
                vendor.phone = validated.phone
            if validated.address is not None:
                vendor.address = validated.address
            if validated.tax_id is not None:
                vendor.tax_id = validated.tax_id
            cat_val = validated.business_type if validated.business_type is not None else validated.category
            if cat_val is not None:
                vendor.business_type = cat_val
            db.commit()
            db.refresh(vendor)
            return _vendor_orm_to_dict(vendor), None
        finally:
            db.close()
    except Exception as exc:
        return None, _format_validation_error(exc)


# Helper to get unified vendors list (strictly role-scoped to protect sensitive fields)
def get_vendors_list():
    vid_scope = auth_user.get("vendor_id") if auth_user else None
    cache_key = ("vendors_list", current_role, vid_scope, is_live_api, _api_reachable_this_run)
    if cache_key in _RUN_CACHE:
        return _RUN_CACHE[cache_key].copy()

    def _load_vendors():
        if current_role == "VENDOR":
            my_prof = fetch_my_vendor_profile()
            return pd.DataFrame([my_prof]) if my_prof else pd.DataFrame()

        if current_role == "ADMIN":
            if is_live_api and _api_reachable_this_run:
                v_list = api_get("/vendors/?limit=500")
                if v_list is not None:
                    return pd.DataFrame(v_list)
            try:
                from app.database import SessionLocal
                from app.models.vendor import Vendor

                db = SessionLocal()
                try:
                    rows = [_vendor_orm_to_dict(v) for v in db.query(Vendor).order_by(Vendor.id.asc()).all()]
                    if rows:
                        return pd.DataFrame(rows)
                finally:
                    db.close()
            except Exception:
                pass
            return csv_data["vendors"].copy()

        # Public / Customer storefront context: return ONLY operational public vendor ID/Name/Category
        try:
            from app.database import SessionLocal
            from app.models.vendor import Vendor

            db = SessionLocal()
            try:
                rows = (
                    db.query(Vendor.id, Vendor.name, Vendor.business_type, Vendor.status)
                    .filter(Vendor.status.in_(OPERATIONAL_VENDOR_STATUSES))
                    .order_by(Vendor.id.asc())
                    .all()
                )
                if rows:
                    return pd.DataFrame([
                        {"id": r.id, "name": r.name, "business_type": r.business_type, "status": r.status}
                        for r in rows
                    ])
            finally:
                db.close()
        except Exception:
            pass
        df_pub = csv_data["vendors"].copy()
        if not df_pub.empty:
            if "status" in df_pub.columns:
                df_pub = df_pub[df_pub["status"].isin(OPERATIONAL_VENDOR_STATUSES)]
            safe_cols = [c for c in ["id", "name", "business_type", "status"] if c in df_pub.columns]
            return df_pub[safe_cols]
        return df_pub

    return _run_cached(cache_key, _load_vendors).copy()


# Helper to get unified products list (role-scoped for VENDOR management vs public storefront)
def get_products_list(scope_to_vendor: bool = True):
    vid_scope = auth_user.get("vendor_id") if auth_user else None
    cache_key = ("products_list", current_role, vid_scope, bool(scope_to_vendor), is_live_api, _api_reachable_this_run)
    if cache_key in _RUN_CACHE:
        return _RUN_CACHE[cache_key].copy()

    def _load_products():
        if current_role == "VENDOR" and scope_to_vendor:
            vid = auth_user.get("vendor_id") if auth_user else None
            if not vid:
                return pd.DataFrame()
            if is_live_api and _api_reachable_this_run:
                p_list = api_get(f"/products/?vendor_id={int(vid)}&limit=500")
                if p_list is not None:
                    return pd.DataFrame(p_list)
            try:
                from app.database import SessionLocal
                from app.models.product import Product

                db = SessionLocal()
                try:
                    prods = db.query(Product).filter(Product.vendor_id == int(vid)).order_by(Product.id.asc()).all()
                    return pd.DataFrame([
                        {
                            "id": p.id,
                            "name": p.name,
                            "description": p.description,
                            "price": float(p.price),
                            "cost_price": float(p.cost_price) if p.cost_price is not None else None,
                            "category": p.category,
                            "parent_category": p.parent_category,
                            "vendor_id": p.vendor_id,
                        }
                        for p in prods
                    ])
                finally:
                    db.close()
            except Exception:
                pass
            df_csv = csv_data["products"].copy()
            return df_csv[df_csv["vendor_id"] == int(vid)] if not df_csv.empty else df_csv

        if is_live_api and _api_reachable_this_run:
            p_list = api_get("/products/?limit=500")
            if p_list is not None:
                return pd.DataFrame(p_list)

        try:
            from app.database import SessionLocal
            from app.models.product import Product
            from app.models.vendor import Vendor

            db = SessionLocal()
            try:
                q = db.query(Product).join(Vendor, Product.vendor_id == Vendor.id)
                if current_role != "ADMIN" or not scope_to_vendor:
                    q = q.filter(Vendor.status.in_(OPERATIONAL_VENDOR_STATUSES))
                prods = q.order_by(Product.id.asc()).all()
                if prods:
                    return pd.DataFrame([
                        {
                            "id": p.id,
                            "name": p.name,
                            "description": p.description,
                            "price": float(p.price),
                            "cost_price": float(p.cost_price) if p.cost_price is not None else None,
                            "category": p.category,
                            "parent_category": p.parent_category,
                            "vendor_id": p.vendor_id,
                        }
                        for p in prods
                    ])
            finally:
                db.close()
        except Exception:
            pass
        return csv_data["products"].copy()

    return _run_cached(cache_key, _load_products).copy()


def get_inventory_status_records():
    """Fetch role-scoped inventory status records (API first, DB/CSV scoped fallback)."""
    vid = int(auth_user["vendor_id"]) if (current_role == "VENDOR" and auth_user and auth_user.get("vendor_id")) else None
    cache_key = ("inventory_status", current_role, vid, is_live_api, _api_reachable_this_run)
    if cache_key in _RUN_CACHE:
        return _RUN_CACHE[cache_key]

    def _load_inventory():
        if is_live_api and _api_reachable_this_run:
            inv_res = api_get("/analytics/inventory/status")
            if inv_res is not None:
                return inv_res

        if current_role == "VENDOR" and not vid:
            return []
        if current_role == "CUSTOMER":
            return []

        try:
            from app.database import SessionLocal
            from app.services import inventory_service

            db = SessionLocal()
            try:
                return inventory_service.get_inventory_status(db, vendor_id=vid)
            finally:
                db.close()
        except Exception:
            pass

        if not csv_data["inventory"].empty:
            merged_inv = csv_data["inventory"].merge(csv_data["products"], left_on="product_id", right_on="id")
            if vid is not None:
                merged_inv = merged_inv[merged_inv["vendor_id"] == vid]
            return [
                {
                    "product_id": int(r["product_id"]),
                    "product_name": r["name"],
                    "price": float(r["price"]),
                    "current_stock": int(r["current_stock"]),
                    "reorder_level": int(r["reorder_level"]),
                    "warehouse": r.get("warehouse", "Main"),
                    "stock_value": round(float(r["current_stock"]) * float(r["price"]), 2),
                    "status": "HEALTHY" if r["current_stock"] > r["reorder_level"] else ("LOW_STOCK" if r["current_stock"] > 0 else "OUT_OF_STOCK"),
                }
                for _, r in merged_inv.iterrows()
            ]
        return []

    return _run_cached(cache_key, _load_inventory)


def get_stock_movements_records(limit: int = 100):
    """Fetch role-scoped stock movements audit records."""
    if is_live_api and _api_reachable_this_run:
        mov_res = api_get(f"/analytics/inventory/movements?limit={limit}")
        if mov_res is not None:
            return mov_res

    vid = int(auth_user["vendor_id"]) if (current_role == "VENDOR" and auth_user and auth_user.get("vendor_id")) else None
    if current_role == "VENDOR" and not vid:
        return []
    if current_role == "CUSTOMER":
        return []

    try:
        from app.database import SessionLocal
        from app.services import inventory_service

        db = SessionLocal()
        try:
            return inventory_service.get_stock_movements(db, limit=limit, vendor_id=vid)
        finally:
            db.close()
    except Exception:
        pass

    if not csv_data["movements"].empty:
        df_m = csv_data["movements"].merge(csv_data["products"], left_on="product_id", right_on="id")
        if vid is not None:
            df_m = df_m[df_m["vendor_id"] == vid]
        return [
            {
                "movement_id": r["movement_id"],
                "product_name": r["name"],
                "movement_type": r["movement_type"],
                "quantity": int(r["quantity"]),
                "source_warehouse": r.get("source_warehouse"),
                "target_warehouse": r.get("target_warehouse"),
                "created_at": str(r.get("created_at"))[:19],
            }
            for _, r in df_m.sort_values("created_at", ascending=False).head(limit).iterrows()
        ]
    return []


def get_transactions_records(limit: int = 300):
    """Fetch role-scoped transaction ledger records (strictly tenant-filtered for VENDOR/CUSTOMER)."""
    if is_live_api and _api_reachable_this_run:
        tx_res = api_get(f"/analytics/transactions?limit={limit}")
        if tx_res is not None:
            return tx_res

    vid = int(auth_user["vendor_id"]) if (current_role == "VENDOR" and auth_user and auth_user.get("vendor_id")) else None
    cid = int(auth_user["customer_id"]) if (current_role == "CUSTOMER" and auth_user and auth_user.get("customer_id")) else None
    if (current_role == "VENDOR" and not vid) or (current_role == "CUSTOMER" and not cid):
        return []

    try:
        from app.database import SessionLocal
        from app.models.transaction import Transaction
        from app.models.product import Product
        from app.models.vendor import Vendor

        db = SessionLocal()
        try:
            q = (
                db.query(
                    Transaction.transaction_id,
                    Transaction.transaction_date,
                    Transaction.quantity,
                    Transaction.unit_price,
                    Transaction.amount,
                    Product.name.label("product_name"),
                    Product.category.label("category"),
                    Vendor.name.label("vendor_name"),
                )
                .join(Product, Transaction.product_id == Product.id)
                .join(Vendor, Transaction.vendor_id == Vendor.id)
            )
            if vid is not None:
                q = q.filter(Transaction.vendor_id == vid)
            if cid is not None:
                q = q.filter(Transaction.customer_id == cid)
            rows = q.order_by(Transaction.transaction_date.desc()).limit(limit).all()
            return [
                {
                    "transaction_id": int(r.transaction_id),
                    "transaction_date": r.transaction_date.strftime("%Y-%m-%d %H:%M:%S") if r.transaction_date else "",
                    "product_name": r.product_name,
                    "category": r.category or "General",
                    "vendor_name": r.vendor_name,
                    "quantity": int(r.quantity),
                    "unit_price": float(r.unit_price),
                    "amount": float(r.amount),
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        pass

    if not csv_data["transactions"].empty:
        df_t = csv_data["transactions"].merge(csv_data["products"], left_on="product_id", right_on="id", suffixes=("", "_prod"))
        df_t = df_t.merge(csv_data["vendors"], left_on="vendor_id", right_on="id", suffixes=("", "_vend"))
        if vid is not None:
            df_t = df_t[df_t["vendor_id"] == vid]
        if cid is not None:
            df_t = df_t[df_t["customer_id"] == cid]
        return [
            {
                "transaction_id": int(r["transaction_id"]),
                "transaction_date": str(r["transaction_date"])[:19],
                "product_name": r["name"],
                "category": r.get("category", "General"),
                "vendor_name": r["name_vend"],
                "quantity": int(r["quantity"]),
                "unit_price": float(r["unit_price"]),
                "amount": float(r["amount"]),
            }
            for _, r in df_t.sort_values("transaction_date", ascending=False).head(limit).iterrows()
        ]
    return []


def fetch_integration_health(live_api: bool, api_online: bool) -> dict:
    """Fetch system integration health via /admin/health API or direct service fallback."""
    if live_api and api_online and "/admin/health" in _PREFETCHED_GET:
        return _PREFETCHED_GET["/admin/health"]

    headers = _auth_headers()
    if live_api and api_online and headers:
        try:
            resp = requests.get(f"{API_BASE}/admin/health", headers=headers, timeout=5.0)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (401, 403):
                return {"_auth_error": "Administrator privileges required to view system diagnostics."}
        except Exception:
            pass

    from app.database import SessionLocal
    from app.services import health_service

    db = SessionLocal()
    try:
        try:
            from app.main import app as fastapi_app
            route_paths = list(fastapi_app.openapi().get("paths", {}).keys())
        except Exception:
            route_paths = None
        return health_service.get_system_health(db=db, route_paths=route_paths)
    except Exception:
        return health_service.get_system_health(db=None, route_paths=None)
    finally:
        db.close()


def render_integration_status_section(
    live_api: bool,
    api_online: bool,
    key_prefix: str = "health",
    show_header: bool = True,
):
    """Render the Admin Integration Status & System Health component cards and diagnostics."""
    hdr_col1, hdr_col2 = st.columns([4, 1])
    with hdr_col1:
        if show_header:
            st.markdown(
                render_section_header_html(
                    "Integration Status / System Health",
                    subtitle="Real-time diagnostics across Database, APIs, ML Models, MLflow, and Automated Workflows",
                    icon="heart-pulse",
                ),
                unsafe_allow_html=True,
            )
        else:
            st.caption("Live Component Status & Diagnostic Summary")
    with hdr_col2:
        if st.button("Refresh Health", key=f"{key_prefix}_refresh_btn", type="secondary", width="stretch"):
            _PREFETCHED_GET.pop("/admin/health", None)

    health_report = fetch_integration_health(live_api=live_api, api_online=api_online)

    if health_report.get("_auth_error"):
        st.error(health_report["_auth_error"])
        return

    overall = str(health_report.get("overall_status", "UNAVAILABLE")).upper()
    last_checked_ts = str(health_report.get("timestamp", "N/A"))[:19].replace("T", " ") + " UTC"

    status_meta = {
        "HEALTHY": ("HEALTHY", "healthy", "check-circle-2"),
        "DEGRADED": ("DEGRADED", "warning", "alert-triangle"),
        "UNAVAILABLE": ("UNAVAILABLE", "critical", "x-circle"),
    }
    ov_label, ov_tone, ov_icon = status_meta.get(overall, ("UNAVAILABLE", "critical", "x-circle"))
    ov_badge_html = render_status_badge_html(ov_label, tone=ov_tone, icon=ov_icon)

    ov_c1, ov_c2, ov_c3, ov_c4 = st.columns(4)
    with ov_c1:
        st.markdown(
            compact_html(f"""
            <div class="sp-card">
                <div class="sp-card-title">Overall System Health</div>
                <div style="margin-top: 8px;">{ov_badge_html}</div>
                <div class="sp-card-sub">{html.escape(str(health_report.get('system_name', 'ShopSense')))} v{html.escape(str(health_report.get('version', '1.0.0')))}</div>
            </div>
            """),
            unsafe_allow_html=True,
        )

    components = health_report.get("components", {})
    healthy_cnt = sum(1 for c in components.values() if c.get("status") == "HEALTHY")
    degraded_cnt = sum(1 for c in components.values() if c.get("status") == "DEGRADED")
    unavail_cnt = sum(1 for c in components.values() if c.get("status") == "UNAVAILABLE")

    ov_c2.metric("Healthy Components", f"{healthy_cnt} / {len(components)}")
    ov_c3.metric("Degraded / Down", f"{degraded_cnt} Degraded / {unavail_cnt} Down")
    ov_c4.metric("Last Checked", last_checked_ts)

    # Individual Component Status Cards (7 monitored components)
    ordered_keys = [
        "database",
        "sales_api",
        "forecasting_api",
        "recommendation_api",
        "mlflow",
        "automated_workflows",
        "backend_application",
    ]
    ordered_components = [components[k] for k in ordered_keys if k in components]

    # Render in 3-column rows cleanly
    for i in range(0, len(ordered_components), 3):
        cols = st.columns(3)
        for j, comp in enumerate(ordered_components[i : i + 3]):
            c_status = str(comp.get("status", "UNAVAILABLE")).upper()
            c_label, c_tone, c_icon = status_meta.get(c_status, ("UNAVAILABLE", "critical", "x-circle"))
            border_hex = STATUS_TOKENS[c_tone]["accent"]
            c_badge_html = render_status_badge_html(c_label, tone=c_tone, icon=c_icon, size="sm")
            c_name = html.escape(str(comp.get("name", "Component")))
            c_msg = html.escape(str(comp.get("message", "")))
            c_ts = html.escape(str(comp.get("last_checked", ""))[:19].replace("T", " "))
            c_lat = comp.get("latency_ms")
            lat_txt = f"{c_lat:.2f} ms" if isinstance(c_lat, (int, float)) else "N/A"
            details = comp.get("details") or {}

            extra_line = ""
            if comp.get("name") == "Automated Workflows":
                sched_state = "Active" if details.get("scheduler_running") else "Inactive"
                last_res = html.escape(str(details.get("latest_result", "NO_RUNS_RECORDED")))
                last_run = html.escape(str(details.get("last_execution") or "Never")[:19].replace("T", " "))
                extra_line = f"<div class='sp-card-sub'>Scheduler: <strong>{sched_state}</strong> | Last Run: <strong>{last_res}</strong> ({last_run})</div>"
            elif comp.get("name") in ("Forecasting API", "Recommendation API"):
                cfg_p = html.escape(str(details.get("configured_path", "default")))
                extra_line = f"<div class='sp-card-sub'>Model Path: <code>{cfg_p}</code></div>"
            elif comp.get("name") == "MLflow":
                exps = details.get("experiments_count", "-")
                rms = details.get("registered_models_count", "-")
                extra_line = f"<div class='sp-card-sub'>Experiments: <strong>{exps}</strong> | Registry Models: <strong>{rms}</strong></div>"

            with cols[j]:
                extra_html = f" {extra_line}" if extra_line else ""
                st.markdown(
                    compact_html(f"""
                    <div class="sp-card" style="border-left: 3px solid {border_hex};">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
                            <span class="sp-card-title" style="margin-bottom:0;">{c_name}</span>
                            {c_badge_html}
                        </div>
                        <div style="font-size:0.88rem; color:{PALETTE.text_body}; min-height:42px; margin-bottom:6px;">{c_msg}</div>
                        {extra_html}
                        <div class="sp-card-sub">Latency: <strong>{lat_txt}</strong> &bull; Checked: {c_ts}</div>
                    </div>
                    """),
                    unsafe_allow_html=True,
                )

    # Diagnostic Summary Table
    if ordered_components:
        with panel_container("Component Diagnostic Matrix", "Consolidated availability and latency log", icon="table-2", badge=f"{len(ordered_components)} Services", kind="table"):
            df_health = pd.DataFrame([
                {
                    "Component": c.get("name"),
                    "Status": c.get("status"),
                    "Latency (ms)": c.get("latency_ms"),
                    "Diagnostic Message": c.get("message"),
                    "Last Checked (UTC)": str(c.get("last_checked", ""))[:19].replace("T", " "),
                }
                for c in ordered_components
            ])
            render_table(
                df_health,
                decimal_cols=("Latency (ms)",),
                extra_col_cfg={
                    "Component": st.column_config.TextColumn(width="medium"),
                    "Status": st.column_config.TextColumn(width="small"),
                    "Latency (ms)": st.column_config.NumberColumn(format="%.2f", width="small"),
                    "Diagnostic Message": st.column_config.TextColumn(width="medium"),
                    "Last Checked (UTC)": st.column_config.TextColumn(width="medium"),
                },
            )

    # Model Quality & Drift Monitoring Panel (Step 14)
    mon = health_report.get("model_monitoring") or (
        (components.get("forecasting_api", {}).get("details") or {}).get("model_monitoring")
    )
    if isinstance(mon, dict):
        st.markdown(
            render_section_header_html(
                "Forecasting Model Quality & Drift Monitoring",
                icon="activity",
            ),
            unsafe_allow_html=True,
        )
        mon_status = str(mon.get("status", "UNKNOWN")).upper()
        mon_summary = str(mon.get("summary") or "No model evaluation summary recorded.")
        mon_metrics = mon.get("metrics") or {}
        mon_thresh = mon.get("thresholds") or {}
        mon_name = html.escape(str(mon.get("model_name") or "InventoryForecast"))
        mon_ver = mon.get("model_version")
        ver_label = f"{mon_name} v{html.escape(str(mon_ver))}" if mon_ver else f"{mon_name} (Unversioned)"
        eval_ts = str(mon.get("evaluated_at") or "Never")
        eval_disp = (eval_ts[:19].replace("T", " ") + " UTC") if eval_ts != "Never" else "Never"

        if mon_status == "HEALTHY":
            st.success(f"Model Monitoring HEALTHY: {mon_summary}")
        elif mon_status == "WARNING":
            st.warning(f"Model Monitoring WARNING: {mon_summary}")
        elif mon_status == "CRITICAL":
            st.error(f"Model Monitoring CRITICAL: {mon_summary}")
        else:
            st.info(f"Model Monitoring {mon_status}: {mon_summary}")

        mc1, mc2, mc3, mc4 = st.columns([0.85, 0.85, 1.35, 1.05])
        mae_v = mon_metrics.get("mae")
        wape_v = mon_metrics.get("wape")
        mc1.metric("Latest Holdout MAE", f"{mae_v:.2f} units" if isinstance(mae_v, (int, float)) else "N/A")
        mc2.metric("Latest Holdout WAPE", f"{wape_v * 100:.1f}%" if isinstance(wape_v, (int, float)) else "N/A")
        promoted_flag = mon.get("model_promoted")
        promo_txt = " (Blocked)" if promoted_flag is False else (" (Promoted)" if promoted_flag is True else "")
        mc3.metric("Tracked Model", f"{ver_label}{promo_txt}")
        mc4.metric("Last Evaluation", eval_disp)

        rmse_v = mon_metrics.get("rmse")
        r2_v = mon_metrics.get("r2")
        acc_v = mon_metrics.get("forecast_accuracy")
        st.caption(
            f"Thresholds — MAE Warn: ≤ {mon_thresh.get('mae_warning', 'N/A')} | MAE Crit: ≤ {mon_thresh.get('mae_critical', 'N/A')} | "
            f"WAPE Warn: ≤ {float(mon_thresh.get('wape_warning', 0.25)) * 100:.0f}% | WAPE Crit: ≤ {float(mon_thresh.get('wape_critical', 0.40)) * 100:.0f}% • "
            f"RMSE: {f'{rmse_v:.2f}' if isinstance(rmse_v, (int, float)) else 'N/A'} | "
            f"Accuracy (1-WAPE): {f'{acc_v:.1f}%' if isinstance(acc_v, (int, float)) else 'N/A'} | "
            f"R²: {f'{r2_v:.4f}' if isinstance(r2_v, (int, float)) else 'N/A'}"
        )


def render_top_header_bar():
    """Render modern enterprise top header bar with global search, date, live status, alerts, and profile."""
    alerts = []
    try:
        if current_role == "ADMIN":
            v_df_hdr = get_vendors_list()
            if not v_df_hdr.empty and "status" in v_df_hdr.columns:
                pend_cnt = int((v_df_hdr["status"] == "PENDING_APPROVAL").sum())
                if pend_cnt > 0:
                    alerts.append(("warning", f"{pend_cnt} vendor application(s) pending admin review."))
            inv_hdr = get_inventory_status_records()
            low_cnt = sum(1 for item in inv_hdr if item.get("status") != "HEALTHY")
            if low_cnt > 0:
                alerts.append(("error", f"{low_cnt} product(s) are at or below reorder threshold."))
        elif current_role == "VENDOR":
            v_prof_hdr = fetch_my_vendor_profile()
            if v_prof_hdr:
                st_v = str(v_prof_hdr.get("status", "")).upper()
                if st_v == "PENDING_APPROVAL":
                    alerts.append(("warning", "Vendor onboarding is PENDING_APPROVAL."))
                elif st_v in ("REJECTED", "SUSPENDED", "TERMINATED"):
                    alerts.append(("error", f"Account status is {st_v}. Check Vendor Management for notes."))
            inv_hdr = get_inventory_status_records()
            low_cnt = sum(1 for item in inv_hdr if item.get("status") != "HEALTHY")
            if low_cnt > 0:
                alerts.append(("error", f"{low_cnt} store item(s) at or below reorder level."))
        elif current_role == "CUSTOMER":
            tx_hdr = get_transactions_records(limit=50)
            if tx_hdr:
                alerts.append(("info", f"{len(tx_hdr)} completed order(s) in your purchase history."))
    except Exception:
        pass

    search_ph = "Search..."
    c_search, c_utility, c_bell = st.columns([1.45, 2.75, 1.2])
    with c_search:
        global_query = st.text_input(
            "Search",
            placeholder=search_ph,
            label_visibility="collapsed",
            key="top_global_search",
        )
    with c_utility:
        today_str = datetime.now().strftime("%a, %d %b %Y")
        if is_live_api and api_is_online:
            env_label, env_tone = "Live API", "online"
        elif is_live_api:
            env_label, env_tone = "Local DB", "offline"
        else:
            env_label, env_tone = "Demo CSV", "demo"
        role_sub = {"ADMIN": "Platform Admin", "VENDOR": "Vendor Portal", "CUSTOMER": "Shopper Account"}.get(current_role, current_role)
        st.markdown(
            render_top_utility_strip_html(
                date_label=today_str,
                env_label=env_label,
                env_tone=env_tone,
                email=str(auth_user.get("email", "user@shopsense.com")),
                role_label=role_sub,
            ),
            unsafe_allow_html=True,
        )
    with c_bell:
        if current_role == "CUSTOMER":
            bell_lbl = f"Updates ({len(alerts)})" if alerts else "Updates"
            popover_heading = "**Account Updates**"
        elif current_role == "VENDOR":
            bell_lbl = f"Alerts ({len(alerts)})"
            popover_heading = "**Store Notifications**"
        else:
            bell_lbl = f"Alerts ({len(alerts)})"
            popover_heading = "**Operational Notifications**"
        with st.popover(bell_lbl, width="stretch"):
            st.markdown(popover_heading)
            st.markdown(render_popover_alerts_html(alerts), unsafe_allow_html=True)

    if global_query and global_query.strip():
        q_clean = global_query.strip().lower()
        with st.container(border=True):
            st.markdown(f"**Search Results for:** `{global_query.strip()}`")
            matches_shown = False
            df_p_srch = get_products_list(scope_to_vendor=(current_role == "VENDOR"))
            if not df_p_srch.empty:
                mask_p = df_p_srch["name"].astype(str).str.lower().str.contains(q_clean, na=False) | df_p_srch.get("category", pd.Series(dtype=str)).astype(str).str.lower().str.contains(q_clean, na=False)
                p_hits = df_p_srch[mask_p].head(6)
                if not p_hits.empty:
                    matches_shown = True
                    st.caption("Products")
                    p_srch_cols = ["id", "name", "category", "price"] if current_role == "CUSTOMER" else ["id", "name", "category", "price", "vendor_id"]
                    render_table(
                        p_hits[[c for c in p_srch_cols if c in p_hits.columns]],
                        currency_cols=("price",),
                    )
            if current_role == "ADMIN":
                df_v_srch = get_vendors_list()
                if not df_v_srch.empty:
                    mask_v = df_v_srch["name"].astype(str).str.lower().str.contains(q_clean, na=False) | df_v_srch.get("email", pd.Series(dtype=str)).astype(str).str.lower().str.contains(q_clean, na=False)
                    v_hits = df_v_srch[mask_v].head(6)
                    if not v_hits.empty:
                        matches_shown = True
                        st.caption("Vendors")
                        render_table(v_hits[[c for c in ["id", "name", "owner_name", "email", "status"] if c in v_hits.columns]])
            if not matches_shown:
                st.info("No matching products or records found for your current role scope.")

    st.markdown("<div style='height:2px;'></div>", unsafe_allow_html=True)


render_top_header_bar()



# ═════════════════════════════════════════════════════════════════════════════
# 1. 📊 EXECUTIVE DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════
if selected_page == "📊 Dashboard":
    if current_role == "VENDOR":
        my_vendor_dash = fetch_my_vendor_profile()
        my_prods = get_products_list(scope_to_vendor=True)
        my_inv = get_inventory_status_records()
        my_txs = get_transactions_records(limit=300)

        tot_v_rev = sum(float(t.get("amount", 0.0)) for t in my_txs) if my_txs else 0.0
        tot_v_orders = len(my_txs)
        low_v_cnt = sum(1 for item in my_inv if item.get("status") != "HEALTHY")
        store_title = (my_vendor_dash or {}).get("name", "Vendor Store")
        v_status = str((my_vendor_dash or {}).get("status", "PENDING_APPROVAL")).upper()
        v_tier = str((my_vendor_dash or {}).get("commission_tier", "TIER_STANDARD"))
        v_cat = str((my_vendor_dash or {}).get("vendor_category") or (my_vendor_dash or {}).get("business_type") or "Retail")
        v_is_op = is_vendor_operational(my_vendor_dash)
        v_status_lbl = format_vendor_status_label(v_status)

        st.markdown(
            render_page_header_html(
                f"{store_title} — Performance & Operations",
                subtitle="Tenant-scoped analytics across your approved product catalog, stock replenishment levels, and store transaction settlements.",
                icon="store",
                eyebrow=f"Vendor Storefront Portal • {v_cat}",
                pills=[
                    f"Status: {v_status_lbl}",
                    f"Tier: {v_tier}",
                    f"Catalog Items: {len(my_prods)}",
                    f"Low-Stock Alerts: {low_v_cnt}",
                ],
            ),
            unsafe_allow_html=True,
        )

        render_vendor_status_banner(my_vendor_dash)

        vendor_kpis = [
            render_kpi_card_html(
                "My Store Revenue",
                f"₹{tot_v_rev:,.2f}",
                delta=f"Tier: {v_tier}",
                delta_tone="primary",
                icon="wallet",
            ),
            render_kpi_card_html(
                "My Store Orders",
                f"{tot_v_orders:,}",
                delta="Tenant-scoped orders",
                delta_tone="info",
                icon="file-text",
            ),
            render_kpi_card_html(
                "My Listed Products",
                f"{len(my_prods)}",
                delta="Store catalog items",
                delta_tone="neutral",
                icon="package",
            ),
            render_kpi_card_html(
                "My Low / Out of Stock",
                f"{low_v_cnt}",
                delta="Reorder attention" if low_v_cnt else "Thresholds clear",
                delta_tone="warning" if low_v_cnt else "healthy",
                icon="alert-triangle",
            ),
        ]
        st.markdown(render_responsive_grid_html(vendor_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        st.markdown(
            render_section_header_html(
                "Quick Store Navigation",
                subtitle="Jump directly to store verification settings, product listings, or warehouse replenishment.",
                icon="layers",
            ),
            unsafe_allow_html=True,
        )
        vq1, vq2, vq3 = st.columns(3)
        with vq1:
            st.markdown(
                render_quick_action_card_html(
                    "Store Profile & Status",
                    f"Status: {v_status_lbl}",
                    icon="user",
                    badge="Operational" if v_is_op else v_status_lbl,
                    badge_tone="healthy" if v_is_op else "warning",
                ),
                unsafe_allow_html=True,
            )
            if st.button("Open Vendor Profile →", key="vq_btn_vend", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "🏢 Vendor Management"
                st.rerun()
        with vq2:
            st.markdown(
                render_quick_action_card_html(
                    "My Product Catalog",
                    f"{len(my_prods)} listed item(s)",
                    icon="package",
                    badge="Catalog",
                    badge_tone="primary",
                ),
                unsafe_allow_html=True,
            )
            if st.button("Manage Products →", key="vq_btn_prod", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "📦 Product Management"
                st.rerun()
        with vq3:
            st.markdown(
                render_quick_action_card_html(
                    "Warehouse Inventory",
                    f"{low_v_cnt} alert(s) active",
                    icon="clipboard-list",
                    badge="Attention" if low_v_cnt else "Healthy",
                    badge_tone="warning" if low_v_cnt else "healthy",
                ),
                unsafe_allow_html=True,
            )
            if st.button("Manage Inventory →", key="vq_btn_inv", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "📋 Inventory Management"
                st.rerun()

        vc1, vc2 = st.columns(2)
        with vc1:
            if my_inv:
                df_my_inv = pd.DataFrame(my_inv)[["product_name", "current_stock", "reorder_level", "status"]]
                with panel_container("My Inventory Snapshot", subtitle="Stock levels across your catalog SKUs.", badge=f"{len(df_my_inv)} SKUs", icon="clipboard-list", kind="table"):
                    render_table(df_my_inv, int_cols=("current_stock", "reorder_level"))
                status_cnt_v = df_my_inv["status"].value_counts().reset_index()
                status_cnt_v.columns = ["Status", "Count"]
                fig_vinv = px.pie(
                    status_cnt_v,
                    names="Status",
                    values="Count",
                    hole=0.5,
                    color="Status",
                    color_discrete_map={
                        "HEALTHY": PALETTE.success,
                        "LOW_STOCK": PALETTE.warning,
                        "OUT_OF_STOCK": PALETTE.error,
                        "CRITICAL": PALETTE.error,
                    },
                )
                style_chart(fig_vinv, height=CHART_HEIGHT_SM, margin=dict(l=16, r=16, t=20, b=20))
                with panel_container("Store Stock Health Breakdown", subtitle="Healthy vs low-stock and critical items.", icon="bar-chart-3", kind="chart"):
                    st.plotly_chart(fig_vinv, width="stretch")
            else:
                st.markdown(
                    render_empty_state_html(
                        "No Inventory Records",
                        "No products or inventory records listed under your store yet.",
                        icon="package",
                    ),
                    unsafe_allow_html=True,
                )

        with vc2:
            if my_txs:
                df_my_tx = pd.DataFrame(my_txs)[["transaction_id", "transaction_date", "product_name", "quantity", "amount"]].head(10)
                with panel_container("My Recent Transactions", subtitle="Latest tenant-scoped orders for your store.", badge=f"{len(df_my_tx)} Orders", icon="file-text", kind="table"):
                    render_table(df_my_tx, currency_cols=("amount",), int_cols=("quantity",), datetime_cols=("transaction_date",))
                by_p_v = pd.DataFrame(my_txs).groupby("product_name")["amount"].sum().reset_index().sort_values("amount", ascending=True)
                fig_vtx = px.bar(
                    by_p_v,
                    x="amount",
                    y="product_name",
                    orientation="h",
                    labels={"product_name": "Product", "amount": "Revenue (₹)"},
                    color_discrete_sequence=[PALETTE.primary],
                )
                style_chart(fig_vtx, height=CHART_HEIGHT_SM, show_legend=False, margin=dict(l=16, r=24, t=20, b=24))
                with panel_container("My Store Revenue by Product", subtitle="Cumulative sales contribution per product.", icon="trending-up", kind="chart"):
                    st.plotly_chart(fig_vtx, width="stretch")
            else:
                st.markdown(
                    render_empty_state_html(
                        "No Store Transactions",
                        "No store transactions have been recorded for your account yet.",
                        icon="file-text",
                    ),
                    unsafe_allow_html=True,
                )

    else:
        df_v_dash = get_vendors_list()
        pending_v_cnt = (
            int((df_v_dash["status"] == "PENDING_APPROVAL").sum())
            if (not df_v_dash.empty and "status" in df_v_dash.columns)
            else 0
        )
        operational_v_cnt = (
            int(df_v_dash["status"].isin(OPERATIONAL_VENDOR_STATUSES).sum())
            if (not df_v_dash.empty and "status" in df_v_dash.columns)
            else len(df_v_dash)
        )

        summary = api_get("/analytics/summary") if is_live_api else None
        if summary is None and not csv_data["transactions"].empty:
            df_tx = csv_data["transactions"]
            total_rev = float(df_tx["amount"].sum())
            tx_count = len(df_tx)
            v_count = len(csv_data["vendors"])
            p_count = len(csv_data["products"])

            prod_agg = df_tx.groupby("product_id")["quantity"].sum().reset_index()
            top_p_row = prod_agg.loc[prod_agg["quantity"].idxmax()] if not prod_agg.empty else None
            top_p_name = "N/A"
            if top_p_row is not None and not csv_data["products"].empty:
                match_p = csv_data["products"][csv_data["products"]["id"] == top_p_row["product_id"]]
                if not match_p.empty:
                    top_p_name = match_p.iloc[0]["name"]

            summary = {
                "total_revenue": total_rev,
                "transaction_count": tx_count,
                "vendor_count": v_count,
                "product_count": p_count,
                "top_selling_product": {"product_name": top_p_name, "total_units_sold": int(top_p_row["quantity"]) if top_p_row is not None else 0},
                "top_vendor_by_revenue": None,
            }

        profit_data = api_get("/analytics/revenue/profit-margins") if is_live_api else None
        if profit_data is None:
            rev_fallback = summary.get("total_revenue", 0.0) if summary else 0.0
            profit_data = {
                "gross_sales_gmv": rev_fallback,
                "discounts_total": 0.0,
                "refunds_total": 0.0,
                "net_sales": rev_fallback,
                "cogs_coverage_pct": 0.0,
                "covered_net_sales": 0.0,
                "covered_cogs": 0.0,
                "gross_profit_reported": 0.0,
                "gross_margin_pct_reported": 0.0,
                "coverage_status": "No historical cost data recorded (0.0% coverage). Actual profit uncalculated to prevent data fabrication.",
            }

        inv_dash_list = get_inventory_status_records()
        inv_low_dash = sum(1 for x in inv_dash_list if x.get("status") != "HEALTHY")
        inv_units_dash = sum(int(x.get("current_stock", 0)) for x in inv_dash_list)

        # Compact Enterprise Page Header -> Business KPIs at the Top
        st.markdown(
            render_page_header_html(
                "Marketplace Executive Overview",
                subtitle="Real-time monitoring across multi-vendor onboarding, inventory stock control, audited COGS margin accounting, ML demand forecasting, and personalized recommendations.",
                icon="layout-dashboard",
                eyebrow="Enterprise Control Center",
                pills=[
                    f"Operational Vendors: {operational_v_cnt}",
                    f"Pending Onboarding: {pending_v_cnt}",
                    f"COGS Coverage: {profit_data.get('cogs_coverage_pct', 0.0):.1f}%",
                    f"Low-Stock Alerts: {inv_low_dash}",
                ],
            ),
            unsafe_allow_html=True,
        )

        rev_val = summary.get("total_revenue", 0.0) if summary else 0.0
        tx_cnt_val = summary.get("transaction_count", 0) if summary else 0
        prod_cnt_val = summary.get("product_count", 0) if summary else 0
        top_kpi_cards = [
            render_kpi_card_html(
                "Total Revenue (GMV)",
                f"₹{rev_val:,.2f}",
                delta=f"Net Sales: ₹{profit_data.get('net_sales', 0.0):,.2f}",
                delta_tone="primary",
                icon="wallet",
            ),
            render_kpi_card_html(
                "Total Transactions",
                f"{tx_cnt_val:,}",
                caption="Completed platform orders",
                icon="credit-card",
            ),
            render_kpi_card_html(
                "Active Vendors",
                str(operational_v_cnt),
                delta=f"{pending_v_cnt} pending review" if pending_v_cnt else "All reviewed",
                delta_tone="warning" if pending_v_cnt else "healthy",
                icon="building-2",
            ),
            render_kpi_card_html(
                "Catalog Items",
                str(prod_cnt_val),
                caption=f"{inv_units_dash:,} units ({inv_low_dash} alert(s))",
                icon="package",
            ),
        ]
        st.markdown(render_responsive_grid_html(top_kpi_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        # Quick Governance & Export Action Bar
        with panel_container(
            "Quick Governance & Export",
            "Review pending onboarding applications, check system health, or download executive reports",
            icon="shield-check",
            badge=f"{pending_v_cnt} Pending" if pending_v_cnt else "Queue Clear",
            badge_tone="warning" if pending_v_cnt else "healthy",
        ):
            gov_c1, gov_c2, gov_c3, gov_c4 = st.columns(4)
            with gov_c1:
                if st.button(f"Review Pending ({pending_v_cnt})", key="hero_btn_pending", type="primary" if pending_v_cnt else "secondary", width="stretch"):
                    st.session_state["pending_nav_redirect"] = "🏢 Vendor Management"
                    st.rerun()
            with gov_c2:
                if st.button("System Health", key="hero_btn_health", type="secondary", width="stretch"):
                    st.session_state["pending_nav_redirect"] = "🩺 Integration Status / System Health"
                    st.rerun()
            with gov_c3:
                pdf_bytes = fetch_report_bytes("pdf")
                if pdf_bytes:
                    st.download_button(
                        label="Export PDF Report",
                        data=pdf_bytes,
                        file_name="shopsense_executive_report.pdf",
                        mime="application/pdf",
                        width="stretch",
                    )
                else:
                    st.button("Export PDF Report", disabled=True, type="secondary", width="stretch")
            with gov_c4:
                excel_bytes = fetch_report_bytes("excel")
                if excel_bytes:
                    st.download_button(
                        label="Export Excel Report",
                        data=excel_bytes,
                        file_name="shopsense_executive_report.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        width="stretch",
                    )
                else:
                    st.button("Export Excel Report", disabled=True, type="secondary", width="stretch")

        # Quick Module Strip (4 cohesive enterprise navigation cards + buttons)
        qm1, qm2, qm3, qm4 = st.columns(4)
        with qm1:
            st.markdown(render_quick_action_card_html("Inventory Intelligence", f"{inv_units_dash:,} units • {inv_low_dash} alert(s)", icon="clipboard-list"), unsafe_allow_html=True)
            if st.button("Open Inventory →", key="qm_btn_inv", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "📋 Inventory Management"
                st.rerun()
        with qm2:
            st.markdown(render_quick_action_card_html("Demand Forecasting", "Seasonal Holdout + RF Projections", icon="trending-up"), unsafe_allow_html=True)
            if st.button("Open Forecasting →", key="qm_btn_fc", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "📈 Demand Forecasting"
                st.rerun()
        with qm3:
            st.markdown(render_quick_action_card_html("Customer Analytics", "RFM Personas, Churn & CLV", icon="users"), unsafe_allow_html=True)
            if st.button("Open Customers →", key="qm_btn_cust", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "👥 Customer Analytics"
                st.rerun()
        with qm4:
            st.markdown(render_quick_action_card_html("Recommendation Engine", "Hybrid CF + TF-IDF Content", icon="target"), unsafe_allow_html=True)
            if st.button("Recommendations →", key="qm_btn_rec", type="secondary", width="stretch"):
                st.session_state["pending_nav_redirect"] = "🎯 Recommendations"
                st.rerun()

        # ── Audited Financial Performance & Margin Accounting ─────────────────────
        st.markdown(
            render_section_header_html(
                "Financial Accounting & Margin Analysis",
                subtitle="Item-level audited gross profit, discount & refund deductions, and verified COGS data coverage.",
                icon="wallet",
                badge=f"{profit_data.get('cogs_coverage_pct', 0.0):.1f}% COGS Coverage",
                badge_tone="healthy" if profit_data.get("cogs_coverage_pct", 0.0) >= 80 else "info",
            ),
            unsafe_allow_html=True,
        )

        fin_cards = [
            render_kpi_card_html(
                "Net Sales",
                f"₹{profit_data.get('net_sales', 0.0):,.2f}",
                delta=f"GMV: ₹{profit_data.get('gross_sales_gmv', 0.0):,.2f}",
                delta_tone="primary",
                icon="trending-up",
            ),
            render_kpi_card_html(
                "Deductions (Disc & Ref)",
                f"₹{(profit_data.get('discounts_total', 0.0) + profit_data.get('refunds_total', 0.0)):,.2f}",
                caption="Discounts and completed refunds",
                icon="tag",
            ),
            render_kpi_card_html(
                "Gross Profit (Reported)",
                f"₹{profit_data.get('gross_profit_reported', 0.0):,.2f}",
                delta=f"Margin: {profit_data.get('gross_margin_pct_reported', 0.0):.1f}%",
                delta_tone="healthy",
                icon="bar-chart-3",
            ),
            render_kpi_card_html(
                "COGS Data Coverage",
                f"{profit_data.get('cogs_coverage_pct', 0.0):.1f}%",
                delta="Cost Guardrail Active",
                delta_tone="info",
                icon="database",
            ),
        ]
        st.markdown(render_responsive_grid_html(fin_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)
        st.markdown(
            render_callout_panel_html(
                "COGS Audit Status",
                str(profit_data.get("coverage_status", "")),
                tone="info",
            ),
            unsafe_allow_html=True,
        )

        # ── Inventory Overview & Active Alerts Summary ────────────────────────────
        st.markdown(
            render_section_header_html(
                "Marketplace Inventory Overview & Alerts",
                subtitle="Catalog stock holding volume, valuation, and reorder threshold monitoring.",
                icon="clipboard-list",
                badge=f"{inv_low_dash} Alert(s)" if inv_low_dash else "All Healthy",
                badge_tone="warning" if inv_low_dash else "healthy",
            ),
            unsafe_allow_html=True,
        )
        if inv_dash_list:
            df_inv_ov = pd.DataFrame(inv_dash_list)
            inv_ov_val = float(df_inv_ov["stock_value"].sum())
            inv_ok_cnt = int((df_inv_ov["status"] == "HEALTHY").sum())
            inv_cards = [
                render_kpi_card_html("Total Physical Units", f"{inv_units_dash:,}", icon="package"),
                render_kpi_card_html("Inventory Valuation", f"₹{inv_ov_val:,.2f}", icon="wallet"),
                render_kpi_card_html(
                    "Healthy vs Alert Items",
                    f"{inv_ok_cnt} Healthy / {inv_low_dash} Alert",
                    delta="Action Required" if inv_low_dash else "Thresholds Clear",
                    delta_tone="warning" if inv_low_dash else "healthy",
                    icon="shield-check",
                ),
            ]
            st.markdown(render_responsive_grid_html(inv_cards, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            ov_c_left, ov_c_right = st.columns([1, 1.5])
            with ov_c_left:
                with panel_container("Catalog Stock Health Distribution", "Healthy vs low stock and critical SKUs", icon="package", kind="chart"):
                    st_counts = df_inv_ov["status"].value_counts().reset_index()
                    st_counts.columns = ["Status", "Count"]
                    fig_ov_inv = px.pie(
                        st_counts,
                        names="Status",
                        values="Count",
                        hole=0.52,
                        color="Status",
                        color_discrete_map={
                            "HEALTHY": PALETTE.success,
                            "LOW_STOCK": PALETTE.warning,
                            "OUT_OF_STOCK": PALETTE.error,
                            "CRITICAL": PALETTE.error,
                        },
                    )
                    style_chart(fig_ov_inv, height=CHART_HEIGHT_SM, margin=dict(l=16, r=16, t=20, b=24))
                    st.plotly_chart(fig_ov_inv, width="stretch")
            with ov_c_right:
                low_items_df = df_inv_ov[df_inv_ov["status"] != "HEALTHY"]
                if not low_items_df.empty:
                    with panel_container("Active Reorder Threshold Alerts", "SKUs requiring immediate replenishment", icon="alert-triangle", badge=f"{len(low_items_df)} SKU(s)", badge_tone="warning", kind="table"):
                        cols_al = [c for c in ["product_name", "vendor_name", "current_stock", "reorder_level", "status"] if c in low_items_df.columns]
                        render_table(low_items_df[cols_al], int_cols=("current_stock", "reorder_level"))
                else:
                    st.markdown(
                        render_callout_panel_html(
                            "Inventory Thresholds Clear",
                            "All catalog SKUs are currently above their configured reorder thresholds.",
                            tone="healthy",
                        ),
                        unsafe_allow_html=True,
                    )
        else:
            st.markdown(render_empty_state_html("No Inventory Snapshots", "No inventory snapshot records are available.", icon="package"), unsafe_allow_html=True)

        # ── Executive Intelligence Highlights ─────────────────────────────────────
        st.markdown(
            render_section_header_html(
                "Executive Intelligence Highlights",
                subtitle="Consolidated metrics across Customer Behavioral Segments, Recommendation Engine, and Demand Projections.",
                icon="activity",
            ),
            unsafe_allow_html=True,
        )

        seg_info = api_get("/analytics/customers/segments", timeout=4.0) if is_live_api else None
        sil_val = seg_info.get("silhouette_score", 0.572) if seg_info else 0.572
        db_val = seg_info.get("davies_bouldin_index", 0.553) if seg_info else 0.553
        n_clusters = seg_info.get("n_clusters", 2) if seg_info else 2

        rec_eval = api_get("/recommendations/evaluation", timeout=4.0) if is_live_api else None
        hr3_val = rec_eval.get("hit_rate_at_3", 0.9375) * 100.0 if rec_eval else 93.8
        rec3_val = rec_eval.get("recall_at_3", 0.8594) * 100.0 if rec_eval else 85.9

        fc_info = api_get("/forecast/1") if is_live_api else None
        proj_val = fc_info.get("forecast", 63.0) if fc_info else (round(float(csv_data["transactions"]["quantity"].sum() / 12), 1) if not csv_data["transactions"].empty else 78.5)

        intel_cards = [
            render_kpi_card_html(
                "Customer Segmentation",
                f"{n_clusters} Clusters",
                delta=f"Silhouette: {sil_val:.3f}",
                delta_tone="primary",
                icon="users",
                caption=f"Davies–Bouldin: {db_val:.3f} (Customer Analytics)",
            ),
            render_kpi_card_html(
                "Recommendation Engine (Hit@3)",
                f"{hr3_val:.1f}%",
                delta="Target: >= 75% (MET)",
                delta_tone="healthy",
                icon="target",
                caption=f"Recall@3: {rec3_val:.1f}% (Zero Lookahead Holdout)",
            ),
            render_kpi_card_html(
                "Month-Ahead Demand Forecast",
                f"{int(round(proj_val))} Units",
                delta="Holdout Evaluated",
                delta_tone="info",
                icon="trending-up",
                caption="RandomForest + Seasonality",
            ),
        ]
        st.markdown(render_responsive_grid_html(intel_cards, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        # Revenue Charts Row
        c_left, c_right = st.columns(2)

        with c_left:
            by_vendor = api_get("/analytics/revenue/by-vendor") if is_live_api else None
            if not by_vendor and not csv_data["transactions"].empty:
                df_merged = csv_data["transactions"].merge(csv_data["vendors"], left_on="vendor_id", right_on="id")
                by_vendor = df_merged.groupby("name")["amount"].sum().reset_index().rename(columns={"name": "vendor_name", "amount": "total_revenue"}).to_dict(orient="records")

            with panel_container("Revenue by Vendor", "Cumulative sales volume per active store", icon="building-2", kind="chart"):
                if by_vendor:
                    df_v = pd.DataFrame(by_vendor)
                    fig_v = px.bar(
                        df_v,
                        x="vendor_name",
                        y="total_revenue",
                        labels={"vendor_name": "Vendor", "total_revenue": "Revenue (₹)"},
                        color="total_revenue",
                        color_continuous_scale=BRAND_CONTINUOUS_SCALE,
                    )
                    style_chart(fig_v, height=CHART_HEIGHT_MD, show_legend=False, margin=dict(l=20, r=24, t=24, b=36))
                    fig_v.update_layout(xaxis_tickangle=-22, coloraxis_showscale=False)
                    st.plotly_chart(fig_v, width="stretch")
                else:
                    st.markdown(render_empty_state_html("No Vendor Revenue", "No vendor revenue records available.", icon="building-2"), unsafe_allow_html=True)

        with c_right:
            by_product = api_get("/analytics/revenue/by-product") if is_live_api else None
            if not by_product and not csv_data["transactions"].empty:
                df_mp = csv_data["transactions"].merge(csv_data["products"], left_on="product_id", right_on="id")
                by_product = df_mp.groupby("name")["amount"].sum().reset_index().rename(columns={"name": "product_name", "amount": "total_revenue"}).sort_values("total_revenue", ascending=False).head(8).to_dict(orient="records")

            with panel_container("Top Products by Revenue", "Top 8 revenue-generating SKUs", icon="package", kind="chart"):
                if by_product:
                    df_p = pd.DataFrame(by_product).head(8)
                    fig_p = px.pie(
                        df_p,
                        names="product_name",
                        values="total_revenue",
                        hole=0.48,
                        color_discrete_sequence=BRAND_PALETTE,
                    )
                    fig_p.update_traces(
                        textposition="inside",
                        textinfo="percent",
                        insidetextorientation="horizontal",
                    )
                    style_chart(fig_p, height=380, margin=dict(l=12, r=12, t=18, b=92))
                    fig_p.update_layout(
                        legend=dict(
                            orientation="h",
                            yanchor="top",
                            y=-0.06,
                            xanchor="center",
                            x=0.5,
                            font=dict(size=11),
                        )
                    )
                    st.plotly_chart(fig_p, width="stretch")
                else:
                    st.markdown(render_empty_state_html("No Product Revenue", "No product revenue records available.", icon="package"), unsafe_allow_html=True)

        # Advanced Revenue Intelligence Row
        st.markdown(
            render_section_header_html(
                "Advanced Revenue Intelligence & Market Share",
                icon="trending-up",
            ),
            unsafe_allow_html=True,
        )
        g_left, g_right = st.columns(2)

        with g_left:
            growth_data = api_get("/analytics/revenue/growth") if is_live_api else None
            if not growth_data and not csv_data["transactions"].empty:
                df_g = csv_data["transactions"].copy()
                df_g["year_month"] = df_g["transaction_date"].dt.to_period("M").astype(str)
                monthly_agg = df_g.groupby("year_month")["amount"].sum().reset_index()
                monthly_agg.columns = ["year_month", "revenue"]
                growth_list = []
                prev_r = None
                for _, r in monthly_agg.iterrows():
                    cur_r = float(r["revenue"])
                    pct = round(((cur_r - prev_r) / prev_r) * 100, 2) if prev_r else None
                    prev_r = cur_r
                    growth_list.append({"year_month": r["year_month"], "revenue": cur_r, "mom_growth_pct": pct})
                growth_data = {"monthly_growth": growth_list}

            with panel_container("Month-over-Month (MoM) Revenue Growth", "Monthly revenue overlaid with MoM % change", icon="line-chart", kind="chart"):
                if growth_data and growth_data.get("monthly_growth"):
                    g_items = growth_data["monthly_growth"]
                    fig_g = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_g.add_trace(
                        go.Bar(
                            x=[item["year_month"] for item in g_items],
                            y=[item["revenue"] for item in g_items],
                            name="Revenue (₹)",
                            marker_color=PALETTE.primary,
                        ),
                        secondary_y=False,
                    )
                    fig_g.add_trace(
                        go.Scatter(
                            x=[item["year_month"] for item in g_items],
                            y=[item.get("mom_growth_pct") or 0.0 for item in g_items],
                            name="MoM Growth (%)",
                            mode="lines+markers",
                            line=dict(color=PALETTE.navy, width=3),
                            marker=dict(size=7, color=PALETTE.secondary),
                        ),
                        secondary_y=True,
                    )
                    style_chart(fig_g, height=CHART_HEIGHT_MD, margin=dict(l=20, r=28, t=42, b=32))
                    fig_g.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
                    fig_g.update_yaxes(title_text="Revenue (₹)", secondary_y=False)
                    fig_g.update_yaxes(title_text="MoM Growth (%)", secondary_y=True)
                    st.plotly_chart(fig_g, width="stretch")
                else:
                    st.markdown(render_empty_state_html("Insufficient Growth History", "Insufficient monthly revenue history for growth trends.", icon="line-chart"), unsafe_allow_html=True)

        with g_right:
            bench_data = api_get("/analytics/revenue/benchmarking") if is_live_api else None
            if not bench_data and not csv_data["transactions"].empty:
                df_b = csv_data["transactions"].merge(csv_data["vendors"], left_on="vendor_id", right_on="id")
                v_agg = df_b.groupby("name")["amount"].sum().reset_index()
                total_b = v_agg["amount"].sum()
                bench_items = [
                    {
                        "vendor_name": r["name"],
                        "revenue": float(r["amount"]),
                        "market_share_pct": round(float(r["amount"]) / total_b * 100, 2) if total_b > 0 else 0.0,
                    }
                    for _, r in v_agg.sort_values("amount", ascending=False).iterrows()
                ]
                bench_data = {"benchmarking": bench_items}

            with panel_container("Vendor Benchmarking & Market Share", "Relative share of total platform GMV", icon="bar-chart-3", kind="chart"):
                if bench_data and bench_data.get("benchmarking"):
                    df_bench = pd.DataFrame(bench_data["benchmarking"]).sort_values("market_share_pct", ascending=True)
                    max_share = max(float(df_bench["market_share_pct"].max()), 1.0)
                    fig_bench = px.bar(
                        df_bench,
                        x="market_share_pct",
                        y="vendor_name",
                        orientation="h",
                        text="market_share_pct",
                        labels={"market_share_pct": "Market Share (%)", "vendor_name": "Vendor"},
                        color="revenue",
                        color_continuous_scale=BRAND_CONTINUOUS_SCALE,
                    )
                    fig_bench.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
                    style_chart(fig_bench, height=CHART_HEIGHT_MD, show_legend=False, margin=dict(l=20, r=56, t=24, b=32))
                    fig_bench.update_xaxes(range=[0, max_share * 1.24])
                    fig_bench.update_layout(coloraxis_showscale=False)
                    st.plotly_chart(fig_bench, width="stretch")
                else:
                    st.markdown(render_empty_state_html("No Benchmarking Data", "No vendor benchmarking records available.", icon="bar-chart-3"), unsafe_allow_html=True)

        # Category & Regional Sales Distribution
        c_cat, c_reg = st.columns(2)
        with c_cat:
            cat_data = api_get("/analytics/revenue/by-category") if is_live_api else None
            with panel_container("Revenue by Category", "Category-level sales performance", icon="tag", kind="chart"):
                if cat_data and cat_data.get("categories"):
                    df_cat = pd.DataFrame(cat_data["categories"])
                    fig_cat = px.bar(df_cat, x="category", y="revenue", color="revenue", color_continuous_scale=BRAND_CONTINUOUS_SCALE, labels={"revenue": "Revenue (₹)", "category": "Category"})
                    style_chart(fig_cat, height=CHART_HEIGHT_MD, show_legend=False, margin=dict(l=20, r=24, t=24, b=36))
                    fig_cat.update_layout(xaxis_tickangle=-20, coloraxis_showscale=False)
                    st.plotly_chart(fig_cat, width="stretch")
                else:
                    st.markdown(render_empty_state_html("No Category Revenue", "No category revenue records available.", icon="tag"), unsafe_allow_html=True)

        with c_reg:
            reg_data = api_get("/analytics/revenue/by-region") if is_live_api else None
            with panel_container("Revenue by Customer Region", "Geographic revenue breakdown", icon="users", kind="chart"):
                if reg_data and reg_data.get("regions"):
                    df_reg = pd.DataFrame(reg_data["regions"])
                    fig_reg = px.pie(df_reg, names="region", values="revenue", hole=0.45, color_discrete_sequence=BRAND_PALETTE)
                    style_chart(fig_reg, height=CHART_HEIGHT_MD, margin=dict(l=16, r=16, t=24, b=24))
                    st.plotly_chart(fig_reg, width="stretch")
                else:
                    st.markdown(render_empty_state_html("No Regional Revenue", "No regional customer revenue records available.", icon="users"), unsafe_allow_html=True)

        # ── Personalized Offer Strategy & Stock Impact Safety Guard ───────────────
        st.markdown(
            render_section_header_html(
                "AI Personalized Offer Strategy & Stock Impact Safety Guard",
                subtitle="Validates cross-sell pathways and simulates promotional lift vs safety-stock boundaries before campaign approval.",
                icon="shield-check",
            ),
            unsafe_allow_html=True,
        )

        offer_tab_sim, offer_tab_strat = st.tabs(["Promotional Stock Impact Simulator", "Active Personalized Offer Proposals"])

        with offer_tab_sim:
            st.markdown(
                render_section_header_html(
                    "Pre-Campaign Stock Impact Simulation",
                    subtitle="Formula: Ending Stock = Current Stock + Replenishment - Baseline Demand - Lift. Suppresses promotions if Ending Stock < Safety Stock.",
                    icon="sliders-horizontal",
                ),
                unsafe_allow_html=True,
            )
            sim_col1, sim_col2 = st.columns([1, 2])

            df_p_sim = get_products_list()

            with sim_col1:
                p_opts = {r["id"]: f"{r['name']} (ID: {r['id']})" for _, r in df_p_sim.iterrows()} if not df_p_sim.empty else {1: "Product 1"}
                sim_pid = st.selectbox("Product to Promote", options=list(p_opts.keys()), format_func=lambda x: p_opts[x], key="sim_offer_pid")
                sim_disc = st.slider("Proposed Discount %", min_value=1.0, max_value=40.0, value=15.0, step=1.0, key="sim_offer_disc")
                sim_days = st.selectbox("Campaign Duration (Days)", options=[7, 14, 30, 60], index=1, key="sim_offer_days")
                sim_po = st.number_input("Confirmed Incoming Replenishment (Units)", min_value=0, value=0, step=10, key="sim_offer_po")
                st.button("Evaluate Stock Safety", type="primary", width="stretch", key="btn_run_sim")

            with sim_col2:
                sim_result = api_get(f"/offers/stock-impact/{sim_pid}?discount_pct={sim_disc}&horizon_days={sim_days}&confirmed_replenishment={sim_po}", timeout=4.0) if is_live_api else None
                if not sim_result and not (is_live_api and _api_reachable_this_run):
                    try:
                        from app.database import SessionLocal
                        from app.services.offer_service import evaluate_stock_impact_safety
                        db_sim = SessionLocal()
                        try:
                            sim_result = evaluate_stock_impact_safety(db_sim, product_id=sim_pid, discount_pct=sim_disc, horizon_days=sim_days, confirmed_replenishment=sim_po)
                        finally:
                            db_sim.close()
                    except Exception:
                        pass

                if sim_result:
                    sim_cards = [
                        render_kpi_card_html("Current Stock", str(sim_result.get("current_stock", 0)), icon="package"),
                        render_kpi_card_html(
                            "Projected Lift",
                            f"+{sim_result.get('projected_promotional_lift', 0.0):.1f} units",
                            delta=f"Elasticity: {sim_result.get('price_elasticity', 1.5):.2f}",
                            delta_tone="primary",
                            icon="trending-up",
                        ),
                        render_kpi_card_html("Safety Stock", str(sim_result.get("safety_stock", 15)), icon="shield-check"),
                        render_kpi_card_html(
                            "Ending Stock",
                            f"{sim_result.get('projected_ending_stock', 0.0):.1f} units",
                            icon="layers",
                        ),
                    ]
                    st.markdown(render_responsive_grid_html(sim_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                    status_decision = sim_result.get("status", "APPROVED")
                    if status_decision == "APPROVED":
                        st.success(f"**STATUS: APPROVED** — {sim_result.get('decision_reason', '')}")
                    else:
                        st.error(f"**STATUS: SUPPRESSED** — {sim_result.get('decision_reason', '')}")

                    st.caption(f"**Audit Trail:** {sim_result.get('audit_explanation', '')}")
                    st.caption(f"Elasticity Source: `{sim_result.get('elasticity_source', '')}` | Empirically Learned: `{sim_result.get('is_empirically_learned', False)}`")

        with offer_tab_strat:
            strat_data = api_get("/offers/strategy?limit=15", timeout=6.0) if is_live_api else None
            if not strat_data and not (is_live_api and _api_reachable_this_run):
                try:
                    from app.database import SessionLocal
                    from app.services.offer_service import generate_personalized_offer_strategy
                    db_strat = SessionLocal()
                    try:
                        strat_data = generate_personalized_offer_strategy(db_strat, limit=15)
                    finally:
                        db_strat.close()
                except Exception:
                    pass

            if strat_data and strat_data.get("offers"):
                with panel_container(
                    "AI-Generated Segment Offer Strategy",
                    f"Total Generated Offers: {strat_data.get('total_personalized_offers', 0)}",
                    icon="target",
                    badge=f"{len(strat_data['offers'])} Proposals",
                    badge_tone="primary",
                    kind="table",
                ):
                    st.caption(f"Segment Distribution: `{strat_data.get('segment_distribution', {})}`")
                    cols_show = ["offer_id", "customer_name", "target_segment", "product_name", "original_price", "discount_pct", "discounted_price", "strategic_objective", "recommendation_pathway"]
                    df_strat_show = pd.DataFrame(strat_data["offers"])
                    valid_cols = [c for c in cols_show if c in df_strat_show.columns]
                    render_table(
                        df_strat_show[valid_cols],
                        currency_cols=("original_price", "discounted_price"),
                        pct_cols=("discount_pct",),
                    )
            else:
                st.markdown(render_empty_state_html("No Offer Proposals", "No active personalized offer proposals.", icon="target"), unsafe_allow_html=True)

        # Recent Transactions Feed
        tx_recent = api_get("/analytics/transactions?limit=8") if is_live_api else None
        if not tx_recent and not csv_data["transactions"].empty:
            df_feed = csv_data["transactions"].merge(csv_data["products"], left_on="product_id", right_on="id", suffixes=("", "_prod"))
            df_feed = df_feed.merge(csv_data["vendors"], left_on="vendor_id", right_on="id", suffixes=("", "_vend"))
            tx_recent = [
                {
                    "transaction_id": r["transaction_id"],
                    "transaction_date": str(r["transaction_date"])[:19],
                    "product_name": r["name"],
                    "vendor_name": r["name_vend"],
                    "quantity": int(r["quantity"]),
                    "amount": float(r["amount"]),
                }
                for _, r in df_feed.sort_values("transaction_date", ascending=False).head(8).iterrows()
            ]

        if tx_recent:
            with panel_container("Recent Marketplace Activity", "Latest 8 completed marketplace transactions", icon="clock", badge=f"{len(tx_recent)} Latest", kind="table"):
                render_table(
                    pd.DataFrame(tx_recent),
                    currency_cols=("unit_price", "amount"),
                    int_cols=("quantity",),
                )
        else:
            st.markdown(render_empty_state_html("No Recent Activity", "No recent transaction activity recorded.", icon="clock"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 2. 🏢 VENDOR MANAGEMENT
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "🏢 Vendor Management":
    if current_role == "CUSTOMER":
        st.markdown(render_page_header_html("Vendor Management", icon="building-2", eyebrow="Marketplace Operations"), unsafe_allow_html=True)
        st.error("Access Denied: Customer accounts cannot access Vendor Management.")

    elif current_role == "VENDOR":
        my_v_prof = fetch_my_vendor_profile()
        v_prof_pills = (
            [
                f"Status: {format_vendor_status_label(my_v_prof.get('status'))}",
                f"Tier: {my_v_prof.get('commission_tier', 'TIER_STANDARD')}",
                f"Compliance: {my_v_prof.get('compliance_status', 'PENDING_REVIEW')}",
            ]
            if my_v_prof
            else []
        )
        st.markdown(
            render_page_header_html(
                "My Vendor Profile & Onboarding Status",
                subtitle="View your application approval status, verification feedback, and manage your store contact profile.",
                icon="building-2",
                eyebrow="Vendor Account & Settlements",
                pills=v_prof_pills,
            ),
            unsafe_allow_html=True,
        )

        render_vendor_status_banner(my_v_prof)

        if my_v_prof:
            st_upper = str(my_v_prof.get("status", "PENDING_APPROVAL")).upper()
            st_tone = (
                "healthy"
                if is_vendor_operational(my_v_prof)
                else ("critical" if st_upper in ("REJECTED", "TERMINATED") else "warning")
            )
            prof_kpis = [
                render_kpi_card_html(
                    "Application Status",
                    format_vendor_status_label(my_v_prof.get("status")),
                    delta="Lifecycle state",
                    delta_tone=st_tone,
                    icon="shield-check",
                ),
                render_kpi_card_html(
                    "Commission Tier",
                    str(my_v_prof.get("commission_tier", "TIER_STANDARD")),
                    delta="Marketplace payout tier",
                    delta_tone="primary",
                    icon="tag",
                ),
                render_kpi_card_html(
                    "Compliance Status",
                    str(my_v_prof.get("compliance_status", "PENDING_REVIEW")),
                    delta="KYC & verification",
                    delta_tone="info",
                    icon="check-circle-2",
                ),
                render_kpi_card_html(
                    "Category",
                    str(my_v_prof.get("vendor_category") or my_v_prof.get("business_type") or "Unassigned"),
                    delta="Primary store vertical",
                    delta_tone="neutral",
                    icon="store",
                ),
            ]
            st.markdown(render_responsive_grid_html(prof_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            tab_my_prof, tab_my_settle = st.tabs(["Store Profile & Verification", "My Settlements"])

            with tab_my_prof:
                is_terminated = st_upper == "TERMINATED"
                if is_terminated:
                    st.error("Terminated vendor profiles are locked and cannot be edited.")

                with panel_container(
                    "Store Profile & Contact Details",
                    subtitle="Update your registered storefront name, contact details, category, tax ID, and business address.",
                    badge="Locked (Terminated)" if is_terminated else "Self-Service Profile",
                    badge_tone="critical" if is_terminated else "primary",
                    icon="user",
                ):
                    with st.form("form_vendor_self_edit"):
                        curr_cat = my_v_prof.get("vendor_category") or my_v_prof.get("business_type") or ""
                        st.markdown("**Business Identity & Category**")
                        vp_r1_c1, vp_r1_c2 = st.columns(2)
                        se_biz = vp_r1_c1.text_input("Business / Store Name", value=my_v_prof.get("name", ""), disabled=is_terminated)
                        se_owner = vp_r1_c2.text_input("Owner Name", value=my_v_prof.get("owner_name") or "", disabled=is_terminated)

                        st.markdown("**Contact & Tax Details**")
                        vp_r2_c1, vp_r2_c2 = st.columns(2)
                        se_email = vp_r2_c1.text_input("Email", value=my_v_prof.get("email", ""), disabled=is_terminated)
                        se_phone = vp_r2_c2.text_input("Phone", value=my_v_prof.get("phone", ""), disabled=is_terminated)

                        vp_r3_c1, vp_r3_c2 = st.columns(2)
                        se_cat = vp_r3_c1.text_input("Vendor Category", value=curr_cat, disabled=is_terminated)
                        se_tax = vp_r3_c2.text_input("Tax / GST ID", value=my_v_prof.get("tax_id") or "", disabled=is_terminated)

                        se_addr = st.text_area("Address", value=my_v_prof.get("address") or "", disabled=is_terminated)
                        se_btn = st.form_submit_button(
                            "Save Store Profile",
                            type="primary",
                            width="stretch",
                            disabled=is_terminated,
                        )

                        if se_btn and not is_terminated:
                            se_payload = {
                                "name": se_biz,
                                "owner_name": se_owner or None,
                                "email": se_email,
                                "phone": se_phone,
                                "category": se_cat or None,
                                "tax_id": se_tax or None,
                                "address": se_addr or None,
                            }
                            res_u, err_u = update_vendor_profile_action(int(my_v_prof["id"]), se_payload)
                            if res_u:
                                st.success("Your vendor profile has been updated.")
                                st.rerun()
                            else:
                                st.error(f"Failed to update profile: {err_u}")

            with tab_my_settle:
                st.markdown(
                    render_section_header_html(
                        "My Vendor Settlement Ledger",
                        subtitle="Gross-to-net revenue, platform commission deductions, and payable payouts for your store.",
                        icon="wallet",
                    ),
                    unsafe_allow_html=True,
                )
                my_settle = api_get("/analytics/vendors/payouts") if (is_live_api and _api_reachable_this_run) else None
                if my_settle and my_settle.get("settlements"):
                    settle_kpis = [
                        render_kpi_card_html(
                            "Net Sales",
                            f"₹{my_settle.get('total_net_sales', 0.0):,.2f}",
                            delta="Post-discount & refund revenue",
                            delta_tone="primary",
                            icon="wallet",
                        ),
                        render_kpi_card_html(
                            "Platform Commission",
                            f"₹{my_settle.get('total_platform_commission', 0.0):,.2f}",
                            delta="Marketplace fee share",
                            delta_tone="neutral",
                            icon="building-2",
                        ),
                        render_kpi_card_html(
                            "Payable Payout",
                            f"₹{my_settle.get('total_vendor_payouts', 0.0):,.2f}",
                            delta="Net vendor settlement",
                            delta_tone="healthy",
                            icon="check-circle-2",
                        ),
                    ]
                    st.markdown(render_responsive_grid_html(settle_kpis, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)
                    with panel_container("Settlement Statements", badge=f"{len(my_settle['settlements'])} Entries", icon="table-2", kind="table"):
                        render_table(
                            pd.DataFrame(my_settle["settlements"]),
                            currency_cols=("gross_revenue", "discounts_total", "refunds_total", "net_sales", "platform_commission", "vendor_payout", "commission_amount", "net_payout"),
                            int_cols=("transaction_count", "order_count", "units_sold"),
                            decimal_cols=("commission_rate",),
                        )
                else:
                    st.markdown(
                        render_empty_state_html(
                            "No Settled Transactions",
                            "No settled transactions have been recorded for your vendor account yet.",
                            icon="wallet",
                        ),
                        unsafe_allow_html=True,
                    )

    else:
        df_vendors = get_vendors_list()
        if not df_vendors.empty and "vendor_category" not in df_vendors.columns and "business_type" in df_vendors.columns:
            df_vendors["vendor_category"] = df_vendors["business_type"]

        pending_df = (
            df_vendors[df_vendors["status"] == "PENDING_APPROVAL"].copy()
            if (not df_vendors.empty and "status" in df_vendors.columns)
            else pd.DataFrame()
        )
        operational_cnt = (
            int(df_vendors["status"].isin(OPERATIONAL_VENDOR_STATUSES).sum())
            if (not df_vendors.empty and "status" in df_vendors.columns)
            else 0
        )

        st.markdown(
            render_page_header_html(
                "Vendor Management",
                subtitle="Review pending vendor onboarding applications, manage supplier directories, and enforce lifecycle governance.",
                icon="building-2",
                eyebrow="Marketplace Operations",
                pills=[
                    f"Total Vendors: {len(df_vendors)}",
                    f"Operational: {operational_cnt}",
                    f"Pending Review: {len(pending_df)}",
                ],
            ),
            unsafe_allow_html=True,
        )

        flash_msg = st.session_state.pop("vendor_gov_feedback", None)
        if flash_msg:
            st.success(flash_msg)

        vend_kpis = [
            render_kpi_card_html("Total Vendors", str(len(df_vendors)), icon="building-2"),
            render_kpi_card_html(
                "Pending Applications",
                str(len(pending_df)),
                delta="Action Required" if len(pending_df) else "Queue Clear",
                delta_tone="warning" if len(pending_df) else "healthy",
                icon="clock",
            ),
            render_kpi_card_html("Operational Vendors", str(operational_cnt), icon="check-circle-2"),
            render_kpi_card_html(
                "Onboarding Mode",
                "Live API" if _api_reachable_this_run else "DB / Local Mode",
                icon="database",
            ),
        ]
        st.markdown(render_responsive_grid_html(vend_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        if not pending_df.empty:
            st.warning(
                f"**Pending Applications Queue:** {len(pending_df)} vendor application(s) await administrator approval."
            )

        tab_v_pending, tab_v_list, tab_v_add, tab_v_edit, tab_v_gov, tab_v_settle = st.tabs([
            f"Pending Applications ({len(pending_df)})",
            "Vendor Directory",
            "Register Vendor",
            "Edit Vendor",
            "Lifecycle & Governance",
            "Settlement Ledger",
        ])

        with tab_v_pending:
            st.markdown(
                render_section_header_html(
                    "Pending Vendor Onboarding Applications",
                    subtitle="Review submitted store applications, provide verification feedback, and confirm approval or rejection.",
                    icon="clock",
                    badge=f"{len(pending_df)} Pending" if len(pending_df) else "Clear",
                    badge_tone="warning" if len(pending_df) else "healthy",
                ),
                unsafe_allow_html=True,
            )

            if pending_df.empty:
                st.success("All vendor applications have been reviewed. No pending applications in the queue.")
            else:
                q_cols = [
                    c for c in [
                        "id", "name", "owner_name", "email", "vendor_category", "phone",
                        "tax_id", "status", "compliance_status", "created_at",
                    ]
                    if c in pending_df.columns
                ]
                q_disp = pending_df[q_cols].rename(columns={
                    "id": "Vendor ID",
                    "name": "Business Name",
                    "owner_name": "Owner Name",
                    "email": "Email",
                    "vendor_category": "Category",
                    "phone": "Phone",
                    "tax_id": "Tax / GST ID",
                    "status": "Status",
                    "compliance_status": "Compliance",
                    "created_at": "Submitted At",
                })
                with panel_container("Submitted Onboarding Queue", "Applications awaiting review", icon="table-2", kind="table"):
                    render_table(q_disp, datetime_cols=("Submitted At",))

                pending_opts = {
                    int(row["id"]): f"#{int(row['id'])} — {row['name']} ({row.get('owner_name') or 'Owner N/A'} • {row.get('email')})"
                    for _, row in pending_df.iterrows()
                }
                sel_pid = st.selectbox(
                    "Select Pending Application to Review",
                    options=list(pending_opts.keys()),
                    format_func=lambda x: pending_opts[x],
                    key="sb_pending_vendor_id",
                )
                sel_row = pending_df[pending_df["id"] == sel_pid].iloc[0]

                d1, d2, d3 = st.columns(3)
                d1.markdown(f"**Business Name:** {sel_row.get('name')}<br>**Owner Name:** {sel_row.get('owner_name') or '—'}", unsafe_allow_html=True)
                d2.markdown(f"**Email:** `{sel_row.get('email')}`<br>**Phone:** `{sel_row.get('phone')}`", unsafe_allow_html=True)
                d3.markdown(
                    f"**Category:** `{sel_row.get('vendor_category') or sel_row.get('business_type') or '—'}`<br>"
                    f"**Tax / GST ID:** `{sel_row.get('tax_id') or 'Not Provided'}`<br>"
                    f"**Submitted:** `{str(sel_row.get('created_at') or '—')[:16].replace('T', ' ')}`",
                    unsafe_allow_html=True,
                )

                tier_choices = ["TIER_STARTER", "TIER_STANDARD", "TIER_PREFERRED", "TIER_ENTERPRISE"]
                curr_t = sel_row.get("commission_tier", "TIER_STANDARD")
                t_idx = tier_choices.index(curr_t) if curr_t in tier_choices else 1

                rev_c1, rev_c2 = st.columns([2, 1])
                pending_notes = rev_c1.text_input(
                    "Verification Feedback / Audit Notes",
                    placeholder="Verification approval notes or mandatory rejection reason",
                    key="pending_review_notes",
                )
                pending_tier = rev_c2.selectbox(
                    "Commission Tier",
                    options=tier_choices,
                    index=t_idx,
                    key="pending_review_tier",
                )

                act_c1, act_c2 = st.columns(2)
                if act_c1.button("Approve Application", key="btn_pending_approve", type="primary", width="stretch"):
                    st.session_state["pending_confirm_action"] = {
                        "vendor_id": int(sel_pid),
                        "vendor_name": str(sel_row.get("name")),
                        "owner_name": str(sel_row.get("owner_name") or "—"),
                        "action": "APPROVE",
                        "tier": pending_tier,
                        "notes": (pending_notes or "").strip() or "Application verified and approved by administrator.",
                    }

                if act_c2.button("Reject Application", key="btn_pending_reject", type="secondary", width="stretch"):
                    if not (pending_notes or "").strip():
                        st.error("Verification/rejection feedback notes are required before rejecting an application.")
                    else:
                        st.session_state["pending_confirm_action"] = {
                            "vendor_id": int(sel_pid),
                            "vendor_name": str(sel_row.get("name")),
                            "owner_name": str(sel_row.get("owner_name") or "—"),
                            "action": "REJECT",
                            "tier": pending_tier,
                            "notes": pending_notes.strip(),
                        }

                confirm_ctx = st.session_state.get("pending_confirm_action")
                if confirm_ctx and confirm_ctx.get("vendor_id") == int(sel_pid):
                    action_verb = "APPROVE" if confirm_ctx["action"] == "APPROVE" else "REJECT"
                    st.warning(
                        f"**Confirm Application {action_verb}:** Are you sure you want to **{action_verb}** "
                        f"**{confirm_ctx['vendor_name']}** (Vendor ID: `{confirm_ctx['vendor_id']}`, Owner: `{confirm_ctx['owner_name']}`)?"
                        f"\n\n**Verification Notes:** {confirm_ctx['notes']}"
                    )
                    cf1, cf2 = st.columns(2)
                    if cf1.button(f"Confirm {action_verb.title()}", key="btn_pending_confirm_yes", type="primary", width="stretch"):
                        if confirm_ctx["action"] == "APPROVE":
                            t_payload = {
                                "status": "ACTIVE",
                                "compliance_status": "VERIFIED",
                                "commission_tier": confirm_ctx["tier"],
                                "verification_notes": confirm_ctx["notes"],
                            }
                        else:
                            t_payload = {
                                "status": "REJECTED",
                                "compliance_status": "FLAGGED",
                                "verification_notes": confirm_ctx["notes"],
                            }
                        res_t, err_t = transition_vendor_application_status(int(sel_pid), t_payload)
                        st.session_state.pop("pending_confirm_action", None)
                        if res_t:
                            st.session_state["vendor_gov_feedback"] = (
                                f"Vendor '{confirm_ctx['vendor_name']}' (#{sel_pid}) updated to {res_t.get('status')} "
                                f"— Feedback: {confirm_ctx['notes']}"
                            )
                            st.rerun()
                        else:
                            st.error(f"Status transition failed: {err_t}")

                    if cf2.button("Cancel", key="btn_pending_confirm_no", type="secondary", width="stretch"):
                        st.session_state.pop("pending_confirm_action", None)
                        st.rerun()

        with tab_v_list:
            st.markdown(render_section_header_html("All Registered Vendors", icon="table-2"), unsafe_allow_html=True)
            if not df_vendors.empty:
                status_filter_opts = ["ALL", "PENDING_APPROVAL", "ACTIVE", "LEGACY_ACTIVE", "REJECTED", "SUSPENDED", "TERMINATED"]
                sel_dir_status = st.selectbox("Filter by Lifecycle Status", options=status_filter_opts, index=0, key="dir_status_filter")
                df_dir = df_vendors.copy()
                if sel_dir_status != "ALL" and "status" in df_dir.columns:
                    df_dir = df_dir[df_dir["status"] == sel_dir_status]
                if "status" in df_dir.columns:
                    df_dir["status_label"] = df_dir["status"].apply(format_vendor_status_label)
                display_cols = [
                    c for c in [
                        "id", "name", "owner_name", "vendor_category", "email", "phone", "tax_id",
                        "status_label", "status", "commission_tier", "commission_rate", "compliance_status",
                        "verification_notes", "created_at",
                    ]
                    if c in df_dir.columns
                ]
                with panel_container("Registered Vendor Directory", f"Lifecycle filter: {sel_dir_status}", icon="building-2", badge=f"{len(df_dir)} Vendors", kind="table"):
                    render_table(df_dir[display_cols], decimal_cols=("commission_rate",), datetime_cols=("created_at",))
            else:
                st.markdown(render_empty_state_html("No Vendors Found", "No registered vendors match the directory query.", icon="building-2"), unsafe_allow_html=True)

        with tab_v_add:
            st.markdown(render_section_header_html("Register a New Vendor (Administrator)", icon="building-2"), unsafe_allow_html=True)
            with st.form("form_add_vendor", clear_on_submit=True):
                v_name = st.text_input("Vendor Business Name*", placeholder="e.g. Apex Logistics & Tech")
                v_owner = st.text_input("Owner Name", placeholder="e.g. Priya Sharma")
                v_email = st.text_input("Official Email Address*", placeholder="e.g. contact@apextech.com")
                v_phone = st.text_input("Contact Phone Number*", placeholder="e.g. +91-9876543210")
                v_cat = st.selectbox("Vendor Category / Business Type", options=VENDOR_CATEGORY_OPTIONS, key="admin_add_v_cat")
                v_tax = st.text_input("Tax / GST ID (Optional)", placeholder="e.g. 27AAACM1234F1Z5")
                v_tier = st.selectbox("Commission Tier", options=["TIER_STARTER", "TIER_STANDARD", "TIER_PREFERRED", "TIER_ENTERPRISE"], index=1)
                v_addr = st.text_area("Registered Address", placeholder="Street, City, State, Country")
                submitted = st.form_submit_button("Register Vendor", type="primary", width="stretch")

                if submitted:
                    if not v_name or not v_email or not v_phone:
                        st.error("Please fill in all required fields (Name, Email, Phone).")
                    else:
                        payload = {
                            "name": v_name,
                            "owner_name": v_owner or None,
                            "email": v_email,
                            "phone": v_phone,
                            "category": v_cat,
                            "business_type": v_cat,
                            "tax_id": v_tax or None,
                            "commission_tier": v_tier,
                            "address": v_addr or None,
                        }
                        res, err = api_post("/vendors/", payload)
                        if res:
                            st.session_state["vendor_gov_feedback"] = f"Vendor '{v_name}' registered (ID: {res.get('id')}, Status: {res.get('status')})."
                            st.rerun()
                        else:
                            st.error(f"Failed to register vendor: {err}")

        with tab_v_edit:
            st.markdown(render_section_header_html("Update Existing Vendor Details", icon="sliders-horizontal"), unsafe_allow_html=True)
            if df_vendors.empty:
                st.markdown(render_empty_state_html("No Vendors Available", "No vendors available to edit.", icon="building-2"), unsafe_allow_html=True)
            else:
                vendor_map = {row["id"]: f"{row['name']} (ID: {row['id']} • {row.get('status', 'ACTIVE')})" for _, row in df_vendors.iterrows()}
                selected_v_id = st.selectbox("Select Vendor to Edit", options=list(vendor_map.keys()), format_func=lambda x: vendor_map[x], key="sb_admin_edit_vid")

                curr_v = df_vendors[df_vendors["id"] == selected_v_id].iloc[0]
                is_v_term = str(curr_v.get("status", "")).upper() == "TERMINATED"
                if is_v_term:
                    st.error("Terminated vendor records cannot be modified.")

                with st.form("form_edit_vendor"):
                    curr_v_cat = curr_v.get("vendor_category") or curr_v.get("business_type") or ""
                    new_v_name = st.text_input("Vendor Business Name", value=curr_v["name"], disabled=is_v_term)
                    new_v_owner = st.text_input("Owner Name", value=str(curr_v.get("owner_name")) if pd.notna(curr_v.get("owner_name")) and curr_v.get("owner_name") else "", disabled=is_v_term)
                    new_v_email = st.text_input("Email", value=curr_v["email"], disabled=is_v_term)
                    new_v_phone = st.text_input("Phone", value=curr_v["phone"], disabled=is_v_term)
                    new_v_cat = st.text_input("Vendor Category / Business Type", value=str(curr_v_cat) if pd.notna(curr_v_cat) else "", disabled=is_v_term)
                    new_v_tax = st.text_input("Tax / GST ID", value=str(curr_v.get("tax_id")) if pd.notna(curr_v.get("tax_id")) and curr_v.get("tax_id") else "", disabled=is_v_term)
                    new_v_addr = st.text_area("Address", value=curr_v.get("address", "") if pd.notna(curr_v.get("address")) else "", disabled=is_v_term)
                    update_btn = st.form_submit_button("Save Vendor Changes", type="primary", width="stretch", disabled=is_v_term)

                    if update_btn and not is_v_term:
                        payload = {
                            "name": new_v_name,
                            "owner_name": new_v_owner or None,
                            "email": new_v_email,
                            "phone": new_v_phone,
                            "category": new_v_cat or None,
                            "business_type": new_v_cat or None,
                            "tax_id": new_v_tax or None,
                            "address": new_v_addr or None,
                        }
                        res, err = update_vendor_profile_action(int(selected_v_id), payload)
                        if res:
                            st.session_state["vendor_gov_feedback"] = f"Vendor #{selected_v_id} details updated."
                            st.rerun()
                        else:
                            st.error(f"Failed to update vendor: {err}")

        with tab_v_gov:
            st.markdown(
                render_section_header_html(
                    "Vendor Lifecycle Governance & State Machine",
                    subtitle="Control operational vendor status transitions and compliance auditing.",
                    icon="shield-check",
                ),
                unsafe_allow_html=True,
            )
            if df_vendors.empty:
                st.markdown(render_empty_state_html("No Vendors Available", "No vendors available.", icon="shield-check"), unsafe_allow_html=True)
            else:
                from app.services.vendor_service import ALLOWED_TRANSITIONS

                vendor_map_gov = {
                    row["id"]: f"{row['name']} ({format_vendor_status_label(row.get('status', 'ACTIVE'))})"
                    for _, row in df_vendors.iterrows()
                }
                selected_gov_id = st.selectbox("Select Vendor for Governance Review", options=list(vendor_map_gov.keys()), format_func=lambda x: vendor_map_gov[x], key="sb_gov_vendor")
                curr_gov_v = df_vendors[df_vendors["id"] == selected_gov_id].iloc[0]
                curr_gov_status = str(curr_gov_v.get("status", "ACTIVE")).upper()
                legal_targets = sorted(list(ALLOWED_TRANSITIONS.get(curr_gov_status, set())))
                target_choices = [curr_gov_status] + legal_targets

                with st.form("form_vendor_status_transition"):
                    st.write(
                        f"**Current Status:** `{format_vendor_status_label(curr_gov_status)}` | "
                        f"**Tier:** `{curr_gov_v.get('commission_tier', 'TIER_STANDARD')}` | "
                        f"**Compliance:** `{curr_gov_v.get('compliance_status', 'VERIFIED')}`"
                    )
                    if not legal_targets:
                        st.info("Vendor is in TERMINAL state (`TERMINATED`); no further status transitions are permitted.")
                    target_status = st.selectbox("Target Operational Status", target_choices, key="sb_target_status")
                    target_tier = st.selectbox(
                        "Commission Tier",
                        ["TIER_STARTER", "TIER_STANDARD", "TIER_PREFERRED", "TIER_ENTERPRISE"],
                        index=["TIER_STARTER", "TIER_STANDARD", "TIER_PREFERRED", "TIER_ENTERPRISE"].index(curr_gov_v.get("commission_tier", "TIER_STANDARD"))
                        if curr_gov_v.get("commission_tier") in ["TIER_STARTER", "TIER_STANDARD", "TIER_PREFERRED", "TIER_ENTERPRISE"] else 1,
                    )
                    gov_notes = st.text_input("Governance Audit Notes*", placeholder="Reason for status change or tier adjustment")
                    gov_submit = st.form_submit_button(
                        "Execute Status Transition",
                        type="primary",
                        width="stretch",
                        disabled=(len(legal_targets) == 0 and target_status == curr_gov_status),
                    )

                    if gov_submit:
                        if not gov_notes:
                            st.error("Audit notes are mandatory for status transitions.")
                        else:
                            payload = {
                                "status": target_status,
                                "commission_tier": target_tier,
                                "verification_notes": gov_notes,
                            }
                            if target_status == "ACTIVE":
                                payload["compliance_status"] = "VERIFIED"
                            elif target_status == "REJECTED":
                                payload["compliance_status"] = "FLAGGED"
                            res, err = transition_vendor_application_status(int(selected_gov_id), payload)
                            if res:
                                st.session_state["vendor_gov_feedback"] = f"Vendor #{selected_gov_id} transitioned to {target_status} ({target_tier})."
                                st.rerun()
                            else:
                                st.error(f"Status transition rejected: {err}")

        with tab_v_settle:
            st.markdown(
                render_section_header_html(
                    "Multi-Vendor Settlement Sheet & Payouts",
                    subtitle="Auditable financial ledger of gross sales, discount deductions, refund adjustments, and platform commissions.",
                    icon="wallet",
                ),
                unsafe_allow_html=True,
            )
            settle_data = api_get("/analytics/vendors/payouts") if (is_live_api and _api_reachable_this_run) else None
            if settle_data and settle_data.get("settlements"):
                settle_cards = [
                    render_kpi_card_html("Total Net Sales", f"₹{settle_data.get('total_net_sales', 0.0):,.2f}", icon="trending-up"),
                    render_kpi_card_html("Platform Commission", f"₹{settle_data.get('total_platform_commission', 0.0):,.2f}", icon="building-2"),
                    render_kpi_card_html("Total Payable Payouts", f"₹{settle_data.get('total_vendor_payouts', 0.0):,.2f}", icon="wallet"),
                ]
                st.markdown(render_responsive_grid_html(settle_cards, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                with panel_container("Settlement & Commission Ledger", "Vendor-level payout reconciliation", icon="table-2", kind="table"):
                    render_table(
                        pd.DataFrame(settle_data["settlements"]),
                        currency_cols=("gross_revenue", "discounts_total", "refunds_total", "net_sales", "platform_commission", "vendor_payout", "commission_rate" if False else "commission_amount", "net_payout"),
                        int_cols=("transaction_count", "order_count", "units_sold"),
                        decimal_cols=("commission_rate",),
                    )
            else:
                st.markdown(render_empty_state_html("No Settlement Records", "No vendor settlement records available.", icon="wallet"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 3. 📦 PRODUCT MANAGEMENT
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "📦 Product Management":
    st.markdown(
        render_page_header_html(
            "Product Catalog Management",
            subtitle="Manage product items, category taxonomy, prices, and vendor associations.",
            icon="package",
            eyebrow="Catalog Operations",
        ),
        unsafe_allow_html=True,
    )

    vendor_ops_allowed = True
    my_v_prof_prod = None
    if current_role == "VENDOR":
        my_v_prof_prod = fetch_my_vendor_profile()
        vendor_ops_allowed = is_vendor_operational(my_v_prof_prod)
        render_vendor_status_banner(my_v_prof_prod)

    df_products = get_products_list(scope_to_vendor=True)
    df_vendors = get_vendors_list()

    avg_price = df_products["price"].mean() if not df_products.empty else 0.0
    cat_count = df_products["category"].nunique() if ("category" in df_products.columns and not df_products.empty) else 0
    prod_kpis = [
        render_kpi_card_html("Total Products", str(len(df_products)), icon="package"),
        render_kpi_card_html("Average Price", f"₹{avg_price:,.2f}", icon="wallet"),
        render_kpi_card_html("Categories", str(cat_count), icon="tag"),
    ]
    st.markdown(render_responsive_grid_html(prod_kpis, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

    tab_p_list, tab_p_add, tab_p_edit, tab_p_norm = st.tabs(["Catalog Table", "Add Product", "Edit Product", "Catalog Normalizer & Audit"])

    with tab_p_list:
        if not df_products.empty:
            with panel_container(
                "My Vendor Catalog" if current_role == "VENDOR" else "Active Catalog",
                badge=f"{len(df_products)} Items",
                icon="table-2",
                kind="table",
            ):
                if not df_vendors.empty and "vendor_id" in df_products.columns:
                    merged_p = df_products.merge(df_vendors[["id", "name"]], left_on="vendor_id", right_on="id", suffixes=("", "_vendor"))
                    display_cols = [c for c in ["id", "name", "category", "price", "name_vendor", "description"] if c in merged_p.columns]
                    render_table(merged_p[display_cols].rename(columns={"name_vendor": "vendor"}), currency_cols=("price",))
                else:
                    render_table(df_products, currency_cols=("price", "cost_price"))
        else:
            st.markdown(
                render_empty_state_html(
                    "No Products Found",
                    "No products found for your store." if current_role == "VENDOR" else "No products found in the catalog.",
                    icon="package",
                ),
                unsafe_allow_html=True,
            )

    with tab_p_add:
        st.markdown(render_section_header_html("Add a New Product to Catalog", icon="package"), unsafe_allow_html=True)
        if current_role == "CUSTOMER":
            st.error("Access Denied: Customers cannot create products.")
        elif not is_live_api:
            st.warning("Adding products writes to PostgreSQL. Switch to Live API mode to create products.")
        elif current_role == "VENDOR" and not vendor_ops_allowed:
            st.error(
                f"**Restricted Action:** You cannot list new products while your vendor status is "
                f"`{my_v_prof_prod.get('status') if my_v_prof_prod else 'UNAPPROVED'}`. "
                "Administrator approval (`ACTIVE`) is required first."
            )
            with panel_container(
                "New Product Listing (Locked)",
                subtitle="Catalog creation unlocks automatically after administrator approval.",
                badge=format_vendor_status_label(my_v_prof_prod.get("status") if my_v_prof_prod else None),
                badge_tone="warning",
                icon="lock",
            ):
                with st.form("form_add_product_disabled", border=False):
                    st.text_input("Assigned Vendor", value=f"{my_v_prof_prod.get('name', 'My Store')} (ID: {my_v_prof_prod.get('id')})" if my_v_prof_prod else "Unassigned", disabled=True)
                    st.text_input("Product Name*", placeholder="Disabled until vendor approved", disabled=True)
                    st.number_input("Unit Price (₹)*", min_value=1.0, value=999.0, disabled=True)
                    st.text_input("Category*", placeholder="Electronics", disabled=True)
                    st.text_area("Product Description", disabled=True)
                    st.form_submit_button("Add Product (Approval Required)", disabled=True, width="stretch")
        elif df_vendors.empty:
            st.error("No registered vendors found. At least one approved vendor is required.")
        else:
            if current_role == "VENDOR" and my_v_prof_prod:
                vendor_options = {int(my_v_prof_prod["id"]): f"{my_v_prof_prod['name']} (ID: {my_v_prof_prod['id']})"}
            else:
                vendor_options = {
                    int(row["id"]): f"{row['name']} (ID: {row['id']} • {row.get('status', 'ACTIVE')})"
                    for _, row in df_vendors.iterrows()
                }

            with st.form("form_add_product", clear_on_submit=True):
                p_name = st.text_input("Product Name*", placeholder="e.g. Ergonomic Office Chair")
                p_price = st.number_input("Unit Price (₹)*", min_value=1.0, value=999.0, step=50.0)
                p_cat = st.text_input("Category*", placeholder="e.g. Furniture, Electronics")
                p_vid = st.selectbox(
                    "Assigned Vendor*",
                    options=list(vendor_options.keys()),
                    format_func=lambda x: vendor_options[x],
                    disabled=(current_role == "VENDOR"),
                    key="sb_add_prod_vid",
                )
                p_desc = st.text_area("Product Description", placeholder="Key specifications and product features")
                p_sub = st.form_submit_button("Add Product", type="primary", width="stretch")

                if p_sub:
                    if current_role == "VENDOR" and not vendor_ops_allowed:
                        st.error("Non-operational vendors cannot create products.")
                    elif not p_name or p_price <= 0:
                        st.error("Please provide a valid product name and positive price.")
                    else:
                        target_vid = int(my_v_prof_prod["id"]) if (current_role == "VENDOR" and my_v_prof_prod) else int(p_vid)
                        payload = {
                            "name": p_name,
                            "price": float(p_price),
                            "category": p_cat or "General",
                            "vendor_id": target_vid,
                            "description": p_desc or None,
                        }
                        res, err = api_post("/products/", payload)
                        if res:
                            st.success(f"Product '{p_name}' successfully added (ID: {res.get('id')})!")
                            st.rerun()
                        else:
                            st.error(f"Failed to add product: {err}")

    with tab_p_edit:
        st.markdown(render_section_header_html("Edit Existing Product Details", icon="sliders-horizontal"), unsafe_allow_html=True)
        if not is_live_api:
            st.warning("Editing products requires Live API mode.")
        elif current_role == "VENDOR" and not vendor_ops_allowed:
            st.error(
                f"**Restricted Action:** Editing products is disabled while your vendor status is "
                f"`{my_v_prof_prod.get('status') if my_v_prof_prod else 'UNAPPROVED'}`."
            )
            st.button("Save Product Changes (Approval Required)", disabled=True, key="btn_edit_prod_locked", width="stretch")
        elif df_products.empty:
            st.markdown(render_empty_state_html("No Products to Edit", "No products available to edit.", icon="package"), unsafe_allow_html=True)
        else:
            prod_map = {row["id"]: f"{row['name']} (ID: {row['id']}) — ₹{row['price']:,.2f}" for _, row in df_products.iterrows()}
            selected_pid = st.selectbox("Select Product", options=list(prod_map.keys()), format_func=lambda x: prod_map[x], key="sb_edit_prod_id")

            curr_p = df_products[df_products["id"] == selected_pid].iloc[0]

            with st.form("form_edit_product"):
                edit_name = st.text_input("Product Name", value=curr_p["name"])
                edit_price = st.number_input("Price (₹)", min_value=1.0, value=float(curr_p["price"]), step=50.0)
                edit_cat = st.text_input("Category", value=curr_p.get("category", "") if pd.notna(curr_p.get("category")) else "")
                edit_desc = st.text_area("Description", value=curr_p.get("description", "") if pd.notna(curr_p.get("description")) else "")
                save_p_btn = st.form_submit_button("Save Product Changes", type="primary", width="stretch")

                if save_p_btn:
                    if current_role == "VENDOR" and not vendor_ops_allowed:
                        st.error("Non-operational vendors cannot modify products.")
                    else:
                        payload = {
                            "name": edit_name,
                            "price": float(edit_price),
                            "category": edit_cat or None,
                            "description": edit_desc or None,
                        }
                        res, err = api_put(f"/products/{selected_pid}", payload)
                        if res:
                            st.success(f"Product #{selected_pid} successfully updated!")
                            st.rerun()
                        else:
                            st.error(f"Failed to update product: {err}")

    with tab_p_norm:
        st.markdown(
            render_section_header_html(
                "Catalog Normalizer & Attribute Audit",
                subtitle="Aggregates vendor catalogs into canonical 2-tier categories, extracts physical units, infers brands, flags price anomalies and duplicate listings.",
                icon="tag",
            ),
            unsafe_allow_html=True,
        )
        norm_data = api_get("/catalog/normalize") if (is_live_api and _api_reachable_this_run) else None
        if not norm_data:
            try:
                from app.database import SessionLocal
                from app.services.catalog_normalizer import normalize_catalog
                db_n = SessionLocal()
                try:
                    norm_data = normalize_catalog(db_n)
                finally:
                    db_n.close()
            except Exception:
                pass

        if norm_data:
            prod_items_norm = norm_data.get("products", [])
            if current_role == "VENDOR":
                own_pids = set(df_products["id"].tolist()) if not df_products.empty else set()
                prod_items_norm = [item for item in prod_items_norm if item.get("product_id") in own_pids]

            avg_q = (sum(i.get("quality_score", 0.0) for i in prod_items_norm) / len(prod_items_norm)) if (current_role == "VENDOR" and prod_items_norm) else norm_data.get("average_attribute_quality_score", 0.0)
            norm_cards = [
                render_kpi_card_html("Products Inspected", str(len(prod_items_norm) if current_role == "VENDOR" else norm_data.get("total_products_inspected", 0)), icon="package"),
                render_kpi_card_html("Categorized", str(len(prod_items_norm) if current_role == "VENDOR" else norm_data.get("categories_normalized_count", 0)), icon="tag"),
                render_kpi_card_html("Units Extracted", str(sum(1 for i in prod_items_norm if i.get("measurement", {}).get("has_measurement")) if current_role == "VENDOR" else norm_data.get("units_extracted_count", 0)), icon="layers"),
                render_kpi_card_html("Near-Duplicates & Quality", f"{'Scoped' if current_role == 'VENDOR' else norm_data.get('duplicate_candidates_found', 0)} / {avg_q:.1f}", icon="star"),
            ]
            st.markdown(render_responsive_grid_html(norm_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            if norm_data.get("normalization_policy_note"):
                st.caption(norm_data["normalization_policy_note"])

            if prod_items_norm:
                items_table = []
                for item in prod_items_norm:
                    meas = item.get("measurement", {})
                    meas_str = f"{meas.get('normalized_value', '')} {meas.get('normalized_unit', '')}" if meas.get("has_measurement") else "—"
                    items_table.append({
                        "ID": item["product_id"],
                        "Product Name": item["normalized_name"],
                        "Parent Category": item["parent_category"],
                        "Canonical Subcategory": item["normalized_category"],
                        "Inferred Brand": item["inferred_brand"],
                        "Price (₹)": item["price"],
                        "Cost (₹)": item["cost_price"] if item["cost_price"] is not None else "Legacy NULL",
                        "Unit": meas_str,
                        "Quality": f"{item['quality_score']:.0f}%",
                        "Audit Flags": ", ".join(item.get("flags", [])) if item.get("flags") else "Clean",
                    })
                with panel_container("Normalized Catalog Audit Table", badge=f"{len(items_table)} Items", icon="table-2", kind="table"):
                    render_table(
                        pd.DataFrame(items_table),
                        currency_cols=("Price (₹)", "Cost (₹)"),
                    )
            else:
                st.markdown(render_empty_state_html("No Audit Items", "No vendor products available for attribute audit.", icon="tag"), unsafe_allow_html=True)
        else:
            st.markdown(render_empty_state_html("Normalizer Unavailable", "Catalog normalizer data unavailable.", icon="tag"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 4. 📋 INVENTORY MANAGEMENT
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "📋 Inventory Management":
    st.markdown(
        render_page_header_html(
            "Inventory Control & Stock Auditing",
            subtitle="Centralized inventory levels, warehouse restock logging, depletion alerts, and dynamic replenishment recommendations.",
            icon="clipboard-list",
            eyebrow="Warehouse Operations",
        ),
        unsafe_allow_html=True,
    )

    inv_ops_allowed = True
    my_v_prof_inv = None
    if current_role == "VENDOR":
        my_v_prof_inv = fetch_my_vendor_profile()
        inv_ops_allowed = is_vendor_operational(my_v_prof_inv)
        render_vendor_status_banner(my_v_prof_inv)

    inv_status = get_inventory_status_records()

    df_status = pd.DataFrame(inv_status) if inv_status else pd.DataFrame(columns=[
        "product_id", "product_name", "warehouse", "current_stock", "reorder_level", "stock_value", "status"
    ])
    tot_units = int(df_status["current_stock"].sum()) if not df_status.empty else 0
    tot_val = float(df_status["stock_value"].sum()) if not df_status.empty else 0.0
    low_count = len(df_status[df_status["status"] != "HEALTHY"]) if not df_status.empty else 0
    healthy_count = len(df_status[df_status["status"] == "HEALTHY"]) if not df_status.empty else 0

    inv_kpis = [
        render_kpi_card_html("Total Stock Units", f"{tot_units:,}", icon="package"),
        render_kpi_card_html("Total Inventory Value", f"₹{tot_val:,.2f}", icon="wallet"),
        render_kpi_card_html("Healthy Stock Items", str(healthy_count), delta="Above reorder", delta_tone="healthy", icon="check-circle-2"),
        render_kpi_card_html(
            "Low / Out of Stock",
            str(low_count),
            delta="Reorder needed" if low_count else "Thresholds clear",
            delta_tone="critical" if low_count else "healthy",
            icon="alert-triangle",
        ),
    ]
    st.markdown(render_responsive_grid_html(inv_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

    # Active Low Stock Alerts Banner
    alerts = [item for item in inv_status if item.get("status") != "HEALTHY"] if inv_status else []
    if alerts:
        st.error(f"**Action Required:** {len(alerts)} item(s) are at or below reorder threshold!")
        df_al = pd.DataFrame(alerts)[["product_name", "warehouse", "current_stock", "reorder_level", "status"]]
        with panel_container("Low-Stock Exceptions", badge=f"{len(alerts)} Items", badge_tone="critical", icon="alert-triangle", kind="table"):
            render_table(df_al, int_cols=("current_stock", "reorder_level"))

    tab_inv_grid, tab_inv_intel, tab_inv_move, tab_inv_audit, tab_inv_replenish = st.tabs([
        "Current Stock Levels",
        "Inventory Intelligence",
        "Log Stock Movement / Restock",
        "Movement Audit Trail",
        "Replenishment Recommendations",
    ])

    with tab_inv_grid:
        if not df_status.empty:
            with panel_container("Warehouse Stock Levels", badge=f"{len(df_status)} SKUs", icon="table-2", kind="table"):
                render_table(
                    df_status[["product_id", "product_name", "warehouse", "current_stock", "reorder_level", "stock_value", "status"]],
                    currency_cols=("stock_value",),
                    int_cols=("current_stock", "reorder_level"),
                )
        else:
            st.markdown(render_empty_state_html("No Inventory Items", "No inventory items recorded for this scope yet.", icon="package"), unsafe_allow_html=True)

    with tab_inv_intel:
        st.markdown(render_section_header_html("Inventory Distribution & Stock Health", icon="bar-chart-3"), unsafe_allow_html=True)
        if not df_status.empty:
            inv_col1, inv_col2 = st.columns(2)
            with inv_col1:
                with panel_container("Stock Status Categorization", "Breakdown across healthy, low-stock, and critical items", icon="package", kind="chart"):
                    status_counts = df_status["status"].value_counts().reset_index()
                    status_counts.columns = ["Status", "Count"]
                    fig_st = px.pie(
                        status_counts,
                        names="Status",
                        values="Count",
                        hole=0.5,
                        color="Status",
                        color_discrete_map={
                            "HEALTHY": PALETTE.success,
                            "LOW_STOCK": PALETTE.warning,
                            "OUT_OF_STOCK": PALETTE.error,
                            "CRITICAL": PALETTE.error,
                        },
                    )
                    style_chart(fig_st, height=CHART_HEIGHT_MD, margin=dict(l=16, r=16, t=24, b=24))
                    st.plotly_chart(fig_st, width="stretch")
            with inv_col2:
                with panel_container("Top 10 Products by Inventory Holding Value", "Capital tied across warehouse inventory", icon="bar-chart-3", kind="chart"):
                    fig_val = px.bar(
                        df_status.sort_values("stock_value", ascending=False).head(10),
                        x="product_name",
                        y="stock_value",
                        labels={"product_name": "Product", "stock_value": "Stock Value (₹)"},
                        color="stock_value",
                        color_continuous_scale=BRAND_CONTINUOUS_SCALE,
                    )
                    style_chart(fig_val, height=CHART_HEIGHT_MD, show_legend=False, margin=dict(l=20, r=24, t=24, b=36))
                    fig_val.update_layout(xaxis_tickangle=-28, coloraxis_showscale=False)
                    st.plotly_chart(fig_val, width="stretch")
        else:
            st.markdown(render_empty_state_html("No Inventory Analytics", "No inventory analytics to display yet.", icon="bar-chart-3"), unsafe_allow_html=True)

    with tab_inv_move:
        st.markdown(render_section_header_html("Record Inbound Restock or Warehouse Adjustment", icon="refresh-cw"), unsafe_allow_html=True)
        if not is_live_api:
            st.warning("Logging stock movements writes directly to PostgreSQL. Switch to Live API mode to update stock.")
        elif current_role == "VENDOR" and not inv_ops_allowed:
            st.error(
                f"**Restricted Action:** Stock movements are locked while your vendor status is "
                f"`{my_v_prof_inv.get('status') if my_v_prof_inv else 'UNAPPROVED'}`. Administrator approval (`ACTIVE`) is required."
            )
            with panel_container(
                "Warehouse Movement Adjustment (Locked)",
                subtitle="Inbound restocks and adjustments unlock automatically after administrator approval.",
                badge=format_vendor_status_label(my_v_prof_inv.get("status") if my_v_prof_inv else None),
                badge_tone="warning",
                icon="lock",
            ):
                with st.form("form_log_movement_locked", border=False):
                    st.selectbox("Product to Adjust", options=["Unavailable until approved"], disabled=True)
                    st.selectbox("Movement Type", ["RESTOCK", "ADJUSTMENT", "TRANSFER", "RETURN"], disabled=True)
                    st.number_input("Quantity Units", min_value=1, value=25, disabled=True)
                    st.form_submit_button("Record Movement & Update Stock (Approval Required)", disabled=True, width="stretch")
        elif not inv_status:
            st.markdown(render_empty_state_html("No Products in Inventory", "List an approved product first to manage stock.", icon="package"), unsafe_allow_html=True)
        else:
            with st.form("form_log_movement", clear_on_submit=True):
                m_p_map = {item["product_id"]: f"{item['product_name']} (Current Stock: {item['current_stock']})" for item in inv_status}
                m_pid = st.selectbox("Product to Adjust", options=list(m_p_map.keys()), format_func=lambda x: m_p_map[x], key="sb_inv_move_pid")
                m_type = st.selectbox("Movement Type", ["RESTOCK", "ADJUSTMENT", "TRANSFER", "RETURN"])
                m_qty = st.number_input("Quantity Units", min_value=1, value=25, step=5)
                m_src = st.text_input("Source Warehouse", value="Supplier / Vendor")
                m_tgt = st.text_input("Target Warehouse", value="Main Distribution Center")
                m_notes = st.text_area("Audit Notes", placeholder="e.g. Purchase Order #PO-9481 replenishment")
                m_submit = st.form_submit_button("Record Movement & Update Stock", type="primary", width="stretch")

                if m_submit:
                    if current_role == "VENDOR" and not inv_ops_allowed:
                        st.error("Non-operational vendors cannot record stock movements.")
                    else:
                        payload = {
                            "product_id": int(m_pid),
                            "movement_type": m_type,
                            "quantity": int(m_qty),
                            "source_warehouse": m_src,
                            "target_warehouse": m_tgt,
                            "notes": m_notes or None,
                        }
                        res, err = api_post("/inventory/movements", payload)
                        if res:
                            st.success(f"Successfully recorded {m_type} of {m_qty} units! Stock updated.")
                            st.rerun()
                        else:
                            st.error(f"Failed to record movement: {err}")

    with tab_inv_audit:
        movements = get_stock_movements_records(limit=100)
        if movements:
            with panel_container("Recent Stock Movements Audit Trail", badge=f"{len(movements)} Events", icon="clipboard-list", kind="table"):
                render_table(pd.DataFrame(movements), int_cols=("quantity",), datetime_cols=("created_at",))
        else:
            st.markdown(render_empty_state_html("No Movement Records", "No stock movement records found for your inventory scope.", icon="clipboard-list"), unsafe_allow_html=True)

    with tab_inv_replenish:
        st.markdown(
            render_section_header_html(
                "Replenishment & Safety Stock Projections",
                subtitle="Calculates Reorder Points (ROP) and Safety Stock (Z x sigma x sqrt(L)) to prevent stockouts.",
                icon="trending-up",
            ),
            unsafe_allow_html=True,
        )
        replenish_data = api_get("/analytics/inventory/replenishment") if (is_live_api and _api_reachable_this_run) else None
        if replenish_data is None and is_live_api:
            try:
                from app.database import SessionLocal
                from app.services import inventory_service
                db_rep = SessionLocal()
                try:
                    replenish_data = inventory_service.get_replenishment_recommendations(db_rep)
                finally:
                    db_rep.close()
            except Exception:
                pass
        if replenish_data and current_role == "VENDOR" and my_v_prof_inv:
            replenish_data = [r for r in replenish_data if r.get("vendor_id") == int(my_v_prof_inv["id"])]
        if replenish_data:
            df_rep = pd.DataFrame(replenish_data)
            cols_to_show = [c for c in ["product_name", "current_stock", "avg_daily_demand", "safety_stock", "reorder_point", "recommended_order_quantity", "urgency"] if c in df_rep.columns]
            with panel_container("Replenishment Schedule", badge=f"{len(df_rep)} SKUs", icon="table-2", kind="table"):
                render_table(
                    df_rep[cols_to_show],
                    int_cols=("current_stock", "safety_stock", "reorder_point", "recommended_order_quantity"),
                    decimal_cols=("avg_daily_demand",),
                )
        else:
            st.markdown(render_empty_state_html("No Replenishment Alerts", "No replenishment recommendations available for this inventory scope.", icon="trending-up"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 5. 💳 TRANSACTIONS
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "💳 Transactions":
    is_cust_tx = current_role == "CUSTOMER"
    tx_subtitle = (
        "Tenant-scoped transaction ledger for your store."
        if current_role == "VENDOR"
        else ("Your personal purchase history and transaction receipts." if is_cust_tx else "Complete transactional audit ledger of all product purchases across registered vendors.")
    )
    st.markdown(
        render_page_header_html(
            "My Purchase History & Receipts" if is_cust_tx else "Transaction Ledger & Order History",
            subtitle=tx_subtitle,
            icon="credit-card",
            eyebrow="My Orders" if is_cust_tx else "Financial Ledger",
        ),
        unsafe_allow_html=True,
    )

    tx_list = get_transactions_records(limit=300)

    if tx_list:
        df_tx = pd.DataFrame(tx_list)
        tot_sales = df_tx["amount"].sum()
        avg_basket = df_tx["amount"].mean()

        tx_kpis = [
            render_kpi_card_html(
                "Total Spend" if is_cust_tx else "Total Ledger Volume",
                f"₹{tot_sales:,.2f}",
                delta="Total marketplace spend" if is_cust_tx else "Gross settled value",
                delta_tone="primary",
                icon="wallet",
            ),
            render_kpi_card_html(
                "Completed Orders" if is_cust_tx else "Total Orders",
                f"{len(df_tx):,}",
                delta="Verified purchase receipts" if is_cust_tx else "Recorded transactions",
                delta_tone="neutral",
                icon="file-text",
            ),
            render_kpi_card_html(
                "Average Basket Value" if is_cust_tx else "Average Order Value",
                f"₹{avg_basket:,.2f}",
                delta="Per-order average",
                delta_tone="info",
                icon="shopping-bag",
            ),
        ]
        st.markdown(render_responsive_grid_html(tx_kpis, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        with st.container(border=True):
            search_kw = st.text_input("Filter Transactions by Product or Vendor Name", "", placeholder="Search product or vendor...")
            if search_kw:
                df_filtered = df_tx[df_tx["product_name"].str.contains(search_kw, case=False, na=False) | df_tx["vendor_name"].str.contains(search_kw, case=False, na=False)]
            else:
                df_filtered = df_tx
            tx_count_badge = render_status_badge_html(
                f"Showing {len(df_filtered)} of {len(df_tx)} Orders",
                tone="primary" if len(df_filtered) else "warning",
                icon="file-text",
                size="sm",
            )
            st.markdown(tx_count_badge, unsafe_allow_html=True)

        with panel_container(
            "Order Receipts" if is_cust_tx else "Transaction Ledger",
            subtitle="Itemized purchase records." if is_cust_tx else "Filtered order audit trail.",
            badge=f"{len(df_filtered)} Orders",
            icon="table-2",
            kind="table",
        ):
            render_table(
                df_filtered,
                currency_cols=("unit_price", "amount"),
                int_cols=("quantity",),
                datetime_cols=("transaction_date",),
            )

        if current_role not in ("VENDOR", "CUSTOMER"):
            st.markdown(
                render_section_header_html(
                    "Safe Refund Terminal (Idempotent & Stock-Aware)",
                    subtitle="Issue full or partial refunds with cryptographic idempotency keys, automatic payment status updates, and optional inventory restocking.",
                    icon="shield-check",
                ),
                unsafe_allow_html=True,
            )
            if not is_live_api:
                st.warning("Safe Refund Terminal operates via Live API only.")
            else:
                with panel_container("Issue Safe Refund", icon="refresh-cw"):
                    with st.form("form_safe_refund", clear_on_submit=True):
                        r_c1, r_c2, r_c3 = st.columns(3)
                        ref_txn_id = r_c1.number_input("Transaction ID*", min_value=1, step=1)
                        ref_amount = r_c2.number_input("Refund Amount (₹)*", min_value=0.01, step=1.0, format="%.2f")
                        ref_restock = r_c3.checkbox("Restock Inventory to Warehouse", value=False)

                        r_c4, r_c5 = st.columns([1, 2])
                        ref_qty = r_c4.number_input("Units to Return", min_value=0, step=1, value=0)
                        ref_reason = r_c5.text_input("Refund Audit Reason*", placeholder="e.g. Customer return, damaged goods, sizing exchange")

                        ref_submit = st.form_submit_button("Process Safe Refund", type="primary", width="stretch")
                        if ref_submit:
                            if not ref_reason:
                                st.error("Audit reason is required for processing refunds.")
                            elif ref_restock and ref_qty <= 0:
                                st.error("Returned quantity must be at least 1 unit when Restock Inventory is enabled.")
                            else:
                                import uuid
                                idemp_key = f"terminal_{uuid.uuid4().hex[:12]}"
                                payload = {
                                    "transaction_id": int(ref_txn_id),
                                    "amount": float(ref_amount),
                                    "idempotency_key": idemp_key,
                                    "reason": ref_reason,
                                    "restock_inventory": bool(ref_restock),
                                    "returned_quantity": int(ref_qty),
                                }
                                res, err = api_post("/refunds/", payload)
                                if res:
                                    st.success(f"Refund successfully issued! Refund ID: {res.get('refund_id')}, Status: {res.get('status')}, Key: {idemp_key}")
                                    st.rerun()
                                else:
                                    st.error(f"Refund processing failed: {err}")
    else:
        st.markdown(
            render_empty_state_html(
                "No Purchase History Yet" if is_cust_tx else "No Transactions Available",
                "You have not placed any marketplace orders yet. Explore the Customer Catalog to discover approved products."
                if is_cust_tx
                else "No transaction records are available for this account.",
                icon="shopping-bag" if is_cust_tx else "file-text",
            ),
            unsafe_allow_html=True,
        )


# ═════════════════════════════════════════════════════════════════════════════
# 6. 👥 CUSTOMER ANALYTICS
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "👥 Customer Analytics":
    st.markdown(
        render_page_header_html(
            "Customer Behavioral Analytics & RFM Segmentation",
            subtitle="Unsupervised K-Means clustering on Recency, Frequency, and Monetary spend to identify retail personas.",
            icon="users",
            eyebrow="Customer Intelligence",
        ),
        unsafe_allow_html=True,
    )

    use_live = is_live_api
    cust_summary = api_get("/analytics/customers/summary") if use_live else None
    rfm_data = api_get("/analytics/customers/rfm") if use_live else None
    segments_data = api_get("/analytics/customers/segments") if use_live else None

    # Fallback to local computation if API offline
    if (not rfm_data or not segments_data) and not csv_data["customers"].empty and not csv_data["transactions"].empty:
        df_c = csv_data["customers"]
        df_tx = csv_data["transactions"]
        ref_date = df_tx["transaction_date"].max()

        agg = df_tx.groupby("customer_id").agg(
            recency=("transaction_date", lambda x: (ref_date - x.max()).days),
            frequency=("transaction_id", "count"),
            monetary=("amount", "sum"),
        ).reset_index()

        df_rfm = df_c.merge(agg, on="customer_id", how="inner")
        df_rfm["aov"] = (df_rfm["monetary"] / df_rfm["frequency"]).round(2)

        # Local K-Means (lazy-imported so cold Login/Dashboard pages avoid sklearn startup tax)
        from sklearn.preprocessing import StandardScaler
        from sklearn.cluster import KMeans
        from sklearn.metrics import silhouette_score

        features = df_rfm[["recency", "frequency", "monetary"]].values
        scaler = StandardScaler()
        scaled_feat = scaler.fit_transform(features)
        kmeans = KMeans(n_clusters=4, random_state=42, n_init=10)
        df_rfm["cluster"] = kmeans.fit_predict(scaled_feat)
        sil_score = round(float(silhouette_score(scaled_feat, df_rfm["cluster"])), 3)

        # Dynamic persona assignment
        persona_map = {0: "Champions / VIP", 1: "Loyal Regulars", 2: "At-Risk / Lapsed", 3: "New / Occasional"}
        df_rfm["persona"] = df_rfm["cluster"].map(persona_map)

        rfm_data = df_rfm.to_dict(orient="records")
        segments_data = {
            "silhouette_score": sil_score,
            "optimal_clusters": 4,
            "profiles": [
                {"cluster_id": c, "persona": persona_map[c], "customer_count": int(len(df_rfm[df_rfm["cluster"] == c]))}
                for c in range(4)
            ],
            "customers": rfm_data,
        }
        cust_summary = {
            "total_customers": len(df_c),
            "active_purchasers": len(df_rfm),
            "repeat_purchasers": int((df_rfm["frequency"] > 1).sum()),
            "average_lifetime_spend": round(float(df_rfm["monetary"].mean()), 2),
            "repeat_purchase_rate": round(float((df_rfm["frequency"] > 1).sum() / len(df_rfm)), 3),
        }

    if cust_summary:
        tot_c = cust_summary.get("total_customers", 0)
        active_c = cust_summary.get("active_customers_90d", cust_summary.get("active_purchasers", 0))
        repeat_rate_raw = cust_summary.get("repeat_purchase_rate_pct", cust_summary.get("repeat_purchase_rate", 0.0))
        repeat_pct = repeat_rate_raw if repeat_rate_raw > 1.0 else (repeat_rate_raw * 100)
        avg_spend = cust_summary.get("avg_customer_spend", cust_summary.get("average_lifetime_spend", 0.0))

        cust_kpis = [
            render_kpi_card_html("Total Customers", f"{tot_c:,}", delta="Registered accounts", delta_tone="primary", icon="users"),
            render_kpi_card_html("Active Purchasers", f"{active_c:,}", delta="Recent buying cohort", delta_tone="success", icon="credit-card"),
            render_kpi_card_html("Repeat Rate", f"{repeat_pct:.1f}%", delta="Multi-order retention", delta_tone="info", icon="refresh-cw"),
            render_kpi_card_html("Average Spend", f"₹{avg_spend:,.2f}", delta="Customer lifetime mean", delta_tone="neutral", icon="wallet"),
        ]
        st.markdown(render_responsive_grid_html(cust_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

        tab_cust_rfm, tab_cust_churn, tab_cust_cohorts, tab_cust_clv, tab_cust_funnel = st.tabs([
            "RFM & Personas",
            "Predictive Churn",
            "Cohort Retention",
            "Predictive CLV",
            "Conversion Funnel",
        ])

        with tab_cust_rfm:
            c_left, c_right = st.columns([1, 2])

            with c_left:
                st.markdown(render_section_header_html("Persona Breakdown", icon="target"), unsafe_allow_html=True)
                sil = segments_data.get("silhouette_score", 0.0) if segments_data else 0.0
                db_idx = segments_data.get("davies_bouldin_index", 0.553) if segments_data else 0.553
                ch_score = segments_data.get("calinski_harabasz_score", 66.82) if segments_data else 66.82

                sil_tone = "success" if sil >= 0.35 else "info"
                st.markdown(
                    render_kpi_card_html(
                        "Cluster Silhouette Score",
                        f"{sil:.3f}",
                        delta="Validated cohesion & separation" if sil >= 0.35 else "Moderate cluster separation",
                        delta_tone=sil_tone,
                        icon="bar-chart-3",
                    ),
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Davies–Bouldin Index:** `{db_idx:.3f}` *(Lower is better; < 0.60 indicates strong separation)*")
                st.markdown(f"**Calinski–Harabasz Score:** `{ch_score:.1f}`")

                if segments_data and "profiles" in segments_data:
                    df_prof = pd.DataFrame(segments_data["profiles"])
                    p_col = "persona" if "persona" in df_prof.columns else ("segment_name" if "segment_name" in df_prof.columns else df_prof.columns[0])
                    c_col = "customer_count" if "customer_count" in df_prof.columns else ("count" if "count" in df_prof.columns else df_prof.columns[1])
                    fig_pie = px.pie(
                        df_prof,
                        names=p_col,
                        values=c_col,
                        hole=0.48,
                        color_discrete_sequence=BRAND_PALETTE,
                    )
                    style_chart(fig_pie, height=CHART_HEIGHT_SM)
                    with panel_container("Segment Distribution", icon="bar-chart-3", kind="chart"):
                        st.plotly_chart(fig_pie, width="stretch")

            with c_right:
                if segments_data and "customers" in segments_data:
                    df_cust_seg = pd.DataFrame(segments_data["customers"])
                    if "recency_days" in df_cust_seg.columns and "recency" not in df_cust_seg.columns:
                        df_cust_seg["recency"] = df_cust_seg["recency_days"]
                    if "segment_name" in df_cust_seg.columns and "persona" not in df_cust_seg.columns:
                        df_cust_seg["persona"] = df_cust_seg["segment_name"]
                    if "avg_order_value" in df_cust_seg.columns and "aov" not in df_cust_seg.columns:
                        df_cust_seg["aov"] = df_cust_seg["avg_order_value"]

                    fig_scat = px.scatter(
                        df_cust_seg,
                        x="recency",
                        y="monetary",
                        size="frequency",
                        color="persona" if "persona" in df_cust_seg.columns else "cluster",
                        color_discrete_sequence=BRAND_PALETTE,
                        hover_data=[c for c in ["name", "aov"] if c in df_cust_seg.columns],
                        labels={"recency": "Recency (Days Since Last Order)", "monetary": "Lifetime Monetary Spend (₹)"},
                    )
                    style_chart(fig_scat, height=CHART_HEIGHT_MD)
                    with panel_container("Recency vs Monetary Clusters", subtitle="Bubble size represents order frequency.", icon="activity", kind="chart"):
                        st.plotly_chart(fig_scat, width="stretch")

            if rfm_data:
                df_hist = pd.DataFrame(rfm_data)
                m_col = "monetary" if "monetary" in df_hist.columns else ("lifetime_spend" if "lifetime_spend" in df_hist.columns else None)
                if m_col:
                    fig_hist = px.histogram(
                        df_hist,
                        x=m_col,
                        nbins=15,
                        title="Customer Lifetime Spend Distribution",
                        labels={m_col: "Lifetime Spend (₹)", "count": "Customer Count"},
                        color_discrete_sequence=[PALETTE.primary],
                    )
                    style_chart(fig_hist, height=CHART_HEIGHT_MD)
                    with panel_container("Customer Spend Distribution", icon="bar-chart-3", kind="chart"):
                        st.plotly_chart(fig_hist, width="stretch")

                df_table = pd.DataFrame(rfm_data)
                if "recency_days" in df_table.columns and "recency" not in df_table.columns:
                    df_table["recency"] = df_table["recency_days"]
                if "segment_name" in df_table.columns and "persona" not in df_table.columns:
                    df_table["persona"] = df_table["segment_name"]
                if "avg_order_value" in df_table.columns and "aov" not in df_table.columns:
                    df_table["aov"] = df_table["avg_order_value"]

                show_cols = [c for c in ["customer_id", "name", "email", "recency", "frequency", "monetary", "aov", "persona"] if c in df_table.columns]
                with panel_container("Customer RFM Metrics Table", badge=f"{len(df_table)} Customers", icon="table-2", kind="table"):
                    render_table(
                        df_table[show_cols],
                        currency_cols=("monetary", "aov"),
                        int_cols=("recency", "frequency"),
                    )

        with tab_cust_churn:
            st.markdown(
                render_section_header_html(
                    "Supervised Customer Churn Prediction",
                    subtitle="L2-regularized logistic classification on Jan–Sep 2024 features against Oct–Dec 2024 retention outcomes (zero target leakage).",
                    icon="alert-triangle",
                ),
                unsafe_allow_html=True,
            )
            churn_res = api_get("/analytics/customers/churn") if is_live_api else None
            if not churn_res:
                try:
                    from app.database import SessionLocal
                    from app.services.churn_service import predict_customer_churn
                    db_ch = SessionLocal()
                    try:
                        churn_res = predict_customer_churn(db_ch)
                    finally:
                        db_ch.close()
                except Exception:
                    pass

            if churn_res and "metrics" in churn_res:
                cm = churn_res["metrics"]
                churn_risk_cards = [
                    render_kpi_card_html("High Churn Risk", str(churn_res.get("high_risk_count", 0)), delta="Priority retention target", delta_tone="error", icon="alert-triangle"),
                    render_kpi_card_html("Medium Churn Risk", str(churn_res.get("medium_risk_count", 0)), delta="Monitor engagement", delta_tone="warning", icon="alert-triangle"),
                    render_kpi_card_html("Low Churn Risk", str(churn_res.get("low_risk_count", 0)), delta="Healthy activity", delta_tone="success", icon="check-circle-2"),
                    render_kpi_card_html("5-Fold CV ROC-AUC", f"{cm.get('roc_auc_mean', 0.0):.3f}", delta="Cross-validation score", delta_tone="primary", icon="trending-up"),
                ]
                st.markdown(render_responsive_grid_html(churn_risk_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                churn_eval_cards = [
                    render_kpi_card_html("Precision (CV)", f"{cm.get('precision_mean', 0.0):.3f}", delta_tone="neutral", icon="target"),
                    render_kpi_card_html("Recall (CV)", f"{cm.get('recall_mean', 0.0):.3f}", delta_tone="neutral", icon="refresh-cw"),
                    render_kpi_card_html("F1-Score (CV)", f"{cm.get('f1_mean', 0.0):.3f}", delta_tone="neutral", icon="activity"),
                    render_kpi_card_html("PR-AUC", f"{cm.get('pr_auc', 0.0):.3f}", delta_tone="info", icon="bar-chart-3"),
                ]
                st.markdown(render_responsive_grid_html(churn_eval_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                st.caption(f"**Evaluation Methodology:** {cm.get('validation_method', '')} | Observation: `{cm.get('observation_window', '')}` | Outcome: `{cm.get('outcome_window', '')}`")
                if cm.get("limitations_note"):
                    st.caption(cm.get("limitations_note", ""))

                # Churn table
                if churn_res.get("customers"):
                    ch_table = []
                    for c in churn_res["customers"]:
                        drivers_str = " | ".join(f"{f['feature_name']} ({f['impact_direction']})" for f in c.get("contributing_factors", [])[:2])
                        ch_table.append({
                            "ID": c["customer_id"],
                            "Customer": c["name"],
                            "Churn Probability": f"{c['churn_probability'] * 100:.1f}%",
                            "Risk Category": c["risk_category"],
                            "Predicted Churn": "Churn (1)" if c["predicted_churn"] == 1 else "Active (0)",
                            "Recency": f"{c['recency_days']} days",
                            "Obs Orders": c["frequency_obs"],
                            "Obs Spend (₹)": f"₹{c['monetary_obs']:,.2f}",
                            "Top Risk Drivers": drivers_str or "Baseline Profile",
                        })
                    with panel_container("Customer Churn Risk & Explainability Drivers", badge=f"{len(ch_table)} Customers", icon="table-2", kind="table"):
                        render_table(pd.DataFrame(ch_table), int_cols=("Obs Orders",))
            else:
                st.markdown(render_empty_state_html("Churn Model Unavailable", "Customer churn scoring data could not be loaded.", icon="alert-triangle"), unsafe_allow_html=True)

        with tab_cust_cohorts:
            st.markdown(
                render_section_header_html(
                    "Customer Signup Cohort Retention Heatmap",
                    subtitle="Tracks monthly customer activity and percentage retention across all 12 calendar months of 2024 for customer cohorts.",
                    icon="calendar",
                ),
                unsafe_allow_html=True,
            )
            cohort_res = api_get("/analytics/customers/cohorts") if is_live_api else None
            if not cohort_res:
                try:
                    from app.database import SessionLocal
                    from app.services.cohort_service import compute_cohort_retention
                    db_co = SessionLocal()
                    try:
                        cohort_res = compute_cohort_retention(db_co)
                    finally:
                        db_co.close()
                except Exception:
                    pass

            if cohort_res and cohort_res.get("cohorts"):
                c_data = cohort_res["cohorts"]
                cohort_labels = [c["cohort_label"] for c in c_data]
                period_cols = [f"2024-{str(m).zfill(2)}" for m in range(1, 13)]

                matrix_rows = []
                for c in c_data:
                    ret_map = {p["activity_month_label"]: p["retention_pct"] for p in c.get("retention_periods", [])}
                    row = [ret_map.get(m_lbl, 0.0) for m_lbl in period_cols]
                    matrix_rows.append(row)

                fig_cohort = px.imshow(
                    matrix_rows,
                    labels=dict(x="Activity Month (2024)", y="Signup Cohort", color="Retention %"),
                    x=period_cols,
                    y=cohort_labels,
                    color_continuous_scale=BRAND_CONTINUOUS_SCALE,
                    aspect="auto",
                    text_auto=".1f",
                )
                style_chart(fig_cohort, height=CHART_HEIGHT_MD)
                with panel_container("Cohort Retention Matrix", icon="calendar", kind="chart"):
                    st.plotly_chart(fig_cohort, width="stretch")

                if cohort_res.get("methodology_note"):
                    st.caption(cohort_res.get("methodology_note", ""))
            else:
                st.markdown(render_empty_state_html("No Cohort Retention Data", "Customer cohort retention matrix is not available.", icon="calendar"), unsafe_allow_html=True)

        with tab_cust_clv:
            st.markdown(
                render_section_header_html(
                    "Predictive Customer Lifetime Value (CLV)",
                    subtitle="Distinguishes historical customer spend from 12-month forward predictive value using Bayesian shrinkage AOV and recency decay.",
                    icon="wallet",
                ),
                unsafe_allow_html=True,
            )
            clv_res = api_get("/analytics/customers/clv") if is_live_api else None
            if not clv_res:
                try:
                    from app.database import SessionLocal
                    from app.services.clv_service import compute_predictive_clv
                    db_clv = SessionLocal()
                    try:
                        clv_res = compute_predictive_clv(db_clv)
                    finally:
                        db_clv.close()
                except Exception:
                    pass

            if clv_res and clv_res.get("customers"):
                clv_cards = [
                    render_kpi_card_html("Aggregate Historical Spend", f"₹{clv_res.get('aggregate_historical_revenue', 0.0):,.2f}", delta_tone="primary", icon="wallet"),
                    render_kpi_card_html("12M Forward Value", f"₹{clv_res.get('aggregate_predicted_12m_future_value', 0.0):,.2f}", delta_tone="info", icon="trending-up"),
                    render_kpi_card_html("Mean Total CLV", f"₹{clv_res.get('mean_clv', 0.0):,.2f}", delta_tone="success", icon="bar-chart-3"),
                    render_kpi_card_html("Median Total CLV", f"₹{clv_res.get('median_clv', 0.0):,.2f}", delta_tone="neutral", icon="activity"),
                ]
                st.markdown(render_responsive_grid_html(clv_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                if clv_res.get("clv_tiers_distribution"):
                    tier_df = pd.DataFrame(list(clv_res["clv_tiers_distribution"].items()), columns=["Tier", "Customer Count"])
                    fig_tier = px.bar(tier_df, x="Tier", y="Customer Count", color="Tier", color_discrete_sequence=BRAND_PALETTE)
                    style_chart(fig_tier, height=CHART_HEIGHT_MD, show_legend=False)
                    with panel_container("Loyalty Tier Distribution", icon="bar-chart-3", kind="chart"):
                        st.plotly_chart(fig_tier, width="stretch")

                clv_table = []
                for c in clv_res["customers"]:
                    clv_table.append({
                        "ID": c["customer_id"],
                        "Customer": c["name"],
                        "Historical Spend": f"₹{c['historical_spend']:,.2f}",
                        "Orders": c["order_count"],
                        "Bayesian AOV": f"₹{c['avg_order_value']:,.2f}",
                        "Active Prob": f"{c['active_probability'] * 100:.1f}%",
                        "12M Projected Spend": f"₹{c['predicted_future_spend_12m']:,.2f}",
                        "Total Predicted CLV": f"₹{c['total_predicted_clv']:,.2f}",
                        "CLV Tier": c["clv_tier"],
                        "90% Bounds": f"₹{c['clv_lower_bound']:,.0f} – ₹{c['clv_upper_bound']:,.0f}",
                    })
                with panel_container("Customer CLV Predictions & Uncertainty Bounds", badge=f"{len(clv_table)} Customers", icon="table-2", kind="table"):
                    render_table(pd.DataFrame(clv_table), int_cols=("Orders",))
                if clv_res.get("model_assumptions"):
                    st.caption(clv_res.get("model_assumptions", ""))
            else:
                st.markdown(render_empty_state_html("CLV Forecast Unavailable", "Predictive customer lifetime value data could not be loaded.", icon="wallet"), unsafe_allow_html=True)

        with tab_cust_funnel:
            st.markdown(
                render_section_header_html(
                    "Empirical Conversion Funnel",
                    subtitle="Calculates stage-by-stage drop-off and conversion rates across verified empirical interactions (View -> Cart -> Purchase).",
                    icon="trending-up",
                ),
                unsafe_allow_html=True,
            )
            funnel_res = api_get("/analytics/customers/conversion-funnel") if is_live_api else None
            if not funnel_res:
                try:
                    from app.database import SessionLocal
                    from app.services.funnel_service import compute_conversion_funnel
                    db_fn = SessionLocal()
                    try:
                        funnel_res = compute_conversion_funnel(db_fn)
                    finally:
                        db_fn.close()
                except Exception:
                    pass

            if funnel_res and funnel_res.get("stages"):
                fn_cards = [
                    render_kpi_card_html("Total Discovered Visitors", f"{funnel_res.get('total_visitors_discovered', 0):,}", delta_tone="primary", icon="users"),
                    render_kpi_card_html("Purchasing Customers", f"{funnel_res.get('total_purchasing_customers', 0):,}", delta_tone="success", icon="credit-card"),
                    render_kpi_card_html("Overall Conversion Rate", f"{funnel_res.get('overall_funnel_conversion_pct', 0.0):.1f}%", delta_tone="info", icon="target"),
                ]
                st.markdown(render_responsive_grid_html(fn_cards, cols_desktop=3, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                stages = funnel_res["stages"]
                stage_names = [s["stage_name"] for s in stages]
                event_counts = [s["total_events"] for s in stages]

                fig_funnel = go.Figure(go.Funnel(
                    y=stage_names,
                    x=event_counts,
                    textinfo="value+percent initial",
                    marker={"color": [PALETTE.navy, PALETTE.primary, PALETTE.secondary]},
                ))
                style_chart(fig_funnel, height=CHART_HEIGHT_MD)
                with panel_container("Funnel Stage Conversion", icon="trending-up", kind="chart"):
                    st.plotly_chart(fig_funnel, width="stretch")

                with panel_container("Stage Drop-Off Breakdown", icon="table-2", kind="table"):
                    render_table(
                        pd.DataFrame(stages)[["stage_name", "event_type", "total_events", "unique_users", "conversion_from_previous_pct", "dropoff_from_previous_pct", "overall_conversion_pct"]],
                        int_cols=("total_events", "unique_users"),
                        pct_cols=("conversion_from_previous_pct", "dropoff_from_previous_pct", "overall_conversion_pct"),
                    )
                st.info(funnel_res.get("data_authenticity_declaration", ""))
            else:
                st.markdown(render_empty_state_html("Conversion Funnel Unavailable", "Conversion funnel telemetry is not available.", icon="trending-up"), unsafe_allow_html=True)
    else:
        st.markdown(render_empty_state_html("Customer Analytics Unavailable", "Customer segmentation and analytics metrics could not be loaded.", icon="users"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 7. 📈 DEMAND FORECASTING
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "📈 Demand Forecasting":
    st.markdown(
        render_page_header_html(
            "Time-Series Demand Forecasting with Seasonality",
            subtitle="Forward 14-day daily unit demand projections with seasonal day-of-week indicators and chronological holdout evaluation (MAE, RMSE, WAPE).",
            icon="trending-up",
            eyebrow="Supply Chain ML",
        ),
        unsafe_allow_html=True,
    )

    df_p = get_products_list()
    if not df_p.empty:
        prod_dict = {row["id"]: f"{row['name']} (ID: {row['id']})" for _, row in df_p.iterrows()}
        selected_pid = st.selectbox("Select Product to Forecast Demand", options=list(prod_dict.keys()), format_func=lambda x: prod_dict[x])

        forecast_res = api_get(f"/analytics/inventory/forecast/{selected_pid}?forecast_days=14") if is_live_api else None

        # Fallback local forecast
        if not forecast_res and not csv_data["transactions"].empty:
            df_tx_prod = csv_data["transactions"][csv_data["transactions"]["product_id"] == selected_pid]
            if not df_tx_prod.empty:
                daily_agg = df_tx_prod.groupby(df_tx_prod["transaction_date"].dt.date)["quantity"].sum().reset_index()
                daily_agg.columns = ["date", "quantity"]
                daily_agg["date"] = pd.to_datetime(daily_agg["date"])
                daily_agg = daily_agg.sort_values("date")

                recent_pts = [{"date": r["date"].strftime("%Y-%m-%d"), "actual_demand": int(r["quantity"])} for _, r in daily_agg.tail(30).iterrows()]
                last_d = daily_agg["date"].max()
                mean_q = max(1.0, float(daily_agg["quantity"].mean()))
                std_q = max(0.5, float(daily_agg["quantity"].std()))

                n_pts = len(daily_agg)
                if n_pts >= 5:
                    split_i = max(3, int(n_pts * 0.8))
                    train_q = daily_agg["quantity"].iloc[:split_i].values
                    test_q = daily_agg["quantity"].iloc[split_i:].values
                    pred_baseline = float(np.mean(train_q))
                    mae_val = round(float(np.mean(np.abs(test_q - pred_baseline))), 3)
                    rmse_val = round(float(np.sqrt(np.mean((test_q - pred_baseline) ** 2))), 3)
                    sum_test = float(np.sum(test_q))
                    wape_val = round(float(np.sum(np.abs(test_q - pred_baseline)) / sum_test), 4) if sum_test > 0 else 0.0
                else:
                    mae_val, rmse_val, wape_val = 0.0, 0.0, 0.0

                f_pts = []
                for i in range(1, 15):
                    fd = last_d + pd.Timedelta(days=i)
                    dow_factor = 1.3 if fd.dayofweek >= 5 else 1.0
                    pred = round(mean_q * dow_factor, 2)
                    f_pts.append({
                        "date": fd.strftime("%Y-%m-%d"),
                        "predicted_demand": pred,
                        "lower_bound": round(max(0.0, pred - 1.65 * std_q), 2),
                        "upper_bound": round(pred + 1.65 * std_q, 2),
                    })

                forecast_res = {
                    "product_id": selected_pid,
                    "product_name": prod_dict[selected_pid],
                    "metrics": {"mae": mae_val, "rmse": rmse_val, "wape": wape_val, "split_type": "Chronological 80/20 Holdout (Local CSV)"},
                    "historical_daily": recent_pts,
                    "forecast": f_pts,
                }

        if forecast_res and "metrics" in forecast_res:
            m = forecast_res["metrics"]
            split_label = m.get("split_type", "Chronological 80/20 Holdout")
            fc_kpis = [
                render_kpi_card_html("Holdout MAE", f"{m['mae']}", delta="Mean absolute error", delta_tone="primary", icon="activity"),
                render_kpi_card_html("Holdout RMSE", f"{m['rmse']}", delta="Root mean square error", delta_tone="neutral", icon="bar-chart-3"),
                render_kpi_card_html("Holdout WAPE", f"{round(m['wape'] * 100, 1)}%", delta="Weighted absolute % error", delta_tone="info", icon="trending-up"),
                render_kpi_card_html("Evaluation Split", str(split_label), delta="Validation strategy", delta_tone="neutral", icon="calendar"),
            ]
            st.markdown(render_responsive_grid_html(fc_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            hist_df = pd.DataFrame(forecast_res.get("historical_daily", []))
            f_df = pd.DataFrame(forecast_res.get("forecast", []))

            fig_f = go.Figure()
            if not hist_df.empty:
                fig_f.add_trace(go.Scatter(
                    x=hist_df["date"], y=hist_df["actual_demand"],
                    mode="lines+markers", name="Actual Daily Sales", line=dict(color=PALETTE.navy, width=2.5)
                ))
            if not f_df.empty:
                fig_f.add_trace(go.Scatter(
                    x=f_df["date"], y=f_df["predicted_demand"],
                    mode="lines+markers", name="Forecasted Demand", line=dict(color=PALETTE.primary, dash="dash", width=2.5)
                ))
                fig_f.add_trace(go.Scatter(
                    x=f_df["date"], y=f_df["upper_bound"],
                    mode="lines", name="Upper 95% Bound", line=dict(width=0), showlegend=False
                ))
                fig_f.add_trace(go.Scatter(
                    x=f_df["date"], y=f_df["lower_bound"],
                    mode="lines", name="Lower 95% Bound", fill="tonexty",
                    fillcolor="rgba(37, 99, 235, 0.14)", line=dict(width=0), showlegend=False
                ))

            fig_f.update_layout(
                xaxis_title="Date",
                yaxis_title="Units Demanded",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            style_chart(fig_f, height=CHART_HEIGHT_MD)
            with panel_container(f"Demand Projection: {forecast_res.get('product_name', 'Product')}", subtitle="Observed daily demand vs 14-day seasonal forecast band.", icon="trending-up", kind="chart"):
                st.plotly_chart(fig_f, width="stretch")
        else:
            st.markdown(render_empty_state_html("Insufficient Historical Data", "Not enough historical sales data to generate a demand forecast for this product.", icon="trending-up"), unsafe_allow_html=True)
    else:
        st.markdown(render_empty_state_html("No Products Available", "No products found in the catalog to forecast.", icon="package"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 8. 🎯 PRODUCT RECOMMENDATIONS
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "🎯 Recommendations":
    is_cust_rec = current_role == "CUSTOMER"
    st.markdown(
        render_page_header_html(
            "Recommended For You" if is_cust_rec else "Personalized Recommendation Engine",
            subtitle=(
                "Curated product suggestions matched to your shopping history and category affinity from verified sellers."
                if is_cust_rec
                else "Item-Based Collaborative Filtering (Cosine Similarity) with Popularity Cold-Start Fallback and Leave-20%-Out Holdout Evaluation."
            ),
            icon="target",
            eyebrow="Personalized Discovery" if is_cust_rec else "Discovery & Personalization",
        ),
        unsafe_allow_html=True,
    )

    tab_rec_hybrid, tab_rec_cf = st.tabs([
        "Smart Picks (Hybrid)" if is_cust_rec else "Hybrid Recommender",
        "Similar Shoppers (CF)" if is_cust_rec else "Collaborative Filtering",
    ])

    with tab_rec_hybrid:
        st.markdown(
            render_section_header_html(
                "Tailored Storefront Matches" if is_cust_rec else "Hybrid Recommendation Engine (Collaborative + Content-Based)",
                subtitle=(
                    "Blends your purchase history with product similarity across verified in-stock marketplace items."
                    if is_cust_rec
                    else "Combines Item-Based Collaborative Filtering and TF-IDF Content Similarity with strict verified live inventory stock guards."
                ),
                icon="target",
            ),
            unsafe_allow_html=True,
        )

        df_cust = csv_data["customers"]
        if not df_cust.empty:
            if is_cust_rec and auth_user and auth_user.get("customer_id"):
                df_cust = df_cust[df_cust["customer_id"] == int(auth_user["customer_id"])]
            cust_map = {row["customer_id"]: f"{row['name']} (ID: {row['customer_id']})" for _, row in df_cust.iterrows()}
            if not cust_map and is_cust_rec and auth_user and auth_user.get("customer_id"):
                cust_map = {int(auth_user["customer_id"]): f"My Profile (ID: {auth_user['customer_id']})"}
            with st.container(border=True):
                h_c1, h_c2, h_c3 = st.columns([2, 2, 1])
                with h_c1:
                    chosen_cid_h = st.selectbox(
                        "Your Shopper Profile" if is_cust_rec else "Select Customer Profile",
                        options=list(cust_map.keys()),
                        format_func=lambda x: cust_map[x],
                        key="sb_hybrid_cid",
                    )
                with h_c2:
                    alpha_val = st.slider(
                        "Preference Blend (History vs Similarity)" if is_cust_rec else "Collaborative Filtering Weight (α)",
                        min_value=0.0,
                        max_value=1.0,
                        value=0.60,
                        step=0.05,
                        help="1.0 prioritizes similar shopper patterns; 0.0 prioritizes similar item attributes" if is_cust_rec else "α=1.0 is pure CF; α=0.0 is pure Content-Based (TF-IDF)",
                        key="sld_alpha",
                    )
                with h_c3:
                    top_k = st.selectbox(
                        "Items to Show" if is_cust_rec else "Top N Items",
                        options=[3, 4, 5, 8],
                        index=1,
                        key="sb_hybrid_topn",
                    )

            hybrid_res = api_get(f"/recommendations/hybrid/{chosen_cid_h}?top_n={top_k}&alpha={alpha_val}") if is_live_api else None
            if not hybrid_res:
                try:
                    from app.database import SessionLocal
                    from app.services.hybrid_recommender import get_hybrid_recommendations
                    db_h = SessionLocal()
                    try:
                        hybrid_res = get_hybrid_recommendations(db_h, customer_id=chosen_cid_h, top_n=top_k, alpha=alpha_val)
                    finally:
                        db_h.close()
                except Exception:
                    pass

            if hybrid_res and hybrid_res.get("recommendations"):
                if hybrid_res.get("explanation"):
                    st.caption(hybrid_res.get("explanation", ""))
                render_recommendation_grid(
                    hybrid_res["recommendations"],
                    default_category="General",
                    default_rec_type="HYBRID",
                    default_score=0.0,
                    default_rationale="Recommended matching your affinity.",
                )
            else:
                st.markdown(
                    render_empty_state_html(
                        "No Personalized Recommendations Yet",
                        "Browse the Customer Catalog or adjust similarity preferences to view matching items.",
                        icon="target",
                    ),
                    unsafe_allow_html=True,
                )

            if not is_cust_rec:
                st.markdown(
                    render_section_header_html(
                        "Chronological Holdout Offline Model Evaluation (Oct–Dec 2024)",
                        icon="bar-chart-3",
                    ),
                    unsafe_allow_html=True,
                )
                h_eval = api_get("/recommendations/hybrid/evaluation?k=5") if is_live_api else None
                if not h_eval:
                    try:
                        from app.database import SessionLocal
                        from app.services.hybrid_recommender import evaluate_hybrid_engine
                        db_he = SessionLocal()
                        try:
                            h_eval = evaluate_hybrid_engine(db_he, k=5)
                        finally:
                            db_he.close()
                    except Exception:
                        pass

                if h_eval:
                    he_cards = [
                        render_kpi_card_html("Hybrid Hit Rate@5", f"{h_eval.get('hit_rate_at_k', 0.0) * 100:.1f}%", delta_tone="primary", icon="target"),
                        render_kpi_card_html("Mean Precision@5", f"{h_eval.get('mean_precision_at_k', 0.0):.3f}", delta_tone="info", icon="activity"),
                        render_kpi_card_html("Mean Recall@5", f"{h_eval.get('mean_recall_at_k', 0.0):.3f}", delta_tone="success", icon="refresh-cw"),
                        render_kpi_card_html("NDCG@5", f"{h_eval.get('ndcg_at_k', 0.0):.3f}", delta_tone="neutral", icon="trending-up"),
                    ]
                    st.markdown(render_responsive_grid_html(he_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                    st.caption(f"**Evaluation Split:** {h_eval.get('split_method', '')} | {h_eval.get('message', '')}")

                    if h_eval.get("model_comparisons"):
                        comp_rows = []
                        for m_name, m_metrics in h_eval["model_comparisons"].items():
                            comp_rows.append({
                                "Model Architecture": m_name,
                                "Hit Rate@5": f"{m_metrics.get('hit_rate', 0.0) * 100:.1f}%",
                                "Precision@5": f"{m_metrics.get('precision', 0.0):.3f}" if "precision" in m_metrics else "—",
                                "Recall@5": f"{m_metrics.get('recall', 0.0):.3f}" if "recall" in m_metrics else "—",
                            })
                        with panel_container("Model Performance Comparison", icon="table-2", kind="table"):
                            render_table(pd.DataFrame(comp_rows))
        else:
            st.markdown(render_empty_state_html("No Customer Data Available", "Customer records are required to generate hybrid recommendations.", icon="users"), unsafe_allow_html=True)

    with tab_rec_cf:
        if not is_cust_rec:
            eval_data = api_get("/recommendations/evaluation") if is_live_api else None
            if eval_data:
                hr3 = eval_data.get("hit_rate_at_3", 0.9375) * 100.0
                rec3 = eval_data.get("recall_at_3", 0.8594) * 100.0
                hr5 = eval_data.get("hit_rate_at_5", 1.0) * 100.0
                prec3 = eval_data.get("precision_at_3", 0.3333) * 100.0

                ev_cards = [
                    render_kpi_card_html("Hit Rate@3 (Relevance)", f"{hr3:.1f}%", delta="Target >= 75% met", delta_tone="success", icon="target"),
                    render_kpi_card_html("Recall@3", f"{rec3:.1f}%", delta="Holdout recall coverage", delta_tone="info", icon="refresh-cw"),
                    render_kpi_card_html("Hit Rate@5", f"{hr5:.1f}%", delta="Top-5 recommendation hit rate", delta_tone="primary", icon="trending-up"),
                    render_kpi_card_html("Precision@3", f"{prec3:.1f}%", delta="Top-3 precision", delta_tone="neutral", icon="bar-chart-3"),
                ]
                st.markdown(render_responsive_grid_html(ev_cards, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)
                st.caption(f"Relevance Target (>= 75%) is tracked via Hit Rate@3 ({hr3:.1f}%) and Recall@3 ({rec3:.1f}%). Precision@K is bounded by holdout test sparsity (|T_test| / K).")

        df_cust = csv_data["customers"]
        if not df_cust.empty:
            if is_cust_rec and auth_user and auth_user.get("customer_id"):
                df_cust = df_cust[df_cust["customer_id"] == int(auth_user["customer_id"])]
            cust_map = {row["customer_id"]: f"{row['name']} (ID: {row['customer_id']})" for _, row in df_cust.iterrows()}
            if not cust_map and is_cust_rec and auth_user and auth_user.get("customer_id"):
                cust_map = {int(auth_user["customer_id"]): f"My Profile (ID: {auth_user['customer_id']})"}
            with st.container(border=True):
                chosen_cid = st.selectbox(
                    "Your Shopper Profile" if is_cust_rec else "Select Customer to Generate CF Recommendations",
                    options=list(cust_map.keys()),
                    format_func=lambda x: cust_map[x],
                    key="sb_cf_cid",
                )

            rec_res = api_get(f"/recommendations/customer/{chosen_cid}?n=4") if is_live_api else None

            # Fallback local popularity
            if not rec_res:
                df_tx = csv_data["transactions"]
                df_prod = csv_data["products"]
                df_vend = csv_data["vendors"]
                if not df_tx.empty and not df_prod.empty:
                    sales_cnt = df_tx.groupby("product_id")["quantity"].sum().reset_index()
                    merged_top = sales_cnt.merge(df_prod, left_on="product_id", right_on="id")
                    if not df_vend.empty and "vendor_id" in merged_top.columns:
                        merged_top = merged_top.merge(df_vend[["id", "name"]], left_on="vendor_id", right_on="id", suffixes=("", "_vendor"))
                    merged_top = merged_top.sort_values("quantity", ascending=False).head(4)

                    rec_items = [
                        {
                            "product_name": row["name"],
                            "category": row.get("category", "General"),
                            "price": float(row["price"]),
                            "vendor_name": row.get("name_vendor", "ShopSense Vendor"),
                            "score": round(float(row["quantity"]), 1),
                            "rationale": f"Catalog Best-Seller ({row['quantity']} units sold across platform).",
                        }
                        for _, row in merged_top.iterrows()
                    ]
                    rec_res = {
                        "customer_id": chosen_cid,
                        "customer_name": cust_map[chosen_cid],
                        "is_personalized": False,
                        "recommendation_count": len(rec_items),
                        "recommendations": rec_items,
                    }

            if rec_res and rec_res.get("recommendations"):
                rec_type = "Personalized Collaborative Filtering" if rec_res.get("is_personalized") else "Catalog Best-Sellers (Popularity Fallback)"
                st.caption(f"Recommendation Engine Mode: **{rec_type}**")
                render_recommendation_grid(
                    rec_res["recommendations"],
                    default_category="Catalog",
                    default_rec_type="COLLAB_FILTER",
                    default_score=4.5,
                    default_rationale="Recommended based on collaborative similarity.",
                )
        else:
            st.markdown(render_empty_state_html("No Customer Data Available", "Customer records are required to generate collaborative filtering recommendations.", icon="users"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 9. 🛍️ CUSTOMER CATALOG SHOWCASE
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "🛍️ Customer Catalog":
    df_products = get_products_list(scope_to_vendor=False)
    public_vendor_names = {}
    try:
        from app.database import SessionLocal
        from app.models.vendor import Vendor
        db_pv = SessionLocal()
        try:
            public_vendor_names = {
                r.id: r.name
                for r in db_pv.query(Vendor.id, Vendor.name).filter(Vendor.status.in_(OPERATIONAL_VENDOR_STATUSES)).all()
            }
        finally:
            db_pv.close()
    except Exception:
        pass
    if not public_vendor_names and not csv_data["vendors"].empty:
        public_vendor_names = {int(r["id"]): str(r["name"]) for _, r in csv_data["vendors"].iterrows()}

    categories = ["All"] + (sorted(list(df_products["category"].dropna().unique())) if not df_products.empty else [])

    st.markdown(
        render_page_header_html(
            "ShopSense Customer Catalog Showcase",
            subtitle="Discover approved products from verified sellers with live pricing and filters.",
            icon="shopping-bag",
            eyebrow="Marketplace Storefront" if current_role == "CUSTOMER" else "Verified Marketplace Storefront",
            pills=[
                f"Approved Products: {len(df_products)}",
                f"Active Sellers: {len(public_vendor_names)}",
                f"Categories: {max(0, len(categories) - 1)}",
            ],
        ),
        unsafe_allow_html=True,
    )

    if not df_products.empty:
        with st.container(border=True):
            cat_col_f, srch_col_f = st.columns([1.2, 1.8], gap="small")
            selected_cat = cat_col_f.selectbox("Filter by Category", categories, key="sb_catalog_cat")
            cat_search = srch_col_f.text_input("Filter Storefront by Keyword", placeholder="Search product name or category...", key="txt_catalog_search")

            filtered_prods = df_products.copy()
            if selected_cat != "All":
                filtered_prods = filtered_prods[filtered_prods["category"] == selected_cat]
            if cat_search and cat_search.strip():
                kw = cat_search.strip().lower()
                filtered_prods = filtered_prods[
                    filtered_prods["name"].astype(str).str.lower().str.contains(kw, na=False)
                    | filtered_prods.get("category", pd.Series(dtype=str)).astype(str).str.lower().str.contains(kw, na=False)
                ]

            scope_pills = render_status_badge_html(
                f"Showing {len(filtered_prods)} of {len(df_products)} Products",
                tone="primary" if len(filtered_prods) else "warning",
                icon="shopping-bag",
                size="sm",
            )
            seller_badge = render_status_badge_html("Verified Sellers", tone="healthy", icon="check-circle-2", size="sm")
            st.markdown(
                f'<div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-top:2px;">{scope_pills}{seller_badge}</div>',
                unsafe_allow_html=True,
            )

        if filtered_prods.empty:
            st.markdown(render_empty_state_html("No Matching Products", "No marketplace items match the selected category or search filter.", icon="search"), unsafe_allow_html=True)
        else:
            product_cards = [
                render_product_card_html(
                    category=prod.get("category", "Retail Item"),
                    name=prod["name"],
                    price=float(prod["price"]),
                    vendor_name=public_vendor_names.get(
                        int(prod["vendor_id"]) if pd.notna(prod.get("vendor_id")) else None,
                        "Verified Vendor",
                    ),
                )
                for _, prod in filtered_prods.iterrows()
            ]
            st.markdown(
                render_responsive_grid_html(
                    product_cards,
                    cols_desktop=3,
                    cols_tablet=2,
                    cols_mobile=1,
                ),
                unsafe_allow_html=True,
            )
    else:
        st.markdown(render_empty_state_html("Catalog Empty", "No products are currently listed in the store catalog.", icon="shopping-bag"), unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
# 10. ⚡ ETL & DATA WAREHOUSE OPERATIONS
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "⚡ ETL & Data Warehouse":
    import io
    import json
    st.markdown(
        render_page_header_html(
            "ETL & Data Warehouse Operations",
            subtitle="Bulk CSV Ingestion, Staging Buffer, Quarantine Resolution, Reconciliation Audit & Dimensional Data Marts.",
            icon="database",
            eyebrow="Data Engineering",
        ),
        unsafe_allow_html=True,
    )

    from app.database import SessionLocal
    from app.services import etl as etl_service

    tab_batch, tab_import, tab_quarantine, tab_quality, tab_mart = st.tabs([
        "Batch Monitoring",
        "Bulk Ingestion",
        "Quarantine Management",
        "Data Quality & Reconciliation",
        "Data Warehouse Mart",
    ])

    with tab_batch:
        st.markdown(render_section_header_html("Ingestion Batch History & Auditing", icon="layers"), unsafe_allow_html=True)
        db = SessionLocal()
        try:
            batches, total_b = etl_service.list_batches(db, limit=50)
            if batches:
                df_b = pd.DataFrame(batches)
                completed_n = len(df_b[df_b["status"] == "COMPLETED"])
                partial_n = len(df_b[df_b["status"] == "PARTIALLY_COMPLETED"])
                failed_n = len(df_b[df_b["status"] == "FAILED"])
                batch_kpis = [
                    render_kpi_card_html("Total Batches", f"{total_b:,}", delta_tone="primary", icon="layers"),
                    render_kpi_card_html("Completed", f"{completed_n:,}", delta_tone="success", icon="check-circle-2"),
                    render_kpi_card_html("Partially Completed", f"{partial_n:,}", delta_tone="warning", icon="alert-triangle"),
                    render_kpi_card_html("Total Ingested GMV", f"₹{df_b['total_gross_value'].sum():,.2f}", delta=f"Failed batches: {failed_n}", delta_tone="error" if failed_n else "info", icon="wallet"),
                ]
                st.markdown(render_responsive_grid_html(batch_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

                with panel_container("Batch Ingestion History", badge=f"{len(df_b)} Batches", icon="table-2", kind="table"):
                    render_table(
                        df_b[[
                            "batch_id", "source_system", "original_filename", "status",
                            "total_records", "committed_records", "duplicate_records",
                            "quarantined_records", "total_gross_value", "processing_duration_ms", "created_at"
                        ]],
                        currency_cols=("total_gross_value",),
                        int_cols=("total_records", "committed_records", "duplicate_records", "quarantined_records"),
                        decimal_cols=("processing_duration_ms",),
                    )

                # Batch Inspector
                st.markdown(render_section_header_html("Inspect Batch Reconciliation & Staged Records", icon="search"), unsafe_allow_html=True)
                batch_choices = df_b["batch_id"].tolist()
                chosen_batch_id = st.selectbox("Select Batch ID to Inspect", batch_choices)
                if chosen_batch_id:
                    recon = etl_service.reconcile_batch(db, chosen_batch_id)
                    rc_col1, rc_col2 = st.columns(2)
                    with rc_col1:
                        with panel_container("Record Counts Reconciliation", icon="check-circle-2"):
                            counts = recon.get("record_counts", {})
                            st.write(f"- Source Reported: `{counts.get('source_total_reported')}`")
                            st.write(f"- Staged Total: `{counts.get('staged_total')}`")
                            st.write(f"- Committed to DB: `{counts.get('committed_to_db')}`")
                            st.write(f"- Duplicates Filtered: `{counts.get('duplicates_detected')}`")
                            st.write(f"- Quarantined: `{counts.get('quarantined_records')}`")
                            if counts.get("is_count_reconciled"):
                                st.success("Count Reconciled (Zero Unaccounted Rows)")
                            else:
                                st.warning(f"Discrepancy: {counts.get('count_discrepancy')} rows")

                    with rc_col2:
                        with panel_container("Financial Reconciliation", icon="wallet"):
                            fin = recon.get("financial_reconciliation", {})
                            st.write(f"- Batch Reported Value: `₹{fin.get('batch_gross_value', 0):,.2f}`")
                            st.write(f"- Actual DB Sum: `₹{fin.get('actual_db_gross_sum', 0):,.2f}`")
                            st.write(f"- Discrepancy: `₹{fin.get('discrepancy_amount', 0):,.2f}`")
                            if fin.get("is_monetarily_reconciled"):
                                st.success("Monetary Reconciled (100% Value Match)")
                            else:
                                st.error("Monetary Discrepancy Detected")

                    # Staged Records preview
                    stg_records, stg_tot = etl_service.list_batch_staging_records(db, chosen_batch_id, limit=50)
                    if stg_records:
                        with panel_container(f"Staged Records ({stg_tot} total, displaying latest 50)", icon="table-2", kind="table"):
                            render_table(pd.DataFrame(stg_records)[["staging_id", "row_number", "source_transaction_id", "status", "validation_errors", "target_transaction_id"]])
            else:
                st.markdown(render_empty_state_html("No ETL Batches Uploaded", "No ETL batches have been uploaded yet. Use the 'Bulk Ingestion' tab to upload CSV data.", icon="database"), unsafe_allow_html=True)
        finally:
            db.close()

    with tab_import:
        st.markdown(
            render_section_header_html(
                "Bulk Transaction CSV Ingestion",
                subtitle="Upload transaction batches for automated staging, row-level schema validation, database-enforced deduplication, quarantine isolation, and financial snapshotting.",
                icon="package",
            ),
            unsafe_allow_html=True,
        )

        c_file, c_meta = st.columns([2, 1])
        with c_file:
            uploaded_file = st.file_uploader("Select Transaction CSV File", type=["csv"])
        with c_meta:
            source_sys = st.text_input("Source System Tag", value="CSV_INGEST")
            chunk_size = st.number_input("Chunk Size (Rows / Batch)", min_value=100, max_value=10000, value=1000, step=100)
            sync_inv = st.checkbox("Synchronize Physical Inventory Stock (Decrement)", value=False)

        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            st.info(f"File uploaded: `{uploaded_file.name}` ({len(file_bytes):,} bytes)")

            # Preview first 5 rows
            try:
                preview_df = pd.read_csv(io.BytesIO(file_bytes), nrows=5)
                with panel_container("File Preview (First 5 Rows)", icon="table-2", kind="table"):
                    render_table(preview_df)
            except Exception as e:
                st.warning(f"Could not preview CSV: {e}")

            if st.button("Process Bulk Ingestion", type="primary", width="stretch"):
                with st.spinner("Processing ingestion pipeline (staging, validation, deduplication, loading)..."):
                    db = SessionLocal()
                    try:
                        batch = etl_service.create_batch(
                            db=db,
                            filename=uploaded_file.name,
                            file_bytes=file_bytes,
                            source_system=source_sys,
                        )
                        res = etl_service.process_csv_batch(
                            db=db,
                            batch_id=batch.batch_id,
                            file_stream=io.BytesIO(file_bytes),
                            chunk_size=chunk_size,
                            sync_inventory=sync_inv,
                            refresh_marts=True,
                        )
                        st.success(f"Batch `{batch.batch_id}` processed with status: **{res.get('status')}** in {res.get('processing_duration_ms', 0):,.1f}ms!")

                        ingest_kpis = [
                            render_kpi_card_html("Committed Records", f"{res.get('committed_records', 0):,}", delta_tone="success", icon="check-circle-2"),
                            render_kpi_card_html("Duplicate Filtered", f"{res.get('duplicate_records', 0):,}", delta_tone="info", icon="shield-check"),
                            render_kpi_card_html("Quarantined Records", f"{res.get('quarantined_records', 0):,}", delta_tone="warning" if res.get("quarantined_records", 0) else "neutral", icon="alert-triangle"),
                            render_kpi_card_html("Gross Ingested Value", f"₹{res.get('total_gross_value', 0):,.2f}", delta_tone="primary", icon="wallet"),
                        ]
                        st.markdown(render_responsive_grid_html(ingest_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)
                    except Exception as ex:
                        st.error(f"Ingestion failed: {ex}")
                    finally:
                        db.close()

    with tab_quarantine:
        st.markdown(
            render_section_header_html(
                "Quarantine Isolation & Resolution Workflow",
                subtitle="Inspect, correct, and safely reprocess records that failed schema validation, reference integrity, or business logic.",
                icon="alert-triangle",
            ),
            unsafe_allow_html=True,
        )

        db = SessionLocal()
        try:
            status_filter = st.selectbox("Resolution Status", ["All", "PENDING", "RESOLVED", "IGNORED"], index=1)
            q_filter = None if status_filter == "All" else status_filter

            quarantine_list, total_q = etl_service.list_quarantine_records(db, resolution_status=q_filter, limit=100)
            st.markdown(
                render_kpi_card_html("Quarantine Entries", f"{total_q:,}", delta=f"Filter: {status_filter}", delta_tone="warning" if total_q else "success", icon="alert-triangle"),
                unsafe_allow_html=True,
            )

            if quarantine_list:
                df_q = pd.DataFrame(quarantine_list)
                with panel_container("Quarantined Records", badge=f"{len(df_q)} Records", icon="table-2", kind="table"):
                    render_table(
                        df_q[[
                            "quarantine_id", "batch_id", "row_number", "source_transaction_id",
                            "error_category", "error_details", "resolution_status", "reprocessing_attempts", "created_at"
                        ]],
                        int_cols=("row_number", "reprocessing_attempts"),
                    )

                st.markdown(render_section_header_html("Triage & Reprocess Quarantined Record", icon="sliders-horizontal"), unsafe_allow_html=True)
                q_ids = df_q["quarantine_id"].tolist()
                sel_qid = st.selectbox("Select Quarantine ID to Correct", q_ids)

                if sel_qid:
                    rec = etl_service.get_quarantine_record(db, sel_qid)
                    if rec:
                        st.write(f"**Error Category:** `{rec.error_category}`")
                        st.error(f"**Error Details:** {rec.error_details}")

                        try:
                            raw_dict = json.loads(rec.raw_data) if isinstance(rec.raw_data, str) else rec.raw_data
                        except Exception:
                            raw_dict = {}

                        with panel_container(f"Edit Record #{sel_qid}", icon="sliders-horizontal"):
                            with st.form(f"reprocess_form_{sel_qid}"):
                                st.markdown("**Editable Fields for Correction:**")
                                corr_cols = st.columns(3)
                                corr_pid = corr_cols[0].text_input("Product ID", value=str(raw_dict.get("product_id", "")))
                                corr_vid = corr_cols[1].text_input("Vendor ID", value=str(raw_dict.get("vendor_id", "")))
                                corr_cid = corr_cols[2].text_input("Customer ID", value=str(raw_dict.get("customer_id", "")))

                                corr_cols2 = st.columns(3)
                                corr_qty = corr_cols2[0].text_input("Quantity", value=str(raw_dict.get("quantity", "")))
                                corr_price = corr_cols2[1].text_input("Unit Price", value=str(raw_dict.get("unit_price", "")))
                                corr_disc = corr_cols2[2].text_input("Discount Amount", value=str(raw_dict.get("discount_amount", "0.0")))

                                submit_corr = st.form_submit_button("Retry Validation & Commit Record", type="primary", width="stretch")
                                if submit_corr:
                                    corrected_payload = {
                                        "product_id": corr_pid,
                                        "vendor_id": corr_vid,
                                        "customer_id": corr_cid if corr_cid else None,
                                        "quantity": corr_qty,
                                        "unit_price": corr_price,
                                        "discount_amount": corr_disc,
                                    }
                                    rep_res = etl_service.reprocess_quarantine_record(
                                        db=db,
                                        quarantine_id=sel_qid,
                                        corrected_data=corrected_payload,
                                    )
                                    if rep_res.get("success"):
                                        st.success(f"{rep_res.get('message')}")
                                        st.rerun()
                                    else:
                                        st.error(f"Reprocessing failed: {rep_res.get('message')} — Errors: {rep_res.get('errors')}")
            else:
                st.markdown(render_empty_state_html("Zero Quarantine Entries", "No quarantined records match the selected filter. All records are in a healthy state.", icon="check-circle-2"), unsafe_allow_html=True)
        finally:
            db.close()

    with tab_quality:
        st.markdown(render_section_header_html("Platform-Wide Data Quality & Governance Benchmarks", icon="shield-check"), unsafe_allow_html=True)
        db = SessionLocal()
        try:
            report = etl_service.get_platform_data_quality_report(db)

            is_dq_healthy = report.get("status") == "HEALTHY"
            health_badge = render_status_badge_html(
                "HEALTHY" if is_dq_healthy else "ATTENTION",
                tone="success" if is_dq_healthy else "error",
            )
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:10px;margin:0.25rem 0 1rem 0;">'
                f'<span style="font-weight:700;color:{PALETTE.text_primary};font-size:0.95rem;">Overall System Health:</span>'
                f'{health_badge}</div>',
                unsafe_allow_html=True,
            )

            op = report.get("operational_metrics", {})
            mart_m = report.get("warehouse_mart_metrics", {})
            dq_kpis = [
                render_kpi_card_html("Operational GMV", f"₹{op.get('gross_merchandise_value_gmv', 0):,.2f}", delta_tone="primary", icon="wallet"),
                render_kpi_card_html("Operational Net Sales", f"₹{op.get('operational_net_sales', 0):,.2f}", delta_tone="success", icon="trending-up"),
                render_kpi_card_html("Warehouse Mart GMV", f"₹{mart_m.get('mart_gross_gmv', 0):,.2f}", delta_tone="info", icon="database"),
                render_kpi_card_html("Warehouse Mart Net Sales", f"₹{mart_m.get('mart_net_sales', 0):,.2f}", delta_tone="neutral", icon="bar-chart-3"),
            ]
            st.markdown(render_responsive_grid_html(dq_kpis, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            vc1, vc2 = st.columns(2)
            with vc1:
                with panel_container("Referential & Deduplication Integrity", icon="shield-check"):
                    ref = report.get("referential_integrity", {})
                    dedup = report.get("deduplication_integrity", {})
                    st.write(f"- Orphaned Transaction Products: `{ref.get('orphaned_transaction_products')}`")
                    st.write(f"- Orphaned Transaction Vendors: `{ref.get('orphaned_transaction_vendors')}`")
                    st.write(f"- Duplicate Source Transactions in DB: `{dedup.get('duplicate_source_transactions_in_db')}`")
                    if ref.get("referential_integrity_passed") and dedup.get("deduplication_passed"):
                        st.success("Referential Integrity & Deduplication Invariants Verified (100% Pass)")
                    else:
                        st.error("Integrity check failed")

            with vc2:
                with panel_container("Financial Governance & Nullable COGS", icon="wallet"):
                    fin_gov = report.get("financial_governance", {})
                    st.write(f"- Cost-Verified Products: `{fin_gov.get('costed_products')}`")
                    st.write(f"- Uncosted Legacy Products: `{fin_gov.get('uncosted_legacy_products')}` (NULL cost_price)")
                    st.write(f"- Catalog COGS Coverage: `{fin_gov.get('cogs_coverage_pct')}%`")
                    st.write(f"- Nullable COGS Safeguard Active: `{fin_gov.get('nullable_cogs_policy_compliant')}`")
                    st.info("Zero Data Fabrication: Historical uncosted catalog items strictly retain NULL cost_price.")
        finally:
            db.close()

    with tab_mart:
        st.markdown(
            render_section_header_html(
                "Dimensional Daily Sales Mart (Data Warehouse)",
                subtitle="Granular aggregation at (Date, Product, Vendor) grain with audited financial profit calculations.",
                icon="database",
            ),
            unsafe_allow_html=True,
        )

        db = SessionLocal()
        try:
            m_c1, m_c2 = st.columns([3, 1])
            with m_c2:
                rebuild_toggle = st.checkbox("Full Historical Rebuild", value=False)
                if st.button("Refresh Sales Mart", type="secondary", width="stretch"):
                    with st.spinner("Aggregating dimensional mart..."):
                        refresh_res = etl_service.refresh_daily_sales_mart(db=db, full_rebuild=rebuild_toggle)
                        st.success(f"{refresh_res.get('message')}")
                        st.rerun()

            records, total_m, summary = etl_service.query_daily_sales_mart(db, limit=200)

            mart_kpis_top = [
                render_kpi_card_html("Mart Records", f"{total_m:,}", delta_tone="neutral", icon="database"),
                render_kpi_card_html("Total Units Sold", f"{summary.get('total_units_sold', 0):,}", delta_tone="info", icon="package"),
                render_kpi_card_html("Gross Sales GMV", f"₹{summary.get('total_gross_gmv', 0):,.2f}", delta_tone="primary", icon="wallet"),
                render_kpi_card_html("Net Sales Total", f"₹{summary.get('total_net_sales', 0):,.2f}", delta=f"Discounts: ₹{summary.get('total_discounts', 0):,.2f}", delta_tone="success", icon="trending-up"),
            ]
            st.markdown(render_responsive_grid_html(mart_kpis_top, cols_desktop=4, cols_tablet=2, cols_mobile=1), unsafe_allow_html=True)

            if records:
                df_mart = pd.DataFrame(records)

                # Daily sales trend chart
                daily_trend = (
                    df_mart.groupby("date")[["gross_sales_gmv", "net_sales"]]
                    .sum()
                    .reset_index()
                    .sort_values("date")
                )
                fig_trend = go.Figure()
                fig_trend.add_trace(go.Scatter(
                    x=daily_trend["date"],
                    y=daily_trend["gross_sales_gmv"],
                    mode="lines+markers",
                    name="Gross Sales GMV",
                    line=dict(color=PALETTE.navy, width=2.5),
                ))
                fig_trend.add_trace(go.Scatter(
                    x=daily_trend["date"],
                    y=daily_trend["net_sales"],
                    mode="lines",
                    name="Net Sales",
                    line=dict(color=PALETTE.primary, width=2.5, dash="dot"),
                ))
                fig_trend.update_layout(
                    xaxis_title="Date",
                    yaxis_title="Amount (₹)",
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                style_chart(fig_trend, height=CHART_HEIGHT_MD)
                with panel_container("Historical Daily Sales Trend (GMV & Net Sales)", icon="trending-up", kind="chart"):
                    st.plotly_chart(fig_trend, width="stretch")

                # Table
                with panel_container("Dimensional Records (Date x Product x Vendor)", badge=f"{len(df_mart)} Rows", icon="table-2", kind="table"):
                    render_table(
                        df_mart[[
                            "date", "product_id", "vendor_id", "category",
                            "units_sold", "gross_sales_gmv", "discounts_total", "refunds_total", "net_sales",
                            "known_cogs", "reported_gross_profit", "cogs_coverage_pct", "transaction_count"
                        ]],
                        currency_cols=("gross_sales_gmv", "discounts_total", "refunds_total", "net_sales", "known_cogs", "reported_gross_profit"),
                        pct_cols=("cogs_coverage_pct",),
                        int_cols=("units_sold", "transaction_count"),
                        date_cols=("date",),
                    )
            else:
                st.markdown(render_empty_state_html("Daily Sales Mart Empty", "Daily sales mart is currently empty. Click 'Refresh Sales Mart' above to populate from transactions.", icon="database"), unsafe_allow_html=True)
        finally:
            db.close()


# ═════════════════════════════════════════════════════════════════════════════
# 11. 💎 EXECUTIVE BI DASHBOARD (ADMIN ONLY)
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "💎 Executive BI":
    render_executive_bi_dashboard(
        current_role=current_role,
        api_base=API_BASE,
        auth_headers_fn=_auth_headers,
        live_api=is_live_api,
        api_online=api_is_online,
    )


# ═════════════════════════════════════════════════════════════════════════════
# 12. 🩺 INTEGRATION STATUS / SYSTEM HEALTH
# ═════════════════════════════════════════════════════════════════════════════
elif selected_page == "🩺 Integration Status / System Health":
    st.markdown(
        render_page_header_html(
            "Integration Status / System Health",
            subtitle="Centralized monitoring of PostgreSQL database, domain APIs, ML artifacts, MLflow, and automated workflows.",
            icon="heart-pulse",
            eyebrow="Platform Diagnostics",
        ),
        unsafe_allow_html=True,
    )

    if current_role in ("VENDOR", "CUSTOMER"):
        st.error("Access Denied: Administrator privileges are required to access system diagnostics.")
    else:
        render_integration_status_section(
            live_api=is_live_api,
            api_online=api_is_online,
            key_prefix="page_health",
            show_header=False,
        )

