#!/usr/bin/env python3
"""Stitch top card-show / stream highlight clips into a weekly sizzle reel.

  sizzle_stitch.py stitch --clips clips_dir_or_list --out sizzle/weekly_sizzle_9x16.mp4
      [--top-n 5] [--moments moments.json] [--music bed.mp3] [--vo none|kokoro]
      [--also-16x9] [--bpm 120]

Order: build-up (lowest of the top-N first, best pull last).
Cuts prefer beat-grid snaps via beats.py when a music bed is present.
Music is auto-ducked under live speech; final master uses export.py two-pass
loudnorm (−14 LUFS / −1.5 dBTP).

Optional --vo kokoro adds a short 2–3 s intro hook only (never clones the host).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sh(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        print(f"Command failed: {' '.join(str(c) for c in cmd)}", file=sys.stderr)
        print(r.stderr[-800:] if r.stderr else "", file=sys.stderr)
        raise SystemExit(1)
    return r


def probe_duration(path):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float((r.stdout or "0").strip() or 0)


def resolve_clip_videos(clips_arg, moments_path=None, top_n=5):
    """Return ordered list of clip video paths for the sizzle (build-up order)."""
    clips_arg = Path(clips_arg)
    moments = []
    if moments_path and Path(moments_path).exists():
        moments = json.loads(Path(moments_path).read_text())

    # Prefer burned.mp4 / video.mp4 under clip_NNN dirs
    if clips_arg.is_dir():
        clip_dirs = sorted(clips_arg.glob("clip_*"))
        if not clip_dirs:
            # Flat directory of mp4s
            videos = sorted(clips_arg.glob("*.mp4"))
            ranked = [{"video": str(v), "score": 0.5} for v in videos]
        else:
            ranked = []
            for d in clip_dirs:
                vid = d / "burned.mp4"
                if not vid.exists():
                    vid = d / "video.mp4"
                if not vid.exists():
                    continue
                score = 0.5
                meta = d / "highlight.json"
                if meta.exists():
                    score = float(json.loads(meta.read_text()).get("score", 0.5))
                ranked.append({"video": str(vid), "score": score, "dir": str(d)})
    else:
        # Comma-separated file list
        ranked = [{"video": p.strip(), "score": 0.5}
                  for p in str(clips_arg).split(",") if p.strip()]

    # If moments.json exists, re-rank by moment score when clip dirs align
    if moments:
        by_score = sorted(moments, key=lambda m: m.get("score", 0), reverse=True)[:top_n]
        # Build-up order: weakest of top-N first, best last
        build_up = list(reversed(by_score))
        # Map to existing ranked videos by order index when possible
        if len(ranked) >= len(build_up):
            # Reorder ranked by matching start times if highlight.json present
            ordered = []
            used = set()
            for m in build_up:
                match = None
                for i, r in enumerate(ranked):
                    if i in used:
                        continue
                    meta_path = Path(r.get("dir", "")) / "highlight.json" if r.get("dir") else None
                    if meta_path and meta_path.exists():
                        h = json.loads(meta_path.read_text())
                        if abs(float(h.get("start", -1)) - float(m.get("start", -2))) < 0.05:
                            match = i
                            break
                if match is None:
                    # Fall back to score proximity
                    remaining = [(i, r) for i, r in enumerate(ranked) if i not in used]
                    if not remaining:
                        break
                    match = min(remaining, key=lambda ir: abs(ir[1]["score"] - m.get("score", 0)))[0]
                used.add(match)
                item = dict(ranked[match])
                item["score"] = m.get("score", item["score"])
                item["moment"] = m
                ordered.append(item)
            if ordered:
                return ordered

    # No moments: take top_n by score, reverse for build-up
    ranked.sort(key=lambda r: r["score"], reverse=True)
    top = ranked[:top_n]
    return list(reversed(top))


def synth_or_load_music(music_path, seconds, work: Path, bpm=120):
    if music_path and Path(music_path).exists():
        return Path(music_path)
    out = work / "bed.mp3"
    sh([
        "python3", str(HERE / "beats.py"), "synth",
        "-o", str(out), "--bpm", str(bpm), "--seconds", str(max(8, int(seconds) + 2)),
        "--mood", "bright",
    ])
    return out


def maybe_vo_intro(vo_mode, work: Path):
    """Optional short intro hook. Never clones the host voice."""
    if vo_mode in (None, "none"):
        return None
    if vo_mode != "kokoro":
        print(f"sizzle: unsupported --vo {vo_mode}; skipping", file=sys.stderr)
        return None
    text = "This week's biggest pulls."
    out = work / "vo_intro.wav"
    # Reuse reelsmith TTS path when HyperFrames/Kokoro available
    sys.path.insert(0, str(HERE))
    try:
        from capabilities import kokoro_python
        py = kokoro_python()
    except Exception:
        py = None
    if not py:
        # Try espeak as last resort for the intro only
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not exe:
            print("sizzle: kokoro/espeak unavailable; skipping VO intro", file=sys.stderr)
            return None
        sh([exe, "-v", "en-us+f3", "-s", "160", "-w", str(out), text])
        return out
    import os
    hf = os.environ.get("HF")
    if not hf:
        print("sizzle: HF not set; skipping Kokoro intro", file=sys.stderr)
        return None
    env = dict(os.environ, HYPERFRAMES_PYTHON=py)
    r = subprocess.run(
        hf.split() + ["tts", text, "-o", str(out), "--voice", "af_heart"],
        capture_output=True, text=True, env=env,
    )
    if r.returncode or not out.exists():
        print("sizzle: Kokoro intro failed; continuing without VO", file=sys.stderr)
        return None
    return out


def concat_videos(videos, out: Path):
    """Concat demuxer stitch (re-encode for consistent params)."""
    lst = out.with_suffix(".txt")
    lines = []
    for v in videos:
        # Escape single quotes for concat demuxer
        p = str(Path(v).resolve()).replace("'", "'\\''")
        lines.append(f"file '{p}'")
    lst.write_text("\n".join(lines) + "\n")
    sh([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(lst),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out),
    ])
    return out


def duck_music_under_speech(picture_with_audio: Path, music: Path, out: Path, work: Path):
    """Mix live clip audio (hero) with ducked music bed via FFmpeg sidechaincompress."""
    # sidechaincompress: music ducked by speech envelope
    mixed = work / "mixed.wav"
    r = sh([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(picture_with_audio),
        "-i", str(music),
        "-filter_complex",
        "[1:a]volume=0.35[m];"
        "[0:a]asplit[speech][sc];"
        "[m][sc]sidechaincompress=threshold=0.02:ratio=8:attack=50:release=300[ducked];"
        "[speech][ducked]amix=inputs=2:duration=first:dropout_transition=0,"
        "alimiter=limit=-1.5dB[aout]",
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "pcm_s16le",
        str(work / "picture_mixed.mkv"),
    ], check=False)
    if r.returncode != 0:
        # Fallback: simple amix without sidechain
        print("sizzle: sidechaincompress unavailable; using simple duck mix", file=sys.stderr)
        sh([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(picture_with_audio),
            "-i", str(music),
            "-filter_complex",
            "[1:a]volume=0.18[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            str(out),
        ])
        return out
    # Remux mkv → mp4 then loudnorm
    shutil.move(str(work / "picture_mixed.mkv"), str(out.with_suffix(".pre.mkv")))
    sh([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(out.with_suffix(".pre.mkv")),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        str(out),
    ])
    return out


def loudnorm_via_export(src: Path, out: Path):
    sys.path.insert(0, str(HERE))
    from export import master_audio
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        aac = td / "master.m4a"
        master_audio(src, aac, lufs=-14.0, kbps=192, hz=48000, ceiling=-1.5)
        sh([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src), "-i", str(aac),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy",
            "-movflags", "+faststart",
            str(out),
        ])
    return out


def fit_16x9(src: Path, out: Path):
    """Letterbox/pad-blur style fit to 1920x1080 using export fit_filter logic."""
    sh([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-vf",
        "split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
        "boxblur=30:3,eq=brightness=-0.08[bg];"
        "[b]scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1",
        "-c:a", "copy", str(out),
    ])
    return out


def prepend_vo(vo_wav: Path, video: Path, out: Path, work: Path):
    """Put a 2–3 s VO card (black + audio) before the sizzle."""
    card = work / "vo_card.mp4"
    dur = min(3.0, max(2.0, probe_duration(vo_wav)))
    sh([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=black:s=1080x1920:d={dur}",
        "-i", str(vo_wav),
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(card),
    ])
    return concat_videos([card, video], out)


def stitch(clips_arg, out_path, moments_path=None, top_n=5, music=None,
           vo="none", also_16x9=False, bpm=120):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = resolve_clip_videos(clips_arg, moments_path, top_n=top_n)
    if not ordered:
        raise SystemExit("sizzle_stitch: no clips found")

    videos = [r["video"] for r in ordered]
    print(f"sizzle: stitching {len(videos)} clips (build-up order, best last)", file=sys.stderr)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        concat = td / "concat.mp4"
        concat_videos(videos, concat)
        total = probe_duration(concat)

        # Optional beat snap report (informational; concat already ordered)
        bed = synth_or_load_music(music, total, td, bpm=bpm)
        try:
            grid_json = td / "beatgrid.json"
            sh(["python3", str(HERE / "beats.py"), "grid", str(bed), "-o", str(grid_json)])
            cuts = [{"t": 0.0}]
            t = 0.0
            for v in videos:
                t += probe_duration(v)
                cuts.append({"t": round(t, 3)})
            (td / "cuts.json").write_text(json.dumps(cuts, indent=2))
            sh(["python3", str(HERE / "beats.py"), "lock", str(grid_json), str(td / "cuts.json")],
               check=False)
        except SystemExit:
            print("sizzle: beat grid unavailable; continuing", file=sys.stderr)

        mixed = td / "mixed.mp4"
        duck_music_under_speech(concat, bed, mixed, td)

        mastered = td / "mastered.mp4"
        try:
            loudnorm_via_export(mixed, mastered)
        except Exception as exc:
            print(f"sizzle: loudnorm failed ({exc}); copying mix", file=sys.stderr)
            shutil.copy(mixed, mastered)

        vo_wav = maybe_vo_intro(vo, td)
        final_src = mastered
        if vo_wav is not None:
            with_vo = td / "with_vo.mp4"
            prepend_vo(vo_wav, mastered, with_vo, td)
            final_src = with_vo

        shutil.copy(final_src, out_path)
        print(f"sizzle: wrote {out_path}", file=sys.stderr)

        if also_16x9:
            wide = out_path.with_name(out_path.stem.replace("_9x16", "") + "_16x9.mp4")
            if "_9x16" not in out_path.stem:
                wide = out_path.with_name(out_path.stem + "_16x9.mp4")
            fit_16x9(out_path, wide)
            print(f"sizzle: wrote {wide}", file=sys.stderr)

    manifest = {
        "out": str(out_path),
        "clips": ordered,
        "top_n": top_n,
        "vo": vo,
        "order": "build-up (best last)",
    }
    (out_path.parent / "sizzle_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["stitch"])
    p.add_argument("--clips", required=True,
                   help="Directory of clip_NNN/ folders, or comma-separated mp4 paths")
    p.add_argument("--out", required=True, help="Output mp4 (e.g. sizzle/weekly_sizzle_9x16.mp4)")
    p.add_argument("--moments", help="moments.json for ranking")
    p.add_argument("--top-n", type=int, default=5)
    p.add_argument("--music", help="Optional music bed (otherwise beats.py synth)")
    p.add_argument("--vo", choices=["none", "kokoro"], default="none",
                   help="Optional short intro VO on the sizzle only (never clones the host)")
    p.add_argument("--also-16x9", action="store_true")
    p.add_argument("--bpm", type=int, default=120)
    args = p.parse_args()
    if args.action == "stitch":
        stitch(
            args.clips, args.out, moments_path=args.moments, top_n=args.top_n,
            music=args.music, vo=args.vo, also_16x9=args.also_16x9, bpm=args.bpm,
        )


if __name__ == "__main__":
    main()
