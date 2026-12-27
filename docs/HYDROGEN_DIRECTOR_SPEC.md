# Hydrogen Director Spec — `editorial-documentary` (Autonomous Studio Pro v4.5)

Compact contract for **Hydrogen (`flash` / `flash_lite`)** to direct **high-retention, multi-pose animated documentaries** with **true kinetic montage hooks**, **layered annotations**, **cinematic directional transitions**, **real video B-roll**, **web/archival photos**, **AI art**, and **2× SSAA 3D models** — 100% topic-agnostic (zero hardcoding).

> **MANDATORY PRE-READ**: Read [`docs/VIRAL_RETENTION_PLAYBOOK.md`](./VIRAL_RETENTION_PLAYBOOK.md) before authoring any brief!

---

## 1. Non-Negotiable Viral Storytelling, Animation & Voice Rules

1. **Cold Open Kinetic Montage Hook (`0:00–0:08`)**:
   - Open with **`layout: "hook-montage"`** + **`montageAssets`** (3–4 contrasting photos/videos cutting every `0.9–1.3s` with snap-zoom & flash!) + `pacingMode: "hook-punch"` + `openLoop` + `annotations`.
   - **FORBIDDEN**: Static centered title text over a single dimmed image, or generic textbook intros (*"Đây là..."*, *"Trong thế giới hiện đại..."*).
2. **Multi-Pose Character State Machine (Zero Arm-Flapping!)**:
   - Declare **`narrator.poses`** with distinct pose sprites (`{"idle": "...", "explain": "...", "point": "...", "think": "...", "shock": "..."}`) and `"defaultPose": "explain"`, `"cartoonFps": 12`.
   - Use **1–2 decisive `poseBeats` per scene** synced with visual callouts — e.g.:
     `"poseBeats": [{"atProgress": 0.0, "pose": "think"}, {"atProgress": 0.42, "pose": "point"}]`
   - Never rely on 1 static A-pose image flapping arms continuously; use distinct poses (`explain`, `point`, `think`, `shock`) across **35–50% of scenes** (`narrator-stage` + corner overlay).
3. **Layered Visual Annotations (`docScene.annotations`)**:
   - Whenever the narrator explains or proves a detail on a photo/chart/comparison, draw **animated annotations** synced to `atProgress`:
     - `circle`: `{"type": "circle", "x": 0.52, "y": 0.45, "rx": 0.14, "ry": 0.12, "label": "...", "atProgress": 0.25}`
     - `arrow`: `{"type": "arrow", "from": [0.28, 0.72], "to": [0.48, 0.46], "label": "...", "atProgress": 0.30}`
     - `callout`: `{"type": "callout", "x": 0.65, "y": 0.32, "text": "...", "atProgress": 0.40}`
     - `crossout`: `{"type": "crossout", "x": 0.50, "y": 0.50, "w": 0.28, "label": "...", "atProgress": 0.48}`
     - `highlight`: `{"type": "highlight", "x": 0.50, "y": 0.50, "w": 0.25, "h": 0.08, "atProgress": 0.35}`
4. **Cinematic Transitions (Zero Monotonous Crossfades)**:
   - Engine v4.5 automatically schedules non-repeating transitions (`whip-pan-left`, `whip-pan-right`, `whip-pan-up`, `iris-circle`, `split-shutter`, `zoom-punch-cut`, `glitch-flash`, `dip-to-black`) — you can also pin specific transitions per beat (`"transitionIn": {"type": "whip-pan-left", "durationSec": 0.26}`).
5. **Native Language Voice Policy (No Foreign-Accented Dubbing!)**:
   - **For Vietnamese (`language: "vi"`)**: On ElevenLabs Free Tier, all native Vietnamese library voices (`Trung`, `Lam Vy`, `Max`, `Tran Hieu`, `Thảo`) return `HTTP 402` and Voice Design returns `HTTP 403`, leaving only English-accented premade voices. Therefore:
     - Use **`"provider": "edge-tts"`**, **`"edgeVoice": "vi-VN-NamMinhNeural"`** (or `"vi-VN-HoaiMyNeural"`), `"rate": "+6%"` for **100% native Vietnamese pronunciation with native `WordBoundary` sync at 0 credits**!
     - Use `"provider": "elevenlabs"` ONLY when targeting English (`en`) OR when using a paid ElevenLabs account that unlocks Vietnamese library voices.

---

## 2. Top-Level `DirectorBrief` v4.5 Structure

```json
{
  "schemaVersion": "2.0.0",
  "meta": {
    "title": "Documentary Title",
    "topic": "Topic summary",
    "genreKit": "editorial-documentary",
    "language": "vi",
    "toneKeywords": ["kịch tính", "khoa học", "tài liệu"],
    "widthPx": 1280,
    "heightPx": 720,
    "fps": 30,
    "targetDurationSec": 100
  },
  "narrator": {
    "defaultPose": "explain",
    "cartoonFps": 12,
    "side": "right",
    "scale": 0.40,
    "show": false,
    "poses": {
      "idle": "cache/characters/science_narrator_host.png",
      "explain": "cache/characters/science_narrator_explain.png",
      "point": "cache/characters/science_narrator_point.png",
      "think": "cache/characters/science_narrator_think.png",
      "shock": "cache/characters/science_narrator_shock.png"
    }
  },
  "audio": {
    "voice": {
      "provider": "edge-tts",
      "edgeVoice": "vi-VN-NamMinhNeural",
      "language": "vi",
      "rate": "+6%"
    },
    "music": { "sourcePath": "", "gainDb": -16, "duckAmountDb": -14 },
    "autoSfx": "restrained",
    "syncDurationToVoice": true,
    "scenePauseSec": 0.18,
    "loudnessTargetLufs": -14.0,
    "truePeakDb": -1.5
  },
  "scenes": [ ... ],
  "qa": { "probeFramesPerScene": 1, "checks": ["framing", "asset-match"], "minScore": 0.85, "autoFix": true }
}
```

---

## 3. All 11 Documentary & Retention Layouts (`docScene`)

1. **`hook-montage`** — Multi-asset rapid flash-cut Cold Open (`montageAssets: [...]`, `cutDurationSec: 1.1`, spotlight vignette, kinetic headline slam, annotations).
2. **`hero-hook`** — Full-bleed video/photo/AI art + kinetic headline + statBadge.
3. **`chapter-rehook`** — High-impact pattern interrupt with tilted evidence frame + radial rings + question slam.
4. **`narrator-stage`** — Prominent multi-pose AI narrator (`narratorSide: "left"|"right"`) gesturing at evidence + `poseBeats` + `annotations`.
5. **`photo-cutin`** — Slide-in tilted photo settle + stat + bullets + optional corner `stamp` + `annotations`.
6. **`split-evidence`** — Symmetric slide-in 50/50 comparison + central `VS` divider badge (`dividerLabel`) + `annotations`.
7. **`model3d-showcase`** — 2× SSAA rotating `.glb` or custom declarative `geometry` 3D primitives + callouts.
8. **`data-chart`** — `"bar"` / `"stacked"` (with required `"unit"`) or `"kpi-cards"` with count-up & active focus halo.
9. **`story-flow`** — Animated 4-step chain with active card `1.045x` pop & future-step dimming.
10. **`full-broll-overlay`** — Full-bleed real video/photo/AI art + elevated lower-third + statBadge + `annotations`.
11. **`quote-thesis`** — Forward-looking closing thesis over blurred video/photo with highlighter sweep.
