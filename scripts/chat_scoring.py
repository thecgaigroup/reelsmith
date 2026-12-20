#!/usr/bin/env python3
"""Chat activity analysis for stream highlight detection.

Uses rolling z-score spike detection over a trailing baseline to find engagement bursts.
Designed to resist spam by requiring diverse participation.

v5.13.0 additions:
  - Per-emote / keyword weight table (KEKW, OMEGALUL, LULW, PogChamp/POG, CLIP IT, W, !clip)
  - Configurable chat lead-in helper (6–25s; default 6 keeps stream-highlights BC)
  - TwitchDownloaderCLI finished-VOD chat JSON parser (supports emotes fields)
"""
import json
import math
import re
from pathlib import Path


# Engagement keywords: reactions, clip requests, excitement
ENGAGEMENT_KEYWORDS = {
    "clip", "wow", "omg", "lol", "nice", "hype", "epic", "insane", "crazy"
}

# Twitch emote patterns (case-insensitive substring match) — legacy detector
EMOTE_PATTERNS = ["pog", "kek", "monka", "pepe", "lul"]

# Emoji reactions
REACTION_EMOJI = re.compile(r"[😂🤣💀😱😮🔥👏]")

# Per-emote / keyword weights for gaming + stream scoring (case-insensitive).
# Higher = stronger highlight affinity contribution per matching message.
EMOTE_WEIGHTS = {
    "kekw": 1.4,
    "omegalul": 1.35,
    "lulw": 1.2,
    "lul": 1.0,
    "pogchamp": 1.5,
    "pog": 1.35,
    "poggers": 1.35,
    "clip it": 1.6,
    "clipit": 1.6,
    "!clip": 1.55,
    "w": 1.1,
    "ez": 0.9,
    "gg": 0.8,
    "f": 0.7,
}

# Default lead-in used by stream-highlights (backward compatible).
DEFAULT_CHAT_LEAD = 6.0
CHAT_LEAD_MIN = 6.0
CHAT_LEAD_MAX = 25.0


def clamp_chat_lead(seconds, default=DEFAULT_CHAT_LEAD) -> float:
    """Clamp --chat-lead into [6, 25]; None/invalid → default (6 for BC)."""
    if seconds is None:
        return float(default)
    try:
        val = float(seconds)
    except (TypeError, ValueError):
        return float(default)
    return max(CHAT_LEAD_MIN, min(CHAT_LEAD_MAX, val))


def emote_weight_for_text(text: str) -> float:
    """Return the strongest matching emote/keyword weight for a message (0 if none)."""
    if not text:
        return 0.0
    lower = text.lower()
    # Prefer longer keys first so "clip it" wins over bare tokens
    best = 0.0
    for key, weight in sorted(EMOTE_WEIGHTS.items(), key=lambda kv: len(kv[0]), reverse=True):
        if key == "w":
            # Whole-word W only (avoid matching inside "wow", "when", …)
            if re.search(r"(?:^|\s)w(?:\s|$|[!?.])", lower):
                best = max(best, weight)
            continue
        if key in lower:
            best = max(best, weight)
    return best


def is_excited_message(text: str) -> bool:
    """True when a message looks excited (keywords, weighted emotes, or reaction emoji)."""
    if has_engagement_markers(text):
        return True
    return emote_weight_for_text(text) > 0.0


def has_engagement_markers(text):
    """Check if message contains engagement markers (keywords, emotes, emojis)."""
    lower = text.lower()

    # Keywords
    if any(kw in lower for kw in ENGAGEMENT_KEYWORDS):
        return True

    # Emotes
    if any(emote in lower for emote in EMOTE_PATTERNS):
        return True

    # Weighted table
    if emote_weight_for_text(text) > 0:
        return True

    # Emojis
    if REACTION_EMOJI.search(text):
        return True

    return False


def message_engagement_score(text) -> float:
    """Per-message engagement contribution (0..~1.6)."""
    if not text:
        return 0.0
    base = 0.35 if has_engagement_markers(text) else 0.0
    return max(base, emote_weight_for_text(text))


def analyze_chat_bursts(messages, window_starts, window_duration):
    """Detect chat engagement bursts using rolling z-score spike analysis.

    Approach:
    - Compute message rate (unique chatters per window)
    - Use trailing 3-window baseline to detect spikes via z-score
    - Require minimum diversity (chatter-to-message ratio)
    - Boost score for engagement markers / weighted emotes

    Args:
        messages: List of dicts with t (timestamp), user, text keys
        window_starts: Start times to analyze (seconds)
        window_duration: Window size in seconds

    Returns:
        List of dicts with start, burst_score, peak_time, stats
    """
    # Step 1: Compute per-window metrics
    window_metrics = []

    for start in window_starts:
        end = start + window_duration

        # Filter messages in window
        window_msgs = [m for m in messages if start <= float(m.get("t", -1)) < end]

        # Group by user, track unique messages per user
        user_texts = {}
        engagement_count = 0
        engagement_weight_sum = 0.0
        sub_buckets = {}  # 10-second sub-buckets for peak detection

        for msg in window_msgs:
            user = str(msg.get("user", "")).strip() or "anon"
            text = str(msg.get("text", "")).strip()

            if not text:
                continue

            # Track unique messages per user (spam resistance)
            user_texts.setdefault(user, set()).add(text.lower())

            # Count engagement markers + weights
            weight = message_engagement_score(text)
            # Also fold in structured emotes from TwitchDownloaderCLI if present
            for em in msg.get("emotes") or []:
                name = ""
                if isinstance(em, dict):
                    name = str(em.get("name") or em.get("code") or em.get("id") or "")
                else:
                    name = str(em)
                weight = max(weight, emote_weight_for_text(name))

            if weight > 0 or has_engagement_markers(text):
                engagement_count += 1
            engagement_weight_sum += weight

            # Sub-buckets (10s intervals) for peak timing
            bucket = int((float(msg["t"]) - start) / 10.0)
            sub_buckets.setdefault(bucket, set()).add(user)

        unique_users = len(user_texts)
        total_messages = len(window_msgs)

        # Diversity ratio: unique users / total messages
        diversity = unique_users / max(1, total_messages)

        # Engagement density: messages with engagement markers / total
        engagement_density = engagement_count / max(1, total_messages)
        # Mean weight among messages (0 if empty)
        mean_emote_weight = engagement_weight_sum / max(1, total_messages)

        # Find peak sub-bucket for timing
        if sub_buckets:
            peak_bucket = max(sub_buckets.items(), key=lambda x: len(x[1]))[0]
            peak_time = start + peak_bucket * 10.0 + 5.0  # Middle of 10s bucket
        else:
            peak_time = start + window_duration / 2

        window_metrics.append({
            "start": float(start),
            "unique_users": unique_users,
            "total_messages": total_messages,
            "diversity": diversity,
            "engagement_density": engagement_density,
            "mean_emote_weight": round(mean_emote_weight, 3),
            "peak_time": float(peak_time),
            "burst_score": 0.0  # Computed in step 2
        })

    # Step 2: Compute rolling z-score for spike detection
    baseline_size = 3  # Previous 3 windows as baseline

    for i, metrics in enumerate(window_metrics):
        baseline_start = max(0, i - baseline_size)
        baseline_windows = window_metrics[baseline_start:i]

        if not baseline_windows:
            z_score = 0.0
        else:
            baseline_users = [w["unique_users"] for w in baseline_windows]
            mean = sum(baseline_users) / len(baseline_users)

            if len(baseline_users) > 1:
                variance = sum((x - mean) ** 2 for x in baseline_users) / (len(baseline_users) - 1)
                stddev = math.sqrt(variance)
            else:
                stddev = 1.0

            stddev = max(0.5, stddev)
            z_score = (metrics["unique_users"] - mean) / stddev
            z_score = max(0.0, z_score)

        spike_component = min(2.0, z_score * 1.0)
        diversity_component = min(1.0, metrics["diversity"] / 0.3) * 1.5
        engagement_component = min(0.8, metrics["engagement_density"] / 0.2) * 0.8
        # Weighted emote bonus (0-0.6): mean weight 1.0 → full bonus
        emote_component = min(0.6, metrics["mean_emote_weight"] / 1.0 * 0.6)

        burst_score = spike_component + diversity_component + engagement_component + emote_component
        metrics["burst_score"] = round(min(4.0, burst_score), 2)

    return window_metrics


def summarize_chat_activity(messages, start_time, duration):
    """Summarize chat activity for a single time window.

    Args:
        messages: List of chat messages
        start_time: Window start time in seconds
        duration: Window duration in seconds

    Returns:
        Dict with total_messages, unique_users, excited_users
    """
    end_time = start_time + duration
    window_msgs = [
        m for m in messages
        if start_time <= float(m.get("t", -1)) < end_time
    ]

    user_messages = {}
    for msg in window_msgs:
        user = str(msg.get("user", "")).strip() or "anon"
        text = str(msg.get("text", "")).strip()
        if text:
            user_messages.setdefault(user, set()).add(text.lower())

    excited_users = sum(
        1 for user, texts in user_messages.items()
        if any(is_excited_message(text) for text in texts)
    )

    return {
        "total_messages": len(window_msgs),
        "unique_users": len(user_messages),
        "excited_users": excited_users
    }


def _parse_twitch_time(value) -> float | None:
    """Parse TwitchDownloaderCLI time fields into seconds from VOD start."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Heuristic: large values are milliseconds
        v = float(value)
        if v > 10_000:
            return v / 1000.0
        return v
    text = str(value).strip()
    if not text:
        return None
    # ContentOffsetSeconds style already numeric string
    if re.fullmatch(r"[+-]?\d+(\.\d+)?", text):
        return float(text)
    # hh:mm:ss(.ms) time-into-VOD
    parts = text.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        # ISO timestamp — not relative; skip
        return None
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return None


def _extract_emotes_field(msg: dict) -> list:
    """Normalize emotes from TwitchDownloaderCLI / IRC-like structures."""
    emotes = msg.get("emotes")
    if emotes is None:
        emotes = (msg.get("message") or {}).get("emotes") if isinstance(msg.get("message"), dict) else None
    out = []
    if isinstance(emotes, list):
        for e in emotes:
            if isinstance(e, dict):
                out.append({
                    "name": e.get("name") or e.get("code") or e.get("id") or "",
                    "id": e.get("id"),
                })
            else:
                out.append({"name": str(e)})
    elif isinstance(emotes, dict):
        # Sometimes { "PogChamp": [ {start,end}, ... ] }
        for name in emotes.keys():
            out.append({"name": str(name)})
    return out


def parse_twitch_vod_chat(path) -> list[dict]:
    """Parse TwitchDownloaderCLI finished-VOD chat JSON into normalized messages.

    Supports common shapes:
      - {"comments": [ {"content_offset_seconds": 12.3, "commenter": {"display_name": ...},
                        "message": {"body": "...", "emotes": [...]}}, ...]}
      - {"comments": [ {"contentOffsetSeconds": ..., "message": "...", "emotes": [...]}, ...]}
      - Flat list of comment objects
      - Already-normalized [{"t","user","text"}] (pass-through)

    Returns list of {"t", "user", "text", "emotes": [{"name", ...}, ...]}.
    """
    data = json.loads(Path(path).read_text())
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = (
            data.get("comments")
            or data.get("chat")
            or data.get("messages")
            or data.get("Comments")
            or []
        )

    normalized = []
    for msg in items or []:
        if not isinstance(msg, dict):
            continue
        # Pass-through for already-normalized rows
        if "t" in msg and ("text" in msg or "message" in msg):
            text = str(msg.get("text") or msg.get("message") or "")
            normalized.append({
                "t": float(msg["t"]),
                "user": str(msg.get("user") or msg.get("username") or "unknown"),
                "text": text,
                "emotes": _extract_emotes_field(msg),
            })
            continue

        t = (
            msg.get("content_offset_seconds")
            or msg.get("contentOffsetSeconds")
            or msg.get("ContentOffsetSeconds")
            or msg.get("t")
            or msg.get("time")
            or msg.get("timestamp")
        )
        # Nested message body
        body = msg.get("message")
        text = ""
        emotes = []
        if isinstance(body, dict):
            text = str(body.get("body") or body.get("text") or body.get("fragments") or "")
            if isinstance(body.get("fragments"), list) and not text:
                bits = []
                for frag in body["fragments"]:
                    if isinstance(frag, dict):
                        bits.append(str(frag.get("text") or ""))
                        if frag.get("emoticon") or frag.get("emote"):
                            em = frag.get("emoticon") or frag.get("emote") or {}
                            emotes.append({
                                "name": em.get("emoticon_id") or em.get("name") or em.get("id") or ""
                            })
                text = "".join(bits)
            emotes = emotes or _extract_emotes_field(body) or _extract_emotes_field(msg)
        elif body is not None:
            text = str(body)
            emotes = _extract_emotes_field(msg)
        else:
            text = str(msg.get("text") or msg.get("body") or msg.get("content") or "")
            emotes = _extract_emotes_field(msg)

        commenter = msg.get("commenter") or msg.get("Commenter") or {}
        if isinstance(commenter, dict):
            user = (
                commenter.get("display_name")
                or commenter.get("displayName")
                or commenter.get("name")
                or commenter.get("login")
                or "unknown"
            )
        else:
            user = msg.get("user") or msg.get("username") or msg.get("author") or "unknown"

        ts = _parse_twitch_time(t)
        if ts is None:
            continue
        normalized.append({
            "t": float(ts),
            "user": str(user),
            "text": text,
            "emotes": emotes,
        })
    return normalized


def load_chat_messages_any(path) -> list[dict]:
    """Load either simple chat.json or TwitchDownloaderCLI VOD chat JSON."""
    path = Path(path)
    data = json.loads(path.read_text())
    # Heuristic: TwitchDownloaderCLI uses "comments"
    if isinstance(data, dict) and (
        "comments" in data or "Comments" in data or "video" in data
    ):
        return parse_twitch_vod_chat(path)
    if isinstance(data, list) and data and isinstance(data[0], dict):
        sample = data[0]
        if any(k in sample for k in (
            "content_offset_seconds", "contentOffsetSeconds", "commenter", "Commenter"
        )):
            return parse_twitch_vod_chat(path)
    # Simple format
    items = data if isinstance(data, list) else (
        data.get("messages") or data.get("chat") or []
    )
    out = []
    for msg in items or []:
        time_val = msg.get("t") or msg.get("time") or msg.get("timestamp")
        user_val = msg.get("user") or msg.get("username") or msg.get("author")
        text_val = msg.get("text") or msg.get("message") or msg.get("content")
        if time_val is not None:
            out.append({
                "t": float(time_val),
                "user": str(user_val or "unknown"),
                "text": str(text_val or ""),
                "emotes": _extract_emotes_field(msg),
            })
    return out
