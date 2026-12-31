"""v33.0 Tests: Cinema Direction Gates, 6 Distinct Kurzgesagt Anatomies, 8 Visual Metaphors & Guard Regression."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from engines.character_forge import ARCHETYPES, hydrate_cast_manifest
from engines.lane_router import recommend_stack_for_prompt
from engines.skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch
from preview_svg_puppet import validate_svg_puppet
from studio_quality_gates import validate_creative_animation_budget


def _load_guard_module():
    guard_path = ROOT / ".agents" / "hooks" / "engine_guard.py"
    spec = importlib.util.spec_from_file_location("engine_guard", guard_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_engine_guard_allows_neon_when_unlocked_and_blocks_when_locked(monkeypatch, tmp_path):
    """Regression test: 'mini' substring must NOT misclassify 'gemini-4-neon-high' as a cheap model."""
    guard = _load_guard_module()
    fake_lock = tmp_path / ".engine_lock_mode"
    monkeypatch.setattr(guard, "LOCK_FLAG", fake_lock)

    neon_edit = {
        "modelName": "gemini-4-neon-high",
        "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "scripts" / "studio_quality_gates.py")}},
    }
    # Unlocked -> Neon coding model is allowed
    assert guard.evaluate(neon_edit)["decision"] == "allow"

    # Locked -> even Neon is blocked until explicit unlock
    fake_lock.write_text('{"locked": true}\n', encoding="utf-8")
    res_locked = guard.evaluate(neon_edit)
    assert res_locked["decision"] == "deny" and "ENGINE_LOCKED" in res_locked["reason"]

    # Unlocked -> Hydrogen & Helium are STILL blocked from engine edits, allowed in projects/
    fake_lock.unlink()
    for prod_model in ("gemini-4-hydrogen-tiered-high", "gemini-4-helium-high"):
        assert guard.evaluate({
            "modelName": prod_model,
            "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "scripts" / "studio_quality_gates.py")}},
        })["decision"] == "deny"
        assert guard.evaluate({
            "modelName": prod_model,
            "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "projects" / "v33_demo" / "project.json")}},
        })["decision"] == "allow"

    # flash-lite permanently banned everywhere
    res_banned = guard.evaluate({
        "modelName": "gemini-3.5-flash-lite",
        "toolCall": {"name": "edit_file", "args": {"Path": str(ROOT / "projects" / "v33_demo" / "project.json")}},
    })
    assert res_banned["decision"] == "deny" and "MODEL_BANNED" in res_banned["reason"]


def test_v33_six_distinct_anatomies_forge_and_validate(tmp_path):
    """All 6 archetypes produce valid svg-puppet-rig.v1 puppets with distinct silhouettes."""
    assert set(ARCHETYPES) >= {"kurz-duck", "kurz-robot", "kurz-astronaut", "kurz-human", "kurz-scientist", "kurz-banker"}
    cast = [
        {"id": f"char_{arch.replace('-', '_')}", "archetype": arch, "accentColor": "#38D9F5"}
        for arch in ARCHETYPES
    ]
    paths = hydrate_cast_manifest({"castManifest": cast}, tmp_path)
    assert len(paths) == len(ARCHETYPES)

    for arch in ARCHETYPES:
        cid = f"char_{arch.replace('-', '_')}"
        svg_path = Path(paths[cid])
        assert svg_path.is_file()
        rep = validate_svg_puppet(svg_path)
        assert rep["ok"] is True, f"{arch} failed svg-puppet-rig.v1: {rep}"

    duck_svg = Path(paths["char_kurz_duck"]).read_text(encoding="utf-8")
    robot_svg = Path(paths["char_kurz_robot"]).read_text(encoding="utf-8")
    banker_svg = Path(paths["char_kurz_banker"]).read_text(encoding="utf-8")
    # Distinct anatomy markers: duck has teardrop body + beak, robot has OLED visor + antenna, banker has suit/tie
    assert 'data-archetype="kurz-duck"' in duck_svg
    assert 'data-archetype="kurz-robot"' in robot_svg
    assert 'data-archetype="kurz-banker"' in banker_svg
    assert duck_svg != banker_svg and robot_svg != banker_svg


def test_v33_cinema_direction_gates_catch_all_7_defects_and_pass_clean_project():
    """All 7 v33 Cinema Direction gates catch bad staging and accept well-directed Kurzgesagt data."""
    bad_project = {
        "schemaVersion": "33.0.0",
        "genreProfile": "kurzgesagt-vector",
        "castManifest": [
            {"id": "c1", "archetype": "kurz-duck"},
            {"id": "c2", "archetype": "kurz-banker"},
            {"id": "c3", "archetype": "kurz-human"},
            {"id": "c4", "archetype": "kurz-robot"},
        ],
        "script": {
            "lines": [
                {"id": "L01", "text": "Crisis line", "deliveryMode": "urgent-escalation"},
                {"id": "L02", "text": "Line two", "deliveryMode": "serious"},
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
                    "inlineChart": {"xPct": 68, "title": "Cash Drop"},
                    "actors": [
                        {"id": "c1", "svgKey": "c1", "xPct": 20, "emblem": "dollar", "action": "cheer-crowd", "poses": [{"atSec": 0.0, "pose": "jump-celebrate"}]},
                        {"id": "c2", "svgKey": "c2", "xPct": 50, "emblem": "alert", "poses": [{"atSec": 0.0, "pose": "point-right"}]},
                        {"id": "c3", "svgKey": "c3", "xPct": 66, "poses": [{"atSec": 0.0, "pose": "panic-hands-up"}]},
                    ],
                },
            },
            {
                "shotId": "S02",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {
                    "scenePreset": "kurz_wall_street",
                    "framing": "wide",
                    "actors": [
                        {"id": "c1", "svgKey": "c1", "xPct": 30, "poses": [{"atSec": 0.0, "xPct": 30, "pose": "walk-stride"}, {"atSec": 2.0, "xPct": 60, "pose": "point-right"}]},
                        {"id": "c4", "svgKey": "c4", "xPct": 55, "poses": [{"atSec": 0.0, "xPct": 55, "pose": "idle-grounded"}, {"atSec": 2.0, "xPct": 35, "pose": "shrug-confused"}]},
                    ],
                },
            },
            {
                "shotId": "S03",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {"scenePreset": "kurz_trading_floor", "framing": "wide", "actors": [{"id": "c2", "svgKey": "c2", "xPct": 30, "poses": [{"atSec": 0.0, "pose": "explain-open"}, {"atSec": 1.0, "pose": "lean-forward"}]}]},
            },
            {
                "shotId": "S04",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {"scenePreset": "kurz_data_center", "framing": "wide", "actors": [{"id": "c3", "svgKey": "c3", "xPct": 30, "poses": [{"atSec": 0.0, "pose": "explain-open"}, {"atSec": 1.0, "pose": "lean-forward"}]}]},
            },
        ],
    }
    bad_res = validate_creative_animation_budget(bad_project)
    assert bad_res["ok"] is False
    joined = " | ".join(bad_res["errors"])
    for gate in (
        "GATE_FOCAL_HIERARCHY",
        "GATE_NO_ACTOR_COLLISION",
        "GATE_CHART_ACTOR_CLEARANCE",
        "GATE_EMBLEM_RESTRAINT",
        "GATE_EMOTION_MOOD_SYNC",
        "GATE_CINEMATIC_FRAMING",
        "GATE_VISUAL_METAPHOR_REQUIRED",
    ):
        assert gate in joined, f"Expected {gate} in errors, got: {joined}"

    # Now build a clean v33 cinema project that should pass with 0 errors
    good_project = {
        "schemaVersion": "33.0.0",
        "genreProfile": "kurzgesagt-vector",
        "castManifest": bad_project["castManifest"],
        "script": bad_project["script"],
        "shotSpecs": [
            {
                "shotId": "S01",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {
                    "scenePreset": "kurz_central_bank",
                    "framing": "wide",
                    "metaphor": {"kind": "bank_vault_drain", "xPct": 68, "label": "$42B OUTFLOW"},
                    "actors": [
                        {"id": "c1", "svgKey": "c1", "xPct": 24, "emblem": "alert", "poses": [{"atSec": 0.0, "pose": "panic-hands-up"}, {"atSec": 1.5, "pose": "point-right"}]},
                        {"id": "c3", "svgKey": "c3", "role": "crowd", "xPct": 44, "poses": [{"atSec": 0.0, "pose": "shrug-confused"}]},
                    ],
                },
            },
            {
                "shotId": "S02",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {
                    "scenePreset": "kurz_wall_street",
                    "framing": "medium",
                    "inlineChart": {"xPct": 68, "title": "Treasury Loss"},
                    "actors": [
                        {"id": "c2", "svgKey": "c2", "xPct": 24, "poses": [{"atSec": 0.0, "pose": "explain-open"}, {"atSec": 1.5, "pose": "head-scratch"}]},
                    ],
                },
            },
            {
                "shotId": "S03",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L01",
                "endAnchor": "line_end:L01",
                "payload": {
                    "scenePreset": "kurz_trading_floor",
                    "framing": "closeup",
                    "metaphor": {"kind": "bond_iceberg_freeze", "xPct": 68, "label": "FROZEN BONDS"},
                    "actors": [
                        {"id": "c4", "svgKey": "c4", "xPct": 26, "poses": [{"atSec": 0.0, "pose": "shocked-lean-back"}, {"atSec": 1.5, "pose": "facepalm-despair"}]},
                    ],
                },
            },
            {
                "shotId": "S04",
                "shotKind": "kurz_vector_stage",
                "startAnchor": "line_start:L02",
                "endAnchor": "line_end:L02",
                "payload": {
                    "scenePreset": "kurz_data_center",
                    "framing": "wide",
                    "metaphor": {"kind": "domino_collapse", "xPct": 50, "label": "BANK RUN"},
                    "actors": [
                        {"id": "c1", "svgKey": "c1", "xPct": 20, "poses": [{"atSec": 0.0, "pose": "point-right"}, {"atSec": 1.2, "pose": "slumped-defeat"}]},
                        {"id": "c2", "svgKey": "c2", "xPct": 80, "poses": [{"atSec": 0.0, "pose": "hands-on-hips"}, {"atSec": 1.2, "pose": "facepalm-despair"}]},
                    ],
                },
            },
        ],
    }
    good_res = validate_creative_animation_budget(good_project)
    assert good_res["ok"] is True, f"Clean v33 project failed: {good_res['errors']}"


def test_v33_recommend_stack_and_live_skia_metaphor_render(tmp_path):
    """Verify recommend-stack advertises v33 contract and Skia renders visual metaphors + framings + crowd live."""
    rec = recommend_stack_for_prompt("Hoạt hình Kurzgesagt về sụp đổ thanh khoản ngân hàng SVB")
    assert rec["recommendedGenreProfile"] == "kurzgesagt-vector"
    assert int(str(rec["schemaVersion"]).split(".")[0]) >= 33
    v33 = rec["creativeDirectionContractV33"]
    assert len(v33["metaphorPresets"]) == 8
    assert set(v33["framingModes"]) == {"wide", "medium", "closeup"}

    probe = probe_skia_compositor()
    assert probe["ok"] is True
    assert probe["metaphorPresetCount"] == 8

    cast = [
        {"id": "duck_host", "archetype": "kurz-duck", "accentColor": "#FFB703"},
        {"id": "bot_analyst", "archetype": "kurz-robot", "accentColor": "#38D9F5"},
        {"id": "crowd_1", "archetype": "kurz-human", "accentColor": "#F43F5E"},
    ]
    svg_paths = hydrate_cast_manifest({"castManifest": cast}, tmp_path)
    timeline = {"artDirection": {"palette": {"bg": "#080D1A", "accent": "#38D9F5"}}, "svgPaths": svg_paths, "mediaPaths": {}}
    shots = [
        {
            "shotId": "M01",
            "shotKind": "kurz_vector_stage",
            "durationSec": 1.5,
            "payload": {
                "scenePreset": "kurz_central_bank",
                "framing": "wide",
                "metaphor": {"kind": "bank_vault_drain", "xPct": 68, "yPct": 48, "label": "$42B OUTFLOW"},
                "actors": [
                    {"id": "duck_host", "svgKey": "duck_host", "xPct": 24, "bottomPx": 150, "emblem": "alert", "poses": [{"atSec": 0.0, "pose": "point-right", "expression": "shocked"}]},
                    {"id": "crowd_1", "svgKey": "crowd_1", "role": "crowd", "xPct": 45, "poses": [{"atSec": 0.0, "pose": "panic-hands-up"}]},
                ],
            },
        },
        {
            "shotId": "M02",
            "shotKind": "kurz_vector_stage",
            "durationSec": 1.5,
            "payload": {
                "scenePreset": "kurz_wall_street",
                "framing": "medium",
                "metaphor": {"kind": "bond_iceberg_freeze", "xPct": 68, "yPct": 50, "label": "FROZEN BONDS"},
                "actors": [
                    {"id": "bot_analyst", "svgKey": "bot_analyst", "xPct": 25, "poses": [{"atSec": 0.0, "pose": "explain-open", "expression": "serious"}]},
                ],
            },
        },
        {
            "shotId": "M03",
            "shotKind": "kurz_vector_stage",
            "durationSec": 1.5,
            "payload": {
                "scenePreset": "kurz_trading_floor",
                "framing": "closeup",
                "metaphor": {"kind": "domino_collapse", "xPct": 64, "yPct": 52, "label": "SYSTEMIC RUN"},
                "actors": [
                    {"id": "duck_host", "svgKey": "duck_host", "xPct": 26, "poses": [{"atSec": 0.0, "pose": "facepalm-despair", "expression": "sad"}]},
                ],
            },
        },
    ]

    jobs = []
    out_files = []
    for sh in shots:
        mp4 = tmp_path / f"{sh['shotId']}.mp4"
        out_files.append(mp4)
        jobs.append(build_skia_job_spec(sh, timeline, mp4, fps=15, width=640, height=360, draft=True))

    res = render_skia_shots_batch(jobs)
    assert isinstance(res, list) and len(res) == 3
    for mp4 in out_files:
        assert mp4.is_file() and mp4.stat().st_size > 4000
