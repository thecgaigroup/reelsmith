---
description: Compose original music for a video — analyze picture, write a cue sheet, compose, mix, review. Adapted from ReelCue's production workflow with Reelsmith's voice and rules.
---

# Scoring workflow

A step-by-step process for composing original music synchronized to picture. Use this when the brief asks for scored music (not a pre-made bed or `beats.py synth`). This workflow protects dialogue, locks to picture, and enforces the craft bar.

**Craft bar:** Work in a separate directory, protect originals, preserve dialogue and frame rate, never claim you listened unless you did, label everything "preview pending listening" until the user approves by ear, use no generation services without a quote.

## When to use this lane

- The user asks for original composed music for a specific video
- A music reference is provided to match the style
- The brief requires music synchronized to specific visual events
- Dialogue must be preserved and ducked under music

**Do not use for:**
- Pre-made music beds (use `music.md` sources instead)
- Synthetic beats only (`beats.py synth` is simpler)
- Template-driven work where music is secondary

## Workflow

### 1. Establish inputs

**Gather:**
- Target video file (the picture to score)
- Optional: music reference (a track or video whose style to follow)
- Optional: mood description ("playful but understated")
- Rights to all media

**Check the target:**
- Inspect all audio streams. Identify dialogue, effects, ambience worth keeping
- If old music needs removal and dialogue must stay, note that Demucs (not installed by default) can separate them, but check for bleed, missing words, and timing shifts
- Request clean audio stems if separation would fail
- Never sample the reference soundtrack

**Working directory:**
- Create a new project folder (e.g. `score-project/`)
- Keep the original video untouched
- All work happens in the project folder

### 2. Analyze sound and picture separately

**Profile the reference music (if provided):**
- Listen or examine for: tempo, swing, instrumental roles, register (high/low), brightness, space, harmonic movement, density, emotional arc
- Identify three defining traits and any uncertainties
- For example: "130 BPM, bright synth lead in the upper octaves, builds from sparse intro to dense drop, minor key with occasional major lifts"
- Dialogue, effects and silence in the reference distort statistics
- Label inferences when listening is unavailable
- Spectra alone cannot identify specific instruments

**Analyze the target video:**
- Use `review.py check` to get cut list, duration, and frame rate
- Inspect frames manually or with video tools to interpret events (cuts, moves, flashes)
- Use `beats.py grid` or `capcut_beatfit.py` to fit tempo from audio if present
- For visual tempo fitting: count cuts manually or use scene detection tools
- Check for half-time, double-time, or free timing patterns
- Exclude static intros when fitting tempo
- Favor the reference groove for irregular or sparse cuts
- Locate key actions using frame timestamps from `review.py` cut list

### 3. Plan the score

**Write plan.md and a cue sheet in your project folder.** Record:

- Reference traits (if applicable)
- Target duration, speech intervals (from `captions.py` transcript if speech exists)
- Key, chord movement, rhythmic motif
- Lead melody or hook
- Section lengths (intro, build, drop, breakdown, exit)
- Layer entrances and exits (when drums enter, when bass drops out)
- Climax moment
- Tail allowance (fade-out or hold)
- New musical ideas (what makes this original, not a copy)

**For each cue, record:**
- Time (in seconds, from picture start, on the beat grid)
- Visual meaning (cut, impact, spectacle, word landing)
- Musical change or hold (drop, breakdown, filter open, held beat)
- Effect type (impact, whoosh, reverse swell, chime)
- Perceptual peak (when the sound's loudest moment hits)
- Intended sync point (`offset_ms` from `music.md`)

**Adjust length if needed:**
- Shorten by removing repeats and rewriting transitions
- Lengthen by developing the motif and orchestration
- Preserve the emotional arc (build, peak, resolution)

### 4. Compose and audition

**Choose sources:**
- Library loops (CC0 or royalty-free with verified license)
- Synthesized elements (`beats.py synth`, Python stdlib waveforms)
- Recorded performances (with rights)
- One-shots for impacts, whooshes, effects

**Verify rights, pitch and harmony:**
- Run `validate_music_license.py` on your manifest
- Check pitch compatibility with `arrange.py` chroma tools (if using ReelCue modules)
- Keep a `manifest.json` with source, license, credit, SHA-256 for every loop

**Compose fresh material:**
- Write new melodic, rhythmic and arrangement ideas
- Avoid copying reference melodies, signature timbres or previous leads
- Use the reference for feel, not for literal copying
- Check local history (ReelCue's ledger concept) to avoid repeating leads

**Sketch and audition:**
- Sketch 15–20 seconds or the entire clip if shorter
- Solo a prominent melody or audition the groove and transitions
- Fix awkward phrasing, clashes, and speech masking
- Continue unless staged approval was requested
- **Without actual listening, label the output "preview pending listening"**

### 5. Design effects and mix

**Render buses:**
- `music.wav` — music stems summed (48 kHz, stereo, 24-bit)
- `fx.wav` — synchronized sound effects (whooshes, impacts, UI sounds)
- `voice.wav` — optional dialogue/VO stem (if preserving from target)

**Stem contract** (from ReelCue `cue.py finish`, now `score_finish.py`):
- Each stem must be exactly N frames at 48 kHz (match picture duration)
- Stereo (2 channels)
- No NaN or Inf values
- Use `duck_for_dialogue()` to duck music under speech (see `sfx_cues.py`)
- Apply `insert_hard_stop()` for held-beat breaks (see `sfx_cues.py`)

**Align effects to picture:**
- Use sync taps from `music.md` (attack leads by −60 ms for taps, peak at 0 ms for impacts, peak at +37 ms for whooshes)
- Place the perceived peak of each effect at the visual event
- Protect dialogue and musical continuity

**Mix to `full_mix.wav`:**
- Music (ducked under dialogue) + fx + voice
- Master to −14 LUFS integrated, ≤ −1.5 dBTP (see `loudness-accessibility.md`)
- Run `full_mix_qc_report()` to check band balance and mono compatibility

### 6. Review and deliver

**Encode finals:**
```bash
ffmpeg -i target.mp4 -i full_mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k full.mp4
ffmpeg -i target.mp4 -i music.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k music_only.mp4
```

**QC checks:**
- Duration match (audio and video within 1 frame)
- Frame rate preserved
- Opening and ending intact
- Sync at key moments (use `review.py check` for cuts and loudness)
- Loudness: −14 LUFS ± 0.5, true peak ≤ −1.5 dBTP
- Compare reference and score passages for groove, register, energy, roles

**Compare against reference (if provided):**
- Do corresponding passages match the groove?
- Is the register (high/low) similar?
- Does the energy arc track the reference feel?
- Are instrumental roles comparable?
- Check for repeated lead recordings or melodic contours (ReelCue's ledger check)

**Listen to the whole result:**
- State explicitly who listened and when
- State what remains unverified if no one has listened
- Preserve approved sections
- Remux and recheck after edits

**Deliver:**
- `full.mp4` — picture + complete mix
- `music_only.mp4` — picture + music stem only
- `music.wav` and `full_mix.wav` — 24-bit 48 kHz stereo stems
- Short note on:
  - Samples used (source, license, manifest)
  - Retained sound (dialogue, effects)
  - Checks performed
  - **"PREVIEW PENDING LISTENING"** label until user approval
- Credits (`credits.json` or inline)

**Rights and sharing:**
- Share only authorized content
- Keep case-study brands and private paths out of public materials
- Record all licenses in `manifest.json`
- Never redistribute raw loops or stems from royalty-free-but-not-open packs

## Tools

| Tool | Use |
|---|---|
| `scripts/review.py check` | Get cut list, verify loudness, cuts, duration |
| `scripts/beats.py` | Generate beat grid, fit loops, synthesize bed |
| `scripts/capcut_beatfit.py` | Fit constant BPM from audio with kick phase |
| `scripts/validate_music_license.py` | Validate manifest (CC0, CC BY only) |
| `scripts/sfx_cues.py` | Duck music under dialogue, insert held beats |
| `references/music.md` | Sync taps, bed-relative levels, role bank |
| `references/loudness-accessibility.md` | Master to −14 LUFS, −1.5 dBTP |

## Rules

- **Keys and APIs:** Optional (Demucs, faster-whisper). Never require paid services without a quote
- **Listening:** Label everything "preview pending listening" until someone actually listens
- **Dialogue:** Preserve it. Duck music under speech. Never silently delete programme audio
- **Rights:** Verify every sample. Manifest with source, license, credit, SHA-256
- **No generation services:** Do not call Fal, Higgsfield, or other music generation APIs without a quote and approval
- **Craft bar:** Work in a new directory, protect originals, check sync and loudness before delivery

---

**Adapted from [ReelCue](https://github.com/bmz404/ReelCue) v1.0.0-beta.1 (MIT License):**
- Copyright (c) 2026 ReelCue contributors
- Workflow and production guidance adapted to Reelsmith's voice
- See THIRD_PARTY_NOTICES.md for full attribution
