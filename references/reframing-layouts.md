# 9:16 Reframing Layouts (v5.13.0 / v5.14.0)

Layout compositor helpers in `scripts/layouts.py` for gaming, stream, podcast,
and social-campaign clips.

## Layouts

| Name | Description |
|------|-------------|
| `facecam-top` | Facecam strip on top (~30%), gameplay below |
| `facecam-bottom` | Gameplay on top, facecam strip below |
| `facecam-overlay` | Full-bleed gameplay + PiP facecam (default for GTA / BR) |
| `gameplay-only` | HUD-safe 9:16 crop of gameplay (no cam) |
| `split-2up` | Two stacked halves from one source |
| `stacked-2speaker` | Left/right source halves stacked vertically; **captions on the seam** |
| `blur-fit` | Contain foreground over blurred cover background |
| `face` | Talking-head style 9:16 face crop (steerable via active-speaker center) |

## Facecam box

Auto-detect: largest stable face near a **corner** across sampled frames
(OpenCV Haar when installed). Falls back to a **top-right corner preset**.

Manual override:

```bash
--facecam-rect 0.72,0.02,0.26,0.28   # normalized
# or
--facecam-rect 1400,40,400,280       # pixels
```

## HUD-safe crop

Gameplay crops inset from typical HUD edges and bias away from the facecam
rectangle so minimaps / wanted stars / kill feeds are less likely to dominate
the vertical frame.

## Safe-zone collision warnings

`safe_zone_collision()` checks placed regions against platform UI safe fractions
(top / bottom / left / right). Warnings are recorded on the layout JSON
(`safe_zone_warnings`) — they do not fail the render.

## Reaction punch-in

`punch_in_zoom(peak_t, clip_start, …)` builds an FFmpeg `zoompan` expression for
a short zoom around the highlight peak (useful on `gameplay-only` / `face`).

## Geometry-only usage

```bash
python3 scripts/layouts.py geometry \
  --layout facecam-overlay \
  --width 1920 --height 1080 \
  --facecam-rect 0.72,0.02,0.26,0.28 \
  --out layout.json

python3 scripts/layouts.py detect-facecam \
  --video vod.mp4 \
  --out facecam.json
```

## Active-speaker smoothing & snap (v5.14.0)

`scripts/active_speaker.py` drives virtual-camera crops for podcast /
multi-speaker layouts:

- **EMA + hysteresis** — small face jitter does not reframe (hold).
- **Instant snap** on **speaker change** or **shot change** — never seasick-pan
  across speakers.
- Default detector is a lightweight mouth-region + turn-cue heuristic.
- Optional `--asd lr-asd` when MIT LR-ASD is installed; graceful fallback when not.
- Layout hints:
  - `stacked-2speaker` → `caption_anchor: seam` (mid join)
  - `face` → active-speaker crop center
  - `split-2up` → emphasis on the more-active half

```bash
python3 scripts/active_speaker.py track --video talk.mp4 --asd off --out track.json
python3 scripts/active_speaker.py camera --track track.json --ema 0.35 --hysteresis 0.12 --out camera.json
```

`layouts.compute_layout_geometry(..., active_center=(cx, cy))` steers the `face`
crop from the camera path.

## Related

- Gaming mode workflow: `references/clipping-gaming.md`
- Podcast / social-campaign: `references/clipping-social-campaigns.md`
- Platform safe fractions: `scripts/presets.json` → `presets.*.safe`
