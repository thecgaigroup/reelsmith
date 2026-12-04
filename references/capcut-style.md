---
description: Load for a "CapCut style" fast-cut recap in 9:16 (about 54 s, about 30 shots) built from a folder of phone clips and photos, cut on the beat of one steady EDM track, no text, no VO, no natural sound. One recipe option among others, never the default. Holds the cut rules, shot-length table, mixed clip+photo handling, grade, whip-pan recipe, and the QA numbers.
---

# CapCut style (beat-cut recap from clips + photos)

An option, picked only when the user names it or asks for "fast cut", "CapCut look", or an event recap that is all footage and music. It is one recipe among the others in `SKILL.md` and is never the default. The other routes (client sizzle, templates, explainers) are unchanged. Engine: **ffmpeg only is enough** (HyperFrames only if a seam needs it). `scripts/capcut_cut.py` builds the whole cut from these rules (below); the commands here are what it runs. Paid generation stays on HOLD (see AI clips).

## Engine (`scripts/capcut_cut.py`)
```
capcut_cut.py plan   --clips DIR --photos DIR --track FILE [--chapters chapters.json] [--bpm auto|N] [--bars 30]
                     [--grade default|punchy|none] [--hook pan|tilt-up] [--seed 1] -o plan.json
capcut_cut.py render plan.json -o out.mp4 [--draft]       # --draft: 540x960, same cut frames; export.py refuses it
capcut_cut.py qa     out.mp4 plan.json -o qa.json [--adjudication adjudication.json]   # exit 1 on any FAIL
```
Free and offline (ffmpeg + numpy; scipy, librosa, OpenCV and RapidOCR are used when installed). Same seed, same inputs: byte-identical `plan.json`. `--hook tilt-up` changes only shot 1. `plan.json` logs every shot (`type, src, ss, mode, dir, amp, beats, start_frame, whip_in, whip_out, real_motion`, chapter, `needs_human_look`) and the warnings (`kick_R < 0.25`, `virtual-move used for N shots`, `short on photos`). `render` writes `out.mp4.render.json` with every ffmpeg command (the QA proves no text filter ran) and the measured loudness; if AAC pushes the true peak over −1.5 dBTP it re-masters with the loudnorm TP lowered by the measured overshoot. `qa` writes `approved: true` only when no check FAILs and no shot waits for a human look.
- **Detectors.** The safe-zone check needs OpenCV and the YuNet model (`scripts/fetch_models.py --yunet`, or `REELSMITH_YUNET=path`); the no-text check needs RapidOCR (`pip install rapidocr_onnxruntime`). When either is missing that check FAILS: the cut cannot be claimed text-free or face-safe. The photo composer runs at plan time only when both are present (otherwise `plan.json` says so).
- **adjudication.json** (next to `plan.json`, or `--adjudication`): `[{"shot": 12, "frame": 640, "kind": "face"|"text"|"human_look", "reason": "guitar body"}]`. A row with a reason clears that hit (`frame` may be omitted for a whole shot). Every row is kept in `qa.json`.
- **needs_human_look** is set from the shot's middle frame: a bright planar (whiteboard-like) region or text-ish high-frequency print. OCR misses handwriting and some shirt/hat print, so `qa` holds such shots as NEEDS_REVIEW until a person looks and adds a `human_look` row.
- **Inputs it reads:** `ai-*` clips (supplied only) go to 2-3 short booth slots and need `name.crop.json` (`{"x","y","w","h"}`) or `qa` fails; `photo.focus.json` (`{"focus_x": 0.3}`) turns a landscape photo blur-fill into a hard crop; twins (`-2`, `copy`, `bw` suffixes, `(2)`) and B&W copies collapse to the colour file; B&W-only photos are left out.

## Use / don't use
- **Use:** conference, event, studio or venue recap; phone footage plus stills; the user wants energy, no words.
- **Don't use:** anything that needs on-screen text, VO or captions (client-sizzle, explainer, templates), a cinematic or slow brand film, speech-led footage, or a deck with no real footage. Fewer than about 12 usable video windows and 10 photos: say so and offer another route.

## What the reference clip measured (LinkedIn recap, 720x1280, 30 fps, 53.8 s)
| Item | Spec said | Measured |
|---|---|---|
| Shots | ~30 | 36 (35 cuts); mean 1.5 s, median 1.1 s, min 0.4, max 4.85 |
| Length mix | avg 1–2 s | 16 shots ≤1.0 s, 10 at 1–2 s, 10 over 2 s |
| Photos | hard cuts 1–2 s | bursts of 4–6 photos at **0.5 s** each (20.4–22.4 s, 26.4–29.0 s); some landscape photos letterboxed in black |
| Hook | longest, ~4 s, tilt-up | 4.85 s wide pan across an LED ceiling wall; a tilt-up is not confirmed (vertical motion ≈ 0). A 4.7 s booth pan follows it |
| Seams | whip blur | hard cuts ~25, whip/blur ~6, soft dissolve or tilt hand-off ~5 |
| Music | one EDM track, constant level | ~124 BPM (librosa 123.05), LRA 2.1 LU; kick lock weak (kick_R 0.27) |
| Cut-to-beat | on the beat | **not locked**: 14% of cuts within 70 ms of a 124 BPM beat, 54% of a half-beat (chance ≈ 58%). The cuts cluster near 0.5 s multiples |
| Loudness | n/a | −9.4 LUFS, true peak +0.9 dBFS (ours masters to −14 / −1) |
| Exit | tilt-down | last shot 2.7 s ends tilting to the floor (visual) |
| Look | bright, saturated | mean luma 0.29, saturation mean 0.49 (p90 0.79), p99 luma 0.74: saturated and contrasty, not especially bright |
Treat the reference as feel, and the rules below as the spec. We cut **tighter on the beat** than the reference did.

## Inputs
Folder `clips/` (video), `photos/` (stills), one track. Chapter by filename prefix or `chapters.json` (`venue, booth, people, moment, expo, close`). Optional supplied AI/stylized clips go in `clips/` with an `ai-` prefix.
Scan each clip for real camera motion before choosing windows: phase-correlate downscaled frames (numpy, no OpenCV) for per-frame dx, dy, and a sharpness score; skip windows with an internal cut or a blank/white frame.

## Beat grid (constant tempo)
1. `python3 scripts/capcut_beatfit.py track.mp3 -o grid.json --start-beat 16 --beats 120` fits one constant BPM and picks the phase from the **kick band**. `beats.py grid` (librosa beat_track) quantizes tempo and drifts on a steady bed: a 134.00 BPM track came back as 136.0 and 0 of 28 on-beat cuts passed `beats.py lock`. Use it only for non-constant music.
2. Run the printed `ffmpeg atrim` so the cut starts on a kick, with beat 0 at t = 0. Pick a start past the intro where the level is steady. Length = a whole number of bars (30 bars at 134 BPM = 53.7 s).
3. Frame of beat *b* = `round(b * 60/BPM * 30)`. At 30 fps that is at most 16.7 ms off the beat; that is the tolerance, not an error.
4. `kick_R` below 0.25 means the bed has no clear kick: ask for another track, or label the cut "loose" and widen QA.

## Cut rules
- Cut **on a beat** or, for photo holds only, on a half-beat (a 1.5-beat photo hold is the default). Runs of half-beat holds resolve back to a whole beat: 1.5 + 1.5 = 3 beats, so the next video shot starts on a beat. Every cut, whole or half, lands within 1 frame (±34 ms) of its beat or half-beat time.
- **Land on downbeats (bar starts, every 4th beat):** hook start; each chapter change (every 8 or 16 beats); first stylized/AI clip; the special-moment shot; start of the exit tilt; last shot.
- **Mid-motion:** both sides of a cut are moving. Outgoing and incoming clips move the same way (pan left into pan left) at constant velocity, no ease-in or ease-out at the cut. Start incoming windows 3–6 frames into the move. Never hold on a static frame before a cut, except stills.
- One primary seam: the hard cut. One accent seam: the whip-pan (3–6 per cut, only between two fast-motion video shots). No dissolves, no fades, no flashes.
- Cuts per second stay at or below 3 (1-beat photos at ≤170 BPM are 2.8/s). No white flash frames.
- No two consecutive shots from the same source file.

## Shot length (beats → seconds)
| Shot | Beats | s @124 | s @128 | s @134 |
|---|---|---|---|---|
| **Photo hold** (default, any chapter) | 1.5 | 0.73 | 0.70 | 0.67 |
| Photo burst (people chapter, 3–5 in a row) | 1–1.5 | 0.48–0.73 | 0.47–0.70 | 0.45–0.67 |
| Photo, longest | 2 | 0.97 | 0.94 | 0.90 |
| Fast-motion video | 2–4 | 0.97–1.94 | 0.94–1.88 | 0.90–1.79 |
| Standard or pan video | 4–6 | 1.94–2.90 | 1.88–2.81 | 1.79–2.69 |
| **Hook** (strictly the longest shot) | 8–9 | 3.87–4.35 | 3.75–4.22 | 3.58–4.03 |
| Exit tilt (shorter than the hook) | 6–8 | 2.90–3.87 | 2.81–3.75 | 2.69–3.58 |
Seconds = beats × 60 / BPM. **Photo hold is 0.5–1.0 s, default 0.7 s** (Marc's decision, Dec 3). A 1-beat burst photo is 0.45 s at 134 BPM, under the 0.5 s floor: use 1.5 beats there, or 1 beat only at ≤120 BPM. At 170 BPM or above use 2 beats.
Targets for ~54 s: 28–36 shots, median 0.7–2.0 s (photo holds are about half the shots, so the median sits near 1 s), 40–60% of shots at or under 1.0 s, no shot over the hook. Chapter order and beats out of 120: venue 22–26 (hook first), booth 24–28 with 2–3 stylized shots mid-video, people 16–20, special moment 8–10, expo floor 20–24, close 8–12, then the exit 6–8.

## Mixed clip + photo handling
- Order by chapter, then alternate video and photo so no more than 3 photos or 2 videos run back to back (the 1-beat burst is the one exception).
- Photos are **hard cuts, no Ken Burns, no zoom, no drift.** Check the first and last frame of each photo shot match.
- **No photo repeats**, including twins: `-2` exports and black-and-white copies of the same base id count as the same photo. Keep the colour variant. B&W-only photos stay out.
- **Portrait photo or clip:** cover-crop to 1080x1920 at its subject (default centre).
- **Landscape photo:** blur-fill (the photo fitted to width over a blurred, darkened copy) unless a `focus_x` is given and the subject is under 56% of the frame width, then a hard crop at that focus. Black bars are not allowed (the reference used them; we don't).
- **Landscape video:** crop 9:16 from the 1920-high scale with the window sliding at constant velocity (600–1200 px per shot). That is a virtual pan. A real handheld pan always beats a virtual one; log which one each shot is.
- Static sources need a virtual move. Virtual tilts (crop window moving through a 1.35x zoom) are for the hook and exit only, when no real tilt exists. Say so in the ledger.
- Strip clip audio (`-an`). The only sound is the track.

## Hook and exit
- **Hook:** shot 1, on beat 0, the longest shot (3.5–4.5 s), a wide venue move, no subject close-up. Nothing before it, no black. **Default: lateral pan** (a landscape clip or a virtual pan at constant velocity across a wide space, zoom 1.3 with the window aligned to the bottom so floor-level faces stay out of the bottom 672 px). **Alternate, by parameter (`hook: tilt-up`, `--hook tilt-up`): a tilt-up** (real, or a virtual crop window rising through a 1.35x zoom). Only the pan is the default.
- **Exit:** a human fun beat (laugh, dance, group cheer) in the last 8–10 beats, then one tilt-down shot ending on the floor or ground as the exit (6–8 beats, constant velocity). The bed fades over the last 0.45 s. No end card, no logo, no text.

## Grade preset (saturated, high-contrast, bright; not cinematic)
```
eq=contrast=1.08:saturation=1.55:gamma=1.06:brightness=0.02,curves=m='0/0.01 0.25/0.21 0.5/0.54 0.75/0.83 1/1',unsharp=5:5:0.5:5:5:0
```
Tested on 7 phone clips (frames at 6 per clip): luma std 0.225 → 0.281, saturation mean 0.360 → 0.468 (p90 0.636 → 0.802), p99 0.827 → 0.943, crushed (<0.04) 2.2% → 4.3%. **Punchy variant** (darker venues): `eq=contrast=1.10:saturation=1.45:gamma=1.04,curves=m='0/0 0.2/0.16 0.5/0.52 0.8/0.86 1/1'` gives saturation 0.506, std 0.274, crushed 9.6%. Targets after grade: saturation mean 0.45–0.55, luma std 0.24–0.29, p99 ≤ 0.95, crushed ≤ 15%. Apply the same chain to videos and photos, once. Don't stack it on footage already graded. Check skin tones on the people chapter.

## Whip-pan seam (accent)
Directional blur on the last 4 frames of the outgoing shot and the first 4 of the incoming one, no dissolve. ffmpeg, per shot, with `n` = frame index in the shot and `N` its frame count:
```
gblur=sigma=8:sigmaV=0.01:steps=2:enable='eq(n,N-4)',gblur=sigma=24:sigmaV=0.01:steps=2:enable='eq(n,N-3)',
gblur=sigma=50:sigmaV=0.01:steps=2:enable='eq(n,N-2)',gblur=sigma=90:sigmaV=0.01:steps=2:enable='eq(n,N-1)'      # outgoing tail
gblur=sigma=90:sigmaV=0.01:steps=2:enable='eq(n,0)',gblur=sigma=50:sigmaV=0.01:steps=2:enable='eq(n,1)',
gblur=sigma=24:sigmaV=0.01:steps=2:enable='eq(n,2)',gblur=sigma=8:sigmaV=0.01:steps=2:enable='eq(n,3)'      # incoming head
```
Put it after the grade. The blur is horizontal for a pan. Use `sigma=0.01:sigmaV=...` for a tilt. Blur direction matches the pan on both sides. HyperFrames: an SVG `feGaussianBlur stdDeviation="s 0"` set per frame by the same ramp, with the 8-frame window ending on the beat.

## AI-generated or stylized clips
Use them only if the user supplied them (`ai-` prefix, or a supplied game capture or render). 2–3 shots, 3–4 beats each, mid-video in the booth chapter. Crop out any HUD, browser bar, caption or watermark (a text-free crop; log the crop box). Apply the same grade. **Never generate paid AI for this recipe without a quote approved by Marc; paid generation stays on HOLD** (`ai-generation.md`). Disclose AI media in the delivery notes (`brand-qa.md` item 7).

## QA checklist (brand-qa.md still applies)
| Check | Pass |
|---|---|
| No overlaid text, logo, caption, watermark | Look at one frame per shot plus every first and last frame. Signage inside the scene is fine. Any legible third-party brand mark, or any HUD or UI text, is cropped or cleared |
| Cut on beat | Planned cut frame within ±34 ms (1 frame) of its beat or half-beat for every cut, and the cut found in the rendered video within 1 frame; fail if any is over 67 ms |
| Independent kick check | On the **whole-beat cuts only** (half-beat holds sit between kicks): extract the output audio and measure each cut's distance to the nearest kick: median ≤ 40 ms and at least 60% within 40 ms (kick detection reads 20–30 ms late) |
| Cut detection | Every planned cut is found within 1 frame in the rendered video |
| Shot lengths | 28–36 shots, median 0.7–2.0 s, 40–60% ≤ 1.0 s, hook strictly longest at 3.5–4.5 s, exit shorter than the hook |
| Photo holds | Every photo 0.5–1.0 s (±1 frame), median about 0.7 s |
| Photos | Unique, no twins, first/last frame diff ≤ 0.5 (0–255 mean) outside whip frames |
| Loudness | −14 LUFS ±0.5 integrated, true peak ≤ −1.5 dBTP (loudnorm target TP −1.7 so AAC keeps it under −1.5), measured on the encoded file; short-term p5–p95 spread ≤ 3.5 LU and LRA ≤ 4 LU (constant level) |
| Audio content | One music track only; clip audio stripped (`-an`) |
| Format | 1080x1920, 30 fps, duration within a whole number of bars |
| Safe zones (tool) | Sample the **output** at about 5 fps for video shots (3 frames per photo) and run a face detector (YuNet): every face fully inside y 220–1248 and off the right rail (x+w > 850 and y+h > 845). Faces under 54 px wide are reported as minor. Eyeball every raw hit: guitars, drums and bags trip the detector. Photos: compose the layout against the detector run on the *graded* frame, with a 24 px margin. `review.py check` for the phone view |
| No lettering (tool + eyes) | OCR (RapidOCR) the same sampled frames: hit = conf ≥ 0.6, ≥ 3 alphanumerics, height ≥ 20 px. Photos get a redaction pass (pixelate + blur) at source size and again on the composed 1080x1920 frame, because OCR is scale dependent. OCR misses handwriting and some shirt or hat print, so also look at every shot: no whiteboards, shirts or hats with legible print, gear brand plates or screens. Note any adjudicated hit |
| Real motion | Prefer real handheld windows (phase-correlation scan); log `real_motion` per shot and report the share of runtime. Virtual pans and tilts are the fallback and are logged as such |
| Flashes | ≤ 3 cuts/s, no full-white frames, no luminance flip across a seam |
| Grade | Targets above; compare the graded and ungraded contact sheet |
| Spelling and spacing | Not applicable: the recipe has no text. If text is ever requested, stop: that is another recipe. Then run the `brand-qa.md` typo denylist and a second-pass read of every string |
The prototype that produced the numbers (`build_sample_v2.py`, `qa_capcut_v2.py`, `qa_vision.py`, `cand.py`) is `/workspace/capcut-style/` on a Grok Bot box; it is not part of the skill. The engine is `scripts/capcut_cut.py`; its acceptance tests are `scripts/test_capcut_cut.py` (generated fixtures, no real media).
