#!/usr/bin/env python3
"""Unit tests for MIT technique harvests (v5.17.0).

Covers:
  - caption_silence_qa: SRT vs silence overlap + offline review.html
  - kinetic_beat: beat-grid presets + pre-render reading-time check
  - clip_cut_qa: smart-GOP plan, VFR guard, SSIM/PSNR, broadcast levels, compact JSON
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import caption_silence_qa
import clip_cut_qa
import kinetic_beat


def _have_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def make_tone_video(path: Path, seconds=4.0, fps=30, silence_from=None, silence_to=None):
    """CFR MP4 with optional mid-clip silence (tone → anull → tone)."""
    if silence_from is None:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0x303030:s=320x180:r={fps}:d={seconds}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k",
            "-shortest", "-movflags", "+faststart", str(path),
        ], check=True, capture_output=True)
        return path
    # Build tone | silence | tone via concat of three clips.
    tmp = path.parent
    parts = []
    segments = [
        (0.0, silence_from, "tone"),
        (silence_from, silence_to, "silence"),
        (silence_to, seconds, "tone"),
    ]
    for i, (a, b, kind) in enumerate(segments):
        dur = b - a
        if dur <= 0.01:
            continue
        part = tmp / f"part_{i}.mp4"
        if kind == "tone":
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"color=c=0x303030:s=320x180:r={fps}:d={dur}",
                "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(part),
            ], check=True, capture_output=True)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"color=c=0x101010:s=320x180:r={fps}:d={dur}",
                "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono:d={dur}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(part),
            ], check=True, capture_output=True)
        parts.append(part)
    lst = tmp / "concat.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(lst), "-c", "copy", str(path),
    ], check=True, capture_output=True)
    return path


# ── caption_silence_qa ───────────────────────────────────────────────────────

class TestCaptionSilenceParse(unittest.TestCase):
    def test_parse_srt_cues(self):
        srt = (
            "1\n00:00:01,000 --> 00:00:02,500\nHello world\n\n"
            "2\n00:00:03,000 --> 00:00:04,000\nSecond line\n"
        )
        cues = caption_silence_qa.parse_srt_cues(srt)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0]["number"], "1")
        self.assertEqual(cues[0]["start"], 1.0)
        self.assertEqual(cues[0]["end"], 2.5)
        self.assertIn("Hello", cues[0]["text"])

    def test_parse_silence_intervals_merge(self):
        log = (
            "[silencedetect] silence_start: 1.0\n"
            "[silencedetect] silence_end: 2.0 | silence_duration: 1.0\n"
            "[silencedetect] silence_start: 1.8\n"
            "[silencedetect] silence_end: 3.5 | silence_duration: 1.7\n"
        )
        intervals = caption_silence_qa.parse_silence_intervals(log, duration=10)
        self.assertEqual(len(intervals), 1)
        self.assertAlmostEqual(intervals[0][0], 1.0)
        self.assertAlmostEqual(intervals[0][1], 3.5)

    def test_find_silent_cues_overlap(self):
        cues = [
            {"number": "1", "start": 1.0, "end": 3.0, "text": "a"},
            {"number": "2", "start": 5.0, "end": 6.0, "text": "b"},
        ]
        silences = [(1.2, 2.8)]
        warnings = caption_silence_qa.find_silent_cues(cues, silences, min_overlap=0.5)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["cue"], "1")
        self.assertGreaterEqual(warnings[0]["overlap_seconds"], 1.5)
        # Short / no overlap cue stays clean.
        warnings2 = caption_silence_qa.find_silent_cues(cues, [(5.1, 5.2)], min_overlap=0.5)
        self.assertEqual(warnings2, [])

    def test_render_html_report_self_contained(self):
        cues = [{"number": "1", "start": 0.5, "end": 1.5, "text": "Hi"}]
        report = {
            "status": "review",
            "duration_seconds": 5.0,
            "cues": 1,
            "issues": [],
            "warnings": [{
                "code": "caption_overlaps_silence", "cue": "1",
                "silence_start": 0.6, "message": "Review · Cue 1 overlaps silence",
            }],
            "silence_intervals": [{"start": 0.5, "end": 1.2, "duration": 0.7}],
        }
        doc = caption_silence_qa.render_html_report(report, cues, caption_map={"1": "Hi"})
        self.assertIn("<!DOCTYPE html>", doc)
        self.assertIn("data-seek=", doc)
        self.assertIn("seg-warn", doc)
        self.assertIn("seg-silence", doc)
        self.assertIn("Hi", doc)
        # No absolute media paths embedded.
        self.assertNotIn("/home/", doc)
        self.assertNotIn("file://", doc)

    def test_compact_report(self):
        report = {
            "status": "review", "duration_seconds": 3.0, "cues": 2,
            "issues": [], "warnings": [{"code": "caption_overlaps_silence", "cue": "1",
                                        "overlap_seconds": 1.0, "cue_start": 0.0, "cue_end": 2.0}],
        }
        compact = caption_silence_qa.compact_report(report)
        self.assertEqual(compact["status"], "review")
        self.assertEqual(compact["warning_count"], 1)
        self.assertNotIn("silence_intervals", compact)


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestCaptionSilenceLive(unittest.TestCase):
    def test_analyze_flags_caption_over_silence(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            video = make_tone_video(td / "v.mp4", seconds=5.0, silence_from=1.5, silence_to=3.5)
            srt = td / "c.srt"
            srt.write_text(
                "1\n00:00:01,500 --> 00:00:03,500\nTalking over silence\n\n"
                "2\n00:00:00,100 --> 00:00:00,800\nEarly tone\n",
                encoding="utf-8",
            )
            report, cues, _ = caption_silence_qa.analyze(
                video, srt, silence_db=-35, min_silence=0.4, min_overlap=0.5,
            )
            self.assertGreaterEqual(len(cues), 2)
            self.assertTrue(report["silence_intervals"] or report["warnings"] is not None)
            # Cue 1 should overlap the silent mid section.
            flagged = {w["cue"] for w in report["warnings"]}
            self.assertIn("1", flagged)
            html_path = td / "review.html"
            html_path.write_text(
                caption_silence_qa.render_html_report(report, cues), encoding="utf-8"
            )
            self.assertGreater(html_path.stat().st_size, 500)
            rc = caption_silence_qa.main([
                str(video), str(srt), "--json", "--report", str(td / "r2.html"),
            ])
            # No hard issues → exit 0 even with review warnings.
            self.assertEqual(rc, 0)


# ── kinetic_beat ─────────────────────────────────────────────────────────────

class TestKineticBeat(unittest.TestCase):
    def test_presets_named_and_complete(self):
        required = {"rise", "slam", "pop", "cascade", "typewriter", "slide", "drop"}
        self.assertTrue(required.issubset(kinetic_beat.BEAT_GRID_PRESETS))
        for name, meta in kinetic_beat.BEAT_GRID_PRESETS.items():
            self.assertIn(meta["by"], ("line", "word", "char"))
            self.assertIn("stagger", meta)
            self.assertIn("dur", meta)
            self.assertIn("mask", meta)

    def test_resolve_preset_snaps_to_beat_grid(self):
        resolved = kinetic_beat.resolve_preset("slam", bpm=120, fps=30)
        self.assertEqual(resolved["id"], "slam")
        self.assertAlmostEqual(resolved["beat_seconds"], 0.5)
        self.assertGreater(resolved["dur_seconds"], 0)
        self.assertEqual(resolved["spring_hint"], "snappy-headline")
        # Duration lands on a quarter-beat boundary at 120 bpm (0.125 s steps).
        self.assertAlmostEqual(
            resolved["dur_seconds"] / 0.125,
            round(resolved["dur_seconds"] / 0.125),
            places=5,
        )

    def test_resolve_unknown_preset(self):
        with self.assertRaises(KeyError):
            kinetic_beat.resolve_preset("not-a-real-preset")

    def test_reading_check_flags_too_fast(self):
        cues = [
            {"id": "hook", "text": "one two three four five six", "at": 0, "hold": 0.5},
            {"id": "ok", "text": "Stop", "at": 0, "hold": 1.0},
        ]
        report = kinetic_beat.reading_check(cues, bpm=None, min_seconds_per_word=0.22, wpm=240)
        self.assertEqual(report["status"], "fail")
        self.assertGreaterEqual(report["fail_count"], 1)
        self.assertTrue(any("hook" in w for w in report["warnings"]))
        ok = next(c for c in report["cues"] if c["id"] == "ok")
        self.assertTrue(ok["ok"])

    def test_reading_check_beat_units(self):
        # At 120 bpm, hold=1 beat = 0.5 s — too short for 4 words.
        cues = [{"id": "beat", "text": "one two three four", "at": 0, "hold": 1, "in": "slam"}]
        report = kinetic_beat.reading_check(cues, bpm=120)
        self.assertEqual(report["status"], "fail")
        self.assertAlmostEqual(report["beat_seconds"], 0.5)

    def test_reading_check_pass(self):
        cues = [{"id": "tag", "text": "Launch day", "window": 2.0, "in": "rise"}]
        report = kinetic_beat.reading_check(cues)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["fail_count"], 0)

    def test_compact_report(self):
        report = kinetic_beat.reading_check([{"id": "x", "text": "a b c d e", "window": 0.2}])
        compact = kinetic_beat.compact_report(report)
        self.assertEqual(compact["status"], "fail")
        self.assertIn("warnings", compact)

    def test_cli_list_and_resolve(self):
        rc = kinetic_beat.main(["list"])
        self.assertEqual(rc, 0)
        rc = kinetic_beat.main(["resolve", "rise", "--bpm", "100", "--json"])
        self.assertEqual(rc, 0)


# ── clip_cut_qa ──────────────────────────────────────────────────────────────

class TestSmartGopPlan(unittest.TestCase):
    def test_plan_no_keyframes_reencodes(self):
        plan = clip_cut_qa.plan_smart_gop(1.0, 2.0, [], fps=30)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["kind"], "reencode")

    def test_plan_head_copy_tail(self):
        # Keys at 1.0 and 3.0 inside [0.5, 4.0)
        plan = clip_cut_qa.plan_smart_gop(0.5, 4.0, [1.0, 3.0], fps=30)
        kinds = [p["kind"] for p in plan]
        self.assertIn("reencode", kinds)
        self.assertIn("copy", kinds)
        self.assertEqual(plan[0]["kind"], "reencode")
        self.assertAlmostEqual(plan[0]["end"], 1.0)
        copy = next(p for p in plan if p["kind"] == "copy")
        self.assertAlmostEqual(copy["start"], 1.0)

    def test_plan_rejects_inverted_span(self):
        with self.assertRaises(ValueError):
            clip_cut_qa.plan_smart_gop(5.0, 1.0, [2.0])


class TestVfrGuard(unittest.TestCase):
    def test_average_guard_force_on_suspected(self):
        meta = {"vfr_suspected": True, "r_frame_rate": "30/1", "avg_frame_rate": "29.97"}
        g = clip_cut_qa.vfr_guard(meta, mode="average")
        self.assertTrue(g["force_accurate"])
        self.assertIn("differ", g["reason"])

    def test_average_guard_pass_on_cfr(self):
        meta = {"vfr_suspected": False, "r_frame_rate": "30/1", "avg_frame_rate": "30/1"}
        g = clip_cut_qa.vfr_guard(meta, mode="average")
        self.assertFalse(g["force_accurate"])

    def test_off_never_forces(self):
        meta = {"vfr_suspected": True}
        g = clip_cut_qa.vfr_guard(meta, mode="off")
        self.assertFalse(g["force_accurate"])


class TestLegalLimits(unittest.TestCase):
    def test_bt709_and_ebu(self):
        bt = clip_cut_qa.legal_limits("bt709")
        self.assertEqual(bt["y"], (16, 235))
        self.assertEqual(bt["c"], (16, 240))
        ebu = clip_cut_qa.legal_limits("ebu-r103")
        self.assertEqual(ebu["y"], (14, 241))
        with self.assertRaises(ValueError):
            clip_cut_qa.legal_limits("nope")


class TestCompactJson(unittest.TestCase):
    def test_compact_trims_document(self):
        doc = {
            "status": "ok", "mode": "copy", "output": "x.mp4",
            "requested_duration": 2.0, "output_duration": 2.0,
            "vfr_check": {"guard": "average", "measured": "average_cfr",
                          "vfr_suspected": False, "extra": 1},
            "plan": [{"kind": "copy", "start": 0, "end": 2, "reason": "x"}],
            "probe": {"duration": 2.0, "w": 320},
            "noise": "drop me",
        }
        compact = clip_cut_qa.compact_json(doc)
        self.assertEqual(compact["status"], "ok")
        self.assertEqual(compact["mode"], "copy")
        self.assertNotIn("noise", compact)
        self.assertNotIn("extra", compact["vfr_check"])
        self.assertEqual(compact["plan"][0]["kind"], "copy")
        self.assertNotIn("reason", compact["plan"][0])


class TestFiniteOrNoneAndSpanScores(unittest.TestCase):
    def test_finite_or_none_maps_nonfinite(self):
        self.assertIsNone(clip_cut_qa.finite_or_none("inf"))
        self.assertIsNone(clip_cut_qa.finite_or_none("+inf"))
        self.assertIsNone(clip_cut_qa.finite_or_none("-Infinity"))
        self.assertIsNone(clip_cut_qa.finite_or_none("nan"))
        self.assertIsNone(clip_cut_qa.finite_or_none(float("inf")))
        self.assertIsNone(clip_cut_qa.finite_or_none(float("nan")))
        self.assertEqual(clip_cut_qa.finite_or_none("42.5"), 42.5)
        self.assertEqual(clip_cut_qa.finite_or_none(30.0), 30.0)

    def test_dumps_json_rejects_nonfinite(self):
        with self.assertRaises(ValueError):
            clip_cut_qa.dumps_json({"psnr": float("inf")})
        self.assertEqual(json.loads(clip_cut_qa.dumps_json({"psnr": None}))["psnr"], None)

    def test_span_frame_scores_half_open(self):
        frames = [
            {"frame": 0, "ssim": 0.5},   # t=0.0 @ 10fps
            {"frame": 5, "ssim": 0.9},   # t=0.5
            {"frame": 10, "ssim": 0.95}, # t=1.0 — excluded by [0, 1)
            {"frame": 15, "ssim": 0.99}, # t=1.5
        ]
        local = clip_cut_qa.span_frame_scores(frames, 0.0, 1.0, rate=10.0)
        self.assertEqual(local, [0.5, 0.9])
        empty = clip_cut_qa.span_frame_scores(frames, 2.0, 3.0, rate=10.0)
        self.assertEqual(empty, [])

    def test_expect_changed_fails_when_change_outside_span(self):
        """Regression: global worst SSIM outside [start,end) must not false-pass."""
        # Change only in the first second (frames 0–29 @ 30fps). Tail is identical.
        frame_ssim = (
            [{"frame": i, "ssim": 0.40} for i in range(0, 30)]
            + [{"frame": i, "ssim": 0.995} for i in range(30, 90)]
        )
        fake = {
            "ssim": 0.80,
            "worst_ssim": 0.40,
            "worst_frame": 0,
            "frames": len(frame_ssim),
            "psnr": 18.0,
            "frame_ssim": frame_ssim,
        }
        with mock.patch.object(clip_cut_qa, "compare_pictures", return_value=fake):
            # Named span is in the unchanged tail → fail (old bug: global worst passed).
            miss = clip_cut_qa.changed_span_qa(
                Path("cand.mp4"), Path("ref.mp4"),
                expect_changed=["1.5-2.5"], ssim_warn=0.98, fps=30,
            )
            self.assertEqual(miss["status"], "fail")
            self.assertFalse(miss["expect_changed"][0]["ok"])
            self.assertGreaterEqual(miss["expect_changed"][0]["worst_ssim_in_span"], 0.98)

            # Same change inside the named span → pass.
            hit = clip_cut_qa.changed_span_qa(
                Path("cand.mp4"), Path("ref.mp4"),
                expect_changed=["0.0-1.0"], ssim_warn=0.98, fps=30,
            )
            self.assertEqual(hit["status"], "pass")
            self.assertTrue(hit["expect_changed"][0]["ok"])
            self.assertLess(hit["expect_changed"][0]["worst_ssim_in_span"], 0.98)


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
class TestClipCutQaLive(unittest.TestCase):
    def test_probe_and_cut_cfr(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = make_tone_video(td / "src.mp4", seconds=3.0)
            meta = clip_cut_qa.probe_video(src)
            self.assertFalse(meta["vfr_suspected"])
            self.assertGreater(meta["fps"], 0)
            out = td / "clip.mp4"
            result = clip_cut_qa.cut_segment(src, 0.5, 2.0, out, vfr_mode="average")
            self.assertEqual(result["status"], "ok")
            self.assertTrue(out.exists())
            self.assertIn(result["mode"], ("copy", "accurate"))
            compact = clip_cut_qa.compact_json(result)
            self.assertIn("probe", compact)

    def test_levels_bt709_on_limited_range(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            # libx264 default is limited-range yuv420p — should pass bt709.
            src = make_tone_video(td / "src.mp4", seconds=1.5)
            report = clip_cut_qa.levels_report(src, standard="bt709", tolerance=5.0,
                                               sample_frames=45)
            self.assertIn(report["status"], ("pass", "fail"))
            self.assertIn("levels", report)
            self.assertIn("out_of_range_pct", report["levels"])
            self.assertIn("y", report["levels"]["out_of_range_pct"])
            self.assertIn("chroma", report["levels"]["out_of_range_pct"])

    def test_ssim_psnr_identical_and_changed(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            a = make_tone_video(td / "a.mp4", seconds=1.5)
            b = td / "b.mp4"
            shutil.copy(a, b)
            same = clip_cut_qa.changed_span_qa(a, b, ssim_warn=0.98)
            self.assertEqual(same["status"], "pass")
            self.assertGreaterEqual(same["compare"]["ssim"], 0.98)
            # Identical clips often report ffmpeg PSNR=inf — must stay JSON-safe.
            self.assertIsNone(same["compare"]["psnr"])
            # Different picture should drop SSIM.
            other = td / "other.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=1.5",
                "-f", "lavfi", "-i", "sine=frequency=880:duration=1.5",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(other),
            ], check=True, capture_output=True)
            diff = clip_cut_qa.changed_span_qa(
                other, a, expect_changed=["0.0-1.5"], ssim_warn=0.98,
            )
            self.assertEqual(diff["status"], "pass")
            self.assertLess(diff["compare"]["ssim"], 0.98)
            self.assertIsNotNone(diff["compare"]["psnr"])
            self.assertTrue(diff["expect_changed"][0]["ok"])

    def test_compare_compact_json_identical_is_strict_json(self):
        """Regression: identical clips must not emit Infinity under --compact-json."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            a = make_tone_video(td / "a.mp4", seconds=1.0)
            b = td / "b.mp4"
            shutil.copy(a, b)
            buf = StringIO()
            with mock.patch("sys.stdout", buf):
                rc = clip_cut_qa.main([
                    "compare", str(a), str(b), "--compact-json",
                ])
            self.assertEqual(rc, 0)
            raw = buf.getvalue()
            # Strict RFC-8259: reject NaN/Infinity constants (Python json.loads
            # accepts them by default — force failure via parse_constant).
            def _reject_nonfinite(const):
                raise ValueError(f"non-finite JSON constant: {const}")

            parsed = json.loads(raw, parse_constant=_reject_nonfinite)
            self.assertIn("compare", parsed)
            self.assertIsNone(parsed["compare"].get("psnr"))
            # Round-trip through dumps with allow_nan=False must succeed.
            clip_cut_qa.dumps_json(parsed)

    def test_cli_plan_compact_json(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = make_tone_video(td / "src.mp4", seconds=2.0)
            rc = clip_cut_qa.main([
                "plan", str(src), "--start", "0.2", "--end", "1.5", "--compact-json",
            ])
            self.assertEqual(rc, 0)


class TestReviewWiring(unittest.TestCase):
    def test_review_help_lists_new_commands(self):
        import review
        buf = StringIO()
        with mock.patch("sys.argv", ["review.py", "--help"]):
            with mock.patch("sys.stdout", buf), mock.patch("sys.stderr", buf):
                try:
                    review.main()
                except SystemExit:
                    pass
        text = buf.getvalue()
        for name in ("caption-silence", "levels", "compare", "reading-check"):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
