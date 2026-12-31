"""Deterministic Style-Stack & Multi-Engine Lane Router (v30.0).

Eliminates LLM guesswork for cheap producer models (`Hydrogen` / `Flash`):
  1. `recommend_stack_for_prompt(prompt, *, genre_override=None)` deterministically maps any
     Vietnamese or English topic/style prompt to the exact Stack, `genreProfile`, `artBible`,
     recommended `shotKind` mix, and per-shot rendering lane (`native-vector`, `open-bone`,
     `godot-4`, `remotion`).
  2. `resolve_shot_lane(shot, registry, *, genre_profile=None, force_remotion=False)` applies
     explicit overrides, payload complexity signals (`obonePath`, `rigMode`, `particlePreset`,
     `swarmCount`), and graceful fallback policies when a lane binary is missing on another host.
  3. `plan_project_lanes(project_or_timeline, registry)` audits every shot in a project and
     returns an exact lane assignment table before rendering starts.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import BackendRegistry, ShotRendererBackend

STACK_CATALOG: dict[str, dict[str, Any]] = {
    "paper-cutout-puppet": {
        "stackId": "stack-3-paper-cutout-diorama",
        "genreProfile": "paper-cutout-puppet",
        "schemaVersion": "35.0.0",
        "artBible": "presets/art-bibles/paper_diorama_svg_contract.json",
        "presetPath": "presets/genres/paper-cutout-puppet.json",
        "whenToUse": "Tactile 100% Pure-Vector Paper-Cutout Diorama x Satirical Explainer (Helium borderless layered SVGs + 2.5D shadow-box parallax + editorial charts/cards).",
        "shotLaneMap": {
            "paper_diorama_stage": "native-vector (Lane A, 100% pure-SVG 2.5D paper shadow-box + cardstock shadows + cotton grain)",
            "cutting_mat_evidence_stage": "native-vector (Lane A, nativeFastChart: true + unified paper finish)",
            "editorial_line_chart_stage": "native-vector (Lane A, nativeFastChart: true + unified paper finish)",
        },
        "defaultShotMix": ["paper_diorama_stage", "cutting_mat_evidence_stage", "editorial_line_chart_stage"],
        "keywords": (
            "ngụ ngôn", "fable", "satire", "châm biếm", "oversimplified", "south park",
            "bluejay", "cắt giấy", "puppet", "rối", "hoàng đế", "emperor", "kinh tế",
            "economy", "lạm phát", "inflation", "lãi suất", "fed", "bank", "ngân hàng",
            "lịch sử", "history", "cartoon", "hoạt hình hài",
        ),
    },
    "kurzgesagt-vector": {
        "stackId": "stack-4-paper-diorama-vector",
        "genreProfile": "kurzgesagt-vector",
        "schemaVersion": "35.0.0",
        "artBible": "presets/art-bibles/paper_diorama_svg_contract.json",
        "presetPath": "presets/genres/kurzgesagt-vector.json",
        "whenToUse": "100% Pure-Vector Tactile Paper-Cutout x Kurzgesagt Diorama (0% AI bitmap images, 0% GoAnimate dolls, Helium-crafted borderless multi-layer SVGs + Skia 2.5D shadow-box parallax + crisp editorial data).",
        "shotLaneMap": {
            "paper_diorama_stage": "native-vector (Lane A, 100% pure-SVG 2.5D paper shadow-box + cardstock shadows + cotton grain)",
            "editorial_line_chart_stage": "native-vector (Lane A, nativeFastChart: true + unified paper finish)",
            "cutting_mat_evidence_stage": "native-vector (Lane A, nativeFastChart: true + unified paper finish)",
            "animated_map_stage": "remotion (Lane D, d3-geo world map)",
            "data_story_chart": "remotion (Lane D, D3 spring bars / waffle grid)",
        },
        "defaultShotMix": ["paper_diorama_stage", "editorial_line_chart_stage", "cutting_mat_evidence_stage"],
        "keywords": (
            "kurzgesagt", "kurgetzag", "vũ trụ", "cosmos", "space", "hố đen", "black hole",
            "khoa học", "science", "tế bào", "cell", "miễn dịch", "immune", "nguyên tử",
            "atom", "quantum", "sinh học", "biology", "flat vector", "hành tinh", "planet",
            "nổ hạt", "particle", "bloom", "đại cảnh", "swarm",
        ),
    },
    "viral-svg-explainer": {
        "stackId": "stack-2-viral-svg-explainer",
        "genreProfile": "viral-svg-explainer",
        "schemaVersion": "20.0.0",
        "artBible": "presets/genres/viral-svg-explainer.json",
        "presetPath": "presets/genres/viral-svg-explainer.json",
        "whenToUse": "Minimal dark drafting-grid SVG explainer (@diepykien / @tienvetuiai), ratio grids, icon multiplication.",
        "shotLaneMap": {
            "visual_explainer_stage": "remotion (Lane D, SMIL line-md SVGs + Lottie)",
            "evidence_cutout_stage": "remotion (Lane D, primary-source quote cards)",
            "shiki_code_diff_stage": "remotion (Lane D, focused code diff)",
        },
        "defaultShotMix": ["visual_explainer_stage", "evidence_cutout_stage", "data_story_chart"],
        "keywords": (
            "tối giản", "minimal", "svg explainer", "diepykien", "tienvetuiai",
            "icon", "drafting grid", "ratio grid", "mô hình tư duy", "mental model",
        ),
    },
    "vox-investigative": {
        "stackId": "stack-1-investigative-doc",
        "genreProfile": "vox-investigative",
        "schemaVersion": "19.0.0",
        "artBible": "presets/genres/vox-investigative.json",
        "presetPath": "presets/genres/vox-investigative.json",
        "whenToUse": "Johnny Harris / Vox investigative documentary using real photos, footage, corkboards, PDFs, maps.",
        "shotLaneMap": {
            "graded_footage": "remotion + FFmpeg hybrid footage spine",
            "smooth_still_stage": "remotion (Lane D, subpixel Ken Burns)",
            "corkboard_canvas_stage": "remotion (Lane D, red-string evidence wall)",
            "tilted_document_spotlight": "remotion (Lane D, real 300-DPI PDF spotlight)",
            "animated_map_stage": "remotion (Lane D, d3-geo routes)",
        },
        "defaultShotMix": ["graded_footage", "corkboard_canvas_stage", "tilted_document_spotlight", "animated_map_stage"],
        "keywords": (
            "phóng sự", "documentary", "tài liệu", "điều tra", "investigative",
            "vox", "johnny harris", "corkboard", "hồ sơ", "pdf", "footage",
            "vụ trộm", "heist", "chiến tranh", "geopolitics", "địa chính trị",
        ),
    },
    "tech-teardown": {
        "stackId": "stack-1-tech-teardown",
        "genreProfile": "tech-teardown",
        "schemaVersion": "19.0.0",
        "artBible": "presets/genres/tech-teardown.json",
        "presetPath": "presets/genres/tech-teardown.json",
        "whenToUse": "Fireship / ByteByteGo engineering teardown with code diffs, system architecture, benchmarks.",
        "shotLaneMap": {
            "shiki_code_diff_stage": "remotion (Lane D, Shiki AST diff)",
            "progressive_architecture_stage": "remotion (Lane D, step-by-step system nodes)",
            "benchmark_matrix_stage": "remotion (Lane D, comparative table)",
            "clean_device_3d": "remotion (Lane D, 3D phone/laptop mockup)",
        },
        "defaultShotMix": ["shiki_code_diff_stage", "progressive_architecture_stage", "benchmark_matrix_stage"],
        "keywords": (
            "code", "lập trình", "architecture", "kiến trúc hệ thống", "api", "database",
            "server", "gpu", "ai saas", "fireship", "bytebytego", "benchmark", "teardown",
            "kubernetes", "docker", "rust", "python", "typescript",
        ),
    },
}


@dataclass(frozen=True)
class LaneDecision:
    shot_id: str
    shot_kind: str
    lane: str
    backend: ShotRendererBackend | None
    reason: str
    degraded_fallback: bool = False


def recommend_stack_for_prompt(
    prompt: str,
    *,
    genre_override: str | None = None,
    registry: BackendRegistry | None = None,
) -> dict[str, Any]:
    """Deterministically pick the right Style Stack & Lane plan for a producer prompt."""
    low = f" {(prompt or '').lower()} "
    if genre_override and genre_override in STACK_CATALOG:
        chosen_key = genre_override
        score_map = {genre_override: 999}
    else:
        explicit_styles = {
            "kurzgesagt-vector": ("kurzgesagt", "kurgetzag", "flat vector", "kurzgesagt-vector"),
            "paper-cutout-puppet": ("oversimplified", "south park", "bluejay", "cắt giấy", "paper-cutout"),
            "viral-svg-explainer": ("diepykien", "tienvetuiai", "svg explainer", "viral-svg"),
            "vox-investigative": ("vox", "johnny harris", "vox-investigative"),
            "tech-teardown": ("fireship", "bytebytego", "tech-teardown"),
        }
        score_map = {}
        for key, spec in STACK_CATALOG.items():
            hits = sum(1 for kw in spec["keywords"] if kw in low)
            hits += sum(5 for kw in explicit_styles.get(key, ()) if kw in low)
            score_map[key] = hits
        best_key, best_score = max(score_map.items(), key=lambda kv: kv[1])
        # Default to Stack 3 (`paper-cutout-puppet`) when animation/storytelling prompt has no clear match
        chosen_key = best_key if best_score > 0 else "paper-cutout-puppet"

    spec = STACK_CATALOG[chosen_key]
    puppets_dir = Path(__file__).resolve().parents[2] / "assets" / "puppets"
    available_puppets = sorted(p.stem for p in puppets_dir.glob("*.svg")) if puppets_dir.is_dir() else []
    health = registry.health_report() if registry is not None else {}
    return {
        "recommendedGenreProfile": spec["genreProfile"],
        "stackId": spec["stackId"],
        "schemaVersion": spec["schemaVersion"],
        "artBible": spec["artBible"],
        "presetPath": spec["presetPath"],
        "whenToUse": spec["whenToUse"],
        "defaultShotMix": spec["defaultShotMix"],
        "shotLaneMap": spec["shotLaneMap"],
        "availablePuppets": available_puppets,
        "creativeDirectionContractV33": {
            "corePhilosophy": "ONE clear visual focal point per shot (Kurzgesagt/Vox storytelling, NEVER chaotic 4-puppet disco!). Mix wide/medium/closeup framings, animated Visual Metaphors, crisp data stages, and depth-layered `role: 'crowd'` supporting characters.",
            "castManifestForge": "Declare distinct full-body characters in `project.castManifest` using 6 true Kurzgesagt anatomies (`kurz-duck` teardrop bird with real wings, `kurz-robot` capsule OLED droid, `kurz-astronaut`, `kurz-scientist`, `kurz-banker`, `kurz-human`).",
            "castArchetypes": ["kurz-human", "kurz-duck", "kurz-astronaut", "kurz-robot", "kurz-scientist", "kurz-banker"],
            "scenePresets": [
                "kurz_deep_cosmos", "kurz_city_skyline", "kurz_central_bank", "kurz_stock_floor",
                "kurz_bio_cell", "kurz_atom_quantum", "kurz_data_center", "kurz_ocean_trench",
                "kurz_science_lab", "kurz_public_plaza", "kurz_planet_surface", "kurz_factory_floor",
            ],
            "metaphorPresets": [
                "bank_vault_drain", "bond_iceberg_freeze", "domino_collapse", "scale_balance_tip",
                "server_overload", "black_hole_pull", "rocket_trajectory", "crowd_wave_silhouette",
            ],
            "framingModes": ["wide", "medium", "closeup"],
            "actorDepthRoles": {
                "hero": "Max 2 foreground focal actors per shot, separated >=20% xPct, never crossing paths, >=28% away from inlineChart, bottomPx >= 145.",
                "crowd": "Optional background characters (0.66x scale, elevated depth plane, calm reactions) to convey large casts without visual clutter.",
            },
            "actionLoops": [
                "breathe-alive", "talk-subtle", "talk-expressive", "walk-cycle", "run-cycle", "hop-bounce",
                "float-zero-g", "panic-tremble", "cheer-crowd", "type-frantic", "march-parade",
                "stagger-dizzy", "nod-agree",
            ],
            "actingEmblems": ["idea", "sweat", "exclaim", "question", "anger", "spark", "money", "heart"],
            "cinemaGatesV33": [
                "GATE_FOCAL_HIERARCHY (max 2 foreground heroes/shot)",
                "GATE_NO_ACTOR_COLLISION (>=20% separation, zero crossing)",
                "GATE_CHART_ACTOR_CLEARANCE (>=28% between inlineChart & hero)",
                "GATE_EMBLEM_RESTRAINT (max 1 focal hero emblem/shot)",
                "GATE_EMOTION_MOOD_SYNC (no celebratory poses/actions on crisis/serious lines)",
                "GATE_CINEMATIC_FRAMING (mix wide + medium/closeup)",
                "GATE_VISUAL_METAPHOR_REQUIRED (>=1 payload.metaphor scene)",
            ],
        },
        "creativeDirectionContractV35": {
            "philosophy": "100% Pure-Vector Tactile Paper-Cutout Diorama (0% AI images, 0% SynthID, 0% GoAnimate black outlines, 0% JS fillRect programmer art!). Every illustrated shot is a multi-plane SVG diorama authored by Helium SVG Artist (`paper-diorama-svg.v1`), composited with directional cardstock drop-shadows, cotton-paper grain, foreground occlusion, and smooth 2.5D camera parallax.",
            "svgContract": "presets/art-bibles/paper_diorama_svg_contract.json",
            "svgValidator": "services/ai-sidecar/.venv/bin/python scripts/validate_paper_svg.py <path.svg> --preview-dir <dir>",
            "shotKind": "paper_diorama_stage",
            "colorScripts": [
                "gilded_institution", "abyssal_ice", "storm_amber",
                "vault_crimson", "noir_spotlight", "solar_cosmos", "editorial_ivory",
            ],
            "cameraMoves": ["slow-push", "slow-pull", "tilt-down-reveal", "pan-right", "pan-left", "dramatic-close"],
            "lightingModes": ["none", "sunbeams", "underwater", "spotlight"],
            "propAnimations": ["bob", "sway", "spin", "pulse", "crack-reveal", "drain-down", "rise-up", "slide-right", "slide-left", "none"],
            "forbiddenInV35": [
                "openbone_rig_stage (causes clone-pointing artifacts)",
                "godot_world_stage (breaks paper craft materiality)",
                "character_forge procedural GoAnimate dolls with thick black outlines",
            ],
        },
        "creativeDirectionContractV34": {
            "motionPhilosophy": "Grounded 2D animation restraint (80%+ calm held poise, max 1 deliberate asymmetric gesture every 2.5-5s, still listeners, ZERO bouncing on calm narration; Tier 3 impact snaps reserved for genuine climax!).",
            "energyTiers": {
                "T0_calm_hold": ["idle-grounded"],
                "T1_conversational": ["read-clipboard", "typing-work", "hand-on-hip", "arms-crossed", "lean-forward-whisper", "wave-hello", "salute-formal", "telescope-look"],
                "T2_emphasis": ["point-accuse", "point-up-eureka", "point-left", "point-chart-high", "brag-arms-wide", "shrug-sarcastic", "skeptic-tilt", "think-chin", "bow-smug", "facepalm-despair", "megaphone-shout", "stop-halt", "balance-scale", "lean-back-laugh", "floating-zero-g"],
                "T3_climax_action": ["walk-stride", "run-sprint", "panic-hands-up", "jump-celebrate", "crouch-hide", "clap-cheer", "carry-heavy", "push-strain", "fall-tumble", "kneel-plead", "victory-fist", "shock-freeze"],
            },
            "canonicalExpressions": [
                "neutral", "calm", "explaining", "skeptic", "worried", "serious",
                "smug", "happy", "shock", "panic", "angry", "despair",
            ],
            "gazeModes": ["camera", "left", "right", "up", "down", "target"],
            "facialRules": "Expression leads body by 120ms; gaze leads head by 140ms; rest mouth strictly matches emotional valence (NEVER smile on serious/urgent/angry/shock/despair lines!).",
            "v34Gates": [
                "GATE_UNKNOWN_EXPRESSION (only 12 canonical expressions + aliases)",
                "GATE_FACIAL_EMOTION_COHERENCE (expression must match script deliveryMode)",
                "GATE_MOTION_RESTRAINT (no T3 panic/jump/bounce loops on calm narration)",
                "GATE_POSE_HOLD_RATIO (>=0.9s hold between pose changes; zero fidgeting)",
                "GATE_NO_DANGLING_ELBOW (anatomically valid joints only)",
                "GATE_EMOTION_SPRING_SYNC (no spring:true on calm storytelling)",
                "GATE_LISTENER_STILLNESS (non-speaking hero stays calm T0/T1)",
            ],
        },
        "fastEditorialHint": "Set `payload.nativeFastChart: true` on `editorial_line_chart_stage` and `cutting_mat_evidence_stage` to render at 150+ FPS on Skia Lane A instead of Chromium.",
        "referenceProjectExample": "projects/v29_gate3_emperor/project.json",
        "batchRunnerContract": {
            "voiceRequired": {
                "provider": "gemini-tts",
                "requestMode": "single_request",
                "modelId": "gemini-2.5-flash-preview-tts",
                "voiceId": "Puck",
            },
            "manifestExample": {
                "batchId": "sample_batch",
                "projects": ["projects/<slug>"],
                "sampleProject": "projects/<slug>",
                "maxTtsRequests": 1,
                "maxRenderAttempts": 2,
                "targetDurationSec": 26,
                "durationToleranceSec": 15,
                "concurrency": 2,
            },
        },
        "keywordScores": score_map,
        "availableLanes": {k: bool(v.get("available")) for k, v in health.items()} if health else None,
        "mandatoryWorkflow": [
            "1. Delegate pure-data project.json authoring to Hydrogen (`Model='flash'`); new .svg puppets to Helium.",
            "2. Run `studio_framework_cli.py validate --project projects/<slug>` (<2s, free).",
            "3. Run `studio_batch_cli.py preflight -> audio -> render-sample --manifest projects/<batch>/batch.json`.",
            "4. Engine automatically routes each shot to the fastest capable lane (Lane A/B/C/D) and concats via FFmpeg.",
        ],
    }


def resolve_shot_lane(
    shot: dict[str, Any],
    registry: BackendRegistry,
    *,
    force_remotion: bool = False,
) -> LaneDecision:
    """Resolve the exact rendering lane for a shot using explicit overrides, complexity signals, and fallbacks."""
    shot_id = str(shot.get("shotId") or "?")
    kind = str(shot.get("shotKind") or "")
    payload = shot.get("payload") or {}

    if force_remotion:
        return LaneDecision(shot_id, kind, "remotion", None, "force_remotion=True override")

    explicit = str(payload.get("rendererBackend") or shot.get("rendererBackend") or "").strip().lower()
    if explicit == "remotion":
        return LaneDecision(shot_id, kind, "remotion", None, "Explicit payload.rendererBackend='remotion'")

    by_name = {b.name: b for b in registry.all_backends()}

    # 1. Explicit lane request
    if explicit and explicit in by_name:
        b = by_name[explicit]
        ok, detail = b.is_available()
        if ok:
            return LaneDecision(shot_id, kind, b.name, b, f"Explicit rendererBackend='{explicit}'")
        if payload.get("allowFallback"):
            return _fallback_lane(shot_id, kind, by_name, f"Explicit `{explicit}` unavailable ({detail})")
        raise RuntimeError(f"Shot `{shot_id}` explicitly requested `{explicit}` which is unavailable: {detail}")

    # 2. Automatic complexity-based promotion (smart lane switching!)
    #    - If payload supplies `.obone` rig or `rigMode: "ik-mesh"` -> Lane B (`open-bone`)
    if kind == "openbone_rig_stage" or payload.get("obonePath") or payload.get("rigMode") == "ik-mesh":
        b = by_name.get("open-bone")
        if b is not None:
            ok, detail = b.is_available()
            if ok:
                return LaneDecision(shot_id, kind, "open-bone", b, "Weighted-mesh IK / .obone rig routed to Lane B")
            if payload.get("allowFallback") or kind != "openbone_rig_stage":
                return _fallback_lane(shot_id, kind, by_name, f"Lane B unavailable ({detail})")
            raise RuntimeError(f"Shot `{shot_id}` ({kind}) requires Lane B (`open-bone`): {detail}")

    #    - If shot is `godot_world_stage` OR heavy physics/MultiMesh world (`physicsPreset`, `useGodot`, `swarmCount >= 200`) -> Lane C (`godot-4`)
    #      (Lightweight Kurzgesagt `particlePreset` & moderate swarms stay on Lane A Skia Additive HDR at 150+ FPS!)
    wants_godot = (
        kind == "godot_world_stage"
        or bool(payload.get("physicsPreset"))
        or bool(payload.get("useGodot"))
        or (kind == "kurz_vector_stage" and int(payload.get("swarmCount") or 0) >= 200)
    )
    if wants_godot:
        b = by_name.get("godot-4")
        if b is not None:
            ok, detail = b.is_available()
            if ok:
                return LaneDecision(shot_id, kind, "godot-4", b, "2D physics / massive MultiMesh world routed to Lane C (Godot 4)")
            if payload.get("allowFallback") or kind != "godot_world_stage":
                return _fallback_lane(shot_id, kind, by_name, f"Lane C unavailable ({detail})")
            raise RuntimeError(f"Shot `{shot_id}` ({kind}) requires Lane C (`godot-4`): {detail}")

    # 3. Standard Lane A (`native-vector` Skia Unified) for `paper_diorama_stage`, `svg_puppet_stage`, `kurz_vector_stage`, and opt-in `nativeFastChart`
    if kind in ("paper_diorama_stage", "svg_puppet_stage", "kurz_vector_stage") or (
        kind in ("editorial_line_chart_stage", "cutting_mat_evidence_stage") and bool(payload.get("nativeFastChart"))
    ):
        b = by_name.get("native-vector")
        if b is not None:
            ok, detail = b.is_available()
            if ok:
                return LaneDecision(shot_id, kind, "native-vector", b, "Unified Rust-Skia vector/particle/chart stage routed to Lane A")
            if kind != "kurz_vector_stage":
                return LaneDecision(shot_id, kind, "remotion", None, f"Fallback to Lane D (Lane A unavailable: {detail})", True)
            raise RuntimeError(f"Shot `{shot_id}` ({kind}) requires Lane A (`native-vector`): {detail}")

    # 4. Default Lane D (`remotion`) for documentary charts, PDFs, Shiki code, d3-geo maps, footage overlays
    return LaneDecision(shot_id, kind, "remotion", None, "Editorial/chart/documentary shot routed to Lane D (Remotion)")


def _fallback_lane(
    shot_id: str,
    kind: str,
    by_name: dict[str, ShotRendererBackend],
    why: str,
) -> LaneDecision:
    nv = by_name.get("native-vector")
    if nv is not None and nv.is_available()[0]:
        return LaneDecision(shot_id, kind, "native-vector", nv, f"{why} -> degraded to Lane A (native-vector)", True)
    return LaneDecision(shot_id, kind, "remotion", None, f"{why} -> degraded to Lane D (remotion)", True)


def plan_project_lanes(
    project_or_timeline: dict[str, Any],
    registry: BackendRegistry,
    *,
    force_remotion: bool = False,
) -> dict[str, Any]:
    """Produce a deterministic per-shot lane routing table for pre-render inspection."""
    shots = project_or_timeline.get("shots") or project_or_timeline.get("shotSpecs") or []
    plan = []
    counts: dict[str, int] = {}
    for sh in shots:
        dec = resolve_shot_lane(sh, registry, force_remotion=force_remotion)
        counts[dec.lane] = counts.get(dec.lane, 0) + 1
        plan.append({
            "shotId": dec.shot_id,
            "shotKind": dec.shot_kind,
            "lane": dec.lane,
            "reason": dec.reason,
            "degradedFallback": dec.degraded_fallback,
        })
    return {
        "genreProfile": project_or_timeline.get("genreProfile"),
        "laneCounts": counts,
        "shots": plan,
    }
