"""Tests for v30.0 Unified Multi-Engine 2D Animation Architecture (Lanes A, B, C, D)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from engines import (
    BackendRegistry,
    NativeVectorBackend,
    default_registry,
    plan_project_lanes,
    recommend_stack_for_prompt,
    resolve_shot_lane,
)
from engines.openbone_engine import convert_svg_puppet_to_obone_manifest


def test_engine_registry_health_and_routing():
    reg = default_registry()
    health = reg.health_report()
    assert set(health.keys()) >= {"native-vector", "open-bone", "godot-4", "remotion"}
    assert health["native-vector"]["available"] is True
    assert "svg_puppet_stage" in health["native-vector"]["shotKinds"]
    assert "kurz_vector_stage" in health["native-vector"]["shotKinds"]

    # svg_puppet_stage routes to Lane A by default, and respects force_remotion=True
    b = reg.resolve({"shotId": "S01", "shotKind": "svg_puppet_stage", "payload": {}})
    assert b is not None and b.name == "native-vector"
    assert reg.resolve({"shotId": "S01", "shotKind": "svg_puppet_stage", "payload": {}}, force_remotion=True) is None
    assert reg.resolve({"shotId": "S01", "shotKind": "svg_puppet_stage", "payload": {"rendererBackend": "remotion"}}) is None

    # Documentary stages still route to Remotion (None)
    assert reg.resolve({"shotId": "S02", "shotKind": "editorial_line_chart_stage", "payload": {}}) is None


def test_svg_to_openbone_manifest_converter(tmp_path):
    svg = ROOT / "assets" / "puppets" / "royal_tailor.svg"
    if not svg.is_file():
        pytest.skip("royal_tailor.svg not present")
    out_json = tmp_path / "royal_tailor.obone.json"
    manifest = convert_svg_puppet_to_obone_manifest(svg, out_json)
    assert out_json.is_file()
    assert manifest["format"] == "openbone-bridge.v1"
    bone_names = {b["name"] for b in manifest["bones"]}
    assert {"puppet-root", "upper-body", "head", "arm-l", "arm-r", "leg-l", "leg-r"}.issubset(bone_names)
    assert len(manifest["ikConstraints"]) == 2


def test_godot_project_scaffold_exists():
    gdir = ROOT / "engines" / "godot-2d-stage"
    assert (gdir / "project.godot").is_file()
    assert (gdir / "MainDirector.tscn").is_file()
    gd = (gdir / "MainDirector.gd").read_text(encoding="utf-8")
    assert "--shot-json" in gd
    assert "get_tree().quit" in gd


def test_native_vector_backend_renders_kurz_vector_stage_shot(tmp_path):
    backend = NativeVectorBackend()
    ok, _ = backend.is_available()
    if not ok:
        pytest.skip("resvg-py unavailable")
    svg = ROOT / "assets" / "puppets" / "royal_tailor.svg"
    out_mp4 = tmp_path / "kurz_test.mp4"
    shot = {
        "shotId": "K01",
        "shotKind": "kurz_vector_stage",
        "durationSec": 1.2,
        "renderDurationSec": 1.2,
        "payload": {
            "skyTopColor": "#0B1026",
            "skyBottomColor": "#1B2852",
            "starCount": 24,
            "emphasisText": {"text": "KURZGESAGT NATIVE LANE", "atSec": 0.1, "tone": "gold"},
            "actors": [
                {
                    "id": "hero",
                    "svgKey": "royal_tailor",
                    "xPct": 50,
                    "bottomPx": 110,
                    "heightPx": 480,
                    "kurzSpring": True,
                    "poses": [
                        {"atSec": 0.0, "pose": "brag-arms-wide", "expression": "smug", "speaking": True},
                        {"atSec": 0.6, "pose": "point-accuse", "expression": "calm", "speaking": True},
                    ],
                }
            ],
        },
    }
    timeline = {
        "artDirection": {"accentAlert": "#38D9F5"},
        "mediaPaths": {},
        "svgPaths": {"royal_tailor": str(svg)} if svg.is_file() else {},
    }
    res = backend.render_shot(shot, timeline, out_mp4, fps=15, width=640, height=360, draft=True)
    assert res["ok"] is True
    assert res["backend"] == "native-vector"
    assert out_mp4.is_file() and out_mp4.stat().st_size > 10_000


def test_deterministic_stack_recommendation_for_cheap_models():
    reg = default_registry()
    k = recommend_stack_for_prompt("Làm video hoạt hình kiểu Kurzgesagt về hố đen và vụ nổ hạt vũ trụ", registry=reg)
    assert k["recommendedGenreProfile"] == "kurzgesagt-vector"
    assert k["stackId"] == "stack-4-kurzgesagt-multi-engine"

    p = recommend_stack_for_prompt("Làm clip ngụ ngôn cắt giấy OverSimplified châm biếm lạm phát", registry=reg)
    assert p["recommendedGenreProfile"] == "paper-cutout-puppet"

    v = recommend_stack_for_prompt("Phóng sự điều tra Vox với corkboard và hồ sơ PDF", registry=reg)
    assert v["recommendedGenreProfile"] == "vox-investigative"

    t = recommend_stack_for_prompt("Tech teardown Fireship kiến trúc hệ thống GPU và benchmark", registry=reg)
    assert t["recommendedGenreProfile"] == "tech-teardown"


def test_complexity_lane_switching_and_graceful_fallback():
    class _FakeBackend:
        def __init__(self, name: str, kinds: tuple[str, ...], avail: bool):
            self.name = name
            self.supported_shot_kinds = kinds
            self._avail = avail

        def is_available(self):
            return self._avail, "ok" if self._avail else "missing"

        def supports(self, kind, payload=None):
            return kind in self.supported_shot_kinds

        def revision_hash(self):
            return "rev"

        def render_shot(self, *args, **kwargs):
            return {"ok": True}

    reg = BackendRegistry()
    reg.register(_FakeBackend("native-vector", ("svg_puppet_stage", "kurz_vector_stage", "editorial_line_chart_stage", "cutting_mat_evidence_stage"), True))
    reg.register(_FakeBackend("open-bone", ("openbone_rig_stage",), True))
    reg.register(_FakeBackend("godot-4", ("godot_world_stage",), True))

    # v31 unified Skia Lane A handles lightweight particlePreset & nativeFastChart, while heavy physicsPreset / swarmCount>=200 promotes to Lane C Godot 4
    plan = plan_project_lanes(
        {
            "genreProfile": "kurzgesagt-vector",
            "shots": [
                {"shotId": "S1", "shotKind": "kurz_vector_stage", "payload": {"particlePreset": "explosion_burst"}},
                {"shotId": "S2", "shotKind": "svg_puppet_stage", "payload": {"rigMode": "ik-mesh"}},
                {"shotId": "S3", "shotKind": "kurz_vector_stage", "payload": {"physicsPreset": "coin_avalanche"}},
                {"shotId": "S4", "shotKind": "editorial_line_chart_stage", "payload": {"nativeFastChart": True}},
                {"shotId": "S5", "shotKind": "editorial_line_chart_stage", "payload": {}},
            ],
        },
        reg,
    )
    assert [s["lane"] for s in plan["shots"]] == ["native-vector", "open-bone", "godot-4", "native-vector", "remotion"]

    # Graceful fallback when Lane C unavailable and allowFallback=True
    reg_no_godot = BackendRegistry()
    reg_no_godot.register(_FakeBackend("native-vector", ("svg_puppet_stage", "kurz_vector_stage"), True))
    reg_no_godot.register(_FakeBackend("godot-4", ("godot_world_stage",), False))
    dec = resolve_shot_lane(
        {"shotId": "G1", "shotKind": "godot_world_stage", "payload": {"allowFallback": True}},
        reg_no_godot,
    )
    assert dec.lane == "native-vector" and dec.degraded_fallback is True


def test_real_svg_to_obone_compiler_and_unified_multi_style_batch(tmp_path):
    from engines.skia_unified_engine import (
        build_skia_job_spec,
        compile_svg_to_obone_file,
        probe_skia_compositor,
        render_skia_shots_batch,
    )

    probe = probe_skia_compositor()
    if not probe.get("ok"):
        pytest.skip(f"Skia unified compositor unavailable: {probe}")

    svg = ROOT / "assets" / "puppets" / "royal_tailor.svg"
    if not svg.is_file():
        pytest.skip("royal_tailor.svg not present")

    obone_file = tmp_path / "royal_tailor.obone"
    comp = compile_svg_to_obone_file(svg, obone_file)
    assert comp["ok"] is True
    assert obone_file.is_file() and obone_file.stat().st_size > 20_000
    assert comp["bones"] >= 12
    assert comp["ikConstraints"] == 2
    assert set(comp["animations"]) >= {"idle", "talk", "walk", "panic"}

    timeline = {
        "artDirection": {
            "paperSurface": "#F5EFE0",
            "accentPrimary": "#E5A823",
            "accentAlert": "#38D9F5",
        },
        "mediaPaths": {},
        "svgPaths": {"royal_tailor": str(svg)},
    }

    s1_out = tmp_path / "shot1_kurz_ik_chart.mp4"
    s2_out = tmp_path / "shot2_openbone_inprocess.mp4"
    s3_out = tmp_path / "shot3_cutting_mat_fast.mp4"

    shots = [
        (
            {
                "shotId": "MS01",
                "shotKind": "kurz_vector_stage",
                "durationSec": 1.0,
                "renderDurationSec": 1.0,
                "overlay": {"title": "UNIFIED SKIA MULTI-STYLE", "kicker": "KURZ + IK + CHART"},
                "captionWords": [
                    {"word": "Hệ", "relStartSec": 0.05, "relEndSec": 0.45},
                    {"word": "thống", "relStartSec": 0.46, "relEndSec": 0.90},
                ],
                "payload": {
                    "skyTopColor": "#070B1E",
                    "skyBottomColor": "#1B2852",
                    "planet": {"xPct": 76, "yPct": 28, "radiusPx": 115, "ringColor": "#38D9F5"},
                    "particlePreset": "explosion_burst",
                    "inlineChart": {
                        "title": "THROUGHPUT (FPS)",
                        "points": [{"label": "v29", "value": 18}, {"label": "v30", "value": 65}, {"label": "v31", "value": 190}],
                    },
                    "actors": [
                        {
                            "id": "tailor_ik",
                            "svgKey": "royal_tailor",
                            "xPct": 28,
                            "bottomPx": 95,
                            "heightPx": 460,
                            "kurzSpring": True,
                            "ikHands": {"right": {"x": 310, "y": 190}},
                            "poses": [{"atSec": 0.0, "pose": "point-accuse", "expression": "smug", "speaking": True}],
                        }
                    ],
                },
            },
            s1_out,
        ),
        (
            {
                "shotId": "MS02",
                "shotKind": "openbone_rig_stage",
                "durationSec": 1.0,
                "renderDurationSec": 1.0,
                "transitionIn": "film-burn-flash",
                "payload": {
                    "obonePath": str(obone_file),
                    "animation": "talk",
                    "emphasisText": {"text": "IN-PROCESS OPENBONE", "tone": "gold", "atSec": 0.1},
                },
            },
            s2_out,
        ),
        (
            {
                "shotId": "MS03",
                "shotKind": "cutting_mat_evidence_stage",
                "durationSec": 1.0,
                "renderDurationSec": 1.0,
                "payload": {
                    "nativeFastChart": True,
                    "title": "ENGINE BENCHMARK LEDGER",
                    "cards": [
                        {"label": "SKIA NATIVE", "value": "329 FPS", "note": "Zero Chromium cold-start"},
                        {"label": "OPENBONE IK", "value": "IN-PROCESS", "note": "Shared 2D Canvas"},
                    ],
                },
            },
            s3_out,
        ),
    ]

    jobs = [
        build_skia_job_spec(sh, timeline, out, fps=15, width=640, height=360, draft=True)
        for sh, out in shots
    ]
    results = render_skia_shots_batch(jobs)
    assert len(results) == 3
    assert all(r["ok"] is True for r in results)
    assert results[1]["openboneActors"] == 1
    for _, mp4 in shots:
        assert mp4.is_file() and mp4.stat().st_size > 8_000
