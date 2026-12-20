#!/usr/bin/env python3
"""Offline tests for decoded-export, title-persistence, and muted phone-width QA."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review


def _have_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


def make_video(path: Path, seconds=2.0, fps=30, pattern="testsrc2", size="320x240"):
    src = f"{pattern}=size={size}:rate={fps}:duration={seconds}"
    if pattern == "color":
        src = f"color=c=0x336699:s={size}:r={fps}:d={seconds}"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", src,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True)
    return path


def make_one_frame_flash(path: Path, fps=30, hold_s=1.5):
    """Frame 0 is white; the rest is a dark hold — classic 1-frame title flash."""
    tmp = path.parent
    flash = tmp / "flash.mp4"
    hold = tmp / "hold.mp4"
    # Exactly one frame of white at fps.
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=white:s=320x240:r={fps}:d={1 / fps}",
        "-frames:v", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(flash),
    ], check=True, capture_output=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=0x101010:s=320x240:r={fps}:d={hold_s}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(hold),
    ], check=True, capture_output=True)
    lst = tmp / "c.txt"
    lst.write_text(f"file '{flash}'\nfile '{hold}'\n")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(lst), "-c", "copy", str(path),
    ], check=True, capture_output=True)
    return path


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestDecodedExport(unittest.TestCase):
    def test_clean_export_passes(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_video(Path(td) / "ok.mp4", seconds=2.0)
            r = review.check_decoded_export(v)
            self.assertEqual(r["level"], "PASS", r)
            self.assertTrue(r["pts_monotonic"])
            self.assertTrue(r["seek_ok"])
            self.assertEqual(r["packet_frames"], r["decoded_frames"])
            self.assertGreater(r["decoded_frames"], 10)

    def test_corrupt_file_warns(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.mp4"
            bad.write_bytes(b"not a video")
            r = review.check_decoded_export(bad)
            self.assertIn(r["level"], ("WARN", "FAIL"))
            self.assertTrue(r.get("error") or r.get("detail"))


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestTitlePersistence(unittest.TestCase):
    def test_stable_open_passes(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_video(Path(td) / "stable.mp4", seconds=1.5, pattern="color")
            r = review.check_title_persistence(v, fps=30)
            self.assertFalse(r["flagged"], r)
            self.assertEqual(r["level"], "PASS")

    def test_one_frame_flash_warns(self):
        with tempfile.TemporaryDirectory() as td:
            v = make_one_frame_flash(Path(td) / "flash.mp4", fps=30)
            r = review.check_title_persistence(v, fps=30)
            self.assertTrue(r["flagged"], r)
            self.assertEqual(r["level"], "WARN")
            self.assertGreaterEqual(r["frame0_vs_1"], 18.0)


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestMutedPhoneWidth(unittest.TestCase):
    def test_writes_phone_mute_strip(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            v = make_video(td / "v.mp4", seconds=3.0, size="1080x1920")
            p = review.probe(v)
            r = review.muted_phone_width_pass(v, td, p)
            self.assertEqual(r["level"], "PASS", r)
            self.assertEqual(r["width"], review.PHONE_WIDTH_VERTICAL)
            self.assertEqual(r["tiles"], review.PHONE_MUTE_TILES)
            self.assertTrue(Path(r["path"]).exists())
            self.assertGreater(Path(r["path"]).stat().st_size, 200)


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestReviewCheckIntegration(unittest.TestCase):
    def test_check_includes_new_rows(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            v = make_video(td / "clip.mp4", seconds=3.0)
            out = td / "_review"
            res = review.check(str(v), str(out))
            names = {row["check"] for row in res["rows"]}
            self.assertIn("decoded export", names)
            self.assertIn("title persistence", names)
            self.assertIn("muted phone-width", names)
            self.assertTrue((out / "phone_mute.jpg").exists())
            self.assertTrue((out / "review.json").exists())
            # Pace may WARN on very short clips if analyzer is picky; presence is enough.
            self.assertTrue(
                any(n.startswith("pace") for n in names) or (out / "pace.json").exists()
            )


if __name__ == "__main__":
    unittest.main()
