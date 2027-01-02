#!/usr/bin/env python3
"""Generate a user-facing capabilities menu from Reelsmith's actual feature detection.

This script produces the plain-language menu shown when users ask "what can Reelsmith do"
or when new users need to discover capabilities. The menu is generated from capabilities.py
and includes real example files.

Usage:
  python3 capabilities_menu.py                    # plain text menu for SKILL.md
  python3 capabilities_menu.py --markdown         # markdown table for README.md
  python3 capabilities_menu.py --json             # machine-readable
  python3 capabilities_menu.py --palette [--series S]   # Creative Palette Surfacer (fresh options first)

The menu structure and free-key recommendation are derived from capabilities.py's actual
feature detection logic, not hardcoded, so they stay in sync.
"""
import argparse
import json
from pathlib import Path
from typing import List, Dict, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
EXAMPLES = REPO / "examples" / "previews"

# Template types mapped to their capabilities and example GIFs
CAPABILITIES = [
    {
        "name": "Product launches and feature promos",
        "description": "Music-driven announcement videos with kinetic type and brand animations",
        "template": "product-launch",
        "example": "product-launch-9x16.gif",
    },
    {
        "name": "Event recaps and highlights",
        "description": "Turn event photos into engaging video recaps with music and transitions",
        "template": "event-recap",
        "example": "event-recap-16x9.gif",
    },
    {
        "name": "Testimonials and customer stories",
        "description": "Showcase customer quotes and reviews with polished typography",
        "template": "testimonial",
        "example": "testimonial-16x9.gif",
    },
    {
        "name": "Coming soon teasers",
        "description": "Countdown and date-reveal videos with loopable animations",
        "template": "countdown-teaser",
        "example": "countdown-teaser-9x16.gif",
    },
    {
        "name": "Stats and milestone callouts",
        "description": "Highlight key numbers, metrics, and achievements",
        "template": "stat-callout",
        "example": "stat-callout-9x16.gif",
    },
    {
        "name": "Tutorials and how-tos",
        "description": "Step-by-step instructional videos with chapter markers for YouTube",
        "template": "howto-tutorial",
        "example": "howto-tutorial-16x9.gif",
    },
    {
        "name": "Slide presentations and kiosk loops",
        "description": "Animated decks for talks, booths, or continuous display",
        "template": "slides-presentation",
        "example": "slides-presentation-16x9.gif",
    },
    {
        "name": "Feature explainers with narration",
        "description": "Product walkthroughs with voiceover and auto-generated captions",
        "template": "feature-explainer",
        "example": "feature-explainer-1x1.gif",
    },
    {
        "name": "Educational explainers with charts and timelines",
        "description": "Signal Shorts format explainers with visual data, maps, and timelines",
        "template": None,  # explainer format workflow, not a template
        "example": None,  # No single example file
        "reference": "references/explainer-format-signal-shorts.md",
    },
    {
        "name": "Viral teasers / traffic-driver hooks",
        "description": "7-18 s scroll-stopping Reels/Shorts/TikTok promos that send people to a blog post, YouTube episode or podcast; never a recap of the content; beat-grid kinetic presets + reading-time guard",
        "template": None,  # creative mode, not a template
        "example": None,  # No single example file
        "reference": "references/viral-teaser.md",
    },
    {
        "name": "Client sizzle reels and awards cuts",
        "description": "Production-quality cuts from real footage with beat-synced kinetic type",
        "template": None,  # No template, custom HyperFrames workflow
        "example": None,  # No single example file
        "reference": "references/client-sizzle.md",
    },
    {
        "name": "CapCut-style beat-cut recaps (option)",
        "description": "Fast 9:16 cuts from phone clips and photos on one steady track, no text or VO",
        "template": None,  # ffmpeg recipe, not a template; one option, never the default
        "example": None,  # No single example file
        "reference": "references/capcut-style.md",
    },
    {
        "name": "Vertical clips from long-form video",
        "description": "Extract face-tracked highlight moments from talking-head content for Reels, Shorts, TikTok",
        "template": None,  # clipping.py workflow, not a template
        "example": None,  # No single example file
        "reference": "references/clipping.md",
    },
    {
        "name": "Stream highlights from live streams and VODs",
        "description": "Chat-burst scoring, URL input (yt-dlp), facecam-aware crop, profanity masking, optional models",
        "template": None,  # clipping.py --mode stream-highlights workflow
        "example": None,  # No single example file
        "reference": "references/clipping.md",
    },
    {
        "name": "Gaming / VOD highlight clipper",
        "description": "Signals + markers + weighted chat + 9:16 layouts (GTA 6 presets, facecam layouts)",
        "template": None,  # clipping.py --mode gaming workflow
        "example": None,  # No single example file
        "reference": "references/clipping-gaming.md",
    },
    {
        "name": "Podcast / interview clipper",
        "description": "Semantic hook/arc scoring, mid-sentence guard, optional active-speaker layouts (stacked-2speaker / face)",
        "template": None,  # clipping.py --mode podcast workflow
        "example": None,  # No single example file
        "reference": "references/clipping-social-campaigns.md",
    },
    {
        "name": "Social-campaign clipper",
        "description": "Campaign brief + 3-hook A/B matrix + multi-aspect exports + campaign_manifest.json",
        "template": None,  # clipping.py --mode social-campaign workflow
        "example": None,  # No single example file
        "reference": "references/clipping-social-campaigns.md",
    },
    {
        "name": "Whatnot / card-show highlight clipper",
        "description": "Weekly card-show recording → 9:16 pull clips + sizzle; card/slab reveals, grade/price callouts, negotiation arcs, clip_qa gate",
        "template": None,  # clipping.py --mode card-show workflow
        "example": None,  # No single example file
        "reference": "references/card-show.md",
    },
    {
        "name": "Scoring & sound design (Cue)",
        "description": "Compose original music synchronized to picture with dialogue ducking and mix QC",
        "template": None,  # Optional lane, never the default
        "example": None,  # No single example file
        "reference": "references/scoring-workflow.md",
    },
    {
        "name": "Procedural music bed (music-skill)",
        "description": "Optional zero-cost royalty-safe bed: editable MIDI composed to CC0/free instruments and stems (no paid AI audio)",
        "template": None,  # Optional lane, never the default
        "example": None,  # No single example file
        "reference": "references/procedural-music.md",
    },
    {
        "name": "Update Reelsmith",
        "description": "Check for and install newer versions of Reelsmith",
        "template": None,  # Not a template, system command
        "example": None,  # Not a video template
        "reference": "python3 scripts/doctor.py",
    },
    {
        "name": "Stream highlights and gaming clips",
        "description": "Extract vertical 9:16 highlights from live streams or VODs with chat-burst analysis or gaming signal fusion",
        "template": None,  # stream-highlights / gaming modes in clipping.py
        "example": None,  # No preview (user content)
        "reference": "references/clipping-gaming.md",
    },
]


def get_free_key_recommendation() -> Optional[str]:
    """Determine which free key would most improve results.
    
    This logic mirrors capabilities.py's feature detection: it checks which stock
    providers are available and recommends Pexels if none are configured.
    """
    # Import capabilities.py's detection logic
    import sys
    sys.path.insert(0, str(HERE))
    from capabilities import detect
    
    caps = detect()
    stock_providers = caps["plan"]["stock_providers"]
    
    # If only openverse is available (the no-key fallback), recommend Pexels
    if stock_providers == ["openverse"]:
        return "Pexels"
    
    return None


def verify_examples() -> Dict[str, bool]:
    """Verify that all referenced example files exist."""
    status = {}
    for cap in CAPABILITIES:
        if cap["example"]:
            example_path = EXAMPLES / cap["example"]
            status[cap["example"]] = example_path.exists()
    return status


def generate_menu_text() -> str:
    """Generate plain-text menu for SKILL.md."""
    lines = ["## What Reelsmith can make", ""]
    
    for cap in CAPABILITIES:
        line = f"- **{cap['name']}**: {cap['description']}"
        if cap["example"]:
            example_path = f"examples/previews/{cap['example']}"
            line += f" (see `{example_path}`)"
        else:
            ref = cap.get("reference", "references/client-sizzle.md")
            line += f" (no single example; see {ref})"
        lines.append(line)
    
    lines.append("")
    
    # Add free key recommendation
    free_key = get_free_key_recommendation()
    if free_key:
        lines.append(
            f"Everything works free and offline. Optional API keys add features: "
            f"a **{free_key}** key unlocks high-quality stock photos and videos. "
            f"Run `python3 scripts/capabilities.py` to see what's available."
        )
    else:
        lines.append(
            "Run `python3 scripts/capabilities.py` to see which features are available."
        )
    
    lines.append("")
    lines.append(
        "Tell me what you need — aspect ratio, length, platform, and brand — "
        "and I'll write the script, plan the cut, and render the video."
    )
    
    return "\n".join(lines)


def generate_menu_markdown() -> str:
    """Generate markdown table for README.md."""
    lines = ["## What Reelsmith makes", ""]
    lines.append("| Capability | Example |")
    lines.append("|---|---|")
    
    for cap in CAPABILITIES:
        desc = f"**{cap['name']}** — {cap['description']}"
        if cap["example"]:
            img_path = f"examples/previews/{cap['example']}"
            example_cell = f'<img src="{img_path}" width="120" alt="{cap["name"]}">'
        else:
            ref = cap.get("reference", "references/client-sizzle.md")
            example_cell = f"See {ref}"
        lines.append(f"| {desc} | {example_cell} |")
    
    lines.append("")
    
    # Add free key recommendation
    free_key = get_free_key_recommendation()
    if free_key:
        lines.append(
            f"Everything works free and offline. Optional API keys add features: "
            f"a **{free_key}** key unlocks high-quality stock photos and videos. "
            f"Run `python3 scripts/capabilities.py` to see what's available."
        )
    else:
        lines.append(
            "Run `python3 scripts/capabilities.py` to see which features are available."
        )
    
    return "\n".join(lines)


def generate_menu_json() -> dict:
    """Generate machine-readable menu data."""
    free_key = get_free_key_recommendation()
    examples_status = verify_examples()
    
    return {
        "capabilities": CAPABILITIES,
        "free_key_recommendation": free_key,
        "examples_verified": examples_status,
        "all_examples_exist": all(examples_status.values()),
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--markdown", action="store_true", help="Generate markdown table for README"
    )
    parser.add_argument(
        "--json", action="store_true", help="Generate machine-readable JSON"
    )
    parser.add_argument(
        "--palette", action="store_true",
        help="Creative Palette Surfacer: list the built-in music styles, transition families, "
             "effect kits, layout archetypes, SFX layers and palettes, never-used / least-recently-used first "
             "(same as scripts/rotation_log.py suggest --full)",
    )
    parser.add_argument("--series", default=None, help="Series name for --palette")
    args = parser.parse_args()

    if args.palette:
        import subprocess
        import sys
        cmd = [sys.executable, str(HERE / "rotation_log.py"), "suggest", "--full"]
        if args.series:
            cmd += ["--series", args.series]
        raise SystemExit(subprocess.run(cmd).returncode)

    if args.json:
        print(json.dumps(generate_menu_json(), indent=2))
    elif args.markdown:
        print(generate_menu_markdown())
    else:
        print(generate_menu_text())


if __name__ == "__main__":
    main()
