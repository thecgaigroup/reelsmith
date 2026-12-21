#!/usr/bin/env python3
"""Smart-GOP cutting, VFR guards, and delivery QA helpers (technique harvest).

  # Plan a keyframe-aware cut (no write):
  python3 clip_cut_qa.py plan VIDEO --start 10 --end 25 [--json]

  # Cut with VFR guard (stream-copy when safe; re-encode when VFR / forced):
  python3 clip_cut_qa.py cut VIDEO --start 10 --end 25 -o clip.mp4
      [--vfr-guard average|sampled|off] [--accurate] [--compact-json]

  # SSIM/PSNR picture compare + optional expected-change spans:
  python3 clip_cut_qa.py compare OUTPUT REFERENCE
      [--expect-changed START-END ...] [--ssim-warn 0.98] [--json]

  # Broadcast luma/chroma legal-range check (BT.709 / EBU R 103):
  python3 clip_cut_qa.py levels VIDEO [--standard bt709|ebu-r103]
      [--tolerance 1.0] [--json] [--compact-json]

Requires FFmpeg + ffprobe. Stdlib only (NumPy unused).

Technique harvest (MIT, kajisho5/ffmpeg-skill) — smart-GOP planning, VFR guard,
SSIM/PSNR compare, and legal-range concepts restated here; upstream is not
vendored. See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

COMPARE_SSIM_WARN = 0.98
LEGAL_RANGES = {
    "bt709": {
        "y": (16, 235), "c": (16, 240),
        "reference": "ITU-R BT.709 nominal: luma 16-235, chroma 16-240 (8-bit)",
    },
    "ebu-r103": {
        "y": (14, 241), "c": (5, 251),
        "reference": "EBU R 103 tolerance: luma ~-1%..103% (8-bit 14-241), chroma to RGB -5%..105%",
    },
}
_SSIM_SUMMARY = re.compile(r"SSIM [A-Za-z]:[0-9.]+ .*All:([0-9.]+)")
_PSNR_SUMMARY = re.compile(r"PSNR [a-z]:\S+ .*average:(\S+)")
_SSIM_FRAME = re.compile(r"n:(\d+) .*All:([0-9.]+)")


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def finite_or_none(value):
    """Map non-finite floats (inf/NaN) and their string forms to None for strict JSON."""
    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip().lower()
        if raw in ("inf", "+inf", "-inf", "infinity", "+infinity", "-infinity", "nan"):
            return None
        try:
            value = float(raw)
        except ValueError:
            return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def dumps_json(doc, indent=2):
    """Strict RFC-8259 JSON (rejects NaN/Infinity)."""
    return json.dumps(doc, indent=indent, allow_nan=False)


def probe_video(path):
    """Compact video/audio probe used by cut/QA helpers."""
    r = _sh([
        "ffprobe", "-v", "error",
        "-show_entries",
        "stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,"
        "pix_fmt,profile,field_order,has_b_frames,color_range,color_space,"
        "color_transfer,color_primaries,start_time,duration:format=duration,size",
        "-of", "json", str(path),
    ], timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(r.stderr or '')[:200]}")
    js = json.loads(r.stdout or "{}")
    streams = js.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = js.get("format") or {}
    duration = float((video or {}).get("duration") or fmt.get("duration") or 0)
    r_rate = _fraction((video or {}).get("r_frame_rate"))
    a_rate = _fraction((video or {}).get("avg_frame_rate"))
    vfr_suspected = False
    if r_rate and a_rate and r_rate > 0 and a_rate > 0:
        # average-rate heuristic: >1% divergence → suspected VFR
        vfr_suspected = abs(float(r_rate) - float(a_rate)) / float(r_rate) > 0.01
    return {
        "file": str(path),
        "duration": duration,
        "bytes": int(fmt.get("size") or 0),
        "video": video,
        "audio": audio,
        "r_frame_rate": str((video or {}).get("r_frame_rate") or ""),
        "avg_frame_rate": str((video or {}).get("avg_frame_rate") or ""),
        "fps": float(r_rate) if r_rate else 0.0,
        "vfr_suspected": vfr_suspected,
    }


def _fraction(raw):
    try:
        q = Fraction(str(raw or ""))
    except (ValueError, ZeroDivisionError):
        return None
    return q if q > 0 else None


def compact_probe(meta):
    v = meta.get("video") or {}
    a = meta.get("audio") or {}
    return {
        "duration": round(float(meta.get("duration") or 0), 3),
        "w": v.get("width"), "h": v.get("height"),
        "fps": round(float(meta.get("fps") or 0), 3),
        "vcodec": v.get("codec_name"),
        "acodec": a.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "vfr_suspected": bool(meta.get("vfr_suspected")),
    }


def measure_frame_timing(path, duration=None, max_packets=400):
    """Sample packet PTS deltas; classify as sampled_cfr / vfr / inconclusive.

    Lighter than ffmpeg-skill's multi-window sampler: one packet probe near the
    head of the file is enough to catch phone-cam VFR before a stream-copy cut.
    """
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,flags",
        "-read_intervals", "%+#{}".format(max_packets),
        "-of", "json", str(path),
    ], timeout=90)
    if r.returncode != 0:
        return {"measured": "inconclusive", "packets": 0, "method": "sampled"}
    try:
        packets = json.loads(r.stdout or "{}").get("packets") or []
    except json.JSONDecodeError:
        return {"measured": "inconclusive", "packets": 0, "method": "sampled"}
    pts = []
    for p in packets:
        t = p.get("pts_time")
        if t is None:
            continue
        try:
            pts.append(float(t))
        except (TypeError, ValueError):
            continue
    pts = sorted(set(pts))
    if len(pts) < 8:
        return {"measured": "inconclusive", "packets": len(pts), "method": "sampled"}
    deltas = [b - a for a, b in zip(pts, pts[1:]) if b > a]
    if len(deltas) < 6:
        return {"measured": "inconclusive", "packets": len(pts), "method": "sampled"}
    med = sorted(deltas)[len(deltas) // 2]
    if med <= 0:
        return {"measured": "inconclusive", "packets": len(pts), "method": "sampled"}
    # Allow one tick (~1 ms) or 2% of the median frame duration.
    tol = max(0.001, med * 0.02)
    steady = all(abs(d - med) <= tol for d in deltas)
    return {
        "measured": "sampled_cfr" if steady else "vfr",
        "packets": len(pts),
        "median_delta": round(med, 6),
        "max_delta": round(max(deltas), 6),
        "min_delta": round(min(deltas), 6),
        "method": "sampled",
        "duration": duration,
    }


def vfr_guard(meta, mode="average", path=None):
    """Decide whether a stream-copy cut is safe.

    Returns {force_accurate, reason, check}.
    mode: average | sampled | off
    """
    mode = (mode or "average").lower()
    check = {
        "guard": mode,
        "vfr_suspected": bool(meta.get("vfr_suspected")),
        "r_frame_rate": meta.get("r_frame_rate"),
        "avg_frame_rate": meta.get("avg_frame_rate"),
    }
    if mode == "off":
        check["measured"] = "skipped"
        return {"force_accurate": False, "reason": None, "check": check}
    if mode == "average":
        if meta.get("vfr_suspected"):
            check["measured"] = "average_vfr"
            return {
                "force_accurate": True,
                "reason": "nominal and average frame rates differ (>1%); lossless VFR cuts are unreliable",
                "check": check,
            }
        check["measured"] = "average_cfr"
        return {"force_accurate": False, "reason": None, "check": check}
    # sampled
    timing = measure_frame_timing(path or meta.get("file"), duration=meta.get("duration"))
    check.update(timing)
    if timing["measured"] == "sampled_cfr":
        return {"force_accurate": False, "reason": None, "check": check}
    reason = ("sampled frame timing is variable" if timing["measured"] == "vfr"
              else "frame timing could not be measured")
    return {"force_accurate": True, "reason": reason, "check": check}


def list_keyframes(path, start=0.0, end=None):
    """Return presentation times of keyframes in [start, end)."""
    interval = f"{start}%" + (f"{end}" if end is not None else "")
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,flags",
        "-read_intervals", interval,
        "-of", "json", str(path),
    ], timeout=120)
    if r.returncode != 0:
        return []
    try:
        packets = json.loads(r.stdout or "{}").get("packets") or []
    except json.JSONDecodeError:
        return []
    keys = []
    for p in packets:
        flags = str(p.get("flags") or "")
        if "K" not in flags:
            continue
        try:
            t = float(p["pts_time"])
        except (KeyError, TypeError, ValueError):
            continue
        if t + 1e-6 < start:
            continue
        if end is not None and t >= end - 1e-6:
            continue
        keys.append(t)
    return sorted(set(keys))


def plan_smart_gop(start, end, keyframes, fps=None):
    """Plan head(reencode) / copy / tail(reencode) parts for a closed-GOP cut.

    Pure function: keyframes are absolute presentation times inside the source.
    A segment with no interior keyframe is a single re-encode part.
    """
    start, end = float(start), float(end)
    if end <= start:
        raise ValueError("end must be after start")
    keys = sorted(k for k in keyframes if start - 1e-6 <= k < end - 1e-6)
    frame = (1.0 / float(fps)) if fps and fps > 0 else 0.04
    if not keys:
        return [{"kind": "reencode", "start": start, "end": end,
                 "reason": "no_keyframe_in_span"}]
    k1 = keys[0]
    # Copy runs from first keyframe to the last keyframe that still leaves a
    # closed GOP before `end` (stop before the open tail).
    copy_keys = [k for k in keys if k >= k1 - 1e-9]
    if len(copy_keys) >= 2:
        # Stop copy at the last keyframe that is still before end (exclusive of a
        # partial final GOP). Prefer the second-to-last when the last keyframe is
        # too close to end to form a whole trailing GOP.
        k2 = copy_keys[-1]
        if end - k2 < frame:
            k2 = copy_keys[-2] if len(copy_keys) >= 2 else k1
    else:
        k2 = None
    parts = []
    if k1 > start + 1e-6:
        parts.append({"kind": "reencode", "start": start, "end": k1, "reason": "partial_head_gop"})
    if k2 is not None and k2 > k1 + 1e-6:
        parts.append({"kind": "copy", "start": k1, "end": k2})
        if end > k2 + 1e-6:
            parts.append({"kind": "reencode", "start": k2, "end": end, "reason": "partial_tail_gop"})
    else:
        # Only one usable keyframe: copy from it if it lands on start, else reencode all.
        if abs(k1 - start) <= 1e-3 and end - k1 > frame:
            parts.append({"kind": "copy", "start": k1, "end": end})
        else:
            parts = [{"kind": "reencode", "start": start, "end": end, "reason": "single_keyframe_span"}]
    return parts


def cut_segment(video, start, end, output, accurate=False, vfr_mode="average", crf=18):
    """Cut [start, end) with VFR guard + optional accurate re-encode.

    Smart-GOP full hybrid mux is planned (see plan) but the execute path keeps
    Reelsmith's existing single-command cut: stream-copy when safe, otherwise a
    frame-accurate re-encode. The plan is returned for callers/tests.
    """
    video = Path(video)
    output = Path(output)
    meta = probe_video(video)
    guard = vfr_guard(meta, mode=vfr_mode, path=video)
    force = bool(accurate) or guard["force_accurate"]
    keys = list_keyframes(video, start=max(0.0, start - 2.0), end=end + 2.0)
    plan = plan_smart_gop(start, end, keys, fps=meta.get("fps"))
    duration = end - start
    output.parent.mkdir(parents=True, exist_ok=True)
    if force:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{start:.3f}", "-i", str(video),
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(output),
        ]
        mode = "accurate"
    else:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{start:.3f}", "-i", str(video),
            "-t", f"{duration:.3f}",
            "-c", "copy",
            str(output),
        ]
        mode = "copy"
    r = _sh(cmd, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg cut failed: {(r.stderr or '')[:400]}")
    out_meta = probe_video(output)
    return {
        "status": "ok",
        "mode": mode,
        "requested_start": start,
        "requested_end": end,
        "requested_duration": round(duration, 3),
        "output": str(output),
        "output_duration": round(float(out_meta.get("duration") or 0), 3),
        "vfr_check": guard["check"],
        "vfr_reason": guard["reason"],
        "plan": plan,
        "probe": compact_probe(out_meta),
    }


def compare_pictures(path, reference):
    """SSIM (mean + worst frame) and PSNR (mean) of path vs reference.

    `psnr` is always JSON-safe: identical clips often report `inf` from ffmpeg;
    those values become `None` (`null`) so `--json` / `--compact-json` stay
    RFC-8259 compliant. Per-frame SSIM is returned as `frame_ssim`
    `[{frame, ssim}, ...]` (0-based frame index) for span-local QA.
    """
    with tempfile.TemporaryDirectory(prefix="reelsmith_ssim_") as tmp:
        stats = Path(tmp) / "ssim.log"
        # Pair by frame index (setpts=N), not timestamps — avoids VFR mismatch.
        graph = (
            "[0:v:0]settb=1/1000,setpts=N,format=yuv444p,split[a0][a1];"
            "[1:v:0]settb=1/1000,setpts=N,format=yuv444p,split[b0][b1];"
            f"[a0][b0]ssim=shortest=1:stats_file={stats};[a1][b1]psnr=shortest=1"
        )
        r = _sh([
            "ffmpeg", "-hide_banner", "-nostdin",
            "-i", str(path), "-i", str(reference),
            "-filter_complex", graph, "-f", "null", "-",
        ], timeout=300)
        if r.returncode != 0:
            return None
        ssim_m = _SSIM_SUMMARY.search(r.stderr or "")
        psnr_m = _PSNR_SUMMARY.search(r.stderr or "")
        frames = []
        try:
            for line in stats.read_text(encoding="utf-8", errors="replace").splitlines():
                m = _SSIM_FRAME.search(line)
                if m:
                    frames.append((int(m.group(1)), float(m.group(2))))
        except OSError:
            frames = []
        if not ssim_m or not frames:
            return None
        worst = min(frames, key=lambda f: f[1])
        mean_psnr = finite_or_none(psnr_m.group(1) if psnr_m else None)
        # ffmpeg stats `n` is 1-based; expose 0-based frame index for span math.
        frame_ssim = [{"frame": n - 1, "ssim": score} for n, score in frames]
        return {
            "ssim": float(ssim_m.group(1)),
            "worst_ssim": worst[1],
            "worst_frame": worst[0] - 1,
            "frames": len(frames),
            "psnr": mean_psnr,
            "frame_ssim": frame_ssim,
        }


def parse_changed_span(raw):
    """Parse START-END into (start, end) seconds."""
    raw = str(raw).strip()
    if "-" not in raw:
        raise ValueError(f"expected START-END, got {raw!r}")
    a, b = raw.rsplit("-", 1)
    start, end = float(a), float(b)
    if end < start or start < 0:
        raise ValueError(f"invalid span {raw!r}")
    return start, end


def span_frame_scores(frame_ssim, start, end, rate):
    """Return SSIM scores whose frame time falls in [start, end)."""
    if rate <= 0:
        return []
    scores = []
    for row in frame_ssim or []:
        t = float(row["frame"]) / rate
        if start - 1e-9 <= t < end - 1e-9:
            scores.append(float(row["ssim"]))
    return scores


def changed_span_qa(path, reference, expect_changed=None, ssim_warn=COMPARE_SSIM_WARN,
                    fps=None):
    """Compare pictures and score whether declared change spans look changed.

    Without expect_changed: PASS when mean SSIM >= warn (near-identical), else WARN.
    With expect_changed: each span must show a localized SSIM dip (min SSIM over
    frames whose presentation time falls in [start, end) is below `ssim_warn`).
    A global change outside the named span does not satisfy the span.
    """
    cmp = compare_pictures(path, reference)
    if cmp is None:
        return {"status": "error", "message": "SSIM/PSNR compare failed"}
    issues = []
    spans = []
    if expect_changed:
        rate = float(fps) if fps else 0.0
        if rate <= 0:
            # Fall back to probe.
            meta = probe_video(path)
            rate = float(meta.get("fps") or 30.0)
        frame_ssim = cmp.get("frame_ssim") or []
        for raw in expect_changed:
            start, end = parse_changed_span(raw)
            local = span_frame_scores(frame_ssim, start, end, rate)
            if not local:
                ok = False
                span_worst = None
                issues.append(
                    f"expected change in {start:.2f}-{end:.2f}s but no frames "
                    f"were scored inside that span"
                )
            else:
                span_worst = min(local)
                ok = span_worst < ssim_warn
                if not ok:
                    issues.append(
                        f"expected change in {start:.2f}-{end:.2f}s but pictures stay "
                        f"near-identical there (span worst SSIM {span_worst:.4f} ≥ {ssim_warn})"
                    )
            spans.append({
                "start": start, "end": end,
                "frames_in_span": len(local),
                "worst_ssim_in_span": span_worst,
                "worst_frame_in_span": span_worst is not None and span_worst < ssim_warn,
                "ok": ok,
            })
        status = "fail" if issues else "pass"
    else:
        status = "pass" if cmp["ssim"] >= ssim_warn else "review"
        if status == "review":
            issues.append(
                f"mean SSIM {cmp['ssim']:.4f} < {ssim_warn} (visible difference likely)"
            )
    # Drop dense per-frame series from the top-level compare echo (still used above).
    compare_out = {k: v for k, v in cmp.items() if k != "frame_ssim"}
    return {
        "status": status,
        "compare": compare_out,
        "ssim_warn": ssim_warn,
        "expect_changed": spans,
        "issues": issues,
    }


def legal_limits(standard="bt709"):
    if standard not in LEGAL_RANGES:
        raise ValueError(f"unknown standard {standard!r}; choose from {', '.join(LEGAL_RANGES)}")
    return LEGAL_RANGES[standard]


def measure_broadcast_levels(path, standard="bt709", sample_frames=120):
    """Estimate out-of-range luma/chroma share via signalstats on a short decode.

    Uses YMIN/YMAX/UMIN/UMAX/VMIN/VMAX + BRNG. Reports the share of sampled
    frames that excursion outside the legal code range (not a per-sample mask
    like ffmpeg-skill's full lutyuv pass — good enough as a delivery WARN/FAIL
    without a second full-file decode).
    """
    spec = legal_limits(standard)
    y_lo, y_hi = spec["y"]
    c_lo, c_hi = spec["c"]
    # signalstats metadata to stdout via -f null; limit frames for speed.
    vf = f"signalstats=stat=brng,metadata=print:file=-"
    r = _sh([
        "ffmpeg", "-hide_banner", "-nostdin", "-i", str(path),
        "-an", "-vf", vf, "-frames:v", str(int(sample_frames)),
        "-f", "null", "-",
    ], timeout=180)
    text = (r.stdout or "") + "\n" + (r.stderr or "")
    frames = []
    cur = {}
    for line in text.splitlines():
        if line.startswith("frame:"):
            if cur:
                frames.append(cur)
            cur = {}
            continue
        if "lavfi.signalstats." in line and "=" in line:
            key, val = line.split("lavfi.signalstats.", 1)[1].split("=", 1)
            try:
                cur[key.strip()] = float(val)
            except ValueError:
                pass
    if cur:
        frames.append(cur)
    if not frames:
        return None
    y_exc = u_exc = v_exc = brng_sum = 0.0
    y_min = u_min = v_min = 255.0
    y_max = u_max = v_max = 0.0
    for f in frames:
        ymin, ymax = f.get("YMIN"), f.get("YMAX")
        umin, umax = f.get("UMIN"), f.get("UMAX")
        vmin, vmax = f.get("VMIN"), f.get("VMAX")
        if ymin is not None:
            y_min = min(y_min, ymin)
            if ymin < y_lo:
                y_exc += 1
        if ymax is not None:
            y_max = max(y_max, ymax)
            if ymax > y_hi:
                y_exc += 1
        if umin is not None:
            u_min = min(u_min, umin)
            if umin < c_lo:
                u_exc += 1
        if umax is not None:
            u_max = max(u_max, umax)
            if umax > c_hi:
                u_exc += 1
        if vmin is not None:
            v_min = min(v_min, vmin)
            if vmin < c_lo:
                v_exc += 1
        if vmax is not None:
            v_max = max(v_max, vmax)
            if vmax > c_hi:
                v_exc += 1
        brng_sum += float(f.get("BRNG") or 0.0)
    n = max(1, len(frames))
    # Excursion rate: frames with any out-of-range extreme / frames (×100 for pct).
    # Count at most one luma / chroma hit per frame for the summary share.
    y_hit = sum(
        1 for f in frames
        if (f.get("YMIN") is not None and f["YMIN"] < y_lo)
        or (f.get("YMAX") is not None and f["YMAX"] > y_hi)
    )
    c_hit = sum(
        1 for f in frames
        if (f.get("UMIN") is not None and f["UMIN"] < c_lo)
        or (f.get("UMAX") is not None and f["UMAX"] > c_hi)
        or (f.get("VMIN") is not None and f["VMIN"] < c_lo)
        or (f.get("VMAX") is not None and f["VMAX"] > c_hi)
    )
    return {
        "standard": standard,
        "reference": spec["reference"],
        "legal": {"y": list(spec["y"]), "c": list(spec["c"])},
        "frames": len(frames),
        "out_of_range_pct": {
            "y": round(100.0 * y_hit / n, 4),
            "u": round(100.0 * u_exc / max(1, 2 * n), 4),
            "v": round(100.0 * v_exc / max(1, 2 * n), 4),
            "chroma": round(100.0 * c_hit / n, 4),
        },
        "brng_pct": round(100.0 * brng_sum / n, 4),
        "min": {"y": y_min, "u": u_min, "v": v_min},
        "max": {"y": y_max, "u": u_max, "v": v_max},
    }


def levels_report(path, standard="bt709", tolerance=1.0, sample_frames=120):
    doc = measure_broadcast_levels(path, standard=standard, sample_frames=sample_frames)
    if doc is None:
        return {"status": "error", "message": "could not measure signal levels"}
    y_pct = doc["out_of_range_pct"]["y"]
    c_pct = doc["out_of_range_pct"]["chroma"]
    ok = y_pct <= float(tolerance) and c_pct <= float(tolerance)
    return {
        "status": "pass" if ok else "fail",
        "tolerance_pct": float(tolerance),
        "levels": doc,
        "ok": ok,
    }


def compact_json(doc):
    """Trim a cut/QA document to machine-readable essentials."""
    if not isinstance(doc, dict):
        return doc
    keep = {
        "status", "mode", "ok", "output", "requested_duration", "output_duration",
        "vfr_reason", "ssim_warn", "tolerance_pct", "message", "issues",
    }
    out = {k: doc[k] for k in keep if k in doc}
    if "probe" in doc:
        out["probe"] = doc["probe"]
    if "vfr_check" in doc:
        vc = doc["vfr_check"] or {}
        out["vfr_check"] = {k: vc[k] for k in ("guard", "measured", "vfr_suspected") if k in vc}
    if "compare" in doc:
        c = doc["compare"] or {}
        out["compare"] = {k: c[k] for k in ("ssim", "worst_ssim", "psnr", "frames") if k in c}
    if "levels" in doc:
        lv = doc["levels"] or {}
        out["levels"] = {
            "standard": lv.get("standard"),
            "out_of_range_pct": lv.get("out_of_range_pct"),
            "brng_pct": lv.get("brng_pct"),
        }
    if "plan" in doc:
        out["plan"] = [{"kind": p.get("kind"), "start": p.get("start"), "end": p.get("end")}
                       for p in (doc.get("plan") or [])]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("plan", help="Plan a smart-GOP cut (no write)")
    p.add_argument("video", type=Path)
    p.add_argument("--start", type=float, required=True)
    p.add_argument("--end", type=float, required=True)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")

    p = sp.add_parser("cut", help="Cut with VFR guard")
    p.add_argument("video", type=Path)
    p.add_argument("--start", type=float, required=True)
    p.add_argument("--end", type=float, required=True)
    p.add_argument("-o", "--output", type=Path, required=True)
    p.add_argument("--vfr-guard", choices=["average", "sampled", "off"], default="average")
    p.add_argument("--accurate", action="store_true")
    p.add_argument("--crf", type=int, default=18)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")

    p = sp.add_parser("compare", help="SSIM/PSNR changed-span QA")
    p.add_argument("path", type=Path)
    p.add_argument("reference", type=Path)
    p.add_argument("--expect-changed", action="append", default=[],
                   help="START-END span expected to differ (repeatable)")
    p.add_argument("--ssim-warn", type=float, default=COMPARE_SSIM_WARN)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")

    p = sp.add_parser("levels", help="Broadcast luma/chroma range check")
    p.add_argument("video", type=Path)
    p.add_argument("--standard", choices=sorted(LEGAL_RANGES), default="bt709")
    p.add_argument("--tolerance", type=float, default=1.0,
                   help="Max %% of frames allowed out of range before FAIL")
    p.add_argument("--sample-frames", type=int, default=120)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "plan":
            meta = probe_video(args.video)
            keys = list_keyframes(args.video, start=max(0.0, args.start - 2.0), end=args.end + 2.0)
            plan = plan_smart_gop(args.start, args.end, keys, fps=meta.get("fps"))
            doc = {"status": "ok", "plan": plan, "keyframes": keys,
                   "probe": compact_probe(meta)}
        elif args.cmd == "cut":
            doc = cut_segment(args.video, args.start, args.end, args.output,
                              accurate=args.accurate, vfr_mode=args.vfr_guard, crf=args.crf)
        elif args.cmd == "compare":
            doc = changed_span_qa(args.path, args.reference,
                                  expect_changed=args.expect_changed or None,
                                  ssim_warn=args.ssim_warn)
        else:
            doc = levels_report(args.video, standard=args.standard,
                                tolerance=args.tolerance, sample_frames=args.sample_frames)
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as err:
        doc = {"status": "error", "message": str(err)}
        if getattr(args, "compact_json", False) or getattr(args, "json", False):
            payload = compact_json(doc) if args.compact_json else doc
            print(dumps_json(payload))
        else:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2

    if getattr(args, "compact_json", False):
        print(dumps_json(compact_json(doc)))
    elif getattr(args, "json", False):
        print(dumps_json(doc))
    else:
        status = doc.get("status", "?")
        print(str(status).upper())
        if args.cmd == "plan":
            for part in doc.get("plan") or []:
                print(f"- {part['kind']}: {part['start']:.3f}→{part['end']:.3f}")
        elif args.cmd == "cut":
            print(f"mode={doc.get('mode')} duration={doc.get('output_duration')}s → {doc.get('output')}")
            if doc.get("vfr_reason"):
                print(f"vfr: {doc['vfr_reason']}")
        elif args.cmd == "compare":
            c = doc.get("compare") or {}
            print(f"SSIM={c.get('ssim')} worst={c.get('worst_ssim')} PSNR={c.get('psnr')}")
            for issue in doc.get("issues") or []:
                print(f"- {issue}")
        else:
            lv = doc.get("levels") or {}
            oor = lv.get("out_of_range_pct") or {}
            print(f"standard={lv.get('standard')} Y={oor.get('y')}% chroma={oor.get('chroma')}% "
                  f"BRNG={lv.get('brng_pct')}%")

    if doc.get("status") in ("fail", "error"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
