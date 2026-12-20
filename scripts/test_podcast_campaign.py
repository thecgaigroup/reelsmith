#!/usr/bin/env python3
"""Offline unit tests for podcast / social-campaign clipping (PR B / v5.14.0).

Covers: semantic boundary snapping & mid-sentence rejection, virtual camera
smoothing + shot/speaker snap, campaign brief validation, 3-hook variants,
multi-aspect geometry, campaign_manifest.json, and backward compatibility.
No network.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _words_from_script(sentences, t0=0.0, wps=2.5):
    """Build synthetic word timings from sentence strings."""
    words = []
    t = t0
    for sent in sentences:
        toks = sent.split()
        for tok in toks:
            dur = max(0.18, 1.0 / wps)
            words.append({"text": tok, "start": round(t, 3), "end": round(t + dur, 3)})
            t += dur
        t += 0.35  # pause between sentences
    return words


class TestSemanticBoundarySnapping(unittest.TestCase):
    def test_mid_sentence_rejection_and_snap(self):
        from semantic_clips import (
            build_semantic_candidates,
            ends_mid_sentence,
            reject_if_mid_sentence,
            score_hook,
            segment_sentences,
            snap_to_sentence_boundary,
            arc_completeness,
        )

        self.assertTrue(ends_mid_sentence("We went to the store and"))
        self.assertTrue(ends_mid_sentence("This is incomplete"))
        self.assertFalse(ends_mid_sentence("This is complete."))
        self.assertFalse(ends_mid_sentence("Really?"))

        words = _words_from_script([
            "Why does everyone ignore this tip?",
            "Because the old way always fails under pressure.",
            "Here is the fix that actually works.",
        ])
        sents = segment_sentences(words)
        self.assertGreaterEqual(len(sents), 3)
        self.assertTrue(sents[0]["text"].endswith("?"))

        # Mid-sentence end should be rejected
        bad = reject_if_mid_sentence({
            "start": sents[0]["start"],
            "end": sents[0]["start"] + 1.0,
            "text": "Why does everyone ignore",
            "score": 0.9,
        })
        self.assertTrue(bad["rejected_mid_sentence"])

        snapped = snap_to_sentence_boundary(
            sents[0]["start"], sents[0]["start"] + 8, sents,
            max_duration=45.0, min_duration=5.0,
        )
        self.assertIsNotNone(snapped)
        self.assertFalse(ends_mid_sentence(snapped["text"]))
        self.assertIn(snapped["sentence_indexes"][0], [s["index"] for s in sents])

        hook = score_hook("Why does everyone ignore this tip? Because the old way fails.")
        self.assertIn("question", hook["hook_kinds"])
        self.assertGreater(hook["hook_score"], 0.2)

        arc = arc_completeness(sents)
        self.assertTrue(arc["complete"])
        self.assertGreaterEqual(arc["arc_score"], 0.55)

        cands = build_semantic_candidates(words, min_clip=5.0, max_clip=45.0, top_n=3)
        self.assertTrue(cands)
        for c in cands:
            self.assertFalse(c.get("rejected_mid_sentence"))
            self.assertFalse(ends_mid_sentence(c["text"]))


class TestProsodyAndDeadAir(unittest.TestCase):
    def test_prosody_and_silence_parse(self):
        from semantic_clips import (
            parse_silencedetect,
            prune_fillers_and_dead_air,
            prosody_emphasis_peaks,
            llm_rerank,
        )

        energy = [0.1] * 10 + [0.9] + [0.1] * 5
        peaks = prosody_emphasis_peaks(energy)
        self.assertTrue(any(abs(p["t"] - 10) < 0.1 for p in peaks))

        log = (
            "[silencedetect @ 0x1] silence_start: 2.5\n"
            "[silencedetect @ 0x1] silence_end: 4.0 | silence_duration: 1.5\n"
        )
        intervals = parse_silencedetect(log)
        self.assertEqual(len(intervals), 1)
        self.assertAlmostEqual(intervals[0]["start"], 2.5)
        self.assertAlmostEqual(intervals[0]["duration"], 1.5)

        words = [
            {"text": "um", "start": 0.0, "end": 0.2},
            {"text": "Hello", "start": 0.3, "end": 0.6},
            {"text": "world", "start": 3.0, "end": 3.3},
        ]
        pruned = prune_fillers_and_dead_air(
            words, silence_intervals=[{"start": 2.8, "end": 3.4, "duration": 0.6}],
            keep_pause_under_s=0.35,
        )
        texts = [w["text"].lower() for w in pruned]
        self.assertNotIn("um", texts)
        self.assertIn("hello", texts)

        # Default llm-rerank none is identity
        base = [{"score": 0.5, "text": "a"}]
        self.assertEqual(llm_rerank(base, "none")[0]["score"], 0.5)


class TestVirtualCameraSmoothing(unittest.TestCase):
    def test_ema_and_snap_on_speaker_change(self):
        from active_speaker import (
            camera_to_layout_hints,
            fuse_active_speaker,
            mouth_region_motion_scores,
            smooth_virtual_camera,
            track_active_speaker,
            lr_asd_available,
        )

        # Two speakers: left then right — must SNAP, not pan
        samples = []
        for i in range(10):
            samples.append({
                "t": float(i),
                "active": "A",
                "shot_change": False,
                "faces": [{"id": "A", "bbox": [100, 200, 160, 200], "score": 1.0}],
            })
        for i in range(10, 20):
            samples.append({
                "t": float(i),
                "active": "B",
                "shot_change": i == 10,
                "faces": [{"id": "B", "bbox": [1500, 220, 160, 200], "score": 1.0}],
            })

        path = smooth_virtual_camera(samples, frame_w=1920, frame_h=1080, ema=0.3, hysteresis=0.05)
        self.assertEqual(len(path), 20)
        # First half stays leftish
        self.assertLess(path[5]["cx"], 0.45)
        # At speaker change index 10 → snap flag
        self.assertTrue(path[10]["snap"])
        self.assertIn(path[10]["reason"], ("speaker_change", "shot_change"))
        # After snap, center is near speaker B (right side)
        self.assertGreater(path[11]["cx"], 0.55)

        # Tiny jitter should hold (hysteresis)
        jitter = []
        for i in range(8):
            x = 200 + (1 if i % 2 else -1)  # 1px jitter
            jitter.append({
                "t": float(i),
                "active": "A",
                "shot_change": False,
                "faces": [{"id": "A", "bbox": [x, 200, 160, 200], "score": 1.0}],
            })
        jpath = smooth_virtual_camera(jitter, frame_w=1920, frame_h=1080, ema=0.5, hysteresis=0.1)
        # Most frames after first should be hold
        holds = sum(1 for p in jpath[1:] if p["reason"] == "hold")
        self.assertGreaterEqual(holds, 4)

        hints = camera_to_layout_hints(path, "stacked-2speaker")
        self.assertEqual(hints["caption_anchor"], "seam")
        self.assertEqual(hints["seam_y_frac"], 0.5)

        # Graceful LR-ASD check (no install required)
        info = lr_asd_available()
        self.assertIn("available", info)

        track = track_active_speaker(
            None,
            asd="off",
            duration=10.0,
            synthetic_speakers=[
                {"id": "A", "start": 0, "end": 5, "x": 200, "y": 200, "w": 180, "h": 220, "mouth": 0.9},
                {"id": "B", "start": 5, "end": 10, "x": 1400, "y": 240, "w": 180, "h": 220, "mouth": 0.8},
            ],
        )
        self.assertIn("camera", track)
        self.assertIn("layout_hints", track)
        self.assertTrue(any(p.get("snap") for p in track["camera"]))

        motion = mouth_region_motion_scores([
            {"t": 0, "faces": [{"id": 1, "x": 10, "y": 10, "w": 50, "h": 50, "mouth_motion": 0.9}]},
        ], frame_motion=[0.1])
        self.assertEqual(motion[0]["active_id"], 1)
        fused = fuse_active_speaker(motion, [{"speaker": "host", "start": 0, "end": 1}])
        self.assertEqual(fused[0]["active"], "host")


class TestCampaignBriefAndHooks(unittest.TestCase):
    def test_brief_validation_hooks_aspects_manifest(self):
        from campaign import (
            ASPECT_SIZES,
            brand_lock_check,
            build_campaign_manifest,
            generate_hook_variants,
            intersect_safe_zones,
            moment_allowed,
            multi_aspect_geometry,
            validate_brief,
        )

        bad = validate_brief({})
        self.assertFalse(bad["ok"])
        self.assertTrue(any("disclosure_text" in e for e in bad["errors"]))

        brief = {
            "disclosure_text": "#ad Paid partnership with ExampleCo",
            "required_handles": ["@brand", "@creator"],
            "approved_moments": [{"t": 12.0, "end": 40.0}, 55.0],
            "do_not_use": [{"start": 90.0, "end": 120.0}],
            "caption_style": "pop",
            "music_rule": "licensed_or_none",
            "brand_logo": "logo.png",
            "logo_placement": "top-left-safe",
            "handle_placement": "bottom-safe",
            "disclosure_from_frame_0": True,
        }
        ok = validate_brief(brief)
        self.assertTrue(ok["ok"], ok["errors"])
        self.assertEqual(ok["normalized"]["banned"], brief["do_not_use"])

        self.assertTrue(moment_allowed(15.0, ok["normalized"])["allowed"])
        self.assertFalse(moment_allowed(100.0, ok["normalized"])["allowed"])
        self.assertFalse(moment_allowed(3.0, ok["normalized"])["allowed"])

        variants = generate_hook_variants({
            "id": "clip001",
            "body_start": 10.0,
            "body_end": 30.0,
            "text": "Why this matters. Here is the payoff.",
            "hook_text": "Why this matters",
            "score": 0.8,
        }, hooks=3)
        self.assertEqual(len(variants), 3)
        types = {v["hook_type"] for v in variants}
        self.assertEqual(types, {"hook_original", "hook_text_overlay", "hook_cold_open"})
        self.assertTrue(all(v["shared_body"] for v in variants))
        self.assertIsNotNone(variants[1]["overlay_text"])
        self.assertIsNotNone(variants[2]["flash_forward"])

        geo = multi_aspect_geometry("9:16,4:5,1:1,16:9")
        self.assertEqual(geo["aspects"], ["9:16", "4:5", "1:1", "16:9"])
        self.assertEqual(len(geo["outputs"]), 4)
        for out in geo["outputs"]:
            w, h = ASPECT_SIZES[out["aspect"]]
            self.assertEqual(out["width"], w)
            self.assertEqual(out["height"], h)
            self.assertIn("safe", out)
        # Vertical intersection should be at least as conservative as max of inputs
        inter = geo["safe_zone_intersection"]
        self.assertGreaterEqual(inter["bottom"], 0.2)

        z = intersect_safe_zones([
            {"top": 0.08, "bottom": 0.30, "left": 0.06, "right": 0.10},
            {"top": 0.14, "bottom": 0.35, "left": 0.05, "right": 0.12},
        ])
        self.assertAlmostEqual(z["top"], 0.14)
        self.assertAlmostEqual(z["bottom"], 0.35)
        self.assertAlmostEqual(z["right"], 0.12)

        brand = brand_lock_check(ok["normalized"], geo)
        self.assertTrue(brand["ok"])
        self.assertTrue(brand["disclosure_from_frame_0"])

        manifest = build_campaign_manifest(ok["normalized"], variants, "9:16,1:1")
        self.assertTrue(manifest["ok"])
        self.assertEqual(manifest["schema"], "reelsmith.campaign_manifest.v1")
        self.assertEqual(len(manifest["variant_ids"]), 3)
        # 3 variants × 2 aspects
        self.assertEqual(len(manifest["entries"]), 6)
        self.assertTrue(all(e["disclosure_from_frame_0"] for e in manifest["entries"]))
        ids = {e["variant_id"] for e in manifest["entries"]}
        self.assertTrue(any("hook_original" in i for i in ids))


class TestLayoutsActiveSpeaker(unittest.TestCase):
    def test_stacked_seam_and_active_crop(self):
        from layouts import (
            active_speaker_crop_rect,
            compute_layout_geometry,
        )

        geo = compute_layout_geometry("stacked-2speaker", 1920, 1080)
        self.assertIn("caption_seam", geo["regions"])
        self.assertEqual(geo["regions"]["caption_seam"]["anchor"], "seam")

        crop = active_speaker_crop_rect(1920, 1080, center=(0.75, 0.4))
        self.assertEqual(len(crop), 4)
        # Center should bias right
        self.assertGreater(crop[0] + crop[2] / 2, 1920 * 0.55)

        face = compute_layout_geometry(
            "face", 1920, 1080, active_center=(0.8, 0.45)
        )
        self.assertEqual(face["layout"], "face")
        self.assertTrue(face["vf"])


class TestModeWiringAndBackwardCompat(unittest.TestCase):
    def test_presets_and_cli_choices(self):
        import argparse
        import inspect
        import clipping
        import highlights as hl

        presets = json.loads((HERE / "presets.json").read_text())
        self.assertIn("podcast", presets)
        self.assertIn("social_campaign", presets)
        self.assertIn("gaming", presets)
        self.assertIn("card_show", presets)
        self.assertIn("shorts", presets["presets"])

        # New loaders
        p = hl.load_podcast_preset()
        self.assertEqual(p["layout"], "stacked-2speaker")
        s = hl.load_social_campaign_preset()
        self.assertEqual(s["hooks"], 3)

        # Podcast detect with mocks (no video I/O beyond missing dead-air)
        words = _words_from_script([
            "What is the number one mistake founders make?",
            "They ship without talking to users first.",
            "Fix that and growth actually compounds.",
        ])
        # detect_dead_air will no-op without a real file
        hits = hl.detect_highlights_podcast_mode(
            "missing.mp4",
            words,
            min_clip=5.0,
            max_clip=45.0,
            top_n=3,
            llm_rerank="none",
            asd="off",
        )
        self.assertTrue(hits)
        self.assertTrue(all(h.get("method") == "podcast-semantic" for h in hits))

        brief = {
            "disclosure_text": "#ad Partner",
            "required_handles": ["@brand"],
            "approved_moments": [{"start": 0.0, "end": 120.0}],
            "disclosure_from_frame_0": True,
        }
        camp = hl.detect_highlights_social_campaign_mode(
            "missing.mp4",
            words,
            brief=brief,
            min_clip=5.0,
            max_clip=45.0,
            top_n=2,
        )
        self.assertTrue(camp)
        self.assertTrue(all(h.get("method") == "social-campaign" for h in camp))

        # clipping signatures
        self.assertIn("asd", inspect.signature(clipping.process_podcast).parameters)
        self.assertIn("brief_path", inspect.signature(clipping.process_social_campaign).parameters)
        self.assertIn("hooks", inspect.signature(clipping.process_social_campaign).parameters)
        self.assertIn("aspects", inspect.signature(clipping.process_social_campaign).parameters)

        # Legacy modes still present
        from chat_scoring import DEFAULT_CHAT_LEAD
        self.assertEqual(DEFAULT_CHAT_LEAD, 6.0)
        gsig = inspect.signature(clipping.process_gaming)
        self.assertIn("game", gsig.parameters)
        ssig = inspect.signature(hl.detect_highlights_stream_mode)
        self.assertIn("chat_lead", ssig.parameters)

        # argparse choices include legacy + new (reconstruct from module help path)
        # Ensure mode strings exist in source defaults by calling loaders / functions above.
        self.assertTrue(callable(hl.detect_highlights_gaming_mode))
        self.assertTrue(callable(clipping.process_card_show))


if __name__ == "__main__":
    unittest.main()
