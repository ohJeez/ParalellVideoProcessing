"""Unit tests for UI modules, theme CSS rules, real batch_events replay, and final output validation."""
import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.filters import GAUSSIAN, GRAYSCALE, FilterSpec
from core.metrics import compare
from core.parallel_processor import process_parallel
from core.sequential_processor import process_sequential
from core.simulation import build_simulation_plan
from ui.styles import PALETTES, get_css


@pytest.fixture(scope="module")
def mini_video(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("ui_v") / "mini.mp4")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 15, (128, 96))
    for i in range(12):
        f = np.full((96, 128, 3), (30, 60 + i * 10, 90), np.uint8)
        cv2.circle(f, (16 + i * 8, 48), 10, (0, 220, 255), -1)
        w.write(f)
    w.release()
    return path


def test_parallel_records_batch_events_and_simulation_replays_them(mini_video, tmp_path):
    spec = FilterSpec(GRAYSCALE)
    seq = process_sequential(mini_video, spec, str(tmp_path / "seq.mp4"))
    par = process_parallel(mini_video, spec, str(tmp_path / "par.mp4"), workers=2, batch_size=None)

    assert len(par.batch_events) > 0
    assert sum(ev["count"] for ev in par.batch_events) == 12
    assert all(ev["worker"] in {"W1", "W2"} for ev in par.batch_events)

    cmp = compare(seq, par)
    assert cmp.order_verified is True
    assert cmp.same_frames and cmp.same_operation

    # Simulation replay with recorded_events matching batch count
    plan = build_simulation_plan(
        mini_video,
        spec,
        workers=2,
        batch_size=None,
        start_frame=0,
        end_frame=12,
        max_frames=12,
        recorded_events=par.batch_events,
    )
    assert plan.replayed_real_events is True
    assert plan.parallel_steps[-1].ordered_output == list(range(12))


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_theme_css_covers_buttons_selects_and_tooltips(theme):
    css = get_css(theme)
    p = PALETTES[theme]
    assert p["bg"] in css
    assert p["panel"] in css
    assert p["text"] in css
    assert 'stBaseButton-secondary' in css
    assert '[data-baseweb="tooltip"]' in css
    assert '[data-baseweb="select"]' in css


def test_ui_modules_import_and_app_syntax():
    import py_compile

    import ui.comparison_view  # noqa: F401
    import ui.outputs_view  # noqa: F401
    import ui.simulation_view  # noqa: F401

    app_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
    py_compile.compile(app_path, doraise=True)
