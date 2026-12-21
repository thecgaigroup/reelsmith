#!/usr/bin/env python3
"""Long-form to vertical 9:16 clipping pipeline.

  clipping.py process VIDEO --out OUTPUT_DIR [--min-clip 10] [--max-clip 60] [--top-n 5]
      [--vfr-guard average|sampled|off] [--accurate-cuts]
  clipping.py process VIDEO --out DIR --mode stream-highlights [--chat chat.json]
  clipping.py process VIDEO_OR_FOLDER --out DIR --mode card-show --all-moments --sizzle
      [--framing card] [--clean-voice] [--vo none|kokoro]
      [--card-metadata grades.json] [--ocr-callouts] [--voice-isolator]
      [--no-card-visuals] [--no-clip-qa]
  clipping.py process VIDEO --out DIR --mode gaming --game gta
      [--chat chat.json] [--twitch-vod-chat vod.json] [--markers markers.csv]
      [--layout facecam-overlay] [--facecam-rect x,y,w,h] [--chat-lead 8]
  clipping.py process VIDEO --out DIR --mode podcast --transcript words.json
      [--layout stacked-2speaker] [--asd off|lr-asd] [--llm-rerank none]
  clipping.py process VIDEO --out DIR --mode social-campaign --transcript words.json
      --brief campaign_brief.json [--hooks 3] [--aspects 9:16,4:5,1:1,16:9]

Workflow (default):
1. Transcribe video (reuses parakeet/WhisperX if available)
2. Detect highlight moments using transcript + audio energy
3. Track faces and generate 9:16 crop windows
4. Export clips with face-tracked crops
5. Generate captions for each clip (shifted to clip timecode)
6. Review each clip (aspect, duration, quality)

Card-show mode: lexicon + baseline-relative energy → clips/ + moments.json + optional sizzle/.
See references/card-show.md.

Gaming mode: signals + markers + weighted chat + 9:16 layouts (incl. GTA 6 presets).
See references/clipping-gaming.md and references/reframing-layouts.md.

Podcast mode: semantic hook/arc scoring + active-speaker layouts.
See references/clipping-social-campaigns.md.

Social-campaign mode: campaign brief + 3-hook A/B + multi-aspect exports + campaign_manifest.json.
See references/clipping-social-campaigns.md.

Output structure:
  OUTPUT_DIR/
    highlights.json           # Detected highlights with scores
    tracking.json             # Face tracking data
    clip_001/
      video.mp4              # 9:16 clipped video
      captions.srt           # Shifted captions
      captions.ass           # ASS for burn-in
      burned.mp4             # Final with burned captions
      review/                # review.py outputs
    clip_002/
      ...
    summary.json             # Overall summary
"""
import argparse, json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Set by main() from --vfr-guard / --accurate-cuts; extract_clip reads these.
_VFR_GUARD = "average"
_ACCURATE_CUTS = False

def run_cmd(cmd, check=True):
    """Run command and return result."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"Command failed: {' '.join(str(c) for c in cmd)}", file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        sys.exit(1)
    return result

def transcribe_video(video_path, output_path):
    """Transcribe video using captions.py estimate or external tools."""
    print("Checking for existing transcript...", file=sys.stderr)
    
    # Check if transcript already exists
    if output_path.exists():
        print(f"Using existing transcript: {output_path}", file=sys.stderr)
        return
    
    print("Note: Automatic transcription requires parakeet or WhisperX (not yet implemented)", 
          file=sys.stderr)
    print("For now, provide a words.json transcript with --transcript option", file=sys.stderr)
    sys.exit(1)

def extract_clip(video_path, start, end, output_path, vfr_guard=None, accurate=None):
    """Extract clip segment using ffmpeg with a VFR-aware smart cut.

    Default: stream-copy when the source looks constant-frame-rate; re-encode
    when the VFR guard fires or accurate=True. Falls back to the historic
    stream-copy command if clip_cut_qa is unavailable.
    """
    if vfr_guard is None:
        vfr_guard = _VFR_GUARD
    if accurate is None:
        accurate = _ACCURATE_CUTS
    try:
        sys.path.insert(0, str(HERE))
        import clip_cut_qa
        result = clip_cut_qa.cut_segment(
            video_path, float(start), float(end), output_path,
            accurate=accurate, vfr_mode=vfr_guard,
        )
        if result.get("vfr_reason"):
            print(f"VFR guard: {result['vfr_reason']} (mode={result.get('mode')})",
                  file=sys.stderr)
        return result
    except Exception as exc:
        print(f"Warning: smart cut unavailable ({exc}); falling back to stream copy",
              file=sys.stderr)
        duration = end - start
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-t", str(duration),
            "-i", str(video_path),
            "-c", "copy",
            str(output_path)
        ]
        run_cmd(cmd)
        return {"status": "ok", "mode": "copy", "fallback": True}

def shift_captions(words, offset):
    """Shift caption timings by offset seconds."""
    shifted = []
    for w in words:
        shifted.append({
            "text": w["text"],
            "start": max(0, w["start"] - offset),
            "end": max(0, w["end"] - offset)
        })
    return shifted

def shift_srt_pysubs2(srt_path, offset_seconds, output_path):
    """Shift SRT file using pysubs2."""
    try:
        import pysubs2
    except ImportError:
        print("Warning: pysubs2 not available, using fallback shift", file=sys.stderr)
        # Fallback: manual shift (simplified)
        return shift_srt_manual(srt_path, offset_seconds, output_path)
    
    subs = pysubs2.load(str(srt_path))
    
    # Shift all events
    offset_ms = int(offset_seconds * 1000)
    subs.shift(ms=offset_ms)
    
    subs.save(str(output_path))

def shift_srt_manual(srt_path, offset_seconds, output_path):
    """Manual SRT shift fallback."""
    import re
    
    content = Path(srt_path).read_text()
    offset_ms = int(offset_seconds * 1000)
    
    def shift_timestamp(match):
        """Shift a timestamp string."""
        h, m, s, ms = match.groups()
        total_ms = (int(h) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms)
        total_ms = max(0, total_ms + offset_ms)
        
        new_h = total_ms // 3600000
        new_m = (total_ms % 3600000) // 60000
        new_s = (total_ms % 60000) // 1000
        new_ms = total_ms % 1000
        
        return f"{new_h:02d}:{new_m:02d}:{new_s:02d},{new_ms:03d}"
    
    # Replace timestamps
    pattern = r'(\d{2}):(\d{2}):(\d{2}),(\d{3})'
    shifted = re.sub(pattern, shift_timestamp, content)
    
    Path(output_path).write_text(shifted)

def process_clip(video_path, highlight, clip_dir, words, tracking_data):
    """Process a single clip: extract, crop, captions, review."""
    clip_dir.mkdir(parents=True, exist_ok=True)
    
    start = highlight["start"]
    end = highlight["end"]
    duration = end - start
    
    print(f"\nProcessing clip: {start:.1f}s - {end:.1f}s ({duration:.1f}s)", file=sys.stderr)
    print(f"  Hook: {highlight['hook']}", file=sys.stderr)
    print(f"  Score: {highlight['score']:.2f} ({highlight['reason']})", file=sys.stderr)
    
    # Step 1: Extract raw clip
    raw_clip = clip_dir / "raw.mp4"
    print("  Extracting segment...", file=sys.stderr)
    extract_clip(video_path, start, end, raw_clip)
    
    # Step 2: Apply face-tracked crop
    cropped_clip = clip_dir / "video.mp4"
    print("  Applying face-tracked 9:16 crop...", file=sys.stderr)
    apply_clip_crop(raw_clip, tracking_data, start, end, cropped_clip)
    
    # Step 3: Generate shifted captions
    print("  Generating captions...", file=sys.stderr)
    clip_words = [w for w in words if start <= w["start"] < end]
    shifted_words = shift_captions(clip_words, start)
    
    words_json = clip_dir / "words.json"
    words_json.write_text(json.dumps(shifted_words, indent=2))
    
    # Build captions
    captions_cmd = [
        "python3", str(HERE / "captions.py"), "build",
        "--words", str(words_json),
        "-o", str(clip_dir / "captions"),
        "--profile", "social",
        "--aspect", "9:16"
    ]
    run_cmd(captions_cmd)
    
    # Step 4: Burn captions
    if (clip_dir / "captions.ass").exists():
        print("  Burning captions...", file=sys.stderr)
        burned_clip = clip_dir / "burned.mp4"
        burn_cmd = [
            "python3", str(HERE / "captions.py"), "burn",
            str(cropped_clip),
            str(clip_dir / "captions.ass"),
            "-o", str(burned_clip)
        ]
        run_cmd(burn_cmd)
    
    # Step 5: Review
    review_dir = clip_dir / "review"
    print("  Running review checks...", file=sys.stderr)
    final_clip = clip_dir / "burned.mp4" if (clip_dir / "burned.mp4").exists() else cropped_clip
    
    review_cmd = [
        "python3", str(HERE / "review.py"), "check",
        str(final_clip),
        "--out", str(review_dir),
        "--preset", "reels",
        "--expect-seconds", str(int(duration))
    ]
    run_cmd(review_cmd)
    
    print(f"  ✓ Clip complete: {final_clip}", file=sys.stderr)
    
    return {
        "clip_dir": str(clip_dir),
        "highlight": highlight,
        "video": str(final_clip),
        "captions_srt": str(clip_dir / "captions.srt") if (clip_dir / "captions.srt").exists() else None,
        "review_dir": str(review_dir)
    }

def apply_blur_fit(input_video, output_video, width=1080, height=1920):
    """Fit source into 9:16 with blurred background (export.py pad-blur style)."""
    vf = (
        f"split[a][b];"
        f"[a]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=30:3,eq=brightness=-0.08[bg];"
        f"[b]scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(input_video),
        "-vf", vf,
        "-c:a", "aac", "-b:a", "192k",
        str(output_video),
    ]
    run_cmd(cmd)


def apply_clip_crop(input_video, tracking_data, start_time, end_time, output_video,
                    framing="face"):
    """Apply crop / framing for a specific time segment.

    framing:
      face — face-tracked 9:16 crop (default stream/talking-head)
      card / blur-fit — blurred-background 9:16 fit (overhead / hands-on-cards)
      auto — face if tracks exist, else blur-fit
    """
    framing = (framing or "face").lower()
    tracks = (tracking_data or {}).get("tracks") or []
    if framing == "auto":
        framing = "face" if tracks else "blur-fit"
    if framing in ("card", "blur-fit"):
        apply_blur_fit(input_video, output_video)
        return

    crop_windows = (tracking_data or {}).get("crop_windows", [])
    fps = (tracking_data or {}).get("fps") or 30

    # Find crop window for the middle of the segment
    mid_time = (start_time + end_time) / 2
    mid_frame = int(mid_time * fps)

    # Find nearest crop window
    crop_window = None
    for cw in crop_windows:
        if cw["frame"] >= mid_frame:
            crop_window = cw
            break

    if not crop_window and crop_windows:
        crop_window = crop_windows[-1]

    if not crop_window:
        print("Warning: No crop window found, using blur-fit", file=sys.stderr)
        apply_blur_fit(input_video, output_video)
        return

    x, y, w, h = crop_window["x"], crop_window["y"], crop_window["w"], crop_window["h"]
    crop_filter = f"crop={w}:{h}:{x}:{y}"

    # Apply crop and scale to 1080x1920 (vertical 9:16 format)
    cmd = [
        "ffmpeg", "-y", "-i", str(input_video),
        "-vf", f"{crop_filter},scale=1080:1920",
        "-c:a", "copy",
        str(output_video)
    ]
    run_cmd(cmd)


def resolve_video_source(video_source, work_dir=None):
    """Accept a single file or a folder of clips; folder → concat into one temp mp4."""
    path = Path(video_source)
    if path.is_file():
        return str(path)
    if path.is_dir():
        clips = sorted(
            list(path.glob("*.mp4")) + list(path.glob("*.mov")) + list(path.glob("*.mkv"))
        )
        if not clips:
            raise SystemExit(f"No video files found in folder: {path}")
        if len(clips) == 1:
            return str(clips[0])
        work_dir = Path(work_dir or tempfile.mkdtemp(prefix="reelsmith_concat_"))
        work_dir.mkdir(parents=True, exist_ok=True)
        lst = work_dir / "concat.txt"
        lines = []
        for c in clips:
            p = str(c.resolve()).replace("'", "'\\''")
            lines.append(f"file '{p}'")
        lst.write_text("\n".join(lines) + "\n")
        out = work_dir / "concat_source.mp4"
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(lst),
            "-c", "copy", str(out),
        ])
        print(f"Concatenated {len(clips)} clips → {out}", file=sys.stderr)
        return str(out)
    return str(video_source)


def make_contact_sheet(video_path, out_jpg, cols=3, rows=3):
    """Quick human-review contact sheet via ffmpeg tile."""
    rate = max(0.1, 1.0 / max(1.0, (cols * rows)))
    # Sample evenly across the file
    dur_r = run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)
    ], check=False)
    try:
        duration = float((dur_r.stdout or "30").strip() or 30)
    except ValueError:
        duration = 30.0
    fps = (cols * rows) / max(duration, 1.0)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
        "-vf", f"fps={fps:.5f},scale=320:-2,tile={cols}x{rows}:padding=4:margin=4:color=0x111111",
        "-frames:v", "1", "-q:v", "3", str(out_jpg),
    ], check=False)

def process_video(video_path, output_dir, transcript_path=None, 
                 min_clip=10, max_clip=60, top_n=5):
    """Main processing pipeline."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"Processing {video_path}", file=sys.stderr)
    print(f"Output directory: {output_dir}", file=sys.stderr)
    
    # Step 1: Transcribe or load transcript
    if transcript_path and Path(transcript_path).exists():
        words_json = output_dir / "transcript.json"
        shutil.copy(transcript_path, words_json)
        print(f"Using provided transcript: {transcript_path}", file=sys.stderr)
    else:
        words_json = output_dir / "transcript.json"
        transcribe_video(video_path, words_json)
    
    # Load words
    words_data = json.loads(words_json.read_text())
    if isinstance(words_data, dict):
        words = words_data.get("words", [])
    else:
        words = words_data
    
    print(f"Loaded {len(words)} words from transcript", file=sys.stderr)
    
    # Step 2: Detect highlights
    print("\nDetecting highlights...", file=sys.stderr)
    highlights_json = output_dir / "highlights.json"
    highlights_cmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--transcript", str(words_json),
        "--out", str(highlights_json),
        "--min-clip", str(min_clip),
        "--max-clip", str(max_clip),
        "--top-n", str(top_n)
    ]
    run_cmd(highlights_cmd)
    
    highlights = json.loads(highlights_json.read_text())
    print(f"Found {len(highlights)} highlights", file=sys.stderr)
    
    # Step 3: Face tracking
    print("\nPerforming face tracking...", file=sys.stderr)
    tracking_json = output_dir / "tracking.json"
    facetrack_cmd = [
        "python3", str(HERE / "facetrack.py"), "detect",
        str(video_path),
        "--out", str(tracking_json),
        "--aspect", "9:16"
    ]
    run_cmd(facetrack_cmd)
    
    tracking_data = json.loads(tracking_json.read_text())
    
    # Step 4: Process each clip
    print(f"\nProcessing {len(highlights)} clips...", file=sys.stderr)
    results = []
    
    for i, highlight in enumerate(highlights, 1):
        clip_dir = output_dir / f"clip_{i:03d}"
        try:
            result = process_clip(video_path, highlight, clip_dir, words, tracking_data)
            results.append(result)
        except Exception as e:
            print(f"Error processing clip {i}: {e}", file=sys.stderr)
            results.append({
                "clip_dir": str(clip_dir),
                "highlight": highlight,
                "error": str(e)
            })
    
    # Step 5: Generate summary
    summary = {
        "source_video": str(video_path),
        "highlights_count": len(highlights),
        "clips_processed": len([r for r in results if "error" not in r]),
        "clips_failed": len([r for r in results if "error" in r]),
        "tracks_found": len(tracking_data.get("tracks", [])),
        "clips": results
    }
    
    summary_json = output_dir / "summary.json"
    summary_json.write_text(json.dumps(summary, indent=2))
    
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"Processing complete!", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    print(f"Highlights: {summary['highlights_count']}", file=sys.stderr)
    print(f"Clips processed: {summary['clips_processed']}", file=sys.stderr)
    print(f"Clips failed: {summary['clips_failed']}", file=sys.stderr)
    print(f"Face tracks: {summary['tracks_found']}", file=sys.stderr)
    print(f"\nOutput: {output_dir}", file=sys.stderr)
    print(f"Summary: {summary_json}", file=sys.stderr)
    
    return summary

def fetch_stream_url(url, rights_confirmed=False):
    """Fetch stream URL using yt-dlp (lazy import, optional dependency).
    
    Args:
        url: Stream URL (YouTube, Twitch, etc.)
        rights_confirmed: User must confirm rights to use content
        
    Returns:
        Local file path after download
        
    Raises:
        SystemExit: If rights not confirmed (exits before any import or fetch)
    """
    # CRITICAL: Check rights BEFORE any import or network operation
    if not rights_confirmed:
        print("ERROR: --rights-confirmed is required for URL input", file=sys.stderr)
        print("You must have the rights to record, edit, and use this content.", file=sys.stderr)
        raise SystemExit(1)
    
    try:
        import yt_dlp
    except ImportError:
        print("ERROR: yt-dlp not available", file=sys.stderr)
        print("Install with: pip install -r requirements-stream.txt", file=sys.stderr)
        sys.exit(1)
    
    print(f"Downloading stream from {url}...", file=sys.stderr)
    
    # Use yt-dlp to download
    ydl_opts = {
        'format': 'best[height<=720]',
        'outtmpl': '/tmp/stream_download_%(id)s.%(ext)s',
        'quiet': False,
        'no_warnings': False,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        downloaded_file = ydl.prepare_filename(info)
    
    print(f"Downloaded to: {downloaded_file}", file=sys.stderr)
    return downloaded_file


def process_stream_highlights(video_source, output_dir, chat_json=None,
                              transcript_path=None, min_clip=10, max_clip=30, top_n=5,
                              chunk_duration=90, rights_confirmed=False,
                              profanity_mask=True, framing="face",
                              all_moments=False, score_threshold=None,
                              speech_fallback=False, chat_lead=None,
                              twitch_vod_chat=None):
    """Process stream in chunks for highlight detection.

    Stream-highlights mode:
    - Processes video with chunk_duration hop for detection windows
    - Uses chat burst analysis (if chat_json provided)
    - Falls back to RMS loudness analysis (baseline-relative)
    - Optional speech-lexicon fallback
    - 6-second lead-in before peaks (override with --chat-lead 6-25)
    - stream-pop captions with profanity masking
    - Facecam-aware crop (YuNet/YOLOX if available)

    Args:
        video_source: Local file path or URL
        output_dir: Output directory
        chat_json: Path to chat messages JSON (optional)
        min_clip: Minimum clip duration
        max_clip: Maximum clip duration
        top_n: Highlights per chunk
        chunk_duration: Chunk / hop size in seconds (default 90)
        rights_confirmed: Rights confirmation flag (required for URLs)
        profanity_mask: Enable profanity masking in captions
        framing: face | card | blur-fit | auto
        all_moments: Keep every qualifying moment
        score_threshold: Optional minimum score
        speech_fallback: Enable speech-lexicon fallback
        chat_lead: Optional lead-in override (default 6s inside highlights)
        twitch_vod_chat: TwitchDownloaderCLI finished-VOD chat JSON

    Returns:
        Summary dict
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Handle URL input
    if video_source.startswith(("http://", "https://")):
        video_path = fetch_stream_url(video_source, rights_confirmed)
    else:
        video_path = video_source

    print(f"Processing stream: {video_path}", file=sys.stderr)
    print(f"Mode: stream-highlights (chunk={chunk_duration}s)", file=sys.stderr)

    # Load chat messages if provided
    chat_messages = None
    if chat_json:
        sys.path.insert(0, str(HERE))
        from highlights import load_chat_messages
        chat_messages = load_chat_messages(chat_json)
        print(f"Loaded {len(chat_messages)} chat messages", file=sys.stderr)

    # Run highlights detection in stream mode
    highlights_json = output_dir / "highlights.json"
    highlights_cmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--out", str(highlights_json),
        "--mode", "stream",
        "--min-clip", str(min_clip),
        "--max-clip", str(max_clip),
        "--top-n", str(top_n),
        "--chunk-duration", str(chunk_duration),
    ]
    if all_moments:
        highlights_cmd.append("--all-moments")
    if score_threshold is not None:
        highlights_cmd.extend(["--score-threshold", str(score_threshold)])
    if speech_fallback:
        highlights_cmd.append("--speech-fallback")
    if chat_lead is not None:
        highlights_cmd.extend(["--chat-lead", str(chat_lead)])
    if twitch_vod_chat:
        highlights_cmd.extend(["--twitch-vod-chat", str(twitch_vod_chat)])
    if chat_json:
        highlights_cmd.extend(["--chat", str(chat_json)])

    run_cmd(highlights_cmd)
    
    highlights = json.loads(highlights_json.read_text())
    print(f"Found {len(highlights)} highlights in stream mode", file=sys.stderr)
    
    # Face tracking (try YuNet first, fall back to Haar)
    print("\nPerforming face tracking...", file=sys.stderr)
    tracking_json = output_dir / "tracking.json"
    facetrack_cmd = [
        "python3", str(HERE / "facetrack.py"), "detect",
        str(video_path),
        "--out", str(tracking_json),
        "--detector", "yunet",  # Will fall back to haar if unavailable
        "--aspect", "9:16"
    ]
    run_cmd(facetrack_cmd)
    
    tracking_data = json.loads(tracking_json.read_text())
    print(f"Tracking complete (detector: {tracking_data.get('detector_used', 'unknown')})", 
          file=sys.stderr)
    
    # Get transcript for captions (provided > faster-whisper > skip)
    words_json = output_dir / "transcript.json"
    
    if transcript_path and Path(transcript_path).exists():
        # Use provided transcript
        shutil.copy(transcript_path, words_json)
        words = json.loads(words_json.read_text())
        print(f"Using provided transcript: {len(words)} words", file=sys.stderr)
    elif not words_json.exists():
        # Try faster-whisper
        try:
            print("\nGenerating transcript for captions...", file=sys.stderr)
            from faster_whisper import WhisperModel
            model = WhisperModel("base", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(str(video_path))
            
            words = []
            for segment in segments:
                for word in segment.words:
                    words.append({"text": word.word.strip(), "start": word.start, "end": word.end})
            
            words_json.write_text(json.dumps(words, indent=2))
            print(f"Transcript generated: {len(words)} words", file=sys.stderr)
        except ImportError:
            print("faster-whisper not available, skipping captions", file=sys.stderr)
            words = []
        except Exception as e:
            print(f"Transcription failed: {e}, skipping captions", file=sys.stderr)
            words = []
    else:
        # Use existing transcript
        words = json.loads(words_json.read_text())
    
    # Process each clip with stream-pop captions
    print(f"\nProcessing {len(highlights)} clips with captions...", file=sys.stderr)
    results = []
    
    for i, highlight in enumerate(highlights, 1):
        clip_dir = output_dir / f"clip_{i:03d}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        
        start = highlight["start"]
        end = highlight["end"]
        
        # Extract clip
        raw_clip = clip_dir / "raw.mp4"
        extract_clip(video_path, start, end, raw_clip)
        
        # Apply crop / framing
        cropped_clip = clip_dir / "video.mp4"
        apply_clip_crop(raw_clip, tracking_data, start, end, cropped_clip, framing=framing)

        # Generate and burn captions
        if words:
            clip_words = [w for w in words if start <= w["start"] < end]
            shifted_words = shift_captions(clip_words, start)

            if shifted_words:
                clip_words_json = clip_dir / "words.json"
                clip_words_json.write_text(json.dumps(shifted_words, indent=2))

                # Build captions with profanity masking
                if profanity_mask:
                    from profanity_mask import mask_profanity_in_words
                    shifted_words = mask_profanity_in_words(shifted_words, enabled=True)
                    clip_words_json.write_text(json.dumps(shifted_words, indent=2))

                captions_cmd = [
                    "python3", str(HERE / "captions.py"), "build",
                    "--words", str(clip_words_json),
                    "-o", str(clip_dir / "captions"),
                    "--profile", "social",
                    "--aspect", "9:16",
                    "--style", "pop",
                ]
                run_cmd(captions_cmd)

                # Burn captions
                if (clip_dir / "captions.ass").exists():
                    burned_clip = clip_dir / "burned.mp4"
                    burn_cmd = [
                        "python3", str(HERE / "captions.py"), "burn",
                        str(cropped_clip),
                        str(clip_dir / "captions.ass"),
                        "-o", str(burned_clip)
                    ]
                    burn_result = run_cmd(burn_cmd)

                    # Print any warnings from burn process
                    if burn_result.stderr:
                        print(burn_result.stderr, file=sys.stderr)

                    # Verify burned clip exists
                    if not burned_clip.exists():
                        print(f"ERROR: Burned clip not created at {burned_clip}", file=sys.stderr)
                        print(f"Burn stderr: {burn_result.stderr}", file=sys.stderr)
                        sys.exit(1)

                    # Replace video.mp4 with burned version
                    burned_clip.replace(cropped_clip)

        results.append({
            "clip_dir": str(clip_dir),
            "highlight": highlight,
            "video": str(cropped_clip),
            "method": highlight.get("method", "stream")
        })

    summary = {
        "source_video": str(video_path),
        "mode": "stream-highlights",
        "chunk_duration": chunk_duration,
        "framing": framing,
        "highlights_count": len(highlights),
        "clips_processed": len(results),
        "clips_failed": 0,
        "chat_messages": len(chat_messages) if chat_messages else 0,
        "clips": results
    }

    summary_json = output_dir / "summary.json"
    summary_json.write_text(json.dumps(summary, indent=2))

    print(f"\n{'='*60}", file=sys.stderr)
    print("Stream-highlights processing complete!", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    print(f"Highlights: {summary['highlights_count']}", file=sys.stderr)
    print(f"Clips: {summary['clips_processed']}", file=sys.stderr)
    print(f"Output: {output_dir}", file=sys.stderr)

    return summary


def process_card_show(video_source, output_dir, transcript_path=None,
                      min_clip=12, max_clip=35, top_n=5, chunk_duration=90,
                      all_moments=True, score_threshold=None, framing="card",
                      profanity_mask=True, clean_voice=False, sizzle=False,
                      vo="none", also_16x9=False, lexicon_extra=None,
                      music=None, rights_confirmed=False,
                      card_metadata=None, voice_isolator=False,
                      card_visuals=True, clip_qa=True, enable_ocr=False):
    """Whatnot / card-show highlight clipper.

    Free & local by default: lexicon + baseline-relative energy (no chat required).
    Outputs clips/, moments.json, optional sizzle/, and a contact sheet.
    Host live voice stays the hero on individual clips; optional VO is sizzle-only.

    Additive v5.15.0 sidecars (defaults on; do not change framing/clean-voice defaults):
      - card_visuals.json (close-ups, callouts, negotiation arc, noisy-floor plan)
      - clip_qa.json (10 editorial QA rules)
    """
    output_dir = Path(output_dir)
    clips_root = output_dir / "clips"
    clips_root.mkdir(parents=True, exist_ok=True)

    if isinstance(video_source, str) and video_source.startswith(("http://", "https://")):
        video_path = fetch_stream_url(video_source, rights_confirmed)
    else:
        video_path = resolve_video_source(video_source, work_dir=output_dir / ".work")

    print(f"Processing card-show: {video_path}", file=sys.stderr)
    print(f"Mode: card-show (chunk={chunk_duration}s, framing={framing})", file=sys.stderr)

    moments_json = output_dir / "moments.json"
    detect_cmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--out", str(moments_json),
        "--mode", "card-show",
        "--chunk-duration", str(chunk_duration),
        "--top-n", str(top_n),
        "--overlap-threshold", "0.5",
    ]
    if min_clip is not None:
        detect_cmd.extend(["--min-clip", str(min_clip)])
    if max_clip is not None:
        detect_cmd.extend(["--max-clip", str(max_clip)])
    if all_moments:
        detect_cmd.append("--all-moments")
    if score_threshold is not None:
        detect_cmd.extend(["--score-threshold", str(score_threshold)])
    if transcript_path:
        detect_cmd.extend(["--transcript", str(transcript_path)])
    if lexicon_extra:
        detect_cmd.extend(["--lexicon-extra", str(lexicon_extra)])
    run_cmd(detect_cmd)

    moments = json.loads(moments_json.read_text())
    print(f"Found {len(moments)} moments", file=sys.stderr)

    # Framing: skip face track for card/blur-fit; auto may still try
    tracking_data = {"crop_windows": [], "tracks": [], "fps": 30}
    if framing in ("face", "auto"):
        print("\nPerforming face tracking...", file=sys.stderr)
        tracking_json = output_dir / "tracking.json"
        facetrack_cmd = [
            "python3", str(HERE / "facetrack.py"), "detect",
            str(video_path),
            "--out", str(tracking_json),
            "--detector", "yunet",
            "--aspect", "9:16",
        ]
        run_cmd(facetrack_cmd, check=False)
        if tracking_json.exists():
            tracking_data = json.loads(tracking_json.read_text())

    # Transcript for captions
    words_json = output_dir / "transcript.json"
    words = []
    if transcript_path and Path(transcript_path).exists():
        shutil.copy(transcript_path, words_json)
        data = json.loads(words_json.read_text())
        words = data.get("words", data) if isinstance(data, dict) else data
    else:
        try:
            from faster_whisper import WhisperModel
            print("\nGenerating transcript for captions...", file=sys.stderr)
            model = WhisperModel("base", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(str(video_path), word_timestamps=True)
            for segment in segments:
                if getattr(segment, "words", None):
                    for word in segment.words:
                        t = (word.word or "").strip()
                        if t:
                            words.append({"text": t, "start": float(word.start), "end": float(word.end)})
            words_json.write_text(json.dumps(words, indent=2))
        except Exception as exc:
            print(f"Transcript unavailable ({exc}); captions may be empty", file=sys.stderr)

    # Export clips — all moments when --all-moments, else top_n by score
    export_moments = moments
    if not all_moments:
        export_moments = sorted(moments, key=lambda m: m.get("score", 0), reverse=True)[:top_n]
        export_moments.sort(key=lambda m: m["start"])

    results = []
    for i, highlight in enumerate(export_moments, 1):
        clip_dir = clips_root / f"clip_{i:03d}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        (clip_dir / "highlight.json").write_text(json.dumps(highlight, indent=2))

        start = highlight["start"]
        end = highlight["end"]
        raw_clip = clip_dir / "raw.mp4"
        extract_clip(video_path, start, end, raw_clip)

        cropped_clip = clip_dir / "video.mp4"
        apply_clip_crop(raw_clip, tracking_data, start, end, cropped_clip, framing=framing)

        if clean_voice:
            from clean_voice import clean_voice as do_clean, mux_cleaned_audio
            cleaned_wav = clip_dir / "voice_clean.wav"
            if voice_isolator:
                from card_visuals import apply_noisy_floor_cleanup
                info = apply_noisy_floor_cleanup(
                    cropped_clip, cleaned_wav, voice_isolator=True
                )
            else:
                info = do_clean(cropped_clip, cleaned_wav)
            muxed = clip_dir / "video_clean.mp4"
            mux_cleaned_audio(cropped_clip, cleaned_wav, muxed)
            muxed.replace(cropped_clip)
            print(f"  clean-voice: {info['method']}", file=sys.stderr)

        clip_words_shifted = []
        if words:
            clip_words = [w for w in words if start <= w["start"] < end]
            shifted_words = shift_captions(clip_words, start)
            if shifted_words:
                if profanity_mask:
                    from profanity_mask import mask_profanity_in_words
                    shifted_words = mask_profanity_in_words(shifted_words, enabled=True)
                clip_words_shifted = shifted_words
                clip_words_json = clip_dir / "words.json"
                clip_words_json.write_text(json.dumps(shifted_words, indent=2))
                run_cmd([
                    "python3", str(HERE / "captions.py"), "build",
                    "--words", str(clip_words_json),
                    "-o", str(clip_dir / "captions"),
                    "--profile", "social",
                    "--aspect", "9:16",
                    "--style", "pop",
                ])
                if (clip_dir / "captions.ass").exists():
                    burned = clip_dir / "burned.mp4"
                    run_cmd([
                        "python3", str(HERE / "captions.py"), "burn",
                        str(cropped_clip),
                        str(clip_dir / "captions.ass"),
                        "-o", str(burned),
                    ])
                    if burned.exists():
                        burned.replace(cropped_clip)

        # Per-clip contact sheet
        make_contact_sheet(cropped_clip, clip_dir / "contact.jpg")

        card_vis_path = None
        clip_qa_path = None
        if card_visuals:
            try:
                from card_visuals import analyze_card_visuals, write_card_visuals, format_summary as cv_sum
                cv_report = analyze_card_visuals(
                    cropped_clip,
                    words=clip_words_shifted or None,
                    matched_cues=highlight.get("matched_cues"),
                    metadata=card_metadata,
                    voice_isolator=voice_isolator,
                    enable_ocr=enable_ocr,
                )
                card_vis_path = clip_dir / "card_visuals.json"
                write_card_visuals(cv_report, card_vis_path)
                print(f"  {cv_sum(cv_report)}", file=sys.stderr)
            except Exception as exc:
                print(f"  card_visuals skipped: {exc}", file=sys.stderr)

        if clip_qa:
            try:
                from clip_qa import analyze_clip, write_clip_qa, format_summary as qa_sum
                qa_report = analyze_clip(
                    cropped_clip,
                    mode="card-show",
                    words=clip_words_shifted or None,
                    fixtures={
                        "talking": bool(clip_words_shifted),
                        "motion_energy_first_s": 0.12 if highlight.get("energy_score", 0) >= 0.4 else None,
                        "on_screen_text_at_0": bool(highlight.get("matched_cues")),
                    },
                )
                clip_qa_path = clip_dir / "clip_qa.json"
                write_clip_qa(qa_report, clip_qa_path)
                print(f"  {qa_sum(qa_report)}", file=sys.stderr)
            except Exception as exc:
                print(f"  clip_qa skipped: {exc}", file=sys.stderr)

        results.append({
            "clip_dir": str(clip_dir),
            "highlight": highlight,
            "video": str(cropped_clip),
            "method": highlight.get("method", "card-show"),
            "matched_cues": highlight.get("matched_cues", []),
            "card_visuals": str(card_vis_path) if card_vis_path else None,
            "clip_qa": str(clip_qa_path) if clip_qa_path else None,
        })

    # Global contact sheet from first clip or source mid-frame strip
    contact = output_dir / "contact.jpg"
    if results:
        make_contact_sheet(results[0]["video"], contact)
    else:
        make_contact_sheet(video_path, contact)

    sizzle_info = None
    if sizzle and results:
        sizzle_dir = output_dir / "sizzle"
        sizzle_dir.mkdir(parents=True, exist_ok=True)
        sizzle_out = sizzle_dir / "weekly_sizzle_9x16.mp4"
        stitch_cmd = [
            "python3", str(HERE / "sizzle_stitch.py"), "stitch",
            "--clips", str(clips_root),
            "--moments", str(moments_json),
            "--out", str(sizzle_out),
            "--top-n", str(top_n),
            "--vo", vo or "none",
        ]
        if also_16x9:
            stitch_cmd.append("--also-16x9")
        if music:
            stitch_cmd.extend(["--music", str(music)])
        run_cmd(stitch_cmd)
        sizzle_info = {"out": str(sizzle_out)}

    summary = {
        "source_video": str(video_path),
        "mode": "card-show",
        "chunk_duration": chunk_duration,
        "framing": framing,
        "all_moments": all_moments,
        "moments_count": len(moments),
        "clips_processed": len(results),
        "clips_failed": 0,
        "clean_voice": clean_voice,
        "voice_isolator": bool(voice_isolator),
        "card_visuals": bool(card_visuals),
        "clip_qa": bool(clip_qa),
        "sizzle": sizzle_info,
        "moments_json": str(moments_json),
        "contact_sheet": str(contact) if contact.exists() else None,
        "clips": results,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\n{'='*60}", file=sys.stderr)
    print("Card-show processing complete!", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    print(f"Moments: {summary['moments_count']}", file=sys.stderr)
    print(f"Clips: {summary['clips_processed']}", file=sys.stderr)
    print(f"moments.json: {moments_json}", file=sys.stderr)
    if sizzle_info:
        print(f"Sizzle: {sizzle_info['out']}", file=sys.stderr)
    print(f"Output: {output_dir}", file=sys.stderr)
    return summary


def process_gaming(video_source, output_dir, chat_json=None, transcript_path=None,
                   min_clip=None, max_clip=None, top_n=5, chunk_duration=90,
                   rights_confirmed=False, profanity_mask=True, game="any",
                   markers_path=None, layout=None, facecam_rect=None,
                   chat_lead=None, twitch_vod_chat=None, all_moments=False,
                   score_threshold=None, run_hud=False):
    """Gaming highlight clipper: signals + markers + weighted chat + 9:16 layouts.

    Writes signals.json, markers.json, optional hud_events.json, highlights.json,
    and layout-composited clips. Spoilers / cutscenes are flagged needs_review.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if isinstance(video_source, str) and video_source.startswith(("http://", "https://")):
        video_path = fetch_stream_url(video_source, rights_confirmed)
    else:
        video_path = video_source

    sys.path.insert(0, str(HERE))
    from highlights import load_gaming_preset
    from layouts import LAYOUTS, apply_layout, detect_facecam_box

    cfg = load_gaming_preset(game)
    layout = layout or cfg.get("layout") or "facecam-overlay"
    if layout not in LAYOUTS:
        print(f"Warning: unknown layout {layout!r}, using facecam-overlay", file=sys.stderr)
        layout = "facecam-overlay"

    min_clip = cfg["clip_min"] if min_clip is None else min_clip
    max_clip = cfg["clip_max"] if max_clip is None else max_clip

    print(f"Processing gaming: {video_path}", file=sys.stderr)
    print(f"Mode: gaming game={cfg['game']} layout={layout}", file=sys.stderr)

    # Signals
    signals_json = output_dir / "signals.json"
    run_cmd([
        "python3", str(HERE / "signals.py"), "extract",
        str(video_path), "--out", str(signals_json),
    ], check=False)
    if not signals_json.exists():
        signals_json.write_text(json.dumps({"duration": 0, "seconds": []}, indent=2))

    # Markers
    markers_json = output_dir / "markers.json"
    markers_cmd = [
        "python3", str(HERE / "markers.py"), "parse",
        "--video", str(video_path),
        "--out", str(markers_json),
    ]
    if markers_path:
        mp = Path(markers_path)
        if mp.suffix.lower() == ".csv":
            markers_cmd.extend(["--csv", str(mp)])
        else:
            markers_cmd.extend(["--twitch", str(mp)])
    if transcript_path:
        markers_cmd.extend(["--transcript", str(transcript_path)])
    run_cmd(markers_cmd, check=False)

    # Optional HUD OCR
    hud_json = output_dir / "hud_events.json"
    if run_hud:
        run_cmd([
            "python3", str(HERE / "hud_events.py"), "detect",
            str(video_path), "--game", cfg["game"],
            "--out", str(hud_json),
        ], check=False)

    # Facecam
    facecam_info = detect_facecam_box(video_path, manual_rect=facecam_rect)
    (output_dir / "facecam.json").write_text(json.dumps(facecam_info, indent=2))
    fc_rect = facecam_info.get("rect_px")

    # Highlights
    highlights_json = output_dir / "highlights.json"
    hcmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--out", str(highlights_json),
        "--mode", "gaming",
        "--game", cfg["game"],
        "--min-clip", str(min_clip),
        "--max-clip", str(max_clip),
        "--top-n", str(top_n),
        "--chunk-duration", str(chunk_duration),
        "--signals", str(signals_json),
        "--layout", layout,
    ]
    if facecam_rect:
        hcmd.extend(["--facecam-rect", str(facecam_rect)])
    if all_moments:
        hcmd.append("--all-moments")
    if score_threshold is not None:
        hcmd.extend(["--score-threshold", str(score_threshold)])
    if chat_lead is not None:
        hcmd.extend(["--chat-lead", str(chat_lead)])
    if chat_json:
        hcmd.extend(["--chat", str(chat_json)])
    if twitch_vod_chat:
        hcmd.extend(["--twitch-vod-chat", str(twitch_vod_chat)])
    if markers_path:
        hcmd.extend(["--markers", str(markers_path)])
    if transcript_path:
        hcmd.extend(["--transcript", str(transcript_path)])
    if hud_json.exists():
        hcmd.extend(["--hud-events", str(hud_json)])
    run_cmd(hcmd)

    highlights = json.loads(highlights_json.read_text()) if highlights_json.exists() else []
    print(f"Found {len(highlights)} gaming highlights", file=sys.stderr)

    results = []
    review_flags = 0
    for i, highlight in enumerate(highlights, 1):
        clip_dir = output_dir / f"clip_{i:03d}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        start = highlight["start"]
        end = highlight["end"]
        raw_clip = clip_dir / "raw.mp4"
        extract_clip(video_path, start, end, raw_clip)

        out_clip = clip_dir / "video.mp4"
        clip_layout = highlight.get("layout") or layout
        try:
            geo = apply_layout(
                raw_clip, out_clip, clip_layout,
                facecam_rect=highlight.get("facecam_rect") or fc_rect,
                punch_peak_t=highlight.get("peak_time"),
                clip_start=start,
            )
            (clip_dir / "layout.json").write_text(json.dumps(geo, indent=2))
        except SystemExit:
            # Fall back to blur-fit via existing helper
            apply_blur_fit(raw_clip, out_clip)

        if highlight.get("needs_review") or highlight.get("spoiler"):
            review_flags += 1
            (clip_dir / "NEEDS_REVIEW.txt").write_text(
                "Flagged for human review (cutscene/spoiler/policy).\n"
                + (cfg.get("policy_note") or "")
                + "\n"
            )

        # Captions optional (reuse stream path lightly)
        if transcript_path and Path(transcript_path).exists():
            words = json.loads(Path(transcript_path).read_text())
            if isinstance(words, dict):
                words = words.get("words") or []
            clip_words = [w for w in words if start <= float(w.get("start", -1)) < end]
            shifted = shift_captions(clip_words, start)
            if shifted:
                words_path = clip_dir / "words.json"
                if profanity_mask:
                    from profanity_mask import mask_profanity_in_words
                    shifted = mask_profanity_in_words(shifted, enabled=True)
                words_path.write_text(json.dumps(shifted, indent=2))

        results.append({
            "clip_dir": str(clip_dir),
            "highlight": highlight,
            "video": str(out_clip),
            "method": highlight.get("method", "gaming"),
            "needs_review": bool(highlight.get("needs_review") or highlight.get("spoiler")),
        })

    summary = {
        "source_video": str(video_path),
        "mode": "gaming",
        "game": cfg["game"],
        "layout": layout,
        "chunk_duration": chunk_duration,
        "highlights_count": len(highlights),
        "clips_processed": len(results),
        "clips_failed": 0,
        "needs_review": review_flags,
        "policy_note": cfg.get("policy_note"),
        "clips": results,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nGaming processing complete: {len(results)} clips "
          f"({review_flags} need review)", file=sys.stderr)
    return summary


def process_podcast(video_source, output_dir, transcript_path=None,
                    min_clip=None, max_clip=None, top_n=5, layout=None,
                    asd="off", llm_rerank="none", all_moments=False,
                    score_threshold=None, profanity_mask=True):
    """Podcast / interview clipper: semantic arcs + optional active-speaker layouts."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    video_path = video_source

    sys.path.insert(0, str(HERE))
    from highlights import load_podcast_preset
    from layouts import LAYOUTS, apply_layout
    from active_speaker import track_active_speaker

    cfg = load_podcast_preset()
    layout = layout or cfg.get("layout") or "stacked-2speaker"
    if layout not in LAYOUTS:
        print(f"Warning: unknown layout {layout!r}, using stacked-2speaker", file=sys.stderr)
        layout = "stacked-2speaker"
    min_clip = cfg["clip_min"] if min_clip is None else min_clip
    max_clip = cfg["clip_max"] if max_clip is None else max_clip
    asd = asd or cfg.get("asd") or "off"
    llm_rerank = llm_rerank or cfg.get("llm_rerank") or "none"

    if not transcript_path:
        print("Error: --transcript required for podcast mode", file=sys.stderr)
        sys.exit(1)

    print(f"Processing podcast: {video_path}", file=sys.stderr)
    print(f"Mode: podcast layout={layout} asd={asd}", file=sys.stderr)

    words = json.loads(Path(transcript_path).read_text())
    if isinstance(words, dict):
        words_list = words.get("words") or []
    else:
        words_list = words

    # Active speaker track (optional / heuristic)
    asd_json = output_dir / "active_speaker.json"
    try:
        track = track_active_speaker(video_path, words=words_list, asd=asd)
        asd_json.write_text(json.dumps(track, indent=2))
    except Exception as exc:
        print(f"Warning: active-speaker track failed ({exc})", file=sys.stderr)
        track = {}

    highlights_json = output_dir / "highlights.json"
    hcmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--out", str(highlights_json),
        "--mode", "podcast",
        "--transcript", str(transcript_path),
        "--min-clip", str(min_clip),
        "--max-clip", str(max_clip),
        "--top-n", str(top_n),
        "--layout", layout,
        "--asd", asd,
        "--llm-rerank", llm_rerank,
    ]
    if all_moments:
        hcmd.append("--all-moments")
    if score_threshold is not None:
        hcmd.extend(["--score-threshold", str(score_threshold)])
    run_cmd(hcmd)

    highlights = json.loads(highlights_json.read_text()) if highlights_json.exists() else []
    print(f"Found {len(highlights)} podcast highlights", file=sys.stderr)

    crop_center = None
    hints = (track.get("layout_hints") or {}).get(layout) or (track.get("layout_hints") or {}).get("face")
    if hints and hints.get("crop_center"):
        crop_center = hints["crop_center"]

    results = []
    for i, highlight in enumerate(highlights, 1):
        clip_dir = output_dir / f"clip_{i:03d}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        start, end = highlight["start"], highlight["end"]
        raw_clip = clip_dir / "raw.mp4"
        extract_clip(video_path, start, end, raw_clip)
        out_clip = clip_dir / "video.mp4"
        clip_layout = highlight.get("layout") or layout
        try:
            geo = apply_layout(raw_clip, out_clip, clip_layout)
            if crop_center:
                geo["active_center"] = crop_center
            if hints and hints.get("caption_anchor"):
                geo["caption_anchor"] = hints["caption_anchor"]
            (clip_dir / "layout.json").write_text(json.dumps(geo, indent=2))
        except SystemExit:
            apply_blur_fit(raw_clip, out_clip)

        if transcript_path and Path(transcript_path).exists():
            clip_words = [w for w in words_list if start <= float(w.get("start", -1)) < end]
            shifted = shift_captions(clip_words, start)
            if shifted:
                if profanity_mask:
                    from profanity_mask import mask_profanity_in_words
                    shifted = mask_profanity_in_words(shifted, enabled=True)
                (clip_dir / "words.json").write_text(json.dumps(shifted, indent=2))

        results.append({
            "clip_dir": str(clip_dir),
            "highlight": highlight,
            "video": str(out_clip),
            "method": highlight.get("method", "podcast"),
        })

    summary = {
        "source_video": str(video_path),
        "mode": "podcast",
        "layout": layout,
        "asd": asd,
        "llm_rerank": llm_rerank,
        "highlights_count": len(highlights),
        "clips_processed": len(results),
        "clips_failed": 0,
        "clips": results,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nPodcast processing complete: {len(results)} clips", file=sys.stderr)
    return summary


def process_social_campaign(video_source, output_dir, transcript_path=None,
                            brief_path=None, min_clip=None, max_clip=None,
                            top_n=5, hooks=3, aspects="9:16,4:5,1:1,16:9",
                            llm_rerank="none", all_moments=False,
                            score_threshold=None, profanity_mask=True):
    """Social-campaign clipper: brief gates + 3-hook A/B + multi-aspect batch."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    video_path = video_source

    sys.path.insert(0, str(HERE))
    from highlights import load_social_campaign_preset
    from campaign import (
        build_campaign_manifest,
        generate_hook_variants,
        load_brief,
        multi_aspect_geometry,
        validate_brief,
    )

    cfg = load_social_campaign_preset()
    min_clip = cfg["clip_min"] if min_clip is None else min_clip
    max_clip = cfg["clip_max"] if max_clip is None else max_clip
    hooks = int(hooks if hooks is not None else cfg.get("hooks", 3))
    llm_rerank = llm_rerank or cfg.get("llm_rerank") or "none"
    if isinstance(aspects, (list, tuple)):
        aspects_s = ",".join(aspects)
    else:
        aspects_s = aspects or ",".join(cfg.get("aspects") or ["9:16"])

    if not transcript_path:
        print("Error: --transcript required for social-campaign mode", file=sys.stderr)
        sys.exit(1)
    if not brief_path:
        print("Error: --brief required for social-campaign mode", file=sys.stderr)
        sys.exit(1)

    brief = load_brief(brief_path)
    report = validate_brief(brief)
    (output_dir / "brief_report.json").write_text(json.dumps(report, indent=2))
    if not report["ok"]:
        print(f"ERROR: invalid campaign brief: {report['errors']}", file=sys.stderr)
        sys.exit(2)

    print(f"Processing social-campaign: {video_path}", file=sys.stderr)
    print(f"Mode: social-campaign hooks={hooks} aspects={aspects_s}", file=sys.stderr)

    highlights_json = output_dir / "highlights.json"
    hcmd = [
        "python3", str(HERE / "highlights.py"), "detect",
        str(video_path),
        "--out", str(highlights_json),
        "--mode", "social-campaign",
        "--transcript", str(transcript_path),
        "--brief", str(brief_path),
        "--min-clip", str(min_clip),
        "--max-clip", str(max_clip),
        "--top-n", str(top_n),
        "--llm-rerank", llm_rerank,
    ]
    if all_moments:
        hcmd.append("--all-moments")
    if score_threshold is not None:
        hcmd.extend(["--score-threshold", str(score_threshold)])
    run_cmd(hcmd)

    highlights = json.loads(highlights_json.read_text()) if highlights_json.exists() else []
    geo = multi_aspect_geometry(aspects_s)
    (output_dir / "aspects.json").write_text(json.dumps(geo, indent=2))

    all_variants = []
    results = []
    for i, highlight in enumerate(highlights, 1):
        body = {
            "id": f"clip{i:03d}",
            "start": highlight["start"],
            "end": highlight["end"],
            "body_start": highlight["start"],
            "body_end": highlight["end"],
            "text": highlight.get("text") or highlight.get("hook") or "",
            "hook_text": highlight.get("hook") or highlight.get("hook_text") or "",
            "score": highlight.get("score"),
        }
        variants = generate_hook_variants(body, hooks=hooks)
        all_variants.extend(variants)

        clip_dir = output_dir / f"clip_{i:03d}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        raw_clip = clip_dir / "raw.mp4"
        extract_clip(video_path, highlight["start"], highlight["end"], raw_clip)

        aspect_outs = []
        for out in geo["outputs"]:
            asp = out["aspect"].replace(":", "x")
            dest = clip_dir / f"video_{asp}.mp4"
            # Geometry-only export plan: write a stub sidecar; render via blur-fit scale when ffmpeg available
            try:
                w, h = out["width"], out["height"]
                run_cmd([
                    "ffmpeg", "-y", "-i", str(raw_clip),
                    "-vf", (
                        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                        f"crop={w}:{h}"
                    ),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", "-movflags", "+faststart",
                    str(dest),
                ], check=False)
            except Exception:
                pass
            aspect_outs.append({
                "aspect": out["aspect"],
                "path": str(dest) if dest.exists() else None,
                "safe": out["safe"],
            })

        (clip_dir / "hook_variants.json").write_text(json.dumps(variants, indent=2))
        # Disclosure-from-frame-0 marker
        (clip_dir / "disclosure.txt").write_text(
            (report["normalized"].get("disclosure_text") or "") + "\n"
        )
        results.append({
            "clip_dir": str(clip_dir),
            "highlight": highlight,
            "variants": [v["variant_id"] for v in variants],
            "aspects": aspect_outs,
            "method": "social-campaign",
        })

    manifest = build_campaign_manifest(
        report["normalized"], all_variants, aspects_s, clip_results=results,
    )
    manifest_path = output_dir / "campaign_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))

    summary = {
        "source_video": str(video_path),
        "mode": "social-campaign",
        "hooks": hooks,
        "aspects": geo["aspects"],
        "highlights_count": len(highlights),
        "variants_count": len(all_variants),
        "clips_processed": len(results),
        "clips_failed": 0,
        "campaign_manifest": str(manifest_path),
        "brief_ok": report["ok"],
        "clips": results,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nSocial-campaign complete: {len(results)} clips, "
          f"{len(all_variants)} hook variants, manifest={manifest_path}",
          file=sys.stderr)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["process"], help="Action to perform")
    parser.add_argument("video", help="Input video file, folder of clips, or URL")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--mode",
                       choices=["default", "stream-highlights", "card-show", "gaming",
                                "podcast", "social-campaign"],
                       default="default",
                       help="Processing mode: default, stream-highlights, card-show, gaming, podcast, or social-campaign")
    parser.add_argument("--transcript", help="Pre-existing transcript JSON (words.json format)")
    parser.add_argument("--chat", help="Chat messages JSON for stream / gaming mode")
    parser.add_argument("--twitch-vod-chat", help="TwitchDownloaderCLI finished-VOD chat JSON")
    parser.add_argument("--game", default="any",
                       choices=["gta", "fps", "battle-royale", "sports", "story", "any"],
                       help="Gaming preset (gaming mode)")
    parser.add_argument("--markers", help="Marker CSV or Twitch marker JSON")
    parser.add_argument("--layout", default=None,
                       help="9:16 layout (facecam-top/bottom/overlay, gameplay-only, …)")
    parser.add_argument("--facecam-rect", default=None,
                       help="Manual facecam box x,y,w,h (pixels or 0-1)")
    parser.add_argument("--chat-lead", type=float, default=None,
                       help="Lead-in seconds before peak (6-25; stream default 6)")
    parser.add_argument("--hud", action="store_true",
                       help="Enable optional HUD OCR (requires Tesseract)")
    parser.add_argument("--rights-confirmed", action="store_true",
                       help="Confirm you have rights to use this content (required for URLs)")
    parser.add_argument("--chunk-duration", type=int, default=90,
                       help="Chunk / hop duration for stream and card-show modes (seconds)")
    parser.add_argument("--profanity-mask", action="store_true", default=True,
                       help="Mask profanity in captions (default: enabled)")
    parser.add_argument("--no-profanity-mask", action="store_true",
                       help="Disable profanity masking")
    parser.add_argument("--min-clip", type=float, default=None,
                       help="Minimum clip duration in seconds")
    parser.add_argument("--max-clip", type=float, default=None,
                       help="Maximum clip duration in seconds")
    parser.add_argument("--top-n", type=int, default=5,
                       help="Top N highlights for export / sizzle (default 5)")
    parser.add_argument("--all-moments", action="store_true",
                       help="Keep every qualifying moment in moments.json / clips")
    parser.add_argument("--score-threshold", type=float, default=None,
                       help="Minimum highlight score (card-show default from presets.json)")
    parser.add_argument("--framing", choices=["auto", "face", "card", "blur-fit"], default=None,
                       help="9:16 framing: face crop, card/blur-fit pad-blur, or auto")
    parser.add_argument("--clean-voice", action="store_true",
                       help="Denoise host voice (DeepFilterNet if installed, else FFmpeg)")
    parser.add_argument("--sizzle", action="store_true",
                       help="Stitch top-N clips into weekly_sizzle_9x16.mp4 (card-show)")
    parser.add_argument("--also-16x9", action="store_true",
                       help="Also write a 16:9 sizzle variant")
    parser.add_argument("--vo", choices=["none", "kokoro"], default="none",
                       help="Optional sizzle-only intro VO (never clones the host)")
    parser.add_argument("--music", help="Optional music bed for the sizzle")
    parser.add_argument("--lexicon-extra", default=None,
                       help="Extra card-show phrases (comma list or JSON path)")
    parser.add_argument("--card-metadata", default=None,
                       help="Manual grade/price JSON for card-show callouts (OCR fallback)")
    parser.add_argument("--voice-isolator", action="store_true",
                       help="Opt-in paid voice isolator for card-show (default: local FFmpeg denoise only)")
    parser.add_argument("--no-card-visuals", action="store_true",
                       help="Disable card_visuals.json sidecars (card-show)")
    parser.add_argument("--no-clip-qa", action="store_true",
                       help="Disable per-clip clip_qa.json editorial QA")
    parser.add_argument("--ocr-callouts", action="store_true",
                       help="Enable optional Tesseract OCR for card grade/price callouts")
    parser.add_argument("--speech-fallback", action="store_true",
                       help="Enable speech-lexicon fallback in stream-highlights mode")
    parser.add_argument("--brief", help="campaign_brief.json (social-campaign mode)")
    parser.add_argument("--hooks", type=int, default=3,
                       help="Hook A/B variant count (social-campaign; default 3)")
    parser.add_argument("--aspects", default="9:16,4:5,1:1,16:9",
                       help="Comma aspects for multi-aspect export (social-campaign)")
    parser.add_argument("--llm-rerank", choices=["none", "ollama"], default="none",
                       help="Optional LLM re-rank for podcast/social-campaign (default none)")
    parser.add_argument("--asd", choices=["off", "lr-asd"], default="off",
                       help="Active-speaker detector for podcast (default off)")
    parser.add_argument("--vfr-guard", choices=["average", "sampled", "off"], default="average",
                       help="Refuse stream-copy on VFR sources (average|sampled|off; default average)")
    parser.add_argument("--accurate-cuts", action="store_true",
                       help="Force frame-accurate re-encode on every clip cut")

    args = parser.parse_args()
    global _VFR_GUARD, _ACCURATE_CUTS
    _VFR_GUARD = args.vfr_guard
    _ACCURATE_CUTS = bool(args.accurate_cuts)
    profanity_mask = not args.no_profanity_mask

    if args.action == "process":
        if args.mode == "card-show":
            if args.video.startswith(("http://", "https://")) and not args.rights_confirmed:
                print("ERROR: --rights-confirmed required for URL input", file=sys.stderr)
                sys.exit(1)
            summary = process_card_show(
                args.video,
                args.out,
                transcript_path=args.transcript,
                min_clip=12 if args.min_clip is None else args.min_clip,
                max_clip=35 if args.max_clip is None else args.max_clip,
                top_n=args.top_n,
                chunk_duration=args.chunk_duration,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                framing=args.framing or "card",
                profanity_mask=profanity_mask,
                clean_voice=args.clean_voice,
                sizzle=args.sizzle,
                vo=args.vo,
                also_16x9=args.also_16x9,
                lexicon_extra=args.lexicon_extra,
                music=args.music,
                rights_confirmed=args.rights_confirmed,
                card_metadata=args.card_metadata,
                voice_isolator=args.voice_isolator,
                card_visuals=not args.no_card_visuals,
                clip_qa=not args.no_clip_qa,
                enable_ocr=args.ocr_callouts,
            )
        elif args.mode == "gaming":
            if args.video.startswith(("http://", "https://")) and not args.rights_confirmed:
                print("ERROR: --rights-confirmed required for URL input", file=sys.stderr)
                sys.exit(1)
            summary = process_gaming(
                args.video,
                args.out,
                chat_json=args.chat,
                transcript_path=args.transcript,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                chunk_duration=args.chunk_duration,
                rights_confirmed=args.rights_confirmed,
                profanity_mask=profanity_mask,
                game=args.game,
                markers_path=args.markers,
                layout=args.layout,
                facecam_rect=args.facecam_rect,
                chat_lead=args.chat_lead,
                twitch_vod_chat=args.twitch_vod_chat,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                run_hud=args.hud,
            )
        elif args.mode == "podcast":
            summary = process_podcast(
                args.video,
                args.out,
                transcript_path=args.transcript,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                layout=args.layout,
                asd=args.asd,
                llm_rerank=args.llm_rerank,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                profanity_mask=profanity_mask,
            )
        elif args.mode == "social-campaign":
            summary = process_social_campaign(
                args.video,
                args.out,
                transcript_path=args.transcript,
                brief_path=args.brief,
                min_clip=args.min_clip,
                max_clip=args.max_clip,
                top_n=args.top_n,
                hooks=args.hooks,
                aspects=args.aspects,
                llm_rerank=args.llm_rerank,
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                profanity_mask=profanity_mask,
            )
        elif args.mode == "stream-highlights":
            # Stream-highlights mode
            if args.video.startswith(("http://", "https://")) and not args.rights_confirmed:
                print("ERROR: --rights-confirmed required for URL input", file=sys.stderr)
                print("Confirm you have rights to record, edit, and use this content.", file=sys.stderr)
                sys.exit(1)

            summary = process_stream_highlights(
                args.video,
                args.out,
                chat_json=args.chat,
                transcript_path=args.transcript,
                min_clip=10 if args.min_clip is None else args.min_clip,
                max_clip=30 if args.max_clip is None else args.max_clip,
                top_n=args.top_n,
                chunk_duration=args.chunk_duration,
                rights_confirmed=args.rights_confirmed,
                profanity_mask=profanity_mask,
                framing=args.framing or "face",
                all_moments=args.all_moments,
                score_threshold=args.score_threshold,
                speech_fallback=args.speech_fallback,
                chat_lead=args.chat_lead,
                twitch_vod_chat=args.twitch_vod_chat,
            )
        else:
            # Default mode (existing)
            summary = process_video(
                args.video,
                args.out,
                transcript_path=args.transcript,
                min_clip=10 if args.min_clip is None else args.min_clip,
                max_clip=60 if args.max_clip is None else args.max_clip,
                top_n=args.top_n
            )

        # Exit with error if any clips failed
        if summary.get("clips_failed", 0) > 0:
            sys.exit(1)

if __name__ == "__main__":
    main()
