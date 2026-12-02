# Hydrogen Director Spec — `editorial-documentary` (Autonomous Studio Pro v3)

Compact, token-efficient contract for **Hydrogen (`flash_lite`)** to direct **original, broadcast-grade multimedia documentary & explainer videos** for **ANY topic** inside Autonomous Studio Pro — combining:
1. **Real Web & Archival Photos** (Wikipedia PageImages + Openverse 700M+ CC + Wikimedia Commons, auto-verified & cited!)
2. **Free AI-Generated Illustrations** (Pollinations Flux / Perchance bridge / AI Horde)
3. **Real 3D `.glb` / Procedural 3D Models** (Khronos glTF-Sample-Assets + Poly Haven CC0 3D + 3-point rim-lit turntable renderer!)
4. **Broadcast Data Charts, Timelines & Thesis Cards**
5. **Real Vietnamese ElevenLabs Voiceover** (`eleven_flash_v2_5`, voice `FTYCiQT21H9XQvhRu0ch` *Trung - Soft, Smooth and Narrative*, with exact `/with-timestamps` word-level caption alignment & permanent cache!)

---

## 1. Strict 5-Step Workflow (Credit-Saving Rule!)

**CRITICAL ELEVENLABS CREDIT RULE**: ElevenLabs is a free-tier account!
- NEVER run `render-brief` until AFTER `hunt-assets` + `probe-brief` + Contact Sheet visual QA have 100% PASSED!
- Keep total narration concise & punchy (**~1,650 to 1,950 characters** / **~330–380 Vietnamese words** across **20–22 scenes** → renders to **~120–140 seconds** = 2 minutes cleanly while using <25% of free ElevenLabs quota!).
- Always use `.\.venv\Scripts\python.exe`.

1. **Author** declarative `DirectorBrief` JSON at `examples/briefs/<name>.json`.
2. **Validate** schema & character budget (`totalNarrationChars` should be `1550–2050`):
   ```powershell
   .\.venv\Scripts\python.exe scripts/studio_agent_cli.py validate-brief --brief examples/briefs/<name>.json --agent-name "Hydrogen Director"
   ```
3. **Hunt Real Web Photos + Generate Free AI Art + Fetch 3D Models** (0 ElevenLabs credits!):
   ```powershell
   .\.venv\Scripts\python.exe scripts/studio_agent_cli.py hunt-assets --brief examples/briefs/<name>.json --agent-name "Hydrogen Director"
   ```
4. **Probe & Visual QA (1 single vision call!)**:
   ```powershell
   .\.venv\Scripts\python.exe scripts/studio_agent_cli.py probe-brief --brief examples/briefs/<name>.json --out-dir exports/probe_<name> --agent-name "Hydrogen Director"
   ```
   Read `exports/probe_<name>/contact_sheet.jpg` with ONE `read_file` call.
   - Check EVERY real web photo, AI illustration, and 3D render!
   - If ANY hunted web photo looks irrelevant/off-topic/blurry, change its `query`/`entity` (or switch to `source: "ai-image"` with a clear English prompt), clear its `path`, and re-run `hunt-assets` + `probe-brief`!
5. **Render Final Master MP4 ONCE** (with ElevenLabs Vietnamese narration + exact timestamps + SFX + auto-ducked cinematic BGM + `-14 LUFS`):
   ```powershell
   .\.venv\Scripts\python.exe scripts/studio_agent_cli.py render-brief --brief examples/briefs/<name>.json --output exports/<name>.mp4 --agent-name "Hydrogen Director"
   ```

---

## 2. Top-Level `DirectorBrief` JSON Structure

```json
{
  "schemaVersion": "2.0.0",
  "meta": {
    "title": "Vietnamese Documentary Title",
    "topic": "Short topic description",
    "genreKit": "editorial-documentary",
    "language": "vi",
    "toneKeywords": ["tài liệu", "kể chuyện", "phân tích"],
    "widthPx": 1280,
    "heightPx": 720,
    "fps": 30,
    "targetDurationSec": 125
  },
  "audio": {
    "voice": {
      "provider": "elevenlabs",
      "apiKeyEnvVar": "ELEVENLABS_API_KEY",
      "voiceId": "JBFqnCBsd6RMkjVDRZzb",
      "modelId": "eleven_flash_v2_5",
      "language": "vi",
      "stability": 0.48,
      "similarityBoost": 0.78,
      "style": 0.22,
      "speed": 1.0
    },
    "music": { "gainDb": -17, "duckAmountDb": -14 },
    "syncDurationToVoice": true,
    "scenePauseSec": 0.45,
    "loudnessTargetLufs": -14.0,
    "truePeakDb": -1.5
  },
  "colorGrade": { "enabled": false },
  "scenes": [ ... ],
  "qa": { "probeFramesPerScene": 1, "checks": ["framing", "asset-match"], "minScore": 0.8, "autoFix": true }
}
```

---

## 3. Declarative Asset Slots (`web`, `ai-image`, `3d-model`)

Always write **English** `query` / `entity` / `prompt` strings for maximum accuracy on Wikipedia, Openverse, Wikimedia Commons, Pollinations Flux, and Khronos/Poly Haven 3D!

- **Real Web / Archival Photo**:
  `{"source": "web", "entity": "ASML_Holding", "query": "ASML EUV lithography cleanroom", "pickIndex": 0}`
  *(Use `entity` when targeting a real person, company, landmark, or invention on Wikipedia; omit `entity` for general documentary photography via Openverse/Wikimedia!)*
- **Free AI-Generated Editorial Illustration** (for invisible/microscopic/conceptual scenes that no real camera can photograph!):
  `{"source": "ai-image", "prompt": "dramatic scientific editorial illustration of golden laser beam vaporizing molten tin droplet into glowing extreme ultraviolet plasma inside dark vacuum chamber, cinematic lighting", "provider": "auto"}`
- **Real Rotating 3D `.glb` / Procedural 3D Model**:
  `{"source": "3d-model", "query": "optics lens camera", "preset": "optics"}`
  *(Available Khronos real `.glb` tags: `camera/lens/optics`, `helmet/scifi/ai`, `watch/precision/nano`, `lantern/light/energy`, `car/industry/transport`, `boombox/audio`; Poly Haven 522+ CC0 objects; procedural presets: `wafer`, `optics`, `globe`.)*

---

## 4. All 8 Generalized Documentary Layouts (`docScene`)

Themes (`theme`): `"obsidian"` (dark tech/cinema), `"navy"` (deep investigative/3D), `"paper"` (warm magazine analysis), `"sepia"` (archival history). Shift theme across acts!

1. **`hero-hook`** (Full-bleed real photo or AI art + gradient scrim + chapter pill + bold title + optional `statBadge`):
   `{"layout": "hero-hook", "theme": "obsidian", "chapter": "CHƯƠNG 01", "title": "...", "subtitle": "...", "statBadge": "380 TRIỆU USD", "kenBurns": "zoom-in"}`
2. **`photo-cutin`** (Framed real photo on `left` or `right` with `tone: "normal"|"sepia"|"bw"` + year/badge + big `stat` + 2–3 fact cards + optional `stamp`):
   `{"layout": "photo-cutin", "theme": "paper", "photoSide": "left", "eyebrow": "BỐI CẢNH", "title": "...", "badge": "1984", "stat": "100%", "bullets": ["...", "..."], "stamp": "ĐỘC QUYỀN", "tone": "sepia"}`
3. **`split-evidence`** (50/50 dual real photo / AI art comparison — put `asset` inside BOTH `left` and `right`!):
   `{"layout": "split-evidence", "theme": "obsidian", "eyebrow": "SO SÁNH", "title": "...", "left": {"title": "...", "color": "cyan", "stat": "...", "bullets": ["..."], "asset": {"source": "web", "query": "..."}}, "right": {"title": "...", "color": "amber", "stat": "...", "bullets": ["..."], "stamp": "BƯỚC NGOẶT", "asset": {"source": "ai-image", "prompt": "..."}}}`
4. **`model3d-showcase`** (Live rotating real 3D `.glb` / procedural 3D model + 3-point studio rim light + technical leader-line callouts!):
   `{"layout": "model3d-showcase", "theme": "navy", "eyebrow": "MÔ HÌNH 3D", "title": "...", "turntableDeg": 85, "tiltDeg": 18, "callouts": [{"label": "TẦN SỐ", "value": "50.000 lần/giây"}, {"label": "BƯỚC SÓNG", "value": "13.5 nanomet"}]}`
5. **`data-chart`** (`chartType: "bar" | "stacked" | "kpi-cards"` — optional inset real photo on right for `bar`!):
   - `bar`: `{"layout": "data-chart", "theme": "paper", "chartType": "bar", "eyebrow": "DỮ LIỆU", "title": "...", "bars": [{"label": "...", "value": 95, "valueLabel": "95%", "color": "cyan"}, ...]}`
   - `stacked`: `{"layout": "data-chart", "theme": "obsidian", "chartType": "stacked", "title": "...", "series": [{"name": "...", "color": "cyan"}, ...], "columns": [{"label": "2018", "values": [10,20]}, ...]}`
   - `kpi-cards`: `{"layout": "data-chart", "theme": "navy", "chartType": "kpi-cards", "title": "...", "cards": [{"value": "180 Tấn", "label": "Trọng lượng", "sublabel": "3 máy bay Boeing 747", "color": "gold"}, ...]}`
6. **`story-flow`** (Chronological timeline or step-by-step chain with animated rail + bottom `takeaway`):
   `{"layout": "story-flow", "theme": "paper", "eyebrow": "TIẾN TRÌNH", "title": "...", "steps": [{"year": "1984", "label": "...", "detail": "...", "color": "blue"}, ...], "takeaway": "..."}`
7. **`full-broll-overlay`** (Full-bleed real photo or AI art with sleek documentary lower-third + upper-right `statBadge`):
   `{"layout": "full-broll-overlay", "theme": "obsidian", "title": "...", "subtitle": "...", "statBadge": "50.000 Hz", "kenBurns": "pan-right"}`
8. **`quote-thesis`** (Cinematic closing thesis / quote over blurred photo or paper with highlighter sweep behind `highlightWord`):
   `{"layout": "quote-thesis", "theme": "obsidian", "eyebrow": "GÓC NHÌN ĐỊA CHÍNH TRỊ", "quote": "...", "highlightWord": "...", "attribution": "..."}`
