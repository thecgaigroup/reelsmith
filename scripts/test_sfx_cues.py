import json
from pathlib import Path

import pytest

from sfx_cues import ASSET_DIR, cut_times, load_sounds, plan_cues

FIXTURES = Path(__file__).parent / "fixtures" / "finish_pass"


@pytest.mark.parametrize("contents", ["", "\nStart Time (seconds)\n", "  \n"])
def test_scene_csv_requires_first_row(tmp_path, contents):
    scenes = tmp_path / "scenes.csv"
    scenes.write_text(contents)
    with pytest.raises(ValueError, match="scene CSV needs a non-blank first row"):
        cut_times(None, scenes)


def test_bundled_audio_is_verified():
    sounds = load_sounds()
    assert set(sounds) == {"click", "latch", "whoosh", "riser", "impact"}
    assert {s.file for s in sounds.values()} == {p.name for p in ASSET_DIR.glob("*.wav")}


@pytest.mark.parametrize("field,value", [("license", "CC-BY-4.0"), ("sha256", "0" * 64)])
def test_modified_manifest_is_refused(tmp_path, field, value):
    import shutil

    shutil.copytree(ASSET_DIR, tmp_path / "sfx")
    manifest = tmp_path / "sfx" / "manifest.json"
    data = json.loads(manifest.read_text())
    data["sounds"][0][field] = value
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=field):
        load_sounds(manifest.parent)


def test_reproduces_signal_reference():
    events = json.loads((FIXTURES / "signal_cue_events.json").read_text())
    reference = json.loads((FIXTURES / "signal_cues_reference.json").read_text())["cues"]
    cues = plan_cues(**events)
    assert len(cues) == len(reference) == 23
    for found, expected in zip(cues, reference):
        assert found.sound == expected["sound"]
        assert found.time == pytest.approx(expected["time"], abs=1 / 30)
        assert found.gain_db == expected["gain_db"]


def test_license_table_matches_manifest():
    notice = (ASSET_DIR / "LICENSES.md").read_text()
    manifest = json.loads((ASSET_DIR / "manifest.json").read_text())
    assert "CC0-1.0" in notice
    for sound in manifest["sounds"]:
        assert sound["license"] == "CC0-1.0"
        assert sound["file"] in notice
        assert sound["sha256"] in notice


def test_changed_wav_is_refused(tmp_path):
    import shutil

    library = tmp_path / "sfx"
    shutil.copytree(ASSET_DIR, library)
    wav = library / "cgai_click_v1.wav"
    wav.write_bytes(wav.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="sha256"):
        load_sounds(library)


def test_motion_and_cut_strength_follow_cfr_picture_time(tmp_path):
    from sfx_cues import cue_events, ffmpeg

    clip = tmp_path / "motion.mp4"
    ffmpeg("-v", "error", "-f", "lavfi", "-i", "color=black:s=96x96:r=30:d=9",
           "-vf", "drawbox=c=white:t=fill:enable='gte(t,2)'",
           "-fps_mode", "passthrough", "-c:v", "libx264", "-output_ts_offset", "0.375", clip)
    scenes = tmp_path / "scenes.csv"
    scenes.write_text("Timecode List:\n")
    events = cue_events(clip, 9, 30, scenes)
    clicks = [cue.time for cue in plan_cues(**events) if cue.sound == "click"]
    assert clicks == [pytest.approx(2, abs=1/30)]

    scenes.write_text("Timecode List:,00:00:01.990\n")
    events = cue_events(clip, 9, 30, scenes)
    assert events["cuts"][0][1] > 200


def test_duck_for_dialogue():
    """Test dialogue ducking function adapted from ReelCue."""
    import numpy as np
    from sfx_cues import duck_for_dialogue, SR
    
    # Create 2 seconds of test audio
    duration = 2.0
    music = np.ones((int(duration * SR), 2), dtype=np.float64)
    
    # Speech from 0.5s to 1.5s
    speech_segments = [{"start": 0.5, "end": 1.5}]
    
    ducked = duck_for_dialogue(music, speech_segments, sr=SR, duck_db=-6.0)
    
    # Check that audio is ducked during speech window (with pre/post margins)
    # At 1.0s (middle of speech), should be ducked
    mid_idx = int(1.0 * SR)
    mid_gain = np.mean(ducked[mid_idx:mid_idx+1000, 0])
    assert mid_gain < 0.6  # Should be significantly lower than 1.0
    
    # At 0.0s (before speech), should be near full volume
    start_gain = np.mean(ducked[0:1000, 0])
    assert start_gain > 0.95
    
    # At 1.9s (after speech), should be near full volume
    end_idx = int(1.9 * SR)
    end_gain = np.mean(ducked[end_idx:end_idx+1000, 0])
    assert end_gain > 0.95


def test_duck_for_dialogue_short_clip():
    """Test dialogue ducking on clips shorter than the smoothing window (regression test)."""
    import numpy as np
    from sfx_cues import duck_for_dialogue, SR
    
    # Create a very short clip (100 stereo frames, ~2ms at 48kHz)
    # This is shorter than the 80ms (3840 frames) smoothing window
    music = np.ones((100, 2), dtype=np.float64)
    
    # No speech segments
    speech_segments = []
    
    # Should not crash and should return the same audio
    ducked = duck_for_dialogue(music, speech_segments, sr=SR)
    
    assert ducked.shape == music.shape
    assert np.allclose(ducked, music)
    
    # Test with an empty clip
    empty = np.ones((0, 2), dtype=np.float64)
    ducked_empty = duck_for_dialogue(empty, speech_segments, sr=SR)
    assert ducked_empty.shape == (0, 2)


def test_insert_hard_stop():
    """Test held-beat hard stop function adapted from ReelCue."""
    import numpy as np
    from sfx_cues import insert_hard_stop, SR
    
    # Create 2 seconds of test audio
    duration = 2.0
    music = np.ones((int(duration * SR), 2), dtype=np.float64)
    
    # Insert hard stop from 1.0s to 1.1s
    insert_hard_stop(music, 1.0, 1.1, sr=SR, fade_ms=8.0)
    
    # Check that audio is silent in the middle of the stop window
    mid_idx = int(1.05 * SR)
    mid_level = np.max(np.abs(music[mid_idx:mid_idx+100]))
    assert mid_level < 0.01  # Should be near zero
    
    # Check that audio before and after is still at full volume
    before_idx = int(0.5 * SR)
    before_level = np.mean(music[before_idx:before_idx+1000, 0])
    assert before_level > 0.95
    
    after_idx = int(1.5 * SR)
    after_level = np.mean(music[after_idx:after_idx+1000, 0])
    assert after_level > 0.95
