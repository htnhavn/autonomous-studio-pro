"""Unit tests for Engine v6.5 Deterministic Studio Quality Gates."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from studio_quality_gates import validate_script_gates, validate_timeline_pre_render  # noqa: E402


def test_script_gate_blocks_greetings_monotony_and_blacklisted_audio() -> None:
    bad_script = {
        "lines": [
            {"id": "L1", "text": "Hey guys, welcome back today. Five words are right here. Five words are right here. Five words are right here. Five words are right here."},
        ],
        "musicCues": [{"slot": "epic-trailer-drop"}],
        "sfxCues": [{"slot": "alarm-morning"}],
    }
    res = validate_script_gates(bad_script)
    assert res["ok"] is False
    joined = "\n".join(res["errors"])
    assert "GATE_NO_GREETING" in joined
    assert "GATE_RHYTHM_MONOTONY" in joined
    assert "epic-trailer-drop" in joined
    assert "alarm-morning" in joined


def test_timeline_gate_blocks_recycled_assets_frozen_avatars_and_verbose_hook_text() -> None:
    bad_tl = {
        "shots": [
            {"shotId": "s1", "startSec": 0, "endSec": 5.5, "durationSec": 5.5, "shotType": "real_footage", "assetPath": "a.mp4",
             "overlay": {"style": "kinetic-drop-wobble", "headline": "THIS HOOK HEADLINE HAS WAY TOO MANY WORDS"}},
            {"shotId": "s2", "startSec": 5.5, "endSec": 8.0, "durationSec": 2.5, "shotType": "real_footage", "assetPath": "a.mp4"},
            {"shotId": "s3", "startSec": 8.0, "endSec": 10.5, "durationSec": 2.5, "shotType": "real_footage", "assetPath": "a.mp4"},
            {"shotId": "s4", "startSec": 10.5, "endSec": 13.0, "durationSec": 2.5, "shotType": "animated_avatar", "assetPath": "b.jpg"},
            {"shotId": "s5", "startSec": 13.0, "endSec": 16.0, "durationSec": 3.0, "shotType": "pdf_snap_zoom_blur", "surroundBlurSigma": 0.0},
        ]
    }
    res = validate_timeline_pre_render(bad_tl)
    assert res["ok"] is False
    joined = "\n".join(res["errors"])
    assert "GATE_CONSECUTIVE_DUPLICATE_ASSET" in joined
    assert "GATE_ASSET_RECYCLE" in joined
    assert "GATE_HOOK_CADENCE_0_15" in joined
    assert "GATE_FROZEN_ILLUSTRATION" in joined
    assert "GATE_ESSENCE_WORD_COUNT" in joined
    assert "GATE_PDF_BLUR_ISOLATION" in joined


def test_script_gate_passes_well_crafted_2036_hook() -> None:
    from build_ep01_2036_pilot import build_script_spec

    res = validate_script_gates(build_script_spec())
    assert res["ok"] is True, f"Unexpected errors: {res['errors']}"
    assert res["pivotHits"] >= 3


def test_v7_framework_gates_block_pil_wobble_dizzy_cam_and_missing_ambience() -> None:
    bad_v7_script = {
        "schemaVersion": "7.0.0",
        "lines": [{"id": "L1", "text": "Imagine a silent morning. Suddenly everything stops."}],
        "musicCues": [{"slot": "piano-intimate"}],
        "ambienceCues": [],
    }
    s_res = validate_script_gates(bad_v7_script)
    assert s_res["ok"] is False
    assert "GATE_AMBIENCE_LAYER" in "\n".join(s_res["errors"])

    bad_v7_tl = {
        "schemaVersion": "7.0.0",
        "projectMode": "hook",
        "shots": [
            {
                "shotId": "s1",
                "shotKind": "graded_footage",
                "renderer": "pil-legacy",
                "startSec": 0.0,
                "endSec": 3.0,
                "durationSec": 3.0,
                "cameraMove": "sinusoidal-shake",
                "overlay": {"style": "kinetic-drop-wobble", "headline": "2036."},
                "payload": {"mediaKey": "sunrise"},
            },
            {
                "shotId": "s2",
                "shotKind": "device_hand_stage",
                "renderer": "remotion-v7",
                "startSec": 3.0,
                "endSec": 48.0,
                "durationSec": 45.0,
                "cameraMove": "dolly-in",
                "payload": {"screens": [{"atSec": 0}, {"atSec": 2}]},
            },
        ],
    }
    t_res = validate_timeline_pre_render(bad_v7_tl)
    assert t_res["ok"] is False
    joined = "\n".join(t_res["errors"])
    assert "GATE_NO_PIL_UI_RENDER" in joined
    assert "GATE_NO_DIZZY_CAMERA" in joined
    assert "GATE_NO_DIZZY_TEXT_WOBBLE" in joined
    assert "GATE_REAL_DEVICE_ASSET" in joined
    assert "GATE_HOOK_BUDGET" in joined
