import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.filters import CANNY, GAUSSIAN, GRAYSCALE, FilterSpec, apply_filter
from core.frame_merger import FrameMerger, FrameOrderError, VideoEncoder
from core.metrics import compare
from core.parallel_processor import process_parallel
from core.sequential_processor import process_sequential
from core.video_io import VideoError, probe_video, read_frame_at


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("v") / "synthetic.mp4")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 20, (160, 120))
    for i in range(60):
        f = np.full((120, 160, 3), (30, 60, 90), np.uint8)
        cv2.circle(f, (10 + i * 2, 60), 18, (0, 200, 255), -1)
        cv2.putText(f, str(i), (60, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        w.write(f)
    w.release()
    return path


@pytest.mark.parametrize("name", [GRAYSCALE, GAUSSIAN, CANNY])
def test_filters_return_bgr_same_shape(name):
    frame = np.random.randint(0, 255, (48, 64, 3), np.uint8)
    out = apply_filter(frame, FilterSpec(name))
    assert out.shape == frame.shape and out.dtype == np.uint8


def test_even_kernel_is_made_odd():
    assert FilterSpec(GAUSSIAN, {"kernel_size": 10}).resolved()["kernel_size"] == 11


def test_probe_and_errors(video, tmp_path):
    info = probe_video(video)
    assert (info.width, info.height, info.frame_count) == (160, 120, 60)
    with pytest.raises(VideoError):
        probe_video(str(tmp_path / "missing.mp4"))
    bad = tmp_path / "x.txt"
    bad.write_text("no")
    with pytest.raises(VideoError):
        probe_video(str(bad))
    assert read_frame_at(video, 5).shape == (120, 160, 3)


def _frames(n):
    return [np.full((8, 8, 3), i, np.uint8) for i in range(n)]


def test_merger_restores_order_from_out_of_order_batches(tmp_path):
    enc = VideoEncoder(str(tmp_path / "o.mp4"), 10, (8, 8))
    m = FrameMerger(enc)
    fr = _frames(12)
    m.add_batch(8, fr[8:12])
    assert m.write_ready() == 0          # nothing contiguous yet
    m.add_batch(0, fr[0:4])
    assert m.write_ready() == 4
    m.add_batch(4, fr[4:8])
    assert m.write_ready() == 8
    assert m.finish().frames == 12


def test_merger_detects_duplicate_overlap_and_missing(tmp_path):
    m = FrameMerger(VideoEncoder(str(tmp_path / "a.mp4"), 10, (8, 8)))
    m.add_batch(0, _frames(4))
    with pytest.raises(FrameOrderError):
        m.add_batch(2, _frames(4))       # overlaps pending batch
    m.write_ready()
    with pytest.raises(FrameOrderError):
        m.add_batch(1, _frames(2))       # already written
    m2 = FrameMerger(VideoEncoder(str(tmp_path / "b.mp4"), 10, (8, 8)))
    m2.add_batch(4, _frames(4))          # frames 0-3 never arrive
    with pytest.raises(FrameOrderError):
        m2.finish()


@pytest.mark.parametrize("name", [GRAYSCALE, GAUSSIAN, CANNY])
def test_sequential_and_parallel_outputs_are_identical(video, tmp_path, name):
    spec = FilterSpec(name)
    seq = process_sequential(video, spec, str(tmp_path / "s.mp4"))
    par = process_parallel(video, spec, str(tmp_path / "p.mp4"), workers=2, batch_size=7)
    assert seq.frames == par.frames == 60
    assert seq.order_digest == par.order_digest          # same frames, same order
    assert os.path.getsize(par.output_path) > 0
    out = probe_video(par.output_path)
    assert out.frame_count == 60 and (out.width, out.height) == (160, 120)
    c = compare(seq, par)
    assert c.same_frames and c.same_operation and c.order_verified is True
    assert sum(w["frames"] for w in par.worker_stats) == 60


def test_in_out_range(video, tmp_path):
    spec = FilterSpec(GRAYSCALE)
    seq = process_sequential(video, spec, str(tmp_path / "s.mp4"), start_frame=10, end_frame=30)
    par = process_parallel(video, spec, str(tmp_path / "p.mp4"), workers=2, start_frame=10, end_frame=30)
    assert seq.frames == par.frames == 20 and seq.order_digest == par.order_digest
    with pytest.raises(VideoError):
        process_sequential(video, spec, str(tmp_path / "e.mp4"), start_frame=30, end_frame=30)


def test_small_segment_budget_streams_in_several_segments(video, tmp_path):
    spec = FilterSpec(CANNY)
    seq = process_sequential(video, spec, str(tmp_path / "s.mp4"))
    par = process_parallel(video, spec, str(tmp_path / "p.mp4"), workers=2, batch_size=3, memory_budget_mb=0)
    assert par.order_digest == seq.order_digest
