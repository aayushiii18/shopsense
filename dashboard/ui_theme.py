"""
dashboard/ui_theme.py — ShopSense Enterprise Navy & Blue Theme, Layout Helpers & Chart Styling.

Consumes centralized design tokens (`dashboard/tokens.py`) and local Lucide SVG icons
(`dashboard/icons.py`) to provide:
  - Light canvas (#F8FAFC) with Enterprise Navy sidebar (#0F172A), Primary Blue (#2563EB),
    Secondary Blue (#60A5FA), crisp white card surfaces (#FFFFFF), and semantic statuses.
  - Inter typography with offline system fallbacks, 8px card radii, subtle shadows, and
    4/8/12/16/24/32px spacing scale.
  - Coordinated Plotly light-theme styling (`style_chart`) preserving existing caller compatibility.
"""

from __future__ import annotations

import html
from typing import Iterable, Optional

from dashboard.icons import LUCIDE_ICONS, render_icon_svg, resolve_icon_name
from dashboard.tokens import (
    CHART_CONTINUOUS_SCALE,
    CHART_HEIGHT_MD,
    CHART_HEIGHT_SM,
    CHART_PALETTE,
    FONT_SANS,
    PALETTE,
    get_css_variables_block,
)

# Public palette aliases preserved for backwards compatibility across callers.
BRAND_PALETTE = CHART_PALETTE
BRAND_CONTINUOUS_SCALE = CHART_CONTINUOUS_SCALE


def style_chart(
    fig,
    height: Optional[int] = None,
    show_legend: Optional[bool] = None,
    title: Optional[str] = None,
    margin: Optional[dict] = None,
):
    """Apply unified ShopSense Enterprise Navy & Blue Plotly layout to any figure."""
    top_margin = 52
    leg = getattr(fig.layout, "legend", None)
    if getattr(leg, "orientation", None) == "h" and (getattr(leg, "y", None) or 0) >= 1.0:
        top_margin = 76
    layout_kwargs = dict(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=PALETTE.surface,
        font=dict(
            family=FONT_SANS,
            color=PALETTE.text_primary,
            size=12,
        ),
        hoverlabel=dict(
            bgcolor=PALETTE.navy,
            font_color=PALETTE.background,
            bordercolor=PALETTE.primary,
        ),
        margin=margin or dict(l=20, r=24, t=top_margin, b=30),
    )
    existing_title = getattr(getattr(fig.layout, "title", None), "text", None)
    if title is not None:
        layout_kwargs["title"] = dict(text=title, font=dict(color=PALETTE.text_primary, size=15))
    elif existing_title:
        layout_kwargs["title_font"] = dict(color=PALETTE.text_primary, size=15)
    else:
        # Prevent Plotly.js from rendering literal "undefined" when title is unset
        layout_kwargs["title"] = dict(text="")
    if height is not None:
        layout_kwargs["height"] = height
    if show_legend is not None:
        layout_kwargs["showlegend"] = show_legend

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        gridcolor=PALETTE.surface_subtle,
        linecolor=PALETTE.border,
        tickfont=dict(color=PALETTE.text_secondary, size=11),
        automargin=True,
    )
    fig.update_yaxes(
        gridcolor=PALETTE.surface_subtle,
        linecolor=PALETTE.border,
        tickfont=dict(color=PALETTE.text_secondary, size=11),
        automargin=True,
    )
    return fig


def get_global_css(authenticated: bool = True) -> str:
    """Return global CSS implementing the Enterprise Navy & Blue design system."""
    hide_sidebar_css = (
        """
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stExpandSidebarButton"] {
            display: none !important;
        }
        """
        if not authenticated
        else ""
    )

    bg_rule = (
        "background: radial-gradient(circle at top right, rgba(37, 99, 235, 0.08), transparent 46%), "
        "radial-gradient(circle at bottom left, rgba(96, 165, 250, 0.10), transparent 46%), "
        "var(--ss-canvas);"
        if not authenticated
        else "background-color: var(--ss-canvas);"
    )

    auth_page_css = (
        """
        [data-testid="stMainBlockContainer"] div[data-testid="stForm"] {
            background: transparent !important;
            border: none !important;
            padding: 0 !important;
            box-shadow: none !important;
        }
        [data-testid="stMainBlockContainer"] .stTabs [data-baseweb="tab-list"] {
            gap: var(--ss-space-4);
            border-bottom: 1px solid var(--ss-border);
            margin-top: var(--ss-space-1);
            margin-bottom: var(--ss-space-2);
        }
        [data-testid="stMainBlockContainer"] .stTabs [data-baseweb="tab"] {
            padding: 8px 4px !important;
            font-size: 0.86rem !important;
        }
        [data-testid="stMainBlockContainer"] .stCheckbox {
            margin-top: -2px !important;
            margin-bottom: 4px !important;
        }
        [data-testid="stMainBlockContainer"] .stCheckbox label p {
            font-size: 0.8rem !important;
            color: var(--ss-text-secondary) !important;
            font-weight: 500 !important;
        }
        """
        if not authenticated
        else ""
    )

    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    {get_css_variables_block()}

    {hide_sidebar_css}

    html, body, [class*="css"], .stApp {{
        font-family: var(--ss-font-sans) !important;
    }}

    .stApp {{
        {bg_rule}
        color: var(--ss-text-primary);
        overflow-x: hidden;
    }}

    /* Clean top bar while preserving sidebar collapse/expand controls */
    header[data-testid="stHeader"] {{
        background-color: rgba(248, 250, 252, 0.92) !important;
        backdrop-filter: blur(8px);
        height: 3rem !important;
        border-bottom: 1px solid rgba(226, 232, 240, 0.72);
    }}
    #MainMenu,
    [data-testid="stMainMenu"],
    [data-testid="stAppDeployButton"],
    [data-testid="stToolbarActions"],
    footer {{
        display: none !important;
        visibility: hidden !important;
    }}

    .block-container,
    [data-testid="stMainBlockContainer"] {{
        width: 100% !important;
        padding-top: {'2.75rem' if not authenticated else '4.0rem'} !important;
        padding-bottom: var(--ss-space-8) !important;
        max-width: 1460px !important;
        container-type: inline-size;
        container-name: ss-main;
    }}

    {auth_page_css}

    /* -- Enterprise Navy Sidebar (#0F172A) -------------------------------- */
    section[data-testid="stSidebar"] {{
        background-color: var(--ss-navy) !important;
        border-right: 1px solid var(--ss-navy-elev) !important;
    }}
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li,
    section[data-testid="stSidebar"] div[role="radiogroup"] label p,
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] h4 {{
        color: var(--ss-text-on-navy);
    }}
    section[data-testid="stSidebar"] hr {{
        border-color: rgba(148, 163, 184, 0.18) !important;
        margin: var(--ss-space-3) 0 !important;
    }}
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
        color: var(--ss-text-muted-navy) !important;
        font-size: 0.8rem !important;
    }}
    section[data-testid="stSidebar"] code,
    section[data-testid="stSidebar"] .stCaption code {{
        background: rgba(37, 99, 235, 0.22) !important;
        color: var(--ss-secondary-soft) !important;
        border: 1px solid rgba(96, 165, 250, 0.42) !important;
        border-radius: var(--ss-radius-sm) !important;
        padding: 2px 7px !important;
        font-size: 0.78rem !important;
        font-family: var(--ss-font-mono) !important;
    }}

    /* Sidebar Navigation Radio -> Crisp Full-Width Enterprise Rows */
    section[data-testid="stSidebar"] div[data-testid="stRadio"],
    section[data-testid="stSidebar"] div[data-testid="stRadioGroup"],
    section[data-testid="stSidebar"] div[role="radiogroup"] {{
        width: 100% !important;
        align-items: stretch !important;
        gap: 3px !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label {{
        width: 100% !important;
        box-sizing: border-box !important;
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        background: transparent;
        border: 1px solid transparent !important;
        border-radius: var(--ss-radius-card) !important;
        padding: 7px var(--ss-space-3) !important;
        margin: 0 !important;
        transition: background-color 0.16s ease, border-color 0.16s ease;
        cursor: pointer;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label > div:last-of-type {{
        padding-left: 0 !important;
        flex: 1 1 auto !important;
        min-width: 0 !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label p {{
        font-size: 0.845rem !important;
        line-height: 1.3 !important;
        margin: 0 !important;
        white-space: normal !important;
    }}
    /* Subtle 8px dot indicator instead of questionnaire circles (preserves native radio input & keyboard a11y) */
    section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-baseweb="radio"] > div:first-of-type {{
        width: 8px !important;
        height: 8px !important;
        min-width: 8px !important;
        margin: 0 !important;
        background-color: rgba(148, 163, 184, 0.36) !important;
        border: 1px solid rgba(148, 163, 184, 0.56) !important;
        box-shadow: none !important;
        transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-baseweb="radio"] > div:first-of-type > div {{
        width: 4px !important;
        height: 4px !important;
        background-color: transparent !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {{
        background: rgba(96, 165, 250, 0.12) !important;
        border-color: rgba(96, 165, 250, 0.28) !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover > div:first-of-type {{
        background-color: var(--ss-secondary) !important;
        border-color: var(--ss-secondary-soft) !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"],
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) {{
        background: rgba(37, 99, 235, 0.25) !important;
        border: 1px solid rgba(96, 165, 250, 0.52) !important;
        box-shadow: inset 3px 0 0 var(--ss-secondary), 0 1px 4px rgba(0, 0, 0, 0.22);
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) > div:first-of-type {{
        background-color: var(--ss-secondary) !important;
        border-color: var(--ss-secondary-soft) !important;
        box-shadow: 0 0 0 3px rgba(96, 165, 250, 0.24) !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p {{
        color: var(--ss-surface) !important;
        font-weight: 700 !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:focus-visible) {{
        outline: 2px solid var(--ss-secondary) !important;
        outline-offset: 2px !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] input[type="radio"] {{
        accent-color: var(--ss-primary) !important;
    }}
    section[data-testid="stSidebar"] .stButton > button {{
        background: rgba(255, 255, 255, 0.08) !important;
        color: var(--ss-canvas) !important;
        border: 1px solid rgba(148, 163, 184, 0.34) !important;
        box-shadow: none !important;
    }}
    section[data-testid="stSidebar"] .stButton > button:hover:not(:disabled) {{
        background: rgba(37, 99, 235, 0.26) !important;
        border-color: var(--ss-secondary) !important;
        color: var(--ss-surface) !important;
    }}
    section[data-testid="stSidebar"] .stButton > button:focus-visible,
    section[data-testid="stSidebar"] a:focus-visible {{
        outline: 2px solid var(--ss-secondary) !important;
        outline-offset: 2px !important;
    }}

    /* Sidebar Shell Helpers */
    .ss-sidebar-section-header {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: var(--ss-space-2);
        margin-bottom: var(--ss-space-2);
        padding: 0 var(--ss-space-1);
    }}
    .ss-sidebar-section-lbl {{
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        color: var(--ss-text-muted-navy);
    }}
    .ss-sidebar-role-badge {{
        background: rgba(37, 99, 235, 0.22);
        color: var(--ss-secondary-soft);
        border: 1px solid rgba(96, 165, 250, 0.44);
        border-radius: var(--ss-radius-sm);
        padding: 2px var(--ss-space-2);
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.04em;
    }}
    .ss-sidebar-status {{
        display: flex;
        align-items: center;
        gap: var(--ss-space-2);
        font-size: 0.78rem;
        font-weight: 500;
        color: var(--ss-text-on-navy);
        padding: var(--ss-space-1) var(--ss-space-1) var(--ss-space-2) var(--ss-space-1);
    }}
    .ss-sidebar-links {{
        display: flex;
        flex-direction: column;
        gap: 6px;
        margin-top: var(--ss-space-1);
        padding: 0 var(--ss-space-1);
    }}
    .ss-sidebar-links a {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 0.78rem;
        font-weight: 500;
        color: var(--ss-secondary);
        text-decoration: none;
        transition: color 0.14s ease;
    }}
    .ss-sidebar-links a:hover {{
        color: var(--ss-surface);
        text-decoration: underline;
    }}
    .ss-sidebar-account {{
        background: rgba(30, 41, 59, 0.75);
        border: 1px solid var(--ss-navy-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-2) var(--ss-space-3);
        margin-bottom: var(--ss-space-3);
    }}
    .ss-sidebar-account-row {{
        display: flex;
        align-items: flex-start;
        gap: var(--ss-space-2);
    }}
    .ss-sidebar-account-icon {{
        margin-top: 2px;
        display: inline-flex;
        flex-shrink: 0;
    }}
    .ss-sidebar-account-email {{
        font-size: 0.8rem;
        font-weight: 600;
        color: var(--ss-surface);
        line-height: 1.25;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        max-width: 195px;
    }}
    .ss-sidebar-account-meta {{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 3px;
        font-size: 0.73rem;
        color: var(--ss-text-muted-navy);
    }}
    .ss-sidebar-scope-pill {{
        background: rgba(37, 99, 235, 0.22);
        color: var(--ss-secondary-soft);
        border: 1px solid rgba(96, 165, 250, 0.35);
        border-radius: var(--ss-radius-sm);
        padding: 1px 6px;
        font-size: 0.7rem;
        font-weight: 600;
    }}

    /* -- Typography ------------------------------------------------------- */
    h1, h2, h3, h4, h5 {{
        color: var(--ss-text-primary) !important;
        letter-spacing: -0.02em;
    }}
    .ss-hero h2 {{
        color: var(--ss-surface) !important;
    }}

    /* -- Cards, Hero & Metric Tiles (8px Radii, #E2E8F0 Borders) ---------- */
    .sp-card,
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        box-shadow: var(--ss-shadow-sm);
    }}
    .sp-card {{
        padding: var(--ss-space-4) var(--ss-space-6);
        margin-bottom: var(--ss-space-4);
        transition: box-shadow 0.18s ease, border-color 0.18s ease;
    }}
    .sp-card:hover {{
        box-shadow: var(--ss-shadow-md);
        border-color: var(--ss-border-strong);
    }}
    .sp-card-title {{
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--ss-text-secondary);
        margin-bottom: var(--ss-space-1);
    }}
    .sp-card-sub {{
        font-size: 0.82rem;
        color: var(--ss-text-muted);
        margin-top: var(--ss-space-2);
    }}

    /* Enterprise Navy + Cobalt Hero Banner */
    .ss-hero {{
        background: linear-gradient(135deg, var(--ss-navy) 0%, var(--ss-navy-elev) 64%, #1E3A8A 100%);
        border: 1px solid var(--ss-navy-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-6);
        margin-bottom: var(--ss-space-4);
        color: var(--ss-surface);
        box-shadow: var(--ss-shadow-hero);
    }}
    .ss-hero-tag {{
        display: inline-flex;
        align-items: center;
        gap: var(--ss-space-2);
        background: rgba(37, 99, 235, 0.24);
        border: 1px solid rgba(96, 165, 250, 0.44);
        color: var(--ss-secondary-soft);
        font-size: 0.78rem;
        font-weight: 600;
        padding: var(--ss-space-1) var(--ss-space-3);
        border-radius: var(--ss-radius-pill);
        margin-bottom: var(--ss-space-3);
    }}
    .ss-hero h2 {{
        color: var(--ss-surface) !important;
        font-size: 1.625rem !important;
        font-weight: 800 !important;
        margin: 0 0 var(--ss-space-2) 0 !important;
    }}
    .ss-hero p {{
        color: var(--ss-text-on-navy);
        font-size: 0.94rem;
        line-height: 1.5;
        margin: 0 0 var(--ss-space-4) 0;
        max-width: 780px;
    }}
    .ss-hero-pills {{
        display: flex;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
    }}
    .ss-hero-pill {{
        background: rgba(96, 165, 250, 0.14);
        border: 1px solid rgba(96, 165, 250, 0.36);
        color: var(--ss-primary-soft);
        font-size: 0.78rem;
        font-weight: 600;
        padding: 4px var(--ss-space-3);
        border-radius: var(--ss-radius-pill);
    }}

    /* Quick Action Strip Cards */
    .ss-quick-tile {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-3) var(--ss-space-4);
        min-height: 76px;
        height: 100%;
        display: flex;
        align-items: center;
        gap: var(--ss-space-3);
        margin-bottom: var(--ss-space-2);
        box-shadow: var(--ss-shadow-sm);
        transition: box-shadow 0.16s ease, border-color 0.16s ease;
    }}
    .ss-quick-tile:hover {{
        box-shadow: var(--ss-shadow-md);
        border-color: var(--ss-border-strong);
    }}
    .ss-quick-body {{
        flex: 1 1 auto;
        min-width: 0;
    }}
    .ss-quick-top {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: var(--ss-space-2);
        flex-wrap: wrap;
    }}
    .ss-quick-title {{
        font-weight: 700;
        font-size: 0.9rem;
        color: var(--ss-text-primary);
        line-height: 1.25;
    }}
    .ss-quick-sub {{
        font-size: 0.8rem;
        color: var(--ss-text-secondary);
        margin-top: 2px;
        line-height: 1.35;
    }}
    .ss-icon-box {{
        width: 38px;
        height: 38px;
        border-radius: var(--ss-radius-card);
        background: var(--ss-primary-soft);
        color: var(--ss-primary);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1rem;
        font-weight: 700;
        flex-shrink: 0;
        border: 1px solid var(--ss-primary-border);
    }}

    /* Compact Enterprise Page Header & Section Header */
    .ss-page-header {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-4) var(--ss-space-6);
        margin-bottom: var(--ss-space-4);
        box-shadow: var(--ss-shadow-xs);
    }}
    .ss-page-header-main {{
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-3);
    }}
    .ss-page-header-id {{
        display: flex;
        align-items: flex-start;
        gap: var(--ss-space-3);
        min-width: 0;
        flex: 1 1 320px;
    }}
    .ss-page-header-icon {{
        margin-top: 2px;
    }}
    .ss-page-header-eyebrow {{
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--ss-primary);
        margin-bottom: 2px;
    }}
    .ss-page-header-title {{
        margin: 0 !important;
        font-size: 1.35rem !important;
        font-weight: 800 !important;
        line-height: 1.2 !important;
        color: var(--ss-text-primary) !important;
    }}
    .ss-page-header-sub {{
        margin: 4px 0 0 0;
        font-size: 0.85rem;
        color: var(--ss-text-secondary);
        line-height: 1.45;
    }}
    .ss-page-header-pills {{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
    }}
    .ss-meta-chip {{
        background: var(--ss-canvas);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-pill);
        padding: 3px 10px;
        font-size: 0.76rem;
        font-weight: 600;
        color: var(--ss-text-body);
        white-space: nowrap;
    }}
    .ss-section-header {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
        padding-bottom: var(--ss-space-2);
        margin: var(--ss-space-4) 0 var(--ss-space-3) 0;
        border-bottom: 1px solid var(--ss-border);
    }}
    .ss-section-header-left {{
        display: flex;
        align-items: center;
        gap: var(--ss-space-2);
        min-width: 0;
    }}
    .ss-section-header-icon {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}
    .ss-section-header-title {{
        margin: 0 !important;
        font-size: 1.05rem !important;
        font-weight: 700 !important;
        line-height: 1.25 !important;
        color: var(--ss-text-primary) !important;
    }}
    .ss-section-header-sub {{
        font-size: 0.8rem;
        color: var(--ss-text-secondary);
        margin-top: 2px;
    }}

    /* Enterprise KPI Cards & Responsive Grid Architecture */
    .ss-responsive-grid {{
        display: grid;
        grid-template-columns: repeat(var(--ss-cols-desktop, 4), minmax(0, 1fr));
        gap: var(--ss-space-3);
        width: 100%;
        margin-bottom: var(--ss-space-4);
    }}
    .ss-grid-item {{
        min-width: 0;
    }}
    .ss-kpi-card {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-4);
        box-shadow: var(--ss-shadow-sm);
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        gap: var(--ss-space-2);
        transition: border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    .ss-kpi-card:hover {{
        border-color: var(--ss-border-strong);
        box-shadow: var(--ss-shadow-md);
    }}
    .ss-kpi-head {{
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: var(--ss-space-2);
    }}
    .ss-kpi-label {{
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--ss-text-secondary);
        line-height: 1.3;
    }}
    .ss-kpi-icon {{
        width: 28px;
        height: 28px;
        border-radius: var(--ss-radius-sm);
        background: var(--ss-primary-soft);
        border: 1px solid var(--ss-primary-border);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}
    .ss-kpi-value {{
        font-size: clamp(1.25rem, 1.55vw, 1.6rem);
        font-weight: 800;
        color: var(--ss-text-primary);
        line-height: 1.15;
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.02em;
        overflow-wrap: break-word;
    }}
    .ss-kpi-foot {{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px;
        min-height: 20px;
    }}
    .ss-kpi-caption {{
        font-size: 0.78rem;
        color: var(--ss-text-secondary);
        line-height: 1.3;
    }}

    /* Panel Headers (Chart & Table Containers), Empty States & Callout Panels */
    .ss-panel-header {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
        padding-bottom: var(--ss-space-2);
        margin-bottom: var(--ss-space-2);
        border-bottom: 1px solid var(--ss-border);
    }}
    .ss-panel-header-left {{
        display: flex;
        align-items: center;
        gap: var(--ss-space-2);
        min-width: 0;
    }}
    .ss-panel-icon {{
        width: 30px;
        height: 30px;
        border-radius: var(--ss-radius-sm);
        background: var(--ss-primary-soft);
        border: 1px solid var(--ss-primary-border);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}
    .ss-panel-title {{
        font-size: 0.94rem;
        font-weight: 700;
        color: var(--ss-text-primary);
        line-height: 1.25;
    }}
    .ss-panel-sub {{
        font-size: 0.78rem;
        color: var(--ss-text-secondary);
        margin-top: 1px;
    }}
    .ss-empty-state {{
        background: var(--ss-surface);
        border: 1px dashed var(--ss-border-strong);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-6) var(--ss-space-4);
        text-align: center;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: var(--ss-space-2);
        margin-bottom: var(--ss-space-4);
    }}
    .ss-empty-icon {{
        width: 44px;
        height: 44px;
        border-radius: var(--ss-radius-card);
        background: var(--ss-surface-subtle);
        border: 1px solid var(--ss-border);
        display: flex;
        align-items: center;
        justify-content: center;
    }}
    .ss-empty-title {{
        font-size: 0.95rem;
        font-weight: 700;
        color: var(--ss-text-primary);
    }}
    .ss-empty-msg {{
        font-size: 0.83rem;
        color: var(--ss-text-secondary);
        max-width: 480px;
        margin: 0;
        line-height: 1.45;
    }}
    .ss-empty-badge {{
        margin-top: var(--ss-space-1);
    }}
    .ss-callout {{
        display: flex;
        align-items: flex-start;
        gap: var(--ss-space-3);
        border: 1px solid var(--ss-border);
        border-left-width: 3px;
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-3) var(--ss-space-4);
        margin-bottom: var(--ss-space-3);
        box-shadow: var(--ss-shadow-xs);
    }}
    .ss-callout-icon {{
        margin-top: 1px;
        flex-shrink: 0;
    }}
    .ss-callout-body {{
        min-width: 0;
    }}
    .ss-callout-title {{
        font-size: 0.86rem;
        font-weight: 700;
        line-height: 1.3;
        margin-bottom: 2px;
    }}
    .ss-callout-msg {{
        font-size: 0.82rem;
        color: var(--ss-text-body);
        line-height: 1.45;
    }}

    /* Enterprise Customer Storefront & Recommendation Cards */
    .ss-product-card {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-4);
        box-shadow: var(--ss-shadow-sm);
        height: 100%;
        min-height: 184px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        gap: var(--ss-space-3);
        transition: border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    .ss-product-card:hover {{
        border-color: var(--ss-primary-border);
        box-shadow: var(--ss-shadow-md);
    }}
    .ss-product-card-top {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
        margin-bottom: var(--ss-space-2);
    }}
    .ss-product-verified {{
        display: inline-flex;
        align-items: center;
        gap: 4px;
        font-size: 0.74rem;
        font-weight: 600;
        color: var(--ss-success);
        white-space: nowrap;
    }}
    .ss-product-title {{
        font-size: 1.02rem;
        font-weight: 700;
        color: var(--ss-text-primary);
        line-height: 1.35;
        overflow-wrap: break-word;
    }}
    .ss-product-foot {{
        border-top: 1px solid var(--ss-border);
        padding-top: var(--ss-space-3);
        display: flex;
        align-items: flex-end;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
    }}
    .ss-product-price-label {{
        font-size: 0.68rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--ss-text-secondary);
        margin-bottom: 2px;
    }}
    .ss-product-price {{
        font-size: 1.32rem;
        font-weight: 800;
        color: var(--ss-primary);
        line-height: 1.1;
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.02em;
    }}
    .ss-product-seller {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 0.76rem;
        color: var(--ss-text-secondary);
        background: var(--ss-surface-subtle);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-sm);
        padding: 3px 8px;
        max-width: 100%;
    }}
    .ss-product-seller strong {{
        color: var(--ss-text-body);
        font-weight: 600;
    }}

    .ss-rec-card {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-top: 3px solid var(--ss-primary);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-4);
        box-shadow: var(--ss-shadow-sm);
        height: 100%;
        min-height: 224px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        gap: var(--ss-space-3);
        transition: border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    .ss-rec-card:hover {{
        border-color: var(--ss-border-strong);
        box-shadow: var(--ss-shadow-md);
    }}
    .ss-rec-meta {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: var(--ss-space-2);
        font-size: 0.78rem;
        color: var(--ss-text-secondary);
        margin-top: 6px;
    }}
    .ss-rec-rationale {{
        background: var(--ss-background);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-sm);
        padding: 8px 10px;
        font-size: 0.79rem;
        color: var(--ss-text-body);
        line-height: 1.42;
    }}

    /* Native Metric Cards */
    div[data-testid="stMetric"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-4);
        box-shadow: var(--ss-shadow-sm);
        height: 100%;
    }}
    div[data-testid="stMetric"] label,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] p,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] div,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] * {{
        color: var(--ss-text-secondary) !important;
        font-weight: 700 !important;
        font-size: 0.74rem !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        overflow-wrap: break-word !important;
        word-break: normal !important;
        line-height: 1.25 !important;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricValue"],
    div[data-testid="stMetric"] [data-testid="stMetricValue"] > div,
    div[data-testid="stMetric"] [data-testid="stMetricValue"] div,
    div[data-testid="stMetric"] [data-testid="stMetricValue"] * {{
        color: var(--ss-text-primary) !important;
        font-weight: 800 !important;
        font-size: clamp(1.02rem, 1.3vw, 1.45rem) !important;
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        overflow-wrap: break-word !important;
        word-break: normal !important;
        line-height: 1.2 !important;
    }}
    div[data-testid="stMetric"] > div,
    div[data-testid="stMetric"] div:has(> [data-testid="stMetricDelta"]) {{
        max-width: 100% !important;
        overflow: visible !important;
        flex-wrap: wrap !important;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] {{
        display: inline-flex !important;
        align-items: center !important;
        gap: var(--ss-space-1) !important;
        white-space: normal !important;
        height: auto !important;
        width: fit-content !important;
        max-width: 100% !important;
        border-radius: var(--ss-radius-sm) !important;
        padding: 3px var(--ss-space-2) !important;
        font-size: clamp(0.72rem, 0.85vw, 0.82rem) !important;
        line-height: 1.3 !important;
        flex-shrink: 1 !important;
        overflow: visible !important;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] svg {{
        flex-shrink: 0 !important;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] > div,
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] :not(svg):not(path) {{
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        overflow-wrap: break-word !important;
        word-break: normal !important;
        line-height: 1.3 !important;
        min-width: 0 !important;
        flex: 0 1 auto !important;
    }}

    /* Status & Header Pills */
    .ss-pill {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 6px;
        white-space: nowrap !important;
        width: auto;
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-pill);
        padding: 6px var(--ss-space-3);
        font-size: 0.8rem;
        font-weight: 600;
        color: var(--ss-text-body);
        box-shadow: var(--ss-shadow-xs);
    }}
    .ss-header-pill {{
        width: 100%;
    }}
    .ss-pill-online {{
        background: var(--ss-success-bg);
        border-color: var(--ss-success-border);
        color: var(--ss-success);
    }}
    .ss-pill-offline {{
        background: var(--ss-warning-bg);
        border-color: var(--ss-warning-border);
        color: var(--ss-warning);
    }}
    .ss-user-chip {{
        display: inline-flex;
        align-items: center;
        gap: var(--ss-space-2);
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-pill);
        padding: var(--ss-space-1) var(--ss-space-3) var(--ss-space-1) 6px;
        box-shadow: var(--ss-shadow-xs);
        flex-shrink: 0;
    }}
    .ss-user-chip-name {{
        font-size: 0.8rem;
        font-weight: 700;
        color: var(--ss-text-primary);
        white-space: nowrap;
    }}
    .ss-user-chip-role {{
        font-size: 0.72rem;
        color: var(--ss-text-secondary);
        white-space: nowrap;
    }}
    .ss-top-utility-strip {{
        display: flex;
        align-items: center;
        justify-content: flex-end;
        flex-wrap: wrap;
        gap: 6px;
        width: 100%;
    }}
    .ss-auth-header {{
        padding-bottom: 14px;
        margin-bottom: 4px;
        border-bottom: 1px solid var(--ss-border);
    }}
    .ss-auth-header-top {{
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        flex-wrap: wrap;
        gap: var(--ss-space-3);
    }}
    .ss-auth-brand {{
        display: flex;
        align-items: center;
        gap: var(--ss-space-3);
    }}
    .ss-auth-brand-mark {{
        width: 40px;
        height: 40px;
        border-radius: var(--ss-radius-card);
        background: linear-gradient(135deg, var(--ss-primary) 0%, var(--ss-navy) 100%);
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 3px 10px rgba(37, 99, 235, 0.24);
        flex-shrink: 0;
    }}
    .ss-auth-eyebrow {{
        margin-bottom: 2px !important;
    }}
    .ss-auth-title {{
        margin: 0 !important;
        font-size: 1.375rem !important;
        font-weight: 800 !important;
        color: var(--ss-text-primary) !important;
        line-height: 1.15 !important;
    }}
    .ss-auth-subtitle {{
        margin: 10px 0 0 0;
        font-size: 0.84rem;
        color: var(--ss-text-secondary);
        line-height: 1.45;
    }}
    .ss-popover-alert-list {{
        display: flex;
        flex-direction: column;
        gap: var(--ss-space-2);
    }}
    .ss-popover-alert {{
        display: flex;
        align-items: flex-start;
        gap: var(--ss-space-2);
        font-size: 0.82rem;
        color: var(--ss-text-body);
        line-height: 1.4;
    }}
    .ss-popover-clear {{
        color: var(--ss-success);
        font-weight: 600;
        align-items: center;
    }}
    .ss-avatar {{
        width: 30px;
        height: 30px;
        border-radius: var(--ss-radius-pill);
        background: linear-gradient(135deg, var(--ss-primary) 0%, var(--ss-navy) 100%);
        color: var(--ss-surface);
        font-weight: 700;
        font-size: 0.78rem;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}

    /* Inline code polish on light canvas */
    .stApp code {{
        background: var(--ss-primary-soft);
        color: var(--ss-primary-hover);
        border-radius: var(--ss-radius-sm);
        padding: 1px 6px;
        font-weight: 600;
        font-family: var(--ss-font-mono) !important;
    }}

    /* Semantic Status Badges (WCAG AA Contrast Verified) */
    .sp-badge {{
        display: inline-flex;
        align-items: center;
        gap: var(--ss-space-1);
        padding: 3px 10px;
        border-radius: var(--ss-radius-pill);
        font-size: 0.75rem;
        font-weight: 700;
        text-align: center;
        letter-spacing: 0.02em;
        white-space: nowrap !important;
    }}
    .badge-healthy {{
        background-color: var(--ss-success-bg);
        color: var(--ss-success);
        border: 1px solid var(--ss-success-border);
    }}
    .badge-warning {{
        background-color: var(--ss-warning-bg);
        color: var(--ss-warning);
        border: 1px solid var(--ss-warning-border);
    }}
    .badge-critical {{
        background-color: var(--ss-error-bg);
        color: var(--ss-error-text);
        border: 1px solid var(--ss-error-border);
    }}
    .badge-primary,
    .badge-violet {{
        background-color: var(--ss-primary-soft);
        color: var(--ss-primary-hover);
        border: 1px solid var(--ss-primary-border);
    }}
    .badge-sky {{
        background-color: var(--ss-info-bg);
        color: var(--ss-info-text);
        border: 1px solid var(--ss-info-border);
    }}
    .badge-neutral {{
        background-color: var(--ss-surface-subtle);
        color: var(--ss-text-secondary);
        border: 1px solid var(--ss-border-strong);
    }}
    .sp-badge-sm {{
        padding: 2px 8px;
        font-size: 0.7rem;
        line-height: 1.3;
    }}

    /* -- Button Hierarchy: Primary (#2563EB) vs Secondary (#FFFFFF) -------- */
    .stButton > button,
    div[data-testid="stFormSubmitButton"] > button,
    div[data-testid="stDownloadButton"] > button {{
        border-radius: var(--ss-radius-card) !important;
        font-weight: 600 !important;
        padding: var(--ss-space-2) var(--ss-space-4) !important;
        transition: all 0.16s ease-in-out !important;
    }}
    .stButton > button[kind="primary"],
    .stButton > button[data-testid="stBaseButton-primary"],
    .stButton > button[data-testid="baseButton-primary"],
    div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"],
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"] {{
        background: var(--ss-primary) !important;
        color: var(--ss-surface) !important;
        border: 1px solid var(--ss-primary-hover) !important;
        box-shadow: 0 1px 3px rgba(37, 99, 235, 0.24) !important;
    }}
    .stButton > button[kind="primary"]:hover:not(:disabled),
    .stButton > button[data-testid="stBaseButton-primary"]:hover:not(:disabled),
    .stButton > button[data-testid="baseButton-primary"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled) {{
        background: var(--ss-primary-hover) !important;
        border-color: var(--ss-primary-active) !important;
        box-shadow: 0 4px 10px rgba(37, 99, 235, 0.28) !important;
        transform: translateY(-1px);
    }}

    .stButton > button[kind="secondary"],
    .stButton > button[data-testid="stBaseButton-secondary"],
    .stButton > button[data-testid="baseButton-secondary"],
    div[data-testid="stFormSubmitButton"] > button[kind="secondaryFormSubmit"],
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-secondaryFormSubmit"],
    div[data-testid="stDownloadButton"] > button {{
        background: var(--ss-surface) !important;
        color: var(--ss-navy) !important;
        border: 1px solid var(--ss-border-strong) !important;
        box-shadow: var(--ss-shadow-xs) !important;
    }}
    .stButton > button[kind="secondary"]:hover:not(:disabled),
    .stButton > button[data-testid="stBaseButton-secondary"]:hover:not(:disabled),
    .stButton > button[data-testid="baseButton-secondary"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[kind="secondaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-secondaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stDownloadButton"] > button:hover:not(:disabled) {{
        background: var(--ss-primary-soft) !important;
        border-color: var(--ss-primary) !important;
        color: var(--ss-primary-hover) !important;
        transform: translateY(-1px);
    }}

    .stButton > button:disabled,
    div[data-testid="stFormSubmitButton"] > button:disabled,
    div[data-testid="stDownloadButton"] > button:disabled {{
        background: var(--ss-border) !important;
        color: var(--ss-text-body) !important;
        border: 1px solid var(--ss-border-strong) !important;
        box-shadow: none !important;
        opacity: 1 !important;
        transform: none !important;
        cursor: not-allowed !important;
    }}

    /* Form, Input, Tabs, Tables & Focus Accessibility */
    div[data-testid="stForm"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        padding: var(--ss-space-6);
        box-shadow: var(--ss-shadow-sm);
    }}
    div[data-baseweb="input"],
    div[data-baseweb="textarea"],
    div[data-baseweb="select"] > div {{
        border-radius: var(--ss-radius-card) !important;
    }}
    div[data-baseweb="input"]:focus-within,
    div[data-baseweb="textarea"]:focus-within,
    div[data-baseweb="select"] > div:focus-within {{
        border-color: var(--ss-primary) !important;
        box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.16) !important;
    }}
    .stButton > button:focus-visible,
    div[data-testid="stFormSubmitButton"] > button:focus-visible,
    div[data-testid="stDownloadButton"] > button:focus-visible,
    button[data-baseweb="tab"]:focus-visible,
    [data-testid="stPopover"] > div > button:focus-visible,
    input:focus-visible,
    textarea:focus-visible,
    a:focus-visible {{
        outline: 2px solid var(--ss-primary) !important;
        outline-offset: 2px !important;
    }}
    button[data-baseweb="tab"] {{
        font-weight: 600 !important;
        color: var(--ss-text-secondary) !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: var(--ss-primary-hover) !important;
    }}
    div[data-baseweb="tab-highlight"] {{
        background-color: var(--ss-primary) !important;
    }}
    div[data-testid="stDataFrame"] {{
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-card);
        overflow: hidden;
        box-shadow: var(--ss-shadow-xs);
    }}

    /* -- Responsive Viewport & Content-Width Container Rules ---------------- */
    @container ss-main (max-width: 880px) {{
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(5)) {{
            flex-wrap: wrap !important;
            gap: var(--ss-space-2) !important;
        }}
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(5)) > [data-testid="stColumn"] {{
            flex: 1 1 calc(33.33% - var(--ss-space-2)) !important;
            min-width: 175px !important;
            max-width: 100% !important;
        }}
    }}
    @container ss-main (min-width: 541px) and (max-width: 820px) {{
        .ss-responsive-grid {{
            grid-template-columns: repeat(var(--ss-cols-tablet, 2), minmax(0, 1fr));
        }}
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3)):has([data-testid="stMetric"], .ss-quick-tile, .ss-kpi-card) {{
            flex-wrap: wrap !important;
        }}
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3)):has([data-testid="stMetric"], .ss-quick-tile, .ss-kpi-card) > [data-testid="stColumn"] {{
            flex: 1 1 calc(50% - var(--ss-space-3)) !important;
            min-width: calc(50% - var(--ss-space-3)) !important;
            max-width: 100% !important;
        }}
    }}
    @container ss-main (max-width: 820px) {{
        [data-testid="stHorizontalBlock"]:has(.ss-hero):has(> [data-testid="stColumn"]:nth-child(2)) {{
            flex-wrap: wrap !important;
        }}
        [data-testid="stHorizontalBlock"]:has(.ss-hero):has(> [data-testid="stColumn"]:nth-child(2)) > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }}
        .ss-top-utility-strip {{
            justify-content: flex-start;
        }}
    }}
    @container ss-main (max-width: 540px) {{
        .ss-responsive-grid {{
            grid-template-columns: repeat(var(--ss-cols-mobile, 1), minmax(0, 1fr));
            gap: var(--ss-space-2);
            margin-bottom: var(--ss-space-3);
        }}
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"], .ss-quick-tile, .ss-kpi-card, .ss-panel-header) {{
            flex-wrap: wrap !important;
        }}
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"], .ss-quick-tile, .ss-kpi-card, .ss-panel-header) > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            min-width: 100% !important;
            max-width: 100% !important;
        }}
        .ss-hero {{
            padding: var(--ss-space-4);
        }}
        .ss-hero h2 {{
            font-size: 1.3rem !important;
        }}
        .ss-page-header {{
            padding: 10px 14px;
            margin-bottom: var(--ss-space-2);
        }}
        .ss-page-header-main {{
            gap: var(--ss-space-2);
        }}
        .ss-page-header-id {{
            gap: var(--ss-space-2);
        }}
        .ss-page-header-icon {{
            width: 30px;
            height: 30px;
        }}
        .ss-page-header-title {{
            font-size: 1.08rem !important;
        }}
        .ss-page-header-sub {{
            font-size: 0.78rem;
            line-height: 1.35;
            margin-top: 2px;
        }}
        .ss-page-header-pills {{
            gap: 4px;
        }}
        .ss-meta-chip {{
            padding: 2px 8px;
            font-size: 0.7rem;
        }}
        .ss-top-utility-strip {{
            gap: 4px;
        }}
        .ss-pill {{
            padding: 4px 9px;
            font-size: 0.73rem;
        }}
        .ss-user-chip {{
            padding: 2px 9px 2px 4px;
            gap: 6px;
        }}
    }}
    @media (max-width: 1120px) {{
        .ss-top-utility-strip {{
            justify-content: flex-start;
        }}
    }}
    @media (max-width: 768px) {{
        .block-container,
        [data-testid="stMainBlockContainer"] {{
            padding-top: {'2.25rem' if not authenticated else '2.75rem'} !important;
            padding-left: var(--ss-space-3) !important;
            padding-right: var(--ss-space-3) !important;
            padding-bottom: var(--ss-space-6) !important;
        }}
        [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {{
            gap: 0.55rem !important;
        }}
        .ss-pill {{
            white-space: nowrap !important;
            text-align: center;
        }}
    }}
    @media (max-width: 520px) {{
        .ss-responsive-grid {{
            grid-template-columns: repeat(var(--ss-cols-mobile, 1), minmax(0, 1fr));
        }}
    }}
    </style>
    """


def render_brand_logo_html(subtitle: str = "MARKETPLACE ANALYTICS") -> str:
    """Render ShopSense sidebar brand header with local Lucide SVG brand mark."""
    from dashboard.components import compact_html

    safe_sub = html.escape(subtitle)
    brand_svg = render_icon_svg("layers", size=20, color=PALETTE.surface, stroke_width=2.0)
    return compact_html(f"""
    <div style="display:flex; align-items:center; gap:12px; padding:4px 2px 10px 2px;">
        <div style="width:38px; height:38px; border-radius:8px; background:linear-gradient(135deg,{PALETTE.primary} 0%,{PALETTE.primary_hover} 100%); display:flex; align-items:center; justify-content:center; box-shadow:0 3px 10px rgba(37,99,235,0.34); flex-shrink:0; border:1px solid rgba(96,165,250,0.4);">
            {brand_svg}
        </div>
        <div>
            <div style="font-size:1.25rem; font-weight:800; color:{PALETTE.surface}; line-height:1.1; letter-spacing:-0.02em;">Shop<span style="color:{PALETTE.secondary};">Sense</span></div>
            <div style="font-size:0.75rem; font-weight:700; letter-spacing:0.08em; color:{PALETTE.text_muted_on_navy}; margin-top:2px;">{safe_sub}</div>
        </div>
    </div>
    """)


def render_hero_banner_html(tag: str, title: str, subtitle: str, pills: Iterable[str]) -> str:
    """Render Enterprise Navy hero banner card with dynamic metric pills."""
    from dashboard.components import compact_html

    pills_html = "".join(f'<span class="ss-hero-pill">{html.escape(str(p))}</span>' for p in pills if p)
    return compact_html(f"""
    <div class="ss-hero">
        <div class="ss-hero-tag">{html.escape(tag)}</div>
        <h2>{html.escape(title)}</h2>
        <p>{html.escape(subtitle)}</p>
        <div class="ss-hero-pills">{pills_html}</div>
    </div>
    """)


def render_quick_tile_html(icon: str, title: str, subtitle: str) -> str:
    """Render compact white intelligence card using unified components quick-action builder."""
    from dashboard.components import render_quick_action_card_html

    return render_quick_action_card_html(title, subtitle, icon=icon)


def render_product_card_html(
    category: str,
    name: str,
    price: float,
    vendor_name: str,
    badge_text: str = "Approved Seller",
) -> str:
    """Render storefront product card with Enterprise Navy & Blue styling and Lucide icons."""
    from dashboard.components import compact_html

    check_svg = render_icon_svg("check", size=13, color=PALETTE.success, stroke_width=2.2)
    store_svg = render_icon_svg("store", size=12, color=PALETTE.text_secondary, stroke_width=1.9)
    return compact_html(f"""
    <div class="ss-product-card">
        <div>
            <div class="ss-product-card-top">
                <span class="sp-badge badge-primary sp-badge-sm">{html.escape(str(category or 'Retail'))}</span>
                <span class="ss-product-verified">{check_svg}<span>{html.escape(badge_text)}</span></span>
            </div>
            <div class="ss-product-title">{html.escape(str(name))}</div>
        </div>
        <div class="ss-product-foot">
            <div>
                <div class="ss-product-price-label">Unit Price</div>
                <div class="ss-product-price">₹{float(price):,.2f}</div>
            </div>
            <span class="ss-product-seller">{store_svg}<span><strong>{html.escape(str(vendor_name))}</strong></span></span>
        </div>
    </div>
    """)


def render_recommendation_card_html(
    name: str,
    category: str,
    price: float,
    vendor_name: str,
    rec_type: str,
    score: float,
    rationale: str,
) -> str:
    """Render recommendation card with Primary Blue accent border and Lucide icons."""
    from dashboard.components import compact_html

    star_svg = render_icon_svg("star", size=12, color=PALETTE.success, stroke_width=2.0)
    store_svg = render_icon_svg("store", size=12, color=PALETTE.text_secondary, stroke_width=1.9)
    return compact_html(f"""
    <div class="ss-rec-card">
        <div>
            <div class="ss-product-card-top">
                <span class="sp-badge badge-primary sp-badge-sm">{html.escape(str(category or 'Catalog'))}</span>
                <span class="sp-badge badge-healthy sp-badge-sm">{star_svg}<span>Score {float(score):.2f}</span></span>
            </div>
            <div class="ss-product-title" style="margin-bottom:6px;">{html.escape(str(name))}</div>
            <div class="ss-product-price">₹{float(price):,.2f}</div>
            <div class="ss-rec-meta">
                <span class="ss-product-seller">{store_svg}<span><strong>{html.escape(str(vendor_name))}</strong></span></span>
                <span class="sp-badge badge-sky sp-badge-sm">{html.escape(str(rec_type))}</span>
            </div>
        </div>
        <div class="ss-rec-rationale">
            {html.escape(str(rationale))}
        </div>
    </div>
    """)
