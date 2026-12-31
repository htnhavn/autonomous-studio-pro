"""v34.0 Tests: Mathematically Verified Kinematics, Calm Storytelling Pacing & 12-Expression Facial Logic."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from engines.character_forge import hydrate_cast_manifest
from engines.lane_router import recommend_stack_for_prompt
from engines.skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch
from preview_svg_puppet import validate_svg_puppet
from studio_quality_gates import validate_creative_animation_budget


def test_v34_motion_and_facial_node_invariants():
    """Verify 36/36 FK poses, zero dangling brackets, zero flamingo knees, 12 expressions, 120ms face lead & blink rules."""
    js = r"""
    import { POSE_PRESETS, POSE_ENERGY_TIER, SIDE_VIEW_POSES, clampJointsV34, ACTION_LOOPS } from './scripts/engines/motion_library.mjs';
    import { CANONICAL_EXPRESSIONS, normalizeExpression, evaluateFacialState, evaluateBlinkProgress, evaluateMouthState, FACE_LEAD_SEC } from './scripts/engines/facial_logic.mjs';

    const errors = [];
    if (Object.keys(POSE_PRESETS).length !== 36) errors.push('expected 36 poses');
    if (!ACTION_LOOPS.includes('talk-subtle')) errors.push('missing talk-subtle');

    for (const [name, p] of Object.entries(POSE_PRESETS)) {
      const al = p['arm-l'] || 0, fl = p['forearm-l'] || 0;
      const ar = p['arm-r'] || 0, fr = p['forearm-r'] || 0;
      if (!SIDE_VIEW_POSES.has(name)) {
        if (al > 55 && fl < -18) errors.push(`dangling left elbow in ${name}`);
        if (ar < -55 && fr > 18) errors.push(`dangling right elbow in ${name}`);
      } else {
        if ((p['shin-l'] || 0) < 0 || (p['shin-r'] || 0) < 0) errors.push(`flamingo knee in ${name}`);
      }
      if (POSE_ENERGY_TIER[name] === undefined) errors.push(`missing tier for ${name}`);
    }

    // Clamp invariant tests
    const badFront = clampJointsV34({ 'arm-r': -90, 'forearm-r': 85, 'arm-l': 80, 'forearm-l': -70 }, 'front');
    if (badFront['forearm-r'] > 18 || badFront['forearm-l'] < -18) errors.push('front clamp failed');
    const badSide = clampJointsV34({ 'shin-l': -32, 'shin-r': -18 }, 'side');
    if (badSide['shin-l'] < 0 || badSide['shin-r'] < 0) errors.push('side knee clamp failed');

    // Facial taxonomy & unknown fallback (MUST be neutral, NEVER calm!)
    if (CANONICAL_EXPRESSIONS.length !== 12) errors.push('expected 12 canonical expressions');
    if (normalizeExpression('sad') !== 'despair') errors.push('sad alias failed');
    if (normalizeExpression('terrified') !== 'panic') errors.push('terrified alias failed');
    if (normalizeExpression('not_a_real_mood_xyz') !== 'neutral') errors.push('unknown must fallback to neutral');

    // 120ms face-before-body lead
    const stAhead = evaluateFacialState({
      actor: { id: 'a1', expression: 'neutral' },
      poses: [
        { atSec: 0.0, pose: 'idle-grounded', expression: 'neutral' },
        { atSec: 2.0, pose: 'facepalm-despair', expression: 'despair' },
      ],
      sec: 1.92, // 80ms before body keyframe -> within 120ms lead!
      seed: 42,
      captionWords: [],
      speaking: false,
    });
    if (FACE_LEAD_SEC !== 0.12 || stAhead.expr !== 'despair') errors.push(`face lead failed: ${stAhead.expr}`);

    // Psychological blink suppression on shock & panic
    for (const expr of ['shock', 'panic']) {
      for (let t = 0; t < 10; t += 0.05) {
        if (evaluateBlinkProgress({ sec: t, seed: 7, expr, swapSec: null, prevExpr: null, turnSec: null }) > 0) {
          errors.push(`blink not suppressed on ${expr}`);
          break;
        }
      }
    }

    // 4-state lip-sync check (peak at phase=0.25 of 0.6s 2-syllable word = 0.35s)
    const mO = evaluateMouthState(0.35, [{ startSec: 0.2, endSec: 0.8, word: 'bốn' }], true);
    const mClosed = evaluateMouthState(1.2, [{ startSec: 0.2, endSec: 0.8, word: 'bốn' }], true);
    if (mO.mouthState !== 'o') errors.push(`expected o mouth, got ${mO.mouthState}`);
    if (mClosed.mouthState !== 'closed') errors.push(`expected closed mouth, got ${mClosed.mouthState}`);

    console.log(JSON.stringify({ ok: errors.length === 0, errors }));
    """
    proc = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout.strip())
    assert res["ok"] is True, f"Node v34 invariant failures: {res['errors']}"


def test_v34_character_forge_metadata_and_eyewear_clearance(tmp_path):
    """Verify dark visor lid colors (robot/astronaut) and expanded eyewear radii (no shock eye collision)."""
    cast = [
        {"id": "banker_monocle", "archetype": "kurz-banker", "eyewear": "monocle"},
        {"id": "sci_glasses", "archetype": "kurz-scientist", "eyewear": "glasses"},
        {"id": "astro_visor", "archetype": "kurz-astronaut"},
        {"id": "bot_oled", "archetype": "kurz-robot", "accentColor": "#38D9F5"},
        {"id": "duck_host", "archetype": "kurz-duck"},
    ]
    paths = hydrate_cast_manifest({"castManifest": cast}, tmp_path)
    for cid, p in paths.items():
        rep = validate_svg_puppet(Path(p))
        assert rep["ok"] is True, f"{cid} failed contract: {rep}"

    banker_svg = Path(paths["banker_monocle"]).read_text(encoding="utf-8")
    sci_svg = Path(paths["sci_glasses"]).read_text(encoding="utf-8")
    astro_svg = Path(paths["astro_visor"]).read_text(encoding="utf-8")
    bot_svg = Path(paths["bot_oled"]).read_text(encoding="utf-8")
    duck_svg = Path(paths["duck_host"]).read_text(encoding="utf-8")

    assert 'r="17.5"' in banker_svg and 'data-eyewear="monocle"' in banker_svg
    assert 'width="34" height="28"' in sci_svg and 'data-eyewear="glasses"' in sci_svg
    assert 'data-face-family="humanoid-visor"' in astro_svg and 'data-lid-color="#1E293B"' in astro_svg
    assert 'data-face-family="kurz-robot"' in bot_svg and 'data-lid-color="#0B1120"' in bot_svg
    assert 'data-face-family="kurz-duck"' in duck_svg


def test_v34_motion_restraint_and_facial_coherence_gates():
    """Verify all 7 new v34 gates catch violations and pass grounded calm-hold + emotion-coherent projects."""
    bad_proj = {
        "schemaVersion": "34.0.0",
        "genreProfile": "kurzgesagt-vector",
        "castManifest": [
            {"id": "host", "archetype": "kurz-duck"},
            {"id": "ceo", "archetype": "kurz-banker"},
            {"id": "bot", "archetype": "kurz-robot"},
        ],
        "script": {
            "lines": [
                {"id": "L01", "text": "Calm intro", "deliveryMode": "calm-explainer"},
                {"id": "L02", "text": "Crisis drop", "deliveryMode": "urgent-escalation"},
            ]
        },
        "shotSpecs": [
            {
                "shotId": "S01",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {
                    "scenePreset": "kurz_central_bank",
                    "framing": "wide",
                    "metaphor": {"kind": "bank_vault_drain", "xPct": 70},
                    "actors": [
                        {
                            "id": "host", "svgKey": "host", "xPct": 22, "speaking": True,
                            "poses": [
                                {"atSec": 0.0, "pose": "panic-hands-up", "spring": True, "expression": "weird_typo_mood"},
                                {"atSec": 0.4, "pose": "think-chin", "joints": {"arm-r": -90, "forearm-r": 80}, "expression": "explaining"},
                            ],
                        },
                        {
                            "id": "ceo", "svgKey": "ceo", "xPct": 48, "speaking": False,
                            "poses": [{"atSec": 0.0, "pose": "jump-celebrate", "action": "hop-bounce", "expression": "neutral"}],
                        },
                    ],
                },
            },
            {
                "shotId": "S02",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {
                    "scenePreset": "kurz_stock_floor",
                    "framing": "closeup",
                    "actors": [
                        {"id": "bot", "svgKey": "bot", "xPct": 25, "poses": [{"atSec": 0.0, "pose": "idle-grounded", "expression": "happy"}]},
                    ],
                },
            },
        ],
    }
    bad_res = validate_creative_animation_budget(bad_proj)
    assert bad_res["ok"] is False
    joined = " | ".join(bad_res["errors"])
    for gate in (
        "GATE_UNKNOWN_EXPRESSION",
        "GATE_FACIAL_EMOTION_COHERENCE",
        "GATE_MOTION_RESTRAINT",
        "GATE_POSE_HOLD_RATIO",
        "GATE_NO_DANGLING_ELBOW",
        "GATE_EMOTION_SPRING_SYNC",
        "GATE_LISTENER_STILLNESS",
    ):
        assert gate in joined, f"Expected {gate} in errors, got: {joined}"

    good_proj = {
        "schemaVersion": "34.0.0",
        "genreProfile": "kurzgesagt-vector",
        "castManifest": bad_proj["castManifest"],
        "script": bad_proj["script"],
        "shotSpecs": [
            {
                "shotId": "S01",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {
                    "scenePreset": "kurz_central_bank",
                    "framing": "wide",
                    "metaphor": {"kind": "bank_vault_drain", "xPct": 72},
                    "actors": [
                        {
                            "id": "host", "svgKey": "host", "xPct": 22, "speaking": True, "action": "talk-subtle",
                            "poses": [
                                {"atSec": 0.0, "pose": "idle-grounded", "expression": "explaining"},
                                {"atSec": 2.4, "pose": "point-chart-high", "expression": "serious", "gaze": "right"},
                            ],
                        },
                        {
                            "id": "ceo", "svgKey": "ceo", "xPct": 46, "speaking": False, "action": "breathe-alive",
                            "poses": [{"atSec": 0.0, "pose": "arms-crossed", "expression": "neutral"}],
                        },
                    ],
                },
            },
            {
                "shotId": "S02",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {
                    "scenePreset": "kurz_stock_floor",
                    "framing": "closeup",
                    "metaphor": {"kind": "domino_collapse", "xPct": 70},
                    "actors": [
                        {
                            "id": "bot", "svgKey": "bot", "xPct": 26, "speaking": True,
                            "poses": [
                                {"atSec": 0.0, "pose": "think-chin", "expression": "worried"},
                                {"atSec": 1.6, "pose": "facepalm-despair", "expression": "despair"},
                            ],
                        },
                    ],
                },
            },
            {
                "shotId": "S03",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {
                    "scenePreset": "kurz_city_skyline",
                    "framing": "medium",
                    "metaphor": {"kind": "bond_iceberg_freeze", "xPct": 70},
                    "actors": [
                        {
                            "id": "host", "svgKey": "host", "xPct": 24, "speaking": True, "action": "talk-subtle",
                            "poses": [{"atSec": 0.0, "pose": "idle-grounded", "expression": "explaining"}],
                        },
                    ],
                },
            },
        ],
    }
    good_res = validate_creative_animation_budget(good_proj)
    assert good_res["ok"] is True, f"Clean v34 project failed: {good_res['errors']}"


def test_v34_live_render_4_archetypes_kinematics_and_expressions(tmp_path):
    """Live Skia render proving Option A rest compensation + procedural 12-expression faces across all 4 families."""
    rec = recommend_stack_for_prompt("Hoạt hình Kurzgesagt về sụp đổ ngân hàng")
    assert int(str(rec["schemaVersion"]).split(".")[0]) >= 34
    assert len(rec["creativeDirectionContractV34"]["canonicalExpressions"]) == 12

    probe = probe_skia_compositor()
    assert probe["ok"] is True and probe["v34Kinematics"] is True and probe["expressionCount"] == 12

    cast = [
        {"id": "duck", "archetype": "kurz-duck"},
        {"id": "bot", "archetype": "kurz-robot", "accentColor": "#38D9F5"},
        {"id": "banker", "archetype": "kurz-banker", "eyewear": "monocle"},
        {"id": "astro", "archetype": "kurz-astronaut"},
    ]
    svg_paths = hydrate_cast_manifest({"castManifest": cast}, tmp_path)
    timeline = {"artDirection": {"palette": {"bg": "#080D1A", "accent": "#38D9F5"}}, "svgPaths": svg_paths, "mediaPaths": {}}
    shots = [
        {
            "shotId": "V01",
            "shotKind": "kurz_vector_stage",
            "durationSec": 1.5,
            "payload": {
                "scenePreset": "kurz_central_bank",
                "framing": "medium",
                "metaphor": {"kind": "bond_iceberg_freeze", "xPct": 70, "label": "FROZEN"},
                "actors": [
                    {"id": "banker", "svgKey": "banker", "xPct": 24, "speaking": True, "action": "talk-subtle",
                     "poses": [{"atSec": 0.0, "pose": "think-chin", "expression": "worried", "gaze": "right"},
                               {"atSec": 0.9, "pose": "facepalm-despair", "expression": "despair"}]},
                ],
            },
        },
        {
            "shotId": "V02",
            "shotKind": "kurz_vector_stage",
            "durationSec": 1.5,
            "payload": {
                "scenePreset": "kurz_deep_cosmos",
                "framing": "wide",
                "actors": [
                    {"id": "bot", "svgKey": "bot", "xPct": 24, "poses": [{"atSec": 0.0, "pose": "salute-formal", "expression": "angry"}]},
                    {"id": "astro", "svgKey": "astro", "xPct": 74, "poses": [{"atSec": 0.0, "pose": "telescope-look", "expression": "shock"}]},
                ],
            },
        },
    ]
    jobs = [build_skia_job_spec(sh, timeline, tmp_path / f"{sh['shotId']}.mp4", fps=15, width=640, height=360, draft=True) for sh in shots]
    out = render_skia_shots_batch(jobs)
    assert isinstance(out, list) and len(out) == 2
    for j in jobs:
        assert Path(j["output"]).is_file() and Path(j["output"]).stat().st_size > 4000
