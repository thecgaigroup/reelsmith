#!/usr/bin/env python3
"""Constant-BPM beat fit for the capcut-style recipe (free, offline; needs numpy, scipy, librosa).

beats.py grid uses librosa beat_track: its tempo is quantized and drifts on a constant-tempo EDM bed (a 134.00 BPM
track came back as 136.0, and 0 of 28 on-beat cuts passed `beats.py lock`). This helper fits ONE constant BPM, then
picks the phase from the kick band (40-130 Hz), so cuts land on kicks and not on hi-hat off-beats.

  capcut_beatfit.py track.mp3 -o grid.json [--bpm-min 100 --bpm-max 160] [--start-beat 16 --beats 120]
  -> grid.json: {"engine":"fit-constant","bpm","phase_s","kick_R","beats":[...],"downbeats":[...]}  (beats.py lock reads "beats")
  with --start-beat/--beats it also prints the ffmpeg atrim that starts the cut ON a kick (beat 0 at t=0).
"""
import argparse, json, subprocess, tempfile, os
import numpy as np

def load(track, sr=22050):
    import librosa
    t = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", track, "-vn", "-ac", "1", "-ar", str(sr), t], check=True)
    y, _ = librosa.load(t, sr=sr, mono=True); os.remove(t)
    return y, sr

def kick_times(y, sr):
    import scipy.signal as ss
    b, a = ss.butter(4, [40 / (sr / 2), 130 / (sr / 2)], "band")
    env = np.abs(ss.hilbert(ss.filtfilt(b, a, y)))
    env = np.convolve(env, np.ones(int(0.02 * sr)) / int(0.02 * sr), "same")
    d = np.convolve(np.diff(env, prepend=0), np.ones(int(0.01 * sr)) / int(0.01 * sr), "same")
    pk, _ = ss.find_peaks(d, distance=int(0.15 * sr), height=d.max() * 0.25)
    return pk / sr

def fit(track, bpm_min=100, bpm_max=160, seconds=90):
    import librosa
    y, sr = load(track); y = y[: int(seconds * sr)]
    hop = 128
    o = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop); fr = sr / hop; T = len(y) / sr
    best = None
    for bpm in np.arange(bpm_min, bpm_max, 0.05):          # coarse BPM from full-band onsets (phase-free score)
        L = 60 / bpm; s = 0
        for ph in np.arange(0, L, 0.02):
            idx = (np.arange(ph, T - 0.1, L) * fr).astype(int); s = max(s, o[idx].mean())
        if best is None or s > best[0]: best = (s, bpm)
    k = kick_times(y, sr); bests = None
    for bpm in np.arange(best[1] - 0.6, best[1] + 0.6, 0.01):   # refine BPM + phase on kick onsets (Rayleigh)
        L = 60 / bpm; z = np.exp(2j * np.pi * k / L).mean()
        if bests is None or abs(z) > bests[0]: bests = (abs(z), bpm, (np.angle(z) / (2 * np.pi) * L) % L)
    R, bpm, ph = bests; L = 60 / bpm
    beats = [round(float(t), 4) for t in np.arange(ph, T, L)]
    return dict(engine="fit-constant", bpm=round(float(bpm), 2), phase_s=round(float(ph), 4), kick_R=round(float(R), 3),
                beats=beats, downbeats=beats[::4], duration=round(T, 3), source=os.path.basename(track))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track"); ap.add_argument("-o", "--out"); ap.add_argument("--bpm-min", type=float, default=100); ap.add_argument("--bpm-max", type=float, default=160)
    ap.add_argument("--start-beat", type=int); ap.add_argument("--beats", type=int)
    a = ap.parse_args()
    g = fit(a.track, a.bpm_min, a.bpm_max)
    if a.out: open(a.out, "w").write(json.dumps(g, indent=1))
    print(f"{g['bpm']} BPM, kick phase {g['phase_s']}s, kick_R {g['kick_R']} (>0.4 = clear four-on-the-floor; <0.25 = ask for a steadier track)")
    if a.start_beat is not None and a.beats:
        L = 60 / g["bpm"]; s0 = g["phase_s"] + a.start_beat * L; d = a.beats * L
        print(f"ffmpeg -i {a.track} -af \"atrim=start={s0:.4f}:duration={d:.4f},asetpts=PTS-STARTPTS,afade=t=out:st={d-0.45:.3f}:d=0.45\" bed.wav   # beat 0 at t=0, {a.beats} beats = {d:.2f}s")
