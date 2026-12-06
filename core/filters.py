"""Shared image operations.

BOTH the sequential and the parallel processor call `apply_filter`, so the two
approaches always execute exactly the same computation (fair comparison).
Every filter returns a 3-channel BGR uint8 frame so the encoder sees a uniform format.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

GAUSSIAN = "gaussian_blur"
GRAYSCALE = "grayscale"
CANNY = "canny"

OPERATIONS = {
    GAUSSIAN: {"label": "Gaussian Blur", "caption": "Smooth the image with a Gaussian kernel"},
    GRAYSCALE: {"label": "Grayscale", "caption": "Convert colours to luminance"},
    CANNY: {"label": "Canny Edge Detection", "caption": "Detect edges with hysteresis thresholds"},
}

DEFAULT_PARAMS = {
    GAUSSIAN: {"kernel_size": 15, "sigma": 0.0},
    GRAYSCALE: {},
    CANNY: {"low": 100, "high": 200},
}


@dataclass(frozen=True)
class FilterSpec:
    """Picklable description of one operation (safe to send to worker processes)."""

    name: str
    params: dict = field(default_factory=dict)

    def resolved(self) -> dict:
        if self.name not in OPERATIONS:
            raise ValueError(f"Unsupported operation: {self.name!r}")
        merged = {**DEFAULT_PARAMS[self.name], **self.params}
        if self.name == GAUSSIAN:
            k = max(1, int(merged["kernel_size"]))
            merged["kernel_size"] = k if k % 2 == 1 else k + 1  # OpenCV needs an odd kernel
            merged["sigma"] = max(0.0, float(merged["sigma"]))
        if self.name == CANNY:
            lo, hi = float(merged["low"]), float(merged["high"])
            merged["low"], merged["high"] = (lo, hi) if lo <= hi else (hi, lo)
        return merged


def _gray_to_bgr(gray: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def apply_filter(frame: np.ndarray, spec: FilterSpec) -> np.ndarray:
    """Apply one operation to one BGR frame. Defined at module level so workers can import it."""
    p = spec.resolved()
    if spec.name == GRAYSCALE:
        return _gray_to_bgr(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    if spec.name == GAUSSIAN:
        k = p["kernel_size"]
        return cv2.GaussianBlur(frame, (k, k), p["sigma"])
    if spec.name == CANNY:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)  # standard noise suppression before Canny
        return _gray_to_bgr(cv2.Canny(gray, p["low"], p["high"]))
    raise ValueError(f"Unsupported operation: {spec.name!r}")
