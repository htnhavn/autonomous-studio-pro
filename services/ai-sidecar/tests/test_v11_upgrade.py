"""Unit tests for Framework v11 upgrades: 2-Clock Macro/Micro, Split-Attention Gate, Epic Audio & Pre-Lead SFX."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from core.genre_director import VisualCutPlanner, load_genre_preset  # noqa: E402
from studio_quality_gates import validate_timeline_pre_render  # noqa: E402
from studio_sound_engine import VERIFIED_STUDIO_AUDIO  # noqa: E402


def test_v11_planner_emits_two_clock_macro_scenes_alongside_cuts() -> None:
    plan = VisualCutPlanner().plan({
        "totalDurationSec": 45.0,
        "beats": [
            {"voice_start_sec": 0.2, "voice_end_sec": 15.0},
            {"voice_start_sec": 15.5, "voice_end_sec": 30.0},
            {"voice_start_sec": 30.5, "voice_end_sec": 44.5},
        ],
    })
    macros = plan.get("macroScenes") or []
    assert len(macros) >= 4
    assert macros[0]["startAnchor"] == 0.0
    assert macros[-1]["endAnchor"] == 45.0
    for m in macros:
        assert len(m["microBeats"]) >= 1
        assert m["durationSec"] <= 9.5


def test_v11_gates_allow_two_clock_macro_and_block_split_attention_sparkline() -> None:
    tl = {
        "schemaVersion": "11.0.0",
        "genreProfile": "lemmino-cinema",
        "projectMode": "documentary",
        "shots": [
            {
                "shotId": "s1_hook_video",
                "shotKind": "graded_footage",
                "renderer": "remotion-v11",
                "startSec": 0.0,
                "endSec": 3.5,
                "durationSec": 3.5,
                "overlay": {"style": "stamp-slam", "headline": "17,500 MPH"},
                "payload": {"mediaKey": "v1", "mediaType": "video"},
            },
            {
                "shotId": "s2_two_clock_evidence",
                "shotKind": "two_clock_card_stage",
                "renderer": "remotion-v11",
                "startSec": 3.5,
                "endSec": 12.0,
                "durationSec": 8.5,
                "payload": {
                    "layout": "swap",
                    "cards": [
                        {"id": "c1", "imageKey": "i1", "plaqueText": "TWO SATELLITES COLLIDED", "atSec": 0.0},
                        {"id": "c2", "imageKey": "i2", "plaqueText": "2,000 TRACKED SHARDS", "atSec": 4.2},
                    ],
                },
            },
            {
                "shotId": "s3_bad_split_attention",
                "shotKind": "graded_footage",
                "renderer": "remotion-v11",
                "startSec": 12.0,
                "endSec": 20.0,
                "durationSec": 8.0,
                "payload": {
                    "mediaKey": "v2",
                    "mediaType": "video",
                    "blurBackground": False,
                    "alphaOverlay": {"kind": "sparkline-overlay", "title": "SATS", "values": [1, 2], "endLabel": "11k"},
                },
            },
        ],
    }
    res = validate_timeline_pre_render(tl)
    assert res["ok"] is False
    joined = "\n".join(res["errors"])
    assert "GATE_V11_NO_SPLIT_ATTENTION" in joined
    assert "s2_two_clock_evidence" not in joined


def test_v11_epic_music_catalog_and_presets_include_new_stages() -> None:
    for slot in ("epic-where-stars-fall", "epic-born-of-the-sky", "epic-distant-sun", "epic-incredulity"):
        assert slot in VERIFIED_STUDIO_AUDIO
        assert VERIFIED_STUDIO_AUDIO[slot]["kind"] == "music"
    preset = load_genre_preset("lemmino-cinema")
    assert "smooth_still_stage" in preset["allowedShotKinds"]
    assert "two_clock_card_stage" in preset["allowedShotKinds"]
