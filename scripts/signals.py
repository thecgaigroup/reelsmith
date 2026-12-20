#!/usr/bin/env python3
"""Per-second signal extraction for gaming / stream highlight fusion.

Produces a signals.json timeline used by --mode gaming (and optionally by
stream-highlights). Default path is FFmpeg/ffprobe + Python stdlib. NumPy and
OpenCV are used when installed for faster motion / flash analysis; they are
never required.

  signals.py extract VIDEO --out signals.json [--sample-fps 2]

signals.json:
  {
    "duration": 120.5,
    "sample_hz": 1.0,
    "seconds": [
      {"t": 0, "loudness": 0.4, "loudness_jump": 0.1, "voice_band": 0.2,
       "onset": 0.0, "motion": 0.1, "flash": 0.0, "scene_cut": 0.0,
       "letterbox": 0.0, "cutscene": 0.0},
      ...
    ]
  }

Techniques are standard DSP / computer-vision practices (RMS, spectral band
energy, frame differencing, flash detection). No AGPL / noncommercial code.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Raised-voice / shout band (Hz) — mid-high energy often rises with excitement.
VOICE_BAND_LO = 2000.0
VOICE_BAND_HI = 4000.0
AUDIO_SR = 8000  # analysis sample rate for stdlib / FFmpeg PCM path


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def _have_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def _have_cv2():
    try:
        import cv2  # noqa: F401
        return True
    except ImportError:
        return False


def probe_duration(video_path) -> float:
    r = _sh([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ], text=True)
    text = (r.stdout or "").strip()
    if not text:
        raise SystemExit(f"Could not probe duration for {video_path}")
    return float(text)


def probe_video_size(video_path):
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json", str(video_path),
    ], text=True)
    data = json.loads(r.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        return 1920, 1080
    return int(streams[0]["width"]), int(streams[0]["height"])


def _empty_second(t: int) -> dict:
    return {
        "t": int(t),
        "loudness": 0.0,
        "loudness_jump": 0.0,
        "voice_band": 0.0,
        "onset": 0.0,
        "motion": 0.0,
        "flash": 0.0,
        "scene_cut": 0.0,
        "letterbox": 0.0,
        "cutscene": 0.0,
    }


def _db_to_unit(db: float, floor: float = -45.0, ceiling: float = 0.0) -> float:
    """Map dBFS into [0, 1]."""
    if db is None or math.isinf(db) or math.isnan(db):
        return 0.0
    return max(0.0, min(1.0, (db - floor) / max(1e-6, ceiling - floor)))


def extract_loudness_per_second(video_path, duration: float) -> list[float]:
    """Baseline-friendly loudness (0-1) per whole second via ffmpeg volumedetect."""
    n = max(1, int(math.ceil(duration)))
    out = [0.0] * n
    for t in range(n):
        r = _sh([
            "ffmpeg", "-hide_banner", "-nostats",
            "-ss", str(t), "-t", "1",
            "-i", str(video_path),
            "-vn", "-af", "volumedetect",
            "-f", "null", "-",
        ], text=True, stderr=subprocess.STDOUT)
        blob = r.stdout or r.stderr or ""
        m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", blob)
        if m:
            out[t] = _db_to_unit(float(m.group(1)))
        else:
            out[t] = 0.0
    return out


def loudness_jumps(loudness: list[float], baseline_window: int = 8) -> list[float]:
    """Baseline-relative loudness jump (0-1) for each second."""
    jumps = []
    for i, val in enumerate(loudness):
        start = max(0, i - baseline_window)
        window = loudness[start:i] or loudness[: max(1, min(3, len(loudness)))]
        mean = sum(window) / len(window)
        var = sum((x - mean) ** 2 for x in window) / max(1, len(window) - 1)
        std = max(0.05, var ** 0.5)
        z = max(0.0, (val - mean) / std)
        jumps.append(round(min(1.0, z / 2.5), 4))
    return jumps


def _pcm_s16le_mono(video_path, duration: float, sr: int = AUDIO_SR) -> bytes:
    """Decode mono s16le PCM via FFmpeg (stdlib-friendly)."""
    r = _sh([
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-i", str(video_path),
        "-t", f"{duration:.3f}",
        "-vn", "-ac", "1", "-ar", str(sr),
        "-f", "s16le", "-",
    ])
    if r.returncode != 0:
        return b""
    return r.stdout or b""


def extract_voice_band_and_onsets(video_path, duration: float) -> tuple[list[float], list[float]]:
    """Raised-voice band energy (2–4 kHz) and onset/transient density per second.

    Uses a simple Goertzel-style band proxy on short windows when NumPy is
    unavailable: high-pass difference of successive samples as a transient
    detector, plus a mid-high energy estimate from absolute first differences
    after a crude DC block (stdlib path). With NumPy, uses FFT band power.
    """
    n = max(1, int(math.ceil(duration)))
    voice = [0.0] * n
    onset = [0.0] * n
    pcm = _pcm_s16le_mono(video_path, duration, AUDIO_SR)
    if not pcm:
        return voice, onset

    n_samples = len(pcm) // 2
    if n_samples < AUDIO_SR // 4:
        return voice, onset

    if _have_numpy():
        import numpy as np
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        for t in range(n):
            a = t * AUDIO_SR
            b = min(len(samples), a + AUDIO_SR)
            if b - a < 256:
                continue
            chunk = samples[a:b]
            # Onset: mean absolute first difference (transient density)
            diff = np.abs(np.diff(chunk))
            onset[t] = float(min(1.0, diff.mean() * 8.0))
            # Voice band via rFFT
            spec = np.fft.rfft(chunk * np.hanning(len(chunk)))
            freqs = np.fft.rfftfreq(len(chunk), d=1.0 / AUDIO_SR)
            mag2 = (spec.real ** 2 + spec.imag ** 2)
            band = (freqs >= VOICE_BAND_LO) & (freqs <= VOICE_BAND_HI)
            total = float(mag2.sum()) + 1e-12
            band_p = float(mag2[band].sum())
            voice[t] = float(min(1.0, (band_p / total) * 4.0))
        return [round(v, 4) for v in voice], [round(v, 4) for v in onset]

    # Stdlib path: unpack as ints
    samples = struct.unpack(f"<{n_samples}h", pcm[: n_samples * 2])
    for t in range(n):
        a = t * AUDIO_SR
        b = min(n_samples, a + AUDIO_SR)
        if b - a < 256:
            continue
        chunk = samples[a:b]
        # Transient density
        diffs = [abs(chunk[i] - chunk[i - 1]) for i in range(1, len(chunk))]
        mean_diff = sum(diffs) / max(1, len(diffs))
        onset[t] = min(1.0, (mean_diff / 32768.0) * 8.0)
        # Crude high-band proxy: energy of successive differences (emphasizes
        # mid/high content relative to slow envelopes)
        abs_amp = sum(abs(x) for x in chunk) / max(1, len(chunk)) / 32768.0
        voice[t] = min(1.0, (mean_diff / 32768.0) / max(0.02, abs_amp + 0.02) * 0.5)
    return [round(v, 4) for v in voice], [round(v, 4) for v in onset]


def _frame_gray_bytes(video_path, t: float, w: int = 160, h: int = 90) -> bytes | None:
    r = _sh([
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-ss", f"{t:.3f}", "-i", str(video_path),
        "-frames:v", "1",
        "-vf", f"scale={w}:{h},format=gray",
        "-f", "rawvideo", "-",
    ])
    if r.returncode != 0 or not r.stdout:
        return None
    expected = w * h
    if len(r.stdout) < expected:
        return None
    return r.stdout[:expected]


def _mean_abs_diff(a: bytes, b: bytes) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    total = 0
    for i in range(len(a)):
        total += abs(a[i] - b[i])
    return total / (len(a) * 255.0)


def _mean_luma(frame: bytes) -> float:
    if not frame:
        return 0.0
    return sum(frame) / (len(frame) * 255.0)


def _letterbox_ratio(frame: bytes, w: int, h: int, thresh: int = 18) -> float:
    """Fraction of top+bottom rows that look like letterbox bars."""
    if not frame or len(frame) < w * h:
        return 0.0
    rows =  max(1, h // 10)
    dark = 0
    total = rows * 2
    for y in list(range(rows)) + list(range(h - rows, h)):
        row = frame[y * w:(y + 1) * w]
        if sum(row) / len(row) < thresh:
            dark += 1
    return dark / total


def extract_visual_signals(video_path, duration: float, sample_fps: float = 2.0
                           ) -> tuple[list[float], list[float], list[float], list[float], list[float]]:
    """Motion, flash, scene-cut density, letterbox, cutscene flags per second."""
    n = max(1, int(math.ceil(duration)))
    motion = [0.0] * n
    flash = [0.0] * n
    scene = [0.0] * n
    letterbox = [0.0] * n
    cutscene = [0.0] * n

    w, h = 160, 90
    # Sample a few frames per second
    step = 1.0 / max(0.5, sample_fps)
    prev = None
    prev_luma = None
    per_sec_motion: dict[int, list[float]] = {}
    per_sec_flash: dict[int, list[float]] = {}
    per_sec_scene: dict[int, list[float]] = {}
    per_sec_letter: dict[int, list[float]] = {}

    t = 0.0
    while t < duration:
        frame = _frame_gray_bytes(video_path, t, w, h)
        sec = int(t)
        if frame is None:
            t += step
            continue
        luma = _mean_luma(frame)
        lb = _letterbox_ratio(frame, w, h)
        per_sec_letter.setdefault(sec, []).append(lb)

        if prev is not None:
            mad = _mean_abs_diff(prev, frame)
            per_sec_motion.setdefault(sec, []).append(mad)
            # Scene cut: large sudden change
            per_sec_scene.setdefault(sec, []).append(1.0 if mad > 0.22 else 0.0)
            # Flash: luma spike
            if prev_luma is not None:
                delta = luma - prev_luma
                per_sec_flash.setdefault(sec, []).append(1.0 if delta > 0.35 else 0.0)

        prev = frame
        prev_luma = luma
        t += step

    for sec in range(n):
        mvals = per_sec_motion.get(sec) or [0.0]
        fvals = per_sec_flash.get(sec) or [0.0]
        svals = per_sec_scene.get(sec) or [0.0]
        lvals = per_sec_letter.get(sec) or [0.0]
        motion[sec] = round(min(1.0, sum(mvals) / len(mvals) * 4.0), 4)
        flash[sec] = round(min(1.0, sum(fvals) / len(fvals)), 4)
        scene[sec] = round(min(1.0, sum(svals) / len(svals)), 4)
        letterbox[sec] = round(sum(lvals) / len(lvals), 4)
        # Cutscene heuristic: letterbox + low motion + low onset-friendly stillness
        if letterbox[sec] >= 0.55 and motion[sec] < 0.12:
            cutscene[sec] = 1.0
        elif letterbox[sec] >= 0.4 and motion[sec] < 0.08:
            cutscene[sec] = 0.7
        else:
            cutscene[sec] = 0.0

    # Optional OpenCV optical-flow refinement when available (overwrites motion)
    if _have_cv2() and _have_numpy():
        try:
            motion = _opencv_motion(video_path, duration, n) or motion
        except Exception as exc:  # pragma: no cover - best-effort
            print(f"Warning: OpenCV motion fallback skipped: {exc}", file=sys.stderr)

    return motion, flash, scene, letterbox, cutscene


def _opencv_motion(video_path, duration: float, n: int) -> list[float] | None:
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_step = max(1, int(round(fps / 2.0)))
    prev_gray = None
    buckets: dict[int, list[float]] = {}
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % frame_step != 0:
            idx += 1
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (160, 90))
        t = idx / fps
        sec = int(t)
        if sec >= n:
            break
        if prev_gray is not None:
            # Farneback optical flow magnitude (OpenCV BSD/Apache)
            flow = cv2.calcOpticalFlowFarneback(
                prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0
            )
            mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
            buckets.setdefault(sec, []).append(float(mag.mean()))
        prev_gray = gray
        idx += 1
    cap.release()
    out = [0.0] * n
    for sec, vals in buckets.items():
        if 0 <= sec < n and vals:
            out[sec] = round(min(1.0, (sum(vals) / len(vals)) / 4.0), 4)
    return out


def fuse_second(
    loudness: float,
    loudness_jump: float,
    voice_band: float,
    onset: float,
    motion: float,
    flash: float,
    scene_cut: float,
    letterbox: float,
    cutscene: float,
    weights: dict | None = None,
) -> float:
    """Fuse per-second channels into a highlight affinity score (0-1+).

    Cutscenes / heavy letterbox are down-weighted (caller may still flag for review).
    """
    w = {
        "loudness_jump": 0.25,
        "voice_band": 0.15,
        "onset": 0.25,
        "motion": 0.20,
        "flash": 0.10,
        "scene_cut": 0.05,
    }
    if weights:
        w.update(weights)
    score = (
        w["loudness_jump"] * loudness_jump
        + w["voice_band"] * voice_band
        + w["onset"] * onset
        + w["motion"] * motion
        + w["flash"] * flash
        + w["scene_cut"] * scene_cut
    )
    # Soften absolute loudness slightly so quiet chaos still ranks via onset/motion
    score = 0.85 * score + 0.15 * loudness
    if cutscene >= 0.5:
        score *= 0.25
    elif letterbox >= 0.5:
        score *= 0.55
    return round(max(0.0, score), 4)


def build_signals(
    loudness: list[float],
    voice_band: list[float],
    onset: list[float],
    motion: list[float],
    flash: list[float],
    scene_cut: list[float],
    letterbox: list[float],
    cutscene: list[float],
    weights: dict | None = None,
) -> dict:
    """Assemble signals.json structure from parallel per-second arrays (testable)."""
    n = max(
        len(loudness), len(voice_band), len(onset), len(motion),
        len(flash), len(scene_cut), len(letterbox), len(cutscene), 1,
    )

    def pad(xs):
        xs = list(xs) + [0.0] * n
        return xs[:n]

    loudness = pad(loudness)
    voice_band = pad(voice_band)
    onset = pad(onset)
    motion = pad(motion)
    flash = pad(flash)
    scene_cut = pad(scene_cut)
    letterbox = pad(letterbox)
    cutscene = pad(cutscene)
    jumps = loudness_jumps(loudness)

    seconds = []
    for t in range(n):
        row = _empty_second(t)
        row.update({
            "loudness": round(loudness[t], 4),
            "loudness_jump": jumps[t],
            "voice_band": round(voice_band[t], 4),
            "onset": round(onset[t], 4),
            "motion": round(motion[t], 4),
            "flash": round(flash[t], 4),
            "scene_cut": round(scene_cut[t], 4),
            "letterbox": round(letterbox[t], 4),
            "cutscene": round(cutscene[t], 4),
            "score": fuse_second(
                loudness[t], jumps[t], voice_band[t], onset[t], motion[t],
                flash[t], scene_cut[t], letterbox[t], cutscene[t], weights,
            ),
        })
        seconds.append(row)
    return {
        "duration": float(n),
        "sample_hz": 1.0,
        "seconds": seconds,
    }


def extract_signals(video_path, sample_fps: float = 2.0, weights: dict | None = None) -> dict:
    """Extract full signals.json for a video."""
    duration = probe_duration(video_path)
    print(f"Extracting signals ({duration:.1f}s)...", file=sys.stderr)
    loudness = extract_loudness_per_second(video_path, duration)
    voice, onset = extract_voice_band_and_onsets(video_path, duration)
    motion, flash, scene, letterbox, cutscene = extract_visual_signals(
        video_path, duration, sample_fps=sample_fps
    )
    doc = build_signals(
        loudness, voice, onset, motion, flash, scene, letterbox, cutscene, weights
    )
    doc["duration"] = float(duration)
    doc["source"] = str(video_path)
    doc["backends"] = {
        "numpy": _have_numpy(),
        "opencv": _have_cv2(),
    }
    return doc


def window_signal_score(signals: dict, start: float, end: float) -> dict:
    """Aggregate signal score over [start, end)."""
    secs = signals.get("seconds") or []
    rows = [s for s in secs if start <= float(s["t"]) < end]
    if not rows:
        return {"score": 0.0, "cutscene": 0.0, "letterbox": 0.0, "peak_t": start}
    score = sum(float(r.get("score", 0)) for r in rows) / len(rows)
    cutscene = max(float(r.get("cutscene", 0)) for r in rows)
    letterbox = max(float(r.get("letterbox", 0)) for r in rows)
    peak = max(rows, key=lambda r: float(r.get("score", 0)))
    return {
        "score": round(score, 4),
        "cutscene": cutscene,
        "letterbox": letterbox,
        "peak_t": float(peak["t"]),
        "onset": round(sum(float(r.get("onset", 0)) for r in rows) / len(rows), 4),
        "motion": round(sum(float(r.get("motion", 0)) for r in rows) / len(rows), 4),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["extract"], help="Action to perform")
    parser.add_argument("video", help="Input video")
    parser.add_argument("--out", required=True, help="Output signals.json")
    parser.add_argument("--sample-fps", type=float, default=2.0,
                       help="Visual sample rate for motion/flash (default 2)")
    args = parser.parse_args()
    if args.action == "extract":
        doc = extract_signals(args.video, sample_fps=args.sample_fps)
        Path(args.out).write_text(json.dumps(doc, indent=2))
        print(f"Wrote {args.out} ({len(doc['seconds'])} seconds)", file=sys.stderr)


if __name__ == "__main__":
    main()
