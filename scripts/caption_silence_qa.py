#!/usr/bin/env python3
"""Caption-vs-silence QA and offline review.html timeline (technique harvest).

Cross-checks SubRip cues against FFmpeg silencedetect intervals so captions that
sit over dead air can be reviewed before upload. Optionally writes a
self-contained offline `review.html` with a clickable cue/silence timeline.

  python3 caption_silence_qa.py VIDEO captions.srt [--silence-db -35] [--min-silence 0.5]
      [--min-overlap 0.5] [--report review.html] [--include-captions] [--json] [--compact-json]

Requires FFmpeg + ffprobe. Stdlib only.

Technique harvest (MIT, ab069/shorts-upload-checker) — concepts restated here;
upstream is not vendored. See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path

TIME = r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})"
CUE = re.compile(r"^" + TIME + r"\s*-->\s*" + TIME + r"(?:\s+.+)?$")
SILENCE_START = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
SILENCE_END = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")

DEFAULT_SILENCE_DB = -35.0
DEFAULT_MIN_SILENCE = 0.5
DEFAULT_MIN_OVERLAP = 0.5


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def parse_srt_cues(content: str):
    """Return list of {number, start, end, text} for each SubRip block."""
    cues = []
    blocks = re.split(r"\n[ \t]*\n", content.strip())
    for i, block in enumerate(blocks, 1):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            raise ValueError(f"SRT block {i} needs a cue number, timing line, and text.")
        number = lines[0].strip()
        if not number.isascii() or not number.isdigit():
            raise ValueError(f"SRT block {i} cue number is invalid: {number!r}")
        timing = CUE.fullmatch(lines[1].strip())
        if not timing:
            raise ValueError(f"SRT cue {number} has an invalid timing line.")

        def seconds(parts):
            h, m, s, ms = map(int, parts)
            return h * 3600 + m * 60 + s + ms / 1000.0

        start = seconds(timing.groups()[:4])
        end = seconds(timing.groups()[4:])
        if end <= start:
            raise ValueError(f"SRT cue {number} must end after it starts.")
        text = " ".join(line.strip() for line in lines[2:])
        cues.append({"number": number, "start": start, "end": end, "text": text})
    return cues


def parse_silence_intervals(log_text: str, duration=None):
    """Parse FFmpeg silencedetect log into merged (start, end) pairs."""
    raw = []
    open_start = None
    for line in log_text.splitlines():
        sm = SILENCE_START.search(line)
        if sm:
            open_start = max(0.0, float(sm.group(1)))
        em = SILENCE_END.search(line)
        if em and open_start is not None:
            end = float(em.group(1))
            if duration is not None:
                end = min(end, float(duration))
            if end > open_start:
                raw.append((open_start, end))
            open_start = None
    if open_start is not None and duration is not None and float(duration) > open_start:
        raw.append((open_start, float(duration)))
    if not raw:
        return []
    raw.sort()
    merged = [raw[0]]
    for start, end in raw[1:]:
        ps, pe = merged[-1]
        if start <= pe:
            merged[-1] = (ps, max(pe, end))
        else:
            merged.append((start, end))
    return merged


def find_silent_cues(cues, silence_intervals, min_overlap=DEFAULT_MIN_OVERLAP):
    """Return review warnings for caption cues overlapping silent intervals."""
    warnings = []
    for cue in cues:
        cue_start, cue_end = cue["start"], cue["end"]
        cue_duration = cue_end - cue_start
        overlaps = []
        total = 0.0
        for s_start, s_end in silence_intervals:
            if s_end <= cue_start:
                continue
            if s_start >= cue_end:
                break
            o_start = max(cue_start, s_start)
            o_end = min(cue_end, s_end)
            if o_end > o_start:
                overlaps.append((o_start, o_end))
                total += o_end - o_start
        if total >= min_overlap:
            ratio = (total / cue_duration) if cue_duration > 0 else 0.0
            warnings.append({
                "code": "caption_overlaps_silence",
                "severity": "review",
                "cue": cue["number"],
                "cue_start": round(cue_start, 3),
                "cue_end": round(cue_end, 3),
                "silence_start": round(overlaps[0][0], 3),
                "silence_end": round(overlaps[-1][1], 3),
                "overlap_seconds": round(total, 3),
                "overlap_ratio": round(ratio, 3),
                "message": (
                    f"Review · Cue {cue['number']} ({cue_start:.2f}s–{cue_end:.2f}s) "
                    f"overlaps silence for {total:.2f}s "
                    f"({overlaps[0][0]:.2f}s–{overlaps[-1][1]:.2f}s)."
                ),
            })
    return warnings


def detect_silence(video, duration, silence_db=DEFAULT_SILENCE_DB,
                   min_silence=DEFAULT_MIN_SILENCE, ffmpeg="ffmpeg"):
    """Run local FFmpeg silencedetect; return merged (start, end) intervals."""
    af = f"silencedetect=noise={silence_db}dB:d={min_silence}"
    r = _sh([ffmpeg, "-hide_banner", "-nostats", "-i", str(video), "-af", af, "-f", "null", "-"],
            timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg silencedetect failed: {(r.stderr or '')[:300]}")
    return parse_silence_intervals(r.stderr or "", duration=duration)


def probe_duration(video, ffprobe="ffprobe"):
    r = _sh([ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "json", str(video)], timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(r.stderr or '')[:200]}")
    js = json.loads(r.stdout or "{}")
    dur = float((js.get("format") or {}).get("duration") or 0)
    if dur <= 0:
        raise RuntimeError("No positive duration reported.")
    return dur


def has_audio_stream(video, ffprobe="ffprobe"):
    r = _sh([ffprobe, "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "json", str(video)], timeout=30)
    if r.returncode != 0:
        return False
    js = json.loads(r.stdout or "{}")
    return bool(js.get("streams"))


def render_html_report(report, cues, caption_map=None):
    """Self-contained offline HTML timeline (no media embedded)."""
    status = report.get("status", "pass")
    duration = float(report.get("duration_seconds") or 0.0)
    safe_duration = duration if duration > 0 else 1.0
    issues = report.get("issues") or []
    warnings = report.get("warnings") or []
    silences = report.get("silence_intervals") or []
    badge = {"pass": "#16a34a", "review": "#d97706", "fail": "#dc2626"}.get(status, "#475569")

    silence_bars = []
    for seg in silences:
        left = max(0.0, min(100.0, (float(seg["start"]) / safe_duration) * 100.0))
        width = max(0.8, min(100.0 - left, (float(seg["duration"]) / safe_duration) * 100.0))
        label = html.escape(f"Silence {seg['start']:.2f}s–{seg['end']:.2f}s", quote=True)
        silence_bars.append(
            f'<button class="seg seg-silence" style="left:{left:.2f}%;width:{width:.2f}%" '
            f'data-seek="{seg["start"]:.3f}" title="{label}" aria-label="{label}"></button>'
        )

    flagged = {w["cue"] for w in warnings}
    cue_bars = []
    for cue in cues:
        s_val, e_val = float(cue["start"]), float(cue["end"])
        left = max(0.0, min(100.0, (s_val / safe_duration) * 100.0))
        width = max(0.8, min(100.0 - left, ((e_val - s_val) / safe_duration) * 100.0))
        cls = "seg seg-warn" if cue["number"] in flagged else "seg seg-cue"
        label = html.escape(f"Cue {cue['number']}: {s_val:.2f}s–{e_val:.2f}s", quote=True)
        cue_bars.append(
            f'<button class="{cls}" style="left:{left:.2f}%;width:{width:.2f}%" '
            f'data-seek="{s_val:.3f}" title="{label}" aria-label="{label}"></button>'
        )

    issue_items = "".join(
        f'<li class="item item-fail">{html.escape(item["message"])}</li>' for item in issues
    ) or '<li class="muted">No hard preflight errors.</li>'

    warning_items = []
    for w in warnings:
        seek = float(w["silence_start"])
        cap_html = ""
        if caption_map and w["cue"] in caption_map:
            cap_html = f'<div class="cap-text">“{html.escape(caption_map[w["cue"]])}”</div>'
        warning_items.append(
            f'<li class="item item-warn">'
            f'<div class="item-row"><span>{html.escape(w["message"])}</span>'
            f'<button class="jump" data-seek="{seek:.3f}">Jump to {seek:.2f}s</button></div>'
            f'{cap_html}</li>'
        )
    warning_html = "".join(warning_items) or '<li class="muted">No silence-overlap warnings.</li>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reelsmith · Caption/Silence Review</title>
<style>
  :root {{ color-scheme: dark; --bg:#0f172a; --card:#1e293b; --text:#f8fafc; --muted:#94a3b8; --border:#334155; }}
  body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  main {{ max-width:860px; margin:2rem auto; padding:0 1rem 3rem; }}
  header {{ display:flex; align-items:center; justify-content:space-between; gap:1rem; flex-wrap:wrap; margin-bottom:1.5rem; }}
  .badge {{ background:{badge}; color:#fff; font-weight:700; padding:.3rem .8rem; border-radius:999px; text-transform:uppercase; font-size:.85rem; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:1.25rem; margin-bottom:1.25rem; }}
  .meta {{ display:flex; gap:1.5rem; flex-wrap:wrap; color:var(--muted); font-size:.92rem; }}
  .timeline {{ position:relative; height:36px; background:#0b1220; border:1px solid var(--border); border-radius:8px; margin:.75rem 0; overflow:hidden; }}
  .seg {{ position:absolute; border:0; padding:0; cursor:pointer; border-radius:3px; }}
  .seg-cue {{ top:4px; height:12px; background:#38bdf8; opacity:.65; }}
  .seg-warn {{ top:4px; height:12px; background:#f59e0b; }}
  .seg-silence {{ bottom:4px; height:12px; background:#ef4444; opacity:.85; }}
  ul {{ list-style:none; padding:0; margin:.5rem 0 0; display:flex; flex-direction:column; gap:.6rem; }}
  .item {{ padding:.75rem .9rem; border-radius:8px; border:1px solid var(--border); background:#0b1220; }}
  .item-fail {{ border-left:4px solid #dc2626; }}
  .item-warn {{ border-left:4px solid #f59e0b; }}
  .item-row {{ display:flex; justify-content:space-between; align-items:center; gap:.75rem; flex-wrap:wrap; }}
  .jump {{ background:#2563eb; color:#fff; border:0; border-radius:6px; padding:.35rem .7rem; font-size:.85rem; cursor:pointer; font-weight:600; }}
  .cap-text {{ margin-top:.4rem; color:var(--muted); font-size:.9rem; }}
  .muted {{ color:var(--muted); font-size:.92rem; }}
  video {{ width:100%; max-height:420px; background:#000; border-radius:8px; margin-top:.75rem; display:none; }}
  .picker {{ display:flex; align-items:center; gap:.75rem; flex-wrap:wrap; }}
</style>
</head>
<body>
<main>
  <header>
    <div>
      <h1 style="margin:0;font-size:1.35rem;">Reelsmith · Caption / Silence Review</h1>
      <div class="meta">
        <span>Duration: {duration:.2f}s</span>
        <span>Captions: {int(report.get("cues") or 0)} cue(s)</span>
      </div>
    </div>
    <span class="badge">{html.escape(status)}</span>
  </header>
  <section class="card">
    <h2 style="margin:0 0 .5rem;font-size:1.05rem;">Local Preview (Optional · Stays on Device)</h2>
    <div class="picker">
      <input type="file" id="clipPicker" accept="video/mp4,video/*">
      <span id="playerStatus" class="muted">Select your local MP4 to jump to flagged timestamps.</span>
    </div>
    <video id="preview" controls playsinline></video>
  </section>
  <section class="card">
    <h2 style="margin:0 0 .25rem;font-size:1.05rem;">Timeline (0.00s – {duration:.2f}s)</h2>
    <div class="muted">Top: captions (blue ok, amber overlaps silence). Bottom: silence (red). Click to seek.</div>
    <div class="timeline">{"".join(cue_bars)}{"".join(silence_bars)}</div>
  </section>
  <section class="card">
    <h2 style="margin:0 0 .25rem;font-size:1.05rem;">Review Warnings</h2>
    <ul>{warning_html}</ul>
    <p class="muted" style="margin:.75rem 0 0;">Silence detection cannot judge deliberate pauses or speech under music. Listen before uploading.</p>
  </section>
  <section class="card">
    <h2 style="margin:0 0 .25rem;font-size:1.05rem;">Preflight Issues</h2>
    <ul>{issue_items}</ul>
  </section>
</main>
<script>
(() => {{
  const picker = document.getElementById("clipPicker");
  const video = document.getElementById("preview");
  const statusEl = document.getElementById("playerStatus");
  let activeUrl = null;
  picker.addEventListener("change", () => {{
    const file = picker.files && picker.files[0];
    if (!file) return;
    if (activeUrl) URL.revokeObjectURL(activeUrl);
    activeUrl = URL.createObjectURL(file);
    video.src = activeUrl;
    video.style.display = "block";
    statusEl.textContent = "Loaded locally. Click any timestamp to jump.";
  }});
  document.addEventListener("click", (ev) => {{
    const btn = ev.target.closest("[data-seek]");
    if (!btn) return;
    const t = parseFloat(btn.getAttribute("data-seek"));
    if (!Number.isFinite(t)) return;
    if (!video.src) {{
      statusEl.textContent = "Load your local MP4 above first to jump to " + t.toFixed(2) + "s.";
      return;
    }}
    video.currentTime = t;
    video.play().catch(() => {{}});
  }});
}})();
</script>
</body>
</html>
"""


def compact_report(report):
    """Machine-readable subset for CI / agents."""
    return {
        "status": report.get("status"),
        "duration_seconds": report.get("duration_seconds"),
        "cues": report.get("cues"),
        "warning_count": len(report.get("warnings") or []),
        "issue_count": len(report.get("issues") or []),
        "warnings": [
            {"code": w.get("code"), "cue": w.get("cue"),
             "overlap_seconds": w.get("overlap_seconds"),
             "cue_start": w.get("cue_start"), "cue_end": w.get("cue_end")}
            for w in (report.get("warnings") or [])
        ],
        "issues": [{"code": i.get("code"), "message": i.get("message")}
                   for i in (report.get("issues") or [])],
    }


def analyze(video, srt_path, silence_db=DEFAULT_SILENCE_DB, min_silence=DEFAULT_MIN_SILENCE,
            min_overlap=DEFAULT_MIN_OVERLAP, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Full caption-vs-silence analysis. Returns report dict + cue list."""
    video = Path(video)
    srt_path = Path(srt_path)
    srt_text = srt_path.read_text(encoding="utf-8-sig")
    cues = parse_srt_cues(srt_text)
    duration = probe_duration(video, ffprobe=ffprobe)
    issues = []
    if not has_audio_stream(video, ffprobe=ffprobe):
        issues.append({"code": "missing_audio", "message": "The file has no audio stream."})
    for cue in cues:
        if cue["end"] - duration > 0.001:
            issues.append({
                "code": "caption_past_end",
                "message": f"Cue {cue['number']} ends at {cue['end']:.3f}s; video ends at {duration:.3f}s.",
            })
    warnings = []
    intervals = []
    if not issues or all(i["code"] != "missing_audio" for i in issues):
        if has_audio_stream(video, ffprobe=ffprobe):
            intervals = detect_silence(video, duration, silence_db=silence_db,
                                       min_silence=min_silence, ffmpeg=ffmpeg)
            warnings = find_silent_cues(cues, intervals, min_overlap=min_overlap)
    status = "fail" if issues else ("review" if warnings else "pass")
    report = {
        "status": status,
        "duration_seconds": round(duration, 3),
        "cues": len(cues),
        "issues": issues,
        "warnings": warnings,
        "silence_intervals": [
            {"start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
            for s, e in intervals
        ],
        "params": {
            "silence_db": silence_db,
            "min_silence": min_silence,
            "min_overlap": min_overlap,
        },
    }
    return report, cues, srt_text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("captions", type=Path)
    ap.add_argument("--silence-db", type=float, default=DEFAULT_SILENCE_DB)
    ap.add_argument("--min-silence", type=float, default=DEFAULT_MIN_SILENCE)
    ap.add_argument("--min-overlap", type=float, default=DEFAULT_MIN_OVERLAP)
    ap.add_argument("--report", type=Path, help="Write offline review.html timeline")
    ap.add_argument("--include-captions", action="store_true",
                    help="Include escaped caption text in the HTML report")
    ap.add_argument("--json", action="store_true", help="Print full JSON report")
    ap.add_argument("--compact-json", action="store_true", help="Print compact JSON subset")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    args = ap.parse_args(argv)
    try:
        if args.silence_db > 0:
            raise ValueError("--silence-db must be <= 0")
        if args.min_silence <= 0 or args.min_overlap <= 0:
            raise ValueError("--min-silence and --min-overlap must be > 0")
        report, cues, srt_text = analyze(
            args.video, args.captions,
            silence_db=args.silence_db, min_silence=args.min_silence,
            min_overlap=args.min_overlap, ffmpeg=args.ffmpeg, ffprobe=args.ffprobe,
        )
        if args.report is not None:
            cap_map = None
            if args.include_captions:
                cap_map = {c["number"]: c["text"] for c in cues}
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(render_html_report(report, cues, caption_map=cap_map), encoding="utf-8")
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as err:
        msg = str(err)
        if args.json or args.compact_json:
            print(json.dumps({"status": "error", "message": msg}))
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 2
    if args.compact_json:
        print(json.dumps(compact_report(report), indent=2))
    elif args.json:
        print(json.dumps(report, indent=2))
    elif report["issues"]:
        print("FAIL")
        for issue in report["issues"]:
            print(f"- {issue['message']}")
    elif report["warnings"]:
        print("REVIEW")
        for warning in report["warnings"]:
            print(f"- {warning['message']}")
        print("Note: listen to flagged timestamps; silence detection cannot judge deliberate pauses.")
    else:
        print(f"PASS: {report['cues']} caption cue(s); no silence-overlap warnings.")
    if args.report is not None and not (args.json or args.compact_json):
        print(f"Report: {args.report}")
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
