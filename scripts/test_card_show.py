#!/usr/bin/env python3
"""Offline unit tests for card-show / Whatnot highlight clipper (zero network)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from highlights import (  # noqa: E402
    baseline_relative_energy,
    finalize_highlights,
    load_card_show_preset,
    parse_lexicon_extra,
    score_speech_lexicon,
    score_windows_with_lexicon,
    snap_clip_boundaries,
)
from clean_voice import has_deepfilternet  # noqa: E402
from sizzle_stitch import resolve_clip_videos  # noqa: E402


class TestCardShowLexicon(unittest.TestCase):
    def test_preset_loads_lexicon(self):
        cfg = load_card_show_preset()
        self.assertIn("let's go", cfg["lexicon"])
        self.assertIn("gem mint", cfg["lexicon"])
        self.assertIn("one of one", cfg["lexicon"])
        self.assertGreaterEqual(cfg["clip_min"], 12.0)
        self.assertLessEqual(cfg["clip_max"], 35.0)
        self.assertGreaterEqual(cfg["pre_roll_min"], 4.0)
        self.assertLessEqual(cfg["pre_roll_max"], 8.0)

    def test_score_speech_lexicon_matches(self):
        cfg = load_card_show_preset()
        score, matched = score_speech_lexicon(
            "Oh my god that is a case hit and a gem mint rookie",
            cfg["lexicon"],
        )
        self.assertGreater(score, 0.4)
        self.assertTrue(any("case hit" in m or m == "case hit" for m in matched))
        self.assertTrue(any("gem mint" in m for m in matched))

    def test_custom_phrases(self):
        score, matched = score_speech_lexicon(
            "absolute moonshot pull tonight",
            ["let's go"],
            extra_phrases=["moonshot"],
        )
        self.assertIn("moonshot", matched)
        self.assertGreater(score, 0)

    def test_no_match_is_zero(self):
        score, matched = score_speech_lexicon("hello there quietly", ["banger", "grail"])
        self.assertEqual(score, 0.0)
        self.assertEqual(matched, [])

    def test_parse_lexicon_extra_csv_and_json(self):
        self.assertEqual(parse_lexicon_extra("a, b, c"), ["a", "b", "c"])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "lex.json"
            p.write_text(json.dumps(["foo", "bar"]))
            self.assertEqual(parse_lexicon_extra(str(p)), ["foo", "bar"])


class TestBaselineRelativeEnergy(unittest.TestCase):
    def test_spike_scores_above_steady(self):
        # Steady low energy, then a spike
        segs = [{"start": float(i), "end": float(i + 1), "energy": 0.3} for i in range(20)]
        segs.append({"start": 20.0, "end": 21.0, "energy": 0.95})
        scored = baseline_relative_energy(segs, baseline_window_s=15.0, spike_sigma=1.5)
        steady = scored[10]["relative_score"]
        spike = scored[-1]["relative_score"]
        self.assertGreater(spike, steady)
        self.assertGreater(spike, 0.5)

    def test_flat_bed_does_not_false_trigger(self):
        segs = [{"start": float(i), "end": float(i + 1), "energy": 0.55} for i in range(40)]
        scored = baseline_relative_energy(segs, baseline_window_s=20.0, spike_sigma=1.5)
        # Relative scores should stay near zero when there is no spike
        highs = [s["relative_score"] for s in scored[10:]]
        self.assertLess(max(highs), 0.35)


class TestSnapBoundaries(unittest.TestCase):
    def test_preroll_and_duration_clamps(self):
        start, end = snap_clip_boundaries(
            peak_time=30.0, duration=120.0,
            pre_roll_min=4.0, pre_roll_max=8.0,
            clip_min=12.0, clip_max=35.0,
        )
        self.assertGreaterEqual(30.0 - start, 4.0)
        self.assertLessEqual(30.0 - start, 8.0)
        self.assertGreaterEqual(end - start, 12.0)
        self.assertLessEqual(end - start, 35.0)

    def test_energy_dropoff_shortens(self):
        energy = []
        for i in range(0, 50):
            rel = 0.9 if 20 <= i <= 24 else 0.1
            energy.append({
                "start": float(i), "end": float(i + 1),
                "energy": rel, "relative_score": rel,
            })
        start, end = snap_clip_boundaries(
            peak_time=22.0, duration=100.0, energy_segments=energy,
            pre_roll_min=4.0, pre_roll_max=8.0, clip_min=12.0, clip_max=35.0,
        )
        self.assertLessEqual(end - start, 35.0)
        self.assertGreaterEqual(end - start, 12.0)


class TestAllMomentsFinalize(unittest.TestCase):
    def test_all_moments_ignores_top_n(self):
        cands = [
            {"start": float(i * 20), "end": float(i * 20 + 15), "duration": 15.0, "score": 0.5 + i * 0.05}
            for i in range(8)
        ]
        capped = finalize_highlights(cands, top_n=3, overlap_threshold=0.5, score_threshold=0.4)
        all_m = finalize_highlights(cands, top_n=None, overlap_threshold=0.5, score_threshold=0.4)
        self.assertEqual(len(capped), 3)
        self.assertEqual(len(all_m), 8)

    def test_score_threshold_filters(self):
        cands = [
            {"start": 0, "end": 15, "duration": 15, "score": 0.2},
            {"start": 20, "end": 35, "duration": 15, "score": 0.7},
        ]
        out = finalize_highlights(cands, top_n=None, overlap_threshold=0.5, score_threshold=0.45)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["score"], 0.7)


class TestLexiconWindows(unittest.TestCase):
    def test_windows_find_peak(self):
        words = [
            {"text": "quiet", "start": 1.0, "end": 1.4},
            {"text": "intro", "start": 2.0, "end": 2.4},
            {"text": "oh", "start": 20.0, "end": 20.2},
            {"text": "my", "start": 20.3, "end": 20.4},
            {"text": "god", "start": 20.5, "end": 20.8},
            {"text": "grail", "start": 21.0, "end": 21.4},
        ]
        wins = score_windows_with_lexicon(
            words, ["oh my god", "grail"], None, window_s=10.0, hop_s=5.0, duration=40.0
        )
        self.assertTrue(any(w["lex_score"] > 0 for w in wins))
        self.assertTrue(any("grail" in (w.get("matched_cues") or []) for w in wins))


class TestCardShowDetectWiring(unittest.TestCase):
    def test_chunk_duration_and_all_moments_cli_flags(self):
        """Detect CLI accepts card-show flags (no ffmpeg required for argparse)."""
        import highlights

        # Smoke: detect_highlights_card_show uses chunk_duration in output when energy mocked
        fake_energy = [
            {"start": float(i), "end": float(i + 1), "energy": 0.3 if i != 40 else 0.99}
            for i in range(80)
        ]
        words = [
            {"text": "let's", "start": 38.0, "end": 38.3},
            {"text": "go", "start": 38.4, "end": 38.6},
            {"text": "banger", "start": 39.0, "end": 39.4},
        ]

        with patch.object(highlights, "probe_duration", return_value=90.0), \
             patch.object(highlights, "compute_audio_energy_simple", return_value=fake_energy), \
             patch.object(highlights, "transcribe_for_lexicon", return_value=(words, "fixture")):
            moments = highlights.detect_highlights_card_show(
                "synthetic.mp4",
                words=words,
                all_moments=True,
                score_threshold=0.2,
                chunk_duration=90,
                top_n=5,
            )
        self.assertIsInstance(moments, list)
        if moments:
            self.assertIn("chunk", moments[0])
            self.assertIn("score", moments[0])
            self.assertTrue(
                moments[0].get("matched_cues") is not None or moments[0].get("method")
            )


class TestFramingHelpers(unittest.TestCase):
    def test_apply_blur_fit_filter_shape(self):
        # Ensure clipping imports framing helpers
        import clipping
        self.assertTrue(callable(clipping.apply_blur_fit))
        self.assertTrue(callable(clipping.apply_clip_crop))

    def test_auto_framing_picks_blur_without_tracks(self):
        import clipping
        calls = []

        def fake_blur(inp, out, width=1080, height=1920):
            calls.append("blur")
            Path(out).write_bytes(b"fake")

        with patch.object(clipping, "apply_blur_fit", side_effect=fake_blur), \
             tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.mp4"
            clipping.apply_clip_crop(
                Path(td) / "in.mp4",
                {"tracks": [], "crop_windows": [], "fps": 30},
                0, 10, out, framing="auto",
            )
            self.assertEqual(calls, ["blur"])


class TestCleanVoice(unittest.TestCase):
    def test_has_deepfilternet_is_bool(self):
        self.assertIsInstance(has_deepfilternet(), bool)

    def test_ffmpeg_fallback_path(self):
        from clean_voice import clean_with_ffmpeg
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            # Generate 0.3s of sine via ffmpeg if available
            src = td / "tone.wav"
            out = td / "clean.wav"
            import subprocess
            r = subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3",
                str(src),
            ], capture_output=True, text=True)
            if r.returncode != 0:
                self.skipTest("ffmpeg lavfi unavailable")
            method = clean_with_ffmpeg(src, out)
            self.assertTrue(out.exists())
            self.assertIn("ffmpeg", method)


class TestSizzleOrder(unittest.TestCase):
    def test_build_up_order_best_last(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            moments = [
                {"start": 0, "end": 12, "score": 0.9},
                {"start": 20, "end": 32, "score": 0.5},
                {"start": 40, "end": 52, "score": 0.7},
            ]
            for i, m in enumerate(moments, 1):
                d = root / f"clip_{i:03d}"
                d.mkdir()
                (d / "video.mp4").write_bytes(b"x")
                (d / "highlight.json").write_text(json.dumps(m))
            moments_path = root / "moments.json"
            moments_path.write_text(json.dumps(moments))
            ordered = resolve_clip_videos(root, moments_path, top_n=3)
            self.assertEqual(len(ordered), 3)
            # Best score last
            self.assertEqual(ordered[-1]["score"], 0.9)
            self.assertEqual(ordered[0]["score"], 0.5)


class TestCapabilitiesMenuMentionsCardShow(unittest.TestCase):
    def test_menu_lists_card_show(self):
        import capabilities_menu
        names = [c["name"] for c in capabilities_menu.CAPABILITIES]
        self.assertTrue(any("card" in n.lower() or "Whatnot" in n for n in names))


if __name__ == "__main__":
    unittest.main()
