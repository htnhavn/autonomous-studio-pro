"""Unit tests for Framework v25.0 Puppet Craft Laws, Perchance Batch Hunter, & Acoustic Breath Alignment."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts.core.media_sourcing.perchance_hunter import build_perchance_prompt, generate_perchance_batch
from scripts.studio_quality_gates import validate_script_gates, validate_timeline_pre_render
from scripts.studio_sound_engine import (
    SR,
    _align_paragraphs_to_acoustic_pauses,
    _insert_beat_breaths,
)


def _tone(dur_sec: float, freq: float = 220.0, amp: float = 0.25) -> np.ndarray:
    n = int(round(dur_sec * SR))
    t = np.arange(n, dtype=np.float32) / float(SR)
    sig = (amp * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)
    return np.stack([sig, sig], axis=1)


def _silence(dur_sec: float) -> np.ndarray:
    return np.zeros((int(round(dur_sec * SR)), 2), dtype=np.float32)


def test_acoustic_paragraph_alignment_never_cuts_mid_speech() -> None:
    # Construct 3 spoken paragraphs with unequal real durations (1.2s, 3.0s, 1.5s) separated by 0.22s silence valleys
    # Even though text lengths are equal (so character-ratio estimate is wildly off!), aligner MUST snap to real valleys!
    pcm = np.concatenate([
        _tone(1.2, 220.0),
        _silence(0.22),  # real break 1 at 1.20 -> 1.42 (mid 1.31)
        _tone(3.0, 260.0),
        _silence(0.24),  # real break 2 at 4.42 -> 4.66 (mid 4.54)
        _tone(1.5, 300.0),
    ], axis=0)
    lines = [
        {"id": "L1", "text": "Alpha beta gamma delta.", "pauseAfterSec": 0.45},
        {"id": "L2", "text": "Epsilon zeta eta theta.", "pauseAfterSec": 0.45},
        {"id": "L3", "text": "Iota kappa lambda mu.", "pauseAfterSec": 0.40},
    ]
    texts = [ln["text"] for ln in lines]
    aligned = _align_paragraphs_to_acoustic_pauses(pcm, lines, texts, {}, lead_sec=0.1)
    assert aligned is not None
    beats, _ = aligned
    assert abs(beats[0]["cut_mid_sec"] - 1.31) < 0.14
    assert abs(beats[1]["cut_mid_sec"] - 4.54) < 0.14

    new_pcm, out_beats, _ = _insert_beat_breaths(pcm, beats, lines, lead_sec=0.1)
    # Extra breaths spliced cleanly -> total audio grew without slicing active tones
    assert len(new_pcm) > len(pcm) + int(0.35 * SR)
    assert out_beats[0]["pause_after_sec"] >= 0.40
    assert out_beats[1]["pause_after_sec"] >= 0.40


def test_perchance_batch_dry_run_and_prompt_builder(tmp_path: Path) -> None:
    p_cut, neg = build_perchance_prompt("green grasshopper playing fiddle", kind="cutout", character_bible="red vest")
    assert "#FFFFFF" in p_cut and "red vest" in p_cut and "drop shadow" in neg
    p_bg, _ = build_perchance_prompt("sunny meadow hills", kind="backdrop")
    assert "16:9" in p_bg and "no characters" in p_bg

    res = generate_perchance_batch(
        [
            {"key": "hero_pose_1", "kind": "cutout", "prompt": "smiling ant"},
            {"key": "bg_meadow", "kind": "backdrop", "prompt": "golden hills"},
        ],
        raw_dir=tmp_path / "raw",
        cutout_dir=tmp_path / "cutouts",
        backdrop_dir=tmp_path / "backgrounds",
        dry_run=True,
    )
    assert res["ok"] is True and res["dryRun"] is True and res["count"] == 2
    assert res["items"][0]["outputPath"].endswith("hero_pose_1.png")
    assert res["items"][1]["outputPath"].endswith("bg_meadow.jpg")


def _base_v25_timeline(tmp_path: Path, *, sparse: bool = False) -> dict:
    poses = ["p1", "p2"] if sparse else ["p1", "p2", "p3", "p4", "p5", "p6"]
    bgs = ["bg1", "bg1", "bg1", "bg1"] if sparse else ["bg1", "bg2", "bg3", "bg4"]
    media_paths: dict[str, str] = {}
    for key in set(poses + bgs):
        fp = tmp_path / f"{key}.png"
        fp.write_bytes(b"PNG")
        media_paths[key] = str(fp)
    shots = []
    t = 0.0
    for i in range(4):
        dur = 13.0
        actor = {
            "id": f"char_{i}",
            "role": "character",
            "xPct": 45,
            "expressions": [
                {
                    "atSec": 0.0,
                    "mediaKey": poses[i % len(poses)],
                    **({} if sparse else {"poseCycleKeys": [poses[i % len(poses)], poses[(i + 1) % len(poses)]]}),
                }
            ],
            **({} if sparse else {"attachedProp": {"svgKey": "note_svg", "xOffsetPx": 80, "yOffsetPx": -60}}),
        }
        if not sparse and i == 3:
            actor["expressions"].append({"atSec": 4.0, "mediaKey": poses[5]})
        shots.append({
            "shotId": f"S0{i + 1}",
            "shotKind": "paper_cutout_puppet_stage",
            "renderer": "remotion-v25",
            "startSec": t,
            "endSec": t + dur,
            "durationSec": dur,
            "transitionIn": ["cut", "wipeleft", "fade", "slideright"][i],
            "transitionDurSec": 0.0 if i == 0 else 0.3,
            "payload": {
                "backdropImageKey": bgs[i],
                "headline": "THREE EXTRA GUITARS" if i == 0 else f"SCENE {i + 1}",
                "weather": "sunny-clouds" if i < 2 else "rain-storm",
                "cameraKeyframes": [{"atSec": 0.0, "zoom": 1.0}, {"atSec": 5.0, "zoom": 1.25}],
                "storyFx": [{"kind": "wind-gust", "atSec": 2.0}] if i == 2 else [],
                "floatingProps": [] if sparse else [{"svgKey": "music_svg", "xPct": 70, "yPx": 260}],
                "actors": [actor],
            },
        })
        t += dur
    return {
        "schemaVersion": "25.0.0",
        "genreProfile": "paper-cutout-puppet",
        "totalDurationSec": t,
        "mediaPaths": media_paths,
        "shots": shots,
    }


def test_v25_puppet_gates_catch_sparse_and_pass_rich(tmp_path: Path) -> None:
    sparse_tl = _base_v25_timeline(tmp_path, sparse=True)
    res_bad = validate_timeline_pre_render(sparse_tl)
    joined = "\n".join(res_bad["errors"])
    assert "GATE_PUPPET_POSE_DIVERSITY" in joined
    assert "GATE_PUPPET_ANIMATION_LIFE" in joined
    assert "GATE_PUPPET_VISUAL_VARIETY" in joined
    assert "GATE_PUPPET_FREE_PROPS_RICHNESS" in joined
    # Also verify early hook headline on paper_cutout_puppet_stage satisfies GATE_MISSING_EARLY_HOOK_TEXT!
    assert "GATE_MISSING_EARLY_HOOK_TEXT" not in joined

    rich_tl = _base_v25_timeline(tmp_path, sparse=False)
    res_ok = validate_timeline_pre_render(rich_tl)
    assert res_ok["errors"] == [], f"Unexpected errors: {res_ok['errors']}"


def test_v25_audio_world_gate_requires_rich_soundscape() -> None:
    lines = [
        {"id": f"L0{i}", "text": f"Sentence {i} moves fast because stakes rise.", "pauseAfterSec": 0.36}
        for i in range(1, 7)
    ]
    base_script = {
        "schemaVersion": "25.0.0",
        "genreProfile": "paper-cutout-puppet",
        "lines": lines,
        "ambienceCues": [{"slot": "meadow-birds-ambience", "start": 0.0, "end": 50.0}],
        "musicCues": [{"slot": "satire-scheme", "start": 0.0, "end": 50.0}],
        "sfxCues": [{"slot": f"sfx_{i}", "at": float(i * 4)} for i in range(4)],
    }
    res_sparse = validate_script_gates(base_script, timeline={"totalDurationSec": 55.0})
    err_txt = "\n".join(res_sparse["errors"])
    assert "GATE_PUPPET_AUDIO_WORLD" in err_txt
    assert err_txt.count("GATE_PUPPET_AUDIO_WORLD") == 3  # ambience, music, and foley all flagged!

    rich_script = {
        **base_script,
        "ambienceCues": [
            {"slot": "meadow-birds-ambience", "start": 0.0, "end": 25.0},
            {"slot": "storm-wind-ambience", "start": 25.0, "end": 55.0},
        ],
        "musicCues": [
            {"slot": "satire-scheme", "start": 0.0, "end": 25.0},
            {"slot": "kai-engel-cinema", "start": 25.0, "end": 55.0},
        ],
        "sfxCues": [{"slot": f"slot_{i}", "at": float(i * 5)} for i in range(8)],
    }
    res_rich = validate_script_gates(rich_script, timeline={"totalDurationSec": 55.0})
    assert not any("GATE_PUPPET_AUDIO_WORLD" in e for e in res_rich["errors"])
