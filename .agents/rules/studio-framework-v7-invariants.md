---
description: Non-negotiable architectural, craft, and quality invariants for Autonomous Studio Framework v7.0.
---

# Autonomous Studio Framework v7.0 — Mandatory Invariants

1. **Framework-First, Zero Episode Hardcoding:**
   - Never hardcode episode copy, screens, dates, or single-brand templates inside engine code (`packages/video-v5/src/framework/` or `scripts/studio_*.py`).
   - Every video MUST be a pure-data project (`projects/<slug>/project.json`) with topic-adaptive `artDirection` tokens.
2. **Remotion Chromium Only (Zero PIL UI):**
   - Permanently ban Pillow `ImageDraw` for typography, UI cards, device mockups, and document highlights. Use Remotion Framework v7.0 primitives exclusively.
   - Devices & animated hands MUST use generated/real assets (`scripts/asset_chroma_hand.py`) with crisp Chromium UI composited inside the measured screen quad.
3. **Anti-Dizzy Craft Laws (Empirically Verified on Vox, Kurzgesagt, LEMMiNO, Kallaway, Dave Jeltema):**
   - **Zero continuous text wobble:** Use physical `stamp-slam` (130ms slam + 65ms recoil → 100% static lock), `world-pinned`, `editorial-bar`, or `source-tag`.
   - **Zero sinusoidal camera shake:** Only unidirectional smooth moves (`dolly-in`, `dolly-out`, `pan-left`, `pan-right`, `snap-in`, `static`).
   - **No static JPEG slideshows:** Character shots must use multi-keyframe animation (`frames.length >= 2`) and/or living diegetic atmosphere (`rain`, `dust`, `screen_glow`).
   - **Tight Hook Budget:** Hook projects must enforce `<= 42s`, Gary Provost sentence-length rhythm, `>= 2` causal/conflict pivots (`but/yet/because/so/therefore`), and zero greeting formalities.
4. **4-Bus Real Commercial-Safe Audio Only:**
   - ZERO synthetic audio (`np.sin`), ZERO OS defaults, ZERO blacklisted stock tracks (`epic-trailer-drop`, `alarm-morning`, `sub-impact-gong`).
   - Every v7.0 script MUST include Bus 4 real environmental ambience (`ambienceCues[]`) alongside Voice, Music, and Broadcast Foley, plus `-91 dB` Hard Silence Drops for tension pivots.
5. **Deterministic Gates & Mandatory Direct Watch-Back:**
   - Never rely on LLM luck — enforce `scripts/studio_quality_gates.py` before and after render.
   - Never ship or grade a rendered video from contact sheets alone: always watch and listen to `watchback_proxy.mp4` via `read_file`, then polish flaws surgically using `--rerender-shot <id1,id2>`.
