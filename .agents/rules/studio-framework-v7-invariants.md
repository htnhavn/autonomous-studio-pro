---
description: Non-negotiable architectural, craft, and quality invariants for Autonomous Studio Framework v8.0.
---

# Autonomous Studio Framework v8.0 — Mandatory Invariants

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
   - **Tight Hook Budget:** Hook projects must enforce `<= 42s`, Gary Provost sentence-length rhythm, `>= 2` causal/conflict pivots (`but/yet/because/so/therefore`), and zero greeting formalities.
4. **4-Bus Real Commercial-Safe Audio Only:**
   - ZERO synthetic audio (`np.sin`), ZERO OS defaults, ZERO blacklisted stock tracks (`epic-trailer-drop`, `alarm-morning`, `sub-impact-gong`).
   - Every script MUST include Bus 4 real environmental ambience (`ambienceCues[]`) alongside Voice, Music, and Broadcast Foley, plus `-91 dB` Hard Silence Drops for tension pivots.
5. **Deterministic Gates & Mandatory Direct Watch-Back:**
   - Never rely on LLM luck — enforce `scripts/studio_quality_gates.py` before and after render.
   - Render fast previews with `--draft` (`720p24`), always watch & listen to `watchback_proxy.mp4` via `read_file`, then polish surgically with `--rerender-shot <id1,id2>` before final 1080p master.
