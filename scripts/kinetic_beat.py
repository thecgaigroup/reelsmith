#!/usr/bin/env python3
"""Beat-grid kinetic-type presets + pre-render reading-time guard.

Named entrance presets (aligned to a BPM beat grid) for kinetic type and viral
teaser hooks, plus a pre-render check that flags text cues whose on-screen
window is too short to read at a glance.

  python3 kinetic_beat.py list
  python3 kinetic_beat.py resolve slam --bpm 120
  python3 kinetic_beat.py reading-check cues.json [--bpm 120] [--wpm 240]
      [--min-seconds-per-word 0.22] [--json] [--compact-json] [--strict]

`cues.json` is a list of objects:
  {"id": "hook", "text": "Stop scrolling", "at": 0, "hold": 2}
Times `at` / `hold` / `out` are in beats when --bpm is set, else seconds.
Optional `window` (seconds) overrides computed on-screen duration.

Technique harvest (MIT, altairyash/kinetype) — preset names / beat-grid timing
and the ~0.22 s/word glance rule restated here; upstream is not vendored.
See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Named entrance presets (kinetype IN_DEFAULTS vocabulary). Values are the
# house defaults: unit of stagger, stagger seconds, entrance duration, mask.
BEAT_GRID_PRESETS = {
    "rise": {"by": "word", "stagger": 0.06, "dur": 0.9, "mask": True,
             "ease": "expo.out", "use": "Default confident line; slides up out of a mask"},
    "slam": {"by": "word", "stagger": 0.07, "dur": 0.45, "mask": False,
             "ease": "expo.out", "use": "Impact word on a beat; huge→crisp in ~0.45 s"},
    "pop": {"by": "char", "stagger": 0.025, "dur": 0.55, "mask": False,
            "ease": "back.out(2.4)", "use": "Per-character pop; short hits"},
    "cascade": {"by": "char", "stagger": 0.025, "dur": 0.8, "mask": True,
                "ease": "expo.out", "use": "Chars cascade from above with a slight rotate"},
    "flip": {"by": "char", "stagger": 0.03, "dur": 0.75, "mask": False,
             "ease": "expo.out", "use": "Perspective flip on chars"},
    "typewriter": {"by": "char", "stagger": 0.045, "dur": 0.0, "mask": False,
                   "ease": "none", "use": "Caret type-on; duration = stagger × chars"},
    "zoom": {"by": "line", "stagger": 0.08, "dur": 0.75, "mask": False,
             "ease": "expo.out", "use": "Line zooms in from oversized blur"},
    "blur": {"by": "word", "stagger": 0.08, "dur": 1.0, "mask": False,
             "ease": "power3.out", "use": "Soft supporting line from blur"},
    "wipe": {"by": "line", "stagger": 0.1, "dur": 0.8, "mask": False,
             "ease": "expo.inOut", "use": "Horizontal clip wipe on lines"},
    "stretch": {"by": "char", "stagger": 0.03, "dur": 0.8, "mask": False,
                "ease": "expo.out", "use": "Vertical scale stretch on chars"},
    "scatter": {"by": "char", "stagger": 0.012, "dur": 1.1, "mask": False,
                "ease": "expo.out", "use": "Chars scatter in then settle"},
    "slide": {"by": "line", "stagger": 0.1, "dur": 0.85, "mask": True,
              "ease": "expo.out", "use": "Lines slide in from the left under a mask"},
    "sweep": {"by": "char", "stagger": 0.035, "dur": 0.3, "mask": False,
              "ease": "power2.out", "use": "Gradient light sweep through letters"},
    "smear": {"by": "line", "stagger": 0.08, "dur": 0.9, "mask": False,
              "ease": "expo.out", "use": "Motion-blur smear entrance"},
    "drop": {"by": "line", "stagger": 0.09, "dur": 0.8, "mask": False,
             "ease": "expo.out", "use": "Drops out of a vertical motion blur"},
    "shuffle": {"by": "word", "stagger": 0.1, "dur": 0.56, "mask": False,
                "ease": "none", "use": "Words flicker typefaces then land"},
}

# Glance reading: ~4 words/s → ~0.22–0.25 s per word (kinetype check).
DEFAULT_MIN_SECONDS_PER_WORD = 0.22
# Spoken VO pacing used for viral-teaser / say lines (~2.5–2.6 wps).
DEFAULT_SAY_WPS = 2.6
# Optional WPM ceiling for on-screen reading (240 WPM ≈ 4 wps).
DEFAULT_WPM = 240


def beat_seconds(bpm):
    """Seconds per beat; None when bpm is unset."""
    if bpm is None:
        return None
    if not (40 <= float(bpm) <= 220):
        raise ValueError(f"bpm must be in 40..220, got {bpm}")
    return 60.0 / float(bpm)


def units_to_seconds(value, bpm=None):
    """Convert a beat-or-second value to seconds."""
    u = beat_seconds(bpm)
    return float(value) * u if u is not None else float(value)


def snap_to_beat(seconds, bpm, subdivision=0.25):
    """Snap a time in seconds to the nearest beat subdivision (default 1/4 beat)."""
    beat = beat_seconds(bpm)
    if beat is None:
        return float(seconds)
    step = beat * float(subdivision)
    if step <= 0:
        return float(seconds)
    return round(float(seconds) / step) * step


def resolve_preset(name, bpm=None, fps=30):
    """Return a beat-aligned preset dict ready for GSAP/Remotion authors."""
    key = str(name).strip().lower()
    if key not in BEAT_GRID_PRESETS:
        known = ", ".join(sorted(BEAT_GRID_PRESETS))
        raise KeyError(f"Unknown kinetic preset {name!r}. Choose from: {known}")
    base = dict(BEAT_GRID_PRESETS[key])
    beat = beat_seconds(bpm)
    dur_s = float(base["dur"])
    stagger_s = float(base["stagger"])
    # Align entrance duration to the nearest quarter-beat when BPM is known,
    # without shrinking below 2 frames.
    if beat is not None and dur_s > 0:
        dur_s = max(2.0 / float(fps), snap_to_beat(dur_s, bpm, 0.25))
        stagger_s = max(1.0 / float(fps), snap_to_beat(stagger_s, bpm, 0.125))
    out = {
        "id": key,
        "by": base["by"],
        "mask": base["mask"],
        "ease": base["ease"],
        "use": base["use"],
        "dur_seconds": round(dur_s, 4),
        "stagger_seconds": round(stagger_s, 4),
        "bpm": bpm,
        "beat_seconds": None if beat is None else round(beat, 6),
        "fps": int(fps),
        "stagger_frames": max(1, int(round(stagger_s * float(fps)))) if stagger_s else 0,
        "dur_frames": max(1, int(round(dur_s * float(fps)))) if dur_s else 0,
        # House recipe bridge for existing kinetic-type.md spring presets.
        "spring_hint": (
            "snappy-headline" if key in ("slam", "pop", "sweep") else
            "heavy-logo" if key in ("drop", "smear", "zoom") else
            "elegant-editorial"
        ),
    }
    return out


def word_count(text):
    cleaned = str(text or "").replace("*", " ")
    return len([w for w in cleaned.split() if w])


def required_seconds(text, min_seconds_per_word=DEFAULT_MIN_SECONDS_PER_WORD, wpm=DEFAULT_WPM):
    """Minimum on-screen seconds for readable glance + WPM ceiling."""
    words = word_count(text)
    if words <= 0:
        return 0.0
    glance = words * float(min_seconds_per_word)
    # WPM → seconds: words / (wpm/60)
    wpm_floor = (words * 60.0) / float(wpm) if wpm and wpm > 0 else 0.0
    return max(glance, wpm_floor)


def check_cue(cue, bpm=None, min_seconds_per_word=DEFAULT_MIN_SECONDS_PER_WORD,
              wpm=DEFAULT_WPM, say_wps=DEFAULT_SAY_WPS):
    """Evaluate one cue. Returns {ok, warnings, ...}."""
    cid = cue.get("id") or cue.get("name") or "?"
    text = cue.get("text") or cue.get("say") or ""
    words = word_count(text)
    warnings = []
    # On-screen window
    if cue.get("window") is not None:
        on_screen = float(cue["window"])
    else:
        at = units_to_seconds(cue.get("at", 0), bpm)
        if cue.get("hold") is not None:
            on_screen = units_to_seconds(cue["hold"], bpm)
        elif cue.get("out") is not None:
            on_screen = units_to_seconds(cue["out"], bpm) - at
        elif cue.get("scene_length") is not None:
            on_screen = units_to_seconds(cue["scene_length"], bpm) - at
        else:
            on_screen = None
    need = required_seconds(text, min_seconds_per_word=min_seconds_per_word, wpm=wpm) if words else 0.0
    if words and on_screen is not None and on_screen < need - 1e-6:
        warnings.append(
            f"{cid}: {words} words on screen for {on_screen:.2f}s; need ≥ {need:.2f}s "
            f"(~{min_seconds_per_word:.2f}s/word glance, {wpm} WPM). Lengthen the hold or split the text."
        )
    # Spoken line pacing (viral teaser / VO)
    if cue.get("say") or cue.get("kind") == "say":
        say_text = cue.get("say") or text
        say_words = word_count(say_text)
        room = on_screen if on_screen is not None else units_to_seconds(cue.get("scene_length", 0), bpm)
        if say_words and room is not None and say_words / float(say_wps) > room + 0.6:
            warnings.append(
                f"{cid}: {say_words} spoken words need ~{say_words / say_wps:.1f}s; "
                f"window has {room:.1f}s."
            )
    preset = cue.get("in") or cue.get("preset")
    resolved = None
    if preset:
        try:
            resolved = resolve_preset(preset, bpm=bpm, fps=int(cue.get("fps") or 30))
            # Entrance alone should not consume the whole readable hold.
            if on_screen is not None and resolved["dur_seconds"] > on_screen + 1e-6:
                warnings.append(
                    f"{cid}: entrance preset {preset!r} lasts {resolved['dur_seconds']:.2f}s "
                    f"but the on-screen window is only {on_screen:.2f}s."
                )
        except KeyError as err:
            warnings.append(f"{cid}: {err}")
    return {
        "id": cid,
        "words": words,
        "on_screen_seconds": None if on_screen is None else round(on_screen, 3),
        "required_seconds": round(need, 3) if words else 0.0,
        "ok": not warnings,
        "warnings": warnings,
        "preset": resolved,
    }


def reading_check(cues, bpm=None, min_seconds_per_word=DEFAULT_MIN_SECONDS_PER_WORD,
                  wpm=DEFAULT_WPM, say_wps=DEFAULT_SAY_WPS):
    """Check a list of cues; return aggregate report."""
    results = [
        check_cue(c, bpm=bpm, min_seconds_per_word=min_seconds_per_word, wpm=wpm, say_wps=say_wps)
        for c in cues
    ]
    warnings = [w for r in results for w in r["warnings"]]
    return {
        "status": "fail" if warnings else "pass",
        "bpm": bpm,
        "beat_seconds": None if bpm is None else round(beat_seconds(bpm), 6),
        "min_seconds_per_word": min_seconds_per_word,
        "wpm": wpm,
        "cues": results,
        "warnings": warnings,
        "ok_count": sum(1 for r in results if r["ok"]),
        "fail_count": sum(1 for r in results if not r["ok"]),
    }


def compact_report(report):
    return {
        "status": report.get("status"),
        "bpm": report.get("bpm"),
        "ok_count": report.get("ok_count"),
        "fail_count": report.get("fail_count"),
        "warnings": list(report.get("warnings") or []),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    sp.add_parser("list", help="List beat-grid kinetic presets")

    p = sp.add_parser("resolve", help="Resolve one preset onto a beat grid")
    p.add_argument("name")
    p.add_argument("--bpm", type=float)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--json", action="store_true")

    p = sp.add_parser("reading-check", help="Pre-render reading-time guard for text cues")
    p.add_argument("cues", type=Path, help="JSON list of cue objects")
    p.add_argument("--bpm", type=float)
    p.add_argument("--wpm", type=float, default=DEFAULT_WPM)
    p.add_argument("--min-seconds-per-word", type=float, default=DEFAULT_MIN_SECONDS_PER_WORD)
    p.add_argument("--say-wps", type=float, default=DEFAULT_SAY_WPS)
    p.add_argument("--json", action="store_true")
    p.add_argument("--compact-json", action="store_true")
    p.add_argument("--strict", action="store_true",
                   help="Exit 1 when any cue fails (default: exit 1 on fail)")

    args = ap.parse_args(argv)
    if args.cmd == "list":
        for name, meta in sorted(BEAT_GRID_PRESETS.items()):
            print(f"{name:12} by={meta['by']:5} dur={meta['dur']:.2f}s "
                  f"stagger={meta['stagger']:.3f}s mask={meta['mask']}  # {meta['use']}")
        return 0
    if args.cmd == "resolve":
        try:
            resolved = resolve_preset(args.name, bpm=args.bpm, fps=args.fps)
        except (KeyError, ValueError) as err:
            print(f"ERROR: {err}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(resolved, indent=2))
        else:
            print(f"{resolved['id']}: {resolved['use']}")
            print(f"  by={resolved['by']} dur={resolved['dur_seconds']}s "
                  f"({resolved['dur_frames']}f@{resolved['fps']}) "
                  f"stagger={resolved['stagger_seconds']}s mask={resolved['mask']}")
            if resolved["beat_seconds"]:
                print(f"  beat={resolved['beat_seconds']}s @ {resolved['bpm']} bpm → spring_hint={resolved['spring_hint']}")
        return 0
    # reading-check
    try:
        raw = json.loads(Path(args.cues).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "cues" in raw:
            cues = raw["cues"]
        elif isinstance(raw, list):
            cues = raw
        else:
            raise ValueError("cues JSON must be a list or {\"cues\": [...]}")
        report = reading_check(
            cues, bpm=args.bpm, min_seconds_per_word=args.min_seconds_per_word,
            wpm=args.wpm, say_wps=args.say_wps,
        )
    except (ValueError, OSError, json.JSONDecodeError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    if args.compact_json:
        print(json.dumps(compact_report(report), indent=2))
    elif args.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["status"].upper())
        for w in report["warnings"]:
            print(f"- {w}")
        if not report["warnings"]:
            print(f"PASS: {report['ok_count']} cue(s) readable in their windows.")
    return 1 if report["status"] != "pass" else 0


if __name__ == "__main__":
    sys.exit(main())
