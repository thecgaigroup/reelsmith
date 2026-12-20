# Whatnot / Card-Show Highlight Clipper

Turn a long weekly Whatnot (or similar) collectible card-show recording into individual
9:16 highlight clips and an optional stitched weekly sizzle reel.

Free and local by default. No Whatnot chat history required. No auto-posting.

## Weekly post-show workflow

1. **Save the local recording** — one big video file, or a folder of clips from the show.
2. **Run card-show mode** (all moments + sizzle):

```bash
python3 scripts/clipping.py process /path/to/show.mp4 \
  --out output/week_NN \
  --mode card-show \
  --all-moments \
  --sizzle \
  --framing card \
  --clean-voice \
  --top-n 5
```

Optional transcript (skips faster-whisper if you already have word timings):

```bash
python3 scripts/clipping.py process /path/to/show.mp4 \
  --out output/week_NN \
  --mode card-show \
  --transcript words.json \
  --all-moments \
  --sizzle
```

Folder of clips (concatenated first):

```bash
python3 scripts/clipping.py process /path/to/show_clips/ \
  --out output/week_NN \
  --mode card-show \
  --all-moments \
  --sizzle
```

3. **Review before posting**
   - `output/week_NN/contact.jpg` — quick visual skim
   - `output/week_NN/moments.json` — ranked moments with timestamps, scores, matched cues
   - `output/week_NN/clips/clip_NNN/` — individual 9:16 pulls with stream-pop captions
   - `output/week_NN/sizzle/weekly_sizzle_9x16.mp4` — top-N build-up reel (best pull last)
4. **Post manually** — Reelsmith does not upload or schedule posts.

## Detection (no chat required)

| Signal | Role |
|--------|------|
| **Speech lexicon** | Configurable card-show phrases in `scripts/presets.json` → `card_show.lexicon` (e.g. "let's go", "oh my god", "case hit", "gem mint", "one of one", "PSA", …) plus `--lexicon-extra` |
| **Baseline-relative energy** | Host voice spikes vs a rolling baseline (steady music / shuffling does not false-trigger) |
| **Boundaries** | ~4–8 s pre-roll before the peak; clean post-roll / energy drop-off (~12–35 s) |
| **`--all-moments`** | Every qualifying moment ranked and deduped in `moments.json` |
| **`--top-n`** | Caps the stitched sizzle (and clip export when `--all-moments` is off) |
| **`--chunk-duration`** | Wired into detection hop / chunk tagging (default 90 s) |

## Framing

Card shows are often overhead hands-on-cards with no face in frame.

```text
--framing auto|face|card|blur-fit
```

- `card` / `blur-fit` — blurred-background 9:16 fit (same idea as `export.py` pad-blur)
- `face` — face-tracked crop (talking-head)
- `auto` — face when tracks exist, otherwise blur-fit

Default for `--mode card-show` is `card`.

## Outputs

```text
OUTPUT/
  moments.json                 # all detected highlights (when --all-moments)
  contact.jpg                  # review sheet
  transcript.json              # word timings when available
  clips/
    clip_001/
      video.mp4                # 9:16, captions burned, optional clean-voice
      highlight.json
      contact.jpg
      captions.*
    ...
  sizzle/                      # when --sizzle
    weekly_sizzle_9x16.mp4
    weekly_sizzle_16x9.mp4     # when --also-16x9
    sizzle_manifest.json
  summary.json
```

## Audio

- **Individual pull clips** — live host hype voice is the hero. Never replaced by voiceover.
- **`--clean-voice`** — DeepFilterNet when installed; otherwise FFmpeg `highpass` + `afftdn` (or highpass-only). Core deps stay lightweight and MIT-clean.
- **Sizzle only** — `--vo none|kokoro` may add a short 2–3 s intro hook ("This week's biggest pulls"). Never clone or imitate the host (`references/voiceover.md`).

Sizzle stitch (`scripts/sizzle_stitch.py`): top-N in build-up order (best last), beat-aware cuts via `beats.py`, music bed ducked under live speech, two-pass loudnorm (−14 LUFS / −1.5 dBTP) via `export.py`.

## Custom lexicon

```bash
# Comma list
--lexicon-extra "moonshot,printer broke"

# Or JSON list / { "lexicon": [...] }
--lexicon-extra my_phrases.json
```

Edit the default list under `card_show.lexicon` in `scripts/presets.json`.

## Rights

Local files you recorded: fine. URL input still requires `--rights-confirmed`.
You are responsible for rights to record, edit, and publish.

## See also

- `references/clipping.md` — default + stream-highlights lanes
- `references/voiceover.md` — VO ethics (no host cloning)
- `SKILL.md` — route table
