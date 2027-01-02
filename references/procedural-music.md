---
description: Optional music-skill procedural music-bed lane — compose editable MIDI to CC0/free instruments, never paid AI audio. Opt-in only.
---

# Procedural music bed (music-skill)

Optional, zero-cost bed lane: compose an editable MIDI score, perform it on CC0 / free sampled instruments and synths, then deliver WAV / MP3 / MIDI / stems with loudness mastering. No paid AI audio generation.

**Source:** [owoevan-dev/music-skill](https://github.com/owoevan-dev/music-skill) (MIT). Tagline: *"Don't generate it. Compose it."* Inspected at commit `f0119d1` (v0.16.1). Reelsmith does **not** vendor its sound banks or invent CLI flags.

**Craft bar:** This lane is opt-in only. Prefer the user's licensed track, a verified royalty-free bed (`music.md`), or `beats.py synth` when those fit. Use Cue (`scoring-workflow.md`) when the brief asks for a full picture-synchronized score with dialogue preservation as the primary craft. Use Fal / Suno only after a quote (`ai-generation.md`). Never claim you listened unless you did; label drafts "preview pending listening" until the user approves by ear.

## When to use this lane

Use when the brief wants an **original instrumental bed** that:

- Must stay royalty-safe without hunting stock licenses
- Needs **editable notes** (change a phrase and re-render), not a black-box MP3
- Benefits from **stems** (duck melody under VO, mute drums under a card-show pop, remix later)
- Stays **$0** — no audio-generation API

**Do not use for:**

| Need | Use instead |
|---|---|
| User already has a licensed / brand track | `music.md` order of preference #1 |
| Quick CC0 / Pixabay / Incompetech bed | `music.md` sources + `credits.json` |
| Simple click bed, no composition | `beats.py synth` |
| Full dialogue-led film score workflow | `scoring-workflow.md` (Cue) |
| Paid generative music | quote first (`ai-generation.md`) |
| Singing / lyrics | music-skill is instrumental only |

## Install and setup check

music-skill installs as an [Agent Skill](https://agentskills.io). Reelsmith never auto-installs it, never downloads its ~GB sound banks, and never enables third-party plugins (`plugin add`, `install … --yes`, `plugin enable --code`) without the user's explicit word.

```bash
# Detection only (prints install steps when missing; exit 1 if absent)
python3 scripts/procedural_music.py check
```

**If absent, install music-skill yourself** (from its README — paths vary by agent):

1. Claude Code: add marketplace `owoevan-dev/music-skill`, then `/plugin install music-skill@music-skill`
2. Codex CLI: `codex plugin marketplace add owoevan-dev/music-skill`, then `codex plugin add music-skill@music-skill`
3. Other agents: `npx skills add owoevan-dev/music-skill`

Then set up the **renderer** on the machine that will compose (Python 3.10+, NumPy, FluidSynth, FFmpeg 6+). From the skill folder:

```text
python -m venv <work>/.venv
<source venv>/python -m pip install -r skills/music-production/requirements.txt
# Linux/macOS example:
<source venv>/python skills/music-production/scripts/bootstrap.py --system \
  --runtime <work>/.runtime --config ~/.music-skill/local-config.json
# Optional banks (do not run unless the user agreed to the download size):
#   fetch_soundbanks.py --tier lite   # or --only orchestra|band|world|examples
<source venv>/python skills/music-production/scripts/studio.py doctor --config ~/.music-skill/local-config.json
```

Point Reelsmith at the install with one of:

| Variable | Meaning |
|---|---|
| `MUSIC_SKILL_HOME` | Folder that contains `skills/music-production/scripts/studio.py` (repo root or skill root) |
| `MUSIC_SKILL_CONFIG` | Absolute path to `local-config.json` (music-skill's own default) |
| `--studio /path/to/studio.py` | Explicit entrypoint for `check` |

`procedural_music.py check` only verifies that `studio.py` exists and answers `--help` with known commands (`start`, `review`, `render`, `analyze`). It does **not** run `doctor`, fetch banks, or call network APIs.

## Map a Reelsmith cue sheet → music-skill brief

Picture and bed share one clock (`music.md`). Write sync on the storyboard beat grid:

```js
const b = (n) => n * (60 / bpm); // beat n in seconds
```

Each launch / sizzle cue carries `offset_ms` (sync tap) and optional `bed_db`. Convert that sheet into a music-skill **brief** (markdown + JSON). music-skill itself does not read Reelsmith files; the agent (or you) feeds the brief into its workflow (`studio.py start` → compose → `review` → `round` → `render` → `analyze`).

```bash
python3 scripts/procedural_music.py brief \
  --duration 32 --bpm 120 --mood bright --style "electronic/synthwave" \
  --title "Launch bed" \
  --tap "impact@b(32):0" --tap "whoosh@b(16):+37" \
  --duck 4.0-9.5 --duck 18.0-22.0 \
  --out OUT/procedural_bed/ --dry-run
```

Or pass a Reelsmith-style cue JSON:

```bash
python3 scripts/procedural_music.py brief --cues path/to/cues.json --out OUT/procedural_bed/
```

**Cue JSON shape** (subset; extra fields are kept under `extras`):

```json
{
  "title": "Launch bed",
  "duration_s": 32,
  "bpm": 120,
  "mood": "bright",
  "style": "electronic/synthwave",
  "sync_taps": [
    {"role": "whoosh", "beat": 16, "offset_ms": 37, "picture": "primary seam"},
    {"role": "impact", "beat": 32, "offset_ms": 0, "picture": "logo slam"}
  ],
  "duck_windows": [
    {"start": 4.0, "end": 9.5, "reason": "VO"},
    {"start": 18.0, "end": 22.0, "reason": "card-show live hype"}
  ]
}
```

**What the brief tells the music-skill agent**

1. Settled: duration, BPM, mood/style, target loudness (−14 LUFS / ≤ −1.5 dBTP for social — same house target as `loudness-accessibility.md`; music-skill default master is often −16, so set `mix.target_lufs` to −14 for Reelsmith delivery).
2. Hit points: each sync tap as seconds = `b(n) + offset_ms/1000`, with role and picture event (film-score hit points; mark meaning changes, not every cut).
3. Duck windows: VO / live-hype intervals where melody stems must thin or drop (see below).
4. Real commands only (from music-skill `studio.py --help`):

```text
python <skill>/scripts/studio.py doctor  --config <config.json>
python <skill>/scripts/studio.py words   <project>
python <skill>/scripts/studio.py start   <project> --title "…" --tempo <bpm> --section … --part "…" --config <config.json>
python <skill>/scripts/studio.py validate <project>/song.json --config <config.json>
python <skill>/scripts/studio.py review  <project>/song.json --output <project>/review_1 --config <config.json>
python <skill>/scripts/studio.py round   <project>/song.json --output <project>/r1 --config <config.json>
python <skill>/scripts/studio.py render  <project>/song.json --output <project>/final --config <config.json>
python <skill>/scripts/studio.py analyze <project>/final
```

Do not invent flags. Prefer music-skill's film/video guides (`film-score.md`, `scene-music.md` inside that skill) for picture timing once the brief is written.

## Stem ducking under VO / card-show live hype

music-skill renders **processed stems** under `stems/` (and bus returns under `returns/` when `mix.chain` is `"bus"`). Reelsmith keeps dialogue / live host audio as the hero:

| Context | Bed behaviour |
|---|---|
| Narrated template / feature explainer | Duck bed ~−6 dB under VO (lead-in ~0.22 s, tail ~0.28 s) — same envelope as `sfx_cues.duck_for_dialogue` |
| Music-led launch | Bed stays up; step down only under the one impact (`music.md` bed-relative levels) |
| Card-show sizzle | Keep live host voice; duck bed under speech energy (`sizzle_stitch.py` / existing mix) |

**Two clean handoffs** (pick one; do not double-duck):

1. **Stem-aware (preferred when stems exist)** — Lower or mute melody / lead stems inside duck windows; leave pad/bass quieter rather than silent. Re-sum, then `export.py loudnorm` (or music-skill's mastered `master.wav` if already at −14).
2. **Full-mix handoff** — Feed the mastered bed into Reelsmith's existing sidechain / `duck_for_dialogue` / sizzle mix. `procedural_music.py duck-plan` writes the window list those tools already understand.

```bash
python3 scripts/procedural_music.py duck-plan \
  --duck 4.0-9.5:VO --duck 18.0-22.0:live-hype \
  --out OUT/procedural_bed/duck_plan.json --dry-run
```

music-skill also has per-part `mix.duck` (sidechain keyed by another part, e.g. kick). That is **in-piece** production, not VO ducking — do not confuse the two.

## Loudness targets and review / analyze checks

| Check | Who | Target |
|---|---|---|
| Score questions (ranges, plan drift, collisions) | music-skill `studio.py review` | Every question answered or decided |
| Section level, spectrum, stereo, lead presence | music-skill `studio.py analyze` | Diagnose; do not chase numbers blindly |
| Integrated loudness + true peak on the **delivery** file | Reelsmith `review.py check` / `export.py loudnorm` | ≈ −14 LUFS, ≤ −1.5 dBTP (social) |

A music-skill full render status `TECHNICAL_PASS_AUDITION_PENDING` means the pipeline passed — **listening is still the user's**. Never treat analyze figures as proof the bed sounds right.

## Licensing notes

| Piece | Licence | Credit needed for the **music you make**? |
|---|---|---|
| music-skill code / scripts | MIT (Copyright 2026 music-skill contributors) | Keep notices when redistributing **code**; not required on the video for using the tool |
| Optional banks the setup installs | CC0, free-for-any-use, or public domain (see music-skill `sources-and-rights.md`) | No credit asked of rendered music |
| MS Basic (default GM bank) | MIT | Credit the **bank file** if you redistribute the bank; music played on it needs no credit |
| Surge XT / FFmpeg (GPL programs) | GPL covers the **programs**, not audio that passes through them | N/A for the bed file |
| Banks or VST3 you add yourself | Their own terms | Follow that bank's licence |

Log the bed in `credits.json` as a procedural / music-skill composition (tool + version + project path). Do not claim a stock-track licence. Do not vendor sound banks into this repository.

## Helper script

`scripts/procedural_music.py` — detect install, emit brief + duck plan, dry-run only by default for mix handoff. It never runs `fetch_soundbanks.py`, never passes `--yes` to plugin installs, and never shells out to untrusted plugin code.

Offline tests: `scripts/test_procedural_music.py` (no network, no soundbank download).


## Modern style briefs for procedural beds (v5.20.0)

When this optional lane is named, pick the style from the Modern music style palette in `music.md` and check the rotation log first (`python3 scripts/rotation_log.py suggest`) so the procedural bed does not repeat the last videos' style. Pass the style id or name with `--style`. Starting points for the brief (tempo, groove and instrumentation are composition notes, not CLI flags):

| Style id | Tempo | Groove / drums | Harmony / bass | Texture |
|---|---|---|---|---|
| `warm-analog-synth-pulse` | 100–118 | Four-on-floor kick, soft off-beat hats | Eighth-note analog bass pulse, detuned pad chords | Light saturation, gentle sidechain |
| `uk-garage-2step` | 128–136 | Swung hats (58–64% swing), syncopated kick, snare on 2 and the "and" of 3 | Short chord stabs, round sub | Skippy, tight |
| `minimal-braun-electro-acoustic` | 84–104 | Dry clicks, rim, muted shaker | Felt piano or mallets, sparse bass | Dry, designed, spacious |
| `crisp-lofi-house` | 118–124 | Swung house drums, dusty hats | Filtered seventh chords, soft sub | Low crackle kept quiet |
| `modern-breakbeat` | 125–140 | Chopped break pattern | Tight bass, short stabs | Punchy transients |
| `tactile-ambient-tech` | 70–95 | Soft pulse or none | Slow pad movement | Granular-style air, mechanical detail |
| `orchestral-hybrid-tension` | 80–110 | Taiko / toms, ticking ostinato | Low string pulse, brass swells | Risers into hit points |
| `modern-indie-electronic` | 108–124 | Live-feeling kit | Bright plucks, warm bass | Optimistic |
| `punchy-sub-bass-minimal` | 120–130 | Sparse kick and clap | Deep sub, short stabs | Negative space for hits |
| `percussive-editorial-jazz-hop` | 82–96 | Brushed / swung drums | Jazz keys, upright-style bass | Warm, editorial |
| `afro-house-groove` | 118–124 | Layered hand percussion, rolling toms | Warm rounded bass, bright stabs | Organic |
| `drum-and-bass-liquid` | 170–176 | Fast breaks | Smooth sub, lush chords | Fast, fluid |
| `neo-soul-keys` | 70–90 | Laid-back pocket drums | Warm Rhodes, round bass | Human, soft |

Example:

```bash
python3 scripts/procedural_music.py brief \
  --duration 30 --bpm 132 --mood bright --style "uk-garage-2step" \
  --title "Teaser bed" --out OUT/procedural_bed/ --dry-run
```

Rotation still applies: do not reuse the same style back-to-back or within the last 3 videos of a series. Record the rendered bed with `python3 scripts/rotation_log.py record --video <slug> --music <style> [--track <name>] --transition <family> --effect <kit> [--sfx <layer>] [--series <series>]` (`--track` is the project or file name). Optional banks (orchestra, world) are downloaded only if the user agreed to the size; Reelsmith never auto-installs them.
