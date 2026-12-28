---
description: Dated toolchain audit and upgrade candidates. Existing render pins remain in force until a separate tested upgrade.
---

# Toolchain audit — 2026-12-28

No packages or render pins were changed by this audit. Upgrade in a separate environment, render the HyperFrames, Lottie and OpenMotion examples, and compare stills and audio before changing a pin.

| Tool | Current pin / observed on box | Latest stable upstream | Action |
|---|---|---|---|
| HyperFrames | Pinned 0.9.7; 0.10.59 also cached | 0.10.80 | Keep 0.9.7 for now. 0.10.80 requires Node >=22.19.0 and changes default render filenames and diff output paths. Pass an explicit output path with --output. |
| GSAP | Bundled 3.15.0 | 3.15.1 | Optional patch test; ignore GSAP 4 beta. |
| Remotion / @remotion/transitions | Project manifests pin 4.0.538 | 4.0.552 | Upgrade all Remotion packages together in a test project. |
| OpenMotion | 9e2f877 (after v0.1.0) | v0.2.1 | Keep the tested pin; evaluate v0.2.1 separately. |
| FFmpeg | 7.1.6 on PATH | 9.1 | Keep system package; test newer builds side by side. |
| ReelCue | Adapted workflow from v1.0.0-beta.1 | v2.8.0 | Review v2.8.0 music-library and licensing changes before harvesting; do not copy assets without license checks. |
| lottie-web | Bundled 5.13.0 | 5.13.0 | Current. |
| Manim | 0.22.0 | 0.22.1 | Prefer 0.22.1 in the Manim venv: it fixes ImageMobject rendering with Pillow 13. Do not use the 0.30 alpha. |
| yt-dlp | 2026.10.26 | 2026.12.12 | Update the optional stream environment when next used. |
| librosa | 1.0.1 (default user environment) | 1.1.0 | Test beat detection before upgrading; PyPI lists Python >=3.13 for 1.1.0. |
| auto-editor | 29.3.1 | 31.13.0 | Test silence cuts in a separate venv. |
| kokoro-onnx | 0.6.1 | 0.7.0 | Test local TTS in a separate venv. |
| OpenCV | 4.14.0.94 in Reelsmith smoke venv | 5.1.0.95 | Keep opencv-python>=4.10,<5 as required by requirements-stream.txt. |
