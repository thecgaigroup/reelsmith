# Gaming Clipping Mode (v5.13.0)

Extract vertical 9:16 highlights from gaming streams and VODs using fused
audio/visual signals, creator markers, weighted chat, and optional HUD OCR.

## When to use

**Use for:** local VODs / recordings you have rights to; Twitch / YouTube gaming
streams with or without chat JSON; GTA / open-world chaos, FPS multi-kills,
battle-royale fights, sports peaks.

**Prefer stream-highlights instead when:** you only have chat bursts and want the
simpler v5.5 path (still fully supported; defaults unchanged).

**Prefer default clipping when:** talking-head interviews / tutorials (face crop).

## Quick start

```bash
python3 scripts/clipping.py process vod.mp4 \
  --out output/gta_clips \
  --mode gaming \
  --game gta \
  --layout facecam-overlay \
  --chat chat.json \
  --markers markers.csv \
  --chat-lead 8
```

Optional TwitchDownloaderCLI finished-VOD chat:

```bash
python3 scripts/clipping.py process vod.mp4 \
  --out output/clips \
  --mode gaming \
  --game fps \
  --twitch-vod-chat twitch_chat.json
```

## Games (`--game`)

| Value | Focus | Notes |
|-------|--------|------|
| `gta` | GTA 6 / open-world | Ranks chases, crashes, ragdoll, wanted escalation, NPC chaos highest. **12–25 s** chaos clips, **25–45 s** tips. Cutscenes / spoilers down-ranked and flagged for review (Rockstar-style creator policy). |
| `fps` | Arena shooters | Onset / gunfire heavy; facecam-top default |
| `battle-royale` | BR fights / victories | Zone fights, eliminations |
| `sports` | Sports / racing | Goals, crashes, overtakes |
| `story` | Story SP | Spoilers heavily flagged for review |
| `any` | Generic gaming | Balanced defaults |

Presets live under `gaming.games.*` in `scripts/presets.json`.

## Signal stack (`signals.py`)

Writes `signals.json` (per-second):

- Baseline-relative loudness jumps
- Raised-voice band energy (2–4 kHz)
- Onset / transient density (explosions, gunfire, crashes)
- Motion energy (OpenCV optical flow when available; else FFmpeg / stdlib frame-diff)
- Flash frames + scene-cut density
- Letterbox / cutscene heuristics

Default deps: **FFmpeg + Python stdlib**. NumPy / OpenCV optional accelerators.

## Markers (`markers.py`)

Merged sources:

- OBS / container chapters (`ffprobe`)
- Marker CSV (`time,label`)
- Twitch marker JSON exports
- Spoken “clip it” / “clip that” / `!clip` in `words.json`

Nearby markers boost candidate scores.

## Chat (`chat_scoring.py`)

Weighted emotes / keywords: `KEKW`, `OMEGALUL`, `LULW`, `PogChamp` / `POG`,
`CLIP IT`, `W`, `!clip`, …

`--chat-lead` clamps to **6–25 s**. Stream-highlights keeps its historical
**6 s** default when the flag is omitted.

## HUD OCR (`hud_events.py`, optional)

Per-game ROI templates + Tesseract (`pytesseract` or CLI). Graceful no-op when
OCR is missing. Emits `wasted`, `wanted_stars`, kill-feed, mission banners, and
spoiler / cutscene flags. Enable with `--hud` on `clipping.py`.

## Layouts

See **`references/reframing-layouts.md`** for `facecam-*`, `gameplay-only`,
`split-2up`, `stacked-2speaker`, `blur-fit`, `face`, facecam auto-detect, and
safe-zone warnings.

## Policy note (GTA / story)

Automated pipelines must **not** silently publish cinematic story spoilers.
Reelsmith down-ranks cutscene / spoiler moments and writes `NEEDS_REVIEW.txt`
beside flagged clips so a human can decide.

## Rights

URL input still requires `--rights-confirmed`. You are responsible for platform
ToS and publisher / creator policies.
