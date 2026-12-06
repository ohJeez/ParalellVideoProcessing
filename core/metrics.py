"""Speedup / efficiency / improvement from ACTUAL measured times (no fabricated numbers)."""
from __future__ import annotations

from dataclasses import dataclass

from .results import ProcessingResult


@dataclass
class Comparison:
    workers: int
    speedup: float | None              # sequential / parallel (processing only)
    efficiency: float | None           # speedup / workers * 100
    improvement: float | None          # (seq - par) / seq * 100
    end_to_end_speedup: float | None   # total time incl. decode, render, start-up
    same_frames: bool
    same_operation: bool
    order_verified: bool | None        # None when digests were not computed


def _ratio(a: float, b: float) -> float | None:
    return a / b if b > 0 else None


def compare(seq: ProcessingResult, par: ProcessingResult) -> Comparison:
    speedup = _ratio(seq.process_time, par.process_time)
    efficiency = (speedup / par.workers * 100) if (speedup is not None and par.workers > 0) else None
    return Comparison(
        workers=par.workers,
        speedup=speedup,
        efficiency=efficiency,
        improvement=((seq.process_time - par.process_time) / seq.process_time * 100) if seq.process_time > 0 else None,
        end_to_end_speedup=_ratio(seq.total_time, par.total_time),
        same_frames=seq.frames == par.frames,
        same_operation=seq.operation == par.operation,
        order_verified=(seq.order_digest == par.order_digest) if (seq.order_digest and par.order_digest) else None,
    )
