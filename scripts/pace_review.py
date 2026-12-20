#!/usr/bin/env python3
"""Pace / weak-second review for rendered MP4s (Cinetic v3-inspired).

Measures visual change across ~1.4 s sliding windows so reviewers can spot
flat stretches (static layouts, frozen slides) against the busiest passage.

  python3 pace_review.py VIDEO [--out pace.json] [--strip DIR/pace_strip.jpg]
                               [--tail 1.2] [--window 1.4] [--dead 2.0]

Requires FFmpeg + ffprobe. Uses NumPy when installed; falls back to a pure
stdlib + FFmpeg path otherwise. OpenCV is never required.

Technique harvest (MIT, Leonxlnx/cinetic tempo.py concepts) — reimplemented
here; Cinetic is not vendored. See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Preview long-side (Cinetic uses 192). Keep small for speed and memory.
PREVIEW_LONG = 192
# Sample every 100 ms; compare pictures 200 ms apart (two sample steps).
SAMPLE_DT = 0.10
COMPARE_LAG = 2  # samples: 200 ms when SAMPLE_DT is 0.10
# A pixel "changed" when any channel moves by more than this (8-bit).
CHANGE_THRESH = 16
# Quiet sample: small changed-area fraction (and center region).
QUIET_AREA = 0.035
QUIET_CENTER = 0.085
# Merge a single mild excursion inside an otherwise quiet run.
QUIET_BRIDGE_AREA = 0.065
# Sustained quiet needs this many consecutive quiet samples (~0.9 s at 10 Hz).
QUIET_MIN_SAMPLES = 9
# Dead / static stretch flag (seconds of continuous quiet).
DEFAULT_DEAD_S = 2.0
DEFAULT_WINDOW_S = 1.4
DEFAULT_TAIL_S = 1.2


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def _have_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def probe_packets(path: Path):
    """Return ((w, h), zero-based pts list, duration_seconds).

    Uses presentation timestamps; discards packets flagged for discard so a
    stream-copy trim's preroll does not inflate the frame count.
    """
    r = _sh([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,duration_time,flags:stream=width,height",
        "-of", "json", str(path),
    ], text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(r.stderr or '')[:200]}")
    js = json.loads(r.stdout or "{}")
    streams = js.get("streams") or []
    packets = js.get("packets") or []
    if not streams or not packets:
        raise ValueError("Need a readable video track with packet timestamps.")
    st = streams[0]
    w, h = int(st["width"]), int(st["height"])
    kept = [p for p in packets if "D" not in p.get("flags", "")]
    if not all("pts_time" in p for p in kept):
        raise ValueError("Video needs presentation timestamps on each picture.")
    times = sorted(float(p["pts_time"]) for p in kept)
    if len(times) < 2:
        raise ValueError("Need at least two distinct presentation timestamps.")
    diffs = [b - a for a, b in zip(times, times[1:])]
    if any(d <= 0 for d in diffs):
        raise ValueError("Presentation timestamps must be strictly increasing.")
    last = max(kept, key=lambda p: float(p["pts_time"]))
    med = sorted(diffs)[len(diffs) // 2]
    tail = float(last.get("duration_time") or 0) or med
    t0 = times[0]
    pts = [t - t0 for t in times]
    duration = pts[-1] + tail
    return (w, h), pts, float(duration)


def _preview_size(w, h, long_side=PREVIEW_LONG):
    scale = long_side / max(w, h)
    pw = max(2, int(round(w * scale)))
    ph = max(2, int(round(h * scale)))
    # Even dimensions keep most encoders happy if we re-encode a strip later.
    pw -= pw % 2
    ph -= ph % 2
    return max(2, pw), max(2, ph)


def _measure_change(a: bytes, b: bytes, w: int, h: int, channels: int = 3):
    """Fraction of pixels that changed (full / center / outside). Pure stdlib."""
    if len(a) != len(b) or len(a) != w * h * channels:
        raise ValueError("Frame byte length mismatch.")
    changed = 0
    center = 0
    y0, y1 = h // 4, h - h // 4
    x0, x1 = w // 4, w - w // 4
    center_n = max(1, (y1 - y0) * (x1 - x0))
    n = w * h
    thresh = CHANGE_THRESH
    for y in range(h):
        row = y * w * channels
        for x in range(w):
            i = row + x * channels
            hit = False
            for c in range(channels):
                if abs(a[i + c] - b[i + c]) > thresh:
                    hit = True
                    break
            if hit:
                changed += 1
                if y0 <= y < y1 and x0 <= x < x1:
                    center += 1
    area = changed / n
    core = center / center_n
    outer_n = max(1, n - center_n)
    outer = (changed - center) / outer_n
    return round(area, 5), round(core, 5), round(outer, 5)


def _measure_change_np(one, two):
    import numpy as np
    changed = np.max(np.abs(one.astype(np.int16) - two), axis=-1) > CHANGE_THRESH
    h, w = changed.shape
    inside = changed[h // 4:h - h // 4, w // 4:w - w // 4]
    outer = (changed.sum() - inside.sum()) / max(1, changed.size - inside.size)
    return [round(float(x), 5) for x in (changed.mean(), inside.mean(), outer)]


def _decode_rgb_frames(path: Path, w: int, h: int):
    """Yield RGB frames (bytes or ndarray) in presentation order."""
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "2",
        "-i", str(path), "-map", "0:v:0", "-an",
        "-filter_threads", "1",
        "-vf", f"scale={w}:{h}:flags=area,format=rgb24",
        "-fps_mode", "passthrough",
        "-f", "rawvideo", "-",
    ]
    use_np = _have_numpy()
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            frame_bytes = w * h * 3
            while True:
                buf = proc.stdout.read(frame_bytes)
                if not buf:
                    break
                if len(buf) != frame_bytes:
                    raise ValueError("Unexpected partial decoded frame.")
                if use_np:
                    import numpy as np
                    yield np.frombuffer(buf, dtype=np.uint8).reshape((h, w, 3))
                else:
                    yield buf
            if proc.wait():
                raise RuntimeError("FFmpeg could not decode the full video.")
        finally:
            if proc.poll() is None:
                proc.kill()


def _nearest_index(times, t):
    """Index of the presentation time closest to t (times sorted ascending)."""
    if not times:
        raise ValueError("empty times")
    # Binary search for insertion point, then pick nearer neighbor.
    lo, hi = 0, len(times) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if times[mid] < t:
            lo = mid + 1
        else:
            hi = mid
    i = lo
    if i > 0 and abs(times[i - 1] - t) <= abs(times[i] - t):
        return i - 1
    return i


def sample_motion(path: Path, pts, duration, size):
    """One motion sample every SAMPLE_DT seconds, comparing ~200 ms apart."""
    if (len(pts) < 2 or pts[0] != 0
            or any(b - a <= 0 for a, b in zip(pts, pts[1:]))
            or not math.isfinite(duration) or duration <= pts[-1]):
        raise ValueError("Use increasing zero-based timestamps and full duration.")
    instants = []
    t = 0.0
    while t < duration - 1e-8:
        instants.append(round(t, 10))
        t += SAMPLE_DT
    take = [_nearest_index(pts, x) for x in instants]
    history = deque(maxlen=COMPARE_LAG + 1)
    rows = []
    j = 0
    count = 0
    w, h = size
    use_np = _have_numpy()
    for i, pic in enumerate(_decode_rgb_frames(path, w, h)):
        count += 1
        while j < len(take) and i == take[j]:
            history.append((i, pic))
            if len(history) == COMPARE_LAG + 1:
                old_i, old = history[0]
                if use_np:
                    area, center, outside = _measure_change_np(old, pic)
                else:
                    area, center, outside = _measure_change(old, pic, w, h, 3)
                rows.append({
                    "t": round(float(instants[j]), 1),
                    "frame": i,
                    "previous": old_i,
                    "area": area,
                    "center": center,
                    "outside": outside,
                })
            j += 1
    if count != len(pts) or j != len(take):
        raise ValueError(
            f"Decoded picture count ({count}) differs from timestamp count "
            f"({len(pts)}) or sample schedule incomplete ({j}/{len(take)})."
        )
    return rows


def _passage(body, lo, hi):
    """Window summary. Samples describe [t-0.2, t]; include the earlier frame."""
    return {
        "start": round(body[lo]["t"] - 0.2, 1),
        "end": body[hi - 1]["t"],
        "first": body[lo]["previous"],
        "last": body[hi - 1]["frame"],
        "mean_area": round(sum(body[k]["area"] for k in range(lo, hi)) / (hi - lo), 5),
        "peak_area": round(max(body[k]["area"] for k in range(lo, hi)), 5),
    }


def summarize(rows, duration, *, tail=DEFAULT_TAIL_S, window=DEFAULT_WINDOW_S,
              dead_s=DEFAULT_DEAD_S):
    """Rank quiet windows vs the busiest; flag sustained dead stretches."""
    if not (math.isfinite(duration) and duration > 0 and math.isfinite(tail)
            and 0 <= tail < duration and 0.4 <= window <= 30):
        raise ValueError("Use 0 <= tail < duration and a window from 0.4 to 30 s.")
    body = [r for r in rows if r["t"] < duration - tail - 1e-8]
    if not body:
        raise ValueError("Need more than 200 ms of picture after subtracting the tail.")
    n = len(body)
    area = [r["area"] for r in body]
    center = [r["center"] for r in body]
    outside = [r["outside"] for r in body]

    quiet = [(area[i] < QUIET_AREA and center[i] < QUIET_CENTER) for i in range(n)]
    if n > 2:
        for i in range(1, n - 1):
            if quiet[i - 1] and quiet[i + 1] and area[i] < QUIET_BRIDGE_AREA:
                quiet[i] = True

    # Contiguous quiet runs long enough to matter (~0.9 s of samples).
    spans = []
    i = 0
    while i < n:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < n and quiet[j]:
            j += 1
        if j - i >= QUIET_MIN_SAMPLES:
            spans.append((i, j))
        i = j
    quiet_runs = [_passage(body, a, b) for a, b in sorted(spans, key=lambda x: x[0] - x[1])]

    # Dead stretches: quiet runs whose wall-clock length is >= dead_s.
    dead = []
    for a, b in spans:
        p = _passage(body, a, b)
        if p["end"] - p["start"] + 1e-9 >= dead_s:
            dead.append({**p, "seconds": round(p["end"] - p["start"], 2)})

    # Rank non-overlapping windows by motion cost (lower = weaker).
    width = min(n, max(1, round(10 * window) - 1))
    costs = []
    for i in range(0, n - width + 1):
        chunk_a = area[i:i + width]
        chunk_c = center[i:i + width]
        cost = (0.72 * sum(chunk_a) + 0.28 * sum(chunk_c)) / width
        costs.append(cost)

    edits = []
    order = sorted(range(len(costs)), key=lambda j: (costs[j], j))
    for j in order:
        if all(abs(j - k) >= width + 1 for k in edits):
            edits.append(j)
        if len(edits) == 3:
            break

    strongest_i = max(range(len(costs)), key=lambda j: costs[j]) if costs else 0

    def med(xs):
        s = sorted(xs)
        return round(float(s[len(s) // 2]), 5)

    return {
        "body_seconds": round(duration - tail, 4),
        "tail_ignored": tail,
        "window_seconds": window,
        "dead_threshold_s": dead_s,
        "median_area": med(area),
        "median_center": med(center),
        "median_outside": med(outside),
        "localized_fraction": round(sum(1 for a in area if a < 0.01) / n, 5),
        "broad_fraction": round(sum(1 for a in area if a >= 0.08) / n, 5),
        "quiet_runs": quiet_runs,
        "dead_stretches": dead,
        "inspect": [_passage(body, i, i + width) for i in edits],
        "strongest": _passage(body, strongest_i, strongest_i + width) if costs else None,
    }


def analyze(path, *, tail=DEFAULT_TAIL_S, window=DEFAULT_WINDOW_S, dead_s=DEFAULT_DEAD_S):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    (w, h), pts, dur = probe_packets(path)
    size = _preview_size(w, h)
    rows = sample_motion(path, pts, dur, size)
    report = summarize(rows, dur, tail=tail, window=window, dead_s=dead_s)
    return {
        "file": path.name,
        "seconds": round(dur, 6),
        "preview": list(size),
        "frames": len(pts),
        "backend": "numpy" if _have_numpy() else "stdlib",
        **report,
        "samples": rows,
    }


def format_summary(report) -> str:
    lines = [
        f"{report['file']}  {report['seconds']:.2f}s  "
        f"last {report['tail_ignored']:g}s excluded  backend={report['backend']}",
        f"  median changed area {report['median_area']:.1%}  "
        f"under 1% in {report['localized_fraction']:.1%} of comparisons  "
        f"at least 8% in {report['broad_fraction']:.1%}",
    ]
    dead = report.get("dead_stretches") or []
    if dead:
        lines.append(f"  DEAD (>= {report['dead_threshold_s']:g}s static): "
                     + ", ".join(f"{d['start']:.1f}-{d['end']:.1f}s ({d['seconds']}s)"
                                 for d in dead[:6]))
    else:
        lines.append(f"  DEAD (>= {report['dead_threshold_s']:g}s static): none")
    for note, spans in (
        ("quiet", (report.get("quiet_runs") or [])[:3]),
        ("inspect", (report.get("inspect") or [])[:2]),
        ("compare", [report["strongest"]] if report.get("strongest") else []),
    ):
        for span in spans:
            if not span:
                continue
            lines.append(
                f"  {note:7} {span['start']:5.1f}-{span['end']:5.1f}s  "
                f"frames {span['first']}-{span['last']}  mean {span['mean_area']:.1%}"
            )
    lines.append("Inspect flagged shots muted. A cue to look is not a quality score.")
    return "\n".join(lines)


def write_contact_strip(path: Path, report: dict, out: Path, tile_w: int = 270):
    """Optional side-by-side: weakest inspect windows vs strongest window."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    weak = (report.get("inspect") or [])[:2]
    strong = report.get("strongest")
    picks = []
    for label, span in [("weak", s) for s in weak] + ([("strong", strong)] if strong else []):
        if not span:
            continue
        mid_t = (span["start"] + span["end"]) / 2.0
        picks.append((label, mid_t, span))
    if not picks:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="pace_strip_"))
    try:
        files = []
        for i, (label, t, span) in enumerate(picks):
            f = tmp / f"{i:02d}.jpg"
            text = f"{label} {span['start']:.1f}-{span['end']:.1f}s"
            # Escape drawtext specials lightly.
            safe = text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
            vf = (f"scale={tile_w}:-2,"
                  f"drawtext=text='{safe}':x=8:y=8:fontsize=16:"
                  f"fontcolor=white:box=1:boxcolor=black@0.65")
            r = _sh([
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{max(0.0, t):.3f}", "-i", str(path),
                "-frames:v", "1", "-vf", vf, str(f),
            ])
            if r.returncode == 0 and f.exists():
                files.append(f)
        if not files:
            return None
        cols = len(files)
        r = _sh([
            "ffmpeg", "-y", "-v", "error",
            "-framerate", "1", "-i", str(tmp / "%02d.jpg"),
            "-vf", f"tile={cols}x1:padding=8:margin=8:color=0x111111",
            "-frames:v", "1", "-q:v", "3", str(out),
        ])
        if r.returncode != 0 or not out.exists():
            return None
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, help="Write JSON report (new .json path)")
    ap.add_argument("--strip", type=Path,
                    help="Optional weak-vs-strong contact strip (jpg/png)")
    ap.add_argument("--tail", type=float, default=DEFAULT_TAIL_S,
                    help="Exclude final logo hold in seconds (default 1.2)")
    ap.add_argument("--window", type=float, default=DEFAULT_WINDOW_S,
                    help="Review window length in seconds (default 1.4)")
    ap.add_argument("--dead", type=float, default=DEFAULT_DEAD_S,
                    help="Flag quiet runs at least this long (default 2.0)")
    a = ap.parse_args(argv)
    if a.out and a.out.suffix.lower() != ".json":
        ap.error("--out must be a .json path")
    data = []
    for file in a.files:
        r = analyze(file, tail=a.tail, window=a.window, dead_s=a.dead)
        data.append(r)
        print(format_summary(r))
        if a.strip and len(a.files) == 1:
            strip = write_contact_strip(file, r, a.strip)
            if strip:
                print(f"  strip -> {strip}")
            else:
                print("  strip -> (skipped; could not extract frames)")
    if a.out:
        if a.out.exists():
            ap.error(f"--out already exists: {a.out}")
        a.out.write_text(json.dumps(data if len(data) > 1 else data[0], indent=2,
                                    allow_nan=False) + "\n")
        print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
