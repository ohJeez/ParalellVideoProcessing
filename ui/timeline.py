"""Premiere-style timeline: time ruler, filmstrip track, In/Out work-area and a playhead.

The (expensive) ruler + filmstrip is rendered once per video; moving the playhead or
In/Out only draws a few lines on top of a copy of it.
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1200
GUTTER, PAD_R = 64, 14
RULER_H, TRACK_H, GAP, BOTTOM = 34, 84, 8, 10
HEIGHT = RULER_H + GAP + TRACK_H + BOTTOM

BG, RULER_BG, TEXT, TICK = (22, 22, 24), (30, 30, 33), (170, 170, 178), (100, 100, 110)
PLAYHEAD, RANGE = (59, 155, 255), (77, 208, 225)
TRACK_W = WIDTH - GUTTER - PAD_R
TRACK_Y0 = RULER_H + GAP


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def thumb_count(width: int, height: int) -> int:
    tile_w = TRACK_H * width / height
    return int(np.clip(round(TRACK_W / tile_w), 6, 40))


def _fmt(t: float, step: float) -> str:
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}" if step < 1 else f"{int(m)}:{int(s):02d}"


def _nice_step(duration: float, min_px: int = 120) -> float:
    for s in (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600):
        if TRACK_W * s / max(duration, 1e-6) >= min_px:
            return s
    return 3600


def _fill(tile: np.ndarray, w: int, h: int) -> np.ndarray:
    th, tw = tile.shape[:2]
    scale = max(w / tw, h / th)
    resized = cv2.resize(tile, (max(w, int(tw * scale + .5)), max(h, int(th * scale + .5))), interpolation=cv2.INTER_AREA)
    y0, x0 = (resized.shape[0] - h) // 2, (resized.shape[1] - w) // 2
    return resized[y0:y0 + h, x0:x0 + w]


def build_base(thumbs: list[np.ndarray], duration: float, filename: str) -> np.ndarray:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    small, tiny = _font(15), _font(13)

    # ruler
    d.rectangle([GUTTER, 0, WIDTH - PAD_R, RULER_H], fill=RULER_BG)
    step = _nice_step(duration)
    t = 0.0
    while t <= duration + 1e-9:
        x = GUTTER + TRACK_W * t / duration
        d.line([(x, RULER_H - 14), (x, RULER_H)], fill=TICK)
        d.text((x + 4, 7), _fmt(t, step), fill=TEXT, font=small)
        for k in range(1, 5):
            xm = x + TRACK_W * (step / 5) * k / duration
            if xm < WIDTH - PAD_R:
                d.line([(xm, RULER_H - 6), (xm, RULER_H)], fill=TICK)
        t += step

    # gutter label + clip filmstrip
    d.rectangle([6, TRACK_Y0, GUTTER - 6, TRACK_Y0 + TRACK_H], fill=(40, 40, 46), outline=(60, 60, 68))
    d.text((24, TRACK_Y0 + TRACK_H // 2 - 7), "V1", fill=TEXT, font=small)
    n = len(thumbs)
    edges = [int(GUTTER + TRACK_W * i / n + .5) for i in range(n + 1)]
    for i, th in enumerate(thumbs):
        w = max(1, edges[i + 1] - edges[i])
        img.paste(Image.fromarray(_fill(th, w, TRACK_H)), (edges[i], TRACK_Y0))
    d.rectangle([GUTTER, TRACK_Y0, WIDTH - PAD_R, TRACK_Y0 + TRACK_H], outline=(105, 120, 210), width=2)
    label = filename if len(filename) < 60 else filename[:57] + "..."
    tw = d.textlength(label, font=tiny)
    d.rectangle([GUTTER + 2, TRACK_Y0 + 2, GUTTER + tw + 14, TRACK_Y0 + 19], fill=(105, 120, 210))
    d.text((GUTTER + 8, TRACK_Y0 + 4), label, fill=(255, 255, 255), font=tiny)
    return np.asarray(img)


def draw_timeline(base: np.ndarray, frame_count: int, playhead: int, in_f: int, out_f: int) -> np.ndarray:
    def x_of(frame: float) -> float:
        return GUTTER + TRACK_W * frame / frame_count

    x_in, x_out, x_p = x_of(in_f), x_of(out_f + 1), x_of(playhead + 0.5)
    arr = base.copy()
    y0, y1 = TRACK_Y0, TRACK_Y0 + TRACK_H
    a, b = int(x_in), int(x_out)
    if a > GUTTER:
        arr[y0:y1, GUTTER:a] = (arr[y0:y1, GUTTER:a] * 0.30).astype(np.uint8)
    if b < WIDTH - PAD_R:
        arr[y0:y1, b:WIDTH - PAD_R] = (arr[y0:y1, b:WIDTH - PAD_R] * 0.30).astype(np.uint8)

    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    d.rectangle([x_in, 0, x_out, 4], fill=RANGE)                      # work-area bar
    for x, sgn in ((x_in, 1), (x_out, -1)):                           # In / Out brackets
        d.line([(x, 0), (x, y1)], fill=RANGE, width=2)
        d.line([(x, y0), (x + 9 * sgn, y0)], fill=RANGE, width=2)
        d.line([(x, y1), (x + 9 * sgn, y1)], fill=RANGE, width=2)
    d.line([(x_p, 0), (x_p, y1 + 6)], fill=PLAYHEAD, width=2)         # playhead
    d.polygon([(x_p - 8, 0), (x_p + 8, 0), (x_p + 8, 11), (x_p, 20), (x_p - 8, 11)], fill=PLAYHEAD)
    return np.asarray(img)