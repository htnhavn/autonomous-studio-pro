from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from chapter_audio_engine import chapter_pause_metadata, framework_narration
import studio_framework_cli as studio


def test_chapter_narration_orders_references_and_sets_one_second_boundary() -> None:
    project = {
        "script": {"lines": [{"id": "a", "text": "First."}, {"id": "b", "text": "Second."}]},
        "chapters": [
            {"id": "intro", "lineIds": ["a"]},
            {"id": "why", "lineIds": ["b"]},
            {"id": "end", "beats": [{"id": "c", "narration": "Therefore we can finish."}]},
        ],
    }
    script, chapters = framework_narration(project)
    assert [line["id"] for line in script["lines"]] == ["a", "b", "c"]
    assert script["lines"][-1]["text"] == "Therefore we can finish."
    assert [ch["trailing_pause_sec"] for ch in chapters] == [1.0, 1.0, 0.0]
    with pytest.raises(ValueError, match="unknown line"):
        framework_narration({**project, "chapters": [{"lineIds": ["missing"]}]})


def test_midroll_markers_are_centers_inside_real_pauses() -> None:
    pauses = [(99.0, 100.0), (299.0, 300.0)]
    assert chapter_pause_metadata(pauses, 1200.0) == {
        "midrollPauseTimestampsSec": [],
        "allChapterPauseTimestampsSec": [99.5, 299.5],
    }
    assert chapter_pause_metadata(pauses, 1200.0, [299.75])["midrollPauseTimestampsSec"] == [299.75]
    with pytest.raises(ValueError, match="inside chapter pauses"):
        chapter_pause_metadata(pauses, 1200.0, [110.0])


def make_shot(index: int) -> dict:
    return {
        "shotId": f"cut_{index}",
        "startSec": 2.5 * index,
        "endSec": 2.5 * (index + 1),
        "renderDurationSec": 2.5,
        "transitionIn": "cut",
    }


def test_420_cuts_export_exactly_one_video_file_per_chapter(tmp_path, monkeypatch) -> None:
    shot_files = [(make_shot(i), Path(f"shot_{i}.mp4")) for i in range(420)]
    chapters = [
        {"chapter_id": "intro", "start_sec": 0, "end_sec": 252.5},
        {"chapter_id": "middle", "start_sec": 252.5, "end_sec": 700},
        {"chapter_id": "end", "start_sec": 700, "end_sec": 1050},
    ]
    calls = []
    mux_lists = []

    def splice(files, output, work, **options):
        calls.append([shot["shotId"] for shot, _ in files])
        output.touch()

    def mux(list_file, master_wav, output, duration):
        mux_lists.append(list_file.read_text())
        assert duration == 1050
        output.touch()

    monkeypatch.setattr(studio, "_splice_chapter", splice)
    monkeypatch.setattr(studio, "_mux_concat", mux)
    master = tmp_path / "episode.mp4"
    studio._splice_shots_and_mux(
        {"fps": 24, "totalDurationSec": 1050, "chapters": chapters},
        shot_files, tmp_path / "master.wav", master, draft=True,
    )
    assert [len(group) for group in calls] == [101, 179, 140]
    assert [group[0] for group in calls] == ["cut_0", "cut_101", "cut_280"]
    assert sorted(path.name for path in tmp_path.glob("_chapter_chunks/episode/*.mp4")) == [
        "chapter_01.mp4", "chapter_02.mp4", "chapter_03.mp4",
    ]
    assert "duration 252.500000" in mux_lists[0]
    assert "duration 447.500000" in mux_lists[0]


def test_chapter_group_rejects_a_straddling_shot_or_transition() -> None:
    shots = [make_shot(i) for i in range(4)]
    chapters = [
        {"chapter_id": "one", "start_sec": 0.0, "end_sec": 4.0},
        {"chapter_id": "two", "start_sec": 4.0, "end_sec": 10.0},
    ]
    with pytest.raises(ValueError, match="crosses a chapter boundary"):
        studio._chapter_shot_groups(chapters, shots, 24, 10.0)
    chapters[0]["end_sec"] = chapters[1]["start_sec"] = 5.0
    shots[2]["transitionIn"] = "fade"
    with pytest.raises(ValueError, match="hard cut"):
        studio._chapter_shot_groups(chapters, shots, 24, 10.0)


def test_chapter_filter_inputs_are_bounded_even_for_consecutive_fades(tmp_path, monkeypatch) -> None:
    files = []
    for i in range(40):
        shot = make_shot(i)
        if i > 0:
            shot.update(transitionIn="fade", transitionDurSec=0.25)
        if i < 39:
            shot["renderDurationSec"] += 0.25
        files.append((shot, Path(f"shot_{i}.mp4")))
    calls = []

    def splice(group, output, **options):
        calls.append((len(group), options["target_dur"]))

    monkeypatch.setattr(studio, "_splice_chunk", splice)
    studio._splice_chapter(files, tmp_path / "chapter_01.mp4", tmp_path, fps=24, draft=True, polish=False)
    assert [length for length, _ in calls] == [12, 12, 12, 4, 4]
    assert calls[-1][1] == 100.0


def test_chapter_anchors_resolve_from_audio_boundaries() -> None:
    resolve = studio._make_anchor_resolver({
        "totalDurationSec": 12.3,
        "chapters": [{"chapter_id": "finale", "start_sec": 8.2, "end_sec": 12.3}],
    })
    assert resolve("chapter_start:finale") == 8.2
    assert resolve("chapter_end:finale", -0.1) == pytest.approx(12.2)


def test_handoff_ends_last_chapter_at_playable_master_duration(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(studio, "_extract_thumbnail_candidates", lambda *_: [])
    manifest = studio._emit_marketing_handoff(
        {"episodeId": "chapter-test"},
        {
            "totalDurationSec": 69.638,
            "chapters": [
                {"chapter_id": "one", "start_sec": 0, "end_sec": 28.389, "trailing_pause_sec": 1.0},
                {"chapter_id": "two", "start_sec": 28.389, "end_sec": 69.638},
            ],
            "midrollPauseTimestampsSec": [27.889],
            "meStemWavPath": "audio/me_stem.wav",
        },
        tmp_path / "master.mp4", {"actualDurationSec": 69.625},
    )
    handoff = json.loads(manifest.read_text())
    assert handoff["chapters"][0]["end_sec"] == handoff["chapters"][1]["start_sec"] == 28.389
    assert handoff["chapters"][1]["end_sec"] == handoff["duration_sec"] == 69.625
    assert handoff["midroll_pause_timestamps_sec"] == [27.889]
    assert handoff["mla_audio_tracks"][-1]["path"] == "audio/me_stem.wav"
