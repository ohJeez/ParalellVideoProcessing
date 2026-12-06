"""Structured results returned by the processing modules (the UI <-> core contract)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProcessingResult:
    mode: str                      # "sequential" | "parallel"
    operation: str                 # filter name, e.g. "gaussian_blur"
    output_path: str
    frames: int                    # frames actually processed AND written
    fps: float
    width: int
    height: int
    workers: int = 1
    batch_size: int = 1
    startup_time: float = 0.0      # worker-pool start-up (parallel only), reported separately
    decode_time: float = 0.0       # reading frames from the source
    process_time: float = 0.0      # filter computation only (the number used for speedup)
    render_time: float = 0.0       # ordering + writing frames to the encoder
    encode_time: float = 0.0       # final H.264 / audio mux pass
    total_time: float = 0.0        # end-to-end wall clock
    order_digest: str | None = None  # order-sensitive CRC of every output frame
    codec: str = "mp4v"
    warnings: list[str] = field(default_factory=list)
    worker_stats: list[dict] = field(default_factory=list)
    batch_events: list[dict] = field(default_factory=list)
