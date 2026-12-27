---
description: Non-negotiable architectural, craft, and quality invariants for Autonomous Studio Framework v9.0.
---

# Autonomous Studio Framework v9.0 — Mandatory Invariants

1. **Framework-First, Zero Episode Hardcoding:**
   - Never hardcode episode copy, screens, dates, or single-brand templates inside engine code (`packages/video-v5/src/framework/` or `scripts/studio_*.py`).
   - Every video MUST be a pure-data project (`projects/<slug>/project.json`) with topic-adaptive `artDirection` tokens.
2. **Zero AI-Slop Images & Zero PIL UI (Free Vector/Animated-SVG/Footage + Remotion Native):**
   - Permanently ban Pillow `ImageDraw` for typography, UI cards, device mockups, and document highlights.
   - Do **NOT** generate full-frame AI images or floating AI cartoon hands — source free commercial-safe footage, real PDFs, **pre-animated open-source SVGs** (`Iconify line-md/meteocons/svg-spinners`), **60fps Lottie JSONs** (`Google Noto`/`LottieFiles`), and **modular CC0 vector parts** (`free_asset_hunter.py`).
   - Never overlay flat UI onto tilted bitmap device mockups — always use `CleanDevice3DStage` (hardware bezel + screen inside the exact same CSS 3D matrix -> `0.0px` misalignment).
   - Never hand-code ugly LLM stickmen — mount modular transparent SVG/PNG character parts onto `SkeletalRigStage` hierarchical 2D bones.
3. **Anti-Dizzy Craft Laws (Empirically Verified on Vox, Kurzgesagt, LEMMiNO, Kallaway, Dave Jeltema):**
   - **Zero continuous text wobble:** Use physical `stamp-slam` (130ms slam + 65ms recoil → 100% static lock), `world-pinned`, `editorial-bar`, or `source-tag`.
   - **Zero sinusoidal camera shake:** Only unidirectional smooth moves (`dolly-in`, `dolly-out`, `pan-left`, `pan-right`, `snap-in`, `static`).
   - **Tight Hook & Long-Form Retention Architecture:** Hook projects must enforce `<= 42s`, Gary Provost sentence-length rhythm, `>= 2` causal/conflict pivots (`but/yet/because/so/therefore`), and zero greeting formalities. Long-form / retention slices (`>= 90s`) MUST enforce 3 chained curiosity loops (`0:00–0:30` high-energy burst + 30s pivot → `0:30–1:15` participatory escalation → `1:15–2:00` scale compression + diegetic rewind / silence re-hook).
   - **Anti-AI Tactile Polish (Vox / Dodford / MagnatesMedia / Mustard):** Always use `RoughenEdgesDefs` on paper cutouts & highlighters, 12fps dual-framerate crumple/grain (`DualFpsCrumpleOverlay`), focus-rack entrances (`blur -> sharp`), impact-only 220ms micro-shake, and the FFmpeg final 10% polish pass (Halation + temporal film grain). Never add generic decorative colored accent stripes (`borderTop`/`borderLeft` bars) above or beside text boxes — they scream AI-template UI.
4. **4-Bus + 3-Band Real Commercial-Safe Audio Only:**
   - ZERO synthetic audio (`np.sin`), ZERO OS defaults, ZERO blacklisted stock tracks (`epic-trailer-drop`, `alarm-morning`, `sub-impact-gong`).
   - Every script MUST include Bus 4 real environmental ambience (`ambienceCues[]`), 3-band vertical SFX stacks (`impact-3band` / `transition-3band` + `riserLeadSec`), J-cuts (`jCutLeadSec`), VO presence carving (`1–3kHz -3.5dB`), and `-91 dB` Hard Silence Drops.
   - **Music Mood & Organic Foley Law:** Never default historical/satirical scripts onto aggressive Phonk (`dark-synth-pulse`) — tag every `musicCues[]` entry with `mood` matching the scene tone (`noir-jazz-cool`, `satire-scheme`, `detective-covert`, `epic-incredulity`). Never slice silent noise floors (`<-45 dB`) or stack dry AI-template hits: use acoustic recordings (`Bass drum.ogg`, `WWS Typewriter.ogg`, transient-aligned foley), room early-reflection glue, micro-humanized repeats, and a `<= -13.5 dB` non-climax cap (`GATE_MUSIC_MOOD_COHERENCE`, `GATE_SFX_HOT_GAIN`).
   - Always enforce `genreProfile` (`presets/genres/*.json`) via `GATE_STYLE_COHESION` so no video mixes clashing styles.
5. **Deterministic Gates & Mandatory Direct Watch-Back:**
   - Never rely on LLM luck — enforce `scripts/studio_quality_gates.py` before and after render.
   - **Zero Silent Black Frames:** Register all assets under `mediaAssets` (enforced pre-render via `GATE_MISSING_MEDIA_KEY` / `GATE_MISSING_MEDIA_FILE`) and verify `openingFrameYavg` passes `GATE_FIRST_FRAME_STUTTER` (never ship frame 0 black/duplicate drops).
   - Render fast previews with `--draft` (`720p24`), always watch & listen to `watchback_proxy.mp4` via `read_file`, then polish surgically with `--rerender-shot <id1,id2>` before final 1080p master.
