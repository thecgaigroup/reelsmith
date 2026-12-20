#!/usr/bin/env python3
"""Offline mocked unit tests for card_visuals.py + clip_qa.py (v5.15.0).

No network. Synthetic frames/fixtures only. Optional FFmpeg paths are skipped
when ffmpeg is missing.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import card_visuals  # noqa: E402
import clip_qa  # noqa: E402
import review  # noqa: E402
from highlights import annotate_card_show_visuals  # noqa: E402


def _have_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


# ---------------------------------------------------------------------------
# card_visuals
# ---------------------------------------------------------------------------

class TestCardSlabCloseup(unittest.TestCase):
    def test_centered_card_detected(self):
        hit = card_visuals.classify_card_slab(
            [0.25, 0.20, 0.50, 0.60], edge_density=0.12
        )
        self.assertIsNotNone(hit)
        self.assertTrue(hit["closeup"])
        self.assertIn(hit["kind"], ("card", "slab"))
        self.assertGreater(hit["score"], 0.4)

    def test_off_center_rejected(self):
        hit = card_visuals.classify_card_slab(
            [0.70, 0.70, 0.25, 0.25], edge_density=0.20
        )
        self.assertIsNone(hit)

    def test_tiny_rect_rejected(self):
        hit = card_visuals.classify_card_slab(
            [0.4, 0.4, 0.05, 0.05], edge_density=0.5
        )
        self.assertIsNone(hit)

    def test_reveal_moments_dedupe(self):
        samples = [
            {"t": 1.0, "bbox_norm": [0.22, 0.18, 0.56, 0.64], "edge_density": 0.15},
            {"t": 1.5, "bbox_norm": [0.22, 0.18, 0.56, 0.64], "edge_density": 0.16},
            {"t": 5.0, "bbox_norm": [0.22, 0.18, 0.56, 0.64], "edge_density": 0.14},
        ]
        closeups = card_visuals.detect_closeups_from_samples(samples)
        reveals = card_visuals.find_reveal_moments(closeups, min_gap_s=2.5)
        self.assertEqual(len(reveals), 2)
        self.assertAlmostEqual(reveals[0]["t"], 1.0)
        self.assertAlmostEqual(reveals[1]["t"], 5.0)

    def test_synthetic_edge_density(self):
        flat = [[128] * 16 for _ in range(16)]
        busy = [[0 if (x + y) % 2 == 0 else 255 for x in range(16)] for y in range(16)]
        self.assertLess(
            card_visuals.synthetic_edge_density(flat),
            card_visuals.synthetic_edge_density(busy),
        )


class TestPriceGradeCallouts(unittest.TestCase):
    def test_parse_grades(self):
        hits = card_visuals.parse_grade_text("This is a PSA 10 and a BGS 9.5 slab")
        companies = {h["company"] for h in hits}
        self.assertIn("PSA", companies)
        self.assertIn("BGS", companies)
        self.assertEqual(hits[0]["label"], "PSA 10")

    def test_parse_prices(self):
        hits = card_visuals.parse_price_text("asking $450 comps $380 sold $400")
        kinds = {h["kind"] for h in hits}
        self.assertIn("ask_price", kinds)
        self.assertIn("comp_price", kinds)
        self.assertIn("deal_price", kinds)

    def test_callout_specs_manual_fallback(self):
        specs = card_visuals.format_callout_specs(
            grades=[],
            prices=[],
            manual={"grade": "CGC 10", "ask_price": 120, "comp_price": 95, "deal_price": 110},
        )
        types = [s["type"] for s in specs]
        self.assertEqual(types, ["grade", "comp_price", "ask_price", "deal_price"])
        for s in specs:
            self.assertEqual(s["source"], "manual")
            self.assertIn("bbox_norm", s)
            self.assertIn("safe_zone", s)

    def test_ocr_fallback_to_manual(self):
        report = card_visuals.analyze_card_visuals(
            frame_samples=[
                {"t": 2.0, "bbox_norm": [0.22, 0.18, 0.56, 0.64], "edge_density": 0.2},
            ],
            metadata={"grade": {"company": "SGC", "grade": "10"}, "ask_price": 200},
            enable_ocr=False,
        )
        self.assertTrue(report["manual_metadata"])
        self.assertTrue(any(c["type"] == "grade" for c in report["callouts"]))
        self.assertFalse(report["ocr_used"])


class TestNegotiationArc(unittest.TestCase):
    def test_full_arc_from_words(self):
        words = [
            {"text": "asking", "start": 0.2, "end": 0.5},
            {"text": "$200", "start": 0.5, "end": 0.9},
            {"text": "counter", "start": 3.0, "end": 3.4},
            {"text": "comps", "start": 6.0, "end": 6.4},
            {"text": "sold", "start": 10.0, "end": 10.4},
        ]
        arc = card_visuals.tag_negotiation_arc(words=words)
        labels = [p["label"] for p in arc["phases"]]
        self.assertIn("opening_ask", labels)
        self.assertIn("counteroffer", labels)
        self.assertIn("tension_comp", labels)
        self.assertIn("deal", labels)
        self.assertEqual(arc["payoff"], "deal")
        self.assertTrue(arc["complete"])

    def test_pass_payoff_from_cues(self):
        arc = card_visuals.tag_negotiation_arc(
            matched_cues=["asking", "pass"],
            duration=20.0,
        )
        self.assertEqual(arc["payoff"], "pass")

    def test_noisy_floor_plan_default_free(self):
        plan = card_visuals.noisy_floor_audio_plan(voice_isolator=False)
        self.assertEqual(plan["cost_usd"], 0)
        self.assertFalse(plan["voice_isolator"]["enabled"])
        self.assertIn("ffmpeg", plan["default_method"])

    def test_voice_isolator_opt_in(self):
        plan = card_visuals.noisy_floor_audio_plan(voice_isolator=True)
        self.assertTrue(plan["voice_isolator"]["enabled"])
        self.assertTrue(plan["voice_isolator"]["opt_in"])


class TestHighlightsAnnotationCompat(unittest.TestCase):
    def test_annotation_does_not_change_score(self):
        moments = [{
            "start": 10.0, "end": 25.0, "duration": 15.0, "score": 0.82,
            "peak_time": 16.0, "matched_cues": ["let's go", "sold"],
            "method": "speech-lexicon",
        }]
        out = annotate_card_show_visuals(moments)
        self.assertEqual(out[0]["score"], 0.82)
        self.assertIn("negotiation_arc", out[0])


# ---------------------------------------------------------------------------
# clip_qa — every rule pass & fail
# ---------------------------------------------------------------------------

class TestClipQaRules(unittest.TestCase):
    def test_rule1_hook_pass_and_fail(self):
        ok = clip_qa.rule_hook_present(
            words=[{"text": "Wow", "start": 0.3, "end": 0.6}]
        )
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_hook_present(words=[{"text": "Later", "start": 3.0, "end": 3.4}])
        self.assertEqual(bad["level"], "FAIL")
        self.assertIn("dead opening", bad["detail"])

    def test_rule2_title_pass_and_flash(self):
        ok = clip_qa.rule_title_visible(title_visible_s=1.2)
        self.assertEqual(ok["level"], "PASS")
        flash = clip_qa.rule_title_visible(title_flash=True)
        self.assertEqual(flash["level"], "WARN")

    def test_rule3_boundaries_pass_and_fail(self):
        words_ok = [
            {"text": "Here", "start": 0.0, "end": 0.3},
            {"text": "is", "start": 0.3, "end": 0.5},
            {"text": "the", "start": 0.5, "end": 0.7},
            {"text": "point.", "start": 0.7, "end": 1.0},
        ]
        ok = clip_qa.rule_sentence_boundaries(words=words_ok, has_payoff=True)
        self.assertEqual(ok["level"], "PASS")
        words_bad = [
            {"text": "and", "start": 0.0, "end": 0.2},
            {"text": "then", "start": 0.2, "end": 0.4},
            {"text": "we", "start": 0.4, "end": 0.6},
        ]
        bad = clip_qa.rule_sentence_boundaries(words=words_bad, has_payoff=False)
        self.assertEqual(bad["level"], "WARN")

    def test_rule4_safe_zone_pass_and_fail(self):
        # Place clearly inside DEFAULT_SAFE (top 0.10 / bottom 0.30 on 1080x1920)
        inside = {"name": "captions", "x": 120, "y": 900, "w": 800, "h": 100}
        ok = clip_qa.rule_safe_zone(placed_rects=[inside])
        self.assertEqual(ok["level"], "PASS", ok)
        outside = {"name": "captions", "x": 10, "y": 10, "w": 200, "h": 80}
        bad = clip_qa.rule_safe_zone(placed_rects=[outside])
        self.assertEqual(bad["level"], "WARN")

    def test_rule5_collision_pass_and_fail(self):
        caps = {"x": 100, "y": 1500, "w": 800, "h": 100}
        face = {"x": 700, "y": 100, "w": 300, "h": 300}
        ok = clip_qa.rule_no_overlay_collision(captions_rect=caps, facecam_rect=face)
        self.assertEqual(ok["level"], "PASS")
        face2 = {"x": 200, "y": 1450, "w": 400, "h": 200}
        bad = clip_qa.rule_no_overlay_collision(captions_rect=caps, facecam_rect=face2)
        self.assertEqual(bad["level"], "WARN")
        self.assertIn("facecam", bad["detail"])

    def test_rule6_frozen_pass_and_warn(self):
        ok = clip_qa.rule_frozen_weak(dead_stretches=[], pace_report={"dead_stretches": []})
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_frozen_weak(
            pace_report={"dead_stretches": [{"start": 2.0, "end": 5.0}], "dead_threshold_s": 2.0}
        )
        self.assertEqual(bad["level"], "WARN")

    def test_rule7_end_card_pass_and_fail(self):
        ok = clip_qa.rule_end_card_cta(end_card_complete=True, cta_text="Follow for more", truncated=False)
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_end_card_cta(end_card_complete=False, truncated=True)
        self.assertEqual(bad["level"], "WARN")

    def test_rule8_loudness_pass_and_fail(self):
        ok = clip_qa.rule_loudness(lufs=-14.0, true_peak=-1.2)
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_loudness(lufs=-8.0, true_peak=0.5)
        self.assertEqual(bad["level"], "WARN")

    def test_rule9_spoiler_gaming_only(self):
        skip = clip_qa.rule_spoiler_cutscene(mode="card-show")
        self.assertTrue(skip.get("skipped"))
        ok = clip_qa.rule_spoiler_cutscene(mode="gaming", spoiler=False)
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_spoiler_cutscene(mode="gaming", cutscene=True)
        self.assertEqual(bad["level"], "WARN")

    def test_rule10_campaign_pass_and_fail(self):
        ok = clip_qa.rule_campaign_checks(
            brief={"disclosure_text": "#ad partner", "disclosure_from_frame_0": True,
                   "required_handles": ["@brand"]},
            disclosure_from_frame_0=True,
            handle_present=True,
            watermark_suspected=False,
        )
        self.assertEqual(ok["level"], "PASS")
        bad = clip_qa.rule_campaign_checks(
            brief={"disclosure_text": "#ad", "disclosure_from_frame_0": True},
            disclosure_from_frame_0=False,
        )
        self.assertEqual(bad["level"], "FAIL")
        wm = clip_qa.rule_campaign_checks(
            brief={"disclosure_text": "#ad", "required_handles": []},
            disclosure_from_frame_0=True,
            ocr_text="Made with CapCut watermark",
        )
        self.assertEqual(wm["level"], "WARN")
        self.assertIn("watermark", wm["detail"].lower())


class TestClipQaAnalyze(unittest.TestCase):
    def test_all_ten_rules_present(self):
        report = clip_qa.analyze_clip(fixtures={
            "words": [{"text": "Hook!", "start": 0.1, "end": 0.4},
                      {"text": "Payoff.", "start": 2.0, "end": 2.4}],
            "motion_energy_first_s": 0.2,
            "title_visible_s": 1.5,
            "talking": True,
            "has_payoff": True,
            "placed_rects": [{"name": "captions", "x": 120, "y": 900, "w": 800, "h": 100}],
            "captions_rect": {"x": 120, "y": 1500, "w": 800, "h": 100},
            "facecam_rect": {"x": 700, "y": 80, "w": 300, "h": 300},
            "dead_stretches": [],
            "end_card_complete": True,
            "cta_text": "Subscribe now",
            "lufs": -14.0,
            "true_peak": -1.5,
            "mode": "gaming",
            "spoiler": False,
            "brief": {"disclosure_text": "#ad", "disclosure_from_frame_0": True,
                      "required_handles": ["@x"]},
            "disclosure_from_frame_0": True,
            "handle_present": True,
        })
        self.assertEqual(len(report["rules"]), 10)
        self.assertEqual([r["id"] for r in report["rules"]], list(range(1, 11)))
        self.assertTrue(report["auto_pass"])
        self.assertEqual(report["schema"], clip_qa.SCHEMA)

    def test_write_clip_qa_json(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "clip_qa.json"
            report = clip_qa.analyze_clip(fixtures={"talking": False, "motion_energy_first_s": 0.2})
            clip_qa.write_clip_qa(report, out)
            data = json.loads(out.read_text())
            self.assertEqual(data["schema"], clip_qa.SCHEMA)


class TestReviewIntegration(unittest.TestCase):
    def test_lean_for_review(self):
        report = clip_qa.analyze_clip(fixtures={"talking": False, "on_screen_text_at_0": True})
        lean = clip_qa.lean_for_review(report)
        self.assertIn("rules", lean)
        self.assertNotIn("timestamps", lean["rules"][0])

    @unittest.skipUnless(_have_ffmpeg(), "ffmpeg/ffprobe required")
    def test_review_check_includes_clip_qa_row(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            v = td / "clip.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(v),
            ], check=True, capture_output=True)
            out = td / "_review"
            res = review.check(str(v), str(out))
            names = {row["check"] for row in res["rows"]}
            self.assertIn("clip editorial QA", names)
            self.assertTrue((out / "clip_qa.json").exists())
            self.assertIn("clip_qa", res)


class TestCliWiringCompat(unittest.TestCase):
    def test_clipping_card_show_flags_exist(self):
        import clipping
        import inspect
        # Smoke: process_card_show accepts new kwargs with backward-compatible defaults
        sig = inspect.signature(clipping.process_card_show)
        for name in ("card_metadata", "voice_isolator", "card_visuals", "clip_qa", "enable_ocr"):
            self.assertIn(name, sig.parameters)
            param = sig.parameters[name]
            self.assertNotEqual(param.default, inspect.Parameter.empty)
        self.assertIs(sig.parameters["card_visuals"].default, True)
        self.assertIs(sig.parameters["clip_qa"].default, True)
        self.assertIs(sig.parameters["voice_isolator"].default, False)
        self.assertIs(sig.parameters["enable_ocr"].default, False)

    def test_card_visuals_cli_analyze_fixtures(self):
        with tempfile.TemporaryDirectory() as td:
            samples = Path(td) / "s.json"
            samples.write_text(json.dumps([
                {"t": 1.0, "bbox_norm": [0.22, 0.18, 0.56, 0.64], "edge_density": 0.2},
            ]))
            out = Path(td) / "cv.json"
            rc = card_visuals.main([
                "analyze", "--samples", str(samples), "--out", str(out),
            ])
            self.assertEqual(rc, 0)
            data = json.loads(out.read_text())
            self.assertEqual(data["schema"], card_visuals.SCHEMA)
            self.assertGreaterEqual(len(data["closeups"]), 1)


if __name__ == "__main__":
    unittest.main()
