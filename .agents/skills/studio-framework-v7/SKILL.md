---
name: studio-framework-v7
description: >-
  End-to-end production runbook for Autonomous Studio Framework v8.0 (pure-data project.json,
  zero-AI-image free media/animated-SVG/Lottie pipeline, 0.0px CleanDevice3DStage, 2D SkeletalRigStage,
  d3-geo AnimatedMapStage, DataStoryChartStage, EvidenceCutoutStage, Hybrid Alpha-PNG + FFmpeg
  footage compositing, 4-bus real audio, --draft fast preview, and surgical per-shot re-rendering).
---

# Autonomous Studio Framework v8.0 Runbook

## 1. Source Free Commercial-Safe Assets (Zero AI Full-Frame Slop!)
```bash
# Search & fetch 200k+ static or PRE-ANIMATED SMIL SVGs (line-md, meteocons, svg-spinners, lucide)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py search-svg --query "email" --prefix line-md
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-svg --icon line-md:email-opened-twotone --color "#38D9F5"

# Fetch 60fps Apache-2.0 Google Noto Animated Emoji Lottie JSONs (or any commercial-safe Lottie URL)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-lottie --source snowflake

# Fetch CC0 modular multi-expression vector character pack (Open Peeps / Notionists / Micah)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-character --seed alex2036 --style open-peeps --expressions calm,concerned,awe

# Search commercial-safe 16:9 video footage (Pexels / Pixabay if keys in .env, Wikimedia keyless fallback)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py search-footage --query "rain city street" --limit 5
```

## 2. Author Pure-Data `projects/<slug>/project.json`
- Declare `svgAutoHydrate[]`, `lottieAutoHydrate[]`, `characterRigAutoHydrate[]`, and `pdfAutoHydrate[]` — `studio_framework_cli.py` fetches & caches everything automatically!
- Compose `shotSpecs[]` from the generic v8.0 `FrameworkShotKind` primitives:
  - `graded_footage`: Real commercial-safe video + 75x faster Hybrid Remotion Alpha-PNG + FFmpeg compositor
  - `clean_device_3d`: Zero-misalignment 3D vector phone/laptop/browser + Remotion touch-ripple scroll + inline animated SVGs/Lottie
  - `skeletal_rig_stage`: Hierarchical 2D bone rig mounting CC0 modular vector parts or separated PNG limbs (`poseTrack[]`)
  - `animated_map_stage`: Real `world-atlas` `d3-geo` vector world map + geodesic routes + pulsing city pins
  - `data_story_chart`: Smooth D3 spring bar/metric chart with automatic inflection-point spotlight & surround dim
  - `evidence_cutout_stage`: 3D floating newspaper/filing cutout with 12fps marker sweep
  - `tilted_document_spotlight`: Real 300-DPI `pypdfium2` PDF in CSS 3D + 220ms snap-zoom + `>=15px` surround optical blur
  - `animated_svg_stage`: Dedicated showcase for frame-scrubbed pre-animated SMIL SVGs & 60fps Lottie JSONs
  - `hero_video_slot`: Windows PC GPU `.mp4` drop-in slot with automatic fallback

## 3. Validate, Fast Draft Preview, Self-Watch & Master Render
```bash
# 1. Validate script & timeline against deterministic v8.0 hard gates
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py validate --project projects/<slug>

# 2. Fast 720p24 draft preview (~3.5x faster, identical 1920x1080 layout via Remotion scale=0.6667)
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render --project projects/<slug> --draft --concurrency 3

# 3. Watch & listen directly to exports/<slug>/watchback_proxy.mp4 via read_file!

# 4. Surgically re-render ONLY flawed shots (reuses cached audio & untouched shots)
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render \
  --project projects/<slug> --skip-audio --draft --rerender-shot <shot_id1,shot_id2> --concurrency 3

# 5. Final broadcast 1080p30 master (omit --draft)
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render --project projects/<slug> --skip-audio --concurrency 3
```

## 4. Platform & Technical Gotchas (Solved in v8.0)
- **Deterministic SMIL SVG scrubbing in Remotion:** `AnimatedSvgIcon.tsx` calls native `svgEl.pauseAnimations(); svgEl.setCurrentTime(localSec)` every frame so pre-animated Iconify SVGs (`line-md`, `meteocons`) never drift in headless Chromium!
- **macOS < 15 (`Darwin < 24`):** Automatically uses `renderFrames()` + Playwright `chromium-1148` (`--concurrency 3`) + local FFmpeg (`-fps_mode cfr`).
- **Zero A/V drift across `xfade`:** Every shot renders `renderDurationSec = durationSec + nextShotTransitionDurSec`, normalized with `fps=N,settb=1/N,setpts=PTS-STARTPTS`.
