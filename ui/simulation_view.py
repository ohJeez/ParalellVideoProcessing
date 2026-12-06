"""Simulation page UI: side-by-side sequential vs parallel execution on real video frames."""
from __future__ import annotations

import time

import streamlit as st

from core.filters import OPERATIONS, FilterSpec
from core.results import ProcessingResult
from core.simulation import ParallelStep, SequentialStep, SimulationPlan, build_simulation_plan
from core.video_io import VideoError
from ui.styles import PLACEHOLDER


def _render_frame_grid(
    plan: SimulationPlan,
    frame_states: dict[int, str],
    cols_per_row: int = 4,
) -> None:
    frames = plan.frames
    for start in range(0, len(frames), cols_per_row):
        cols = st.columns(cols_per_row)
        for col, sim_f in zip(cols, frames[start:start + cols_per_row]):
            state = frame_states.get(sim_f.index, "Pending")
            img = sim_f.filtered_rgb if state == "Completed" else sim_f.original_rgb
            with col:
                with st.container(border=True):
                    st.markdown(
                        f'<div class="sim-frame-meta"><span>Frame #{sim_f.index}</span>'
                        f'<span class="state-badge state-{state}">{state}</span></div>',
                        unsafe_allow_html=True,
                    )
                    st.image(img, width="stretch")


def _render_sequential_panel(plan: SimulationPlan, step: SequentialStep) -> None:
    total = len(plan.frames)
    done = len(step.ordered_output)
    st.markdown("#### Sequential Processing")
    st.caption("1 worker processes one frame after another in strict order.")
    st.progress(done / max(total, 1), text=f"Completed: {done} / {total} frames")
    st.info(step.description)

    active_txt = f"Frame #{step.active_frame}" if step.active_frame is not None else "Idle"
    st.markdown(
        f'<div class="sim-worker-box {"active" if step.active_frame is not None else ""}">'
        f'<b>Main Worker (W1)</b> &nbsp;·&nbsp; Current Task: <code>{active_txt}</code>'
        f'</div>',
        unsafe_allow_html=True,
    )

    frame_pills = []
    for sim_f in plan.frames:
        fstate = step.frame_states.get(sim_f.index, "Pending")
        owner = "Queue" if fstate == "Pending" else "W1"
        frame_pills.append(
            f'<span class="state-badge state-{fstate}" style="margin:2px 4px 2px 0;">'
            f'Frame {sim_f.index} · {owner} · {fstate}</span>'
        )
    st.markdown("**Frame Queue & Status**")
    st.markdown("".join(frame_pills), unsafe_allow_html=True)

    _render_frame_grid(plan, step.frame_states, cols_per_row=4)
    ordered_str = ", ".join(f"#{i}" for i in step.ordered_output) if step.ordered_output else "None yet"
    st.caption(f"Output sequence so far: {ordered_str}")


def _render_parallel_panel(plan: SimulationPlan, step: ParallelStep) -> None:
    total = len(plan.frames)
    done = len(step.ordered_output)
    st.markdown("#### Parallel Processing")
    st.caption(
        f"{plan.workers} worker processes handle frame batches concurrently (batch size = {plan.sim_batch_size} frame(s))."
    )
    st.progress(done / max(total, 1), text=f"Restored output: {done} / {total} frames")
    st.info(step.description)

    st.markdown("**Worker Processes**")
    w_cols = st.columns(min(4, max(1, len(step.worker_slots))))
    for idx, slot in enumerate(step.worker_slots):
        col = w_cols[idx % len(w_cols)]
        is_active = slot["status"] == "Processing"
        if slot["batch_id"] is not None:
            fr_list = slot["frame_indices"]
            fr_desc = f"Batch {slot['batch_id']} (Frames {fr_list[0]}–{fr_list[-1]})"
        else:
            fr_desc = f"{slot['status']} · {slot['completed_batches']} batch(es) done"
        with col:
            st.markdown(
                f'<div class="sim-worker-box {"active" if is_active else ""}">'
                f'<b>{slot["worker"]}</b><br><span class="hint">{fr_desc}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

    batch_pills = []
    for b in plan.batches:
        bstate = step.batch_states.get(b.batch_id, "Pending")
        wname = step.batch_workers.get(b.batch_id) or "Queue"
        fr_label = f"{b.frame_indices[0]}" if len(b.frame_indices) == 1 else f"{b.frame_indices[0]}–{b.frame_indices[-1]}"
        batch_pills.append(
            f'<span class="state-badge state-{bstate}" style="margin:2px 4px 2px 0;">'
            f'Batch {b.batch_id} [Frames {fr_label}] · {wname} · {bstate}</span>'
        )
    st.markdown("**Batch Queue & Worker Assignments**")
    st.markdown("".join(batch_pills), unsafe_allow_html=True)

    _render_frame_grid(plan, step.frame_states, cols_per_row=4)

    buf_txt = (
        ", ".join(f"Batch {bid}" for bid in step.buffer_batches)
        if step.buffer_batches
        else "Empty (no out-of-order batches waiting)"
    )
    out_txt = ", ".join(f"#{i}" for i in step.ordered_output) if step.ordered_output else "None yet"
    with st.container(border=True):
        st.markdown("**Order Restoration (FrameMerger)**")
        st.markdown(
            f"- **Next expected frame index:** `{step.next_expected_index}`\n"
            f"- **Buffered batches (finished early, waiting for earlier frames):** {buf_txt}\n"
            f"- **Final output order restored:** {out_txt}"
        )


def render_simulation_page(
    video: dict | None,
    spec: FilterSpec,
    workers: int,
    par_result: ProcessingResult | None,
    go_to_page,
    batch_size: int | None = None,
    frame_range: tuple[int, int] | None = None,
) -> None:
    st.markdown("### Sequential vs Parallel Execution Simulation")
    if not video:
        with st.container(border=True):
            st.markdown(
                PLACEHOLDER.format(
                    icon="🧩",
                    text="Upload a video in <b>Video Processing</b> first so the simulation can use real frames from your video.",
                    cls="short",
                ),
                unsafe_allow_html=True,
            )
            st.button("Go to Video Processing", type="primary", on_click=go_to_page, args=("Video Processing",))
        return

    info = video["info"]
    lo, hi = frame_range if frame_range is not None else (0, info.frame_count - 1)
    total_frames = max(1, hi - lo + 1)

    st.info(
        "**Educational Simulation (Not a Benchmark):** This visualization extracts **real frames from your uploaded video** "
        "and shows logical execution steps using the same batching and worker rules as the parallel processor. "
        "Go to **Performance Comparison** for actual measured execution times."
    )

    ss = st.session_state
    ss.setdefault("sim_sample_count", min(12, total_frames))
    ss.setdefault("sim_step", 0)
    ss.setdefault("sim_playing", False)

    with st.container(border=True):
        c1, c2 = st.columns([1.2, 2.2], vertical_alignment="center")
        options = [n for n in (8, 12, 16) if n <= total_frames] or [total_frames]
        if ss.sim_sample_count not in options:
            ss.sim_sample_count = options[min(1, len(options) - 1)]
        sample_count = c1.selectbox(
            "Sample frames to visualize",
            options,
            index=options.index(ss.sim_sample_count),
            key="sim_count_widget",
        )
        ss.sim_sample_count = sample_count

        with c2:
            batch_txt = "Auto" if batch_size is None else str(batch_size)
            st.markdown(
                f"**Video:** `{info.filename}` (frames {lo}–{hi}) &nbsp;·&nbsp; "
                f"**Operation:** {OPERATIONS[spec.name]['label']} &nbsp;·&nbsp; "
                f"**Workers:** {workers} &nbsp;·&nbsp; **Batch:** {batch_txt}"
            )
            st.caption(
                "How it works: Sequential processing filters 1 frame at a time on 1 worker. "
                "Parallel processing divides frames into batches across multiple workers; completed batches can arrive "
                "out of order, so FrameMerger buffers early batches and writes frames in original index order."
            )

    recorded_events = (
        par_result.batch_events
        if (par_result is not None and par_result.workers == workers and par_result.batch_events)
        else None
    )

    plan_key = (
        video["id"],
        spec.name,
        tuple(sorted(spec.resolved().items())),
        workers,
        batch_size,
        lo,
        hi,
        sample_count,
        len(recorded_events) if recorded_events else 0,
    )
    if ss.get("sim_plan_key") != plan_key:
        try:
            with st.spinner("Extracting real video frames for simulation…"):
                plan = build_simulation_plan(
                    video["path"],
                    spec,
                    workers=workers,
                    batch_size=batch_size,
                    start_frame=lo,
                    end_frame=hi + 1,
                    max_frames=sample_count,
                    recorded_events=recorded_events,
                )
        except VideoError as exc:
            st.error(str(exc))
            return
        ss.sim_plan = plan
        ss.sim_plan_key = plan_key
        ss.sim_step = 0
        ss.sim_playing = False
    else:
        plan = ss.sim_plan

    max_step = max(len(plan.sequential_steps), len(plan.parallel_steps)) - 1
    ss.sim_step = max(0, min(ss.sim_step, max_step))

    if plan.replayed_real_events:
        st.success("Replaying actual worker assignments and batch completion order recorded from your latest parallel run.")

    # Controls bar
    ctrl1, ctrl2, ctrl3, ctrl4, ctrl5 = st.columns([1.3, 1.0, 1.0, 1.0, 2.7], vertical_alignment="center")
    run_label = "▶ Resume" if (0 < ss.sim_step < max_step and not ss.sim_playing) else "▶ Run Simulation"
    if ctrl1.button(run_label, type="primary", disabled=ss.sim_playing, width="stretch", key="sim_run"):
        if ss.sim_step >= max_step:
            ss.sim_step = 0
        ss.sim_playing = True
        st.rerun()

    if ctrl2.button("⏸ Pause", disabled=not ss.sim_playing, width="stretch", key="sim_pause"):
        ss.sim_playing = False
        st.rerun()

    if ctrl3.button("⏭ Step +1", disabled=ss.sim_playing or ss.sim_step >= max_step, width="stretch", key="sim_step_btn"):
        ss.sim_step = min(max_step, ss.sim_step + 1)
        st.rerun()

    if ctrl4.button("⏮ Reset", width="stretch", key="sim_reset"):
        ss.sim_playing = False
        ss.sim_step = 0
        st.rerun()

    with ctrl5:
        chosen = st.slider(
            f"Simulation Step ({ss.sim_step} / {max_step})",
            0,
            max(1, max_step),
            ss.sim_step,
            disabled=ss.sim_playing or max_step == 0,
            key="sim_step_slider",
        )
        if not ss.sim_playing and chosen != ss.sim_step:
            ss.sim_step = chosen

    seq_step = plan.sequential_steps[min(ss.sim_step, len(plan.sequential_steps) - 1)]
    par_step = plan.parallel_steps[min(ss.sim_step, len(plan.parallel_steps) - 1)]

    left_col, right_col = st.columns(2, gap="medium")
    with left_col:
        with st.container(border=True):
            _render_sequential_panel(plan, seq_step)
    with right_col:
        with st.container(border=True):
            _render_parallel_panel(plan, par_step)

    if ss.sim_playing:
        if ss.sim_step < max_step:
            time.sleep(0.55)
            ss.sim_step += 1
            st.rerun()
        else:
            ss.sim_playing = False
            st.rerun()
