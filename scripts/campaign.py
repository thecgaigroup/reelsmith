#!/usr/bin/env python3
"""Social-campaign clipping: brief validation, 3-hook A/B matrix, multi-aspect export.

  campaign.py validate --brief campaign_brief.json [--out report.json]
  campaign.py hooks --body body.json --hooks 3 [--out variants.json]
  campaign.py aspects --aspects 9:16,4:5,1:1,16:9 [--platforms shorts,reels,tiktok] [--out geo.json]
  campaign.py manifest --brief campaign_brief.json --variants variants.json --aspects ... --out campaign_manifest.json

Brief schema (campaign_brief.json):
  approved_moments, banned / do_not_use, required_handles, disclosure_text,
  caption_style, music_rule, brand_logo / handle placement (safe zones).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRESETS_PATH = HERE / "presets.json"

ASPECT_SIZES = {
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}

# Vertical platforms whose safe zones intersect when multi-targeting
VERTICAL_PLATFORM_KEYS = ("shorts", "reels", "tiktok", "stories", "x_vertical")

HOOK_VARIANT_IDS = ("hook_original", "hook_text_overlay", "hook_cold_open")

REQUIRED_BRIEF_FIELDS = (
    "disclosure_text",
    "required_handles",
)


def load_presets() -> dict:
    return json.loads(PRESETS_PATH.read_text())


def parse_aspects(raw) -> list[str]:
    if raw is None:
        return ["9:16"]
    if isinstance(raw, (list, tuple)):
        parts = list(raw)
    else:
        parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    out = []
    for p in parts:
        key = p.replace("x", ":").replace("/", ":")
        if key not in ASPECT_SIZES:
            raise ValueError(f"Unsupported aspect {p!r}; choose from {sorted(ASPECT_SIZES)}")
        out.append(key)
    return out


def load_brief(path) -> dict:
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict):
        raise ValueError("campaign brief must be a JSON object")
    return data


def validate_brief(brief: dict) -> dict:
    """Validate campaign brief. Returns {ok, errors, warnings, normalized}."""
    errors = []
    warnings = []
    b = dict(brief or {})

    # Normalize aliases
    if "do_not_use" in b and "banned" not in b:
        b["banned"] = b["do_not_use"]
    if "banned" in b and "do_not_use" not in b:
        b["do_not_use"] = b["banned"]

    for field in REQUIRED_BRIEF_FIELDS:
        if field not in b or b[field] in (None, "", []):
            errors.append(f"missing required field: {field}")

    disclosure = (b.get("disclosure_text") or "").strip()
    if disclosure and len(disclosure) < 3:
        errors.append("disclosure_text too short")

    handles = b.get("required_handles") or []
    if isinstance(handles, str):
        handles = [h.strip() for h in handles.split(",") if h.strip()]
        b["required_handles"] = handles
    if not isinstance(handles, list):
        errors.append("required_handles must be a list or comma string")
    else:
        for h in handles:
            if not re.match(r"^@?[\w.\-]{2,40}$", str(h).lstrip("@")):
                warnings.append(f"unusual handle format: {h}")

    moments = b.get("approved_moments") or []
    if moments and not isinstance(moments, list):
        errors.append("approved_moments must be a list")
    else:
        for i, m in enumerate(moments):
            if isinstance(m, (int, float)):
                continue
            if isinstance(m, dict) and ("t" in m or "start" in m):
                continue
            if isinstance(m, str) and re.match(r"^\d+(\.\d+)?$", m):
                continue
            errors.append(f"approved_moments[{i}] must be a time or {{t|start, end?}}")

    banned = b.get("banned") or b.get("do_not_use") or []
    if banned and not isinstance(banned, list):
        errors.append("banned / do_not_use must be a list")

    music = (b.get("music_rule") or b.get("music") or "licensed_or_none").lower()
    allowed_music = {
        "licensed_or_none", "licensed", "none", "royalty_free", "muted",
        "library", "brief_only",
    }
    if music not in allowed_music:
        warnings.append(f"music_rule {music!r} not in common set {sorted(allowed_music)}")
    b["music_rule"] = music

    caption_style = b.get("caption_style") or "default"
    b["caption_style"] = caption_style

    # Brand placement inside safe zones
    brand = b.get("brand") or {}
    if "brand_logo" in b and "logo" not in brand:
        brand["logo"] = b["brand_logo"]
    if "brand_handle" in b and "handle" not in brand:
        brand["handle"] = b["brand_handle"]
    brand.setdefault("logo_placement", b.get("logo_placement") or "top-left-safe")
    brand.setdefault("handle_placement", b.get("handle_placement") or "bottom-safe")
    b["brand"] = brand

    # Disclosure must be on from frame 0
    b["disclosure_from_frame_0"] = bool(b.get("disclosure_from_frame_0", True))
    if not b["disclosure_from_frame_0"]:
        errors.append("disclosure_from_frame_0 must be true (disclosure on from frame 0)")

    ok = not errors
    return {
        "ok": ok,
        "errors": errors,
        "warnings": warnings,
        "normalized": b,
    }


def moment_allowed(t: float, brief: dict) -> dict:
    """Check a peak time against approved / banned lists."""
    approved = brief.get("approved_moments") or []
    banned = brief.get("banned") or brief.get("do_not_use") or []

    def _as_window(item):
        if isinstance(item, (int, float)):
            return float(item), float(item) + 1.0
        if isinstance(item, str) and re.match(r"^\d+(\.\d+)?$", item):
            v = float(item)
            return v, v + 1.0
        if isinstance(item, dict):
            s = float(item.get("t", item.get("start", 0)))
            e = float(item.get("end", s + float(item.get("duration", 1.0))))
            return s, e
        return None

    for item in banned:
        win = _as_window(item)
        if win and win[0] <= t <= win[1]:
            return {"allowed": False, "reason": "banned_moment"}
        if isinstance(item, str) and not re.match(r"^\d", item):
            # Label-based ban checked by caller via text
            pass

    if not approved:
        return {"allowed": True, "reason": "no_allowlist"}

    for item in approved:
        win = _as_window(item)
        if win and win[0] - 0.5 <= t <= win[1] + 0.5:
            return {"allowed": True, "reason": "approved_moment"}
    return {"allowed": False, "reason": "not_in_approved_moments"}


def generate_hook_variants(body: dict, hooks: int = 3) -> list[dict]:
    """Generate A/B hook variants sharing the same body.

    Variants:
      1. hook_original — original open
      2. hook_text_overlay — text hook overlay on first 1.5–3s
      3. hook_cold_open — cold-open / reaction flash-forward
    """
    hooks = int(hooks)
    if hooks < 1:
        raise ValueError("--hooks must be >= 1")
    body = dict(body or {})
    body_start = float(body.get("body_start", body.get("start", 0)))
    body_end = float(body.get("body_end", body.get("end", body_start + 20)))
    text = body.get("text") or body.get("hook") or ""
    hook_text = body.get("hook_text") or (text.split(".")[0][:80] if text else "Watch this")
    base_id = body.get("id") or body.get("clip_id") or "clip"

    specs = [
        {
            "variant_id": f"{base_id}__{HOOK_VARIANT_IDS[0]}",
            "hook_type": HOOK_VARIANT_IDS[0],
            "label": "Original open",
            "hook_start": body_start,
            "hook_end": min(body_start + 3.0, body_end),
            "body_start": body_start,
            "body_end": body_end,
            "overlay_text": None,
            "flash_forward": None,
        },
        {
            "variant_id": f"{base_id}__{HOOK_VARIANT_IDS[1]}",
            "hook_type": HOOK_VARIANT_IDS[1],
            "label": "Text hook overlay",
            "hook_start": body_start,
            "hook_end": min(body_start + 2.5, body_end),
            "body_start": body_start,
            "body_end": body_end,
            "overlay_text": hook_text,
            "flash_forward": None,
        },
        {
            "variant_id": f"{base_id}__{HOOK_VARIANT_IDS[2]}",
            "hook_type": HOOK_VARIANT_IDS[2],
            "label": "Cold-open / reaction flash-forward",
            "hook_start": max(body_start, body_end - 3.0),  # flash from near payoff
            "hook_end": body_end,
            "body_start": body_start,
            "body_end": body_end,
            "overlay_text": None,
            "flash_forward": {
                "from": max(body_start, body_end - 3.0),
                "to": body_end,
                "then_resume_at": body_start,
            },
        },
    ]
    variants = []
    for i, spec in enumerate(specs[:hooks]):
        variants.append({
            **spec,
            "index": i,
            "score": body.get("score"),
            "text": text,
            "hook_text": hook_text,
            "shared_body": True,
        })
    return variants


def safe_zone_for_preset(name: str, presets: dict | None = None) -> dict:
    presets = presets or load_presets()
    p = (presets.get("presets") or {}).get(name) or {}
    return dict(p.get("safe") or {"top": 0.1, "bottom": 0.3, "left": 0.06, "right": 0.1})


def intersect_safe_zones(zones: list[dict]) -> dict:
    """Intersection of safe-zone fractions (most conservative / largest keep-clear)."""
    if not zones:
        return {"top": 0.1, "bottom": 0.3, "left": 0.06, "right": 0.1}
    return {
        "top": max(float(z.get("top", 0)) for z in zones),
        "bottom": max(float(z.get("bottom", 0)) for z in zones),
        "left": max(float(z.get("left", 0)) for z in zones),
        "right": max(float(z.get("right", 0)) for z in zones),
    }


def platforms_for_aspects(aspects: list[str], platform_names: list[str] | None = None) -> list[str]:
    """Pick platform preset keys for the requested aspects."""
    presets = load_presets()["presets"]
    aspects = parse_aspects(aspects)
    if platform_names:
        return list(platform_names)

    # Map aspect → default platforms
    mapping = {
        "9:16": ["shorts", "reels", "tiktok"],
        "4:5": ["feed"],
        "1:1": ["linkedin_square", "x_square"],
        "16:9": ["youtube", "linkedin"],
    }
    # Resolve actual keys present in presets
    alias = {
        "feed": "feed",
        "linkedin_square": "linkedin_square",
        "x_square": "x_square",
        "linkedin": "linkedin",
    }
    # Discover by aspect ratio from preset w/h
    chosen = []
    for asp in aspects:
        tw, th = ASPECT_SIZES[asp]
        target = tw / th
        if asp == "9:16":
            for key in ("shorts", "reels", "tiktok"):
                if key in presets:
                    chosen.append(key)
            continue
        # Best matching presets
        matches = []
        for key, p in presets.items():
            w, h = int(p.get("w") or 0), int(p.get("h") or 1)
            if w <= 0:
                continue
            if abs(w / h - target) < 0.03:
                matches.append(key)
        chosen.extend(matches[:2] or [asp])
    # Unique preserve order
    seen = set()
    out = []
    for c in chosen:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def multi_aspect_geometry(
    aspects: list[str] | str,
    platforms: list[str] | None = None,
) -> dict:
    """Compute output sizes + intersected safe zones for multi-aspect batch export.

    When multiple vertical platforms are targeted, use the intersection of their
    safe zones so logos/handles/captions stay clear everywhere.
    """
    aspects = parse_aspects(aspects)
    presets = load_presets()
    plat_names = platforms_for_aspects(aspects, platforms)
    vertical_plats = [
        p for p in plat_names
        if p in (presets.get("presets") or {}) and p in (
            "shorts", "reels", "tiktok", "stories", "x_vertical"
        ) or (
            p in (presets.get("presets") or {})
            and int((presets["presets"][p].get("h") or 0))
            > int((presets["presets"][p].get("w") or 1))
        )
    ]
    zones = [safe_zone_for_preset(p, presets) for p in vertical_plats]
    # Also include generic vertical safe if no platform resolved
    if not zones and any(a == "9:16" for a in aspects):
        for key in ("shorts", "reels", "tiktok"):
            if key in (presets.get("presets") or {}):
                zones.append(safe_zone_for_preset(key, presets))
    intersected = intersect_safe_zones(zones)

    outputs = []
    for asp in aspects:
        w, h = ASPECT_SIZES[asp]
        # For non-vertical, use that aspect's own first platform safe zone
        if asp == "9:16":
            safe = intersected
        else:
            plats = [p for p in plat_names if p in (presets.get("presets") or {})]
            matched = None
            for p in plats:
                pw = int(presets["presets"][p].get("w") or 0)
                ph = int(presets["presets"][p].get("h") or 1)
                if pw and abs(pw / ph - w / h) < 0.03:
                    matched = p
                    break
            safe = safe_zone_for_preset(matched, presets) if matched else {
                "top": 0.05, "bottom": 0.08, "left": 0.05, "right": 0.05,
            }
        outputs.append({
            "aspect": asp,
            "width": w,
            "height": h,
            "safe": safe,
            "safe_px": {
                "top": int(h * safe["top"]),
                "bottom": int(h * safe["bottom"]),
                "left": int(w * safe["left"]),
                "right": int(w * safe["right"]),
            },
        })

    return {
        "aspects": aspects,
        "platforms": plat_names,
        "vertical_platforms": vertical_plats,
        "safe_zone_intersection": intersected,
        "outputs": outputs,
    }


def brand_lock_check(brief: dict, geometry: dict) -> dict:
    """Ensure brand logo/handle placements fall inside safe zones."""
    brand = (brief or {}).get("brand") or {}
    safe = geometry.get("safe_zone_intersection") or intersect_safe_zones([])
    issues = []
    # Placement keywords that imply unsafe edges
    logo_p = (brand.get("logo_placement") or "").lower()
    handle_p = (brand.get("handle_placement") or "").lower()
    unsafe_tokens = ("edge", "flush", "full-bleed", "overlay-ui")
    for label, val in (("logo_placement", logo_p), ("handle_placement", handle_p)):
        if any(t in val for t in unsafe_tokens) and "safe" not in val:
            issues.append(f"{label}={val} may collide with platform UI; keep inside safe zones")
    # Numeric placements if provided
    for key in ("logo_rect", "handle_rect"):
        rect = brand.get(key)
        if not rect:
            continue
        # rect as normalized x,y,w,h
        try:
            x, y, w, h = [float(v) for v in rect]
        except Exception:
            issues.append(f"{key} must be [x,y,w,h] normalized")
            continue
        if y < safe["top"] or (y + h) > 1.0 - safe["bottom"]:
            issues.append(f"{key} vertical span outside safe intersection")
        if x < safe["left"] or (x + w) > 1.0 - safe["right"]:
            issues.append(f"{key} horizontal span outside safe intersection")
    return {
        "ok": not issues,
        "issues": issues,
        "safe": safe,
        "disclosure_from_frame_0": bool((brief or {}).get("disclosure_from_frame_0", True)),
        "disclosure_text": (brief or {}).get("disclosure_text"),
        "required_handles": (brief or {}).get("required_handles") or [],
    }


def build_campaign_manifest(
    brief: dict,
    variants: list[dict],
    aspects: list[str] | str = "9:16,4:5,1:1,16:9",
    platforms: list[str] | None = None,
    clip_results: list[dict] | None = None,
) -> dict:
    """Batch campaign_manifest.json with variant IDs and multi-aspect plan."""
    report = validate_brief(brief)
    if not report["ok"]:
        return {
            "ok": False,
            "errors": report["errors"],
            "warnings": report["warnings"],
            "variants": [],
            "aspects": [],
        }
    brief_n = report["normalized"]
    geo = multi_aspect_geometry(aspects, platforms)
    brand = brand_lock_check(brief_n, geo)
    entries = []
    for v in variants:
        for out in geo["outputs"]:
            entries.append({
                "variant_id": v["variant_id"],
                "hook_type": v.get("hook_type"),
                "aspect": out["aspect"],
                "width": out["width"],
                "height": out["height"],
                "safe": out["safe"],
                "disclosure_text": brief_n.get("disclosure_text"),
                "disclosure_from_frame_0": True,
                "required_handles": brief_n.get("required_handles"),
                "caption_style": brief_n.get("caption_style"),
                "music_rule": brief_n.get("music_rule"),
                "brand": brief_n.get("brand"),
                "overlay_text": v.get("overlay_text"),
                "flash_forward": v.get("flash_forward"),
                "body_start": v.get("body_start"),
                "body_end": v.get("body_end"),
            })
    return {
        "ok": brand["ok"] and report["ok"],
        "errors": report["errors"] + (brand["issues"] if not brand["ok"] else []),
        "warnings": report["warnings"],
        "brief": {
            "disclosure_text": brief_n.get("disclosure_text"),
            "required_handles": brief_n.get("required_handles"),
            "caption_style": brief_n.get("caption_style"),
            "music_rule": brief_n.get("music_rule"),
            "approved_moments_count": len(brief_n.get("approved_moments") or []),
            "banned_count": len(brief_n.get("banned") or []),
        },
        "brand_lock": brand,
        "geometry": geo,
        "variant_ids": [v["variant_id"] for v in variants],
        "entries": entries,
        "clips": clip_results or [],
        "schema": "reelsmith.campaign_manifest.v1",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["validate", "hooks", "aspects", "manifest"])
    parser.add_argument("--brief")
    parser.add_argument("--body", help="JSON body clip descriptor for hooks")
    parser.add_argument("--variants", help="Variants JSON path for manifest")
    parser.add_argument("--hooks", type=int, default=3)
    parser.add_argument("--aspects", default="9:16,4:5,1:1,16:9")
    parser.add_argument("--platforms", default=None,
                       help="Comma platform preset keys (default: infer from aspects)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    platforms = None
    if args.platforms:
        platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]

    if args.action == "validate":
        if not args.brief:
            print("--brief required", file=sys.stderr)
            sys.exit(1)
        doc = validate_brief(load_brief(args.brief))
    elif args.action == "hooks":
        if not args.body:
            print("--body required", file=sys.stderr)
            sys.exit(1)
        body = json.loads(Path(args.body).read_text())
        if isinstance(body, list):
            variants = []
            for i, b in enumerate(body):
                b = dict(b)
                b.setdefault("id", f"clip{i+1:03d}")
                variants.extend(generate_hook_variants(b, hooks=args.hooks))
            doc = {"variants": variants}
        else:
            doc = {"variants": generate_hook_variants(body, hooks=args.hooks)}
    elif args.action == "aspects":
        doc = multi_aspect_geometry(args.aspects, platforms)
    else:
        if not args.brief:
            print("--brief required", file=sys.stderr)
            sys.exit(1)
        brief = load_brief(args.brief)
        if args.variants:
            raw = json.loads(Path(args.variants).read_text())
            variants = raw if isinstance(raw, list) else raw.get("variants") or []
        elif args.body:
            body = json.loads(Path(args.body).read_text())
            variants = generate_hook_variants(body if isinstance(body, dict) else body[0], hooks=args.hooks)
        else:
            print("--variants or --body required for manifest", file=sys.stderr)
            sys.exit(1)
        doc = build_campaign_manifest(brief, variants, args.aspects, platforms)

    Path(args.out).write_text(json.dumps(doc, indent=2))
    print(f"Wrote {args.out}", file=sys.stderr)
    if isinstance(doc, dict) and doc.get("ok") is False:
        sys.exit(2)


if __name__ == "__main__":
    main()
