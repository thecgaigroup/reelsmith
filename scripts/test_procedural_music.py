#!/usr/bin/env python3
"""Offline unit tests for the optional music-skill procedural bed helper.

No network, no soundbank download, no music-skill install required.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import procedural_music as pm

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCRIPT = HERE / "procedural_music.py"


def test_beat_and_sync_math():
    assert pm.beat_to_seconds(0, 120) == 0.0
    assert pm.beat_to_seconds(4, 120) == pytest.approx(2.0)
    assert pm.sync_point_seconds(16, 37, 120) == pytest.approx(8.0 + 0.037)
    assert pm.sync_point_seconds(32, 0, 120) == pytest.approx(16.0)
    with pytest.raises(ValueError):
        pm.beat_to_seconds(1, 0)


def test_parse_tap_tokens():
    tap = pm.parse_tap_token("impact@b(32):0", 120)
    assert tap["role"] == "impact"
    assert tap["beat"] == 32
    assert tap["offset_ms"] == 0.0
    assert tap["seconds"] == pytest.approx(16.0)

    whoosh = pm.parse_tap_token("whoosh@b(16):+37", 120)
    assert whoosh["offset_ms"] == 37.0
    assert whoosh["seconds"] == pytest.approx(8.037)

    absolute = pm.parse_tap_token("knock@4.5:-40", 100)
    assert absolute["beat"] is None
    assert absolute["seconds"] == pytest.approx(4.5 - 0.040)

    with pytest.raises(ValueError):
        pm.parse_tap_token("not-a-tap", 120)


def test_parse_duck_tokens():
    win = pm.parse_duck_token("4.0-9.5:VO")
    assert win == {"start": 4.0, "end": 9.5, "reason": "VO"}
    bare = pm.parse_duck_token("1-2")
    assert bare["reason"] == "speech"
    with pytest.raises(ValueError):
        pm.parse_duck_token("9-1")
    with pytest.raises(ValueError):
        pm.parse_duck_token("nope")


def test_normalize_spec_validates_bounds():
    spec = pm.normalize_spec(
        duration_s=32,
        bpm=120,
        sync_taps=[{"role": "impact", "beat": 32, "offset_ms": 0}],
        duck_windows=[{"start": 4, "end": 9, "reason": "VO"}],
    )
    assert spec["sync_taps"][0]["seconds"] == pytest.approx(16.0)
    assert spec["target_lufs"] == -14.0
    assert spec["true_peak_dbtp"] == -1.5

    with pytest.raises(ValueError):
        pm.normalize_spec(duration_s=-1)
    with pytest.raises(ValueError):
        pm.normalize_spec(
            duration_s=10,
            sync_taps=[{"role": "x", "beat": 100, "offset_ms": 0}],
        )


def test_suggest_sections_scales_with_duration():
    short = pm.suggest_sections(8, 120)
    assert len(short) == 1
    assert short[0]["id"] == "bed"
    long = pm.suggest_sections(60, 120)
    assert [s["id"] for s in long] == ["intro", "body", "exit"]
    assert sum(s["bars"] for s in long) >= 1


def test_build_brief_uses_only_real_commands():
    spec = pm.normalize_spec(
        title="Test bed",
        duration_s=32,
        bpm=120,
        mood="calm",
        style="electronic/synthwave",
        sync_taps=[{"role": "whoosh", "beat": 16, "offset_ms": 37, "picture": "seam"}],
        duck_windows=[{"start": 4.0, "end": 9.5, "reason": "VO"}],
    )
    doc = pm.build_brief_document(spec, studio=None)
    assert doc["reelsmith"]["lane"] == "procedural-music"
    cmds = doc["brief"]["music_skill_commands"]
    for name in ("doctor", "start", "review", "render", "analyze", "round", "validate"):
        assert name in cmds
        assert "studio.py" in cmds[name]
    # No invented subcommands
    joined = " ".join(cmds.values())
    for fake in ("--magic-bed", "generate-audio", "suno", "fetch_soundbanks --yes"):
        assert fake not in joined
    md = pm.brief_markdown(doc)
    assert "Test bed" in md
    assert "whoosh" in md
    assert "preview pending listening" in md.lower() or "pending listening" in md


def test_duck_plan_matches_sfx_cues_contract():
    plan = pm.build_duck_plan(
        [{"start": 1.0, "end": 2.0, "reason": "VO"}],
        duck_db=-6.0,
    )
    assert plan["speech_segments"] == [
        {"start": 1.0, "end": 2.0, "reason": "VO"}
    ]
    assert plan["duck_db"] == -6.0
    assert plan["pre_s"] == pytest.approx(0.22)
    assert plan["post_s"] == pytest.approx(0.28)
    assert "duck_for_dialogue" in plan["reelsmith"]["handoff"]
    assert plan["dry_run_safe"] is True


def test_studio_help_validator():
    good = """
    usage: studio.py
    MIT. Single-agent music production
    start  Start a piece
    review Ask the questions a score raises
    render Render, mix and master
    analyze Measure a finished render
    song.json
    """
    assert pm.studio_help_looks_valid(good)
    assert not pm.studio_help_looks_valid("usage: studio.py\nstart\nrender\n")
    assert not pm.studio_help_looks_valid("unrelated helper")


def test_detect_missing_without_install(monkeypatch, tmp_path):
    monkeypatch.delenv("MUSIC_SKILL_HOME", raising=False)
    monkeypatch.delenv("MUSIC_SKILL_CONFIG", raising=False)
    monkeypatch.setattr(pm, "candidate_studio_paths", lambda explicit=None: [tmp_path / "nope.py"])
    info = pm.detect_music_skill()
    assert info["installed"] is False
    assert "Install the skill yourself" in info["install_hint"]


def test_detect_finds_fake_studio(monkeypatch, tmp_path):
    studio = tmp_path / "studio.py"
    studio.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "print('music production studio.py')\n"
        "print('start review render analyze song.json Fluidsynth')\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(pm, "candidate_studio_paths", lambda explicit=None: [studio])
    info = pm.detect_music_skill()
    assert info["installed"] is True
    assert info["studio"] == str(studio.resolve())


def test_cli_check_missing_exits_1(monkeypatch):
    monkeypatch.delenv("MUSIC_SKILL_HOME", raising=False)
    monkeypatch.setattr(
        pm,
        "detect_music_skill",
        lambda explicit=None: {
            "installed": False,
            "studio": "",
            "skill_root": "",
            "config_env": "",
            "home_env": "",
            "checked": [],
            "install_hint": pm.INSTALL_HINT,
        },
    )
    assert pm.main(["check"]) == 1


def test_cli_brief_dry_run_stdout(tmp_path):
    cues = tmp_path / "cues.json"
    cues.write_text(
        json.dumps(
            {
                "title": "CLI bed",
                "duration_s": 20,
                "bpm": 100,
                "mood": "dark",
                "sync_taps": [{"role": "impact", "beat": 8, "offset_ms": 0}],
                "duck_windows": [{"start": 2, "end": 5, "reason": "VO"}],
            }
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "brief", "--cues", str(cues), "--dry-run", "--json"],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(REPO),
        env={**os.environ, "MUSIC_SKILL_HOME": str(tmp_path / "absent")},
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["brief"]["title"] == "CLI bed"
    assert data["brief"]["bpm"] == 100
    assert data["brief"]["hit_points"][0]["role"] == "impact"


def test_cli_brief_writes_files(tmp_path):
    out = tmp_path / "bed"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "brief",
            "--title",
            "Written bed",
            "--duration",
            "24",
            "--bpm",
            "110",
            "--mood",
            "bright",
            "--tap",
            "whoosh@b(8):+37",
            "--duck",
            "3-6:VO",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(REPO),
        env={**os.environ, "MUSIC_SKILL_HOME": str(tmp_path / "absent")},
    )
    assert result.returncode == 0, result.stderr
    assert (out / "brief.json").is_file()
    assert (out / "brief.md").is_file()
    assert (out / "duck_plan.json").is_file()
    doc = json.loads((out / "brief.json").read_text(encoding="utf-8"))
    assert doc["brief"]["title"] == "Written bed"
    assert "whoosh" in (out / "brief.md").read_text(encoding="utf-8")


def test_cli_duck_plan_dry_run():
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "duck-plan",
            "--duck",
            "1.5-3.0:live-hype",
            "--dry-run",
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(REPO),
    )
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["speech_segments"][0]["reason"] == "live-hype"


def test_install_hint_never_auto_installs():
    assert "Never auto-installs" in (pm.__doc__ or "")
    assert "npx skills add owoevan-dev/music-skill" in pm.INSTALL_HINT
    assert "plugin enable --code" not in pm.INSTALL_HINT
    assert "Reelsmith never auto-installs" in pm.INSTALL_HINT


def test_reference_doc_exists_and_names_real_commands():
    doc = (REPO / "references" / "procedural-music.md").read_text(encoding="utf-8")
    assert "owoevan-dev/music-skill" in doc
    for cmd in ("studio.py review", "studio.py analyze", "studio.py render", "studio.py start"):
        assert cmd in doc
    assert "never auto-install" in doc.lower()
    assert "CC0" in doc
    assert ("-14" in doc) or ("\u221214" in doc)  # ASCII or Unicode minus


def test_music_md_scouts_procedural_lane():
    music = (REPO / "references" / "music.md").read_text(encoding="utf-8")
    assert "procedural-music.md" in music
