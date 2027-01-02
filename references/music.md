# Music: sources, licenses, beat grid

## Order of preference
1. The user's own or licensed track. Ask for the license if it's unclear.
2. A verified royalty-free track from the sources below. Log it in `credits.json`.
3. `beats.py synth` bed (generated with ffmpeg, no rights issues) as the fallback.
4. **Optional procedural bed (music-skill)** — only when named: compose editable MIDI to CC0/free instruments and stems (`procedural-music.md`). Zero paid AI audio. Never the default.
5. Fal music generation: quote only (`get_pricing` -> `estimate_cost`), and only after explicit approval.

Test track (in the package): `assets/music/militaire-electronic-32s.mp3`, "Militaire Electronic" by
Kevin MacLeod, CC BY 3.0 (Wikimedia Commons via Openverse). Its beat grid and `CREDITS.txt` sit next to it.
Credit is required in the end card or description.

## Sources (licenses verified 2026-10-23)
| Source | License | Attribution | API | Watch out |
|---|---|---|---|---|
| Incompetech (Kevin MacLeod) | CC BY 4.0 (paid no-credit option) | Required: "Title Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0" | No | Use the exact credit text |
| Pixabay Music | Pixabay Content License | Not required (credit appreciated) | No music API | No standalone resale. Some tracks get Content ID claims; keep the download page URL |
| YouTube Audio Library | Standard: YouTube use only; some tracks CC BY | CC BY tracks need credit in the description | No | Not for other platforms unless CC BY |
| Free Music Archive | Per-track CC | Per track | No | ND = no sync to video; NC = no ads or promos |
| ccMixter | Per-track CC, many NC | Per track | No | Sampling licenses can't be used in ads |
| Openverse audio / Wikimedia Commons | Per-item CC0, CC BY or CC BY-SA | Per item (the API returns the attribution text) | Yes (`api.openverse.org`, anonymous, rate-limited) | Verify the license on the landing page; BY-SA makes the video BY-SA |
| Mixkit | Free license (commercial OK); "Restricted" items are personal only | No | No (bots are forbidden) | Download by hand only |

Never rip music from videos or streaming services. Commercial ads need a commercial license (no NC).
Background: creativecommons.org/legalmusicforvideos.

## Beat grid
    beats.py grid track.mp3 -o track.beatgrid.json     # librosa -> hyperframes beats -> fixed --bpm
    beats.py snap track.beatgrid.json --durations 3,2.5,4 --unit bar
    beats.py fit track.mp3 --seconds 22 -o fitted.mp3 --grid track.beatgrid.json   # ends on a bar line, fades out
    beats.py synth -o bed.mp3 --bpm 120 --seconds 30 --mood bright|dark|calm
    beats.py lock track.beatgrid.json _review/cuts.json [--tol 0.07] [--offset 0]   # cuts on a beat vs chance
`beatgrid.json` holds `{engine, bpm, beats[], downbeats[], bars[], sections[], duration}` in seconds.
`reelsmith.py render --music track.mp3` builds or reuses the grid, starts at the first downbeat and snaps
scene cuts to it (templates choose `beat`, `half` or `bar` units).

`beats.py lock` reads the `cut` rows of `cuts.json` (flashes and fast moves do not count) and reports how many land within 70 ms of a beat, against the share you would get by chance on that grid. Four or more cuts, at least half on the beat and at least 1.8× chance: a beat-synced edit. `--offset` is where the music starts in the picture. A negative `median_offset_ms` means the cuts land early. Use it on our own cut before delivery and on a reference music video in a shot ledger (`storyboard.md`). *Approach after JuneYaooo/rea-video (Apache-2.0, Copyright 2026 JuneYaooo, github.com/JuneYaooo/rea-video @bb11b13), `rea_video/audio.py`; re-implemented in Python, with chance measured from the grid. Tests: `scripts/test_beat_lock.py`.*

## Mixing
- Music sits about -18 to -20 LU under the narration. Duck to about 35% under VO with
  `sidechaincompress` (the pipeline does this), using 8-frame ramps.
- Fade in 0.5 s and out 1.5 s; end on a downbeat.
- Master with two-pass loudnorm to -14 LUFS integrated and -1.5 dBTP for social (see loudness-accessibility.md).

## Sound on the beat

Picture and sound share one clock. Write the cue sheet on the storyboard (`storyboard.md`), in the same times as the shots. Do not keep a second timeline in a side file the comp does not read.

```js
const b = (n) => n * (60 / bpm); // beat n, in seconds. A half-beat is b(n + 0.5).
```

HyperFrames and OpenMotion tweens and `<audio data-start>` use `b(n)`. Remotion uses `Math.round(b(n) * fps)`. When a track exists, `beats.py grid` is the table (`beats`, `downbeats`, `bars`). A cue is a grid time plus the role's sync tap (`offset_ms` below). It is not a number typed from memory.

| On screen | Sound | Gain |
|---|---|---|
| Word or line lands | Short whoosh, then a soft blip | 0.12–0.20 |
| Chip, badge, cursor click | Click or pop. Pitch rises across a run | 0.15–0.25 |
| Build into the spectacle | One riser, ending on the hit | ~0.20 |
| Spectacle or logo slam | One impact | 0.25–0.35 |
| End mark | Chime, in the bed's key | ~0.15 |
| Drift, grain, idle | Silence | — |

Accent. Continuous motion stays quiet. One impact and one riser per film. On a launch reel that riser is the reverse swell in the role bank. Hero hits sit at 0.25–0.35, support at 0.08–0.20, and the bed ducks under speech and under the impact. Pan follows on-screen x, from −1 to +1. Tonal hits stay in one key. Those linear gains are the narrated mix, once the bed is already ducked. A music-led launch uses the bed-relative levels below instead of copying one gain onto every stem.

### Sync taps

`b(n)` is the picture event: the cut, the cursor press, the word landing. The wav does not all start on that instant. Write `offset_ms` on the cue so the sync point meets the frame you mean. A tap uses its attack. A whoosh, a swell, and an impact use their peak.

These taps are medians measured on music-led launch references. They are the house default. Move one when the storyboard says the feel is early or late.

| Role | Sync point | offset_ms |
|---|---|---|
| Tap, tick | attack leads the cut | −60 |
| Knock | attack leads the cut | −40 |
| Click (cursor press) | attack leads the press frame | −11 |
| Pop-in thump | peak just after the land | +30 |
| Whoosh into a seam | peak just after the cut | +37 |
| Reverse swell into the spectacle | peak just after the cut | +42 |
| Impact, logo slam | peak on the frame | 0 |

Place the file so that point sits at `b(n) + offset_ms / 1000`. HyperFrames: `data-start` is the start of the file, earlier than the sync point by whatever attack or peak lives inside the take. Remotion: `from` is `Math.round((b(n) + offset_ms / 1000) * fps)` minus the frames before that sync point. A run of the same role stays apart: ticks about 66 ms, keys about 87 ms, pops about 114 ms. Tighter than that, the row becomes a buzz.

### Bed-relative levels

On a music-led launch, measure the music's median level in the second before the cue. Set the effect so its loudest ~50 ms sits about 3–10 dB over that median (`bed_db`). UI ticks, clicks, and pops sit at the low end, or under the accent. The one impact sits at the top. The bed steps down before that impact. It does not duck under every tick.

Narration still uses the linear gains in the table above, with the bed ducked under speech (`Mixing`). Master the sum to about −14 LUFS (`loudness-accessibility.md`). Sparse hits still need a sustained bed (Hits without a new package).

### Launch role bank

Name roles on the cue sheet. One row per designed sound. The bed stays the licensed track or `beats.py synth`. Shapes stay the stdlib and ffmpeg sketches below. This list is the recipe. It is not a sample library.

| Role | Lands on | Feel |
|---|---|---|
| whoosh | the primary seam | short; peak just after the cut |
| tap / click | chip, badge, cursor press | short; attack leads the frame |
| knock | a physical UI beat, when the storyboard names one | mid; attack leads the frame |
| reverse swell | the build into the spectacle | one per film; peak just after the cut |
| impact | spectacle or logo slam | one per film; peak on the frame; bed steps down first |
| chime | end mark | in the bed's key |
| drift, grain, idle | holds | silence |

A launch kit is that list filled in: role, `b(n)`, `offset_ms`, `bed_db`. One clean impact on the lockup. Leave a 252-sound bank upstream.

### Measured SFX check

Read the mix the way you read stills. Three passes, all on the house clock. When scoring to picture (not music-first or beat-synced work): lock picture timing before building the cue sheet, since the cue sheet reads the picture's shot frames and word times, and any later timing change means rebuilding the cue sheet and the mix, not nudging one stem.

1. **Timeline.** The cue sheet is the transcript: time, role, `offset_ms`, `bed_db`, picture event. A transient with no row is a hardcoded time or a stale file.
2. **Sheet.** Seek the picture to `b(n)` and Read that frame (`brand-qa.md`). The sync point belongs to that frame. `review.py check` reports integrated LUFS and true peak on the encoded file.
3. **Critique.** Timestamp the first failure and fix that row before you re-render the film. Sync: the attack or peak is within a frame of `b(n) + offset_ms`. Level: the accent is 3–10 dB over the prior-second bed, and UI detail stays under the impact. Density: one impact, one riser or reverse swell, runs keep their gap, idle stays quiet.

The sound score in `brand-qa.md` uses this check. It does not install a listener. It is separate from the SageCut frame ladder.

### Hits without a new package

The bed stays the licensed track or `beats.py synth`. When the brief wants hits, synthesize them with Python stdlib or ffmpeg. Do not add an npm audio library, and do not vendor a sound-design skill.

Shape, not a dependency: a kick is a sine that drops in pitch with a short decay; a hat is a short burst of high noise; an impact is a low sine plus noise, decay under about 200 ms; a whoosh is band-limited noise swept upward. An impact's peak lands on `b(n)`. A tap's attack leads that frame, and a whoosh or swell peaks just after it (Sync taps).

Master to about −14 LUFS integrated. Leave headroom so the encoded AAC file stays at or under −1 dBTP (`loudness-accessibility.md`). A bed of tiny hits and silence will not reach −14 without crushing. Lengthen the bed. Do not slam a limiter to fake the number.

HyperFrames and OpenMotion (root of `index.html`): one `<audio id="…">` per stem, with `data-start`, `data-duration`, and `data-track-index`. Do not call `play()`. From 0.8.197 onwards (including 0.9.7) the renderer sums multiple audio clips. Remotion: a `<Sequence from={frame}>` per cue, then `export.py loudnorm` on the final, because Remotion does not normalize.

Check: every transient's sync point sits on `b(n) + offset_ms` (Sync taps). A hit with no cue row is a hardcoded time or a stale file. Seek the picture to that `b(n)` and read the frame (`brand-qa.md`). This repo does not ship an `sfx` package. The pattern is this section.

## Scout notes

- **[scoring-workflow.md](scoring-workflow.md)** — When the brief asks for original composed music synchronized to picture, use this workflow: analyze, plan, compose, mix, review. Adapted from [ReelCue](https://github.com/bmz404/ReelCue) (MIT).
- **[procedural-music.md](procedural-music.md)** — Optional [music-skill](https://github.com/owoevan-dev/music-skill) (MIT) procedural bed lane: editable MIDI → CC0/free instruments → WAV/MP3/MIDI/stems. Helper: `scripts/procedural_music.py`. Opt-in only; never vendors sound banks.
- [whaleyxbt/claude-motion](https://github.com/whaleyxbt/claude-motion) — cue sheet on the picture's timeline, gain hierarchy, −14 LUFS, stdlib generators. Not installed.
- [Sunwood-ai-labs/hyperframes-motion-reel-skill](https://github.com/Sunwood-ai-labs/hyperframes-motion-reel-skill) — `b(n)` beat grid, code-generated kick and impact on that same grid. Not installed. HyperFrames skills stay the HeyGen ones, and they stay on.
- [Leonxlnx/earshot](https://github.com/Leonxlnx/earshot) (MIT) — launch-preset ideas only: `offset_ms` taps, `bed_db`, a role kit, and critique / sheet / timeline as measurements. [LexnLin, earshot v0.4](https://x.com/LexnLin/status/2113393065427620076). The sound bank, the skills, and the MCP are not installed. CPU listening stays local if anyone runs it later; this repo does not (`ROADMAP.md`).


## Modern music style palette (v5.20.0)

Added 2026-12-22 from Marc's direction: keep music modern and stop reusing the same bed. The order of preference, licenses and beat-grid rules above still apply. This palette widens the choice of **style**; the track still comes from a licensed source, the user's track, `beats.py synth`, or the optional procedural lane (`procedural-music.md`). Paid AI music stays quote-only.

Pick the style for the story first, then check the rotation log: **do not reuse the same music style or the same track back-to-back, or within the last 3 videos of the same series** (`scripts/rotation_log.py check`).

| Style id | BPM | Sonic character | Fits | Free / offline route |
|---|---|---|---|---|
| `warm-analog-synth-pulse` | 100–118 | Rounded analog bass pulse, soft detuned pads, gentle sidechain, warm tape tone | Brand stories, product explainers, premium tech | Procedural MIDI (saw/square bass + pad, light saturation); CC0 / Pixabay "synthwave" filtered for warmth; `beats.py synth --mood calm` base |
| `uk-garage-2step` | 128–136 | Swung shuffled hats, syncopated kick, skippy 2-step snare, chopped vocal-less chords, sub bass | Fast social hooks, fashion / lifestyle recaps, launch teasers | Procedural drums with swing 58–64%; search CC0 / Pixabay "UK garage", "2-step"; check license per track |
| `minimal-braun-electro-acoustic` | 84–104 | Dry clicks, muted mallets, soft felt piano, restrained analog blips, lots of space | Studio deck / catalog showcases, design-led brand pieces | Procedural (mallet + felt piano banks, click percussion); CC0 "minimal electronic" |
| `crisp-lofi-house` | 118–124 | Dusty swung drums, warm filtered chords, soft sub, vinyl crackle kept low | Recaps, behind-the-scenes, casual brand content | Procedural with swing and low-pass chords; CC0 / Pixabay "lo-fi house" |
| `modern-breakbeat` | 125–140 | Chopped break drums, punchy transients, tight bass, driving energy | Sports / event recaps, gaming clips, high-energy promos | Procedural breakbeat patterns; CC0 "breakbeat"; keep transients clean for beat cuts |
| `tactile-ambient-tech` | 70–95 (or beatless) | Soft pulses, granular textures, airy pads, subtle mechanical detail | Testimonials, thoughtful explainers, premium reveals | Procedural pads + granular-style textures; `beats.py synth --mood calm`; CC0 "ambient technology" |
| `orchestral-hybrid-tension` | 80–110 (half-time feel) | Low strings pulse, taiko / big toms, brass swells, ticking ostinato, risers | Awards, countdowns, trailers, stakes-raising openers | Procedural orchestra banks (music-skill optional orchestra tier, only if the user agreed to the download); CC0 "cinematic hybrid" |
| `modern-indie-electronic` | 108–124 | Bright plucked synths, live-feeling drums, warm bass, optimistic hooks | Launches, feature promos, upbeat brand content | Procedural plucks + acoustic-style drums; Incompetech / Pixabay "indie electronic" with credit |
| `punchy-sub-bass-minimal` | 120–130 | Sparse drums, deep clean sub, short stab accents, negative space for hits | Kinetic type pieces, stat callouts, logo reveals | Procedural (kick + sub + sparse stabs); `beats.py synth --mood dark` base |
| `percussive-editorial-jazz-hop` | 82–96 | Brushed or swung drums, upright or electric bass, jazzy keys, vinyl warmth | Editorial explainers, interviews, podcast highlights, blog promos | Procedural swing + jazz voicings; CC0 / Incompetech "jazz hop", "lo-fi jazz" with credit |
| `afro-house-groove` | 118–124 | Layered hand percussion, rolling toms, warm log-drum-style bass, bright stabs | Event recaps, community stories, summer / travel energy | Procedural percussion layers; CC0 / Pixabay "afro house" |
| `drum-and-bass-liquid` | 170–176 | Fast breaks, smooth reese or sub bass, lush chords | Speed-cut teasers, gaming, high-energy montages | Procedural fast breaks; CC0 "liquid drum and bass" |
| `neo-soul-keys` | 70–90 | Warm Rhodes, laid-back pocket drums, round bass, soft vocal-less texture | Testimonials, founder stories, human moments | Procedural Rhodes + pocket drums; Incompetech / CC0 "neo soul" |

Guidance:
- **Tempo to cut pace.** Match BPM to the pace table in `motion-design.md`: fast styles for sizzle / teaser cut rates, slower styles for explainers and testimonials.
- **Series variety.** A series keeps its brand but rotates styles; if the brand mandates one sonic identity, vary the arrangement, tempo band, instrumentation and track within that identity, and log the track name so the same file is not reused.
- **Beat grid.** Run `beats.py grid` on every new track; swung styles (garage, lo-fi, jazz-hop) still cut on the detected beats, not on a fixed grid guess.
- **Licenses.** Every stock or CC track goes in `credits.json` with its license; never rip from streaming services or social platforms.

## SFX and micro-foley palette (v5.20.0)

Transitions and hits feel physically locked when each seam has a matching sound. The launch role bank, sync taps and bed-relative levels above still apply. This palette adds modern seam sounds and names the bundled CC0 files where one fits (`assets/sfx/`, CC0-1.0, see `assets/sfx/LICENSES.md`). Anything not bundled is synthesized with Python stdlib or ffmpeg (Hits without a new package). No new audio library.

| SFX id | Sound | Pairs with (`transitions.md`) | Sync | Bundled / build |
|---|---|---|---|---|
| `sub-drop` | Low sine falling 70 → 30 Hz over 300–600 ms with a soft tail | Beat-locked hard cut into a new section, drop | Peak on the cut frame | Synthesize: pitch-swept sine + gentle low-pass |
| `bass-hit` | Short low impact with a tight transient | Scale punch arrival, logo slam, hook hit | Peak on the frame (`offset_ms` 0) | `assets/sfx/cgai_impact_v1.wav` |
| `airy-riser` | Breathy filtered-noise rise, 0.8–1.5 s | Build into a push-through, spectacle or reveal | Peak just after the cut (+42 ms) | `assets/sfx/cgai_riser_v1.wav` |
| `whoosh` | Swept noise pass | Whip-pan, slide, mask wipe | Peak just after the cut (+37 ms) | `assets/sfx/cgai_whoosh_v1.wav` |
| `mechanical-click` | Dry short click | Chip, badge, word-lock | Attack leads (−11 to −60 ms) | `assets/sfx/cgai_click_v1.wav` |
| `detent` | Two-stage click, like a dial or latch | Underline-sweep landing, toggle, carousel step | Attack leads (−40 ms) | `assets/sfx/cgai_latch_v1.wav` |
| `shutter-snap` | Crisp camera shutter, 40–80 ms | Shutter wipe, iris, shutter flash | Attack on the cut | Synthesize: two short noise clicks 30–45 ms apart, high-passed |
| `paper-slide` | Soft paper or card slide, 120–250 ms | Split-frame, card stack, sleeve cycler | Peak just after the cut | Synthesize: band-passed noise with a slow swell |
| `tape-stop` | Short downward pitch bend, 150–300 ms | Optical bridge, beat-freeze-cut | Starts on the cut | Synthesize: bed slice with falling resample rate, or a falling sine + noise |
| `glass-tick` | Light high tick with a short ring | Glass refraction wipe, frosted plate arrival | Attack on the frame | Synthesize: high sine ping 3–5 kHz, 30–60 ms decay |
| `reverse-swell` | Reversed cymbal or noise swell | Build into the spectacle | Peak just after the cut (+42 ms) | Reverse a noise tail or cymbal-like noise burst |

Rules:
- **One sound family per transition family** in a film, so the ear learns the seam. Accents may use a different sound.
- **Density stays as above:** one impact and one riser per film; UI detail stays under the impact; idle stays quiet.
- **Levels:** bed-relative on music-led cuts (3–10 dB over the prior-second bed median for accents), ducked under narration otherwise.
- **Record it.** Log the SFX layer with the render: `python3 scripts/rotation_log.py record --video <slug> --music <style> [--track <name>] --transition <family> --effect <kit> [--sfx <layer>] [--series <series>]`.
