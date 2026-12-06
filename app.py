"""Parallel Video Studio - Premiere-style front end for the Parallel Computing project (Group Two).

Workspace (exactly one screen):
    Media (drag & drop) | Program Monitor [Source | Timeline | Effect preview | Output] | Effects + Apply + Save
Performance window: a full-screen-sized panel that appears BELOW the workspace only after Apply has finished.
Run:  streamlit run app.py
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
                pass  # browser closed the socket (tab closed, video seek, refresh)

        _safe_call_connection_lost._patched = True
        proactor_events._ProactorBasePipeTransport._call_connection_lost = _safe_call_connection_lost

import inspect
import os
import tempfile
from pathlib import Path

import cv2
import pandas as pd
import streamlit as st

from core.filters import CANNY, GAUSSIAN, GRAYSCALE, OPERATIONS, FilterSpec, apply_filter
from core.frame_merger import EncodingError, FrameOrderError
from core.metrics import compare
from core.parallel_processor import ProcessingError, process_parallel
from core.sequential_processor import process_sequential
from core.video_io import SUPPORTED_EXTENSIONS, VideoError, extract_thumbnails, probe_video, read_frame_at
from ui import charts
from ui.styles import CSS, PLACEHOLDER
from ui.timeline import HEIGHT as TL_H, build_base, draw_timeline, thumb_count, TRACK_H

OUTPUT_DIR = Path(__file__).parent / "outputs"
MODES = ["Compare", "Parallel", "Sequential"]
LABEL_TO_OP = {v["label"]: k for k, v in OPERATIONS.items()}
FX_ORDER = [OPERATIONS[GAUSSIAN]["label"], OPERATIONS[GRAYSCALE]["label"], OPERATIONS[CANNY]["label"]]

st.set_page_config(page_title="Parallel Video Studio", page_icon="🎞️", layout="wide", initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)
ss = st.session_state


# ------------------------------------------------------------------ small helpers ----
def _stretch(fn) -> dict:
    return {"width": "stretch"} if "width" in inspect.signature(fn).parameters else {"use_container_width": True}


def show_image(img, **kw) -> None:
    try:
        st.image(img, width="stretch", **kw)
    except Exception:
        st.image(img, use_container_width=True, **kw)


def show_chart(chart) -> None:
    try:
        st.altair_chart(chart, width="stretch")
    except TypeError:  # older Streamlit
        st.altair_chart(chart, use_container_width=True)


def _goto(selector: str) -> None:
    ss.pending_scroll = selector


def run_pending_scroll() -> None:
    """Smooth-scroll the page to a panel (used to bring the Performance window into view)."""
    selector = ss.pop("pending_scroll", None)
    if not selector:
        return
    js = ("<script>(function(){const d=window.parent.document;let n=0;"
          "const go=()=>{const el=d.querySelector('" + selector + "');"
          "if(el){el.scrollIntoView({behavior:'smooth',block:'start'});}else if(12>n++){setTimeout(go,150);}};"
          "setTimeout(go,250);})();</script>")
    try:
        st.html(js, unsafe_allow_javascript=True)
    except TypeError:
        import streamlit.components.v1 as components
        components.html(js, height=0)


def timecode(frame: int, fps: float) -> str:
    fps_i = max(1, round(fps))
    s, f = divmod(int(frame), fps_i)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{f:02d}"


def panel_title(title: str, right: str = "", tc: bool = False) -> None:
    cls = "tc" if tc else ""
    st.markdown(f'<div class="ptitle"><b>{title}</b><span class="{cls}">{right}</span></div>', unsafe_allow_html=True)


def placeholder(icon: str, text: str, short: bool = False) -> None:
    st.markdown(PLACEHOLDER.format(icon=icon, text=text, cls="short" if short else ""), unsafe_allow_html=True)


def keys(video: dict) -> tuple[str, str]:
    return f"playhead_{video['id']}", f"range_{video['id']}"


def current_spec() -> FilterSpec:
    name = LABEL_TO_OP[ss.get("fx_name", FX_ORDER[0])]
    params = {}
    if name == GAUSSIAN:
        params = {"kernel_size": ss.get("fx_kernel", 15), "sigma": ss.get("fx_sigma", 0.0)}
    elif name == CANNY:
        params = {"low": ss.get("fx_low", 100), "high": ss.get("fx_high", 200)}
    return FilterSpec(name, params)


# ------------------------------------------------------------------ state ------------
ss.setdefault("workdir", tempfile.mkdtemp(prefix="pvs_"))
ss.setdefault("video", None)
ss.setdefault("results", None)
ss.setdefault("loaded_id", None)
ss.setdefault("tab_epoch", 0)
ss.setdefault("tab_default", "Source")


def load_video(up) -> None:
    vid = getattr(up, "file_id", None) or f"{up.name}-{up.size}"
    folder = os.path.join(ss.workdir, "".join(c for c in str(vid) if c.isalnum())[:32] or "video")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, os.path.basename(up.name))
    with open(path, "wb") as f:
        f.write(up.getbuffer())
    try:
        info = probe_video(path)
        thumbs = extract_thumbnails(path, thumb_count(info.width, info.height), TRACK_H * 2)
    except VideoError as exc:
        st.error(str(exc))
        ss.video = None
        return
    ss.video = {"id": vid, "path": path, "info": info, "base": build_base(thumbs, info.duration, info.filename)}
    ss.results = None
    ss.loaded_id = vid
    ss.tab_epoch += 1
    ss.tab_default = "Source"


# ------------------------------------------------------------------ callbacks --------
def _step(kp: str, n: int, delta: int) -> None:
    ss[kp] = max(0, min(n - 1, ss.get(kp, 0) + delta))


def _mark(kp: str, kr: str, n: int, which: str) -> None:
    lo, hi = ss.get(kr, (0, n - 1))
    p = ss.get(kp, 0)
    ss[kr] = (min(p, hi), hi) if which == "in" else (lo, max(p, lo))


def _reset_range(kr: str, n: int) -> None:
    ss[kr] = (0, n - 1)


def _metric_row(items: list[tuple]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, extra) in zip(cols, items):
        col.metric(label, value, **extra)


def _grid(items: list) -> None:
    """Charts in rows of three. An item is a chart, or (chart, heading_html) when Streamlit draws the heading."""
    items = [c for c in items if c is not None]
    for i in range(0, len(items), 3):
        cols = st.columns(3)
        for col, item in zip(cols, items[i:i + 3]):
            chart, heading = item if isinstance(item, tuple) else (item, None)
            with col:
                with st.container(border=True):
                    if heading:
                        st.markdown(heading, unsafe_allow_html=True)
                    show_chart(chart)


def render_performance_window(res: dict) -> None:
    runs, spec = res["runs"], res["spec"]
    seq, par = runs.get("sequential"), runs.get("parallel")
    ref = par or seq
    lo, hi = res["range"]
    h1, h2 = st.columns([8, 1], vertical_alignment="center")
    with h1:
        panel_title("Performance analysis", f"{OPERATIONS[spec.name]['label']} · frames {lo}–{hi} · "
                                            f"{ref.frames} frames · {ref.width}×{ref.height}")
    h2.button("↑ Editor", on_click=_goto, args=(".topbar",), key="to_top", **_stretch(st.button))

    cmp = compare(seq, par) if (seq and par) else None
    if cmp:
        if cmp.speedup and cmp.speedup >= 1:
            st.markdown(f'<div class="verdict good"><b>Parallel was {cmp.speedup:.2f}× faster</b> than sequential on '
                        f'{par.workers} worker processes — {cmp.improvement:.0f}% less processing time at '
                        f'{cmp.efficiency:.0f}% parallel efficiency.</div>', unsafe_allow_html=True)
        else:
            sp = f"{cmp.speedup:.2f}×" if cmp.speedup else "n/a"
            st.markdown(f'<div class="verdict bad"><b>Parallel was slower here</b> (speedup {sp}). On short or small clips, '
                        f'process start-up and moving frames between processes cost more than the filter itself. '
                        f'Try a longer or higher-resolution clip, a heavier filter (large Gaussian kernel) or more cores.</div>',
                        unsafe_allow_html=True)
        order = "✔ Verified" if cmp.order_verified else ("✖ Mismatch" if cmp.order_verified is False else "—")
        _metric_row([
            ("Sequential", f"{seq.process_time:.2f} s", {"help": "Filter computation only, one process."}),
            ("Parallel", f"{par.process_time:.2f} s",
             {"delta": f"{(par.process_time / seq.process_time - 1) * 100:+.0f}% vs sequential" if seq.process_time else None,
              "delta_color": "inverse", "help": f"{par.workers} worker processes, batch {par.batch_size}"}),
            ("Speedup", f"{cmp.speedup:.2f}×" if cmp.speedup else "—",
             {"delta": f"ideal {par.workers}×", "delta_color": "off"}),
            ("Efficiency", f"{cmp.efficiency:.0f} %" if cmp.efficiency is not None else "—",
             {"delta": "ideal 100 %", "delta_color": "off"}),
            ("End-to-end speedup", f"{cmp.end_to_end_speedup:.2f}×" if cmp.end_to_end_speedup else "—",
             {"help": "Total time incl. decode, worker start-up, rendering and H.264 encode."}),
            ("Frame order", order, {"help": "Order-sensitive checksum of every output frame, sequential vs parallel."}),
        ])
        _grid([charts.phase_breakdown(runs), charts.processing_vs_ideal(seq, par), charts.speedup_vs_ideal(cmp),
               charts.throughput(runs), (charts.efficiency_donut(cmp), charts.efficiency_heading(cmp)), charts.worker_load(par)])
    else:
        r = ref
        _metric_row([
            ("Mode", r.mode.title(), {}),
            ("Processing", f"{r.process_time:.2f} s", {}),
            ("Throughput", f"{r.frames / r.process_time:,.0f} fps" if r.process_time else "—", {}),
            ("End-to-end", f"{r.total_time:.2f} s", {}),
            ("Workers", f"{r.workers}", {}),
        ])
        st.caption("Run **Compare** to see speedup, efficiency and the sequential-vs-parallel charts.")
        _grid([charts.phase_breakdown(runs), charts.throughput(runs), charts.worker_load(par) if par else None])

    rows = {"Frames": ("frames", "{:,}"), "Workers": ("workers", "{}"), "Batch size": ("batch_size", "{}"),
            "Start-up (s)": ("startup_time", "{:.3f}"), "Decode (s)": ("decode_time", "{:.3f}"),
            "Processing (s)": ("process_time", "{:.3f}"), "Render / merge (s)": ("render_time", "{:.3f}"),
            "Encode H.264 (s)": ("encode_time", "{:.3f}"), "Total (s)": ("total_time", "{:.3f}")}
    df = pd.DataFrame({label: {m.title(): fmt.format(getattr(r, attr)) for m, r in runs.items()}
                       for label, (attr, fmt) in rows.items()}).T
    t1, t2 = st.columns([1, 1])
    with t1:
        st.markdown('<div class="hint" style="padding-bottom:8px">Detailed measurements</div>', unsafe_allow_html=True)
        st.dataframe(df, **_stretch(st.dataframe))
    with t2:
        if par and par.worker_stats:
            st.markdown('<div class="hint" style="padding-bottom:8px">Per-worker statistics (parallel run)</div>', unsafe_allow_html=True)
            ws = pd.DataFrame(par.worker_stats)
            ws["share %"] = (100 * ws["frames"] / max(ws["frames"].sum(), 1)).round(1)
            ws["busy_time"] = ws["busy_time"].round(3)
            st.dataframe(ws, hide_index=True, **_stretch(st.dataframe))
    for r in runs.values():
        for w in r.warnings:
            st.warning(w)


# ------------------------------------------------------------------ top bar ----------
video = ss.video
st.markdown(
    f"""<div class="topbar"><div class="brand"><div class="logo">▶</div>Parallel Video Studio</div>
    <div class="crumbs">{'<span class="pill">' + video['info'].filename + '</span>' if video else ''}
    <span class="pill">Parallel Computing · Group Two</span></div></div>""",
    unsafe_allow_html=True,
)

left, mid, right = st.columns([0.9, 2.8, 1.1], gap="small")

# ------------------------------------------------------------------ MEDIA panel ------
with left:
    with st.container(border=True, key="media"):
        panel_title("Media", "Project")
        up = st.file_uploader("Drop a video here", type=[e.strip(".") for e in SUPPORTED_EXTENSIONS],
                              label_visibility="collapsed", key="uploader")
        if up is not None:
            vid_id = getattr(up, "file_id", None) or f"{up.name}-{up.size}"
            if ss.loaded_id != vid_id:
                with st.spinner("Reading video and building timeline…"):
                    load_video(up)
                st.rerun()
        elif ss.video is not None:
            ss.video, ss.results, ss.loaded_id = None, None, None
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
        else:
            st.markdown('<div class="hint" style="margin-top:8px">MP4 · AVI · MOV · MKV · WEBM</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ MONITOR panel ----
with mid:
    with st.container(border=True, key="monitor"):
        if video:
            info = video["info"]
            n = info.frame_count
            kp, kr = keys(video)
            ph = min(ss.get(kp, 0), n - 1)
            lo, hi = ss.get(kr, (0, n - 1))
            panel_title("Program Monitor", timecode(ph, info.fps), tc=True)
            names = ["Source", "Timeline", "Effect preview", "Output"]
            tab_args = dict(default=ss.tab_default, key=f"mtabs_{ss.tab_epoch}")  # new key => tab group re-created
            try:
                t_src, t_tl, t_fx, t_out = st.tabs(names, **tab_args)
            except TypeError:  # older Streamlit without default=/key=
                t_src, t_tl, t_fx, t_out = st.tabs(names)
            frame = read_frame_at(video["path"], ph)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame is not None else None

            with t_src:
                if rgb is not None:
                    show_image(rgb, caption=f"Frame {ph + 1} / {n}")

            with t_tl:  # Premiere-style timeline: preview of the playhead frame + filmstrip + transport
                with st.container(key="tl_preview"):
                    if rgb is not None:
                        show_image(rgb, caption=f"Frame {ph + 1} / {n} · {timecode(ph, info.fps)}")
                with st.container(key="tl_img"):
                    show_image(draw_timeline(video["base"], n, ph, lo, hi))
                st.markdown(f'<div class="hint" style="padding-bottom:12px">In <b>{timecode(lo, info.fps)}</b> &nbsp;·&nbsp; Out <b>{timecode(hi, info.fps)}</b> '
                            f'&nbsp;·&nbsp; {hi - lo + 1} frames will be processed</div>', unsafe_allow_html=True)
                c = st.columns(5)
                c[0].button("◀ −1f", on_click=_step, args=(kp, n, -1), key="b_prev", **_stretch(st.button))
                c[1].button("+1f ▶", on_click=_step, args=(kp, n, 1), key="b_next", **_stretch(st.button))
                c[2].button("Mark In", on_click=_mark, args=(kp, kr, n, "in"), key="b_in", **_stretch(st.button))
                c[3].button("Mark Out", on_click=_mark, args=(kp, kr, n, "out"), key="b_out", **_stretch(st.button))
                c[4].button("Reset", on_click=_reset_range, args=(kr, n), key="b_reset", **_stretch(st.button))
                s1, s2 = st.columns(2)
                s1.slider("Playhead (frame)", 0, n - 1, 0, key=kp)
                s2.slider("In / Out — only this range is processed", 0, n - 1, (0, n - 1), key=kr)

            with t_fx:
                if rgb is not None:
                    spec = current_spec()
                    c1, c2 = st.columns(2)
                    with c1:
                        show_image(rgb, caption="Original")
                    with c2:
                        show_image(cv2.cvtColor(apply_filter(frame, spec), cv2.COLOR_BGR2RGB),
                                   caption=f"{OPERATIONS[spec.name]['label']} (live preview)")

            with t_out:
                res = ss.results
                if res:
                    modes = [m for m in ("parallel", "sequential") if m in res["runs"]]
                    pick = st.radio("Version", modes, horizontal=True, format_func=str.title,
                                    label_visibility="collapsed") if len(modes) > 1 else modes[0]
                    r = res["runs"][pick]
                    st.video(r.output_path)
                    st.caption(f"{OPERATIONS[r.operation]['label']} · {r.frames} frames · {r.width}×{r.height} · {r.codec.upper()}")
                else:
                    placeholder("✨", "Choose an effect and press <b>Apply</b> to render the result here.")
        else:
            panel_title("Program Monitor", "00:00:00:00", tc=True)
            placeholder("🎬", "Drop a video into the Media panel to start editing")

# ------------------------------------------------------------------ EFFECTS panel ----
with right:
    with st.container(border=True, key="fx"):
        panel_title("Effects", "Effect Controls")
        st.radio("Effect", FX_ORDER, key="fx_name", label_visibility="collapsed")
        op = LABEL_TO_OP[ss.get("fx_name", FX_ORDER[0])]
        p1, p2 = st.columns(2)
        if op == GAUSSIAN:
            p1.slider("Kernel (px)", 3, 51, 15, step=2, key="fx_kernel")
            p2.slider("Sigma (0 = auto)", 0.0, 15.0, 0.0, step=0.5, key="fx_sigma")
        elif op == CANNY:
            p1.slider("Lower threshold", 0, 255, 100, key="fx_low")
            p2.slider("Upper threshold", 0, 255, 200, key="fx_high")
        else:
            st.markdown('<div class="hint">No adjustable parameters.</div>', unsafe_allow_html=True)

        st.divider()
        st.radio("Processing", MODES, key="fx_mode", horizontal=True,
                 help="Compare = run sequential and parallel and measure both. Parallel = multiprocessing only.")
        cpu = os.cpu_count() or 2
        w1, w2 = st.columns(2)
        w1.slider("Workers", 1, max(cpu, 2), min(4, max(cpu, 2)), key="fx_workers",
                  help=f"Worker processes. This machine reports {cpu} logical CPU(s).")
        w2.selectbox("Batch (frames)", ["Auto", 2, 4, 8, 16, 32], key="fx_batch")

        a_col, s_col = st.columns(2)
        apply_clicked = a_col.button("Apply", type="primary", disabled=video is None, key="apply", **_stretch(st.button))
        res = ss.results
        with s_col:
            if res:
                best = res["runs"].get("parallel") or res["runs"]["sequential"]
                with open(best.output_path, "rb") as fh:
                    st.download_button("💾 Save", data=fh, file_name=os.path.basename(best.output_path),
                                       mime="video/mp4", type="primary", key="save", **_stretch(st.download_button))
            else:
                st.button("💾 Save", disabled=True, key="save_disabled", **_stretch(st.button))
        progress_slot = st.empty()
        st.markdown('<div class="hint">Save downloads the processed MP4; a copy is also kept in <code>outputs/</code>.</div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------------ PERFORMANCE window (only after Apply) ----
if ss.results:
    with st.container(border=True, key="perf"):
        render_performance_window(ss.results)

# ------------------------------------------------------------------ APPLY ------------
if apply_clicked and video:
    info = video["info"]
    kp, kr = keys(video)
    lo, hi = ss.get(kr, (0, info.frame_count - 1))
    spec = current_spec()
    mode = ss.get("fx_mode", MODES[0])
    steps = ["sequential", "parallel"] if mode == MODES[0] else (["parallel"] if mode == MODES[1] else ["sequential"])
    batch = None if ss.get("fx_batch", "Auto") == "Auto" else int(ss.fx_batch)
    workers = int(ss.get("fx_workers", 4))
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
                    bar.progress(min((si + done / max(total, 1)) / len(steps), 0.999),
                                 text=f"{step.title()} · {stage} · {done}/{total}")
            out = str(OUTPUT_DIR / f"{stem}_{spec.name}_{step}.mp4")
            if step == "sequential":
                runs[step] = process_sequential(video["path"], spec, out, lo, hi + 1, cb)
            else:
                runs[step] = process_parallel(video["path"], spec, out, workers, batch, lo, hi + 1, cb)
        ss.results = {"runs": runs, "spec": spec, "range": (lo, hi)}
        ss.tab_epoch += 1
        ss.tab_default = "Output"
        ss.pending_scroll = ".st-key-perf"   # bring the Performance window into view
        bar.progress(1.0, text="Done")
        st.rerun()
    except (VideoError, ProcessingError, FrameOrderError, EncodingError) as exc:
        progress_slot.error(f"Processing failed: {exc}")
    except Exception as exc:  # keep the UI alive on unexpected errors
        progress_slot.error(f"Unexpected error: {type(exc).__name__}: {exc}")

run_pending_scroll()