"""Regression & contract tests for Framework v17 Tech-Teardown v2 programmatic stages."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from core.genre_director.presets import V10_SHOT_KINDS, load_genre_preset
from studio_framework_cli import _emit_marketing_handoff, compile_timeline
from studio_quality_gates import (
    ALLOWED_V7_RENDERERS,
    V7_FRAMEWORK_SHOT_KINDS,
    run_v13_edit_critic,
    validate_script_gates,
    validate_timeline_pre_render,
)
from studio_sound_engine import VERIFIED_STUDIO_AUDIO

NEW_V17_STAGES = (
    "progressive_architecture_stage",
    "shiki_code_diff_stage",
    "benchmark_matrix_stage",
    "visual_explainer_stage",
)
DEPRECATED_V19_TECH_STAGES = (
    "systems_simulation_stage",
    "three_hardware_topology_stage",
)


def _sample_v17_shots() -> list[dict]:
    return [
        {
            "shotId": "S1_ARCH",
            "shotKind": "progressive_architecture_stage",
            "renderer": "remotion-v17",
            "startSec": 0.0,
            "endSec": 4.0,
            "durationSec": 4.0,
            "cameraMove": "dolly-in",
            "overlay": {"style": "stamp-slam", "headline": "WHY GPU CLUSTERS STALL"},
            "payload": {
                "title": "INFERENCE PIPELINE BOTTLENECK",
                "sourceLabel": "vLLM SOSP 2023 Architecture Paper",
                "nodes": [
                    {"id": "n1", "label": "API Gateway", "x": 40, "y": 240, "tone": "cyan"},
                    {"id": "n2", "label": "KV-Cache Pool", "x": 620, "y": 240, "tone": "danger", "bottleneck": True},
                ],
                "edges": [{"from": "n1", "to": "n2", "label": "42k req/s", "tone": "cyan"}],
            },
        },
        {
            "shotId": "S2_CODE",
            "shotKind": "shiki_code_diff_stage",
            "renderer": "remotion-v17",
            "startSec": 4.0,
            "endSec": 8.0,
            "durationSec": 4.0,
            "cameraMove": "static",
            "payload": {
                "title": "PAGED BLOCK TABLE DIFF",
                "filename": "kv_allocator.py",
                "lang": "python",
                "code": "def alloc_kv(seq_len):\n    return alloc_blocks(seq_len, block_size=16)",
                "focusLines": [2],
                "addedLines": [2],
                "terminalLine": "kv_waste: 3.7% (-69.3pp)",
            },
        },
        {
            "shotId": "S3_SIM",
            "shotKind": "systems_simulation_stage",
            "renderer": "remotion-v17",
            "startSec": 8.0,
            "endSec": 12.0,
            "durationSec": 4.0,
            "cameraMove": "static",
            "payload": {
                "mode": "unit_economics_flow",
                "title": "AI SAAS GROSS MARGIN COMPRESSION",
                "inflowLabel": "GROSS ARR",
                "inflowValue": "$100M",
                "buckets": [
                    {"label": "GPU COGS", "sharePct": 52, "valueText": "$52M", "tone": "alert"},
                    {"label": "NET MARGIN", "sharePct": 48, "valueText": "$48M", "tone": "success"},
                ],
            },
        },
        {
            "shotId": "S4_THREE",
            "shotKind": "three_hardware_topology_stage",
            "renderer": "remotion-v17",
            "startSec": 12.0,
            "endSec": 16.0,
            "durationSec": 4.0,
            "cameraMove": "dolly-in",
            "payload": {
                "topology": "gpu_cluster",
                "title": "HBM3E BANDWIDTH WALL",
                "activeRatio": 0.12,
                "callouts": [{"label": "SM UTILIZATION", "value": "11.4%", "side": "left", "accent": "danger"}],
            },
        },
        {
            "shotId": "S5_BENCH",
            "shotKind": "benchmark_matrix_stage",
            "renderer": "remotion-v17",
            "startSec": 16.0,
            "endSec": 20.0,
            "durationSec": 4.0,
            "cameraMove": "static",
            "payload": {
                "title": "INFERENCE ENGINE COST & LATENCY",
                "sourceLabel": "MLPerf Inference v4.1 · Oct 2025",
                "sourceUrl": "https://mlcommons.org/benchmarks/inference-datacenter/",
                "asOfDate": "2025-10",
                "columns": [
                    {"key": "p99", "label": "P99 TTFT", "unit": "ms", "better": "lower"},
                    {"key": "cost", "label": "COST / 1M TOK", "unit": "$", "better": "lower"},
                ],
                "rows": [
                    {"label": "Naive Contiguous", "values": {"p99": "420ms", "cost": "$1.85"}},
                    {"label": "PagedAttention v2", "values": {"p99": "68ms", "cost": "$0.48"}, "winner": True},
                ],
            },
        },
    ]


def test_v17_tech_teardown_stages_registered_everywhere() -> None:
    preset = load_genre_preset("tech-teardown")
    assert "remotion-v17" in ALLOWED_V7_RENDERERS
    assert "remotion-v19" in ALLOWED_V7_RENDERERS
    for kind in NEW_V17_STAGES:
        assert kind in V10_SHOT_KINDS
        assert kind in V7_FRAMEWORK_SHOT_KINDS
        assert kind in preset["allowedShotKinds"]
    for deprecated_kind in DEPRECATED_V19_TECH_STAGES:
        assert deprecated_kind in V7_FRAMEWORK_SHOT_KINDS
        assert deprecated_kind in preset["forbiddenShotKinds"]
        assert deprecated_kind not in preset["allowedShotKinds"]
    assert "benchmark_matrix_stage" in preset["forbidOverlayOnShotKinds"]

    fw_dir = ROOT / "packages" / "video-v5" / "src" / "framework"
    comp = (fw_dir / "FrameworkShotComposition.tsx").read_text(encoding="utf-8")
    for kind in NEW_V17_STAGES:
        assert f"'{kind}'" in comp


def test_v17_programmatic_tech_teardown_timeline_passes_gates() -> None:
    active_shots = [
        sh for sh in _sample_v17_shots()
        if sh["shotKind"] not in DEPRECATED_V19_TECH_STAGES
    ]
    for idx, sh in enumerate(active_shots):
        sh["startSec"] = idx * 4.0
        sh["endSec"] = (idx + 1) * 4.0
        sh["durationSec"] = 4.0
    for schema_ver in ("17.0.0", "11.0.0"):
        tl = {
            "schemaVersion": schema_ver,
            "genreProfile": "tech-teardown",
            "mediaPaths": {},
            "shots": active_shots,
        }
        res = validate_timeline_pre_render(tl)
        assert res["ok"], f"schema={schema_ver} errors={res['errors']}"


def test_v17_payload_gates_fail_closed() -> None:
    bad_shots = _sample_v17_shots()
    # 1. Architecture < 2 nodes
    bad_shots[0]["payload"]["nodes"] = [{"id": "only", "label": "Solo", "x": 0, "y": 0}]
    # 2. Empty code
    bad_shots[1]["payload"]["code"] = "   "
    # 3. Invalid simulation mode
    bad_shots[2]["payload"]["mode"] = "nonexistent_sim"
    # 4. Invalid 3D topology
    bad_shots[3]["payload"]["topology"] = "floating_unicorn"
    # 5. Benchmark missing sourceLabel + <2 cols + <2 rows + forbidden stacked overlay
    bad_shots[4]["payload"]["sourceLabel"] = ""
    bad_shots[4]["payload"]["columns"] = [{"key": "p99", "label": "P99"}]
    bad_shots[4]["payload"]["rows"] = [{"label": "OnlyOne", "values": {"p99": "10ms"}}]
    bad_shots[4]["overlay"] = {"style": "stamp-slam", "headline": "BAD OVERLAY"}

    res = validate_timeline_pre_render({
        "schemaVersion": "17.0.0",
        "genreProfile": "tech-teardown",
        "mediaPaths": {},
        "shots": bad_shots,
    })
    assert not res["ok"]
    joined = "\n".join(res["errors"])
    for code in (
        "GATE_ARCH_NODES_MIN",
        "GATE_CODE_STAGE_EMPTY",
        "GATE_SIM_MODE_INVALID",
        "GATE_THREE_TOPOLOGY_INVALID",
        "GATE_BENCHMARK_SOURCE_REQUIRED",
        "GATE_BENCHMARK_COLUMNS_MIN",
        "GATE_BENCHMARK_ROWS_MIN",
        "GATE_STYLE_COHESION",
    ):
        assert code in joined, f"Expected {code} in:\n{joined}"


def test_v17_anchor_compilation_and_auto_citation_handoff(tmp_path: Path) -> None:
    project = {
        "schemaVersion": "17.0.0",
        "episodeId": "v17_test_ep",
        "genreProfile": "tech-teardown",
        "title": "Why AI Inference Costs Collapse",
        "targetLanguage": "en-US",
        "fps": 30,
        "shotSpecs": [
            {
                "shotId": "S1",
                "shotKind": "progressive_architecture_stage",
                "startAnchor": "line_start:L1",
                "endAnchor": "line_start:L2",
                "overlay": {"style": "stamp-slam", "headline": "WHY GPU COSTS COLLAPSE"},
                "payload": {
                    "title": "REQUEST PIPELINE",
                    "sourceLabel": "ByteByteGo 2025 Systems Report",
                    "focusAtAnchor": "line_start:L1",
                    "focusOffsetSec": 1.5,
                    "nodes": [
                        {"id": "a", "label": "Edge", "x": 40, "y": 200, "revealAtAnchor": "line_start:L1", "revealOffsetSec": 0.2},
                        {
                            "id": "b",
                            "label": "Queue",
                            "x": 500,
                            "y": 200,
                            "revealAtAnchor": "line_start:L1",
                            "revealOffsetSec": 0.8,
                            "bottleneckAtAnchor": "line_start:L1",
                            "bottleneckOffsetSec": 1.6,
                        },
                    ],
                    "edges": [{"from": "a", "to": "b", "revealAtAnchor": "line_start:L1", "revealOffsetSec": 1.0}],
                },
            },
            {
                "shotId": "S2",
                "shotKind": "shiki_code_diff_stage",
                "startAnchor": "line_start:L2",
                "endAnchor": "line_start:L3",
                "payload": {
                    "title": "SQL INDEX FIX",
                    "lang": "sql",
                    "code": "CREATE INDEX CONCURRENTLY idx_orders ON orders(tenant_id);",
                    "focusLines": [1],
                    "focusAtAnchor": "line_start:L2",
                    "focusOffsetSec": 0.6,
                    "diffRevealAtAnchor": "line_start:L2",
                    "diffRevealOffsetSec": 0.3,
                },
            },
            {
                "shotId": "S3",
                "shotKind": "data_story_chart",
                "startAnchor": "line_start:L3",
                "endAnchor": "line_start:L4",
                "payload": {
                    "title": "MULTI-RACK FAILURE",
                    "points": [
                        {"label": "Rack A", "value": 94},
                        {"label": "Rack B", "value": 42},
                    ],
                },
            },
            {
                "shotId": "S4",
                "shotKind": "benchmark_matrix_stage",
                "startAnchor": "line_start:L4",
                "endAnchor": "end",
                "payload": {
                    "title": "UNIT COST COMPARISON",
                    "sourceLabel": "MLPerf Inference v4.1 · Oct 2025",
                    "sourceUrl": "https://mlcommons.org",
                    "asOfDate": "2025-10",
                    "highlightAtAnchor": "line_start:L4",
                    "highlightOffsetSec": 1.1,
                    "columns": [
                        {"key": "lat", "label": "Latency"},
                        {"key": "cost", "label": "Cost"},
                    ],
                    "rows": [
                        {"label": "A", "values": {"lat": "120ms", "cost": "$1.20"}},
                        {"label": "B", "values": {"lat": "34ms", "cost": "$0.32"}, "winner": True},
                    ],
                },
            },
        ],
    }
    radio_cut = {
        "totalDurationSec": 16.0,
        "masterWavPath": "audio/master.wav",
        "voiceWavPath": "audio/voice.wav",
        "beats": [
            {"line_id": "L1", "voice_start_sec": 0.0, "voice_end_sec": 4.0, "segment_end_sec": 4.0},
            {"line_id": "L2", "voice_start_sec": 4.0, "voice_end_sec": 8.0, "segment_end_sec": 8.0},
            {"line_id": "L3", "voice_start_sec": 8.0, "voice_end_sec": 12.0, "segment_end_sec": 12.0},
            {"line_id": "L4", "voice_start_sec": 12.0, "voice_end_sec": 16.0, "segment_end_sec": 16.0},
        ],
    }

    (tmp_path / "project.json").write_text(json.dumps(project), encoding="utf-8")
    (tmp_path / "radio_cut.json").write_text(json.dumps(radio_cut), encoding="utf-8")
    tl = compile_timeline(tmp_path)
    shots = {s["shotId"]: s for s in tl["shots"]}
    assert shots["S1"]["renderer"] == "remotion-v17"
    assert shots["S1"]["payload"]["focusAtSec"] == 1.5
    assert shots["S1"]["payload"]["nodes"][1]["bottleneckAtSec"] == 1.6
    assert shots["S1"]["payload"]["edges"][0]["revealAtSec"] == 1.0
    assert shots["S2"]["payload"]["focusAtSec"] == 0.6
    assert shots["S2"]["payload"]["diffRevealAtSec"] == 0.3
    assert len(shots["S3"]["payload"]["points"]) == 2
    assert shots["S4"]["payload"]["highlightAtSec"] == 1.1

    fake_mp4 = tmp_path / "master.mp4"
    fake_mp4.write_bytes(b"")
    handoff_path = _emit_marketing_handoff(
        project,
        radio_cut,
        fake_mp4,
        {"meanVolumeDb": -14.2},
    )
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    sources = {c.get("sourceLabel") for c in handoff["citations_bibliography"]}
    assert "ByteByteGo 2025 Systems Report" in sources
    assert "MLPerf Inference v4.1 · Oct 2025" in sources
    bench_cite = next(c for c in handoff["citations_bibliography"] if c.get("shotId") == "S4")
    assert bench_cite["sourceUrl"] == "https://mlcommons.org"
    assert bench_cite["asOfDate"] == "2025-10"


def test_v17_kokoro_duration_alignment_produces_monotonic_words() -> None:
    import numpy as np
    from chapter_audio_engine import _align_kokoro_durations_to_words

    text = "AI margins crash"
    phonemes = "eɪaɪ mɑɹdʒɪnz kɹæʃ"
    # BOS + len(phonemes) + EOS frames
    durations = np.array([4.0] + [2.0] * len(phonemes) + [4.0], dtype=np.float32)
    words = _align_kokoro_durations_to_words(
        text,
        phonemes,
        durations,
        total_audio_sec=2.0,
        trim_start_sec=0.1,
        trimmed_dur_sec=1.8,
    )
    assert [w.word for w in words] == ["AI", "margins", "crash"]
    assert words[0].start_sec >= 0.0
    assert words[0].end_sec <= words[1].start_sec + 0.01
    assert words[1].end_sec <= words[2].start_sec + 0.01
    assert words[2].end_sec <= 1.8


def test_v171_system_locks_block_flat_tts_static_slides_and_slow_cadence() -> None:
    # 1. Kokoro blocked on expressive/sarcastic script, Gemini TTS allowed
    base_lines = [
        {"id": "L1", "deliveryMode": "hyped-hook", "text": "Ten dollars a month. Yet Microsoft burned eighty."},
        {"id": "L2", "deliveryMode": "sarcastic-punch", "text": "Because winning a power user somehow broke their entire spreadsheet."},
    ]
    bad_tts = validate_script_gates({"voice": {"provider": "kokoro"}, "lines": base_lines})
    assert not bad_tts["ok"]
    assert any("GATE_FLAT_TTS_EMOTION" in e for e in bad_tts["errors"])

    ok_tts = validate_script_gates({"voice": {"provider": "gemini-tts", "voiceId": "Puck"}, "lines": base_lines})
    assert ok_tts["ok"], ok_tts["errors"]

    # 2. Tech stage >10.5s & 3D stage >9.5s without >=2 cameraBeats both blocked
    shots = _sample_v17_shots()
    shots[4]["startSec"] = 16.0
    shots[4]["endSec"] = 36.0
    shots[4]["durationSec"] = 20.0
    shots[3]["startSec"] = 12.0
    shots[3]["endSec"] = 24.0
    shots[3]["durationSec"] = 12.0
    res_tl = validate_timeline_pre_render({
        "schemaVersion": "17.0.0",
        "genreProfile": "tech-teardown",
        "mediaPaths": {},
        "shots": shots,
    })
    assert not res_tl["ok"]
    joined = "\n".join(res_tl["errors"])
    assert "GATE_MAX_TECH_STAGE_HOLD" in joined
    assert "GATE_3D_STATIC_CAMERA" in joined

    # 3. Slow visual cut cadence (>9.5s/cut) blocked in edit critic
    critic = run_v13_edit_critic(
        project={"script": {"lines": base_lines}, "factLedger": [], "narrativeBeats": []},
        timeline={"totalDurationSec": 48.0, "shots": shots[:3]},
        radio_cut={"totalDurationSec": 48.0, "allWords": []},
        strict=False,
    )
    assert any("GATE_CUT_CADENCE_SLOW" in e for e in critic["errors"])




def test_visual_explainer_layouts_and_anchor_compilation(tmp_path: Path, monkeypatch) -> None:
    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>')
    paths = {"note": str(svg), "book": str(svg), "chef": str(svg)}
    monkeypatch.setattr("studio_framework_cli._hydrate_all_assets", lambda *args: ({}, paths, {}, {}))

    def icon(key, label, **extra):
        return {"svgKey": key, "label": label, **extra}

    layouts = [
        {"mode": "equation", "headline": "One order", "operator": "→",
         "items": [icon("note", "One bill"), icon("chef", "One meal")]},
        {"mode": "multiply-compare", "headline": "Eight times the cost",
         "items": [icon("note", "$10 paid", count=1), icon("note", "$80 cost", count=8)]},
        {"mode": "metaphor-steps", "headline": "Read it again",
         "items": [icon("book", "Read"),
                   icon("note", "Pay", revealAtAnchor="line_start:L3", revealOffsetSec=0.8),
                   icon("chef", "Repeat", revealAtAnchor="line_start:L3", revealOffsetSec=1.6)]},
        {"mode": "verdict-stamp", "headline": "The bill", "metric": "$80", "stamp": "OUCH",
         "revealAtAnchor": "line_start:L4", "revealOffsetSec": 0.2,
         "stampAtAnchor": "line_start:L4", "stampOffsetSec": 0.9,
         "items": [icon("note", "Cost")]},
    ]
    specs = [
        {"shotId": f"S{idx}", "shotKind": "visual_explainer_stage",
         "startAnchor": f"line_start:L{idx}", "endAnchor": f"line_start:L{idx+1}" if idx < 4 else "end",
         "transitionIn": "cut", "payload": payload}
        for idx, payload in enumerate(layouts, 1)
    ]
    project = {"schemaVersion": "17.0.0", "episodeId": "visual_test", "genreProfile": "tech-teardown",
               "shotSpecs": specs}
    radio = {"totalDurationSec": 16.0, "beats": [
        {"line_id": f"L{idx}", "voice_start_sec": (idx-1)*4, "voice_end_sec": idx*4,
         "segment_end_sec": idx*4} for idx in range(1, 5)
    ]}
    (tmp_path / "project.json").write_text(json.dumps(project))
    (tmp_path / "radio_cut.json").write_text(json.dumps(radio))
    timeline = compile_timeline(tmp_path)
    assert validate_timeline_pre_render(timeline)["ok"]
    assert timeline["shots"][2]["payload"]["items"][1]["revealAtSec"] == 0.8
    assert timeline["shots"][2]["payload"]["items"][2]["revealAtSec"] == 1.6
    assert timeline["shots"][3]["payload"]["revealAtSec"] == 0.2
    assert timeline["shots"][3]["payload"]["stampAtSec"] == 0.9
    assert "stampAtAnchor" not in timeline["shots"][3]["payload"]

    # Same stage counts toward the programmatic spine in older timeline schemas.
    timeline["schemaVersion"] = "11.0.0"
    assert validate_timeline_pre_render(timeline)["ok"]

    # Distinct icon equations must not collide, while repeated visual assets should.
    timeline["shots"][1]["payload"] = timeline["shots"][0]["payload"]
    assert any("GATE_CONSECUTIVE_DUPLICATE_ASSET" in error
               for error in validate_timeline_pre_render(timeline)["errors"])


def test_visual_explainer_rejects_bad_payload_and_long_hold(tmp_path: Path) -> None:
    shot = {
        "shotId": "S_BAD", "shotKind": "visual_explainer_stage", "renderer": "remotion-v17",
        "startSec": 0, "endSec": 11, "durationSec": 11,
        "payload": {"mode": "multiply-compare", "headline": "Too much writing",
                    "items": [
                        {"svgKey": "missing", "label": "Four words are excessive", "count": 0},
                        {"svgKey": "missing", "label": "Cost", "count": 17, "revealAtSec": 12}
                    ]}
    }
    timeline = {"schemaVersion": "17.0.0", "genreProfile": "tech-teardown",
                "svgPaths": {}, "mediaPaths": {}, "shots": [shot]}
    errors = "\n".join(validate_timeline_pre_render(timeline)["errors"])
    for code in ("GATE_EXPLAINER_SVG", "GATE_EXPLAINER_LABEL", "GATE_EXPLAINER_COUNT",
                 "GATE_EXPLAINER_TIMING", "GATE_MAX_TECH_STAGE_HOLD"):
        assert code in errors
    shot["payload"]["mode"] = "unknown"
    assert any("GATE_EXPLAINER_MODE" in error for error in validate_timeline_pre_render(timeline)["errors"])
    shot["payload"]["mode"] = "metaphor-steps"
    assert any("GATE_EXPLAINER_ITEMS" in error for error in validate_timeline_pre_render(timeline)["errors"])


@pytest.mark.parametrize("slot,title,seek,trim,eq", [
    ("drop-slam", "Echo Bong.wav", 0.0, 0.72, "lowpass=f=3200,highpass=f=45"),
    ("impact-clang", "Fake Metal Bat.wav", 0.0, 0.48, "highpass=f=120,lowpass=f=7500"),
    ("shatter-break", "Glass breaking (Gravity Sound).wav", 0.0, 0.55, "highpass=f=220,lowpass=f=11000"),
    ("firework-confetti", "Fireworks piece.ogg", 43.8, 1.15, "highpass=f=160,lowpass=f=9500"),
    ("cash-register", "Cash register.ogg", 0.0, 0.90, "highpass=f=280,lowpass=f=9500"),
])
def test_kinetic_impact_sfx_catalog(slot, title, seek, trim, eq):
    assert VERIFIED_STUDIO_AUDIO[slot] == {
        "kind": "sfx", "wiki_title": f"File:{title}", "seek_sec": seek,
        "trim_sec": trim, "eq_filter": eq,
    }


@pytest.fixture
def mixed_episode(tmp_path: Path) -> dict:
    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>')
    media = tmp_path / "footage.mp4"
    media.touch()
    tech = _sample_v17_shots()
    kinds = [
        "visual_explainer_stage", "data_story_chart", "visual_explainer_stage",
        "progressive_architecture_stage", "visual_explainer_stage", "graded_footage",
        "visual_explainer_stage", "shiki_code_diff_stage", "visual_explainer_stage",
        "systems_simulation_stage",
    ]
    payloads = {shot["shotKind"]: shot["payload"] for shot in tech}
    payloads.update({
        "data_story_chart": {"points": [{"label": "A", "value": 1}, {"label": "B", "value": 2}]},
        "graded_footage": {"mediaKey": "footage"},
    })
    shots = []
    for i, kind in enumerate(kinds):
        payload = (
            {"mode": "equation", "headline": "The cost", "items": [
                {"svgKey": "icon", "label": f"Cost {i}"}, {"svgKey": "icon", "label": "Price"},
            ]}
            if kind == "visual_explainer_stage" else dict(payloads[kind])
        )
        shots.append({
            "shotId": f"S{i}", "shotKind": kind, "renderer": "remotion-v17",
            "startSec": i * 4.0, "endSec": (i + 1) * 4.0, "durationSec": 4.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "payload": payload,
        })
    return {"schemaVersion": "17.0.0", "totalDurationSec": 40.0, "shots": shots,
            "svgPaths": {"icon": str(svg)}, "mediaPaths": {"footage": str(media)}}


def _assert_episode_gate(timeline: dict, code: str, expected: bool, *, radio=None, strict=False):
    pre = validate_timeline_pre_render(timeline, radio, strict=strict)
    critic = run_v13_edit_critic({}, timeline, radio or {}, strict=strict)
    for result in (pre, critic):
        assert any(code in error for error in result["errors"]) is expected, result


def test_visual_explainer_dominance(mixed_episode):
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", False)
    shots = mixed_episode["shots"]
    shots[-1]["shotKind"] = "visual_explainer_stage"
    shots[-1]["payload"] = shots[0]["payload"]
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", True)
    # Exactly 55% (22/40) is valid.
    shots[0]["endSec"] = 2.0
    shots[0]["durationSec"] = 2.0
    shots[1]["startSec"] = 2.0
    shots[1]["durationSec"] = 6.0
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", False)


def test_consecutive_stage_monotony(mixed_episode):
    shots = mixed_episode["shots"]
    for shot in shots[:3]:
        shot["shotKind"] = "visual_explainer_stage"
    _assert_episode_gate(mixed_episode, "GATE_CONSECUTIVE_STAGE_MONOTONY", False)
    shots[3]["shotKind"] = "visual_explainer_stage"
    _assert_episode_gate(mixed_episode, "GATE_CONSECUTIVE_STAGE_MONOTONY", True)


def test_real_media_mix(mixed_episode):
    # Two 4-second media worlds meet the 20% runtime floor exactly.
    _assert_episode_gate(mixed_episode, "GATE_REAL_MEDIA_MIX", False)
    mixed_episode["shots"][5]["shotKind"] = "systems_simulation_stage"
    _assert_episode_gate(mixed_episode, "GATE_REAL_MEDIA_MIX", True)


def test_transition_variety_includes_montage_beats(mixed_episode):
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", False)
    for shot in mixed_episode["shots"]:
        shot["transitionIn"] = "cut"
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", True)
    # Montage micro-cuts are independently rendered transitions.
    mixed_episode["shots"][5]["shotKind"] = "kinetic_beat_montage"
    mixed_episode["shots"][5]["payload"]["beats"] = [
        {"startSec": 0.0, "endSec": 1.0, "transitionIn": "film-burn-flash"},
        {"startSec": 1.0, "endSec": 2.0, "transitionIn": "whip-pan-blur"},
    ]
    mixed_episode["shots"][2]["payload"]["transitionFx"] = "card-whip-slide"
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", False)


def test_episode_mix_thresholds_and_strict_override(mixed_episode):
    mixed_episode["shots"] = mixed_episode["shots"][:5]
    mixed_episode["totalDurationSec"] = 20.0
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", False)
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", False)
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", True, strict=True)
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", True, strict=True)
    # Six short shots still need variety, but runtime-ratio gates stay dormant.
    mixed_episode["shots"].append({
        "shotId": "S5", "shotKind": "visual_explainer_stage",
        "renderer": "remotion-v17", "startSec": 20.0, "endSec": 24.0, "durationSec": 4.0,
        "payload": mixed_episode["shots"][0]["payload"],
    })
    mixed_episode["totalDurationSec"] = 24.0
    _assert_episode_gate(mixed_episode, "GATE_STAGE_DOMINANCE", False)
    _assert_episode_gate(mixed_episode, "GATE_REAL_MEDIA_MIX", False)
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", True)


def test_legacy_schema_reports_new_gates_without_blocking_existing_episodes(mixed_episode):
    mixed_episode["schemaVersion"] = "16.0.0"
    for shot in mixed_episode["shots"]:
        shot["transitionIn"] = "cut"
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", False)
    pre = validate_timeline_pre_render(mixed_episode)
    critic = run_v13_edit_critic({}, mixed_episode, {})
    for result in (pre, critic):
        assert any("GATE_TRANSITION_VARIETY" in warning for warning in result["warnings"])
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", True, strict=True)
    del mixed_episode["schemaVersion"]
    _assert_episode_gate(mixed_episode, "GATE_TRANSITION_VARIETY", True)


def test_sfx_visual_impact_sync(mixed_episode):
    shots = mixed_episode["shots"]
    shots[2]["payload"].update({"mode": "verdict-stamp", "items": [{"svgKey": "icon", "label": "Bill"}],
                               "metric": "$80", "stamp": "OUCH", "stampAtSec": 1.0})
    shots[4]["overlay"] = {"style": "stamp-slam", "headline": "Cost", "appearAtSec": 2.0}
    shots[6]["payload"]["impactFx"] = {"kind": "drop-slam", "atSec": 1.5}
    shots[8]["payload"]["impactFx"] = {"kind": "shatter-break", "atSec": 1.0}
    shots[9]["payload"]["impactFx"] = {"kind": "firework-confetti"}
    # An undeclared SFX track is still supported for legacy episodes.
    _assert_episode_gate(mixed_episode, "GATE_SFX_VISUAL_IMPACT_SYNC", False)
    radio = {"sfxCuesResolved": []}
    _assert_episode_gate(mixed_episode, "GATE_SFX_VISUAL_IMPACT_SYNC", True, radio=radio)
    report = run_v13_edit_critic({}, mixed_episode, radio)
    misses = [e for e in report["errors"] if "GATE_SFX_VISUAL_IMPACT_SYNC" in e]
    assert len(misses) == 8
    for kind in ("stamp", "stamp-slam", "drop-slam", "shatter-break", "firework-confetti",
                 "film-burn-flash", "rgb-glitch-tear", "whip-pan-blur"):
        assert any(kind in error for error in misses)

    radio["sfxCuesResolved"] = [
        {"slot": "low-thump", "at_sec": at}
        for at in [4.0, 9.55, 12.0, 18.0, 20.0, 25.5, 36.45]
    ]
    radio["hardSilenceDrops"] = [{"start_sec": 32.8, "end_sec": 33.2}]
    _assert_episode_gate(mixed_episode, "GATE_SFX_VISUAL_IMPACT_SYNC", False, radio=radio)
    radio["sfxCuesResolved"][1]["at_sec"] = 9.551
    _assert_episode_gate(mixed_episode, "GATE_SFX_VISUAL_IMPACT_SYNC", True, radio=radio)


def test_authored_sfx_anchors_and_resolved_cue_precedence(mixed_episode):
    for shot in mixed_episode["shots"]:
        shot["transitionIn"] = "cut"
    mixed_episode["shots"][2]["payload"]["impactFx"] = {"kind": "drop-slam", "atSec": 1.0}
    script = {"lines": [{"text": "Costs rise."}],
              "sfxCues": [{"slot": "drop-slam", "at": "line_start:L1", "offsetSec": 1.0}]}
    radio = {"totalDurationSec": 40.0, "beats": [{"line_id": "L1", "voice_start_sec": 8.0}]}
    critic = run_v13_edit_critic({"script": script}, mixed_episode, radio)
    assert not any("GATE_SFX_VISUAL_IMPACT_SYNC" in e for e in critic["errors"])
    assert validate_script_gates(script, timeline=mixed_episode, radio_cut=radio)["ok"]
    radio["sfxCuesResolved"] = []
    assert not validate_script_gates(script, timeline=mixed_episode, radio_cut=radio)["ok"]
    critic = run_v13_edit_critic({"script": script}, mixed_episode, radio)
    assert any("GATE_SFX_VISUAL_IMPACT_SYNC" in e for e in critic["errors"])


def test_impact_anchor_compiles_on_every_shot_kind(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("studio_framework_cli._hydrate_all_assets", lambda *args: ({}, {}, {}, {}))
    project = {"schemaVersion": "17.0.0", "genreProfile": "tech-teardown", "shotSpecs": [
        {"shotId": "S1", "shotKind": "progressive_architecture_stage", "startAnchor": 0, "endAnchor": 4,
         "overlay": {"style": "editorial-bar", "headline": "The cost"},
         "payload": {"nodes": [{"id": "a", "label": "A", "x": 40, "y": 200}, {"id": "b", "label": "B", "x": 500, "y": 200}],
                     "impactFx": {"kind": "drop-slam", "atAnchor": "line_start:L2", "atOffsetSec": -0.5, "targetText": "COST"}}},
        {"shotId": "S2", "shotKind": "data_story_chart", "startAnchor": 4, "endAnchor": 8,
         "payload": {"points": [{"label": "A", "value": 1}, {"label": "B", "value": 2}],
                     "impactFx": {"kind": "firework-confetti", "atAnchor": "line_end:L2"}}},
    ]}
    radio = {"totalDurationSec": 8.0, "beats": [
        {"line_id": "L2", "voice_start_sec": 4.0, "voice_end_sec": 6.0},
    ]}
    (tmp_path / "project.json").write_text(json.dumps(project))
    (tmp_path / "radio_cut.json").write_text(json.dumps(radio))
    timeline = compile_timeline(tmp_path)
    assert timeline["shots"][0]["payload"]["impactFx"] == {"kind": "drop-slam", "atSec": 3.5, "targetText": "COST"}
    assert timeline["shots"][1]["payload"]["impactFx"] == {"kind": "firework-confetti", "atSec": 2.0}


def test_v18_creativity_gates_enforce_characters_real_photos_and_anti_monotony(tmp_path: Path):
    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>')
    photo = tmp_path / "photo.jpg"
    photo.touch()
    char = tmp_path / "char.svg"
    char.touch()

    explainer = {
        "mode": "equation",
        "headline": "Cost goes up",
        "items": [{"svgKey": "icon", "label": "Users"}, {"svgKey": "icon", "label": "Bill"}],
    }
    shots = [
        {
            "shotId": f"S{i}",
            "shotKind": "visual_explainer_stage",
            "renderer": "remotion-v18",
            "startSec": i * 6.0,
            "endSec": (i + 1) * 6.0,
            "durationSec": 6.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "payload": dict(explainer),
        }
        for i in range(10)
    ]
    tl = {
        "schemaVersion": "18.0.0",
        "totalDurationSec": 60.0,
        "shots": shots,
        "svgPaths": {"icon": str(svg)},
        "mediaPaths": {"photo": str(photo), "char_calm": str(char)},
    }
    res = validate_timeline_pre_render(tl)
    errs = "\n".join(res["errors"])
    assert "GATE_CHARACTER_STORYTELLING" in errs
    assert "GATE_REAL_PHOTO_CUTS" in errs
    assert "GATE_EXPLAINER_MONOTONY_CAP" in errs

    for idx in (0, 5):
        shots[idx]["shotKind"] = "skeletal_rig_stage"
        shots[idx]["payload"] = {
            "expressionMediaKeys": {"calm": "char_calm"},
            "poseTrack": [{"atSec": 0.0, "expression": "calm", "actingMotion": "laugh-bounce"}],
        }
    for idx in (1, 3, 6, 8):
        shots[idx]["shotKind"] = "smooth_still_stage"
        shots[idx]["payload"] = {"mediaKey": "photo"}
    shots[2]["payload"] = {**explainer, "actorMediaKey": "char_calm"}
    res_ok = validate_timeline_pre_render(tl)
    errs_ok = "\n".join(res_ok["errors"])
    assert "GATE_CHARACTER_STORYTELLING" not in errs_ok, res_ok["errors"]
    assert "GATE_REAL_PHOTO_CUTS" not in errs_ok, res_ok["errors"]
    assert "GATE_EXPLAINER_MONOTONY_CAP" not in errs_ok, res_ok["errors"]


def test_v19_tech_teardown_forbids_svg_avatars_and_slop_stages():
    preset = json.loads((ROOT / "presets" / "genres" / "tech-teardown.json").read_text(encoding="utf-8"))
    assert "kinetic_beat_montage" in preset["allowedShotKinds"]
    for banned in ("skeletal_rig_stage", "systems_simulation_stage", "three_hardware_topology_stage"):
        assert banned not in preset["allowedShotKinds"]
        assert banned in preset["forbiddenShotKinds"]


def test_v19_editorial_presence_cognitive_pacing_and_waffle_grid(tmp_path: Path):
    photo1 = tmp_path / "photo1.jpg"
    photo2 = tmp_path / "photo2.jpg"
    photo3 = tmp_path / "photo3.jpg"
    photo4 = tmp_path / "photo4.jpg"
    for p in (photo1, photo2, photo3, photo4):
        p.touch()
    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>')

    # 1. Fail closed on missing editorial presence, dense short code, too many bars on short hard beat, and verbose <2.2s headline
    bad_shots = [
        {
            "shotId": "S1_CODE",
            "shotKind": "shiki_code_diff_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "high",
            "startSec": 0.0,
            "endSec": 4.0,
            "durationSec": 4.0,
            "overlay": {"style": "stamp-slam", "headline": "COST BUG"},
            "payload": {"code": "\n".join(f"line_{i} = {i}" for i in range(9)), "focusLines": [1]},
        },
        {
            "shotId": "S2_BARS",
            "shotKind": "data_story_chart",
            "renderer": "remotion-v19",
            "cognitiveLoad": "high",
            "startSec": 4.0,
            "endSec": 8.0,
            "durationSec": 4.0,
            "transitionIn": "film-burn-flash",
            "payload": {"title": "Crowded", "points": [{"label": f"P{i}", "value": i + 1} for i in range(5)]},
        },
        {
            "shotId": "S3_FLASH",
            "shotKind": "visual_explainer_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "low",
            "startSec": 8.0,
            "endSec": 9.8,
            "durationSec": 1.8,
            "transitionIn": "rgb-glitch-tear",
            "payload": {
                "mode": "verdict-stamp",
                "headline": "This headline has far too many words to read",
                "items": [{"svgKey": "icon", "label": "GPU"}],
            },
        },
        *[
            {
                "shotId": f"S{i}",
                "shotKind": "data_story_chart",
                "renderer": "remotion-v19",
                "startSec": 9.8 + (i - 4) * 6.0,
                "endSec": 9.8 + (i - 3) * 6.0,
                "durationSec": 6.0,
                "transitionIn": "whip-pan-blur" if i == 4 else "cut",
                "payload": {"title": f"C{i}", "points": [{"label": "A", "value": 1}, {"label": "B", "value": 2}]},
            }
            for i in range(4, 11)
        ],
    ]
    tl_bad = {
        "schemaVersion": "19.0.0",
        "genreProfile": "tech-teardown",
        "totalDurationSec": 51.8,
        "shots": bad_shots,
        "svgPaths": {"icon": str(svg)},
        "mediaPaths": {"photo": str(photo1)},
    }
    res_bad = validate_timeline_pre_render(tl_bad)
    errs_bad = "\n".join(res_bad["errors"])
    assert "GATE_EDITORIAL_HUMAN_PRESENCE" in errs_bad
    assert "GATE_CHARACTER_STORYTELLING" not in errs_bad
    assert errs_bad.count("GATE_COGNITIVE_PACING") >= 3

    # 2. Pass cleanly with real editorial photos + NYT waffle-grid + Deep-Focus 11.5s hold + zero SVG avatars
    good_shots = [
        {
            "shotId": "G1",
            "shotKind": "smooth_still_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "low",
            "startSec": 0.0,
            "endSec": 4.0,
            "durationSec": 4.0,
            "overlay": {"style": "stamp-slam", "headline": "TOO MANY USERS"},
            "payload": {"mediaKey": "photo1"},
        },
        {
            "shotId": "G2_WAFFLE",
            "shotKind": "data_story_chart",
            "renderer": "remotion-v19",
            "cognitiveLoad": "high",
            "startSec": 4.0,
            "endSec": 12.0,
            "durationSec": 8.0,
            "transitionIn": "film-burn-flash",
            "payload": {
                "chartStyle": "waffle-grid",
                "title": "88% of Tensor Cores Dark",
                "totalCells": 100,
                "activeCells": 12,
                "activeLabel": "12% ACTIVE",
                "idleLabel": "88% IDLE",
            },
        },
        {
            "shotId": "G3_CODE_DEEP",
            "shotKind": "shiki_code_diff_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "high",
            "startSec": 12.0,
            "endSec": 23.5,
            "durationSec": 11.5,
            "transitionIn": "rgb-glitch-tear",
            "payload": {"code": "llm.chat(messages=history)", "focusLines": [1]},
        },
        {
            "shotId": "G4",
            "shotKind": "smooth_still_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "low",
            "startSec": 23.5,
            "endSec": 28.5,
            "durationSec": 5.0,
            "transitionIn": "whip-pan-blur",
            "payload": {"mediaKey": "photo2"},
        },
        {
            "shotId": "G5",
            "shotKind": "smooth_still_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "medium",
            "startSec": 28.5,
            "endSec": 33.5,
            "durationSec": 5.0,
            "payload": {"mediaKey": "photo3"},
        },
        {
            "shotId": "G6",
            "shotKind": "smooth_still_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "low",
            "startSec": 33.5,
            "endSec": 38.5,
            "durationSec": 5.0,
            "payload": {"mediaKey": "photo4"},
        },
        {
            "shotId": "G7",
            "shotKind": "data_story_chart",
            "renderer": "remotion-v19",
            "cognitiveLoad": "medium",
            "startSec": 38.5,
            "endSec": 44.5,
            "durationSec": 6.0,
            "payload": {"title": "Margins", "points": [{"label": "Old", "value": 80}, {"label": "AI", "value": 45}]},
        },
        {
            "shotId": "G8",
            "shotKind": "visual_explainer_stage",
            "renderer": "remotion-v19",
            "cognitiveLoad": "low",
            "startSec": 44.5,
            "endSec": 46.3,
            "durationSec": 1.8,
            "payload": {
                "mode": "verdict-stamp",
                "headline": "Not cheaper GPUs",
                "metric": "GPUs",
                "stamp": "NOT THE FIX",
                "items": [{"svgKey": "icon", "label": "GPU"}],
            },
        },
    ]
    tl_good = {
        "schemaVersion": "19.0.0",
        "genreProfile": "tech-teardown",
        "totalDurationSec": 46.3,
        "shots": good_shots,
        "svgPaths": {"icon": str(svg)},
        "mediaPaths": {
            "photo1": str(photo1),
            "photo2": str(photo2),
            "photo3": str(photo3),
            "photo4": str(photo4),
        },
    }
    res_good = validate_timeline_pre_render(tl_good)
    assert res_good["ok"], res_good["errors"]


def test_v20_viral_svg_explainer_preset_and_highlight_grid(tmp_path: Path):
    preset = load_genre_preset("viral-svg-explainer")
    assert "visual_explainer_stage" in preset["allowedShotKinds"]
    for banned in ("skeletal_rig_stage", "systems_simulation_stage", "three_hardware_topology_stage"):
        assert banned in preset["forbiddenShotKinds"]

    svg = tmp_path / "user.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>')
    shots = [
        {
            "shotId": f"V{i}",
            "shotKind": "visual_explainer_stage",
            "renderer": "remotion-v20",
            "startSec": i * 3.0,
            "endSec": (i + 1) * 3.0,
            "durationSec": 3.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "payload": (
                {
                    "mode": "highlight-grid",
                    "headline": "Power users torch $80",
                    "accentWords": ["$80"],
                    "totalCount": 10,
                    "highlightCount": 3,
                    "items": [{"svgKey": "user", "label": "10 Subscribers"}],
                }
                if i == 0
                else {
                    "mode": "equation",
                    "headline": f"Step {i}",
                    "items": [{"svgKey": "user", "label": f"In {i}"}, {"svgKey": "user", "label": f"Out {i}"}],
                }
            ),
        }
        for i in range(8)
    ]
    tl = {
        "schemaVersion": "20.0.0",
        "genreProfile": "viral-svg-explainer",
        "totalDurationSec": 24.0,
        "shots": shots,
        "svgPaths": {"user": str(svg)},
        "mediaPaths": {},
    }
    res = validate_timeline_pre_render(tl)
    assert res["ok"], res["errors"]


def test_v21_paper_cutout_puppet_preset_and_stage(tmp_path: Path):
    preset = load_genre_preset("paper-cutout-puppet")
    assert "paper_cutout_puppet_stage" in preset["allowedShotKinds"]
    for banned in ("skeletal_rig_stage", "systems_simulation_stage", "three_hardware_topology_stage"):
        assert banned in preset["forbiddenShotKinds"]

    cutout = tmp_path / "founder.png"
    cutout.touch()
    shots = [
        {
            "shotId": f"P{i}",
            "shotKind": "paper_cutout_puppet_stage",
            "renderer": "remotion-v21",
            "startSec": i * 4.0,
            "endSec": (i + 1) * 4.0,
            "durationSec": 4.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "overlay": {"style": "stamp-slam", "headline": "PAPER PUPPETS"} if i == 0 else None,
            "payload": {
                "backdrop": "warm-craft",
                "headline": f"Beat {i}",
                "actors": [
                    {
                        "id": f"founder_{i}",
                        "xPct": 50,
                        "expressions": [{"atSec": 0.0, "mediaKey": "founder"}],
                    }
                ],
            },
        }
        for i in range(6)
    ]
    tl = {
        "schemaVersion": "21.0.0",
        "genreProfile": "paper-cutout-puppet",
        "totalDurationSec": 24.0,
        "shots": shots,
        "mediaPaths": {"founder": str(cutout)},
    }
    res = validate_timeline_pre_render(tl)
    assert res["ok"], res["errors"]


def test_v23_puppet_craft_and_audio_world_gates(tmp_path: Path):
    """v23.0 locks cameraKeyframes, 2.5D depth/weather, staging FX, and real foley/ambience into engine gates."""
    from studio_quality_gates import validate_script_gates
    from studio_sound_engine import VERIFIED_STUDIO_AUDIO

    for slot in (
        "meadow-birds-ambience",
        "storm-wind-ambience",
        "straw-rustle",
        "wood-hammer",
        "brick-trowel",
        "door-knock",
        "door-slam",
        "wood-collapse",
        "stone-thud",
        "wind-howl-gust",
        "distant-thunder",
        "footsteps-run",
        "deep-inhale",
        "exhausted-pant",
    ):
        assert slot in VERIFIED_STUDIO_AUDIO, f"missing v23 audio slot: {slot}"

    cutout = tmp_path / "pig.png"
    fg = tmp_path / "fence.png"
    cutout.touch()
    fg.touch()

    # 1. Flat 1-angle static v23 episode >= 45s MUST fail GATE_PUPPET_CRAFT_LOCK
    flat_shots = [
        {
            "shotId": f"P{i}",
            "shotKind": "paper_cutout_puppet_stage",
            "renderer": "remotion-v23",
            "startSec": i * 10.0,
            "endSec": (i + 1) * 10.0,
            "durationSec": 10.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "overlay": {"style": "stamp-slam", "headline": "THREE PIGS"} if i == 0 else None,
            "payload": {
                "backdrop": "warm-craft",
                "headline": f"Beat {i}",
                "actors": [{"id": f"pig_{i}", "xPct": 50, "expressions": [{"atSec": 0.0, "mediaKey": "pig"}]}],
            },
        }
        for i in range(6)
    ]
    bad_tl = {
        "schemaVersion": "23.0.0",
        "genreProfile": "paper-cutout-puppet",
        "totalDurationSec": 60.0,
        "shots": flat_shots,
        "mediaPaths": {"pig": str(cutout)},
    }
    bad_res = validate_timeline_pre_render(bad_tl)
    assert not bad_res["ok"]
    assert any("GATE_PUPPET_CRAFT_LOCK" in e for e in bad_res["errors"]), bad_res["errors"]

    # 2. Enriched v23 episode with cameraKeyframes + foregroundLayers + weather + buildAtSec passes cleanly
    flat_shots[0]["payload"].update({
        "weather": "storm-clouds",
        "foregroundLayers": [{"mediaKey": "fence", "xPct": 15}],
        "cameraKeyframes": [
            {"atSec": 0.0, "zoom": 1.0, "focusXPct": 50},
            {"atSec": 3.0, "zoom": 1.4, "focusXPct": 30, "transition": "cut"},
        ],
        "actors": [
            {
                "id": "house_0",
                "role": "setpiece",
                "xPct": 70,
                "buildAtSec": 0.5,
                "buildDurSec": 1.0,
                "expressions": [{"atSec": 0.0, "mediaKey": "pig"}],
            },
            {
                "id": "pig_0",
                "xPct": 30,
                "expressions": [{"atSec": 0.0, "mediaKey": "pig", "speakSync": True}],
            },
        ],
    })
    good_tl = {**bad_tl, "mediaPaths": {"pig": str(cutout), "fence": str(fg)}}
    good_res = validate_timeline_pre_render(good_tl)
    assert good_res["ok"], good_res["errors"]

    # 3. v23 script gate enforces >=1 ambience + >=4 distinct foley slots
    base_script = {
        "schemaVersion": "23.0.0",
        "genreProfile": "paper-cutout-puppet",
        "lines": [
            {"id": "L0", "text": "Rates stayed at zero."},
            {"id": "L1", "text": "Everyone borrowed cheap money fast, but nobody checked the exit door."},
            {"id": "L2", "text": "Then the storm hit."},
            {"id": "L3", "text": "Because the bonds lost value overnight, depositors pulled forty-two billion dollars before lunch."},
            {"id": "L4", "text": "Straw houses vanished."},
            {"id": "L5", "text": "Yet the fortress bank stood calm, therefore it bought the wreckage for pennies."},
            {"id": "L6", "text": "History repeats itself."},
            {"id": "L7", "text": "Leverage feels brilliant in summer, until winter arrives with higher interest rates."},
        ],
        "ambienceCues": [],
        "sfxCues": [{"slot": "straw-rustle", "at": 1.0, "gainDb": -16.0}],
    }
    s_bad = validate_script_gates(base_script)
    assert not s_bad["ok"]
    assert any("GATE_PUPPET_AUDIO_WORLD" in e for e in s_bad["errors"]), s_bad["errors"]

    good_script = {
        **base_script,
        "ambienceCues": [{"slot": "meadow-birds-ambience", "start": 0.0, "end": "end", "gainDb": -24.0}],
        "sfxCues": [
            {"slot": "straw-rustle", "at": 1.0, "gainDb": -16.0},
            {"slot": "wood-hammer", "at": 3.0, "gainDb": -16.0},
            {"slot": "wind-howl-gust", "at": 6.0, "gainDb": -15.0},
            {"slot": "wood-collapse", "at": 8.0, "gainDb": -14.0},
        ],
    }
    s_good = validate_script_gates(good_script)
    assert s_good["ok"], s_good["errors"]


def test_v24_integrated_cutout_breaths_allegory_and_clutter_locks(tmp_path: Path):
    """v24.0 permanently locks integrated cutouts, Charon default voice, beat breaths, pure allegory & anti-clutter."""
    import numpy as np
    from PIL import Image
    from chapter_audio_engine import DEFAULT_GEMINI_TTS_VOICE
    from core.media_sourcing.paper_cutout import make_paper_cutout
    from studio_quality_gates import validate_script_gates
    from studio_sound_engine import SR, _insert_beat_breaths

    assert DEFAULT_GEMINI_TTS_VOICE == "Charon"

    # 1. Integrated cutout produces transparent edge WITHOUT thick opaque white sticker halo
    src_img = tmp_path / "raw_char.png"
    im = Image.new("RGB", (120, 120), (255, 255, 255))
    for y in range(30, 90):
        for x in range(30, 90):
            im.putpixel((x, y), (180, 70, 50))
    im.save(src_img)
    out_int = make_paper_cutout(src_img, tmp_path / "int.png", rim_style="integrated")
    out_stk = make_paper_cutout(src_img, tmp_path / "stk.png", rim_style="sticker")
    im_int = Image.open(out_int)
    im_stk = Image.open(out_stk)
    # Integrated crop is tighter than 9px dilated sticker border
    assert im_int.width < im_stk.width - 8

    # 2. _insert_beat_breaths honors pauseAfterSec inside single-request PCM and shifts timestamps cleanly
    pcm = np.zeros((int(4.0 * SR), 2), dtype=np.float32)
    beats = [
        {
            "line_id": "L1", "text": "Sharp hook.", "voice_start_sec": 0.1, "voice_end_sec": 1.5,
            "pause_after_sec": 0.05, "segment_end_sec": 1.55,
            "words": [{"word": "Sharp", "start_sec": 0.1, "end_sec": 0.7, "startSec": 0.1, "endSec": 0.7}],
        },
        {
            "line_id": "L2", "text": "Second punch.", "voice_start_sec": 1.55, "voice_end_sec": 3.5,
            "pause_after_sec": 0.0, "segment_end_sec": 3.5,
            "words": [{"word": "Second", "start_sec": 1.55, "end_sec": 2.2, "startSec": 1.55, "endSec": 2.2}],
        },
    ]
    lines = [{"id": "L1", "pauseAfterSec": 0.45}, {"id": "L2", "pauseAfterSec": 0.25}]
    new_pcm, new_beats, new_words = _insert_beat_breaths(pcm, beats, lines, lead_sec=0.1)
    assert len(new_pcm) > len(pcm) + int(0.35 * SR)
    assert new_beats[0]["pause_after_sec"] >= 0.44
    assert new_beats[1]["voice_start_sec"] >= 1.94
    assert new_words[1]["startSec"] >= 1.94

    # 3. GATE_ALLEGORY_PURE_OPEN blocks economic jargon inside pure fable cold open, passes when clean
    leaked_script = {
        "schemaVersion": "24.0.0",
        "genreProfile": "paper-cutout-puppet",
        "allegoryEndLineId": "L3",
        "lines": [
            {"id": "L0", "text": "Only one house survived.", "pauseAfterSec": 0.4},
            {"id": "L1", "text": "Pig One used cheap leverage and 0% rates to throw up dry straw before lunch.", "pauseAfterSec": 0.4},
            {"id": "L2", "text": "Then winter hit.", "pauseAfterSec": 0.4},
            {"id": "L3", "text": "Now stop laughing, because that wasn't a nursery rhyme, it was Silicon Valley Bank.", "pauseAfterSec": 0.4},
            {"id": "L4", "text": "Forty-two billion vanished.", "pauseAfterSec": 0.4},
            {"id": "L5", "text": "Therefore only the brick fortress survived to buy the wreckage for pennies on the dollar.", "pauseAfterSec": 0.35},
        ],
        "ambienceCues": [{"slot": "meadow-birds-ambience", "start": 0.0, "end": "end", "gainDb": -17.0}],
        "sfxCues": [
            {"slot": "straw-rustle", "at": 1.0, "gainDb": -14.0},
            {"slot": "wood-hammer", "at": 3.0, "gainDb": -14.0},
            {"slot": "wind-howl-gust", "at": 5.0, "gainDb": -14.0},
            {"slot": "wood-collapse", "at": 7.0, "gainDb": -14.0},
        ],
    }
    bad_alg = validate_script_gates(leaked_script)
    assert not bad_alg["ok"]
    assert any("GATE_ALLEGORY_PURE_OPEN" in e for e in bad_alg["errors"]), bad_alg["errors"]

    clean_script = {
        **leaked_script,
        "lines": [
            leaked_script["lines"][0],
            {"id": "L1", "text": "Pig One slapped together a flimsy bundle of dry yellow straw in five minutes flat.", "pauseAfterSec": 0.4},
            *leaked_script["lines"][2:],
        ],
    }
    good_alg = validate_script_gates(clean_script, radio_cut={"musicToVoiceDeltaDb": -8.5})
    assert good_alg["ok"], good_alg["errors"]

    # 4. GATE_AUDIO_ME_STEM_AUDIBLE catches buried M&E stems
    buried = validate_script_gates(clean_script, radio_cut={"musicToVoiceDeltaDb": -19.0})
    assert not buried["ok"]
    assert any("GATE_AUDIO_ME_STEM_AUDIBLE" in e for e in buried["errors"]), buried["errors"]

    # 5. GATE_PUPPET_LABEL_CLUTTER blocks >2 sfxPops or >1 permanent labels in v24
    cutout = tmp_path / "p.png"
    fg = tmp_path / "f.png"
    cutout.touch()
    fg.touch()
    cluttered_shots = [
        {
            "shotId": f"S{i}",
            "shotKind": "paper_cutout_puppet_stage",
            "renderer": "remotion-v24",
            "startSec": i * 10.0,
            "endSec": (i + 1) * 10.0,
            "durationSec": 10.0,
            "transitionIn": {1: "film-burn-flash", 3: "rgb-glitch-tear", 5: "whip-pan-blur"}.get(i, "cut"),
            "overlay": {"style": "stamp-slam", "headline": "THREE PIGS"} if i == 0 else None,
            "payload": {
                "weather": "storm-clouds",
                "foregroundLayers": [{"mediaKey": "f", "xPct": 15}],
                "cameraKeyframes": [{"atSec": 0.0, "zoom": 1.0}, {"atSec": 3.0, "zoom": 1.35, "transition": "cut"}],
                "storyFx": [{"kind": "wind-gust", "atSec": 2.0}],
                "sfxPops": (
                    [
                        {"text": "A", "atSec": 1.0, "xPct": 20, "yPx": 300},
                        {"text": "B", "atSec": 2.0, "xPct": 50, "yPx": 300},
                        {"text": "C", "atSec": 3.0, "xPct": 80, "yPx": 300},
                    ]
                    if i == 0
                    else []
                ),
                "actors": [{"id": f"a{i}", "xPct": 50, "expressions": [{"atSec": 0.0, "mediaKey": "p"}]}],
            },
        }
        for i in range(6)
    ]
    clutter_res = validate_timeline_pre_render({
        "schemaVersion": "24.0.0",
        "genreProfile": "paper-cutout-puppet",
        "totalDurationSec": 60.0,
        "shots": cluttered_shots,
        "mediaPaths": {"p": str(cutout), "f": str(fg)},
    })
    assert not clutter_res["ok"]
    assert any("GATE_PUPPET_LABEL_CLUTTER" in e for e in clutter_res["errors"]), clutter_res["errors"]





