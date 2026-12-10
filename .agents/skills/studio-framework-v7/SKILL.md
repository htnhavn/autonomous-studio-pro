---
name: studio-framework-v7
description: >-
  End-to-end production runbook for Autonomous Studio Framework v7.0 (pure-data project.json,
  5 generic Remotion shot primitives, Hybrid Alpha-PNG + FFmpeg footage compositing, 4-bus real
  audio engine, deterministic quality gates, and surgical per-shot re-rendering). Use whenever
  creating a new video project, preparing chroma-keyed props/devices, rendering masters, or
  debugging Remotion macOS 13 / FFmpeg A/V sync issues.
---

# Autonomous Studio Framework v7.0 Runbook

## 1. Create a Pure-Data Project (`projects/<slug>/project.json`)
- Define topic-adaptive `artDirection` (`fontDisplay`, `fontSerif`, `fontMono`, `inkPrimary`, `accentPrimary`, `accentAlert`, `paperSurface`, `darkSurface`).
- Register commercial-safe footage, generated character keyframes, and chroma-keyed foreground assets in `mediaAssets`.
- Use `pdfAutoHydrate` to auto-download real PDFs and extract exact `pypdfium2` word bboxes (never eyeball PDF highlight coordinates).
- Compose `shotSpecs[]` exclusively from the 5 generic `FrameworkShotKind`s:
  - `graded_footage` (real commercial-safe video + optional Remotion overlay)
  - `multiframe_character` (sequential keyframes + unidirectional dolly + `rain`/`dust`/`screen_glow`)
  - `device_hand_stage` (generated device backdrop + chroma-keyed animated hand + `screens[]`)
  - `tilted_document_spotlight` (CSS 3D tilted PDF + 220ms snap-zoom + `>=15px` surround blur + 12fps marker sweep)
  - `hero_video_slot` (Windows PC GPU `.mp4` drop-in with automatic `multiframe_character` fallback)

## 2. Prepare Device & Animated Hand Assets
```bash
# Key #00FF00 green screen to clean spill-suppressed RGBA PNG
services/ai-sidecar/.venv/bin/python scripts/asset_chroma_hand.py chroma-key \
  --input <green_screen.jpg> --output <prop_alpha.png>

# Measure exact PCA screenRect (xPct, yPct, wPct, hPct, rotateDeg) on a device backdrop
services/ai-sidecar/.venv/bin/python scripts/asset_chroma_hand.py detect-screen \
  --input <device_backdrop.jpg>
```

## 3. Validate, Render & Surgically Polish
```bash
# 1. Validate script & timeline against deterministic v7.0 hard gates
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py validate \
  --project projects/<slug>

# 2. Full render (4-bus audio -> atomic cached shots -> FFmpeg splice -> post-render gates -> watchback_proxy.mp4)
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render \
  --project projects/<slug> --concurrency 3

# 3. Watch & listen directly to exports/<slug>/watchback_proxy.mp4 via read_file!

# 4. Surgically re-render ONLY flawed shots (reuses cached audio & untouched shots)
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render \
  --project projects/<slug> --skip-audio --rerender-shot <shot_id1,shot_id2> --concurrency 3
```

## 4. Platform Gotchas (Already Solved in Framework v7.0)
- **macOS < 15 (`Darwin < 24`):** Remotion Rust compositor crashes with `dyld`; `render_framework_shot.mjs` automatically uses `renderFrames()` + local FFmpeg (`-fps_mode cfr`, never deprecated `-vsync cfr`).
- **Avoid H.264 `<Video>` GOP-seek stalls:** `studio_framework_cli.py` routes `graded_footage` through the 75x faster **Hybrid Remotion Alpha-PNG (`qtrle argb`) + FFmpeg compositor** (`gblur=sigma=12` Focus Isolation).
- **Avoid macOS Chrome GUI headless hangs:** `render_framework_shot.mjs` prefers Playwright `chromium-1148` with `--concurrency 3` and `timeoutInMilliseconds: 60000`.
- **Zero A/V drift across `xfade`:** Every shot renders `renderDurationSec = durationSec + nextShotTransitionDurSec`, normalized with `fps=30,settb=1/30,setpts=PTS-STARTPTS`.
