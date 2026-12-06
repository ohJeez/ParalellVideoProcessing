"""Clean, card-based Performance Comparison page using actual measured results."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.filters import OPERATIONS
from core.metrics import Comparison, compare
from core.results import ProcessingResult
from ui import charts
from ui.styles import PLACEHOLDER


def _card(label: str, value: str, desc: str, small: bool = False) -> str:
    card_cls = "cmp-card-sm" if small else "cmp-card"
    val_cls = "cmp-value-sm" if small else "cmp-value"
    return (
        f'<div class="{card_cls}">'
        f'<div class="cmp-label">{label}</div>'
        f'<div class="{val_cls}">{value}</div>'
        f'<div class="cmp-desc">{desc}</div>'
        f'</div>'
    )


def _build_explanation(seq: ProcessingResult, par: ProcessingResult, cmp: Comparison) -> tuple[str, str]:
    """Return (css_class, plain_english_summary) from actual measured results."""
    seq_t = seq.process_time
    par_t = par.process_time
    if cmp.speedup is not None and cmp.speedup > 1.0:
        text = (
            f"<b>Parallel processing completed the task in {par_t:.2f} seconds, compared with "
            f"{seq_t:.2f} seconds for sequential processing.</b> "
            f"It was <b>{cmp.speedup:.2f} times faster</b> and reduced execution time by "
            f"<b>{cmp.improvement:.1f}%</b> using {par.workers} worker processes."
        )
        return "good", text
    if cmp.speedup is not None and cmp.speedup > 0 and cmp.speedup < 1.0:
        slower_factor = par_t / seq_t if seq_t > 0 else 0.0
        extra_pct = abs(cmp.improvement or 0.0)
        text = (
            f"<b>Sequential processing was faster here:</b> parallel processing took "
            f"<b>{par_t:.2f} seconds</b> compared with <b>{seq_t:.2f} seconds</b> for sequential processing "
            f"({slower_factor:.2f}× slower, {extra_pct:.1f}% longer). For short clips or lightweight filters, "
            f"the overhead of moving frames across {par.workers} worker processes exceeds the compute saving."
        )
        return "bad", text
    return (
        "",
        f"Sequential processing ({seq_t:.2f} s) and parallel processing ({par_t:.2f} s) "
        f"completed in virtually the same time.",
    )


def render_comparison_page(results: dict | None, theme: str, go_to_page) -> None:
    st.markdown("### Performance Comparison")

    if not results or not results.get("runs"):
        with st.container(border=True):
            st.markdown(
                PLACEHOLDER.format(
                    icon="📊",
                    text=(
                        "No comparison results yet.<br>"
                        "Go to <b>Video Processing</b>, choose <b>Compare</b>, and press <b>Apply</b> "
                        "to measure Sequential and Parallel execution."
                    ),
                    cls="short",
                ),
                unsafe_allow_html=True,
            )
            st.button("Go to Video Processing", type="primary", on_click=go_to_page, args=("Video Processing",))
        return

    runs = results["runs"]
    spec = results["spec"]
    video_name = results.get("video_name", "Uploaded video")
    seq = runs.get("sequential")
    par = runs.get("parallel")

    if not (seq and par):
        only = seq or par
        mode_name = only.mode.title()
        st.info(
            f"Only **{mode_name}** processing was run for `{video_name}` ({only.process_time:.2f} s). "
            "Select **Compare** in **Video Processing** and click **Apply** to compare Sequential vs Parallel."
        )
        st.button("Go to Video Processing", type="primary", on_click=go_to_page, args=("Video Processing",))
        return

    cmp = compare(seq, par)
    if not (cmp.same_frames and cmp.same_operation):
        st.error("Sequential and Parallel runs used different frame counts or operations. Re-run **Compare**.")
        return

    op_label = OPERATIONS.get(spec.name, {}).get("label", spec.name)
    st.caption(f"Video: `{video_name}` · Operation: **{op_label}** · Frames: **{seq.frames:,}**")

    # 1. Three prominent main comparison cards
    c1, c2, c3 = st.columns(3, gap="medium")
    c1.markdown(
        _card("Sequential Processing", f"{seq.process_time:.2f} s", "Single-process filter execution"),
        unsafe_allow_html=True,
    )
    c2.markdown(
        _card("Parallel Processing", f"{par.process_time:.2f} s", f"{par.workers} worker processes"),
        unsafe_allow_html=True,
    )
    speedup_str = f"{cmp.speedup:.2f}×" if cmp.speedup is not None else "—"
    speedup_desc = (
        f"{cmp.speedup:.2f}× faster than sequential"
        if (cmp.speedup is not None and cmp.speedup >= 1.0)
        else ("Slower than sequential" if cmp.speedup is not None else "Not available")
    )
    c3.markdown(_card("Speedup", speedup_str, speedup_desc), unsafe_allow_html=True)

    st.write("")

    # 2. Three smaller performance summary cards
    diff = seq.process_time - par.process_time
    if diff >= 0:
        saved_val = f"{diff:.2f} s"
        saved_desc = "Execution time saved by parallel run"
    else:
        saved_val = f"−{abs(diff):.2f} s"
        saved_desc = "Extra time spent in parallel overhead"

    imp_val = f"{cmp.improvement:+.1f}%" if cmp.improvement is not None else "—"
    eff_val = f"{cmp.efficiency:.1f}%" if cmp.efficiency is not None else "—"

    s1, s2, s3 = st.columns(3, gap="medium")
    s1.markdown(_card("Time Saved", saved_val, saved_desc, small=True), unsafe_allow_html=True)
    s2.markdown(
        _card("Performance Improvement", imp_val, "Percentage of processing time reduced", small=True),
        unsafe_allow_html=True,
    )
    s3.markdown(
        _card("Parallel Efficiency", eff_val, f"Utilization across {par.workers} worker(s)", small=True),
        unsafe_allow_html=True,
    )

    st.write("")

    # 3. One clean horizontal bar chart
    with st.container(border=True):
        st.markdown("**Execution Time Comparison**")
        st.altair_chart(charts.horizontal_time_comparison(seq, par, theme=theme), width="stretch")

    # 4. Short auto-generated result explanation
    verdict_cls, explanation = _build_explanation(seq, par, cmp)
    st.markdown(f'<div class="verdict {verdict_cls}">{explanation}</div>', unsafe_allow_html=True)

    # 5. Collapsible Technical Details
    with st.expander("Technical Details", expanded=False):
        order_status = (
            "Verified (identical output checksum)"
            if cmp.order_verified
            else ("Mismatch" if cmp.order_verified is False else "Not checked")
        )
        meta_col, time_col = st.columns(2, gap="medium")
        with meta_col:
            st.markdown("**Run Configuration**")
            st.table(
                pd.DataFrame(
                    [
                        ("Selected operation", op_label),
                        ("Frames processed", f"{seq.frames:,}"),
                        ("Resolution", f"{seq.width} × {seq.height}"),
                        ("Worker processes", f"{par.workers}"),
                        ("Batch size", f"{par.batch_size} frame(s)"),
                        ("Frame order check", order_status),
                    ],
                    columns=["Setting", "Value"],
                )
            )
        with time_col:
            st.markdown("**Detailed Timings (seconds)**")
            st.table(
                pd.DataFrame(
                    [
                        ("Processing time", f"{seq.process_time:.3f} s", f"{par.process_time:.3f} s"),
                        ("Worker start-up", "0.000 s", f"{par.startup_time:.3f} s"),
                        ("Video decoding", f"{seq.decode_time:.3f} s", f"{par.decode_time:.3f} s"),
                        ("Rendering / merging", f"{seq.render_time:.3f} s", f"{par.render_time:.3f} s"),
                        ("H.264 encoding", f"{seq.encode_time:.3f} s", f"{par.encode_time:.3f} s"),
                        ("Total end-to-end", f"{seq.total_time:.3f} s", f"{par.total_time:.3f} s"),
                    ],
                    columns=["Phase", "Sequential", "Parallel"],
                )
            )
