---
description: Load after client-sizzle.md for taste numbers (timing, easing, choreography), motion grammar, ambient idle, bans, camera words, and the one spectacle. Recipe ids live in kinetic-type.md. Seams live in transitions.md. Cues live in music.md.
---

# Motion design rules

Distilled from the HyperFrames motion guide, classic animation principles, and platform best practices.
The templates already follow these rules. Custom work starts here. Client sizzle and showreel kinetic type add the stricter section below.

1. **Nothing fully stops.** Every hold has slow drift (scale 1.00 -> 1.03, background parallax). A frozen last
   second reads as a bug; end on motion or a deliberate logo settle.
2. **The camera is an actor.** Push in to focus attention (screenshots: zoom 1.4-2.0x onto the target), pull out to
   reveal. One move per idea, eased (`power2.inOut`/`power3.out`).
3. **Overlap.** Stagger entrances (60-90 ms per word or item); the next element starts before the last one lands.
4. **Overshoot, then settle.** Templates may use a small `back.out(1.4)` on short labels and numbers; not on body text. Client sizzle and big kinetic type do not overshoot display words or logo lockups — see Showreel kinetic type.
5. **Depth.** Foreground type, a mid-ground card, a soft blurred background. A short blur on an exit is a transition. Readable type stays sharp (no filter or `will-change` on glyphs the camera scales).
6. **Pace by genre.**
   | Genre | Seconds per idea | Cut on |
   |---|---|---|
   | Sizzle / teaser | 1.5-3 | every beat or bar |
   | Promo / launch | 2-4 | bars |
   | Explainer / how-to | 4-8 (VO-led) | sentences |
   | Kiosk loop / slides | 5-8 | slide change |
7. **Hook in the first 1-3 s:** motion + the strongest words. Logo and CTA last, held at least 2 s.
8. **Readability:** about 0.3 s per word plus 1 s; 2-6 words per kinetic card; one idea per screen.
9. **Consistency:** one ease family, one transition style per piece, from `brand.motion.energy`
   (low = fades/slides, medium = slides + scale, high = whip, blur, slam).
10. **Vertical:** larger type (about 1.3x), centered, inside the safe area (keep clear of the top 13% and bottom
    32% in Reels/TikTok UI); captions above the UI band; never put key content behind the like/comment rail.
11. **Beat sync:** cut on downbeats, hit accents on the beat; transitions are half a beat long. Music starts at its
    first downbeat (`beats.py grid`).
12. **Flash-safe:** no more than 3 flashes per second; animate scale, blur and opacity instead of luminance flips.
13. **Engine rules:** animate only transforms and opacity (GPU-cheap, deterministic); seekable timelines only (no
    random values, timers or CSS animations).

Parameterized templates keep rules 1–13. Client sizzle and hand-authored kinetic pieces follow the stricter section below. Do not retrofit a template to this section unless the job asks for a showreel-grade type pass.

## Showreel kinetic type

Production-house density for awards, partner, and client sizzles, and for custom kinetic pieces. Named recipes: `kinetic-type.md`. Seams: `transitions.md`. Operational checklist: `client-sizzle.md`. Gate: `brand-qa.md`. The quality bar on an awards sizzle is dense real footage plus this type — see the comparison bar in `client-sizzle.md`. We are not there until the contact-sheet scores say so.

Public sources, rewritten here: [Movez — motion studio with Opus 5.5](https://x.com/0xMovez/status/2104216919033192746) and the free [MotionVideo gallery](https://motionvideo.xyz/) (browse public prompts only). Do not buy, copy, or redistribute the MotionVideo paid skill pack. Render stays HyperFrames or Remotion. There is no third `seek(t)` browser pipeline in this repo.

### Time is the only input
Every frame is a pure function of time. Seeking to `t` twice paints the same pixels.
- **HyperFrames:** one `gsap.timeline({paused:true})` on `window.__timelines["main"]`. No CSS transitions, `setTimeout`, `requestAnimationFrame`, or `Math.random()` in the composition. `fromTo` with explicit end states so a cold seek is correct (`hyperframes.md`).
- **Remotion:** `useCurrentFrame()` plus `interpolate` / `spring`. CSS animations do not render (`remotion.md`).
- When a note says `seek(t)`, map it onto that paused timeline or that frame number. Do not add a Playwright frame-dump renderer.

### Weight (closed-form springs)
A fixed ease from A to B feels cheap. Showreel motion has mass: it accelerates and settles. Overshoot is a hair on UI, and none on big type.
- **UI chrome** (buttons, cursors, tab indicators, small labels): underdamped spring, barely visible overshoot. GSAP: `back.out(1.15)` at most. Remotion: `spring({ frame, fps, config: { damping: 14, mass: 0.7, stiffness: 160 } })`.
- **Display type, logo lockups, big numbers:** no overshoot. GSAP: `power3.out` or `expo.out`. Remotion: `spring({ frame, fps, config: { damping: 200, mass: 1, stiffness: 80, overshootClamping: true } })`. Named presets (snappy headline, elegant editorial, heavy logo): `kinetic-type.md`.
- Stiffer reads snappy (UI). Heavier reads expensive (type, lockups). Do not put a playful bounce on words.
- A value that changes target more than once (cursor x, container width) is the sum of one spring per change, each starting at its own time. Frame N must not depend on having simulated frames 0..N−1.

Paste into a HyperFrames composition when a single ease cannot retarget. Do not add a package.

```js
// 0 at t<=0, settles at 1. UI: spring01(t, 180, 22). Display type: spring01(t, 64, 16) (critical, no overshoot).
function spring01(t, stiffness, damping) {
  if (t <= 0) return 0;
  const w0 = Math.sqrt(stiffness);
  const z = damping / (2 * w0);
  if (z < 1) {
    const wd = w0 * Math.sqrt(1 - z * z);
    return 1 - Math.exp(-z * w0 * t) * (Math.cos(wd * t) + (z * w0 / wd) * Math.sin(wd * t));
  }
  return 1 - Math.exp(-w0 * t) * (1 + w0 * t);
}
// Retarget: start + sum of (next - prev) * spring01(t - tChange, stiffness, damping)
```

### Faces, accent, pace
Timing, stagger, and recipe ids are in `kinetic-type.md`. Do not restate them in the prompt.
- One display face (`brand.fonts.heading`), one UI face (`brand.fonts.body`; `mono` only for code or figures), one accent (`colors.accent`, else `colors.primary`).
- Lock static type before motion: display line-height ~1.05–1.15, tracking from the brand font (typically −1% to −3%).
- Accent color only on the speech-locked or beat-locked word. The rest of the line stays high-contrast `fg` on `bg`.
- Hits and cuts land on the `beats.py` grid. Music is the supplied track, a credited bed, or `beats.py synth`. Do not block the job on synthesized SFX. Loudness stays about −14 LUFS, at most −1 dBTP.

### Banned defaults
Fail the shot on a client or custom kinetic piece:
- Centered title on a gradient (vertical safe-zone placement from rule 10 is fine; the ban is the gradient title card)
- Everything fading in
- Corner labels, timecode bugs, or frame borders the brief did not ask for
- Glow, bloom, or gradient fills on UI chrome
- Generic particle bursts
- Blurry scaled text (`will-change`, CSS filters, or a raster scale on the glyphs; push in on a real screenshot instead of scaling the type)
- Invented product UI

A template may still fall back to a branded gradient when media is missing (`templates.md`). That fallback is not a client-sizzle shot.

### Product and UI films
Use real screenshots, the real logo, and the brand colors. Crop and move the real interface. List the assets before animating. Never redraw buttons, dashboards, or marks from imagination. Paid image or video generation does not fill a missing UI (`ai-generation.md`). A product beat sits in a device frame and cuts on `b(n)` (`templates.md` house launch recipes). Cues share that clock (`music.md`).

A physical device, drawn in code, is optional and only when the storyboard names it. Notes for that beat (seekable pose, screens, light) are in `remotion.md`. They do not add a Three.js package, and they do not add a third renderer. Client sizzle stays real selects plus kinetic type, HyperFrames skills on.

### Which renderer
| Prefer | When |
|---|---|
| **HyperFrames + GSAP** | Client sizzle default: custom kinetic, overlays, logo grids, page-like comps. Skills on. |
| **Remotion** | Speech-locked kinetic type, a series, or a data-driven plan in the shipped kit. Word timings and `spring()`. |
| **Neither a raw browser `seek(t)` loop** | Reelsmith does not ship a third renderer. |

A logo grid is a field of real marks at even optical size. `poster-grid` is a separate optional type grid in `kinetic-type.md`. Body and headline lines stay `mask-reveal-up`.

### Critique before the full render
Before a delivery render, and before a client draft leaves the box:
1. Draft or stills at each beat. HyperFrames: `$HF snapshot --at …`. Remotion: `npx remotion still` at those frames. Then `review.py check` so `contact.jpg` and `phone.jpg` exist.
2. Look at the sheets. Automatic checks do not judge type.
3. Score 1–10 as a fresh reviewer, from the stills: **hook** (first 2 s; frame 0 is already a finished composition), **phone** (readable on `phone.jpg`), **motion** (weight, no dead frames), **variety** (a new event every 2–4 s), **brand** (real logo, colors, type; none of the banned defaults), **sound** (on the beat grid, `music.md`).
4. Fix the three worst scores. Repeat until each is 8 or higher, then render full quality. The author of the comp does not grade it. A later pass marks each prior finding FIXED, PARTLY, or STILL PRESENT (`brand-qa.md`).
5. Hunt overlaps during swaps, slides with no ease, blurry type, and a pop at a loop seam.

`review.py` prints this table into `review.md`. It does not change pass/fail. The generic 1–5 rubric in that file stays for every job.

### When a score is low

Diagnose a symptom before you add motion. Each fix still obeys the house caps below (0% overshoot on display type, logos and numbers).

| Symptom | Usual cause | Fix |
|---|---|---|
| Robotic | Linear moves, equal durations, everything starting together | Directional eases; start offsets of 50–150 ms; a small arc on long travel (Choreography) |
| Slow | Durations over the element budget, too much wind-up, a long settle | Back to the duration table; wind-up 10% or none; a firmer spring (Springs by feel) |
| Jarring | No settle, a big move with no wind-up | Add 50–100 ms of settle; 100–200 ms wind-up on large moves only |
| Cheap or flat | Only the primary moves; opacity carries a state change on its own | Add a secondary and an ambient layer; pair opacity with position or scale |
| Busy | Several heroes, big ambient, no gap between ideas | One hero per moment; ambient under a fifth of the primary; 100–200 ms of settled read |
| No identity | Default eases, one duration for everything | One signature curve and the energy palette (Taste layer) |
| Inconsistent | Same kind of element, different ease, duration or entry side | One rule per element type; one entry origin |

A fix that only makes the motion bigger is usually wrong. Re-score from new stills after the change.

## Premium motion (HyperFrames eight)

Source: [HyperFrames motion](https://hyperframes.heygen.com/prompting/motion). Rules 1–3 and 7 already sit in the numbered list above (idle, camera, overlap, pace). These are the ones that change a client cut:

1. **Ambient idle.** A hold is not a freeze. Write “settles into a 1–2% breathing scale or a slow drift.” A frozen last second fails review. The one named breather (`storyboard.md`) stays quieter than the rest; it still does not end as identical frames.
2. **Camera.** One move per shot (push, pan, parallax). It does not decay to a dead stop at the cut. Words: [vocabulary](https://hyperframes.heygen.com/prompting/vocabulary) — slow push-in is 4–8% scale, whip is a fast slide into the next frame, parallax is layers at different rates.
3. **Overlap.** The next element starts while the last is still settling. Offset shorter than the move. Delay supports, never the focal.
4. **One claim per move.** Combine properties only when they say the same thing (rise + fade = arriving). Do not also rotate, scale, and blur that same object.
5. **Overshoot on transforms only.** A physical flap or a small UI control may pass its target. A number, a display word, and a logo lockup do not. Follow-through (shadow, housing) lands a frame later.
6. **Depth.** Far plane slower, subject at full rate, one foreground element faster and allowed to cross in front. A second blurred ornament is clutter.
7. **Genre pace.** Showreel ideas land in about 1.5–4 s. Hard cuts, not a dissolve between every idea (`transitions.md`).
8. **Handmade stays seeded.** Paper, curtain, or a stepped hold uses one seed at the start (mulberry32 or a fixed frame index). `Math.random()` is banned. Glitch is not a default.

## Retiming and holds on generated footage

Generated clips are approved as delivered. Retiming or moving them changes what was approved, so these limits apply to every AI clip. Recipes with filter strings are in `helpers.md`.

- **Speed-up (`setpts`) only on a non-face crop** (hands, an object, a landscape). A speed-up drops frames and invents none; 1.25x on a hand reads slightly hurried, not wrong. A punch-in crop for it is a reframe, so it needs the creator's yes.
- **Never slow a face with `minterpolate` or the `framerate` blend.** Motion-compensated interpolation invents face pixels (softened curls and jaw in testing) and dropped the tail: 45 frames, not 48, for 1 s at 0.5x, at about 5 s of compute per second of 1080p. The blend ghosts instead. Count frames after any retime.
- **Never retime, loop, or freeze to fill a slot** in a final cut. Ask for a longer take or recut.
- **Still-hold push-in:** 4–8% over the hold (slow push-in, above). Upscale 2x with lanczos before `zoompan`, which rounds its crop to whole pixels and steps: measured frame-to-frame luma change 0.01–7.4 without the upscale, 0.85–3.6 with it. A hold is a flagged placeholder (animatic or gap), never a stand-in for a face clip in the final.
- **Do not stabilise a locked or slow-drift generated shot.** Stabilising crops and rescales the approved framing and can turn model micro-wobble into a warping background. Fix a shaky clip in generation.

## Density contract and one spectacle


From the shared preamble on [HyperFrames examples](https://hyperframes.heygen.com/prompting/examples). State it once on a client sizzle, then name **one** spectacle beat. An unnamed burst gets dropped.

- One focal element at display scale. Supports enter on their own cues.
- Chrome only when the brief asks. Corner labels and frame borders stay banned.
- Entrances overlap. Overshoot stays on transforms, not on type or figures.
- End on ambient idle, not a frozen frame.
- **Spectacle:** one exaggerated moment, written on the storyboard (which shot, what happens, when it settles). Everything else stays restrained. On this lane the spectacle is a real select or a real number, not confetti and not a generated burst.

## Composition & Visual Focus

Applies to every cut, alongside the storytelling gate. Review it on stills at phone width, especially 9:16.

- **Reduce dead space.** Use tighter, bolder framing and fill the canvas intentionally. No empty vertical voids and no awkward gaps between elements, especially on 9:16 mobile frames. Scale up the lead element, tighten the spacing rhythm, or re-stack the layout instead of leaving the frame half empty. Platform safe zones still win (`platform-specs.md`).
- **Sharper focus.** One clear focal point and one clear message per beat. Tighten visual hierarchy (scale, weight, contrast, position) so the eye knows immediately where to look. If two elements compete for first read, demote or remove one.
- **Cut distractions, keep the cool factor.** Strip competing micro-elements, noisy secondary chrome, and busy background clutter that pull attention away from the story. Keep the tactile, high-craft motion, kinetic typography, and beat-locked energy that make the piece feel next-level: simplify what competes, not the craft that carries the beat.

## Easing and camera words

Say the word; use the ease. Source: [vocabulary](https://hyperframes.heygen.com/prompting/vocabulary). Display type still does not use bouncy or springy.

| Say | GSAP | Use on |
|---|---|---|
| smooth | `power2.out` | UI, ordinary continues |
| snappy | `power4.out` | Short headlines (`snappy-headline`) |
| dramatic | `expo.out` | A reveal that should arrive fast and glide |
| dreamy | `sine.inOut` | Calm camera only |
| bouncy / springy | `back.out` / `elastic.out` | Small UI only. Not display type, not numbers |

iart reveal curve, when you need a cubic-bezier instead of a named GSAP ease: `cubic-bezier(0.16, 1, 0.3, 1)`. Timing shorthand: fast ~0.2 s, medium ~0.4 s, slow ~0.6 s.

| Camera word | Build |
|---|---|
| slow push-in | 4–8% scale, gentle ease, through the hold |
| pull back | scale down as the next element enters |
| pan across | translate the scene layer |
| whip to | fast slide into the next frame; blur only the whip, not the type |
| parallax | two or three layers, different rates |
| crane | vertical drift |

Drone orbit, extruded type, and glitch are not the client default.

### Story-short camera (measured numbers)

For narrated story shorts and explainers built as a world (2D cards in a 3D or layered scene), these numbers come from a measured reference set. Client sizzle keeps its own seam rules (`transitions.md`).

- **Cut on big jumps, glide the rest.** A change of place or time is a hard cut. Anything else is a smootherstep glide of 18–40 frames at 30 fps, peaking at about 25 px per frame at 720p.
- **Every hold creeps.** A measured reference set used push-ins of 0.015–0.035% scale per frame (0.45–1.05% per second at 30 fps), up to 0.06% per frame on a punch word. These are starting points from one style, not universal defaults. A span of 12 frames or more with no motion reads as a freeze in QA.
- **No hand-held float.** Impact shakes flip sign every frame and decay to zero over about 7 frames.
- **Rolls stay small.** 4–5° at most, on an emotional beat.
- **Reactions lead the word.** A visual reaction lands 0–3 frames before the word that causes it (word times from `captions.md`).
- **Depth of field on about a third of screen time.** Close-ups and mid shots blur the background (about 10–16 px at 1080 wide, focus on the eyes); establishing and wide shots stay sharp.
- **A foreground frame in about a third of shots.** It must be recognisable. A foreground prop cut by the frame edge reads as a blob: make it readable or remove it.
- **Pixel sizes scale with output height.** Every blur radius, line width and shake amplitude is written at 1920 high and multiplied by `height / 1920`, so stills at half size and the 2K final match.
- **Grain off by default.** At a few percent it multiplied a 2K file about 4× and turns to mush after platform re-encode.

*Source: mromidev/claude-animated-shorts (MIT, Copyright (c) 2026 Mr omi, github.com/mromidev/claude-animated-shorts @e3b817b), `SKILL.md` (Look targets, Final look values, Gotchas). Numbers restated in our words; no code taken.*

## Taste layer

Numbers an agent can apply. Sources are cited under Scout notes. Do not install those repos. House springs in `kinetic-type.md` still win on display type, logos, and numbers: **0% overshoot**. UI chrome may use the small spring already in Showreel kinetic type (`back.out(1.15)` at most). Squash, elastic, and bounce are not a client-sizzle entrance.

Name the feeling before the ease (`brand.motion.energy`, or `voice.tone` from `brand-kit.md`). Map energy to a base duration, then scale:

| Energy | Base | Quick (×0.5) | Slow (×1.5) | Dramatic (×2) |
|---|---|---|---|---|
| Low (premium, calm) | 500 ms | 250 ms | 750 ms | 1000 ms |
| Medium (most client sizzles) | 300 ms | 150 ms | 450 ms | 600 ms |
| High (launch sting) | 180 ms | 90 ms | 270 ms | 360 ms |

Element caps, then multiply by distance (50 px ×0.8, 100 px ×1.0, 200 px ×1.3, 300 px ×1.5, full frame ×1.8–2.0). A type reveal still caps near 800 ms (`kinetic-type.md`). Exit duration is 65–75% of the entrance. Entrance eases out. Exit eases in. A move that stays on screen eases in-out. Ambient loops use `sine.inOut`. Linear is for rotation, progress, and timers, not for position.

**Signature curve.** Most moves in one film share one curve, so the motion reads as a voice: calm or premium `cubic-bezier(0.4, 0, 0.2, 1)`, product or corporate `cubic-bezier(0.2, 0, 0, 1)`, energetic `expo.out`. Borrow a second voice for one moment at most (a success state, the spectacle). A playful bounce stays on UI chrome. The named type presets in `kinetic-type.md` still win on display lines, logos and numbers. A cut-to-cut drift or Ken Burns may stay linear: it has no visible start or end.

| Element | Duration | Ease |
|---|---|---|
| Cursor press, toggle | 80–180 ms | snappy UI; tiny overshoot allowed |
| Icon, chip, badge | 150–250 ms | `power2.out` |
| Card | 200–350 ms | `power2.out` / `power3.out` |
| Panel | 300–400 ms | `power3.out` |
| Display line, default | ~700 ms | `elegant-editorial` |
| Short hook word | ~400 ms | `snappy-headline` |
| Logo lockup | ~950 ms | `heavy-logo` |
| Ambient idle | 2–8 s | 1–2% breathing scale |

At 24 fps, quick is 4–6 frames, standard 8–12, deliberate 16–24. At 30 fps multiply those frame counts by 1.25. At 60 fps multiply by 2.5. A hit-stop on an impact is 1–2 frames, then motion returns. The hold after a result is part of the timing, not a bug, as long as the frame is not frozen (ambient idle).

Stagger, same ease family, vary only the start: characters 20–40 ms, lines 60–100 ms, a dramatic cascade 100–200 ms. The whole cascade stays under 500 ms, except `kinetic-center-build`, which is sequential on purpose. Exits stagger in reverse. A shared trigger starts its elements within 50 ms of each other.

### Springs by feel

Say a spring as two numbers: **T**, the time it should look arrived (first within 2% of the target), and how far it may pass the target. Convert for `spring01` above, or for Remotion with `mass: 1` (same physics):

`w0 = A / T`, `stiffness = w0²`, `damping = 2 · ζ · w0`

| Feel | ζ | A | Overshoot | Fully settled (±0.5%) | Use on |
|---|---|---|---|---|---|
| Firm | 1.0 | 5.83 | 0% | about 1.3 × T | Display type, logos, numbers, anything serious |
| Light | 0.85 | 4.19 | 0.6% | about 1.6 × T | Cards, panels, device moves |
| UI cap | 0.7 | 3.11 | 4.6% | about 2.25 × T | Cursor, toggles, chips. The same ceiling as `back.out(1.15)` (4.9%) |

Examples: a light 0.4 s card is stiffness 110, damping 17.8. A firm 0.7 s line is stiffness 70, damping 16.7, close to the house display spring `spring01(t, 64, 16)` (arrives at 0.73 s). Nothing past the UI cap goes in a client cut.

- **Cue off T, not the settle.** Siblings, the next stagger, the `b(n)` hit, and the cut are timed from the arrival time. The tail keeps running under the next event, which is what makes the hand-off feel continuous.
- **Interruptions stay closed-form.** A retarget is the sum rule under `spring01`, never a simulated velocity carried from the previous frame.
- **Product sets the ceiling.** Finance, health, enterprise and premium: firm only. Playful consumer work may use the UI cap on chrome. Display type stays firm everywhere.

*Source: describing a spring by perceived duration and bounce, and timing siblings off the asked duration rather than the settle, after motiondivision/ai-kit (MIT, github.com/motiondivision/ai-kit @1e42494), `plugins/motion/skills/motion/css-spring/index.md` and `best-practices/index.md`. The A constants and the table were computed for this repo from the closed-form spring; no code or text copied.*

### Acted effects (characters and impacts)

An effect with nobody behind it reads as a sticker. When a character hits, throws, or casts:

- **Wind-up** the opposite way to the blow, then a clear pose change on the release frame.
- **Freeze on contact.** Everything stops, effect and characters both. 1–2 frames for a UI hit (above); up to about 0.2 s for a heavy character blow. A small shake may ride on it. Then the target reacts and the character recovers.
- **Held drawings.** Character poses step on 12 fps keys while the body's travel across the floor stays smooth. Do not posterize the camera (`paid-to-free-tools.md`).
- **One-shots end, they do not pop off.** Before its last frame an effect shrinks, dithers out, or falls away.

*Source: after patch-gg/pixelfx (MIT, Copyright (c) 2026 Patch and Hugo Duprez, github.com/patch-gg/pixelfx @5294518) (`skills/pixelfx/SKILL.md`, `src/core/act.js`), whose acting follows rehan-remade/hollow-crown (MIT). Our words. The 244-effect catalog and the Patch Pixel font are not used.*

### Disney micro principles (selected)

Apply these. Skip the rest of any upstream skill tree.

| Principle | Apply | Do not |
|---|---|---|
| Squash and stretch | UI chrome only. Impact 2–4 frames, recovery 4–8. Keep volume (wider means shorter). | Display words, logos, premium holds |
| Anticipation | 100–200 ms, 10–20% of the main move, opposite direction, on a panel or cursor | Moves under 150 ms, and mask reveals of type |
| Staging | One hero. Supports sit at 40–60% opacity and enter 100–200 ms earlier | Blur on glyphs. A second focal |
| Pose to pose | `fromTo` or `spring` from time. Every frame is seekable | Simulating frame 0..N to reach N |
| Follow-through | Child or shadow 50–150 ms behind the parent. Housing lands a frame later | A second ease on the word itself |
| Slow in / slow out | Table above | Linear slides |
| Arcs | Objects and camera: about 5 px of perpendicular offset when energy is low, up to 20 px when energy is high | Glyph paths. `mask-reveal-up` stays on axis |
| Secondary action | 30–50% of the primary amplitude, 50–100 ms later, a different ease (shadow, plate) | A particle burst |
| Timing contrast | A fast hit reads fast because the shot before it was slower. One hold per idea | Uniform duration on every element |
| Exaggeration | The one named spectacle. Premium type stays at 0% | Confetti, glow, a bounce on the lockup |
| Solid drawing | One light direction. Scale and position agree | `will-change` or a filter on scaled type |
| Appeal | Varied timing, no abrupt stop, idle under the hold | Jerky cuts inside a shot, a frozen last second |

### Choreography

Each shot is setup (20–30% of its length), action (30–40%), resolution (30–40%). Inside the shot, leave 100–200 ms of settled read before the next idea. A beat-locked cut can be the punctuation. Do not add a fade to make that gap.

**Inside one move** (a card, a panel, a product turn; not a whole shot), share its length out by phase. Wind-up is the anticipation row in the Disney table; for a character blow it is the wind-up and contact freeze in Acted effects, not a second rule. Reaction is follow-through and secondary action, timed as in that table.

| Move length | Wind-up | Main move | Reaction | Settle |
|---|---|---|---|---|
| Under 200 ms | none | 60–70% | none | 30–40% |
| 200–400 ms | 10–15% | 40–50% | 10–15% | 25–30% |
| 400–800 ms | 15–20% | 30–40% | 15–20% | 20–25% |
| Over 800 ms | about 20% | 30–35% | 15–20% | 25–30% |

Even 50 ms of settle changes how a move lands. A move with no settle reads as cut off.

- One hero. Supports are quieter in distance and ease.
- Elements share an origin. Mixed entry directions read as noise.
- Counter-motion: the background shifts against the hero at 20–30% of the hero's travel.
- Depth speed: foreground 1.0, mid 0.5, background 0.2.
- Travel past about a third of the frame gets an intermediate key or an arc.
- With three or more moving elements, at most a third of them are in transit at once.
- Overshoot budget, after the house rule: premium and display type 0%. UI success 5–10% and still inside `back.out(1.15)`. Celebration overshoot belongs only on the named spectacle.

### Ambient layers (numbers)

Ambient keeps a hold alive (rule 1). It never competes with the primary: keep its total energy under about a fifth of the primary move's, and keep moving ambient elements under 20.

| Layer | Move | Numbers |
|---|---|---|
| Breathing | Scale | 0.98–1.02 over 3–4 s, `sine.inOut`. Over ±5% demands attention |
| Float | y, plus an optional ±2–3° tilt | ±8–12 px at 1080 high, 3.5–5.5 s per cycle. Give each element its own period and phase (0, 30%, 60%) so they never move in step |
| Background shift | Gradient angle or position | ±10–20% or ±15°, 8–20 s per cycle; should not be noticed at a glance |
| Gleam | One soft band across a surface | 1.5–2.5 s per sweep, then 2–5 s of rest; peak about 30% opacity. Not on type or logos |
| Motes | 5–10 dots | 2–5 px, 20–50% opacity, 10–30 px/s, seeded positions |

On a loop, every ambient period must divide the loop length, or the seam pops (a 12 s loop takes 3, 4 and 6 s, which still never fall in step). Positions come from time and one seed (rule 8), never from `Math.random()`. Ambient is silent (`music.md`).

*Source: four-phase shares, ambient numbers, the symptom table and the signature curves after LottieFiles/motion-design-skill (MIT, Copyright (c) 2025 LottieFiles, github.com/LottieFiles/motion-design-skill @2e1f3c0), `director/narrative-structure.md`, `director/motion-personality.md`, `patterns/ambient-continuous.md`, `reference/troubleshooting.md`. Selected for video, rewritten, and capped by the house rules; the loop-period rule is ours.*

## Motion grammar

Six rules and a mechanism catalog, adapted from [echris6/motion-video-kit](https://github.com/echris6/motion-video-kit) `business-motion-film/references/motion-grammar.md` (MIT, Copyright (c) 2026 echris6; read at `e4b1c0004080`). That file distills 28 SaaS launch films. Timing, stagger, overshoot, idle, and the end-card hold stay the house numbers above (sizzle ideas about 1.5–4 s, end card at least 2 s, idle 1–2%). This section names grammar and moves those numbers did not.

These are storyboard ideas. They are not new recipe ids, not HyperFrames registry blocks, and not a second seam language. `transitions.md` still names the real blocks. One primary seam, at most two accents. HyperFrames skills stay on.

### Six rules

1. **The foreground is the transition.** A headline, logo, or shape scales through the camera while the next scene is already underneath. The join has no empty gap (`transitions.md`: both shots hand off together). The traveling shape may streak. Readable type that remains does not take a CSS filter.
2. **One persistent actor.** A selected photo, cursor, card, rail, or measured shape keeps its identity across shots. A run of unrelated reveals reads as a slideshow, however clean each reveal is.
3. **Density is hierarchy.** One primary move keeps going. Supports stagger around it, with a little tertiary detail (an edge sweep, a status tick), overlapping. At most a third of the moving elements are in transit at once (choreography, above).
4. **Change speed.** A readable hold, a fast exit, a slowing arrival. Durations and eases are the taste table above. Linear stays on rotation, progress, and timers.
5. **A hard cut can be the smooth join.** When subject, scale, direction, and material continue, cut. Motion continues after the cut. Client sizzle keeps a hard cut as the primary seam.
6. **Cause, then effect.** A scan produces findings, a prompt produces an artifact, a button produces a state. The result is true, or it is labelled as a concept. Invented product UI stays banned.

### Composition

- On a feature beat the lead subject fills most of the usable frame. The studied proportion is about 60–85%. Platform safe zones still win (`platform-specs.md`), especially the top 13% and bottom 32% on a vertical cut.
- Vary the setup across the film: physical macro, wide space, plan view, UI close-up, typographic hit. Repeating "heading over three cards" wastes the catalog below.
- Hand an object across a seam at the same pixel. Pre-position the destination so the carried object lands on it.
- Through a run of similar shots, keep one wipe direction and one title position. The outgoing title leaves before the wipe. The incoming title enters after it.
- Frame 0 is a finished composition. A reading hold still breathes (ambient idle). The end card stays readable for at least 2 s.

A 30 s product film in the studied set used about 12–15 compositions inside the house pace. A client sizzle still fills its six beats with real selects. Extra compositions sit inside those beats.

### Mechanism catalog

Write the one you need onto the storyboard. Build it in GSAP on the paused timeline, or with `useCurrentFrame` when the job is Remotion. Do not add a package.

| Mechanism | What it does | Studied in |
|---|---|---|
| Foreground fly-through | The claim or logo scales past the camera and reveals a scene that is already in place | Contra, Wonder, Bolt |
| Logo-as-portal | The brand shape grows until its opening is the next frame | Bolt |
| Selection → expansion | A selected frame expands into the workspace of the next beat | Wonder, AsideHQ |
| Materializing result | A shell appears, then its regions fill in order, then the completed state holds | Replit |
| Persistent rails | A path survives a text swap and connects two states | Replit |
| Continuous canvas | The camera travels one layout. The selected item stays sharp. Neighbours may blur. Glyphs that the camera scales stay sharp | Replit |
| Artifact ring | Small artifacts orbit one stable sentence | Taste |
| Card stack / fan | Screens arrive and occlude, or one card becomes a fan, or a fan resolves to one | Bevel, Tembo |
| Perspective fold | A panel folds to a strip. The next panel rises out of it | AgentArcade |
| Exploded layers | A physical product separates into real layers, then recombines. Optional, and only when the storyboard names a physical beat (`remotion.md`) | Work Louder |
| Registered decomposition | The source stays recognisable while regions lift into categories | Extend |
| Wall → one actor | A field of items collapses to one subject, then that subject produces a result | Contra |
| Carousel emphasis | One bright active item. Neighbours recede | MadeThis |
| Request → picker → confirmation | A message stays anchored while a sheet rises, a choice is made, and the state confirms | Poke |
| Colour-field handoff | One soft field behind a real lockup, once, and only if the storyboard names it. A centered gradient title card stays banned | Conduit |
| Tile chapter break | A grid of tiles as a single accent between chapters, storyboard-named. Not a new primary seam, and not a new block name | Pilot Protocol |

### Launch-film notes (links only)

Per-film links and timestamps live in upstream [launch-film-notes.md](https://github.com/echris6/motion-video-kit/blob/main/business-motion-film/references/launch-film-notes.md). The films stay with their owners. Do not download them into this repo, and do not redistribute the footage. Strongest motion references named there: Contra, Wonder, Bolt, Work Louder, Replit, Extend, Poke, AsideHQ. Reach numbers on those posts are studio claims.

## Measure a reference move

When your brief points at one exceptional motion and says "like that," measure it before you rebuild it. Your version must match the reference's **speed curve**, not just its look.

**Method:**
1. Find the move's start and stop frames. Use a video player that shows frame numbers, or export stills at the film's frame rate.
2. Measure how far the element travels in pixels at each frame. For a fade or scale, measure opacity (0–255) or the element's pixel width.
3. Plot the measured values against frame number. The shape of that curve is the easing.
4. Fit the curve as a `cubic-bezier(x1, y1, x2, y2)` by comparing it to known eases: `linear` is a straight climb, `ease-out` (roughly `cubic-bezier(0, 0, 0.58, 1)`) climbs fast then slows, `ease-in-out` is an S-curve. Adjust the control points until your test move's curve matches the reference plot within a few pixels per frame.
5. In your code, use that fitted cubic-bezier. GSAP named eases like `power3.out` are also cubic-bezier curves; compare your fit to those presets.

The rebuild passes when its own measured curve matches the reference curve, not when it "looks close" at normal speed. Fast motion hides bad easing; frame-by-frame comparison does not.

Before you fit a curve, check there is one. Something fully there on the frame it appears is a hard switch: set it, do not tween it. A camera that lands in one frame is a set. Size type from its ink: crop the line in a reference frame and in your still, and match the ink box height and width, then letter-spacing. Recipes a seeked timeline reproduces:

| Seen | Build |
|---|---|
| Fast move, smeared | Directional blur on the moving wrapper only while it is fast: SVG `feGaussianBlur` with `stdDeviation="24 0"` tweened (horizontal). CSS `blur()` is symmetric and reads wrong. Never on readable type at rest. |
| Ghost trail | 2–4 copies behind the element along the move at about 0.5, 0.3, 0.15 opacity. |
| Fill sweeping across a word | Two copies; the lit one on top with `clip-path: inset(0 100% 0 0)` tweened to `inset(0 0 0 0)` over the measured frames. |
| Flash | One full-frame layer for exactly the measured frames, not a fade. |

*Source: switch-versus-tween rule, ink sizing and recipe table after heygen-com/hyperframes (Apache-2.0, github.com/heygen-com/hyperframes @d317abc), `skills/reverse-any-video/references/match.md`. Our words.*

*Source: James Dimachkie/video-decompiler (MIT, github.com/JimGHTB12/video-decompiler @57a7525)*

## Look file (`LOOK.md`)

A look file records one motion language so the next film can keep the motion and change the subject. Write it in the film folder once a cut has passed `brand-qa.md` (every score 8 or higher). It is plain Markdown for people and agents. Nothing parses it, and it is not a template, an engine format, or a second brand kit: colors, faces, and logos stay in `brand.json` (`brand-kit.md`). Link that file. Do not copy its values.

`REFERENCE.md` (`storyboard.md`) is the study of someone else's film. `LOOK.md` is what we keep from our own cut.

| Section | Write down |
|---|---|
| **Source and status** | The cut it came from (folder, render, date) and any reference it followed. Status is one word: `described` (written, never rendered), `rendered` (a draft exists), or `reviewed` (scored 8+ in `brand-qa.md`). Tag each line `seen` (observed in the reference), `chosen` (our call), or `changed` (a deliberate break from the reference). |
| **Keep** | Two to four decisions that must survive a content swap: the reveal order, the camera path, the ease family, the seam, the hold where the payoff reads. |
| **Swap** | Every replaceable slot, with the capacity measured on the built comp: for example, headline at most 18 characters at this size, three feature cards, one logo, one 16:9 screen. Say what happens on overflow: split the beat or redesign it. Never shrink type below the readability floor (rule 8) to make copy fit. |
| **Timing** | Segments in seconds with their job (`0–0.5 s card enters`, `0.5–2.5 s reveal`). Retiming one segment moves its seam, its hit, and its `b(n)` cue together (`music.md`). |
| **Materials and sound** | What must be supplied (real UI, real logo, licensed track) and what may be drawn in code. A missing asset is a `NEED` on the board, never a generated stand-in. |
| **Check** | Stills at matching timestamps (entrance, main hold, exit) of the source cut and the new one. One swap test: change one headline and one image, render a draft, and confirm nothing collides, wraps badly, or clips. |

**A series is several looks.** Do not stamp one look file on every episode. Each new episode changes at least two of: layout system, type recipe (`kinetic-type.md`), primary seam (`transitions.md`), camera, and ground. No look file is the default. The storyboard names the one it uses. `poster-grid` is never a series default.

Keep the shape of a borrowed look, never its subject, words, pictures, characters, or music (Breaks in `storyboard.md`).

*Source: keep / swap / capacity split, seen-chosen-changed labels, evidence status and the swap test after nexu-io/openmotion (Apache-2.0, github.com/nexu-io/openmotion @664be50) (`docs/motion-md.md`, `library/skills/openmotion-design-remix`). Our words. Brand stays in `brand.json`; no OpenMotion file format is adopted.*

## Gallery themes (style only)

Browse the free [MotionVideo gallery](https://motionvideo.xyz/) for density, not for files. Useful public themes: Bold kinetic type, Kinetic type music machine, Pencil line, Beat-synced generative, Photo print launch, Claude motion designer showreel. Do not buy or paste the paid pack. A photo-print or product launch still uses real screenshots and the real logo. Launch beats follow the house recipes in `templates.md`.

## Scout notes

Principles rewritten here. Nothing from these repos is installed.

- [LottieFiles/motion-design-skill](https://github.com/LottieFiles/motion-design-skill) (MIT) — duration tables, directional easing, stagger budgets, choreography shares; re-read at `2e1f3c0` for phase shares inside one move, ambient layers, the symptom table and signature curves. Its emotion-to-color table, UI hover and reduced-motion rules, and Lottie export notes stay out (web-only or already in `helpers.md`).
- [motiondivision/ai-kit](https://github.com/motiondivision/ai-kit) (MIT per its package and README) — springs by feel. Its audit method is a paid, server-held resource and was not read or rebuilt; the free static audit in `review.py audit` is our own.
- [dylantarre/animation-principles](https://github.com/dylantarre/animation-principles) — selected Disney-12 micros (timing frames, anticipation, follow-through, staging). The rest of that tree stays out.
- House overrides that those sources do not share: 0% overshoot on display type, no blur on glyphs, no third `seek(t)` renderer.
- [echris6/motion-video-kit](https://github.com/echris6/motion-video-kit) (MIT, Copyright (c) 2026 echris6) — six motion-grammar rules and the mechanism catalog above. Timing numbers in that file that repeat this page were left out. `business-offers.md`, sample commercials, and their scripts were not folded.
- [Asteri — six-knob kinetic type](https://x.com/Asteri_eth/status/2115126932291436649) — one title-card config (split, stagger, mask, tracking, weight, overshoot). House defaults and the font-load, `autoSplit: false`, and `seek(frame / fps)` rules are in `kinetic-type.md`. [awesome-ai-motion](https://github.com/gongnyang/awesome-ai-motion) is not installed.
- [nexu-io/openmotion](https://github.com/nexu-io/openmotion) (Apache-2.0) — the look file above. Its Studio, MCP server, model gateway, catalog of brand-film breakdowns, and 152 brand design systems are not installed or copied.


## Modern Effects Library (v5.20.0)

Added 2026-12-22 from Marc's direction: keep effects modern, and stop reusing the same kit. These are tactile, high-craft finishes built with CSS, SVG, Canvas, GSAP on the paused timeline, or one `ffmpeg` pass. No new package. The bans above still stand: no glow, bloom or gradient fills on UI chrome, no generic particle bursts, no blurry scaled text, no corner labels or frame borders the brief did not ask for.

**Kit rule.** An **effect kit** is one finish language for a film: pick **one primary kit** and at most **one accent effect** from another kit. Record the kit id in the rotation log. Rotate kits across videos (Freshness & Variety gate, `brand-qa.md`).

**Every effect serves the Composition & Visual Focus bar:**
- **Tighter framing, no dead space:** an effect fills or textures existing space; it never becomes a reason to leave empty area, and it never pushes the focal element smaller.
- **One focal point per beat:** an effect points at the focal element (focus, light, emphasis) and stays off everything else.
- **Cut distractions:** low amounts, short durations, one seeded source of randomness, deterministic per frame. If an effect competes with the message, remove it.
- **Keep the craft:** tactile motion, kinetic type and beat-locked energy stay; effects ride on top of them, never instead of them.

Pixel sizes are at 1080 high; scale by `height / 1080`.

| Kit id | Effects | Best for |
|---|---|---|
| `film-tactile` | Organic 35 mm grain, subtle highlight halation, light gate weave | Footage recaps, warm / analog looks, music clips |
| `transient-rgb` | Micro chromatic aberration / RGB split on bass transients or hook impacts | High-energy launches, music drops, hook hits |
| `glass-light` | Frosted glassmorphic refraction plates, directional light sweeps | Product / UI films, premium tech, catalog cards |
| `depth-focus` | Dynamic depth-of-field, background rack focus, shadow-lift layering | Explainers, testimonials, hero product moments |
| `print-editorial` | Halftone print texture, kinetic grid-warp, editorial rules and registration marks only when the brief asks | Editorial, blog / Signal promos, poster-style beats |
| `analog-meters` | Oscilloscope trace, VU / peak-hold meters, spectrum bars that follow the audio | Music / studio deck showcases, podcast highlights |
| `clean-kinetic` | No finish layer: pure kinetic type, hard cuts, beat-locked motion | Type-led pieces where texture would compete |

### `film-tactile`: organic 35 mm grain and highlight halation

- **Grain.** `noise=alls=4:allf=t:all_seed=7` at export (lower than the 6 in the Polish table, because it sits under the whole film), or a tiled noise overlay at opacity 0.04–0.07 in `overlay` blend, its position stepped per frame from one seed. Keep it out of flat brand color fields if it shifts the brand color; check export size before and after.
- **Halation.** Warm red-orange bloom around real highlights only: `split[b][h];[h]lutyuv=y='if(gte(val,200),val,16)',colorchannelmixer=rr=1:gg=0.55:bb=0.35,gblur=sigma=12[g];[b][g]blend=all_mode=screen:all_opacity=0.25`. Footage lamps, screens, sun. Never on type, logos or UI chrome.
- **Gate weave.** Optional sub-pixel drift of the footage plate: x/y offsets of at most 1 px from a slow seeded noise, footage layer only. Type and logos stay locked.
- **Focus bar:** texture, not content. It must not add a visible element.

### `transient-rgb`: micro chromatic aberration on transients

- Trigger **only** on a bass transient, a drop, or the hook impact. Never constant, never on every beat.
- Amount: 2–3 px horizontal RGB split at 1080 high (about 0.15% of width), ramped in over 1 frame and out over 3–4 frames. `rgbashift=rh=-3:bh=3` on those frames, or red/blue copies of the plate offset in opposite directions.
- Find transients from the beat grid (`downbeats`) or from onset peaks; write each trigger on the cue sheet.
- Never on readable type or captions; apply to the plate behind them. Count any brightness change toward ≤ 3 flashes/s (an RGB split is not a flash).
- **Focus bar:** one hit on the one focal moment. More than 3–4 triggers in a 30 s film is clutter.

### `glass-light`: frosted glass plates and directional light sweeps

- **Frosted plate.** A card or lower-third plate with `backdrop-filter: blur(12–20px) saturate(1.1)`, fill white or brand tint at 8–14% opacity, 1 px inner stroke at 18–25% white, soft shadow `0 12px 40px rgba(0,0,0,0.25)`. Use it to hold type over busy footage so the type stays the focal point. One plate per frame.
- **Refraction edge.** Optional 1–2 px brighter top edge on the plate to suggest thickness. No colored glow.
- **Directional light sweep.** A soft diagonal highlight band (gradient white 0 → 18% → 0, width 12–20% of the plate, angle 15–25°) travels across a plate, logo or product once in 12–20 frames, `power2.inOut`. On metal, glass or a logo lockup; not on body copy. Once per beat at most.
- **Focus bar:** the plate simplifies the background behind the message; if the plate itself draws the eye first, lower its opacity or remove it.

### `depth-focus`: depth-of-field, rack focus and shadow-lift

- **Rack focus.** Background plate blurs 0 → 10–16 px over 12–18 frames while the foreground subject clears (Polish recipe). Type sits on its own sharp layer.
- **Background defocus for hierarchy.** Keep the background plate at 4–8 px blur and 85–92% brightness behind a sharp subject, so the eye lands on the subject immediately.
- **Shadow-lift layering.** Lift a foreground card off its background with a layered shadow (`0 2px 4px rgba(0,0,0,.18), 0 16px 48px rgba(0,0,0,.28)`) and a 1–2% scale difference; parallax between layers at most 2–4% of frame width during a move.
- **Focus bar:** depth separates the one focal point from the rest. Do not blur anything the viewer needs to read.

### `print-editorial`: halftone, grid-warp and print texture

- **Halftone.** Dot screen on a background plate or a photo: SVG `<pattern>` of circles whose radius follows local luminance, dot pitch 6–10 px, one ink color (brand accent or black). Or `ffmpeg` approximation: `format=gray,geq` threshold patterns. Keep it behind or inside the image, never over type.
- **Kinetic grid-warp.** A background grid (lines at 6–10% opacity) bends toward or away from the focal point on a beat: displacement up to 8–16 px, `power2.out`, settling in 8–12 frames. Canvas or SVG paths computed from `t`. Background only.
- **Print misregistration.** Optional 1–2 px offset of a second ink layer on a poster-style beat, static or settling in 4 frames.
- **Focus bar:** print texture gives a bold editorial frame; keep the grid faint and the halftone inside imagery so the headline stays the first read.

### `analog-meters`: oscilloscope, VU and spectrum accents

- **Oscilloscope trace.** Canvas line of the audio waveform for the current frame (from precomputed per-frame samples, so seeking is deterministic), 2–3 px stroke in the brand accent, one trace. Place it as part of the deck, not as a floating decoration.
- **VU / peak-hold meters.** Needle or LED meters driven by precomputed RMS / peak per frame, with peak-hold caps that decay; the studio deck standard (`studio-deck-and-wrapped.md`) is the reference build: 36-band log FFT with decaying peak-hold LED caps and dual stereo analog VU meters.
- **Spectrum bars.** Log-spaced bands, rounded caps, one color plus a peak tint; bars sit in a designed panel.
- **Focus bar:** meters are the tactile craft of a music showcase, but they are secondary to the track art, title or lyric. Keep them in one zone; never scatter readouts around the frame.

### Record the kit

Write the kit id on the storyboard and record it after the render: `python3 scripts/rotation_log.py record --video <slug> --music <style> [--track <name>] --transition <family> --effect <kit> [--sfx <layer>] [--series <series>]`. `python3 scripts/rotation_log.py suggest` lists unused and least-recently-used kits before the next storyboard.
