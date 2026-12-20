#!/usr/bin/env python3
"""Card-show visual upgrades: close-up detection, grade/price callouts, negotiation arcs.

Used by ``--mode card-show``. Pure helpers are offline-testable with synthetic frames /
lexicon fixtures. Optional OCR (Tesseract) follows the same graceful no-op pattern as
``hud_events.py``. Paid voice isolators stay opt-in; default noisy-floor cleanup is
local FFmpeg RNNoise / ``afftdn`` ($0).

  card_visuals.py analyze VIDEO [--out card_visuals.json]
      [--metadata grades.json] [--words words.json] [--voice-isolator]

Techniques only (MIT/Apache/BSD). No AGPL or noncommercial code copied.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

SCHEMA = "reelsmith.card_visuals.v1"

# Overlay callout placements inside typical 9:16 platform safe zones (normalized).
CALLOUT_SAFE_ZONE = {"top": 0.12, "bottom": 0.32, "left": 0.08, "right": 0.08}
CALLOUT_SLOTS = {
    "grade": {"x": 0.10, "y": 0.14, "w": 0.40, "h": 0.08},
    "comp_price": {"x": 0.52, "y": 0.14, "w": 0.38, "h": 0.08},
    "ask_price": {"x": 0.10, "y": 0.24, "w": 0.40, "h": 0.08},
    "deal_price": {"x": 0.52, "y": 0.24, "w": 0.38, "h": 0.08},
}

# Centered rectangular card/slab geometry heuristics (normalized frame coords).
CARD_ASPECT_MIN = 0.55   # height/width lower bound (portrait-ish slab)
CARD_ASPECT_MAX = 1.85
CARD_AREA_MIN = 0.12     # fraction of frame
CARD_AREA_MAX = 0.72
CARD_CENTER_MAX_DIST = 0.22  # max distance of rect center from frame center
EDGE_DENSITY_CLOSEUP = 0.085

GRADE_RE = re.compile(
    r"\b(?P<company>PSA|BGS|SGC|CGC)\s*(?:grade\s*)?(?P<grade>\d{1,2}(?:\.\d)?)\b",
    re.I,
)
PRICE_RE = re.compile(
    r"(?:(?P<label>ask|asking|offer|sold|deal|comp|comps|for)\s*[:=]?\s*)?"
    r"\$\s*(?P<amount>\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)",
    re.I,
)

ASK_CUES = frozenset({
    "asking", "ask", "start at", "opening", "who wants", "starting", "bid",
})
COUNTER_CUES = frozenset({
    "counter", "counteroffer", "how about", "can you do", "best offer",
    "come down", "meet me",
})
TENSION_CUES = frozenset({
    "comp", "comps", "market", "recent sale", "last sold", "check the",
    "hold on", "wait", "thinking",
})
DEAL_CUES = frozenset({
    "sold", "it's yours", "you got it", "deal", "ship it", "congratulations",
    "congrats", "payment",
})
PASS_CUES = frozenset({
    "pass", "no sale", "not selling", "keeping", "next", "walk away",
})


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def tesseract_available() -> dict:
    """Return {'cli': bool, 'pytesseract': bool} — same contract as hud_events."""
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


def _probe_duration(video_path) -> float:
    r = _sh([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ], text=True)
    return float((r.stdout or "0").strip() or 0)


def _probe_size(video_path):
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json", str(video_path),
    ], text=True)
    data = json.loads(r.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        return 1080, 1920
    return int(streams[0]["width"]), int(streams[0]["height"])


# ---------------------------------------------------------------------------
# Close-up / slab geometry (pure)
# ---------------------------------------------------------------------------

def rect_metrics(bbox_norm):
    """Return area, aspect (h/w), center distance from frame center for a norm rect."""
    x, y, w, h = [float(v) for v in bbox_norm]
    area = max(0.0, w) * max(0.0, h)
    aspect = (h / w) if w > 1e-6 else 999.0
    cx, cy = x + w / 2.0, y + h / 2.0
    dist = math.hypot(cx - 0.5, cy - 0.5)
    return {"area": area, "aspect": aspect, "center_dist": dist, "cx": cx, "cy": cy}


def classify_card_slab(bbox_norm, edge_density: float = 0.0) -> dict | None:
    """Classify a centered rectangular region as card/slab close-up or reject.

    Expects normalized ``(x, y, w, h)`` in 0–1. Returns a hit dict or None.
    """
    m = rect_metrics(bbox_norm)
    if m["area"] < CARD_AREA_MIN or m["area"] > CARD_AREA_MAX:
        return None
    if m["aspect"] < CARD_ASPECT_MIN or m["aspect"] > CARD_ASPECT_MAX:
        return None
    if m["center_dist"] > CARD_CENTER_MAX_DIST:
        return None
    closeup = edge_density >= EDGE_DENSITY_CLOSEUP
    kind = "slab" if 0.9 <= m["aspect"] <= 1.45 else "card"
    score = min(1.0, 0.45 * (m["area"] / 0.35) + 0.35 * (1.0 - m["center_dist"] / CARD_CENTER_MAX_DIST)
                + 0.20 * min(1.0, edge_density / max(EDGE_DENSITY_CLOSEUP, 1e-6)))
    return {
        "kind": kind,
        "bbox_norm": [round(float(v), 4) for v in bbox_norm],
        "area": round(m["area"], 4),
        "aspect": round(m["aspect"], 3),
        "center_dist": round(m["center_dist"], 4),
        "edge_density": round(float(edge_density), 4),
        "closeup": bool(closeup),
        "score": round(score, 3),
    }


def detect_closeups_from_samples(samples: list[dict]) -> list[dict]:
    """Detect close-ups from synthetic or probed frame samples.

    Each sample: ``{t, bbox_norm?, edge_density?, kind?}``.
    """
    hits = []
    for s in samples or []:
        bbox = s.get("bbox_norm")
        dens = float(s.get("edge_density") or 0.0)
        if bbox:
            hit = classify_card_slab(bbox, dens)
            if hit:
                hit["t"] = round(float(s.get("t", 0.0)), 3)
                hits.append(hit)
            continue
        # Edge-density-only path (no rectangle): treat as close-up candidate
        if dens >= EDGE_DENSITY_CLOSEUP:
            hits.append({
                "t": round(float(s.get("t", 0.0)), 3),
                "kind": s.get("kind") or "card",
                "bbox_norm": [0.22, 0.18, 0.56, 0.64],
                "edge_density": round(dens, 4),
                "closeup": True,
                "score": round(min(1.0, dens / 0.2), 3),
                "source": "edge-density",
            })
    hits.sort(key=lambda h: h["t"])
    return hits


def find_reveal_moments(closeups: list[dict], min_gap_s: float = 2.5) -> list[dict]:
    """Mark the first frame of each close-up cluster as a reveal timestamp."""
    reveals = []
    last_t = -1e9
    for hit in closeups or []:
        t = float(hit.get("t", 0.0))
        if not hit.get("closeup", True):
            continue
        if t - last_t < min_gap_s:
            continue
        reveals.append({
            "t": round(t, 3),
            "kind": hit.get("kind", "card"),
            "score": hit.get("score", 0.5),
            "bbox_norm": hit.get("bbox_norm"),
        })
        last_t = t
    return reveals


def synthetic_edge_density(gray_rows: list[list[int]], thresh: int = 40) -> float:
    """Simple horizontal+vertical gradient density for synthetic uint8 grids."""
    if not gray_rows or not gray_rows[0]:
        return 0.0
    h = len(gray_rows)
    w = len(gray_rows[0])
    edges = 0
    total = max(1, (h - 1) * w + h * (w - 1))
    for y in range(h):
        for x in range(w - 1):
            if abs(int(gray_rows[y][x]) - int(gray_rows[y][x + 1])) >= thresh:
                edges += 1
        if y < h - 1:
            for x in range(w):
                if abs(int(gray_rows[y][x]) - int(gray_rows[y + 1][x])) >= thresh:
                    edges += 1
    return edges / total


# ---------------------------------------------------------------------------
# Price / grade OCR + manual metadata → callout specs
# ---------------------------------------------------------------------------

def parse_grade_text(text: str) -> list[dict]:
    """Extract PSA/BGS/SGC/CGC grade hits from free text."""
    out = []
    if not text:
        return out
    for m in GRADE_RE.finditer(text):
        company = m.group("company").upper()
        grade = m.group("grade")
        out.append({
            "company": company,
            "grade": grade,
            "label": f"{company} {grade}",
            "raw": m.group(0),
        })
    return out


def _normalize_amount(raw: str) -> float:
    return float(str(raw).replace(",", ""))


def parse_price_text(text: str) -> list[dict]:
    """Extract dollar amounts with optional ask/comp/deal labels."""
    out = []
    if not text:
        return out
    for m in PRICE_RE.finditer(text):
        amount = _normalize_amount(m.group("amount"))
        label = (m.group("label") or "").lower()
        kind = "ask_price"
        if label in ("comp", "comps"):
            kind = "comp_price"
        elif label in ("sold", "deal"):
            kind = "deal_price"
        elif label in ("ask", "asking", "offer", "for"):
            kind = "ask_price"
        elif label == "":
            kind = "ask_price"
        out.append({
            "kind": kind,
            "amount": amount,
            "label": f"${amount:,.0f}" if amount >= 100 else f"${amount:g}",
            "raw": m.group(0),
        })
    return out


def load_manual_metadata(path_or_dict) -> dict:
    """Load optional manual grade/price metadata (clean OCR fallback)."""
    if path_or_dict is None:
        return {}
    if isinstance(path_or_dict, dict):
        return dict(path_or_dict)
    data = json.loads(Path(path_or_dict).read_text())
    if not isinstance(data, dict):
        raise ValueError("card metadata must be a JSON object")
    return data


def format_callout_specs(
    grades: list[dict] | None = None,
    prices: list[dict] | None = None,
    manual: dict | None = None,
    safe_zone: dict | None = None,
) -> list[dict]:
    """Build overlay callout specs inside platform safe zones.

    Keys: ``grade``, ``comp_price``, ``ask_price``, ``deal_price``.
    """
    safe = safe_zone or CALLOUT_SAFE_ZONE
    specs: dict[str, dict] = {}

    def _place(key: str, text: str, source: str, extra: dict | None = None):
        slot = CALLOUT_SLOTS[key]
        # Clamp slot inside safe keep-clear margins
        y = max(float(safe.get("top", 0.12)), float(slot["y"]))
        specs[key] = {
            "type": key,
            "text": text,
            "source": source,
            "bbox_norm": [
                round(float(slot["x"]), 4),
                round(y, 4),
                round(float(slot["w"]), 4),
                round(float(slot["h"]), 4),
            ],
            "safe_zone": safe,
            **(extra or {}),
        }

    manual = manual or {}
    if manual.get("grade"):
        g = manual["grade"]
        if isinstance(g, dict):
            label = g.get("label") or f"{g.get('company', 'PSA')} {g.get('grade', '')}".strip()
            _place("grade", label, "manual", {"company": g.get("company"), "grade": g.get("grade")})
        else:
            _place("grade", str(g), "manual")
    for g in grades or []:
        if "grade" not in specs:
            _place("grade", g["label"], "ocr", {"company": g.get("company"), "grade": g.get("grade")})

    for key in ("comp_price", "ask_price", "deal_price"):
        if manual.get(key) is not None:
            val = manual[key]
            if isinstance(val, (int, float)):
                text = f"${val:,.0f}" if val >= 100 else f"${val:g}"
            else:
                text = str(val)
            _place(key, text, "manual", {"amount": val if isinstance(val, (int, float)) else None})

    for p in prices or []:
        k = p.get("kind") or "ask_price"
        if k not in CALLOUT_SLOTS:
            k = "ask_price"
        if k not in specs:
            _place(k, p["label"], "ocr", {"amount": p.get("amount")})

    # Stable order
    order = ["grade", "comp_price", "ask_price", "deal_price"]
    return [specs[k] for k in order if k in specs]


# ---------------------------------------------------------------------------
# Negotiation arc tagging
# ---------------------------------------------------------------------------

def _cue_hits(text: str, cues: frozenset) -> list[str]:
    low = (text or "").lower()
    return [c for c in cues if c in low]


def tag_negotiation_arc(
    words: list[dict] | None = None,
    matched_cues: list[str] | None = None,
    prices: list[dict] | None = None,
    duration: float | None = None,
) -> dict:
    """Tag opening ask → counteroffer → tension/comp → deal/pass payoff.

    Accepts transcript words and/or lexicon matched cues from moments.json.
    """
    phases = []
    transcript = ""
    if words:
        transcript = " ".join((w.get("text") or "") for w in words)
    cue_blob = " ".join(matched_cues or [])
    blob = f"{transcript} {cue_blob}".strip().lower()

    def _phase(label: str, start: float, end: float, evidence: list[str]):
        phases.append({
            "label": label,
            "start": round(float(start), 3),
            "end": round(float(end), 3),
            "evidence": evidence[:6],
        })

    # Word-timed path
    if words:
        buckets = {
            "opening_ask": [],
            "counteroffer": [],
            "tension_comp": [],
            "deal": [],
            "pass": [],
        }
        for w in words:
            t = float(w.get("start", 0.0))
            txt = (w.get("text") or "").lower()
            if _cue_hits(txt, ASK_CUES) or (PRICE_RE.search(txt) and "sold" not in txt):
                buckets["opening_ask"].append((t, txt))
            if _cue_hits(txt, COUNTER_CUES):
                buckets["counteroffer"].append((t, txt))
            if _cue_hits(txt, TENSION_CUES):
                buckets["tension_comp"].append((t, txt))
            if _cue_hits(txt, DEAL_CUES):
                buckets["deal"].append((t, txt))
            if _cue_hits(txt, PASS_CUES):
                buckets["pass"].append((t, txt))

        for label, hits in buckets.items():
            if not hits:
                continue
            start = hits[0][0]
            end = hits[-1][0] + 0.4
            _phase(label, start, end, [h[1] for h in hits[:4]])
    else:
        # Cue-only coarse arc across the clip duration
        dur = float(duration or 20.0)
        if _cue_hits(blob, ASK_CUES) or any(p.get("kind") == "ask_price" for p in (prices or [])):
            _phase("opening_ask", 0.0, min(4.0, dur * 0.25), _cue_hits(blob, ASK_CUES) or ["ask"])
        if _cue_hits(blob, COUNTER_CUES):
            _phase("counteroffer", dur * 0.25, dur * 0.45, _cue_hits(blob, COUNTER_CUES))
        if _cue_hits(blob, TENSION_CUES) or any(p.get("kind") == "comp_price" for p in (prices or [])):
            _phase("tension_comp", dur * 0.45, dur * 0.70, _cue_hits(blob, TENSION_CUES) or ["comp"])
        if _cue_hits(blob, DEAL_CUES) or any(p.get("kind") == "deal_price" for p in (prices or [])):
            _phase("deal", dur * 0.70, dur, _cue_hits(blob, DEAL_CUES) or ["sold"])
        elif _cue_hits(blob, PASS_CUES):
            _phase("pass", dur * 0.70, dur, _cue_hits(blob, PASS_CUES))

    payoff = None
    for p in reversed(phases):
        if p["label"] in ("deal", "pass"):
            payoff = p["label"]
            break

    return {
        "phases": phases,
        "payoff": payoff,
        "complete": bool(phases) and payoff is not None,
        "source": "words" if words else ("cues" if matched_cues or prices else "empty"),
    }


# ---------------------------------------------------------------------------
# Noisy-floor audio guidance / hooks
# ---------------------------------------------------------------------------

def noisy_floor_audio_plan(voice_isolator: bool = False) -> dict:
    """Return denoise guidance. Default local FFmpeg; paid isolator opt-in only."""
    plan = {
        "default_method": "ffmpeg-rnnoise-or-afftdn",
        "cost_usd": 0,
        "ffmpeg_filters": [
            "highpass=f=80",
            "arnndn=m=rnnoise",  # when model present
            "afftdn=nf=-25",     # fallback when arnndn unavailable
        ],
        "hook": "clean_voice.clean_voice",
        "guidance": (
            "Card-show floors are noisy (shuffling, HVAC, crowd). Prefer local "
            "FFmpeg RNNoise (arnndn) or afftdn via --clean-voice ($0). Do not "
            "replace the live host voice with TTS."
        ),
        "voice_isolator": {
            "enabled": bool(voice_isolator),
            "opt_in": True,
            "note": "Paid voice isolator only when --voice-isolator is set; never default.",
        },
    }
    return plan


def apply_noisy_floor_cleanup(src, out, *, voice_isolator: bool = False) -> dict:
    """Hook into clean_voice (local). Paid isolator is a documented no-op stub."""
    # Imported lazily so card_visuals unit tests need no FFmpeg audio stack.
    from clean_voice import clean_voice as do_clean  # noqa: PLC0415

    if voice_isolator:
        # Opt-in stub: still run free path; record that isolator was requested.
        info = do_clean(src, out)
        info["voice_isolator_requested"] = True
        info["voice_isolator_applied"] = False
        info["note"] = "Paid isolator not bundled; used local FFmpeg/DeepFilterNet path."
        return info
    return do_clean(src, out)


# ---------------------------------------------------------------------------
# Frame sampling (optional OpenCV / FFmpeg) + analyze
# ---------------------------------------------------------------------------

def _edge_density_from_png(png: Path) -> float:
    """Estimate edge density from a PNG using optional OpenCV / PIL."""
    try:
        import numpy as np
        try:
            import cv2
            img = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
            if img is None:
                return 0.0
            edges = cv2.Canny(img, 80, 160)
            return float(np.count_nonzero(edges)) / float(edges.size)
        except ImportError:
            from PIL import Image
            im = Image.open(png).convert("L")
            arr = list(im.getdata())
            w, h = im.size
            rows = [arr[i * w:(i + 1) * w] for i in range(h)]
            step = max(1, h // 64)
            small = [r[::step] for r in rows[::step]]
            return synthetic_edge_density(small, thresh=25)
    except ImportError:
        return 0.0
    except Exception:
        return 0.0


def sample_closeup_frames(video_path, sample_fps: float = 1.0, max_frames: int = 90) -> list[dict]:
    """Sample frames via FFmpeg and estimate edge density (best-effort)."""
    video_path = Path(video_path)
    if not video_path.exists():
        return []
    duration = _probe_duration(video_path)
    if duration <= 0:
        return []
    step = 1.0 / max(sample_fps, 0.1)
    times = []
    t = 0.0
    while t < duration and len(times) < max_frames:
        times.append(round(t, 3))
        t += step
    samples = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for i, ts in enumerate(times):
            png = td / f"f{i:04d}.png"
            r = _sh([
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{ts:.3f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=320:-2",
                str(png),
            ], text=True)
            if r.returncode or not png.exists():
                continue
            dens = _edge_density_from_png(png)
            # Centered default card rect when density suggests a close-up
            bbox = [0.22, 0.18, 0.56, 0.64] if dens >= EDGE_DENSITY_CLOSEUP else None
            samples.append({"t": ts, "edge_density": dens, "bbox_norm": bbox})
    return samples


def ocr_callout_text(video_path, t: float = 0.5) -> str:
    """Optional OCR of a mid/close-up frame; empty string when unavailable."""
    avail = tesseract_available()
    if not (avail["cli"] or avail["pytesseract"]):
        return ""
    with tempfile.TemporaryDirectory() as td:
        png = Path(td) / "ocr.png"
        r = _sh([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{float(t):.3f}", "-i", str(video_path),
            "-frames:v", "1", str(png),
        ], text=True)
        if r.returncode or not png.exists():
            return ""
        try:
            if avail["pytesseract"]:
                import pytesseract
                from PIL import Image
                return (pytesseract.image_to_string(Image.open(png)) or "").strip()
            r2 = _sh(["tesseract", str(png), "stdout"], text=True)
            return (r2.stdout or "").strip() if r2.returncode == 0 else ""
        except Exception:
            return ""


def analyze_card_visuals(
    video_path=None,
    *,
    words=None,
    matched_cues=None,
    metadata=None,
    frame_samples=None,
    ocr_text=None,
    voice_isolator: bool = False,
    sample_fps: float = 1.0,
    enable_ocr: bool = False,
) -> dict:
    """Full card-visuals report (pure when samples/metadata provided)."""
    manual = load_manual_metadata(metadata) if metadata is not None else {}
    ocr_avail = tesseract_available()
    ocr_available = bool(ocr_avail["cli"] or ocr_avail["pytesseract"])

    samples = list(frame_samples or [])
    if not samples and video_path and Path(video_path).exists():
        samples = sample_closeup_frames(video_path, sample_fps=sample_fps)

    closeups = detect_closeups_from_samples(samples)
    reveals = find_reveal_moments(closeups)

    text_blob = ocr_text or ""
    if enable_ocr and not text_blob and video_path and Path(video_path).exists():
        t_ocr = reveals[0]["t"] if reveals else 0.5
        text_blob = ocr_callout_text(video_path, t_ocr)

    grades = parse_grade_text(text_blob)
    prices = parse_price_text(text_blob)
    # Also mine transcript / cues
    if words:
        tw = " ".join((w.get("text") or "") for w in words)
        grades = grades or parse_grade_text(tw)
        prices = prices + parse_price_text(tw)
    if matched_cues:
        cue_text = " ".join(matched_cues)
        grades = grades or parse_grade_text(cue_text)
        prices = prices + parse_price_text(cue_text)

    callouts = format_callout_specs(grades, prices, manual=manual)
    duration = None
    if video_path and Path(video_path).exists():
        try:
            duration = _probe_duration(video_path)
        except Exception:
            duration = None
    if duration is None and words:
        duration = max((float(w.get("end", 0)) for w in words), default=0.0)

    arc = tag_negotiation_arc(words, matched_cues, prices, duration=duration)
    audio = noisy_floor_audio_plan(voice_isolator=voice_isolator)

    return {
        "schema": SCHEMA,
        "video": str(video_path) if video_path else None,
        "closeups": closeups,
        "reveals": reveals,
        "callouts": callouts,
        "negotiation_arc": arc,
        "audio": audio,
        "ocr_available": ocr_available,
        "ocr_used": bool(text_blob) and enable_ocr,
        "manual_metadata": bool(manual),
    }


def write_card_visuals(report: dict, out_path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    return out_path


def format_summary(report: dict) -> str:
    n_c = len(report.get("closeups") or [])
    n_r = len(report.get("reveals") or [])
    n_k = len(report.get("callouts") or [])
    arc = report.get("negotiation_arc") or {}
    payoff = arc.get("payoff") or "none"
    return (
        f"card_visuals: {n_c} close-up(s), {n_r} reveal(s), {n_k} callout(s), "
        f"arc payoff={payoff}"
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["analyze"])
    p.add_argument("video", nargs="?", help="Source video (optional when --samples given)")
    p.add_argument("--out", type=Path, help="Write card_visuals.json")
    p.add_argument("--metadata", type=Path, help="Manual grade/price JSON fallback")
    p.add_argument("--words", type=Path, help="words.json for negotiation arc")
    p.add_argument("--samples", type=Path, help="Precomputed frame sample JSON")
    p.add_argument("--ocr", action="store_true", help="Enable optional Tesseract OCR")
    p.add_argument("--voice-isolator", action="store_true",
                   help="Opt-in paid voice isolator (still falls back to local denoise)")
    p.add_argument("--sample-fps", type=float, default=1.0)
    args = p.parse_args(argv)

    words = None
    if args.words and args.words.exists():
        data = json.loads(args.words.read_text())
        words = data.get("words", data) if isinstance(data, dict) else data
    samples = None
    if args.samples and args.samples.exists():
        samples = json.loads(args.samples.read_text())
        if isinstance(samples, dict):
            samples = samples.get("samples") or samples.get("frames") or []

    report = analyze_card_visuals(
        args.video,
        words=words,
        metadata=args.metadata,
        frame_samples=samples,
        voice_isolator=args.voice_isolator,
        sample_fps=args.sample_fps,
        enable_ocr=args.ocr,
    )
    if args.out:
        write_card_visuals(report, args.out)
    print(format_summary(report))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
