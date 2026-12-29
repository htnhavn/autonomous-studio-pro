# Mandatory Puppet Theater & Rigged SVG Craft Laws (v29.0)

Applies to **ALL** Stack-3 (`paper-cutout-puppet`) fable + economy episodes and samples.

1. **LOCKED CHANNEL VISUAL DNA (`presets/art-bibles/channel_dna.json` — Style 4 Gritty Satire Cartoon):**
   - Visual style is permanently locked to **OverSimplified × South Park × BlueJay** satire: oversized goofy round cartoon head (`1:2.8` head-to-body ratio), huge expressive staring white oval eyes with tiny black dot pupils, thick uneven hand-drawn black marker outlines (`#141416`), flat matte construction-paper fills in the curated editorial palette (`#C82B2B` crimson, `#E5A823` mustard, `#1E2D40` navy, `#F5EFE0` parchment).

2. **VECTOR SVG PUPPETS AUTHORED BY HELIUM (NO RASTER PIXEL SLICING / NO CANVAS2D MESH HACKS):**
   - **BANNED:** Slicing flat raster PNGs with OpenCV/NumPy heuristics (`puppet_rig_slicer.py`) or stretching raster grids with Canvas2D mesh skinning (`mesh_skeleton_detector.py` / `MeshPuppetStage.tsx`) — permanently retired.
   - **REQUIRED:** Every reusable foreground character is authored ONCE by **sub-agent Helium** from 1 approved reference image (or detailed Style 4 character brief) into a strictly structured, layered **`.svg` puppet** conforming to `presets/art-bibles/svg_puppet_rig_contract.json` (`svg-puppet-rig.v1`):
     - Hierarchical FK groups with exact `data-pivot="x,y"` (`puppet-root` → `leg-l/r` → `shin-l/r`; `upper-body` → `torso`, `head`, `arm-l/r` → `forearm-l/r` → `prop-socket-l/r`).
     - Rounded overlapping ball-joint caps at shoulders, elbows, knees, hips, and neck so rotating any joint `-110°..+110°` stays 100% seamless at 4K.
     - Built-in swappable expressions (`face-calm`, `face-smug`, `face-shock`, `face-angry`) and audio-driven South-Park-style talking mouth (`mouth-closed`, `mouth-open`).
   - **Mandatory 4-Pose Stress-Test Gate:** Before any `.svg` puppet enters `assets/puppets/`, render a 4-pose + 4-expression visual contact sheet (`idle`, `point-accuse`, `panic-arms-up`, `walk-stride`) and inspect at high resolution.

3. **HYBRID BACKDROP RULE (CROWDED RASTER BACKDROPS + VECTOR HERO PUPPETS):**
   - Foreground characters, props, speech bubbles, and economic charts are crisp **SVG**.
   - 16:9 establishing rooms/streets (`backdrop_throne_hall_crowd.jpg`, `backdrop_parade_street_crowd.jpg`) remain illustrated **crowded architectural backdrops** (12–18 background cartoon crowd characters along edges, open central foreground floor, architecture towering 4× human height).

4. **CLEAR MODEL DIVISION OF LABOR (CHEAP-MODEL OPERABILITY):**
   - **Coding/Reasoning Agent:** Maintains `svg_puppet_rig_contract.json`, deterministic validator, and `<SvgPuppetStage />`.
   - **Artist Sub-agent (`Gemini Helium`):** Converts character reference images into layered `.svg` puppets & props.
   - **Cheap Production Agent (`Hydrogen` / `Flash`):** Never writes SVG math or edits engine code — operates purely via `project.json` (`actor`, `pose`, `expression`, `speaking`).

5. **PACING, SUBTITLES & EXPRESSIVE VOICE:**
   - Keep `kineticCaptions: true` (clean readable bottom subtitles), use Pose-to-Pose keyframes with grounded holds (ZERO dizzy continuous `Math.sin()` wobbling), expressive theatrical voices (`Fenrir`/`Charon`), and inspect motion renders at `>= 2.0 FPS` + high-res close-ups.
