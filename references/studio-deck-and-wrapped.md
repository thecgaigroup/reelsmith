# Studio deck, podcast highlights and year-in-review craft (v5.19.0)

Full-stack orchestration, the tactile Braun-inspired music and catalog showcase deck, and the craft standards for podcast highlights and year-in-review ("Wrapped") reels. Documentation only: no new scripts, dependencies or paid paths. Short-form story and platform rules still apply on top of this file (`short-form-playbook.md`).

## 1. Full-stack orchestration

Reelsmith is a full-stack video orchestrator. It composes the skills, engines and tools available for the job and picks the right one per beat, instead of forcing every piece through one narrow engine. The engine choice on the storyboard (`SKILL.md`, "Pick the engine") names the renderer for the master; the supporting tools below can still feed it data, audio, type or review.

| Tool | Role in the stack |
|---|---|
| **HyperFrames** | Default renderer: HTML/CSS/GSAP/Canvas, data-driven and audio-reactive motion (decks, spectrum, gauges, charts). Skills ON; never `HYPERFRAMES_SKIP_SKILLS=1`. |
| **Remotion** | Type locked to speech (word-timed captions and kinetic highlights), narrated explainers, and campaign matrices after the master locks. |
| **OpenMotion** | HyperFrames-format pieces that need a Studio timeline handoff, or must pass OpenMotion's Studio lint and frame-exact export verifier. |
| **KREW Studio** | Music videos, characters, visualizers, mashups, remixes and mastering, when the brief is music-first. |
| **Procedural and FFT-reactive audio** | Beat grids (`beats.py`), cue sheets and cue SFX (`music.md`, `scoring-workflow.md`, `procedural-music.md`), and deterministic per-frame spectrum / VU / waveform extraction for reactive visuals. |
| **Kinetic typography** | House recipes and beat presets (`kinetic-type.md`, `kinetic_beat.py`), mask reveals, word-synced highlights. |
| **Red Chair QA** | Story and compulsion review plus the brand QA gate (`brand-qa.md`): fresh reviewer, stills first, scores to 8+. |
| **Quoted AI image / video generation** | Optional b-roll, stills or characters (`ai-generation.md`). Strict spend gate: quote first, and never run a paid call without the owner's explicit yes. |

Orchestration rules:
1. **Plan per beat.** On the storyboard, name which tool makes each beat (for example: librosa beat grid and FFT data, Canvas spectrum, GSAP kinetic type, Remotion word sync, Red Chair review). One renderer owns the master.
2. **Data before motion.** Reactive visuals are driven by analysis extracted from the final audio, not by hand-keyed guesses. Seek any frame twice, including backwards, and get the same pixels.
3. **Free and offline first.** Local ffmpeg, NumPy / librosa, GSAP and Canvas cover the deck and highlight standards below at $0.00. Paid AI is an addition, never the baseline.
4. **Same gates everywhere.** `review.py`, `brand-qa.md`, `beats.py lock` and `export.py` apply whichever tools were combined.

## 2. Tactile Braun-inspired music and catalog showcase (studio deck)

The approved pattern for a label, artist or release showcase: a mid-century, Braun-inspired studio turntable deck drawn in code, with real audio-reactive instruments and real release art. It is one look for music and catalog showcases, not a default look for every video. Baseline cost is $0.00: local ffmpeg, NumPy / librosa, HyperFrames, GSAP and Canvas.

### 2.1 Beat-locked 5-act structure

Acts 1 to 4 are weighted **2 / 2 / 3 / 1 bars** before the end card, and every cut snaps to a detected beat (librosa beats and bars, or a supplied BPM).

| Act | Content |
|---|---|
| **1. Live deck hero (from frame 0)** | The deck is already spinning on frame 0: hero sleeve, spinning 12-inch vinyl peeking out behind it, live 36-band spectrum, dB scale and timecode. Title and artist, no fade-in. |
| **2. Telemetry / tempo lock** | Editorial deck shift: dual stereo analog VU meters, live oscilloscope waveform strip, a mini spinning vinyl, and kinetic mask-reveal-up lines about the label or artist. |
| **3. Catalog sleeve cycler** | Peak-drop crescendo: catalog sleeves cut every **2 beats**, a spinning vinyl peeking symmetrically behind the centre sleeve, full-width spectrum, and 1 to 3 kinetic headlines. Sleeves cycle if there are more slots than sleeves. |
| **4. OUT NOW / release beat** | High-impact `OUT NOW` kinetic close with the release sleeve, spinning vinyl, streaming-platforms line and a compact spectrum. |
| **5. End card** | The verbatim official label / split-vinyl end card, **3.0 s**, start snapped to the nearest beat, on a clean dark ground. |

Cards inside Act 2 and headlines inside Act 3 split their act evenly and snap to beats.

### 2.2 Instruments and materials

- **36-band logarithmic FFT spectrum.** Deterministic 30 fps analysis of the stereo 48 kHz clip: 36 log-spaced bands from about 30 Hz to 16 kHz, drawn as segmented LED bars with decaying **peak-hold LED caps**, a calibrated dB scale, and a hot accent zone at the top. The same audio always yields the same frames.
- **Dual stereo analog VU meters.** Separate L and R meters driven by per-channel RMS, each with needle ballistics (fast rise, slower fall), a scale arc with the red zone above 0 VU, channel labels and a warm backlight.
- **Turntable hardware.** A spinning 12-inch vinyl with concentric micro-grooves, dual specular light sweeps, a kick-synced radial pulse, and a split-label groove; a brushed-aluminum tonearm that can drop onto the record on a beat; and an oscilloscope waveform strip.
- **Catalog art.** Square release artwork (non-square art is centre-cropped) on the deck, with the vinyl peeking behind the sleeve. Only real released artwork.
- **Analysis extras.** Sub / mid / hi energy, a 32-point waveform, beat pulse, beats and bars, all computed once at 30 fps and injected into the composition.
- **Type.** One display face plus one mono UI face; type auto-fits the safe width by shrinking only. Mask-reveal-up for headlines.

### 2.3 Audio master and delivery

- Two-pass ffmpeg `loudnorm` to **−14.0 LUFS ± 0.5 LU**, true peak **≤ −1.5 dBTP**; a re-check loop corrects AAC overshoot.
- Fades: 20 ms fade-in and a 0.95 s qsin tail. AAC 48 kHz stereo at 256 kbps, muxed to H.264 yuv420p with `+faststart`.
- 1080×1920, 30 fps; total length 12 to 60 s including the end card. $0.00 offline cost.

### 2.4 Multi-release year-in-review extension (label "Wrapped")

The same deck becomes a year-end jukebox for a whole catalog:
1. **Frame 0:** deck spinning, first release on the platter, FFT live, and a bold claim or curiosity gap (for example "from zero to a label in N days").
2. **Big numbers:** odometer slams (releases, tracks, artists) with the VU meters pegging on each slam.
3. **Runtime odometer:** the tonearm drops and a timecode counter runs to the total runtime.
4. **Chronological flipbook:** all releases flip through in release order on 2-beat hits, with date stamps and a hardware progress rail (one pip per release).
5. **Genre EQ console:** genre tags stamp onto the deck like EQ labels.
6. **Dual-turntable artist showcase:** a split screen with one spinning deck per artist and their release counts.
7. **End card:** the verbatim official label end card, 3.0 s, with a CTA.

Audio is a beat-matched mini-mix of short hooks from catalog tracks, with hard cuts on 2-beat hits and needle-drop or scratch SFX on sleeve flips. Show only verified catalog facts; leave out weak vanity metrics.

## 3. Podcast highlight and year-in-review ("Wrapped") craft standards

These apply to podcast and interview highlights, episode promos, and year-in-review reels for a show, label or studio.

### 3.1 Hard ban on boring podcast clips

- **Zero static-image loops.** A cover, logo or still held under the audio is a fail.
- **Zero stock-video wallpaper.** Generic b-roll behind a waveform is a fail.
- **Zero fragmented filler captions out of context.** Captions and kinetic highlights carry a complete thought (setup → tension → payoff); never chop a quote into stray words that lose its meaning.
- **Zero black frames or fade-in openers.** Frame 0 is already a lit, moving picture.
- **Zero repeated templates across a series.** Each episode or story gets its own visual metaphor.

### 3.2 Immediate 0 to 3 s visual hook

- Frame 0 is already in full motion (a rolling counter, a moving deck, a flipping chart) and legible with the sound off at mobile width.
- The hook is readable on frame 0 and finished by 3 s; something pays off between 5 and 10 s (`short-form-playbook.md`).
- Bold, high-contrast, mobile-legible typography; one keyword lit in the accent colour.
- Safe-zone discipline on 1080×1920: keep key type, faces and marks inside `x ∈ [84, 956]`, `y ∈ [188, 1535]`.

### 3.3 Bespoke visual metaphors

Pick a metaphor that fits the story, and rotate metaphors across a series:

| Metaphor | Use for |
|---|---|
| **Editorial broadcast console and spinning tape reels** | Show identity, episode intros, "on air" framing. |
| **Word-synced kinetic highlights with speaker tags and a live voice oscilloscope** | Quote-led highlights; words light up on their Whisper (or other word-timed) timestamps, with the speaker named. |
| **Radial milestone / countdown gauges ("Road to N")** | Progress toward a target, countdowns, episode or post milestones. |
| **Financial or inversion charts** | Market numbers, budgets, gaps between two numbers, an expectation flipped. |
| **Tactile thermal-paper / incident-telemetry flips** | Outages, incidents, timelines, receipts and printouts of what happened. |
| **Architectural blueprint / command grids** | Studio-wide Wrapped pieces that relay across several brands, products or media. |
| **Tactile studio deck** | Music and catalog stories (section 2). |

Each metaphor must still serve the story: a clear beginning, middle and end, and the four storytelling questions in `short-form-playbook.md`.

### 3.4 Brand end cards and audio

- **Mandatory verbatim official brand end cards.** Use the exact provided SVG / PNG marks as they are: never approximate, trace or redraw a logo, and never mix legacy or retired sub-brand marks with the current identity. Check the embedded mark against the canonical file (for example by sha256) when one is available.
- The end card holds about 2.5 to 3.0 s, is fully inside the safe zone, and carries a clear CTA.
- **Broadcast audio:** **−14.0 LUFS ± 0.5 LU**, true peak **≤ −1.5 dBTP** (`loudness-accessibility.md`). Speech stays intelligible; music beds duck under voices.

### 3.5 QA gates for these formats

- Frame 0 is not black (mean luma YAVG > 20) and is not a fade-in.
- No static-image stretch of 2 s or more; a new picture or type event every 1 to 4 s.
- All key elements inside the safe zone; spelling and spacing checked on the contact sheet.
- End card uses the verbatim official mark.
- Loudness and true peak within the targets above.
- Fresh reviewer scores every category 8+ (`brand-qa.md`).

## Related

- `short-form-playbook.md`: storytelling arcs, platform rules, pre-publish checklist.
- `music.md`, `procedural-music.md`, `scoring-workflow.md`: beat grids, cue sheets, beds.
- `kinetic-type.md`, `captions.md`: kinetic recipes and word-timed captions.
- `clipping-social-campaigns.md`: selecting podcast and interview moments.
- `brand-qa.md`: review gate.
