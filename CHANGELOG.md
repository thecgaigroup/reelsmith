# Changelog

All notable changes to Reelsmith will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [5.21.0] - 2027-01-01

### Added

- **Generated-clip lessons of 2026-11-06**, until now only on the `eba-2026-11-06-lessons` branch and in the Claude and Codex copies on one Mac: one grade-and-grain pass over the joined picture (`references/finishing-look.md`), seam rules and tested verdicts (`references/transitions.md`), retiming and still-hold limits (`references/motion-design.md`), tested ffmpeg recipes (`references/helpers.md`), checks on arrival, before the stitch and after every assembly, and a mastered song keeps its loudness (`references/review-and-qa.md`).

### Fixed

- The code-built promo recipe now stays inside the safe area of the brand QA gate.
- The README lists Style recipes, as SKILL.md does, and CI runs `test_rotation_log.py`.

## [5.20.1] - 2026-12-28

### Fixed

- **Rotation log blind spots** (`scripts/rotation_log.py`): read hand-written entries that use `project`, `music`, `transitions` and `layout`, normalize known aliases, and match Suno track ids across labels. Warn when the latest entry is incomplete and when a track was used earlier in the log. Stored log entries are preserved.

### Added

- **Toolchain audit** (`references/toolchain-audit.md`): verified 2026-12-28 versions and upgrade candidates. Existing render pins are unchanged.

## [5.20.0] - 2026-12-22

### Added

- **Modern transition catalog** (`references/transitions.md`): nine transition families with HyperFrames / GSAP / CSS / SVG / `ffmpeg` recipes — beat-locked hard cuts and velocity-ramped match cuts with sub-drop / bass-hit accents, directional whip-pan / motion-blur bridges, geometric and split-frame mask wipes (diagonal, iris, shutter, typography-masked reveals), Z-depth scale punches and camera push-throughs, tactile optical bridges (film-burn, halation bloom, shutter flash, glass refraction wipe), and kinetic typography handoffs (word-lock, letter-zoom, underline-sweep). Adds a table of stale / overused defaults to avoid (generic crossfades, dip-to-black, the same slide on every beat, star wipe, page curl, cube spin, random glitch, zoom-blur spin, light leak on every seam, particle bursts).
- **Modern Effects Library** (`references/motion-design.md`): seven effect kits — organic 35 mm grain and highlight halation, micro chromatic aberration on bass transients / hook impacts only, frosted glass refraction plates and directional light sweeps, depth-of-field / rack focus and shadow-lift layering, print / editorial halftone and kinetic grid-warp, analog oscilloscope / VU / spectrum accents, and clean kinetic — each tied to the Composition & Visual Focus bar (tight framing, no dead space, one focal point per beat, no clutter).
- **Modern music style palette** (`references/music.md`): 13 contemporary styles with BPM ranges, sonic character, fit and free offline / procedural / CC0 routes; and a modern **SFX & micro-foley palette** (sub-drop, bass hit, airy riser, whoosh, mechanical click, detent, shutter snap, paper slide, tape-stop, glass tick, reverse swell) mapped to transition families and the bundled CC0 `assets/sfx/` files. `references/procedural-music.md` gains matching style briefs for procedural beds.
- **Anti-repetition rotation system**: mandatory rule in `SKILL.md` — never reuse the same music style or track, primary transition family, or visual effect kit in back-to-back videos, or within the last 3 videos of the same series. New **Freshness & Variety gate** in `references/brand-qa.md`. New zero-dependency `scripts/rotation_log.py` CLI (`suggest`, `check`, `record`, `catalog`, `history`) and log spec `references/rotation-log.md`; the log lives at `/workspace/reelsmith-rotation-log.json`, outside the repo.
- **Surface the Full Toolbox pre-flight** (`SKILL.md` step 3a): every new video starts by running `python3 scripts/rotation_log.py suggest`, the Creative Palette Surfacer, which lists the full built-in toolbox (music styles, transition families, effect kits, layout / motion archetypes, SFX layers, palettes) with never-used and least-recently-used items first and proposes a fresh recipe. `python3 scripts/capabilities_menu.py --palette` runs the same surfacer; the default menu output is unchanged.

### Notes

- Documentation and one new offline helper script. No dependency, engine pin or render changes. All v5.19.0 rules and files are preserved.
- Tool freshness audit (read-only, 2026-12-22): HyperFrames is pinned at 0.9.7 while npm latest is 0.10.60; GSAP 3.15.0 bundled vs 3.15.1; librosa 1.0.1 vs 1.1.0; yt-dlp 2026.10.26 vs 2026.12.12. Pins are left unchanged pending a tested upgrade.

## [5.19.0] - 2026-12-21

### Added

- **Studio deck, podcast highlight and Wrapped craft standards** (`references/studio-deck-and-wrapped.md`):
  - **Full-stack orchestration:** Reelsmith composes HyperFrames, Remotion, OpenMotion, KREW Studio, procedural and FFT-reactive audio, kinetic typography, Red Chair QA and quoted AI image/video generation (strict spend gate), choosing the right tool per beat.
  - **Tactile Braun-inspired studio deck:** beat-locked 5-act structure (live deck from frame 0 → telemetry / VU deck → catalog sleeve cycler on 2-beat hits → OUT NOW → 3.0 s verbatim official label end card), deterministic 30 fps 36-band log FFT with decaying peak-hold LED caps, dual stereo analog VU meters, brushed-aluminum tonearm and spinning 12-inch vinyl behind square catalog art, −14.0 LUFS ± 0.5 LU / ≤ −1.5 dBTP master at $0.00, and a multi-release year-in-review extension.
  - **Podcast highlight and Wrapped craft:** hard ban on static-image loops, stock wallpaper, out-of-context filler captions and black frames; immediate 0–3 s frame-0 hook; safe zones; bespoke visual metaphors per episode or story; mandatory verbatim official brand end cards; broadcast audio targets.
- **Routing and gates** — SKILL.md frames Reelsmith as a full-stack orchestrator and points music / catalog showcases, designed podcast highlights and Wrapped reels to the new reference; `references/templates.md` and `references/brand-qa.md` cross-link the deck standard, the anti-static podcast rule, the zero-black-frame check and the verbatim end-card gate.
- **Composition & Visual Focus** — reduce dead space (tighter, bolder framing; no empty vertical voids), sharpen focus (one focal point and one message per beat), and cut distractions while keeping the cool factor (tactile motion, kinetic type, beat-locked energy). Stated in `SKILL.md`, given a dedicated section in `references/motion-design.md`, and added as a Red Chair QA gate in `references/brand-qa.md`.

### Notes

- Documentation only. No script, dependency or render changes.

## [5.18.0] - 2026-12-21

### Added

- **Short-form platform playbook** (`references/short-form-playbook.md`): storytelling-first guidance for Reels, Shorts, TikTok and X videos — four storytelling questions before writing; six beginning-middle-end arcs (contrarian claim → proof, gap between two numbers, deadline / countdown, moment → world, before → after, year in motion); universal timing (hook by 3 s, payoff between 5 and 10 s, 20–30 s sweet spot, sound-off legibility on frame 0); platform rules for Instagram Reels (sends, Trial Reels, originality), YouTube Shorts (viewed vs swiped away, engaged views, Related video), TikTok (sound-on, search keywords, music discovery, 5–10 words/s text) and X (quotes, replies, DM shares, burned-in captions, never open on a logo); and a pre-publish storytelling and quality-over-volume checklist (2 truly excellent videos a week beat 5 mediocre ones). Public sources cited.
- **Routing and gates** — SKILL.md gains a "Short-form and social" section pointing to the playbook and the mandatory four-question storytelling gate; `references/storyboard.md` Direction block and `references/brand-qa.md` cross-link the gate so short-form cuts are tested for story and compulsion, not just visual polish.

### Notes

- Documentation only. No script, dependency or render changes.

## [5.17.0] - 2026-12-21

### Added

- **MIT technique harvest** (concepts restated; no external tools vendored):
  - **Caption vs silence + offline timeline** (`scripts/caption_silence_qa.py`, `review.py caption-silence`) — cross-check `.srt` cues against FFmpeg `silencedetect` intervals; write a self-contained `review.html` for visual/audio/caption QA. Source: ab069/shorts-upload-checker (MIT).
  - **Beat-grid kinetic presets + reading-time guard** (`scripts/kinetic_beat.py`, `review.py reading-check`) — named entrance presets (`rise`, `slam`, `pop`, …) snapped to a BPM grid; pre-render WPM / seconds-per-word check for kinetic type and viral-teaser hooks. Source: altairyash/kinetype (MIT).
  - **Smart-GOP / VFR / delivery QA** (`scripts/clip_cut_qa.py`, wired into `clipping.py` + `review.py levels|compare`) — keyframe-aware cut plan, VFR guard (`average|sampled|off`), SSIM/PSNR changed-span QA, broadcast luma/chroma legal-range checks (BT.709 / EBU R 103), compact JSON output. Source: kajisho5/ffmpeg-skill (MIT).
- **Docs** — `references/review-and-qa.md`, `kinetic-type.md`, `viral-teaser.md`, `clipping.md`, SKILL.md, capabilities menu, THIRD_PARTY_NOTICES
- **Tests** — `scripts/test_mit_harvest_qa.py` (offline + ffmpeg fixtures); wired into CI

### Fixed

- `clip_cut_qa.py compare`: non-finite PSNR (`inf`/`NaN`) serializes as JSON `null` with `allow_nan=False` (identical clips no longer emit invalid `Infinity`).
- `clip_cut_qa.py --expect-changed`: SSIM scored inside each `[start, end)` span (no false pass when the only change is outside the named span).
- `kinetic_beat.py`: removed unused `--strict` flag (exit 1 on fail was already the default).

### Notes

- Existing `review.py check` / clipping modes remain backward-compatible; new subcommands and `--vfr-guard` / `--accurate-cuts` are additive.
- No new required dependencies. No paid generation paths.

## [5.16.0] - 2026-12-20

### Added

- **Viral teaser / traffic-driver hook mode** (`references/viral-teaser.md`): 7–18 s promos for blog posts, YouTube episodes and podcasts that never summarize the source; duration-scaled beat bands (7–10 / 11–14 / 15–18 s), 0–1.5 s pattern interrupt, six wrapper archetypes including a truthful cold-open quote, caption/CTA rules, and anti-boring QA checks T1–T15 (stills for composition; timed muted playback + `ffprobe` / frame timestamps for timing). Routed from SKILL.md and listed in the capabilities menu and README.

## [5.15.0] - 2026-12-20

### Added

- **Card-show visual upgrades + decoded clip editorial QA** — PR C (final) of the clipping expansion:
  - `scripts/card_visuals.py` — card/slab close-up detection (centered rectangular geometry + high edge-density), reveal timestamps, optional OCR grade/price callouts (`grade`, `comp_price`, `ask_price`, `deal_price`) with manual metadata fallback inside platform safe zones, negotiation-arc tagging (opening ask → counteroffer → tension/comp → deal/pass), noisy-floor audio guidance (local FFmpeg RNNoise/`afftdn` default, $0; paid `--voice-isolator` opt-in only)
  - `scripts/clip_qa.py` — ten editorial QA rules → per-clip `clip_qa.json` (hook in 1.5s, title ≥1.0s, sentence/beat boundaries + payoff, safe-zone overlays, caption/facecam/HUD collisions, frozen/weak seconds via pace_review, end-card/CTA, −14 LUFS / ≤ −1 dBTP, gaming spoiler/cutscene, campaign disclosure/handle/watermark)
  - Wired into `--mode card-show` (`highlights.py` arc annotation; `clipping.py` sidecars) and `review.py check` / `review.py clip-qa`
  - CLI: `--card-metadata`, `--voice-isolator`, `--ocr-callouts`, `--no-card-visuals`, `--no-clip-qa`
- **Docs** — `references/card-show.md` reveal/callout/arc/audio sections; `references/clipping.md` clip_qa + card_visuals notes; SKILL + capabilities menu
- **Tests** — `scripts/test_card_visuals_clip_qa.py` (offline mocks/fixtures for every QA rule + visuals); wired into `.github/workflows/ci.yml`

### Notes

- Existing `card-show` framing / clean-voice / all-moments / lexicon defaults and outputs stay backward-compatible; new JSON sidecars are additive.
- No new required heavy dependencies. Tesseract OCR and paid voice isolators stay optional.
- Strictly MIT/Apache/BSD techniques; no AGPL or noncommercial code copied.

## [5.14.0] - 2026-12-20

### Added

- **Podcast & social-campaign clipping (`--mode podcast`, `--mode social-campaign`)** — PR B of the clipping expansion:
  - `scripts/semantic_clips.py` — sentence/topic segmentation (setup → tension → payoff), first 1.5–3 s hook scoring (question / bold claim / number / contrast / mid-sentence drop-in / reaction-first), arc-completeness + mid-sentence / dangling-connector rejection with snap-to-sentence-boundary, prosody peaks, dead-air & filler pruning (FFmpeg `silencedetect` default; optional Silero VAD), optional `--llm-rerank none|ollama` (default **none**, $0 heuristic)
  - `scripts/active_speaker.py` — LR-ASD wrapper (`--asd off|lr-asd`, graceful fallback) + lightweight mouth-motion / turn-cue default; virtual camera EMA + hysteresis with **instant snap** on shot/speaker change; layout hints for `stacked-2speaker` (captions on seam), active-speaker `face` crop, `split-2up`
  - `scripts/campaign.py` — campaign brief validator (`approved_moments`, banned/do-not-use, required handles, disclosure, caption style, music rule, brand placement), 3-hook A/B matrix (`hook_original`, `hook_text_overlay`, `hook_cold_open`), multi-aspect geometry (`9:16,4:5,1:1,16:9`) with vertical safe-zone intersection, disclosure-from-frame-0 + brand-lock checks, `campaign_manifest.json`
  - Presets: `podcast` and `social_campaign` in `presets.json`; CLI flags `--brief`, `--hooks`, `--aspects`, `--llm-rerank`, `--asd`
- **Docs** — `references/clipping-social-campaigns.md`; updates to `reframing-layouts.md`, `clipping.md` mode table, SKILL route table, `capabilities_menu.py`
- **Tests** — `scripts/test_podcast_campaign.py` (offline mocks/fixtures); wired into `.github/workflows/ci.yml`

### Notes

- `default`, `stream-highlights`, `card-show`, and `gaming` CLI defaults and outputs remain backward-compatible.
- No new required heavy dependencies. LR-ASD / Silero / Ollama stay optional.
- Strictly MIT/Apache/BSD techniques; no AGPL or noncommercial code copied.

## [5.13.0] - 2026-12-20

### Added

- **Gaming clipping mode (`--mode gaming`)** — Signal fusion + markers + weighted chat + 9:16 layouts for VODs / streams:
  - `scripts/signals.py` — per-second `signals.json` (loudness jumps, 2–4 kHz voice band, onset density, motion, flash, scene cuts, letterbox/cutscene); FFmpeg + stdlib by default; NumPy/OpenCV optional
  - `scripts/markers.py` — OBS chapters, marker CSV, Twitch marker exports, spoken “clip it” cues; boosts nearby candidates
  - `scripts/layouts.py` — `facecam-top|bottom|overlay`, `gameplay-only`, `split-2up`, `stacked-2speaker`, `blur-fit`, `face`; facecam auto-detect + `--facecam-rect`; HUD-safe crops; safe-zone warnings; punch-in zoom helper
  - `scripts/hud_events.py` — optional Tesseract OCR HUD events (graceful no-op when missing); spoiler/cutscene flags
  - `gaming.<game>` presets in `presets.json` (`gta`, `fps`, `battle-royale`, `sports`, `story`, `any`) — GTA / open-world ranks chases/crashes/ragdoll/wanted/NPC chaos; 12–25 s chaos / 25–45 s tips; cutscenes & spoilers down-ranked and flagged for review
  - CLI: `--game`, `--markers`, `--layout`, `--facecam-rect`, `--chat-lead` (6–25 s), `--twitch-vod-chat`, `--hud`
- **Chat scoring** — Per-emote/keyword weights (`KEKW`, `OMEGALUL`, `LULW`, `PogChamp`/`POG`, `CLIP IT`, `W`, `!clip`); TwitchDownloaderCLI finished-VOD chat JSON parser (emotes fields)
- **Docs** — `references/clipping-gaming.md`, `references/reframing-layouts.md`; updates to `clipping.md`, SKILL route table, `capabilities_menu.py`
- **Tests** — `scripts/test_gaming_clipping.py` (offline mocks/fixtures); wired into `.github/workflows/ci.yml`

### Notes

- `default`, `stream-highlights`, and `card-show` CLI defaults and outputs remain backward-compatible. Stream-highlights keeps a **6 s** chat lead-in unless `--chat-lead` is set.
- No new required heavy dependencies. OCR / OpenCV / NumPy stay optional.
- Strictly MIT/Apache/BSD/Unlicense techniques; no AGPL or noncommercial code copied.

## [5.12.0] - 2026-12-20

### Added

- **Pace / weak-second review** (`scripts/pace_review.py`, also `review.py pace`) — Cinetic v3-inspired motion-energy analyzer for any rendered MP4:
  - Samples a small preview every ~100 ms (frames ~200 ms apart); ranks the quietest ~1.4 s windows against the busiest
  - Flags dead/static stretches (≥2 s by default); emits JSON + a concise human summary
  - Optional weak-vs-strong contact strip (`--strip`)
  - FFmpeg/ffprobe + standard library; NumPy used when installed (no new required packages; OpenCV never required)
- **Decoded export QA** in `review.py check` — presentation-timestamp monotonicity, decoded frame count vs packet count, seeking sanity
- **Title persistence** — frame 0 vs frame 1 comparison catches 1-frame (~1/30 s) title flashes
- **Muted phone-width pass** — standardized `phone_mute.jpg` strip (390 px vertical / 640 px horizontal × 6 tiles) for mute-legibility review
- **Docs** — end-card truncation + muted phone-width + pace gates in `references/brand-qa.md`; pre-render timed-script rehearsal in `references/storyboard.md` and `brand-qa.md`; review package notes in `references/review-and-qa.md`
- **Tests** — `scripts/test_pace_review.py`, `scripts/test_decoded_export_qa.py` (offline synthetic fixtures); wired into `.github/workflows/ci.yml`
- **Attribution** — Cinetic v3 MIT concepts recorded in `THIRD_PARTY_NOTICES.md` (technique harvest only; Cinetic is not vendored)

### Notes

- Pace findings are editing aids (WARN/INFO), not a quality score. Inspect flagged shots muted beside a strong window.
- Core dependencies stay FFmpeg + Python stdlib; NumPy remains optional for faster analysis.

## [5.11.0] - 2026-12-20

### Added

- **Procedural music bed lane (music-skill)** — Optional, zero-cost, royalty-safe bed source integrated with [owoevan-dev/music-skill](https://github.com/owoevan-dev/music-skill) (MIT; *"Don't generate it. Compose it."*):
  - **Docs** (`references/procedural-music.md`) — When to use vs stock / Cue / `beats.py synth` / paid AI music; install & setup check; mapping a Reelsmith frame-numbered cue sheet + BPM / launch sync taps into a music-skill brief; stem ducking under VO / card-show live hype; loudness (−14 LUFS / ≤ −1.5 dBTP) with `review` / `analyze` checks; licensing (MIT code, CC0/free instruments)
  - **Helper** (`scripts/procedural_music.py`) — Detects a local music-skill `studio.py` (never auto-installs or enables third-party plugins); converts duration / BPM / mood / sync taps / duck windows into `brief.json` + `brief.md`; emits a stem-aware duck plan that hands off to `sfx_cues.duck_for_dialogue` / existing mix; `--dry-run` / offline-safe
  - **Tests** (`scripts/test_procedural_music.py`) — Offline unit tests (no network, no soundbank download)
  - **Routing** — SKILL.md capability + route table; `capabilities_menu.py` entry; scout note in `music.md`

### Notes

- Opt-in only; never the default. Licensed tracks, verified royalty-free sources, and `beats.py synth` stay preferred when they fit. Cue (`scoring-workflow.md`) remains the picture-synchronized scoring lane.
- Reelsmith does **not** vendor music-skill sound banks or invent CLI flags; commands documented are real `studio.py` subcommands (`start`, `review`, `round`, `render`, `analyze`, …).
- music-skill plugins / `--yes` installs / `plugin enable --code` stay user-gated per upstream safety rules.

## [5.10.0] - 2026-12-20

### Added

- **Whatnot / Card-Show Highlight Clipper** (`--mode card-show`) — Extends the stream-highlights clipping lane for weekly collectible card-show recordings (local file or folder of clips):
  - **Speech-lexicon scoring** — Configurable card-show phrases in `scripts/presets.json` (`card_show.lexicon`) plus `--lexicon-extra`; implements the former speech-lexicon TODO in `highlights.py`
  - **Baseline-relative host voice energy** — Spikes scored against a rolling baseline (steady music / shuffling does not false-trigger)
  - **`--all-moments`** — Every qualifying moment ranked and deduped in `moments.json`; `--top-n` still caps the sizzle / export when not using all moments
  - **`--chunk-duration`** — Wired through detection hop / chunk tagging for stream and card-show modes
  - **Clip boundary snap** — ~4–8 s pre-roll before the peak; ~12–35 s post-roll / energy drop-off
  - **`--framing auto|face|card|blur-fit`** — Card/overhead shots use blurred-background 9:16 fit (export pad-blur style) instead of face crop
  - **`--clean-voice`** — DeepFilterNet when installed; FFmpeg `afftdn`/`highpass` fallback otherwise (`scripts/clean_voice.py`)
  - **Sizzle stitch** (`scripts/sizzle_stitch.py`) — Top-N build-up order (best pull last), beat-aware cuts via `beats.py`, music ducked under live speech, two-pass loudnorm (−14 LUFS / −1.5 dBTP)
  - **Sizzle-only `--vo none|kokoro`** — Short intro hook only; never clones the host voice
  - **Contact sheet** for quick human review before posting
  - **Docs** — `references/card-show.md` weekly workflow (save → run → review → post manually; no auto-posting)
  - **Tests** — `scripts/test_card_show.py` offline unit tests with synthetic fixtures (zero network)

### Notes

- Individual pull clips keep the live host voice as the hero; voiceover is never applied to replace reactions on those clips.
- Core dependencies stay lightweight and MIT-clean; DeepFilterNet and faster-whisper remain optional.
- No auto-posting to Whatnot or social platforms.

## [5.9.0] - 2026-12-04

### Added

- **Scoring and sound-design lane ("Cue")** — New optional workflow for composing original music synchronized to picture, adapted from [ReelCue](https://github.com/bmz404/ReelCue) v1.0.0-beta.1 (MIT License). Key features:
  - **Workflow documentation** (`references/scoring-workflow.md`) — Step-by-step process for analyzing picture, writing cue sheets, composing, mixing, and reviewing scored music. Adapted from ReelCue's SKILL.md and production.md with Reelsmith's voice and rules.
  - **Dialogue preservation** — `duck_for_dialogue()` function in `scripts/sfx_cues.py` smoothly ducks music under speech segments with configurable duck amount (default -6 dB), lead-in (0.22s), and tail (0.28s). Adapted from ReelCue arrange.py.
  - **Held-beat breaks** — `insert_hard_stop()` function in `scripts/sfx_cues.py` cleanly mutes music between two timestamps for hero visual breaks, with 8ms fades. Adapted from ReelCue arrange.py.
  - **Full mix QC report** — `full_mix_qc_report()` function in `scripts/review.py` analyzes band balance (Sub/Bass/LowMid/Mid/Pres/Air), mono compatibility, stereo width, L/R delta, and flags phone speaker risk when Sub+Bass > 70% of power. Requires scipy, numpy, librosa, and soundfile. Adapted from ReelCue studio_mixer.py.
  - **Mono bass folding** — `mono_below_hz()` function in `scripts/review.py` folds low frequencies (default <140 Hz) to mono for better bass compatibility. Requires scipy. Adapted from ReelCue studio_mixer.py.
  - **Manifest schema** — Extended `scripts/validate_music_license.py` with manifest schema concept (SHA-256, source, credit tracking) adapted from ReelCue's LICENSE_EVIDENCE.md and manifest.json pattern. Documents optional `sha256` and `bpm` fields in manifest format.
- **Route entry** — Added "Scoring and sound design (Cue)" route in SKILL.md with link to `references/scoring-workflow.md`. Optional lane, never the default.
- **Capabilities menu entry** — Added "Scoring & sound design (Cue)" to `scripts/capabilities_menu.py` output.
- **Third-party attribution** — Added ReelCue section to `THIRD_PARTY_NOTICES.md` with full MIT License text and clear list of what was adapted vs. excluded (examples folder, novelty ledger, loop catalog, Freesound scraping, Demucs by default).

### Changed

- **music.md** — Added link to `references/scoring-workflow.md` in the "Scout notes" section for users who want to compose original scored music.

### Notes

- All ReelCue-adapted functions require numpy; `full_mix_qc_report()` and `mono_below_hz()` additionally require scipy and librosa, which remain optional extras (not in requirements.txt).
- The scoring lane is opt-in only. It does not change any defaults. CC0 beds and `beats.py synth` remain the default music sources.
- Loudness target remains -14 LUFS, true peak at or below -1.5 dBTP.
- Sample loops from royalty-free sources must be verified per use and are strictly opt-in. Never vendor raw loops or cache.

## [5.7.0] - 2026-11-25

### Added

- Optional offline finish pass for ducked CC0 sound cues through the end of the picture, encoded AAC loudness verification, and title depth of field and bloom. The bundled 9:16 layout keeps the top and bottom strips sharp. Enable it per run with `REELSMITH_FINISH_PASS=1`. See [Offline finish pass](references/finish-pass.md).

### Fixed

- Reject variable frame rate and A/V starts more than one frame apart before writing any output. Deliver one AAC mix bounded by the picture, trim cue tails, and verify planned, rendered and skipped cue lists. Retain sparse-mix mastering and diagnostics for short or silent inputs.

## [5.6.0] - 2026-11-25

### Added

- **Safe layout caption flag** — Opt-in `--safe-layout` flag for `captions.py build` positions burned-in captions inside documented safe zones for vertical 9:16 Reels, TikTok, and YouTube Shorts. When enabled:
  - Captions at 672px from bottom (keeps bottom 35% clear, per platform specs)
  - Horizontal caption band: 120–770px (650px usable, clears TikTok right rail)
  - Left margin: 120px (11.1%), right margin: 310px (28.7%)
  - Only affects 9:16 aspect; 16:9, 1:1, 4:5 unchanged
- **Safe zones module** (`templates/_shared/safe_zones.py`) — `SafeZones` class and convenience functions (`get_safe_margins`, `get_caption_vpos`) calculate platform-safe positioning for 9:16 content. Returns margins (220/672/120/310 px), caption bands, badge/pill positions. When disabled (default), all margins are zero.
- **Frame-0 quality checker** (`scripts/test_frame0_cover.py`) — CLI tool and importable API validates frame 0 meets luma mean ≥ 16, stddev ≥ 12, and ≤ 5% darker than source. Uses ffmpeg signalstats filter and raw pixel analysis. Thresholds are full-range 0-255 luma. Computes real population stddev from decoded grayscale frame.
- **Safe layout tests** — Unit tests for safe zone calculations, caption positioning, and byte-identical backward compatibility (flag-off hash matches default). Frame-0 quality tests with real generated clips (dark, flat, good, darker-than-source, slightly-darker, gradient).
- **Safe layout reference** (`references/safe-layout.md`) — Short guide covering caption flag usage, safe zone numbers, and backward compatibility.

### Changed

- **captions.py** — Added `--safe-layout` flag to `build` command. Only affects 9:16 aspect.

### Backward Compatibility

**Default is OFF.** When `--safe-layout` is absent:
- Captions use legacy positioning (691px from bottom for 9:16)
- Output is byte-for-byte identical to 5.5.2

## [5.5.2] - 2026-11-25

### Added

- **Craft techniques test coverage**: Added comprehensive test suite (`scripts/test_craft_techniques.py`) covering audio sync detection, crop placement measurement, and filter sanitization. Integrated into CI workflow.
- **Filter graph sanitization**: Added `sanitize_filter_input()` to `review.py` to escape dangerous characters (`:`, `;`, `'`, `[`, `]`, `\`) in ffmpeg filter graphs. Applied to scene-id labels in `scene_frames()` to prevent injection via user text.

### Fixed

- **Dropout detection accuracy**: Review dropout check now uses audio stream duration (`-select_streams a:0`) instead of container duration, correctly detecting dropouts when audio ends before video container.
- **Loudnorm timestamp integrity**: Export audio pipeline now uses `asetpts=N/SR/TB+STARTPTS` after loudnorm to prevent ~89ms timestamp jump and end trim that could cause sync drift.
- **Crop display precision**: Export crop percentage now only shown for `crop` mode (not `pad-blur`), accurately reflecting when actual cropping vs padding occurs.

## [5.5.1] - 2026-11-22

### Fixed

- **Caption burn-in test robustness**: Fixed flaky assertion in `test_stream_highlights.py` by computing caption metrics relative to upper-half control region. This handles encoding variations that caused intermittent failures (measured mean_diff 4.82 vs threshold 5.0). New assertion requires 3x ratio vs control, catching real burns (typically 10x+) while rejecting no-burn cases (ratio ~1.0). Added negative test to verify assertion rejects identical frames.
- **OpenCV version pin**: Pinned opencv-python to 4.x line (`>=4.10,<5`) in `requirements-stream.txt` and CI to prevent regression from opencv 5.x which removed `cv2.CascadeClassifier`. Added `test_opencv_version.py` to verify CascadeClassifier availability and Haar cascade loading in CI.
- **THIRD_PARTY_NOTICES consolidation**: Merged no-extension `THIRD_PARTY_NOTICES` file into `THIRD_PARTY_NOTICES.md`, keeping yt-dlp, faster-whisper, onnxruntime, YuNet, and YOLOX entries verbatim. Deleted duplicate file. All references already pointed to `.md` file.
- **CHANGELOG conflict marker**: Removed accidentally committed `<<<<<<< HEAD` marker from CHANGELOG.md.

### Added

- **Stream-highlights route**: Added stream-highlights row to SKILL.md route table and corresponding entry in `capabilities_menu.py`. Existing drift test now verifies this route has a matching capability entry.

### Changed

- README H1 remains "# Reelsmith" with no version (unchanged).
- All existing tests pass unmodified.

## [5.5.0] - 2026-11-21

### Added

**Stream-Highlights Mode** - Extract vertical 9:16 highlight clips from live streams and gaming VODs

- **Chat-burst analysis**: Priority-based moment detection (chat bursts > RMS loudness > speech-lexicon)
  - Twitch IRC and YouTube live chat collection support (optional)
  - Chat.json file input for pre-recorded chat logs
  - Spam-resistant scoring with rolling z-score spike detection
  - Peak sub-bucket detection within windows
- **URL input**: Process streams directly from YouTube, Twitch, etc. via yt-dlp (optional dependency)
  - Requires `--rights-confirmed` flag to proceed
  - Lazy import - works without yt-dlp for local files
- **90-second chunking**: Efficient processing of long streams
- **Advanced face/person detection** (optional models):
  - YuNet face detection (MIT License, 233 KB, OpenCV Zoo)
  - YOLOX-S person tracking (Apache-2.0, 35 MB, OpenCV Zoo)
  - Graceful fallback to OpenCV Haar cascade when models unavailable
  - Model download via `scripts/fetch_models.py` with SHA-256 verification
- **Facecam-aware crop**: 9:16 crop positioning keeps facecam corner OUT of frame
- **6-second lead-in**: Clips start 6s before peak moment for context
- **Stream-pop captions**: 3-word pop-in captions (yellow new, white spoken)
- **Profanity masking**: Automatic masking in burned-in captions (audio unchanged)
  - Enabled by default, disable with `--no-profanity-mask`
  - Custom masking implementation (first letter + asterisks)
- **Optional dependencies**: `requirements-stream.txt` for yt-dlp, faster-whisper, onnxruntime
- **Comprehensive tests**: All with mocks, no network in CI
  - Chat scoring tests with synthetic data
  - Profanity masking tests
  - Rights-flag enforcement test (mocked yt-dlp)
  - Model fallback tests (no downloads in CI)
  - End-to-end synthetic fixture test (done_when requirement)

**New modules**:
- `scripts/chat_scoring.py`: Chat burst analysis with rolling z-score spike detection
- `scripts/stream_chat.py`: Twitch IRC and YouTube live chat collectors (generator-based)
- `scripts/profanity_mask.py`: Profanity masking for captions
- `scripts/fetch_models.py`: Model downloader with SHA-256 verification
- `scripts/test_stream_highlights.py`: Comprehensive test suite with mocks
- `requirements-stream.txt`: Optional stream-mode dependencies
- `THIRD_PARTY_NOTICES`: Dependency and model license notices

**Extended modules**:
- `scripts/highlights.py`: Added `--mode stream` with chat-burst scoring
- `scripts/facetrack.py`: Added `--detector` (haar/yunet/yolox) with fallbacks
- `scripts/clipping.py`: Added `--mode stream-highlights` with URL input and chunking

**Documentation**:
- Comprehensive README section for stream-highlights mode
- Updated `references/clipping.md` with stream-highlights workflow
- Updated capabilities menu

### Changed

- VERSION bumped to 5.5.0
- README updated with stream-highlights installation and usage
- references/clipping.md expanded with stream mode documentation

### Technical Details

- All code written from scratch in Reelsmith style
- No close paraphrasing of external projects
- Models from OpenCV Zoo (MIT/Apache-2.0)
- Optional dependencies lazy-loaded
- Graceful degradation when optional features unavailable
- Rights confirmation required for URL input
- All tests use mocks, CI runs without network access

## [5.4.5] - 2026-11-21

### Added
- **README version test** (`scripts/test_readme_version.py`): Validates that README H1 title doesn't contain a stale version, and any explicit version mentions match VERSION file. Catches version drift automatically in CI.

### Changed
- **README.md**: Dropped version from H1 title (now "# Reelsmith"). Added clipping lane and educational explainer to capabilities table to match `capabilities_menu.py`.
- **capabilities_menu.py**: Updated clipping capability name and description to match README for consistency.
- **ci.yml**: Added `test_readme_version.py` to test suite.

No new dependencies. Prevents README version drift through automated testing.

## [5.4.4] - 2026-11-21

### Added
- **Clipping capability entry**: Added "Extract highlight clips from long-form video" to capabilities menu (`scripts/capabilities_menu.py`) with reference to `references/clipping.md`. This entry was missing after PR #28 added the clipping lane to the route table.
- **Educational explainer capability entry**: Added "Educational explainers with charts and timelines" for Signal Shorts format to capabilities menu, with reference to `references/explainer-format-signal-shorts.md`. This entry was previously missing from the capabilities menu.
- **Strict drift test**: New test in `scripts/test_capabilities_menu.py` that parses all routes from SKILL.md's route table and verifies each user-facing route has a matching CAPABILITIES entry using strict one-to-one mapping. Each route maps to exactly one capability via template name or reference path, with no substring catch-alls. Explicit exclusion list for helper functions and advanced workflows with reasons. This prevents future drift between the route table and capabilities menu.
- **Up-to-date doctor message**: `scripts/doctor.py` now prints exactly one line "Reelsmith X.Y.Z is up to date" when the installed version matches the latest release, making the output cleaner when no update is needed.
- **Test for up-to-date path**: Added `test_up_to_date_message()` in `scripts/test_doctor.py` that mocks the GitHub API response to verify the up-to-date message is printed correctly.

### Changed
- `scripts/doctor.py`: Added case for when current version equals latest version to print clean up-to-date message.
- `scripts/test_capabilities_menu.py`: Rewrote drift test with strict matching logic that maps each route to exactly one capability by template name or reference path. Added explicit exclusion list with one-line reasons for each excluded route.
- `scripts/test_doctor.py`: Added imports for `json` and `unittest.mock` to support mocked network tests. Fixed wrapper script to apply mock before importing doctor.py.

No new dependencies. All changes improve maintainability and user experience with clearer messaging and stricter drift detection.
## [5.4.3] - 2026-11-21

### Added
- **CI smoke test** (`.github/workflows/smoke.yml`) that runs on every PR and push to main:
  - Extracts ALL HyperFrames and OpenMotion pin occurrences from reference docs (prose "pinned at X" + all command "hyperframes@X") and verifies they all match and resolve upstream
  - Tests `npm view hyperframes@<version>` resolves for the declared pin
  - Tests `git ls-remote` for OpenMotion commit exists upstream  
  - Fails if any pin occurrence disagrees (prose vs command mismatch) or if the pin doesn't resolve
  - Verifies core scripts and key reference files exist
  - Runs a real minimal headless render (product-launch template, ~1.5s, 640×360, synthetic content, no paid voice/generation)
  - Runs `review.py check` on the rendered output to verify the review pipeline works
  - Guards against paid generation: all API keys unset in job-level env, `REELSMITH_IGNORE_KEYS=1`, `--allow-paid` never passed
- Smoke test is CPU-only, $0, completes in <2 minutes, and uses pinned action versions (actions/checkout@v4.2.2, actions/setup-node@v4.1.0, actions/setup-python@v5.3.0)

### Changed
- README: added CI and testing section describing both workflows (ci.yml and smoke.yml)
- Pin extraction now checks ALL occurrences in reference files, not just first match

The smoke test validates fundamentals on every change: all pin occurrences match and resolve upstream, the core render path works end-to-end, and paid APIs cannot be invoked.

## [5.4.2] - 2026-11-21

### Added
- **Version update awareness**: `scripts/doctor.py` now checks the installed VERSION against the latest GitHub release (falling back to main's VERSION file if no releases exist). If a newer version is available, it prints exactly one line with the update command that matches the installation method (git pull for git installs, download instructions otherwise). Network errors, timeouts (3s), or HTTP failures are handled gracefully and still pass with a "could not check" message. Uses stdlib only, no new dependencies.
- **Update Reelsmith entry**: Added to capabilities menu in `scripts/capabilities_menu.py` to help users discover version update functionality.
- **Behavioral tests**: `scripts/test_version_check.py` covers newer version, same version, and offline/timeout scenarios with mocked network calls (5 tests). Added to CI workflow.

### Changed
- `scripts/doctor.py`: Now checks for Reelsmith updates at startup. Prints update instructions only when a newer version is detected. Never auto-installs or runs updates.
- `.github/workflows/ci.yml`: Added `test_version_check.py` to test discovery.
- `scripts/capabilities_menu.py`: Added "Update Reelsmith" entry to CAPABILITIES list.

No new dependencies. All checks use stdlib (urllib.request, json). Suggestion only—never auto-installs or touches anything mid-project.

## [5.4.0] - 2026-11-21

### Added
- **Long-form to vertical 9:16 clipping lane** for extracting highlight moments from user-owned local videos. Workflow: detect highlights using transcript + audio energy heuristics, track faces with OpenCV for stable 9:16 crop, generate shifted captions with pysubs2, and export face-tracked clips with burned-in captions. All CPU-only, $0, no LLM required.
- `scripts/highlights.py`: Highlight detection using word-level transcript and audio energy scoring. Ranks segments by speech pacing, punctuation patterns (questions, exclamations), and audio dynamics. No LLM or paid API required; uses transcript + ffmpeg volumedetect heuristics only.
- `scripts/facetrack.py`: Face detection and tracking using OpenCV Haar cascades (CPU-only, ships with opencv-python) with IoU-based tracker ID management (technique inspired by supervision pattern; supervision is not a dependency). Generates smooth 9:16 crop windows centered on tracked faces with position smoothing.
- `scripts/clipping.py`: Main orchestrator that runs the full pipeline: transcribe → detect highlights → track faces → extract clips → shift captions → burn captions → review each clip. Outputs one directory per clip with video, captions (SRT/ASS), burned video, and review results.
- `scripts/test_clipping.py`: Comprehensive tests for all five task requirements: (1) highlight JSON structure and clip aspect/duration, (2) subject center stays in crop window ≥95% of frames, (3) continuous segments keep single tracker_id, (4) SRT shifting preserves cue count and moves last cue end by T, (5) 48kHz audio check passes.
- `references/clipping.md`: Complete clipping lane documentation covering when to use it, workflow steps, highlight scoring approach, face tracking with OpenCV, caption shifting with pysubs2, integration with existing review/captions pipeline, and limitations.
- Dependencies: opencv-python (Apache-2.0, CPU-only Haar cascades), pysubs2 (MIT, subtitle manipulation). All compatible licenses, no GPL/AGPL/LGPL/MPL, no gated models.

### Changed
- `README.md`: Added "When to use the clipping lane" section explaining use cases (talking-head content, local videos only) and when not to use it (music videos, multi-speaker, YouTube downloads).
- `SKILL.md`: Added clipping workflow to route table and workflow section.
- `.github/workflows/ci.yml`: Added `test_clipping.py` to CI test discovery.

**Harvested techniques from AI-Youtube-Shorts-Generator (MIT, Anil Chandra Naidu Matcha):** highlight ranking approach (score/hook/reason schema), segment deduplication by overlap threshold, natural boundary detection at sentence breaks, and face-centered crop concept. Re-implemented from scratch; no wholesale adoption, no yt-dlp downloader, no MuAPI/OpenAI/Gemini dependency.

**Dependency licenses verified:**
- opencv-python: Apache-2.0 (core library + Haar cascade files)
- pysubs2: MIT (tkarabela/pysubs2)

No YouTube downloader, no paid services, no new credentials. Local input files only. Reuses existing parakeet/WhisperX transcription path (user must provide transcript or run separately), captions.py for burn-in, review.py for quality gates, and FFmpeg for all video operations. Clips pass through the same review gate as templates: aspect, duration, loudness, sync, flashes, cuts.

## [5.3.1] - 2026-11-21

### Added
- **Capabilities menu** for user discovery: plain-language list of what Reelsmith can make, shown when users ask "what can you do" or when they're new to the skill. Each entry names one capability with a sample clip from `examples/previews/`. Menu is generated from `scripts/capabilities_menu.py`, which derives the free-key recommendation from `capabilities.py`'s actual feature detection (currently recommends Pexels when no stock provider is configured).
- **SKILL.md**: capabilities menu added to main body, with trigger guidance in the description that fires only on discovery questions ("what can you do", new users). Clarifies that menu is for automatic discovery only — users never need to pick from it for normal requests.
- **README.md**: capabilities menu added as a table with example GIFs, matching the SKILL.md menu content.
- **Tests**: `scripts/test_capabilities_menu.py` verifies (1) every menu entry's sample path exists, (2) README and SKILL menus match (both generated from the same source), (3) free-key line matches what `capabilities.py` reports, (4) trigger guidance only fires on appropriate cases, plus determinism, plain-language, and real-examples-only checks. 8 tests, all in CI.

### Changed
- `.github/workflows/ci.yml`: added `test_capabilities_menu.py` to test discovery.

No new dependencies, no paid services, no new keys. Menu generation is deterministic and stays in sync with actual capabilities. Routing and normal workflow unchanged — menu is opt-in discovery only.

## [5.3.0] - 2026-11-18

### Added
- **Stills-first spend-safe approval gate** for AI generation workflows (from coleam00/ai-content-factory, MIT). `references/ai-generation.md` now documents a fail-closed pattern: generate cheap stills/keyframes first with per-item cost estimates, collect explicit human approval records, and only render approved items to video. No paid API call may proceed without an explicit approval record; missing or empty approval means stop with a visible message, never a silent skip. This pattern applies to any paid-generation path (AI b-roll, keyframes, image-to-video). Adapted from the content factory's explore-approve-render flow.
- **Audio/video sync drift detection** in `scripts/review.py`: new `check_sync_drift()` function detects A/V desync using ffprobe to read audio and video stream start_time and duration. Reports start offset and end duration mismatch in milliseconds (2 probes). Flags WARNING when drift exceeds ±50 ms. Measurement failures are reported as visible 'could not measure' WARN, never silent pass. Approach after coleam00/skills edit-video sync validation (MIT). Tests: `scripts/test_sync_drift.py` (7 tests, in CI).
- **Environment diagnostic script** `scripts/doctor.py`: pre-flight check for dependencies before any render. Checks Python version, ffmpeg/ffprobe (and the encoders/filters the pipeline uses: libx264, aac, loudnorm, ebur128, alimiter, xfade, drawtext), Python packages (numpy, scipy, Pillow, librosa), Node/npx for HyperFrames, fonts, and reports what will work. Exits non-zero if core dependencies are missing. Approach after coleam00/skills edit-video `doctor.py` (MIT), adapted for Reelsmith's stack. No CUDA/NVENC/torch checks (optional, not required). Tests: `scripts/test_doctor.py` (8 tests, in CI).

### Changed
- `references/ai-generation.md`: added stills-first approval gate section with workflow (generate stills, show costs, require explicit approval, render only approved items), fail-closed rules (no paid call without approval record, empty approval stops with error), and offline helpers (approval file validation). Links from storyboard workflow and the spend-control discussion in `SKILL.md`.
- `scripts/review.py check`: now calls `check_sync_drift()` during the review gate and logs sync findings to `review.json`. Drift over ±50 ms is WARNING; worse drifts are reported in milliseconds at each probe point.
- `SKILL.md`: added `doctor.py` to the "Start every job" section: run it once on a new machine before the first render, to verify dependencies.
- `.github/workflows/ci.yml`: added `test_sync_drift.py` and `test_doctor.py` to CI test discovery.

No new paid providers, no new credentials, no Higgsfield wiring. Forced alignment from edit-video skill requires torch and is omitted (out of scope; cutting-specific). Loudness checks (ebur128, true peak) already present in `review.py` since 5.2.2. Every new check is offline/free, warning-only by default, and fails visibly on tool errors (never silently passes). Attribution added to `THIRD_PARTY_NOTICES.md`.

## [5.2.2] - 2026-11-18

### Added
- Automatic motion audit during all render paths (HyperFrames, Remotion, OpenMotion). The audit runs after composition build, before or right after render, in WARNING-ONLY mode by default: findings are printed and logged visibly, but never fail or block the render. `review.py auto_audit()` helper function added.
- Shared shell helper `scripts/audit_warn.sh` for consistent WARNING-ONLY behavior across all render paths. Properly captures exit codes and distinguishes clean/FAIL/error states. Used by `render.sh` and documented in `openmotion.md` render loop.
- Opt-in strict mode via `REELSMITH_AUDIT_STRICT=1` environment variable. When enabled, FAIL findings stop the render. Default is off (WARNING-ONLY).
- Tests: `scripts/test_auto_audit.py` (12 tests) verifies that audit runs during render path, findings do not change exit code in default mode, strict mode does fail on FAIL findings, and crash/skip is surfaced. `scripts/test_audit_warn_sh.py` (6 tests) verifies shell helper behavior. All stdlib, no network.

### Changed
- `scripts/reelsmith.py render`: calls `review.auto_audit()` on each composition after build, before HyperFrames lint.
- `templates/feature-explainer/render.sh`: uses `audit_warn.sh` helper for consistent WARNING-ONLY behavior with proper exit code handling.
- `references/openmotion.md`: render loop uses `audit_warn.sh` helper instead of direct audit call to avoid aborting `set -e` loops.
- `SKILL.md`: workflow step 4 now mentions automatic audit; Scripts section updated to reflect auto-run behavior.
- `references/brand-qa.md`: checklist item 13 and commands section updated to note automatic audit during render.
- `.github/workflows/ci.yml`: Added new test files to CI test discovery.

Every workflow logs audit status. Any failure or skip prints a clear visible line (e.g. 'motion audit SKIPPED/ERROR: <reason>') rather than silently passing. One-line summary always printed: 'motion audit: N warnings' or 'motion audit: clean'. Shell helper exits 0 in default WARNING-ONLY mode (even with findings), non-zero only in strict mode with FAIL.

## [5.2.1] - 2026-11-18

### Changed
- **HyperFrames:** Bumped from `0.8.197` to `0.9.7` to align with OpenMotion's HyperFrames version. Both the main HyperFrames path and the OpenMotion path now use the same HyperFrames 0.9.7 core.
- Updated all package manifests (`hyperframes-example/package.json`, `lottie-example/package.json`), reference documentation (`references/hyperframes.md`, `references/openmotion.md`, `references/music.md`, `references/brand-qa.md`), scripts (`scripts/reelsmith.py`), getting-started guide, example READMEs, and ROADMAP to reflect the new version.
- The 0.9.0 breaking change (removing Plan v1 distributed rendering on AWS Lambda/Cloud Run) does not affect Reelsmith's local CLI usage. All CLI commands (`doctor`, `lint`, `check`, `snapshot`, `render`) remain unchanged.
- `HYPERFRAMES_NO_TELEMETRY=1` remains set to keep telemetry disabled.

No new dependencies, no new keys, no paid services.

## [5.2.0] - 2026-11-18

### Added
- OpenMotion as the third render engine, beside HyperFrames and Remotion (Marc, 2026-11-18). `references/openmotion.md` covers the pin (`nexu-io/openmotion@9e2f877`, Apache-2.0, HyperFrames 0.9.7 core), the source install with telemetry off, and what stays off (model gateway, Studio server, MCP, catalogs). It also covers the project shape that passes Studio lint, the render loop (preflight, Studio lint, snapshot, render, `verify-export.ts`, `review.py`), the 16:9, 9:16 and 1:1 settings, and how `brand.json`, captions, music and beat lock plug in. Includes portability and version-skew notes and the maturity caveats.
- `SKILL.md`: a "Pick the engine" table and a route row. HyperFrames stays the default for client and awards sizzles. Remotion is for speech-locked type and campaign matrices. OpenMotion is for a Studio timeline handoff, or for Studio lint plus frame-exact export verification.
- `openmotion-example/`: a 6.5 s kinetic title card (mask-reveal-up, ambient drift, no audio, no default look). It is Studio-lint clean and also renders on `hyperframes@0.9.7`.
- `scripts/openmotion_preflight.py`: a stdlib check of the Studio-lint structure rules (mounted sub-compositions, registered paused timelines, matching durations, transform-only tweens, no wall clock). Tests: `scripts/test_openmotion_preflight.py` (in CI). CI also runs the preflight on the example.
- `scripts/capabilities.py`: an `openmotion_runtime` tool. `openmotion` appears under engines when `REELSMITH_OPENMOTION_DIR` (default `/workspace/tools/openmotion`) has the installed engine.

### Changed
- The QA gates now name all three engines: `brand-qa.md` (BRIEF stills, commands, critic prompts; "do not suggest a third renderer" became "do not switch engines"), `review-and-qa.md` (stills), `music.md` (`b(n)`, audio clips), `client-sizzle.md` (engine table), `hyperframes.md` (pointer), and the `brand.py` docstring. `review.py`, `beats.py lock` and `export.py` were already engine-agnostic and are unchanged.
- ROADMAP: the 5.1.4 skip "OpenMotion as a tool" is superseded for the render path only.

No OpenMotion files are vendored. No paid generation and no new keys.

## [5.1.6] - 2026-11-18

### Added
- `scripts/review.py audit`: static motion audit of a HyperFrames or Remotion comp, with no render. FAIL on random values, wall-clock time, timers and frame callbacks, and CSS animations or transitions. WARN on `will-change`, layout-property tweens, and linear-eased entrances or exits. Worst level wins; exit 1 on any FAIL; `audit-ok` marks an intended exception; `--json`. Audit shape after motiondivision/ai-kit (MIT @1e42494); rules are the house engine rules. Tests: `scripts/test_motion_audit.py` (in CI).
- `references/motion-design.md`: springs by feel (arrival time and bounce converted to stiffness and damping for `spring01` and Remotion; cue off arrival, not settle), after ai-kit. Phase shares inside one move, ambient layers with numbers and the loop-period rule, a symptom-to-fix table, and signature curves, after LottieFiles/motion-design-skill (MIT @2e1f3c0), merged with the existing Disney, choreography and acted-effects rules without repeating them.
- `references/review-and-qa.md`: motion audit section. `references/brand-qa.md`: checklist item 13 and motion findings by severity (critical, high, medium).
- `references/templates.md`: exploded reveal, an optional product shot for the Detail shape (client-supplied product data only), after annnguyentt/anatomy-reveal-skill (MIT @dd01e1c) on wheresryan22/anatomy (MIT @1482e84).
- `references/transitions.md`: polish recipes with numbers (chromatic fringe, glitch bursts, rack focus, subject trails, speed-based whip blur, seeded grain, vignette, practical-light bloom on footage only) in CSS, GSAP or `ffmpeg`; no new package. Technique survey of pmndrs/react-postprocessing, fand/vfx-js and Alchemist0823/three.quarks (all MIT).
- `SKILL.md`: `review.py audit` and springs-by-feel pointers. ROADMAP: motion-repo list harvest with the skip list.

No look is a default; `poster-grid` is still never a default; the series variety rule is unchanged. All restated in our words; no files, prompts, kits, catalogs or media copied.

## [5.1.5] - 2026-11-17

### Added
- `scripts/beats.py lock`: share of picture cuts within 70 ms of a beat against chance on that grid, from `cuts.json` (`cut` rows only), with `--offset` and the median offset. Verdict "beat-synced edit" at four or more cuts, at least half on the beat and at least 1.8× chance. Approach after JuneYaooo/rea-video (Apache-2.0 @bb11b13), re-implemented. Tests: `scripts/test_beat_lock.py` (in CI).
- `references/storyboard.md`: shot ledger (`BREAKDOWN.md`) — card, one line per shot, shot notes; seen versus inferred (`~`) keys; made-by classes with tells; remake by production unit; picture, packaging and sound layers; narrative line; beat lock in the card. After rea-video and the VIDEO.md format (videomd/videomd, Apache-2.0 @0837221).
- `references/brand-qa.md`: generic-AI tells (color, icons, copy, numbers, pictures, layout, template look) as defaults the brief or `LOOK.md` can earn back. After heydamir/unslop (CC BY 4.0 @620163e) and pbakaus/impeccable (Apache-2.0 @d41d986).
- `references/review-and-qa.md`: reading time per text block. After lemomo-ai/lemo-opuscar `readcheck.mjs` (MIT @00a7f9e); its CC BY-NC docs not used.
- `references/motion-design.md`: acted effects (wind-up, freeze on contact, held drawings, effects that end). After patch-gg/pixelfx (MIT @5294518).
- `references/music.md`, `SKILL.md`: `beats.py lock` and shot-ledger pointers.
- ROADMAP: 20-repo animation list harvest, with the skip list.

All restated in our words; no files, prompts, catalogs, case reports, or reference media copied.

## [5.1.4] - 2026-11-17

### Added
- `references/motion-design.md`: look file (`LOOK.md`). Keep, swap with measured capacity, timing, materials, check; status `described` / `rendered` / `reviewed`; `seen` / `chosen` / `changed` tags; a swap test. A series uses several looks, at least two changes per episode; no look is the default and `poster-grid` is never a series default. Brand stays in `brand.json`.
- `references/templates.md`: launch story shapes (proof, detail, rhythm; none is the default), the verify hold, and direction cards at plan approval.
- `references/storyboard.md`: optional per-shot Check line; the spectacle written as four moments.
- `references/brand-qa.md`: type complaint triage (resource, reading, fit; face-only versus setting-only test).
- `SKILL.md`: pointers to `LOOK.md` and the story shapes.
- ROADMAP: OpenMotion harvest, with what was skipped.

Focus line and campaign pitch stay parked (see ROADMAP). All restated in our words; no files or prompts copied. Deliberate pins unchanged (`Codex 0.160.1`, `@openai/codex*`, `Hermes 0.22.4`).

## [5.1.3] - 2026-11-17

### Added
- `references/review-and-qa.md`: cut list, clicks at cuts, edit memory, story-short camera. After StatsPerform/video-story (@30d1c89, MIT), KellisLab/story-camera (@1876393, MIT @bc4cfa8), and thisiskeanyvy/cut-video (@2d8de78, Apache-2.0). All restated in our words; no files, prompts or classifiers copied.
- `SKILL.md`: pointers to cut list and edit memory.
- ROADMAP: three-source harvest, with what was skipped.

Licensed music only. No generative audio. Story camera and edit memory do not change the routing rules and aren't defaults.

## [5.1.2] - 2026-11-17

### Added
- LICENSE file (MIT).
- `.gitignore` that excludes common intermediate files, Python cache, and the vendored Remotion tgz.

## [5.1.1] - 2026-11-17

### Changed
- README: added Examples section with gallery image and preview GIFs linking to full MP4 samples.

## [5.1.0] - 2026-11-17

Initial public release.
