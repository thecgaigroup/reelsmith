#!/usr/bin/env python3
"""Anti-repetition rotation log and Creative Palette Surfacer for Reelsmith.

Keeps music styles, tracks, transition families, effect kits, layout archetypes,
SFX layers and color palettes rotating across videos, and surfaces the full
built-in toolbox before every storyboard so hidden capabilities get used.

Zero dependencies (Python 3.10+ standard library). Offline. No network.

Usage:
  python3 rotation_log.py suggest [--series S] [--top N] [--full] [--json] [--log PATH]
  python3 rotation_log.py check --music STYLE [--track NAME] --transition FAMILY --effect KIT
                                [--layout L] [--sfx X] [--palette P] [--series S] [--log PATH]
  python3 rotation_log.py record --video SLUG [--series S] --music STYLE [--track NAME]
                                 --transition FAMILY --effect KIT [--layout L] [--sfx X]
                                 [--palette P] [--date YYYY-MM-DD] [--force] [--dry-run] [--log PATH]
  python3 rotation_log.py catalog [--json]
  python3 rotation_log.py history [--series S] [--limit N] [--log PATH]
  python3 rotation_log.py init [--log PATH]

Log: --log PATH, else $REELSMITH_ROTATION_LOG, else /workspace/reelsmith-rotation-log.json
(falls back to ~/.reelsmith/rotation-log.json when /workspace does not exist).

Rules enforced by `check` (exit 1 on FAIL):
  * music style, track, primary transition family and effect kit: never the same as the
    previous video, and never used in the last 3 videos of the same series.
  * layout archetype, SFX layer and color palette: warn when repeated back-to-back or
    within the last 3 videos of the same series.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

SCHEMA = "reelsmith-rotation-log/1"
SERIES_WINDOW = 3

# ---------------------------------------------------------------- catalogs
# Ids match the reference docs named in "ref". Keep them in sync when a catalog grows.
CATALOG: dict[str, dict] = {
    "music_style": {
        "label": "Music styles",
        "ref": "references/music.md (Modern music style palette)",
        "hard": True,
        "items": {
            "warm-analog-synth-pulse": "100-118 BPM, rounded analog bass pulse, warm pads",
            "uk-garage-2step": "128-136 BPM, swung shuffled hats, skippy 2-step groove",
            "minimal-braun-electro-acoustic": "84-104 BPM, dry clicks, mallets, felt piano",
            "crisp-lofi-house": "118-124 BPM, dusty swung drums, filtered chords",
            "modern-breakbeat": "125-140 BPM, chopped breaks, punchy transients",
            "tactile-ambient-tech": "70-95 BPM or beatless, soft pulses, airy pads",
            "orchestral-hybrid-tension": "80-110 BPM, low strings, taiko, brass swells",
            "modern-indie-electronic": "108-124 BPM, bright plucks, live-feeling drums",
            "punchy-sub-bass-minimal": "120-130 BPM, sparse drums, deep sub, space for hits",
            "percussive-editorial-jazz-hop": "82-96 BPM, brushed swing, jazz keys",
            "afro-house-groove": "118-124 BPM, layered hand percussion, warm bass",
            "drum-and-bass-liquid": "170-176 BPM, fast breaks, smooth sub",
            "neo-soul-keys": "70-90 BPM, warm Rhodes, laid-back pocket",
        },
    },
    "transition_family": {
        "label": "Transition families",
        "ref": "references/transitions.md (Modern transition catalog)",
        "hard": True,
        "items": {
            "hard-cut-beat": "beat-locked hard cuts, velocity-ramped match cuts",
            "whip-pan": "directional whip-pan / motion-blur bridge",
            "mask-wipe": "diagonal, iris, shutter, split-frame mask wipes",
            "type-mask-reveal": "typography-masked reveal",
            "z-depth-punch": "scale punch, camera push-through, fly-through",
            "optical-bridge": "film-burn, halation bloom, shutter flash, glass refraction",
            "kinetic-type-handoff": "word-lock, letter-zoom, underline-sweep",
            "morph-becomes": "one-shape morph (launch accent)",
            "light-seam": "flash-through-white, light-leak, beat-freeze-cut",
        },
    },
    "effect_kit": {
        "label": "Visual effect kits",
        "ref": "references/motion-design.md (Modern Effects Library)",
        "hard": True,
        "items": {
            "film-tactile": "35 mm grain, highlight halation, gate weave",
            "transient-rgb": "micro chromatic aberration on transients only",
            "glass-light": "frosted glass plates, directional light sweeps",
            "depth-focus": "depth-of-field, rack focus, shadow-lift layers",
            "print-editorial": "halftone, kinetic grid-warp, print texture",
            "analog-meters": "oscilloscope, VU / peak-hold, spectrum accents",
            "clean-kinetic": "no finish layer; pure kinetic type and beat-locked motion",
        },
    },
    "layout_archetype": {
        "label": "Layout / motion archetypes",
        "ref": "references/motion-design.md (Mechanism catalog), kinetic-type.md, templates.md",
        "hard": False,
        "items": {
            "full-bleed-hero": "one hero image or clip fills the frame, bold type over it",
            "split-editorial": "two-column editorial split, type one side, image the other",
            "kinetic-type-center": "centered kinetic headline as the whole beat",
            "studio-deck": "Braun-inspired turntable deck (studio-deck-and-wrapped.md)",
            "card-stack-fan": "screens arrive and occlude, or a fan resolves to one",
            "continuous-canvas": "camera travels one layout, selected item stays sharp",
            "foreground-fly-through": "claim or logo scales past camera to reveal the next scene",
            "logo-as-portal": "brand shape grows until its opening is the next frame",
            "selection-expansion": "a selected frame expands into the next beat",
            "carousel-emphasis": "one bright active item, neighbours recede",
            "wall-to-one-actor": "a field of items collapses to one subject",
            "perspective-fold": "a panel folds to a strip, the next rises out of it",
            "artifact-ring": "small artifacts orbit one stable sentence",
            "ui-close-up-macro": "physical or UI macro detail fills the frame",
            "stat-hero-number": "one oversized number with a short label",
            "poster-grid-optional": "poster grid, only when the storyboard names it (never the default)",
        },
    },
    "sfx_layer": {
        "label": "Audio / SFX layers",
        "ref": "references/music.md (SFX and micro-foley palette)",
        "hard": False,
        "items": {
            "sub-drop-bass-hit": "sub-drops and bass hits on section cuts and arrivals",
            "airy-riser-whoosh": "risers and whooshes into seams and reveals",
            "mechanical-click-detent": "dry clicks and dial detents on UI and word-locks",
            "shutter-paper-foley": "shutter snaps and paper / card slides",
            "tape-stop-glass-tick": "tape-stop bends and light glass ticks",
            "reverse-swell-impact": "reverse swell into one impact on the spectacle",
            "music-only": "no added SFX; the bed carries every seam",
        },
    },
    "palette": {
        "label": "Color palettes / looks",
        "ref": "brand/brand.json wins when a brand is set",
        "hard": False,
        "items": {
            "brand-default": "the brand kit palette",
            "braun-warm-aluminum": "brushed aluminum, warm grey, small accent",
            "signal-cyan-purple": "dark ground, cyan / purple keywords",
            "editorial-mono": "black, white and one accent",
            "film-warm": "warm film tones, soft contrast",
            "night-tech": "deep navy / black, cool highlights",
            "paper-cream": "cream paper, ink black, editorial accent",
            "high-sat-pop": "bold saturated color fields",
        },
    },
}

HARD_FIELDS = ["music_style", "transition_family", "effect_kit"]
SOFT_FIELDS = ["layout_archetype", "sfx_layer", "palette"]
FIELDS = HARD_FIELDS + SOFT_FIELDS
ARG_FOR = {
    "music_style": "music",
    "transition_family": "transition",
    "effect_kit": "effect",
    "layout_archetype": "layout",
    "sfx_layer": "sfx",
    "palette": "palette",
}


# ---------------------------------------------------------------- log io
def default_log_path() -> Path:
    env = os.environ.get("REELSMITH_ROTATION_LOG")
    if env:
        return Path(env)
    if Path("/workspace").is_dir():
        return Path("/workspace/reelsmith-rotation-log.json")
    return Path.home() / ".reelsmith" / "rotation-log.json"


def empty_log() -> dict:
    return {
        "schema": SCHEMA,
        "description": (
            "Reelsmith anti-repetition rotation log. One entry per finished render, oldest first. "
            "Written by scripts/rotation_log.py record."
        ),
        "entries": [],
    }


def load_log(path: Path) -> dict:
    if not path.exists():
        return empty_log()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"ERROR: {path} is not valid JSON ({exc}). Fix or move it before continuing.")
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        sys.exit(f"ERROR: {path} does not look like a rotation log (missing 'entries' list).")
    return data


def save_log(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".rotation-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def norm(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip().lower().replace("_", "-").replace(" ", "-")
    return v or None


# Equivalent labels seen in hand-written logs. Only unambiguous synonyms are mapped.
ALIASES = {
    "transition_family": {
        "directional-whip": "whip-pan",
        "whip": "whip-pan",
        "hard-cut": "hard-cut-beat",
        "hard-cuts": "hard-cut-beat",
        "beat-cut": "hard-cut-beat",
        "beat-cuts": "hard-cut-beat",
    },
    "music_style": {
        "big-beat-breakbeat": "modern-breakbeat",
    },
}


def canonical(field: str, value) -> str | None:
    if value is None:
        return None
    v = norm(str(value))
    return ALIASES.get(field, {}).get(v, v) if v else None


def track_ids(value) -> set[str]:
    """Suno-style ids: 8 hex characters containing both a digit and a letter, or a full UUID."""
    if not value:
        return set()
    text = str(value).lower()
    ids = set()
    for m in re.finditer(r"(?<![a-z0-9])([0-9a-f]{8})(?:-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?(?![a-z0-9])", text):
        token = m.group(1)
        if any(c.isdigit() for c in token) and any(c.isalpha() for c in token):
            ids.add(token)
    return ids


def track_title(value) -> str | None:
    if not value:
        return None
    text = str(value).strip().lower()
    text = re.sub(r"\.(wav|mp3|m4a|aac|flac|ogg)$", "", text)
    text = re.sub(r"^suno(?:\s+v\d+(?:\.\d+)*)?\s*[:\-]?\s+", "", text)
    for token in track_ids(text):
        text = re.sub(r"(?<![a-z0-9])" + re.escape(token) + r"(?:-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?(?![a-z0-9])", " ", text)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or None


def same_track(a, b) -> bool:
    if not a or not b:
        return False
    if norm(str(a)) == norm(str(b)):
        return True
    ia, ib = track_ids(a), track_ids(b)
    if ia and ib:
        return bool(ia & ib)
    ta, tb = track_title(a), track_title(b)
    # Without ids on both sides, only compare titles when at least one label names Suno.
    suno = any(re.match(r"^\s*suno[\s_\-:]", str(x), re.I) for x in (a, b))
    return bool(suno and ta and tb and ta == tb)


def legacy_transition(text: str) -> str:
    """Read the primary (first) transition from a hand-written description."""
    first = re.split(r"[;|]", text, maxsplit=1)[0].strip()
    direct = canonical("transition_family", first)
    if direct in CATALOG["transition_family"]["items"]:
        return direct
    low = first.lower()
    patterns = [
        ("whip-pan", r"\bwhip"),
        ("hard-cut-beat", r"\bhard\b.*\bcuts?\b|\bbeat[- ]cuts?\b|\bcuts? on (?:the )?beat"),
        ("type-mask-reveal", r"\btyp(?:e|ography)[- ]mask"),
        ("mask-wipe", r"\bmask(?:ed)?[- ]wipes?\b|\biris\b"),
        ("z-depth-punch", r"\bpush[- ]through\b|\bscale[- ]punch"),
        ("morph-becomes", r"\bmorph"),
    ]
    for family, pattern in patterns:
        if re.search(pattern, low):
            return family
    return direct or text


def analysis_entries(entries: list[dict]) -> list[dict]:
    """Return a normalized read-only view; never rewrite stored entries."""
    out: list[dict] = []
    for i, raw in enumerate(entries):
        if not isinstance(raw, dict):
            sys.exit(f"ERROR: rotation log entry {i + 1} is not a JSON object. Fix it before continuing.")
        e = dict(raw)
        if not e.get("video") and e.get("project"):
            e["video"] = e["project"]
        if not e.get("layout_archetype") and e.get("layout"):
            e["layout_archetype"] = e["layout"]
        if not e.get("transition_family") and e.get("transitions"):
            e["transition_family"] = legacy_transition(str(e["transitions"]))
        if not e.get("music_style") and e.get("music"):
            music = str(e["music"])
            style = canonical("music_style", music)
            if style in CATALOG["music_style"]["items"]:
                e["music_style"] = style
            elif not e.get("track"):
                # Hand-written entries often put the track name in "music".
                e["track"] = music
                for earlier in reversed(out):
                    if earlier.get("music_style") and same_track(earlier.get("track"), music):
                        e["music_style"] = earlier["music_style"]
                        break
        for f in FIELDS:
            if e.get(f) is not None:
                # Keep hand-written descriptive layouts readable; they are advisory only.
                if f == "layout_archetype" and not raw.get("layout_archetype") and raw.get("layout"):
                    continue
                e[f] = canonical(f, e[f])
        out.append(e)
    return out


# ---------------------------------------------------------------- analysis
def previous_for(entries: list[dict], field: str) -> int | None:
    """Latest entry, skipping newer incomplete entries that do not record this field."""
    for i in range(len(entries) - 1, -1, -1):
        if entries[i].get(field):
            return i
    return None


def last_used_index(entries: list[dict], field: str, value: str) -> int | None:
    for i in range(len(entries) - 1, -1, -1):
        if canonical(field, entries[i].get(field)) == value:
            return i
    return None


def rank_items(entries: list[dict], field: str, series: str | None) -> list[dict]:
    """Never-used first, then least recently used. Items blocked by the rules are marked."""
    entries = analysis_entries(entries)
    items = CATALOG[field]["items"]
    n = len(entries)
    series_recent: set[str] = set()
    if series:
        same = [e for e in entries if (e.get("series") or "") == series]
        series_recent = {norm(e.get(field)) for e in same[-SERIES_WINDOW:]} - {None}
    pi = previous_for(entries, field)
    prev = entries[pi].get(field) if pi is not None else None
    rows = []
    for idx, (item, desc) in enumerate(items.items()):
        lu = last_used_index(entries, field, item)
        blocked = []
        if lu is not None and lu == pi:
            blocked.append("previous video" if pi == n - 1 else "last recorded value (newer entry incomplete)")
        if item in series_recent:
            blocked.append(f"last {SERIES_WINDOW} in series '{series}'")
        rows.append({
            "id": item,
            "desc": desc,
            "never_used": lu is None,
            "last_used_videos_ago": None if lu is None else n - lu,
            "blocked": blocked,
            "_order": idx,
        })
    # never used first (catalog order), then oldest last-use first
    rows.sort(key=lambda r: (0 if r["never_used"] else 1,
                             0 if r["never_used"] else -r["last_used_videos_ago"],
                             r["_order"]))
    for r in rows:
        r.pop("_order")
    return rows


def check_choice(entries: list[dict], choice: dict, track: str | None, series: str | None) -> dict:
    entries = analysis_entries(entries)
    fails, warns, notes = [], [], []
    same_series = [e for e in entries if series and (e.get("series") or "") == series]
    recent_series = same_series[-SERIES_WINDOW:]

    if entries:
        last = entries[-1]
        missing = [f for f in HARD_FIELDS if not last.get(f)]
        if missing:
            warns.append(
                f"previous video '{last.get('video') or '?'}' has no recorded {', '.join(missing)}; "
                "checking the last recorded value of each missing field. Review that render manually."
            )

    def judge(field: str, value: str | None, hard: bool, label: str | None = None):
        if not value:
            return
        label = label or field
        if field != "track":
            value = canonical(field, value)
        if field in CATALOG and value not in CATALOG[field]["items"]:
            notes.append(f"{label} '{value}' is not in the catalog (custom value; still checked for repeats)")

        def matches(e):
            if field == "track":
                return same_track(e.get("track"), value)
            return canonical(field, e.get(field)) == value

        # Tracks keep the documented back-to-back window; older reuse is a warning below.
        pi = (len(entries) - 1 if entries else None) if field == "track" else previous_for(entries, field)
        prev = entries[pi] if pi is not None else None
        hit_prev = prev is not None and matches(prev)
        hit_series = [e for e in recent_series if matches(e)]
        if hit_prev or hit_series:
            where = []
            if hit_prev:
                prefix = "previous video" if pi == len(entries) - 1 else "last recorded value in video"
                where.append(f"{prefix} '{prev.get('video')}'")
            if hit_series:
                where.append("series recent: " + ", ".join(f"'{e.get('video')}'" for e in hit_series))
            msg = f"{label} '{value}' repeats ({'; '.join(where)})"
            (fails if hard else warns).append(msg)
        elif field == "track":
            older = [e for e in entries if matches(e)]
            if older:
                warns.append(
                    f"track '{value}' was used earlier in "
                    + ", ".join(f"'{e.get('video')}'" for e in older)
                    + "; pick a different track unless the brief locks this one"
                )

    for f in HARD_FIELDS:
        judge(f, choice.get(f), True)
    judge("track", track, True, "track")
    for f in SOFT_FIELDS:
        judge(f, choice.get(f), False)
    return {"fails": fails, "warns": warns, "notes": notes}


# ---------------------------------------------------------------- commands
def cmd_init(args) -> int:
    path = Path(args.log)
    if path.exists():
        print(f"exists: {path}")
        return 0
    save_log(path, empty_log())
    print(f"created: {path}")
    return 0


def cmd_catalog(args) -> int:
    if args.json:
        print(json.dumps({k: v["items"] for k, v in CATALOG.items()}, indent=2))
        return 0
    for field, spec in CATALOG.items():
        print(f"{spec['label']} ({field}) - {spec['ref']}")
        for item, desc in spec["items"].items():
            print(f"  - {item}: {desc}")
        print()
    return 0


def cmd_history(args) -> int:
    entries = analysis_entries(load_log(Path(args.log))["entries"])
    if args.series:
        entries = [e for e in entries if (e.get("series") or "") == args.series]
    for e in entries[-args.limit:]:
        cols = [e.get("date", ""), e.get("video", ""), e.get("series") or "-"]
        cols += [str(e.get(f) or "-") for f in FIELDS]
        cols.append(str(e.get("track") or "-"))
        print(" | ".join(cols))
    if not entries:
        print("(no entries)")
    return 0


def cmd_suggest(args) -> int:
    path = Path(args.log)
    entries = analysis_entries(load_log(path)["entries"])
    series = args.series
    result = {f: rank_items(entries, f, series) for f in CATALOG}
    tracks = sorted({e.get("track") for e in entries if e.get("track")})

    if args.json:
        print(json.dumps({
            "log": str(path),
            "entries": len(entries),
            "series": series,
            "ranked": result,
            "tracks_used": tracks,
            "recipe": {f: next((r["id"] for r in rows if not r["blocked"]), None) for f, rows in result.items()},
        }, indent=2))
        return 0

    print("Reelsmith Creative Palette Surfacer")
    print(f"log: {path} ({len(entries)} recorded video{'s' if len(entries) != 1 else ''})"
          + (f" | series: {series}" if series else ""))
    if entries:
        last = entries[-1]
        print("previous video: " + str(last.get("video")) + " -> " + ", ".join(
            f"{ARG_FOR[f]}={last.get(f) or '-'}" for f in FIELDS))
    print("Order: never used first, then least recently used. [blocked] = breaks the anti-repetition rule.\n")

    recipe = {}
    for field, rows in result.items():
        spec = CATALOG[field]
        free = [r for r in rows if not r["blocked"]]
        recipe[field] = free[0]["id"] if free else None
        shown = rows if args.full else rows[: args.top]
        used = sum(1 for r in rows if not r["never_used"])
        print(f"{spec['label']} - {used}/{len(rows)} used so far - {spec['ref']}")
        for r in shown:
            age = "never used" if r["never_used"] else f"used {r['last_used_videos_ago']} video(s) ago"
            flag = f"  [blocked: {', '.join(r['blocked'])}]" if r["blocked"] else ""
            star = "*" if r["id"] == recipe[field] else " "
            print(f" {star} {r['id']}: {r['desc']} ({age}){flag}")
        if not args.full and len(rows) > len(shown):
            hidden_unused = sum(1 for r in rows[len(shown):] if r["never_used"])
            print(f"   ... {len(rows) - len(shown)} more (--full to list all"
                  + (f"; {hidden_unused} never used" if hidden_unused else "") + ")")
        print()

    print("Fresh recipe to start from (swap any part to fit the story; the brief always wins):")
    for f in FIELDS:
        print(f"  {ARG_FOR[f]:<10} {recipe[f]}")
    if tracks:
        print("Tracks already used (pick a different track): " + ", ".join(tracks))
    print("\nAfter the render: python3 scripts/rotation_log.py record --video <slug> --music <style> "
          "--transition <family> --effect <kit> [--layout L] [--sfx X] [--palette P] [--series S]")
    return 0


def _choice_from_args(args) -> tuple[dict, str | None]:
    choice = {f: canonical(f, getattr(args, ARG_FOR[f], None)) for f in FIELDS}
    return choice, (args.track.strip() if getattr(args, "track", None) else None)


def cmd_check(args) -> int:
    entries = load_log(Path(args.log))["entries"]
    choice, track = _choice_from_args(args)
    if not any(choice.values()) and not track:
        sys.exit("ERROR: give at least one of --music, --track, --transition, --effect, --layout, --sfx, --palette")
    res = check_choice(entries, choice, norm(track) if track else None, args.series)
    for n in res["notes"]:
        print("NOTE:", n)
    for w in res["warns"]:
        print("WARN:", w)
    for f in res["fails"]:
        print("FAIL:", f)
    if res["fails"]:
        print("RESULT: FAIL - pick a fresh option (python3 scripts/rotation_log.py suggest)")
        return 1
    print("RESULT: PASS" + (" (with warnings)" if res["warns"] else ""))
    return 0


def cmd_record(args) -> int:
    path = Path(args.log)
    data = load_log(path)
    entries = data["entries"]
    choice, track = _choice_from_args(args)
    missing = [ARG_FOR[f] for f in HARD_FIELDS if not choice.get(f)]
    if missing:
        sys.exit("ERROR: record needs --" + ", --".join(missing))
    res = check_choice(entries, choice, norm(track) if track else None, args.series)
    for n in res["notes"]:
        print("NOTE:", n)
    for w in res["warns"]:
        print("WARN:", w)
    for f in res["fails"]:
        print("FAIL:", f)
    if res["fails"] and not args.force:
        print("NOT RECORDED: repetition found. Change the choice, or pass --force if the brief requires the repeat.")
        return 1
    entry = {
        "date": args.date or _dt.date.today().isoformat(),
        "video": args.video,
        "series": args.series or None,
        **{f: choice.get(f) for f in FIELDS},
        "track": track,
    }
    if res["fails"] and args.force:
        entry["forced_repeat"] = True
    entries.append(entry)
    if args.dry_run:
        print("DRY RUN: would append to", path)
        print(json.dumps(entry, indent=2))
        return 0
    save_log(path, data)
    print(f"recorded: {args.video} -> {path} ({len(entries)} entries)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rotation_log.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log", default=argparse.SUPPRESS, help="rotation log path")
    p.add_argument("--log", default=argparse.SUPPRESS, help="rotation log path (may also go after the subcommand)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_choice_flags(sp, record=False):
        sp.add_argument("--music", help="music style id")
        sp.add_argument("--track", help="track name or file (checked for repeats)")
        sp.add_argument("--transition", help="primary transition family id")
        sp.add_argument("--effect", help="effect kit id")
        sp.add_argument("--layout", help="layout / motion archetype id")
        sp.add_argument("--sfx", help="SFX layer id")
        sp.add_argument("--palette", help="color palette / look id")
        sp.add_argument("--series", help="series name (checks the last 3 videos in that series)")

    s = sub.add_parser("suggest", parents=[common], help="Creative Palette Surfacer: show the full toolbox, never-used and least-recently-used first")
    s.add_argument("--series", help="series name")
    s.add_argument("--top", type=int, default=5, help="items to show per category (default 5)")
    s.add_argument("--full", action="store_true", help="list every item in every category")
    s.add_argument("--json", action="store_true", help="machine-readable output")
    s.set_defaults(func=cmd_suggest)

    c = sub.add_parser("check", parents=[common], help="check a planned combination against the anti-repetition rules")
    add_choice_flags(c)
    c.set_defaults(func=cmd_check)

    r = sub.add_parser("record", parents=[common], help="record a finished render's choices")
    r.add_argument("--video", required=True, help="video slug")
    add_choice_flags(r, record=True)
    r.add_argument("--date", help="YYYY-MM-DD (default today)")
    r.add_argument("--force", action="store_true", help="record even if the repetition check fails (brief requires it)")
    r.add_argument("--dry-run", action="store_true", help="show the entry without writing the log")
    r.set_defaults(func=cmd_record)

    k = sub.add_parser("catalog", parents=[common], help="print the full built-in palette catalog")
    k.add_argument("--json", action="store_true")
    k.set_defaults(func=cmd_catalog)

    h = sub.add_parser("history", parents=[common], help="list recorded videos")
    h.add_argument("--series")
    h.add_argument("--limit", type=int, default=20)
    h.set_defaults(func=cmd_history)

    i = sub.add_parser("init", parents=[common], help="create an empty log if none exists")
    i.set_defaults(func=cmd_init)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not hasattr(args, "log"):
        args.log = str(default_log_path())
    if getattr(args, "top", 1) is not None and getattr(args, "top", 1) < 1:
        sys.exit("ERROR: --top must be at least 1")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
