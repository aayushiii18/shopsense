"""
dashboard/components.py — Reusable Enterprise Application Shell & UI Components for ShopSense.

Strictly presentation-only builders consuming centralized design tokens (`dashboard/tokens.py`),
local Lucide SVG icons (`dashboard/icons.py`), and shared theme classes (`dashboard/ui_theme.py`).
All dynamic user-facing strings are escaped via `html.escape`. Contains no business logic,
routing, or authorization checks.
"""

from __future__ import annotations

from contextlib import contextmanager
import html
from types import MappingProxyType
from typing import Iterable, Iterator, Mapping, Optional, Sequence, Tuple

from dashboard.icons import LUCIDE_ICONS, render_icon_svg, resolve_icon_name
from dashboard.tokens import PALETTE, STATUS_TOKENS

_TONE_ALIASES: Mapping[str, str] = MappingProxyType({
    "healthy": "healthy",
    "success": "healthy",
    "online": "healthy",
    "active": "healthy",
    "warning": "warning",
    "degraded": "warning",
    "pending": "warning",
    "critical": "critical",
    "error": "critical",
    "danger": "critical",
    "unavailable": "critical",
    "primary": "primary",
    "brand": "primary",
    "info": "info",
    "neutral": "neutral",
    "muted": "neutral",
})

_TONE_BADGE_CLASS: Mapping[str, str] = MappingProxyType({
    "healthy": "badge-healthy",
    "warning": "badge-warning",
    "critical": "badge-critical",
    "primary": "badge-primary",
    "info": "badge-sky",
    "neutral": "badge-neutral",
})

_TONE_DEFAULT_ICON: Mapping[str, str] = MappingProxyType({
    "healthy": "check-circle-2",
    "warning": "alert-triangle",
    "critical": "x-circle",
    "primary": "layers",
    "info": "info",
    "neutral": "clock",
})

_SIDEBAR_STATUS_COLOR: Mapping[str, str] = MappingProxyType({
    "healthy": "#4ADE80",
    "warning": "#FBBF24",
    "neutral": PALETTE.text_muted_on_navy,
})

_ROLE_ICON_NAME: Mapping[str, str] = MappingProxyType({
    "ADMIN": "shield-check",
    "VENDOR": "building-2",
    "CUSTOMER": "user",
})

_ROLE_META_LABEL: Mapping[str, str] = MappingProxyType({
    "ADMIN": "Platform Admin",
    "VENDOR": "Vendor Portal",
    "CUSTOMER": "Shopper Account",
})


def compact_html(markup: str) -> str:
    """Collapse multi-line HTML indentation cleanly so st.markdown never treats markup as code."""
    return " ".join(line.strip() for line in markup.splitlines() if line.strip())


def _normalize_tone(tone: Optional[str], default: str = "neutral") -> str:
    """Normalize semantic tone aliases to a canonical STATUS_TOKENS key."""
    if not isinstance(tone, str):
        return default
    return _TONE_ALIASES.get(tone.strip().lower(), default)


def _render_resolved_icon(
    icon: Optional[str],
    *,
    size: int = 16,
    color: str = PALETTE.primary,
    stroke_width: float = 1.85,
    default: str = "layers",
) -> str:
    """Render an optional Lucide icon cleanly without raising on legacy glyph inputs."""
    if not icon or not isinstance(icon, str) or not icon.strip():
        return ""
    cleaned = icon.strip()
    key = cleaned if cleaned in LUCIDE_ICONS else resolve_icon_name(cleaned, default=default)
    return render_icon_svg(key, size=size, color=color, stroke_width=stroke_width)


def render_status_badge_html(
    label: str,
    *,
    tone: str = "neutral",
    icon: Optional[str] = None,
    size: str = "md",
) -> str:
    """Render a semantic Enterprise status pill using centralized STATUS_TOKENS."""
    canon = _normalize_tone(tone)
    token = STATUS_TOKENS[canon]
    badge_cls = _TONE_BADGE_CLASS[canon]
    size_cls = " sp-badge-sm" if size == "sm" else ""
    icon_svg = (
        _render_resolved_icon(
            icon,
            size=12 if size == "sm" else 13,
            color=token["fg"],
            stroke_width=2.0,
            default=_TONE_DEFAULT_ICON[canon],
        )
        if icon
        else ""
    )
    return (
        f'<span class="sp-badge {badge_cls}{size_cls}">'
        f"{icon_svg}<span>{html.escape(str(label))}</span></span>"
    )


def render_login_header_html(api_live: bool) -> str:
    """Render cohesive integrated ShopSense authentication header inside the unified auth card."""
    brand_svg = render_icon_svg("layers", size=21, color=PALETTE.surface, stroke_width=2.0)
    if api_live:
        conn_pill = render_status_badge_html("Backend API Ready", tone="healthy", icon="check-circle-2", size="sm")
    else:
        conn_pill = render_status_badge_html("Local DB Auth Mode", tone="warning", icon="clock", size="sm")

    return compact_html(f"""
    <div class="ss-auth-header">
        <div class="ss-auth-header-top">
            <div class="ss-auth-brand">
                <div class="ss-auth-brand-mark">{brand_svg}</div>
                <div>
                    <div class="sp-card-title ss-auth-eyebrow">Secure Portal Access</div>
                    <h3 class="ss-auth-title">Welcome to ShopSense</h3>
                </div>
            </div>
            {conn_pill}
        </div>
        <p class="ss-auth-subtitle">
            Sign in with your Admin, Vendor, or Customer credentials to enter your workspace.
        </p>
    </div>
    """)


def render_sidebar_section_header_html(title: str, badge: Optional[str] = None) -> str:
    """Render sidebar section label and optional Enterprise Blue role badge."""
    safe_title = html.escape(title.upper())
    badge_html = (
        f'<span class="ss-sidebar-role-badge">{html.escape(badge.upper())}</span>'
        if badge
        else ""
    )
    return (
        f'<div class="ss-sidebar-section-header">'
        f'<span class="ss-sidebar-section-lbl">{safe_title}</span>'
        f"{badge_html}"
        f"</div>"
    )


def render_sidebar_status_html(label: str, *, tone: str = "healthy", icon: str = "check-circle-2") -> str:
    """Render sidebar backend connectivity status line with local Lucide SVG."""
    svg_color = _SIDEBAR_STATUS_COLOR.get(tone, PALETTE.text_muted_on_navy)
    icon_svg = _render_resolved_icon(icon, size=14, color=svg_color, stroke_width=2.0, default="check-circle-2")
    return (
        f'<div class="ss-sidebar-status">'
        f"{icon_svg}<span>{html.escape(label)}</span>"
        f"</div>"
    )


def render_sidebar_utility_links_html(public_api_url: str, mlflow_ui_url: str) -> str:
    """Render Admin developer utility links cleanly with Lucide external-link icons."""
    safe_api_docs = html.escape(f"{public_api_url.rstrip('/')}/docs", quote=True)
    safe_mlflow = html.escape(mlflow_ui_url, quote=True)
    link_icon = render_icon_svg("external-link", size=13, color=PALETTE.secondary, stroke_width=1.9)
    return compact_html(f"""
    <div class="ss-sidebar-links">
        <a href="{safe_api_docs}" target="_blank" rel="noopener noreferrer">{link_icon}<span>Swagger API Docs</span></a>
        <a href="{safe_mlflow}" target="_blank" rel="noopener noreferrer">{link_icon}<span>MLflow Tracking UI</span></a>
    </div>
    """)


def render_sidebar_account_card_html(
    email: str,
    role: str,
    *,
    vendor_id: Optional[int] = None,
    customer_id: Optional[int] = None,
) -> str:
    """Render signed-in user identity card inside the Enterprise Navy sidebar."""
    role_upper = str(role or "CUSTOMER").upper()
    icon_name = _ROLE_ICON_NAME.get(role_upper, "user")
    icon_svg = render_icon_svg(icon_name, size=15, color=PALETTE.secondary, stroke_width=1.9)
    safe_email = html.escape(email or "user@shopsense.com", quote=True)
    role_meta = _ROLE_META_LABEL.get(role_upper, role_upper)

    scope_pill = ""
    if role_upper == "VENDOR" and vendor_id is not None:
        scope_pill = f'<span class="ss-sidebar-scope-pill">Vendor ID: {html.escape(str(vendor_id))}</span>'
    elif role_upper == "CUSTOMER" and customer_id is not None:
        scope_pill = f'<span class="ss-sidebar-scope-pill">Customer ID: {html.escape(str(customer_id))}</span>'

    return compact_html(f"""
    <div class="ss-sidebar-account">
        <div class="ss-sidebar-account-row">
            <span class="ss-sidebar-account-icon">{icon_svg}</span>
            <div style="min-width:0;">
                <div class="ss-sidebar-account-email" title="{safe_email}">{safe_email}</div>
                <div class="ss-sidebar-account-meta">{html.escape(role_meta)}{scope_pill}</div>
            </div>
        </div>
    </div>
    """)


def render_top_utility_strip_html(
    *,
    date_label: str,
    env_label: str,
    env_tone: str,
    email: str,
    role_label: str,
) -> str:
    """Render responsive right-aligned utility strip (date, connectivity badge, user avatar chip)."""
    cal_svg = render_icon_svg("calendar", size=14, color=PALETTE.text_secondary, stroke_width=1.85)
    env_canon = _normalize_tone(env_tone, default="primary")
    env_badge = render_status_badge_html(
        env_label,
        tone=env_canon,
        icon=_TONE_DEFAULT_ICON[env_canon],
    )

    clean_email = str(email or "user@shopsense.com")
    initials = "".join(p[0].upper() for p in clean_email.split("@")[0].replace(".", " ").split()[:2]) or "SS"
    short_name = clean_email.split("@")[0][:18]

    return compact_html(f"""
    <div class="ss-top-utility-strip">
        <span class="ss-pill">{cal_svg}<span>{html.escape(date_label)}</span></span>
        {env_badge}
        <div class="ss-user-chip">
            <div class="ss-avatar">{html.escape(initials)}</div>
            <div style="min-width:0; line-height:1.15;">
                <div class="ss-user-chip-name">{html.escape(short_name)}</div>
                <div class="ss-user-chip-role">{html.escape(role_label)}</div>
            </div>
        </div>
    </div>
    """)


def render_popover_alerts_html(alerts: Iterable[Tuple[str, str]]) -> str:
    """Render clean Lucide-badged notifications inside the Alerts popover."""
    items = list(alerts)
    if not items:
        ok_svg = render_icon_svg("check-circle-2", size=15, color=PALETTE.success, stroke_width=2.0)
        return (
            f'<div class="ss-popover-alert ss-popover-clear">'
            f"{ok_svg}<span>All systems and workflows clear — no active alerts.</span>"
            f"</div>"
        )

    level_map = {
        "error": ("critical", "CRITICAL", "x-circle"),
        "warning": ("warning", "WARNING", "alert-triangle"),
    }
    rows = []
    for level, msg in items:
        tone, tag, icon_name = level_map.get(level, ("primary", "INFO", "info"))
        badge_html = render_status_badge_html(tag, tone=tone, icon=icon_name, size="sm")
        rows.append(
            f'<div class="ss-popover-alert">'
            f"{badge_html}"
            f'<span class="ss-popover-alert-msg">{html.escape(str(msg))}</span>'
            f"</div>"
        )
    return '<div class="ss-popover-alert-list">' + "".join(rows) + "</div>"


def render_page_header_html(
    title: str,
    subtitle: str = "",
    *,
    icon: Optional[str] = None,
    eyebrow: Optional[str] = None,
    pills: Sequence[str] = (),
) -> str:
    """Render a compact, enterprise-grade page header card suitable for replacing oversized banners."""
    icon_block = ""
    if icon:
        icon_svg = _render_resolved_icon(icon, size=20, color=PALETTE.primary, stroke_width=1.9)
        if icon_svg:
            icon_block = f'<div class="ss-icon-box ss-page-header-icon">{icon_svg}</div>'

    eyebrow_html = (
        f'<div class="ss-page-header-eyebrow">{html.escape(str(eyebrow))}</div>'
        if eyebrow
        else ""
    )
    sub_html = (
        f'<p class="ss-page-header-sub">{html.escape(str(subtitle))}</p>'
        if subtitle
        else ""
    )
    pills_items = [str(p).strip() for p in pills if str(p or "").strip()]
    pills_html = (
        '<div class="ss-page-header-pills">'
        + "".join(f'<span class="ss-meta-chip">{html.escape(p)}</span>' for p in pills_items)
        + "</div>"
        if pills_items
        else ""
    )

    return compact_html(f"""
    <div class="ss-page-header">
        <div class="ss-page-header-main">
            <div class="ss-page-header-id">
                {icon_block}
                <div style="min-width:0;">
                    {eyebrow_html}
                    <h2 class="ss-page-header-title">{html.escape(str(title))}</h2>
                    {sub_html}
                </div>
            </div>
            {pills_html}
        </div>
    </div>
    """)


def render_section_header_html(
    title: str,
    subtitle: str = "",
    *,
    icon: Optional[str] = None,
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
) -> str:
    """Render a clean, hairline-divided enterprise section header with optional Lucide icon & badge."""
    icon_svg = (
        _render_resolved_icon(icon, size=18, color=PALETTE.primary, stroke_width=1.9)
        if icon
        else ""
    )
    icon_wrap = f'<span class="ss-section-header-icon">{icon_svg}</span>' if icon_svg else ""
    sub_html = f'<div class="ss-section-header-sub">{html.escape(str(subtitle))}</div>' if subtitle else ""
    badge_html = render_status_badge_html(badge, tone=badge_tone, size="sm") if badge else ""

    return compact_html(f"""
    <div class="ss-section-header">
        <div class="ss-section-header-left">
            {icon_wrap}
            <div style="min-width:0;">
                <h3 class="ss-section-header-title">{html.escape(str(title))}</h3>
                {sub_html}
            </div>
        </div>
        {badge_html}
    </div>
    """)


def render_kpi_card_html(
    label: str,
    value: str,
    *,
    delta: Optional[str] = None,
    delta_tone: str = "neutral",
    icon: Optional[str] = None,
    caption: Optional[str] = None,
) -> str:
    """Render a high-clarity KPI card prioritizing metric legibility with semantic delta badge."""
    icon_box = ""
    if icon:
        svg = _render_resolved_icon(icon, size=16, color=PALETTE.primary, stroke_width=1.9)
        if svg:
            icon_box = f'<span class="ss-kpi-icon">{svg}</span>'

    delta_html = ""
    if delta:
        canon = _normalize_tone(delta_tone)
        delta_cls = _TONE_BADGE_CLASS[canon]
        delta_html = f'<span class="sp-badge {delta_cls} sp-badge-sm ss-kpi-delta">{html.escape(str(delta))}</span>'

    caption_html = f'<div class="ss-kpi-caption">{html.escape(str(caption))}</div>' if caption else ""

    return compact_html(f"""
    <div class="ss-kpi-card">
        <div class="ss-kpi-head">
            <span class="ss-kpi-label">{html.escape(str(label))}</span>
            {icon_box}
        </div>
        <div class="ss-kpi-value">{html.escape(str(value))}</div>
        <div class="ss-kpi-foot">
            {delta_html}
            {caption_html}
        </div>
    </div>
    """)


def render_quick_action_card_html(
    title: str,
    subtitle: str = "",
    *,
    icon: str = "layers",
    badge: Optional[str] = None,
    badge_tone: str = "primary",
) -> str:
    """Render unified compact quick-action tile backed by local Lucide SVG icons."""
    cleaned = icon.strip() if isinstance(icon, str) else ""
    if cleaned in LUCIDE_ICONS:
        icon_markup = render_icon_svg(cleaned, size=18, color=PALETTE.primary)
    elif cleaned and cleaned.isascii() and len(cleaned) <= 3:
        icon_markup = html.escape(cleaned)
    else:
        resolved = resolve_icon_name(cleaned, default="layers")
        icon_markup = render_icon_svg(resolved, size=18, color=PALETTE.primary)

    badge_html = render_status_badge_html(badge, tone=badge_tone, size="sm") if badge else ""
    sub_html = f'<div class="ss-quick-sub">{html.escape(str(subtitle))}</div>' if subtitle else ""

    return compact_html(f"""
    <div class="ss-quick-tile">
        <div class="ss-icon-box">{icon_markup}</div>
        <div class="ss-quick-body">
            <div class="ss-quick-top">
                <div class="ss-quick-title">{html.escape(str(title))}</div>
                {badge_html}
            </div>
            {sub_html}
        </div>
    </div>
    """)


def _render_panel_header_html(
    title: str,
    subtitle: str = "",
    *,
    icon: Optional[str] = None,
    default_icon: str = "layers",
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
    kind_class: str = "",
) -> str:
    """Shared header builder for Chart and Table containers to eliminate duplication."""
    svg = _render_resolved_icon(icon or default_icon, size=17, color=PALETTE.primary, stroke_width=1.85, default=default_icon)
    icon_wrap = f'<span class="ss-panel-icon">{svg}</span>' if svg else ""
    sub_html = f'<div class="ss-panel-sub">{html.escape(str(subtitle))}</div>' if subtitle else ""
    badge_html = render_status_badge_html(badge, tone=badge_tone, size="sm") if badge else ""
    cls_suffix = f" {kind_class}" if kind_class else ""

    return compact_html(f"""
    <div class="ss-panel-header{cls_suffix}">
        <div class="ss-panel-header-left">
            {icon_wrap}
            <div style="min-width:0;">
                <div class="ss-panel-title">{html.escape(str(title))}</div>
                {sub_html}
            </div>
        </div>
        {badge_html}
    </div>
    """)


def render_chart_container_header_html(
    title: str,
    subtitle: str = "",
    *,
    icon: str = "bar-chart-3",
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
) -> str:
    """Render standardized enterprise chart panel header for use inside chart containers."""
    return _render_panel_header_html(
        title,
        subtitle,
        icon=icon,
        default_icon="bar-chart-3",
        badge=badge,
        badge_tone=badge_tone,
        kind_class="ss-chart-header",
    )


def render_table_container_header_html(
    title: str,
    subtitle: str = "",
    *,
    icon: str = "table-2",
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
) -> str:
    """Render standardized enterprise table panel header for use inside dataframe containers."""
    return _render_panel_header_html(
        title,
        subtitle,
        icon=icon,
        default_icon="table-2",
        badge=badge,
        badge_tone=badge_tone,
        kind_class="ss-table-header",
    )


def render_empty_state_html(
    title: str,
    message: str,
    *,
    icon: str = "inbox",
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
) -> str:
    """Render structured empty-state card with calm spacing and Lucide iconography."""
    svg = _render_resolved_icon(icon, size=22, color=PALETTE.text_secondary, stroke_width=1.75, default="inbox")
    badge_html = (
        f'<div class="ss-empty-badge">{render_status_badge_html(badge, tone=badge_tone, size="sm")}</div>'
        if badge
        else ""
    )
    return compact_html(f"""
    <div class="ss-empty-state">
        <div class="ss-empty-icon">{svg}</div>
        <div class="ss-empty-title">{html.escape(str(title))}</div>
        <p class="ss-empty-msg">{html.escape(str(message))}</p>
        {badge_html}
    </div>
    """)


def render_callout_panel_html(
    title: str,
    message: str,
    *,
    tone: str = "info",
    icon: Optional[str] = None,
) -> str:
    """Render semantic informational, warning, critical, or success callout panel."""
    canon = _normalize_tone(tone, default="info")
    token = STATUS_TOKENS[canon]
    icon_name = icon or _TONE_DEFAULT_ICON[canon]
    svg = _render_resolved_icon(icon_name, size=18, color=token["fg"], stroke_width=2.0, default="info")

    return compact_html(f"""
    <div class="ss-callout ss-callout-{canon}" style="border-left-color:{token['accent']}; background:{token['bg']}; border-color:{token['border']}; border-left-width:3px;">
        <div class="ss-callout-icon">{svg}</div>
        <div class="ss-callout-body">
            <div class="ss-callout-title" style="color:{token['fg']};">{html.escape(str(title))}</div>
            <div class="ss-callout-msg">{html.escape(str(message))}</div>
        </div>
    </div>
    """)


def render_responsive_grid_html(
    cards: Sequence[str],
    *,
    cols_desktop: int = 4,
    cols_tablet: int = 2,
    cols_mobile: int = 1,
    grid_class: str = "",
) -> str:
    """
    Wrap HTML card fragments inside a CSS Container-Query responsive grid.

    Adapts automatically to actual main content width (even when the sidebar is expanded)
    across Desktop (up to 4 columns), Tablet (up to 2 columns), and Mobile (1 or 2 columns).
    """
    c_desk = max(1, min(4, int(cols_desktop)))
    c_tab = max(1, min(2, int(cols_tablet)))
    c_mob = max(1, min(2, int(cols_mobile)))
    extra = f" {html.escape(grid_class.strip(), quote=True)}" if grid_class.strip() else ""
    items = "".join(f'<div class="ss-grid-item">{card}</div>' for card in cards if card)
    return (
        f'<div class="ss-responsive-grid{extra}" '
        f'style="--ss-cols-desktop:{c_desk}; --ss-cols-tablet:{c_tab}; --ss-cols-mobile:{c_mob};">'
        f"{items}</div>"
    )


@contextmanager
def panel_container(
    title: str,
    subtitle: str = "",
    *,
    icon: Optional[str] = None,
    badge: Optional[str] = None,
    badge_tone: str = "neutral",
    kind: str = "panel",
) -> Iterator[None]:
    """
    Native Streamlit `st.container(border=True)` wrapper rendering a standardized enterprise header
    above interactive Plotly charts, dataframes, or controls without sacrificing widget behavior.
    """
    import streamlit as st

    header_fn = {
        "chart": render_chart_container_header_html,
        "table": render_table_container_header_html,
    }.get(kind)

    with st.container(border=True):
        if header_fn is not None:
            hdr = header_fn(title, subtitle, icon=icon or ("bar-chart-3" if kind == "chart" else "table-2"), badge=badge, badge_tone=badge_tone)
        else:
            hdr = _render_panel_header_html(title, subtitle, icon=icon, badge=badge, badge_tone=badge_tone)
        st.markdown(hdr, unsafe_allow_html=True)
        yield
