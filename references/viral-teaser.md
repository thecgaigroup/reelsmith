# Viral teaser / traffic-driver hook (Reelsmith mode)

For short vertical promos (Instagram Reels, YouTube Shorts, TikTok) whose **only job is to send people to the real
thing**: a blog post, a YouTube episode, or a podcast episode. The teaser is **not the content**. It is a wrapper
that makes someone curious enough to go get the content.

Why this mode exists: recap-style promos (a 30 s cut of the episode opening, the article title on a logo cover, a
caption that restates the headline) tell the viewer everything, so there is no reason to click. Audience drop-off
in the first seconds is the failure mode — the promo needs a viral-style hook that is **not** the actual content.

Builds on the hook list in `scriptwriting.md` and the format ideas in the separate `short-form-hook-formats` skill.
Those describe how to open a piece of content. This mode is for a piece that **points away from itself**.

## When to use
- "Promo", "teaser", "drive traffic", "get people to the blog / YouTube / podcast", or an automated daily
  blog/episode promo for a social account.
- Source is a finished article, episode or video, and the deliverable is a 9:16 post that links to it.
- Not for: a self-contained explainer (use `explainer-format-signal-shorts.md`), a clip that IS the highlight
  (clipping lanes), or a product launch (`product-launch`).

Engine: HyperFrames by default (kinetic type, beat-cut stills). Remotion only if the teaser's type locks to a
voice line. Same gates as every job: `review.py`, `brand-qa.md`, `export.py`. Never auto-post.

## 1. Core principle: never summarize the article
1. Read the source once and pull out **the single most surprising thing**: a number, a reversal, a contradiction,
   a weird detail, a stake. Write it down as one sentence. That is the **seed**.
2. Build the teaser around the seed, **not around the article's structure**. Do not walk through points 1, 2, 3.
   Do not say what the post "covers", "breaks down" or "explains".
3. **Withhold the payoff.** The teaser raises one question and stops before the answer. The answer lives at the
   destination. If a viewer can learn the takeaway without clicking, the teaser failed.
4. **Stay true.** The seed must be in the source, and the destination must actually pay it off. No invented stats,
   quotes, or outrage the article does not support. Curiosity is fine; a bait that the destination does not
   deliver is not (it kills trust and watch-through on the next post).

## 2. Shape and timing (7–18 s total; default 12 s)
| Beat | Time | What happens |
|---|---|---|
| **Interrupt** | 0–1.5 s | Pattern interrupt on **frame 0**: the hook text or striking visual is already on screen and moving. No fade-in, no logo card, no title card, no show intro. |
| **Tension** | 1.5–8 s | Escalate the one question: show the odd visual, the number climbing, the contradiction. 2–4 cuts, on the beat. |
| **Turn / withhold** | 8 s – end minus 2 s | Get close to the answer, then cut away or freeze just before it ("…and that's not even the weird part"). |
| **Destination** | last 1.5–2.5 s | One end card: destination verb + where. Brand mark small, never the headline. |

- Length: **7–18 s**. Over 18 s needs a written reason. Never 30 s for a teaser.
- Pace: a visual change at least every 1.5–2 s. No freeze over 1.5 s except a deliberate withhold beat (max 1 s).
- **Works muted:** every hook word is burned-in kinetic type, readable on a phone at arm's length, inside the
  Reels/Shorts/TikTok safe zones (`platform-specs.md`). Sound (a hit, riser, record scratch, whoosh) adds punch but
  must never carry the hook alone.
- On-screen text: **3–7 words per beat**, at most 2 lines. One accent color on the key word.
- Frame 0 doubles as the grid cover on Instagram: it must be bright enough, and the hook must be legible in the
  3:4 center crop. A logo may sit small in a corner; it is never the subject of frame 0.

## 3. The 0–1.5 s pattern interrupt
Pick one visual interrupt and one text interrupt; they land together on frame 0 or within 0.3 s.
- **Visual interrupts:** hard punch-in (scale 1.0 → 1.15 in 4–6 frames), a smash cut from a dull frame to a wild
  one, a number already mid-count, an object crossing the frame, a freeze-frame with a circle/arrow on the odd
  detail, a headline visibly crossed out.
- **Text interrupts:** a 2–6 word line that creates a gap: a contradiction ("Cheaper. And worse."), a direct
  callout ("Stop doing this with AI."), a half-sentence ("The part nobody priced in:"), a number with no context
  ("$81B. Gone where?").
- **Banned openings:** logo or brand bumper, episode title card, "New episode", "In today's post", "Today we…",
  "CGAI Signal:", "Welcome back", a slow Ken Burns zoom on a stock image with the headline on top, the first
  sentence of the article or the episode transcript used as-is.

## 4. Viral-wrapper archetypes (pick ONE per teaser)
Each archetype is a **wrapper**: it can be built from the seed without retelling the piece. Rotate them across a
daily series so no two consecutive posts use the same one. Write **3 hook options** from at least 2 archetypes and
pick the sharpest (same habit as `scriptwriting.md`).

1. **Contrarian cold-take.** State the opposite of what the audience assumes, flat and confident.
   *"Everyone says AI is saving them money."* → beat → *"Their invoices disagree."*
2. **Live failure / before-after visual.** Open on the broken, dull or wrong version, snap to the fixed or
   surprising version, then cut before explaining how. Good for how-tos and tool posts.
3. **Overheard / hot-mic tension.** Frame it as something said that wasn't meant to be heard: a quote pulled from
   the episode, set as a caption over a paused, zoomed frame, with a "wait, did they just say…" beat. Use only
   real quotes from the source.
4. **Absurd analogy / meme-adjacent visual.** Explain the stake through one ridiculous but accurate comparison,
   shown visually ("This pricing model is a gym membership that charges you for leaving."). Keep it on topic;
   random meme bait buys views and loses the click.
5. **"Everyone's doing X wrong": one-fact bomb.** A single specific mistake plus the promise that the fix is at
   the destination. *"Most teams measure AI ROI with the wrong number."*
6. **Wait until you see the number.** A real, sourced figure counts up or slams in with no context, and the
   teaser ends on "here's why" without the why. *"21%. That's the whole story? Not even close."*

Optional add-on for any archetype: **Push into the screen** (a phone showing the article, a tap on one line, the
camera pushes in). Borrow from `short-form-hook-formats` when available; keep it under 2 s.

## 5. Destination end card (last 1.5–2.5 s)
- One verb, one destination: **"Full story: link in bio"**, **"Watch the full episode on YouTube"**, **"Hear the
  rest on the podcast"**. Match the destination the post actually links to.
- Name the payoff without giving it: "Why, in the full breakdown." Not a summary sentence.
- Small brand mark allowed here. Hold at least 1.5 s. Do not stack three destinations on one card.
- Never use a leftover or default payoff line from another episode; the end card text is written per teaser.

## 6. Caption and CTA rules
- **1–2 short lines, about 150 characters max** before hashtags. The first line is a curiosity line, not the
  article title.
- Line 2 (optional): the single destination CTA ("Full story at the link in bio."). One destination only.
- 0–3 relevant hashtags. No emoji walls (at most one emoji).
- **Never** paste the article summary, the episode description, the headline plus a bare list of links
  ("Read: … Watch: … Listen: …"), or "CGAI Signal: <title>".
- Links: Instagram and TikTok captions do not make URLs clickable, so say "link in bio" (or the platform's link
  feature) rather than printing a URL, unless the posting setup puts the link somewhere clickable.
- Examples:
  - Good: *"They spent $81B and measured the wrong thing. The real number is in our bio."*
  - Bad: *"CGAI Signal: AI ROI gap, what McKinsey found in 2026. Read: blog… Watch: youtube… Listen: podcast…"*

## 7. Anti-boring Creative QA (reject before render, and again before delivery)
Run this on the script/storyboard before rendering, and on `phone_mute.jpg` / `scenes.jpg` from
`review.py check` after the draft. **Any FAIL sends the draft back for a rewrite; do not "fix in post".**

| # | Check | FAIL if |
|---|---|---|
| T1 | Frame 0 interrupt | Frame 0 is a logo, title card, brand bumper, black/dark frame, or has no readable hook text/visual |
| T2 | Hook by 1.5 s | The hook line is not fully readable by 1.5 s, or only makes sense with sound |
| T3 | Not a summary | The teaser states the article's takeaway, lists its points, or could replace reading it |
| T4 | One tension | More than one question/claim competes, or there is no open question at all |
| T5 | Payoff withheld | The answer, the number's meaning, or the fix is revealed before the end card |
| T6 | Length | Longer than 18 s (without a written reason), or shorter than 7 s |
| T7 | Pace | Any stretch over 2 s with no visual change (except one withhold beat of up to 1 s) |
| T8 | Text load | Any beat over 7 words or 2 lines; text outside safe zones; unreadable at phone width |
| T9 | Banned phrases | "In today's post", "New episode", "Today we", "We discuss", "Check out", "CGAI Signal:", "Welcome" anywhere on screen |
| T10 | Source excerpt | On-screen text or VO is the article headline or the first sentence of the transcript, unchanged |
| T11 | Truth | Any stat, quote or claim not in the source, or a tease the destination does not pay off |
| T12 | End card | Missing, under 1.5 s, names more than one destination, gives the payoff away, or shows a default/leftover line |
| T13 | Caption | Over 2 lines or ~150 characters before hashtags, opens with the title or "CGAI Signal:", or is a list of links |
| T14 | Variety | Same archetype as the previous post in a daily series |
| T15 | Scroll test | A fresh reviewer, muted, at phone width, would not stop in the first 1.5 s, or cannot say what they'd click for |

Score the hook, tension, withhold and destination 1–10 each (brand-qa style). Ship at 8+ on every row.

## 8. Teaser brief (fill before building)
```
Source: <blog / YouTube / podcast URL>        Destination: <one of blog | YouTube | podcast>
Seed (one sentence, the most surprising thing in the source):
Open question the teaser leaves:
Archetype (1–6):            Previous post's archetype:
Hook options (3, from 2+ archetypes):
  A)
  B)
  C)
Beats: 0–1.5 s interrupt | tension | turn/withhold | end card      Total length (7–18 s):
On-screen text per beat (≤7 words):
Sound: <hit / riser / music bed, license>
Caption (≤2 lines) + CTA:
QA: T1–T15 pass/fail
```

## 9. Notes for automated pipelines
- An automated daily promo (for example Instagram blog or episode promos) should call this mode, render
  through Reelsmith, and run T1–T15 as a blocking gate before publish. A pipeline that renders its own
  standalone Remotion composition is outside this mode.
- Keep the existing delivery gates (first-frame brightness, safe zones, loudness, account guards, receipts).
  This mode adds the creative gate; it does not replace them.
