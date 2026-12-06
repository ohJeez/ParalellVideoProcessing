"""Educational step-by-step simulation of sequential and parallel video processing.

Uses real frames extracted from the uploaded video, real filter previews from
`core.filters.apply_filter`, and the exact batching logic from `core.parallel_processor`.
When actual `batch_events` from a parallel processing run are available, it can replay
the recorded worker assignments and completion order directly.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .filters import FilterSpec, apply_filter
from .parallel_processor import build_batches, compute_batch_size
from .video_io import VideoError, iter_frames, probe_video


@dataclass
class SimFrame:
    """One real video frame and its filtered preview for simulation display."""

    index: int
    original_rgb: np.ndarray
    filtered_rgb: np.ndarray


@dataclass
class SimBatch:
    """One contiguous batch of frames matching `process_parallel` chunking."""

    batch_id: int
    first_index: int
    frame_indices: list[int]


@dataclass
class SequentialStep:
    """Snapshot of one logical step in sequential execution."""

    step_index: int
    description: str
    active_frame: int | None
    frame_states: dict[int, str]        # frame_idx -> Pending | Processing | Completed
    ordered_output: list[int]


@dataclass
class ParallelStep:
    """Snapshot of one logical step in parallel execution + FrameMerger ordering."""

    step_index: int
    description: str
    worker_slots: list[dict]            # {worker, status, batch_id, frame_indices, completed_batches}
    batch_states: dict[int, str]        # batch_id -> Pending | Processing | Buffered | Completed
    batch_workers: dict[int, str | None]
    frame_states: dict[int, str]        # frame_idx -> Pending | Processing | Buffered | Completed
    buffer_batches: list[int]           # batch_ids waiting in FrameMerger reorder buffer
    next_expected_index: int
    ordered_output: list[int]


@dataclass
class SimulationPlan:
    """Complete precomputed simulation built from real frames and real batch logic."""

    video_path: str
    spec: FilterSpec
    start_frame: int
    end_frame: int                      # exclusive
    total_range_frames: int
    workers: int
    full_range_batch_size: int
    sim_batch_size: int
    frames: list[SimFrame]
    batches: list[SimBatch]
    sequential_steps: list[SequentialStep]
    parallel_steps: list[ParallelStep]
    replayed_real_events: bool = False
    frame_map: dict[int, SimFrame] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.frame_map:
            self.frame_map = {f.index: f for f in self.frames}


def _to_rgb_thumb(bgr: np.ndarray, max_width: int = 160) -> np.ndarray:
    h, w = bgr.shape[:2]
    if w > max_width:
        scale = max_width / w
        bgr = cv2.resize(bgr, (max_width, max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def extract_simulation_frames(
    video_path: str,
    spec: FilterSpec,
    start_frame: int = 0,
    end_frame: int | None = None,
    max_frames: int = 12,
    thumb_width: int = 160,
) -> tuple[list[SimFrame], int, int, int]:
    """Extract contiguous real frames from [start_frame, end_frame) with real filter previews."""
    info = probe_video(video_path)
    start = max(0, int(start_frame))
    end = min(int(end_frame) if end_frame is not None else info.frame_count, info.frame_count)
    if end <= start:
        raise VideoError("The selected video range contains no frames.")
    total_range = end - start
    sim_end = min(end, start + max(1, int(max_frames)))

    frames: list[SimFrame] = []
    for idx, bgr in iter_frames(video_path, start, sim_end):
        filtered_bgr = apply_filter(bgr, spec)
        frames.append(
            SimFrame(
                index=idx,
                original_rgb=_to_rgb_thumb(bgr, thumb_width),
                filtered_rgb=_to_rgb_thumb(filtered_bgr, thumb_width),
            )
        )
    if not frames:
        raise VideoError("No readable frames found in the video.")
    return frames, start, end, total_range


def _build_sequential_steps(frames: list[SimFrame]) -> list[SequentialStep]:
    indices = [f.index for f in frames]
    states = {idx: "Pending" for idx in indices}
    ordered: list[int] = []
    steps: list[SequentialStep] = [
        SequentialStep(
            step_index=0,
            description=f"Ready: {len(indices)} frames queued for 1 sequential worker (Main Process).",
            active_frame=None,
            frame_states=dict(states),
            ordered_output=[],
        )
    ]
    step_no = 1
    for idx in indices:
        states[idx] = "Processing"
        steps.append(
            SequentialStep(
                step_index=step_no,
                description=f"Sequential worker is filtering Frame {idx}.",
                active_frame=idx,
                frame_states=dict(states),
                ordered_output=list(ordered),
            )
        )
        step_no += 1
        states[idx] = "Completed"
        ordered.append(idx)
        steps.append(
            SequentialStep(
                step_index=step_no,
                description=f"Frame {idx} completed and added directly to output ({len(ordered)}/{len(indices)}).",
                active_frame=None,
                frame_states=dict(states),
                ordered_output=list(ordered),
            )
        )
        step_no += 1
    return steps


def _build_parallel_steps(
    frames: list[SimFrame],
    batches: list[SimBatch],
    workers: int,
    recorded_events: list[dict] | None = None,
) -> tuple[list[ParallelStep], bool]:
    indices = [f.index for f in frames]
    first_expected = indices[0]
    batch_states = {b.batch_id: "Pending" for b in batches}
    batch_workers: dict[int, str | None] = {b.batch_id: None for b in batches}
    frame_states = {idx: "Pending" for idx in indices}
    worker_slots = [
        {"worker": f"W{i + 1}", "status": "Idle", "batch_id": None, "frame_indices": [], "completed_batches": 0}
        for i in range(workers)
    ]
    worker_idx_by_name = {f"W{i + 1}": i for i in range(workers)}
    batch_by_id = {b.batch_id: b for b in batches}

    # Check if recorded_events matches our batches so we can replay actual worker assignments
    replayed = False
    event_by_batch: dict[int, dict] = {}
    completion_rank: dict[int, int] = {}
    if recorded_events:
        matched = [
            ev for ev in recorded_events
            if (bid := ev.get("batch_id")) in batch_by_id
            and ev.get("first_index") == batch_by_id[bid].first_index
            and ev.get("count") == len(batch_by_id[bid].frame_indices)
        ]
        if len(matched) == len(batches) and all(ev.get("worker") in worker_idx_by_name for ev in matched):
            replayed = True
            for rank, ev in enumerate(matched):
                bid = ev["batch_id"]
                event_by_batch[bid] = ev
                completion_rank[bid] = rank

    pending_queue = [b.batch_id for b in batches]
    in_flight: list[tuple[int, int]] = []  # (worker_idx, batch_id)
    reorder_buffer: dict[int, SimBatch] = {}
    next_expected = first_expected
    ordered: list[int] = []

    def snapshot(step_no: int, desc: str) -> ParallelStep:
        return ParallelStep(
            step_index=step_no,
            description=desc,
            worker_slots=[{**s, "frame_indices": list(s["frame_indices"])} for s in worker_slots],
            batch_states=dict(batch_states),
            batch_workers=dict(batch_workers),
            frame_states=dict(frame_states),
            buffer_batches=sorted(b.batch_id for b in reorder_buffer.values()),
            next_expected_index=next_expected,
            ordered_output=list(ordered),
        )

    steps: list[ParallelStep] = [
        snapshot(
            0,
            f"Ready: {len(indices)} frames divided into {len(batches)} batch(es) across {workers} worker(s).",
        )
    ]
    step_no = 1

    while pending_queue or in_flight:
        dispatched_notes: list[str] = []
        if replayed:
            # Assign each idle worker the next batch it actually processed in the real run
            for bid in list(pending_queue):
                target_w = worker_idx_by_name[event_by_batch[bid]["worker"]]
                slot = worker_slots[target_w]
                if slot["status"] == "Idle":
                    pending_queue.remove(bid)
                    b = batch_by_id[bid]
                    slot["status"] = "Processing"
                    slot["batch_id"] = bid
                    slot["frame_indices"] = list(b.frame_indices)
                    batch_states[bid] = "Processing"
                    batch_workers[bid] = slot["worker"]
                    for fidx in b.frame_indices:
                        frame_states[fidx] = "Processing"
                    in_flight.append((target_w, bid))
                    dispatched_notes.append(f"{slot['worker']} <- Batch {bid} ({b.frame_indices[0]}-{b.frame_indices[-1]})")
        else:
            for w_idx, slot in enumerate(worker_slots):
                if slot["status"] == "Idle" and pending_queue:
                    bid = pending_queue.pop(0)
                    b = batch_by_id[bid]
                    slot["status"] = "Processing"
                    slot["batch_id"] = bid
                    slot["frame_indices"] = list(b.frame_indices)
                    batch_states[bid] = "Processing"
                    batch_workers[bid] = slot["worker"]
                    for fidx in b.frame_indices:
                        frame_states[fidx] = "Processing"
                    in_flight.append((w_idx, bid))
                    dispatched_notes.append(f"{slot['worker']} <- Batch {bid} ({b.frame_indices[0]}-{b.frame_indices[-1]})")

        if dispatched_notes:
            steps.append(snapshot(step_no, "Dispatched: " + " · ".join(dispatched_notes)))
            step_no += 1

        if not in_flight:
            break

        if replayed:
            pick_pos = min(range(len(in_flight)), key=lambda idx: completion_rank[in_flight[idx][1]])
        else:
            pick_pos = 1 if len(in_flight) >= 2 else 0

        w_idx, bid = in_flight.pop(pick_pos)
        b = batch_by_id[bid]
        slot = worker_slots[w_idx]
        slot["status"] = "Idle"
        slot["batch_id"] = None
        slot["frame_indices"] = []
        slot["completed_batches"] += 1

        reorder_buffer[b.first_index] = b
        released_frames: list[int] = []
        while next_expected in reorder_buffer:
            ready_batch = reorder_buffer.pop(next_expected)
            batch_states[ready_batch.batch_id] = "Completed"
            for fidx in ready_batch.frame_indices:
                frame_states[fidx] = "Completed"
                ordered.append(fidx)
                released_frames.append(fidx)
            next_expected += len(ready_batch.frame_indices)

        if b.first_index in reorder_buffer:
            batch_states[bid] = "Buffered"
            for fidx in b.frame_indices:
                frame_states[fidx] = "Buffered"
            desc = (
                f"{slot['worker']} finished Batch {bid} (frames {b.frame_indices[0]}-{b.frame_indices[-1]}) "
                f"out of order -> held in FrameMerger buffer (waiting for frame {next_expected})."
            )
        else:
            desc = (
                f"{slot['worker']} finished Batch {bid} -> FrameMerger released "
                f"frames {released_frames[0]}-{released_frames[-1]} in original order."
            )

        steps.append(snapshot(step_no, desc))
        step_no += 1

    for slot in worker_slots:
        slot["status"] = "Done"
    steps.append(
        snapshot(
            step_no,
            f"Completed: all {len(indices)} frames processed across {workers} worker(s) and restored in exact order.",
        )
    )
    return steps, replayed


def build_simulation_plan(
    video_path: str,
    spec: FilterSpec,
    workers: int = 4,
    batch_size: int | None = None,
    start_frame: int = 0,
    end_frame: int | None = None,
    max_frames: int = 12,
    thumb_width: int = 160,
    recorded_events: list[dict] | None = None,
) -> SimulationPlan:
    """Build a complete sequential + parallel simulation from real video frames."""
    workers = max(1, int(workers))
    frames, start, end, total_range = extract_simulation_frames(
        video_path, spec, start_frame=start_frame, end_frame=end_frame,
        max_frames=max_frames, thumb_width=thumb_width,
    )
    full_batch = compute_batch_size(total_range, workers, batch_size)
    sim_batch = compute_batch_size(len(frames), workers, batch_size)
    raw_batches = build_batches([f.index for f in frames], sim_batch)
    batches = [SimBatch(batch_id=i, first_index=chunk[0], frame_indices=chunk) for i, chunk in enumerate(raw_batches)]
    par_steps, replayed = _build_parallel_steps(frames, batches, workers, recorded_events=recorded_events)

    return SimulationPlan(
        video_path=video_path,
        spec=spec,
        start_frame=start,
        end_frame=end,
        total_range_frames=total_range,
        workers=workers,
        full_range_batch_size=full_batch,
        sim_batch_size=sim_batch,
        frames=frames,
        batches=batches,
        sequential_steps=_build_sequential_steps(frames),
        parallel_steps=par_steps,
        replayed_real_events=replayed,
    )
