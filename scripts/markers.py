#!/usr/bin/env python3
"""Highlight markers from OBS chapters, CSV, Twitch exports, and spoken cues.

  markers.py parse --video VIDEO [--csv markers.csv] [--twitch twitch.json]
                   [--transcript words.json] [--out markers.json]

Boosts highlight candidates whose peak falls near a marker timestamp.

Supported sources (merged, de-duplicated):
  - OBS / container chapters via ffprobe
  - Simple marker CSV: time_seconds,label  OR  timecode,label
  - Twitch marker / Creator Dashboard JSON exports
  - Spoken \"clip it\" (and close variants) in a words.json transcript

MIT/Apache/BSD techniques only; no third-party SDKs required.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

CLIP_IT_PATTERNS = [
    re.compile(r"\bclip\s*it\b", re.I),
    re.compile(r"\bclip\s*that\b", re.I),
    re.compile(r"\bclip\s*this\b", re.I),
    re.compile(r"\b!clip\b", re.I),
]


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def _normalize_marker(t, label, source):
    try:
        ts = float(t)
    except (TypeError, ValueError):
        return None
    if ts < 0:
        return None
    return {
        "t": round(ts, 3),
        "label": str(label or source or "marker").strip() or "marker",
        "source": source,
    }


def parse_timecode(value) -> float | None:
    """Parse seconds, mm:ss, or hh:mm:ss(.ms) into seconds."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"[+-]?\d+(\.\d+)?", text):
        return float(text)
    parts = text.split(":")
    try:
        parts_f = [float(p) for p in parts]
    except ValueError:
        return None
    if len(parts_f) == 2:
        return parts_f[0] * 60.0 + parts_f[1]
    if len(parts_f) == 3:
        return parts_f[0] * 3600.0 + parts_f[1] * 60.0 + parts_f[2]
    return None


def parse_obs_chapters(video_path) -> list[dict]:
    """Read chapter markers embedded in the media container (OBS etc.)."""
    r = _sh([
        "ffprobe", "-v", "error",
        "-show_chapters",
        "-of", "json", str(video_path),
    ], text=True)
    if r.returncode != 0:
        return []
    data = json.loads(r.stdout or "{}")
    out = []
    for ch in data.get("chapters") or []:
        start = ch.get("start_time")
        if start is None and "start" in ch:
            # Some probes emit start in time_base ticks; prefer start_time
            continue
        tags = ch.get("tags") or {}
        label = tags.get("title") or tags.get("TITLE") or "chapter"
        m = _normalize_marker(start, label, "obs-chapter")
        if m:
            out.append(m)
    return out


def parse_marker_csv(path) -> list[dict]:
    """Parse a simple marker CSV.

    Accepted headers (case-insensitive): time / timestamp / timecode / seconds /
    t, plus optional label / name / title / note.
    Without headers: first column time, optional second column label.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        return []

    sample = lines[0]
    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    reader = csv.reader(lines, dialect)
    rows = list(reader)
    if not rows:
        return []

    header = [c.strip().lower() for c in rows[0]]
    time_keys = {"time", "timestamp", "timecode", "seconds", "t", "start", "offset"}
    label_keys = {"label", "name", "title", "note", "description", "marker"}
    has_header = any(h in time_keys or h in label_keys for h in header)

    out = []
    if has_header:
        idx_t = next((i for i, h in enumerate(header) if h in time_keys), 0)
        idx_l = next((i for i, h in enumerate(header) if h in label_keys), None)
        data_rows = rows[1:]
        for row in data_rows:
            if not row or idx_t >= len(row):
                continue
            ts = parse_timecode(row[idx_t])
            label = row[idx_l] if idx_l is not None and idx_l < len(row) else "csv"
            m = _normalize_marker(ts, label, "csv")
            if m:
                out.append(m)
    else:
        for row in rows:
            if not row:
                continue
            ts = parse_timecode(row[0])
            label = row[1] if len(row) > 1 else "csv"
            m = _normalize_marker(ts, label, "csv")
            if m:
                out.append(m)
    return out


def parse_twitch_markers(path) -> list[dict]:
    """Parse Twitch marker export / Creator Dashboard JSON.

    Accepts:
      - {"markers": [{"position_seconds": 12.5, "description": "..."}, ...]}
      - [{"position": 12.5, "label": "..."}, ...]
      - Twitch Helix-like {"data": [{"position_seconds": ..., "description": ...}]}
    """
    data = json.loads(Path(path).read_text())
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("markers") or data.get("data") or data.get("videos") or []
        if isinstance(items, dict):
            items = items.get("markers") or []
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        ts = (
            item.get("position_seconds")
            or item.get("position")
            or item.get("offset")
            or item.get("t")
            or item.get("time")
            or item.get("timestamp")
        )
        # Some exports store milliseconds
        if ts is None and "position_milliseconds" in item:
            ts = float(item["position_milliseconds"]) / 1000.0
        label = (
            item.get("description")
            or item.get("label")
            or item.get("title")
            or item.get("name")
            or "twitch"
        )
        m = _normalize_marker(parse_timecode(ts), label, "twitch")
        if m:
            out.append(m)
    return out


def parse_spoken_clip_cues(words) -> list[dict]:
    """Find spoken 'clip it' (and close variants) in a words.json list."""
    if not words:
        return []
    # Build a sliding phrase window over word timings
    texts = []
    for w in words:
        t = (w.get("text") or w.get("word") or "").strip()
        if not t:
            continue
        texts.append({
            "text": t,
            "start": float(w.get("start", 0)),
            "end": float(w.get("end", w.get("start", 0))),
        })
    out = []
    # Join nearby words into ~2s phrases
    i = 0
    while i < len(texts):
        start = texts[i]["start"]
        buf = [texts[i]["text"]]
        j = i + 1
        while j < len(texts) and texts[j]["start"] - start <= 2.5 and j - i < 6:
            buf.append(texts[j]["text"])
            j += 1
        phrase = " ".join(buf)
        if any(p.search(phrase) for p in CLIP_IT_PATTERNS):
            m = _normalize_marker(start, phrase, "spoken-clip-it")
            if m:
                out.append(m)
            i = j
        else:
            i += 1
    return out


def load_words(path) -> list[dict]:
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict):
        data = data.get("words") or data.get("segments") or data.get("captions") or []
    words = []
    for w in data:
        if "startMs" in w:
            s, e = w["startMs"] / 1000, w["endMs"] / 1000
        else:
            s, e = float(w.get("start", 0)), float(w.get("end", 0))
        t = (w.get("text") or w.get("word") or "").strip()
        if t:
            words.append({"text": t, "start": s, "end": max(e, s + 0.05)})
    return words


def merge_markers(*groups, dedupe_window: float = 1.0) -> list[dict]:
    """Merge marker lists; drop near-duplicates within dedupe_window seconds."""
    flat = []
    for g in groups:
        flat.extend(g or [])
    flat.sort(key=lambda m: (m["t"], m.get("source", "")))
    out = []
    for m in flat:
        if out and abs(out[-1]["t"] - m["t"]) < dedupe_window:
            # Prefer more specific sources over generic chapters
            rank = {"spoken-clip-it": 3, "twitch": 2, "csv": 2, "obs-chapter": 1}
            if rank.get(m["source"], 0) > rank.get(out[-1]["source"], 0):
                out[-1] = m
            continue
        out.append(m)
    return out


def collect_markers(video_path=None, csv_path=None, twitch_path=None,
                    transcript_path=None) -> list[dict]:
    groups = []
    if video_path:
        groups.append(parse_obs_chapters(video_path))
    if csv_path:
        groups.append(parse_marker_csv(csv_path))
    if twitch_path:
        groups.append(parse_twitch_markers(twitch_path))
    if transcript_path:
        groups.append(parse_spoken_clip_cues(load_words(transcript_path)))
    return merge_markers(*groups)


def marker_boost(peak_time: float, markers: list[dict],
                 window: float = 8.0, max_boost: float = 0.35) -> tuple[float, list[dict]]:
    """Return (boost 0..max_boost, nearby markers) for a candidate peak."""
    if not markers:
        return 0.0, []
    nearby = []
    best = 0.0
    for m in markers:
        dt = abs(float(m["t"]) - float(peak_time))
        if dt <= window:
            nearby.append(m)
            # Linear falloff from center
            strength = 1.0 - (dt / window)
            best = max(best, strength)
    return round(best * max_boost, 4), nearby


def boost_candidates(candidates: list[dict], markers: list[dict],
                     window: float = 8.0, max_boost: float = 0.35,
                     peak_key: str = "peak_time") -> list[dict]:
    """Return new candidate list with score boosted near markers."""
    out = []
    for cand in candidates:
        peak = cand.get(peak_key)
        if peak is None:
            peak = (float(cand.get("start", 0)) + float(cand.get("end", 0))) / 2.0
        boost, nearby = marker_boost(peak, markers, window=window, max_boost=max_boost)
        enriched = dict(cand)
        if boost > 0:
            enriched["score"] = round(float(cand.get("score", 0)) + boost, 4)
            enriched["marker_boost"] = boost
            enriched["markers"] = nearby
            reason = enriched.get("reason") or ""
            labels = ", ".join(m["label"] for m in nearby[:3])
            enriched["reason"] = (reason + f"; marker+{boost:.2f} ({labels})").strip("; ")
        out.append(enriched)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["parse"], help="Action")
    parser.add_argument("--video", help="Media file (OBS chapters via ffprobe)")
    parser.add_argument("--csv", help="Marker CSV path")
    parser.add_argument("--twitch", help="Twitch marker JSON export")
    parser.add_argument("--transcript", help="words.json for spoken clip-it cues")
    parser.add_argument("--out", required=True, help="Output markers.json")
    args = parser.parse_args()
    markers = collect_markers(
        video_path=args.video,
        csv_path=args.csv,
        twitch_path=args.twitch,
        transcript_path=args.transcript,
    )
    Path(args.out).write_text(json.dumps(markers, indent=2))
    print(f"Wrote {len(markers)} markers to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
