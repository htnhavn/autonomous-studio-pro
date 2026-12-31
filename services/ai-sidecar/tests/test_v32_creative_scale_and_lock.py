"""v32.0 Tests: 3-Layer Engine Lock, Mandatory Creative Direction Gates & 30-Cast/10-Scene/300-Anim Live Proof."""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from engines.character_forge import ARCHETYPES, hydrate_cast_manifest
from engines.skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch
from preview_svg_puppet import validate_svg_puppet
from studio_quality_gates import validate_creative_animation_budget, validate_shot_specs_schema


def _load_guard_module():
    guard_path = ROOT / ".agents" / "hooks" / "engine_guard.py"
    spec = importlib.util.spec_from_file_location("engine_guard", guard_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_pretooluse_hook_blocks_cheap_models_from_modifying_engine():
    guard = _load_guard_module()
    assert (ROOT / ".agents" / "hooks.json").is_file()

    # flash-lite is strictly banned everywhere (even inside projects/)
    res_banned = guard.evaluate({
        "modelName": "gemini-3.5-flash-lite",
        "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "projects" / "demo" / "project.json")}},
    })
    assert res_banned["decision"] == "deny" and "MODEL_BANNED" in res_banned["reason"]

    # Allowed producer models (Hydrogen / Helium / DeepSeek) MUST be denied editing any engine file
    for model in ("gemini-4-hydrogen-tiered-high", "gemini-4-helium-high", "deepseek-flash"):
        res_edit = guard.evaluate({
            "modelName": model,
            "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "scripts" / "studio_batch_cli.py")}},
        })
        assert res_edit["decision"] == "deny" and "ENGINE_LOCKED" in res_edit["reason"]

        res_shell = guard.evaluate({
            "modelName": model,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "python3 scripts/engine_lock.py unlock"}},
        })
        assert res_shell["decision"] == "deny"

        res_chmod = guard.evaluate({
            "modelName": model,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "chmod +w scripts/studio_batch_cli.py"}},
        })
        assert res_chmod["decision"] == "deny"

        # Editing inside projects/ MUST still be allowed
        res_ok = guard.evaluate({
            "modelName": model,
            "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "projects" / "demo" / "project.json")}},
        })
        assert res_ok["decision"] == "allow"


def test_engine_seal_detects_tampering(tmp_path, monkeypatch):
    import engine_lock

    fake_scripts = tmp_path / "scripts"
    fake_scripts.mkdir(parents=True)
    target = fake_scripts / "studio_batch_cli.py"
    target.write_text("print('clean')\n", encoding="utf-8")

    monkeypatch.setattr(engine_lock, "ROOT", tmp_path)
    monkeypatch.setattr(engine_lock, "SEAL_PATH", fake_scripts / ".engine_seal.json")
    monkeypatch.setattr(engine_lock, "LOCK_FLAG_PATH", fake_scripts / ".engine_lock_mode")
    monkeypatch.setattr(engine_lock, "PROTECTED_GLOBS", ("scripts/*.py",))

    sealed = engine_lock.seal_engine(lock_files=True)
    assert sealed["ok"] is True and sealed["locked"] is True
    assert engine_lock.verify_engine_seal()["ok"] is True

    # OS write bit removed -> normal open('w') fails with PermissionError
    with pytest.raises(PermissionError):
        target.write_text("force_remotion=True\n", encoding="utf-8")

    # Even if someone forced write bit back and tampered without re-sealing, SHA-256 seal catches it!
    engine_lock._set_writable(target, True)
    target.write_text("force_remotion=True\n", encoding="utf-8")
    rep = engine_lock.verify_engine_seal()
    assert rep["ok"] is False
    assert "scripts/studio_batch_cli.py" in rep["modified"]

    # Clean unlock restores writability
    engine_lock.unlock_engine()
    assert not (fake_scripts / ".engine_lock_mode").exists()


def test_v32_creative_direction_gates_reject_lazy_2pose_script_before_tts():
    lazy_project = {
        "schemaVersion": "32.0.0",
        "genreProfile": "kurzgesagt-vector",
        "shotSpecs": [
            {
                "shotId": "S01",
                "shotKind": "kurz_vector_stage",
                "startAnchor": 0.0,
                "endAnchor": "end",
                "payload": {
                    "scenePreset": "kurz_deep_cosmos",
                    "actors": [{"id": "a1", "svgKey": "royal_tailor", "poses": [{"atSec": 0.0, "pose": "idle-grounded"}]}],
                },
            }
        ],
    }
    res = validate_shot_specs_schema(lazy_project)
    assert res["ok"] is False
    joined = " | ".join(res["errors"])
    assert "GATE_CAST_AND_SCENE_BUDGET" in joined
    assert "GATE_ANIMATION_DENSITY" in joined
    assert "GATE_NO_STATIC_FROZEN_SHOT" in joined


def test_v32_live_proof_30_characters_10_scenes_300_animations(tmp_path):
    """End-to-end engine proof: 30 full-body rigged characters + 10 parallax Kurzgesagt scenes + >=300 fluid animations."""
    probe = probe_skia_compositor()
    if not probe.get("ok"):
        pytest.skip(f"Skia compositor unavailable: {probe}")
    assert probe.get("poseCount", 0) >= 36
    assert probe.get("actionLoopCount", 0) >= 12
    assert probe.get("composableAnimations", 0) >= 300
    assert probe.get("scenePresetCount", 0) >= 12

    scenes = [
        "kurz_deep_cosmos", "kurz_city_skyline", "kurz_central_bank", "kurz_stock_floor", "kurz_bio_cell",
        "kurz_atom_quantum", "kurz_data_center", "kurz_ocean_trench", "kurz_science_lab", "kurz_public_plaza",
    ]
    poses_cycle = [
        "point-up-eureka", "brag-arms-wide", "walk-stride", "run-sprint", "jump-celebrate", "typing-work",
        "panic-hands-up", "clap-cheer", "think-chin", "wave-hello", "floating-zero-g", "victory-fist",
        "point-accuse", "shrug-sarcastic", "read-clipboard", "megaphone-shout", "balance-scale", "telescope-look",
    ]
    actions_cycle = [
        "talk-expressive", "walk-cycle", "run-cycle", "hop-bounce", "float-zero-g", "panic-tremble",
        "cheer-crowd", "type-frantic", "march-parade", "stagger-dizzy", "nod-agree", "breathe-alive",
    ]
    emblems_cycle = ["idea", "sweat", "exclaim", "question", "anger", "spark", "money", "heart"]
    exprs_cycle = ["calm", "smug", "shock", "angry"]

    # 1. Declare 30 distinct full-body Kurzgesagt characters
    cast_manifest = [
        {"id": f"kurz_cast_{i:02d}", "archetype": ARCHETYPES[(i - 1) % len(ARCHETYPES)]}
        for i in range(1, 31)
    ]
    svg_paths = hydrate_cast_manifest({"castManifest": cast_manifest}, tmp_path)
    assert len(svg_paths) == 30
    for cid, sp in svg_paths.items():
        v = validate_svg_puppet(Path(sp))
        assert v["ok"], f"{cid} failed svg-puppet-rig.v1: {v}"

    # 2. Choreograph 10 scenes x 3 distinct actors/scene = all 30 characters animated with >=300 animation beats!
    shot_specs = []
    for s_idx, scene_id in enumerate(scenes):
        actors = []
        for slot in range(3):
            c_num = s_idx * 3 + slot + 1
            cid = f"kurz_cast_{c_num:02d}"
            base_x = 22 + slot * 28
            # 3 fluid pose keyframes + action + locomotion + expression + emblem per actor = ~11 beats/actor x 30 actors = 330+ beats!
            p0 = poses_cycle[(c_num * 3) % len(poses_cycle)]
            p1 = poses_cycle[(c_num * 3 + 5) % len(poses_cycle)]
            p2 = poses_cycle[(c_num * 3 + 11) % len(poses_cycle)]
            actors.append({
                "id": cid,
                "svgKey": cid,
                "xPct": base_x,
                "bottomPx": 95,
                "heightPx": 430,
                "kurzSpring": True,
                "poses": [
                    {
                        "atSec": 0.0,
                        "pose": p0,
                        "action": actions_cycle[(c_num + 0) % len(actions_cycle)],
                        "expression": exprs_cycle[c_num % 4],
                        "emblem": emblems_cycle[c_num % len(emblems_cycle)],
                        "xPct": base_x,
                        "speaking": slot == 1,
                    },
                    {
                        "atSec": 0.35,
                        "pose": p1,
                        "action": actions_cycle[(c_num + 3) % len(actions_cycle)],
                        "expression": exprs_cycle[(c_num + 1) % 4],
                        "emblem": emblems_cycle[(c_num + 2) % len(emblems_cycle)],
                        "xPct": base_x + (6 if slot % 2 == 0 else -6),
                        "speaking": slot == 1,
                    },
                    {
                        "atSec": 0.72,
                        "pose": p2,
                        "action": actions_cycle[(c_num + 6) % len(actions_cycle)],
                        "expression": exprs_cycle[(c_num + 2) % 4],
                        "xPct": base_x,
                        "speaking": slot == 1,
                    },
                ],
            })
        shot_specs.append({
            "shotId": f"K{s_idx + 1:02d}",
            "shotKind": "kurz_vector_stage",
            "startAnchor": round(s_idx * 1.0, 2),
            "endAnchor": round((s_idx + 1) * 1.0, 2),
            "durationSec": 1.0,
            "renderDurationSec": 1.0,
            "payload": {
                "scenePreset": scene_id,
                "particlePreset": "stardust" if s_idx % 2 == 0 else "ember_rise",
                "emphasisText": {"text": scene_id.replace("kurz_", "").upper().replace("_", " "), "atSec": 0.05, "tone": "gold"},
                "cameraKeyframes": [
                    {"atSec": 0.0, "zoom": 1.0, "fx": 50, "fy": 50},
                    {"atSec": 0.9, "zoom": 1.08, "fx": 52, "fy": 48},
                ],
                "actors": actors,
            },
        })

    project = {
        "schemaVersion": "32.0.0",
        "genreProfile": "kurzgesagt-vector",
        "castManifest": cast_manifest,
        "creativeBudget": {"minCharacters": 30, "minScenes": 10, "minAnimations": 300},
        "shotSpecs": shot_specs,
    }
    gate = validate_creative_animation_budget(project)
    assert gate["ok"] is True, f"Creative gate failed: {gate}"
    assert gate["metrics"]["activeActorCount"] == 30
    assert gate["metrics"]["uniqueSceneCount"] == 10
    assert gate["metrics"]["animationBeatCount"] >= 300

    # 3. Render ALL 10 shots (30 full-body rigged characters across 10 parallax scenes) LIVE on Rust Skia!
    timeline = {
        "artDirection": {"accentAlert": "#38D9F5", "accentPrimary": "#FFB830"},
        "mediaPaths": {},
        "svgPaths": svg_paths,
    }
    jobs = [
        build_skia_job_spec(sh, timeline, tmp_path / f"{sh['shotId']}.mp4", fps=15, width=960, height=540, draft=True)
        for sh in shot_specs
    ]
    t0 = time.time()
    results = render_skia_shots_batch(jobs)
    elapsed = time.time() - t0
    assert len(results) == 10
    assert all(r["ok"] is True for r in results)
    for j in jobs:
        p = Path(j["output"])
        assert p.is_file() and p.stat().st_size > 15_000
    assert elapsed < 120.0, f"10-scene 30-character batch took too long: {elapsed:.1f}s"
