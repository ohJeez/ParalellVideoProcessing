"""Parallel implementation: frame batches distributed over worker PROCESSES.

(Integration point for the multiprocessing teammates: keep the signature and the returned
ProcessingResult. Frame ordering/merging/encoding is delegated to core.frame_merger.)

Design
  * The video is handled in memory-bounded segments (<= memory_budget_mb of raw frames).
  * Per segment:  decode (main)  ->  split into indexed batches  ->  Pool.imap_unordered
                  (results arrive in ANY order)  ->  FrameMerger restores order  ->  encoder.
  * Phases are timed separately so `process_time` (pool wall-clock for the filter work,
    including IPC overhead) is directly comparable with the sequential `process_time`.
  * Pool start-up is measured separately (`startup_time`) using a barrier so every worker
    is fully initialised before timing begins.
"""
from __future__ import annotations

import math
import multiprocessing as mp
import os
import time
from itertools import islice
from typing import Callable

import cv2
import numpy as np

from .filters import FilterSpec, apply_filter
from .frame_merger import FrameMerger, VideoEncoder
from .results import ProcessingResult
from .video_io import VideoError, iter_frames, probe_video

ProgressFn = Callable[[int, int, str], None]


class ProcessingError(RuntimeError):
    """A worker failed or the pool could not be started."""


# ---- worker side (module level so it can be imported by spawned processes) -----------
def _init_worker(barrier) -> None:
    cv2.setNumThreads(1)  # one OpenCV thread per process; parallelism comes from the processes
    barrier.wait(timeout=120)


def _noop(_: int) -> int:
    return os.getpid()


def _process_batch(task: tuple) -> tuple:
    batch_id, start_index, frames, spec = task
    t0 = time.perf_counter()
    out = [apply_filter(f, spec) for f in frames]
    return batch_id, start_index, out, os.getpid(), time.perf_counter() - t0


def _auto_batch_size(total: int, workers: int) -> int:
    # >= ~4 batches per worker keeps the load balanced; cap so IPC messages stay small
    return max(1, min(16, math.ceil(total / (max(1, workers) * 4))))


def compute_batch_size(total: int, workers: int, batch_size: int | None = None) -> int:
    """Resolve explicit or auto batch size using the exact parallel processor rule."""
    if batch_size is not None and int(batch_size) > 0:
        return int(batch_size)
    return _auto_batch_size(max(1, int(total)), max(1, int(workers)))


def build_batches(items: list, batch_size: int) -> list[list]:
    """Split a sequence of items into contiguous chunks of at most batch_size."""
    size = max(1, int(batch_size))
    return [items[i:i + size] for i in range(0, len(items), size)]


def process_parallel(video_path: str, spec: FilterSpec, out_path: str, workers: int = 4,
                     batch_size: int | None = None, start_frame: int = 0, end_frame: int | None = None,
                     progress: ProgressFn | None = None, verify: bool = True,
                     memory_budget_mb: int = 256) -> ProcessingResult:
    t_start = time.perf_counter()
    info = probe_video(video_path)
    end = min(end_frame if end_frame is not None else info.frame_count, info.frame_count)
    start = max(0, start_frame)
    if end <= start:
        raise VideoError("The selected In/Out range contains no frames.")
    total = end - start
    workers = max(1, int(workers))
    batch = compute_batch_size(total, workers, batch_size)
    frame_bytes = info.width * info.height * 3
    segment_frames = max(workers * batch * 2, int(memory_budget_mb * 1e6 // frame_bytes))

    encoder = VideoEncoder(out_path, info.fps, (info.width, info.height), audio_source=video_path,
                           audio_start=start / info.fps, audio_duration=total / info.fps)
    merger = FrameMerger(encoder, first_index=start, verify=verify)

    ctx = mp.get_context("spawn")  # identical behaviour on Windows, macOS and Linux
    barrier = ctx.Barrier(workers + 1)
    t0 = time.perf_counter()
    pool = ctx.Pool(processes=workers, initializer=_init_worker, initargs=(barrier,))
    try:
        try:
            barrier.wait(timeout=120)  # every worker has imported OpenCV and is ready
        except Exception as exc:
            raise ProcessingError("Worker processes failed to start.") from exc
        startup = time.perf_counter() - t0

        decode = process = 0.0
        done = batch_id = 0
        stats: dict[int, dict] = {}
        raw_events: list[dict] = []
        frames_iter = iter_frames(video_path, start, end)
        while True:
            t1 = time.perf_counter()
            segment = list(islice(frames_iter, segment_frames))
            decode += time.perf_counter() - t1
            if not segment:
                break
            tasks = []
            for chunk in build_batches(segment, batch):
                tasks.append((batch_id, chunk[0][0], [f for _, f in chunk], spec))
                batch_id += 1
            del segment

            t2 = time.perf_counter()
            try:
                for bid, first, out_frames, pid, busy in pool.imap_unordered(_process_batch, tasks):
                    merger.add_batch(first, out_frames)  # arrives out of order; buffered
                    s = stats.setdefault(pid, {"pid": pid, "batches": 0, "frames": 0, "busy_time": 0.0})
                    s["batches"] += 1
                    s["frames"] += len(out_frames)
                    s["busy_time"] += busy
                    raw_events.append({
                        "batch_id": bid,
                        "first_index": first,
                        "count": len(out_frames),
                        "pid": pid,
                    })
                    done += len(out_frames)
                    if progress:
                        progress(done, total, "processing")
            except Exception as exc:
                raise ProcessingError(f"A worker failed while processing frames: {exc}") from exc
            process += time.perf_counter() - t2

            merger.write_ready()  # restore order and write this segment
            del tasks

        if progress:
            progress(done, total, "encoding")
        report = merger.finish()
    except Exception:
        encoder.abort()
        pool.terminate()
        raise
    else:
        pool.close()
    finally:
        pool.join()

    pid_to_worker = {pid: f"W{n}" for n, pid in enumerate(sorted(stats), start=1)}
    worker_stats = []
    for pid in sorted(stats):
        worker_stats.append({"worker": pid_to_worker[pid], **stats[pid]})
    batch_events = [
        {"worker": pid_to_worker.get(ev["pid"], "W1"), **ev}
        for ev in raw_events
    ]

    return ProcessingResult(
        mode="parallel", operation=spec.name, output_path=out_path, frames=report.frames, fps=info.fps,
        width=info.width, height=info.height, workers=workers, batch_size=batch, startup_time=startup,
        decode_time=decode, process_time=process, render_time=report.render_time, encode_time=report.encode_time,
        total_time=time.perf_counter() - t_start, order_digest=report.order_digest, codec=report.codec,
        warnings=report.warnings, worker_stats=worker_stats, batch_events=batch_events,
    )
