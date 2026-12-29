"""Unit tests for v29.0 Rigged Vector SVG Puppet Engine (`svg-puppet-rig.v1`, `svg_puppet_stage`)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts.preview_svg_puppet import validate_svg_puppet
from scripts.studio_framework_cli import _hydrate_all_assets
from scripts.studio_quality_gates import validate_timeline_pre_render


def test_helium_royal_tailor_svg_passes_contract() -> None:
    svg_path = ROOT / "assets" / "puppets" / "royal_tailor.svg"
    assert svg_path.is_file(), "Helium flagship SVG puppet must exist in assets/puppets/"
    res = validate_svg_puppet(svg_path)
    assert res["ok"] is True, f"Contract validation failed: {res['errors']}"
    assert res["errors"] == []
    for required_pivot in (
        "puppet-root",
        "leg-l",
        "shin-l",
        "leg-r",
        "shin-r",
        "upper-body",
        "head",
        "arm-l",
        "forearm-l",
        "arm-r",
        "forearm-r",
    ):
        assert required_pivot in res["pivots"]


def test_validate_svg_puppet_rejects_broken_rig(tmp_path: Path) -> None:
    bad_svg = tmp_path / "broken.svg"
    bad_svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 520">
          <g id="puppet-root" data-pivot="200,485">
            <g id="upper-body" data-pivot="200,308">
              <image href="raster_cheat.png" />
              <g id="torso"></g>
            </g>
            <g id="leg-l" data-pivot="180,308"></g>
          </g>
        </svg>""",
        encoding="utf-8",
    )
    res = validate_svg_puppet(bad_svg)
    assert res["ok"] is False
    joined = " | ".join(res["errors"])
    assert "FORBIDDEN_ELEMENT: <image>" in joined
    assert "BAD_Z_ORDER" in joined
    assert "MISSING_GROUP" in joined


def test_cli_auto_hydrates_svg_puppet_from_library(tmp_path: Path) -> None:
    project = {
        "media": {},
        "shotSpecs": [
            {
                "shotId": "S01",
                "shotKind": "svg_puppet_stage",
                "payload": {
                    "actors": [
                        {
                            "id": "tailor",
                            "svgKey": "royal_tailor",
                            "poses": [{"atSec": 0.0, "pose": "point-accuse", "expression": "smug"}],
                        }
                    ]
                },
            }
        ],
    }
    _, svg_paths, _, _ = _hydrate_all_assets(project, tmp_path)
    assert "royal_tailor" in svg_paths
    assert Path(svg_paths["royal_tailor"]).name == "royal_tailor.svg"


def test_v29_quality_gate_accepts_valid_svg_puppet_timeline_and_rejects_bad(tmp_path: Path) -> None:
    tailor_svg = ROOT / "assets" / "puppets" / "royal_tailor.svg"
    bg_paths = {}
    for k in ("bg1", "bg2", "bg3", "bg4"):
        fp = tmp_path / f"{k}.jpg"
        fp.write_bytes(b"JPG")
        bg_paths[k] = str(fp)

    def _make_timeline(svg_map: dict[str, str]) -> dict:
        shots = [
            {
                "shotId": "S01",
                "shotKind": "svg_puppet_stage",
                "renderer": "remotion-v29",
                "startSec": 0.0,
                "endSec": 8.0,
                "durationSec": 8.0,
                "transitionIn": "cut",
                "transitionDurSec": 0.0,
                "payload": {
                    "backdropImageKey": "bg1",
                    "emphasisText": {"text": "THE INVISIBLE SUIT", "atSec": 0.2},
                    "actors": [
                        {
                            "id": "tailor",
                            "svgKey": "royal_tailor",
                            "poses": [
                                {"atSec": 0.0, "pose": "point-accuse", "expression": "smug", "speaking": True},
                                {"atSec": 3.5, "pose": "brag-arms-wide", "expression": "calm", "speaking": True},
                            ],
                        }
                    ],
                },
            },
            {
                "shotId": "S02",
                "shotKind": "svg_puppet_stage",
                "renderer": "remotion-v29",
                "startSec": 8.0,
                "endSec": 16.0,
                "durationSec": 8.0,
                "transitionIn": "dissolve",
                "transitionDurSec": 0.3,
                "payload": {
                    "backdropImageKey": "bg2",
                    "actors": [
                        {
                            "id": "tailor",
                            "svgKey": "royal_tailor",
                            "poses": [
                                {"atSec": 0.0, "pose": "panic-hands-up", "expression": "shock", "speaking": True},
                                {"atSec": 4.0, "pose": "walk-stride", "expression": "angry", "speaking": True},
                            ],
                        }
                    ],
                },
            },
            {
                "shotId": "S03",
                "shotKind": "svg_puppet_stage",
                "renderer": "remotion-v29",
                "startSec": 16.0,
                "endSec": 24.0,
                "durationSec": 8.0,
                "transitionIn": "wipeleft",
                "transitionDurSec": 0.3,
                "payload": {
                    "backdropImageKey": "bg3",
                    "actors": [
                        {
                            "id": "tailor",
                            "svgKey": "royal_tailor",
                            "poses": [
                                {"atSec": 0.0, "pose": "shrug-sarcastic", "expression": "smug", "speaking": True},
                            ],
                        }
                    ],
                },
            },
            {
                "shotId": "S04",
                "shotKind": "cutting_mat_evidence_stage",
                "renderer": "remotion-v29",
                "startSec": 24.0,
                "endSec": 34.0,
                "durationSec": 10.0,
                "transitionIn": "fade",
                "transitionDurSec": 0.3,
                "payload": {
                    "title": "THE S-1 REALITY",
                    "backdropImageKey": "bg4",
                    "clippings": [{"outlet": "SEC", "headline": "$1.9B LOSS"}],
                },
            },
            {
                "shotId": "S05",
                "shotKind": "editorial_line_chart_stage",
                "renderer": "remotion-v29",
                "startSec": 34.0,
                "endSec": 42.0,
                "durationSec": 8.0,
                "transitionIn": "slideright",
                "transitionDurSec": 0.3,
                "payload": {
                    "title": "VALUATION COLLAPSE",
                    "series": [{"label": "WeWork", "points": [47, 8, 0.2]}],
                },
            },
            {
                "shotId": "S06",
                "shotKind": "svg_puppet_stage",
                "renderer": "remotion-v29",
                "startSec": 42.0,
                "endSec": 50.0,
                "durationSec": 8.0,
                "transitionIn": "dissolve",
                "transitionDurSec": 0.3,
                "payload": {
                    "backdropImageKey": "bg1",
                    "actors": [
                        {
                            "id": "tailor",
                            "svgKey": "royal_tailor",
                            "poses": [
                                {"atSec": 0.0, "pose": "bow-smug", "expression": "calm", "speaking": True},
                            ],
                        }
                    ],
                },
            },
        ]
        return {
            "schemaVersion": "29.0.0",
            "genreProfile": "paper-cutout-puppet",
            "mediaPaths": bg_paths,
            "svgPaths": svg_map,
            "totalDurationSec": 50.0,
            "shots": shots,
        }

    ok_res = validate_timeline_pre_render(_make_timeline({"royal_tailor": str(tailor_svg)}))
    assert ok_res["ok"] is True, f"Expected valid v29 timeline to pass, got: {ok_res['errors']}"

    bad_res = validate_timeline_pre_render(_make_timeline({}))
    assert bad_res["ok"] is False
    assert any("GATE_V29_SVG_PUPPET_CONTRACT" in e for e in bad_res["errors"])
