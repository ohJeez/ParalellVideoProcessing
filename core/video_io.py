"""Video probing, frame access and thumbnails (OpenCV)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterator

import cv2
import numpy as np

SUPPORTED_EXTENSIONS = (".mp4", ".avi", ".mov", ".mkv", ".webm")


class VideoError(RuntimeError):
    """Invalid path, unsupported/corrupt video, or unreadable stream."""


@dataclass
class VideoInfo:
    path: str
    filename: str
    size_bytes: int
    width: int
    height: int
    fps: float
    frame_count: int

    @property
    def duration(self) -> float:
        return self.frame_count / self.fps if self.fps else 0.0


def probe_video(path: str) -> VideoInfo:
    if not os.path.isfile(path):
        raise VideoError(f"Video not found: {path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise VideoError(f"Unsupported format. Use one of: {', '.join(SUPPORTED_EXTENSIONS)}")
    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            raise VideoError("OpenCV could not open this video (corrupt file or missing codec).")
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n <= 0:  # some containers do not report a count: count by decoding
            n = 0
            while cap.grab():
                n += 1
        if n <= 0 or w <= 0 or h <= 0:
            raise VideoError("The video has no readable frames.")
    finally:
        cap.release()
    return VideoInfo(path, os.path.basename(path), os.path.getsize(path), w, h, fps, n)


def iter_frames(path: str, start: int = 0, end: int | None = None) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (absolute_frame_index, BGR frame) for start <= index < end, in order."""
    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            raise VideoError("Cannot open video for reading.")
        if start > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        i = start
        while end is None or i < end:
            ok, frame = cap.read()
            if not ok:
                break
            yield i, frame
            i += 1
    finally:
        cap.release()


def read_frame_at(path: str, index: int) -> np.ndarray | None:
    for _, frame in iter_frames(path, max(0, index), max(0, index) + 1):
        return frame
    return None


def extract_thumbnails(path: str, count: int, height: int) -> list[np.ndarray]:
    """Evenly spaced RGB thumbnails for the timeline filmstrip."""
    info = probe_video(path)
    cap = cv2.VideoCapture(path)
    thumbs: list[np.ndarray] = []
    try:
        for i in range(count):
            idx = min(info.frame_count - 1, int((i + 0.5) * info.frame_count / count))
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                frame = thumbs[-1][:, :, ::-1] if thumbs else np.zeros((height, height, 3), np.uint8)
            scale = height / frame.shape[0]
            frame = cv2.resize(frame, (max(1, int(frame.shape[1] * scale)), height), interpolation=cv2.INTER_AREA)
            thumbs.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    finally:
        cap.release()
    return thumbs
