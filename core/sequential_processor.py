"""Sequential reference implementation: one frame at a time, one process, one flow.

(Integration point for the sequential-processing teammate: keep the signature and the
returned ProcessingResult, and the UI will pick up a replacement without changes.)
"""
from __future__ import annotations

import time
from typing import Callable

import cv2

from .filters import FilterSpec, apply_filter
from .frame_merger import FrameMerger, VideoEncoder
from .results import ProcessingResult
from .video_io import VideoError, iter_frames, probe_video

ProgressFn = Callable[[int, int, str], None]


def process_sequential(video_path: str, spec: FilterSpec, out_path: str, start_frame: int = 0,
                       end_frame: int | None = None, progress: ProgressFn | None = None,
                       verify: bool = True) -> ProcessingResult:
    t_start = time.perf_counter()
    info = probe_video(video_path)
    end = min(end_frame if end_frame is not None else info.frame_count, info.frame_count)
    start = max(0, start_frame)
    if end <= start:
        raise VideoError("The selected In/Out range contains no frames.")
    total = end - start

    prev_threads = cv2.getNumThreads()
    cv2.setNumThreads(1)  # keep OpenCV itself single-threaded so "sequential" really is sequential
    encoder = VideoEncoder(out_path, info.fps, (info.width, info.height), audio_source=video_path,
                           audio_start=start / info.fps, audio_duration=total / info.fps)
    merger = FrameMerger(encoder, first_index=start, verify=verify)
    decode = process = 0.0
    done = 0
    try:
        frames = iter_frames(video_path, start, end)
        while True:
            t0 = time.perf_counter()
            item = next(frames, None)
            decode += time.perf_counter() - t0
            if item is None:
                break
            idx, frame = item
            t1 = time.perf_counter()
            out = apply_filter(frame, spec)
            process += time.perf_counter() - t1
            merger.add_batch(idx, [out])
            merger.write_ready()
            done += 1
            if progress:
                progress(done, total, "processing")
        if progress:
            progress(done, total, "encoding")
        report = merger.finish()
    except Exception:
        encoder.abort()
        raise
    finally:
        cv2.setNumThreads(prev_threads)

    return ProcessingResult(
        mode="sequential", operation=spec.name, output_path=out_path, frames=report.frames, fps=info.fps,
        width=info.width, height=info.height, workers=1, batch_size=1, decode_time=decode, process_time=process,
        render_time=report.render_time, encode_time=report.encode_time,
        total_time=time.perf_counter() - t_start, order_digest=report.order_digest, codec=report.codec,
        warnings=report.warnings,
        worker_stats=[{"worker": "W1", "pid": "main", "batches": done, "frames": done, "busy_time": process}],
    )
