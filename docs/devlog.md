# Development Log

## 2027-01-01 — The 2026-11-06 lessons join main's line (v5.21.0)

**What changed**: Merged `eba-2026-11-06-lessons` (five commits, never in a pull request) on top of v5.20.0 and v5.20.1. Conflicts kept both sides.

**State**: On branch `claude/reelsmith-5.21.0-nov-lessons`; it contains #89 and #92.

**Where we left off**: One merge brings all three to main. Use a merge commit.

**Open**: The review follow-ups for `rotation_log.py` (parallel `record` calls, self-repeat after recording).

## 2026-12-28 — Rotation log compatibility and toolchain audit (v5.20.1)

**What changed**: Made the rotation checker read hand-written log entries, equivalent transition labels and matching Suno track ids. Added a dated toolchain audit; kept existing render pins.

**State**: In pull request #92.

**Where we left off**: Parent handles the PR, stacked on open PR #89, and syncs the GitHub mirror.

**Open**: Tested upgrades for HyperFrames, Remotion, OpenMotion and optional Python tools.

## 2026-12-28 — Every pull request carries a change type

**What changed** — A new `pr-type` check fails a pull request that has neither a `type:*` label nor a title prefix such as `fix:`.

**State** — It is not a required check. It reads only the title and labels.

**Where we left off** — In review.

**Open** — Whether to make it a required check.

## 2026-12-22 — Modern music, transitions, effects and anti-repetition rotation (v5.20.0)

**What changed**: Marc asked for music and transitions that stay modern and stop repeating, for effects, transitions and tools to be kept updated frequently, for the GitHub repo and skill to stay updated, and noted that Reelsmith has a lot built in that is not being surfaced. v5.20.0 adds a modern transition catalog (`references/transitions.md`), a Modern Effects Library (`references/motion-design.md`), a 13-style modern music palette and SFX / micro-foley palette (`references/music.md`, `references/procedural-music.md`), the anti-repetition rule and Surface the Full Toolbox pre-flight (`SKILL.md`), the Freshness & Variety gate (`references/brand-qa.md`), and `scripts/rotation_log.py` with `references/rotation-log.md`.

**State**: Staged at /workspace/reelsmith-5.20.0-staging for a PR to thecgaigroup/reelsmith; not pushed. PR for review (do not merge).

**Where we left off**: Await review and PR. Tool upgrades (HyperFrames 0.9.7 pin vs 0.10.x) are listed for a separate tested upgrade.


## 2026-12-21 — Studio deck, podcast highlight and Wrapped craft standards (v5.19.0)

**What changed**: Added `references/studio-deck-and-wrapped.md` covering (1) full-stack orchestration across HyperFrames, Remotion, OpenMotion, KREW Studio, procedural / FFT-reactive audio, kinetic typography, Red Chair QA and quoted AI generation; (2) the tactile Braun-inspired studio deck standard for music and catalog showcases, with its year-in-review extension; (3) podcast highlight and Wrapped craft standards (anti-static ban, frame-0 hook, bespoke metaphors, verbatim end cards, broadcast audio). SKILL.md gained full-stack framing and a routing section; `references/templates.md` and `references/brand-qa.md` gained cross-links and gates; VERSION/CHANGELOG/README bumped to 5.19.0. Staged on top of v5.18.0.

- **Composition & Visual Focus standard**: reduce dead space, sharpen focus to one focal point and one message per beat, and cut distractions while keeping the cool factor; added to `SKILL.md`, `references/motion-design.md` (dedicated section) and `references/brand-qa.md` (Red Chair QA gate).

**State**: Staged on branch `reelsmith-v5.19.0-craft-standards`; not pushed. PR for review (do not merge).

**Where we left off**: Await review, skill sync, and PR.

**Open**: None for this change.

## 2026-12-21 — Short-form platform playbook (v5.18.0)

**What changed**: Added `references/short-form-playbook.md` (six beginning-middle-end storytelling arcs, universal and platform-specific retention/hook rules for Instagram Reels, YouTube Shorts, TikTok and X, and the pre-publish storytelling + quality-over-volume checklist with the four-question storytelling gate). Routed from SKILL.md; cross-linked from `references/storyboard.md` and `references/brand-qa.md`; VERSION/CHANGELOG/README bumped to 5.18.0.

**State**: Staged on branch `reelsmith-v5.18.0-short-form-playbook`; not pushed. PR for review (do not merge).

**Where we left off**: Await review, skill sync, and PR.

**Open**: None for this change.

## 2026-12-21 — README Reelsmith brand wordmark

**What changed**: Copied official Reelsmith On-Dark / On-Light wordmarks (SVG + PNG) verbatim from the CGAI brand kit into `docs/brand/`. README header now uses a `<picture>` element with `prefers-color-scheme` so GitHub shows the correct wordmark in dark/light mode. Brightline sample assets under `brand/logo.svg` and `brand/mark.svg` were not modified. No `skills/reelsmith/` path in this repo. Tracking: thecgaigroup/reelsmith#82.

**State**: Implementation on feature branch; PR for review (do not merge). Local CI-equivalent checks green (compileall, JSON lint, brand validate, openmotion preflight, pytest 373 passed / 1 skipped).

**Where we left off**: Await CI green + review. Issue STATUS / Herdr comments may need manual post (API comment permission denied for this agent).

**Open**: None for this change.

## 2026-12-21 — PR #81 review fixes (Infinity JSON + span-local expect-changed)

**What changed**: Addressed independent review REVISE on #81: (1) map non-finite PSNR (`inf`/`NaN`) to `null` via `finite_or_none`, serialize CLI JSON with `allow_nan=False`; (2) `--expect-changed` now scores min SSIM over frames in `[start, end)` (no more false pass from global worst outside the span); (3) removed unused `kinetic_beat.py --strict`. Regression tests for both blockers.

**State**: Fixes on `cursor/harvest-mit-qa-kinetic-68f3`; do not merge until CI green + re-review.

**Where we left off**: Push + confirm CI; await re-review LAND.

**Open**: Same as prior harvest entry (`doctor.py` INFO rows; hybrid MPEG-TS mux out of scope).

## 2026-12-21 — MIT technique harvest (v5.17.0)

**What changed**: Folded three MIT research picks into Reelsmith as techniques only (no wholesale vendoring): (1) `caption_silence_qa.py` + `review.py caption-silence` — SRT vs `silencedetect` overlap + offline `review.html`; (2) `kinetic_beat.py` + `review.py reading-check` — beat-grid kinetic presets + pre-render WPM/glance guard for kinetic-type / viral-teaser; (3) `clip_cut_qa.py` + clipping/`review.py levels|compare` — smart-GOP plan, VFR guard, SSIM/PSNR changed-span QA, broadcast luma/chroma, compact JSON. VERSION/CHANGELOG/SKILL/refs/THIRD_PARTY bumped to 5.17.0; tests in `test_mit_harvest_qa.py` wired into CI. Tracking: thecgaigroup/reelsmith#80.

**State**: Implementation on feature branch; PR for Marc merge approval (do not merge).

**Where we left off**: Await CI green + review. Issue STATUS / Herdr comments may need manual post (API comment permission denied for this agent).

**Open**: Whether `doctor.py` should surface the new subcommands as INFO rows; full hybrid MPEG-TS smart-cut mux remains out of scope (plan + VFR-aware single-command cut only).

## 2026-12-20 — Viral teaser / traffic-driver hook mode (v5.16.0)

**What changed**: Added `references/viral-teaser.md` (7–18 s traffic-driver promos: never summarize, 0–1.5 s interrupt, six wrapper archetypes, caption/CTA rules, anti-boring QA T1–T15). Routed in SKILL.md; listed in `capabilities_menu.py` and README; VERSION/CHANGELOG bumped to 5.16.0. Account handles kept generic. Review follow-up: duration-scaled beat bands, cold-open quote (no leak framing), stills vs timed-playback QA. Full CI pytest: 341 passed, 1 skipped.

**State**: Implementation on feature branch; PR for Marc merge approval (do not merge). Review returned NO-LAND on 9347bb8; docs patched on the same PR.

**Where we left off**: Await re-review after the beat/truth/QA doc fix. Tracking: thecgaigroup/reelsmith#78. Issue STATUS / Herdr comments may need manual post (API comment/label permission denied for this agent).

**Open**: None for this mode; optional later: a rendered preview example GIF for the capabilities table.

## 2026-12-20 — Clipping expansion PR C: card visuals + clip QA (v5.15.0)

**What changed**: PR C (final) of the clipping expansion — `card_visuals.py` (card/slab close-ups, grade/price callouts, negotiation arcs, noisy-floor audio plan) + `clip_qa.py` (10 editorial QA rules → `clip_qa.json`, wired into `review.py`); card-show pipeline sidecars; docs/VERSION 5.15.0; offline tests in `test_card_visuals_clip_qa.py` (CI wired). Full local pytest: 341 passed, 1 skipped. Secret/privacy scan clean.

**State**: Implementation on feature branch; PR for Marc merge approval (do not merge).

**Where we left off**: Await CI green + review. Issue STATUS / Herdr comments may need manual post (API comment permission denied for this agent). Tracking: thecgaigroup/reelsmith#76.

**Open**: Whether optional OCR should get a doctor.py INFO row; paid voice-isolator remains a documented stub.

## 2026-12-20 — Clipping expansion PR B: podcast & social-campaign (v5.14.0)

**What changed**: PR B of the clipping expansion — `semantic_clips.py` (hook/arc scoring, mid-sentence guard, dead-air prune, optional `--llm-rerank`), `active_speaker.py` (LR-ASD optional + EMA/hysteresis camera with speaker/shot snap), `campaign.py` (brief validator, 3-hook A/B, multi-aspect safe-zone intersection, `campaign_manifest.json`); `--mode podcast` / `--mode social-campaign` wired through highlights/clipping/presets; docs; VERSION 5.14.0; offline tests in `test_podcast_campaign.py` (CI wired). Full local pytest: 311 passed, 1 skipped. Secret/privacy scan clean.

**State**: Implementation on feature branch; PR for Marc merge approval (do not merge).

**Where we left off**: Await CI green + review. Issue STATUS / Herdr comments may need manual post (API comment permission denied for this agent). Tracking: thecgaigroup/reelsmith#74.

**Open**: Whether doctor.py should surface optional LR-ASD / Silero / Ollama as INFO rows later.

## 2026-12-20 — Gaming clipping expansion PR A (v5.13.0)

**What changed**: PR A of the clipping expansion — `signals.py`, `markers.py`, `layouts.py`, `hud_events.py`; chat emote weights + TwitchDownloaderCLI VOD chat parser + `--chat-lead`; `--mode gaming` with `gaming.<game>` presets (incl. GTA 6); docs; VERSION 5.13.0; offline tests in `test_gaming_clipping.py`.

**State**: Implementation on feature branch; PR for Marc merge approval (do not merge).

**Where we left off**: Await CI green + review. Herdr / issue STATUS comments may need manual post (API comment permission denied for this agent).

**Open**: Whether HUD OCR should be recommended in `doctor.py` as an optional INFO row.

## 2026-12-20 — Pace / weak-second + decoded export QA (v5.12.0)

**What changed**: Cinetic v3-inspired pace analyzer (`scripts/pace_review.py`), decoded-export / title-persistence / muted phone-width checks in `review.py`, timed-script rehearsal + end-card truncation docs, tests in CI, VERSION 5.12.0, MIT attribution.

**State**: Implementation complete on `cursor/pace-export-qa-93d3`; PR open for Marc merge approval (do not merge). Full local pytest green (296 passed, 1 skipped). Secret/privacy scan clean on the diff.

**Where we left off**: Await CI green + Marc merge. Herdr STATUS / issue labels may need manual post (API permission denied for this agent).

**Open**: Whether pace WARN should ever fail `auto_pass` for extreme dead stretches (currently WARN/INFO only).

## 2026-12-20 — Procedural music-skill bed lane (v5.11.0)

**What changed**: Optional music-skill procedural bed lane: `references/procedural-music.md`, `scripts/procedural_music.py` (detect / brief / duck-plan, never auto-install), offline tests, SKILL + capabilities_menu + music.md routing, MIT notice, VERSION 5.11.0. Grounded in owoevan-dev/music-skill v0.16.1 (`studio.py` commands only).

**State**: Implementation complete on feature branch; PR for Marc merge approval (do not merge).

**Where we left off**: Await CI green + review. Herdr STATUS comment may need manual post (API comment permission denied for this agent).

**Open**: Whether `doctor.py` should surface music-skill as an optional INFO row later; keep banks out of the repo.

## 2026-12-20 — Card-show highlight clipper (v5.10.0)

**What changed**: Added `--mode card-show` for Whatnot / weekly card-show recordings. Speech-lexicon scoring + baseline-relative energy in `highlights.py`, `card_show` preset in `presets.json`, framing (`auto|face|card|blur-fit`), `--clean-voice`, `sizzle_stitch.py`, `moments.json` / `--all-moments`, wired `--chunk-duration`, docs (`references/card-show.md`), tests (`test_card_show.py`), VERSION 5.10.0.

**State**: Implementation complete on feature branch; PR open for Marc merge approval (do not merge).

**Where we left off**: Await CI green + pre-merge review / LAND directive. Herdr STATUS comment may need manual post (API comment permission denied for this agent).

**Open**: Confirm DeepFilterNet optional notice wording; whether stream-pop 3-word caption styling needs a dedicated profile beyond `--style pop`.

## 2026-12-11 — README refresh

**What changed**: README now matches the tree: CI section (ci.yml runs on PRs only and skips Markdown-only changes; smoke.yml runs on PRs and main), Dependabot section (GitHub Actions only, one open PR), clipping dependencies no longer called "already included", script and reference lists include the finish pass and the Cue lane (5.9.0). AGENTS.md title drops the stale "v5.1". No code changed.

**State**: Docs only.

**Where we left off**: The README is long; the stream-highlights section could move to `references/clipping.md` (owner decision).

**Open**: Doctor accepts Node 18+ while the README and getting-started say Node 22.12+ for HyperFrames.

## 2026-12-05 — Pointer to the CGAI UI design standard (orbit#424)

**What changed**: AGENTS.md gains a short "UI design standard" section and CLAUDE.md a one-line pointer to the CGAI premium UI design standard v1.1 (mega-loop `docs/DESIGN_STANDARD.md`). No code changed.

**State**: Docs only. The standard is maintained in the Mega Loop repository.

**Where we left off**: Apply the standard on the next UI task in this repo.

**Open**: None.

## 2026-11-26 (Reelsmith product docs)

**What changed**
- Added a product docs index, PRFAQ, requirements and roadmap. The root roadmap points to the new docs and stays as history.

**State**
- Product docs are in draft. The roadmap records what has shipped and marks proposed milestones for issue tracking.

**Where we left off**
- The first milestone versions the brief and render interface. The roadmap puts that work and the status feed before the Orbit view.

**Open**
- Confirm which render paths belong in API v1, whether a render service is needed, and which shared connector will carry render status to Orbit.

## 2026-11-25 (Reelsmith 5.7.0)

- Rebased the finish-pass branch onto main after #47 took 5.6.0. This release is 5.7.0. The finish-pass CHANGELOG entry sits above the 5.6.0 safe-layout notes, and CI runs both test lists.

## 2026-11-25 (Reelsmith 5.6.0 round 4)

**What changed**
- Added a CFR and A/V alignment preflight, bounded the single AAC mix to the picture, and verified cue accounting in `check`.

**State**
- Local, uncommitted changes for PR #48 on `feat/finish-pass-slim-r4`.

**Where we left off**
- Signal rendered 23 cues, matched the round 3 MP4 SHA-256, and passed `check`. Local evidence is in `.finish-slim/FIX4_REPORT.md`.

**Open**
- Local FFmpeg lacks libass for the stream-highlights end-to-end test. Independent review and hosted CI are pending.

## 2026-11-25 (Reelsmith 5.6.0 round 3)

**What changed**
- Planned cues from frame timestamps, retained full early cues in the default mix, and reported rendered and skipped cues.
- Extended encoded mastering retries and added explicit diagnostics for short pictures and silent mixes.

**State**
- Local fixes for PR #48 on `feat/finish-pass-slim-r3`.

**Where we left off**
- Regression, CI-list and Signal render evidence is in `.finish-slim/FIX3_REPORT.md`.

**Open**
- Independent review and hosted CI are pending.

## 2026-11-25 (Reelsmith 5.6.0 review fixes)

**What changed**
- Suppressed bytecode writes on disabled runs and extended short programme tracks so late sound cues survive mastering.
- Preserved the static top and bottom strips in the bundled 9:16 layout with feathered edges around the central blur and title bloom.
- Added a clean error for scene CSVs with a missing or blank first row and regression coverage for all four findings.

**State**
- Local fix round for PR #48 on `feat/finish-pass-slim`.

**Where we left off**
- Local verification results and the Signal checks are recorded in `.finish-slim/FIX_REPORT.md`.

**Open**
- Independent review and hosted CI remain pending.

## 2026-11-25 (Reelsmith 5.6.0)

**What changed**
- Added an opt-in offline pass for ducked CC0 sound cues, encoded AAC loudness verification, and title depth of field and bloom.
- Added synthetic tests to CI and documented the finish command.

**State**
- Local author patch on `feat/finish-pass-slim`, uncommitted until the orchestrator commits it.

**Where we left off**
- The local build report records the synthetic tests and Signal Short verification.

**Open**
- Orchestrator review and hosted CI are pending.

## 2026-11-21 (Reelsmith 5.4.1: CI smoke test)

**What changed**
- Added CI smoke test workflow (`.github/workflows/smoke.yml`) that validates fundamentals on every PR and push to main
- Extracts ALL HyperFrames and OpenMotion pin occurrences (prose "pinned at X" + all commands "hyperframes@X") and verifies they all match and resolve upstream
- Fails if any pin occurrence disagrees (prose vs command mismatch) or if the pin doesn't resolve on npm/git
- Verifies core scripts and key reference files exist
- Runs a real minimal headless render: product-launch template, ~1.5s duration, 640×360 resolution, synthetic content only, no paid voice/generation
- Runs `review.py check` on the rendered output (not dry-run) to verify the review pipeline works
- Guards against paid generation: all API keys unset in job-level env, REELSMITH_IGNORE_KEYS=1, --allow-paid never passed
- Uses pinned action versions (checkout@v4.2.2, setup-node@v4.1.0, setup-python@v5.3.0)
- Merged origin/main (9c4e47e) including PR #28 (5.4.0 clipping lane)
- Bumped VERSION to 5.4.1 and updated CHANGELOG and README

**State**
- Working: real render path with ALL pin occurrences checked
- CPU-only, $0 cost, completes in ~1-2 minutes
- Runs on every PR and push to main

**Where we left off**
- Branch: cursor/ci-smoke-test-6d83
- Merged origin/main (9c4e47e) with 5.4.0
- Ready for final CI validation and failure demonstrations

**Open**
- Need to verify PR is mergeable and CI runs green
- Create failure demo PRs showing pin mismatch and nonexistent pin detection

## 2026-11-21 (Reelsmith 5.4.0: long-form to vertical 9:16 clipping lane)

**What changed**
- Added complete long-form to vertical 9:16 clipping lane for extracting face-tracked highlight moments from local videos
- Created `scripts/highlights.py`: highlight detection using transcript + audio energy heuristics (no LLM, $0)
- Created `scripts/facetrack.py`: face tracking with OpenCV Haar cascades with IoU-based tracker IDs for stable 9:16 crop windows
- Created `scripts/clipping.py`: main orchestrator integrating highlights, tracking, caption shifting, and review
- Created `scripts/test_clipping.py`: comprehensive tests for all 5 task requirements (8 tests, all pass)
- Added `references/clipping.md`: complete documentation including workflow, when to use/not use, techniques harvested, limitations
- Updated README.md with "When to use the clipping lane" section
- Updated SKILL.md route table to include clipping workflow
- Updated CHANGELOG.md with full 5.4.0 entry including attribution and dependency license table
- Bumped VERSION to 5.4.0
- Updated CI workflow to install new dependencies (opencv-python, pysubs2) and run clipping tests

**State**
- Working: all 102 tests pass (8 new clipping tests + 94 existing tests)
- All CI checks expected to pass (lints, type checks, builds, tests)
- PR #28 opened against main: https://github.com/thecgaigroup/reelsmith/pull/28
- HEAD commit: 34244e0b9d4693ad6e8337da4b56cb83e8013531
- Branch: cursor/clipping-lane-5-4-0-251d

**Where we left off**
- PR is ready for review with complete test results and dependency license verification
- All 5 task requirements met:
  1. ✅ Highlight JSON has score/hook/reason/start/end; clips are 9:16 and duration matches within 1 frame
  2. ✅ Tracked subject center stays in crop window ≥95% of frames
  3. ✅ Continuous segments keep single tracker_id
  4. ✅ SRT shifting preserves cue count and moves last cue end by T
  5. ✅ 48kHz audio passes without quality warning

**Open**
- None: all tasks complete, tests passing, ready for review

## 2026-11-18 (Reelsmith 5.2.2: auto motion audit during render)

**What changed**
- Added automatic motion audit integration for all render paths (HyperFrames, Remotion, OpenMotion)
- Created `review.auto_audit()` helper function that runs audit in WARNING-ONLY mode by default
- Integrated audit into `scripts/reelsmith.py` render (after composition build, before HyperFrames lint)
- Updated `templates/feature-explainer/render.sh` to run audit on Remotion source before rendering
- Updated `references/openmotion.md` render loop to include audit step before Studio lint
- Added opt-in strict mode via `REELSMITH_AUDIT_STRICT=1` environment variable (default: off)
- Updated docs: `SKILL.md` workflow and scripts section, `references/brand-qa.md` checklist and commands
- Created comprehensive tests in `scripts/test_auto_audit.py` (12 tests, all passing)
- Bumped VERSION to 5.2.2 and added CHANGELOG entry

**State**
- Working: all tests pass (18 total: 12 auto_audit + 6 shell helper + existing motion_audit)
- Review feedback addressed: shared shell helper, proper exit code handling, WARNING-ONLY spelling
- Rebased onto main (f10d6f4) with PR #25 (HyperFrames 0.9.7)
- CHANGELOG ordered correctly: 5.2.2 then 5.2.1
- VERSION: 5.2.2
- All render paths use shared audit_warn.sh helper for consistent behavior

**Where we left off**
- Branch force-pushed after rebase: cursor/auto-motion-audit-5-2-2-e009
- Head commit: f1d9283
- PR #26 updated and ready for re-review
- CI includes new test files

**Open**
- None: all review feedback addressed and tests passing

## 2026-11-16

**What changed**
- Added root AGENTS.md with MEGA_LOOP_CONTRACT:v1 standard agent session guidance (Session start and Session close sections)
- Added root CLAUDE.md that imports AGENTS.md
- Created docs/devlog.md for tracking development history

**State**
- Working: all three documentation files created and committed to cursor/adopt-agent-session-standard-0e49 branch
- No code changes, tests, workflows, or other files modified
- No nested AGENTS.md or CLAUDE.md files exist in this repository

**Where we left off**
- Documentation-only PR ready for review
- Agent session contract (MEGA_LOOP_CONTRACT:v1) adopted from acos-core repository standard
- PR includes deterministic checks showing only the three intended files changed

**Open**
- None: this is a pure documentation adoption with no implementation concerns
