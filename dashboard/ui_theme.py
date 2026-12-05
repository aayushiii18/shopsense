"""
dashboard/ui_theme.py — ShopSense Enterprise UI Theme, Layout Components & Chart Styling.

Provides:
  - Cool White SaaS canvas (#F8FAFC) with Midnight Navy sidebar (#111827),
    Electric Violet primary accents (#8B5CF6), Sky Blue secondary accents (#38BDF8),
    Emerald positive indicators (#10B981), and Amber warning indicators (#F59E0B).
  - Consistent semantic CSS tokens, rounded cards, badges, KPI tiles, and hero banners.
  - Coordinated light Plotly chart theme helper (`style_chart`).
"""

import html
from typing import Iterable, Optional

BRAND_PALETTE = [
    "#8B5CF6",  # Electric Violet (Primary)
    "#38BDF8",  # Sky Blue (Secondary)
    "#10B981",  # Emerald (Positive)
    "#6366F1",  # Indigo
    "#F59E0B",  # Amber (Warning)
    "#64748B",  # Cool Slate
    "#111827",  # Midnight Navy
]

BRAND_CONTINUOUS_SCALE = [
    [0.0, "#E0F2FE"],
    [0.45, "#38BDF8"],
    [0.75, "#6366F1"],
    [1.0, "#8B5CF6"],
]

CHART_HEIGHT_SM = 300
CHART_HEIGHT_MD = 350


def style_chart(
    fig,
    height: Optional[int] = None,
    show_legend: Optional[bool] = None,
    title: Optional[str] = None,
    margin: Optional[dict] = None,
):
    """Apply unified clean Cool White enterprise Plotly layout to any figure."""
    top_margin = 52
    leg = getattr(fig.layout, "legend", None)
    if getattr(leg, "orientation", None) == "h" and (getattr(leg, "y", None) or 0) >= 1.0:
        top_margin = 76
    layout_kwargs = dict(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(
            family="Plus Jakarta Sans, Inter, -apple-system, BlinkMacSystemFont, sans-serif",
            color="#1E293B",
            size=12,
        ),
        hoverlabel=dict(bgcolor="#111827", font_color="#F8FAFC", bordercolor="#8B5CF6"),
        margin=margin or dict(l=20, r=24, t=top_margin, b=30),
    )
    existing_title = getattr(getattr(fig.layout, "title", None), "text", None)
    if title is not None:
        layout_kwargs["title"] = dict(text=title, font=dict(color="#0F172A", size=15))
    elif existing_title:
        layout_kwargs["title_font"] = dict(color="#0F172A", size=15)
    else:
        # Prevent Plotly.js from rendering literal "undefined" when title is unset
        layout_kwargs["title"] = dict(text="")
    if height is not None:
        layout_kwargs["height"] = height
    if show_legend is not None:
        layout_kwargs["showlegend"] = show_legend

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        gridcolor="#F1F5F9",
        linecolor="#E2E8F0",
        tickfont=dict(color="#475569", size=11),
        automargin=True,
    )
    fig.update_yaxes(
        gridcolor="#F1F5F9",
        linecolor="#E2E8F0",
        tickfont=dict(color="#475569", size=11),
        automargin=True,
    )
    return fig


def get_global_css(authenticated: bool = True) -> str:
    """Return global CSS for the Midnight Navy + Electric Violet + Sky Blue theme."""
    hide_sidebar_css = (
        """
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
        """
        if not authenticated
        else ""
    )

    bg_rule = (
        "background: radial-gradient(circle at top right, rgba(139, 92, 246, 0.11), transparent 46%), "
        "radial-gradient(circle at bottom left, rgba(56, 189, 248, 0.11), transparent 46%), "
        "var(--ss-canvas);"
        if not authenticated
        else "background-color: var(--ss-canvas);"
    )

    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root {{
        --ss-navy: #111827;
        --ss-navy-elev: #1E293B;
        --ss-violet: #8B5CF6;
        --ss-violet-hover: #7C3AED;
        --ss-violet-active: #6D28D9;
        --ss-violet-soft: #F5F3FF;
        --ss-sky: #38BDF8;
        --ss-sky-soft: #E0F2FE;
        --ss-canvas: #F8FAFC;
        --ss-surface: #FFFFFF;
        --ss-emerald: #10B981;
        --ss-amber: #F59E0B;
        --ss-danger: #EF4444;
        --ss-text-primary: #0F172A;
        --ss-text-secondary: #334155;
        --ss-text-muted: #475569;
        --ss-text-subtle: #64748B;
        --ss-border: #E2E8F0;
        --ss-border-strong: #CBD5E1;
        --ss-radius-sm: 8px;
        --ss-radius-md: 12px;
        --ss-radius-lg: 16px;
        --ss-radius-pill: 999px;
        --ss-shadow-sm: 0 1px 4px rgba(15, 23, 42, 0.04);
        --ss-shadow-md: 0 6px 18px rgba(15, 23, 42, 0.06);
        --ss-shadow-hero: 0 10px 26px rgba(17, 24, 39, 0.14);
    }}

    {hide_sidebar_css}

    html, body, [class*="css"], .stApp {{
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}

    .stApp {{
        {bg_rule}
        color: var(--ss-text-primary);
    }}

    /* Clean top header chrome */
    header[data-testid="stHeader"] {{
        background-color: rgba(248, 250, 252, 0.9) !important;
        backdrop-filter: blur(8px);
        height: 3.1rem !important;
    }}

    .block-container,
    [data-testid="stMainBlockContainer"] {{
        padding-top: {'3.5rem' if not authenticated else '4.5rem'} !important;
        padding-bottom: 2.5rem !important;
        max-width: 1460px !important;
    }}

    /* ── Midnight Navy Sidebar (#111827) ─────────────────────────────────── */
    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, var(--ss-navy) 0%, var(--ss-text-primary) 100%) !important;
        border-right: 1px solid var(--ss-navy-elev) !important;
    }}
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li,
    section[data-testid="stSidebar"] div[role="radiogroup"] label p,
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] h4 {{
        color: #E2E8F0;
    }}
    section[data-testid="stSidebar"] hr {{
        border-color: rgba(148, 163, 184, 0.18) !important;
        margin: 0.85rem 0 !important;
    }}
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
        color: #94A3B8 !important;
        font-size: 0.8rem !important;
    }}
    section[data-testid="stSidebar"] code,
    section[data-testid="stSidebar"] .stCaption code {{
        background: rgba(139, 92, 246, 0.18) !important;
        color: #DDD6FE !important;
        border: 1px solid rgba(167, 139, 250, 0.36) !important;
        border-radius: 6px !important;
        padding: 2px 7px !important;
        font-size: 0.78rem !important;
    }}

    /* Sidebar Navigation Radio -> Pill Buttons */
    section[data-testid="stSidebar"] div[role="radiogroup"] > label {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: var(--ss-radius-sm) !important;
        padding: 8px 12px !important;
        margin-bottom: 4px !important;
        transition: all 0.16s ease;
        cursor: pointer;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {{
        background: rgba(56, 189, 248, 0.12) !important;
        border-color: rgba(56, 189, 248, 0.28) !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"],
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) {{
        background: linear-gradient(90deg, rgba(139, 92, 246, 0.28) 0%, rgba(56, 189, 248, 0.12) 100%) !important;
        border: 1px solid rgba(139, 92, 246, 0.58) !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.24);
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p {{
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:focus-visible) {{
        outline: 2px solid var(--ss-sky) !important;
        outline-offset: 2px !important;
    }}
    section[data-testid="stSidebar"] div[role="radiogroup"] input[type="radio"] {{
        accent-color: var(--ss-violet) !important;
    }}
    section[data-testid="stSidebar"] .stButton > button {{
        background: rgba(255, 255, 255, 0.08) !important;
        color: var(--ss-canvas) !important;
        border: 1px solid rgba(148, 163, 184, 0.32) !important;
        box-shadow: none !important;
    }}
    section[data-testid="stSidebar"] .stButton > button:hover:not(:disabled) {{
        background: rgba(139, 92, 246, 0.28) !important;
        border-color: var(--ss-violet) !important;
        color: #FFFFFF !important;
    }}
    section[data-testid="stSidebar"] .stButton > button:focus-visible,
    section[data-testid="stSidebar"] a:focus-visible {{
        outline: 2px solid var(--ss-sky) !important;
        outline-offset: 2px !important;
    }}

    /* ── Typography ──────────────────────────────────────────────────────── */
    h1, h2, h3, h4, h5 {{
        color: var(--ss-text-primary) !important;
        letter-spacing: -0.02em;
    }}
    .ss-hero h2 {{
        color: #FFFFFF !important;
    }}

    /* ── Cards, Hero & Metric Tiles ──────────────────────────────────────── */
    .sp-card,
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-md);
        box-shadow: var(--ss-shadow-sm);
    }}
    .sp-card {{
        padding: 18px 20px;
        margin-bottom: 14px;
        transition: box-shadow 0.18s ease, border-color 0.18s ease;
    }}
    .sp-card:hover {{
        box-shadow: var(--ss-shadow-md);
        border-color: var(--ss-border-strong);
    }}
    .sp-card-title {{
        font-size: 0.76rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--ss-text-subtle);
        margin-bottom: 6px;
    }}
    .sp-card-sub {{
        font-size: 0.82rem;
        color: var(--ss-text-muted);
        margin-top: 6px;
    }}

    /* Midnight Navy + Subtle Violet Hero Banner */
    .ss-hero {{
        background: linear-gradient(135deg, var(--ss-navy) 0%, var(--ss-navy-elev) 58%, #2E1065 100%);
        border: 1px solid #312E81;
        border-radius: var(--ss-radius-lg);
        padding: 26px 28px;
        margin-bottom: 18px;
        color: #FFFFFF;
        box-shadow: var(--ss-shadow-hero);
    }}
    .ss-hero-tag {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(139, 92, 246, 0.22);
        border: 1px solid rgba(167, 139, 250, 0.42);
        color: #DDD6FE;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 4px 12px;
        border-radius: var(--ss-radius-pill);
        margin-bottom: 12px;
    }}
    .ss-hero h2 {{
        color: #FFFFFF !important;
        font-size: 1.65rem !important;
        font-weight: 800 !important;
        margin: 0 0 8px 0 !important;
    }}
    .ss-hero p {{
        color: #CBD5E1;
        font-size: 0.94rem;
        line-height: 1.5;
        margin: 0 0 14px 0;
        max-width: 780px;
    }}
    .ss-hero-pills {{
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
    }}
    .ss-hero-pill {{
        background: rgba(56, 189, 248, 0.12);
        border: 1px solid rgba(56, 189, 248, 0.32);
        color: var(--ss-sky-soft);
        font-size: 0.78rem;
        font-weight: 600;
        padding: 5px 12px;
        border-radius: var(--ss-radius-pill);
    }}

    /* Quick Action Strip Cards */
    .ss-quick-tile {{
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-md);
        padding: 12px 14px;
        min-height: 78px;
        display: flex;
        align-items: center;
        gap: 12px;
        margin-bottom: 8px;
        box-shadow: var(--ss-shadow-sm);
    }}
    .ss-icon-box {{
        width: 38px;
        height: 38px;
        border-radius: var(--ss-radius-sm);
        background: var(--ss-violet-soft);
        color: var(--ss-violet-hover);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.15rem;
        flex-shrink: 0;
        border: 1px solid #DDD6FE;
    }}

    /* Native Metric Styling */
    div[data-testid="stMetric"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-md);
        padding: 14px 14px;
        box-shadow: var(--ss-shadow-sm);
        height: 100%;
    }}
    div[data-testid="stMetric"] label,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] p,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] div,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] * {{
        color: var(--ss-text-subtle) !important;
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
        gap: 4px !important;
        white-space: normal !important;
        height: auto !important;
        width: fit-content !important;
        max-width: 100% !important;
        border-radius: var(--ss-radius-sm) !important;
        padding: 3px 8px !important;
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

    /* Status & Header Pills (compact inline by default; full width only in header columns) */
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
        padding: 6px 12px;
        font-size: 0.8rem;
        font-weight: 600;
        color: var(--ss-text-secondary);
        box-shadow: var(--ss-shadow-sm);
    }}
    .ss-header-pill {{
        width: 100%;
    }}
    .ss-pill-online {{
        background: #ECFDF5;
        border-color: #A7F3D0;
        color: #047857;
    }}
    .ss-pill-offline {{
        background: #FEF3C7;
        border-color: #FDE68A;
        color: #B45309;
    }}
    .ss-user-chip {{
        display: flex;
        align-items: center;
        gap: 10px;
        background: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-pill);
        padding: 4px 14px 4px 6px;
        box-shadow: var(--ss-shadow-sm);
    }}
    .ss-avatar {{
        width: 30px;
        height: 30px;
        border-radius: var(--ss-radius-pill);
        background: linear-gradient(135deg, var(--ss-violet) 0%, var(--ss-sky) 100%);
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.78rem;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}

    /* Inline code polish on light canvas */
    .stApp code {{
        background: var(--ss-violet-soft);
        color: var(--ss-violet-active);
        border-radius: 6px;
        padding: 1px 6px;
        font-weight: 600;
    }}

    /* Status Badges (Emerald, Amber, Violet, Sky) */
    .sp-badge {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: var(--ss-radius-pill);
        font-size: 0.75rem;
        font-weight: 700;
        text-align: center;
        letter-spacing: 0.02em;
        white-space: nowrap !important;
    }}
    .badge-healthy {{ background-color: #DCFCE7; color: #15803D; border: 1px solid #86EFAC; }}
    .badge-warning {{ background-color: #FEF3C7; color: #B45309; border: 1px solid #FCD34D; }}
    .badge-critical {{ background-color: #FEE2E2; color: #B91C1C; border: 1px solid #FCA5A5; }}
    .badge-violet {{ background-color: #EDE9FE; color: #6D28D9; border: 1px solid #C4B5FD; }}
    .badge-sky {{ background-color: var(--ss-sky-soft); color: #0369A1; border: 1px solid #7DD3FC; }}

    /* ── Button Hierarchy: Primary (Violet) vs Secondary / Download (Cool White) ── */
    .stButton > button,
    div[data-testid="stFormSubmitButton"] > button,
    div[data-testid="stDownloadButton"] > button {{
        border-radius: var(--ss-radius-sm) !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.05rem !important;
        transition: all 0.18s ease-in-out !important;
    }}
    .stButton > button[kind="primary"],
    .stButton > button[data-testid="stBaseButton-primary"],
    .stButton > button[data-testid="baseButton-primary"],
    div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"],
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"] {{
        background: linear-gradient(135deg, var(--ss-violet) 0%, var(--ss-violet-hover) 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid var(--ss-violet-hover) !important;
        box-shadow: 0 2px 6px rgba(139, 92, 246, 0.24) !important;
    }}
    .stButton > button[kind="primary"]:hover:not(:disabled),
    .stButton > button[data-testid="stBaseButton-primary"]:hover:not(:disabled),
    .stButton > button[data-testid="baseButton-primary"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled) {{
        background: linear-gradient(135deg, var(--ss-violet-hover) 0%, var(--ss-violet-active) 100%) !important;
        box-shadow: 0 4px 14px rgba(139, 92, 246, 0.36) !important;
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
        box-shadow: var(--ss-shadow-sm) !important;
    }}
    .stButton > button[kind="secondary"]:hover:not(:disabled),
    .stButton > button[data-testid="stBaseButton-secondary"]:hover:not(:disabled),
    .stButton > button[data-testid="baseButton-secondary"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[kind="secondaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-secondaryFormSubmit"]:hover:not(:disabled),
    div[data-testid="stDownloadButton"] > button:hover:not(:disabled) {{
        background: var(--ss-violet-soft) !important;
        border-color: var(--ss-violet) !important;
        color: var(--ss-violet-active) !important;
        transform: translateY(-1px);
    }}

    .stButton > button:disabled,
    div[data-testid="stFormSubmitButton"] > button:disabled,
    div[data-testid="stDownloadButton"] > button:disabled {{
        background: var(--ss-border) !important;
        color: var(--ss-text-secondary) !important;
        border: 1px solid var(--ss-border-strong) !important;
        box-shadow: none !important;
        opacity: 1 !important;
        transform: none !important;
        cursor: not-allowed !important;
    }}

    /* Form, Input, Tabs & Keyboard Accessibility Focus Rings */
    div[data-testid="stForm"] {{
        background-color: var(--ss-surface);
        border: 1px solid var(--ss-border);
        border-radius: var(--ss-radius-md);
        padding: 20px;
        box-shadow: var(--ss-shadow-sm);
    }}
    div[data-baseweb="input"]:focus-within,
    div[data-baseweb="textarea"]:focus-within,
    div[data-baseweb="select"] > div:focus-within {{
        border-color: var(--ss-violet) !important;
        box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.16) !important;
    }}
    .stButton > button:focus-visible,
    div[data-testid="stFormSubmitButton"] > button:focus-visible,
    div[data-testid="stDownloadButton"] > button:focus-visible,
    button[data-baseweb="tab"]:focus-visible,
    [data-testid="stPopover"] > div > button:focus-visible,
    input:focus-visible,
    textarea:focus-visible,
    a:focus-visible {{
        outline: 2px solid var(--ss-violet) !important;
        outline-offset: 2px !important;
    }}
    button[data-baseweb="tab"] {{
        font-weight: 600 !important;
        color: var(--ss-text-muted) !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: var(--ss-violet-hover) !important;
    }}
    div[data-baseweb="tab-highlight"] {{
        background-color: var(--ss-violet) !important;
    }}

    /* ── Responsive Viewport Refinements ──────────────────────────────────── */
    @media (max-width: 820px) {{
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) {{
            flex-wrap: wrap !important;
        }}
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {{
            flex: 1 1 calc(50% - 0.75rem) !important;
            min-width: calc(50% - 0.75rem) !important;
            max-width: 100% !important;
        }}
    }}
    @media (max-width: 768px) {{
        .block-container,
        [data-testid="stMainBlockContainer"] {{
            padding-left: 1rem !important;
            padding-right: 1rem !important;
        }}
        .ss-hero {{
            padding: 18px 18px;
        }}
        .ss-hero h2 {{
            font-size: 1.3rem !important;
        }}
        .ss-pill {{
            white-space: normal !important;
            text-align: center;
            margin-bottom: 6px;
        }}
        .ss-user-chip {{
            padding: 4px 10px 4px 6px;
            gap: 8px;
        }}
    }}
    @media (max-width: 520px) {{
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }}
    }}
    </style>
    """


def render_brand_logo_html(subtitle: str = "MARKETPLACE ANALYTICS") -> str:
    """Render clean ShopSense sidebar brand header with violet-sky icon."""
    safe_sub = html.escape(subtitle)
    return f"""
    <div style="display:flex; align-items:center; gap:11px; padding:4px 2px 10px 2px;">
        <div style="width:38px; height:38px; border-radius:10px; background:linear-gradient(135deg,#8B5CF6 0%,#38BDF8 100%); display:flex; align-items:center; justify-content:center; box-shadow:0 4px 14px rgba(139,92,246,0.38); flex-shrink:0;">
            <span style="font-size:1.22rem;">🏬</span>
        </div>
        <div>
            <div style="font-size:1.28rem; font-weight:800; color:#FFFFFF; line-height:1.1; letter-spacing:-0.02em;">Shop<span style="color:#38BDF8;">Sense</span></div>
            <div style="font-size:0.75rem; font-weight:700; letter-spacing:0.08em; color:#94A3B8; margin-top:2px;">{safe_sub}</div>
        </div>
    </div>
    """


def render_hero_banner_html(tag: str, title: str, subtitle: str, pills: Iterable[str]) -> str:
    """Render Midnight Navy rounded hero banner card with dynamic metric pills."""
    pills_html = "".join(f'<span class="ss-hero-pill">{html.escape(str(p))}</span>' for p in pills if p)
    return f"""
    <div class="ss-hero">
        <div class="ss-hero-tag">{html.escape(tag)}</div>
        <h2>{html.escape(title)}</h2>
        <p>{html.escape(subtitle)}</p>
        <div class="ss-hero-pills">{pills_html}</div>
    </div>
    """


def render_quick_tile_html(icon: str, title: str, subtitle: str) -> str:
    """Render compact white intelligence highlight card."""
    return f"""
    <div class="ss-quick-tile">
        <div class="ss-icon-box">{html.escape(icon)}</div>
        <div>
            <div style="font-weight:700; font-size:0.9rem; color:#0F172A; line-height:1.2;">{html.escape(title)}</div>
            <div style="font-size:0.8rem; color:#475569; margin-top:2px;">{html.escape(subtitle)}</div>
        </div>
    </div>
    """


def render_product_card_html(category: str, name: str, price: float, vendor_name: str, badge_text: str = "Approved Seller") -> str:
    """Render Cool White storefront product card with Electric Violet & Emerald accents."""
    return f"""
    <div class="sp-card" style="padding:18px; min-height:175px; display:flex; flex-direction:column; justify-content:space-between;">
        <div>
            <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
                <span class="sp-badge badge-sky">{html.escape(str(category or 'Retail'))}</span>
                <span style="font-size:0.76rem; color:#047857; font-weight:600;">✓ {html.escape(badge_text)}</span>
            </div>
            <div style="font-size:1.05rem; font-weight:700; color:#0F172A; line-height:1.3; margin-bottom:8px;">{html.escape(str(name))}</div>
        </div>
        <div style="border-top:1px solid #F1F5F9; padding-top:10px; display:flex; justify-content:space-between; align-items:baseline;">
            <span style="font-size:1.35rem; font-weight:800; color:#7C3AED;">₹{float(price):,.2f}</span>
            <span style="font-size:0.78rem; color:#475569;">Sold by <strong style="color:#334155;">{html.escape(str(vendor_name))}</strong></span>
        </div>
    </div>
    """


def render_recommendation_card_html(
    name: str,
    category: str,
    price: float,
    vendor_name: str,
    rec_type: str,
    score: float,
    rationale: str,
) -> str:
    """Render recommendation showcase card with Electric Violet top accent & Emerald score badge."""
    return f"""
    <div class="sp-card" style="border-top: 3px solid #8B5CF6; min-height:220px; display:flex; flex-direction:column; justify-content:space-between;">
        <div>
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:8px;">
                <span class="sp-badge badge-violet">{html.escape(str(category or 'Catalog'))}</span>
                <span class="sp-badge badge-healthy">★ {float(score):.2f}</span>
            </div>
            <div style="font-size:1.02rem; font-weight:700; color:#0F172A; margin-bottom:4px;">{html.escape(str(name))}</div>
            <div style="font-size:1.25rem; font-weight:800; color:#7C3AED; margin-bottom:6px;">₹{float(price):,.2f}</div>
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; font-size:0.78rem; color:#475569; margin-bottom:10px;">
                <span>Vendor: <strong style="color:#334155;">{html.escape(str(vendor_name))}</strong></span>
                <span class="sp-badge badge-sky">{html.escape(str(rec_type))}</span>
            </div>
        </div>
        <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:8px 10px; font-size:0.8rem; color:#334155;">
            {html.escape(str(rationale))}
        </div>
    </div>
    """
