"""Sequential-vs-parallel comparison charts for the Performance window (Altair).

Every function takes the measured ProcessingResult objects and returns a finished chart.
Nothing here invents data: all numbers come from the real timings of the run.
"""
from __future__ import annotations

import altair as alt
import pandas as pd

from core.metrics import Comparison
from core.results import ProcessingResult

SEQ, PAR = "#8a93a6", "#2d8cff"
IDEAL, WARN, TEXT, MUTED = "#ffb454", "#ff6b6b", "#e4e4e8", "#9a9aa3"
PHASES = {"Start-up": "#ffb454", "Decode": "#8a6cff", "Processing": "#2d8cff",
          "Render / merge": "#4dd0e1", "H.264 encode": "#3ddc97"}
MODE_SCALE = alt.Scale(domain=["Sequential", "Parallel"], range=[SEQ, PAR])
H = 240


def _title(text: str, sub: str = "", anchor: str = "start") -> alt.TitleParams:
    return alt.TitleParams(text, subtitle=[sub] if sub else [], anchor=anchor, fontSize=13, color=TEXT,
                           subtitleFontSize=11, subtitleColor=MUTED, offset=8)


def _finish(chart: alt.TopLevelMixin, title: str | None, sub: str = "", height: int = H,
            anchor: str = "start") -> alt.TopLevelMixin:
    if title is None:  # heading is drawn by Streamlit instead (Vega drops titles on axis-less arc charts)
        return chart.properties(height=height).configure_view(stroke=None)
    return chart.properties(title=_title(title, sub, anchor), height=height).configure_view(stroke=None)


def phase_breakdown(runs: dict[str, ProcessingResult]) -> alt.TopLevelMixin:
    """Stacked horizontal bars: where the wall-clock time of each approach went."""
    rows = []
    for mode, r in runs.items():
        parts = [("Start-up", r.startup_time), ("Decode", r.decode_time), ("Processing", r.process_time),
                 ("Render / merge", r.render_time), ("H.264 encode", r.encode_time)]
        for i, (phase, sec) in enumerate(parts):
            rows.append({"Mode": mode.title(), "Phase": phase, "Seconds": sec, "Order": i})
    df = pd.DataFrame(rows)
    totals = df.groupby("Mode", as_index=False)["Seconds"].sum()
    totals["Label"] = totals["Seconds"].map(lambda v: f"{v:.2f} s")
    bars = alt.Chart(df).mark_bar(height=34).encode(
        y=alt.Y("Mode:N", title=None, sort=["Sequential", "Parallel"]),
        x=alt.X("sum(Seconds):Q", title="Seconds"),
        color=alt.Color("Phase:N", scale=alt.Scale(domain=list(PHASES), range=list(PHASES.values())),
                        legend=alt.Legend(orient="bottom", title=None, columns=3)),
        order=alt.Order("Order:Q"),
        tooltip=["Mode", "Phase", alt.Tooltip("Seconds:Q", format=".3f")])
    labels = alt.Chart(totals).mark_text(align="left", dx=5, color=TEXT, fontSize=12).encode(
        y=alt.Y("Mode:N", sort=["Sequential", "Parallel"]), x="Seconds:Q", text="Label:N")
    return _finish(bars + labels, "Time breakdown by phase", "Where each approach spent its time")


def processing_vs_ideal(seq: ProcessingResult, par: ProcessingResult) -> alt.TopLevelMixin:
    """Filter-compute time, with the ideal (perfectly linear) parallel time as a reference line."""
    ideal = seq.process_time / max(par.workers, 1)
    df = pd.DataFrame({"Mode": ["Sequential", "Parallel"], "Seconds": [seq.process_time, par.process_time]})
    df["Label"] = df["Seconds"].map(lambda v: f"{v:.2f} s")
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=70).encode(
        x=alt.X("Mode:N", title=None, sort=["Sequential", "Parallel"], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Seconds:Q", title="Seconds (processing only)"),
        color=alt.Color("Mode:N", scale=MODE_SCALE, legend=None))
    text = alt.Chart(df).mark_text(dy=-8, color=TEXT, fontSize=13, fontWeight="bold").encode(
        x=alt.X("Mode:N", sort=["Sequential", "Parallel"]), y="Seconds:Q", text="Label:N")
    rule = alt.Chart(pd.DataFrame({"y": [ideal]})).mark_rule(strokeDash=[6, 4], color=IDEAL, strokeWidth=2).encode(y="y:Q")
    note = alt.Chart(pd.DataFrame({"y": [ideal], "t": [f"ideal with {par.workers} workers: {ideal:.2f} s"]})).mark_text(
        align="left", baseline="bottom", dx=6, dy=-4, color=IDEAL, fontSize=11).encode(
        x=alt.value(0), y="y:Q", text="t:N")
    return _finish(bars + text + rule + note, "Processing time", "Lower is better")


def speedup_vs_ideal(cmp: Comparison) -> alt.TopLevelMixin:
    """Achieved speedup against the theoretical maximum (= number of workers)."""
    ideal_label = f"Ideal ({cmp.workers} workers)"
    df = pd.DataFrame({"Kind": ["Achieved", ideal_label], "Speedup": [cmp.speedup or 0.0, float(cmp.workers)]})
    df["Label"] = df["Speedup"].map(lambda v: f"{v:.2f}×")
    scale = alt.Scale(domain=["Achieved", ideal_label], range=[PAR, "#3b3b46"])
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=70).encode(
        x=alt.X("Kind:N", title=None, sort=["Achieved", ideal_label], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Speedup:Q", title="Speedup (× faster)"),
        color=alt.Color("Kind:N", scale=scale, legend=None))
    text = alt.Chart(df).mark_text(dy=-8, color=TEXT, fontSize=13, fontWeight="bold").encode(
        x=alt.X("Kind:N", sort=["Achieved", ideal_label]), y="Speedup:Q", text="Label:N")
    rule = alt.Chart(pd.DataFrame({"y": [1.0]})).mark_rule(strokeDash=[4, 4], color=WARN, strokeWidth=2).encode(y="y:Q")
    note = alt.Chart(pd.DataFrame({"y": [1.0], "t": ["break-even (1×)"]})).mark_text(
        align="left", baseline="bottom", dx=6, dy=-4, color=WARN, fontSize=11).encode(x=alt.value(0), y="y:Q", text="t:N")
    return _finish(bars + text + rule + note, "Speedup vs ideal", "Sequential time ÷ parallel time")


def throughput(runs: dict[str, ProcessingResult]) -> alt.TopLevelMixin:
    """Frames per second, for the filter step alone and for the whole pipeline."""
    rows = []
    for mode, r in runs.items():
        rows.append({"Mode": mode.title(), "Scope": "Processing only", "FPS": r.frames / r.process_time if r.process_time else 0})
        rows.append({"Mode": mode.title(), "Scope": "End-to-end", "FPS": r.frames / r.total_time if r.total_time else 0})
    df = pd.DataFrame(rows)
    df["Label"] = df["FPS"].map(lambda v: f"{v:,.0f}")
    base = alt.Chart(df).encode(
        x=alt.X("Scope:N", title=None, sort=["Processing only", "End-to-end"], axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Mode:N", sort=["Sequential", "Parallel"]))
    bars = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        y=alt.Y("FPS:Q", title="Frames per second"),
        color=alt.Color("Mode:N", scale=MODE_SCALE, legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Mode", "Scope", alt.Tooltip("FPS:Q", format=",.1f")])
    text = base.mark_text(dy=-7, color=TEXT, fontSize=11).encode(y="FPS:Q", text="Label:N")
    return _finish(bars + text, "Throughput", "Higher is better")


def efficiency_donut(cmp: Comparison) -> alt.TopLevelMixin:
    """Parallel efficiency = speedup / workers. Remainder = lost to overhead and idle workers."""
    eff = cmp.efficiency or 0.0
    shown = max(0.0, min(eff, 100.0))
    df = pd.DataFrame({"Part": ["Used", "Lost to overhead / idle"], "Percent": [shown, 100 - shown]})
    arc = alt.Chart(df).mark_arc(innerRadius=62, outerRadius=98).encode(
        theta=alt.Theta("Percent:Q", stack=True),
        color=alt.Color("Part:N", scale=alt.Scale(domain=["Used", "Lost to overhead / idle"], range=[PAR, "#33333c"]),
                        legend=alt.Legend(orient="bottom", title=None)),
        order=alt.Order("Part:N", sort="descending"),
        tooltip=["Part", alt.Tooltip("Percent:Q", format=".1f")])
    center = alt.Chart(pd.DataFrame({"t": [f"{eff:.0f}%"]})).mark_text(fontSize=30, fontWeight="bold", color=TEXT).encode(text="t:N")
    return _finish(arc + center, None, height=H - 42)  # heading above takes the missing 42px


def efficiency_heading(cmp: Comparison) -> str:
    """HTML heading shown above the donut, styled like the other chart titles."""
    return (f'<div class="ctitle">Parallel efficiency</div>'
            f'<div class="csub">Speedup ÷ {cmp.workers} workers</div>')


def worker_load(par: ProcessingResult) -> alt.TopLevelMixin | None:
    """Busy time per worker process: shows how evenly the batches were balanced."""
    if not par.worker_stats:
        return None
    df = pd.DataFrame(par.worker_stats)
    mean = df["busy_time"].mean()
    imbalance = (df["busy_time"].max() / mean - 1) * 100 if mean > 0 else 0.0
    df["Label"] = df.apply(lambda r: f"{int(r['frames'])} fr", axis=1)
    bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=PAR).encode(
        x=alt.X("worker:N", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("busy_time:Q", title="Busy seconds"),
        tooltip=["worker", "pid", "batches", "frames", alt.Tooltip("busy_time:Q", format=".3f")])
    text = alt.Chart(df).mark_text(dy=-7, color=TEXT, fontSize=11).encode(x="worker:N", y="busy_time:Q", text="Label:N")
    rule = alt.Chart(pd.DataFrame({"y": [mean]})).mark_rule(strokeDash=[6, 4], color=IDEAL, strokeWidth=2).encode(y="y:Q")
    return _finish(bars + text + rule, "Worker load balance",
                   f"Dashed line = even share · imbalance {imbalance:.0f}%")