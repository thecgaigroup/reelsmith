#!/usr/bin/env python3
"""Offline tests for scripts/rotation_log.py (anti-repetition log and Creative Palette Surfacer).

Every test uses a temporary log; the real /workspace/reelsmith-rotation-log.json is never touched.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "rotation_log.py"


def run(log, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--log", str(log), *args],
        capture_output=True, text=True,
    )


def test_help_and_empty_suggest():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "log.json"
        h = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
        assert h.returncode == 0 and "suggest" in h.stdout
        s = run(log, "suggest", "--full")
        assert s.returncode == 0, s.stderr
        for label in ["Music styles", "Transition families", "Visual effect kits",
                      "Layout / motion archetypes", "Audio / SFX layers", "Color palettes"]:
            assert label in s.stdout, label
        assert not log.exists(), "suggest must not create the log"


def test_record_check_and_series_window():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "log.json"
        dry = run(log, "record", "--video", "a", "--music", "uk-garage-2step",
                  "--transition", "whip-pan", "--effect", "glass-light", "--dry-run")
        assert dry.returncode == 0 and not log.exists()

        r = run(log, "record", "--video", "a", "--series", "s1", "--music", "uk-garage-2step",
                "--track", "g1.mp3", "--transition", "whip-pan", "--effect", "glass-light")
        assert r.returncode == 0, r.stdout + r.stderr
        data = json.loads(log.read_text())
        assert data["schema"] == "reelsmith-rotation-log/1" and len(data["entries"]) == 1

        # back-to-back repeat of music style fails
        c = run(log, "check", "--music", "uk-garage-2step", "--transition", "mask-wipe", "--effect", "film-tactile")
        assert c.returncode == 1 and "FAIL" in c.stdout

        # fresh combination passes
        c = run(log, "check", "--music", "neo-soul-keys", "--transition", "mask-wipe", "--effect", "film-tactile")
        assert c.returncode == 0 and "PASS" in c.stdout

        r = run(log, "record", "--video", "b", "--series", "s1", "--music", "modern-breakbeat",
                "--transition", "hard-cut-beat", "--effect", "film-tactile")
        assert r.returncode == 0

        # within last 3 of the same series
        c = run(log, "check", "--series", "s1", "--music", "uk-garage-2step",
                "--transition", "z-depth-punch", "--effect", "depth-focus")
        assert c.returncode == 1

        # same track repeat fails even with a different style label
        c = run(log, "check", "--series", "s1", "--music", "neo-soul-keys", "--track", "g1.mp3",
                "--transition", "z-depth-punch", "--effect", "depth-focus")
        assert c.returncode == 1 and "track" in c.stdout

        # record refuses a repeat unless forced
        r = run(log, "record", "--video", "c", "--music", "modern-breakbeat",
                "--transition", "z-depth-punch", "--effect", "depth-focus")
        assert r.returncode == 1 and len(json.loads(log.read_text())["entries"]) == 2
        r = run(log, "record", "--video", "c", "--music", "modern-breakbeat",
                "--transition", "z-depth-punch", "--effect", "depth-focus", "--force")
        assert r.returncode == 0
        assert json.loads(log.read_text())["entries"][-1].get("forced_repeat") is True


def test_suggest_prefers_never_used_and_marks_blocked():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "log.json"
        run(log, "record", "--video", "a", "--music", "warm-analog-synth-pulse",
            "--transition", "hard-cut-beat", "--effect", "film-tactile")
        s = run(log, "suggest", "--json")
        assert s.returncode == 0
        data = json.loads(s.stdout)
        music = data["ranked"]["music_style"]
        assert music[0]["never_used"] is True
        assert music[-1]["id"] == "warm-analog-synth-pulse"
        assert "previous video" in music[-1]["blocked"]
        assert data["recipe"]["music_style"] != "warm-analog-synth-pulse"
        assert len(json.loads(log.read_text())["entries"]) == 1


def test_handwritten_entries_aliases_and_track_ids():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "log.json"
        entries = [
            {"video": "a", "series": "s", "music_style": "driving-industrial-techno",
             "transition_family": "directional-whip", "effect_kit": "film-tactile",
             "track": "Suno Speed Limit (1569d947)"},
            {"project": "b", "music": "Suno Speed Limit 1569d947",
             "transitions": "hard ground-flip cuts on beat grid; panel rise+scale entrances"},
        ]
        original = {"schema": "reelsmith-rotation-log/1", "entries": entries}
        log.write_text(json.dumps(original))

        c = run(log, "check", "--music", "driving-industrial-techno", "--transition", "hard-cut-beat",
                "--effect", "film-tactile", "--track", "suno_speed_limit_1569d947.wav")
        assert c.returncode == 1, c.stdout + c.stderr
        for field in ["music_style", "transition_family", "effect_kit", "track"]:
            assert f"FAIL: {field} " in c.stdout, c.stdout
        assert "WARN:" in c.stdout and "effect_kit" in c.stdout

        c = run(log, "check", "--series", "s", "--transition", "whip-pan")
        assert c.returncode == 1 and "FAIL: transition_family" in c.stdout, c.stdout

        c = run(log, "check", "--music", "neo-soul-keys", "--transition", "mask-wipe",
                "--effect", "glass-light", "--track", "Suno Speed Limit (703d7f2c)")
        assert c.returncode == 0, c.stdout + c.stderr

        sug = run(log, "suggest", "--json")
        data = json.loads(sug.stdout)
        assert "Suno Speed Limit 1569d947" in data["tracks_used"]
        hard = next(r for r in data["ranked"]["transition_family"] if r["id"] == "hard-cut-beat")
        assert hard["blocked"]

        r = run(log, "record", "--video", "c", "--music", "neo-soul-keys", "--transition", "mask-wipe",
                "--effect", "glass-light", "--track", "new-track.wav")
        assert r.returncode == 0, r.stdout + r.stderr
        assert json.loads(log.read_text())["entries"][:2] == entries

        c = run(log, "check", "--track", "Suno v6.1: Speed Limit (1569d947)")
        assert c.returncode == 0 and "WARN:" in c.stdout and "used earlier" in c.stdout, c.stdout


if __name__ == "__main__":
    test_help_and_empty_suggest()
    test_record_check_and_series_window()
    test_suggest_prefers_never_used_and_marks_blocked()
    test_handwritten_entries_aliases_and_track_ids()
    print("rotation_log tests passed")
