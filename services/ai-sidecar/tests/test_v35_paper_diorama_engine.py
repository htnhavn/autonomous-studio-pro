"""v35.0 Tests: Pure-SVG Tactile Paper-Cutout Diorama Engine, Borderless Contract Validator & Live Render."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from engines.lane_router import recommend_stack_for_prompt
from engines.skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch
from studio_quality_gates import validate_creative_animation_budget
from validate_paper_svg import validate_paper_svg


SAMPLE_DIORAMA_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080"
  data-diorama-id="test_diorama" data-contract="paper-diorama-svg.v1" data-color-script="gilded_institution">
  <defs>
    <linearGradient id="gSky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#16243D"/><stop offset="100%" stop-color="#3E587D"/></linearGradient>
    <linearGradient id="gGold" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#F6D88C"/><stop offset="100%" stop-color="#C8963E"/></linearGradient>
    <linearGradient id="gStone" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#F4ECE0"/><stop offset="100%" stop-color="#C9B99F"/></linearGradient>
  </defs>
  <g id="layer-sky" data-depth="0.0">
    <rect x="0" y="0" width="1920" height="1080" fill="url(#gSky)"/>
    <circle cx="960" cy="420" r="240" fill="url(#gGold)" opacity="0.22"/>
    <circle cx="960" cy="420" r="160" fill="url(#gGold)" opacity="0.32"/>
  </g>
  <g id="layer-far" data-depth="0.25">
    <path d="M0,780 Q480,620 960,720 T1920,680 L1920,1080 L0,1080 Z" fill="#233758"/>
    <path d="M0,840 Q600,720 1200,810 T1920,760 L1920,1080 L0,1080 Z" fill="#1B2B47"/>
  </g>
  <g id="layer-mid" data-depth="0.55">
    <polygon points="480,260 960,120 1440,260" fill="url(#gStone)"/>
    <rect x="520" y="260" width="880" height="44" fill="#DFD2BD"/>
    <rect x="580" y="304" width="76" height="460" rx="8" fill="url(#gStone)"/>
    <rect x="760" y="304" width="76" height="460" rx="8" fill="url(#gStone)"/>
    <rect x="1084" y="304" width="76" height="460" rx="8" fill="url(#gStone)"/>
    <rect x="1264" y="304" width="76" height="460" rx="8" fill="url(#gStone)"/>
    <rect x="460" y="764" width="1000" height="42" rx="6" fill="#DFD2BD"/>
    <rect x="420" y="806" width="1080" height="48" rx="6" fill="#C9B99F"/>
  </g>
  <g id="layer-prop-coin" data-depth="0.82" data-anim="bob" data-pivot="1320,420">
    <circle cx="1320" cy="420" r="88" fill="url(#gGold)"/>
    <circle cx="1320" cy="420" r="68" fill="#E9B949"/>
    <circle cx="1320" cy="420" r="52" fill="#F6D88C" opacity="0.45"/>
  </g>
  <g id="layer-foreground" data-depth="1.35">
    <rect x="0" y="840" width="1920" height="240" fill="#182233"/>
    <rect x="0" y="832" width="1920" height="24" fill="url(#gGold)"/>
    <path d="M0,0 L180,0 L120,1080 L0,1080 Z" fill="#101828" opacity="0.85"/>
    <path d="M1740,0 L1920,0 L1920,1080 L1800,1080 Z" fill="#101828" opacity="0.85"/>
  </g>
</svg>'''

SAMPLE_ACTOR_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 520"
  data-actor-id="test_bird" data-contract="paper-cutout-actor.v1" data-archetype="paper-bird" data-lid-color="#38A3C7">
  <defs>
    <linearGradient id="bBody" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#207291"/><stop offset="100%" stop-color="#38A3C7"/></linearGradient>
    <linearGradient id="bBelly" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#D8F3FC"/><stop offset="100%" stop-color="#9BD9EE"/></linearGradient>
  </defs>
  <g id="actor-body">
    <path d="M120,340 Q80,320 68,360 Q92,380 130,375 Z" fill="#1B5E78"/>
    <path d="M200,130 C275,130 302,210 296,315 C290,395 250,425 200,425 C135,425 104,385 108,305 C112,205 140,130 200,130 Z" fill="url(#bBody)"/>
    <ellipse cx="222" cy="330" rx="52" ry="70" fill="url(#bBelly)"/>
    <rect x="172" y="420" width="12" height="72" rx="6" fill="#F4A261"/>
    <rect x="218" y="420" width="12" height="72" rx="6" fill="#E08B49"/>
  </g>
  <g id="actor-head">
    <path d="M185,136 Q165,92 198,108 Q218,86 224,136 Z" fill="#38A3C7"/>
    <path d="M282,214 Q342,224 334,244 L276,242 Z" fill="#F4A261"/>
    <path d="M276,242 L322,246 Q300,264 274,254 Z" fill="#D97B3A"/>
  </g>
  <g id="expr-neutral"><circle cx="242" cy="212" r="20" fill="#FFFFFF"/><circle cx="247" cy="212" r="10" fill="#141B29"/></g>
  <g id="expr-explaining" display="none"><circle cx="242" cy="212" r="21" fill="#FFFFFF"/><circle cx="248" cy="212" r="10" fill="#141B29"/></g>
  <g id="expr-skeptic" display="none"><circle cx="242" cy="212" r="20" fill="#FFFFFF"/><circle cx="248" cy="214" r="9" fill="#141B29"/><rect x="220" y="190" width="44" height="19" fill="#38A3C7"/></g>
  <g id="expr-worried" display="none"><circle cx="242" cy="212" r="20" fill="#FFFFFF"/><circle cx="246" cy="215" r="8" fill="#141B29"/><path d="M220,192 L262,202" stroke="#182233" stroke-width="1.8"/></g>
  <g id="expr-smug" display="none"><circle cx="242" cy="212" r="20" fill="#FFFFFF"/><circle cx="248" cy="214" r="9" fill="#141B29"/><rect x="220" y="190" width="44" height="18" fill="#38A3C7"/></g>
  <g id="expr-shock" display="none"><circle cx="242" cy="212" r="24" fill="#FFFFFF"/><circle cx="245" cy="212" r="6" fill="#141B29"/></g>
  <g id="expr-despair" display="none"><circle cx="242" cy="212" r="20" fill="#FFFFFF"/><circle cx="246" cy="218" r="8" fill="#141B29"/><rect x="220" y="190" width="44" height="22" fill="#38A3C7"/></g>
  <g id="mouth-talk" display="none"><path d="M278,242 L332,256 Q304,274 274,256 Z" fill="#4B1622"/></g>
  <g id="pose-poise"><path d="M166,272 C210,278 228,325 198,364 C166,372 136,330 166,272 Z" fill="#207291"/></g>
  <g id="pose-present" display="none"><path d="M174,276 C224,244 276,256 286,288 C258,314 198,314 174,276 Z" fill="#207291"/></g>
  <g id="pose-think" display="none"><path d="M172,276 C214,264 236,232 252,256 C238,296 196,312 172,276 Z" fill="#207291"/></g>
  <g id="pose-despair" display="none"><path d="M168,280 C196,210 232,188 250,214 C236,258 194,302 168,280 Z" fill="#207291"/></g>
</svg>'''


def test_v35_paper_svg_validator_rejects_goanimate_black_outlines(tmp_path):
    bad_svg = tmp_path / "goanimate_bad.svg"
    bad_svg.write_text(
        SAMPLE_DIORAMA_SVG.replace('fill="#DFD2BD"', 'fill="#DFD2BD" stroke="#141416" stroke-width="4.5"'),
        encoding="utf-8",
    )
    bad_rep = validate_paper_svg(bad_svg)
    assert bad_rep["ok"] is False
    assert "GATE_BORDERLESS_CRAFT" in " ".join(bad_rep["errors"])

    good_d = tmp_path / "good_diorama.svg"
    good_d.write_text(SAMPLE_DIORAMA_SVG, encoding="utf-8")
    good_a = tmp_path / "good_actor.svg"
    good_a.write_text(SAMPLE_ACTOR_SVG, encoding="utf-8")
    assert validate_paper_svg(good_d)["ok"] is True
    assert validate_paper_svg(good_a)["ok"] is True


def test_v35_router_gate_and_live_paper_diorama_render(tmp_path):
    rec = recommend_stack_for_prompt("Hoạt hình Kurzgesagt cắt giấy về khủng hoảng ngân hàng")
    assert rec["schemaVersion"] == "35.0.0"
    assert rec["defaultShotMix"][0] == "paper_diorama_stage"
    assert "openbone_rig_stage" not in rec["defaultShotMix"]
    assert "creativeDirectionContractV35" in rec

    probe = probe_skia_compositor()
    assert probe["ok"] is True and probe["paperDioramaV35"] is True

    d_path = tmp_path / "bank_diorama.svg"
    a_path = tmp_path / "bird_actor.svg"
    d_path.write_text(SAMPLE_DIORAMA_SVG, encoding="utf-8")
    a_path.write_text(SAMPLE_ACTOR_SVG, encoding="utf-8")

    # Verify v35 gate rejects legacy openbone_rig_stage and accepts clean paper_diorama_stage
    bad_proj = {
        "schemaVersion": "35.0.0",
        "genreProfile": "kurzgesagt-vector",
        "shotSpecs": [
            {"shotId": "S01", "shotKind": "paper_diorama_stage", "payload": {"dioramaSvg": str(d_path), "colorScript": "gilded_institution"}},
            {"shotId": "S02", "shotKind": "openbone_rig_stage", "payload": {}},
        ],
    }
    assert validate_creative_animation_budget(bad_proj)["ok"] is False

    good_proj = {
        "schemaVersion": "35.0.0",
        "genreProfile": "kurzgesagt-vector",
        "shotSpecs": [
            {"shotId": "S01", "shotKind": "paper_diorama_stage", "payload": {"dioramaSvg": str(d_path), "colorScript": "gilded_institution", "actors": [{"id": "b1", "actorSvg": str(a_path)}]}},
            {"shotId": "S02", "shotKind": "paper_diorama_stage", "payload": {"dioramaSvg": str(d_path), "colorScript": "abyssal_ice"}},
            {"shotId": "S03", "shotKind": "paper_diorama_stage", "payload": {"dioramaSvg": str(d_path), "colorScript": "noir_spotlight"}},
        ],
    }
    good_gate = validate_creative_animation_budget(good_proj)
    assert good_gate["ok"] is True, f"v35 gate failed: {good_gate['errors']}"

    # Live Skia render of paper_diorama_stage (2.5D parallax + borderless actor + foreground occlusion + cotton paper grain!)
    timeline = {"artDirection": {"accentPrimary": "#E9B949"}, "svgPaths": {"bank_diorama": str(d_path), "bird_actor": str(a_path)}, "mediaPaths": {}}
    shot = {
        "shotId": "P01",
        "shotKind": "paper_diorama_stage",
        "durationSec": 1.6,
        "payload": {
            "dioramaKey": "bank_diorama",
            "colorScript": "gilded_institution",
            "cameraMove": "slow-push",
            "lighting": "sunbeams",
            "callout": {"label": "TỔNG TÀI SẢN", "value": "$209B", "xPct": 74, "yPct": 28, "atSec": 0.2},
            "actors": [
                {
                    "id": "b1", "svgKey": "bird_actor", "xPct": 34, "bottomPx": 115, "heightPx": 460, "speaking": True,
                    "poses": [
                        {"atSec": 0.0, "pose": "pose-poise", "expression": "explaining"},
                        {"atSec": 0.8, "pose": "pose-present", "expression": "skeptic"},
                    ],
                }
            ],
        },
    }
    mp4 = tmp_path / "P01.mp4"
    job = build_skia_job_spec(shot, timeline, mp4, fps=15, width=640, height=360, draft=True)
    res = render_skia_shots_batch([job])
    assert isinstance(res, list) and len(res) == 1
    assert mp4.is_file() and mp4.stat().st_size > 8000
