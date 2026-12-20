#!/usr/bin/env python3
"""Offline unit tests for pace_review.py (weak-second / motion-energy analyzer).

Synthetic clips only; requires ffmpeg. NumPy optional (stdlib fallback covered).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pace_review


def _have_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


def make_static_video(path: Path, seconds=5.0, fps=30, color="0x202020"):
    """Solid-color MP4 (near-zero motion energy)."""
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r={fps}:d={seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(path),
    ], check=True, capture_output=True)
    return path


def make_busy_video(path: Path, seconds=5.0, fps=30):
    """High-motion test pattern (smptebars + scroll-like geq change)."""
    # testsrc2 has continuous motion; good busy baseline.
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(path),
    ], check=True, capture_output=True)
    return path


def make_static_then_busy(path: Path, static_s=3.0, busy_s=3.0, fps=30):
    """Concat a static hold then a busy pattern (flags a dead stretch up front)."""
    tmp = path.parent
    a = tmp / "a.mp4"
    b = tmp / "b.mp4"
    make_static_video(a, seconds=static_s, fps=fps, color="0x101010")
    make_busy_video(b, seconds=busy_s, fps=fps)
    lst = tmp / "concat.txt"
    lst.write_text(f"file '{a}'\nfile '{b}'\n")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(lst), "-c", "copy", str(path),
    ], check=True, capture_output=True)
    return path


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestPaceReview(unittest.TestCase):
    def test_probe_packets_monotonic(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_static_video(Path(td) / "s.mp4", seconds=2.0)
            (w, h), pts, dur = pace_review.probe_packets(v)
            self.assertGreater(w, 0)
            self.assertGreater(h, 0)
            self.assertGreaterEqual(len(pts), 2)
            self.assertEqual(pts[0], 0.0)
            self.assertTrue(all(b > a for a, b in zip(pts, pts[1:])))
            self.assertGreater(dur, 1.5)

    def test_static_flags_dead_stretch(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_static_video(Path(td) / "flat.mp4", seconds=5.0)
            report = pace_review.analyze(v, tail=0.5, window=1.4, dead_s=2.0)
            self.assertGreaterEqual(len(report["dead_stretches"]), 1)
            self.assertLess(report["median_area"], 0.02)
            summary = pace_review.format_summary(report)
            self.assertIn("DEAD", summary)
            self.assertIn(report["file"], summary)

    def test_busy_has_higher_energy_than_static(self):
        with tempfile.TemporaryDirectory() as td:
            flat = make_static_video(Path(td) / "flat.mp4", seconds=4.0)
            busy = make_busy_video(Path(td) / "busy.mp4", seconds=4.0)
            r_flat = pace_review.analyze(flat, tail=0.4, window=1.4, dead_s=2.0)
            r_busy = pace_review.analyze(busy, tail=0.4, window=1.4, dead_s=2.0)
            self.assertGreater(r_busy["median_area"], r_flat["median_area"])
            self.assertGreater(r_busy["broad_fraction"], r_flat["broad_fraction"])

    def test_weak_vs_strong_windows_ranked(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_static_then_busy(Path(td) / "mix.mp4", static_s=3.0, busy_s=3.0)
            report = pace_review.analyze(v, tail=0.5, window=1.4, dead_s=2.0)
            self.assertTrue(report.get("inspect"))
            self.assertTrue(report.get("strongest"))
            # Weakest inspect window should sit earlier (static head) than strongest.
            weak0 = report["inspect"][0]
            strong = report["strongest"]
            self.assertLess(weak0["mean_area"], strong["mean_area"])
            self.assertTrue(report["dead_stretches"])

    def test_cli_writes_json_and_strip(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            v = make_static_then_busy(td / "mix.mp4", static_s=2.5, busy_s=2.5)
            out_json = td / "pace.json"
            strip = td / "strip.jpg"
            rc = pace_review.main([
                str(v), "--out", str(out_json), "--strip", str(strip),
                "--tail", "0.4", "--window", "1.4", "--dead", "2.0",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.exists())
            data = json.loads(out_json.read_text())
            self.assertIn("dead_stretches", data)
            self.assertIn("inspect", data)
            # Strip is best-effort; if present it should be non-trivial.
            if strip.exists():
                self.assertGreater(strip.stat().st_size, 100)

    def test_summarize_rejects_bad_window(self):
        with self.assertRaises(ValueError):
            pace_review.summarize(
                [{"t": 0.2, "frame": 2, "previous": 0, "area": 0.1,
                  "center": 0.1, "outside": 0.1}],
                duration=2.0, window=0.1,
            )


class TestMeasureChangeStdlib(unittest.TestCase):
    def test_identical_frames_zero(self):
        w, h = 8, 8
        buf = bytes([40] * (w * h * 3))
        area, center, outside = pace_review._measure_change(buf, buf, w, h, 3)
        self.assertEqual(area, 0.0)
        self.assertEqual(center, 0.0)

    def test_full_change(self):
        w, h = 8, 8
        a = bytes([0] * (w * h * 3))
        b = bytes([255] * (w * h * 3))
        area, center, outside = pace_review._measure_change(a, b, w, h, 3)
        self.assertEqual(area, 1.0)
        self.assertEqual(center, 1.0)
        self.assertEqual(outside, 1.0)


if __name__ == "__main__":
    unittest.main()
