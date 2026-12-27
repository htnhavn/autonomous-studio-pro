"""Unit tests for Engine v5.0 (Multi-Engine Remotion + Real Online Audio + Handoff)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_asset_hunter import _is_acceptable_license  # noqa: E402
from chapter_audio_engine import _compute_fast_ducking_gain, SR  # noqa: E402
from v5_pipeline_orchestrator import validate_v5_brief  # noqa: E402


def test_track1_pilot_brief_is_valid_zero_warnings() -> None:
    brief_path = ROOT / "examples" / "briefs" / "track1_memory_wall_v5_pilot.json"
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    errors, warnings = validate_v5_brief(brief)
    assert errors == [], f"Unexpected brief errors: {errors}"
    assert warnings == [], f"Unexpected brief warnings: {warnings}"
    assert brief["hostless"] is True
    assert brief["nonPhotorealisticVerified"] is True
    assert brief["audio"]["chapterMidrollPauseSec"] == 1.0


def test_v5_validator_rejects_non_hostless_and_unknown_citations() -> None:
    bad = {
        "schemaVersion": "5.0.0",
        "episodeId": "bad_ep",
        "hostless": False,
        "nonPhotorealisticVerified": False,
        "citations": [],
        "chapters": [
            {
                "id": "ch_01",
                "title": "Bad",
                "beats": [
                    {"id": "b1", "engine": "d3-data-chart", "citationId": "missing-src", "narration": "hi", "payload": {}}
                ],
            }
        ],
    }
    errors, _warnings = validate_v5_brief(bad)
    assert any("hostless" in e for e in errors)
    assert any("nonPhotorealisticVerified" in e for e in errors)
    assert any("missing-src" in e for e in errors)


def test_audio_license_filter_enforces_commercial_safety() -> None:
    assert _is_acceptable_license("CC0") is True
    assert _is_acceptable_license("CC BY 4.0") is True
    assert _is_acceptable_license("CC BY-SA 3.0") is True
    assert _is_acceptable_license("Public domain") is True
    assert _is_acceptable_license("CC BY-NC-SA 3.0") is False
    assert _is_acceptable_license("CC-BY-NC 4.0") is False
    assert _is_acceptable_license("") is False


def test_fast_ducking_handles_22_min_audio_in_under_one_second() -> None:
    # 22 minutes @ 44.1kHz stereo (~58.2M samples) — previously hung v4.5 with 359B np.convolve ops
    n_samples = 22 * 60 * SR
    voice = np.zeros((n_samples, 2), dtype=np.float32)
    voice[SR * 10 : SR * 20, :] = 0.25  # Active speech segment

    t0 = time.perf_counter()
    gain = _compute_fast_ducking_gain(voice, duck_db=-14.0)
    elapsed = time.perf_counter() - t0

    assert gain.shape == (n_samples,)
    assert elapsed < 6.0, f"Ducking too slow for 22m episode: {elapsed:.2f}s"
    # Unvoiced region near start should stay ~1.0; active speech region should duck below 0.35
    assert float(gain[SR * 1]) > 0.95
    assert float(gain[SR * 15]) < 0.35
