# Handoff — Stack-3 Rigged SVG Puppet Pipeline (`v29.0`, Helium Artist + Cheap-Model Production)

**Date:** 2026-12-29  
**Repo:** `AI Video Editor` (`main` — **COMMITTED & PUSHED TO `origin/main`**)  
**Status:** **Gate 0 (Cleanup), Gate 1 (Helium SVG PoC — USER APPROVED), and Gate 2 (`<SvgPuppetStage />` Engine Locked into Stack Style #2) ALL COMPLETE & VERIFIED.** Ready for **Gate 3 (Cheap-Model Acceptance Test)** on the new machine.

---

## 1. Architectural Pivot (Why We Killed v27/v28 & Locked v29 SVG)

1. **Retired permanently (deleted from repo):** Raster pixel-slicing (`AnatomyPuppetRigStage.tsx`, `puppet_rig_slicer.py`) and raster Canvas2D mesh skinning (`MeshPuppetStage.tsx`, `mesh_skeleton_detector.py`), plus all 7 experimental demo projects & exports (`v24`–`v28`).
2. **Why Perchance headless 6–8 pose scraping was rejected:** Cloudflare anti-bot verification breaks headless automation + zero character identity consistency across separate generations.
3. **Locked Winner (`svg-puppet-rig.v1` + `svg_puppet_stage`):**
   - Style 4 (**OverSimplified × South Park × BlueJay**, locked in `presets/art-bibles/channel_dna.json`) is natively **vector art**.
   - **Sub-agent Helium (`Gemini Helium High`)** reads 1 reference image and authors a single reusable, hierarchically rigged `.svg` puppet with overlapping ball-joint caps, 4 expressions (`face-calm`, `face-smug`, `face-shock`, `face-angry`), and 2 talking mouths (`mouth-closed`, `mouth-open`).
   - **Hybrid Backdrop Law:** Foreground characters, props, speech bubbles, and charts are crisp **SVG**; 16:9 crowded establishing rooms/streets stay **illustrated raster backdrops** (`assets/references/style4/`).

---

## 2. Role & Model Division of Labor (Mandatory)

| Role | Model Tier | Owns | Forbidden |
|---|---|---|---|
| **Engine Architect** | Neon / Pro | `svg_puppet_rig_contract.json`, `preview_svg_puppet.py`, `SvgPuppetStage.tsx`, quality gates, tests | Hand-drawing SVGs or manually producing routine episodes |
| **Puppet & Prop Artist** | **Sub-agent `Gemini Helium (High/Medium)`** | Converting 1 reference image / Style 4 brief → layered `.svg` puppet in `assets/puppets/*.svg` | Editing Remotion engine code |
| **Episode Producer** | **Cheap Model (`Hydrogen` / `Flash`)** | Writing pure data `project.json` (`svgKey`, `pose`, `expression`, `speaking`, `backdropImageKey`) and running CLI | Touching SVG paths, OpenCV, or React/TS code |

---

## 3. Completed & Pushed to `origin/main`

### Gate 1 — Helium SVG Puppet PoC (Approved on First Try)
- `presets/art-bibles/channel_dna.json` — Locked Style 4 palette & art direction.
- `presets/art-bibles/svg_puppet_rig_contract.json` — Strict `svg-puppet-rig.v1` DOM hierarchy + `data-pivot` + ball-joint overlap rules.
- `scripts/preview_svg_puppet.py` — Deterministic contract validator (`validate_svg_puppet()`) + headless Chrome 4-pose stress grid & 1920×1080 in-scene previewer.
- `assets/puppets/royal_tailor.svg` (`36.8 KB`, `29` groups, `ok: true`) + previews `royal_tailor_4pose_stress.png` & `royal_tailor_in_scene.png`.
- `assets/references/style4/` — 4 preserved Style 4 reference assets (`royal_tailor_ref.jpg`, `emperor_pajama_ref.jpg`, `backdrop_throne_hall_crowd.jpg`, `backdrop_parade_street_crowd.jpg`).

### Gate 2 — Engine Built & Hard-Locked into Stack Style #2 (`paper-cutout-puppet`)
- `packages/video-v5/src/framework/SvgPuppetStage.tsx` — Deterministic synchronous Remotion SVG FK rig stage (`shotKind: "svg_puppet_stage"`):
  - 10 Pose-to-Pose presets (`idle-grounded`, `point-accuse`, `brag-arms-wide`, `shrug-sarcastic`, `panic-hands-up`, `skeptic-tilt`, `think-chin`, `hand-on-hip`, `bow-smug`, `walk-stride`) with `Easing.out(Easing.cubic)` + grounded holds (**ZERO continuous `sin()` dizzy wobble**).
  - 4 facial expressions (`calm`, `smug`, `shock`, `angry`) + automatic `captionWords`-synced mouth lip-flap (`speaking: true`).
  - Automatic walk-cycle when `xPct` translates, grounded contact shadows, `cameraKeyframes`, `speechBubble`, `emphasisText`, `StampTitle`, `TransitionOverlay`.
- Hard-wired across:
  - `packages/video-v5/src/framework/types.ts` (`svg_puppet_stage`, `remotion-v29`)
  - `packages/video-v5/src/framework/FrameworkShotComposition.tsx`
  - `presets/genres/paper-cutout-puppet.json` (`svg_puppet_stage` locked as #1 primary stage!)
  - `scripts/core/genre_director/presets.py`
  - `scripts/studio_framework_cli.py` (auto-discovers `assets/puppets/<svgKey>.svg` into `svgPaths`, resolves `atAnchor` inside `svg_puppet_stage`, tags `29.x` → `remotion-v29`)
  - `scripts/studio_quality_gates.py` (enforces `GATE_V29_SVG_PUPPET_CONTRACT` via `validate_svg_puppet()` before render!)
- Unit tests: `services/ai-sidecar/tests/test_v29_svg_puppet.py` (**passing**; `npx tsc --noEmit` = `TSC_OK`, full pytest suite green).

---

## 4. Exact Next Steps on the New Machine (Gate 3)

1. **(Optional, 1 min) Generate 2nd Puppet via Helium:**
   - Have **sub-agent Helium (`Gemini Helium High`)** convert `assets/references/style4/emperor_pajama_ref.jpg` → `assets/puppets/emperor_pajama.svg` and verify via:
     ```bash
     python3 scripts/preview_svg_puppet.py assets/puppets/emperor_pajama.svg
     ```
2. **Gate 3 — Mandatory Cheap-Model (`Hydrogen` / `Flash`) Acceptance Test:**
   - Spawn a **cheap sub-agent (`Model="flash"` / Hydrogen)** given ONLY the Stack #2 recipe + `assets/puppets/*.svg` + `assets/references/style4/*.jpg`.
   - Have the cheap model independently author a 20–30s 4-shot `project.json` (`schemaVersion: "29.0.0"`, `genreProfile: "paper-cutout-puppet"`, mixing `svg_puppet_stage` + `cutting_mat_evidence_stage` / `editorial_line_chart_stage`), run `build-audio` + `render --draft`, and pass `studio_quality_gates.py` **without Senior/Neon doing the work for it**.
   - Inspect the rendered draft MP4 at `>= 2.0 FPS` + `1920×1080` zoomed crops.

### Minimal Cheap-Model Shot Payload (`svg_puppet_stage`)
```json
{
  "shotId": "S01",
  "shotKind": "svg_puppet_stage",
  "payload": {
    "backdropImageKey": "bg_throne",
    "emphasisText": { "text": "THE INVISIBLE SUIT", "atSec": 0.25, "tone": "crimson" },
    "actors": [
      {
        "id": "tailor",
        "svgKey": "royal_tailor",
        "xPct": 50,
        "bottomPx": 130,
        "heightPx": 580,
        "poses": [
          { "atSec": 0.0, "pose": "point-accuse", "expression": "smug", "speaking": true },
          { "atSec": 3.0, "pose": "panic-hands-up", "expression": "shock", "speaking": true }
        ]
      }
    ]
  }
}
```

---

## 5. Architectural Warning — Evaluate Dedicated 2D Animation Runtimes Beyond Remotion

> [!IMPORTANT]
> **Remotion Limitation for Dense 2D Animation:** Remotion (DOM/Chromium frame-by-frame React rendering) is strong for documentary charts, evidence cards, and light motion graphics, **but may NOT be suitable for rich, high-density 2D character animation** (heavy multi-character skeletal acting, fluid physics/secondary motion, dense particle/scene effects, and fast local render iteration on 8–16 GB machines).
>
> **Action Item on New Machine:** Before scaling Stack #2 into a full multi-episode 2D cartoon pipeline, actively research & benchmark dedicated open-source 2D animation / rendering repos that pair cleanly with Helium-authored layered SVGs / vector rigs, such as:
> - **Rive** (state-machine 2D vector animation runtime) or **DragonBones / Spine-compatible** headless 2D rig renderers
> - **PixiJS / Skia / CanvasKit / Lottie / ThorVG** GPU-accelerated headless frame exporters (10x–30x faster than Chromium DOM screenshots)
> - **Motion Canvas / Revideo** or **Godot 4 Headless 2D (`Skeleton2D` + `AnimationPlayer` + `--write-movie`)** / **Blender 2D Grease Pencil**
> - **Hybrid option:** Keep Remotion ONLY for editorial charts/evidence (`CuttingMatEvidenceStage`, `EditorialLineChartStage`) while rendering dense 2D character scenes in a dedicated 2D animation engine and compositing via FFmpeg!

---

## 6. Copy-Paste Prompt to Resume on the New Machine
> Read `docs/HANDOFF-SVG-PUPPET-V29.md`. Gate 1 (Helium `royal_tailor.svg`) and Gate 2 (`SvgPuppetStage` locked into Stack #2) are done and pushed. First evaluate Section 5 (whether to keep Remotion or adopt a dedicated open-source 2D animation runtime/repo for dense cartoon animation), then proceed with Gate 3 (cheap-model Hydrogen acceptance test) and optional Helium `emperor_pajama.svg`.
