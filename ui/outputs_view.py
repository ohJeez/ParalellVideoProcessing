"""Final Output page: single final processed video preview, download, and performance summary."""
from __future__ import annotations

import os

import streamlit as st

from core.filters import OPERATIONS
from core.metrics import compare
from ui.styles import PLACEHOLDER


def render_final_output_page(results: dict | None, go_to_page) -> None:
    st.markdown("### Final Output")

    runs = results.get("runs", {}) if results else {}
    seq = runs.get("sequential")
    par = runs.get("parallel")
    final_res = par or seq

    if not final_res or not os.path.isfile(final_res.output_path):
        with st.container(border=True):
            st.markdown(
                PLACEHOLDER.format(
                    icon="🎬",
                    text=(
                        "No processed video is available yet.<br>"
                        "Go to <b>Video Processing</b>, upload a video, and click <b>Run Processing</b>."
                    ),
                    cls="short",
                ),
                unsafe_allow_html=True,
            )
            st.button("Go to Video Processing", type="primary", on_click=go_to_page, args=("Video Processing",))
        return

    cmp = compare(seq, par) if (seq and par) else None
    op_label = OPERATIONS.get(final_res.operation, {}).get("label", final_res.operation)

    if cmp:
        if cmp.order_verified is True:
            st.success(
                f"Validation passed: Sequential and Parallel outputs are frame-identical in exact original order "
                f"(checksum `{seq.order_digest}`)."
            )
        elif cmp.order_verified is False:
            st.error("Frame-order checksum mismatch detected between Sequential and Parallel outputs.")

    col_video, col_info = st.columns([1.6, 1.0], gap="medium")

    with col_video:
        with st.container(border=True):
            st.markdown("#### Processed Video Preview")
            st.video(final_res.output_path)
            if final_res.codec != "h264":
                st.warning(
                    "Browser playback may be limited because this file uses MPEG-4 fallback instead of H.264. "
                    "You can still download the MP4 below."
                )

    with col_info:
        with st.container(border=True):
            st.markdown("#### Output Details")
            filename = os.path.basename(final_res.output_path)
            size_mb = os.path.getsize(final_res.output_path) / 1e6
            st.markdown(
                f"""<div class="kv">
                <span>Operation</span><span>{op_label}</span>
                <span>Frames processed</span><span>{final_res.frames:,}</span>
                <span>Resolution</span><span>{final_res.width} × {final_res.height}</span>
                <span>Frame rate</span><span>{final_res.fps:.2f} fps</span>
                <span>Codec</span><span>{final_res.codec.upper()}</span>
                <span>File size</span><span>{size_mb:.2f} MB</span>
                </div>""",
                unsafe_allow_html=True,
            )
            st.write("")
            with open(final_res.output_path, "rb") as fh:
                st.download_button(
                    "💾 Download Video",
                    data=fh,
                    file_name=filename,
                    mime="video/mp4",
                    type="primary",
                    key="final_download_btn",
                    width="stretch",
                )

        if seq and par and cmp:
            with st.container(border=True):
                st.markdown("#### Performance Summary")
                speedup_txt = f"{cmp.speedup:.2f}×" if cmp.speedup is not None else "—"
                imp_txt = f"{cmp.improvement:+.1f}%" if cmp.improvement is not None else "—"
                st.markdown(
                    f"""<div class="kv">
                    <span>Sequential time</span><span>{seq.process_time:.3f} s</span>
                    <span>Parallel time ({par.workers} workers)</span><span>{par.process_time:.3f} s</span>
                    <span>Speedup</span><span>{speedup_txt}</span>
                    <span>Time improvement</span><span>{imp_txt}</span>
                    </div>""",
                    unsafe_allow_html=True,
                )
                st.write("")
                st.button(
                    "View Full Performance Comparison →",
                    on_click=go_to_page,
                    args=("Performance Comparison",),
                    key="final_to_perf",
                    width="stretch",
                )
