#!/usr/bin/env python3
"""Constant-BPM beat fit for the capcut-style recipe (free, offline; numpy + ffmpeg; scipy/librosa used when installed).

beats.py grid uses librosa beat_track: its tempo is quantized and drifts on a constant-tempo EDM bed (a 134.00 BPM
track came back as 136.0, and 0 of 28 on-beat cuts passed `beats.py lock`). This helper fits ONE constant BPM, then
picks the phase from the kick band (40-130 Hz), so cuts land on kicks and not on hi-hat off-beats.

  capcut_beatfit.py track.mp3 -o grid.json [--bpm-min 100 --bpm-max 160] [--bpm 134] [--start-beat 16 --beats 120]
  -> grid.json: {"engine":"fit-constant","bpm","phase_s","kick_R","beats":[...],"downbeats":[...]}  (beats.py lock reads "beats")
  with --start-beat/--beats it also prints the ffmpeg atrim that starts the cut ON a kick (beat 0 at t=0).
  --bpm fixes the tempo and fits only the kick phase.
"""
import argparse, json, subprocess, os
import numpy as np


def load(track, sr=22050):
    """Mono float samples at sr, decoded by ffmpeg (no temp file, no librosa needed)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(track), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64), sr


def _bandpass(y, sr, lo, hi):
    """Zero-phase band-pass. scipy Butterworth filtfilt when available, else an FFT mask with the same shape."""
    try:
        import scipy.signal as ss
        b, a = ss.butter(4, [lo / (sr / 2), hi / (sr / 2)], "band")
        return ss.filtfilt(b, a, y)
    except ImportError:
        f = np.fft.rfftfreq(len(y), 1 / sr)
        with np.errstate(divide="ignore"):
            hp = 1 / (1 + (lo / np.maximum(f, 1e-9)) ** 16)   # |H|^2 of a 4th-order Butterworth run forward and back
        lp = 1 / (1 + (f / hi) ** 16)
        return np.fft.irfft(np.fft.rfft(y) * hp * lp, len(y))


def _envelope(x):
    """|analytic signal| (Hilbert envelope)."""
    try:
        import scipy.signal as ss
        return np.abs(ss.hilbert(x))
    except ImportError:
        n = len(x); X = np.fft.fft(x); h = np.zeros(n)
        h[0] = 1
        if n % 2 == 0:
            h[n // 2] = 1; h[1:n // 2] = 2
        else:
            h[1:(n + 1) // 2] = 2
        return np.abs(np.fft.ifft(X * h))


def _find_peaks(d, distance, height):
    """scipy.signal.find_peaks(d, distance=, height=) semantics: local maxima >= height, higher peaks win within distance."""
    try:
        import scipy.signal as ss
        return ss.find_peaks(d, distance=distance, height=height)[0]
    except ImportError:
        i = np.arange(1, len(d) - 1)
        cand = i[(d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] >= height)]
        keep = np.ones(len(cand), bool)
        for j in np.argsort(-d[cand], kind="stable"):
            if not keep[j]:
                continue
            near = np.abs(cand - cand[j]) < distance
            near[j] = False
            keep[near] = False
        return cand[keep]


def kick_times(y, sr):
    env = _envelope(_bandpass(y, sr, 40, 130))
    env = np.convolve(env, np.ones(int(0.02 * sr)) / int(0.02 * sr), "same")
    d = np.convolve(np.diff(env, prepend=0), np.ones(int(0.01 * sr)) / int(0.01 * sr), "same")
    if d.max() <= 0:
        return np.array([])
    pk = _find_peaks(d, int(0.15 * sr), d.max() * 0.25)
    return pk / sr


def onset_strength(y, sr, hop=128, n_fft=2048):
    """Full-band onset envelope. librosa when installed, else log-power spectral flux (same framing)."""
    try:
        import librosa
        return librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    except ImportError:
        pad = np.pad(y, n_fft // 2, mode="reflect")
        n = 1 + (len(pad) - n_fft) // hop
        win = np.hanning(n_fft); out = np.zeros(n); prev = None
        for a in range(0, n, 2048):                        # chunked STFT keeps memory flat on long tracks
            idx = np.arange(a, min(n, a + 2048))[:, None] * hop + np.arange(n_fft)[None, :]
            S = 10 * np.log10(np.maximum(np.abs(np.fft.rfft(pad[idx] * win, axis=1)) ** 2, 1e-10))
            full = S if prev is None else np.vstack([prev, S])
            fl = np.maximum(0, np.diff(full, axis=0)).mean(axis=1)
            if prev is None:
                out[a + 1: a + len(S)] = fl
            else:
                out[a: a + len(S)] = fl
            prev = S[-1:]
        return out


def fit(track, bpm_min=100, bpm_max=160, seconds=90, bpm=None):
    y, sr = load(track); y = y[: int(seconds * sr)]
    hop = 128
    T = len(y) / sr
    if bpm is None:
        o = onset_strength(y, sr, hop); fr = sr / hop
        best = None
        for b in np.arange(bpm_min, bpm_max, 0.05):          # coarse BPM from full-band onsets (phase-free score)
            L = 60 / b; s = 0
            for ph in np.arange(0, L, 0.02):
                idx = (np.arange(ph, T - 0.1, L) * fr).astype(int); s = max(s, o[idx].mean())
            if best is None or s > best[0]: best = (s, b)
        grid = np.arange(best[1] - 0.6, best[1] + 0.6, 0.01)
    else:
        grid = np.array([float(bpm)])
    k = kick_times(y, sr); bests = None
    for b in grid:                                         # refine BPM + phase on kick onsets (Rayleigh)
        L = 60 / b
        z = np.exp(2j * np.pi * k / L).mean() if len(k) >= 8 else 0j   # fewer than 8 kicks: no kick lock
        if bests is None or abs(z) > bests[0]: bests = (abs(z), b, (np.angle(z) / (2 * np.pi) * L) % L)
    R, b, ph = bests; L = 60 / b
    beats = [round(float(t), 4) for t in np.arange(ph, T, L)]
    return dict(engine="fit-constant", bpm=round(float(b), 2), phase_s=round(float(ph), 4), kick_R=round(float(R), 3),
                beats=beats, downbeats=beats[::4], duration=round(T, 3), source=os.path.basename(str(track)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track"); ap.add_argument("-o", "--out"); ap.add_argument("--bpm-min", type=float, default=100); ap.add_argument("--bpm-max", type=float, default=160)
    ap.add_argument("--bpm", type=float); ap.add_argument("--start-beat", type=int); ap.add_argument("--beats", type=int)
    a = ap.parse_args()
    g = fit(a.track, a.bpm_min, a.bpm_max, bpm=a.bpm)
    if a.out: open(a.out, "w").write(json.dumps(g, indent=1))
    print(f"{g['bpm']} BPM, kick phase {g['phase_s']}s, kick_R {g['kick_R']} (>0.4 = clear four-on-the-floor; <0.25 = ask for a steadier track)")
    if a.start_beat is not None and a.beats:
        L = 60 / g["bpm"]; s0 = g["phase_s"] + a.start_beat * L; d = a.beats * L
        print(f"ffmpeg -i {a.track} -af \"atrim=start={s0:.4f}:duration={d:.4f},asetpts=PTS-STARTPTS,afade=t=out:st={d-0.45:.3f}:d=0.45\" bed.wav   # beat 0 at t=0, {a.beats} beats = {d:.2f}s")
