---
description: Load when joining shots on a client sizzle, a custom kinetic piece, or a cut of generated clips (after kinetic-type.md). One primary seam plus at most two accents. Name only real HyperFrames blocks or Remotion presentations in the starter kit.
---

# Transitions and polish

How two shots join. Type inside a shot is `kinetic-type.md`. This does not add packages. HyperFrames skills stay on (`HYPERFRAMES_SKIP_SKILLS` stays unset on client work). The feature-explainer kit still uses a half-beat transition (`remotion.md`). Client sizzle and custom kinetic work use the bands below, snapped so the join ends on the beat grid.

Sources: [HyperFrames transitions](https://hyperframes.heygen.com/prompting/transitions), [Remotion TransitionSeries](https://www.remotion.dev/docs/transitioning).

## Rules

1. **One primary, one or two accents.** Most seams share one join. Spend the bold accent on a topic change or the climax. A different transition on every seam reads as noise.
2. **Hard cut when continuity holds.** If a shape, screen, prop, or word carries across, cut. A match cut beats a dissolve. In Remotion that is no `TransitionSeries.Transition`, or `none` from `@remotion/transitions/none`.
3. **The join is one move.** Do not fade the outgoing shot out and then fade the next one in. That dips to empty. Both shots hand off together.
4. **Name a real block.** On HyperFrames, name a block the skill already ships. Do not invent `page-curl` or guess GLSL. The starter kit already depends on `@remotion/transitions@4.0.538`. Do not add `@hyperframes/shader-transitions` or any other package from this doc.
5. **Write the split on the storyboard.** Example: hard cut throughout, one whip into the takeover. End the join on a beat (`b(n)` in `music.md`).
6. **A one-shape morph is a launch accent, not a new primary.** On `product-launch`, one container may change size and radius while its content swaps (`templates.md`). On a client sizzle the primary stays a hard cut. Do not morph display type.

## Five kinds of boundaries

Every change of scene must be one of these. "Next" is not a reason. Name the boundary type on your storyboard.

| Kind | What it is | Example |
|---|---|---|
| **becomes** | The thing turns into the next thing | A typed line grows into a card; a word morphs into its meaning |
| **carried** | Something stays through the change: a shape, a person, the camera's own move | A logo persists while the background cuts; a push-in continues across the seam |
| **matched** | A cut with the subject in the same place, size, or motion vector | Two shots of a phone, centered, at the same scale |
| **door** | A visible threshold into another ground | Through a screen, into a card, entering an interface |
| **change of ground** | The whole frame changes color, texture, or world on the music | A beat hits and the scene shifts to a new visual environment |

The word can become the thing it names. Put the next thing where the eye already is. When something carries across or a match holds, cut — the picture stays continuous and needs no dissolve.

*Source: James Dimachkie/video-decompiler (MIT, github.com/JimGHTB12/video-decompiler @57a7525)*

## Duration

| Energy | Length | Feels like |
|---|---|---|
| Calm (wellness, luxury, brand story) | 0.5–0.8 s | Slow, soft |
| Medium (corporate, SaaS, explainer, most client sizzles) | 0.3–0.5 s | Directional |
| High (promo, music, launch sting) | 0.15–0.3 s | Fast |

Say the number. Pin it to the beat.

## Energy → block

HyperFrames names are the skill's blocks (shader when the handoff is the moment, CSS for an ordinary continue). Remotion names are export paths under `@remotion/transitions/` in the starter kit. Import the presentation from that path. Do not import one that is not listed there.

| Energy | HyperFrames shader | HyperFrames CSS | Remotion |
|---|---|---|---|
| Calm | `cross-warp-morph`, `thermal-distortion` | `transitions-blur`, `transitions-dissolve` | `fade`, `dissolve`, `dreamy-zoom` |
| Medium | `whip-pan`, `cinematic-zoom` | `transitions-push`, `transitions-cover` | `slide`, `wipe`, `linear-blur` |
| High | `ridged-burn`, `glitch`, `chromatic-radial-split` | `transitions-scale`, `transitions-light` | `film-burn`, `clock-wipe` |

Special seams, still accents, not a new primary:

| Block | Use |
|---|---|
| `flash-through-white` | One bright frame on an impact beat |
| `sdf-iris` | Iris into a hero. Remotion: `iris` (needs width and height) |
| `light-leak` | One warm seam. Remotion: overlay, not a second transition |
| `beat-freeze-cut` | Hold a frame on the downbeat, then a hard cut. The picture freezes; the bed does not. Not a frozen ending |

`glitch` is not the client default. Name it only when the brief asks for that tone.

## Mood, when the brief names one

Energy sets tempo. Mood picks among the blocks in that row.

| Mood | HyperFrames | Remotion |
|---|---|---|
| Warm / luxury | `light-leak`, `cross-warp-morph`, `transitions-blur` | `dreamy-zoom`, `fade` |
| Editorial | `whip-pan`, `transitions-push` | `slide`, `wipe` |
| Tense | `ridged-burn`, `glitch` | `film-burn` |
| Playful | `ripple-waves`, `swirl-vortex` | `ripple` |

Client sizzle default when the brief is silent: **hard cuts**, medium energy, one `whip-pan` / `slide` accent. Not a unique shader per seam.

## Generated clips (AI footage)

When the shots are generated clips (image-to-video, a music video, an AI b-roll run), the seam rules get stricter. A generator holds a face only inside one clip. Two clips never agree on it exactly, so anything that superimposes them exposes the drift that a hard cut hides.

- **Hard cut is the default on every join.** Any other join needs a one-line story reason in the cut plan (an ending, a real time jump). Cut at the end of a phrase or on a confirmed musical event, never mid-word.
- **Match across the cut:** eyeline (looks left out, the next subject sits or looks right), motion direction, and shot size. Alternate size (CU, MS, MCU). Never cut CU to CU of the same face: on generated footage that is a jump cut with a face change.
- **A sound object or a prop carries a memory insert,** as a hard match cut on the hand, the object, or the instrument. Not a face morph and not a dissolve.
- **No blend where faces overlap in time.** A head fade-in and a tail fade-out on the finished picture are the usual total. Both are video only and both wait for the creator's yes.

Verdicts from tests on real generated clips (ffmpeg `xfade`, 1920x1080, 24 fps):

| Join | Verdict | Why |
|---|---|---|
| Hard cut, shot size changes | **Default. Keeps identity** | New information, no superimposed frame |
| `xfade=transition=fade` with faces on either side | **Never** | Mid-blend, two half-identities share one frame: a third face nobody approved |
| `xfade=transition=dissolve` | **Do not use as a soft blend** | It is a random-pixel dither, not a mix. Mid-blend it sparkles and fights grain. Use `transition=fade` for a blend |
| `xfade=transition=fade`, no face on either side | Acceptable, but a match cut usually says more | No identity at risk |
| `xfade=transition=fadeblack` (fade through black) | **Keeps identity.** Ending or time jump only | The two pictures never superimpose. It stops the film, so not mid-sequence |
| A 0.05 s xfade to "soften" a cut | **Never** | It blends a frame and shortens the timeline. Cut instead |
| Fade out, then fade in, mid-film | **Never** | A dip, not a join (rule 3) |

**Against one continuous song master, a cross-fade must not shorten the cut.** Render the outgoing shot `s` seconds longer (its tail is the handle) and put the xfade offset on the cut point, so every shot keeps its record in and out and the picture stays the length of the master. Recipes and offset arithmetic: `helpers.md`. Grade and grain go on once, after the joins (`finishing-look.md`).

## Remotion timing


`TransitionSeries` overlaps the two sequences and **shortens** the total by the transition length. A transition cannot be longer than either neighbor. Two transitions cannot sit next to each other. A transition and an overlay cannot sit next to each other.

```tsx
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";

<TransitionSeries>
  <TransitionSeries.Sequence durationInFrames={sceneA}>…</TransitionSeries.Sequence>
  <TransitionSeries.Transition
    presentation={slide()}
    timing={linearTiming({ durationInFrames: Math.round(0.4 * fps) })}
  />
  <TransitionSeries.Sequence durationInFrames={sceneB}>…</TransitionSeries.Sequence>
</TransitionSeries>
```

Use `springTiming` only with a clamped config, and only on a seam that is not display type: `springTiming({ config: { damping: 200, overshootClamping: true } })`. A bouncing seam fights the type presets in `kinetic-type.md`. Check `getDurationInFrames({ fps })` so the overlap is not longer than either shot.

`blurSlide` (`@remotion/transitions/blur-slide`) is a whip accent, one per film. Do not blur the type that has to be read on the next frame.

A light leak or flash that should not shorten the timeline is a `TransitionSeries.Overlay`, centered on the cut. It cannot sit next to a `Transition`.

```tsx
import { TransitionSeries } from "@remotion/transitions";

<TransitionSeries.Overlay durationInFrames={Math.round(0.3 * fps)}>
  {/* one leak or flash; not on body copy */}
</TransitionSeries.Overlay>
```

## Failure modes

- Fade the outgoing shot out, then fade the next one in. That is a dip, not a join.
- A different transition on every seam.
- “Add some transitions” with no energy and no primary.
- An invented block name.
- `glitch` or a particle seam as the default on a client sizzle.
- A dissolve or crossfade over a generated face, or `xfade` `dissolve` used as a soft blend.

## Not a slideshow

Inside a shot, the eight rules in `motion-design.md` apply. Across shots, two more things have to be true or the film is a deck of cards ([HyperFrames motion](https://hyperframes.heygen.com/prompting/motion)):

1. **Something crosses the seam** — a shape, a prop, a word, a frame, or a sound.
2. **Energy varies** — quiet against one hero moment. Uniform motion is as flat as no motion.

| Method | What crosses | Where the emphasis is |
|---|---|---|
| Match cut | Shared shape, color, or motion vector. HyperFrames: `text-match-cut` when the word itself is the join | Break the rhyme once, on the spectacle |
| Hero prop | The product, screen, or chart stays up while the room cuts | Push in on the prop; still the rest |
| Persistent chrome | A HUD or ruler the brief asked for. Not a corner label | Chrome falls away for one beat |
| Audio spine | One sentence or one musical phrase across the cut | A rest before the number lands |
| Beat-locked cut | Cuts on the `beats.py` grid | One card holds through a downbeat |
| Accumulation | Nothing exits; the frame reflows | Older elements drop to idle |

Name the two properties on the storyboard. The device can change. A 6-second stat card may just cut.

## Polish (sparingly)

Not a default. Not on body copy, captions, or UI chrome. One grade for the film, not a new look per shot. These are not new Reelsmith dependencies — do not add them to the starter kit or to HyperFrames setup. On a Remotion job that already has the package, or when the user explicitly asks for finish and you are already in that project:

| Look | Where | Restraint |
|---|---|---|
| Grain / noise | [`noise()`](https://www.remotion.dev/docs/effects/noise) | Low amount, one seed. HyperFrames: a faint tiled overlay, opacity under ~0.08. |
| Soft chromatic fringe | [`chromaticAberration()`](https://www.remotion.dev/docs/effects/chromatic-aberration) | A few pixels, on a whip or a still plate. Never on readable type. |
| Light leak | [`lightLeak()`](https://www.remotion.dev/docs/effects/light-leak) or a `TransitionSeries.Overlay` | One accent seam. Drive `progress` from the frame. An overlay does not shorten the timeline. |
| Soft vignette | [`vignette()`](https://www.remotion.dev/docs/effects/vignette) | Edges only. HyperFrames: a soft radial gradient over the plate, not over the type. |
| Motion blur | [Remotion motion blur](https://www.remotion.dev/docs/motion-blur) | Whips and fast camera moves only. |

Glow, bloom, and particle bursts stay on the banned list in `motion-design.md`. Polish does not excuse a thin select or a fade-card title. A grade and grain over a footage cut (generated clips or real selects) is one pass on the joined picture: `finishing-look.md`.

### Polish recipes (numbers, no new package)

The same restraint, as numbers you can build in HyperFrames (CSS, SVG and GSAP on the paused timeline), in Remotion, or as one `ffmpeg` pass on the export. Pixel sizes are written at 1080 high; scale by `height / 1080`. Every random value comes from one seed and the frame index. Each one is named on the storyboard, or it is not in the film.

| Finish | Build | Numbers |
|---|---|---|
| Chromatic fringe | Red and blue copies of a plate, shifted opposite ways, or `rgbashift=rh=-2:bh=2` | About 0.1% of the width horizontally (2 px at 1920), half that vertically. On a whip or a still plate, ramped on and off over 3–4 frames |
| Glitch (only when the brief asks for the tone) | 3–6 horizontal bands copied with `clip-path` and shifted sideways, plus a short fringe | Bursts of 2–4 frames, at least 1.5 s apart, offsets 8–40 px. No brightness flip, so the flash rule (≤3 per second) holds. Never on a line the viewer must read |
| Rack focus | CSS `blur()` on the far plate and the near plate, crossed | Far plate 0 → 10–16 px over 12–18 frames while the near plate clears. Never on glyphs; type sits on its own sharp layer. If blur is costly, crossfade three or four pre-blurred copies |
| Trail behind a moving subject | Draw the subject's closed-form position at `t`, `t − 1/fps`, … | 6–10 ghosts, opacity `(1 − i/N)²`, scale 1 → 0.6. One trail on the one subject that moves (a cursor path, the product on a whip). Not a particle burst |
| Whip motion blur | Average sub-frames inside each output frame | Sub-frames per frame = `ceil(fastest on-screen px moved per frame / 4)`, capped at 24 (`remotion.md`); 1 when nothing moves fast. A fixed small count shows separate copies on a whip. Off an engine render at N× the frame rate: `tmix=frames=N,select='not(mod(n\,N))',setpts=N/<fps>/TB` |
| Grain | `noise()` in Remotion, or at export: `noise=alls=6:allf=t:all_seed=7` | Off by default (it bloats the file and smears after platform re-encode). The fixed seed gives the same grain on every re-export. Check the export size before and after |
| Vignette | Radial gradient over the plate, or `vignette=angle=PI/5` | Edges only, under the type layer |
| Practical-light bloom | Footage only: keep the brightest pixels, blur, screen them back. `split[b][h];[h]lutyuv=y='if(gte(val,230),val,16)':u=128:v=128,gblur=sigma=20[g];[b][g]blend=all_mode=screen:all_opacity=0.35` | Only on real lamps, screens or sun in the footage, at 0.3–0.4. Never on type, logos or UI chrome (the ban stands) |

The `ffmpeg` lines above were run on a synthetic 1080p clip for this page; they need no build beyond the `ffmpeg` already required. Run `review.py check` after any finishing pass: grain and glitch can trip the flash and pop checks.

*Source: technique survey of pmndrs/react-postprocessing (MIT, @e07ef9a; effect parameters in `docs/effects/`), fand/vfx-js (MIT, @1d9bb68; its effect list), Alchemist0823/three.quarks (MIT, @9d0445c; ribbon trails), and the speed-based shutter in annnguyentt/anatomy-reveal-skill (MIT, @dd01e1c, `references/shots.md`). None of those packages is used; every recipe above is a CSS, GSAP or `ffmpeg` rebuild in our words.*


## Modern transition catalog (v5.20.0)

Added 2026-12-22 from Marc's direction: keep transitions modern and stop reusing the same seams. Everything in the sections above still applies. This catalog widens the choices. It adds no package: each recipe is a hard cut plus motion on the paused GSAP timeline, a CSS or SVG mask, or one `ffmpeg` pass. The HyperFrames and Remotion columns name only blocks and presentations already listed above. When a family has no named block, build the move; do not invent a block name (rule 4).

Rules for the catalog:
- **One primary family per film, one or two accents** (rule 1). The family is what the rotation log records.
- **Every seam ends on the beat grid** (`b(n)`, `music.md`). A seam that crosses a beat lands on it.
- **Every accent seam gets its matching sound** from the SFX & micro-foley palette in `music.md`, placed with its sync tap. A silent accent seam reads as a slide in a deck.
- **Nothing dips to empty.** Both shots hand off together (rule 3).
- **Focus bar:** the seam carries the eye to the next beat's one focal point. It never adds a second competing element, a frame border, or chrome.

Pixel sizes are at 1080 high; scale by `height / 1080`. Durations follow the Duration table above.

### Families

| Family id | Seams | Sound accent (`music.md`) | Use it for |
|---|---|---|---|
| `hard-cut-beat` | Beat-locked hard cut, velocity-ramped match cut | Sub-drop or bass-hit on the downbeat cut | Footage-first sizzles, music clips, recaps. The client default |
| `whip-pan` | Directional whip-pan / motion-blur bridge | Whoosh, peak just after the cut (+37 ms) | Topic change, location change, one accent |
| `mask-wipe` | Diagonal, iris, shutter and split-frame mask wipes | Shutter snap or paper slide | Editorial, catalog, chapter breaks |
| `type-mask-reveal` | Typography-masked reveal (the next shot shows through letters) | Short whoosh + soft blip as the word locks | Kinetic hooks, title → scene, OUT NOW |
| `z-depth-punch` | Z-depth scale punch, camera push-through, fly-through | Airy riser into the punch, impact on arrival | Entering a product, a screen, a hero moment |
| `optical-bridge` | Film-burn, halation bloom, shutter flash, glass refraction wipe | Shutter snap, soft tape-stop, or a warm swell | Warm / luxury / analog looks, one accent |
| `kinetic-type-handoff` | Word-lock, letter-zoom, underline-sweep bridge | Click / detent as the word locks | Type-led explainers, stat callouts, Signal Shorts |
| `morph-becomes` | One-shape morph ("becomes" boundary) | Soft pop-in thump | Launch accent only (rule 6) |
| `light-seam` | `flash-through-white`, `light-leak`, `beat-freeze-cut` | Impact or a held breath, then the hit | One climax seam |

### `hard-cut-beat`: beat-locked hard cuts and velocity-ramped match cuts

- **Beat-locked hard cut.** Cut on `b(n)`. Give the incoming shot a 2–4 frame settle: scale 1.03 → 1.00, `power3.out`, so the cut has weight without a dissolve. On the downbeat of a new section, put a sub-drop or bass-hit on the cut (peak on the frame, `offset_ms` 0). Check with `beats.py lock`.
- **Velocity-ramped match cut.** Both shots share a motion vector (a push-in, a pan, a hand move). Ramp the outgoing shot's speed up over its last 4–6 frames and the incoming shot's speed down over its first 4–6 frames, so the motion carries across the cut. Footage: `setpts` segments joined with `concat`, or speed ramps in the edit. GSAP: the shared move uses `power2.in` out and `power2.out` in, with the same direction and the same on-screen speed at the cut frame. Add directional blur only on the 2–3 fastest frames (whip motion-blur recipe in Polish).
- **Match on shape or word.** Keep the subject in the same place and size across the cut (matched boundary). `text-match-cut` when the word itself is the join.

### `whip-pan`: directional whip-pan and motion-blur bridges

- 0.15–0.3 s at high energy, up to 0.4 s at medium. Outgoing shot translates 100–120% of the frame width in the whip direction with `power3.in`; incoming shot arrives from the opposite edge with `power3.out`. They overlap so no gap shows.
- Motion blur on the fastest frames only (sub-frames = `ceil(px per frame / 4)`, capped at 24). Optional chromatic fringe of about 2 px on those frames, never on readable type.
- Keep one whip direction through a run of similar shots. HyperFrames `whip-pan`; Remotion `blurSlide` or `linear-blur`, one per film.
- Sound: whoosh with its peak just after the cut (+37 ms).

### `mask-wipe`: geometric and split-frame mask wipes

- **Diagonal wipe.** `clip-path: polygon()` on the incoming shot, edge angle 12–25° off vertical, travelling across in 8–14 frames, `power2.inOut`. Optional 2–4 px brand-accent edge line riding the wipe; no glow.
- **Split-frame wipe.** Two or three vertical (or horizontal) panels of the incoming shot slide in on alternating directions, staggered 2–3 frames apart, and close into one frame. Good for catalog and multi-release beats. Keep the next focal point in the first panel to arrive.
- **Iris.** Circle `clip-path: circle()` opening from the next focal point (not always the center), 10–16 frames. HyperFrames `sdf-iris`; Remotion `iris`.
- **Shutter.** Horizontal or vertical blinds: 6–10 strips, each opening with `scaleY`/`scaleX` from its own center, 1-frame stagger, total 8–12 frames. Pairs with a shutter-snap sound.
- **Typography-masked reveal (`type-mask-reveal`).** The next shot is clipped to a large word or letter (`background-clip: text` is not a mask; use an SVG `<mask>` or `mask-image` with the word as an opaque shape). The word scales up past the camera (letter-zoom) until the shot fills the frame. Keep the word readable for at least 6 frames before the zoom starts. Never blur the glyphs.

### `z-depth-punch`: scale punches and camera push-throughs

- **Scale punch.** The outgoing shot scales 1.00 → 1.25–1.6 over 5–8 frames with `power3.in` while the incoming shot starts at 0.80–0.90 and settles to 1.00 over 6–10 frames with `power3.out`. Cut at the fastest frame. A 2–3% overshoot is allowed on the incoming shot only when it is not display type or a logo.
- **Push-through.** Push into a door in the frame (a screen, a window, a letter counter, a logo opening) until it fills the frame, then continue the same push into the next scene (door boundary; logo-as-portal and foreground fly-through in `motion-design.md`). Type the camera scales stays sharp.
- **Rack-focus handoff.** Outgoing shot blurs 0 → 10–16 px over 6–8 frames as the incoming sharp shot takes over (rack focus recipe in Polish). Type stays on its own sharp layer.
- Sound: airy riser into the punch, impact on arrival; or silence when the punch is a quiet continue.

### `optical-bridge`: tactile optical seams (one accent per film)

- **Film-burn.** Warm orange-red edge blooms from one corner across 6–10 frames, peaks on the cut, clears in 4–6 frames. Build with a radial gradient overlay in `screen` or `lighter` blend, opacity ≤ 0.6. Remotion `film-burn`. Not on body copy.
- **Halation bloom.** Highlights bloom warm for 3–5 frames around the cut (practical-light bloom recipe in Polish, 0.3–0.4). Footage highlights only; never on type, logos or UI chrome.
- **Shutter flash.** One bright frame, or a 2-frame exposure lift of at most +25%, on an impact beat. HyperFrames `flash-through-white`. Count it toward the ≤ 3 flashes/s rule.
- **Glass refraction wipe.** A frosted-glass band (backdrop blur 8–14 px plus a slight displacement of 4–10 px) sweeps across the frame in 8–12 frames; the incoming shot is behind it. CSS `backdrop-filter` on a moving band, or a pre-blurred copy revealed by a mask. Keep it one band, not a full-frame blur.
- Sound: shutter snap, soft tape-stop, or a warm swell.

### `kinetic-type-handoff`: type carries the seam

- **Word-lock.** A keyword from the outgoing beat stays on screen while the scene behind it cuts; the word then moves to its new position in the next layout (`power3.out`, 8–12 frames). Carried boundary.
- **Letter-zoom.** Push into one letter's counter until it fills the frame; the next scene is inside it. Same build as the typography-masked reveal.
- **Underline-sweep.** A brand-accent underline draws under the outgoing headline (4–6 frames), sweeps across the frame as a bar, and becomes the rule, baseline or divider of the next layout. Sound: click / detent as the underline lands.
- Type rules still apply: `mask-reveal-up` default, no overshoot on display type, no blur on glyphs (`kinetic-type.md`).

### Stale and overused defaults (do not repeat)

These read as dated or templated in 2026, or have been used so often in our cuts that they feel repetitive. Use one only when the brief names it, and never as the repeated seam.

| Avoid as a habit | Why | Use instead |
|---|---|---|
| Generic crossfade / dissolve on every seam | Soft, slow, reads as a slideshow | Hard cut on the beat; match cut when continuity holds |
| Dip-to-black or fade-out-then-fade-in | Dips to empty; breaks momentum; black frames fail QA on studio deck / podcast work | One-move handoff; beat-locked hard cut |
| The same slide-left (or push) on every beat | Predictable rhythm; the film feels templated | Rotate families across videos (`rotation_log.py`); vary direction and energy inside a film only at accents |
| Star wipe, page curl, cube spin, 3D flip | Novelty transitions from older editors | Mask wipes, split-frame, iris, shutter |
| Random glitch on every cut | Noisy, fights readability, dates quickly | Only when the brief asks for that tone, as one accent |
| Zoom-blur spin / swirl vortex as a default | Dizzy, low craft | Z-depth punch with a clean settle |
| Light leak on every seam | Becomes a filter, not an accent | One optical bridge per film |
| Particle burst seam | Banned in `motion-design.md` | Kinetic type handoff or match cut |

### Record the family

Write the primary family id and any accent ids on the storyboard, then record them after the render: `python3 scripts/rotation_log.py record --video <slug> --music <style> [--track <name>] --transition <family> --effect <kit> [--sfx <layer>] [--series <series>]`. Before the next storyboard, `python3 scripts/rotation_log.py suggest` shows which families have gone unused or least recently used (see "Surface the Full Toolbox" in `SKILL.md`).
