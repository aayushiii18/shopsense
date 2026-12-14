"""
dashboard/tokens.py — ShopSense Centralized Enterprise Navy & Blue Design Tokens.

Single source of truth for colour palette, typography, 4/8/12/16/24/32px spacing scale,
8px radii, subtle shadows, semantic status tokens, and Plotly chart palettes.
Contains purely visual design tokens (no routing, permissions, or business logic).
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class ColorPalette:
    """Enterprise Navy & Blue core brand, surface, text, border, and status palette."""

    navy: str = "#0F172A"
    navy_elevated: str = "#1E293B"
    navy_border: str = "#334155"
    primary: str = "#2563EB"
    primary_hover: str = "#1D4ED8"
    primary_active: str = "#1E40AF"
    primary_soft: str = "#EFF6FF"
    primary_border: str = "#BFDBFE"
    secondary: str = "#60A5FA"
    secondary_soft: str = "#DBEAFE"
    info_text: str = "#0369A1"
    info_bg: str = "#F0F9FF"
    info_border: str = "#BAE6FD"
    background: str = "#F8FAFC"
    surface: str = "#FFFFFF"
    surface_subtle: str = "#F1F5F9"
    text_primary: str = "#0F172A"
    text_secondary: str = "#64748B"
    text_body: str = "#334155"
    text_muted_dark: str = "#475569"
    text_on_navy: str = "#E2E8F0"
    text_muted_on_navy: str = "#94A3B8"
    border: str = "#E2E8F0"
    border_strong: str = "#CBD5E1"
    success: str = "#15803D"
    success_bg: str = "#DCFCE7"
    success_border: str = "#86EFAC"
    warning: str = "#B45309"
    warning_bg: str = "#FEF3C7"
    warning_border: str = "#FCD34D"
    error: str = "#DC2626"
    error_text: str = "#B91C1C"
    error_bg: str = "#FEE2E2"
    error_border: str = "#FCA5A5"


PALETTE = ColorPalette()

FONT_SANS: str = (
    "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "'Helvetica Neue', Arial, sans-serif"
)
FONT_MONO: str = (
    "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
)

TYPE_SCALE: Mapping[str, str] = MappingProxyType({
    "xs": "0.75rem",
    "sm": "0.8125rem",
    "base": "0.875rem",
    "md": "1rem",
    "lg": "1.25rem",
    "xl": "1.5rem",
    "2xl": "1.75rem",
})

SPACING: Mapping[str, str] = MappingProxyType({
    "1": "4px",
    "2": "8px",
    "3": "12px",
    "4": "16px",
    "6": "24px",
    "8": "32px",
})

RADII: Mapping[str, str] = MappingProxyType({
    "sm": "6px",
    "card": "8px",
    "input": "8px",
    "button": "8px",
    "pill": "9999px",
})

SHADOWS: Mapping[str, str] = MappingProxyType({
    "xs": "0 1px 2px rgba(15, 23, 42, 0.04)",
    "sm": "0 1px 3px rgba(15, 23, 42, 0.05), 0 1px 2px rgba(15, 23, 42, 0.04)",
    "md": "0 4px 12px rgba(15, 23, 42, 0.07)",
    "hero": "0 8px 20px rgba(15, 23, 42, 0.14)",
})

# Preserves semantic slot alignment for callers indexing into BRAND_PALETTE:
# [0] Primary Blue, [1] Secondary Blue, [2] Success, [3] Deep Blue, [4] Warning, [5] Slate, [6] Navy.
CHART_PALETTE: list[str] = [
    PALETTE.primary,
    PALETTE.secondary,
    PALETTE.success,
    PALETTE.primary_hover,
    PALETTE.warning,
    PALETTE.text_secondary,
    PALETTE.navy,
    "#3B82F6",
    PALETTE.navy_border,
    PALETTE.info_text,
]

CHART_CONTINUOUS_SCALE: list[list] = [
    [0.0, PALETTE.primary_soft],
    [0.35, "#93C5FD"],
    [0.7, PALETTE.primary],
    [1.0, PALETTE.navy],
]

CHART_HEIGHT_SM: int = 300
CHART_HEIGHT_MD: int = 350

STATUS_TOKENS: Mapping[str, Mapping[str, str]] = MappingProxyType({
    "healthy": MappingProxyType({
        "fg": PALETTE.success,
        "bg": PALETTE.success_bg,
        "border": PALETTE.success_border,
        "accent": PALETTE.success,
    }),
    "warning": MappingProxyType({
        "fg": PALETTE.warning,
        "bg": PALETTE.warning_bg,
        "border": PALETTE.warning_border,
        "accent": PALETTE.warning,
    }),
    "critical": MappingProxyType({
        "fg": PALETTE.error_text,
        "bg": PALETTE.error_bg,
        "border": PALETTE.error_border,
        "accent": PALETTE.error,
    }),
    "primary": MappingProxyType({
        "fg": PALETTE.primary_hover,
        "bg": PALETTE.primary_soft,
        "border": PALETTE.primary_border,
        "accent": PALETTE.primary,
    }),
    "info": MappingProxyType({
        "fg": PALETTE.info_text,
        "bg": PALETTE.info_bg,
        "border": PALETTE.info_border,
        "accent": PALETTE.secondary,
    }),
    "neutral": MappingProxyType({
        "fg": PALETTE.text_secondary,
        "bg": PALETTE.surface_subtle,
        "border": PALETTE.border_strong,
        "accent": PALETTE.text_secondary,
    }),
})


def get_css_variables_block() -> str:
    """Return CSS :root variable declarations driven strictly by centralized tokens."""
    return f"""
    :root {{
        --ss-navy: {PALETTE.navy};
        --ss-navy-elev: {PALETTE.navy_elevated};
        --ss-navy-border: {PALETTE.navy_border};
        --ss-primary: {PALETTE.primary};
        --ss-primary-hover: {PALETTE.primary_hover};
        --ss-primary-active: {PALETTE.primary_active};
        --ss-primary-soft: {PALETTE.primary_soft};
        --ss-primary-border: {PALETTE.primary_border};
        --ss-secondary: {PALETTE.secondary};
        --ss-secondary-soft: {PALETTE.secondary_soft};
        --ss-info-text: {PALETTE.info_text};
        --ss-info-bg: {PALETTE.info_bg};
        --ss-info-border: {PALETTE.info_border};
        --ss-canvas: {PALETTE.background};
        --ss-surface: {PALETTE.surface};
        --ss-surface-subtle: {PALETTE.surface_subtle};
        --ss-text-primary: {PALETTE.text_primary};
        --ss-text-secondary: {PALETTE.text_secondary};
        --ss-text-body: {PALETTE.text_body};
        --ss-text-muted: {PALETTE.text_muted_dark};
        --ss-text-on-navy: {PALETTE.text_on_navy};
        --ss-text-muted-navy: {PALETTE.text_muted_on_navy};
        --ss-border: {PALETTE.border};
        --ss-border-strong: {PALETTE.border_strong};
        --ss-success: {PALETTE.success};
        --ss-success-bg: {PALETTE.success_bg};
        --ss-success-border: {PALETTE.success_border};
        --ss-warning: {PALETTE.warning};
        --ss-warning-bg: {PALETTE.warning_bg};
        --ss-warning-border: {PALETTE.warning_border};
        --ss-error: {PALETTE.error};
        --ss-error-text: {PALETTE.error_text};
        --ss-error-bg: {PALETTE.error_bg};
        --ss-error-border: {PALETTE.error_border};
        --ss-font-sans: {FONT_SANS};
        --ss-font-mono: {FONT_MONO};
        --ss-space-1: {SPACING['1']};
        --ss-space-2: {SPACING['2']};
        --ss-space-3: {SPACING['3']};
        --ss-space-4: {SPACING['4']};
        --ss-space-6: {SPACING['6']};
        --ss-space-8: {SPACING['8']};
        --ss-radius-sm: {RADII['sm']};
        --ss-radius-card: {RADII['card']};
        --ss-radius-md: {RADII['card']};
        --ss-radius-lg: {RADII['card']};
        --ss-radius-pill: {RADII['pill']};
        --ss-shadow-xs: {SHADOWS['xs']};
        --ss-shadow-sm: {SHADOWS['sm']};
        --ss-shadow-md: {SHADOWS['md']};
        --ss-shadow-hero: {SHADOWS['hero']};
    }}
    """
