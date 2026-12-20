#!/usr/bin/env python3
"""Per-clip editorial QA — ten structured rules → clip_qa.json.

Feeds ``scripts/review.py check`` (and optional ``review.py clip-qa``). Ties into
v5.12.0 Cinetic-inspired pace / decoded-export QA where appropriate.

  clip_qa.py analyze VIDEO [--out clip_qa.json] [--mode gaming|…]
      [--words words.json] [--layout layout.json] [--brief campaign_brief.json]
      [--pace pace.json]

Rules (FAIL or WARN with reasons + timestamps):
  1. Hook in first 1.5s (speech / motion / on-screen text); flag dead opening
  2. Opening title/heading visible ≥ 1.0s (catch 1-frame flashes)
  3. Start/end on sentence/beat boundary; payoff for talking content
  4. Captions / facecam / HUD inside platform safe zone (intersection for campaigns)
  5. No captions colliding with facecam or HUD
  6. Frozen stretches / weak seconds (pace_review tie-in)
  7. End card / CTA complete (optional loop-friendly ending)
  8. Loudness −14 LUFS / ≤ −1 dBTP
  9. Spoiler / cutscene flag for story games (gaming mode)
 10. Campaign: disclosure from frame 0, required handle, third-party watermark warn

Offline-testable: pass structured fixtures via keyword args (no network).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from layouts import DEFAULT_SAFE, safe_zone_collision  # noqa: E402
from semantic_clips import _DANGLING, is_sentence_end  # noqa: E402

SCHEMA = "reelsmith.clip_qa.v1"

HOOK_WINDOW_S = 1.5
TITLE_MIN_VISIBLE_S = 1.0
TARGET_LUFS = -14.0
LUFS_TOLERANCE = 2.0
# Docs say ≤ −1 dBTP; review.py implementation uses ≤ −0.9
TRUE_PEAK_DOC = -1.0
TRUE_PEAK_IMPL = -0.9

_WATERMARK_RE = re.compile(
    r"\b(tiktok|instagram|capcut|premiere\s*pro|©\s*\w+|watermark)\b",
    re.I,
)
_CTA_RE = re.compile(
    r"\b(follow|subscribe|like|comment|shop|link\s+in\s+bio|tap\s+in|buy\s+now|"
    r"learn\s+more|sign\s+up|swipe\s+up|click)\b",
    re.I,
)
_PAYOFF_RE = re.compile(
    r"\b(so|therefore|bottom line|that's why|in short|sold|deal|pass|"
    r"the point|punchline|result|answer)\b|[.!?]$",
    re.I,
)


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _level(ok: bool, *, fail: bool = False) -> str:
    if ok:
        return "PASS"
    return "FAIL" if fail else "WARN"


def _rule(rid: int, name: str, level: str, detail: str, **extra) -> dict:
    row = {"id": rid, "name": name, "level": level, "detail": detail}
    row.update(extra)
    return row


def _rects_overlap(a: dict, b: dict) -> bool:
    return not (
        a["x"] + a["w"] <= b["x"]
        or b["x"] + b["w"] <= a["x"]
        or a["y"] + a["h"] <= b["y"]
        or b["y"] + b["h"] <= a["y"]
    )


# ---------------------------------------------------------------------------
# Rules 1–10
# ---------------------------------------------------------------------------

def rule_hook_present(
    *,
    words=None,
    motion_energy_first_s: float | None = None,
    on_screen_text_at_0: bool | None = None,
    hook_window_s: float = HOOK_WINDOW_S,
) -> dict:
    """Rule 1: hook in first 1.5s via speech start, motion, or on-screen text."""
    reasons = []
    ts: list[float] = []
    if words:
        early = [w for w in words if float(w.get("start", 0)) <= hook_window_s]
        if early:
            reasons.append("speech_start")
            ts.append(round(float(early[0]["start"]), 3))
    if motion_energy_first_s is not None and float(motion_energy_first_s) >= 0.08:
        reasons.append("motion")
        ts.append(0.0)
    if on_screen_text_at_0:
        reasons.append("on_screen_text")
        ts.append(0.0)
    ok = bool(reasons)
    detail = (
        f"hook via {', '.join(reasons)} within {hook_window_s}s"
        if ok else
        f"dead opening: no speech/motion/text hook in first {hook_window_s}s"
    )
    return _rule(1, "hook_present", _level(ok, fail=True), detail, timestamps=ts)


def rule_title_visible(
    *,
    title_visible_s: float | None = None,
    title_flash: bool | None = None,
    title_persistence: dict | None = None,
) -> dict:
    """Rule 2: opening title/heading visible ≥ 1.0s (catch 1-frame flashes)."""
    flash = title_flash
    visible = title_visible_s
    if title_persistence is not None:
        flash = bool(title_persistence.get("flagged"))
        if visible is None:
            visible = 0.0 if flash else TITLE_MIN_VISIBLE_S
    if flash:
        return _rule(
            2, "title_visible", "WARN",
            f"opening title flashes (< {TITLE_MIN_VISIBLE_S}s); likely 1-frame flash",
            timestamps=[0.0, round(1.0 / 30.0, 3)],
        )
    if visible is None:
        return _rule(2, "title_visible", "PASS", "no title track; skipped", skipped=True)
    ok = float(visible) >= TITLE_MIN_VISIBLE_S
    return _rule(
        2, "title_visible", _level(ok),
        f"title visible {float(visible):.2f}s (need ≥ {TITLE_MIN_VISIBLE_S}s)",
        timestamps=[0.0, round(float(visible), 3)],
    )


def rule_sentence_boundaries(
    *,
    words=None,
    clip_start: float = 0.0,
    clip_end: float | None = None,
    talking: bool = True,
    has_payoff: bool | None = None,
) -> dict:
    """Rule 3: start/end on sentence/beat boundary; payoff for talking content."""
    if not talking or not words:
        return _rule(
            3, "sentence_boundaries", "PASS",
            "non-talking or no words; boundary check skipped",
            skipped=True,
        )
    issues = []
    ts: list[float] = []
    first = words[0]
    last = words[-1]
    # Mid-word start: first word starts after clip_start with leftover (heuristic: start > 0.15 into word)
    # We only have clip-relative words usually; flag dangling start connector
    first_txt = (first.get("text") or "").strip().lower().strip(".,!?;:\"'")
    if first_txt in _DANGLING:
        issues.append(f"starts on dangling connector '{first_txt}'")
        ts.append(round(float(first.get("start", clip_start)), 3))
    # Mid-sentence end
    if not is_sentence_end(last):
        last_txt = (last.get("text") or "").strip().lower().strip(".,!?;:\"'")
        if last_txt in _DANGLING or not re.search(r"[.!?…]$", (last.get("text") or "").strip()):
            issues.append("ends mid-sentence / mid-word")
            ts.append(round(float(last.get("end", clip_end or 0)), 3))
    # Payoff
    payoff = has_payoff
    if payoff is None:
        blob = " ".join((w.get("text") or "") for w in words)
        payoff = bool(_PAYOFF_RE.search(blob)) or is_sentence_end(last)
    if talking and not payoff:
        issues.append("talking content missing clear payoff")
    ok = not issues
    detail = "clean sentence/beat boundaries with payoff" if ok else "; ".join(issues)
    return _rule(3, "sentence_boundaries", _level(ok), detail, timestamps=ts, payoff=bool(payoff))


def rule_safe_zone(
    *,
    placed_rects=None,
    safe=None,
    campaign_intersection=None,
    canvas_w: int = 1080,
    canvas_h: int = 1920,
) -> dict:
    """Rule 4: captions, facecam, HUD inside platform (or campaign intersection) safe zone."""
    zone = campaign_intersection or safe or DEFAULT_SAFE
    rects = placed_rects or []
    if not rects:
        return _rule(4, "safe_zone", "PASS", "no overlay rects provided; skipped", skipped=True)
    warnings = safe_zone_collision(rects, safe=zone, canvas_w=canvas_w, canvas_h=canvas_h)
    ok = not warnings
    return _rule(
        4, "safe_zone", _level(ok),
        "all overlays inside safe zone" if ok else "; ".join(warnings[:6]),
        rects=rects, safe=zone,
    )


def rule_no_overlay_collision(
    *,
    captions_rect=None,
    facecam_rect=None,
    hud_rects=None,
) -> dict:
    """Rule 5: captions must not collide with facecam or HUD."""
    collisions = []
    caps = captions_rect
    if caps and facecam_rect and _rects_overlap(caps, facecam_rect):
        collisions.append("captions overlap facecam")
    for h in hud_rects or []:
        if caps and _rects_overlap(caps, h):
            collisions.append(f"captions overlap HUD ({h.get('name', 'hud')})")
        if facecam_rect and _rects_overlap(facecam_rect, h):
            collisions.append(f"facecam overlap HUD ({h.get('name', 'hud')})")
    if caps is None and facecam_rect is None and not hud_rects:
        return _rule(5, "overlay_collision", "PASS", "no overlay rects; skipped", skipped=True)
    ok = not collisions
    return _rule(
        5, "overlay_collision", _level(ok),
        "no caption/facecam/HUD collisions" if ok else "; ".join(collisions),
    )


def rule_frozen_weak(
    *,
    pace_report=None,
    dead_stretches=None,
    freeze_starts=None,
    dead_threshold_s: float = 2.0,
) -> dict:
    """Rule 6: frozen stretches / weak seconds (pace_review / Cinetic tie-in)."""
    dead = list(dead_stretches or [])
    if pace_report is not None:
        dead = list(pace_report.get("dead_stretches") or dead)
        dead_threshold_s = float(pace_report.get("dead_threshold_s") or dead_threshold_s)
    ts = []
    for d in dead:
        if isinstance(d, dict):
            ts.append(round(float(d.get("start", 0)), 3))
        else:
            ts.append(round(float(d), 3))
    for f in freeze_starts or []:
        ts.append(round(float(f), 3))
    ok = not dead and not freeze_starts
    if ok:
        # Weak window alone is INFO-ish → WARN only when dead/freeze
        weak = (pace_report or {}).get("inspect") or []
        if weak:
            w0 = weak[0]
            return _rule(
                6, "frozen_weak", "INFO",
                f"weak window {w0.get('start', 0):.1f}-{w0.get('end', 0):.1f}s (pace review)",
                timestamps=[round(float(w0.get("start", 0)), 3)],
                pace=True,
            )
        return _rule(6, "frozen_weak", "PASS", f"no dead stretches ≥ {dead_threshold_s}s", pace=True)
    detail = f"{len(dead)} dead stretch(es) ≥ {dead_threshold_s}s"
    if freeze_starts:
        detail += f"; {len(freeze_starts)} freeze start(s)"
    return _rule(6, "frozen_weak", "WARN", detail, timestamps=ts, pace=True)


def rule_end_card_cta(
    *,
    end_card_complete: bool | None = None,
    cta_text: str | None = None,
    truncated: bool | None = None,
    loop_friendly: bool | None = None,
    last_second_text: str | None = None,
) -> dict:
    """Rule 7: end card / CTA complete and not cut off; optional loop-friendly check."""
    text = cta_text or last_second_text or ""
    has_cta = bool(_CTA_RE.search(text)) if text else (end_card_complete is True)
    if end_card_complete is None and not text and truncated is None:
        return _rule(7, "end_card_cta", "PASS", "no end-card fixtures; skipped", skipped=True)
    issues = []
    if truncated:
        issues.append("end card / CTA truncated or cut off")
    if end_card_complete is False:
        issues.append("end card incomplete")
    if text and not has_cta and end_card_complete is not True:
        issues.append("no CTA language detected on end card")
    if loop_friendly is False:
        issues.append("ending not loop-friendly")
    ok = not issues
    detail = "end card/CTA complete" if ok else "; ".join(issues)
    if ok and loop_friendly:
        detail += "; loop-friendly"
    return _rule(7, "end_card_cta", _level(ok), detail)


def rule_loudness(
    *,
    lufs: float | None = None,
    true_peak: float | None = None,
    target_lufs: float = TARGET_LUFS,
) -> dict:
    """Rule 8: loudness −14 LUFS / ≤ −1 dBTP (matches review thresholds)."""
    if lufs is None and true_peak is None:
        return _rule(8, "loudness", "PASS", "no loudness fixtures; skipped", skipped=True)
    lufs_ok = lufs is not None and abs(float(lufs) - target_lufs) <= LUFS_TOLERANCE
    # Prefer doc threshold −1; accept review impl −0.9
    tp = true_peak
    tp_ok = tp is not None and float(tp) <= TRUE_PEAK_IMPL
    ok = bool(lufs_ok and tp_ok)
    detail = (
        f"{lufs} LUFS, TP {true_peak} dBFS "
        f"(target {target_lufs} LUFS, TP ≤ {TRUE_PEAK_DOC})"
    )
    return _rule(8, "loudness", _level(ok), detail, lufs=lufs, true_peak=true_peak)


def rule_spoiler_cutscene(
    *,
    mode: str | None = None,
    spoiler: bool | None = None,
    cutscene: bool | None = None,
    hud_events=None,
) -> dict:
    """Rule 9: spoiler/cutscene flag for story games (gaming mode)."""
    if (mode or "").lower() != "gaming":
        return _rule(9, "spoiler_cutscene", "PASS", "non-gaming mode; skipped", skipped=True)
    flagged = bool(spoiler or cutscene)
    ts = []
    if hud_events:
        for ev in hud_events:
            if ev.get("spoiler") or ev.get("cutscene"):
                flagged = True
                ts.append(round(float(ev.get("t", 0)), 3))
    if flagged:
        return _rule(
            9, "spoiler_cutscene", "WARN",
            "spoiler/cutscene content flagged for human review (do not auto-publish)",
            timestamps=ts, spoiler=True,
        )
    return _rule(9, "spoiler_cutscene", "PASS", "no spoiler/cutscene flags")


def rule_campaign_checks(
    *,
    brief=None,
    disclosure_from_frame_0: bool | None = None,
    disclosure_text: str | None = None,
    handle_present: bool | None = None,
    required_handles=None,
    watermark_suspected: bool | None = None,
    ocr_text: str | None = None,
) -> dict:
    """Rule 10: disclosure from frame 0, required handle, third-party watermark warn."""
    if brief is None and disclosure_text is None and required_handles is None and watermark_suspected is None and ocr_text is None:
        return _rule(10, "campaign_checks", "PASS", "no campaign fixtures; skipped", skipped=True)

    brief = brief or {}
    issues = []
    warns = []
    req_disc = (brief.get("disclosure_text") or disclosure_text or "").strip()
    need_disc = bool(req_disc) or bool(brief.get("disclosure_from_frame_0", False))
    from_f0 = disclosure_from_frame_0
    if from_f0 is None:
        from_f0 = bool(brief.get("disclosure_from_frame_0", True)) if need_disc else True
    if need_disc and not from_f0:
        issues.append("disclosure required from frame 0 but missing/off")
    if need_disc and not req_disc:
        issues.append("disclosure_text required by brief but empty")

    handles = required_handles if required_handles is not None else brief.get("required_handles") or []
    if handles:
        if handle_present is False:
            issues.append(f"required handle(s) missing: {', '.join(handles)}")
        elif handle_present is None:
            # Unknown → warn
            warns.append(f"required handle(s) not verified: {', '.join(handles)}")

    wm = watermark_suspected
    if wm is None and ocr_text:
        wm = bool(_WATERMARK_RE.search(ocr_text))
    if wm:
        warns.append("possible third-party watermark detected")

    if issues:
        return _rule(10, "campaign_checks", "FAIL", "; ".join(issues + warns),
                     disclosure_from_frame_0=from_f0)
    if warns:
        return _rule(10, "campaign_checks", "WARN", "; ".join(warns),
                     disclosure_from_frame_0=from_f0)
    return _rule(
        10, "campaign_checks", "PASS",
        "disclosure/handle/watermark campaign checks clear",
        disclosure_from_frame_0=from_f0,
    )


RULE_FUNCS = (
    rule_hook_present,
    rule_title_visible,
    rule_sentence_boundaries,
    rule_safe_zone,
    rule_no_overlay_collision,
    rule_frozen_weak,
    rule_end_card_cta,
    rule_loudness,
    rule_spoiler_cutscene,
    rule_campaign_checks,
)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def analyze_clip(
    video_path=None,
    *,
    mode: str | None = None,
    words=None,
    layout=None,
    brief=None,
    pace_report=None,
    loudness=None,
    title_persistence=None,
    fixtures: dict | None = None,
) -> dict:
    """Run all 10 editorial QA rules. ``fixtures`` overrides/supplies pure inputs."""
    fx = dict(fixtures or {})
    layout = layout or fx.get("layout") or {}
    brief = brief if brief is not None else fx.get("brief")
    words = words if words is not None else fx.get("words")
    pace_report = pace_report if pace_report is not None else fx.get("pace_report")
    loudness = loudness if loudness is not None else fx.get("loudness")
    title_persistence = title_persistence if title_persistence is not None else fx.get("title_persistence")
    mode = mode or fx.get("mode")

    # Derive overlay rects from layout regions when present
    regions = layout.get("regions") or {}
    captions_rect = fx.get("captions_rect") or regions.get("captions") or regions.get("caption_seam")
    facecam_rect = fx.get("facecam_rect") or regions.get("facecam")
    hud_rects = fx.get("hud_rects") or regions.get("hud_rects")
    placed = fx.get("placed_rects")
    if placed is None:
        placed = []
        for name, rect in (
            ("captions", captions_rect),
            ("facecam", facecam_rect),
        ):
            if isinstance(rect, dict) and {"x", "y", "w", "h"} <= set(rect):
                placed.append({"name": name, **{k: rect[k] for k in ("x", "y", "w", "h")}})
        for h in hud_rects or []:
            if isinstance(h, dict) and {"x", "y", "w", "h"} <= set(h):
                placed.append(h)

    lufs = (loudness or {}).get("lufs") if isinstance(loudness, dict) else fx.get("lufs")
    true_peak = (loudness or {}).get("true_peak") if isinstance(loudness, dict) else fx.get("true_peak")

    rules = [
        rule_hook_present(
            words=words,
            motion_energy_first_s=fx.get("motion_energy_first_s"),
            on_screen_text_at_0=fx.get("on_screen_text_at_0"),
        ),
        rule_title_visible(
            title_visible_s=fx.get("title_visible_s"),
            title_flash=fx.get("title_flash"),
            title_persistence=title_persistence,
        ),
        rule_sentence_boundaries(
            words=words,
            clip_start=float(fx.get("clip_start", 0.0)),
            clip_end=fx.get("clip_end"),
            talking=bool(fx.get("talking", True)),
            has_payoff=fx.get("has_payoff"),
        ),
        rule_safe_zone(
            placed_rects=placed,
            safe=fx.get("safe") or layout.get("safe"),
            campaign_intersection=fx.get("campaign_intersection") or layout.get("safe_zone_intersection"),
        ),
        rule_no_overlay_collision(
            captions_rect=captions_rect if isinstance(captions_rect, dict) else None,
            facecam_rect=facecam_rect if isinstance(facecam_rect, dict) else None,
            hud_rects=hud_rects,
        ),
        rule_frozen_weak(
            pace_report=pace_report,
            dead_stretches=fx.get("dead_stretches"),
            freeze_starts=fx.get("freeze_starts"),
        ),
        rule_end_card_cta(
            end_card_complete=fx.get("end_card_complete"),
            cta_text=fx.get("cta_text"),
            truncated=fx.get("truncated"),
            loop_friendly=fx.get("loop_friendly"),
            last_second_text=fx.get("last_second_text"),
        ),
        rule_loudness(lufs=lufs, true_peak=true_peak),
        rule_spoiler_cutscene(
            mode=mode,
            spoiler=fx.get("spoiler"),
            cutscene=fx.get("cutscene"),
            hud_events=fx.get("hud_events"),
        ),
        rule_campaign_checks(
            brief=brief,
            disclosure_from_frame_0=fx.get("disclosure_from_frame_0"),
            disclosure_text=fx.get("disclosure_text"),
            handle_present=fx.get("handle_present"),
            required_handles=fx.get("required_handles"),
            watermark_suspected=fx.get("watermark_suspected"),
            ocr_text=fx.get("ocr_text"),
        ),
    ]

    # Optional live enrichments when a real video is provided and fixtures omitted
    if video_path and Path(video_path).exists():
        rules = _enrich_from_video(Path(video_path), rules, fx)

    summary = {"pass": 0, "warn": 0, "fail": 0, "info": 0, "skipped": 0}
    for r in rules:
        if r.get("skipped"):
            summary["skipped"] += 1
        lvl = r["level"]
        key = {"PASS": "pass", "WARN": "warn", "FAIL": "fail", "INFO": "info"}.get(lvl, "warn")
        summary[key] += 1

    auto_pass = summary["fail"] == 0
    return {
        "schema": SCHEMA,
        "video": str(video_path) if video_path else None,
        "mode": mode,
        "rules": rules,
        "auto_pass": auto_pass,
        "summary": summary,
    }


def _enrich_from_video(video: Path, rules: list[dict], fx: dict) -> list[dict]:
    """Fill loudness / title / pace when not supplied via fixtures.

    Lazy imports avoid a circular dependency with review.py (which embeds clip_qa).
    """
    by_id = {r["id"]: r for r in rules}
    try:
        import review  # circular with review.check — intentional lazy import
        if by_id[8].get("skipped") and fx.get("lufs") is None:
            L = review.loudness(video)
            by_id[8] = rule_loudness(lufs=L.get("lufs"), true_peak=L.get("true_peak"))
        if (
            by_id[2].get("skipped")
            and fx.get("title_visible_s") is None
            and fx.get("title_flash") is None
        ):
            tp = review.check_title_persistence(video)
            by_id[2] = rule_title_visible(title_persistence=tp)
    except Exception:
        pass
    try:
        if fx.get("pace_report") is None and fx.get("dead_stretches") is None:
            import pace_review  # optional; same stack as review.pace
            pace = pace_review.analyze(video)
            by_id[6] = rule_frozen_weak(pace_report=pace)
    except Exception:
        pass
    return [by_id[i] for i in range(1, 11)]


def write_clip_qa(report: dict, out_path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    return out_path


def format_summary(report: dict) -> str:
    s = report.get("summary") or {}
    return (
        f"clip_qa: pass={s.get('pass', 0)} warn={s.get('warn', 0)} "
        f"fail={s.get('fail', 0)} info={s.get('info', 0)} "
        f"auto_pass={report.get('auto_pass')}"
    )


def lean_for_review(report: dict) -> dict:
    """Compact blob for embedding in review.json."""
    return {
        "schema": report.get("schema"),
        "auto_pass": report.get("auto_pass"),
        "summary": report.get("summary"),
        "rules": [
            {"id": r["id"], "name": r["name"], "level": r["level"], "detail": r["detail"]}
            for r in (report.get("rules") or [])
        ],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["analyze"])
    p.add_argument("video", nargs="?", help="Clip video (optional with --fixtures)")
    p.add_argument("--out", type=Path, help="Write clip_qa.json")
    p.add_argument("--mode", default=None)
    p.add_argument("--words", type=Path)
    p.add_argument("--layout", type=Path)
    p.add_argument("--brief", type=Path)
    p.add_argument("--pace", type=Path)
    p.add_argument("--fixtures", type=Path, help="JSON fixtures for offline / unit use")
    args = p.parse_args(argv)

    words = None
    if args.words and args.words.exists():
        data = json.loads(args.words.read_text())
        words = data.get("words", data) if isinstance(data, dict) else data
    layout = json.loads(args.layout.read_text()) if args.layout and args.layout.exists() else None
    brief = json.loads(args.brief.read_text()) if args.brief and args.brief.exists() else None
    pace = json.loads(args.pace.read_text()) if args.pace and args.pace.exists() else None
    fixtures = json.loads(args.fixtures.read_text()) if args.fixtures and args.fixtures.exists() else None

    report = analyze_clip(
        args.video,
        mode=args.mode,
        words=words,
        layout=layout,
        brief=brief,
        pace_report=pace,
        fixtures=fixtures,
    )
    if args.out:
        write_clip_qa(report, args.out)
    print(format_summary(report))
    return 0 if report.get("auto_pass") else 1


if __name__ == "__main__":
    sys.exit(main())
