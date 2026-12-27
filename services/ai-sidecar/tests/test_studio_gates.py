"""Unit tests for Engine v6.5 Deterministic Studio Quality Gates."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import studio_quality_gates  # noqa: E402
from studio_quality_gates import (  # noqa: E402
    validate_master_mp4_post_render,
    validate_script_gates,
    validate_timeline_pre_render,
)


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
    good_script = {
        "lines": [
            {"id": "L1", "text": "Imagine waking up at 7:00 AM with zero emails in your inbox."},
            {"id": "L2", "text": "Wait. Why did nobody message you overnight?"},
            {"id": "L3", "text": "Because the company automated every single seat on your floor while you slept, leaving human payroll at zero."},
            {"id": "L4", "text": "Instead of panicking, the market surged twelve percent by noon. However, nobody had a paycheck left to buy what the machines built."},
        ],
        "musicCues": [{"slot": "piano-intimate", "startSec": 0.0}],
        "ambienceCues": [{"slot": "city-hum", "startSec": 0.0}],
        "sfxCues": [{"slot": "whoosh-cinematic", "atSec": 3.5}],
    }
    res = validate_script_gates(good_script)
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


def test_v10_gates_ban_edge_tts_slop_stages_and_14s_static_loopholes() -> None:
    bad_script = {
        "voice": {"provider": "edge-tts"},
        "lines": [
            {"id": "L1", "text": "Imagine a satellite failing above the Pacific. However, nobody noticed until midnight because the telemetry froze."}
        ],
        "musicCues": [{"slot": "piano-intimate"}],
        "ambienceCues": [{"slot": "air-room-tone"}],
    }
    s_res = validate_script_gates(bad_script)
    assert s_res["ok"] is False
    assert "GATE_NO_EDGE_TTS" in "\n".join(s_res["errors"])

    bad_v10_tl = {
        "schemaVersion": "10.0.0",
        "projectMode": "documentary",
        "shots": [
            {
                "shotId": "s1",
                "shotKind": "photo_burst_stage",
                "renderer": "remotion-v10",
                "startSec": 0.0,
                "endSec": 9.0,
                "durationSec": 9.0,
                "overlay": {"style": "stamp-slam", "headline": "HOOK"},
                "payload": {"items": [{"atSec": 0}, {"atSec": 2}]},
            },
            {
                "shotId": "s2",
                "shotKind": "escalation_chain_stage",
                "renderer": "remotion-v10",
                "startSec": 9.0,
                "endSec": 23.0,
                "durationSec": 14.0,
                "payload": {"nodes": [{"atSec": 0}, {"atSec": 3}]},
            },
            {
                "shotId": "s3",
                "shotKind": "evidence_cutout_stage",
                "renderer": "remotion-v10",
                "startSec": 23.0,
                "endSec": 34.0,
                "durationSec": 11.0,
                "payload": {},
            },
        ],
    }
    t_res = validate_timeline_pre_render(bad_v10_tl)
    assert t_res["ok"] is False
    joined = "\n".join(t_res["errors"])
    assert "GATE_V10_BANNED_STAGE" in joined
    assert "GATE_V10_MOTION_SPINE_RATIO" in joined
    assert "GATE_V10_HOOK_CADENCE_0_15" in joined
    assert "GATE_V10_MAX_SHOT_HOLD" in joined
    assert "GATE_V10_MAX_GRAPHIC_STREAK" in joined


def test_timeline_gate_checks_missing_media_keys_and_local_files(tmp_path: Path) -> None:
    available = tmp_path / "archive.jpg"
    available.touch()
    missing = tmp_path / "missing.mp4"
    timeline = {
        "schemaVersion": "14.0.0",
        "shots": [{
            "shotId": "cold-open",
            "shotKind": "kinetic_beat_montage",
            "renderer": "remotion-v14",
            "startSec": 0.0,
            "endSec": 6.0,
            "durationSec": 6.0,
            "overlay": {"style": "stamp-slam", "headline": "COLD WAR"},
            "payload": {
                "backdropMediaKey": "archive",
                "beats": [{"mediaKey": "unmapped"}, {"mediaKey": "unmapped"}, {"mediaKey": "missing"}],
                "items": [{"mediaKey": "archive"}],
            },
        }],
        "mediaPaths": {"archive": str(available), "missing": str(missing)},
    }
    errors = validate_timeline_pre_render(timeline)["errors"]
    assert sum("GATE_MISSING_MEDIA_KEY" in error and "`unmapped`" in error for error in errors) == 1
    assert any("GATE_MISSING_MEDIA_FILE" in error and str(missing) in error for error in errors)
    assert not any("`archive`" in error for error in errors)

    timeline["mediaPaths"]["unmapped"] = str(available)
    missing.touch()
    assert not any("GATE_MISSING_MEDIA_" in error for error in validate_timeline_pre_render(timeline)["errors"])
    del timeline["mediaPaths"]
    assert any("GATE_MISSING_MEDIA_KEY" in error for error in validate_timeline_pre_render(timeline)["errors"])


def test_script_gate_rejects_mismatched_music_moods_and_hot_foley() -> None:
    script = {
        "lines": [{"text": "The Soviets offered Pepsi a fleet. But the ships came with a catch."}],
        "musicCues": [
            {"slot": "dark-synth-pulse", "mood": "cold-war"},
            {"mood": "cold-wa r"},
        ],
        "sfxCues": [
            {"slot": "typewriter-key", "gainDb": -13.4},
            {"slot": "low-thump", "gainDb": -10.9, "climaxImpact": True},
        ],
    }
    errors = validate_script_gates(script)["errors"]
    assert sum(error.startswith("GATE_MUSIC_MOOD_COHERENCE") for error in errors) == 2
    assert sum(error.startswith("GATE_SFX_HOT_GAIN") for error in errors) == 2

    script["musicCues"] = [{"slot": "noir-jazz-cool", "mood": "cold-war"}, {"mood": "barter"}]
    script["sfxCues"][0]["gainDb"] = -13.5
    script["sfxCues"][1]["gainDb"] = -11.0
    assert validate_script_gates(script)["ok"]


@pytest.mark.parametrize(
    ("yavg", "has_stutter"),
    [((19.77, 75.59), True), ((75.59, 76.93), False), ((18.0, 19.2), False), ((19.77,), True)],
)
def test_post_render_gate_measures_first_two_video_frames(tmp_path, monkeypatch, yavg, has_stutter):
    mp4 = tmp_path / "master.mp4"
    mp4.write_bytes(bytes(100_000))
    monkeypatch.setattr(studio_quality_gates, "find_ffmpeg", lambda: "ffmpeg")

    def run(command, **_):
        if "-show_entries" in command:
            stdout, stderr = json.dumps({"format": {"duration": 4.0}}), ""
        elif "-vf" in command:
            assert command[command.index("-frames:v") + 1] == "2"
            assert "signalstats" in command[command.index("-vf") + 1]
            stdout = "\n".join(f"lavfi.signalstats.YAVG={value}" for value in yavg)
            stderr = ""
        else:
            stdout, stderr = "", "mean_volume: -16.0 dB\nmax_volume: -2.0 dB"
        return subprocess.CompletedProcess(command, 0, stdout, stderr)

    monkeypatch.setattr(studio_quality_gates.subprocess, "run", run)
    report = validate_master_mp4_post_render(mp4, 4.0)
    assert report["openingFrameYavg"] == list(yavg)
    assert bool(report["errors"]) == has_stutter
    assert all(error.startswith("GATE_FIRST_FRAME_STUTTER") for error in report["errors"])
