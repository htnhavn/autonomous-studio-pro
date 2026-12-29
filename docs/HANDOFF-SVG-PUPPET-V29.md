# Handoff — Stack-3 Rigged SVG Puppet Pipeline (`v29.0`, Helium Artist + Cheap-Model Production)

**Date:** 2026-12-29  
**Repo:** `AI Video Editor` (`main`)  
**Status:** **Gate 0 (Cleanup) & Gate 1 (Helium SVG Puppet PoC) COMPLETE & VERIFIED.** Ready for user visual review on new machine → Gate 2 (`<SvgPuppetStage />`) → Gate 3 (Cheap-Model Acceptance Test).

---

## 1. Architectural Pivot (Why We Killed v27/v28 & Locked v29 SVG)

1. **Retired permanently (deleted from repo):** Raster pixel-slicing (`AnatomyPuppetRigStage.tsx`, `puppet_rig_slicer.py`) and raster Canvas2D mesh skinning (`MeshPuppetStage.tsx`, `mesh_skeleton_detector.py`), plus all 7 experimental demo projects & exports (`v24`–`v28`).
   - *Root cause of failure:* Slicing flat raster AI images with OpenCV/NumPy heuristics caused detached joints, jagged edges, armpit notches, and bat-wing mesh artifacts.
2. **Why Perchance headless 6–8 pose scraping was rejected:**
   - Perchance embeds enforce Cloudflare/anti-bot verification (`Verification in progress...`) that breaks headless automation.
   - Free text-only Perchance lacks character consistency lock (6–8 separate generations produce 6–8 inconsistent faces/outfits).
3. **Locked Winner (`svg-puppet-rig.v1`):**
   - Style 4 (**OverSimplified × South Park × BlueJay**, locked in `presets/art-bibles/channel_dna.json`) is natively **vector art** (thick `#141416` marker outlines + flat matte construction-paper fills).
   - **Sub-agent Helium (`Gemini Helium High`)** reads 1 reference image and authors a single reusable, hierarchically rigged `.svg` puppet with ball-joint caps, 4 facial expressions (`face-calm`, `face-smug`, `face-shock`, `face-angry`), and 2 talking mouths (`mouth-closed`, `mouth-open`).
   - **Hybrid Backdrop Law:** Foreground characters, props, speech bubbles, and charts are crisp **SVG**; 16:9 crowded establishing rooms/streets stay **illustrated raster backdrops** (reused across shots/episodes).

---

## 2. Role & Model Division of Labor (Mandatory)

| Role | Model Tier | Owns | Forbidden |
|---|---|---|---|
| **Engine Architect** | Neon / Pro | `svg_puppet_rig_contract.json`, `preview_svg_puppet.py`, `<SvgPuppetStage />`, quality gates, tests | Hand-drawing SVGs or manually producing routine episodes |
| **Puppet & Prop Artist** | **Sub-agent `Gemini Helium (High/Medium)`** | Converting 1 reference image / Style 4 brief → layered `.svg` puppet in `assets/puppets/*.svg` | Editing Remotion engine code |
| **Episode Producer** | **Cheap Model (`Hydrogen` / `Flash`)** | Writing pure data `project.json` (`actor`, `pose`, `expression`, `speaking`, `backdropImageKey`) and running CLI | Touching SVG paths, OpenCV, or React/TS code |

---

## 3. What Is Committed & Ready Right Now

### Locked Specs & Rules
- `presets/art-bibles/channel_dna.json` — Locked Style 4 palette & art direction (`gritty-satire-cartoon-v1`, backed by 20-channel / 291-video YouTube benchmark).
- `presets/art-bibles/svg_puppet_rig_contract.json` — Strict `svg-puppet-rig.v1` DOM hierarchy (`puppet-root` → `leg-l/r` → `shin-l/r`; `upper-body` → `torso`, `head` (`face-*`, `mouth-*`), `arm-l/r` → `forearm-l/r` → `prop-socket-l/r`), exact `data-pivot="x,y"`, and ball-joint overlap rules.
- `.agents/rules/puppet-craft-laws.md` — Updated to v29.0 SVG Puppet rules.

### Reference Library (`assets/references/style4/`)
- `assets/references/style4/royal_tailor_ref.jpg` — Approved Style 4 character reference (Tailor).
- `assets/references/style4/emperor_pajama_ref.jpg` — Approved Style 4 character reference (Goofy Pajama Emperor — ready for Helium next).
- `assets/references/style4/backdrop_throne_hall_crowd.jpg` — Approved Style 4 crowded throne hall (12 whispering courtiers/guards).
- `assets/references/style4/backdrop_parade_street_crowd.jpg` — Approved Style 4 crowded parade street (21 villagers).

### Gate 1 PoC Output (Verified!)
- `scripts/preview_svg_puppet.py` — Deterministic contract validator (`--validate-only`) + headless Chrome renderer emitting 4-pose stress sheet + 1920×1080 in-scene preview.
- `assets/puppets/royal_tailor.svg` — Authored in 1 shot by **Helium (`Gemini Helium High`)** (`36.8 KB`, `29` groups, `ok: true`, `0 errors`, `0 warnings`).
- `assets/puppets/previews/royal_tailor_4pose_stress.png` — 2×2 stress test (`idle + pivots`, `point-accuse / face-smug / mouth-open`, `panic-arms-up ±108° / face-shock`, `angry walk stride / face-angry`). **Verified at high res: zero detached limbs, zero shoulder/hip gaps, crisp 4K vector ink.**
- `assets/puppets/previews/royal_tailor_in_scene.png` — 1920×1080 frame over `backdrop_throne_hall_crowd.jpg` proving seamless visual match with the Style 4 crowd.

### Preserved Good Documentary / Editorial Engine Modules
- `packages/video-v5/src/framework/CuttingMatEvidenceStage.tsx`
- `packages/video-v5/src/framework/EditorialLineChartStage.tsx`
- `packages/video-v5/src/framework/TornPaperCollageStage.tsx`
- `packages/video-v5/src/framework/SmoothStillStage.tsx` (subline contrast pill)
- `scripts/core/media_sourcing/onnx_matting.py`, `scripts/core/media_sourcing/perchance_hunter.py`, `scripts/parallel_batch_render.py`

---

## 4. Exact Execution Roadmap on the New Machine

### Gate 1b — User Visual Sign-Off (2 min)
1. Inspect `assets/puppets/previews/royal_tailor_4pose_stress.png` and `assets/puppets/previews/royal_tailor_in_scene.png`.
2. Once approved, optionally have **Helium** convert `assets/references/style4/emperor_pajama_ref.jpg` → `assets/puppets/emperor_pajama.svg` and run:
   ```bash
   python3 scripts/preview_svg_puppet.py assets/puppets/emperor_pajama.svg
   ```

### Gate 2 — Build Minimal `<SvgPuppetStage />` Engine + Validator Gate
1. Create `packages/video-v5/src/framework/SvgPuppetStage.tsx` (`shotKind: "svg_puppet_stage"`):
   - Reads inline SVG from `svgMarkups[actor.svgKey]` (or parsed SVG tree) and applies deterministic Pose-to-Pose FK `transform="rotate(deg, px, py)"` to named groups using `data-pivot` (`Easing.out(Easing.cubic)` + rock-solid holds, **ZERO continuous `sin()` dizzy wobble**).
   - Supports 10 built-in pose presets (`idle-grounded`, `point-accuse`, `brag-arms-wide`, `shrug-sarcastic`, `panic-hands-up`, `skeptic-tilt`, `think-chin`, `hand-on-hip`, `bow-smug`, `walk-stride`).
   - Swaps `face-calm` / `face-smug` / `face-shock` / `face-angry`.
   - Drives `mouth-open` / `mouth-closed` lip-flap automatically during active `captionWords` intervals when `speaking: true`.
   - Optional prop attachment into `#prop-socket-l` / `#prop-socket-r` + grounded floor contact shadow + subtle camera keyframes + `KineticCaptionOverlay`.
2. Wire `svg_puppet_stage` into:
   - `packages/video-v5/src/framework/types.ts`
   - `packages/video-v5/src/framework/FrameworkShotComposition.tsx`
   - `presets/genres/paper-cutout-puppet.json`
   - `scripts/core/genre_director/presets.py`
   - `scripts/studio_framework_cli.py` (auto-load `.svg` files declared in `media` / `svgAssets` into `svgMarkups`)
   - `scripts/studio_quality_gates.py` (validate referenced SVG puppets with `validate_svg_puppet()`)
3. Add pytest coverage: `services/ai-sidecar/tests/test_v29_svg_puppet.py`.

### Gate 3 — Mandatory Cheap-Model (`Hydrogen` / `Flash`) Acceptance Test
1. Write a concise 1-page producer recipe for `svg_puppet_stage` in `.agents/skills/studio-framework-v7/SKILL.md` (or a dedicated section).
2. Spawn a **cheap sub-agent (`Model="flash"` / Hydrogen)** with **ONLY** the producer recipe, `assets/puppets/*.svg`, and `assets/references/style4/*.jpg`.
3. Ask the cheap sub-agent to independently create a 20–30s 4-shot sample `project.json` (fable dialogue + 1 editorial chart/evidence cut), run `preflight` + `render --draft`, and pass `studio_quality_gates.py` **without Senior/Neon writing the project for it**.
4. Inspect the resulting MP4 at `>= 2.0 FPS` + full-res `1920×1080` zoomed crops. Only when the cheap model clears this cleanly is Engine v29.0 declared production-ready!

---

## 5. Environment Notes (New Machine Setup)
- **Python (tests & sidecar):** `services/ai-sidecar/.venv/bin/pytest services/ai-sidecar/tests/ -q`
- **Remotion TypeScript check:** `cd packages/video-v5 && npx tsc --noEmit`
- **SVG Preview Renderer:** `python3 scripts/preview_svg_puppet.py assets/puppets/<name>.svg` (auto-detects system Chrome or Remotion's bundled `chrome-headless-shell`; zero Playwright browser download required).
- **Note on `AlmaStageShow`:** Local uncommitted files under `packages/video-v5/src/alma/`, `packages/video-v5/src/Root.tsx`, `packages/video-v5/scripts/render_alma_show.mjs`, `projects/alma_resort_stage_show/`, and `exports/alma_resort_stage_show/` belong to a separate project and were intentionally left untouched (not committed in the v29 SVG handoff commit).

---

## 6. Copy-Paste Prompt to Resume on the New Machine
> Read `docs/HANDOFF-SVG-PUPPET-V29.md` and inspect `assets/puppets/previews/royal_tailor_4pose_stress.png` + `assets/puppets/previews/royal_tailor_in_scene.png`. Continue cleanly from Gate 1b / Gate 2: let Helium generate `assets/puppets/emperor_pajama.svg` if needed, build `<SvgPuppetStage />` + validator integration, then run Gate 3 (cheap-model Hydrogen acceptance test).
