---
description: Anti-repetition rotation log and Creative Palette Surfacer (scripts/rotation_log.py). Load before a storyboard to surface the full toolbox, and after a render to record the choices.
---

# Rotation log and Creative Palette Surfacer (v5.20.0)

Marc's direction (2026-12-22): music and transitions must stay modern and stop repeating, and Reelsmith should surface all of what it already has built in instead of falling back on the same two or three tricks.

## Anti-repetition rule (mandatory)

- Never reuse the same **music style or track**, **primary transition family**, or **visual effect kit** in back-to-back videos, or within the last 3 videos of the same series.
- Avoid repeating the same **layout / motion archetype**, **SFX layer** or **color palette** in the same windows (warning, not a hard fail, unless the series brief demands variety there too).
- A brand mandate (one locked track, one locked look) wins, but then vary arrangement, tempo band, seam direction and kit accents, and write the reason on the storyboard.
- Locked format standards stay locked: the CGAI SOUNDWORKS studio deck and its 3 s end card, Signal Shorts anchors and music-clip anchors keep their required elements. Rotate what those standards leave open (motion, transitions, crop, bed, kit accents).
- Client sizzle (`client-sizzle.md`), the CapCut-style recap (`capcut-style.md`) and cuts of generated clips (`transitions.md`, Generated clips) are locked to the hard cut as primary seam, so `hard-cut-beat` may repeat there. `check` still reports it as a FAIL: confirm the transition family is the only FAIL, write the format as the reason on the storyboard, and record with `--force`. Music, track and effect kit still rotate.

## Log file

Default path: `/workspace/reelsmith-rotation-log.json` (override with `--log PATH` or `$REELSMITH_ROTATION_LOG`; falls back to `~/.reelsmith/rotation-log.json` when `/workspace` does not exist). The log lives outside the repo and is created on the first `record`.

```json
{
  "schema": "reelsmith-rotation-log/1",
  "description": "Reelsmith anti-repetition rotation log. One entry per finished render, oldest first. Written by scripts/rotation_log.py record.",
  "entries": [
    {
      "date": "2026-12-22",
      "video": "launch-reel-042",
      "series": "signal-shorts",
      "music_style": "uk-garage-2step",
      "transition_family": "whip-pan",
      "effect_kit": "glass-light",
      "layout_archetype": "split-editorial",
      "sfx_layer": "airy-riser-whoosh",
      "palette": "signal-cyan-purple",
      "track": "garage-bed-03.mp3"
    }
  ]
}
```

Optional fields may be `null`. `forced_repeat: true` marks an entry recorded with `--force` because the brief required a repeat.

Always write new entries with `scripts/rotation_log.py record`, including the actual `--track` (prefer the provider id) and catalog ids. The checker also reads older hand-written entries (`project`, `music`, `transitions`, `layout`) without rewriting the stored log. It treats `directional-whip` as `whip-pan` and `big-beat-breakbeat` as `modern-breakbeat`, and recognizes the same Suno track id across different labels and filenames. If the latest entry lacks a hard field, `check` warns and compares against the last recorded value of that field; review that render manually. Reusing a track from anywhere earlier in the log warns even outside the hard window: pick a different track unless the brief locks it.

## Commands

```bash
# Before the storyboard: surface the full toolbox, never-used and least-recently-used first
python3 scripts/rotation_log.py suggest [--series SERIES] [--full] [--json]

# Before locking the plan: check the chosen combination
python3 scripts/rotation_log.py check --music STYLE [--track NAME] --transition FAMILY --effect KIT \
  [--layout L] [--sfx X] [--palette P] [--series SERIES]

# After the render: record what the video used
python3 scripts/rotation_log.py record --video SLUG [--series SERIES] --music STYLE [--track NAME] \
  --transition FAMILY --effect KIT [--layout L] [--sfx X] [--palette P] [--dry-run]

python3 scripts/rotation_log.py catalog     # the full built-in palette
python3 scripts/rotation_log.py history     # recorded videos
```

`suggest` is the **Creative Palette Surfacer**. For each category (music styles, transition families, visual effect kits, layout / motion archetypes, audio / SFX layers, color palettes) it lists items with never-used first, then least recently used, marks items blocked by the anti-repetition rule, shows how many items in each category have been used so far, and proposes one fresh recipe. Use `--full` to see every item. `check` exits 1 on a hard repeat. `record` refuses a hard repeat unless `--force` is given, and `--dry-run` shows the entry without writing.

## Catalog ids

| Category | Ids | Reference |
|---|---|---|
| Music style | `warm-analog-synth-pulse`, `uk-garage-2step`, `minimal-braun-electro-acoustic`, `crisp-lofi-house`, `modern-breakbeat`, `tactile-ambient-tech`, `orchestral-hybrid-tension`, `modern-indie-electronic`, `punchy-sub-bass-minimal`, `percussive-editorial-jazz-hop`, `afro-house-groove`, `drum-and-bass-liquid`, `neo-soul-keys` | `music.md`, `procedural-music.md` |
| Transition family | `hard-cut-beat`, `whip-pan`, `mask-wipe`, `type-mask-reveal`, `z-depth-punch`, `optical-bridge`, `kinetic-type-handoff`, `morph-becomes`, `light-seam` | `transitions.md` |
| Effect kit | `film-tactile`, `transient-rgb`, `glass-light`, `depth-focus`, `print-editorial`, `analog-meters`, `clean-kinetic` | `motion-design.md` |
| Layout / motion archetype | `full-bleed-hero`, `split-editorial`, `kinetic-type-center`, `studio-deck`, `card-stack-fan`, `continuous-canvas`, `foreground-fly-through`, `logo-as-portal`, `selection-expansion`, `carousel-emphasis`, `wall-to-one-actor`, `perspective-fold`, `artifact-ring`, `ui-close-up-macro`, `stat-hero-number`, `poster-grid-optional` (only when named) | `motion-design.md`, `kinetic-type.md` |
| SFX layer | `sub-drop-bass-hit`, `airy-riser-whoosh`, `mechanical-click-detent`, `shutter-paper-foley`, `tape-stop-glass-tick`, `reverse-swell-impact`, `music-only` | `music.md` |
| Palette | `brand-default`, `braun-warm-aluminum`, `signal-cyan-purple`, `editorial-mono`, `film-warm`, `night-tech`, `paper-cream`, `high-sat-pop` | brand kit wins |

Custom ids are accepted and still checked for repeats.
