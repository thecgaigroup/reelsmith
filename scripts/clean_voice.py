#!/usr/bin/env python3
"""Clean live host voice for card-show / stream clips.

Default path is free and local:
  1. DeepFilterNet (optional, MIT) when installed
  2. FFmpeg highpass + afftdn fallback when DeepFilterNet is absent

  clean_voice.py clean IN.wav|IN.mp4 -o OUT.wav

Never clones or imitates a voice. Audio only; video streams are ignored.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def has_deepfilternet() -> bool:
    """Return True when DeepFilterNet CLI or Python package is available."""
    if shutil.which("deepFilter") or shutil.which("deep-filter"):
        return True
    try:
        import df  # noqa: F401
        return True
    except ImportError:
        return False


def _extract_wav(src: Path, wav: Path) -> None:
    r = sh([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src),
        "-vn", "-ac", "1", "-ar", "48000",
        "-c:a", "pcm_s16le", str(wav),
    ])
    if r.returncode or not wav.exists():
        raise SystemExit(f"clean-voice: extract failed: {r.stderr[-400:]}")


def clean_with_deepfilternet(src: Path, out: Path) -> str:
    """Run DeepFilterNet when installed. Returns method label."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        wav = td / "in.wav"
        _extract_wav(src, wav)
        cli = shutil.which("deepFilter") or shutil.which("deep-filter")
        if cli:
            r = sh([cli, str(wav), "-o", str(td)])
            candidates = list(td.glob("*.wav"))
            cleaned = next((p for p in candidates if p.name != "in.wav"), None)
            if r.returncode or cleaned is None:
                raise RuntimeError(f"deepFilter CLI failed: {r.stderr[-300:]}")
            shutil.copy(cleaned, out)
            return "deepfilternet-cli"
        # Python API
        from df.enhance import enhance, init_df, load_audio, save_audio
        model, df_state, _ = init_df()
        audio, _ = load_audio(str(wav), sr=df_state.sr())
        enhanced = enhance(model, df_state, audio)
        save_audio(str(out), enhanced, df_state.sr())
        return "deepfilternet-python"


def clean_with_ffmpeg(src: Path, out: Path) -> str:
    """Lightweight MIT-clean denoise: highpass + afftdn."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        wav = td / "in.wav"
        _extract_wav(src, wav)
        # highpass removes rumble; afftdn is the FFmpeg built-in spectral denoise
        r = sh([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(wav),
            "-af", "highpass=f=80,afftdn=nf=-25",
            "-c:a", "pcm_s16le", str(out),
        ])
        if r.returncode or not out.exists():
            # Some FFmpeg builds lack afftdn; fall back to highpass only
            r2 = sh([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(wav),
                "-af", "highpass=f=80,lowpass=f=8000",
                "-c:a", "pcm_s16le", str(out),
            ])
            if r2.returncode or not out.exists():
                raise SystemExit(f"clean-voice: ffmpeg fallback failed: {r2.stderr[-400:]}")
            return "ffmpeg-highpass"
        return "ffmpeg-afftdn"


def clean_voice(src, out, prefer_deepfilternet: bool = True) -> dict:
    """Clean voice audio. Returns {method, out}."""
    src = Path(src)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    method = None
    if prefer_deepfilternet and has_deepfilternet():
        try:
            method = clean_with_deepfilternet(src, out)
        except Exception as exc:
            print(f"clean-voice: DeepFilterNet failed ({exc}); using FFmpeg", file=sys.stderr)
    if method is None:
        method = clean_with_ffmpeg(src, out)
    return {"method": method, "out": str(out)}


def mux_cleaned_audio(video: Path, cleaned_wav: Path, out: Path) -> Path:
    """Replace video audio with cleaned WAV, copy video stream."""
    out = Path(out)
    r = sh([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(video),
        "-i", str(cleaned_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(out),
    ])
    if r.returncode or not out.exists():
        raise SystemExit(f"clean-voice: mux failed: {r.stderr[-400:]}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["clean"])
    p.add_argument("src", help="Input audio or video")
    p.add_argument("-o", "--out", required=True, help="Output WAV path")
    p.add_argument("--no-deepfilternet", action="store_true",
                   help="Skip DeepFilterNet even if installed")
    args = p.parse_args()
    if args.action == "clean":
        info = clean_voice(args.src, args.out, prefer_deepfilternet=not args.no_deepfilternet)
        print(f"clean-voice: {info['method']} -> {info['out']}", file=sys.stderr)


if __name__ == "__main__":
    main()
