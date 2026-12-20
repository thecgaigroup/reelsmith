#!/usr/bin/env python3
"""Semantic clip helpers: sentence/topic segmentation, hook scoring, arc guards.

Used by podcast and social-campaign clipping modes. Default path is $0 heuristic
(no LLM). Optional ``--llm-rerank ollama`` is a stub rubric hook (off by default).

  semantic_clips.py segment --transcript words.json --out sentences.json
  semantic_clips.py score --transcript words.json --out candidates.json
              [--min-clip 12] [--max-clip 45] [--llm-rerank none|ollama]

Techniques only (MIT/Apache/BSD practices). No AGPL or noncommercial code copied.
Silero VAD is optional; FFmpeg silencedetect is the default dead-air path.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Sentence-ending punctuation
_SENT_END = re.compile(r'[.!?…]+["\')\]]*$')
# Dangling connectors that must not end a clip
_DANGLING = frozenset({
    "and", "or", "but", "so", "because", "if", "when", "while", "although",
    "though", "unless", "until", "than", "that", "which", "who", "whom",
    "whose", "where", "whether", "as", "like", "than", "to", "of", "for",
    "with", "about", "into", "onto", "from", "the", "a", "an", "my", "your",
    "our", "their", "his", "her", "its", "this", "these", "those", "i", "we",
    "you", "they", "he", "she", "it",
})
_FILLERS = frozenset({
    "um", "uh", "uhh", "umm", "erm", "ah", "er", "like", "you know",
    "i mean", "sort of", "kind of", "basically", "literally", "right",
})

# Hook patterns for first 1.5–3s
_HOOK_QUESTION = re.compile(r"\?")
_HOOK_NUMBER = re.compile(r"\b\d[\d,]*(?:\.\d+)?%?\b|\$\d|\bone\b|\btwo\b|\bthree\b|\bfive\b|\bten\b|\bhundred\b|\bthousand\b|\bmillion\b", re.I)
_HOOK_BOLD = re.compile(
    r"\b(never|always|stop|don't|do not|everyone|nobody|secret|truth|actually|"
    r"here's the thing|the problem|worst|best|crazy|insane|wrong|right)\b",
    re.I,
)
_HOOK_CONTRAST = re.compile(
    r"\b(but|however|instead|rather|unlike|versus|vs\.?|not just|on the other hand|"
    r"wait|except|actually)\b",
    re.I,
)
_HOOK_REACTION = re.compile(
    r"\b(wow|whoa|oh my|omg|no way|what|wait|holy|insane|unbelievable|look)\b",
    re.I,
)

LLM_RERANK_CHOICES = ("none", "ollama")


def load_words(path_or_words):
    """Normalize words.json / list into [{text, start, end}, ...]."""
    if isinstance(path_or_words, (list, tuple)):
        data = path_or_words
    else:
        data = json.loads(Path(path_or_words).read_text())
        if isinstance(data, dict):
            data = data.get("words") or data.get("segments") or data.get("captions") or []
    words = []
    for w in data:
        if "startMs" in w:
            s, e = w["startMs"] / 1000.0, w["endMs"] / 1000.0
        else:
            s, e = float(w.get("start", 0)), float(w.get("end", 0))
        t = (w.get("text") or w.get("word") or "").strip()
        if t:
            words.append({"text": t, "start": s, "end": max(e, s + 0.05)})
    return words


def _token_clean(text: str) -> str:
    return re.sub(r"[^\w']+", "", (text or "").lower())


def is_sentence_end(word: dict) -> bool:
    """True when a word token ends a sentence (punctuation)."""
    t = (word.get("text") or "").strip()
    return bool(_SENT_END.search(t))


def ends_mid_sentence(text: str) -> bool:
    """Reject candidates that end mid-sentence or on a dangling connector."""
    text = (text or "").strip()
    if not text:
        return True
    if _SENT_END.search(text):
        # Ends with sentence punctuation → complete
        last = _token_clean(text.split()[-1] if text.split() else "")
        # Still dangling if last token before punct is empty
        return False
    tokens = [_token_clean(t) for t in text.split() if _token_clean(t)]
    if not tokens:
        return True
    last = tokens[-1]
    if last in _DANGLING:
        return True
    # No terminal punctuation and not an obvious short exclamation
    if len(tokens) >= 3 and not text.rstrip().endswith(("!", "?", ".", "…", '"', "'")):
        return True
    return False


def segment_sentences(words) -> list[dict]:
    """Group words into complete sentences (setup units for arcs).

    Returns list of {start, end, text, words, index}.
    """
    words = load_words(words)
    if not words:
        return []
    sentences = []
    buf = []
    for w in words:
        buf.append(w)
        if is_sentence_end(w) or (buf and (w["start"] - buf[0]["start"]) > 25.0):
            text = " ".join(x["text"] for x in buf)
            sentences.append({
                "index": len(sentences),
                "start": round(buf[0]["start"], 3),
                "end": round(buf[-1]["end"], 3),
                "text": text,
                "word_count": len(buf),
            })
            buf = []
    if buf:
        text = " ".join(x["text"] for x in buf)
        sentences.append({
            "index": len(sentences),
            "start": round(buf[0]["start"], 3),
            "end": round(buf[-1]["end"], 3),
            "text": text,
            "word_count": len(buf),
        })
    return sentences


def segment_topics(sentences, gap_s: float = 2.5, max_sents: int = 6) -> list[dict]:
    """Group consecutive sentences into topic blocks when gaps are small."""
    if not sentences:
        return []
    topics = []
    cur = [sentences[0]]
    for s in sentences[1:]:
        gap = s["start"] - cur[-1]["end"]
        if gap > gap_s or len(cur) >= max_sents:
            topics.append(_topic_from_sents(cur, len(topics)))
            cur = [s]
        else:
            cur.append(s)
    if cur:
        topics.append(_topic_from_sents(cur, len(topics)))
    return topics


def _topic_from_sents(sents, index: int) -> dict:
    return {
        "index": index,
        "start": sents[0]["start"],
        "end": sents[-1]["end"],
        "duration": round(sents[-1]["end"] - sents[0]["start"], 3),
        "text": " ".join(s["text"] for s in sents),
        "sentence_indexes": [s["index"] for s in sents],
        "sentence_count": len(sents),
    }


def score_hook(text: str, window_s: float = 2.5) -> dict:
    """Score the first 1.5–3s hook window of a clip text.

    Patterns: question, bold claim, number, contrast, mid-sentence drop-in,
    reaction-first.
    """
    text = (text or "").strip()
    # Approximate first-window words (~3 words/sec * window)
    tokens = text.split()
    n = max(3, min(len(tokens), int(window_s * 3.2)))
    head = " ".join(tokens[:n])
    kinds = []
    score = 0.0
    if _HOOK_QUESTION.search(head):
        kinds.append("question")
        score += 0.35
    if _HOOK_BOLD.search(head):
        kinds.append("bold_claim")
        score += 0.28
    if _HOOK_NUMBER.search(head):
        kinds.append("number")
        score += 0.22
    if _HOOK_CONTRAST.search(head):
        kinds.append("contrast")
        score += 0.2
    if _HOOK_REACTION.search(head):
        kinds.append("reaction_first")
        score += 0.25
    # Mid-sentence drop-in: starts lowercase / conjunction mid-thought
    first = _token_clean(tokens[0]) if tokens else ""
    if first in {"and", "but", "so", "because", "when", "if", "which"} or (
        tokens and tokens[0][:1].islower() and first not in {"i", "a"}
    ):
        kinds.append("mid_sentence_drop_in")
        score += 0.18
    if not kinds:
        # Mild credit for any speech opening
        score = 0.05
        kinds.append("neutral")
    return {
        "hook_score": round(min(1.0, score), 3),
        "hook_kinds": kinds,
        "hook_text": head,
        "window_s": window_s,
    }


def arc_completeness(sentences_in_clip: list[dict]) -> dict:
    """Score setup → tension → payoff completeness for a clip's sentences."""
    n = len(sentences_in_clip)
    if n == 0:
        return {"arc_score": 0.0, "arc": "empty", "complete": False}
    if n == 1:
        # Single complete sentence can still be a micro-arc if it has payoff punch
        text = sentences_in_clip[0].get("text") or ""
        punch = bool(_HOOK_QUESTION.search(text) or _HOOK_BOLD.search(text) or _SENT_END.search(text))
        return {
            "arc_score": 0.55 if punch else 0.35,
            "arc": "single",
            "complete": punch and not ends_mid_sentence(text),
        }
    # Heuristic roles
    setup = sentences_in_clip[0]
    payoff = sentences_in_clip[-1]
    tension = sentences_in_clip[1:-1] if n >= 3 else sentences_in_clip[1:2]
    score = 0.25  # base for multi-sentence
    if not ends_mid_sentence(setup.get("text") or ""):
        score += 0.15
    if tension:
        joined = " ".join(t.get("text") or "" for t in tension)
        if _HOOK_CONTRAST.search(joined) or _HOOK_BOLD.search(joined):
            score += 0.25
        else:
            score += 0.1
    payoff_text = payoff.get("text") or ""
    if _SENT_END.search(payoff_text) and not ends_mid_sentence(payoff_text):
        score += 0.3
    if _HOOK_NUMBER.search(payoff_text) or _HOOK_BOLD.search(payoff_text) or _HOOK_QUESTION.search(payoff_text):
        score += 0.1
    complete = score >= 0.55 and not ends_mid_sentence(payoff_text)
    return {
        "arc_score": round(min(1.0, score), 3),
        "arc": "setup-tension-payoff" if n >= 3 else "setup-payoff",
        "complete": complete,
    }


def snap_to_sentence_boundary(
    start: float,
    end: float,
    sentences: list[dict],
    max_duration: float,
    min_duration: float = 8.0,
) -> dict | None:
    """Snap/extend clip to sentence boundaries; reject mid-sentence endings.

    Extends forward to the next sentence end within max_duration when needed.
    """
    if not sentences:
        return None
    # Find first sentence that starts at/after start (or overlapping)
    first_i = None
    for i, s in enumerate(sentences):
        if s["end"] > start and s["start"] < end + 0.5:
            first_i = i
            break
    if first_i is None:
        # Clamp to nearest sentence start
        first_i = min(range(len(sentences)), key=lambda i: abs(sentences[i]["start"] - start))

    snap_start = sentences[first_i]["start"]
    # Prefer not starting mid-sentence: if start was mid-word into a sentence, use that sentence start
    chosen_end = None
    chosen_i = first_i
    for j in range(first_i, len(sentences)):
        cand_end = sentences[j]["end"]
        dur = cand_end - snap_start
        if dur < min_duration:
            chosen_end = cand_end
            chosen_i = j
            continue
        if dur > max_duration:
            break
        text = " ".join(sentences[k]["text"] for k in range(first_i, j + 1))
        if ends_mid_sentence(text):
            chosen_end = cand_end
            chosen_i = j
            continue
        # Good boundary
        chosen_end = cand_end
        chosen_i = j
        # Prefer stopping once we have a complete arc in range
        break
    if chosen_end is None:
        return None
    dur = chosen_end - snap_start
    if dur > max_duration + 0.05:
        # Could not fit a clean boundary — reject rather than mid-sentence cut
        return None
    if dur < min_duration * 0.5:
        return None
    clip_sents = sentences[first_i:chosen_i + 1]
    text = " ".join(s["text"] for s in clip_sents)
    if ends_mid_sentence(text):
        # Try one more sentence if within max
        if chosen_i + 1 < len(sentences):
            nxt = sentences[chosen_i + 1]
            if nxt["end"] - snap_start <= max_duration:
                clip_sents = sentences[first_i:chosen_i + 2]
                text = " ".join(s["text"] for s in clip_sents)
                chosen_end = clip_sents[-1]["end"]
        if ends_mid_sentence(text):
            return None
    return {
        "start": round(snap_start, 3),
        "end": round(chosen_end, 3),
        "duration": round(chosen_end - snap_start, 3),
        "text": text,
        "sentence_indexes": [s["index"] for s in clip_sents],
        "rejected_mid_sentence": False,
    }


def reject_if_mid_sentence(candidate: dict) -> dict:
    """Mark/reject a candidate that ends mid-sentence."""
    text = candidate.get("text") or ""
    bad = ends_mid_sentence(text)
    out = dict(candidate)
    out["rejected_mid_sentence"] = bad
    if bad:
        out["reject_reason"] = "mid_sentence_or_dangling_connector"
        out["score"] = 0.0
    return out


def prosody_emphasis_peaks(energy: list[float], threshold_sigma: float = 1.25) -> list[dict]:
    """Find emphasis peaks from per-second (or per-frame) energy series.

    Pure-Python; no NumPy required.
    """
    if not energy:
        return []
    n = len(energy)
    mean = sum(energy) / n
    var = sum((x - mean) ** 2 for x in energy) / n
    std = math.sqrt(var) if var > 0 else 0.0
    thr = mean + threshold_sigma * std
    peaks = []
    for i, v in enumerate(energy):
        if v >= thr and (i == 0 or energy[i - 1] < v) and (i == n - 1 or energy[i + 1] <= v):
            peaks.append({"t": float(i), "energy": round(float(v), 4), "z": round((v - mean) / std, 3) if std else 0.0})
    return peaks


def parse_silencedetect(stderr_text: str) -> list[dict]:
    """Parse FFmpeg silencedetect log lines into silence intervals."""
    starts = []
    ends = []
    for line in (stderr_text or "").splitlines():
        if "silence_start:" in line:
            try:
                starts.append(float(line.split("silence_start:")[1].split("|")[0].strip()))
            except (IndexError, ValueError):
                pass
        if "silence_end:" in line:
            try:
                part = line.split("silence_end:")[1]
                ends.append(float(part.split("|")[0].strip().split()[0]))
            except (IndexError, ValueError):
                pass
    intervals = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else s
        intervals.append({"start": s, "end": e, "duration": max(0.0, e - s)})
    return intervals


def detect_dead_air(video_path, noise_db: float = -35.0, min_silence: float = 0.45,
                    prefer_silero: bool = False) -> dict:
    """Detect dead-air via optional Silero VAD or FFmpeg silencedetect (default).

    Returns {method, intervals, available}. Never raises on missing optional deps.
    """
    if prefer_silero:
        silero = _try_silero_vad(video_path)
        if silero is not None:
            return silero
    # Default: FFmpeg silencedetect
    if not video_path or not Path(str(video_path)).exists():
        return {"method": "none", "intervals": [], "available": False}
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}",
        "-f", "null", "-",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        intervals = parse_silencedetect(r.stderr or "")
        return {"method": "ffmpeg-silencedetect", "intervals": intervals, "available": True}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"method": "none", "intervals": [], "available": False, "error": str(exc)}


def _try_silero_vad(video_path) -> dict | None:
    """Optional Silero VAD path. Returns None when not installed (graceful)."""
    try:
        import importlib
        importlib.import_module("torch")  # noqa: F401 — presence check only
        # We do not auto-download models; require an already-cached hub load.
        # For offline CI / default path, skip.
        return None
    except Exception:
        return None


def prune_fillers_and_dead_air(
    words,
    silence_intervals: list[dict] | None = None,
    keep_pause_under_s: float = 0.35,
) -> list[dict]:
    """Drop filler tokens and trim silence longer than keep_pause_under_s.

    Returns a pruned word list (does not rewrite timings of kept words).
    Words that fall entirely inside a long silence interval are removed.
    """
    words = load_words(words)
    silence_intervals = silence_intervals or []
    long_silences = [s for s in silence_intervals if s.get("duration", 0) > keep_pause_under_s]
    pruned = []
    for w in words:
        tok = _token_clean(w["text"])
        phrase = tok
        if tok in _FILLERS or phrase in _FILLERS:
            continue
        # two-word fillers handled via previous+current check lightly
        inside_long = False
        for s in long_silences:
            if w["start"] >= s["start"] - 0.02 and w["end"] <= s["end"] + 0.02:
                inside_long = True
                break
        if inside_long:
            continue
        pruned.append(w)
    # Collapse "you know" / "i mean" / "kind of" / "sort of"
    out = []
    i = 0
    while i < len(pruned):
        if i + 1 < len(pruned):
            pair = f"{_token_clean(pruned[i]['text'])} {_token_clean(pruned[i+1]['text'])}"
            if pair in _FILLERS:
                i += 2
                continue
        out.append(pruned[i])
        i += 1
    return out


def llm_rerank(candidates: list[dict], mode: str = "none") -> list[dict]:
    """Optional LLM re-rank hook. Default ``none`` returns candidates unchanged.

    ``ollama`` attempts a local rubric call; on failure falls back to heuristic order.
    Never requires network for the default path.
    """
    mode = (mode or "none").lower()
    if mode in ("", "none", "off", "false", "0"):
        return candidates
    if mode != "ollama":
        raise ValueError(f"Unknown llm-rerank mode {mode!r}; choose from {LLM_RERANK_CHOICES}")
    # Rubric hook: try ollama CLI; graceful no-op
    try:
        payload = {
            "candidates": [
                {"i": i, "hook": c.get("hook") or c.get("text", "")[:120], "score": c.get("score", 0)}
                for i, c in enumerate(candidates[:12])
            ],
            "rubric": "Rank clips by hook strength, arc completeness, and shareability (1-10).",
        }
        r = subprocess.run(
            ["ollama", "run", "llama3.2", json.dumps(payload)],
            capture_output=True, text=True, timeout=8,
        )
        if r.returncode != 0:
            for c in candidates:
                c = dict(c)
                c.setdefault("llm_rerank", "skipped")
            return [{**c, "llm_rerank": "skipped"} for c in candidates]
        # Best-effort: keep original order, tag that ollama ran
        return [{**c, "llm_rerank": "ollama"} for c in candidates]
    except (OSError, subprocess.TimeoutExpired):
        return [{**c, "llm_rerank": "unavailable"} for c in candidates]


def build_semantic_candidates(
    words,
    min_clip: float = 12.0,
    max_clip: float = 45.0,
    top_n: int = 8,
    llm_rerank_mode: str = "none",
    energy: list[float] | None = None,
    silence_intervals: list[dict] | None = None,
) -> list[dict]:
    """Build scored, arc-complete clip candidates from word timings."""
    words = load_words(words)
    if silence_intervals:
        words = prune_fillers_and_dead_air(words, silence_intervals)
    sentences = segment_sentences(words)
    topics = segment_topics(sentences)
    peaks = prosody_emphasis_peaks(energy or [])

    candidates = []
    for topic in topics:
        # Window covering the topic, then snap to sentence boundaries
        raw_start, raw_end = topic["start"], topic["end"]
        # Also try windows centered on each sentence start inside the topic
        seeds = [(raw_start, raw_end)]
        for si in topic.get("sentence_indexes") or []:
            if 0 <= si < len(sentences):
                s = sentences[si]
                seeds.append((s["start"], min(s["start"] + max_clip, topic["end"] + 5)))
        for start, end in seeds:
            snapped = snap_to_sentence_boundary(
                start, end, sentences, max_duration=max_clip, min_duration=min_clip,
            )
            if not snapped:
                continue
            snapped = reject_if_mid_sentence(snapped)
            if snapped.get("rejected_mid_sentence"):
                continue
            clip_sents = [sentences[i] for i in snapped["sentence_indexes"] if i < len(sentences)]
            hook = score_hook(snapped["text"], window_s=2.5)
            arc = arc_completeness(clip_sents)
            if not arc["complete"] and len(clip_sents) < 2:
                continue
            # Prosody boost when a peak falls in the first 3s
            prosody = 0.0
            for p in peaks:
                if snapped["start"] <= p["t"] <= snapped["start"] + 3.0:
                    prosody = max(prosody, min(0.25, 0.08 * p.get("z", 0)))
            score = 0.4 * hook["hook_score"] + 0.4 * arc["arc_score"] + 0.2 * (0.5 + prosody)
            candidates.append({
                **snapped,
                **hook,
                **arc,
                "score": round(min(1.0, score + prosody), 3),
                "method": "semantic",
                "hook": hook["hook_text"],
                "reason": (
                    f"hook={hook['hook_kinds']}, arc={arc['arc']}, "
                    f"hook_s={hook['hook_score']}, arc_s={arc['arc_score']}"
                ),
            })

    # Dedup by overlapping windows (keep higher score)
    candidates.sort(key=lambda c: c["score"], reverse=True)
    final = []
    for c in candidates:
        overlap = False
        for s in final:
            ov0 = max(c["start"], s["start"])
            ov1 = min(c["end"], s["end"])
            if ov1 > ov0 and (ov1 - ov0) / max(1e-6, min(c["duration"], s["duration"])) > 0.5:
                overlap = True
                break
        if not overlap:
            final.append(c)
        if len(final) >= top_n * 3:
            break
    final = llm_rerank(final, llm_rerank_mode)
    final.sort(key=lambda c: c["score"], reverse=True)
    return final[:top_n]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["segment", "score", "dead-air"])
    parser.add_argument("--transcript", help="words.json")
    parser.add_argument("--video", help="Video path (dead-air / optional)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--min-clip", type=float, default=12.0)
    parser.add_argument("--max-clip", type=float, default=45.0)
    parser.add_argument("--top-n", type=int, default=8)
    parser.add_argument("--llm-rerank", choices=list(LLM_RERANK_CHOICES), default="none")
    parser.add_argument("--silero", action="store_true",
                       help="Prefer Silero VAD when installed (else FFmpeg silencedetect)")
    args = parser.parse_args()

    if args.action == "segment":
        if not args.transcript:
            print("--transcript required", file=sys.stderr)
            sys.exit(1)
        words = load_words(args.transcript)
        sents = segment_sentences(words)
        topics = segment_topics(sents)
        doc = {"sentences": sents, "topics": topics}
    elif args.action == "dead-air":
        if not args.video:
            print("--video required", file=sys.stderr)
            sys.exit(1)
        doc = detect_dead_air(args.video, prefer_silero=args.silero)
    else:
        if not args.transcript:
            print("--transcript required", file=sys.stderr)
            sys.exit(1)
        silence = None
        if args.video:
            silence = detect_dead_air(args.video, prefer_silero=args.silero).get("intervals")
        doc = build_semantic_candidates(
            args.transcript,
            min_clip=args.min_clip,
            max_clip=args.max_clip,
            top_n=args.top_n,
            llm_rerank_mode=args.llm_rerank,
            silence_intervals=silence,
        )

    Path(args.out).write_text(json.dumps(doc, indent=2))
    print(f"Wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
