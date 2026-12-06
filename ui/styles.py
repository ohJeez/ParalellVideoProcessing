"""Dark, Premiere-Pro-style theme for the Streamlit app."""

CSS = """
<style>
:root{--bg:#161618;--panel:#1f1f22;--panel-2:#26262a;--line:#34343a;--text:#e4e4e8;--muted:#9a9aa3;
      --accent:#2d8cff;--accent-2:#4dd0e1;--ok:#3ddc97;--warn:#ffb454;}
html,body,[data-testid="stAppViewContainer"],.stApp{background:var(--bg);color:var(--text);}
[data-testid="stHeader"]{background:transparent;height:0;}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDeployButton"],.stAppDeployButton{visibility:hidden;display:none;}
.block-container{padding:.5rem .9rem .4rem .9rem;max-width:100%;}
[data-testid="stVerticalBlock"]{gap:.45rem;}
hr{margin:.35rem 0!important;}
/* ---- single-page workspace: the top row takes whatever height the timeline strip leaves ---- */
:root{--toprow:max(520px,calc(100vh - 92px));}  /* workspace = one full screen; Performance opens below it */
div[data-testid="stLayoutWrapper"]:has(> .st-key-media),div[data-testid="stLayoutWrapper"]:has(> .st-key-monitor),div[data-testid="stLayoutWrapper"]:has(> .st-key-fx){height:var(--toprow)!important;}
div.stVerticalBlock.st-key-media,div.stVerticalBlock.st-key-monitor,div.stVerticalBlock.st-key-fx{overflow-y:auto;overflow-x:hidden;box-sizing:border-box;}
.st-key-monitor [data-testid="stImage"]{display:flex;justify-content:center;}
.st-key-monitor [data-testid="stImage"] img{width:auto!important;max-width:100%;max-height:calc(var(--toprow) - 170px);object-fit:contain;border-radius:4px;}
.st-key-monitor video{max-height:calc(var(--toprow) - 190px);width:100%;background:#000;border-radius:4px;}
div.stVerticalBlock.st-key-media,div.stVerticalBlock.st-key-monitor,div.stVerticalBlock.st-key-fx{scrollbar-width:thin;scrollbar-color:#3a3a42 transparent;}
/* timeline tab */
.st-key-tl_img [data-testid="stImage"] img{width:100%!important;max-height:none!important;}
.st-key-tl_preview [data-testid="stImage"] img{max-height:max(150px,calc(var(--toprow) - 470px))!important;}
/* performance window: a full-screen-sized panel that exists only after Apply */
div[data-testid="stLayoutWrapper"]:has(> .st-key-perf){min-height:calc(100vh - 28px);}
div.stVerticalBlock.st-key-perf{min-height:calc(100vh - 28px);box-sizing:border-box;}
.ctitle{font-size:13px;font-weight:600;color:#e4e4e8;padding-top:2px}
.csub{font-size:11px;color:var(--muted);padding-bottom:12px}
.verdict{border-radius:8px;padding:10px 14px;font-size:14px;margin:2px 0 14px 0;border:1px solid var(--line);background:var(--panel-2)}
.verdict.good{border-color:rgba(61,220,151,.45);background:rgba(61,220,151,.08)}
.verdict.bad{border-color:rgba(255,180,84,.5);background:rgba(255,180,84,.08)}
.verdict b{color:#fff}
[data-testid="stSlider"]{padding-bottom:0;}
[data-testid="stWidgetLabel"] p{font-size:12px;color:var(--muted);}
[data-testid="stCaptionContainer"]{font-size:11px;}
h1,h2,h3{letter-spacing:.2px}

/* top bar */
.topbar{display:flex;align-items:center;justify-content:space-between;background:#101012;border:1px solid var(--line);
        border-radius:8px;padding:6px 14px;margin-bottom:12px;}
.topbar .brand{font-weight:700;font-size:15px;display:flex;align-items:center;gap:10px}
.topbar .logo{width:26px;height:26px;border-radius:6px;background:linear-gradient(135deg,#2d8cff,#8a6cff);
        display:flex;align-items:center;justify-content:center;font-size:13px;color:#fff}
.topbar .crumbs{color:var(--muted);font-size:12px}
.topbar .pill{background:var(--panel-2);border:1px solid var(--line);border-radius:999px;padding:2px 10px;margin-left:6px}

/* panels */
[data-testid="stVerticalBlockBorderWrapper"]{background:var(--panel);border:1px solid var(--line)!important;border-radius:8px;}
.ptitle{display:flex;justify-content:space-between;align-items:center;margin:-4px 0 8px 0;padding-bottom:6px;
        border-bottom:1px solid var(--line);font-size:11px;letter-spacing:1.2px;text-transform:uppercase;color:var(--muted);font-weight:600}
.ptitle b{color:var(--text);font-weight:600}
.ptitle .tc{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--accent-2);letter-spacing:0;font-size:13px}

/* drag & drop zone */
[data-testid="stFileUploaderDropzone"]{background:var(--panel-2);border:2px dashed #4a4a54;border-radius:10px;
        padding:14px 10px;transition:all .15s;}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--accent);background:#1d2a3d;}
[data-testid="stFileUploaderDropzone"] button{background:var(--accent);color:#fff;border:0;border-radius:6px}

/* media info */
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;font-size:12px;margin-top:10px}
.kv span:nth-child(odd){color:var(--muted)} .kv span:nth-child(even){text-align:right;font-family:ui-monospace,Menlo,Consolas,monospace}
.fname{font-size:13px;font-weight:600;margin-top:10px;word-break:break-all}

/* monitor */
.empty{height:calc(var(--toprow) - 130px);min-height:240px;border:1px dashed var(--line);border-radius:8px;display:flex;flex-direction:column;align-items:center;
       justify-content:center;color:var(--muted);gap:6px;background:#121214;font-size:13px}
.empty.short{height:110px;min-height:0}
.empty .big{font-size:34px;opacity:.6}
button[data-baseweb="tab"]{font-size:12px;letter-spacing:.4px}

/* buttons */
.stButton>button,.stDownloadButton>button{border-radius:6px;border:1px solid var(--line);background:var(--panel-2);color:var(--text)}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--accent);color:#fff}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.stButton>button[kind="primary"]:hover,.stDownloadButton>button[kind="primary"]:hover{background:#1f78e6}
.stButton>button:disabled,.stDownloadButton>button:disabled{opacity:.4}

/* metrics */
[data-testid="stMetric"]{background:var(--panel-2);border:1px solid var(--line);border-radius:8px;padding:6px 12px}
[data-testid="stMetricLabel"]{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.8px}
[data-testid="stMetricValue"]{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:20px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600}
.badge.ok{background:rgba(61,220,151,.14);color:var(--ok);border:1px solid rgba(61,220,151,.4)}
.badge.warn{background:rgba(255,180,84,.12);color:var(--warn);border:1px solid rgba(255,180,84,.4)}
.hint{color:var(--muted);font-size:12px}
</style>
"""

PLACEHOLDER = """<div class="empty {cls}"><div class="big">{icon}</div><div>{text}</div></div>"""