#!/usr/bin/env python3
"""CapCut-style auto-cut engine: a beat-locked 9:16 recap from a clip folder, a photo folder and one track.
An OPTION (references/capcut-style.md), never the default route. Free and offline: ffmpeg + numpy (scipy, librosa,
OpenCV YuNet and RapidOCR are used when installed). No network, no paid generation, no keys. No text is ever drawn.

  capcut_cut.py plan   --clips DIR --photos DIR --track FILE [--chapters chapters.json] [--bpm auto|N] [--bars 30]
                       [--grade default|punchy|none] [--hook pan|tilt-up] [--seed 1] -o plan.json
  capcut_cut.py render plan.json -o out.mp4 [--draft]            # --draft: 540x960, same cut frames, never exportable
  capcut_cut.py qa     out.mp4 plan.json -o qa.json [--adjudication adjudication.json]
                                                                 # exit 1 on any FAIL or unreviewed flag (fail-closed)

Plan: constant-BPM kick-phase grid (capcut_beatfit.fit), trimmed so beat 0 is t 0 on a kick past the intro; a motion
scan of every clip (phase correlation on 96-wide gray); a seeded slot plan (hook 8-9 beats and strictly longest,
photo holds of `photo_hold_beats`, a people-chapter burst, standard videos, exit tilt 6-8 beats); media assignment
(real moves first, virtual pans/tilts flagged real_motion=false); whip seams between video shots.
Render: each shot to an exact frame count on round(beat*60/BPM*30) boundaries, piped into one H.264 CRF 19 encode;
the trimmed track loudnormed two-pass linear to -14 LUFS / TP -1.7 and verified on the encoded file (<= -1.5 dBTP).
QA: every number in the recipe's QA table, plus the YuNet safe-zone check and the RapidOCR no-text check.
When a detector is not installed the check FAILS (it cannot be claimed); see references/capcut-style.md.
"""
import argparse, fnmatch, json, math, os, random, re, shutil, statistics, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import capcut_beatfit  # noqa: E402

W, H, FPS = 1080, 1920, 30
DRAFT_W, DRAFT_H = 540, 960
DRAFT_TAG = "reelsmith-capcut-draft"
CHAPTERS = ["venue", "booth", "people", "moment", "expo", "close"]
CHAPTER_BEATS = {"venue": 24, "booth": 26, "people": 18, "moment": 9, "expo": 22, "close": 10}  # recipe midpoints
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
PHOTO_EXT = {".jpg", ".jpeg", ".png"}
SAFE_TOP, SAFE_BOTTOM = 220, 1248            # faces fully inside y 220-1248 (bottom 672 px clear)
RAIL_X, RAIL_Y = 850, 845                    # right rail: x+w > 850 and y+h > 845 is on the rail
MINOR_FACE_W = 54                            # faces narrower than this are reported as minor
COMPOSE_MARGIN = 24
MOTION_MIN = 0.15                            # px/frame at 96 wide: "moving"
SCAN_W = 96
WHIP_RAMP = [8, 24, 50, 90]
TOL_S = 0.034                                # +-1 frame at 30 fps
GRADES = {
    "default": "eq=contrast=1.08:saturation=1.55:gamma=1.06:brightness=0.02,"
               "curves=m='0/0.01 0.25/0.21 0.5/0.54 0.75/0.83 1/1',unsharp=5:5:0.5:5:5:0",
    "punchy": "eq=contrast=1.10:saturation=1.45:gamma=1.04,curves=m='0/0 0.2/0.16 0.5/0.52 0.8/0.86 1/1'",
    "none": "",
}
FORBIDDEN_FILTERS = re.compile(r"(drawtext|subtitles|\bass=|drawbox)")
TWIN_RE = re.compile(r"(?:-2|[-_ ](?:copy|bw|b&w|mono|gray|grey)|\s*\(\d+\))$", re.I)   # "-2" exports, copies, B&W


# ----------------------------------------------------------------------------------------------- media helpers
def sh(cmd, log=None, **kw):
    if log is not None:
        log.append([str(c) for c in cmd])
    return subprocess.run([str(c) for c in cmd], capture_output=True, **kw)


def probe(path):
    r = sh(["ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height,r_frame_rate,nb_frames:stream_tags=rotate:stream_side_data=rotation:format=duration",
            "-of", "json", path])
    js = json.loads(r.stdout or b"{}")
    vs = next((s for s in js.get("streams", []) if s.get("codec_type") == "video"), None)
    if vs is None:
        raise SystemExit(f"no video stream in {path}")
    rot = 0
    for sd in vs.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    if not rot and vs.get("tags", {}).get("rotate"):
        rot = int(vs["tags"]["rotate"])
    w, h = int(vs["width"]), int(vs["height"])
    if abs(rot) % 180 == 90:
        w, h = h, w
    n, d = (vs.get("r_frame_rate") or "30/1").split("/")
    return {"w": w, "h": h, "rot": rot, "fps": float(n) / float(d or 1), "duration": float(js.get("format", {}).get("duration") or 0),
            "audio": any(s.get("codec_type") == "audio" for s in js.get("streams", []))}


def exif_orientation(path):
    """EXIF orientation tag (1-8) of a JPEG, read without PIL. 1 when absent."""
    try:
        data = Path(path).read_bytes()[:131072]
    except OSError:
        return 1
    if data[:2] != b"\xff\xd8":
        return 1
    i = 2
    while i + 4 < len(data):
        if data[i] != 0xFF:
            return 1
        marker, seg = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
            t = i + 10; bo = "little" if data[t:t + 2] == b"II" else "big"
            ifd = t + int.from_bytes(data[t + 4:t + 8], bo)
            for k in range(int.from_bytes(data[ifd:ifd + 2], bo)):
                e = ifd + 2 + 12 * k
                if int.from_bytes(data[e:e + 2], bo) == 0x0112:
                    v = int.from_bytes(data[e + 8:e + 10], bo)
                    return v if 1 <= v <= 8 else 1
            return 1
        if marker == 0xDA:
            return 1
        i += 2 + seg
    return 1


EXIF_VF = {1: "", 2: "hflip", 3: "hflip,vflip", 4: "vflip", 5: "transpose=0", 6: "transpose=1", 7: "transpose=3", 8: "transpose=2"}


def raw_frames(inputs, vf, w, h, pix="gray", extra=None):
    """Yield decoded frames (uint8 numpy) from ffmpeg. inputs: list of input args; vf must output exactly w x h."""
    bpp = {"gray": 1, "rgb24": 3, "bgr24": 3}[pix]
    cmd = ["ffmpeg", "-v", "error", *inputs, "-vf", vf, *(extra or []), "-f", "rawvideo", "-pix_fmt", pix, "-"]
    p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = w * h * bpp
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            a = np.frombuffer(buf, np.uint8)
            yield a.reshape(h, w) if bpp == 1 else a.reshape(h, w, 3)
    finally:
        p.stdout.close(); p.wait()


def phase_corr(a, b, win=None):
    """Shift of b relative to a (content motion, px) by phase correlation, with parabolic sub-pixel peak; and peak height."""
    if win is None:
        win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    A = np.fft.fft2((a - a.mean()) * win); B = np.fft.fft2((b - b.mean()) * win)
    R = B * np.conj(A); R /= np.abs(R) + 1e-9
    r = np.fft.ifft2(R).real
    iy, ix = np.unravel_index(np.argmax(r), r.shape)
    def sub(v_m, v_0, v_p):
        den = v_m - 2 * v_0 + v_p
        return 0.0 if abs(den) < 1e-12 else 0.5 * (v_m - v_p) / den
    hh, ww = r.shape
    dx = ix + sub(r[iy, (ix - 1) % ww], r[iy, ix], r[iy, (ix + 1) % ww])
    dy = iy + sub(r[(iy - 1) % hh, ix], r[iy, ix], r[(iy + 1) % hh, ix])
    if dx > ww / 2: dx -= ww
    if dy > hh / 2: dy -= hh
    return float(dx), float(dy), float(r[iy, ix])


def scan_h(w, h, sw=SCAN_W):
    return max(2, int(round(sw * h / w / 2)) * 2)


# ----------------------------------------------------------------------------------------------- inputs
def chapter_of(name, chapters_map, order_idx, n_total):
    if chapters_map:
        for ch, globs in chapters_map.items():
            if any(fnmatch.fnmatch(name, g) or fnmatch.fnmatch(name.lower(), g.lower()) for g in globs):
                return ch
        return None
    m = re.match(r"^\d+-([a-z]+)_", name, re.I)
    if m and m.group(1).lower() in CHAPTERS:
        return m.group(1).lower()
    return CHAPTERS[min(len(CHAPTERS) - 1, order_idx * len(CHAPTERS) // max(1, n_total))]


def assign_chapters(files, chapters_map, warnings, kind):
    out = {}
    for i, f in enumerate(files):
        ch = chapter_of(f.name, chapters_map, i, len(files))
        if ch is None or ch not in CHAPTERS:
            warnings.append(f"{kind} {f.name}: no chapter matched; put in expo")
            ch = "expo"
        out[f.name] = ch
    return out


def text_flags(gray):
    """needs_human_look heuristics on a 360-wide gray frame (0-1): whiteboard-like bright planar region, text-ish print."""
    hh, ww = gray.shape; bs = 16; reasons = []
    nby, nbx = hh // bs, ww // bs
    blk = gray[:nby * bs, :nbx * bs].reshape(nby, bs, nbx, bs).transpose(0, 2, 1, 3)
    mean, std = blk.mean(axis=(2, 3)), blk.std(axis=(2, 3))
    planar = (mean > 0.8) & (std < 0.035)
    if planar.size and _largest_component(planar) >= 0.06 * planar.size:
        reasons.append("whiteboard-like bright planar region")
    gx = np.abs(np.diff(gray, axis=1))[:nby * bs, :nbx * bs - 1]
    gxp = np.pad(gx, ((0, 0), (0, 1)))
    gb = gxp.reshape(nby, bs, nbx, bs).transpose(0, 2, 1, 3)
    dens = (gb > 0.25).mean(axis=(2, 3))
    texty = (dens > 0.12) & (std > 0.18)
    run = 0
    for row in texty:
        r = 0
        for v in row:
            r = r + 1 if v else 0
            run = max(run, r)
    if run >= 3:
        reasons.append("text-ish high-frequency print")
    return reasons


def _largest_component(mask):
    seen = np.zeros_like(mask, bool); best = 0
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        st = [(y0, x0)]; seen[y0, x0] = True; n = 0
        while st:
            y, x = st.pop(); n += 1
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < mask.shape[0] and 0 <= xx < mask.shape[1] and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True; st.append((yy, xx))
        best = max(best, n)
    return best


def load_crop_sidecar(path):
    sc = Path(str(path)[: -len(Path(path).suffix)] + ".crop.json")
    if sc.exists():
        c = json.loads(sc.read_text())
        return {k: int(c[k]) for k in ("x", "y", "w", "h")}
    return None


def scan_clip(path, crop=None):
    """Per-frame motion scan at 96 wide, 30 fps: dx, dy (content motion), sharpness, internal cut, blank."""
    info = probe(path)
    w, h = (crop["w"], crop["h"]) if crop else (info["w"], info["h"])
    sh_ = scan_h(w, h)
    vf = (f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}," if crop else "") + f"fps={FPS},scale={SCAN_W}:{sh_}:flags=area"
    frames = [f.astype(np.float64) / 255 for f in raw_frames(["-i", path], vf, SCAN_W, sh_)]
    win = np.outer(np.hanning(sh_), np.hanning(SCAN_W))
    dx, dy, cut = [], [], []
    for a, b in zip(frames, frames[1:]):
        x, y, pk = phase_corr(a, b, win)
        mad = float(np.abs(a - b).mean())
        dx.append(x); dy.append(y); cut.append(bool(mad > 0.12 and pk < 0.15))
    sharp = [float(np.abs(np.diff(f, axis=1)).mean() + np.abs(np.diff(f, axis=0)).mean()) for f in frames]
    blank = [bool(f.mean() > 0.92 or f.std() < 0.02) for f in frames]
    return {"w": w, "h": h, "frames": len(frames), "dx": dx, "dy": dy, "cut": cut, "sharp": sharp, "blank": blank,
            "duration": info["duration"], "rot": info["rot"]}


def best_window(scan, n, used=(), want_axis=None, want_sign=None, step=2):
    """Best n-frame window: constant-velocity motion at both ends, sharp, no blank frame, no internal cut.
    Returns dict(start, real_motion, axis, sign, speed) or None if the clip is shorter than n frames."""
    F = scan["frames"]
    if F < n + 1:
        return None
    dx, dy = np.array(scan["dx"] + [0.0]), np.array(scan["dy"] + [0.0])
    cut, blank, sharp = np.array(scan["cut"] + [False]), np.array(scan["blank"]), np.array(scan["sharp"])
    smax = sharp.max() or 1.0
    best = None
    for s in range(0, F - n + 1, step):
        e = s + n
        if cut[s:e - 1].any() or blank[s:e].any():
            continue
        vx, vy = dx[s:e - 1], dy[s:e - 1]
        sp = np.hypot(vx, vy)
        head, tail = sp[:4].mean(), sp[-4:].mean()
        axis = "x" if np.abs(vx).mean() >= np.abs(vy).mean() else "y"
        v = vx if axis == "x" else vy
        sign = 1 if v.mean() >= 0 else -1
        consistent = (np.sign(v) == sign).mean() if len(v) else 0
        cv = v.std() / (abs(v.mean()) + 1e-6)
        moving = head >= MOTION_MIN and tail >= MOTION_MIN and consistent >= 0.8 and abs(v.mean()) >= MOTION_MIN
        score = 2.0 * moving + min(1.0, abs(v.mean())) - 0.3 * min(cv, 3) + 0.3 * sharp[s:e].mean() / smax
        if want_axis and moving:
            score += 1.5 if (axis == want_axis and (want_sign is None or sign == want_sign)) else -1.0
        for (a, b) in used:
            ov = max(0, min(e, b) - max(s, a))
            score -= 1.5 * ov / n
        if best is None or score > best[0] + 1e-9:
            best = (score, dict(start=s, real_motion=bool(moving), axis=axis, sign=sign, speed=round(float(abs(v.mean())), 3)))
    return best[1] if best else None


def thumb(path, orient, size=32):
    vf = (EXIF_VF[orient] + "," if EXIF_VF[orient] else "") + f"scale={size}:{size}:flags=area"
    fr = list(raw_frames(["-noautorotate", "-i", path], vf, size, size, "rgb24", ["-frames:v", "1"]))
    return fr[0].astype(np.float64) / 255 if fr else np.zeros((size, size, 3))


def colorfulness(t):
    return float((np.abs(t[..., 0] - t[..., 1]) + np.abs(t[..., 1] - t[..., 2])).mean())


def collect_photos(pdir, warnings):
    """Photos in folder order; twins (-2 / copy suffix, same base id) and B&W duplicates collapse to the colour variant;
    B&W-only photos are left out."""
    files = sorted(p for p in Path(pdir).iterdir() if p.suffix.lower() in PHOTO_EXT)
    meta = {}
    for p in files:
        o = exif_orientation(p)
        info = probe(p)
        w, h = (info["h"], info["w"]) if o in (5, 6, 7, 8) else (info["w"], info["h"])
        t = thumb(p, o)
        focus = None
        fs = p.with_suffix(".focus.json")
        if fs.exists():
            focus = float(json.loads(fs.read_text()).get("focus_x"))
        meta[p.name] = dict(path=str(p), w=w, h=h, orient=o, color=colorfulness(t), gray=t.mean(axis=2), focus_x=focus,
                            base=TWIN_RE.sub("", p.stem).lower())
    names = list(meta)
    groups = {}
    for n in names:
        groups.setdefault(meta[n]["base"], []).append(n)
    keep, dropped = [], []
    for base, g in groups.items():
        g.sort(key=lambda n: (-(meta[n]["color"] > 0.03), len(n), n))
        keep.append(g[0]); dropped += [(n, f"twin of {g[0]}") for n in g[1:]]
    # B&W copies under another name: grayscale photo whose luma thumbnail matches a colour photo
    colour = [n for n in keep if meta[n]["color"] > 0.03]
    for n in list(keep):
        if meta[n]["color"] > 0.03:
            continue
        a = meta[n]["gray"].ravel(); twin = None
        for c in colour:
            b = meta[c]["gray"].ravel()
            if a.std() > 1e-6 and b.std() > 1e-6 and np.corrcoef(a, b)[0, 1] > 0.95:
                twin = c; break
        keep.remove(n)
        dropped.append((n, f"B&W copy of {twin}" if twin else "B&W-only photo (recipe keeps colour photos only)"))
    keep = [n for n in names if n in keep]                 # folder order
    for n, why in dropped:
        warnings.append(f"photo {n} left out: {why}")
    for n in meta:
        meta[n].pop("gray", None)
    return [meta[n] for n in keep], dropped


# ----------------------------------------------------------------------------------------------- beat grid
def photo_hold_beats(bpm):
    """Revision 2: clamp(round(0.7*BPM/60*2)/2, ceil(0.5*BPM/60*2)/2, floor(1.0*BPM/60*2)/2)."""
    lo = math.ceil(0.5 * bpm / 60 * 2) / 2; hi = math.floor(1.0 * bpm / 60 * 2) / 2
    return max(lo, min(hi, round(0.7 * bpm / 60 * 2) / 2))


def burst_hold_beats(bpm):
    """Burst photos: the shortest half-beat hold that is still >= 0.5 s (1 beat at <= 120 BPM, else 1.5)."""
    return math.ceil(0.5 * bpm / 60 * 2) / 2


def beat_grid(track, bpm="auto", bars=30, warnings=None):
    warnings = warnings if warnings is not None else []
    g = capcut_beatfit.fit(track, bpm=None if str(bpm) == "auto" else float(bpm), seconds=600)
    if g["kick_R"] < 0.25:
        warnings.append(f"kick_R < 0.25 ({g['kick_R']}): no clear kick; ask for a steadier track or label the cut loose")
    L = 60 / g["bpm"]; need = bars * 4
    y, sr = capcut_beatfit.load(track, 8000)
    T = len(y) / sr
    n_beats = int((T - g["phase_s"]) / L)
    last_start = n_beats - need - 1
    if last_start < 0:
        raise SystemExit(f"track too short: {bars} bars need {need * L:.1f}s after the first kick, track has {T - g['phase_s']:.1f}s")
    blk = int(0.4 * sr)
    rms = np.array([np.sqrt(np.mean(y[i:i + blk] ** 2) + 1e-12) for i in range(0, len(y) - blk, blk)])
    db = 20 * np.log10(rms)
    best = None
    intro = min(8.0, last_start * L)
    for sb in range(0, last_start + 1, 4):
        t0 = g["phase_s"] + sb * L
        if t0 < intro - 1e-6 and sb + 4 <= last_start:
            continue
        a, b = int(t0 / 0.4), int((t0 + need * L) / 0.4)
        seg = db[a:b]
        if len(seg) < 4:
            continue
        spread = float(np.percentile(seg, 95) - np.percentile(seg, 5))
        if best is None or spread < best[0] - 0.05:
            best = (spread, sb)
    sb = best[1] if best else 0
    start = g["phase_s"] + sb * L
    return dict(bpm=g["bpm"], phase=g["phase_s"], kick_R=g["kick_R"], start_beat=sb,
                atrim={"start": round(start, 4), "duration": round(need * L, 4), "fade_out": 0.45}), warnings


# ----------------------------------------------------------------------------------------------- slot plan
def shot_count_range(bars):
    return round(28 * bars / 30), round(36 * bars / 30)


def chapter_bounds(total, exit_beats, present):
    """Beat ranges per chapter (recipe midpoints scaled), boundaries rounded to bar lines; chapters with no media drop."""
    chs = [c for c in CHAPTERS if c in present] or ["venue"]
    tot = sum(CHAPTER_BEATS[c] for c in chs); avail = total - exit_beats
    bounds, acc = {}, 0.0; prev = 0
    for i, c in enumerate(chs):
        acc += CHAPTER_BEATS[c] * avail / tot
        end = avail if i == len(chs) - 1 else max(prev + 4, int(round(acc / 4)) * 4)
        bounds[c] = (prev, min(end, avail)); prev = min(end, avail)
    last = chs[-1]
    bounds[last] = (bounds[last][0], total)                  # the exit belongs to the last chapter
    return bounds


def chapter_at(beat, bounds):
    for c, (a, b) in bounds.items():
        if a <= beat < b:
            return c
    return list(bounds)[-1]


def validate_slots(slots, bpm, bars, short_photos=False):
    L = 60 / bpm; errs = []
    secs = [s["beats"] * L for s in slots]
    lo, hi = shot_count_range(bars)
    if not lo <= len(slots) <= hi: errs.append(f"{len(slots)} shots, want {lo}-{hi}")
    med = statistics.median(secs)
    if not 0.7 <= med <= 2.0: errs.append(f"median {med:.2f}s")
    share = sum(1 for s in secs if s <= 1.0 + 1e-9) / len(secs)
    if not 0.4 <= share <= 0.6: errs.append(f"{share:.0%} of shots <= 1.0 s")
    hook = slots[0]["beats"]
    if any(s["beats"] >= hook for s in slots[1:]): errs.append("hook not strictly longest")
    if not 3.5 <= hook * L <= 4.5: errs.append(f"hook {hook * L:.2f}s")
    if slots[-1]["beats"] >= hook: errs.append("exit not shorter than hook")
    for s in slots:
        if s["type"] == "photo" and not (0.5 - 1 / FPS <= s["beats"] * L <= 1.0 + 1 / FPS):
            errs.append(f"photo hold {s['beats'] * L:.2f}s")
    run_v = run_p = 0
    for s in slots:
        if s["type"] == "photo":
            run_p += 1; run_v = 0
            if run_p > 4 and not s.get("burst"): errs.append("more than 4 photos in a row")
        else:
            run_v += 1; run_p = 0
            if run_v > 2 and not short_photos: errs.append("more than 2 videos in a row")
            if abs(s["start_beat"] - round(s["start_beat"])) > 1e-9: errs.append("video starts on a half-beat")
    return errs


def plan_slots(bpm, bars, seed, bounds, photo_pool, warnings):
    """Seeded slot sequence: hook, (photo unit, 1-2 videos)*, exit. photo_pool: {chapter: n photos}."""
    L = 60 / bpm; total = bars * 4
    hook = next((b for b in (9, 8, 10, 11, 12, 7) if 3.5 <= b * L <= 4.5), 9)
    exit_opts = [e for e in (8, 7, 6) if e < hook]
    ex = next((e for e in exit_opts if (total - e) % 4 == 0), exit_opts[0] if exit_opts else hook - 1)
    ph, bh = photo_hold_beats(bpm), burst_hold_beats(bpm)
    people_burst = photo_pool.get("people", 0) >= 4
    total_photos = sum(photo_pool.values())
    rng = random.Random(seed)
    best, valid = None, []
    for attempt in range(6000):
        want_burst = people_burst and attempt < 4000
        if attempt == 4000 and valid:              # burst plans found: do not mix in plans without one
            break
        slots = [dict(type="video", role="hook", beats=hook, start_beat=0)]
        pos, run_v, pool = float(hook), 1, dict(photo_pool)
        used_burst, ok = False, True
        lens = [6, 6, 5, 5, 5, 4, 4, 3, 2] if attempt % 3 else [6, 5, 5, 4, 4, 4, 3, 3, 2]
        while pos < total - ex - 1e-9:
            rem = total - ex - pos
            ch = chapter_at(pos, bounds)
            reserve = 4 if want_burst and not used_burst and CHAPTERS.index(ch) < CHAPTERS.index("people") else 0
            avail = sum(max(0, v - (reserve if c == "people" else 0)) for c, v in pool.items()
                        if CHAPTERS.index(c) >= CHAPTERS.index(ch))
            photos_left = avail >= 2
            can_photo = run_v >= 1 and photos_left and rem >= 2 * ph
            burst_here = want_burst and not used_burst and ch == "people" and pool.get("people", 0) >= 4 and rem >= 4 * bh
            take_photo = can_photo and (run_v >= 2 or burst_here or rng.random() < 0.3)
            if take_photo:
                n, hb = (4, bh) if burst_here else (2, ph)
                if n * hb > rem + 1e-9:
                    n, hb = 2, ph
                for k in range(n):
                    slots.append(dict(type="photo", beats=hb, start_beat=pos, burst=n == 4))
                    pos += hb
                    for c in CHAPTERS[CHAPTERS.index(ch):]:
                        if pool.get(c, 0) > (reserve if c == "people" else 0):
                            pool[c] -= 1; break
                used_burst |= n == 4
                run_v = 0
                continue
            if run_v >= 2 and photos_left:
                ok = False; break
            if rem <= 6 and rem >= 2 and abs(rem - round(rem)) < 1e-9:
                b = int(round(rem))
            else:
                b = rng.choice(lens)
                if rem - b < 2 and rem - b != 0:
                    b = int(rem - 2) if rem - 2 >= 2 else int(rem)
            if b < 2 or b > 6:
                ok = False; break
            slots.append(dict(type="video", beats=b, start_beat=pos)); pos += b; run_v += 1
        if not ok or abs(pos - (total - ex)) > 1e-9:
            continue
        left = sum(pool.values()) >= 2
        if run_v >= 2 and left:
            continue
        slots.append(dict(type="video", role="exit", beats=ex, start_beat=pos))
        if want_burst and not used_burst:
            continue
        errs = validate_slots(slots, bpm, bars, short_photos=total_photos < 8)
        if not errs:
            valid.append(slots)
            if len(valid) >= 40:
                break
            continue
        if best is None or len(errs) < len(best[1]):
            best = (slots, errs)
    if valid:                                      # among valid plans, the one nearest ~32 shots (30 bars) wins
        target = 32 * bars / 30
        best = (min(valid, key=lambda v: abs(len(v) - target)), [])
    if best is None:
        raise SystemExit(f"could not build a slot plan for {bars} bars at {bpm} BPM with {total_photos} photos")
    slots, errs = best
    for e in errs:
        warnings.append(f"slot plan: {e}")
    for s in slots:
        s["chapter"] = chapter_at(s["start_beat"], bounds)
    return slots, hook, ex, ph, bh


# ----------------------------------------------------------------------------------------------- detectors
def face_detector():
    """fn(rgb uint8 HxWx3) -> [(x, y, w, h, conf)] with YuNet (conf >= 0.6), or None when OpenCV or the model is missing.
    Model: models/stream/face_detection_yunet_2023mar.onnx (scripts/fetch_models.py --yunet) or $REELSMITH_YUNET."""
    try:
        import cv2
    except ImportError:
        return None
    model = Path(os.environ.get("REELSMITH_YUNET") or REPO / "models" / "stream" / "face_detection_yunet_2023mar.onnx")
    if not model.exists():
        return None
    def detect(rgb):
        img = np.ascontiguousarray(rgb[..., ::-1])
        det = cv2.FaceDetectorYN.create(str(model), "", (img.shape[1], img.shape[0]), 0.6, 0.3, 5000)
        _, faces = det.detect(img)
        return [(float(f[0]), float(f[1]), float(f[2]), float(f[3]), float(f[-1])) for f in (faces if faces is not None else [])]
    detect.name = "yunet"
    return detect


def ocr_engine():
    """fn(rgb) -> [(x, y, w, h, conf, text)] with RapidOCR, or None when it is not installed."""
    eng = None
    for mod in ("rapidocr_onnxruntime", "rapidocr"):
        try:
            eng = __import__(mod).RapidOCR(); break
        except Exception:
            continue
    if eng is None:
        return None
    def read(rgb):
        res = eng(np.ascontiguousarray(rgb[..., ::-1]))
        res = res[0] if isinstance(res, tuple) else getattr(res, "boxes", None) and list(zip(res.boxes, res.txts, res.scores))
        out = []
        for box, text, conf in res or []:
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            out.append((min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys), float(conf), str(text)))
        return out
    read.name = "rapidocr"
    return read


def ocr_hits(boxes, scale=1.0):
    """Recipe hit rule: conf >= 0.6, >= 3 alphanumerics, height >= 20 px (output pixels)."""
    return [b for b in boxes if b[4] >= 0.6 and sum(ch.isalnum() for ch in b[5]) >= 3 and b[3] * scale >= 20]


def face_zone(x, y, w, h, margin=0):
    """'ok', 'minor' (< 54 px wide, reported only) or the reason it fails the safe zone (1080x1920 pixels)."""
    x, y, w, h = x - margin, y - margin, w + 2 * margin, h + 2 * margin
    bad = None
    if y < SAFE_TOP: bad = "above y 220"
    elif y + h > SAFE_BOTTOM: bad = "in the bottom 672 px"
    elif x + w > RAIL_X and y + h > RAIL_Y: bad = "on the right rail"
    if bad and (w - 2 * margin) < MINOR_FACE_W:
        return "minor"
    return bad or "ok"


# ----------------------------------------------------------------------------------------------- filters
def whip_filters(nframes, whip_in, whip_out, axis):
    """gblur ramp 8/24/50/90 on the last 4 frames out and 90/50/24/8 on the first 4 in (horizontal for a pan)."""
    def g(s, n):
        return (f"gblur=sigma={s}:sigmaV=0.01:steps=2:enable='eq(n,{n})'" if axis == "x"
                else f"gblur=sigma=0.01:sigmaV={s}:steps=2:enable='eq(n,{n})'")
    f = []
    if whip_out:
        f += [g(s, nframes - 4 + k) for k, s in enumerate(WHIP_RAMP)]
    if whip_in:
        f += [g(s, k) for k, s in enumerate(reversed(WHIP_RAMP))]
    return f


def redact_chain(label_in, boxes, label_out, tag):
    """Pixelate + blur each box (x, y, w, h). Returns filter_complex fragments ending at label_out."""
    if not boxes:
        return [f"[{label_in}]null[{label_out}]"]
    parts, cur = [], label_in
    for k, (x, y, w, h) in enumerate(boxes):
        x, y, w, h = int(x), int(y), max(8, int(w)), max(8, int(h))
        nxt = label_out if k == len(boxes) - 1 else f"{tag}r{k}"
        parts.append(f"[{cur}]split[{tag}a{k}][{tag}b{k}];[{tag}b{k}]crop={w}:{h}:{x}:{y},scale={max(1, w // 12)}:{max(1, h // 12)},"
                     f"scale={w}:{h}:flags=neighbor,boxblur=4:1[{tag}p{k}];[{tag}a{k}][{tag}p{k}]overlay={x}:{y}[{nxt}]")
        cur = nxt
    return parts


def shot_graph(shot, plan, draft=False):
    """(input args, filter_complex) that render one shot to exactly shot['frames'] frames at 1080x1920 (or draft)."""
    n = shot["frames"]; grade = plan["grade_chain"]; post = []
    if grade:
        post.append(grade)
    post += whip_filters(n, shot.get("whip_in"), shot.get("whip_out"), shot.get("whip_axis", "x"))
    tail = (",".join(post) + "," if post else "") + (f"scale={DRAFT_W}:{DRAFT_H}:flags=bicubic," if draft else "") + \
        f"setsar=1,format=yuv420p,tpad=stop_mode=clone:stop={n},setpts=N/{FPS}/TB"
    g = shot["geom"]
    if shot["type"] == "photo":
        inp = ["-noautorotate", "-loop", "1", "-framerate", str(FPS), "-i", shot["path"]]
        pre = EXIF_VF[shot.get("orient", 1)] or "null"
        parts = [f"[0:v]{pre},format=rgb24[s0]"]
        parts += redact_chain("s0", shot.get("redact_src", []), "s1", "a")
        if g["kind"] == "blurfill":
            fw = int(round(W * g["fg_scale"] / 2)) * 2
            parts.append(f"[s1]split[bgi][fgi];[bgi]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                         f"boxblur=40:2,eq=brightness=-0.12[bg];[fgi]scale={fw}:-2[fg];[bg][fg]overlay={g['x']}:{g['y']}[c0]")
        else:
            zw, zh = int(round(W * g["zoom"] / 2)) * 2, int(round(H * g["zoom"] / 2)) * 2
            parts.append(f"[s1]scale={zw}:{zh}:force_original_aspect_ratio=increase,"
                         f"crop={W}:{H}:'(iw-{W})*{g['fx']}':'(ih-{H})*{g['fy']}'[c0]")
        parts += redact_chain("c0", shot.get("redact_out", []), "c1", "b")
        parts.append(f"[c1]fps={FPS},{tail}[out]")
        return inp, ";".join(parts)
    inp = ["-ss", f"{shot['ss']:.3f}", "-i", shot["path"]]
    pre = []
    if shot.get("crop"):
        c = shot["crop"]; pre.append(f"crop={c['w']}:{c['h']}:{c['x']}:{c['y']}")
    pre.append(f"fps={FPS},setpts=N/{FPS}/TB")      # frame n of the shot = output frame n (no CFR dup after -ss)
    last = max(1, n - 1)
    if g["kind"] == "move":                       # crop window moving at constant velocity across a scaled frame
        sw, shh = int(round(g["sw"] / 2)) * 2, int(round(g["sh"] / 2)) * 2
        x = f"{g['x0']}+({g['x1'] - g['x0']})*min(n,{last})/{last}"
        y = f"{g['y0']}+({g['y1'] - g['y0']})*min(n,{last})/{last}"
        pre.append(f"scale={sw}:{shh}:flags=bicubic,crop={W}:{H}:x='{x}':y='{y}'")
    else:                                         # static cover crop at the focus
        pre.append(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:'(iw-{W})*{g['fx']}':'(ih-{H})*{g['fy']}'")
    return inp, "[0:v]" + ",".join(pre) + "," + tail + "[out]"


def scaled_size(w, h, target_h=None, zoom=1.0):
    """Cover-scale (w, h) onto 1080x1920 times zoom; or to a fixed height."""
    if target_h:
        return w * target_h / h, target_h
    s = max(W / w, H / h) * zoom
    return w * s, h * s


def move_geom(w, h, axis, sign, amp, zoom=1.0, target_h=None, bottom=False):
    """Constant-velocity crop window. axis x/y, sign +1 = camera moves right/down."""
    sw, shh = scaled_size(w, h, target_h, zoom)
    sw, shh = int(round(sw / 2)) * 2, int(round(shh / 2)) * 2
    slack_x, slack_y = max(0, sw - W), max(0, shh - H)
    if axis == "x":
        a = min(amp, slack_x); x0 = (slack_x - a) // 2
        xs = (x0, x0 + a) if sign > 0 else (x0 + a, x0)
        y = slack_y if bottom else slack_y // 2
        return dict(kind="move", sw=sw, sh=shh, x0=int(xs[0]), x1=int(xs[1]), y0=int(y), y1=int(y)), int(a)
    a = min(amp, slack_y); y0 = (slack_y - a) // 2
    ys = (y0, y0 + a) if sign > 0 else (y0 + a, y0)
    return dict(kind="move", sw=sw, sh=shh, x0=slack_x // 2, x1=slack_x // 2, y0=int(ys[0]), y1=int(ys[1])), int(a)


# ----------------------------------------------------------------------------------------------- photo composer
def render_still(shot, plan):
    """Composed, graded 1080x1920 RGB frame of a photo shot (for the composer)."""
    s = dict(shot, frames=1, whip_in=False, whip_out=False)
    inp, fc = shot_graph(s, plan)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "f.rgb"
        r = sh(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", fc, "-map", "[out]", "-frames:v", "1",
                "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", out])
        if r.returncode or not out.exists():
            return None
        return np.frombuffer(out.read_bytes(), np.uint8)[: W * H * 3].reshape(H, W, 3)


def source_rgb(shot):
    pre = EXIF_VF[shot.get("orient", 1)] or "null"
    fr = list(raw_frames(["-noautorotate", "-i", shot["path"]], pre, shot["src_w"], shot["src_h"], "rgb24", ["-frames:v", "1"]))
    return fr[0] if fr else None


def photo_candidates(shot):
    """Default composition first, then the brute-force offset search."""
    g0 = shot["geom"]
    if g0["kind"] == "blurfill":
        fh = shot["src_h"] * W * g0["fg_scale"] / shot["src_w"]
        out = [g0]
        for sc in (1.0, 0.85, 0.7):
            fw = W * sc; fh = shot["src_h"] * fw / shot["src_w"]
            for fy in np.linspace(SAFE_TOP, max(SAFE_TOP, SAFE_BOTTOM - fh), 7):
                for fx in (0, (W - fw) / 2):
                    out.append(dict(kind="blurfill", fg_scale=sc, x=int(fx), y=int(fy)))
        return out
    out = [g0]
    for zoom in (1.0, 1.15, 1.3):
        for fy in (0.5, 0.3, 0.7, 0.15, 0.85, 0.0, 1.0):
            for fx in (g0["fx"], 0.5, 0.25, 0.75, 0.0, 1.0):
                out.append(dict(kind="cover", zoom=zoom, fx=round(float(fx), 3), fy=fy))
    return out


def compose_photos(shots, plan, warnings, det=None, ocr=None):
    """Revision 2 item 6c: redact OCR boxes at source size and on the composed frame, then pick the first
    composition whose faces (on the graded composed frame, 24 px margin) sit in the safe zone."""
    det = det if det is not None else face_detector()
    ocr = ocr if ocr is not None else ocr_engine()
    if det is None or ocr is None:
        missing = [n for n, v in (("YuNet face detector", det), ("RapidOCR", ocr)) if v is None]
        warnings.append(f"photo composer skipped: {', '.join(missing)} not installed (qa will fail the safe-zone/OCR checks)")
        return
    for s in shots:
        if s["type"] != "photo":
            continue
        src = source_rgb(s)
        if src is not None:
            s["redact_src"] = [[int(b[0]), int(b[1]), int(b[2]), int(b[3])] for b in ocr(src) if b[4] >= 0.6]
        chosen = None
        for k, g in enumerate(photo_candidates(s)):
            s2 = dict(s, geom=g)
            fr = render_still(s2, plan)
            if fr is None:
                continue
            faces = det(fr)
            if all(face_zone(*f[:4], margin=COMPOSE_MARGIN) in ("ok", "minor") for f in faces):
                chosen = (k, g, fr); break
        if chosen is None:
            warnings.append(f"photo {s['src']}: no composition keeps faces in the safe zone; default kept (qa will flag it)")
            s["compose"] = {"tried": len(photo_candidates(s)), "found": False}
            continue
        k, g, fr = chosen
        s["geom"] = g
        s["compose"] = {"candidate": k, "found": True, "search": "default" if k == 0 else "brute-force"}
        s["redact_out"] = [[int(b[0]), int(b[1]), int(b[2]), int(b[3])] for b in ocr(fr) if b[4] >= 0.6]


# ----------------------------------------------------------------------------------------------- plan
def cmd_plan(a, det=None, ocr=None):
    warnings = []
    chapters_map = json.loads(Path(a.chapters).read_text()) if a.chapters else None
    grid, _ = beat_grid(a.track, a.bpm, a.bars, warnings)
    bpm = grid["bpm"]; L = 60 / bpm
    clip_files = sorted(p for p in Path(a.clips).iterdir() if p.suffix.lower() in VIDEO_EXT)
    if not clip_files:
        raise SystemExit("no clips")
    photos, dropped = collect_photos(a.photos, warnings) if a.photos else ([], [])
    clip_ch = assign_chapters(clip_files, chapters_map, warnings, "clip")
    photo_ch = assign_chapters([Path(p["path"]) for p in photos], chapters_map, warnings, "photo")
    clips = {}
    for p in clip_files:
        crop = load_crop_sidecar(p)
        sc = scan_clip(str(p), crop)
        ai = p.name.lower().startswith("ai-")
        clips[p.name] = dict(path=str(p), chapter=clip_ch[p.name], ai=ai, crop=crop, scan=sc,
                             needs_crop=bool(ai and crop is None), used=[])
    present = {c["chapter"] for c in clips.values()} | set(photo_ch.values())
    pool = {}
    for p in photos:
        pool[photo_ch[Path(p["path"]).name]] = pool.get(photo_ch[Path(p["path"]).name], 0) + 1
    bounds = chapter_bounds(a.bars * 4, 8, present)
    slots, hook_b, exit_b, ph, bh = plan_slots(bpm, a.bars, a.seed, bounds, pool, warnings)
    bounds = chapter_bounds(a.bars * 4, exit_b, present)
    for s in slots:
        s["chapter"] = chapter_at(s["start_beat"], bounds)
    if len(photos) < sum(1 for s in slots if s["type"] == "photo"):
        warnings.append("short on photos")
    rng = random.Random(a.seed)

    # photos: chapter order, folder order inside a chapter, borrowing only from later chapters
    by_ch = {c: [p for p in photos if photo_ch[Path(p["path"]).name] == c] for c in CHAPTERS}
    shots = []
    for i, s in enumerate(slots):
        s = dict(s, i=i)
        s["start_frame"] = int(round(s["start_beat"] * L * FPS))
        shots.append(s)
    total_frames = int(round(a.bars * 4 * L * FPS))
    for k, s in enumerate(shots):
        s["frames"] = (shots[k + 1]["start_frame"] if k + 1 < len(shots) else total_frames) - s["start_frame"]
    for s in shots:
        if s["type"] != "photo":
            continue
        ci = CHAPTERS.index(s["chapter"])
        src = next((by_ch[c].pop(0) for c in CHAPTERS[ci:] if by_ch[c]), None)
        if src is None:
            s.update(type="video", note="no photo left; video instead")
            continue
        s.update(src=Path(src["path"]).name, path=src["path"], src_chapter=photo_ch[Path(src["path"]).name], orient=src["orient"],
                 src_w=src["w"], src_h=src["h"], ss=0.0, real_motion=False, dir=None, amp=0)
        if src["h"] >= src["w"]:
            s.update(mode="cover", geom=dict(kind="cover", zoom=1.0, fx=0.5, fy=0.5))
        elif src.get("focus_x") is not None:
            fx = float(src["focus_x"]); sw = src["w"] * H / src["h"]
            x = min(max(fx * sw - W / 2, 0), sw - W); fxn = round(x / (sw - W), 4) if sw > W else 0.5
            s.update(mode="crop", geom=dict(kind="cover", zoom=1.0, fx=fxn, fy=0.5))
        else:
            fh = src["h"] * W / src["w"]
            y = SAFE_TOP + (SAFE_BOTTOM - SAFE_TOP - fh) / 2 if fh <= SAFE_BOTTOM - SAFE_TOP else (H - fh) / 2
            s.update(mode="blurfill", geom=dict(kind="blurfill", fg_scale=1.0, x=0, y=int(round(max(0, y)))))

    # videos: hook, then the rest in order (the hook source never influences the others), then exit
    def pool_for(ch, ai_ok=False):
        same = [n for n, c in clips.items() if c["chapter"] == ch and (ai_ok or not c["ai"])]
        return same or [n for n, c in clips.items() if not c["ai"]] or list(clips)

    def pick_window(name, n, **kw):
        c = clips[name]
        return best_window(c["scan"], n, used=c["used"], **kw)

    hook = shots[0]
    venue = [n for n, c in clips.items() if c["chapter"] == "venue" and not c["ai"]] or pool_for("venue")
    def hook_rank(name):
        c = clips[name]; w = pick_window(name, hook["frames"], want_axis="x")
        real = bool(w and w["real_motion"] and w["axis"] == "x")
        return (-(2 * real + (c["scan"]["w"] > c["scan"]["h"])), venue.index(name)), w
    ranked = sorted(venue, key=lambda n: hook_rank(n)[0])
    fit = [n for n in ranked if pick_window(n, hook["frames"]) is not None] or ranked
    pan_src = fit[0]
    tilt_src = pan_src
    for n in fit:
        w = pick_window(n, hook["frames"], want_axis="y", want_sign=1)
        if w and w["real_motion"] and w["axis"] == "y" and w["sign"] > 0:
            tilt_src = n; break
    hook_avoid = {pan_src, tilt_src}

    # the exit keeps the best real tilt-down in the last chapter (others are steered away from it)
    exit_shot = shots[-1]
    def real_tilt_down(name):
        w = best_window(clips[name]["scan"], exit_shot["frames"], want_axis="y", want_sign=-1)
        return bool(w and w["real_motion"] and w["axis"] == "y" and w["sign"] < 0)
    exit_pool = pool_for(exit_shot["chapter"])
    exit_src = next((n for n in exit_pool if real_tilt_down(n)), None)

    # supplied AI/stylized clips: 2-3 of the shortest booth video slots (recipe: 3-4 beats, mid-video)
    n_ai = sum(1 for c in clips.values() if c["ai"])
    booth_v = [s for s in shots[1:-1] if s["type"] == "video" and s["chapter"] == "booth"]
    ai_idx = {s["i"] for s in sorted(booth_v, key=lambda s: (abs(s["beats"] - 3.5), s["i"]))[:min(3, max(2, n_ai))]} if n_ai else set()
    if ai_idx and any(not 3 <= shots[i]["beats"] <= 4 for i in ai_idx):
        warnings.append("AI/stylized slots are not all 3-4 beats: " + ", ".join(f"shot {i} = {shots[i]['beats']} beats" for i in sorted(ai_idx)))
    ai_slots = 0
    prev = None
    for k, s in enumerate(shots[1:], start=1):
        if s["type"] != "video":
            prev = s.get("src"); continue
        role = s.get("role")
        ai_ok = k in ai_idx
        cands = pool_for(s["chapter"], ai_ok)
        if ai_ok and any(clips[n]["ai"] for n in cands):
            cands = [n for n in cands if clips[n]["ai"]] + [n for n in cands if not clips[n]["ai"]]
        avoid = hook_avoid if k == 1 else {prev}
        if exit_src and k == len(shots) - 2:
            avoid = avoid | {exit_src}
        options = [n for n in cands if n not in avoid] or [n for n in clips if n not in avoid] or cands
        if role == "exit":
            options.sort(key=lambda n: (n != exit_src, len(clips[n]["used"]), cands.index(n) if n in cands else 99))
        else:
            options.sort(key=lambda n: (-(ai_ok and clips[n]["ai"]), n == exit_src, len(clips[n]["used"]),
                                        cands.index(n) if n in cands else 99))
        chosen = None
        for n in options:
            want = ("y", -1) if role == "exit" else (None, None)
            w = pick_window(n, s["frames"], want_axis=want[0], want_sign=want[1])
            if w is not None:
                chosen = (n, w); break
        if chosen is None:
            n = options[0]; w = dict(start=0, real_motion=False, axis="x", sign=1, speed=0.0)
            warnings.append(f"shot {k}: every clip is shorter than {s['frames']} frames; {n} is padded with its last frame")
            chosen = (n, w)
        n, w = chosen
        c = clips[n]; c["used"].append((w["start"], w["start"] + s["frames"]))
        if c["ai"]:
            ai_slots += 1
        s.update(src=n, path=c["path"], src_chapter=c["chapter"], ss=round(w["start"] / FPS, 3), crop=c["crop"],
                 type="ai" if c["ai"] else "video")
        assign_video_mode(s, c, w, role, a.hook, rng)
        prev = n

    # hook last so it cannot change any other shot
    src = tilt_src if a.hook == "tilt-up" else pan_src
    c = clips[src]
    w = pick_window(src, hook["frames"], want_axis="y" if a.hook == "tilt-up" else "x", want_sign=1 if a.hook == "tilt-up" else None) \
        or dict(start=0, real_motion=False, axis="x", sign=1, speed=0.0)
    hook.update(src=src, path=c["path"], src_chapter=c["chapter"], ss=round(w["start"] / FPS, 3), crop=c["crop"], type="video")
    assign_video_mode(hook, c, w, "hook", a.hook, random.Random(a.seed * 7919 + 1))   # own rng: other shots unchanged

    # direction continuity for virtual pans: match the previous video shot's horizontal direction
    last_dir = None
    for s in shots[1:]:                            # starts after the hook, so --hook changes only the hook
        if s["type"] == "photo":
            continue
        if s.get("virtual_dir_free") and last_dir in ("left", "right") and s["geom"]["kind"] == "move" and s["mode"] == "pan":
            g = s["geom"]
            want = 1 if last_dir == "right" else -1
            if (g["x1"] - g["x0"]) * want < 0:
                g["x0"], g["x1"] = g["x1"], g["x0"]
            s["dir"] = last_dir
        last_dir = s.get("dir")
        s.pop("virtual_dir_free", None)

    # whip seams: only between two video shots on the same axis, 3-6 per cut
    # (same direction first, e.g. pan right into pan right; same axis only when too few match)
    seams = [k for k in range(1, len(shots) - 1)    # the hook's out-seam is a hard cut (keeps --hook local)
             if shots[k]["type"] != "photo" and shots[k + 1]["type"] != "photo"
             and axis_of(shots[k]) == axis_of(shots[k + 1]) and shots[k]["frames"] >= 12 and shots[k + 1]["frames"] >= 12]
    same_dir = [k for k in seams if shots[k].get("dir") == shots[k + 1].get("dir")]
    want = min(len(seams), rng.randint(3, 6))
    pick = rng.sample(same_dir, min(want, len(same_dir)))
    rest = [k for k in seams if k not in pick]
    pick = sorted(pick + rng.sample(rest, max(0, min(3, want) - len(pick))))
    if any(shots[k].get("dir") != shots[k + 1].get("dir") for k in pick):
        warnings.append("whip seams between opposite pan directions: too few same-direction video pairs")
    if len(pick) < 3:
        warnings.append(f"only {len(pick)} whip seams possible (want 3-6)")
    for s in shots:
        s["whip_in"] = s["whip_out"] = False
        s["whip_axis"] = axis_of(s)
    for k in pick:
        shots[k]["whip_out"] = True; shots[k + 1]["whip_in"] = True

    # needs_human_look: whiteboard-like or text-ish print in the shot's middle frame
    for s in shots:
        s["needs_human_look"] = human_look_reasons(s)

    plan = dict(engine="capcut_cut", version=1, track=str(a.track), bpm=bpm, phase=grid["phase"], kick_R=grid["kick_R"],
                start_beat=grid["start_beat"], atrim=grid["atrim"], bars=a.bars, total_beats=a.bars * 4, fps=FPS, size=[W, H],
                total_frames=total_frames, hook=a.hook, seed=a.seed, grade=a.grade, grade_chain=GRADES[a.grade],
                photo_hold_beats=ph, burst_hold_beats=bh, hook_beats=hook_b, exit_beats=exit_b,
                chapters={c: list(b) for c, b in bounds.items()}, shots=[], clips={}, photos_dropped=[list(d) for d in dropped],
                warnings=warnings)
    compose_photos(shots, plan, warnings, det, ocr)
    virt = [s["i"] for s in shots if s["type"] != "photo" and not s["real_motion"]]
    if virt:
        warnings.append(f"virtual-move used for {len(virt)} shots: {virt}")
    if any(s["type"] == "ai" for s in shots):
        warnings.append("supplied AI/stylized clips used: disclose them in the delivery notes (brand-qa.md item 7)")
    vid_s = sum(s["frames"] for s in shots if s["type"] != "photo")
    real_s = sum(s["frames"] for s in shots if s["type"] != "photo" and s["real_motion"])
    plan["real_motion_share"] = {"of_runtime": round(real_s / total_frames, 3), "of_video": round(real_s / max(1, vid_s), 3)}
    keys = ["i", "chapter", "src_chapter", "type", "src", "path", "ss", "mode", "dir", "amp", "beats", "start_beat",
            "start_frame", "frames", "whip_in", "whip_out", "whip_axis", "real_motion", "role", "burst", "geom", "crop",
            "orient", "src_w", "src_h", "redact_src", "redact_out", "compose", "needs_human_look"]
    for s in shots:
        s["seconds"] = round(s["frames"] / FPS, 3)
        plan["shots"].append({k: s[k] for k in keys + ["seconds"] if k in s and s[k] is not None})
    for n, c in clips.items():
        plan["clips"][n] = dict(chapter=c["chapter"], ai=c["ai"], crop_sidecar=c["crop"] is not None, needs_crop=c["needs_crop"],
                                w=c["scan"]["w"], h=c["scan"]["h"], rot=c["scan"]["rot"])
    errs = validate_slots([dict(type="photo" if s["type"] == "photo" else "video", beats=s["beats"], start_beat=s["start_beat"],
                                burst=s.get("burst")) for s in shots], bpm, a.bars, short_photos=len(photos) < 8)
    plan["plan_checks"] = errs
    Path(a.out).write_text(json.dumps(plan, indent=1) + "\n")
    print(f"{len(shots)} shots, {bpm} BPM, kick_R {grid['kick_R']}, hook {a.hook} {hook['beats']} beats, "
          f"{sum(1 for s in shots if s['type'] == 'photo')} photos, {len(pick)} whips -> {a.out}")
    for w_ in warnings:
        print("  WARN", w_)
    return plan


def axis_of(s):
    if s["type"] == "photo":
        return None
    return "y" if s.get("mode") == "tilt" else "x"


def assign_video_mode(s, c, w, role, hook_mode, rng):
    sc = c["scan"]; cw, ch = sc["w"], sc["h"]; landscape = cw > ch
    cam = lambda sign: ("right" if sign < 0 else "left") if w["axis"] == "x" else ("down" if sign < 0 else "up")
    real = bool(w["real_motion"])
    if role == "hook" and hook_mode == "tilt-up":
        if real and w["axis"] == "y" and w["sign"] > 0:
            s.update(mode="tilt", dir="up", amp=0, real_motion=True, geom=dict(kind="cover", fx=0.5, fy=0.5))
        else:
            g, amp = move_geom(cw, ch, "y", -1, 10 ** 6, zoom=1.35)
            s.update(mode="tilt", dir="up", amp=amp, real_motion=False, geom=g, zoom=1.35)
        return
    if role == "hook":
        if real and w["axis"] == "x":
            s.update(mode="pan", dir=cam(w["sign"]), amp=0, real_motion=True, geom=dict(kind="cover", fx=0.5, fy=1.0))
        else:
            g, amp = move_geom(cw, ch, "x", 1, rng.randint(1200, 1400), zoom=1.3, bottom=True)
            s.update(mode="pan", dir="right", amp=amp, real_motion=False, geom=g, zoom=1.3)
        return
    if role == "exit":
        if real and w["axis"] == "y" and w["sign"] < 0:
            s.update(mode="tilt", dir="down", amp=0, real_motion=True, geom=dict(kind="cover", fx=0.5, fy=0.5))
        else:
            g, amp = move_geom(cw, ch, "y", 1, 10 ** 6, zoom=1.35)
            s.update(mode="tilt", dir="down", amp=amp, real_motion=False, geom=g, zoom=1.35)
        return
    if real:
        s.update(mode="cover" if not landscape else "crop", dir=cam(w["sign"]), amp=0, real_motion=True,
                 geom=dict(kind="cover", fx=0.5, fy=0.5))
        if w["axis"] == "y":
            s["mode"] = "tilt"
        return
    if landscape:
        g, amp = move_geom(cw, ch, "x", 1, rng.randint(600, 1200), target_h=H)
    else:
        g, amp = move_geom(cw, ch, "x", 1, 10 ** 6, zoom=1.25)
    s.update(mode="pan", dir="right", amp=amp, real_motion=False, geom=g, virtual_dir_free=True)


def human_look_reasons(s):
    try:
        if s["type"] == "photo":
            pre = EXIF_VF[s.get("orient", 1)]
            vf = (pre + "," if pre else "") + "scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2"
            fr = list(raw_frames(["-noautorotate", "-i", s["path"]], vf, 360, 640, "gray", ["-frames:v", "1"]))
        else:
            mid = s["ss"] + s["frames"] / FPS / 2
            crop = s.get("crop")
            vf = (f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}," if crop else "") + \
                "scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2"
            fr = list(raw_frames(["-ss", f"{mid:.3f}", "-i", s["path"]], vf, 360, 640, "gray", ["-frames:v", "1"]))
    except Exception:
        return ["frame could not be read"]
    return text_flags(fr[0].astype(np.float64) / 255) if fr else ["frame could not be read"]


# ----------------------------------------------------------------------------------------------- render
def _last_json(stderr):
    """The loudnorm print_format=json block: the last {...} in ffmpeg's stderr (other lines may follow it)."""
    t = stderr.decode(errors="replace")
    a = t.rfind("{"); b = t.find("}", a)
    return json.loads(t[a:b + 1]) if a >= 0 and b > a else {}


def master_audio(plan, out_wav, log, tp_target=-1.7):
    """atrim the track to the cut (beat 0 on a kick), fade 0.45 s, two-pass linear loudnorm to -14 LUFS / TP target.
    When the linear gain would push the true peak over the target, a gain + limiter stage goes first (iterated until
    the limited bed sits at -14 LUFS under the ceiling), so loudnorm stays linear."""
    at = plan["atrim"]
    pre = (f"atrim=start={at['start']}:duration={at['duration']},asetpts=PTS-STARTPTS,"
           f"afade=t=out:st={at['duration'] - at['fade_out']:.4f}:d={at['fade_out']}")
    ln = f"loudnorm=I=-14:TP={tp_target}:LRA=20"

    def measure(chain):
        r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-i", plan["track"], "-af", f"{pre}{chain},{ln}:print_format=json",
                "-f", "null", "-"], log)
        return _last_json(r.stderr)
    prelimit = ""
    m = measure("")
    gain = -14 - float(m["input_i"])
    for _ in range(4):
        if float(m["input_tp"]) + (-14 - float(m["input_i"])) <= tp_target - 0.1:
            break
        prelimit = f",volume={gain:.2f}dB,alimiter=limit={10 ** ((tp_target - 0.6) / 20):.4f}:attack=1:release=60:level=disabled"
        m = measure(prelimit)
        gain += -14 - float(m["input_i"])
    ln2 = (f"{ln}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
           f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-y", "-i", plan["track"], "-af", f"{pre}{prelimit},{ln2},aresample=48000",
            "-ac", "2", "-c:a", "pcm_s24le", out_wav], log)
    if r.returncode:
        raise SystemExit(f"audio master failed: {r.stderr.decode(errors='replace')[-400:]}")
    m2 = _last_json(r.stderr)
    return {"normalization_type": m2.get("normalization_type"), "prelimit": bool(prelimit), "loudnorm_tp": tp_target}


def measure_loudness(path):
    r = sh(["ffmpeg", "-v", "verbose", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=verbose",
            "-f", "null", "-"])
    err = r.stderr.decode(errors="replace")
    S = []
    for line in err.splitlines():                  # framelog: one line per 100 ms; short-term needs 3 s to fill
        mm = re.search(r"\bt:\s*([\d.]+)\s.*?\bS:\s*(-?inf|-?[\d.]+)", line)
        if mm and float(mm.group(1)) >= 3.0 and "inf" not in mm.group(2):
            S.append(float(mm.group(2)))
    summ = err[err.rfind("Summary:"):]
    def num(pat):
        mm = re.search(pat, summ, re.S)
        return float(mm.group(1)) if mm else None
    I = num(r"I:\s*(-?[\d.]+) LUFS"); LRA = num(r"LRA:\s*(-?[\d.]+) LU"); TP = num(r"True peak:.*?Peak:\s*(-?[\d.inf]+) dBFS")
    spread = float(np.percentile(S, 95) - np.percentile(S, 5)) if len(S) > 4 else None
    return {"I": I, "TP": TP, "LRA": LRA, "short_term_p5_p95": None if spread is None else round(spread, 2)}


def cmd_render(plan_path, out, draft=False, log_out=True):
    plan = json.loads(Path(plan_path).read_text())
    for s in plan["shots"]:
        s.setdefault("whip_in", False); s.setdefault("whip_out", False)
    log = []
    w, h = (DRAFT_W, DRAFT_H) if draft else (W, H)
    fsize = w * h * 3 // 2
    out = Path(out); tmpd = Path(tempfile.mkdtemp(prefix="capcut_"))
    try:
        vtmp = tmpd / "video.mp4"
        enc = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast" if draft else "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-g", "60", "-r", str(FPS), vtmp]
        log.append([str(c) for c in enc])
        ep = subprocess.Popen([str(c) for c in enc], stdin=subprocess.PIPE)
        padded = []
        for s in plan["shots"]:
            inp, fc = shot_graph(s, plan, draft)
            cmd = ["ffmpeg", "-v", "error", *inp, "-filter_complex", fc, "-map", "[out]", "-an", "-frames:v", str(s["frames"]),
                   "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"]
            log.append([str(c) for c in cmd])
            p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            got, last = 0, None
            while got < s["frames"]:
                buf = p.stdout.read(fsize)
                if len(buf) < fsize:
                    break
                ep.stdin.write(buf); last = buf; got += 1
            p.stdout.read(); err = p.stderr.read(); p.wait()
            if got == 0:
                ep.stdin.close(); ep.wait()
                raise SystemExit(f"shot {s['i']} ({s['src']}) rendered no frames: {err.decode()[-400:]}")
            while got < s["frames"]:                     # never short: hold the last frame (flagged)
                ep.stdin.write(last); got += 1; padded.append(s["i"])
        ep.stdin.close()
        if ep.wait():
            raise SystemExit("video encode failed")
        wav = tmpd / "bed.wav"
        res, tp = None, -1.7                      # loudnorm TP -1.7; lowered by the measured AAC overshoot if needed
        for _ in range(4):
            amode = master_audio(plan, wav, log, tp)
            mux = ["ffmpeg", "-v", "error", "-y", "-i", vtmp, "-i", wav, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                   "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-map_metadata", "-1",
                   "-metadata", f"comment={DRAFT_TAG if draft else 'reelsmith-capcut'}", out]
            r = sh(mux, log)
            if r.returncode:
                raise SystemExit(r.stderr.decode()[-400:])
            res = measure_loudness(str(out))
            if res["TP"] is not None and res["TP"] <= -1.5 and res["I"] is not None and abs(res["I"] + 14) <= 0.5:
                break
            tp = max(-4.0, round(tp - max(0.2, (res["TP"] or 0) + 1.6), 2))
        rj = dict(plan=str(plan_path), out=str(out), draft=draft, size=[w, h], frames=plan["total_frames"], padded_shots=padded,
                  audio=dict(amode, **res), commands=log)
        if log_out:
            Path(str(out) + ".render.json").write_text(json.dumps(rj, indent=1) + "\n")
        print(f"rendered {out} ({w}x{h}, {plan['total_frames']} frames, {res['I']} LUFS, TP {res['TP']} dBTP){' DRAFT' if draft else ''}")
        return rj
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


# ----------------------------------------------------------------------------------------------- qa
def load_adjudication(path):
    if not path or not Path(path).exists():
        return []
    rows = json.loads(Path(path).read_text())
    return [r for r in rows if str(r.get("reason", "")).strip()]


def adjudicated(adj, shot, frame, kind):
    return any(r.get("kind") == kind and int(r.get("shot", -1)) == shot and (r.get("frame") in (None, "*") or int(r["frame"]) == frame)
               for r in adj)


def cmd_qa(video, plan_path, out, adjudication=None, det=None, ocr=None):
    plan = json.loads(Path(plan_path).read_text())
    shots = plan["shots"]; checks = {}; L = 60 / plan["bpm"]
    adj_path = adjudication or (Path(plan_path).parent / "adjudication.json")
    adj = load_adjudication(adj_path)
    rj_path = Path(str(video) + ".render.json")
    rj = json.loads(rj_path.read_text()) if rj_path.exists() else {}
    info = probe(video)
    tags = sh(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of", "csv=p=0", video]).stdout.decode().strip()
    is_draft = bool(rj.get("draft")) or DRAFT_TAG in tags

    def put(name, ok, **kw):
        status = kw.pop("status", None) or ("PASS" if ok else "FAIL")
        checks[name] = dict(status=status, **kw)

    nfr = int(sh(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets",
                  "-of", "csv=p=0", video]).stdout.decode().strip() or 0)
    astreams = sh(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", video]).stdout.decode().split()
    put("format", (info["w"], info["h"]) == (W, H) and abs(info["fps"] - FPS) < 0.01 and nfr == plan["total_frames"] and not is_draft,
        size=[info["w"], info["h"]], fps=info["fps"], frames=nfr, planned_frames=plan["total_frames"], draft=is_draft,
        note="a --draft render is never approved" if is_draft else None)

    secs = [s["frames"] / FPS for s in shots]
    lo, hi = shot_count_range(plan["bars"])
    photos = [s for s in shots if s["type"] == "photo"]
    hook, ex = shots[0], shots[-1]
    share = sum(1 for x in secs if x <= 1.0 + 1e-9) / len(secs)
    ph_secs = [s["frames"] / FPS for s in photos]
    ok_len = (lo <= len(shots) <= hi and 0.7 <= statistics.median(secs) <= 2.0 and 0.4 <= share <= 0.6
              and all(hook["frames"] > s["frames"] for s in shots[1:]) and 3.5 <= hook["frames"] / FPS <= 4.5
              and ex["frames"] < hook["frames"])
    put("shot_lengths", ok_len, shots=len(shots), median_s=round(statistics.median(secs), 3), share_le_1s=round(share, 3),
        hook_s=round(hook["frames"] / FPS, 3), exit_s=round(ex["frames"] / FPS, 3), longest_other_s=round(max(secs[1:]), 3))
    put("photo_holds", all(0.5 - 1 / FPS - 1e-9 <= x <= 1.0 + 1 / FPS + 1e-9 for x in ph_secs),
        n=len(ph_secs), min_s=round(min(ph_secs), 3) if ph_secs else None, max_s=round(max(ph_secs), 3) if ph_secs else None,
        median_s=round(statistics.median(ph_secs), 3) if ph_secs else None)
    srcs = [s["src"] for s in photos]
    put("photos_unique", len(srcs) == len(set(srcs)), n=len(srcs))
    run_ok, rv, rp = True, 0, 0
    for s in shots:
        if s["type"] == "photo":
            rp += 1; rv = 0; run_ok &= rp <= 4 or bool(s.get("burst"))
        else:
            rv += 1; rp = 0; run_ok &= rv <= 2
    same = [k for k in range(1, len(shots)) if shots[k]["src"] == shots[k - 1]["src"]]
    put("sequence", run_ok and not same, same_source_twice=same)

    # planned cut frames vs the beat grid
    plan_off = []
    for s in shots[1:]:
        t = s["start_frame"] / FPS; b = s["start_beat"] * L
        plan_off.append(round(1000 * (t - b), 1))
    put("cut_on_beat_planned", all(abs(o) <= TOL_S * 1000 for o in plan_off), max_ms=max(map(abs, plan_off)) if plan_off else 0,
        cuts=len(plan_off))

    # decode the output once
    DW, DH = 540, 960
    det = (det or None) if det is not None else face_detector()     # det=False: run as if no detector is installed
    ocr = (ocr or None) if ocr is not None else ocr_engine()
    sample = {}
    for s in shots:
        a0, n = s["start_frame"], s["frames"]
        if s["type"] == "photo":
            fr = [a0, a0 + n // 2, a0 + n - 1]
        else:
            fr = list(range(a0, a0 + n, 6)) or [a0]
        for f in fr:
            sample[f] = s["i"]
    # per-frame work only where a check needs it: motion near video cuts, sharpness near seams, first/last photo frames
    need_gray, need_sharp, need_motion = set(), set(), set()
    for s in shots:
        need_gray |= {s["start_frame"], s["start_frame"] + s["frames"] - 1}
    for k in range(len(shots) - 1):
        c = shots[k + 1]["start_frame"]
        need_sharp |= set(range(c - 7, c + 7))
        if shots[k]["type"] != "photo" and shots[k + 1]["type"] != "photo":
            need_motion |= set(range(c - 9, c + 9))
    small = [f.astype(np.float32) for f in raw_frames(["-i", video], "scale=54:96:flags=area", 54, 96, "rgb24")]
    white = [float(x.mean()) > 0.95 * 255 for x in small]
    gray108, sharp, keep_gray = {}, {}, {}   # sharp: (x-gradient, y-gradient)
    face_rows, text_rows, gradestats = [], [], []
    for f, fr in enumerate(raw_frames(["-i", video], f"scale={DW}:{DH}:flags=area", DW, DH, "rgb24")):
        if not (f in need_sharp or f in need_motion or f in need_gray or f in sample):
            continue
        x = fr.astype(np.float32)
        g = x.mean(axis=2)
        if f in need_motion:
            gray108[f] = g.reshape(192, 5, 108, 5).mean(axis=(1, 3)).astype(np.uint8)
        if f in need_sharp:
            sharp[f] = (float(np.abs(np.diff(g, axis=1)).mean()) + 1e-3, float(np.abs(np.diff(g, axis=0)).mean()) + 1e-3)
        if f in need_gray:
            keep_gray[f] = g
        if f in sample:
            full = fr
            if det is not None:
                for (fx, fy, fw, fh, conf) in det(full):
                    X, Y, Wd, Ht = fx * W / DW, fy * H / DH, fw * W / DW, fh * H / DH
                    zone = face_zone(X, Y, Wd, Ht)
                    if zone != "ok":
                        face_rows.append(dict(shot=sample[f], frame=f, box=[round(X), round(Y), round(Wd), round(Ht)], conf=round(conf, 3),
                                              zone=zone, adjudicated=adjudicated(adj, sample[f], f, "face")))
            if ocr is not None:
                for b in ocr_hits(ocr(full), scale=H / DH):
                    text_rows.append(dict(shot=sample[f], frame=f, text=b[5], conf=round(b[4], 3),
                                          box=[round(b[0] * W / DW), round(b[1] * H / DH), round(b[2] * W / DW), round(b[3] * H / DH)],
                                          adjudicated=adjudicated(adj, sample[f], f, "text")))
            if len(gradestats) < 400 and f % 12 == 0:
                rgb = x[::2, ::2] / 255; mx, mn = rgb.max(axis=2), rgb.min(axis=2)
                sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0)
                yl = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
                gradestats.append((float(sat.mean()), float(yl.std()), float(np.percentile(yl, 99)), float((yl < 0.04).mean())))
    F = len(small)
    diff = np.array([0.0] + [float(np.abs(small[k] - small[k - 1]).mean()) for k in range(1, F)])

    # cut detection in the render: the biggest colour jump within +-3 frames of each planned cut
    found, misses = [], []
    for s in shots[1:]:
        p = s["start_frame"]; win = range(max(1, p - 3), min(F, p + 4))
        if not len(win):
            misses.append(s["i"]); continue
        k = max(win, key=lambda j: diff[j])
        base = np.median(diff[max(1, p - 12):min(F, p + 12)]) + 1e-6
        ok = abs(k - p) <= 1 and diff[k] >= max(6.0, 2.0 * base)
        t_beat = s["start_beat"] * L
        found.append(dict(shot=s["i"], planned=p, found=int(k), ms=round(1000 * (k / FPS - t_beat), 1), ok=bool(ok and abs(k / FPS - t_beat) <= TOL_S + 1e-9)))
        if not found[-1]["ok"]:
            misses.append(s["i"])
    over67 = [r for r in found if abs(r["ms"]) > 67]
    put("cut_on_beat_rendered", not misses and not over67, cuts=len(found), within_1_frame=sum(r["ok"] for r in found),
        misses=misses, max_ms=max((abs(r["ms"]) for r in found), default=0))

    # independent kick check on whole-beat cuts
    y, sr = capcut_beatfit.load(video, 22050)
    kicks = capcut_beatfit.kick_times(y, sr)
    whole = [s for s in shots[1:] if abs(s["start_beat"] - round(s["start_beat"])) < 1e-9]
    dists = [float(np.min(np.abs(kicks - s["start_frame"] / FPS))) * 1000 for s in whole] if len(kicks) else []
    med = float(np.median(dists)) if dists else None
    within = sum(d <= 40 for d in dists) / len(dists) if dists else 0
    put("kick_check", bool(dists) and med <= 40 and within >= 0.6, whole_beat_cuts=len(whole), median_ms=None if med is None else round(med, 1),
        share_within_40ms=round(within, 3), kicks=len(kicks))

    # photos static (first vs last frame) and whip frames
    stat = []
    for s in photos:
        a, b = keep_gray.get(s["start_frame"]), keep_gray.get(s["start_frame"] + s["frames"] - 1)
        d = float(np.abs(a - b).mean()) if a is not None and b is not None else 999
        stat.append(dict(shot=s["i"], diff=round(d, 3)))
    put("photos_static", all(r["diff"] <= 0.5 for r in stat), worst=max((r["diff"] for r in stat), default=0), shots=stat)
    whip_rows, whip_ok = [], True
    for k in range(len(shots) - 1):
        o, i_ = shots[k], shots[k + 1]
        c = i_["start_frame"]
        if c + 8 > F or o["frames"] < 10 or i_["frames"] < 10 or any(f not in sharp for f in range(c - 6, c + 6)):
            continue
        is_whip = bool(o.get("whip_out") and i_.get("whip_in"))
        ax = o.get("whip_axis") or i_.get("whip_axis") or "x"
        # directional blur: the gradient along the whip axis drops against the cross axis, relative to the same shot
        ratio = (lambda f: sharp[f][0] / sharp[f][1]) if ax == "x" else (lambda f: sharp[f][1] / sharp[f][0])
        ref_o, ref_i = ratio(c - 6), ratio(c + 5)
        blurred = sum(ratio(c - 4 + j) < 0.8 * ref_o for j in range(4)) + sum(ratio(c + j) < 0.8 * ref_i for j in range(4))
        photo_seam = o["type"] == "photo" or i_["type"] == "photo"
        ok = (blurred == 8) if is_whip else (blurred == 0)
        if is_whip and photo_seam:
            ok = False
        whip_rows.append(dict(seam=k + 1, whip=is_whip, blurred_frames=int(blurred), ok=bool(ok)))
        whip_ok &= ok
    put("whips", whip_ok and 3 <= sum(r["whip"] for r in whip_rows) <= 6, seams=[r for r in whip_rows if r["whip"] or not r["ok"]],
        whips=sum(r["whip"] for r in whip_rows))

    # mid-motion on both sides of every non-photo cut (output, 96-wide scale)
    def motion(f0, f1):
        sp = []
        for f in range(max(0, f0), min(F - 1, f1)):
            if f not in gray108 or f + 1 not in gray108:
                continue
            a, b = gray108[f].astype(np.float64) / 255, gray108[f + 1].astype(np.float64) / 255
            dx, dy, _ = phase_corr(a, b)
            sp.append(math.hypot(dx, dy) * SCAN_W / 108)
        return float(np.mean(sp)) if sp else 0.0
    mm_rows = []
    for k in range(len(shots) - 1):
        o, i_ = shots[k], shots[k + 1]
        if o["type"] == "photo" or i_["type"] == "photo":
            continue
        c = i_["start_frame"]
        mo = motion(c - (8 if o.get("whip_out") else 4), c - (5 if o.get("whip_out") else 1))
        mi = motion(c + (4 if i_.get("whip_in") else 0), c + (7 if i_.get("whip_in") else 3))
        mm_rows.append(dict(cut=k + 1, out=round(mo, 3), inn=round(mi, 3), ok=bool(mo >= MOTION_MIN and mi >= MOTION_MIN)))
    put("mid_motion", all(r["ok"] for r in mm_rows), threshold=MOTION_MIN, cuts=mm_rows)
    virt = [s["i"] for s in shots if s["type"] != "photo" and not s.get("real_motion")]
    put("real_motion", True, status="WARN" if virt else "PASS", share=plan.get("real_motion_share"), virtual_shots=virt)

    # audio
    loud = measure_loudness(video)
    tone = tone_check(y, sr)
    put("loudness", loud["I"] is not None and abs(loud["I"] + 14) <= 0.5 and loud["TP"] is not None and loud["TP"] <= -1.5
        and loud["short_term_p5_p95"] is not None and loud["short_term_p5_p95"] <= 3.5 and (loud["LRA"] or 0) <= 4, **loud)
    put("audio_content", len(astreams) == 1 and not tone["tone_1k"], audio_streams=len(astreams), **tone)

    # text-free: crop sidecars, no text filters, OCR, human look
    bad_crop = [n for n, c in plan.get("clips", {}).items() if c.get("needs_crop") and not c.get("crop_sidecar")
                and any(s["src"] == n for s in shots)]
    put("crop_sidecars", not bad_crop, needs_crop_without_sidecar=bad_crop)
    cmds = rj.get("commands")
    put("no_text_filters", cmds is not None and not any(FORBIDDEN_FILTERS.search(" ".join(c)) for c in cmds),
        commands=len(cmds or []), note=None if cmds is not None else "render log missing: cannot prove no text was drawn")
    sz_fail = [r for r in face_rows if r["zone"] not in ("ok", "minor") and not r["adjudicated"]]
    put("safe_zone_faces", det is not None and not sz_fail, detector=getattr(det, "name", None) if det else None,
        hits=face_rows, minor=[r for r in face_rows if r["zone"] == "minor"], failing=len(sz_fail),
        note=None if det else "YuNet not available (pip install opencv-python; scripts/fetch_models.py --yunet): cannot verify")
    tx_fail = [r for r in text_rows if not r["adjudicated"]]
    put("ocr_no_text", ocr is not None and not tx_fail, engine=getattr(ocr, "name", None) if ocr else None, hits=text_rows,
        note=None if ocr else "RapidOCR not available (pip install rapidocr_onnxruntime): cannot verify")
    look = [dict(shot=s["i"], reasons=s["needs_human_look"], adjudicated=adjudicated(adj, s["i"], -1, "human_look") or
                 any(r.get("kind") == "human_look" and int(r.get("shot", -1)) == s["i"] for r in adj))
            for s in shots if s.get("needs_human_look")]
    pend = [r for r in look if not r["adjudicated"]]
    put("human_look", not pend, status="NEEDS_REVIEW" if pend else "PASS", shots=look,
        note="OCR misses handwriting and some shirt/hat print: these shots need a human look (adjudication.json kind human_look)" if pend else None)

    # flashes and grade
    cut_t = [s["start_frame"] / FPS for s in shots[1:]]
    cps = max((sum(1 for t in cut_t if a <= t < a + 1.0) for a in cut_t), default=0)
    put("flashes", not any(white) and cps <= 3, white_frames=int(sum(white)), max_cuts_per_s=cps)
    if gradestats:
        gs = np.array(gradestats)
        g = dict(sat_mean=round(float(gs[:, 0].mean()), 3), luma_std=round(float(gs[:, 1].mean()), 3),
                 p99=round(float(gs[:, 2].mean()), 3), crushed=round(float(gs[:, 3].mean()), 3))
        on = 0.45 <= g["sat_mean"] <= 0.55 and 0.24 <= g["luma_std"] <= 0.29 and g["p99"] <= 0.95 and g["crushed"] <= 0.15
        put("grade", True, status="PASS" if on else "WARN", **g)

    fails = [k for k, v in checks.items() if v["status"] in ("FAIL", "NEEDS_REVIEW")]
    res = dict(video=str(video), plan=str(plan_path), approved=not fails, fails=fails,
               adjudication=str(adj_path) if adj else None, checks={k: {kk: vv for kk, vv in v.items() if vv is not None}
                                                                    for k, v in checks.items()})
    Path(out).write_text(json.dumps(res, indent=1) + "\n")
    for k, v in checks.items():
        print(f"  {v['status']:12} {k}")
    print(("APPROVED" if not fails else f"NOT APPROVED ({len(fails)}: {', '.join(fails)})") + f" -> {out}")
    return res


def tone_check(y, sr):
    """Clip audio must be absent: a narrow 1 kHz peak (the fixture clips' tone) stands far above its neighbours."""
    n = min(len(y), sr * 20)
    if n < sr:
        return {"tone_1k": False}
    Y = np.abs(np.fft.rfft(y[:n] * np.hanning(n))); f = np.fft.rfftfreq(n, 1 / sr)
    band = Y[(f > 995) & (f < 1005)].max()
    nb = np.median(Y[((f > 900) & (f < 980)) | ((f > 1020) & (f < 1100))]) + 1e-12
    ratio = float(band / nb)
    return {"tone_1k": ratio > 30, "tone_1k_ratio": round(ratio, 1)}


# ----------------------------------------------------------------------------------------------- cli
def main(argv=None, det=None, ocr=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan")
    p.add_argument("--clips", required=True); p.add_argument("--photos"); p.add_argument("--track", required=True)
    p.add_argument("--chapters"); p.add_argument("--bpm", default="auto"); p.add_argument("--bars", type=int, default=30)
    p.add_argument("--grade", default="default", choices=list(GRADES)); p.add_argument("--hook", default="pan", choices=["pan", "tilt-up"])
    p.add_argument("--seed", type=int, default=1); p.add_argument("-o", "--out", required=True)
    p = sp.add_parser("render"); p.add_argument("plan"); p.add_argument("-o", "--out", required=True); p.add_argument("--draft", action="store_true")
    p = sp.add_parser("qa"); p.add_argument("video"); p.add_argument("plan"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--adjudication")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        cmd_plan(a, det, ocr); return 0
    if a.cmd == "render":
        cmd_render(a.plan, a.out, a.draft); return 0
    res = cmd_qa(a.video, a.plan, a.out, a.adjudication, det, ocr)
    return 0 if res["approved"] else 1


if __name__ == "__main__":
    sys.exit(main())
