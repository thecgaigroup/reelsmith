#!/usr/bin/env python3
"""Review gate: required before the final render/export and before ANY paid generation.

  review.py check VIDEO --out DIR [--preset reels] [--expect-seconds 15] [--music-credits credits.json] [--job job.json]
      -> DIR/preview.mp4 (low-res, timecoded), DIR/contact.jpg (ffmpeg tile), DIR/safe.jpg,
         DIR/scenes.jpg (one labeled frame per scene, with --job), DIR/phone.jpg (frames at phone size: can you read it?),
         DIR/phone_mute.jpg (standardized muted phone-width pass), DIR/pace.json + optional pace_strip.jpg,
         DIR/review.md (checklist), DIR/review.json (auto results, approved=false)
  review.py approve DIR --by "name or 'user in chat'"     # record the user's OK
  review.py status DIR                                     # exit 0 only if approved
  review.py audit COMP_DIR_OR_FILE [--json report.json]    # static motion audit of a HyperFrames/Remotion comp
                                                           # (exit 1 on any FAIL; no render, no network)
  review.py pace VIDEO [--out pace.json] [--strip strip.jpg]  # weak-second / pace review (see pace_review.py)
  review.py caption-silence VIDEO captions.srt [--report review.html] [--json]
      # SRT cues vs silencedetect overlap + optional offline timeline HTML
  review.py levels VIDEO [--standard bt709|ebu-r103] [--tolerance 1.0] [--json]
      # broadcast luma/chroma legal-range check
  review.py compare OUTPUT REFERENCE [--expect-changed START-END] [--json]
      # SSIM/PSNR changed-span QA
  review.py reading-check cues.json [--bpm 120] [--json]
      # pre-render kinetic / viral-teaser reading-time guard

Auto checks: resolution/fps/duration vs preset, loudness (EBU R128 integrated + true peak),
black frames, long silence (dead air), frozen mid-video stretches, frozen ending, photosensitive flashes (WCAG 2.3.1 heuristic),
scene timing vs job.json (every scene long enough to read), cut list (cuts/flashes/fast moves -> cuts.json),
audio clicks at cuts, decoded export (frame count / PTS monotonicity / seeking), frame-0 vs frame-1 title
persistence, muted phone-width pass, pace / weak-second windows.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Phone-width pass: ~6" feed preview widths (CSS px-ish). Vertical Shorts/Reels use the narrow width.
PHONE_WIDTH_VERTICAL = 390
PHONE_WIDTH_HORIZONTAL = 640
PHONE_MUTE_TILES = 6

def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

def sanitize_filter_input(text):
    """Sanitize text for ffmpeg filter graphs. Escapes dangerous chars to prevent injection."""
    text = text.replace("\\", "\\\\").replace("'", "\\'")
    text = text.replace(":", "\\:").replace(",", "\\,").replace(";", "\\;")
    text = text.replace("[", "\\[").replace("]", "\\]")
    return text

def probe(v):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,profile:format=duration,size",
            "-of", "json", str(v)])
    js = json.loads(r.stdout)
    vs = next((s for s in js["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in js["streams"] if s["codec_type"] == "audio"), None)
    num, den = (vs.get("r_frame_rate", "0/1").split("/") + ["1"])[:2]
    return {"w": vs.get("width"), "h": vs.get("height"), "fps": round(int(num) / max(1, int(den)), 3), "vcodec": vs.get("codec_name"),
            "pix_fmt": vs.get("pix_fmt"), "profile": vs.get("profile"), "acodec": a and a.get("codec_name"),
            "duration": float(js["format"]["duration"]), "bytes": int(js["format"]["size"])}

def loudness(v):
    r = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(v), "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = r.stderr
    summ = txt[txt.rfind("Summary:"):]
    I = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summ)
    tp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summ)
    lra = re.search(r"LRA:\s+(-?[\d.]+) LU", summ)
    f = lambda m: float(m.group(1)) if m and m.group(1) != "-inf" else None
    return {"lufs": f(I), "true_peak": f(tp), "lra": f(lra)}

def detect(v, filt, key):
    r = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(v), "-vf" if "detect" in filt and not filt.startswith("silence") else "-af", filt, "-f", "null", "-"])
    return re.findall(key, r.stderr)

def flashes(v, fps):
    """WCAG 2.3.1 general-flash heuristic on a 4x4 block grid (each block ~6% of frame, larger than the
    25%-of-10-degree area). Flags >3 flash pairs in any 1-second window where the darker state < 0.8."""
    import numpy as np
    W, H = 32, 32
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-vf", f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    fr = np.frombuffer(r.stdout, dtype=np.uint8)
    n = len(fr) // (W * H)
    if n < 2:
        return {"max_flashes_per_s": 0, "worst_at": None}
    y = fr[: n * W * H].reshape(n, H, W).astype(np.float32) / 255.0
    lin = np.where(y <= 0.04045, y / 12.92, ((y + 0.055) / 1.055) ** 2.4)  # approx relative luminance
    blocks = lin.reshape(n, 4, H // 4, 4, W // 4).mean(axis=(2, 4)).reshape(n, 16)
    worst, worst_t = 0, None
    win = max(1, int(round(fps)))
    for b in range(16):
        s = blocks[:, b]
        mn = mx = s[0]
        state, trans = 0, []
        for i in range(1, n):
            v = s[i]
            mn, mx = min(mn, v), max(mx, v)
            if state != 1 and v - mn >= 0.1 and mn < 0.8:      # rising change of >=10%
                trans.append(i); state = 1; mn = mx = v
            elif state != -1 and mx - v >= 0.1 and v < 0.8:   # falling change of >=10%
                trans.append(i); state = -1; mn = mx = v
        ev = np.array(trans)
        for k in range(len(ev)):
            cnt = int(((ev >= ev[k]) & (ev < ev[k] + win)).sum()) // 2  # flash = pair of opposing changes
            if cnt > worst:
                worst, worst_t = cnt, round(ev[k] / fps, 2)
    return {"max_flashes_per_s": worst, "worst_at": worst_t}

def detect_pops(v, fps):
    """Find one-frame pops: anomalous frames that differ strongly from both neighbors
    while those neighbors are similar to each other. Catches swaps, resets, and flashes.
    Returns list of (frame_number, time_seconds)."""
    import numpy as np
    W, H = 160, 90
    proc = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-vf",
                          f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True)
    raw = np.frombuffer(proc.stdout, dtype=np.uint8)
    frame_count = len(raw) // (W * H)
    if frame_count < 3:
        return []

    video = raw[: frame_count * W * H].reshape(frame_count, H, W).astype(np.float32)
    results = []

    # Method: frame i is a pop when it's very different from BOTH frame i-1 and i+1,
    # while frames i-1 and i+1 are close to each other. This naturally excludes cuts
    # (where the change persists) and held frames (where nothing changes).
    for i in range(1, frame_count - 1):
        before_diff = np.mean(np.abs(video[i] - video[i - 1]))
        after_diff = np.mean(np.abs(video[i] - video[i + 1]))
        neighbor_diff = np.mean(np.abs(video[i + 1] - video[i - 1]))

        # Pop criteria: frame i changes strongly in both directions (> 20.0)
        # while its neighbors are similar (their diff < 1/4 of the pop's changes)
        pop_threshold = 20.0
        if before_diff > pop_threshold and after_diff > pop_threshold:
            avg_pop_change = (before_diff + after_diff) / 2.0
            if neighbor_diff < avg_pop_change / 4.0:
                results.append((i, round(i / fps, 2)))

    return results

# --- Cut list and cut clicks -------------------------------------------------
# Approach adapted from HyperFrames `measure cuts` (heygen-com/hyperframes, Apache-2.0,
# packages/cli/src/measure/cuts.ts @ d317abcd, read 2026-11-17) and the cut-boundary
# self-eval in browser-use/video-use (MIT, SKILL.md @ 43cfc566). Re-implemented here in
# Python/numpy; thresholds are ours unless noted. See THIRD_PARTY_NOTICES.md.
SIG_W, SIG_H = 64, 36          # tiny grey signature per frame (HyperFrames uses the same size)
CUT_LEVEL, CUT_RATIO = 12.0, 4.0   # a cut changes >= 12 grey levels and >= 4x the local typical change
NEIGHBOURS = 12                # frames either side that define "typical"
RETURNED = 0.4                 # picture comes back within 4 frames -> a flash, not a cut
IN_MOTION = 0.3                # both sides already moving at 30% of the peak -> maybe a fast move

def _signatures(v):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-vf", f"scale={SIG_W}:{SIG_H}:flags=area,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    raw = np.frombuffer(r.stdout, dtype=np.uint8)
    n = len(raw) // (SIG_W * SIG_H)
    return raw[: n * SIG_W * SIG_H].reshape(n, SIG_H, SIG_W).astype(np.float32)

def _moved_change(a, b):
    """Smallest difference between b and a zoomed 0.8-1.25x and shifted a few pixels: a camera move, not a new shot."""
    import numpy as np
    best = float(np.mean(np.abs(a - b)))
    ys, xs = np.mgrid[0:SIG_H, 0:SIG_W]
    cy, cx = (SIG_H - 1) / 2, (SIG_W - 1) / 2
    for s in np.arange(0.8, 1.2501, 0.05):
        for dx in range(-6, 7, 2):
            for dy in range(-4, 5, 2):
                sy = np.clip(np.rint((ys - cy - dy) / s + cy), 0, SIG_H - 1).astype(int)
                sx = np.clip(np.rint((xs - cx - dx) / s + cx), 0, SIG_W - 1).astype(int)
                best = min(best, float(np.mean(np.abs(a[sy, sx] - b))))
    return best

def detect_cuts(v, fps):
    """Hard cuts from the frame-to-frame difference, each classified.
    Returns [{"frame", "t", "change", "kind"}] where kind is "cut", "flash" (the picture comes back:
    a white flash or a one-frame hit), "fast" (a whip or fast camera move inside one shot) or
    "transition" (a change spread over more than 3 frames: dissolve, wipe, flash-fade).
    The shot list is the gaps between "cut" rows. ffmpeg's scene score misses punch-ins; this does not."""
    import numpy as np
    f = _signatures(v)
    n = len(f)
    if n < 3:
        return []
    d = np.zeros(n, np.float32)
    d[1:] = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2))
    hits = []
    for i in range(1, n):
        around = np.concatenate([d[max(1, i - NEIGHBOURS):i], d[i + 1:i + 1 + NEIGHBOURS]])
        typical = max(1.0, float(np.median(around))) if len(around) else 1.0
        if d[i] >= CUT_LEVEL and d[i] >= CUT_RATIO * typical:
            if hits and hits[-1]["end"] == i:          # consecutive frames: one whip/dissolve, not several cuts
                hits[-1]["end"] = i + 1; hits[-1]["change"] = max(hits[-1]["change"], float(d[i]))
            else:
                hits.append({"frame": i, "end": i + 1, "change": float(d[i])})
    out = []
    for h in hits:
        i, e, c = h["frame"], h["end"], h["change"]
        diff = lambda a, b: float(np.mean(np.abs(f[a] - f[b]))) if 0 <= a < n and 0 <= b < n else 1e9
        if any(diff(i - 1, e - 1 + k) < RETURNED * c for k in range(1, 5)):
            kind = "flash"
        elif min(d[i - 1], d[e] if e < n else 0) >= IN_MOTION * c and _moved_change(f[i - 1], f[e - 1]) < RETURNED * c:
            kind = "fast"
        elif e - i > 3:
            kind = "transition"              # a dissolve, wipe or flash-fade spread over several frames
        else:
            kind = "cut"
        out.append({"frame": i, "t": round(i / fps, 3), "change": round(c, 1), "kind": kind})
    return out

def cut_clicks(v, cuts, win_ms=8, local_ms=2, ratio=12.0, floor=0.02):
    """Audio clicks at picture cuts. A hard audio edit with no ~30 ms fade leaves a step: one sample-to-sample
    jump far larger than the jumps in the 2 ms around it. A drum hit on the beat rises over several ms, so it
    is not flagged. Returns [(t, ratio)] for cuts with a step >= `ratio` x its local level and >= `floor`."""
    import numpy as np
    sr = 48000
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-map", "0:a:0", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    a = np.frombuffer(r.stdout, dtype=np.float32)
    if a.size < sr // 10:
        return []
    jump = np.abs(np.diff(a))
    w, lw = int(sr * win_ms / 1000), int(sr * local_ms / 1000)
    found = []
    for c in cuts:
        k = int(c["t"] * sr)
        best = 0.0
        for j in range(max(lw, k - w), min(jump.size - lw, k + w)):
            if jump[j] < floor:
                continue
            local = np.concatenate([jump[j - lw:j - 2], jump[j + 3:j + lw]])
            best = max(best, float(jump[j] / max(np.median(local), 1e-5)))
        if best >= ratio:
            found.append((c["t"], round(best, 1)))
    return found

def check_decoded_export(v):
    """Decoded export sanity: packet PTS monotonicity, decoded frame count, seeking.

    Inspired by Cinetic v3 delivered-file review checks (MIT; concepts only). Returns a dict with
    level PASS/WARN/FAIL, detail string, and structured fields for review.json.
    """
    path = Path(v)
    out = {
        "level": "PASS",
        "detail": "",
        "packet_frames": None,
        "decoded_frames": None,
        "pts_monotonic": None,
        "seek_ok": None,
        "error": None,
    }
    r = sh([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,flags:stream=width,height,avg_frame_rate,r_frame_rate",
        "-of", "json", str(path),
    ])
    if r.returncode != 0:
        out["level"] = "WARN"
        out["error"] = f"ffprobe failed: {(r.stderr or '')[:120]}"
        out["detail"] = out["error"]
        return out
    try:
        js = json.loads(r.stdout or "{}")
    except json.JSONDecodeError as e:
        out["level"] = "WARN"
        out["error"] = f"ffprobe parse failed: {e}"
        out["detail"] = out["error"]
        return out
    packets = [p for p in (js.get("packets") or []) if "D" not in p.get("flags", "")]
    if not packets or not all("pts_time" in p for p in packets):
        out["level"] = "WARN"
        out["error"] = "missing presentation timestamps"
        out["detail"] = out["error"]
        return out
    # Packets are often listed in decode (DTS) order; judge presentation times after sorting.
    times_sorted = sorted(float(p["pts_time"]) for p in packets)
    monotonic = all(b - a > 0 for a, b in zip(times_sorted, times_sorted[1:]))
    out["pts_monotonic"] = monotonic
    out["packet_frames"] = len(times_sorted)
    if not monotonic:
        out["level"] = "FAIL"
        out["detail"] = f"duplicate or non-increasing PTS ({len(times_sorted)} packets)"
        return out

    # Decode all frames (tiny grey) and count.
    streams = js.get("streams") or [{}]
    w = max(2, int(streams[0].get("width") or 2) // 16 * 2) or 64
    h = max(2, int(streams[0].get("height") or 2) // 16 * 2) or 36
    # Cap decode size for speed.
    long_side = max(w, h)
    if long_side > 96:
        scale = 96 / long_side
        w = max(2, int(w * scale) // 2 * 2)
        h = max(2, int(h * scale) // 2 * 2)
    dec = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
         "-map", "0:v:0", "-an", "-vf", f"scale={w}:{h}:flags=area,format=gray",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
        capture_output=True,
    )
    if dec.returncode != 0:
        out["level"] = "WARN"
        out["error"] = f"decode failed: {(dec.stderr or b'')[:120]!r}"
        out["detail"] = "could not decode full picture track"
        return out
    frame_bytes = w * h
    raw = dec.stdout or b""
    if frame_bytes <= 0 or len(raw) % frame_bytes != 0:
        out["level"] = "FAIL"
        out["detail"] = f"partial decode ({len(raw)} bytes, frame={frame_bytes})"
        return out
    decoded = len(raw) // frame_bytes
    out["decoded_frames"] = decoded
    if decoded != len(times_sorted):
        out["level"] = "FAIL"
        out["detail"] = f"decoded {decoded} frames vs {len(times_sorted)} PTS packets"
        return out

    # Seeking sanity: extract one frame near mid, then near start, both must succeed.
    dur = times_sorted[-1] - times_sorted[0]
    mid = times_sorted[0] + max(0.0, dur * 0.5)
    seek_ok = True
    for t in (mid, times_sorted[0]):
        with tempfile_named(".jpg") as frame_path:
            sr = sh([
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{t:.4f}", "-i", str(path),
                "-frames:v", "1", str(frame_path),
            ])
            if sr.returncode != 0 or not Path(frame_path).exists() or Path(frame_path).stat().st_size < 32:
                seek_ok = False
                break
    out["seek_ok"] = seek_ok
    if not seek_ok:
        out["level"] = "WARN"
        out["detail"] = f"{decoded} frames, PTS ok, seek extract failed"
        return out
    out["detail"] = f"{decoded} frames, PTS monotonic, seek ok"
    return out


def tempfile_named(suffix):
    """Context manager yielding a temp file path that is deleted on exit."""

    class _Tmp:
        def __enter__(self):
            fd, self.path = tempfile.mkstemp(suffix=suffix)
            os.close(fd)
            return self.path

        def __exit__(self, *exc):
            try:
                os.unlink(self.path)
            except OSError:
                pass
            return False

    return _Tmp()


def check_title_persistence(v, fps=None):
    """Catch a 1-frame title flash: frame 0 differs strongly from frame 1 while
    frame 1 matches the following frames (classic 1/30 s title that vanishes).

    Returns {"level", "detail", "frame0_vs_1", "frame1_vs_2", "flagged"}.
    """
    path = Path(v)
    result = {
        "level": "PASS",
        "detail": "frame 0 persists into frame 1",
        "frame0_vs_1": None,
        "frame1_vs_2": None,
        "flagged": False,
        "error": None,
    }
    W, H = 160, 90
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
         "-vf", f"scale={W}:{H}:flags=area,format=gray",
         "-frames:v", "3", "-f", "rawvideo", "-"],
        capture_output=True,
    )
    if proc.returncode != 0:
        result["level"] = "WARN"
        result["error"] = "could not decode first frames"
        result["detail"] = result["error"]
        return result
    raw = proc.stdout or b""
    n = len(raw) // (W * H)
    if n < 2:
        result["level"] = "WARN"
        result["error"] = "fewer than 2 decoded frames"
        result["detail"] = result["error"]
        return result
    frames = [raw[i * W * H:(i + 1) * W * H] for i in range(n)]

    def mean_abs(a, b):
        if not a or not b or len(a) != len(b):
            return 0.0
        # Sample every 4th byte for speed on the stdlib path.
        s = 0
        step = 4
        count = 0
        for i in range(0, len(a), step):
            s += abs(a[i] - b[i])
            count += 1
        return s / max(1, count)

    d01 = mean_abs(frames[0], frames[1])
    result["frame0_vs_1"] = round(d01, 2)
    d12 = mean_abs(frames[1], frames[2]) if n >= 3 else 0.0
    result["frame1_vs_2"] = round(d12, 2) if n >= 3 else None

    # One-frame flash: large jump 0->1, then 1->2 is calm (or missing).
    # Thresholds in grey levels (0-255); similar spirit to cut/pop detectors.
    if d01 >= 18.0 and (n < 3 or d12 <= max(4.0, d01 * 0.25)):
        result["flagged"] = True
        result["level"] = "WARN"
        fps_note = f" (~{1 / fps:.3f}s)" if fps and fps > 0 else " (~1/30 s)"
        result["detail"] = (
            f"frame 0 differs from frame 1 by {d01:.1f} grey levels while "
            f"frame 1 holds (d12={d12:.1f}) — possible 1-frame title flash{fps_note}"
        )
        return result
    result["detail"] = f"d01={d01:.1f}" + (f", d12={d12:.1f}" if n >= 3 else "")
    return result


def muted_phone_width_pass(video, out, probe_info):
    """Standardized muted phone-width strip for mute-legibility review.

    Writes phone_mute.jpg: PHONE_MUTE_TILES frames scaled to phone width, no audio
    dependence. Returns {"path", "width", "tiles", "level", "detail"}.
    """
    out = Path(out)
    vertical = (probe_info.get("h") or 0) > (probe_info.get("w") or 0)
    pw = PHONE_WIDTH_VERTICAL if vertical else PHONE_WIDTH_HORIZONTAL
    n = PHONE_MUTE_TILES
    dur = max(float(probe_info.get("duration") or 1.0), 0.1)
    # Spread tiles across the body, skipping the first 0.15 s and last 0.2 s.
    start = min(0.15, dur * 0.05)
    usable = max(dur - start - 0.2, dur * 0.5)
    rate = n / usable
    dest = out / "phone_mute.jpg"
    r = sh([
        "ffmpeg", "-y", "-v", "error", "-i", str(video),
        "-vf", (
            f"fps={rate:.5f}:start_time={start:.3f},"
            f"scale={pw}:-2,tile={n}x1:padding=8:margin=8:color=0x111111"
        ),
        "-frames:v", "1", "-an", "-q:v", "3", str(dest),
    ])
    ok = r.returncode == 0 and dest.exists() and dest.stat().st_size > 100
    return {
        "path": str(dest) if ok else None,
        "width": pw,
        "tiles": n,
        "level": "PASS" if ok else "WARN",
        "detail": (
            f"{pw}px × {n} tiles (muted phone-width; read without sound)"
            if ok else "could not write phone_mute.jpg"
        ),
    }


def check_sync_drift(v, warn_ms=50):
    """Audio/video sync drift detection using ffprobe to read stream start times and durations.
    Returns {"probes": [(t, drift_ms)], "worst_drift_ms", "flagged", "error": str|None}. Flags WARNING
    when drift exceeds ±warn_ms. If measurement fails, returns error instead of silently passing.
    Approach after coleam00/skills edit-video sync validation (MIT). See THIRD_PARTY_NOTICES.md."""
    # Get stream start times and durations from ffprobe
    r = sh(["ffprobe", "-v", "error", "-show_entries", "stream=index,codec_type,start_time,duration",
            "-of", "json", str(v)])
    if r.returncode != 0:
        return {"probes": [], "worst_drift_ms": 0.0, "flagged": False,
                "error": f"ffprobe failed: {r.stderr[:100]}"}

    try:
        js = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        return {"probes": [], "worst_drift_ms": 0.0, "flagged": False,
                "error": f"ffprobe output parse failed: {str(e)[:100]}"}

    streams = js.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not v_stream or not a_stream:
        return {"probes": [], "worst_drift_ms": 0.0, "flagged": False, "error": None}

    # Parse start times (may be missing or "N/A")
    try:
        v_start = float(v_stream.get("start_time", 0))
    except (ValueError, TypeError):
        v_start = 0.0
    try:
        a_start = float(a_stream.get("start_time", 0))
    except (ValueError, TypeError):
        a_start = 0.0

    # Start drift: difference in start times (ms)
    start_drift = (a_start - v_start) * 1000.0

    # End drift: check if durations differ (stream length mismatch)
    try:
        v_dur = float(v_stream.get("duration", 0))
    except (ValueError, TypeError):
        v_dur = 0.0
    try:
        a_dur = float(a_stream.get("duration", 0))
    except (ValueError, TypeError):
        a_dur = 0.0

    end_drift = (a_dur - v_dur) * 1000.0 if v_dur > 0 and a_dur > 0 else 0.0

    # Report start and end drift as probes
    probes = [
        (0.0, round(start_drift, 1)),
        (round(max(v_dur, a_dur), 1), round(end_drift, 1))
    ]

    worst = max(abs(start_drift), abs(end_drift))
    return {"probes": probes, "worst_drift_ms": round(worst, 1), "flagged": worst > warn_ms, "error": None}

def scene_frames(video, job, out, font, vertical):
    """One frame per scene (70% in, after entrances settle), labeled with the scene id, tiled."""
    tmp = out / "_scenes"; tmp.mkdir(exist_ok=True)
    files = []
    for k, sc in enumerate(job.get("scenes", [])):
        t = sc["start"] + sc["dur"] * 0.7
        f = tmp / f"{k:02d}.jpg"
        scene_text = sanitize_filter_input(f"{k+1} {sc['id']}")
        lab = f",drawtext=fontfile='{font}':text='{scene_text}':x=8:y=h-th-8:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.7" if font else ""
        sh(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={'270' if vertical else '480'}:-2{lab}", str(f)])
        if f.exists(): files.append(f)
    if files:
        cols = 6 if vertical else 4
        sh(["ffmpeg", "-y", "-v", "error", "-framerate", "1", "-i", str(tmp / "%02d.jpg"), "-vf",
            f"tile={cols}x{(len(files) + cols - 1) // cols}:padding=6:margin=6:color=0x111111", "-frames:v", "1", str(out / "scenes.jpg")])
    shutil.rmtree(tmp, ignore_errors=True)

def check(video, out, preset=None, expect=None, credits=None, job=None):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    p = probe(video)
    pr = json.loads((HERE / "presets.json").read_text())["presets"].get(preset) if preset else None
    rows = []
    def add(level, name, detail):
        rows.append({"level": level, "check": name, "detail": detail})
    if pr and pr["w"]:
        add("PASS" if (p["w"], p["h"]) == (pr["w"], pr["h"]) else "FAIL", "resolution", f"{p['w']}x{p['h']} (preset {pr['w']}x{pr['h']})")
        add("PASS" if p["duration"] <= pr["max_seconds"] else "FAIL", "max length", f"{p['duration']:.2f}s (max {pr['max_seconds']}s)")
        if pr.get("max_bytes"):
            add("PASS" if p["bytes"] <= pr["max_bytes"] else "FAIL", "file size", f"{p['bytes']/1e6:.1f} MB")
    else:
        add("INFO", "resolution", f"{p['w']}x{p['h']} @ {p['fps']} fps")
    if expect:
        add("PASS" if abs(p["duration"] - expect) <= 0.25 else "WARN", "duration", f"{p['duration']:.2f}s (expected {expect}s)")
    add("PASS" if p["pix_fmt"] == "yuv420p" else "WARN", "pixel format", f"{p['vcodec']} {p['profile']} {p['pix_fmt']}")
    if p["acodec"]:
        L = loudness(video)
        tgt = (pr or {}).get("lufs", -14)
        ok = L["lufs"] is not None and abs(L["lufs"] - tgt) <= 2 and (L["true_peak"] or 0) <= -0.9
        add("PASS" if ok else "WARN", "loudness", f"{L['lufs']} LUFS, TP {L['true_peak']} dBFS, LRA {L['lra']} (target {tgt} LUFS, TP <= -1)")
        sil = re.findall(r"silence_duration: ([\d.]+)", sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-af", "silencedetect=n=-50dB:d=2", "-f", "null", "-"]).stderr)
        add("WARN" if sil else "PASS", "silence > 2s", ", ".join(f"{float(s):.1f}s" for s in sil) or "none")
        # Check for audio dropout (audio ends before video)
        p_a = sh(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration", "-of", "json", str(video)])
        p_v = sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "json", str(video)])
        try:
            a_data = json.loads(p_a.stdout)
            v_data = json.loads(p_v.stdout)
            if not a_data.get("streams") or not v_data.get("streams"):
                add("WARN", "audio dropout", "cannot check: stream duration unavailable (may occur with mkv or other formats)")
            else:
                a_dur = float(a_data["streams"][0]["duration"])
                v_dur = float(v_data["streams"][0]["duration"])
                dropout = v_dur - a_dur
                if dropout > 0.05:
                    add("WARN", "audio dropout", f"audio ends {dropout:.2f}s before video at {a_dur:.2f}s")
                else:
                    add("PASS", "audio dropout", "audio continues to end")
        except (KeyError, ValueError, json.JSONDecodeError) as e:
            add("WARN", "audio dropout", f"cannot check: {type(e).__name__} (may occur with mkv or damaged files)")
    else:
        add("WARN", "audio", "no audio stream (fine for silent loops; most feeds autoplay muted)")
    blk = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf", "blackdetect=d=0.5:pix_th=0.08", "-f", "null", "-"]).stderr)
    add("WARN" if blk else "PASS", "black frames > 0.5s", ", ".join(f"{a}-{b}s" for a, b in blk) or "none")
    frz = re.findall(r"freeze_start: ([\d.]+)", sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf", "freezedetect=n=0.001:d=1.0", "-f", "null", "-"]).stderr)
    late = [float(f) for f in frz if float(f) >= p["duration"] - 1.6]
    mid = [float(f) for f in re.findall(r"freeze_duration: ([\d.]+)", sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf", "freezedetect=n=0.001:d=3.0", "-f", "null", "-"]).stderr)]
    add("WARN" if mid else "PASS", "static > 3s", ", ".join(f"{m:.1f}s" for m in mid) + " with no motion; add drift or cut sooner" if mid else "none")
    jb = json.loads(Path(job).read_text()) if job and Path(job).exists() else None
    if jb:
        short_sc = [f"{s_['id']} {s_['dur']:.1f}s" for s_ in jb.get("scenes", []) if s_["dur"] < 1.2 and not s_["id"].startswith(("s-n", "s-t"))]
        add("WARN" if short_sc else "PASS", "scene length", ", ".join(short_sc) + " (under 1.2s: hard to read)" if short_sc else f"{len(jb.get('scenes', []))} scenes, all >= 1.2s")
        add("PASS" if abs(jb.get("total_seconds", p["duration"]) - p["duration"]) <= 0.25 else "WARN", "matches plan", f"plan {jb.get('total_seconds')}s, file {p['duration']:.2f}s")
    add("WARN" if late else "PASS", "frozen ending", f"static from {late[0]:.2f}s; add a slow drift/breath" if late else "motion continues to the end")
    fl = flashes(video, p["fps"] or 30)
    add("FAIL" if fl["max_flashes_per_s"] > 3 else "PASS", "flashes (WCAG 2.3.1)", f"max {fl['max_flashes_per_s']}/s" + (f" at {fl['worst_at']}s" if fl["worst_at"] is not None else ""))
    pops = detect_pops(video, p["fps"] or 30)
    add("WARN" if pops else "PASS", "one-frame pops", ", ".join(f"f{frm}@{t}s" for frm, t in pops[:5]) + (f" +{len(pops) - 5} more" if len(pops) > 5 else "") if pops else "none (check hits you meant)")
    cuts = detect_cuts(video, p["fps"] or 30)
    hard = [c for c in cuts if c["kind"] == "cut"]
    (out / "cuts.json").write_text(json.dumps(cuts, indent=2))
    add("INFO", "cut list", f"{len(hard)} cuts ({len(hard) / max(p['duration'], 0.1) * 60:.0f}/min), "
        f"{sum(c['kind'] == 'flash' for c in cuts)} flashes, {sum(c['kind'] == 'fast' for c in cuts)} fast moves, "
        f"{sum(c['kind'] == 'transition' for c in cuts)} transitions; cuts.json")
    if p["acodec"] and hard:
        ck = cut_clicks(video, hard)
        add("WARN" if ck else "PASS", "clicks at cuts", ", ".join(f"{t}s (x{r})" for t, r in ck[:5]) + " - add ~30 ms audio fades at the edit" if ck else f"none at {len(hard)} cuts")
    # sync drift (store in local, add to res after res is created)
    sync_result = None
    if p["acodec"]:
        sync_result = check_sync_drift(video)
        if sync_result.get("error"):
            add("WARN", "sync drift", f"could not measure: {sync_result['error']}")
        elif sync_result["flagged"]:
            details = ", ".join(f"{t}s: {d:+.1f}ms" for t, d in sync_result["probes"])
            add("WARN", "sync drift", f"worst {sync_result['worst_drift_ms']:+.1f}ms ({details}) - check A/V alignment")
        else:
            add("PASS", "sync drift", f"{sync_result['worst_drift_ms']:+.1f}ms (within ±50ms)")

    # Decoded export: frame count vs PTS, monotonicity, seeking
    decoded = check_decoded_export(video)
    add(decoded["level"], "decoded export", decoded["detail"])

    # Frame-0 vs frame-1 title persistence (catch 1-frame title flashes)
    title_pers = check_title_persistence(video, p.get("fps") or 30)
    add(title_pers["level"], "title persistence", title_pers["detail"])

    if credits:
        cr = json.loads(Path(credits).read_text()) if Path(credits).exists() else []
        add("PASS" if cr else "WARN", "credits", f"{len(cr)} credited assets in {Path(credits).name}")
    # artifacts
    font = sh(["fc-match", "-f", "%{file}", "DejaVu Sans Mono"]).stdout or ""
    tc = f",drawtext=fontfile='{font}':text='%{{pts\\:hms}}':x=12:y=12:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6" if font else ""
    short = 360
    sc = f"scale=-2:{short}" if p["w"] >= p["h"] else f"scale={short}:-2"
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", sc + tc, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
        "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(out / "preview.mp4")])
    n = 12
    rate = n / max(p["duration"], 0.1)
    tile_w = 480 if p["w"] >= p["h"] else 270
    cols = 4 if p["w"] >= p["h"] else 6
    rowsn = (n + cols - 1) // cols
    lab = f",drawtext=fontfile='{font}':text='%{{pts\\:hms}}':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6" if font else ""
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", f"fps={rate:.5f}:start_time=0.25,scale={tile_w}:-2{lab},tile={cols}x{rowsn}:padding=6:margin=6:color=0x111111",
        "-frames:v", "1", "-q:v", "3", str(out / "contact.jpg")])
    vertical = p["h"] > p["w"]
    if jb:
        scene_frames(video, jb, out, font, vertical)
    # phone-size legibility: frames scaled to how they look in a feed on a ~6" phone (about 1/3 of full size)
    pw = 360 if vertical else 640
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", f"fps={3 / max(p['duration'], 0.1):.5f}:start_time=0.5,scale={pw}:-2,tile=3x1:padding=10:margin=10:color=white",
        "-frames:v", "1", str(out / "phone.jpg")])
    # Standardized muted phone-width pass (wider strip; review without sound)
    phone_mute = muted_phone_width_pass(video, out, p)
    add(phone_mute["level"], "muted phone-width", phone_mute["detail"])

    # Pace / weak-second review (Cinetic-inspired; optional soft-fail on analyzer errors)
    pace_report = None
    try:
        sys.path.insert(0, str(HERE))
        import pace_review
        pace_report = pace_review.analyze(Path(video))
        (out / "pace.json").write_text(json.dumps(pace_report, indent=2, allow_nan=False) + "\n")
        strip = pace_review.write_contact_strip(Path(video), pace_report, out / "pace_strip.jpg")
        dead = pace_report.get("dead_stretches") or []
        weak = (pace_report.get("inspect") or [])[:1]
        if dead:
            detail = ", ".join(f"{d['start']:.1f}-{d['end']:.1f}s" for d in dead[:4])
            add("WARN", "pace / dead stretches", f"{len(dead)} run(s) >= {pace_report['dead_threshold_s']}s: {detail}")
        elif weak:
            w0 = weak[0]
            strong = pace_report.get("strongest") or {}
            strong_note = (
                f" (strongest {strong['start']:.1f}-{strong['end']:.1f}s)"
                if strong.get("start") is not None else ""
            )
            add("INFO", "pace / weak window",
                f"{w0['start']:.1f}-{w0['end']:.1f}s mean {w0['mean_area']:.1%}{strong_note}"
                + ("; pace_strip.jpg" if strip else ""))
        else:
            add("PASS", "pace / weak-second", "no sustained quiet runs; pace.json")
        print(pace_review.format_summary(pace_report))
    except Exception as e:
        add("WARN", "pace / weak-second", f"could not analyze: {type(e).__name__}: {e}")

    # Per-clip editorial QA (10 rules → clip_qa.json); soft-fail like pace
    clip_qa_report = None
    try:
        sys.path.insert(0, str(HERE))
        import clip_qa
        # When no transcript/layout fixtures are available, treat missing hooks as WARN
        # (not FAIL) so generic review.check on silent/test patterns stays soft.
        clip_qa_report = clip_qa.analyze_clip(
            Path(video),
            fixtures={
                "title_persistence": title_pers,
                "pace_report": pace_report,
                "talking": False,
                "motion_energy_first_s": 0.15,
            },
            title_persistence=title_pers,
            pace_report=pace_report,
        )
        (out / "clip_qa.json").write_text(json.dumps(clip_qa_report, indent=2) + "\n")
        fails = [r for r in clip_qa_report.get("rules") or [] if r.get("level") == "FAIL"]
        warns = [r for r in clip_qa_report.get("rules") or [] if r.get("level") == "WARN"]
        if fails:
            detail = "; ".join(f"{r['name']}: {r['detail']}" for r in fails[:4])
            add("FAIL", "clip editorial QA", detail)
        elif warns:
            detail = "; ".join(f"{r['name']}: {r['detail']}" for r in warns[:4])
            add("WARN", "clip editorial QA", detail + "; clip_qa.json")
        else:
            add("PASS", "clip editorial QA", "all rules clear; clip_qa.json")
        print(clip_qa.format_summary(clip_qa_report))
    except Exception as e:
        add("WARN", "clip editorial QA", f"could not analyze: {type(e).__name__}: {e}")

    if preset:
        sys.path.insert(0, str(HERE))
        import export
        export.safe_overlay_frame(video, preset, out / "safe.jpg", t=p["duration"] * 0.5)
    auto_pass = not any(r["level"] == "FAIL" for r in rows)
    res = {"video": str(video), "probe": p, "preset": preset, "rows": rows, "auto_pass": auto_pass, "approved": False,
           "approved_by": None, "checked_at": time.strftime("%Y-%m-%d %H:%M %Z")}
    if sync_result:
        res["sync_drift"] = sync_result
    res["decoded_export"] = decoded
    res["title_persistence"] = title_pers
    res["phone_mute"] = phone_mute
    if pace_report:
        # Keep review.json lean: drop the dense sample series (still in pace.json).
        lean = {k: v for k, v in pace_report.items() if k != "samples"}
        res["pace"] = lean
    if clip_qa_report:
        try:
            import clip_qa as _clip_qa
            res["clip_qa"] = _clip_qa.lean_for_review(clip_qa_report)
        except Exception:
            res["clip_qa"] = {
                "auto_pass": clip_qa_report.get("auto_pass"),
                "summary": clip_qa_report.get("summary"),
            }
    (out / "review.json").write_text(json.dumps(res, indent=2))
    artifacts = (
        f"Preview: `preview.mp4` | Contact sheet: `contact.jpg` | Phone size: `phone.jpg` | "
        f"Muted phone-width: `phone_mute.jpg`"
        + (" | Scenes: `scenes.jpg`" if jb else "")
        + (" | Safe zones: `safe.jpg`" if preset else "")
        + (" | Pace: `pace.json`" + (" / `pace_strip.jpg`" if (out / "pace_strip.jpg").exists() else "")
           if pace_report else "")
        + (" | Clip QA: `clip_qa.json`" if clip_qa_report else "")
    )
    md = [f"# Review: {Path(video).name}", "", artifacts, "",
          "## Automatic checks", "", "| Result | Check | Detail |", "|---|---|---|"]
    md += [f"| {r['level']} | {r['check']} | {r['detail']} |" for r in rows]
    md += ["", "## Human checklist (ask the user to confirm)", "",
           "- [ ] Hook lands in the first 3 seconds; the first frame works as a thumbnail",
           "- [ ] Every word on screen is spelled right; names, prices, dates, claims are correct",
           "- [ ] Brand: logo, colors, fonts and tone match brand.json; logo not stretched",
           "- [ ] Text sits inside the platform safe zone (see safe.jpg); nothing under UI",
           "- [ ] Text is on screen long enough to read twice; contrast is clear (WCAG 4.5:1 body, 3:1 large)",
           "- [ ] Cuts land on the beat; no dead air; nothing frozen at the end",
           "- [ ] **Muted phone-width:** open `phone_mute.jpg` (and `phone.jpg`); can you read the hook, logo, and CTA with the sound off?",
           "- [ ] **End card:** final hold is legible; partner marks / legal not truncated; no clipped glyphs on the last second",
           "- [ ] **Pace:** weak windows in `pace.json` / `pace_strip.jpg` are intentional rests, not accidental static",
           "- [ ] Captions match the VO; sidecar SRT/VTT attached for platforms that support it",
           "- [ ] Music and every stock asset have a license on file (credits.json); attribution text is ready",
           "- [ ] CTA is clear and says where to go",
           "- [ ] Right aspect ratios and lengths for each platform",
           "- [ ] Paid generations (if any) quoted and approved BEFORE spending",
           "- [ ] AI voice or AI imagery is disclosed where the platform requires it (on-screen label and/or upload toggle)", "",
           "## Creative rubric (score 1-5; anything under 3 gets a fix before final)", "",
           "| Area | Question | Score |", "|---|---|---|",
           "| Hook | Would a stranger stop scrolling in the first 2 s? | |",
           "| Clarity | One message; could you repeat it after one watch with the sound off? | |",
           "| Pacing | Cuts on the beat, no scene outstays its welcome, no dead air? | |",
           "| Craft | Type hierarchy, motion easing, consistent spacing, nothing cramped at phone size? | |",
           "| Brand | Looks and sounds like the brand, not like a template? | |",
           "| CTA | Clear next step, on screen long enough, says where to go? | |", "",
           "## Kinetic type (client sizzle and custom kinetic; score 1-10)", "",
           "Leave blank on a plain template cut. Otherwise score as a fresh reviewer, from BRIEF stills plus `contact.jpg` and `phone.jpg`, not from memory of the comp.",
           "Fix the three worst and re-check before a delivery render. Each score should be 8 or higher.",
           "Rules: `references/motion-design.md`. This table does not change the auto result.", "",
           "| Area | Question | Score |", "|---|---|---|",
           "| Hook | Does the first 2 seconds land, rather than a fade-in title card? | |",
           "| Phone | Can you read the hook and the logo on `phone.jpg` / `phone_mute.jpg`? | |",
           "| Motion | Does motion have weight, with no overshoot on big type and no dead beat? | |",
           "| Variety | Does something new happen every 2-4 seconds? | |",
           "| Brand | Real logo, colors, and UI; none of the banned defaults? | |",
           "| Sound | Do cuts and hits land on the beat, with loudness in range? | |", "",
           f"Auto result: **{'PASS' if auto_pass else 'FAIL'}**. Approved: **no** (run `review.py approve {out}` after the user says yes)."]
    (out / "review.md").write_text("\n".join(md) + "\n")
    for r in rows:
        print(f"  {r['level']:4} {r['check']}: {r['detail']}")
    print(f"review -> {out}/review.md ({'auto PASS' if auto_pass else 'auto FAIL'}; awaiting approval)")
    return res

# --- Static motion audit (no render) -------------------------------------------------------------
# Reads composition source and flags motion that cannot be seeked deterministically (FAIL) or that
# costs layout, softens type, or moves on a linear ease (WARN). Worst level wins per file. Clean files
# get one line. A line containing `audit-ok` is skipped (write why next to it).

AUDIT_EXT = {".html", ".htm", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".css"}
AUDIT_SKIP_DIRS = {"node_modules", ".git", "dist", "build", "_review", "__pycache__", ".venv"}
AUDIT_MAX_BYTES = 1_000_000  # larger files are vendored bundles, not comps

AUDIT_LINE_RULES = [
    ("FAIL", "random", r"\bMath\.random\s*\(|\bgetRandomValues\s*\(",
     "random value: seeking the same time twice paints different pixels",
     "seed once (mulberry32) or derive the value from the frame index"),
    ("FAIL", "clock", r"\bDate\.now\s*\(|\bnew\s+Date\s*\(\s*\)|\bperformance\.now\s*\(",
     "wall-clock time drives the picture",
     "derive it from timeline time (HyperFrames) or useCurrentFrame() (Remotion)"),
    ("FAIL", "timer", r"\b(?:setTimeout|setInterval|requestAnimationFrame)\s*\(",
     "a timer or frame callback moves things outside the timeline",
     "put the move on the paused GSAP timeline, or interpolate from the frame"),
    ("FAIL", "css-motion", r"@keyframes\b|(?<![\w-])(?:transition|animation(?:-name)?)\s*:(?!\s*(?:none|unset|initial)\b)",
     "CSS animation or transition: not on the seekable clock (Remotion does not render it)",
     "rebuild it as a timeline tween or an interpolate()"),
    ("WARN", "will-change", r"\bwill-change\b|\bwillChange\b",
     "will-change softens scaled glyphs and has broken seek determinism",
     "remove it"),
]
_TWEEN_CALL = re.compile(r"\.(?:to|from|fromTo)\s*\(")
_LAYOUT_KEY = re.compile(r"(?<![\w$.-])[\"']?(?:width|height|top|left|right|bottom|margin\w*|padding\w*)[\"']?\s*:")
_POS_KEY = re.compile(r"(?<![\w$.-])[\"']?(?:x|y|xPercent|yPercent|left|top)[\"']?\s*:")
_FADE_KEY = re.compile(r"(?<![\w$.-])[\"']?(?:opacity|autoAlpha)[\"']?\s*:")
_LINEAR_EASE = re.compile(r"(?<![\w$.-])[\"']?ease[\"']?\s*:\s*[\"'](?:none|linear)[\"']")


def _strip_comments(text):
    """Blank out comments but keep every newline, so line numbers still match the file."""
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    text = re.sub(r"/\*.*?\*/", blank, text, flags=re.S)
    return re.sub(r"(?<![:\"'\w\\])//[^\n]*", blank, text)


def _call_args(text, start):
    """Text from an opening paren to its match (bounded), or '' if unbalanced."""
    depth = 0
    for i in range(start, min(len(text), start + 4000)):
        c = text[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return ""


def audit_text(text, name="<text>"):
    """Findings for one source text: dicts with level, rule, file, line, what, fix."""
    raw_lines = text.splitlines()
    skip = {i + 1 for i, ln in enumerate(raw_lines) if "audit-ok" in ln}
    clean = _strip_comments(text)
    found = []
    for n, ln in enumerate(clean.splitlines(), 1):
        if n in skip:
            continue
        for level, rule, pat, what, fix in AUDIT_LINE_RULES:
            if re.search(pat, ln):
                found.append({"level": level, "rule": rule, "file": name, "line": n, "what": what, "fix": fix})
    for m in _TWEEN_CALL.finditer(clean):
        n = clean.count("\n", 0, m.start()) + 1
        if n in skip:
            continue
        args = _call_args(clean, m.end() - 1)
        if not args:
            continue
        if _LAYOUT_KEY.search(args):
            found.append({"level": "WARN", "rule": "layout-tween", "file": name, "line": n,
                          "what": "tween on a layout property (width, height, top, left, margin, padding)",
                          "fix": "move with x, y, scale or clip-path; a named one-shape morph gets `audit-ok` and a reason"})
        # Linear is fine on a cut-to-cut drift or Ken Burns (no fade). An entrance or exit is not.
        if _LINEAR_EASE.search(args) and _POS_KEY.search(args) and _FADE_KEY.search(args):
            found.append({"level": "WARN", "rule": "linear-move", "file": name, "line": n,
                          "what": "entrance or exit that moves on a linear ease",
                          "fix": "ease out on entrances, in on exits, in-out on moves; linear is for rotation, progress and timers"})
    found.sort(key=lambda f: (f["line"], f["rule"]))
    return found


def _audit_files(target):
    t = Path(target)
    if t.is_file():
        return [t]
    out = []
    for f in sorted(t.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in AUDIT_EXT:
            continue
        if AUDIT_SKIP_DIRS.intersection(f.relative_to(t).parts) or ".min." in f.name:
            continue
        if f.stat().st_size > AUDIT_MAX_BYTES:
            continue
        out.append(f)
    return out


def audit(target, json_out=None):
    """Audit every comp source under target. Returns the report dict; level is the worst finding."""
    base = Path(target) if Path(target).is_dir() else Path(target).parent
    files = []
    for f in _audit_files(target):
        rel = str(f.relative_to(base)) if base in f.parents or f.parent == base else str(f)
        found = audit_text(f.read_text(errors="replace"), rel)
        worst = "FAIL" if any(x["level"] == "FAIL" for x in found) else "WARN" if found else "PASS"
        files.append({"file": rel, "level": worst, "findings": found})
    levels = {x["level"] for x in files}
    level = "FAIL" if "FAIL" in levels else "WARN" if "WARN" in levels else "PASS"
    rep = {"target": str(target), "level": level, "files": files}
    if json_out:
        Path(json_out).write_text(json.dumps(rep, indent=2))
    return rep


def print_audit(rep):
    if not rep["files"]:
        print(f"audit: no composition sources under {rep['target']}")
        return
    for f in rep["files"]:
        if not f["findings"]:
            continue
        print(f"{f['level']:4} {f['file']}")
        for x in f["findings"]:
            print(f"     {x['level']:4} {x['rule']} line {x['line']}: {x['what']}. Fix: {x['fix']}.")
    clean = [f["file"] for f in rep["files"] if not f["findings"]]
    if clean:
        print(f"PASS {len(clean)} file(s) clean")
    print(f"audit -> {rep['level']}")


def auto_audit(comp_path, strict=False):
    """Run motion audit during render (WARNING-ONLY mode by default).

    Returns a single-line summary string suitable for printing.
    In default mode (strict=False), findings are logged but never affect exit status.
    In strict mode (strict=True or REELSMITH_AUDIT_STRICT=1), FAIL findings stop the render.

    Args:
        comp_path: Path to composition directory or file
        strict: If True, treat FAIL findings as errors (default: False)

    Returns:
        str: One-line summary for logging
    """
    strict = strict or os.environ.get("REELSMITH_AUDIT_STRICT") == "1"

    if not comp_path or not Path(comp_path).exists():
        msg = f"motion audit SKIPPED: path not found: {comp_path}"
        print(msg)
        return msg

    try:
        rep = audit(comp_path)

        # Count findings by severity
        fail_count = sum(len([x for x in f["findings"] if x["level"] == "FAIL"]) for f in rep["files"])
        warn_count = sum(len([x for x in f["findings"] if x["level"] == "WARN"]) for f in rep["files"])

        # Build summary
        if fail_count == 0 and warn_count == 0:
            summary = "motion audit: clean"
        elif fail_count > 0:
            summary = f"motion audit: {fail_count} FAIL, {warn_count} WARN"
        else:
            summary = f"motion audit: {warn_count} warnings"

        # Print findings if any
        if fail_count > 0 or warn_count > 0:
            print_audit(rep)

        print(summary)

        # In strict mode, FAIL findings stop the render
        if strict and fail_count > 0:
            raise SystemExit(f"motion audit failed in strict mode: {fail_count} FAIL findings")

        return summary

    except Exception as e:
        msg = f"motion audit ERROR: {type(e).__name__}: {e}"
        print(msg)
        return msg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("check"); p.add_argument("video"); p.add_argument("--out", required=True); p.add_argument("--preset")
    p.add_argument("--expect-seconds", type=float); p.add_argument("--music-credits", "--credits", dest="credits"); p.add_argument("--job", help="job.json from reelsmith.py render (scene frames + timing checks)")
    p = sp.add_parser("approve"); p.add_argument("dir"); p.add_argument("--by", required=True)
    p = sp.add_parser("status"); p.add_argument("dir")
    p = sp.add_parser("audit"); p.add_argument("target"); p.add_argument("--json", dest="json_out")
    p = sp.add_parser("pace", help="Pace / weak-second review (wraps pace_review.py)")
    p.add_argument("video"); p.add_argument("--out", type=Path); p.add_argument("--strip", type=Path)
    p.add_argument("--tail", type=float, default=1.2); p.add_argument("--window", type=float, default=1.4)
    p.add_argument("--dead", type=float, default=2.0)
    p = sp.add_parser("clip-qa", help="Per-clip editorial QA (wraps clip_qa.py)")
    p.add_argument("video"); p.add_argument("--out", type=Path)
    p.add_argument("--mode", default=None); p.add_argument("--fixtures", type=Path)
    p = sp.add_parser("caption-silence", help="SRT vs silencedetect overlap + optional review.html")
    p.add_argument("video"); p.add_argument("captions")
    p.add_argument("--silence-db", type=float, default=-35.0)
    p.add_argument("--min-silence", type=float, default=0.5)
    p.add_argument("--min-overlap", type=float, default=0.5)
    p.add_argument("--report", type=Path, help="Write offline review.html timeline")
    p.add_argument("--include-captions", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")
    p = sp.add_parser("levels", help="Broadcast luma/chroma legal-range check")
    p.add_argument("video")
    p.add_argument("--standard", choices=["bt709", "ebu-r103"], default="bt709")
    p.add_argument("--tolerance", type=float, default=1.0)
    p.add_argument("--sample-frames", type=int, default=120)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")
    p = sp.add_parser("compare", help="SSIM/PSNR changed-span QA")
    p.add_argument("path"); p.add_argument("reference")
    p.add_argument("--expect-changed", action="append", default=[])
    p.add_argument("--ssim-warn", type=float, default=0.98)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")
    p = sp.add_parser("reading-check", help="Pre-render kinetic reading-time guard")
    p.add_argument("cues")
    p.add_argument("--bpm", type=float)
    p.add_argument("--wpm", type=float, default=240.0)
    p.add_argument("--min-seconds-per-word", type=float, default=0.22)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "audit":
        if not Path(a.target).exists():
            sys.exit(f"no such path: {a.target}")
        rep = audit(a.target, a.json_out)
        print_audit(rep)
        sys.exit(1 if rep["level"] == "FAIL" else 0)
    if a.cmd == "pace":
        sys.path.insert(0, str(HERE))
        import pace_review
        argv = [str(a.video), "--tail", str(a.tail), "--window", str(a.window), "--dead", str(a.dead)]
        if a.out:
            argv += ["--out", str(a.out)]
        if a.strip:
            argv += ["--strip", str(a.strip)]
        sys.exit(pace_review.main(argv))
    if a.cmd == "clip-qa":
        sys.path.insert(0, str(HERE))
        import clip_qa
        argv = ["analyze"]
        if a.video:
            argv.append(str(a.video))
        if a.out:
            argv += ["--out", str(a.out)]
        if a.mode:
            argv += ["--mode", str(a.mode)]
        if a.fixtures:
            argv += ["--fixtures", str(a.fixtures)]
        sys.exit(clip_qa.main(argv))
    if a.cmd == "caption-silence":
        sys.path.insert(0, str(HERE))
        import caption_silence_qa
        argv = [str(a.video), str(a.captions),
                "--silence-db", str(a.silence_db),
                "--min-silence", str(a.min_silence),
                "--min-overlap", str(a.min_overlap)]
        if a.report:
            argv += ["--report", str(a.report)]
        if a.include_captions:
            argv.append("--include-captions")
        if a.compact_json:
            argv.append("--compact-json")
        elif a.json:
            argv.append("--json")
        sys.exit(caption_silence_qa.main(argv))
    if a.cmd == "levels":
        sys.path.insert(0, str(HERE))
        import clip_cut_qa
        argv = ["levels", str(a.video), "--standard", a.standard,
                "--tolerance", str(a.tolerance), "--sample-frames", str(a.sample_frames)]
        if a.compact_json:
            argv.append("--compact-json")
        elif a.json:
            argv.append("--json")
        sys.exit(clip_cut_qa.main(argv))
    if a.cmd == "compare":
        sys.path.insert(0, str(HERE))
        import clip_cut_qa
        argv = ["compare", str(a.path), str(a.reference), "--ssim-warn", str(a.ssim_warn)]
        for span in a.expect_changed or []:
            argv += ["--expect-changed", span]
        if a.compact_json:
            argv.append("--compact-json")
        elif a.json:
            argv.append("--json")
        sys.exit(clip_cut_qa.main(argv))
    if a.cmd == "reading-check":
        sys.path.insert(0, str(HERE))
        import kinetic_beat
        argv = ["reading-check", str(a.cues), "--wpm", str(a.wpm),
                "--min-seconds-per-word", str(a.min_seconds_per_word)]
        if a.bpm is not None:
            argv += ["--bpm", str(a.bpm)]
        if a.compact_json:
            argv.append("--compact-json")
        elif a.json:
            argv.append("--json")
        sys.exit(kinetic_beat.main(argv))
    if a.cmd == "check":
        res = check(a.video, a.out, a.preset, a.expect_seconds, a.credits, a.job)
        sys.exit(0 if res["auto_pass"] else 1)
    f = Path(a.dir) / "review.json"
    if not f.exists():
        sys.exit(f"no review at {f}; run review.py check first")
    js = json.loads(f.read_text())
    if a.cmd == "approve":
        js.update(approved=True, approved_by=a.by, approved_at=time.strftime("%Y-%m-%d %H:%M %Z"))
        f.write_text(json.dumps(js, indent=2)); print(f"approved by {a.by}")
    else:
        print("approved" if js.get("approved") else "NOT approved"); sys.exit(0 if js.get("approved") else 1)


def mono_below_hz(audio: "np.ndarray", cutoff_hz: float = 140.0, sr: int = 48000) -> "np.ndarray":
    """
    Mono fold below a cutoff frequency for better bass compatibility.

    Adapted from ReelCue studio_mixer.py mono_below_hz (MIT License).
    Copyright (c) 2026 ReelCue contributors.

    Requires scipy.

    Args:
        audio: Stereo audio array (N, 2)
        cutoff_hz: Frequency below which to fold to mono (default 140 Hz)
        sr: Sample rate (default 48000)

    Returns:
        Processed stereo audio with mono low end
    """
    try:
        import numpy as np
        from scipy import signal
    except ImportError:
        raise ImportError("mono_below_hz requires scipy and numpy")

    mid = 0.5 * (audio[:, 0] + audio[:, 1])
    side = 0.5 * (audio[:, 0] - audio[:, 1])

    # High-pass filter the side channel
    nyq = 0.5 * sr
    c = min(max(cutoff_hz, 5.0), nyq * 0.96)
    sos = signal.butter(2, c, btype="highpass", fs=sr, output="sos")
    side_hp = signal.sosfilt(sos, side, axis=0)

    return np.stack([mid + side_hp, mid - side_hp], axis=1)


def full_mix_qc_report(
    audio_path: str,
    sr: int = 48000,
    output_json: str = None,
) -> dict:
    """
    Comprehensive studio mix QC report: band balance, mono compatibility, stereo width.

    Adapted from ReelCue studio_mixer.py full_mix_qc_report (MIT License).
    Copyright (c) 2026 ReelCue contributors.

    Requires scipy, numpy, librosa, and soundfile.

    Args:
        audio_path: Path to WAV file to analyze
        sr: Sample rate (default 48000)
        output_json: Optional path to write JSON report

    Returns:
        Dictionary with QC metrics
    """
    try:
        import numpy as np
        import librosa
        import soundfile as sf
        import hashlib
        import math
        import re
        from scipy import signal
    except ImportError:
        raise ImportError("full_mix_qc_report requires scipy, numpy, librosa, and soundfile")

    # Load audio
    audio, file_sr = sf.read(audio_path, always_2d=True)
    if file_sr != sr:
        print(f"Warning: file sample rate {file_sr} != expected {sr}, using file rate")
        sr = file_sr

    # Stereo analysis
    mono = 0.5 * (audio[:, 0] + audio[:, 1])
    side = 0.5 * (audio[:, 0] - audio[:, 1])
    rms_st = math.sqrt(float(np.mean(audio ** 2)) + 1e-12)
    rms_m = math.sqrt(float(np.mean(mono ** 2)) + 1e-12)
    rms_s = math.sqrt(float(np.mean(side ** 2)) + 1e-12)
    side_ratio = rms_s / (rms_m + 1e-12)
    mono_loss_db = 20.0 * math.log10((rms_m + 1e-12) / (rms_st + 1e-12))
    lr_delta_db = 20.0 * math.log10(
        (math.sqrt(float(np.mean(audio[:, 0] ** 2)) + 1e-12))
        / (math.sqrt(float(np.mean(audio[:, 1] ** 2)) + 1e-12))
    )

    # Spectral band analysis
    S = np.abs(librosa.stft(mono.astype(np.float32), n_fft=4096, hop_length=1024)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=4096)
    tot = float(np.sum(S)) + 1e-12
    bands = {}
    for bn, f1, f2 in [
        ("Sub", 20, 60),
        ("Bass", 60, 250),
        ("LowMid", 250, 800),
        ("Mid", 800, 2500),
        ("Pres", 2500, 6000),
        ("Air", 6000, 16000),
    ]:
        bands[bn] = round(100.0 * float(np.sum(S[(freqs >= f1) & (freqs < f2)])) / tot, 2)

    # Loudness via ffmpeg
    ln = {}
    try:
        cmd = [
            "ffmpeg", "-hide_banner", "-nostats", "-i", audio_path,
            "-af", "loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json",
            "-f", "null", "-",
        ]
        res = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", check=True)
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, re.DOTALL)
        if m:
            ln = json.loads(m.group(0))
    except Exception as e:
        print(f"Warning: could not measure loudness: {e}")

    # SHA-256
    wav_sha256 = ""
    try:
        h = hashlib.sha256()
        with open(audio_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        wav_sha256 = h.hexdigest()
    except Exception:
        pass

    report = {
        "file": str(audio_path),
        "sr": sr,
        "duration_s": round(len(audio) / float(sr), 3),
        "wav_sha256": wav_sha256,
        "ebu_r128": ln,
        "side_ratio": round(side_ratio, 4),
        "lr_delta_db": round(lr_delta_db, 3),
        "mono_fold_db": round(mono_loss_db, 3),
        "bands_pct": bands,
    }

    # Print report
    print(f"\n==================== FULL MIX QC REPORT ====================")
    print(f"  [FILE      ] {audio_path}")
    if ln:
        print(f"  [EBU R128  ] Integrated={ln.get('input_i')} LUFS | TruePeak={ln.get('input_tp')} dBTP | LRA={ln.get('input_lra')} LU")
    print(f"  [STEREO    ] SideRatio={side_ratio:.3f} | L/R Delta={lr_delta_db:+.2f} dB | MonoFold={mono_loss_db:+.2f} dB")
    print(f"  [SPECTRUM  ] Bands(%): {bands}")

    # Note phone speaker risk
    sub_bass_total = bands.get("Sub", 0) + bands.get("Bass", 0)
    if sub_bass_total > 70:
        print(f"  [WARNING   ] Sub+Bass = {sub_bass_total:.1f}% of power. Phone speakers may lose the low end.")

    if output_json:
        Path(output_json).write_text(json.dumps(report, indent=2))
        print(f"\n  Report written to {output_json}")

    return report


if __name__ == "__main__":
    main()
