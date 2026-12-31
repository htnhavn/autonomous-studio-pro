---
trigger: always_on
description: Mandatory Hydrogen/Helium subagent delegation, budgeted batch runner enforcement, and fast render workflow
---

# Mandatory Production Delegation & Fast Render Protocol (v29.2)

## 1. MANDATORY Model Division of Labor (DO NOT VIOLATE)
When the user asks to produce, author, or revise an episode, sample clip, or visual art asset in this repository:

1. **Pure-Data Episode Production (`project.json`, `batch.json`, script/shot JSON, `studio_batch_cli.py`):**
   - Heavy models (`Neon`, `Opus`, `Sonnet`, `Carbon`) **MUST ALWAYS** delegate pure-data authoring to **Hydrogen (`Model="flash"`)** — crowned default film producer after winning the v32 head-to-head duel (`294` vs `261` beats, `1` vs `2` revisions, faster render, cleaner chart typography). Use **Helium (`Model="Gemini Helium (High)"`)** as backup producer if Hydrogen hits quota.
   - **STRICT BAN ON `flash_lite` (`gemini-3.5-flash-lite`):** NEVER invoke `Model="flash_lite"` under any circumstances (mechanically blocked as `MODEL_BANNED` in `.agents/hooks/engine_guard.py`).
   - Give the producer subagent a concise, self-contained brief: genre preset path, `recommend-stack`, `castManifest` / `scenePreset` / `motion_library` requirements, target duration, and the exact `studio_batch_cli.py` commands (`preflight -> audio -> render-sample`).
   - **NEVER** author or iterate pure-data `project.json` directly on a heavy coding model (`Neon`/`Carbon`/`Opus`/`Sonnet`).
   - Producer subagents **MUST NEVER** edit engine code (`packages/`, `scripts/`, `engines/`, `presets/`, `.agents/`) — mechanically blocked by 3-layer Engine Lock (`.agents/hooks.json` + OS `chmod a-w` + SHA-256 seal).

2. **New Vector SVG Puppets & Visual Art (`assets/puppets/*.svg`, custom SVG props):**
   - **MUST ALWAYS** delegate to a **Helium** subagent via `invoke_subagent(TypeName="self", Model="Gemini Helium (High)", Role="Helium SVG Puppet Artist", Prompt=...)` using `presets/art-bibles/svg_puppet_rig_contract.json` (`svg-puppet-rig.v1`) and verify with `scripts/preview_svg_puppet.py` (4-pose stress test) before use.

3. **Engine & Pipeline Engineering (`packages/`, `scripts/`, tests):**
   - Handled strictly by authorized Senior Coding Agents (**`Neon`** / **`Carbon`**) when explicitly instructed by the user (unlock via sanctioned `scripts/engine_lock.py unlock` → edit → `pytest` → re-lock with `scripts/engine_lock.py lock` + GPI update). Cheap/producer models (`Hydrogen`, `Helium`, `Flash`, `DeepSeek`) remain **permanently hard-denied** from modifying or unlocking engine code.

## 2. Mandatory Engine Runner Enforcement
- All production audio and render jobs **MUST** run through:
  ```bash
  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py preflight --manifest projects/<batch>/batch.json
  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py audio --manifest projects/<batch>/batch.json
  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py render-sample --manifest projects/<batch>/batch.json
  ```
- Direct `studio_framework_cli.py build-audio|render` and `studio_agent_cli.py render-brief|probe-brief` are refused (exit `2`) unless invoked via the budgeted runner (`STUDIO_BATCH_RUNNER=1`) or explicit engineer debug `--unsafe-direct`.

## 3. Mandatory Deterministic Style-Stack & 4-Lane Routing (ZERO Guessing for Cheap Models!)
Before writing `project.json`, the Hydrogen subagent **MUST** call the deterministic router:
```bash
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py recommend-stack --prompt "<user topic & style>"
services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py engine-status
```
- Follow the returned `recommendedGenreProfile`, `artBible`, `presetPath`, and `defaultShotMix`.
- After authoring `project.json`, inspect lane assignments before rendering:
  ```bash
  services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py plan-lanes --project projects/<slug>
  ```
- **Automatic 4-Lane Switching (`scripts/engines/lane_router.py`):**
  - **Lane A (`native-vector` — `resvg-py` + `h264_videotoolbox`, 0 Chromium, fastest):** default for `svg_puppet_stage` and `kurz_vector_stage`.
  - **Lane B (`open-bone` — `@openbone/cli`):** automatic for `openbone_rig_stage` OR any shot providing `payload.obonePath` / `payload.rigMode: "ik-mesh"`.
  - **Lane C (`godot-4` — Godot 4.8 `--write-movie`):** automatic for `godot_world_stage` OR `kurz_vector_stage` with `particlePreset` / `swarmCount >= 20`.
  - **Lane D (`remotion` — `packages/video-v5`):** default for editorial proof, charts, PDFs, `d3-geo` maps, `shiki` code diffs, and fallback when `--force-remotion` or `payload.rendererBackend: "remotion"`.

## 4. Mandatory 4-Tier Fast Render Loop
Always climb in order — never jump straight to master:
1. **Tier 0 — Data Gate (`<2s`, free):** `services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py validate --project projects/<slug>` -> fix all script/timeline gate errors first.
2. **Tier 1 — Audio Once:** Lock `project.json` script (`provider: "gemini-tts"`, `requestMode: "single_request"`), run `studio_batch_cli.py preflight` -> `audio` ONCE. Never re-run TTS when iterating visuals (`--skip-audio`).
3. **Tier 2 — Fast Preview:** Use `--animatic` (~15–25s, 1 PNG/shot on shared Chromium) for rapid pacing checks when needed, then `render-sample` (`--draft`: `960x540@15fps` on <=8.5GB RAM hosts / `1280x720@15fps` on 16+GB, lossless `-c:v copy` concat on hard cuts, macOS `h264_videotoolbox` HW encode, shared Chromium batch browser).
4. **Tier 3 — Self-Watch & Surgical Polish:** Watch `exports/<slug>/watchback_proxy_draft.mp4` (`frames` + `audio`) via `read_file`, then fix only flawed shots (`--skip-audio --rerender-shot <id1,id2>`). Run final 1080p30 master ONCE.

## 5. 3-Layer Engine Lock & Mandatory Creative Direction Contract (v32.0)
- **Zero Engine Access for Producers (Mechanically Enforced):**
  - Layer 1: `.agents/hooks.json` (`PreToolUse` -> `.agents/hooks/engine_guard.py`) hard-denies `edit_file`, `write_file`, and mutating `run_command` targeting `scripts/`, `packages/`, `engines/`, `presets/`, or `.agents/` whenever `scripts/.engine_lock_mode` exists OR when run by a cheap/producer model (`flash`, `hydrogen`, `helium`, `deepseek`, `lite`).
  - Layer 2: `scripts/engine_lock.py lock` removes OS write bits (`chmod a-w`) on all protected engine files.
  - Layer 3: `studio_batch_cli.py` and `studio_framework_cli.py` verify `scripts/.engine_seal.json` SHA-256 on every invocation and exit `3` (`ENGINE_TAMPER_DETECTED`) on any mismatch.
- **Mandatory Cinema Direction & Visual Metaphor Contract (`schemaVersion: "33.0.0"`):**
  - Producers MUST obey real Kurzgesagt visual storytelling (NEVER 4-puppet disco rows!): max `2` foreground `hero` actors per shot (`>= 20%` apart, zero path crossing), put supporting cast in `role: "crowd"` depth plane, keep `inlineChart` `>= 28%` opposite foreground heroes, vary camera `framing` (`wide` + `medium`/`closeup`), include `>= 1` animated `payload.metaphor` setpiece (`bank_vault_drain`, `bond_iceberg_freeze`, `domino_collapse`, `scale_balance_tip`, `server_overload`, `black_hole_pull`, `crowd_wave_silhouette`), max `1` focal emblem per shot, and match acting emotion strictly to narration `deliveryMode` (`GATE_FOCAL_HIERARCHY`, `GATE_NO_ACTOR_COLLISION`, `GATE_CHART_ACTOR_CLEARANCE`, `GATE_EMBLEM_RESTRAINT`, `GATE_EMOTION_MOOD_SYNC`, `GATE_CINEMATIC_FRAMING`, `GATE_VISUAL_METAPHOR_REQUIRED`).
  - Heavy/coding models (`Neon`, `Carbon`, `Opus`, `Sonnet`) MUST NEVER write or edit `projects/*/project.json` — only delegate to `Hydrogen` (`Model="flash"`) and audit outputs.

