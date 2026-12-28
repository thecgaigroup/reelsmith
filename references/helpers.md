# Helpers (tested; install on first use)

For the latest dated version audit and upgrade candidates, see [toolchain-audit.md](toolchain-audit.md). Keep existing pins until the upgrade has passed a test render.

- **Manim** (diagrams, math): venv `pip install manim` (apt `libcairo2-dev libpango1.0-dev pkg-config`; `MathTex` also
  needs `texlive-latex-extra dvisvgm`). `manim -t --format mov -qm scene.py Scene` gives a qtrle alpha clip. Composite
  at time T: `[1:v]setpts=PTS-STARTPTS+T/TB[m];[0:v][m]overlay=…:eof_action=pass`. Example: `manim-example/`.
- **Lottie:** HyperFrames: local `assets/lottie.min.js`, `lottie.loadAnimation({…, autoplay:false, path:"assets/x.json"})`,
  pushed to `window.__hfLottie` (the runtime seeks it). Remotion: `@remotion/lottie`. Example: `lottie-example/`.
- **auto-editor** (cut silences from user footage): venv `pip install auto-editor`; `auto-editor in.mp4 -o cut.mp4 --no-open`.
- **Transcribe:** `$HF transcribe a.mp3 -e parakeet --json` (word times) or `--to srt`. WhisperX: venv
  `pip install whisperx` (~7.5 GB; `--device cpu --compute_type int8`).
- **ffmpeg recipes:**
  - Concat mixed clips: `concat=n=N:v=1:a=1`.
  - Duck: `[mus][vo]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300`, then `amix=normalize=0`.
  - Loudness: two-pass `loudnorm=I=-14:TP=-1.5:LRA=11` (or `export.py loudnorm`).
  - GIF: `fps=15,scale=640:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer`.
  - Seamless loop repeat: `reelsmith.py loop VIDEO --times N -o out.mp4` (stream copy).
- **Beat grid / music:** `beats.py grid track.mp3 -o beatgrid.json` (librosa -> `hyperframes beats` -> fixed BPM);
  `beats.py snap beatgrid.json --durations 3,2.5,4 --unit bar`; `beats.py fit track.mp3 --seconds 22 -o bed.mp3`
  (trims to a bar line, fades out); `beats.py synth -o bed.mp3 --bpm 120 --seconds 30 --mood bright` (free fallback).
  SFX cues use that same grid (`music.md`), including launch sync taps and the role bank. Do not add a separate sound package.

## Spoken / raw takes (post)
Use this when the job is cutting talking-head, interview, or other raw spoken selects. Client sizzles stay
storyboard-first (`storyboard.md`); this does not replace that board.

Pattern only — do **not** install [browser-use/video-use](https://github.com/browser-use/video-use) or add it as a dependency.

1. **Transcript first.** Transcribe with the tools above (`$HF transcribe` or WhisperX). Read words and times. Do not dump every frame into the prompt.
2. **EDL, then confirm.** Write a short list: source, in, out, why (keep / drop filler / drop a false start). Show it. Do not cut until the user says yes.
3. **Cut.** `auto-editor` for silence, or ffmpeg trims from the approved list. Fade audio about 30 ms across each cut so it does not pop. Burn captions with `captions.py`.
4. **Filmstrip self-eval.** `review.py check` and look at `contact.jpg` plus a frame on each cut before anyone sees the cut. Hunt jumps, pops, captions under UI, and dead air. Fix and re-check. `review.py` lists the cuts (`cuts.json`) and warns on clicks at cuts; the self-eval steps and the three-pass cap are in `review-and-qa.md`.

### Filler and pause cuts (numbers)

- **Word-level, verbatim transcript.** Never phrase-level SRT for cutting: it loses the sub-second gaps. A transcriber that drops "um" and "uh" hides them; it does not remove them.
- **Free filler check.** Local `parakeet` and WhisperX often drop fillers. A gap of 150 ms or more between two words whose audio is voiced (RMS well above the room tone measured in a true pause) may be a filler, a breath, or an intentional pause — review each one before you cut. Never infer cuts from gaps alone; preserve speaker intent and obtain approval before removing any speech.
- **Cut targets.** Silences of 400 ms or more are the cleanest cuts. 150–400 ms phrase boundaries work after a look at the frames either side. Under 150 ms is mid-phrase: do not cut.
- **Never cut inside a word.** Snap every edge to a word boundary, then pad it: 30–200 ms (a worked default is 50 ms before the first kept word and 80 ms after the last). Transcript times drift 50–100 ms; the pad absorbs that.
- **Air at speaker changes:** about 400–600 ms; less for fast social, more for documentary.
- **Keep the peaks.** Let a laugh or reaction after a punchline run. Every cut has to work on picture and sound together.
- **Packed transcript.** For choosing takes, read one line per phrase with its `[start–end]` (break on a silence of 0.5 s or a speaker change), not the raw word JSON.
- **Render order.** Cut each segment with its fades, join with `-c copy`, add overlays, burn subtitles last (`captions.md`).

Paid hosted transcription (ElevenLabs Scribe) keeps fillers best. It needs a key and is not the default here; quote it first like any paid step.

*Source: browser-use/video-use (MIT, Copyright (c) 2026 Browser Use, github.com/browser-use/video-use @43cfc56), `SKILL.md` (Hard Rules, Cut craft, packed transcript). Numbers restated; the voiced-gap filler check is ours.*
