"""
dashboard/icons.py — Lightweight Local Lucide Outline SVG Icon Registry.

Provides zero-dependency inline outline SVG icons safe for st.markdown(..., unsafe_allow_html=True),
st.html(...), and HTML component builders. Only predefined icon names and strictly validated
rendering attributes are permitted. Do NOT pass raw SVG strings into native Streamlit widget
labels (e.g. st.button, st.radio, st.tabs, st.metric).

Attribution:
  SVG geometry derived from Lucide Icons (ISC License). See dashboard/LUCIDE_LICENSE.txt.
"""

from __future__ import annotations

import html
import re
from types import MappingProxyType
from typing import Mapping, Optional

from dashboard.tokens import PALETTE

DEFAULT_ICON_SIZE: int = 18
DEFAULT_STROKE_WIDTH: float = 1.75

_SAFE_COLOR_RE = re.compile(r"^(currentColor|#[0-9A-Fa-f]{6}|var\(--ss-[a-z0-9-]+\))$")
_SAFE_CLASS_RE = re.compile(r"^[A-Za-z0-9 _-]*$")

# Predefined static Lucide SVG inner geometry (viewBox="0 0 24 24", outline stroke only).
LUCIDE_ICONS: Mapping[str, str] = MappingProxyType({
    "activity": (
        '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0'
        'L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>'
    ),
    "alert-triangle": (
        '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
        '<path d="M12 9v4"/>'
        '<path d="M12 17h.01"/>'
    ),
    "bar-chart-3": (
        '<path d="M3 3v16a2 2 0 0 0 2 2h16"/>'
        '<path d="M18 17V9"/>'
        '<path d="M13 17V5"/>'
        '<path d="M8 17v-3"/>'
    ),
    "bell": (
        '<path d="M10.268 21a2 2 0 0 0 3.464 0"/>'
        '<path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956'
        ' 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>'
    ),
    "building-2": (
        '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/>'
        '<path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/>'
        '<path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/>'
        '<path d="M10 6h4"/>'
        '<path d="M10 10h4"/>'
        '<path d="M10 14h4"/>'
        '<path d="M10 18h4"/>'
    ),
    "calendar": (
        '<path d="M8 2v4"/>'
        '<path d="M16 2v4"/>'
        '<rect width="18" height="18" x="3" y="4" rx="2"/>'
        '<path d="M3 10h18"/>'
    ),
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "check-circle-2": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "clipboard-list": (
        '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/>'
        '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>'
        '<path d="M12 11h4"/>'
        '<path d="M12 16h4"/>'
        '<path d="M8 11h.01"/>'
        '<path d="M8 16h.01"/>'
    ),
    "clock": (
        '<circle cx="12" cy="12" r="10"/>'
        '<polyline points="12 6 12 12 16 14"/>'
    ),
    "credit-card": (
        '<rect width="20" height="14" x="2" y="5" rx="2"/>'
        '<line x1="2" x2="22" y1="10" y2="10"/>'
    ),
    "database": (
        '<ellipse cx="12" cy="5" rx="9" ry="3"/>'
        '<path d="M3 5V19A9 3 0 0 0 21 19V5"/>'
        '<path d="M3 12A9 3 0 0 0 21 12"/>'
    ),
    "download": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="7 10 12 15 17 10"/>'
        '<line x1="12" x2="12" y1="15" y2="3"/>'
    ),
    "external-link": (
        '<path d="M15 3h6v6"/>'
        '<path d="M10 14 21 3"/>'
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
    ),
    "file-spreadsheet": (
        '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/>'
        '<path d="M14 2v4a2 2 0 0 0 2 2h4"/>'
        '<path d="M8 13h2"/>'
        '<path d="M14 13h2"/>'
        '<path d="M8 17h2"/>'
        '<path d="M14 17h2"/>'
    ),
    "file-text": (
        '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/>'
        '<path d="M14 2v4a2 2 0 0 0 2 2h4"/>'
        '<path d="M10 9H8"/>'
        '<path d="M16 13H8"/>'
        '<path d="M16 17H8"/>'
    ),
    "heart-pulse": (
        '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3'
        'c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5'
        'c0 2.3 1.5 4.05 3 5.5l7 7Z"/>'
        '<path d="M3.22 12H9.5l.5-1 2 4.5 2-7 1.5 3.5h5.27"/>'
    ),
    "inbox": (
        '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/>'
        '<path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6'
        'l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="M12 16v-4"/>'
        '<path d="M12 8h.01"/>'
    ),
    "layers": (
        '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83'
        'l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/>'
        '<path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/>'
        '<path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>'
    ),
    "layout-dashboard": (
        '<rect width="7" height="9" x="3" y="3" rx="1"/>'
        '<rect width="7" height="5" x="14" y="3" rx="1"/>'
        '<rect width="7" height="9" x="14" y="12" rx="1"/>'
        '<rect width="7" height="5" x="3" y="16" rx="1"/>'
    ),
    "line-chart": (
        '<path d="M3 3v16a2 2 0 0 0 2 2h16"/>'
        '<path d="m19 9-5 5-4-4-3 3"/>'
    ),
    "lock": (
        '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/>'
        '<path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
    ),
    "log-out": (
        '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>'
        '<polyline points="16 17 21 12 16 7"/>'
        '<line x1="21" x2="9" y1="12" y2="12"/>'
    ),
    "package": (
        '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73'
        'l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/>'
        '<path d="M12 22V12"/>'
        '<path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/>'
        '<path d="m7.5 4.27 9 5.15"/>'
    ),
    "refresh-cw": (
        '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
        '<path d="M21 3v5h-5"/>'
        '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/>'
        '<path d="M8 16H3v5"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="8"/>'
        '<path d="m21 21-4.3-4.3"/>'
    ),
    "shield-check": (
        '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6'
        'a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5'
        'a1 1 0 0 1 1 1z"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "shopping-bag": (
        '<path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/>'
        '<path d="M3 6h18"/>'
        '<path d="M16 10a4 4 0 0 1-8 0"/>'
    ),
    "sliders-horizontal": (
        '<line x1="21" x2="14" y1="4" y2="4"/>'
        '<line x1="10" x2="3" y1="4" y2="4"/>'
        '<line x1="21" x2="12" y1="12" y2="12"/>'
        '<line x1="8" x2="3" y1="12" y2="12"/>'
        '<line x1="21" x2="16" y1="20" y2="20"/>'
        '<line x1="12" x2="3" y1="20" y2="20"/>'
        '<line x1="14" x2="14" y1="2" y2="6"/>'
        '<line x1="8" x2="8" y1="10" y2="14"/>'
        '<line x1="16" x2="16" y1="18" y2="22"/>'
    ),
    "star": (
        '<path d="M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.123 2.123 0 0 0 '
        '1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.123 2.123 0 0 0'
        '-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.122 2.122 0 0 0'
        '-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.122 2.122 0 0 0'
        '-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.122 2.122 0 0 0'
        ' 1.597-1.16z"/>'
    ),
    "store": (
        '<path d="m2 7 4.41-4.41A2 2 0 0 1 7.83 2h8.34a2 2 0 0 1 1.42.59L22 7"/>'
        '<path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/>'
        '<path d="M15 22v-4a2 2 0 0 0-2-2h-2a2 2 0 0 0-2 2v4"/>'
        '<path d="M2 7h20"/>'
        '<path d="M22 7v3a2 2 0 0 1-2 2a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0'
        'A2.7 2.7 0 0 1 16 12a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1'
        ' 12 12a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 8 12'
        'a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 4 12a2 2 0 0 1-2-2V7"/>'
    ),
    "table-2": (
        '<path d="M9 3H5a2 2 0 0 0-2 2v4m6-6h10a2 2 0 0 1 2 2v4'
        'M9 3v18m0 0h10a2 2 0 0 0 2-2V9M9 21H5a2 2 0 0 1-2-2V9m0 0h18"/>'
    ),
    "tag": (
        '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172'
        'a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58'
        'a2.426 2.426 0 0 0 0-3.42z"/>'
        '<circle cx="7.5" cy="7.5" r="1"/>'
    ),
    "target": (
        '<circle cx="12" cy="12" r="10"/>'
        '<circle cx="12" cy="12" r="6"/>'
        '<circle cx="12" cy="12" r="2"/>'
    ),
    "trending-up": (
        '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/>'
        '<polyline points="16 7 22 7 22 13"/>'
    ),
    "user": (
        '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/>'
        '<circle cx="12" cy="7" r="4"/>'
    ),
    "users": (
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
    "wallet": (
        '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4'
        'h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/>'
        '<path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>'
    ),
    "x-circle": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="m15 9-6 6"/>'
        '<path d="m9 9 6 6"/>'
    ),
    "zap": (
        '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46'
        'l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2'
        'a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>'
    ),
})

# Codepoint map allowing untouched legacy callers passing Unicode symbols in quick tiles
# to render matching Lucide outline SVGs without storing literal emojis in Python files.
_LEGACY_CODEPOINT_MAP: Mapping[int, str] = MappingProxyType({
    0x1F3EC: "store",
    0x1F464: "user",
    0x1F465: "users",
    0x1F4CA: "bar-chart-3",
    0x1F4CB: "clipboard-list",
    0x1F4C8: "trending-up",
    0x1F4E6: "package",
    0x1F3AF: "target",
    0x1F3E2: "building-2",
    0x1F4B3: "credit-card",
    0x1F6CD: "shopping-bag",
    0x1F48E: "layers",
    0x1FA7A: "heart-pulse",
    0x26A1: "zap",
    0x2713: "check",
    0x2605: "star",
    0x1F4B0: "wallet",
    0x1F9FE: "file-text",
    0x1F6A8: "alert-triangle",
    0x1F3F7: "tag",
    0x1F4ED: "inbox",
    0x1F504: "refresh-cw",
    0x1F3EA: "store",
    0x26A0: "alert-triangle",
})


def render_icon_svg(
    name: str,
    *,
    size: int = DEFAULT_ICON_SIZE,
    color: str = "currentColor",
    stroke_width: float = DEFAULT_STROKE_WIDTH,
    css_class: str = "",
    aria_label: Optional[str] = None,
) -> str:
    """
    Render a strictly allowlisted inline Lucide outline SVG icon.

    Raises ValueError on unregistered icon names or unsafe attribute values.
    """
    if name not in LUCIDE_ICONS:
        raise ValueError(f"Unsupported icon name: {name!r}")
    if isinstance(size, bool) or not isinstance(size, int) or not (10 <= size <= 64):
        raise ValueError(f"Icon size must be an integer between 10 and 64, got {size!r}")
    if isinstance(stroke_width, bool) or not isinstance(stroke_width, (int, float)) or not (1.0 <= float(stroke_width) <= 3.0):
        raise ValueError(f"Stroke width must be between 1.0 and 3.0, got {stroke_width!r}")
    if not isinstance(color, str) or not _SAFE_COLOR_RE.fullmatch(color.strip()):
        raise ValueError(f"Unsafe icon color token: {color!r}")
    if not isinstance(css_class, str) or not _SAFE_CLASS_RE.fullmatch(css_class):
        raise ValueError(f"Unsafe icon CSS class: {css_class!r}")

    safe_color = color.strip()
    sw_fmt = f"{float(stroke_width):g}"
    cls_attr = f' class="{html.escape(css_class.strip(), quote=True)}"' if css_class.strip() else ""
    if aria_label:
        a11y_attrs = f'role="img" aria-label="{html.escape(str(aria_label), quote=True)}"'
    else:
        a11y_attrs = 'aria-hidden="true"'

    body = LUCIDE_ICONS[name]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{safe_color}" '
        f'stroke-width="{sw_fmt}" stroke-linecap="round" stroke-linejoin="round"'
        f'{cls_attr} {a11y_attrs} style="display:inline-block; vertical-align:middle; flex-shrink:0;">'
        f"{body}</svg>"
    )


def resolve_icon_name(icon_or_glyph: str, default: str = "layers") -> str:
    """Resolve an explicit Lucide icon key or legacy Unicode codepoint to a safe icon key."""
    if not isinstance(icon_or_glyph, str):
        return default
    cleaned = icon_or_glyph.strip()
    if cleaned in LUCIDE_ICONS:
        return cleaned
    for ch in cleaned:
        mapped = _LEGACY_CODEPOINT_MAP.get(ord(ch))
        if mapped:
            return mapped
    return default


def get_brand_favicon_svg() -> str:
    """Return a clean standalone SVG brand mark suitable for st.set_page_config(page_icon=...)."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        f'<rect width="32" height="32" rx="8" fill="{PALETTE.navy}"/>'
        f'<rect x="6" y="16" width="4" height="10" rx="1" fill="{PALETTE.secondary}"/>'
        f'<rect x="14" y="11" width="4" height="15" rx="1" fill="{PALETTE.primary}"/>'
        f'<rect x="22" y="6" width="4" height="20" rx="1" fill="{PALETTE.surface}"/>'
        f"</svg>"
    )
