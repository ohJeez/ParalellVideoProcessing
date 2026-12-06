# Parallel Video Studio

Premiere-style front end + processing core for **Parallel Video Processing and Rendering
Optimization Using Multiprocessing** (Parallel Computing, Group Two).

## Run
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
python -m pytest tests -q                              # optional: 12 tests
```

## How to use (one-screen workspace, no scrolling)
```
+----------+-----------------------------------------+--------------------+
| MEDIA    | PROGRAM MONITOR                         | EFFECTS            |
| drag &   | [Source|Effect preview|Output|Perform.] | Gaussian/Gray/Canny|
| drop +   |                                         | Compare/Par/Seq    |
| info     |                                         | Workers  Batch     |
|          |                                         | [Apply]   [Save]   |
+----------+-----------------------------------------+--------------------+
| TIMELINE  ruler + filmstrip + playhead + In/Out  |  step/mark buttons   |
+-------------------------------------------------------------------------+
```
1. **Media** - drag & drop a video (MP4/AVI/MOV/MKV/WEBM). Properties appear below the drop zone.
2. **Timeline** - move the playhead, `-1f / +1f`, **Mark In / Mark Out** or the In/Out slider. Only that range is processed.
3. **Program Monitor** - *Source* (frame at playhead), *Effect preview* (live before/after), *Output* (rendered video), *Performance* (speedup, efficiency, breakdown, worker load).
4. **Effects** - pick Gaussian Blur, Grayscale or Canny, tune it, choose Compare / Parallel / Sequential, then **Apply**.
5. **Save** - downloads the processed MP4 (a copy is also written to `outputs/`).

## Project layout
```
app.py                       Streamlit UI (panels, state, wiring)
ui/styles.py, ui/timeline.py Dark theme, filmstrip/ruler/playhead renderer
core/filters.py              apply_filter() - the ONE operation both approaches call
core/video_io.py             probe, frame iteration, thumbnails
core/frame_merger.py         FrameMerger (reorder buffer) + VideoEncoder   <- Jees's module
core/sequential_processor.py process_sequential()
core/parallel_processor.py   process_parallel()   (multiprocessing.Pool, spawn)
core/metrics.py              speedup, efficiency, improvement
core/results.py              ProcessingResult dataclass
tests/test_core.py
```

## Integration contract (what the UI calls)
```python
process_sequential(video_path, spec: FilterSpec, out_path, start_frame=0, end_frame=None,
                   progress=None, verify=True) -> ProcessingResult
process_parallel(video_path, spec: FilterSpec, out_path, workers=4, batch_size=None,
                 start_frame=0, end_frame=None, progress=None, verify=True,
                 memory_budget_mb=256) -> ProcessingResult
# progress(done_frames, total_frames, stage)   stage in {"processing", "encoding"}
# end_frame is exclusive. A teammate can replace either function; keep signature + result fields.
```
`ProcessingResult` fields: `mode, operation, output_path, frames, fps, width, height, workers,
batch_size, startup_time, decode_time, process_time, render_time, encode_time, total_time,
order_digest, codec, warnings, worker_stats`.

## Frame ordering, merging and encoding (core/frame_merger.py)
* Workers return batches in **any** order, each tagged with its first frame index.
* `FrameMerger.add_batch(start, frames)` buffers a batch and rejects duplicates and overlaps.
* `write_ready()` releases only the **contiguous** frames from the next expected index to the encoder.
* `finish()` raises `FrameOrderError` if any frame is missing, then finalises the file.
* `VideoEncoder` writes frames, then one ffmpeg pass makes browser-playable **H.264** and muxes the
  original audio for the processed range (falls back to MPEG-4 without audio if ffmpeg is unavailable).
* Every written frame feeds a running CRC (`order_digest`). Equal digests for sequential and parallel
  prove both videos contain identical frames in identical order; the UI shows this as a badge.

## Timing methodology
* `process_time` = filter computation only. Sequential: summed around each `apply_filter` call.
  Parallel: pool wall-clock from submitting a segment's batches until the last result arrives
  (includes inter-process transfer overhead - that is a real cost of multiprocessing).
* Decode, render/merge, H.264 encode and worker start-up are reported **separately**.
* Speedup = T_seq / T_par; Efficiency = Speedup / workers x 100; Improvement = (T_seq - T_par) / T_seq x 100,
  all from `process_time`. End-to-end speedup (using `total_time`) is shown separately.
* OpenCV's own threading is set to 1 in the sequential run and in every worker, so "sequential" is truly
  single-core and the parallel gain comes from processes only.
* Memory is bounded: the video is handled in segments of at most `memory_budget_mb` of raw frames.
* Small/short clips can show speedup < 1 (start-up + data transfer dominate). Use longer or higher-resolution
  clips, heavier filters (Gaussian with large kernel) and more cores for meaningful results.
