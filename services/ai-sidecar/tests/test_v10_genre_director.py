from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from core.genre_director import (
    GENRE_PRESET_DIR,
    V10_SHOT_KINDS,
    VisualCutPlanner,
    load_genre_preset,
    validate_genre_preset,
)


def test_all_genres_use_supported_v10_primitives() -> None:
    files = sorted(GENRE_PRESET_DIR.glob("*.json"))
    assert files
    all_kinds = set()
    for path in files:
        preset = load_genre_preset(path.stem)
        all_kinds.update(preset["allowedShotKinds"])
        assert "graded_footage" in preset["allowedShotKinds"]
        assert "alpha_overlay_stage" in preset["allowedShotKinds"]
    assert all_kinds == V10_SHOT_KINDS


@pytest.mark.parametrize("bad_kind", ["photo_burst_stage", "device_hand_stage", "evidence_cutout_stage"])
def test_preset_rejects_legacy_stages(bad_kind: str) -> None:
    preset = load_genre_preset("lemmino-cinema")
    preset["allowedShotKinds"].append(bad_kind)
    with pytest.raises(ValueError, match="only v10 cinema primitives"):
        validate_genre_preset(preset)


def test_preset_rejects_path_traversal() -> None:
    with pytest.raises(ValueError, match="Invalid genre preset ID"):
        load_genre_preset("../lemmino-cinema")


def test_clause_timing_subdivides_a_long_line() -> None:
    words = [
        {"word": "We", "start_sec": 0.2},
        {"word": "waited,", "start_sec": 2.1},
        {"word": "but", "start_sec": 2.45},
        {"word": "the", "start_sec": 3.1},
        {"word": "fault", "start_sec": 4.7},
        {"word": "spread.", "start_sec": 8.2},
    ]
    plan = VisualCutPlanner().plan({
        "totalDurationSec": 12,
        "beats": [{"voice_start_sec": 0.2, "voice_end_sec": 11.8, "words": words}],
    })
    cuts = plan["cuts"]
    assert len(cuts) >= 4
    assert cuts[1]["startAnchor"] == 2.45
    assert cuts[1]["narration"].startswith("but ")
    assert cuts[-1]["endAnchor"] == 12.0
    assert plan["hardSilenceDrops"] == []


def test_150_second_plan_places_retention_beats_and_preserves_chapter_edge() -> None:
    plan = VisualCutPlanner().plan({
        "totalDurationSec": 150.0,
        "chapters": [{"start_sec": 0.0}, {"start_sec": 58.2}],
        "beats": [
            {"voice_start_sec": 90.0, "voice_end_sec": 100.1},
            {"voice_start_sec": 100.8, "voice_end_sec": 110.0},
        ],
    })
    cuts = plan["cuts"]
    marked = {cut["retentionBeat"]: cut["startAnchor"] for cut in cuts if "retentionBeat" in cut}
    assert marked == {"thesis_pivot": 30.0, "retention_rehook": 100.1}
    assert plan["hardSilenceDrops"] == [{"start": 100.1, "durationSec": 0.5}]
    assert cuts[0]["startAnchor"] == 0
    assert cuts[-1]["endAnchor"] == 150
    assert len(cuts) >= 43
    assert any(cut["startAnchor"] == 58.2 for cut in cuts)
    for left, right in zip(cuts, cuts[1:]):
        assert left["endAnchor"] == right["startAnchor"]
    for cut in cuts:
        assert 1.5 <= round(cut["endAnchor"] - cut["startAnchor"], 3) <= 3.5
