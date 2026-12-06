"""Parallel Video Studio - Premiere-style Video Processing + Simulation + Performance Comparison + Final Output.

Top navigation:
  Video Processing | Simulation | Performance Comparison | Final Output | Dark/Light Toggle
Run:  .venv\\Scripts\\python.exe -m streamlit run app.py
"""
from __future__ import annotations

import sys

# --- Windows: silence harmless "ConnectionResetError [WinError 10054]" noise from asyncio ---
if sys.platform == "win32":
    from asyncio import proactor_events

    _orig_call_connection_lost = proactor_events._ProactorBasePipeTransport._call_connection_lost
    if not getattr(_orig_call_connection_lost, "_patched", False):
        def _safe_call_connection_lost(self, exc):
            try:
                return _orig_call_connection_lost(self, exc)
            except (ConnectionResetError, ConnectionAbortedError):
                pass

        _safe_call_connection_lost._patched = True
        proactor_events._ProactorBasePipeTransport._call_connection_lost = _safe_call_connection_lost

import inspect
import os
import tempfile
from pathlib import Path

import cv2
import streamlit as st

from core.filters import CANNY, GAUSSIAN, GRAYSCALE, OPERATIONS, FilterSpec, apply_filter
from core.frame_merger import EncodingError, FrameOrderError
from core.parallel_processor import ProcessingError, process_parallel
from core.sequential_processor import process_sequential
from core.video_io import SUPPORTED_EXTENSIONS, VideoError, probe_video, read_frame_at
from ui.comparison_view import render_comparison_page
from ui.outputs_view import render_final_output_page
from ui.simulation_view import render_simulation_page
from ui.styles import PLACEHOLDER, get_css

OUTPUT_DIR = Path(__file__).parent / "outputs"
PAGES = ["Video Processing", "Simulation", "Performance Comparison", "Final Output"]
MODES = ["Compare", "Parallel", "Sequential"]
LABEL_TO_OP = {v["label"]: k for k, v in OPERATIONS.items()}
FX_ORDER = [OPERATIONS[GAUSSIAN]["label"], OPERATIONS[GRAYSCALE]["label"], OPERATIONS[CANNY]["label"]]

st.set_page_config(
    page_title="Parallel Video Studio",
    page_icon="🎞️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

ss = st.session_state
cpu_default = os.cpu_count() or 2

ss.setdefault("page", "Video Processing")
ss.setdefault("theme", "dark")
ss.setdefault("workdir", tempfile.mkdtemp(prefix="pvs_"))
ss.setdefault("video", None)
ss.setdefault("results", None)
ss.setdefault("loaded_id", None)
ss.setdefault("tab_epoch", 0)
ss.setdefault("tab_default", "Source")
ss.setdefault(
    "cfg",
    {
        "fx_name": FX_ORDER[0],
        "fx_kernel": 15,
        "fx_sigma": 0.0,
        "fx_low": 100,
        "fx_high": 200,
        "fx_mode": "Compare",
        "fx_workers": min(4, max(cpu_default, 2)),
        "fx_batch": "Auto",
    },
)

st.markdown(get_css(ss.theme), unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers ----------
def _stretch(fn) -> dict:
    return {"width": "stretch"} if "width" in inspect.signature(fn).parameters else {"use_container_width": True}


def show_image(img, **kw) -> None:
    try:
        st.image(img, width="stretch", **kw)
    except Exception:
        st.image(img, use_container_width=True, **kw)


def panel_title(title: str, right: str = "", tc: bool = False) -> None:
    cls = "tc" if tc else ""
    st.markdown(f'<div class="ptitle"><b>{title}</b><span class="{cls}">{right}</span></div>', unsafe_allow_html=True)


def placeholder(icon: str, text: str, short: bool = False) -> None:
    st.markdown(PLACEHOLDER.format(icon=icon, text=text, cls="short" if short else ""), unsafe_allow_html=True)


def go_to_page(page_name: str) -> None:
    if page_name in PAGES:
        ss.sim_playing = False
        ss.page = page_name


def toggle_theme() -> None:
    ss.theme = "light" if ss.theme == "dark" else "dark"


def current_spec() -> FilterSpec:
    cfg = ss.cfg
    name = LABEL_TO_OP[cfg.get("fx_name", FX_ORDER[0])]
    params = {}
    if name == GAUSSIAN:
        params = {"kernel_size": cfg.get("fx_kernel", 15), "sigma": cfg.get("fx_sigma", 0.0)}
    elif name == CANNY:
        params = {"low": cfg.get("fx_low", 100), "high": cfg.get("fx_high", 200)}
    return FilterSpec(name, params)


def current_batch_size() -> int | None:
    raw = ss.cfg.get("fx_batch", "Auto")
    return None if raw == "Auto" else int(raw)


def current_workers() -> int:
    return int(ss.cfg.get("fx_workers", min(4, max(cpu_default, 2))))


def _sync_cfg(key: str) -> None:
    if key in ss:
        ss.cfg[key] = ss[key]


def _seed_cfg_widgets() -> None:
    for k, v in ss.cfg.items():
        if k not in ss:
            ss[k] = v


def load_video(up) -> None:
    vid = getattr(up, "file_id", None) or f"{up.name}-{up.size}"
    folder = os.path.join(ss.workdir, "".join(c for c in str(vid) if c.isalnum())[:32] or "video")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, os.path.basename(up.name))
    with open(path, "wb") as f:
        f.write(up.getbuffer())
    try:
        info = probe_video(path)
    except VideoError as exc:
        st.error(str(exc))
        ss.video = None
        return
    ss.video = {"id": vid, "path": path, "info": info, "preview_idx": 0}
    ss.results = None
    ss.loaded_id = vid
    ss.tab_epoch += 1
    ss.tab_default = "Source"
    ss.sim_plan_key = None


def clear_video() -> None:
    ss.video = None
    ss.results = None
    ss.loaded_id = None
    ss.sim_plan_key = None
    ss.sim_playing = False


# ------------------------------------------------------------------ TOP BAR + NAV ----
def render_header_and_nav() -> None:
    video = ss.video
    st.markdown(
        f"""<div class="topbar"><div class="brand"><div class="logo">▶</div>Parallel Video Studio</div>
        <div class="crumbs">{'<span class="pill">' + video['info'].filename + '</span>' if video else ''}
        <span class="pill">Parallel Computing · Group Two</span></div></div>""",
        unsafe_allow_html=True,
    )

    with st.container(key="topnav_wrap"):
        cols = st.columns([1.3, 1.1, 1.6, 1.1, 1.15], gap="small")
        for col, page_name in zip(cols[:-1], PAGES):
            is_active = ss.page == page_name
            col.button(
                page_name,
                type="primary" if is_active else "secondary",
                key=f"nav_{page_name}",
                on_click=go_to_page,
                args=(page_name,),
                **_stretch(st.button),
            )
        toggle_label = "☀️ Light Mode" if ss.theme == "dark" else "🌙 Dark Mode"
        cols[-1].button(
            toggle_label,
            type="secondary",
            key="theme_toggle",
            on_click=toggle_theme,
            help="Switch between Dark and Light modes.",
            **_stretch(st.button),
        )


# ------------------------------------------------------------------ VIDEO PROCESSING -
def render_video_processing_page() -> None:
    _seed_cfg_widgets()
    left, mid, right = st.columns([0.9, 2.8, 1.1], gap="small")

    # ------------------------------------------------------------------ MEDIA panel --
    with left:
        with st.container(border=True, key="media"):
            panel_title("Media", "Project")
            up = st.file_uploader(
                "Drop a video here",
                type=[e.strip(".") for e in SUPPORTED_EXTENSIONS],
                label_visibility="collapsed",
                key="uploader",
            )
            if up is not None:
                vid_id = getattr(up, "file_id", None) or f"{up.name}-{up.size}"
                if ss.loaded_id != vid_id:
                    with st.spinner("Reading video metadata…"):
                        load_video(up)
                    st.rerun()

            video = ss.video
            if video:
                i = video["info"]
                st.markdown(f'<div class="fname">🎞️ {i.filename}</div>', unsafe_allow_html=True)
                st.markdown(
                    f"""<div class="kv"><span>Resolution</span><span>{i.width} × {i.height}</span>
                    <span>Frame rate</span><span>{i.fps:.2f} fps</span>
                    <span>Duration</span><span>{i.duration:.2f} s</span>
                    <span>Frames</span><span>{i.frame_count:,}</span>
                    <span>File size</span><span>{i.size_bytes / 1e6:.1f} MB</span></div>""",
                    unsafe_allow_html=True,
                )
                st.write("")
                st.button("✕ Remove Video", on_click=clear_video, key="remove_video", **_stretch(st.button))
            else:
                st.markdown('<div class="hint" style="margin-top:8px">MP4 · AVI · MOV · MKV · WEBM</div>', unsafe_allow_html=True)

    # ------------------------------------------------------------------ MONITOR panel
    with mid:
        with st.container(border=True, key="monitor"):
            video = ss.video
            if video:
                info = video["info"]
                n = info.frame_count
                panel_title("Video Preview", f"{info.width}×{info.height} · {info.fps:.2f} fps", tc=True)
                names = ["Source", "Effect preview", "Output"]
                tab_args = dict(default=ss.tab_default, key=f"mtabs_{ss.tab_epoch}")
                try:
                    t_src, t_fx, t_out = st.tabs(names, **tab_args)
                except TypeError:
                    t_src, t_fx, t_out = st.tabs(names)

                with t_src:
                    st.video(video["path"])
                    st.caption(f"{info.filename} · {info.frame_count:,} frames · {info.duration:.2f} s")

                with t_fx:
                    p_key = f"fx_preview_idx_{video['id']}"
                    if p_key not in ss:
                        ss[p_key] = int(video.get("preview_idx", 0))
                    idx = 0
                    if n > 1:
                        idx = st.slider("Preview frame", 0, n - 1, key=p_key)
                        video["preview_idx"] = idx
                    frame = read_frame_at(video["path"], idx)
                    if frame is not None:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        spec = current_spec()
                        c1, c2 = st.columns(2)
                        with c1:
                            show_image(rgb, caption=f"Original (Frame {idx + 1} / {n})")
                        with c2:
                            show_image(
                                cv2.cvtColor(apply_filter(frame, spec), cv2.COLOR_BGR2RGB),
                                caption=f"{OPERATIONS[spec.name]['label']} (live preview)",
                            )

                with t_out:
                    res = ss.results
                    if res and res.get("runs"):
                        modes = [m for m in ("parallel", "sequential") if m in res["runs"]]
                        pick = (
                            st.radio("Version", modes, horizontal=True, format_func=str.title, label_visibility="collapsed")
                            if len(modes) > 1
                            else modes[0]
                        )
                        r = res["runs"][pick]
                        st.video(r.output_path)
                        st.caption(f"{OPERATIONS[r.operation]['label']} · {r.frames} frames · {r.width}×{r.height} · {r.codec.upper()}")
                    else:
                        placeholder("✨", "Choose an effect and press <b>Apply</b> to render the result here.")
            else:
                panel_title("Video Preview", "No video loaded")
                placeholder("🎬", "Drop a video into the Media panel to start")

    # ------------------------------------------------------------------ EFFECTS panel
    with right:
        with st.container(border=True, key="fx"):
            panel_title("Effects", "Effect Controls")
            st.radio("Effect", FX_ORDER, key="fx_name", label_visibility="collapsed", on_change=_sync_cfg, args=("fx_name",))
            op = LABEL_TO_OP[ss.cfg.get("fx_name", FX_ORDER[0])]
            p1, p2 = st.columns(2)
            if op == GAUSSIAN:
                p1.slider("Kernel (px)", 3, 51, step=2, key="fx_kernel", on_change=_sync_cfg, args=("fx_kernel",))
                p2.slider("Sigma (0 = auto)", 0.0, 15.0, step=0.5, key="fx_sigma", on_change=_sync_cfg, args=("fx_sigma",))
            elif op == CANNY:
                p1.slider("Lower threshold", 0, 255, key="fx_low", on_change=_sync_cfg, args=("fx_low",))
                p2.slider("Upper threshold", 0, 255, key="fx_high", on_change=_sync_cfg, args=("fx_high",))
            else:
                st.markdown('<div class="hint">No adjustable parameters.</div>', unsafe_allow_html=True)

            st.divider()
            st.radio(
                "Processing",
                MODES,
                key="fx_mode",
                horizontal=True,
                on_change=_sync_cfg,
                args=("fx_mode",),
                help="Compare = run sequential and parallel and measure both. Parallel = multiprocessing only.",
            )
            cpu = os.cpu_count() or 2
            w1, w2 = st.columns(2)
            w1.slider(
                "Workers",
                1,
                max(cpu, 2),
                key="fx_workers",
                on_change=_sync_cfg,
                args=("fx_workers",),
                help=f"Worker processes. This machine reports {cpu} logical CPU(s).",
            )
            w2.selectbox("Batch (frames)", ["Auto", 2, 4, 8, 16, 32], key="fx_batch", on_change=_sync_cfg, args=("fx_batch",))

            video = ss.video
            a_col, s_col = st.columns(2)
            apply_clicked = a_col.button("Apply", type="primary", disabled=video is None, key="apply", **_stretch(st.button))
            res = ss.results
            with s_col:
                if res and res.get("runs"):
                    best = res["runs"].get("parallel") or res["runs"]["sequential"]
                    with open(best.output_path, "rb") as fh:
                        st.download_button(
                            "💾 Save",
                            data=fh,
                            file_name=os.path.basename(best.output_path),
                            mime="video/mp4",
                            type="primary",
                            key="save",
                            **_stretch(st.download_button),
                        )
                else:
                    st.button("💾 Save", disabled=True, key="save_disabled", **_stretch(st.button))
            progress_slot = st.empty()
            st.markdown(
                '<div class="hint">Save downloads the processed MP4; a copy is also kept in <code>outputs/</code>.</div>',
                unsafe_allow_html=True,
            )
            if res and res.get("runs") and "sequential" in res["runs"] and "parallel" in res["runs"]:
                st.divider()
                st.button(
                    "View Performance Comparison →",
                    type="primary",
                    on_click=go_to_page,
                    args=("Performance Comparison",),
                    key="fx_to_perf",
                    **_stretch(st.button),
                )

    # ------------------------------------------------------------------ APPLY --------
    if apply_clicked and ss.video:
        video = ss.video
        info = video["info"]
        spec = current_spec()
        mode = ss.cfg.get("fx_mode", MODES[0])
        steps = ["sequential", "parallel"] if mode == MODES[0] else (["parallel"] if mode == MODES[1] else ["sequential"])
        batch = current_batch_size()
        workers = current_workers()
        OUTPUT_DIR.mkdir(exist_ok=True)
        stem = Path(info.filename).stem
        bar = progress_slot.progress(0.0, text="Starting…")
        last = {"pct": -1}
        runs = {}
        try:
            for si, step in enumerate(steps):
                def cb(done, total, stage, si=si, step=step):
                    pct = int(100 * done / max(total, 1))
                    if pct != last["pct"] or stage == "encoding":
                        last["pct"] = pct
                        bar.progress(
                            min((si + done / max(total, 1)) / len(steps), 0.999),
                            text=f"{step.title()} · {stage} · {done}/{total}",
                        )

                out = str(OUTPUT_DIR / f"{stem}_{spec.name}_{step}.mp4")
                if step == "sequential":
                    runs[step] = process_sequential(video["path"], spec, out, 0, info.frame_count, cb)
                else:
                    runs[step] = process_parallel(video["path"], spec, out, workers, batch, 0, info.frame_count, cb)
            ss.results = {
                "runs": runs,
                "spec": spec,
                "range": (0, info.frame_count - 1),
                "video_id": video["id"],
                "video_name": info.filename,
            }
            ss.tab_epoch += 1
            ss.tab_default = "Output"
            ss.sim_plan_key = None
            bar.progress(1.0, text="Done")
            st.rerun()
        except (VideoError, ProcessingError, FrameOrderError, EncodingError) as exc:
            progress_slot.error(f"Processing failed: {exc}")
        except Exception as exc:
            progress_slot.error(f"Unexpected error: {type(exc).__name__}: {exc}")


# ------------------------------------------------------------------ MAIN ROUTER ------
render_header_and_nav()

if ss.page == "Video Processing":
    render_video_processing_page()
elif ss.page == "Simulation":
    par_res = ss.results["runs"].get("parallel") if (ss.results and ss.results.get("runs")) else None
    render_simulation_page(
        video=ss.video,
        spec=current_spec(),
        workers=current_workers(),
        par_result=par_res,
        go_to_page=go_to_page,
        batch_size=current_batch_size(),
    )
elif ss.page == "Performance Comparison":
    render_comparison_page(ss.results, ss.theme, go_to_page)
elif ss.page == "Final Output":
    render_final_output_page(ss.results, go_to_page)
