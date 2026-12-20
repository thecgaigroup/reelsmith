#!/usr/bin/env python3
"""Optional music-skill procedural bed helper for Reelsmith.

Detect whether owoevan-dev/music-skill is installed locally, convert a
Reelsmith cue sheet / timing spec into a structured composition brief, and
emit a stem-aware ducking plan that hands off to Reelsmith's existing mix
pipeline. Never auto-installs music-skill, never downloads sound banks, and
never enables third-party plugins.

Usage:
  python3 procedural_music.py check
  python3 procedural_music.py brief --duration 32 --bpm 120 --mood bright --out OUT/
  python3 procedural_music.py duck-plan --duck 4.0-9.5:VO --out duck_plan.json
  python3 procedural_music.py brief --cues cues.json --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
VERSION_FILE = REPO / "VERSION"

# Grounded in music-skill studio.py --help (v0.16.x): real subcommands only.
MUSIC_SKILL_COMMANDS = (
    "start",
    "validate",
    "review",
    "round",
    "render",
    "analyze",
    "compare",
    "revise",
    "doctor",
    "words",
    "export-midi",
)

# House social delivery (loudness-accessibility.md / music.md).
DEFAULT_TARGET_LUFS = -14.0
DEFAULT_TRUE_PEAK_DBTP = -1.5

# Match music.md Mixing + sfx_cues.duck_for_dialogue defaults.
DEFAULT_DUCK_DB = -6.0
DEFAULT_DUCK_PRE_S = 0.22
DEFAULT_DUCK_POST_S = 0.28

INSTALL_HINT = """\
music-skill is not installed (or MUSIC_SKILL_HOME / --studio does not point at it).

Install the skill yourself (Reelsmith never auto-installs it):
  • Claude Code: add marketplace owoevan-dev/music-skill, then
      /plugin install music-skill@music-skill
  • Codex CLI:
      codex plugin marketplace add owoevan-dev/music-skill
      codex plugin add music-skill@music-skill
  • Other agents: npx skills add owoevan-dev/music-skill

Then set up the renderer on this machine (Python 3.10+, NumPy, FluidSynth, FFmpeg 6+).
From the music-skill checkout / skill folder:
  python -m venv <work>/.venv
  <venv>/python -m pip install -r skills/music-production/requirements.txt
  <venv>/python skills/music-production/scripts/bootstrap.py --system \\
      --runtime <work>/.runtime --config ~/.music-skill/local-config.json
  <venv>/python skills/music-production/scripts/studio.py doctor --config ~/.music-skill/local-config.json

Optional sound banks are large (~1–12 GB). Fetch them only after the user agrees:
  fetch_soundbanks.py --tier lite
  # or: fetch_soundbanks.py --only orchestra|band|world|examples

Point Reelsmith at the install:
  export MUSIC_SKILL_HOME=/path/to/music-skill   # repo root containing skills/music-production/
  export MUSIC_SKILL_CONFIG=~/.music-skill/local-config.json

Docs: references/procedural-music.md
Upstream: https://github.com/owoevan-dev/music-skill
"""


def reelsmith_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def beat_to_seconds(beat: float, bpm: float) -> float:
    if bpm <= 0:
        raise ValueError(f"bpm must be positive, got {bpm}")
    return float(beat) * (60.0 / float(bpm))


def sync_point_seconds(beat: float, offset_ms: float, bpm: float) -> float:
    """Picture event time: b(n) + offset_ms/1000 (music.md sync taps)."""
    return beat_to_seconds(beat, bpm) + (float(offset_ms) / 1000.0)


def parse_tap_token(token: str, bpm: float) -> Dict[str, Any]:
    """Parse ROLE@b(N):OFFSET or ROLE@SECONDS:OFFSET_MS.

    Examples:
      impact@b(32):0
      whoosh@b(16):+37
      knock@4.5:-40
    """
    raw = token.strip()
    match = re.fullmatch(
        r"(?P<role>[A-Za-z][\w-]*)@(?P<when>b\(\s*[+-]?\d+(?:\.\d+)?\s*\)|[+-]?\d+(?:\.\d+)?)"
        r"(?::(?P<offset>[+-]?\d+(?:\.\d+)?))?",
        raw,
    )
    if not match:
        raise ValueError(
            f"bad --tap {token!r}; expected ROLE@b(N)[:offset_ms] or ROLE@seconds[:offset_ms]"
        )
    role = match.group("role")
    when = match.group("when")
    offset_ms = float(match.group("offset") or 0.0)
    beat: Optional[float] = None
    if when.startswith("b("):
        beat = float(when[2:-1])
        seconds = sync_point_seconds(beat, offset_ms, bpm)
    else:
        seconds = float(when) + offset_ms / 1000.0
    return {
        "role": role,
        "beat": beat,
        "offset_ms": offset_ms,
        "seconds": round(seconds, 6),
        "picture": "",
    }


def parse_duck_token(token: str) -> Dict[str, Any]:
    """Parse START-END or START-END:REASON into a duck window."""
    raw = token.strip()
    match = re.fullmatch(
        r"(?P<start>[+-]?\d+(?:\.\d+)?)\s*-\s*(?P<end>[+-]?\d+(?:\.\d+)?)"
        r"(?::(?P<reason>.+))?",
        raw,
    )
    if not match:
        raise ValueError(
            f"bad --duck {token!r}; expected START-END or START-END:reason (seconds)"
        )
    start = float(match.group("start"))
    end = float(match.group("end"))
    if end <= start:
        raise ValueError(f"duck window end must be after start: {token!r}")
    reason = (match.group("reason") or "speech").strip()
    return {"start": start, "end": end, "reason": reason}


def load_cues_file(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: cue sheet must be a JSON object")
    return data


def normalize_spec(
    *,
    title: str = "Procedural bed",
    duration_s: float = 30.0,
    bpm: float = 120.0,
    mood: str = "bright",
    style: str = "",
    sync_taps: Optional[Sequence[Dict[str, Any]]] = None,
    duck_windows: Optional[Sequence[Dict[str, Any]]] = None,
    sections: Optional[Sequence[Dict[str, Any]]] = None,
    extras: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")
    if bpm <= 0:
        raise ValueError("bpm must be positive")
    taps: List[Dict[str, Any]] = []
    for tap in sync_taps or []:
        if "seconds" in tap:
            seconds = float(tap["seconds"])
            beat = tap.get("beat")
            offset_ms = float(tap.get("offset_ms") or 0.0)
        elif "beat" in tap:
            beat = float(tap["beat"])
            offset_ms = float(tap.get("offset_ms") or 0.0)
            seconds = sync_point_seconds(beat, offset_ms, bpm)
        else:
            raise ValueError("sync tap needs 'beat' or 'seconds'")
        if seconds < 0 or seconds > duration_s + 1.0:
            raise ValueError(
                f"sync tap at {seconds}s is outside duration {duration_s}s (+1s slack)"
            )
        taps.append(
            {
                "role": str(tap.get("role") or "hit"),
                "beat": None if beat is None else float(beat),
                "offset_ms": offset_ms,
                "seconds": round(float(seconds), 6),
                "picture": str(tap.get("picture") or ""),
                "bed_db": tap.get("bed_db"),
            }
        )
    windows: List[Dict[str, Any]] = []
    for win in duck_windows or []:
        start = float(win["start"])
        end = float(win["end"])
        if end <= start:
            raise ValueError(f"duck window end must be after start: {win}")
        windows.append(
            {
                "start": start,
                "end": end,
                "reason": str(win.get("reason") or "speech"),
            }
        )
    return {
        "title": title,
        "duration_s": float(duration_s),
        "bpm": float(bpm),
        "mood": mood,
        "style": style,
        "sync_taps": taps,
        "duck_windows": windows,
        "sections": list(sections or []),
        "extras": dict(extras or {}),
        "target_lufs": DEFAULT_TARGET_LUFS,
        "true_peak_dbtp": DEFAULT_TRUE_PEAK_DBTP,
    }


def spec_from_cues_and_args(args: argparse.Namespace) -> Dict[str, Any]:
    base: Dict[str, Any] = {}
    if args.cues:
        base = load_cues_file(Path(args.cues))
    title = args.title or base.get("title") or "Procedural bed"
    duration_s = (
        args.duration
        if args.duration is not None
        else float(base.get("duration_s") or base.get("duration") or 30.0)
    )
    bpm = args.bpm if args.bpm is not None else float(base.get("bpm") or 120.0)
    mood = args.mood or base.get("mood") or "bright"
    style = args.style if args.style is not None else (base.get("style") or "")

    taps: List[Dict[str, Any]] = list(base.get("sync_taps") or base.get("cues") or [])
    for token in args.tap or []:
        taps.append(parse_tap_token(token, bpm))

    windows: List[Dict[str, Any]] = list(base.get("duck_windows") or [])
    for token in args.duck or []:
        windows.append(parse_duck_token(token))

    known = {
        "title",
        "duration_s",
        "duration",
        "bpm",
        "mood",
        "style",
        "sync_taps",
        "cues",
        "duck_windows",
        "sections",
        "target_lufs",
        "true_peak_dbtp",
    }
    extras = {k: v for k, v in base.items() if k not in known}
    if "sections" in base and isinstance(base["sections"], list):
        sections = base["sections"]
    else:
        sections = []

    spec = normalize_spec(
        title=title,
        duration_s=duration_s,
        bpm=bpm,
        mood=mood,
        style=style,
        sync_taps=taps,
        duck_windows=windows,
        sections=sections,
        extras=extras,
    )
    if base.get("target_lufs") is not None:
        spec["target_lufs"] = float(base["target_lufs"])
    if base.get("true_peak_dbtp") is not None:
        spec["true_peak_dbtp"] = float(base["true_peak_dbtp"])
    return spec


def suggest_sections(duration_s: float, bpm: float) -> List[Dict[str, Any]]:
    """Heuristic bar layout for studio.py start --section hints (4/4)."""
    beats = duration_s * (bpm / 60.0)
    bars = max(1, int(round(beats / 4.0)))
    if bars <= 8:
        return [{"id": "bed", "bars": bars, "function": "full"}]
    intro = max(2, bars // 6)
    exit_bars = max(2, bars // 8)
    body = max(1, bars - intro - exit_bars)
    return [
        {"id": "intro", "bars": intro, "function": "enter soft"},
        {"id": "body", "bars": body, "function": "main bed"},
        {"id": "exit", "bars": exit_bars, "function": "resolve / fade"},
    ]


def music_skill_command_examples(spec: Dict[str, Any], studio: Optional[Path]) -> Dict[str, str]:
    studio_bin = str(studio) if studio else "<skill>/scripts/studio.py"
    project = "<project>"
    config = "${MUSIC_SKILL_CONFIG:-~/.music-skill/local-config.json}"
    tempo = int(round(spec["bpm"]))
    sections = spec["sections"] or suggest_sections(spec["duration_s"], spec["bpm"])
    section_flags = " ".join(f'--section {s["id"]}:{int(s["bars"])}' for s in sections)
    title = spec["title"].replace('"', '\\"')
    style_flag = f' --style "{spec["style"]}"' if spec.get("style") else ""
    return {
        "doctor": f'python {studio_bin} doctor --config {config}',
        "words": f"python {studio_bin} words {project}",
        "start": (
            f'python {studio_bin} start {project} --title "{title}" '
            f"--tempo {tempo} {section_flags}"
            f'{style_flag} --part "pad harmony" --part "bass bass" '
            f"--part \"drums drums\" --config {config}"
        ),
        "validate": f"python {studio_bin} validate {project}/song.json --config {config}",
        "review": (
            f"python {studio_bin} review {project}/song.json "
            f"--output {project}/review_1 --config {config}"
        ),
        "round": (
            f"python {studio_bin} round {project}/song.json "
            f"--output {project}/r1 --config {config}"
        ),
        "render": (
            f"python {studio_bin} render {project}/song.json "
            f"--output {project}/final --config {config}"
        ),
        "analyze": f"python {studio_bin} analyze {project}/final",
        "export_midi": (
            f"python {studio_bin} export-midi {project}/song.json "
            f"--output {project}/song.mid"
        ),
    }


def build_brief_document(spec: Dict[str, Any], studio: Optional[Path]) -> Dict[str, Any]:
    sections = spec["sections"] or suggest_sections(spec["duration_s"], spec["bpm"])
    commands = music_skill_command_examples({**spec, "sections": sections}, studio)
    hit_points = [
        {
            "role": t["role"],
            "seconds": t["seconds"],
            "beat": t["beat"],
            "offset_ms": t["offset_ms"],
            "picture": t["picture"],
            "note": (
                "Hit point on the tempo grid (music-skill film-score.md). "
                "Catch meaning changes, not every cut."
            ),
        }
        for t in spec["sync_taps"]
    ]
    return {
        "reelsmith": {
            "lane": "procedural-music",
            "version": reelsmith_version(),
            "reference": "references/procedural-music.md",
            "music_skill": {
                "project": "https://github.com/owoevan-dev/music-skill",
                "license": "MIT",
                "entrypoint": "skills/music-production/scripts/studio.py",
                "real_commands": list(MUSIC_SKILL_COMMANDS),
            },
        },
        "brief": {
            "title": spec["title"],
            "duration_s": spec["duration_s"],
            "bpm": spec["bpm"],
            "meter": "4/4",
            "mood": spec["mood"],
            "style": spec["style"],
            "instrumental_only": True,
            "target_lufs": spec["target_lufs"],
            "true_peak_dbtp": spec["true_peak_dbtp"],
            "mix_note": (
                "Set music-skill mix.target_lufs to the Reelsmith social target "
                f"({spec['target_lufs']} LUFS); its schema default is often -16."
            ),
            "sections": sections,
            "hit_points": hit_points,
            "duck_windows": spec["duck_windows"],
            "ducking": {
                "strategy": "stem_or_reelsmith_handoff",
                "preferred": (
                    "Lower melody/lead stems inside duck_windows; keep pad/bass thin. "
                    "Or hand the mastered bed to sfx_cues.duck_for_dialogue / sizzle mix."
                ),
                "duck_db": DEFAULT_DUCK_DB,
                "pre_s": DEFAULT_DUCK_PRE_S,
                "post_s": DEFAULT_DUCK_POST_S,
                "do_not": "Do not double-duck (music-skill master + Reelsmith sidechain).",
            },
            "music_skill_commands": commands,
            "honesty": (
                "review/analyze locate problems; they are not listening. "
                "Label output preview pending listening until the user approves by ear."
            ),
            "extras": spec["extras"],
        },
    }


def brief_markdown(doc: Dict[str, Any]) -> str:
    b = doc["brief"]
    lines = [
        f"# {b['title']}",
        "",
        "Reelsmith procedural music-bed brief for [music-skill]"
        "(https://github.com/owoevan-dev/music-skill). "
        "Compose editable MIDI; do not call paid AI audio APIs.",
        "",
        "## Settled",
        "",
        f"- Duration: **{b['duration_s']} s**",
        f"- Tempo: **{b['bpm']} BPM**, meter {b['meter']}",
        f"- Mood: {b['mood']}",
        f"- Style hint: {b['style'] or '(open — choose on style maps in step 2)'}",
        f"- Delivery loudness: **{b['target_lufs']} LUFS**, true peak ≤ **{b['true_peak_dbtp']} dBTP**",
        f"- {b['mix_note']}",
        "",
        "## Sections (suggested for `studio.py start`)",
        "",
    ]
    for section in b["sections"]:
        lines.append(
            f"- `{section['id']}`: {section['bars']} bars — {section.get('function', '')}"
        )
    lines.extend(["", "## Hit points (sync taps)", ""])
    if not b["hit_points"]:
        lines.append("- (none — free bed; still end on a downbeat / fade ~1.5 s)")
    else:
        for hit in b["hit_points"]:
            beat = f" beat {hit['beat']}" if hit["beat"] is not None else ""
            pic = f" — {hit['picture']}" if hit["picture"] else ""
            lines.append(
                f"- **{hit['role']}** at {hit['seconds']:.3f}s "
                f"(offset_ms={hit['offset_ms']}{beat}){pic}"
            )
    lines.extend(["", "## Duck windows (VO / live hype)", ""])
    if not b["duck_windows"]:
        lines.append("- (none)")
    else:
        for win in b["duck_windows"]:
            lines.append(
                f"- {win['start']:.3f}–{win['end']:.3f}s ({win['reason']}) "
                f"— duck ≈ {b['ducking']['duck_db']} dB"
            )
    lines.extend(
        [
            "",
            f"Preferred: {b['ducking']['preferred']}",
            f"{b['ducking']['do_not']}",
            "",
            "## music-skill commands (real flags only)",
            "",
            "```text",
        ]
    )
    for key in (
        "doctor",
        "words",
        "start",
        "validate",
        "review",
        "round",
        "render",
        "analyze",
        "export_midi",
    ):
        lines.append(b["music_skill_commands"][key])
    lines.extend(
        [
            "```",
            "",
            "## Honesty",
            "",
            b["honesty"],
            "",
            f"Reelsmith {doc['reelsmith']['version']} · lane `{doc['reelsmith']['lane']}` · "
            f"see `{doc['reelsmith']['reference']}`",
            "",
        ]
    )
    return "\n".join(lines)


def build_duck_plan(
    windows: Sequence[Dict[str, Any]],
    *,
    duck_db: float = DEFAULT_DUCK_DB,
    pre_s: float = DEFAULT_DUCK_PRE_S,
    post_s: float = DEFAULT_DUCK_POST_S,
    stems_hint: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    speech_segments = [
        {
            "start": float(w["start"]),
            "end": float(w["end"]),
            "reason": w.get("reason", "speech"),
        }
        for w in windows
    ]
    return {
        "reelsmith": {
            "lane": "procedural-music",
            "version": reelsmith_version(),
            "handoff": "sfx_cues.duck_for_dialogue | sizzle_stitch / export loudnorm",
        },
        "mode": "stem_or_fullmix",
        "duck_db": duck_db,
        "pre_s": pre_s,
        "post_s": post_s,
        "speech_segments": speech_segments,
        "stem_strategy": {
            "prefer_lower": list(stems_hint or ["melody", "lead", "hooks"]),
            "keep_thin": ["pad", "bass", "atmosphere"],
            "note": (
                "If music-skill stems/ exist, attenuate prefer_lower inside windows, "
                "re-sum, then loudnorm. Otherwise pass master.wav through "
                "duck_for_dialogue(speech_segments)."
            ),
        },
        "dry_run_safe": True,
        "never": [
            "auto-install music-skill plugins",
            "double-duck music-skill master and Reelsmith sidechain",
        ],
    }


def expand_user(path: str) -> Path:
    return Path(path).expanduser().resolve()


def candidate_studio_paths(explicit: Optional[str] = None) -> List[Path]:
    found: List[Path] = []
    seen = set()

    def add(path: Optional[Path]) -> None:
        if path is None:
            return
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            return
        if resolved in seen:
            return
        seen.add(resolved)
        found.append(resolved)

    if explicit:
        p = expand_user(explicit)
        add(p)
        add(p / "studio.py")
        add(p / "scripts" / "studio.py")
        add(p / "skills" / "music-production" / "scripts" / "studio.py")

    home = os.environ.get("MUSIC_SKILL_HOME")
    if home:
        root = expand_user(home)
        add(root / "skills" / "music-production" / "scripts" / "studio.py")
        add(root / "scripts" / "studio.py")
        add(root / "studio.py")

    config = os.environ.get("MUSIC_SKILL_CONFIG")
    if config:
        # Config alone does not locate studio.py; still record for doctor messaging.
        pass

    # Common Agent Skills / plugin layouts (detection only — never create them).
    home_dir = Path.home()
    for rel in (
        Path(".agents") / "skills" / "music-production" / "scripts" / "studio.py",
        Path(".codex") / "skills" / "music-production" / "scripts" / "studio.py",
        Path(".claude") / "plugins" / "music-skill" / "skills" / "music-production" / "scripts" / "studio.py",
        Path("music-skill") / "skills" / "music-production" / "scripts" / "studio.py",
    ):
        add(home_dir / rel)

    which = shutil.which("studio.py")
    if which:
        add(Path(which))

    return found


def studio_help_looks_valid(text: str) -> bool:
    lowered = text.lower()
    if "start" not in lowered or "render" not in lowered:
        return False
    if "review" not in lowered or "analyze" not in lowered:
        return False
    # Avoid matching unrelated studio.py tools.
    markers = ("music production", "song.json", "fluidsynth", "music-skill", "score")
    return any(m in lowered for m in markers)


def probe_studio(studio: Path, *, timeout: float = 8.0) -> Tuple[bool, str]:
    if not studio.is_file():
        return False, f"not a file: {studio}"
    try:
        result = subprocess.run(
            [sys.executable, str(studio), "--help"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"could not run {studio}: {exc}"
    text = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode not in (0, 2) and not text.strip():
        return False, f"studio.py --help failed (exit {result.returncode})"
    if not studio_help_looks_valid(text):
        return False, f"{studio} --help did not look like music-skill studio.py"
    missing = [c for c in ("start", "review", "render", "analyze") if c not in text]
    if missing:
        return False, f"{studio} missing expected commands: {', '.join(missing)}"
    return True, "ok"


def detect_music_skill(explicit_studio: Optional[str] = None) -> Dict[str, Any]:
    candidates = candidate_studio_paths(explicit_studio)
    checked: List[Dict[str, str]] = []
    for path in candidates:
        ok, detail = probe_studio(path)
        checked.append({"path": str(path), "ok": str(ok), "detail": detail})
        if ok:
            skill_root = path.parent  # .../scripts
            # Prefer skills/music-production as skill root when layout matches.
            production = path.parent.parent if path.parent.name == "scripts" else path.parent
            return {
                "installed": True,
                "studio": str(path),
                "skill_root": str(production),
                "config_env": os.environ.get("MUSIC_SKILL_CONFIG") or "",
                "home_env": os.environ.get("MUSIC_SKILL_HOME") or "",
                "checked": checked,
            }
    return {
        "installed": False,
        "studio": "",
        "skill_root": "",
        "config_env": os.environ.get("MUSIC_SKILL_CONFIG") or "",
        "home_env": os.environ.get("MUSIC_SKILL_HOME") or "",
        "checked": checked,
        "install_hint": INSTALL_HINT,
    }


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cmd_check(args: argparse.Namespace) -> int:
    info = detect_music_skill(args.studio)
    if args.json:
        print(json.dumps(info, indent=2))
    elif info["installed"]:
        print(f"OK  music-skill studio.py: {info['studio']}")
        if info["config_env"]:
            print(f"    MUSIC_SKILL_CONFIG={info['config_env']}")
        else:
            print("    MUSIC_SKILL_CONFIG unset (music-skill defaults to ~/.music-skill/)")
        print("    Tip: run studio.py doctor --config <config> before composing.")
    else:
        print("MISSING  music-skill not detected.", file=sys.stderr)
        print(INSTALL_HINT, file=sys.stderr)
    return 0 if info["installed"] else 1


def cmd_brief(args: argparse.Namespace) -> int:
    detection = detect_music_skill(args.studio)
    studio = Path(detection["studio"]) if detection["installed"] else None
    spec = spec_from_cues_and_args(args)
    doc = build_brief_document(spec, studio)
    md = brief_markdown(doc)

    if args.dry_run and not args.out:
        if args.json:
            print(json.dumps(doc, indent=2))
        else:
            print(md)
        return 0

    out_dir = Path(args.out) if args.out else None
    if out_dir is None:
        # stdout only
        if args.json:
            print(json.dumps(doc, indent=2))
        else:
            print(md)
        return 0

    if args.dry_run:
        print(f"[dry-run] would write {out_dir / 'brief.json'}")
        print(f"[dry-run] would write {out_dir / 'brief.md'}")
        if args.json:
            print(json.dumps(doc, indent=2))
        else:
            print(md)
        return 0

    write_json(out_dir / "brief.json", doc)
    write_text(out_dir / "brief.md", md)
    duck = build_duck_plan(spec["duck_windows"])
    write_json(out_dir / "duck_plan.json", duck)
    print(f"Wrote {out_dir / 'brief.json'}")
    print(f"Wrote {out_dir / 'brief.md'}")
    print(f"Wrote {out_dir / 'duck_plan.json'}")
    if not detection["installed"]:
        print(
            "Note: music-skill not detected; brief still written. "
            "Run: python3 scripts/procedural_music.py check",
            file=sys.stderr,
        )
    return 0


def cmd_duck_plan(args: argparse.Namespace) -> int:
    windows: List[Dict[str, Any]] = []
    if args.cues:
        data = load_cues_file(Path(args.cues))
        windows.extend(data.get("duck_windows") or [])
    for token in args.duck or []:
        windows.append(parse_duck_token(token))
    if not windows:
        raise SystemExit("duck-plan needs --duck START-END[:reason] and/or --cues with duck_windows")

    stems = [s.strip() for s in (args.stems or "").split(",") if s.strip()] or None
    plan = build_duck_plan(
        windows,
        duck_db=args.duck_db,
        pre_s=args.pre,
        post_s=args.post,
        stems_hint=stems,
    )

    if args.dry_run and not args.out:
        print(json.dumps(plan, indent=2))
        return 0
    if args.out:
        out = Path(args.out)
        if args.dry_run:
            print(f"[dry-run] would write {out}")
            print(json.dumps(plan, indent=2))
            return 0
        write_json(out, plan)
        print(f"Wrote {out}")
        return 0
    print(json.dumps(plan, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--studio",
        help="Path to music-skill studio.py (or its parent skill/repo folder)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Detect local music-skill install (never installs)")
    check.add_argument("--json", action="store_true", help="Print detection JSON")
    check.set_defaults(func=cmd_check)

    brief = sub.add_parser(
        "brief",
        help="Convert Reelsmith timing / cue sheet into a music-skill composition brief",
    )
    brief.add_argument("--cues", help="JSON cue sheet / timing spec")
    brief.add_argument("--title", help="Piece title")
    brief.add_argument("--duration", type=float, help="Duration in seconds")
    brief.add_argument("--bpm", type=float, help="Tempo")
    brief.add_argument("--mood", help="Mood word (default bright)")
    brief.add_argument("--style", help="Style map hint, e.g. electronic/synthwave")
    brief.add_argument(
        "--tap",
        action="append",
        default=[],
        help="Sync tap ROLE@b(N)[:offset_ms] or ROLE@seconds[:offset_ms] (repeatable)",
    )
    brief.add_argument(
        "--duck",
        action="append",
        default=[],
        help="Duck window START-END[:reason] in seconds (repeatable)",
    )
    brief.add_argument("--out", help="Output directory for brief.json / brief.md / duck_plan.json")
    brief.add_argument(
        "--dry-run",
        action="store_true",
        help="Print brief without writing files (or show paths only when --out is set)",
    )
    brief.add_argument("--json", action="store_true", help="Prefer JSON on stdout")
    brief.set_defaults(func=cmd_brief)

    duck = sub.add_parser(
        "duck-plan",
        help="Emit stem-aware / Reelsmith-handoff ducking plan JSON",
    )
    duck.add_argument("--cues", help="JSON with duck_windows")
    duck.add_argument(
        "--duck",
        action="append",
        default=[],
        help="Duck window START-END[:reason] (repeatable)",
    )
    duck.add_argument("--duck-db", type=float, default=DEFAULT_DUCK_DB)
    duck.add_argument("--pre", type=float, default=DEFAULT_DUCK_PRE_S, help="Lead-in seconds")
    duck.add_argument("--post", type=float, default=DEFAULT_DUCK_POST_S, help="Tail seconds")
    duck.add_argument(
        "--stems",
        help="Comma-separated stem ids to prefer lowering (default melody,lead,hooks)",
    )
    duck.add_argument("--out", help="Write duck_plan.json here")
    duck.add_argument("--dry-run", action="store_true", help="Print plan; do not write")
    duck.set_defaults(func=cmd_duck_plan)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        sys.exit(0)
