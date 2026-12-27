"""Regression tests for Framework v12 Viral Showrunner upgrades."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from core.genre_director.presets import V10_SHOT_KINDS, load_genre_preset
from studio_quality_gates import ALLOWED_V7_RENDERERS, V7_FRAMEWORK_SHOT_KINDS, validate_script_gates
from studio_sound_engine import VERIFIED_STUDIO_AUDIO


def test_v12_viral_stages_registered_across_presets_and_gates():
    for kind in ("corkboard_canvas_stage", "kinetic_beat_montage"):
        assert kind in V10_SHOT_KINDS
        assert kind in V7_FRAMEWORK_SHOT_KINDS
    assert "remotion-v12" in ALLOWED_V7_RENDERERS

    for genre_id in ("vox-investigative", "lemmino-cinema", "tech-teardown", "kurzgesagt-explainer"):
        preset = load_genre_preset(genre_id)
        assert "corkboard_canvas_stage" in preset["allowedShotKinds"]
        assert "kinetic_beat_montage" in preset["allowedShotKinds"]


def test_v12_multi_mood_detective_music_and_foley_slots_exist():
    for slot in ("detective-covert", "detective-investigations", "glitch-zap", "paper-rip"):
        assert slot in VERIFIED_STUDIO_AUDIO
        assert VERIFIED_STUDIO_AUDIO[slot]["wiki_title"].startswith("File:")


def test_v12_tsx_primitives_and_two_clock_contain_fix_present():
    fw_dir = ROOT / "packages" / "video-v5" / "src" / "framework"
    cork = (fw_dir / "CorkboardCanvasStage.tsx").read_text(encoding="utf-8")
    assert "cameraPath" in cork and "RedPushpin" in cork and "MaskingTape" in cork

    kinetic = (fw_dir / "KineticBeatMontageStage.tsx").read_text(encoding="utf-8")
    for mode in ("sweep-highlight-bar", "giant-backdrop-word", "floating-headline-rack", "typo-spotlight"):
        assert mode in kinetic

    trans = (fw_dir / "TransitionOverlay.tsx").read_text(encoding="utf-8")
    assert "torn-paper-rip" in trans and "whip-pan-blur" in trans

    two_clock = (fw_dir / "TwoClockCardStage.tsx").read_text(encoding="utf-8")
    assert "mediaFit" in two_clock and "'contain'" in two_clock


def test_staccato_tricolon_allowed_while_medium_monotony_still_blocked():
    staccato = {
        "lines": [
            {"id": "L1", "text": "Imagine waking up to a bank heist for one billion dollars. No masks. No guns. No getaway cars. Yet one printer stopped everything."},
            {"id": "L2", "text": "Because hackers broke into the central bank and triggered thirty-five fraudulent transfer orders straight at the Federal Reserve in New York."},
        ],
        "musicCues": [{"slot": "dark-synth-pulse"}, {"slot": "detective-covert"}],
    }
    res_ok = validate_script_gates(staccato)
    assert res_ok["ok"], res_ok["errors"]

    monotone = {
        "lines": [
            {"id": "L1", "text": "This sentence has exactly six words. This next one has six words. That third one has six words. But another line has six words. Yet final line has six words."},
        ],
        "musicCues": [{"slot": "dark-synth-pulse"}],
    }
    res_bad = validate_script_gates(monotone)
    assert not res_bad["ok"]
    assert any("GATE_RHYTHM_MONOTONY" in e for e in res_bad["errors"])


def test_v12_heist_project_manifest_valid_json():
    proj_path = ROOT / "projects" / "v12_heist_81m_typo" / "project.json"
    assert proj_path.exists()
    proj = json.loads(proj_path.read_text(encoding="utf-8"))
    assert proj["schemaVersion"] == "12.0.0"
    kinds = {s["shotKind"] for s in proj["shotSpecs"]}
    assert "corkboard_canvas_stage" in kinds
    assert "kinetic_beat_montage" in kinds
    assert "animated_map_stage" in kinds
    assert any(s.get("transitionIn") == "torn-paper-rip" for s in proj["shotSpecs"])
