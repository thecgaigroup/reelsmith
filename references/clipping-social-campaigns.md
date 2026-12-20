# Podcast & Social-Campaign Clipping (v5.14.0)

Semantic hook/arc scoring, active-speaker tracking, 3-hook A/B variants, and
multi-aspect batch exports for podcasts / interviews and brand social campaigns.

## When to use

| Mode | Use for |
|------|---------|
| `--mode podcast` | Interviews, multi-host podcasts, panel talks — complete-thought clips with hook scoring |
| `--mode social-campaign` | Brand / creator campaigns that need a brief, disclosures, A/B hooks, and multi-aspect delivery |

Prefer **default** clipping for single talking-head tutorials. Prefer
**stream-highlights** / **gaming** for live chat VODs.

## Podcast quick start

```bash
python3 scripts/clipping.py process episode.mp4 \
  --out output/podcast_clips \
  --mode podcast \
  --transcript words.json \
  --layout stacked-2speaker \
  --asd off \
  --llm-rerank none
```

### Selection rules

- Every clip is a **complete thought**: setup → tension → payoff (sentence/topic segmentation in `semantic_clips.py`).
- **First 1.5–3 s hook** scoring: question, bold claim, number, contrast, mid-sentence drop-in, reaction-first.
- **Mid-sentence / dangling-connector guard**: candidates that end mid-sentence are rejected; boundaries snap/extend to the next sentence end within `--max-clip`.
- Dead-air & filler pruning via FFmpeg `silencedetect` (default) or optional Silero VAD; natural pauses under ~0.35 s are kept.
- `--llm-rerank none|ollama` — default **none** ($0 heuristic). Ollama is opt-in and falls back gracefully.

### Active speaker (`active_speaker.py`)

- Default: lightweight mouth-region motion + speaker-turn cues.
- Optional `--asd lr-asd` (MIT LR-ASD) when installed; graceful fallback when missing.
- Virtual camera: **EMA + hysteresis** (no jitter) and **instant snap** on shot change or speaker change (never seasick pans).
- Feeds layouts: `stacked-2speaker` (captions on seam), single active-speaker `face` crop, `split-2up`.

## Social-campaign quick start

```bash
python3 scripts/clipping.py process master.mp4 \
  --out output/campaign \
  --mode social-campaign \
  --transcript words.json \
  --brief campaign_brief.json \
  --hooks 3 \
  --aspects 9:16,4:5,1:1,16:9
```

### Campaign brief schema (`campaign_brief.json`)

```json
{
  "disclosure_text": "#ad Paid partnership with ExampleCo",
  "required_handles": ["@brand", "@creator"],
  "approved_moments": [{"t": 12.0, "end": 40.0}, 55.0],
  "do_not_use": [{"start": 90.0, "end": 120.0}],
  "banned": [],
  "caption_style": "pop",
  "music_rule": "licensed_or_none",
  "brand_logo": "logo.png",
  "logo_placement": "top-left-safe",
  "handle_placement": "bottom-safe",
  "disclosure_from_frame_0": true
}
```

Required: `disclosure_text`, `required_handles`. `disclosure_from_frame_0` must stay **true**.

### 3-hook A/B matrix (`--hooks 3`)

Same body, three hook variants:

| ID | Label |
|----|-------|
| `hook_original` | Original open |
| `hook_text_overlay` | Text hook overlay (1.5–3 s) |
| `hook_cold_open` | Cold-open / reaction flash-forward from near the payoff |

### Multi-aspect exports (`--aspects`)

Supported: `9:16`, `4:5`, `1:1`, `16:9`.

When multiple **vertical** platforms are targeted (Shorts / Reels / TikTok), logo,
handle, and caption placements use the **intersection** of their safe zones so
one master stays clear on every app UI.

### Disclosure & music / rights

- Disclosure text is on from **frame 0** (sidecar `disclosure.txt` + manifest flag).
- Brand logo / handle must sit inside safe zones (`brand_lock` check).
- `music_rule` common values: `licensed_or_none`, `licensed`, `none`, `royalty_free`, `muted`, `library`.
- Only process media you have rights to use; URL inputs still require `--rights-confirmed` on other modes.

### Batch throughput & manifest

Writes `campaign_manifest.json` (`schema: reelsmith.campaign_manifest.v1`) with
variant IDs × aspects, disclosure, handles, music rule, and brand lock results.

## Hook templates (copy starters)

- Question: “Why does everyone still …?”
- Bold claim: “Never ship without talking to users.”
- Number: “One change 3×’d replies.”
- Contrast: “Most creators do X. The ones who grow do Y.”
- Reaction-first: “Wait — watch this reaction.”
- Mid-drop-in: “…and that’s when it broke.”

## Review checklist

- [ ] Clip starts on a hook within 1.5–3 s
- [ ] Clip ends on a complete sentence / payoff (no dangling “and/so/because”)
- [ ] Captions readable; on `stacked-2speaker`, captions sit on the seam
- [ ] Virtual camera never pans across speakers (snap only)
- [ ] Campaign: disclosure visible from frame 0; required handles present
- [ ] Campaign: logo/handle inside safe-zone intersection for all vertical aspects
- [ ] Campaign: banned moments excluded; music rule followed
- [ ] `campaign_manifest.json` lists every variant_id × aspect

## Related

- Layouts / ASD snap rules: `references/reframing-layouts.md`
- Mode table: `references/clipping.md`
- Gaming mode (separate): `references/clipping-gaming.md`
