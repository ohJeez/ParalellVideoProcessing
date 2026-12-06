import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.filters import CANNY, GAUSSIAN, GRAYSCALE, FilterSpec, apply_filter
from core.metrics import compare
from core.parallel_processor import build_batches, compute_batch_size
from core.results import ProcessingResult
from core.simulation import build_simulation_plan
from core.video_io import VideoError
from ui import charts
from ui.styles import get_css


@pytest.fixture(scope="module")
def sim_video(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("simv") / "sample.mp4")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 20, (160, 120))
    for i in range(24):
        frame = np.full((120, 160, 3), (20, 40 + i * 5, 80), np.uint8)
        cv2.circle(frame, (15 + i * 5, 60), 14, (255, 180, 0), -1)
        w.write(frame)
    w.release()
    return path


def _make_result(mode: str, process_time: float, total_time: float, workers: int = 1,
                 frames: int = 60, op: str = GAUSSIAN, digest: str | None = "abcd1234") -> ProcessingResult:
    return ProcessingResult(
        mode=mode,
        operation=op,
        output_path=f"{mode}.mp4",
        frames=frames,
        fps=30.0,
        width=160,
        height=120,
        workers=workers,
        batch_size=4 if mode == "parallel" else 1,
        process_time=process_time,
        total_time=total_time,
        order_digest=digest,
        worker_stats=[{"worker": f"W{i + 1}", "pid": 100 + i, "batches": 4, "frames": 15, "busy_time": process_time / max(workers, 1)}
                      for i in range(workers)],
    )


def test_metrics_formulas_parallel_faster():
    seq = _make_result("sequential", process_time=10.0, total_time=12.0, workers=1)
    par = _make_result("parallel", process_time=2.5, total_time=4.0, workers=4)
    c = compare(seq, par)
    assert c.speedup == pytest.approx(4.0)
    assert c.efficiency == pytest.approx(100.0)
    assert c.improvement == pytest.approx(75.0)
    assert c.end_to_end_speedup == pytest.approx(3.0)
    assert c.same_frames and c.same_operation and c.order_verified is True


def test_metrics_formulas_sequential_faster():
    seq = _make_result("sequential", process_time=2.0, total_time=3.0, workers=1)
    par = _make_result("parallel", process_time=4.0, total_time=6.0, workers=4)
    c = compare(seq, par)
    assert c.speedup == pytest.approx(0.5)
    assert c.efficiency == pytest.approx(12.5)
    assert c.improvement == pytest.approx(-100.0)
    assert c.end_to_end_speedup == pytest.approx(0.5)


def test_metrics_edge_cases_zero_guards():
    seq = _make_result("sequential", process_time=5.0, total_time=6.0, workers=1, digest=None)
    par_zero_time = _make_result("parallel", process_time=0.0, total_time=0.0, workers=0, digest=None)
    c = compare(seq, par_zero_time)
    assert c.speedup is None
    assert c.efficiency is None
    assert c.end_to_end_speedup is None
    assert c.order_verified is None


def test_shared_batch_helpers():
    assert compute_batch_size(100, 4, None) == 7
    assert compute_batch_size(100, 4, 8) == 8
    chunks = build_batches(list(range(10)), 4)
    assert chunks == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9]]


def test_simulation_uses_real_frames_and_restores_order(sim_video):
    spec = FilterSpec(CANNY, {"low": 50, "high": 150})
    plan = build_simulation_plan(sim_video, spec, workers=4, batch_size=None, start_frame=4, end_frame=20, max_frames=12)

    assert len(plan.frames) == 12
    assert [f.index for f in plan.frames] == list(range(4, 16))
    # Verify filtered thumbnail is real filtered output, not identical to original
    assert not np.array_equal(plan.frames[0].original_rgb, plan.frames[0].filtered_rgb)

    # Sequential steps progress from 0 to 12 in exact order
    seq_first, seq_last = plan.sequential_steps[0], plan.sequential_steps[-1]
    assert all(v == "Pending" for v in seq_first.frame_states.values())
    assert seq_last.ordered_output == list(range(4, 16))
    assert all(v == "Completed" for v in seq_last.frame_states.values())

    # Parallel steps distribute across 4 workers and restore exact order
    par_first, par_last = plan.parallel_steps[0], plan.parallel_steps[-1]
    assert len(par_first.worker_slots) == 4
    assert par_last.ordered_output == list(range(4, 16))
    assert all(v == "Completed" for v in par_last.frame_states.values())
    assert par_last.buffer_batches == []
    # At least one intermediate step should show out-of-order FrameMerger buffering
    assert any(len(step.buffer_batches) > 0 for step in plan.parallel_steps)


def test_simulation_invalid_range_raises(sim_video):
    with pytest.raises(VideoError):
        build_simulation_plan(sim_video, FilterSpec(GRAYSCALE), workers=2, start_frame=10, end_frame=10)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_themes_and_charts_smoke(theme):
    css = get_css(theme)
    assert "--bg:" in css and "--text:" in css

    seq = _make_result("sequential", 3.0, 4.0, workers=1)
    par = _make_result("parallel", 1.5, 2.5, workers=4)
    cmp = compare(seq, par)
    runs = {"sequential": seq, "parallel": par}

    assert charts.horizontal_time_comparison(seq, par, theme=theme) is not None
    assert charts.processing_vs_ideal(seq, par, theme=theme) is not None
    assert charts.phase_breakdown(runs, theme=theme) is not None
    assert charts.speedup_vs_ideal(cmp, theme=theme) is not None
    assert charts.throughput(runs, theme=theme) is not None
    assert charts.efficiency_donut(cmp, theme=theme) is not None
    assert charts.worker_load(par, theme=theme) is not None


def test_comparison_explanation_both_outcomes():
    from ui.comparison_view import _build_explanation

    seq_fast = _make_result("sequential", 2.0, 3.0, workers=1)
    par_slow = _make_result("parallel", 4.0, 5.0, workers=4)
    cls_slow, txt_slow = _build_explanation(seq_fast, par_slow, compare(seq_fast, par_slow))
    assert cls_slow == "bad" and "Sequential processing was faster" in txt_slow

    seq_slow = _make_result("sequential", 20.0, 22.0, workers=1)
    par_fast = _make_result("parallel", 8.0, 10.0, workers=4)
    cls_fast, txt_fast = _build_explanation(seq_slow, par_fast, compare(seq_slow, par_fast))
    assert cls_fast == "good" and "2.50 times faster" in txt_fast and "60.0%" in txt_fast
