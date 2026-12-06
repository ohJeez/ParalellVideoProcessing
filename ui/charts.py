"""Sequential-vs-parallel comparison charts for the Performance Comparison page (Altair).

Every function takes the measured ProcessingResult objects and returns a finished chart.
Nothing here invents data: all numbers come from the real timings of the run.
"""
from __future__ import annotations

import altair as alt
import pandas as pd

from core.metrics import Comparison
from core.results import ProcessingResult

SEQ, PAR = "#8a93a6", "#2d8cff"
IDEAL, WARN = "#e09124", "#e05252"
PHASES = {
    "Start-up": "#f59e0b",
    "Decode": "#8b5cf6",
    "Processing": "#2d8cff",
    "Render / merge": "#06b6d4",
    "H.264 encode": "#10b981",
}
MODE_SCALE = alt.Scale(domain=["Sequential", "Parallel"], range=[SEQ, PAR])
H = 240

CHART_THEMES = {
    "dark": {
        "text": "#e6e8ef",
        "muted": "#9aa3b2",
        "grid": "#2d323e",
        "neutral_bar": "#3b4252",
        "donut_rest": "#323746",
        "ideal": "#ffb454",
        "warn": "#ff6b6b",
    },
    "light": {
        "text": "#18202c",
        "muted": "#556070",
        "grid": "#e2e8f0",
        "neutral_bar": "#cbd5e1",
        "donut_rest": "#e2e8f0",
        "ideal": "#c26a00",
        "warn": "#c93b3b",
    },
}


def _ct(theme: str) -> dict:
    return CHART_THEMES.get(theme, CHART_THEMES["dark"])


def _title(text: str, sub: str = "", anchor: str = "start", theme: str = "dark") -> alt.TitleParams:
    c = _ct(theme)
    return alt.TitleParams(
        text,
        subtitle=[sub] if sub else [],
        anchor=anchor,
        fontSize=13,
        color=c["text"],
        subtitleFontSize=11,
        subtitleColor=c["muted"],
        offset=8,
    )


def _finish(
    chart: alt.TopLevelMixin,
    title: str | None,
    sub: str = "",
    height: int = H,
    anchor: str = "start",
    theme: str = "dark",
) -> alt.TopLevelMixin:
    c = _ct(theme)
    configured = (
        chart.properties(height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=c["muted"],
            titleColor=c["muted"],
            gridColor=c["grid"],
            domainColor=c["grid"],
            tickColor=c["grid"],
        )
        .configure_legend(labelColor=c["text"], titleColor=c["muted"])
    )
    if title is None:
        return configured
    return configured.properties(title=_title(title, sub, anchor, theme))


def phase_breakdown(runs: dict[str, ProcessingResult], theme: str = "dark") -> alt.TopLevelMixin:
    """Stacked horizontal bars: where the wall-clock time of each approach went."""
    c = _ct(theme)
    rows = []
    for mode, r in runs.items():
        parts = [
            ("Start-up", r.startup_time),
            ("Decode", r.decode_time),
            ("Processing", r.process_time),
            ("Render / merge", r.render_time),
            ("H.264 encode", r.encode_time),
        ]
        for i, (phase, sec) in enumerate(parts):
            rows.append({"Mode": mode.title(), "Phase": phase, "Seconds": sec, "Order": i})
    df = pd.DataFrame(rows)
    totals = df.groupby("Mode", as_index=False)["Seconds"].sum()
    totals["Label"] = totals["Seconds"].map(lambda v: f"{v:.2f} s")
    bars = alt.Chart(df).mark_bar(height=34).encode(
        y=alt.Y("Mode:N", title=None, sort=["Sequential", "Parallel"]),
        x=alt.X("sum(Seconds):Q", title="Seconds"),
        color=alt.Color(
            "Phase:N",
            scale=alt.Scale(domain=list(PHASES), range=list(PHASES.values())),
            legend=alt.Legend(orient="bottom", title=None, columns=3),
        ),
        order=alt.Order("Order:Q"),
        tooltip=["Mode", "Phase", alt.Tooltip("Seconds:Q", format=".3f")],
    )
    labels = alt.Chart(totals).mark_text(align="left", dx=5, color=c["text"], fontSize=12).encode(
        y=alt.Y("Mode:N", sort=["Sequential", "Parallel"]),
        x="Seconds:Q",
        text="Label:N",
    )
    return _finish(bars + labels, "Time breakdown by phase", "Where each approach spent its time", theme=theme)


def horizontal_time_comparison(
    seq: ProcessingResult,
    par: ProcessingResult,
    theme: str = "dark",
    height: int = 155,
) -> alt.TopLevelMixin:
    """Clean horizontal two-bar comparison of Sequential vs Parallel processing time."""
    c = _ct(theme)
    max_t = max(seq.process_time, par.process_time, 0.001)
    df = pd.DataFrame(
        {
            "Method": ["Sequential", "Parallel"],
            "Seconds": [seq.process_time, par.process_time],
            "Label": [f"{seq.process_time:.2f} s", f"{par.process_time:.2f} s"],
        }
    )
    bars = alt.Chart(df).mark_bar(height=34, cornerRadiusTopRight=5, cornerRadiusBottomRight=5).encode(
        y=alt.Y("Method:N", title=None, sort=["Sequential", "Parallel"], axis=alt.Axis(labelFontSize=13)),
        x=alt.X(
            "Seconds:Q",
            title="Execution Time (seconds)",
            scale=alt.Scale(domain=[0, max_t * 1.22]),
        ),
        color=alt.Color("Method:N", scale=MODE_SCALE, legend=None),
        tooltip=["Method", alt.Tooltip("Seconds:Q", format=".3f", title="Seconds")],
    )
    labels = alt.Chart(df).mark_text(
        align="left",
        dx=8,
        color=c["text"],
        fontSize=13,
        fontWeight="bold",
    ).encode(
        y=alt.Y("Method:N", sort=["Sequential", "Parallel"]),
        x="Seconds:Q",
        text="Label:N",
    )
    return _finish(bars + labels, None, height=height, theme=theme)


def processing_vs_ideal(
    seq: ProcessingResult,
    par: ProcessingResult,
    theme: str = "dark",
    height: int = H,
) -> alt.TopLevelMixin:
    """Filter-compute time, with the ideal (perfectly linear) parallel time as a reference line."""
    c = _ct(theme)
    ideal = seq.process_time / max(par.workers, 1)
    df = pd.DataFrame({"Mode": ["Sequential", "Parallel"], "Seconds": [seq.process_time, par.process_time]})
    df["Label"] = df["Seconds"].map(lambda v: f"{v:.3f} s")
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, size=76).encode(
        x=alt.X("Mode:N", title=None, sort=["Sequential", "Parallel"], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Seconds:Q", title="Processing time (seconds)"),
        color=alt.Color("Mode:N", scale=MODE_SCALE, legend=None),
        tooltip=["Mode", alt.Tooltip("Seconds:Q", format=".3f")],
    )
    text = alt.Chart(df).mark_text(dy=-10, color=c["text"], fontSize=13, fontWeight="bold").encode(
        x=alt.X("Mode:N", sort=["Sequential", "Parallel"]),
        y="Seconds:Q",
        text="Label:N",
    )
    rule = alt.Chart(pd.DataFrame({"y": [ideal]})).mark_rule(
        strokeDash=[6, 4], color=c["ideal"], strokeWidth=2
    ).encode(y="y:Q")
    note = alt.Chart(
        pd.DataFrame({"y": [ideal], "t": [f"Ideal ({par.workers} workers): {ideal:.3f} s"]})
    ).mark_text(
        align="left", baseline="bottom", dx=6, dy=-4, color=c["ideal"], fontSize=11
    ).encode(x=alt.value(0), y="y:Q", text="t:N")
    return _finish(
        bars + text + rule + note,
        "Sequential vs Parallel processing time",
        "Filter computation only · lower is better",
        height=height,
        theme=theme,
    )


def speedup_vs_ideal(cmp: Comparison, theme: str = "dark") -> alt.TopLevelMixin:
    """Achieved speedup against the theoretical maximum (= number of workers)."""
    c = _ct(theme)
    ideal_label = f"Ideal ({cmp.workers} workers)"
    df = pd.DataFrame({"Kind": ["Achieved", ideal_label], "Speedup": [cmp.speedup or 0.0, float(cmp.workers)]})
    df["Label"] = df["Speedup"].map(lambda v: f"{v:.2f}×")
    scale = alt.Scale(domain=["Achieved", ideal_label], range=[PAR, c["neutral_bar"]])
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=70).encode(
        x=alt.X("Kind:N", title=None, sort=["Achieved", ideal_label], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Speedup:Q", title="Speedup (× faster)"),
        color=alt.Color("Kind:N", scale=scale, legend=None),
    )
    text = alt.Chart(df).mark_text(dy=-8, color=c["text"], fontSize=13, fontWeight="bold").encode(
        x=alt.X("Kind:N", sort=["Achieved", ideal_label]),
        y="Speedup:Q",
        text="Label:N",
    )
    rule = alt.Chart(pd.DataFrame({"y": [1.0]})).mark_rule(
        strokeDash=[4, 4], color=c["warn"], strokeWidth=2
    ).encode(y="y:Q")
    note = alt.Chart(pd.DataFrame({"y": [1.0], "t": ["break-even (1×)"]})).mark_text(
        align="left", baseline="bottom", dx=6, dy=-4, color=c["warn"], fontSize=11
    ).encode(x=alt.value(0), y="y:Q", text="t:N")
    return _finish(bars + text + rule + note, "Speedup vs ideal", "Sequential time ÷ parallel time", theme=theme)


def throughput(runs: dict[str, ProcessingResult], theme: str = "dark") -> alt.TopLevelMixin:
    """Frames per second, for the filter step alone and for the whole pipeline."""
    c = _ct(theme)
    rows = []
    for mode, r in runs.items():
        rows.append({"Mode": mode.title(), "Scope": "Processing only", "FPS": r.frames / r.process_time if r.process_time else 0})
        rows.append({"Mode": mode.title(), "Scope": "End-to-end", "FPS": r.frames / r.total_time if r.total_time else 0})
    df = pd.DataFrame(rows)
    df["Label"] = df["FPS"].map(lambda v: f"{v:,.0f}")
    base = alt.Chart(df).encode(
        x=alt.X("Scope:N", title=None, sort=["Processing only", "End-to-end"], axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Mode:N", sort=["Sequential", "Parallel"]),
    )
    bars = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        y=alt.Y("FPS:Q", title="Frames per second"),
        color=alt.Color("Mode:N", scale=MODE_SCALE, legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Mode", "Scope", alt.Tooltip("FPS:Q", format=",.1f")],
    )
    text = base.mark_text(dy=-7, color=c["text"], fontSize=11).encode(y="FPS:Q", text="Label:N")
    return _finish(bars + text, "Throughput", "Higher is better", theme=theme)


def efficiency_donut(cmp: Comparison, theme: str = "dark") -> alt.TopLevelMixin:
    """Parallel efficiency = speedup / workers. Remainder = lost to overhead and idle workers."""
    c = _ct(theme)
    eff = cmp.efficiency or 0.0
    shown = max(0.0, min(eff, 100.0))
    df = pd.DataFrame({"Part": ["Used", "Overhead / idle"], "Percent": [shown, 100 - shown]})
    arc = alt.Chart(df).mark_arc(innerRadius=62, outerRadius=98).encode(
        theta=alt.Theta("Percent:Q", stack=True),
        color=alt.Color(
            "Part:N",
            scale=alt.Scale(domain=["Used", "Overhead / idle"], range=[PAR, c["donut_rest"]]),
            legend=alt.Legend(orient="bottom", title=None),
        ),
        order=alt.Order("Part:N", sort="descending"),
        tooltip=["Part", alt.Tooltip("Percent:Q", format=".1f")],
    )
    center = alt.Chart(pd.DataFrame({"t": [f"{eff:.0f}%"]})).mark_text(
        fontSize=30, fontWeight="bold", color=c["text"]
    ).encode(text="t:N")
    return _finish(arc + center, None, height=H - 42, theme=theme)


def efficiency_heading(cmp: Comparison) -> str:
    """HTML heading shown above the donut, styled like the other chart titles."""
    return (
        f'<div class="ctitle">Parallel efficiency</div>'
        f'<div class="csub">Speedup ÷ {cmp.workers} workers</div>'
    )


def worker_load(par: ProcessingResult, theme: str = "dark") -> alt.TopLevelMixin | None:
    """Busy time per worker process: shows how evenly the batches were balanced."""
    if not par.worker_stats:
        return None
    c = _ct(theme)
    df = pd.DataFrame(par.worker_stats)
    mean = df["busy_time"].mean()
    imbalance = (df["busy_time"].max() / mean - 1) * 100 if mean > 0 else 0.0
    df["Label"] = df.apply(lambda r: f"{int(r['frames'])} fr", axis=1)
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=PAR).encode(
        x=alt.X("worker:N", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("busy_time:Q", title="Busy seconds"),
        tooltip=["worker", "pid", "batches", "frames", alt.Tooltip("busy_time:Q", format=".3f")],
    )
    text = alt.Chart(df).mark_text(dy=-7, color=c["text"], fontSize=11).encode(
        x="worker:N", y="busy_time:Q", text="Label:N"
    )
    rule = alt.Chart(pd.DataFrame({"y": [mean]})).mark_rule(
        strokeDash=[6, 4], color=c["ideal"], strokeWidth=2
    ).encode(y="y:Q")
    return _finish(
        bars + text + rule,
        "Worker load balance",
        f"Dashed line = even share · imbalance {imbalance:.0f}%",
        theme=theme,
    )
