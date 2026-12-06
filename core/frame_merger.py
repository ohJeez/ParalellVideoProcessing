"""Frame ordering, merging, video encoding and final output generation.

Owner: Jees Thomas Cleetus (Group Two).

Workers finish batches in ANY order. This module guarantees the final video has every
frame exactly once, in the original order:

  FrameMerger  - reorder buffer. Accepts batches tagged with their first frame index,
                 rejects duplicates / overlaps, releases frames to the encoder only when
                 they are contiguous, and refuses to finish if any frame is missing.
  VideoEncoder - writes frames, then runs one ffmpeg pass to produce a browser-playable
                 H.264 MP4 (and muxes the original audio for the processed range).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import zlib
from dataclasses import dataclass, field

import cv2
import numpy as np


class FrameOrderError(RuntimeError):
    """A frame was duplicated, overlapped, or missing at the end of merging."""


class EncodingError(RuntimeError):
    """The output video could not be written or encoded."""


def find_ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    # Fallback: check project .venv in case Streamlit was launched from a global Python without imageio-ffmpeg
    import glob
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    patterns = [
        os.path.join(root, ".venv", "Lib", "site-packages", "imageio_ffmpeg", "binaries", "ffmpeg*.exe"),
        os.path.join(root, ".venv", "lib", "python*", "site-packages", "imageio_ffmpeg", "binaries", "ffmpeg*"),
    ]
    for pat in patterns:
        matches = sorted(glob.glob(pat))
        if matches and os.path.isfile(matches[0]):
            return matches[0]
    return None


@dataclass
class EncodeReport:
    codec: str
    encode_time: float
    warnings: list[str] = field(default_factory=list)


class VideoEncoder:
    """Writes frames to a temporary file, then finalises to the requested output path."""

    def __init__(self, out_path: str, fps: float, size: tuple[int, int],
                 audio_source: str | None = None, audio_start: float = 0.0,
                 audio_duration: float | None = None, crf: int = 20):
        self.out_path = out_path
        self.fps, self.size = fps, size  # size = (width, height)
        self.audio_source, self.audio_start, self.audio_duration = audio_source, audio_start, audio_duration
        self.crf = crf
        self.raw_path = os.path.splitext(out_path)[0] + ".__raw__.mp4"
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        self._writer = cv2.VideoWriter(self.raw_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
        if not self._writer.isOpened():
            raise EncodingError(f"Could not open a video writer for {out_path!r}.")
        self.frames_written = 0

    def write(self, frame: np.ndarray) -> None:
        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        if frame.shape[1] != self.size[0] or frame.shape[0] != self.size[1]:
            raise EncodingError(f"Frame size {frame.shape[1]}x{frame.shape[0]} != output size {self.size[0]}x{self.size[1]}.")
        self._writer.write(frame)
        self.frames_written += 1

    def abort(self) -> None:
        self._writer.release()
        for p in (self.raw_path,):
            if os.path.exists(p):
                os.remove(p)

    def finalize(self) -> EncodeReport:
        self._writer.release()
        t0 = time.perf_counter()
        warnings: list[str] = []
        ffmpeg = find_ffmpeg()
        codec = "mpeg4"
        if ffmpeg is None:
            warnings.append("ffmpeg not found - saved MPEG-4 Part 2 (may not play in browsers, no audio). "
                            "Run `pip install imageio-ffmpeg` for H.264 + audio.")
            os.replace(self.raw_path, self.out_path)
        else:
            cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", self.raw_path]
            if self.audio_source:
                if self.audio_start > 0:
                    cmd += ["-ss", f"{self.audio_start:.6f}"]
                if self.audio_duration:
                    cmd += ["-t", f"{self.audio_duration:.6f}"]
                cmd += ["-i", self.audio_source]
            cmd += ["-map", "0:v:0"]
            if self.audio_source:
                cmd += ["-map", "1:a:0?", "-c:a", "aac", "-b:a", "160k", "-shortest"]
            cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", str(self.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", self.out_path]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0 and self.audio_source:
                # Retry H.264 video-only if audio stream muxing failed
                video_only_cmd = [
                    ffmpeg, "-y", "-loglevel", "error", "-i", self.raw_path,
                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", str(self.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", self.out_path,
                ]
                proc2 = subprocess.run(video_only_cmd, capture_output=True, text=True)
                if proc2.returncode == 0:
                    warnings.append("Audio track could not be muxed; saved H.264 video without audio.")
                    proc = proc2
            if proc.returncode == 0:
                codec = "h264"
                os.remove(self.raw_path)
            else:
                detail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "unknown error"
                warnings.append(f"H.264 encode failed ({detail}); kept the MPEG-4 fallback.")
                os.replace(self.raw_path, self.out_path)
        if not os.path.isfile(self.out_path) or os.path.getsize(self.out_path) == 0:
            raise EncodingError("Output video was not created.")
        return EncodeReport(codec, time.perf_counter() - t0, warnings)


@dataclass
class MergeReport:
    frames: int
    order_digest: str | None
    render_time: float     # time spent ordering + writing frames
    encode_time: float     # time spent in the final ffmpeg pass
    codec: str
    warnings: list[str]


class FrameMerger:
    """Reorder buffer in front of a VideoEncoder.

    add_batch(start_index, frames)  - store a finished batch (any arrival order)
    write_ready()                   - write every frame that is now contiguous, in order
    finish()                        - verify nothing is missing, finalise the video
    """

    def __init__(self, encoder: VideoEncoder, first_index: int = 0, verify: bool = True):
        self.encoder = encoder
        self.next_index = first_index
        self.first_index = first_index
        self.verify = verify
        self._pending: dict[int, list[np.ndarray]] = {}
        self._crc = 0
        self.render_time = 0.0

    # -- bookkeeping -----------------------------------------------------------------
    @property
    def frames_written(self) -> int:
        return self.next_index - self.first_index

    @property
    def pending_frames(self) -> int:
        return sum(len(b) for b in self._pending.values())

    def add_batch(self, start_index: int, frames: list[np.ndarray]) -> None:
        if not frames:
            return
        end_index = start_index + len(frames)
        if start_index < self.next_index:
            raise FrameOrderError(f"Duplicate/late batch: frames {start_index}-{end_index - 1} "
                                  f"but frames up to {self.next_index - 1} were already written.")
        for s, b in self._pending.items():
            if start_index < s + len(b) and s < end_index:
                raise FrameOrderError(f"Overlapping batches: {start_index}-{end_index - 1} and {s}-{s + len(b) - 1}.")
        self._pending[start_index] = frames

    def write_ready(self) -> int:
        """Release contiguous frames to the encoder. Returns how many were written."""
        t0 = time.perf_counter()
        written = 0
        while self.next_index in self._pending:
            for frame in self._pending.pop(self.next_index):
                self.encoder.write(frame)
                if self.verify:
                    self._crc = zlib.crc32(np.ascontiguousarray(frame), self._crc)
                self.next_index += 1
                written += 1
        self.render_time += time.perf_counter() - t0
        return written

    def finish(self) -> MergeReport:
        self.write_ready()
        if self._pending:
            gaps = sorted(self._pending)
            self.encoder.abort()
            raise FrameOrderError(f"Missing frame(s) before index {gaps[0]}: next expected {self.next_index}.")
        report = self.encoder.finalize()
        return MergeReport(self.frames_written, f"{self._crc:08x}" if self.verify else None,
                           self.render_time, report.encode_time, report.codec, report.warnings)
