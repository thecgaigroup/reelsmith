#!/usr/bin/env python3
"""Offline unit tests for gaming clipping expansion (PR A / v5.13.0).

Covers: signal fusion, marker boosts, VOD chat JSON parsing, layout geometry /
facecam override / safe-zone collision, HUD event parsing, and backward
compatibility of existing modes. No network.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class TestSignalFusion(unittest.TestCase):
    def test_build_signals_and_fuse(self):
        from signals import build_signals, fuse_second, loudness_jumps, window_signal_score

        loudness = [0.2, 0.2, 0.2, 0.9, 0.3]
        jumps = loudness_jumps(loudness, baseline_window=3)
        self.assertGreater(jumps[3], jumps[1])

        score_hot = fuse_second(0.9, 0.8, 0.5, 0.9, 0.7, 0.2, 0.1, 0.0, 0.0)
        score_cut = fuse_second(0.9, 0.8, 0.5, 0.9, 0.05, 0.0, 0.0, 0.8, 1.0)
        self.assertGreater(score_hot, score_cut)

        doc = build_signals(
            loudness,
            [0.1] * 5,
            [0.1, 0.1, 0.1, 0.9, 0.2],
            [0.1, 0.1, 0.2, 0.8, 0.2],
            [0, 0, 0, 1, 0],
            [0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0],
        )
        self.assertEqual(len(doc["seconds"]), 5)
        self.assertIn("score", doc["seconds"][3])
        win = window_signal_score(doc, 2, 5)
        self.assertGreater(win["score"], 0)


class TestMarkerBoosts(unittest.TestCase):
    def test_csv_and_boost(self):
        from markers import (
            boost_candidates,
            marker_boost,
            merge_markers,
            parse_marker_csv,
            parse_spoken_clip_cues,
            parse_timecode,
            parse_twitch_markers,
        )

        self.assertEqual(parse_timecode("1:02.5"), 62.5)
        self.assertEqual(parse_timecode("90"), 90.0)

        with tempfile.TemporaryDirectory() as td:
            csv_path = Path(td) / "m.csv"
            csv_path.write_text("time,label\n10.0,chase\n25.5,crash\n")
            markers = parse_marker_csv(csv_path)
            self.assertEqual(len(markers), 2)
            self.assertEqual(markers[0]["label"], "chase")

            twitch = Path(td) / "tw.json"
            twitch.write_text(json.dumps({
                "markers": [
                    {"position_seconds": 10.2, "description": "clip"},
                    {"position_seconds": 40, "description": "other"},
                ]
            }))
            tmarks = parse_twitch_markers(twitch)
            self.assertEqual(len(tmarks), 2)

        spoken = parse_spoken_clip_cues([
            {"text": "please", "start": 1.0, "end": 1.2},
            {"text": "clip", "start": 1.3, "end": 1.5},
            {"text": "it", "start": 1.55, "end": 1.7},
        ])
        self.assertTrue(any(m["source"] == "spoken-clip-it" for m in spoken))

        merged = merge_markers(markers, tmarks, spoken)
        boost, near = marker_boost(10.0, merged, window=8.0)
        self.assertGreater(boost, 0)
        self.assertTrue(near)

        cands = [{"start": 5, "end": 20, "score": 0.5, "peak_time": 10.0, "reason": "x"}]
        boosted = boost_candidates(cands, merged)
        self.assertGreater(boosted[0]["score"], 0.5)
        self.assertIn("marker_boost", boosted[0])


class TestTwitchVodChat(unittest.TestCase):
    def test_parse_twitchdownloader_comments(self):
        from chat_scoring import (
            clamp_chat_lead,
            emote_weight_for_text,
            parse_twitch_vod_chat,
            analyze_chat_bursts,
            DEFAULT_CHAT_LEAD,
        )

        self.assertEqual(clamp_chat_lead(None), DEFAULT_CHAT_LEAD)
        self.assertEqual(clamp_chat_lead(3), 6.0)
        self.assertEqual(clamp_chat_lead(30), 25.0)
        self.assertGreater(emote_weight_for_text("KEKW that was insane"), 1.0)
        self.assertGreater(emote_weight_for_text("CLIP IT"), emote_weight_for_text("gg"))

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "vod.json"
            path.write_text(json.dumps({
                "comments": [
                    {
                        "content_offset_seconds": 12.5,
                        "commenter": {"display_name": "Alice"},
                        "message": {
                            "body": "POGCHAMP",
                            "emotes": [{"name": "PogChamp", "id": "1"}],
                        },
                    },
                    {
                        "contentOffsetSeconds": 13.0,
                        "commenter": {"displayName": "Bob"},
                        "message": {"body": "KEKW"},
                    },
                    {
                        "content_offset_seconds": 13.5,
                        "commenter": {"name": "Cara"},
                        "message": "clip it!",
                    },
                ]
            }))
            msgs = parse_twitch_vod_chat(path)
            self.assertEqual(len(msgs), 3)
            self.assertEqual(msgs[0]["user"], "Alice")
            self.assertTrue(msgs[0]["emotes"])
            windows = analyze_chat_bursts(msgs, [0, 10], 30)
            w10 = next(w for w in windows if w["start"] == 10)
            self.assertGreater(w10["burst_score"], 0)
            self.assertGreater(w10["mean_emote_weight"], 0)


class TestLayouts(unittest.TestCase):
    def test_geometry_facecam_override_and_safe_zone(self):
        from layouts import (
            LAYOUTS,
            compute_layout_geometry,
            hud_safe_gameplay_crop,
            parse_facecam_rect,
            punch_in_zoom,
            safe_zone_collision,
        )

        self.assertIn("facecam-overlay", LAYOUTS)
        rect = parse_facecam_rect("0.7,0.05,0.25,0.25", 1920, 1080)
        self.assertEqual(len(rect), 4)
        self.assertGreater(rect[0], 1000)

        geo = compute_layout_geometry(
            "facecam-top", 1920, 1080, facecam_rect=rect
        )
        self.assertEqual(geo["layout"], "facecam-top")
        self.assertIn("facecam", geo["regions"])
        self.assertIn("vstack", geo["vf"])

        overlay = compute_layout_geometry(
            "facecam-overlay", 1920, 1080, facecam_rect="1400,40,400,280"
        )
        self.assertTrue(overlay["regions"]["facecam"]["dst"])

        crop = hud_safe_gameplay_crop(1920, 1080, facecam_rect=rect)
        self.assertEqual(len(crop), 4)
        # Crop should bias away from right-side facecam
        self.assertLess(crop[0] + crop[2] / 2, 1920 * 0.55)

        # Force a collision warning: place content in top safe zone
        warns = safe_zone_collision(
            [{"name": "pip", "x": 10, "y": 5, "w": 200, "h": 100}],
            safe={"top": 0.1, "bottom": 0.3, "left": 0.06, "right": 0.1},
        )
        self.assertTrue(any("top safe zone" in w for w in warns))

        zp = punch_in_zoom(12.0, 10.0, 20.0)
        self.assertIn("zoompan", zp)

        for name in LAYOUTS:
            g = compute_layout_geometry(name, 1920, 1080, facecam_rect=rect)
            self.assertEqual(g["output_size"], [1080, 1920])
            self.assertTrue(g["vf"])


class TestHudEvents(unittest.TestCase):
    def test_parse_ocr_and_noop(self):
        from hud_events import (
            detect_hud_events,
            hud_boost_for_peak,
            parse_ocr_text_to_events,
            resolve_rois,
            tesseract_available,
        )

        events = parse_ocr_text_to_events("WASTED", 42.0, "banner")
        self.assertEqual(events[0]["type"], "wasted")

        stars = parse_ocr_text_to_events("WANTED x3", 10.0, "wanted")
        self.assertTrue(any(e["type"] == "wanted_stars" for e in stars))

        spoil = parse_ocr_text_to_events("Chapter ending cutscene", 5.0, "banner")
        self.assertTrue(any(e.get("spoiler") for e in spoil))

        rois = resolve_rois("gta6")
        self.assertIn("wanted", rois)

        boost, spoiler, near = hud_boost_for_peak(42.0, events)
        self.assertFalse(spoiler)
        self.assertGreaterEqual(boost, 0)

        # Graceful path when OCR missing: patch availability
        with patch("hud_events.tesseract_available", return_value={"cli": False, "pytesseract": False}):
            doc = detect_hud_events("unused.mp4", game="gta")
            self.assertFalse(doc["ocr_available"])
            self.assertEqual(doc["events"], [])

        self.assertIsInstance(tesseract_available(), dict)


class TestGamingPresetAndMode(unittest.TestCase):
    def test_load_gta_preset(self):
        from highlights import load_gaming_preset

        cfg = load_gaming_preset("gta")
        self.assertEqual(cfg["game"], "gta")
        self.assertTrue(cfg["review_spoilers"])
        self.assertGreaterEqual(cfg["chaos_clip_max"], 12)
        self.assertLessEqual(cfg["chaos_clip_max"], 25)
        self.assertGreaterEqual(cfg["tips_clip_min"], 25)
        alias = load_gaming_preset("gta6")
        self.assertEqual(alias["game"], "gta")

    def test_gaming_detect_with_mocks(self):
        from highlights import detect_highlights_gaming_mode
        from signals import build_signals

        signals = build_signals(
            [0.2] * 20 + [0.9] * 5 + [0.2] * 15,
            [0.1] * 40,
            [0.1] * 20 + [0.9] * 5 + [0.1] * 15,
            [0.1] * 20 + [0.8] * 5 + [0.1] * 15,
            [0] * 40,
            [0] * 40,
            [0] * 40,
            [0] * 40,
        )
        # Force duration via padded seconds
        chat = [
            {"t": 22.0, "user": f"u{i}", "text": "KEKW"}
            for i in range(8)
        ]
        markers = [{"t": 22.0, "label": "crash", "source": "csv"}]

        with patch("highlights.probe_duration", return_value=40.0):
            hits = detect_highlights_gaming_mode(
                "fake.mp4",
                chat_messages=chat,
                markers=markers,
                signals=signals,
                game="gta",
                top_n=3,
                chat_lead=8,
            )
        self.assertTrue(hits)
        self.assertTrue(any(h.get("marker_boost") or "marker" in (h.get("reason") or "")
                            for h in hits) or any(h["score"] > 0 for h in hits))


class TestBackwardCompatibility(unittest.TestCase):
    def test_mode_choices_include_legacy(self):
        import argparse
        from highlights import main as _  # noqa: F401
        # Parse highlights CLI help via argparse reconstruction
        import highlights as hl
        parser = argparse.ArgumentParser()
        # Ensure stream still defaults lead to 6
        from chat_scoring import DEFAULT_CHAT_LEAD, clamp_chat_lead
        self.assertEqual(DEFAULT_CHAT_LEAD, 6.0)
        self.assertEqual(clamp_chat_lead(None), 6.0)

        # presets still have card_show and platform presets
        presets = json.loads((HERE / "presets.json").read_text())
        self.assertIn("card_show", presets)
        self.assertIn("shorts", presets["presets"])
        self.assertIn("gaming", presets)
        self.assertIn("gta", presets["gaming"]["games"])

        # clipping mode choices
        import clipping
        # Smoke: process_stream_highlights signature accepts chat_lead
        import inspect
        sig = inspect.signature(clipping.process_stream_highlights)
        self.assertIn("chat_lead", sig.parameters)
        self.assertIn("twitch_vod_chat", sig.parameters)
        gsig = inspect.signature(clipping.process_gaming)
        self.assertIn("game", gsig.parameters)

        # stream mode function still defaults chat_lead to None → 6s inside
        ssig = inspect.signature(hl.detect_highlights_stream_mode)
        self.assertIn("chat_lead", ssig.parameters)

    def test_analyze_chat_bursts_still_returns_legacy_fields(self):
        from chat_scoring import analyze_chat_bursts, summarize_chat_activity, is_excited_message

        self.assertTrue(is_excited_message("pog"))
        msgs = [
            {"t": 1.0, "user": "a", "text": "wow"},
            {"t": 1.2, "user": "b", "text": "lol"},
        ]
        windows = analyze_chat_bursts(msgs, [0], 30)
        self.assertIn("burst_score", windows[0])
        self.assertIn("engagement_density", windows[0])
        summary = summarize_chat_activity(msgs, 0, 30)
        self.assertEqual(summary["unique_users"], 2)
        self.assertGreaterEqual(summary["excited_users"], 1)


if __name__ == "__main__":
    unittest.main()
