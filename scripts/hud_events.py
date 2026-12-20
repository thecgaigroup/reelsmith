#!/usr/bin/env python3
"""Optional HUD / on-screen event detection for gaming VODs.

Uses per-game ROI templates plus optional Tesseract OCR (pytesseract or the
`tesseract` CLI). When OCR is unavailable the module is a graceful no-op and
returns an empty event list — never a hard failure.

  hud_events.py detect VIDEO --game gta --out hud_events.json [--sample-fps 1]

Emits structured events such as kill_feed, wasted, wanted_stars, mission_passed,
mission_failed, plus spoiler / cutscene flags for review (Rockstar-style policy:
flag cinematic spoilers rather than auto-publishing them).

ROI geometry is normalized 0-1 relative to frame size. Templates are approximate
layout hints — not ripped game assets.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Normalized ROIs: {x, y, w, h} in 0-1 of frame. Approximate; overridable.
GAME_ROI_TEMPLATES = {
    "gta": {
        "wanted": {"x": 0.78, "y": 0.02, "w": 0.20, "h": 0.10},
        "banner": {"x": 0.15, "y": 0.35, "w": 0.70, "h": 0.25},
        "kill_feed": {"x": 0.70, "y": 0.15, "w": 0.28, "h": 0.35},
        "mission": {"x": 0.20, "y": 0.40, "w": 0.60, "h": 0.20},
    },
    "fps": {
        "kill_feed": {"x": 0.70, "y": 0.05, "w": 0.28, "h": 0.40},
        "banner": {"x": 0.25, "y": 0.40, "w": 0.50, "h": 0.20},
        "score": {"x": 0.02, "y": 0.02, "w": 0.25, "h": 0.12},
    },
    "battle-royale": {
        "kill_feed": {"x": 0.72, "y": 0.08, "w": 0.26, "h": 0.40},
        "banner": {"x": 0.20, "y": 0.35, "w": 0.60, "h": 0.25},
        "zone": {"x": 0.80, "y": 0.75, "w": 0.18, "h": 0.20},
    },
    "sports": {
        "score": {"x": 0.30, "y": 0.02, "w": 0.40, "h": 0.12},
        "banner": {"x": 0.20, "y": 0.40, "w": 0.60, "h": 0.20},
    },
    "story": {
        "banner": {"x": 0.15, "y": 0.35, "w": 0.70, "h": 0.30},
        "subtitle": {"x": 0.15, "y": 0.78, "w": 0.70, "h": 0.15},
    },
    "any": {
        "banner": {"x": 0.15, "y": 0.35, "w": 0.70, "h": 0.25},
        "kill_feed": {"x": 0.70, "y": 0.10, "w": 0.28, "h": 0.40},
    },
}

# Text patterns → structured event types
EVENT_PATTERNS = [
    (re.compile(r"\bwasted\b", re.I), "wasted", {"spoiler": False, "weight": 1.0}),
    (re.compile(r"\bmission\s+passed\b", re.I), "mission_passed", {"spoiler": False, "weight": 0.9}),
    (re.compile(r"\bmission\s+failed\b", re.I), "mission_failed", {"spoiler": False, "weight": 0.8}),
    (re.compile(r"\blevel\s+up\b", re.I), "level_up", {"spoiler": False, "weight": 0.6}),
    (re.compile(r"\bvictory\b|\bwinner\b|\bvictory\s*royale\b", re.I), "victory",
     {"spoiler": False, "weight": 1.0}),
    (re.compile(r"\beliminated\b|\bkilled\s+by\b|\bdestroyed\b", re.I), "kill_feed",
     {"spoiler": False, "weight": 0.7}),
    # Story / cinematic spoilers — flag for human review, do not auto-boost
    (re.compile(r"\bcutscene\b|\bchapter\b|\bepilogue\b|\bend(?:ing)?\b", re.I),
     "story_banner", {"spoiler": True, "weight": 0.2}),
]

WANTED_STAR_RE = re.compile(r"(?:★|✩|☆|\*){1,5}|wanted\s*[x×]?\s*([1-5])", re.I)


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def tesseract_available() -> dict:
    """Return {'cli': bool, 'pytesseract': bool}."""
    cli = False
    try:
        r = _sh(["tesseract", "--version"], text=True)
        cli = r.returncode == 0
    except FileNotFoundError:
        cli = False
    try:
        import pytesseract  # noqa: F401
        py = True
    except ImportError:
        py = False
    return {"cli": cli, "pytesseract": py}


def resolve_rois(game: str, overrides: dict | None = None) -> dict:
    key = (game or "any").lower().replace("_", "-")
    if key in ("gta6", "gta-6", "gta_v", "gtav", "gta5"):
        key = "gta"
    base = dict(GAME_ROI_TEMPLATES.get(key) or GAME_ROI_TEMPLATES["any"])
    if overrides:
        base.update(overrides)
    return base


def parse_ocr_text_to_events(text: str, t: float, roi_name: str = "banner") -> list[dict]:
    """Map OCR text from one ROI into zero or more structured events (pure, testable)."""
    if not text or not str(text).strip():
        return []
    cleaned = " ".join(str(text).split())
    events = []
    for pattern, etype, meta in EVENT_PATTERNS:
        if pattern.search(cleaned):
            events.append({
                "t": round(float(t), 3),
                "type": etype,
                "text": cleaned[:200],
                "roi": roi_name,
                "spoiler": bool(meta.get("spoiler")),
                "weight": float(meta.get("weight", 0.5)),
                "cutscene": etype == "story_banner",
            })
    # Wanted stars (GTA)
    if roi_name in ("wanted", "banner", "score"):
        m = WANTED_STAR_RE.search(cleaned)
        if m:
            stars = None
            if m.lastindex and m.group(1):
                stars = int(m.group(1))
            else:
                stars = len(re.findall(r"[★✩☆\*]", cleaned))
            if stars and stars > 0:
                events.append({
                    "t": round(float(t), 3),
                    "type": "wanted_stars",
                    "text": cleaned[:200],
                    "roi": roi_name,
                    "stars": int(stars),
                    "spoiler": False,
                    "weight": min(1.0, 0.4 + 0.12 * int(stars)),
                    "cutscene": False,
                })
    return events


def _probe_size(video_path):
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json", str(video_path),
    ], text=True)
    data = json.loads(r.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        return 1920, 1080
    return int(streams[0]["width"]), int(streams[0]["height"])


def _probe_duration(video_path) -> float:
    r = _sh([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ], text=True)
    return float((r.stdout or "0").strip() or 0)


def _crop_frame_png(video_path, t: float, roi: dict, frame_w: int, frame_h: int, out_png: Path) -> bool:
    x = int(float(roi["x"]) * frame_w)
    y = int(float(roi["y"]) * frame_h)
    w = max(2, int(float(roi["w"]) * frame_w))
    h = max(2, int(float(roi["h"]) * frame_h))
    # Clamp
    x = max(0, min(frame_w - 2, x))
    y = max(0, min(frame_h - 2, y))
    w = min(w, frame_w - x)
    h = min(h, frame_h - y)
    r = _sh([
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-ss", f"{t:.3f}", "-i", str(video_path),
        "-frames:v", "1",
        "-vf", f"crop={w}:{h}:{x}:{y},format=gray,eq=contrast=1.4",
        "-y", str(out_png),
    ])
    return r.returncode == 0 and out_png.exists()


def ocr_image(path: Path) -> str:
    """OCR a PNG; empty string when Tesseract is unavailable."""
    avail = tesseract_available()
    if avail["pytesseract"]:
        try:
            import pytesseract
            from PIL import Image
            return pytesseract.image_to_string(Image.open(path)) or ""
        except Exception:
            pass
    if avail["cli"]:
        r = _sh(["tesseract", str(path), "stdout"], text=True)
        if r.returncode == 0:
            return r.stdout or ""
    return ""


def detect_hud_events(video_path, game: str = "any", sample_fps: float = 1.0,
                      rois: dict | None = None) -> dict:
    """Run optional OCR over ROI templates. No-op when Tesseract is missing."""
    avail = tesseract_available()
    if not avail["cli"] and not avail["pytesseract"]:
        return {
            "game": game,
            "ocr_available": False,
            "events": [],
            "note": "Tesseract / pytesseract not installed; HUD detection skipped",
        }

    duration = _probe_duration(video_path)
    fw, fh = _probe_size(video_path)
    template = resolve_rois(game, rois)
    events = []
    step = 1.0 / max(0.25, sample_fps)

    with tempfile.TemporaryDirectory(prefix="reelsmith-hud-") as td:
        td_path = Path(td)
        t = 0.0
        while t < duration:
            for roi_name, roi in template.items():
                png = td_path / f"{int(t * 1000)}_{roi_name}.png"
                if not _crop_frame_png(video_path, t, roi, fw, fh, png):
                    continue
                text = ocr_image(png)
                events.extend(parse_ocr_text_to_events(text, t, roi_name))
            t += step

    # Deduplicate near-identical events
    events.sort(key=lambda e: (e["t"], e["type"]))
    deduped = []
    for ev in events:
        if deduped and deduped[-1]["type"] == ev["type"] and abs(deduped[-1]["t"] - ev["t"]) < 1.5:
            continue
        deduped.append(ev)

    return {
        "game": game,
        "ocr_available": True,
        "rois": template,
        "events": deduped,
        "spoiler_count": sum(1 for e in deduped if e.get("spoiler")),
        "cutscene_flags": [e for e in deduped if e.get("cutscene")],
    }


def hud_boost_for_peak(peak_time: float, events: list[dict], window: float = 6.0) -> tuple[float, bool, list]:
    """Score boost and spoiler flag near a peak from HUD events."""
    nearby = [e for e in events if abs(float(e["t"]) - float(peak_time)) <= window]
    if not nearby:
        return 0.0, False, []
    spoiler = any(e.get("spoiler") or e.get("cutscene") for e in nearby)
    boost = 0.0
    for e in nearby:
        if e.get("spoiler") or e.get("cutscene"):
            continue
        boost = max(boost, float(e.get("weight", 0.5)) * 0.3)
    if spoiler:
        boost *= 0.15  # heavily down-rank spoilers / cutscenes
    return round(boost, 4), spoiler, nearby


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["detect"], help="Action")
    parser.add_argument("video", help="Input video")
    parser.add_argument("--game", default="any",
                       choices=["gta", "fps", "battle-royale", "sports", "story", "any"],
                       help="Game ROI template")
    parser.add_argument("--out", required=True, help="Output hud_events.json")
    parser.add_argument("--sample-fps", type=float, default=1.0)
    args = parser.parse_args()
    doc = detect_hud_events(args.video, game=args.game, sample_fps=args.sample_fps)
    Path(args.out).write_text(json.dumps(doc, indent=2))
    print(
        f"HUD events: {len(doc.get('events', []))} "
        f"(ocr_available={doc.get('ocr_available')})",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
