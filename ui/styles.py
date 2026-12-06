"""Dark and Light themes for Parallel Video Studio."""
from __future__ import annotations

PALETTES = {
    "dark": {
        "bg": "#13151a",
        "topbar": "#0d0f13",
        "panel": "#1b1e25",
        "panel2": "#232732",
        "line": "#313644",
        "text": "#e6e8ef",
        "muted": "#9aa3b2",
        "accent": "#2d8cff",
        "accent_hover": "#1b74e4",
        "accent2": "#4dd0e1",
        "ok": "#3ddc97",
        "warn": "#ffb454",
        "bad": "#ff6b6b",
        "empty": "#101217",
        "hover": "#1d2a3d",
        "code_bg": "#232732",
        "shadow": "0 2px 10px rgba(0, 0, 0, 0.25)",
        "verdict_good_bg": "rgba(61, 220, 151, 0.10)",
        "verdict_good_bd": "rgba(61, 220, 151, 0.45)",
        "verdict_bad_bg": "rgba(255, 180, 84, 0.10)",
        "verdict_bad_bd": "rgba(255, 180, 84, 0.48)",
        "badge_ok_bg": "rgba(61, 220, 151, 0.15)",
        "badge_proc_bg": "rgba(45, 140, 255, 0.18)",
        "badge_buf_bg": "rgba(255, 180, 84, 0.16)",
        "badge_pend_bg": "rgba(154, 163, 178, 0.14)",
    },
    "light": {
        "bg": "#f4f6fa",
        "topbar": "#ffffff",
        "panel": "#ffffff",
        "panel2": "#eef2f7",
        "line": "#d5dce6",
        "text": "#18202c",
        "muted": "#556070",
        "accent": "#1a6fe3",
        "accent_hover": "#1358ba",
        "accent2": "#0c8599",
        "ok": "#0f9f6e",
        "warn": "#c26a00",
        "bad": "#c93b3b",
        "empty": "#f8fafd",
        "hover": "#e7effb",
        "code_bg": "#e9eef6",
        "shadow": "0 2px 8px rgba(15, 23, 42, 0.06)",
        "verdict_good_bg": "rgba(15, 159, 110, 0.09)",
        "verdict_good_bd": "rgba(15, 159, 110, 0.42)",
        "verdict_bad_bg": "rgba(194, 106, 0, 0.09)",
        "verdict_bad_bd": "rgba(194, 106, 0, 0.42)",
        "badge_ok_bg": "rgba(15, 159, 110, 0.13)",
        "badge_proc_bg": "rgba(26, 111, 227, 0.13)",
        "badge_buf_bg": "rgba(194, 106, 0, 0.13)",
        "badge_pend_bg": "rgba(85, 96, 112, 0.11)",
    },
}

PLACEHOLDER = """<div class="empty {cls}"><div class="big">{icon}</div><div>{text}</div></div>"""


def get_css(theme: str = "dark") -> str:
    p = PALETTES.get(theme, PALETTES["dark"])
    color_scheme = "light" if theme == "light" else "dark"
    return f"""
<style>
:root {{
    color-scheme: {color_scheme};
    --bg: {p['bg']};
    --topbar: {p['topbar']};
    --panel: {p['panel']};
    --panel-2: {p['panel2']};
    --line: {p['line']};
    --text: {p['text']};
    --muted: {p['muted']};
    --accent: {p['accent']};
    --accent-hover: {p['accent_hover']};
    --accent-2: {p['accent2']};
    --ok: {p['ok']};
    --warn: {p['warn']};
    --bad: {p['bad']};
    --empty: {p['empty']};
    --hover: {p['hover']};
    --code-bg: {p['code_bg']};
    --shadow: {p['shadow']};
    --toprow: max(540px, calc(100vh - 140px));
}}

html, body, [data-testid="stAppViewContainer"], .stApp, [data-testid="stMain"] {{
    background-color: var(--bg) !important;
    color: var(--text) !important;
}}

[data-testid="stHeader"] {{
    background: transparent !important;
    height: 0 !important;
}}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDeployButton"], .stAppDeployButton,
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {{
    visibility: hidden !important;
    display: none !important;
}}

.block-container {{
    padding: 0.65rem 1.1rem 1.2rem 1.1rem !important;
    max-width: 100% !important;
}}
[data-testid="stVerticalBlock"] {{
    gap: 0.55rem;
}}
hr {{
    margin: 0.5rem 0 !important;
    border-color: var(--line) !important;
}}

/* Typography */
.stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
[data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] * {{
    color: var(--text);
}}
.stApp code {{
    background-color: var(--code-bg) !important;
    color: var(--text) !important;
    padding: 1px 5px;
    border-radius: 4px;
}}

/* Top header & compact 4-section navigation */
.topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background-color: var(--topbar);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 8px 14px;
    margin-bottom: 8px;
    box-shadow: var(--shadow);
}}
.topbar .brand {{
    font-weight: 700;
    font-size: 16px;
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--text);
}}
.topbar .logo {{
    width: 28px;
    height: 28px;
    border-radius: 7px;
    background: linear-gradient(135deg, var(--accent), #7c5cff);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    color: #ffffff;
}}
.topbar .crumbs {{
    color: var(--muted);
    font-size: 12px;
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
}}
.topbar .pill {{
    background-color: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 999px;
    padding: 3px 10px;
    color: var(--text);
}}

.st-key-topnav_wrap {{
    background-color: var(--panel);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 6px 8px;
    margin-bottom: 10px;
    box-shadow: var(--shadow);
}}

/* Bordered cards */
[data-testid="stVerticalBlockBorderWrapper"] {{
    background-color: var(--panel) !important;
    border: 1px solid var(--line) !important;
    border-radius: 10px !important;
    box-shadow: var(--shadow);
}}

.ptitle {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin: -2px 0 8px 0;
    padding-bottom: 6px;
    border-bottom: 1px solid var(--line);
    font-size: 12px;
    letter-spacing: 0.6px;
    text-transform: uppercase;
    color: var(--muted);
    font-weight: 600;
}}
.ptitle b {{
    color: var(--text);
    font-weight: 700;
}}
.ptitle .tc {{
    font-family: ui-monospace, Menlo, Consolas, monospace;
    color: var(--accent-2);
    letter-spacing: 0;
    font-size: 13px;
}}

/* Premiere-style 3-column Video Processing workspace */
div[data-testid="stLayoutWrapper"]:has(> .st-key-media),
div[data-testid="stLayoutWrapper"]:has(> .st-key-monitor),
div[data-testid="stLayoutWrapper"]:has(> .st-key-fx) {{
    height: var(--toprow) !important;
}}
div.stVerticalBlock.st-key-media,
div.stVerticalBlock.st-key-monitor,
div.stVerticalBlock.st-key-fx {{
    overflow-y: auto;
    overflow-x: hidden;
    box-sizing: border-box;
    scrollbar-width: thin;
}}
.st-key-monitor [data-testid="stImage"] {{
    display: flex;
    justify-content: center;
}}
.st-key-monitor [data-testid="stImage"] img {{
    width: auto !important;
    max-width: 100%;
    max-height: calc(var(--toprow) - 170px);
    object-fit: contain;
    border-radius: 4px;
}}
.st-key-monitor video {{
    max-height: calc(var(--toprow) - 190px);
    width: 100%;
    background: #000000;
    border-radius: 6px;
}}

/* Video preview sizing */
.stApp video {{
    width: 100%;
    max-height: 430px;
    background: #000000;
    border-radius: 8px;
}}

/* File uploader */
[data-testid="stFileUploaderDropzone"] {{
    background-color: var(--panel-2) !important;
    border: 2px dashed var(--line) !important;
    border-radius: 10px !important;
    padding: 14px 12px !important;
    color: var(--text) !important;
}}
[data-testid="stFileUploaderDropzone"]:hover {{
    border-color: var(--accent) !important;
    background-color: var(--hover) !important;
}}
[data-testid="stFileUploaderDropzone"] *,
[data-testid="stFileUploaderFile"] * {{
    color: var(--text) !important;
}}
[data-testid="stFileUploaderDropzone"] button {{
    background-color: var(--accent) !important;
    color: #ffffff !important;
    border: 0 !important;
    border-radius: 6px !important;
}}
[data-testid="stFileUploaderDropzone"] button * {{
    color: #ffffff !important;
}}

/* Buttons (high-specificity overrides for Streamlit BaseButton in Dark and Light modes) */
.stButton > button,
.stDownloadButton > button,
button[data-testid="stBaseButton-secondary"],
button[data-testid="stBaseButton-tertiary"] {{
    border-radius: 8px !important;
    border: 1px solid var(--line) !important;
    background-color: var(--panel-2) !important;
    color: var(--text) !important;
    transition: all 0.15s ease;
}}
.stButton > button *,
.stDownloadButton > button *,
button[data-testid="stBaseButton-secondary"] * {{
    color: var(--text) !important;
}}
.stButton > button:hover,
.stDownloadButton > button:hover,
button[data-testid="stBaseButton-secondary"]:hover,
button[data-testid="stBaseButton-secondary"]:focus {{
    border-color: var(--accent) !important;
    background-color: var(--hover) !important;
    color: var(--text) !important;
}}
.stButton > button[kind="primary"],
.stDownloadButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"] {{
    background-color: var(--accent) !important;
    border-color: var(--accent) !important;
    color: #ffffff !important;
    font-weight: 600 !important;
}}
.stButton > button[kind="primary"] *,
.stDownloadButton > button[kind="primary"] *,
button[data-testid="stBaseButton-primary"] * {{
    color: #ffffff !important;
}}
.stButton > button[kind="primary"]:hover,
.stDownloadButton > button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover {{
    background-color: var(--accent-hover) !important;
    border-color: var(--accent-hover) !important;
}}
.stButton > button:disabled,
.stDownloadButton > button:disabled {{
    opacity: 0.45 !important;
}}

/* Selectbox, inputs, popovers, and tooltips */
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-baseweb="select"] > div,
[data-baseweb="input"] > div,
[data-baseweb="base-input"] {{
    background-color: var(--panel-2) !important;
    border: 1px solid var(--line) !important;
    color: var(--text) !important;
}}
[data-baseweb="select"] span,
[data-baseweb="select"] div,
[data-baseweb="select"] svg,
input, textarea {{
    color: var(--text) !important;
    fill: var(--text) !important;
}}
[data-baseweb="popover"],
[data-baseweb="popover"] > div,
ul[role="listbox"] {{
    background-color: var(--panel) !important;
    border: 1px solid var(--line) !important;
    color: var(--text) !important;
}}
ul[role="listbox"] li,
ul[role="listbox"] li * {{
    background-color: transparent !important;
    color: var(--text) !important;
}}
ul[role="listbox"] li:hover {{
    background-color: var(--hover) !important;
}}
[data-baseweb="tooltip"],
[data-baseweb="tooltip"] > div,
[role="tooltip"],
[role="tooltip"] * {{
    background-color: var(--panel) !important;
    color: var(--text) !important;
    border-color: var(--line) !important;
}}
[data-baseweb="tooltip"] > div {{
    border: 1px solid var(--line) !important;
    box-shadow: var(--shadow) !important;
}}

[data-testid="stWidgetLabel"] p {{
    font-size: 12px;
    color: var(--muted) !important;
}}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] * {{
    font-size: 12px;
    color: var(--muted) !important;
}}
[data-testid="stRadio"] label span,
[data-testid="stCheckbox"] label span {{
    color: var(--text) !important;
}}

button[data-baseweb="tab"] {{
    font-size: 13px;
    color: var(--muted) !important;
}}
button[data-baseweb="tab"][aria-selected="true"] {{
    color: var(--accent) !important;
    font-weight: 600;
}}

[data-testid="stExpander"] {{
    background-color: var(--panel) !important;
    border: 1px solid var(--line) !important;
    border-radius: 10px !important;
}}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary * {{
    color: var(--text) !important;
}}

[data-testid="stAlert"] {{
    background-color: var(--panel-2) !important;
    border: 1px solid var(--line) !important;
    color: var(--text) !important;
}}
[data-testid="stAlert"] * {{
    color: var(--text) !important;
}}

/* Tables */
[data-testid="stTable"] table {{
    background-color: var(--panel) !important;
    color: var(--text) !important;
    border-collapse: collapse;
    width: 100%;
}}
[data-testid="stTable"] th,
[data-testid="stTable"] td {{
    background-color: var(--panel) !important;
    color: var(--text) !important;
    border-color: var(--line) !important;
}}
[data-testid="stTable"] thead th {{
    background-color: var(--panel-2) !important;
}}

/* Key-value metadata */
.kv {{
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 5px 12px;
    font-size: 12.5px;
    margin-top: 8px;
}}
.kv span:nth-child(odd) {{
    color: var(--muted);
}}
.kv span:nth-child(even) {{
    text-align: right;
    font-family: ui-monospace, Menlo, Consolas, monospace;
    color: var(--text);
}}
.fname {{
    font-size: 13px;
    font-weight: 600;
    margin-top: 8px;
    word-break: break-all;
    color: var(--text);
}}

/* Empty states */
.empty {{
    min-height: 180px;
    border: 1px dashed var(--line);
    border-radius: 10px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    color: var(--muted);
    gap: 8px;
    background-color: var(--empty);
    font-size: 13px;
    text-align: center;
    padding: 20px;
}}
.empty.short {{
    min-height: 140px;
}}
.empty .big {{
    font-size: 32px;
    opacity: 0.75;
}}

/* Metrics & Verdicts */
[data-testid="stMetric"] {{
    background-color: var(--panel-2) !important;
    border: 1px solid var(--line) !important;
    border-radius: 10px !important;
    padding: 10px 14px !important;
}}
[data-testid="stMetricLabel"] p {{
    color: var(--muted) !important;
    font-size: 11px !important;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}}
[data-testid="stMetricValue"],
[data-testid="stMetricValue"] * {{
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 21px !important;
    color: var(--text) !important;
}}
[data-testid="stMetricDelta"] {{
    font-size: 12px !important;
}}

.verdict {{
    border-radius: 10px;
    padding: 12px 16px;
    font-size: 14px;
    margin: 4px 0 12px 0;
    border: 1px solid var(--line);
    background-color: var(--panel-2);
    color: var(--text);
}}
.verdict.good {{
    border-color: {p['verdict_good_bd']};
    background-color: {p['verdict_good_bg']};
}}
.verdict.bad {{
    border-color: {p['verdict_bad_bd']};
    background-color: {p['verdict_bad_bg']};
}}

/* Performance Comparison modern card layout */
.cmp-card {{
    background-color: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 18px 20px;
    height: 100%;
    box-sizing: border-box;
}}
.cmp-card-sm {{
    background-color: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 14px 16px;
    height: 100%;
    box-sizing: border-box;
}}
.cmp-label {{
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--muted);
}}
.cmp-value {{
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 32px;
    font-weight: 700;
    color: var(--text);
    margin: 8px 0 4px 0;
    line-height: 1.15;
}}
.cmp-value-sm {{
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 23px;
    font-weight: 700;
    color: var(--text);
    margin: 6px 0 3px 0;
    line-height: 1.15;
}}
.cmp-desc {{
    font-size: 12px;
    color: var(--muted);
}}
.ctitle {{
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
    padding-top: 2px;
}}
.csub {{
    font-size: 11px;
    color: var(--muted);
    padding-bottom: 10px;
}}
.hint {{
    color: var(--muted);
    font-size: 12px;
}}

/* Simulation elements */
.state-badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    border: 1px solid var(--line);
}}
.state-Pending {{
    background-color: {p['badge_pend_bg']};
    color: var(--muted);
}}
.state-Processing {{
    background-color: {p['badge_proc_bg']};
    color: var(--accent);
    border-color: var(--accent);
}}
.state-Buffered {{
    background-color: {p['badge_buf_bg']};
    color: var(--warn);
    border-color: var(--warn);
}}
.state-Completed {{
    background-color: {p['badge_ok_bg']};
    color: var(--ok);
    border-color: var(--ok);
}}
.sim-frame-meta {{
    font-size: 11px;
    font-family: ui-monospace, Menlo, Consolas, monospace;
    color: var(--text);
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 4px;
}}
.sim-worker-box {{
    background-color: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 8px 10px;
    margin-bottom: 6px;
    color: var(--text);
}}
.sim-worker-box.active {{
    border-color: var(--accent);
    background-color: var(--hover);
}}
</style>
"""


CSS = get_css("dark")
