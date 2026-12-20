#!/usr/bin/env python3
"""9:16 layout compositor helpers for gaming / stream clips.

Layouts:
  facecam-top, facecam-bottom, facecam-overlay, gameplay-only,
  split-2up, stacked-2speaker, blur-fit, face

Facecam box: largest stable face in a corner across sampled frames, with
corner-preset fallback, or manual --facecam-rect x,y,w,h (pixel or 0-1 norm).

Also provides HUD-safe crop rules, safe-zone collision warnings, and a
reaction punch-in zoom helper (FFmpeg zoompan expression).

  layouts.py geometry --layout facecam-top --width 1920 --height 1080 \
      [--facecam-rect 0.72,0.02,0.26,0.28] [--out layout.json]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

LAYOUTS = (
    "facecam-top",
    "facecam-bottom",
    "facecam-overlay",
    "gameplay-only",
    "split-2up",
    "stacked-2speaker",
    "blur-fit",
    "face",
)

# Output canvas
OUT_W = 1080
OUT_H = 1920

# Platform-ish safe zones as fractions of the 9:16 canvas (top/bottom/left/right).
DEFAULT_SAFE = {"top": 0.10, "bottom": 0.30, "left": 0.06, "right": 0.10}

# Corner presets for facecam when detection fails (normalized source coords).
CORNER_PRESETS = {
    "top-right": (0.72, 0.02, 0.26, 0.28),
    "top-left": (0.02, 0.02, 0.26, 0.28),
    "bottom-right": (0.72, 0.70, 0.26, 0.28),
    "bottom-left": (0.02, 0.70, 0.26, 0.28),
}


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def parse_facecam_rect(raw, frame_w: int | None = None, frame_h: int | None = None):
    """Parse 'x,y,w,h' as pixels or normalized 0-1. Returns pixel tuple."""
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)) and len(raw) == 4:
        vals = [float(x) for x in raw]
    else:
        parts = [p.strip() for p in str(raw).split(",")]
        if len(parts) != 4:
            raise ValueError("facecam-rect must be x,y,w,h")
        vals = [float(p) for p in parts]
    x, y, w, h = vals
    # Heuristic: if all <= 1.5 treat as normalized
    if frame_w and frame_h and max(x, y, w, h) <= 1.5:
        x, y, w, h = x * frame_w, y * frame_h, w * frame_w, h * frame_h
    return (int(round(x)), int(round(y)), int(round(w)), int(round(h)))


def rect_norm(rect, frame_w: int, frame_h: int):
    x, y, w, h = rect
    return (
        round(x / frame_w, 4),
        round(y / frame_h, 4),
        round(w / frame_w, 4),
        round(h / frame_h, 4),
    )


def corner_of_rect(rect, frame_w: int, frame_h: int) -> str:
    x, y, w, h = rect
    cx = x + w / 2
    cy = y + h / 2
    left = cx < frame_w / 2
    top = cy < frame_h / 2
    if top and left:
        return "top-left"
    if top and not left:
        return "top-right"
    if not top and left:
        return "bottom-left"
    return "bottom-right"


def detect_facecam_box(video_path, sample_frames: int = 12, manual_rect=None):
    """Find the largest stable face in a corner; fall back to top-right preset.

    Returns dict: {rect_px, rect_norm, corner, method, frame_size}
    """
    size = probe_size(video_path)
    fw, fh = size["width"], size["height"]
    duration = size.get("duration") or 1.0

    if manual_rect is not None:
        rect = parse_facecam_rect(manual_rect, fw, fh)
        return {
            "rect_px": list(rect),
            "rect_norm": list(rect_norm(rect, fw, fh)),
            "corner": corner_of_rect(rect, fw, fh),
            "method": "manual",
            "frame_size": [fw, fh],
        }

    faces = _sample_faces(video_path, fw, fh, duration, sample_frames)
    if faces:
        # Prefer faces whose center is in a corner quadrant, largest area, stable
        corner_faces = []
        for f in faces:
            c = corner_of_rect(f["bbox"], fw, fh)
            # Ignore center-ish faces (likely main cam / character close-up)
            x, y, w, h = f["bbox"]
            cx, cy = x + w / 2, y + h / 2
            edge = min(cx / fw, 1 - cx / fw, cy / fh, 1 - cy / fh)
            if edge < 0.28:  # near an edge → likely facecam
                corner_faces.append({**f, "corner": c, "area": w * h})
        pool = corner_faces or [{**f, "corner": corner_of_rect(f["bbox"], fw, fh),
                                 "area": f["bbox"][2] * f["bbox"][3]} for f in faces]
        best = max(pool, key=lambda f: f["area"])
        # Expand slightly for padding
        x, y, w, h = best["bbox"]
        pad = int(0.08 * max(w, h))
        rect = (
            max(0, x - pad),
            max(0, y - pad),
            min(fw - max(0, x - pad), w + 2 * pad),
            min(fh - max(0, y - pad), h + 2 * pad),
        )
        return {
            "rect_px": list(rect),
            "rect_norm": list(rect_norm(rect, fw, fh)),
            "corner": best["corner"],
            "method": "face-detect",
            "frame_size": [fw, fh],
        }

    # Corner preset fallback
    preset = CORNER_PRESETS["top-right"]
    rect = parse_facecam_rect(preset, fw, fh)
    return {
        "rect_px": list(rect),
        "rect_norm": list(rect_norm(rect, fw, fh)),
        "corner": "top-right",
        "method": "corner-preset",
        "frame_size": [fw, fh],
    }


def _sample_faces(video_path, fw, fh, duration, sample_frames):
    try:
        import cv2
    except ImportError:
        return []
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    if cascade.empty():
        return []
    faces = []
    times = [duration * (i + 0.5) / sample_frames for i in range(sample_frames)]
    for t in times:
        r = _sh([
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-ss", f"{t:.3f}", "-i", str(video_path),
            "-frames:v", "1", "-f", "image2pipe", "-pix_fmt", "bgr24",
            "-vcodec", "rawvideo", "-",
        ])
        if r.returncode != 0 or not r.stdout:
            continue
        import numpy as np
        expected = fw * fh * 3
        if len(r.stdout) < expected:
            continue
        frame = np.frombuffer(r.stdout[:expected], dtype=np.uint8).reshape((fh, fw, 3))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        dets = cascade.detectMultiScale(gray, 1.1, 4, minSize=(40, 40))
        for (x, y, w, h) in dets:
            faces.append({"bbox": (int(x), int(y), int(w), int(h)), "t": t})
    return faces


def probe_size(video_path):
    r = _sh([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json", str(video_path),
    ], text=True)
    data = json.loads(r.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    return {
        "width": int(stream.get("width") or 1920),
        "height": int(stream.get("height") or 1080),
        "duration": float(fmt.get("duration") or stream.get("duration") or 0),
    }


def hud_safe_gameplay_crop(frame_w: int, frame_h: int, facecam_rect=None,
                           margin_frac: float = 0.04):
    """Gameplay crop that prefers the center / non-facecam region.

    Returns pixel crop (x, y, w, h) for a 9:16 window inside the source, biased
    away from the facecam box and inward from typical HUD edges.
    """
    target_aspect = 9 / 16
    # Start with max 9:16 window
    if frame_w / frame_h > target_aspect:
        h = frame_h
        w = int(h * target_aspect)
    else:
        w = frame_w
        h = int(w / target_aspect)
    # Inset for HUD
    inset_x = int(frame_w * margin_frac)
    inset_y = int(frame_h * margin_frac)
    usable_w = frame_w - 2 * inset_x
    usable_h = frame_h - 2 * inset_y
    w = min(w, usable_w)
    h = min(h, usable_h)
    cx = frame_w // 2
    cy = frame_h // 2
    if facecam_rect:
        fx, fy, fw, fh = facecam_rect
        fcx, fcy = fx + fw / 2, fy + fh / 2
        # Bias crop center away from facecam
        if fcx > frame_w / 2:
            cx = int(frame_w * 0.38)
        else:
            cx = int(frame_w * 0.62)
        if fcy > frame_h / 2:
            cy = int(frame_h * 0.42)
        else:
            cy = int(frame_h * 0.55)
    x = max(inset_x, min(frame_w - inset_x - w, cx - w // 2))
    y = max(inset_y, min(frame_h - inset_y - h, cy - h // 2))
    return (int(x), int(y), int(w), int(h))


def safe_zone_collision(placed_rects, safe=None, canvas_w=OUT_W, canvas_h=OUT_H):
    """Warn when content rects (canvas px) collide with platform UI safe zones.

    placed_rects: list of dicts {name, x, y, w, h} in output canvas pixels.
    Returns list of warning strings.
    """
    safe = safe or DEFAULT_SAFE
    top = int(canvas_h * float(safe.get("top", 0.1)))
    bottom = int(canvas_h * (1.0 - float(safe.get("bottom", 0.3))))
    left = int(canvas_w * float(safe.get("left", 0.06)))
    right = int(canvas_w * (1.0 - float(safe.get("right", 0.1))))
    warnings = []
    for r in placed_rects or []:
        name = r.get("name", "region")
        x, y, w, h = int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])
        if y < top:
            warnings.append(f"{name} overlaps top safe zone (y={y} < {top})")
        if y + h > bottom:
            warnings.append(f"{name} overlaps bottom safe zone (y+h={y + h} > {bottom})")
        if x < left:
            warnings.append(f"{name} overlaps left safe zone (x={x} < {left})")
        if x + w > right:
            warnings.append(f"{name} overlaps right safe zone (x+w={x + w} > {right})")
    return warnings


def punch_in_zoom(peak_t: float, clip_start: float, duration: float,
                  zoom_max: float = 1.18, punch_radius: float = 1.2) -> str:
    """FFmpeg zoompan expression helper for a short reaction punch-in around peak.

    Returns a zoompan filter fragment (caller supplies input pad / output size).
    """
    # Time relative to clip start
    local_peak = max(0.0, float(peak_t) - float(clip_start))
    # Smooth tent around peak: zoom = 1 + (zoom_max-1)*exp(-((t-peak)/r)^2)
    # zoompan uses 'on' (output frame number) and 'zoom'
    # We expose a simpler on-timeline expression using time via `t` when available
    # in zoompan: z='...'
    z = (
        f"min({zoom_max:.3f},1+({zoom_max:.3f}-1)*exp(-pow((t-{local_peak:.3f})"
        f"/{punch_radius:.3f},2)))"
    )
    return (
        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={OUT_W}x{OUT_H}:fps=30"
    )


def active_speaker_crop_rect(
    frame_w: int,
    frame_h: int,
    center=(0.5, 0.5),
    crop_w_frac: float = 0.45,
    crop_h_frac: float = 0.8,
):
    """Pixel crop around a normalized active-speaker center (from active_speaker.py)."""
    cx = float(center[0]) if center is not None else 0.5
    cy = float(center[1]) if center is not None else 0.5
    w = max(2, int(frame_w * crop_w_frac))
    h = max(2, int(frame_h * crop_h_frac))
    # Match output aspect when possible
    target = OUT_W / OUT_H
    if w / max(1, h) > target:
        w = int(h * target)
    else:
        h = int(w / target)
    x = int(cx * frame_w - w / 2)
    y = int(cy * frame_h - h / 2)
    x = max(0, min(frame_w - w, x))
    y = max(0, min(frame_h - h, y))
    return (x, y, w, h)


def compute_layout_geometry(
    layout: str,
    frame_w: int,
    frame_h: int,
    facecam_rect=None,
    out_w: int = OUT_W,
    out_h: int = OUT_H,
    safe=None,
    active_center=None,
) -> dict:
    """Compute regions and an FFmpeg filter graph sketch for a named layout.

    ``active_center`` (normalized cx, cy) steers the ``face`` crop via
    active-speaker virtual camera when provided.
    """
    layout = (layout or "gameplay-only").lower()
    if layout not in LAYOUTS:
        raise ValueError(f"Unknown layout {layout!r}; choose from {LAYOUTS}")

    fc = None
    if facecam_rect is not None:
        fc = parse_facecam_rect(facecam_rect, frame_w, frame_h)

    gameplay_crop = hud_safe_gameplay_crop(frame_w, frame_h, fc)
    if layout == "face" and active_center is not None:
        gameplay_crop = active_speaker_crop_rect(frame_w, frame_h, active_center)
    regions = {}
    warnings = []

    if layout == "gameplay-only":
        regions["gameplay"] = {
            "src": list(gameplay_crop),
            "dst": [0, 0, out_w, out_h],
        }
        vf = (
            f"crop={gameplay_crop[2]}:{gameplay_crop[3]}:{gameplay_crop[0]}:{gameplay_crop[1]},"
            f"scale={out_w}:{out_h}"
        )
    elif layout == "face":
        # Full-frame face crop (talking-head style): center 9:16
        regions["face"] = {"src": list(gameplay_crop), "dst": [0, 0, out_w, out_h]}
        vf = (
            f"crop={gameplay_crop[2]}:{gameplay_crop[3]}:{gameplay_crop[0]}:{gameplay_crop[1]},"
            f"scale={out_w}:{out_h}"
        )
    elif layout == "blur-fit":
        regions["foreground"] = {"dst": [0, 0, out_w, out_h], "fit": "contain"}
        regions["background"] = {"dst": [0, 0, out_w, out_h], "fit": "cover-blur"}
        vf = (
            f"[0:v]split[a][b];"
            f"[a]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},boxblur=30:3,eq=brightness=-0.08[bg];"
            f"[b]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    elif layout == "facecam-top":
        # Gameplay lower 70%, facecam strip on top 30%
        cam_h = int(out_h * 0.30)
        regions["facecam"] = {"dst": [0, 0, out_w, cam_h]}
        regions["gameplay"] = {"src": list(gameplay_crop), "dst": [0, cam_h, out_w, out_h - cam_h]}
        vf = _stack_facecam_filter(fc, gameplay_crop, frame_w, frame_h, out_w, out_h, top=True)
    elif layout == "facecam-bottom":
        cam_h = int(out_h * 0.30)
        regions["gameplay"] = {"src": list(gameplay_crop), "dst": [0, 0, out_w, out_h - cam_h]}
        regions["facecam"] = {"dst": [0, out_h - cam_h, out_w, cam_h]}
        vf = _stack_facecam_filter(fc, gameplay_crop, frame_w, frame_h, out_w, out_h, top=False)
    elif layout == "facecam-overlay":
        # Gameplay full-bleed; facecam PiP top-right inside safe zone
        pip_w, pip_h = int(out_w * 0.34), int(out_h * 0.22)
        pip_x = out_w - pip_w - int(out_w * 0.04)
        pip_y = int(out_h * 0.12)
        regions["gameplay"] = {"src": list(gameplay_crop), "dst": [0, 0, out_w, out_h]}
        regions["facecam"] = {"dst": [pip_x, pip_y, pip_w, pip_h]}
        vf = _overlay_facecam_filter(fc, gameplay_crop, out_w, out_h, pip_x, pip_y, pip_w, pip_h)
    elif layout == "split-2up":
        # Side-by-side stacked as two vertical halves (left/right speakers)
        half = out_h // 2
        regions["speaker_a"] = {"dst": [0, 0, out_w, half]}
        regions["speaker_b"] = {"dst": [0, half, out_w, out_h - half]}
        vf = (
            f"[0:v]split[a][b];"
            f"[a]crop={gameplay_crop[2]}:{gameplay_crop[3]}:{gameplay_crop[0]}:{gameplay_crop[1]},"
            f"scale={out_w}:{half}[top];"
            f"[b]scale={out_w}:{out_h - half}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h - half}[bot];"
            f"[top][bot]vstack=inputs=2"
        )
    elif layout == "stacked-2speaker":
        half = out_h // 2
        regions["speaker_a"] = {"dst": [0, 0, out_w, half]}
        regions["speaker_b"] = {"dst": [0, half, out_w, out_h - half]}
        # Caption seam sits on the horizontal join between speakers.
        regions["caption_seam"] = {
            "dst": [int(out_w * 0.06), half - int(out_h * 0.04),
                    int(out_w * 0.88), int(out_h * 0.08)],
            "anchor": "seam",
        }
        vf = (
            f"[0:v]split[a][b];"
            f"[a]crop=iw/2:ih:0:0,scale={out_w}:{half}[top];"
            f"[b]crop=iw/2:ih:iw/2:0,scale={out_w}:{out_h - half}[bot];"
            f"[top][bot]vstack=inputs=2"
        )
    else:  # pragma: no cover - guarded by LAYOUTS check
        raise ValueError(layout)

    placed = []
    for name, reg in regions.items():
        if "dst" in reg:
            x, y, w, h = reg["dst"]
            # dst stored as [x,y,w,h] OR [x,y,x2,y2] — normalize to x,y,w,h
            if name in ("facecam", "gameplay", "face", "foreground", "speaker_a", "speaker_b"):
                if w > out_w:  # likely x2,y2 form from facecam-top gameplay
                    pass
            # Our dst uses [x, y, w, h] consistently except we used [0, cam_h, out_w, out_h-cam_h]
            # which is x,y,w,h — good.
            placed.append({"name": name, "x": x, "y": y, "w": w, "h": h})

    # Fix gameplay dst for facecam-top/bottom where third/fourth were width/height already
    warnings = safe_zone_collision(placed, safe=safe, canvas_w=out_w, canvas_h=out_h)

    return {
        "layout": layout,
        "frame_size": [frame_w, frame_h],
        "output_size": [out_w, out_h],
        "facecam_rect": list(fc) if fc else None,
        "gameplay_crop": list(gameplay_crop),
        "regions": regions,
        "vf": vf,
        "safe_zone_warnings": warnings,
    }


def _stack_facecam_filter(fc, gameplay_crop, fw, fh, out_w, out_h, top=True):
    cam_h = int(out_h * 0.30)
    play_h = out_h - cam_h
    gx, gy, gw, gh = gameplay_crop
    if fc:
        fx, fy, fww, fhh = fc
        cam = f"crop={fww}:{fhh}:{fx}:{fy},scale={out_w}:{cam_h}"
    else:
        # Use top-right preset region of source
        px, py, pw, ph = parse_facecam_rect(CORNER_PRESETS["top-right"], fw, fh)
        cam = f"crop={pw}:{ph}:{px}:{py},scale={out_w}:{cam_h}"
    play = f"crop={gw}:{gh}:{gx}:{gy},scale={out_w}:{play_h}"
    if top:
        return (
            f"[0:v]split[c][g];"
            f"[c]{cam}[cam];"
            f"[g]{play}[play];"
            f"[cam][play]vstack=inputs=2"
        )
    return (
        f"[0:v]split[c][g];"
        f"[c]{cam}[cam];"
        f"[g]{play}[play];"
        f"[play][cam]vstack=inputs=2"
    )


def _overlay_facecam_filter(fc, gameplay_crop, out_w, out_h, pip_x, pip_y, pip_w, pip_h):
    gx, gy, gw, gh = gameplay_crop
    play = f"crop={gw}:{gh}:{gx}:{gy},scale={out_w}:{out_h}[play]"
    if fc:
        fx, fy, fww, fhh = fc
        cam = f"crop={fww}:{fhh}:{fx}:{fy},scale={pip_w}:{pip_h}[cam]"
    else:
        cam = f"scale={pip_w}:{pip_h}[cam]"
    return (
        f"[0:v]split[g][c];"
        f"[g]{play};"
        f"[c]{cam};"
        f"[play][cam]overlay={pip_x}:{pip_y}"
    )


def apply_layout(video_path, output_path, layout: str, facecam_rect=None,
                 punch_peak_t=None, clip_start=0.0):
    """Render a layout to output_path via FFmpeg."""
    size = probe_size(video_path)
    geo = compute_layout_geometry(
        layout, size["width"], size["height"], facecam_rect=facecam_rect
    )
    vf = geo["vf"]
    if punch_peak_t is not None and layout in ("gameplay-only", "face"):
        zp = punch_in_zoom(punch_peak_t, clip_start, duration=size.get("duration") or 30)
        vf = vf + "," + zp

    use_complex = ("[0:v]" in vf) or ("split" in vf) or ("vstack" in vf) or ("overlay" in vf)
    cmd = ["ffmpeg", "-y", "-i", str(video_path)]
    if use_complex:
        cmd.extend(["-filter_complex", vf])
    else:
        cmd.extend(["-vf", vf])
    cmd.extend([
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", "-movflags", "+faststart",
        str(output_path),
    ])
    r = _sh(cmd, text=True)
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        raise SystemExit(f"layout render failed for {layout}")
    return geo


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["geometry", "detect-facecam"], help="Action")
    parser.add_argument("--video", help="Input video (for detect-facecam)")
    parser.add_argument("--layout", choices=list(LAYOUTS), default="gameplay-only")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--facecam-rect", default=None,
                       help="x,y,w,h pixels or normalized 0-1")
    parser.add_argument("--out", required=True, help="Output JSON")
    args = parser.parse_args()

    if args.action == "detect-facecam":
        if not args.video:
            print("--video required for detect-facecam", file=sys.stderr)
            sys.exit(1)
        doc = detect_facecam_box(args.video, manual_rect=args.facecam_rect)
    else:
        doc = compute_layout_geometry(
            args.layout, args.width, args.height, facecam_rect=args.facecam_rect
        )
    Path(args.out).write_text(json.dumps(doc, indent=2))
    print(f"Wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
