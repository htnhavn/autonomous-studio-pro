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

# Search & fetch commercial-safe 16:9 topic-matched documentary photography (Wikimedia / Openverse / Pexels)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py search-photo --query "exercise bike gym" --limit 8
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-photo --query "empty warehouse pallets" --slug warehouse_real --out-dir projects/<slug>/assets/docs

# Search & fetch topic-specific real acoustic Wikimedia CC0/CC-BY foley SFX
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py search-sfx --query "violin pizzicato" --limit 6
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-sfx --query "bicycle bell" --slug bike_bell --out-dir projects/<slug>/assets/sfx

# Generate dozens of FREE multi-pose gouache puppets & backdrops via Perchance AI (ZERO Nano Banana quota!)
~/.venv/bin/python scripts/core/media_sourcing/perchance_hunter.py --spec projects/<slug>/perchance_batch.json

# Fetch CC0/MIT/Apache-2.0 multi-expression vector character packs across 3 species:
#   - Human: open-peeps / notionists / micah (calm, smile, laugh, concerned, stressed, crying, shocked, angry)
#   - Robot: bottts / robot (calm, happy, amnesia, panic, overheated, sleeping, crying)
#   - Animal: animal-cat / animal-monkey / animal-fox / animal-fish / animal-dog
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-character --seed alex2036 --style open-peeps --expressions calm,laugh,stressed,crying
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-character --seed bot01 --style bottts --expressions calm,amnesia,overheated,sleeping
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py fetch-character --seed cat01 --style animal-cat --expressions happy,laugh,crying,shocked

# Search commercial-safe 16:9 video footage (Pexels / Pixabay if keys in .env, Wikimedia keyless fallback)
services/ai-sidecar/.venv/bin/python scripts/free_asset_hunter.py search-footage --query "rain city street" --limit 5
```

## 2. Choose the Right Stack & Pure-Data `project.json` (v20.0 Two-Stack Architecture)
**NEVER mix these two stacks together:**
- **Stack 1 — Investigative Documentary (`vox-investigative` / `tech-teardown`, reference: `v16_pepsi_navy_act1`):** Archival photos, real footage, corkboards, red-string evidence, maps, primary-source filings (`GATE_EDITORIAL_HUMAN_PRESENCE` + `GATE_REAL_PHOTO_CUTS`).
- **Stack 2 — Viral Minimal SVG Explainer (`viral-svg-explainer`, `@diepykien` / `@tienvetuiai` / `@chiendatinhtrai`, reference: `v20_svg_explainer_slice`):** Matte `#111214` drafting grid, `60%+` negative space, live SMIL draw-on SVGs (`line-md:*`, `playbackRate=1.0`) + 60fps Lottie pops, coral-orange `#FF5A1F` highlight wipes, red strikethrough headline twists (`strikeHeadlineAtSec` + `twistHeadline`), `highlight-grid` ratio grids, `multiply-compare` icon multiplication (`1 → 15`), flowing dashed arrows, and slanted double-border rubber verdict stamps (`stampTone: "red" | "amber"`). **Zero stock-photo filler** — reserve real media strictly for primary-source evidence (`evidence_cutout_stage`, `shiki_code_diff_stage`, `tilted_document_spotlight`). Governed by `GATE_VIRAL_SVG_MICROBEAT` (no `GATE_REAL_PHOTO_CUTS` or `GATE_EXPLAINER_MONOTONY_CAP`).
  - **⚠️ Stack-2 Storytelling Lesson (CRITICAL):** Do NOT cram too many animations/icons/badges into a single beat so the visuals race ahead of comprehension. **NEVER stretch or slow down audio** — instead, **slow down the visual storytelling** (fewer moving parts per shot, calmer visual reveals, 1 crystal-clear metaphor per hold so the viewer reads and understands without effort).
- **Stack 3 — Fluid Multi-Pose Blended Puppet Theater (`paper-cutout-puppet`, v25.0):** **Perchance-First (`perchance_hunter.py`, ZERO Nano Banana for puppet batches!)** generating 4–8+ poses per lead character + bespoke painted backdrops, cut via `make_paper_cutout(..., rim_style="integrated")`, plus abundant topic-matched free photos (`fetch-photo`) and free animated Iconify SMIL SVGs / 60fps Lottie props (`floatingProps[]`, `attachedProp.svgKey/lottieKey`) on `paper_cutout_puppet_stage` (`remotion-v25`). Enforces `poseCycleKeys[]` flipbook cycling + squash-and-stretch physics (`GATE_PUPPET_POSE_DIVERSITY`, `GATE_PUPPET_ANIMATION_LIFE`), `>= 4` distinct backdrops (`GATE_PUPPET_VISUAL_VARIETY`), `>= 2` free SVG/Lottie props (`GATE_PUPPET_FREE_PROPS_RICHNESS`), 3-layer 2.5D parallax, cold storm lighting, intro-only safe-zone labels above character heads (`GATE_PUPPET_LABEL_CLUTTER`), **Pure Allegory Cold-Open** (`GATE_ALLEGORY_PURE_OPEN`), **`Charon` male sardonic voice** with **acoustic silence-valley alignment** (`_align_paragraphs_to_acoustic_pauses` — ZERO mid-word breath cuts!), and **rich 4-bus foley (`>= 2` ambience, `>= 2` music, `>= 8` distinct SFX + custom `fetch-sfx`)** (`GATE_PUPPET_AUDIO_WORLD`, `GATE_AUDIO_ME_STEM_AUDIBLE`).

- Declare `svgAutoHydrate[]`, `lottieAutoHydrate[]`, `entityAutoHydrate[]` (for Stack 1 only), and `pdfAutoHydrate[]` — `studio_framework_cli.py` fetches & caches everything automatically!
- **Permanently BANNED in both documentary & viral-svg-explainer presets (`GATE_STYLE_COHESION`):**
  - ❌ `skeletal_rig_stage` (cartoon SVG bobbing heads/robots — reserve strictly for stickman niches).
  - ❌ `systems_simulation_stage` (flying Canvas2D particles).
  - ❌ `three_hardware_topology_stage` (pumping 3D box clusters).
  - ❌ Opaque dark rectangular boxes over imagery or icons.
- **Mandatory Self-Watch Gate:** NEVER deliver a video after inspecting only a static contact sheet — ALWAYS watch & listen to `exports/<slug>/watchback_proxy_draft.mp4` (`frames` + `audio`) via `read_file` before reporting done!
- Compose `shotSpecs[]` from the v19 high-end documentary `FrameworkShotKind` primitives:
  - `kinetic_beat_montage`, `smooth_still_stage`, `graded_footage`: Real commercial-safe documentary & expressive human reaction photography/footage (always visually inspect downloaded photos before render — zero clipart or old cartoons!)
  - `data_story_chart`: Smooth D3 spring horizontal bars OR NYT/Vox **`chartStyle: "waffle-grid"`** (100 crisp flat matrix tiles with progressive dim-out at `dimAtSec`, e.g., 12 active vs 88 dark cores)
  - `flow_ledger_stage`: Clean financial/money split trees and unit ledgers
  - `evidence_cutout_stage`: 3D floating newspaper/filing cutout with 12fps marker sweep
  - `tilted_document_spotlight`: Real 300-DPI `pypdfium2` PDF in CSS 3D + 220ms snap-zoom + `>=15px` surround optical blur
  - `clean_device_3d`: Zero-misalignment 3D vector phone/laptop/browser + Remotion touch-ripple scroll + inline animated SVGs/Lottie
  - `shiki_code_diff_stage`: Focused syntax-highlighted real code diffs (keep `<= 7` lines on short `< 4.5s` beats)
  - `visual_explainer_stage`: Minimalist diagrammatic explainers supporting `backdropPhotoKey`, `surfaceVariant`, and `impactFx`
  - `animated_map_stage`: Real `world-atlas` `d3-geo` vector world map + geodesic routes + pulsing city pins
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
- **macOS < 15 (`Darwin < 24`) Live Video & Zero Frame-0 Stutter:** Do NOT use `<OffthreadVideo>` on macOS < 15 (`@remotion/compositor-darwin-x64` aborts with `SIGABRT`). Use `<Video>` paired with `render_framework_shot.mjs`, which auto-transcodes H.264 `.mp4`/`.mov` inputs into all-keyframe VP8 (`-g 1` `.chromium.v2.webm`) + extracts `<key>__poster.jpg` as an `<Img>` underlay behind `<Video startFrom={>=1}>` so frame 0 never flashes black or duplicates.
- **Single-Shot Frame-0 & Timing Verification:** After editing stages or the renderer, re-render a single representative shot (`--rerender-shot <shotId>`) and inspect frame 0–3 `signalstats` `YAVG` before running any full master render.
- **Zero A/V drift across `xfade`:** Every shot renders `renderDurationSec = durationSec + nextShotTransitionDurSec`, normalized with `fps=N,settb=1/N,setpts=PTS-STARTPTS`.

## Stack-3 v29.0 Rigged SVG Puppet Recipe (`svg_puppet_stage` — Cheap-Model Producer Cheatsheet)

1. **Authoring New Characters (Delegated to Sub-agent Helium — ONCE per character):**
   - Never slice raster PNGs or build mesh grids. Spawn `svg-puppet-artist` on `Gemini Helium (High)` with 1 Style 4 reference image (`assets/references/style4/`) + `presets/art-bibles/svg_puppet_rig_contract.json` (`svg-puppet-rig.v1`) → output `assets/puppets/<id>.svg`.
   - Validate & inspect 4 extreme poses before use:
     `python3 scripts/preview_svg_puppet.py assets/puppets/<id>.svg`

2. **Producing Episodes (Cheap Model `Hydrogen`/`Flash` — Pure JSON Only):**
   - Reference puppets strictly by `svgKey` (CLI auto-loads `assets/puppets/<svgKey>.svg` and validates via `GATE_V29_SVG_PUPPET_CONTRACT`):
     - **Poses (10):** `idle-grounded`, `point-accuse`, `brag-arms-wide`, `shrug-sarcastic`, `panic-hands-up`, `skeptic-tilt`, `think-chin`, `hand-on-hip`, `bow-smug`, `walk-stride`
     - **Expressions (4):** `calm`, `smug`, `shock`, `angry`
     - **Lip-flap:** Set `"speaking": true` (auto-syncs `mouth-open`/`mouth-closed` to `captionWords`).
   - Pair with crowded 16:9 Style 4 backdrops (`assets/references/style4/backdrop_*.jpg`) and cut into `cutting_mat_evidence_stage` / `editorial_line_chart_stage` for economic proof.
