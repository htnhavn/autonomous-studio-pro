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


def test_v8_framework_gates_validate_clean_device_rig_map_and_chart() -> None:
    good_v8_tl = {
        "schemaVersion": "8.0.0",
        "projectMode": "hook",
        "shots": [
            {
                "shotId": "s1",
                "shotKind": "skeletal_rig_stage",
                "renderer": "remotion-v8",
                "startSec": 0.0,
                "endSec": 3.5,
                "durationSec": 3.5,
                "cameraMove": "dolly-in",
                "overlay": {"style": "stamp-slam", "headline": "2036."},
                "payload": {
                    "expressionMediaKeys": {"calm": "char_calm", "awe": "char_awe"},
                    "poseTrack": [{"atSec": 0.0, "expression": "calm"}, {"atSec": 1.8, "expression": "awe"}],
                },
            },
            {
                "shotId": "s2",
                "shotKind": "clean_device_3d",
                "renderer": "remotion-v8",
                "startSec": 3.5,
                "endSec": 9.5,
                "durationSec": 6.0,
                "cameraMove": "dolly-in",
                "payload": {"screens": [{"atSec": 0.0}, {"atSec": 2.0}, {"atSec": 4.0}]},
            },
            {
                "shotId": "s3",
                "shotKind": "animated_map_stage",
                "renderer": "remotion-v8",
                "startSec": 9.5,
                "endSec": 14.0,
                "durationSec": 4.5,
                "cameraMove": "dolly-in",
                "payload": {"pins": [{"id": "nyc"}, {"id": "tok"}]},
            },
            {
                "shotId": "s4",
                "shotKind": "data_story_chart",
                "renderer": "remotion-v8",
                "startSec": 14.0,
                "endSec": 19.0,
                "durationSec": 5.0,
                "cameraMove": "static",
                "payload": {"points": [{"label": "A", "value": 80}, {"label": "B", "value": 19}]},
            },
        ],
    }
    res = validate_timeline_pre_render(good_v8_tl)
    assert res["ok"] is True, f"Unexpected v8 errors: {res['errors']}"

    bad_rig_tl = {
        "schemaVersion": "8.0.0",
        "shots": [
            {
                "shotId": "bad_rig",
                "shotKind": "skeletal_rig_stage",
                "renderer": "remotion-v8",
                "startSec": 0.0,
                "endSec": 3.0,
                "durationSec": 3.0,
                "overlay": {"style": "stamp-slam", "headline": "TEST"},
                "payload": {"poseTrack": [{"atSec": 0.0}]},
            }
        ],
    }
    bad_res = validate_timeline_pre_render(bad_rig_tl)
    assert bad_res["ok"] is False
    assert "GATE_RIG_PARTS_REQUIRED" in "\n".join(bad_res["errors"])


def test_style_cohesion_gate_blocks_frankenstein_genre_mixing() -> None:
    frankenstein_vox = {
        "schemaVersion": "8.0.0",
        "genreProfile": "vox-investigative",
        "shots": [
            {
                "shotId": "s1",
                "shotKind": "skeletal_rig_stage",
                "renderer": "remotion-v8",
                "startSec": 0.0,
                "endSec": 3.0,
                "durationSec": 3.0,
                "overlay": {"style": "stamp-slam", "headline": "TEST"},
                "payload": {"expressionMediaKeys": {"calm": "x"}},
            },
            {
                "shotId": "s2",
                "shotKind": "data_story_chart",
                "renderer": "remotion-v8",
                "startSec": 3.0,
                "endSec": 7.0,
                "durationSec": 4.0,
                "overlay": {"style": "world-pinned", "headline": "COLLISION"},
                "payload": {"theme": "dark-editorial", "points": [{"label": "A", "value": 99}, {"label": "B", "value": 1}]},
            },
        ],
    }
    res = validate_timeline_pre_render(frankenstein_vox)
    assert res["ok"] is False
    joined = "\n".join(res["errors"])
    assert "GATE_STYLE_COHESION" in joined
    assert "forbidden in genre `vox-investigative`" in joined
    assert "must be `paper-editorial`" in joined
    assert "forbids stacked `overlay`" in joined


def test_v9_retention_loops_gate_requires_30s_pivot_and_mid_rehook() -> None:
    flat_long_tl = {
        "schemaVersion": "9.0.0",
        "projectMode": "retention_slice",
        "shots": [
            {
                "shotId": "s1",
                "shotKind": "photo_burst_stage",
                "renderer": "remotion-v9",
                "startSec": 0.0,
                "endSec": 18.0,
                "durationSec": 18.0,
                "overlay": {"style": "stamp-slam", "headline": "HOOK"},
                "payload": {"items": [{"atSec": 0.0}, {"atSec": 1.2}]},
            },
            {
                "shotId": "s2",
                "shotKind": "data_story_chart",
                "renderer": "remotion-v9",
                "startSec": 18.0,
                "endSec": 115.0,
                "durationSec": 97.0,
                "transitionIn": "fade",
                "payload": {"points": [{"label": "A", "value": 90}, {"label": "B", "value": 10}]},
            },
        ],
    }
    res = validate_timeline_pre_render(flat_long_tl)
    assert res["ok"] is False
    joined = "\n".join(res["errors"])
    assert "GATE_RETENTION_LOOPS" in joined
    assert "0:20-0:42" in joined
    assert "1:15-2:15" in joined
