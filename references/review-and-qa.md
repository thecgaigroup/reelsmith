# Review gate and QA

Nothing final ships, and nothing paid is generated, without a recorded user OK.

## Before spend or long renders: approve the plan
Show the shot list (scene, on-screen text, VO line, seconds, transition), the template/engine, the music and its
license, the voice (free or paid with a quote), and the aspects. Use `--dry-run` to print the resolved job
(`job.json`) without rendering. Attach one draft still if you can (`--draft` renders fast at lower quality).

## After the draft: review package
    review.py check out/x-9x16.mp4 --out out/_review --preset reels --job out/job.json --music-credits credits.json
Writes `preview.mp4` (low-res, timecoded), `contact.jpg`, `safe.jpg` (platform safe-zone overlay),
`scenes.jpg` (one labeled frame per scene), `phone.jpg` (frames at phone size: can you read it?),
`phone_mute.jpg` (standardized muted phone-width strip), `pace.json` + optional `pace_strip.jpg`
(weak-second / motion-energy windows), `review.md` and `review.json`.

Automatic checks: resolution/fps/duration vs preset; loudness (integrated LUFS + true peak); black frames;
dead air; frozen stretches and frozen endings; photosensitive flashes (WCAG 2.3.1 heuristic: at most 3 per
second); scene timing vs job.json (each scene long enough to read); **decoded export** (PTS monotonicity,
decoded frame count vs packets, seeking sanity); **title persistence** (frame 0 vs frame 1; catches 1-frame
title flashes); **muted phone-width** artifact; **pace / weak-second** windows (flags ≥2 s dead stretches).

Standalone pace pass (same analyzer):

    python3 scripts/pace_review.py out/x-9x16.mp4 --out out/_review/pace.json --strip out/_review/pace_strip.jpg
    # or: python3 scripts/review.py pace out/x-9x16.mp4 --out pace.json

The agent must also look at the images: clipped or overflowing text, literal `*`, overlaps (captions vs UI),
blank scenes, logo legibility, text inside safe zones, spelling of names and numbers, end-card truncation,
muted phone-width clarity, intentional vs accidental quiet windows, and credits present.

## Deterministic look match (optional)

For pieces with an approved style frame, run `scripts/compare_look.py` to check that rendered frames stay inside
the luma, saturation, and hue band of the picked look. This catches drift: shots rendered darker, greyer, or in
another color cast. It does not judge composition or taste.

```bash
python3 scripts/compare_look.py --style styleframes/picked.png out/frames/*.png \
    [--luma-band 20] [--saturation-band 0.08] [--hue-shift 20] [--json report.json]
```

Exit code 0 = all frames pass, 1 = one or more fail, 2 = cannot read. Default bands: luma ±20 (0-255),
saturation ±0.08 (0-1), hue shift ≤20°. Adjust thresholds when the style is intentionally varied (e.g., day/night).

## Motion audit (static, before the first draft render)

Read the composition source before you spend a render on it. No render, no network, no browser.

```bash
python3 scripts/review.py audit path/to/comp [--json audit.json]   # a folder or one file
```

It reads `.html`, `.js`, `.ts(x)`, `.jsx` and `.css` under the folder, skipping `node_modules`, build output and `*.min.*` vendored bundles. Comments are ignored.

| Level | Rule | Why |
|---|---|---|
| FAIL | `random` — `Math.random()`, `getRandomValues()` | A seek to the same time paints different pixels |
| FAIL | `clock` — `Date.now()`, `new Date()`, `performance.now()` | Wall-clock time is not timeline time |
| FAIL | `timer` — `setTimeout`, `setInterval`, `requestAnimationFrame` | Motion outside the paused timeline or the frame |
| FAIL | `css-motion` — `@keyframes`, `animation:`, `transition:` (`none` is fine) | Not seekable; Remotion does not render it |
| WARN | `will-change` | Soft scaled glyphs; it has broken seek determinism |
| WARN | `layout-tween` — a `.to/.from/.fromTo` on width, height, top, left, margin or padding | Layout work every frame; move with x, y, scale or clip-path |
| WARN | `linear-move` — an entrance or exit (position plus opacity) on `ease: "none"` | Entrances ease out, exits ease in (`motion-design.md`). A cut-to-cut drift with no fade is not flagged |

- **Worst level wins** per file and for the run. Exit 1 on any FAIL, else 0. Clean files collapse to one PASS line, so a long report means real findings.
- **Each finding** names the rule, the file and line, what is wrong, and the fix.
- **Intended exceptions** (the one-shape morph in `templates.md` tweens width and height) get `audit-ok` and a reason on that line. Never mark a FAIL `audit-ok` to get a render out.
- **Limits:** text patterns, not a parser. It misses motion built from strings or spread across helper files it cannot follow, and it does not judge taste, timing or overshoot. HyperFrames `lint` and `check` still run; the stills and scores still decide.

*Source: the audit shape — one level per animation with the worst one winning, a concrete fix per finding, and no padding when a file is clean — after motiondivision/ai-kit (MIT, github.com/motiondivision/ai-kit @1e42494), `plugins/motion/agents/motion-reviewer.md`. Its scoring method is a paid server resource and was not used. The rules are Reelsmith's own engine rules (`hyperframes.md`, `motion-design.md`). Tests: `scripts/test_motion_audit.py`.*

## Kinetic type, before the full render
For client sizzle and hand-authored kinetic pieces, pull stills at the BRIEF frame numbers (`storyboard.md`)
**before** you trust playback. HyperFrames and OpenMotion: `$HF snapshot --at` (each with its own pinned CLI). Remotion: `npx remotion still --frame=N`.
Then look at `contact.jpg` and `phone.jpg`. `review.md` includes a 1–10 table: hook, phone, motion,
variety, brand, sound. Score it as a fresh reviewer, from the stills, not from memory of the comp.
Fix the three worst scores and re-check until each is 8 or higher. Rules and
banned defaults: `motion-design.md`. Gate: `brand-qa.md`. The table does not change `review.py` pass/fail. The 1–5 rubric below
stays for every job. Template cuts can leave the kinetic table blank.

## Sound on the cut

For a designed hit, score sound from the cue sheet. Check the sync tap, the bed-relative level, and the density (`music.md`, Measured SFX check). `review.py` still measures integrated LUFS and true peak on the encoded file. Fix the first failed row before you re-render the film. This check is separate from the visual critic below and from the SageCut ladder.

## Independent critic

When a prior report exists, the fresh reviewer marks each finding FIXED, PARTLY, or STILL PRESENT and adds one ledger row. Prompts, the stop rule, and the client checks that follow a clear score are in `brand-qa.md`. SageCut stays off. Do not require `SAGE_API_KEY`. Do not install a critic tool.

## Optional SageCut (off)

Not this gate. The measurement ladder, `gate --no-sage` (local measurements, zero API), and the hold on Sage and Opus spend are in `brand-qa.md`. SageCut 0.3 does not support camera footage. Client sizzle and live footage stay on the BRIEF stills and `review.py`. Do not require `SAGE_API_KEY`. Do not install the plugin.

## One-frame pop scan

A **pop** is a single anomalous frame — a swap, reset, or flash that the viewer sees but cannot name. Most pops are rendering errors or poorly timed cuts, not intentional hits.

**How to find them:**
Frame `i` is a pop when it differs strongly from BOTH frame `i-1` and frame `i+1` (large mean absolute pixel difference), while frames `i-1` and `i+1` are similar to each other (small difference). This naturally ignores real cuts (where the change persists) and held frames (where nothing changes).

Check flagged frames manually: a hit you meant (a bolt, a key press, a beat-synced impact) has sound on that frame and is documented on the storyboard. Keep those. Fix the rest before anyone watches the cut.

**Method (implemented in `review.py`):**
For each frame `i`, measure how much it differs from frame `i-1` and from frame `i+1`. Also measure how much frames `i-1` and `i+1` differ from each other. Flag frame `i` as a pop if both of its changes exceed a threshold while its neighbors' difference is small relative to those changes (less than 1/4 of the average pop change).

*Source: James Dimachkie/video-decompiler (MIT, github.com/JimGHTB12/video-decompiler @57a7525)*

## Cut list and clicks at cuts

`review.py check` writes `cuts.json` and two rows. Neither is a FAIL.

- **Cut list (INFO).** Every place the picture jumps, classified: `cut` (a new shot), `flash` (the picture comes back within four frames: a white flash or a one-frame hit), `fast` (a whip or a fast camera move inside one shot: the frame before, zoomed or shifted, nearly gives the frame after) or `transition` (a change spread over more than three frames: dissolve, wipe, flash-fade). It catches punch-ins that ffmpeg's scene score misses. Use the count as cuts per minute in a take-apart dossier (`storyboard.md`), and as a check that your film has the cuts the storyboard names and no others.
- **Clicks at cuts (WARN).** At each `cut`, a hard audio edit leaves one sample-to-sample jump far larger than the jumps in the 2 ms around it. A drum hit on the beat rises over several milliseconds and is not flagged. Fix: a ~30 ms audio fade on each side of the edit (`afade=t=in:st=0:d=0.03`, `afade=t=out:st=<dur−0.03>:d=0.03` per segment), then check again.

**Limitations:** These are heuristics, not certifications. The cut detector may misclassify dissolves as cuts, miss cuts during very dark or bright sequences, or flag intentional motion as false cuts. The click detector may miss pops in dense mixes or flag legitimate transients. Always review the output; passing these checks does not guarantee the film has no defects. Use `contact.jpg` and frame strips for final verification.

`detect_pops` stays the one-frame check. The cut list answers a different question: where the shots change, and whether that change is a cut at all.

## Reading time per text block

Plan with rule 8 in `motion-design.md`. Check the built comp per block of on-screen text: time it from the first frame the whole block is inside the frame, and count only that first unbroken stretch. It passes at (characters ÷ 15) + 1.5 s, and never under 1.5 s; for Chinese, Japanese or Korean, count 4.5 characters per second. A block that never fully enters the frame never passes. New words under the same block restart the clock. A typewriter line is timed as the full line. Text nobody is meant to read in full (signage in a fly-through, fine print on the end card) is marked as a pass-by and not timed; anything the film needs read is never marked. Burned-in captions follow their own timing (`captions.md`).

For **kinetic type and viral-teaser hooks** before render, also run the beat-grid reading-time guard (glance ~0.22 s/word + WPM ceiling; spoken lines ~2.6 wps):

```bash
python3 scripts/review.py reading-check cues.json [--bpm 120] [--wpm 240] [--json]
# or: python3 scripts/kinetic_beat.py reading-check cues.json --bpm 120
```

`cues.json` is a list of `{id, text, at, hold|out|window, in?}` (times in beats when `--bpm` is set). Exit 1 when any cue is unreadably fast. Preset list: `kinetic_beat.py list`. See `kinetic-type.md`.

*Source: the reading-time rule after lemomo-ai/lemo-opuscar (MIT, Copyright (c) 2026 Lemomo (LemoLab), github.com/lemomo-ai/lemo-opuscar @00a7f9e), `core/render/readcheck.mjs`. Beat-grid glance rule after altairyash/kinetype (MIT). Our words; no code copied. lemo-opuscar docs (CC BY-NC 4.0) were not used.*

## Caption vs silence (Shorts / Reels preflight)

Cross-check a burned or sidecar `.srt` against FFmpeg `silencedetect` so captions do not sit over dead air. Findings are **review warnings**, not automatic FAILs — listen before uploading (music beds and deliberate pauses fool the detector).

```bash
python3 scripts/review.py caption-silence out/x-9x16.mp4 out/x.srt \
    --report out/_review/caption_silence.html [--include-captions] [--compact-json]
# or: python3 scripts/caption_silence_qa.py VIDEO captions.srt --report review.html
```

Writes an offline self-contained `review.html` timeline (cue row + silence row; optional local MP4 picker; no media embedded). Caption text is redacted unless `--include-captions`.

*Source: ab069/shorts-upload-checker (MIT). Concepts restated; upstream not vendored. See `THIRD_PARTY_NOTICES.md`.*

## Broadcast levels + SSIM/PSNR changed-span QA

```bash
python3 scripts/review.py levels out/x-9x16.mp4 --standard bt709|ebu-r103 [--tolerance 1.0] [--compact-json]
python3 scripts/review.py compare out/graded.mp4 out/ref.mp4 [--expect-changed 1.0-2.5] [--ssim-warn 0.98]
# or: python3 scripts/clip_cut_qa.py levels|compare …
```

`levels` samples `signalstats` for luma/chroma excursions outside BT.709 or EBU R 103. `compare` reports mean/worst SSIM and mean PSNR (`null` when ffmpeg reports infinite PSNR on identical pictures — JSON stays RFC-8259). With `--expect-changed START-END` it requires a localized SSIM dip inside each named `[start, end)` span (a change outside the span does not count).

*Source: kajisho5/ffmpeg-skill (MIT). Concepts restated; upstream not vendored.*

## Self-eval at every cut

Before anyone sees a cut made from footage, pull a strip of frames ±1.5 s around each `cut` in `cuts.json` (`ffmpeg -ss <t−1.5> -t 3 … tile`), plus the first 2 s, the last 2 s, and two or three mid-points. Look for: a jump or flash at the cut, a caption hidden under an overlay or cut mid-word, an overlay showing the wrong frames, and grade drift between neighbours. Read consecutive frames wherever something enters, leaves, or changes; a sheet sampled once a second misses 1–3-frame timing.

Fix, re-render, re-check. Stop after three self-eval passes. Whatever still fails goes to the user as a named list, not into a fourth loop.

*Sources: cut classification after heygen-com/hyperframes (Apache-2.0, github.com/heygen-com/hyperframes @d317abc), `packages/cli/src/measure/cuts.ts`, re-implemented in Python. Cut-boundary self-eval, the 30 ms fade, and the three-pass cap after browser-use/video-use (MIT, Copyright (c) 2026 Browser Use, github.com/browser-use/video-use @43cfc56), `SKILL.md`. See `THIRD_PARTY_NOTICES.md`.*

## Edit log (memory across sessions)

Every film folder keeps `EDIT_LOG.md`. At the start of a session, read it and say the last session in one sentence before you ask whether to carry on. At the end, append one section:

```markdown
## Session N · YYYY-MM-DD
**Strategy:** one paragraph: the approach this session.
**Decisions:** takes, cuts, grade, music, type, and why. Include what the user approved or turned down, in their words.
**Reasoning:** one line for each decision that is not obvious.
**Locked:** what must not change without asking (approved script, picture lock, LUFS target, disclosure text).
**Outstanding:** what is deferred, and what is waiting on whom.
```

Never re-transcribe or re-voice a source the log says is cached and unchanged. A decision the user turned down stays turned down in later sessions unless they reopen it. The log holds no keys, prices, or private paths that would not belong in the film folder.

*Source: the `project.md` memory pattern in browser-use/video-use (MIT, Copyright (c) 2026 Browser Use, github.com/browser-use/video-use @43cfc56), `SKILL.md`, adapted: we add **Locked** and the turned-down rule.*

## Generated clips: every clip, on arrival

Before a generated clip is used anywhere, a fresh reviewer (not the agent that prompted it) checks the **raw** file. Never send a graded or finished clip for approval: reviewers judge identity and action on the model's output.

1. **Hash and probe.** Recompute sha256 and compare it with the generation receipt. `ffprobe`: resolution, aspect (a 1344x768 file is not 16:9), fps, codec, duration against the plan, and a full decode (`ffmpeg -v error -i clip.mp4 -f null -`).
2. **Audible track.** An audio stream is present only if one was expected. A stream can exist and still be silent: check it with `volumedetect` (mean near −90 dB is no audio).
3. **Five frames:** 0, 25, 50, 75 and 100% of the clip. Look at faces, hands, fingers and feet. Reject a warp; do not average it away.
4. **Identity at the last frame,** compared with the approved keyframe or sheet, not with the first frame. Drift compounds over a clip (eye colour, freckles, style).
5. **Mouths on silent shots.** Only the singer's mouth moves. Tile face crops at about 1.5 fps and confirm closed mouths on every non-singing character.
6. **Separate verdicts,** not one: technical, identity, required action, mouths, hands and contact, camera, continuity (no invented text or props), skin and style, motion. One failure fails the clip for that purpose. Unverified is a verdict, not a pass.

Write the verdict to a `review.json` keyed by the clip's sha256. A new file, a re-encode, or a trim is a new hash and needs a new verdict.

## Review before the stitch

Assembly starts only from reviewed, selected clips: one take per shot, each pick's sha256 matching its file, and the creator's words recorded (a rejected take needs a recorded override).

- **The song master is the only audio.** Every clip's own audio is discarded. Graphics engines render silent or as alpha, and the master is muxed last.
- **The cut plan runs on the song clock:** shot, source, source in/out, record in/out, transition. It covers 0 to the master's length with no gap and no overlap.
- **Every non-cut join has a one-line story reason** (`transitions.md`, Generated clips).
- **Coverage gaps are still-holds of the shot's approved opening frame, flagged.** Name the output an animatic until every shot has a clip. A clip shorter than its slot is reported as a shortfall, not silently looped.

## After every assembly

Run `review.py check` on every assembly, graded or not, then these stitch checks on the graded cut:
- A frame either side of every cut: no same-size cut on the same face. `ffmpeg -i cut.mp4 -vf scdet=t=8 -an -f null -` lists cut times; compare them with the cut plan (a missing cut hides a soft blend).
- Identity at each cut: the outgoing last frame and the incoming first frame against the approved keyframes.
- Flicker across joins: frame-to-frame luma (`signalstats` YDIF). Measure before reaching for `deflicker` (`finishing-look.md`).
- `blackdetect=d=0.04:pix_th=0.12` reports only the planned fades.
- Audio: one stream, starting at 0, the master's length, matching the master. Pops only matter where audio was spliced (a teaser, a cutdown); those get 30 ms fades (`helpers.md`). A continuous master needs none.

## Loudness on a music delivery

A mastered song is not a reel. Measure and report its loudness; do not normalize it to −14 LUFS by default. The master stays as supplied unless the creator says otherwise. `review.py` will show a loudness WARN against the preset target; report it, do not fix it. `export.py run` and `export.py loudnorm` normalize every output, so on a music delivery use them only for a separate platform-loudness copy the creator asked for. The master delivery is the finished picture with the untouched master muxed in (`helpers.md`). If the creator asks for normalization, use two-pass `loudnorm` with `linear=true`. If pass 2 reports `normalization_type: dynamic`, it compressed the song: stop and say so.

## Approve
Send the user `preview.mp4` or the sheets plus `review.md`. Only when they say yes:
    review.py approve out/_review --by "user in chat"
    review.py status out/_review      # exit 0 only when approved
`export.py run` and `youtube_prep.py` refuse to run without an approved review. `--unreviewed` exists for internal
tests only.

## Iterate cheaply
VO is cached by text hash, so visual edits never re-voice. Fix -> `--draft` render -> `review.py check` again.
Re-approve after any change to the final cut.
