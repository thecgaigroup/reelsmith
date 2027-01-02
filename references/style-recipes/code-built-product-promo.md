# Style recipe: code-built product promo (9:16)

Source study: @qxai.space reel https://www.instagram.com/reel/DhbP9JlBS1v/ (downloaded 2026-12-27 with yt-dlp, public, no login).
Local copy: `/workspace/cgai-clip-engine/refs/qxai_DhbP9JlBS1v.mp4` and contact sheet `/workspace/cgai-clip-engine/refs/qxai_DhbP9JlBS1v_contact_sheet.jpg`.
Use the visual language only. Never reuse the reference's logos, product, words, music or footage.

## What the reference file actually is
- 1080x1920, 30 fps, 34.30 s, VP9 + AAC. It is a phone video of a laptop screen in a dim room. A fixed title strip sits on the wall above the screen for the whole clip.
- The promo itself plays in the editor's preview pane on the right third of the laptop screen, seen in perspective. The left two thirds show the code/agent workspace and timeline. So the "made from code" proof is part of the frame.
- Because the outer shot is one continuous handheld take, `select='gt(scene,0.3)'` finds 0 cuts. At 0.15 it finds 9 (2.23, 5.53, 6.17, 10.80, 16.90, 22.87, 23.80, 26.67, 27.97). The promo's own cuts were read from frame differencing inside the preview pane plus stills.

## Measured structure of the promo inside the preview
| Part | Time | What happens |
|---|---|---|
| Hook | 0.0–1.5 s | Preview starts dark; first product macro lands ~0.6 s; 3–4 hard swaps by 1.5 s (macro detail, giant cropped type, product on a flat color field) |
| Promise | 1.5–6.9 s | Headline frames alternate with product hero shots; fast swaps every ~0.4–0.9 s around 3.3–4.3 s |
| Feature run | 6.9–16.9 s | Product hero, macro push-ins, big type ("2027"-style numerals), keyword headline; longer holds of 2–3 s with internal camera drift |
| Breather / process | 16.9–22.9 s | Dark UI cards (a list panel filling row by row), captions along the bottom of the promo |
| Payoff | 22.9–31.2 s | Exploded product view, macro details, statement type on a flat field with one highlighted phrase |
| End card | 31.2–34.3 s | Flat yellow field, circular diagram with labeled nodes, headline at top (~3.1 s hold) |

- Distinct picture changes inside the promo: about 22 over 34.3 s, average shot about 1.5 s. Early shots run 0.4–0.9 s; middle and late shots hold 2–4 s but never sit still.
- Music: onset analysis puts the pulse near 86 BPM (about 172 at double time). Energy lifts around 7.5 s. Most hard swaps land within ~2 frames of an onset; the longer holds carry continuous push-ins instead of cuts.

## Visual language (our words)
1. **Flat poster grounds that flip.** Each beat sits on one flat field: butter yellow (~#EDE786), pale ice blue (~#A9E0FC to #DCF2FD), or near-black (~#0D0C1B / #15131F). Ground changes happen on hard cuts, so the color flip itself is the transition.
2. **One hero object, big.** A single product render fills 45–80% of the frame height, centered or slightly low, often cropped by the frame edge on macro shots.
3. **Oversized grotesk type, often cropped.** Heavy geometric sans, near-black on light grounds and white on dark, very tight tracking. Hero words run ~180–300 px at 1080 wide and are sometimes cut by the frame or hidden behind the product (type as a layer behind the object).
4. **One highlight device.** A key word gets a solid marker box (dark box with yellow text, or yellow box with dark text). Secondary lines are small (~34–44 px) captions near the bottom, with one highlighted word.
5. **Macro push-ins.** Slow continuous zooms from ~1.0 to ~1.25–1.6 on a product detail, sometimes ending as an extreme crop that becomes the next shot's texture.
6. **Real UI as designed cards.** Dark rounded panels with thin strokes, list rows that fill in one by one with a check, file cards, and a circular node diagram. UI is shown straight-on, not in a device.
7. **Exploded / layered product.** The hero separates into parts stacked in depth, then reassembles. This is the one spectacle.
8. **Snappy easing.** Entrances are fast ease-outs (about 8–14 frames), exits are cuts, and holds drift slowly. Whip-blur transitions appear on a few seams only.

## Reproducible build numbers (1080x1920, 30 fps)
| Element | Spec | HyperFrames / GSAP build |
|---|---|---|
| Canvas | 1080x1920, safe area x 84–956, y 220–1535, inside the gate in `brand-qa.md` (Story: y 250–1535) | root `data-width=1080 data-height=1920` |
| Ground flip | hard cut on a beat; alternate light / light / dark; never two dark beats in a row unless the story wants weight | `tl.set('#ground',{backgroundColor:NEXT},cut)` |
| Palette | butter #EDE786, ice #BFE3FB, ink #0E0D16, near-black UI #15131F, one accent (brand accent only) | CSS variables |
| Hero headline | 150–220 px, weight 800, tracking -0.03em, line-height 0.92 | Inter Tight / Space Grotesk 800 |
| Giant cropped word | 260–340 px, may bleed past x edges by up to 8% | same face, `overflow:hidden` on stage |
| Caption line | 38–46 px, weight 600; highlight word in marker box | inline span with background |
| Type entrance | mask-reveal-up, y 110% -> 0, 0.30–0.42 s, `expo.out`, word stagger 0.04–0.06 s | wrap each word in `overflow:hidden` |
| Type exit | cut, or y 0 -> -40 with opacity 1 -> 0 over 0.12 s before the seam | `power2.in` |
| UI panel entrance | scale 0.92 -> 1.0, y 60 -> 0, 0.45 s, `expo.out`; slight 3D tilt rotateY -8deg -> 0 optional | `transformPerspective: 1400` |
| Camera push-in | scale 1.00 -> 1.12 over a 2–3 s hold, `sine.inOut`; macro beat 1.0 -> 1.45 over 0.8 s, `power2.inOut` | animate a wrapper, not the text directly if it softens |
| Punch-in on cut | incoming shot starts at 1.08 and settles to 1.00 in 0.25 s, `expo.out` | `fromTo` |
| Whip accent | x 0 -> -1080 with blur 0 -> 18 px over 0.18 s, max 2 per film | only if blur does not soften type |
| Row build in UI card | one row every 0.25–0.35 s, x -24 -> 0, opacity 0 -> 1, 0.22 s, `power3.out` | stagger |
| Cut cadence | hook: a change every 0.3–0.5 s for the first 1.5 s; body: every 1.5–2.5 s (3–5 beats); holds keep drifting | snap cuts to `beats.py` grid |
| End card | 2.5–3.0 s hold, logo settle scale 0.94 -> 1.0 in 0.4 s `expo.out`, ambient drift 1.0 -> 1.02 | official logos only |

## Adaptation rules for CGAI / KREW
- Real product captures only (screenshots or screen recordings of the live product). Never redraw UI.
- Keep the reference's rhythm and poster-ground flips, but use our brand palette and official logos. KREW Studio's own site is near-black with a coral accent (#FF5A36), which can serve as the dark ground and accent.
- Frame 0 must already show the hook headline and the product UI. No fade-in, no black frame.
- Branding gate: official new CGAI logo, verbatim "CGAI — Create. Generate. Automate. Innovate.", end line "@thecgaigroup · THE CGAI GROUP" for general CGAI/product clips, never "THE CGAI SIGNAL", no URL in the video.
