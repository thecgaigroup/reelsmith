#!/usr/bin/env python3
"""Highlight detection for long-form videos using transcript + audio energy heuristics.

  highlights.py detect VIDEO --transcript words.json --out highlights.json [--min-clip 10] [--max-clip 60]
              [--top-n 5] [--audio-weight 0.3] [--overlap-threshold 0.5]

  # Stream-highlights mode with chat and speech fallback:
  highlights.py detect VIDEO --out highlights.json --mode stream [--chat chat.json] [--speech-fallback]
              [--min-clip 10] [--max-clip 60] [--top-n 5]

  # Card-show / Whatnot mode (lexicon + baseline-relative energy, no chat required):
  highlights.py detect VIDEO --out moments.json --mode card-show [--transcript words.json]
              [--all-moments] [--score-threshold 0.45] [--chunk-duration 90]
              [--lexicon-extra "grail,case hit"] [--top-n 5]

  # Gaming mode (signals + markers + weighted chat + optional HUD):
  highlights.py detect VIDEO --out highlights.json --mode gaming [--game gta]
              [--chat chat.json] [--twitch-vod-chat vod.json] [--markers markers.csv]
              [--chat-lead 8] [--layout facecam-overlay]

  # Podcast mode (semantic hook/arc scoring + optional ASD):
  highlights.py detect VIDEO --transcript words.json --out highlights.json --mode podcast
              [--llm-rerank none|ollama] [--asd off|lr-asd] [--layout stacked-2speaker]

  # Social-campaign mode (semantic + brief gates; hooks/aspects applied in clipping.py):
  highlights.py detect VIDEO --transcript words.json --out highlights.json --mode social-campaign
              [--brief campaign_brief.json] [--llm-rerank none]

Scoring methods:
1. DEFAULT mode: Speech pacing + punctuation + audio energy
2. STREAM mode: Chat bursts (priority 1) > RMS loudness (priority 2) > speech-lexicon (priority 3, optional)
3. CARD-SHOW mode: Speech-lexicon keyword cues + baseline-relative host voice energy (local/free default)
4. GAMING mode: Signal fusion (loudness/onset/motion/…) + marker boosts + weighted chat + HUD events
5. PODCAST mode: Semantic sentence/topic arcs + first-3s hook scoring + mid-sentence guard
6. SOCIAL-CAMPAIGN mode: Podcast-style semantic scoring gated by campaign brief allow/deny lists

No LLM required ($0). words.json format same as captions.py: [{"text": "word", "start": 1.2, "end": 1.5}, ...]
chat.json format: [{"t": 10.5, "user": "username", "text": "message"}, ...]

Output highlights.json / moments.json:
  [{"start": 10.5, "end": 25.3, "score": 0.85, "hook": "Why this matters",
    "reason": "High energy, question hook, strong pacing", "duration": 14.8,
    "matched_cues": ["let's go"], "peak_time": 16.2, "method": "card-show"}, ...]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRESETS_PATH = HERE / "presets.json"


def load_words(path):
    """Load word timings from captions.py format or hyperframes transcript.json."""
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


def load_card_show_preset():
    """Load card_show lexicon / thresholds from presets.json."""
    raw = json.loads(PRESETS_PATH.read_text())
    cfg = raw.get("card_show") or {}
    return {
        "score_threshold": float(cfg.get("score_threshold", 0.45)),
        "pre_roll_min": float(cfg.get("pre_roll_min", 4.0)),
        "pre_roll_max": float(cfg.get("pre_roll_max", 8.0)),
        "clip_min": float(cfg.get("clip_min", 12.0)),
        "clip_max": float(cfg.get("clip_max", 35.0)),
        "energy_spike_sigma": float(cfg.get("energy_spike_sigma", 1.5)),
        "baseline_window_s": float(cfg.get("baseline_window_s", 30.0)),
        "segment_size_s": float(cfg.get("segment_size_s", 1.0)),
        "lexicon": list(cfg.get("lexicon") or []),
    }


def load_podcast_preset():
    """Load podcast preset defaults from presets.json."""
    raw = json.loads(PRESETS_PATH.read_text())
    cfg = raw.get("podcast") or {}
    return {
        "score_threshold": float(cfg.get("score_threshold", 0.42)),
        "clip_min": float(cfg.get("clip_min", 12.0)),
        "clip_max": float(cfg.get("clip_max", 45.0)),
        "hook_window_s": float(cfg.get("hook_window_s", 2.5)),
        "layout": cfg.get("default_layout") or "stacked-2speaker",
        "asd": cfg.get("asd") or "off",
        "llm_rerank": cfg.get("llm_rerank") or "none",
        "keep_pause_under_s": float(cfg.get("keep_pause_under_s", 0.35)),
    }


def load_social_campaign_preset():
    """Load social_campaign preset defaults from presets.json."""
    raw = json.loads(PRESETS_PATH.read_text())
    cfg = raw.get("social_campaign") or {}
    return {
        "score_threshold": float(cfg.get("score_threshold", 0.45)),
        "clip_min": float(cfg.get("clip_min", 10.0)),
        "clip_max": float(cfg.get("clip_max", 35.0)),
        "hooks": int(cfg.get("hooks", 3)),
        "aspects": list(cfg.get("aspects") or ["9:16", "4:5", "1:1", "16:9"]),
        "layout": cfg.get("default_layout") or "face",
        "asd": cfg.get("asd") or "off",
        "llm_rerank": cfg.get("llm_rerank") or "none",
        "disclosure_from_frame_0": bool(cfg.get("disclosure_from_frame_0", True)),
        "music_rule": cfg.get("music_rule") or "licensed_or_none",
    }


def load_gaming_preset(game: str = "any"):
    """Load gaming.<game> preset (falls back to gaming.any / gaming defaults)."""
    raw = json.loads(PRESETS_PATH.read_text())
    root = raw.get("gaming") or {}
    games = root.get("games") or {}
    key = (game or root.get("default_game") or "any").lower().replace("_", "-")
    # Alias resolution (e.g. gta6 → gta)
    if key not in games:
        for gname, gcfg in games.items():
            aliases = [a.lower() for a in (gcfg.get("aliases") or [])]
            if key in aliases or key == gname:
                key = gname
                break
        else:
            key = "any"
    game_cfg = dict(games.get(key) or games.get("any") or {})
    weights = dict(root.get("signal_weights") or {})
    weights.update(game_cfg.get("signal_weights") or {})
    return {
        "game": key,
        "label": game_cfg.get("label") or root.get("label") or "Gaming",
        "score_threshold": float(game_cfg.get("score_threshold", root.get("score_threshold", 0.4))),
        "chat_lead": float(game_cfg.get("chat_lead", root.get("chat_lead", 8.0))),
        "clip_min": float(game_cfg.get("clip_min", 12.0)),
        "clip_max": float(game_cfg.get("clip_max", 35.0)),
        "chaos_clip_min": float(game_cfg.get("chaos_clip_min", game_cfg.get("clip_min", 12.0))),
        "chaos_clip_max": float(game_cfg.get("chaos_clip_max", 25.0)),
        "tips_clip_min": float(game_cfg.get("tips_clip_min", 25.0)),
        "tips_clip_max": float(game_cfg.get("tips_clip_max", game_cfg.get("clip_max", 45.0))),
        "layout": game_cfg.get("layout") or root.get("default_layout") or "facecam-overlay",
        "priorities": list(game_cfg.get("priorities") or []),
        "downrank": list(game_cfg.get("downrank") or []),
        "review_spoilers": bool(game_cfg.get("review_spoilers", False)),
        "policy_note": game_cfg.get("policy_note"),
        "cutscene_penalty": float(game_cfg.get("cutscene_penalty", 0.7)),
        "spoiler_penalty": float(game_cfg.get("spoiler_penalty", 0.8)),
        "marker_window": float(root.get("marker_window", 8.0)),
        "marker_boost": float(root.get("marker_boost", 0.35)),
        "signal_weights": weights,
    }


def probe_duration(video_path):
    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)
    ], capture_output=True, text=True)
    text = (result.stdout or "").strip()
    if not text:
        raise SystemExit(f"Could not probe duration for {video_path}")
    return float(text)


def extract_audio_energy(video_path, segment_duration=0.5):
    """Extract RMS energy per segment using ffmpeg volumedetect."""
    cmd = [
        "ffmpeg", "-i", str(video_path), "-af",
        f"asplit[a][b];[a]volumedetect[a1];[b]aformat=channel_layouts=mono,aresample=8000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-[b1]",
        "-map", "[a1]", "-f", "null", "-",
        "-map", "[b1]", "-f", "null", "-"
    ]
    # Simpler approach: use ffmpeg to extract audio, then process with numpy if available
    # For $0 CPU-only, use ffmpeg astats to get RMS levels
    try:
        result = subprocess.run(
            ["ffmpeg", "-i", str(video_path), "-af", "astats=metadata=1:reset=1",
             "-f", "null", "-"],
            capture_output=True, text=True, stderr=subprocess.STDOUT
        )
        # Parse RMS levels from stderr (this is a simplified approach)
        # In practice, we'd need to extract frame-by-frame RMS
        # For now, return a simple energy profile based on audio stats
        return parse_audio_stats(result.stdout)
    except Exception as e:
        print(f"Warning: Could not extract audio energy: {e}", file=sys.stderr)
        return []


def parse_audio_stats(output):
    """Parse ffmpeg astats output to get RMS energy timeline."""
    # Simplified: return empty for now, will use word-based pacing instead
    # Full implementation would parse frame-by-frame RMS levels
    return []


def compute_audio_energy_simple(video_path, duration, segment_size=2.0):
    """Compute simple audio energy profile using ffmpeg volumedetect on segments."""
    segments = []
    num_segments = max(1, int(duration / segment_size) + 1)

    for i in range(num_segments):
        start = i * segment_size
        if start >= duration:
            break
        end = min(start + segment_size, duration)
        # Extract segment and measure volume
        try:
            result = subprocess.run([
                "ffmpeg", "-ss", str(start), "-t", str(segment_size),
                "-i", str(video_path), "-af", "volumedetect",
                "-f", "null", "-"
            ], capture_output=True, text=True, stderr=subprocess.STDOUT)

            # Parse mean volume from output
            match = re.search(r"mean_volume: ([-\d.]+) dB", result.stdout or result.stderr or "")
            if match:
                db = float(match.group(1))
                # Convert dB to 0-1 scale (assume -30dB to 0dB range)
                energy = max(0, min(1, (db + 30) / 30))
            else:
                energy = 0.5  # default
            segments.append({"start": start, "end": end, "energy": energy, "db": db if match else None})
        except Exception:
            segments.append({"start": start, "end": end, "energy": 0.5, "db": None})

    return segments


def baseline_relative_energy(energy_segments, baseline_window_s=30.0, spike_sigma=1.5):
    """Score each segment as a spike against a rolling baseline (not absolute loudness).

    Steady background music / card shuffling stays near the baseline; host hype spikes rise above it.
    Returns the same list with added keys: baseline, z, relative_score (0-1).
    """
    if not energy_segments:
        return []

    out = []
    for i, seg in enumerate(energy_segments):
        t = seg["start"]
        window = [
            e["energy"] for e in energy_segments
            if (t - baseline_window_s) <= e["start"] < t
        ]
        if len(window) < 3:
            # Cold start: use early global mean
            window = [e["energy"] for e in energy_segments[: max(3, min(len(energy_segments), 10))]]
        mean = sum(window) / len(window)
        var = sum((x - mean) ** 2 for x in window) / max(1, len(window) - 1)
        std = var ** 0.5
        if std < 1e-6:
            std = 0.05
        z = (seg["energy"] - mean) / std
        # Map z to 0-1 with spike_sigma as the soft ceiling
        relative = max(0.0, min(1.0, z / max(spike_sigma, 0.1)))
        enriched = dict(seg)
        enriched["baseline"] = round(mean, 4)
        enriched["z"] = round(z, 3)
        enriched["relative_score"] = round(relative, 3)
        out.append(enriched)
    return out


def normalize_phrase(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s/]", " ", (text or "").lower())).strip()


def score_speech_lexicon(text, lexicon, extra_phrases=None):
    """Score text against a card-show / hype lexicon.

    Returns (score 0-1, matched_cues list).
    """
    phrases = list(lexicon or [])
    if extra_phrases:
        phrases.extend(extra_phrases)
    # Longer phrases first so "one of one" wins over "one"
    phrases = sorted({normalize_phrase(p) for p in phrases if normalize_phrase(p)}, key=len, reverse=True)
    hay = normalize_phrase(text)
    if not hay or not phrases:
        return 0.0, []

    matched = []
    remaining = f" {hay} "
    for phrase in phrases:
        token = f" {phrase} "
        if phrase.startswith("/") and phrase in hay:
            matched.append(phrase)
            continue
        if token in remaining:
            matched.append(phrase)
            # Consume once so repeated hits still count once per phrase family
            remaining = remaining.replace(token, " ", 1)

    if not matched:
        return 0.0, []

    # Density: more distinct cues → higher score, soft-capped
    score = min(1.0, 0.35 + 0.2 * len(matched) + 0.05 * sum(len(m.split()) for m in matched))
    return round(score, 3), matched


def score_text_content(text):
    """Score text for hook potential based on patterns."""
    score = 0.5  # base score

    # Questions are good hooks
    if re.search(r'\?', text):
        score += 0.15

    # Exclamations show energy
    if re.search(r'!', text):
        score += 0.1

    # Common hook words
    hook_words = r'\b(how|why|what|when|discover|learn|secret|amazing|incredible|never|always|best|worst)\b'
    matches = len(re.findall(hook_words, text.lower()))
    score += min(0.2, matches * 0.05)

    # Numbers often indicate value
    if re.search(r'\d+', text):
        score += 0.05

    return min(1.0, score)


def extract_hook_text(words, start_idx, max_words=8):
    """Extract hook text from the start of a segment."""
    hook_words = words[start_idx:start_idx + max_words]
    hook = " ".join(w["text"] for w in hook_words)
    # Capitalize first letter
    if hook:
        hook = hook[0].upper() + hook[1:] if len(hook) > 1 else hook.upper()
    # Trim to reasonable length
    if len(hook) > 60:
        hook = hook[:57] + "..."
    return hook


def compute_pacing_score(words, start_time, end_time):
    """Score based on speech pacing (words per second)."""
    segment_words = [w for w in words if start_time <= w["start"] < end_time]
    if not segment_words:
        return 0.3

    duration = end_time - start_time
    wps = len(segment_words) / max(0.1, duration)

    # Optimal pacing is 2-3 wps (2.5 is ideal per reelsmith scriptwriting)
    # Score peaks at 2.5 wps, drops off for too slow or too fast
    optimal = 2.5
    deviation = abs(wps - optimal) / optimal
    score = max(0.2, 1.0 - deviation)

    return min(1.0, score)


def find_sentence_boundaries(words):
    """Find sentence boundaries based on punctuation."""
    boundaries = [0]  # Start with first word
    for i, w in enumerate(words):
        if re.search(r'[.!?]$', w["text"]):
            if i + 1 < len(words):
                boundaries.append(i + 1)
    boundaries.append(len(words))  # End with last word
    return boundaries


def snap_clip_boundaries(peak_time, duration, energy_segments=None,
                         pre_roll_min=4.0, pre_roll_max=8.0,
                         clip_min=12.0, clip_max=35.0):
    """Snap clip start/end around a peak.

    Pre-roll: ~4–8 s before the peak (to catch the reveal).
    Post-roll: extend until relative energy drops, clamped to clip_min–clip_max (~12–35 s).
    """
    # Prefer more lead-in when energy was already rising before the peak
    lead = pre_roll_max
    if energy_segments:
        pre = [e for e in energy_segments if peak_time - pre_roll_max <= e["start"] < peak_time]
        if pre:
            rising = pre[-1].get("relative_score", pre[-1].get("energy", 0.5)) > 0.4
            lead = pre_roll_max if rising else (pre_roll_min + pre_roll_max) / 2
        else:
            lead = pre_roll_min
    else:
        lead = (pre_roll_min + pre_roll_max) / 2

    start = max(0.0, peak_time - lead)

    # Default end: mid of clip range after start
    target_dur = min(clip_max, max(clip_min, lead + 12.0))
    end = min(duration, start + target_dur)

    # Energy drop-off: cut earlier once relative energy falls after the peak
    if energy_segments:
        after = [e for e in energy_segments if peak_time < e["start"] <= start + clip_max]
        drop_at = None
        for e in after:
            rel = e.get("relative_score", e.get("energy", 0.5))
            if rel < 0.25 and e["start"] >= peak_time + (clip_min - lead):
                drop_at = e["start"]
                break
        if drop_at is not None:
            end = min(end, max(drop_at, start + clip_min))

    # Clamp
    if end - start < clip_min:
        end = min(duration, start + clip_min)
    if end - start > clip_max:
        end = start + clip_max
    if end > duration:
        end = duration
        start = max(0.0, end - clip_max)
    if end - start < clip_min and duration >= clip_min:
        start = max(0.0, duration - clip_min)
        end = duration

    return round(start, 2), round(end, 2)


def detect_highlights(video_path, words, min_clip=10, max_clip=60, top_n=5,
                     audio_weight=0.3, overlap_threshold=0.5):
    """Detect highlight segments using transcript and audio energy."""

    if not words:
        return []

    # Get video duration
    duration = probe_duration(video_path)

    # Compute audio energy profile (simplified, $0 CPU-only)
    energy_segments = compute_audio_energy_simple(video_path, duration)

    # Find sentence boundaries for natural cuts
    boundaries = find_sentence_boundaries(words)

    # Generate candidate segments
    candidates = []
    for i in range(len(boundaries) - 1):
        start_idx = boundaries[i]

        # Try different end boundaries
        for j in range(i + 1, len(boundaries)):
            end_idx = boundaries[j]

            start_time = words[start_idx]["start"]
            end_time = words[end_idx - 1]["end"]
            clip_duration = end_time - start_time

            # Check duration constraints
            if clip_duration < min_clip or clip_duration > max_clip:
                continue

            # Extract segment text
            segment_text = " ".join(w["text"] for w in words[start_idx:end_idx])

            # Compute scores
            text_score = score_text_content(segment_text)
            pacing_score = compute_pacing_score(words, start_time, end_time)

            # Compute audio energy for this segment
            audio_score = 0.5
            relevant_energy = [e for e in energy_segments
                             if not (e["end"] <= start_time or e["start"] >= end_time)]
            if relevant_energy:
                audio_score = sum(e["energy"] for e in relevant_energy) / len(relevant_energy)

            # Combine scores
            combined_score = (
                text_score * 0.4 +
                pacing_score * 0.3 +
                audio_score * audio_weight
            )

            # Extract hook
            hook = extract_hook_text(words, start_idx)

            # Generate reason
            reasons = []
            if text_score > 0.6:
                reasons.append("strong hook")
            if pacing_score > 0.7:
                reasons.append("good pacing")
            if audio_score > 0.6:
                reasons.append("high energy")
            if re.search(r'\?', segment_text):
                reasons.append("question hook")
            reason = ", ".join(reasons) if reasons else "balanced segment"
            reason = reason[0].upper() + reason[1:]

            candidates.append({
                "start": round(start_time, 2),
                "end": round(end_time, 2),
                "duration": round(clip_duration, 2),
                "score": round(combined_score, 3),
                "hook": hook,
                "reason": reason,
                "text_score": round(text_score, 3),
                "pacing_score": round(pacing_score, 3),
                "audio_score": round(audio_score, 3)
            })

    return finalize_highlights(candidates, top_n, overlap_threshold)


def transcribe_for_lexicon(video_path, words=None):
    """Return words for lexicon scoring: provided transcript, or faster-whisper if available."""
    if words:
        return words, "transcript"
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(video_path), word_timestamps=True)
        out = []
        for segment in segments:
            if getattr(segment, "words", None):
                for word in segment.words:
                    t = (word.word or "").strip()
                    if t:
                        out.append({"text": t, "start": float(word.start), "end": float(word.end)})
            else:
                t = (segment.text or "").strip()
                if t:
                    out.append({"text": t, "start": float(segment.start), "end": float(segment.end)})
        return out, "faster-whisper"
    except ImportError:
        return [], "unavailable"
    except Exception as exc:
        print(f"Speech-lexicon transcription failed: {exc}", file=sys.stderr)
        return [], "failed"


def score_windows_with_lexicon(words, lexicon, extra_phrases, window_s, hop_s, duration):
    """Slide windows over timed words and score lexicon matches."""
    candidates = []
    if not words:
        return candidates
    t = 0.0
    while t + window_s * 0.5 < duration:
        end = min(duration, t + window_s)
        segment_words = [w for w in words if t <= w["start"] < end]
        text = " ".join(w["text"] for w in segment_words)
        lex_score, matched = score_speech_lexicon(text, lexicon, extra_phrases)
        if lex_score > 0:
            # Peak toward first matched word time when possible
            peak = t + window_s / 2
            if matched and segment_words:
                peak = segment_words[0]["start"]
            candidates.append({
                "peak_time": peak,
                "window_start": t,
                "window_end": end,
                "lex_score": lex_score,
                "matched_cues": matched,
                "hook": text[:60] if text else f"Lexicon hit at {int(t)}s",
                "text": text,
            })
        t += hop_s
    return candidates


def detect_speech_lexicon_highlights(video_path, words, lexicon, extra_phrases,
                                     cfg, top_n, overlap_threshold, all_moments,
                                     score_threshold, chunk_duration=None):
    """Speech-lexicon highlight detection (shared by stream fallback and card-show)."""
    duration = probe_duration(video_path)
    words, source = transcribe_for_lexicon(video_path, words)
    if not words:
        print("Speech-lexicon: no transcript available", file=sys.stderr)
        return []

    print(f"Speech-lexicon: {len(words)} words via {source}", file=sys.stderr)
    segment_size = cfg.get("segment_size_s", 1.0)
    energy = compute_audio_energy_simple(video_path, duration, segment_size=segment_size)
    energy = baseline_relative_energy(
        energy,
        baseline_window_s=cfg.get("baseline_window_s", 30.0),
        spike_sigma=cfg.get("energy_spike_sigma", 1.5),
    )

    window_s = min(cfg.get("clip_max", 35.0), 20.0)
    hop_s = 5.0
    lex_windows = score_windows_with_lexicon(
        words, lexicon, extra_phrases, window_s, hop_s, duration
    )

    # Also seed peaks from baseline-relative energy spikes
    energy_peaks = [
        e for e in energy
        if e.get("relative_score", 0) >= 0.55
    ]

    candidates = []
    for win in lex_windows:
        peak = win["peak_time"]
        # Nearest relative energy around the peak
        nearby = [e for e in energy if abs(e["start"] - peak) <= 3.0]
        rel = max((e.get("relative_score", 0) for e in nearby), default=0.3)
        score = round(0.65 * win["lex_score"] + 0.35 * rel, 3)
        if score < score_threshold:
            continue
        start, end = snap_clip_boundaries(
            peak, duration, energy,
            pre_roll_min=cfg["pre_roll_min"], pre_roll_max=cfg["pre_roll_max"],
            clip_min=cfg["clip_min"], clip_max=cfg["clip_max"],
        )
        candidates.append({
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "score": score,
            "peak_time": round(peak, 2),
            "hook": (win["hook"] or "Card-show pull")[:60],
            "reason": f"Lexicon cues: {', '.join(win['matched_cues'][:4])}; relative energy {rel:.2f}",
            "matched_cues": win["matched_cues"],
            "method": "speech-lexicon",
            "lex_score": win["lex_score"],
            "energy_score": round(rel, 3),
        })

    # Energy-only peaks (no lexicon) still qualify at a higher relative threshold
    for e in energy_peaks:
        if e.get("relative_score", 0) < 0.75:
            continue
        peak = e["start"]
        # Skip if already covered by a lexicon candidate nearby
        if any(abs(c["peak_time"] - peak) < 8.0 for c in candidates):
            continue
        score = round(0.55 * e["relative_score"], 3)
        if score < score_threshold:
            continue
        start, end = snap_clip_boundaries(
            peak, duration, energy,
            pre_roll_min=cfg["pre_roll_min"], pre_roll_max=cfg["pre_roll_max"],
            clip_min=cfg["clip_min"], clip_max=cfg["clip_max"],
        )
        candidates.append({
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "score": score,
            "peak_time": round(peak, 2),
            "hook": f"Energy spike at {int(peak)}s",
            "reason": f"Baseline-relative energy z={e.get('z', 0):.2f}",
            "matched_cues": [],
            "method": "baseline-energy",
            "lex_score": 0.0,
            "energy_score": e.get("relative_score", 0),
        })

    # Optional chunk filtering: keep peaks whose window falls in chunk grid
    if chunk_duration and chunk_duration > 0:
        chunked = []
        for c in candidates:
            chunk_idx = int(c["peak_time"] // chunk_duration)
            c = dict(c)
            c["chunk"] = chunk_idx
            chunked.append(c)
        candidates = chunked

    return finalize_highlights(
        candidates,
        top_n=None if all_moments else top_n,
        overlap_threshold=overlap_threshold,
        score_threshold=score_threshold,
    )


def annotate_card_show_visuals(moments, words=None):
    """Attach negotiation-arc tags (and optional grade/price cues) without changing scores.

    Additive sidecar fields for v5.15.0 card_visuals; selection/ranking unchanged.
    """
    try:
        from card_visuals import parse_grade_text, parse_price_text, tag_negotiation_arc
    except ImportError:
        return moments
    out = []
    for m in moments or []:
        mm = dict(m)
        cues = list(mm.get("matched_cues") or [])
        arc = tag_negotiation_arc(
            words=words,
            matched_cues=cues,
            duration=mm.get("duration"),
        )
        mm["negotiation_arc"] = arc
        cue_blob = " ".join(cues)
        grades = parse_grade_text(cue_blob)
        prices = parse_price_text(cue_blob)
        if grades:
            mm["grades"] = grades
        if prices:
            mm["prices"] = prices
        out.append(mm)
    return out


def detect_highlights_card_show(video_path, words=None, top_n=5, all_moments=False,
                                score_threshold=None, overlap_threshold=0.5,
                                chunk_duration=90, lexicon_extra=None,
                                min_clip=None, max_clip=None):
    """Card-show / Whatnot detection: lexicon + baseline-relative energy. No chat required.

    v5.15.0: annotates moments with negotiation_arc (+ optional grade/price from cues)
    via card_visuals helpers. Ranking and thresholds stay unchanged.
    """
    cfg = load_card_show_preset()
    if min_clip is not None:
        cfg["clip_min"] = float(min_clip)
    if max_clip is not None:
        cfg["clip_max"] = float(max_clip)
    threshold = cfg["score_threshold"] if score_threshold is None else float(score_threshold)
    extra = lexicon_extra or []
    print(
        f"Card-show mode: lexicon={len(cfg['lexicon'])}+{len(extra)} phrases, "
        f"threshold={threshold}, chunk={chunk_duration}s, all_moments={all_moments}",
        file=sys.stderr,
    )
    moments = detect_speech_lexicon_highlights(
        video_path, words, cfg["lexicon"], extra, cfg,
        top_n=top_n, overlap_threshold=overlap_threshold,
        all_moments=all_moments, score_threshold=threshold,
        chunk_duration=chunk_duration,
    )
    return annotate_card_show_visuals(moments, words=words)


def detect_highlights_stream_mode(video_path, chat_messages, min_clip=10, max_clip=60,
                                  top_n=5, speech_fallback=False, overlap_threshold=0.5,
                                  chunk_duration=None, all_moments=False,
                                  score_threshold=0.4, lexicon_extra=None,
                                  chat_lead=None):
    """Stream-highlights mode: chat bursts > RMS > speech-lexicon.

    Priority 1: Chat burst analysis (if chat_messages provided)
    Priority 2: RMS loudness (always available)
    Priority 3: Speech-lexicon via faster-whisper (if speech_fallback=True)

    Args:
        video_path: Path to video file
        chat_messages: List of chat messages with 't', 'user', 'text' keys (or None)
        min_clip: Minimum clip duration
        max_clip: Maximum clip duration
        top_n: Number of highlights to return
        speech_fallback: Enable faster-whisper speech-lexicon fallback
        overlap_threshold: Overlap ratio threshold for deduplication
        chunk_duration: When set, slide detection windows by this hop (stream chunking)
        all_moments: Return every qualifying moment above score_threshold
        score_threshold: Minimum score to keep
        lexicon_extra: Extra lexicon phrases for speech fallback
        chat_lead: Lead-in seconds before peak (default 6.0 for backward compatibility)

    Returns:
        List of highlight dicts
    """
    duration = probe_duration(video_path)
    hop = 5
    if chunk_duration and chunk_duration > 0:
        # Use chunk_duration as the primary scan stride for long VODs
        hop = max(5, min(int(chunk_duration), 30))

    # Default 6.0 keeps stream-highlights BC; clamp when explicitly provided.
    sys.path.insert(0, str(HERE))
    from chat_scoring import clamp_chat_lead, DEFAULT_CHAT_LEAD
    lead = DEFAULT_CHAT_LEAD if chat_lead is None else clamp_chat_lead(chat_lead)

    # Priority 1: Chat burst analysis
    if chat_messages and len(chat_messages) > 0:
        print(f"Using chat burst analysis ({len(chat_messages)} messages)", file=sys.stderr)

        # Import chat_scoring
        from chat_scoring import analyze_chat_bursts

        # Generate window starts
        window_starts = list(range(0, max(1, int(duration - max_clip + 1)), hop))

        # Analyze chat bursts
        chat_windows = analyze_chat_bursts(chat_messages, window_starts, max_clip)

        # Convert to highlights format, keeping top scorers
        candidates = []
        for window in chat_windows:
            if window["burst_score"] < score_threshold:
                continue

            # Use peak_time from chat analysis as the hook moment
            start = max(0, window["peak_time"] - lead)
            start = min(start, duration - min_clip)
            end = min(start + max_clip, duration)

            if end - start < min_clip:
                continue

            # Extract hook from window start
            hook = f"Chat burst at {int(window['start'])}s"
            reason = f"Chat: {window['unique_users']} users, engagement={window['engagement_density']:.2f}"

            candidates.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
                "score": round(window["burst_score"], 3),
                "hook": hook,
                "reason": reason,
                "method": "chat-burst",
                "peak_time": round(window["peak_time"], 2),
            })

        # If we have good chat signals, use them
        enough = all_moments or len(candidates) >= (top_n or 1)
        if enough and candidates:
            return finalize_highlights(
                candidates, None if all_moments else top_n, overlap_threshold, score_threshold
            )

        print(f"Chat analysis found {len(candidates)} candidates, falling back to RMS", file=sys.stderr)

    # Priority 2: RMS loudness analysis (always available) — baseline-relative when possible
    print("Using RMS loudness analysis", file=sys.stderr)
    energy_segments = compute_audio_energy_simple(video_path, duration)
    energy_segments = baseline_relative_energy(energy_segments)

    # Generate candidate windows
    candidates = []
    for start in range(0, int(duration - min_clip + 1), hop):
        end = min(start + max_clip, duration)
        if end - start < min_clip:
            continue

        # Compute RMS energy for this window
        relevant_energy = [e for e in energy_segments
                          if not (e["end"] <= start or e["start"] >= end)]
        if relevant_energy:
            avg_energy = sum(e["energy"] for e in relevant_energy) / len(relevant_energy)
            avg_rel = sum(e.get("relative_score", e["energy"]) for e in relevant_energy) / len(relevant_energy)
            peak_seg = max(relevant_energy, key=lambda e: e.get("relative_score", e["energy"]))
            peak_time = peak_seg["start"]
        else:
            avg_energy = 0.5
            avg_rel = 0.5
            peak_time = start + (end - start) / 2

        score = 0.5 * avg_energy + 0.5 * avg_rel

        if score < score_threshold:
            continue

        # Snap with lead-in around the loudest point in the window
        snap_start = max(0, peak_time - lead)
        snap_end = min(duration, snap_start + max_clip)
        if snap_end - snap_start < min_clip:
            continue

        candidates.append({
            "start": round(snap_start, 2),
            "end": round(snap_end, 2),
            "duration": round(snap_end - snap_start, 2),
            "score": round(score, 3),
            "hook": f"High energy at {int(peak_time)}s",
            "reason": f"RMS energy: {avg_energy:.2f}, relative: {avg_rel:.2f}",
            "method": "rms-loudness",
            "peak_time": round(peak_time, 2),
        })

    # If we have enough RMS candidates, use them
    enough = all_moments or len(candidates) >= (top_n or 1) or not speech_fallback
    if enough and (candidates or not speech_fallback):
        return finalize_highlights(
            candidates, None if all_moments else top_n, overlap_threshold, score_threshold
        )

    # Priority 3: Speech-lexicon fallback (optional, requires faster-whisper or transcript)
    if speech_fallback:
        print("Attempting speech-lexicon fallback", file=sys.stderr)
        cfg = load_card_show_preset()
        cfg["clip_min"] = float(min_clip)
        cfg["clip_max"] = float(max_clip)
        lex_hits = detect_speech_lexicon_highlights(
            video_path, None, cfg["lexicon"], lexicon_extra or [], cfg,
            top_n=top_n, overlap_threshold=overlap_threshold,
            all_moments=all_moments, score_threshold=score_threshold,
            chunk_duration=chunk_duration,
        )
        if lex_hits:
            return lex_hits
        print("Speech-lexicon produced no hits, using RMS results", file=sys.stderr)

    return finalize_highlights(
        candidates, None if all_moments else top_n, overlap_threshold, score_threshold
    )


def detect_highlights_gaming_mode(
    video_path,
    chat_messages=None,
    markers=None,
    hud_events=None,
    signals=None,
    game="any",
    min_clip=None,
    max_clip=None,
    top_n=5,
    chat_lead=None,
    overlap_threshold=0.5,
    chunk_duration=None,
    all_moments=False,
    score_threshold=None,
    signals_path=None,
):
    """Gaming mode: fuse signals + markers + weighted chat + optional HUD events.

    Existing stream/default/card-show modes are unchanged. Spoilers / cutscenes are
    down-ranked and flagged for review when the game preset requests it.
    """
    sys.path.insert(0, str(HERE))
    from chat_scoring import analyze_chat_bursts, clamp_chat_lead
    from markers import boost_candidates
    from signals import build_signals, extract_signals, window_signal_score
    from hud_events import hud_boost_for_peak

    cfg = load_gaming_preset(game)
    min_clip = float(cfg["clip_min"] if min_clip is None else min_clip)
    max_clip = float(cfg["clip_max"] if max_clip is None else max_clip)
    threshold = cfg["score_threshold"] if score_threshold is None else float(score_threshold)
    lead = clamp_chat_lead(chat_lead if chat_lead is not None else cfg["chat_lead"],
                           default=cfg["chat_lead"])

    duration = probe_duration(video_path)
    hop = 5
    if chunk_duration and chunk_duration > 0:
        hop = max(5, min(int(chunk_duration), 30))

    print(
        f"Gaming mode: game={cfg['game']}, lead={lead}s, "
        f"clips={min_clip}-{max_clip}s, layout={cfg['layout']}",
        file=sys.stderr,
    )

    # Signals
    if signals is None:
        if signals_path and Path(signals_path).exists():
            signals = json.loads(Path(signals_path).read_text())
        else:
            try:
                signals = extract_signals(video_path, weights=cfg["signal_weights"])
            except Exception as exc:
                print(f"Warning: signal extract failed ({exc}); using empty signals",
                      file=sys.stderr)
                signals = build_signals([], [], [], [], [], [], [], [], cfg["signal_weights"])

    markers = markers or []
    hud_list = []
    if isinstance(hud_events, dict):
        hud_list = hud_events.get("events") or []
    elif isinstance(hud_events, list):
        hud_list = hud_events

    candidates = []

    # Chat-weighted peaks
    if chat_messages:
        window_starts = list(range(0, max(1, int(duration - max_clip + 1)), hop))
        chat_windows = analyze_chat_bursts(chat_messages, window_starts, max_clip)
        for window in chat_windows:
            if window["burst_score"] < threshold:
                continue
            peak = window["peak_time"]
            start = max(0, peak - lead)
            start = min(start, max(0, duration - min_clip))
            end = min(start + max_clip, duration)
            if end - start < min_clip:
                continue
            sig = window_signal_score(signals, start, end)
            score = 0.55 * float(window["burst_score"]) / 4.0 + 0.45 * float(sig["score"])
            candidates.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
                "score": round(score, 3),
                "hook": f"Gaming chat burst at {int(window['start'])}s",
                "reason": (
                    f"Chat users={window['unique_users']}, "
                    f"emote_w={window.get('mean_emote_weight', 0)}, "
                    f"signals={sig['score']}"
                ),
                "method": "gaming-chat",
                "peak_time": round(peak, 2),
                "game": cfg["game"],
                "needs_review": False,
            })

    # Signal-only peaks (always useful; fills gaps without chat)
    secs = signals.get("seconds") or []
    for i in range(0, max(1, int(duration - min_clip + 1)), hop):
        start = float(i)
        end = min(start + max_clip, duration)
        if end - start < min_clip:
            continue
        sig = window_signal_score(signals, start, end)
        if sig["score"] < threshold * 0.7:
            continue
        peak = sig["peak_t"]
        # Chaos vs tips length for GTA-style presets
        onset = float(sig.get("onset") or 0)
        motion = float(sig.get("motion") or 0)
        chaos = onset >= 0.35 or motion >= 0.35
        if chaos:
            clip_len = min(cfg["chaos_clip_max"], max(cfg["chaos_clip_min"], max_clip * 0.6))
        else:
            clip_len = min(cfg["tips_clip_max"], max(cfg["tips_clip_min"], min_clip * 1.5))
        clip_len = max(min_clip, min(max_clip, clip_len))
        snap_start = max(0.0, peak - lead)
        snap_end = min(duration, snap_start + clip_len)
        if snap_end - snap_start < min_clip:
            continue
        score = float(sig["score"])
        needs_review = False
        if sig["cutscene"] >= 0.5 or sig["letterbox"] >= 0.55:
            score *= (1.0 - cfg["cutscene_penalty"])
            needs_review = True
        candidates.append({
            "start": round(snap_start, 2),
            "end": round(snap_end, 2),
            "duration": round(snap_end - snap_start, 2),
            "score": round(score, 3),
            "hook": f"{'Chaos' if chaos else 'Moment'} at {int(peak)}s",
            "reason": (
                f"signals={sig['score']}, onset={onset}, motion={motion}"
                + ("; cutscene/letterbox flagged" if needs_review else "")
            ),
            "method": "gaming-signals",
            "peak_time": round(float(peak), 2),
            "game": cfg["game"],
            "needs_review": needs_review,
            "clip_kind": "chaos" if chaos else "tips",
        })

    # Marker boosts
    if markers:
        candidates = boost_candidates(
            candidates, markers,
            window=cfg["marker_window"], max_boost=cfg["marker_boost"],
        )

    # HUD boosts / spoiler downrank
    if hud_list:
        enriched = []
        for cand in candidates:
            peak = cand.get("peak_time", (cand["start"] + cand["end"]) / 2)
            boost, spoiler, nearby = hud_boost_for_peak(peak, hud_list)
            row = dict(cand)
            if spoiler and cfg.get("review_spoilers"):
                row["score"] = round(float(row["score"]) * (1.0 - cfg["spoiler_penalty"]), 4)
                row["needs_review"] = True
                row["spoiler"] = True
                row["reason"] = (row.get("reason") or "") + "; spoiler/cutscene HUD — review"
            elif boost > 0:
                row["score"] = round(float(row["score"]) + boost, 4)
                row["hud_events"] = [e.get("type") for e in nearby[:4]]
                row["reason"] = (row.get("reason") or "") + f"; hud+{boost:.2f}"
            enriched.append(row)
        candidates = enriched

    # Prefer priority-tagged moments lightly when reason matches
    for cand in candidates:
        reason_l = (cand.get("reason") or "").lower() + " " + (cand.get("hook") or "").lower()
        for pri in cfg.get("priorities") or []:
            if pri.replace("_", " ") in reason_l or pri.replace("_", "") in reason_l.replace(" ", ""):
                cand["score"] = round(float(cand["score"]) + 0.05, 4)

    return finalize_highlights(
        candidates, None if all_moments else top_n, overlap_threshold, threshold
    )


def detect_highlights_podcast_mode(
    video_path,
    words,
    min_clip=None,
    max_clip=None,
    top_n=5,
    all_moments=False,
    score_threshold=None,
    overlap_threshold=0.5,
    llm_rerank="none",
    asd="off",
    layout=None,
):
    """Podcast / interview mode: semantic arcs + hook scoring + mid-sentence guard.

    Optional active-speaker tracking attaches layout hints; never required.
    """
    sys.path.insert(0, str(HERE))
    from semantic_clips import (
        build_semantic_candidates,
        detect_dead_air,
        load_words as sem_load_words,
    )

    cfg = load_podcast_preset()
    min_clip = float(cfg["clip_min"] if min_clip is None else min_clip)
    max_clip = float(cfg["clip_max"] if max_clip is None else max_clip)
    threshold = cfg["score_threshold"] if score_threshold is None else float(score_threshold)
    llm_rerank = llm_rerank or cfg["llm_rerank"]
    layout = layout or cfg["layout"]

    words = sem_load_words(words)
    print(
        f"Podcast mode: clips={min_clip}-{max_clip}s, llm-rerank={llm_rerank}, "
        f"asd={asd}, layout={layout}",
        file=sys.stderr,
    )

    silence = []
    try:
        dead = detect_dead_air(video_path)
        silence = dead.get("intervals") or []
    except Exception as exc:
        print(f"Warning: dead-air detect skipped ({exc})", file=sys.stderr)

    limit = top_n if not all_moments else max(top_n * 5, 25)
    candidates = build_semantic_candidates(
        words,
        min_clip=min_clip,
        max_clip=max_clip,
        top_n=limit,
        llm_rerank_mode=llm_rerank,
        silence_intervals=silence,
    )
    for c in candidates:
        c["method"] = "podcast-semantic"
        c["layout"] = layout
        # Prefer peak near hook window start
        c["peak_time"] = round(c["start"] + min(2.0, c["duration"] * 0.15), 2)

    # Optional ASD layout hints (offline-safe)
    if asd and asd != "off":
        try:
            from active_speaker import track_active_speaker
            track = track_active_speaker(video_path, words=words, asd=asd)
            hints = (track.get("layout_hints") or {}).get(layout) or \
                (track.get("layout_hints") or {}).get("face")
            for c in candidates:
                c["asd_method"] = track.get("method")
                if hints:
                    c["layout_hints"] = {
                        k: hints[k] for k in (
                            "caption_anchor", "seam_y_frac", "crop_center", "active_speaker_crop"
                        ) if k in hints
                    }
        except Exception as exc:
            print(f"Warning: active-speaker skipped ({exc})", file=sys.stderr)

    return finalize_highlights(
        candidates, None if all_moments else top_n, overlap_threshold, threshold
    )


def detect_highlights_social_campaign_mode(
    video_path,
    words,
    brief=None,
    min_clip=None,
    max_clip=None,
    top_n=5,
    all_moments=False,
    score_threshold=None,
    overlap_threshold=0.5,
    llm_rerank="none",
):
    """Social-campaign mode: semantic candidates gated by campaign brief."""
    sys.path.insert(0, str(HERE))
    from campaign import moment_allowed, validate_brief

    cfg = load_social_campaign_preset()
    min_clip = float(cfg["clip_min"] if min_clip is None else min_clip)
    max_clip = float(cfg["clip_max"] if max_clip is None else max_clip)
    threshold = cfg["score_threshold"] if score_threshold is None else float(score_threshold)
    llm_rerank = llm_rerank or cfg["llm_rerank"]

    brief_doc = brief or {}
    if isinstance(brief, (str, Path)):
        brief_doc = json.loads(Path(brief).read_text())
    report = validate_brief(brief_doc) if brief_doc else {"ok": True, "normalized": {}, "errors": [], "warnings": ["no brief"]}
    if brief_doc and not report["ok"]:
        print(f"Campaign brief errors: {report['errors']}", file=sys.stderr)
        raise SystemExit("Invalid campaign brief")
    brief_n = report.get("normalized") or brief_doc

    print(
        f"Social-campaign mode: clips={min_clip}-{max_clip}s, "
        f"llm-rerank={llm_rerank}, brief_ok={report.get('ok')}",
        file=sys.stderr,
    )

    hits = detect_highlights_podcast_mode(
        video_path,
        words,
        min_clip=min_clip,
        max_clip=max_clip,
        top_n=top_n * 3 if not all_moments else top_n,
        all_moments=True,
        score_threshold=threshold * 0.85,
        overlap_threshold=overlap_threshold,
        llm_rerank=llm_rerank,
        asd="off",
        layout=cfg["layout"],
    )
    gated = []
    for h in hits:
        peak = float(h.get("peak_time", (h["start"] + h["end"]) / 2))
        gate = moment_allowed(peak, brief_n) if brief_n else {"allowed": True, "reason": "no_brief"}
        if not gate["allowed"]:
            continue
        row = dict(h)
        row["method"] = "social-campaign"
        row["brief_gate"] = gate["reason"]
        row["layout"] = cfg["layout"]
        gated.append(row)

    return finalize_highlights(
        gated, None if all_moments else top_n, overlap_threshold, threshold
    )


def finalize_highlights(candidates, top_n, overlap_threshold, score_threshold=None):
    """Sort, filter by score, deduplicate and return top N (or all) highlights."""
    # Sort by score
    candidates = [c for c in candidates if score_threshold is None or c.get("score", 0) >= score_threshold]
    candidates.sort(key=lambda x: x["score"], reverse=True)

    # Remove overlapping segments (keep higher scoring ones)
    final = []
    for cand in candidates:
        overlaps = False
        for selected in final:
            overlap_start = max(cand["start"], selected["start"])
            overlap_end = min(cand["end"], selected["end"])
            overlap_duration = max(0, overlap_end - overlap_start)

            min_duration = min(cand["duration"], selected["duration"])
            overlap_ratio = overlap_duration / min_duration if min_duration > 0 else 0

            if overlap_ratio > overlap_threshold:
                overlaps = True
                break

        if not overlaps:
            final.append(cand)
            if top_n is not None and len(final) >= top_n:
                break

    # Sort final results by start time for default/stream; card-show moments.json
    # keeps chronological order for review, with score preserved for ranking.
    final.sort(key=lambda x: x["start"])
    return final


def load_chat_messages(chat_path):
    """Load chat messages from JSON file.

    Supports formats:
    - [{"t": 10.5, "user": "name", "text": "message"}, ...]
    - [{"time": 10.5, "username": "name", "message": "text"}, ...]
    """
    data = json.loads(Path(chat_path).read_text())

    normalized = []
    for msg in data:
        # Normalize different formats
        time_val = msg.get("t") or msg.get("time") or msg.get("timestamp")
        user_val = msg.get("user") or msg.get("username") or msg.get("author")
        text_val = msg.get("text") or msg.get("message") or msg.get("content")

        if time_val is not None:
            normalized.append({
                "t": float(time_val),
                "user": str(user_val or "unknown"),
                "text": str(text_val or "")
            })

    return normalized


def parse_lexicon_extra(raw):
    if not raw:
        return []
    if Path(raw).exists():
        data = json.loads(Path(raw).read_text())
        if isinstance(data, list):
            return [str(x) for x in data]
        return [str(x) for x in (data.get("lexicon") or data.get("phrases") or [])]
    return [p.strip() for p in raw.split(",") if p.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["detect"], help="Action to perform")
    parser.add_argument("video", help="Input video file")
    parser.add_argument("--transcript", help="Word timings JSON (captions.py format)")
    parser.add_argument("--out", required=True, help="Output highlights JSON")
    parser.add_argument("--mode",
                       choices=["default", "stream", "card-show", "gaming", "podcast", "social-campaign"],
                       default="default",
                       help="Detection mode: default, stream, card-show, gaming, podcast, or social-campaign")
    parser.add_argument("--chat", help="Chat messages JSON for stream / gaming mode")
    parser.add_argument("--twitch-vod-chat", help="TwitchDownloaderCLI finished-VOD chat JSON")
    parser.add_argument("--speech-fallback", action="store_true",
                       help="Enable faster-whisper speech-lexicon fallback (stream mode)")
    parser.add_argument("--game", default="any",
                       choices=["gta", "fps", "battle-royale", "sports", "story", "any"],
                       help="Gaming preset (gaming mode)")
    parser.add_argument("--markers", help="Marker CSV / Twitch JSON / or markers.json")
    parser.add_argument("--chat-lead", type=float, default=None,
                       help="Seconds of lead-in before chat/signal peak (6-25; stream default 6)")
    parser.add_argument("--layout", default=None,
                       help="Preferred 9:16 layout name (recorded on gaming/podcast highlights)")
    parser.add_argument("--facecam-rect", default=None,
                       help="Manual facecam box x,y,w,h (passed through for clipping)")
    parser.add_argument("--signals", help="Precomputed signals.json (gaming mode)")
    parser.add_argument("--hud-events", help="Precomputed hud_events.json (gaming mode)")
    parser.add_argument("--brief", help="campaign_brief.json (social-campaign mode)")
    parser.add_argument("--llm-rerank", choices=["none", "ollama"], default="none",
                       help="Optional LLM re-rank (default none = $0 heuristic)")
    parser.add_argument("--asd", choices=["off", "lr-asd"], default="off",
                       help="Active-speaker detector (default off = lightweight heuristic path)")
    parser.add_argument("--min-clip", type=float, default=None,
                       help="Minimum clip duration in seconds")
    parser.add_argument("--max-clip", type=float, default=None,
                       help="Maximum clip duration in seconds")
    parser.add_argument("--top-n", type=int, default=5, help="Number of top highlights to extract")
    parser.add_argument("--all-moments", action="store_true",
                       help="Return every qualifying moment (ranked/deduped), ignoring --top-n cap")
    parser.add_argument("--score-threshold", type=float, default=None,
                       help="Minimum score to keep a moment (defaults vary by mode)")
    parser.add_argument("--chunk-duration", type=int, default=90,
                       help="Chunk / hop duration in seconds for stream and card-show modes")
    parser.add_argument("--lexicon-extra", default=None,
                       help="Comma-separated extra phrases, or path to a JSON list")
    parser.add_argument("--audio-weight", type=float, default=0.3,
                       help="Weight for audio energy in scoring (0-1, default mode only)")
    parser.add_argument("--overlap-threshold", type=float, default=0.5,
                       help="Maximum overlap ratio to keep both segments (0-1)")

    args = parser.parse_args()

    if args.action == "detect":
        print(f"Detecting highlights in {args.video}...", file=sys.stderr)
        print(f"Mode: {args.mode}", file=sys.stderr)
        extra = parse_lexicon_extra(args.lexicon_extra)

        if args.mode == "card-show":
            words = load_words(args.transcript) if args.transcript else None
            highlights = detect_highlights_card_show(
                args.video,
                words=words,
                top_n=args.top_n,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                overlap_threshold=args.overlap_threshold,
                chunk_duration=args.chunk_duration,
                lexicon_extra=extra,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
            )
        elif args.mode == "gaming":
            sys.path.insert(0, str(HERE))
            from chat_scoring import load_chat_messages_any, parse_twitch_vod_chat, clamp_chat_lead
            from markers import collect_markers, parse_marker_csv, parse_twitch_markers

            chat_messages = None
            if args.twitch_vod_chat:
                chat_messages = parse_twitch_vod_chat(args.twitch_vod_chat)
                print(f"Loaded {len(chat_messages)} Twitch VOD chat messages", file=sys.stderr)
            elif args.chat:
                chat_messages = load_chat_messages_any(args.chat)
                print(f"Loaded {len(chat_messages)} chat messages", file=sys.stderr)

            markers = []
            if args.markers:
                mp = Path(args.markers)
                if mp.suffix.lower() == ".csv":
                    markers = parse_marker_csv(mp)
                elif mp.suffix.lower() in (".json", ".markers"):
                    raw_m = json.loads(mp.read_text())
                    if isinstance(raw_m, list) and raw_m and "position_seconds" in (raw_m[0] or {}):
                        markers = parse_twitch_markers(mp)
                    elif isinstance(raw_m, dict) and ("markers" in raw_m or "data" in raw_m):
                        markers = parse_twitch_markers(mp)
                    else:
                        markers = raw_m if isinstance(raw_m, list) else raw_m.get("markers") or []
                else:
                    markers = collect_markers(csv_path=str(mp))
            # Also pull OBS chapters + spoken cues when transcript given
            markers = collect_markers(
                video_path=args.video,
                transcript_path=args.transcript,
            ) + list(markers)

            hud_doc = None
            if args.hud_events and Path(args.hud_events).exists():
                hud_doc = json.loads(Path(args.hud_events).read_text())

            lead = clamp_chat_lead(args.chat_lead) if args.chat_lead is not None else None
            highlights = detect_highlights_gaming_mode(
                args.video,
                chat_messages=chat_messages,
                markers=markers,
                hud_events=hud_doc,
                game=args.game,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                chat_lead=lead,
                overlap_threshold=args.overlap_threshold,
                chunk_duration=args.chunk_duration,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                signals_path=args.signals,
            )
            if args.layout:
                for h in highlights:
                    h["layout"] = args.layout
            if args.facecam_rect:
                for h in highlights:
                    h["facecam_rect"] = args.facecam_rect
        elif args.mode == "podcast":
            if not args.transcript:
                print("Error: --transcript required for podcast mode", file=sys.stderr)
                sys.exit(1)
            words = load_words(args.transcript)
            if not words:
                print(f"Error: No words found in {args.transcript}", file=sys.stderr)
                sys.exit(1)
            highlights = detect_highlights_podcast_mode(
                args.video,
                words,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                overlap_threshold=args.overlap_threshold,
                llm_rerank=args.llm_rerank,
                asd=args.asd,
                layout=args.layout,
            )
        elif args.mode == "social-campaign":
            if not args.transcript:
                print("Error: --transcript required for social-campaign mode", file=sys.stderr)
                sys.exit(1)
            words = load_words(args.transcript)
            if not words:
                print(f"Error: No words found in {args.transcript}", file=sys.stderr)
                sys.exit(1)
            brief = None
            if args.brief:
                brief = json.loads(Path(args.brief).read_text())
            highlights = detect_highlights_social_campaign_mode(
                args.video,
                words,
                brief=brief,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                overlap_threshold=args.overlap_threshold,
                llm_rerank=args.llm_rerank,
            )
        elif args.mode == "stream":
            # Stream mode: chat bursts > RMS > speech-lexicon
            # Keep hardcoded 6s lead-in inside detect_highlights_stream_mode for BC.
            # Optional --chat-lead is applied only when explicitly provided.
            chat_messages = None
            if args.twitch_vod_chat:
                sys.path.insert(0, str(HERE))
                from chat_scoring import parse_twitch_vod_chat
                chat_messages = parse_twitch_vod_chat(args.twitch_vod_chat)
                print(f"Loaded {len(chat_messages)} Twitch VOD chat messages", file=sys.stderr)
            elif args.chat:
                try:
                    sys.path.insert(0, str(HERE))
                    from chat_scoring import load_chat_messages_any
                    chat_messages = load_chat_messages_any(args.chat)
                except Exception:
                    chat_messages = load_chat_messages(args.chat)
                print(f"Loaded {len(chat_messages)} chat messages", file=sys.stderr)

            min_clip = 10 if args.min_clip is None else args.min_clip
            max_clip = 60 if args.max_clip is None else args.max_clip
            threshold = 0.4 if args.score_threshold is None else args.score_threshold

            highlights = detect_highlights_stream_mode(
                args.video,
                chat_messages,
                min_clip=min_clip,
                max_clip=max_clip,
                top_n=args.top_n,
                speech_fallback=args.speech_fallback,
                overlap_threshold=args.overlap_threshold,
                chunk_duration=args.chunk_duration,
                all_moments=args.all_moments,
                score_threshold=threshold,
                lexicon_extra=extra,
                chat_lead=args.chat_lead,
            )
        else:
            # Default mode: transcript-based
            if not args.transcript:
                print("Error: --transcript required for default mode", file=sys.stderr)
                sys.exit(1)

            words = load_words(args.transcript)
            if not words:
                print(f"Error: No words found in {args.transcript}", file=sys.stderr)
                sys.exit(1)

            print(f"Loaded {len(words)} words from transcript", file=sys.stderr)

            min_clip = 10 if args.min_clip is None else args.min_clip
            max_clip = 60 if args.max_clip is None else args.max_clip

            highlights = detect_highlights(
                args.video, words,
                min_clip=min_clip,
                max_clip=max_clip,
                top_n=None if args.all_moments else args.top_n,
                audio_weight=args.audio_weight,
                overlap_threshold=args.overlap_threshold
            )
            if args.score_threshold is not None:
                highlights = [h for h in highlights if h.get("score", 0) >= args.score_threshold]

        Path(args.out).write_text(json.dumps(highlights, indent=2))
        print(f"Found {len(highlights)} highlights, saved to {args.out}", file=sys.stderr)

        # Print summary
        for i, h in enumerate(highlights, 1):
            cues = h.get("matched_cues") or []
            cue_bit = f" cues={cues[:3]}" if cues else ""
            print(f"{i}. [{h['start']:.1f}s - {h['end']:.1f}s] "
                  f"score={h['score']:.2f} \"{h['hook']}\"{cue_bit}", file=sys.stderr)


if __name__ == "__main__":
    main()
