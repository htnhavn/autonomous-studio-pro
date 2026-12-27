"""Deterministic Unit Tests for Autonomous Studio Framework v13.0 (Editorial Brain, OCR Gate, Edit Critic, 3D Globe & 6-Stem Audio)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from chapter_audio_engine import apply_pronunciation_lexicon
from core.editorial import validate_fact_ledger, validate_narrative_beats
from core.media_sourcing.visual_gatekeeper import screen_asset_candidate
from core.subtitle_engine import (
    extract_text_echo_ratio,
    generate_srt_from_words,
    generate_vtt_from_words,
    write_subtitle_sidecars,
)
from studio_quality_gates import (
    ALLOWED_V7_RENDERERS,
    V7_FRAMEWORK_SHOT_KINDS,
    run_v13_edit_critic,
)


def test_fact_ledger_blocks_unverified_climax_causality():
    proj = {
        "script": {"lines": [{"id": "L1", "text": "One typo froze 870 million dollars."}]},
        "factLedger": [
            {
                "id": "C1",
                "claim": "The typo froze $870 million",
                "causalLinkVerified": False,
                "isClimax": True,
                "sourceUrl": "https://example.com/reuters",
            }
        ],
    }
    res = validate_fact_ledger(proj, strict=True)
    assert not res["ok"]
    assert any("GATE_FACT_CAUSALITY" in e for e in res["errors"])


def test_fact_ledger_blocks_undated_still_missing_and_forbidden_phrases():
    proj = {
        "script": {"lines": [{"id": "L1", "text": "Yet eighty-one million is still missing to this day."}]},
        "factLedger": [
            {
                "id": "C1",
                "claim": "$66.4M remains unrecovered as of 2026",
                "causalLinkVerified": True,
                "sourceUrl": "https://www.bb.org.bd/pub/annual/auditfirpt/auditfinreport2026.pdf",
                "forbiddenPhrases": ["eighty-one million is still missing"],
            }
        ],
    }
    res = validate_fact_ledger(proj, strict=True)
    assert not res["ok"]
    assert any("GATE_FACT_DEBUNKED_PHRASE" in e for e in res["errors"])
    assert any("GATE_FACT_UNDATED_PRESENT" in e for e in res["errors"])


def test_fact_ledger_passes_complete_verified_ledger():
    proj = {
        "script": {"lines": [{"id": "L1", "text": "Around 66 million dollars remains unrecovered today."}]},
        "factLedger": [
            {
                "id": "C1",
                "claim": "Bangladesh Bank recovered $14.6M from Philippines, leaving ~$66.4M unrecovered",
                "causalLinkVerified": True,
                "evidenceTier": "verified",
                "asOfDate": "2026-06",
                "sourceUrl": "https://www.bb.org.bd/pub/annual/auditfirpt/auditfinreport2026.pdf",
            }
        ],
    }
    res = validate_fact_ledger(proj, strict=True)
    assert res["ok"], res["errors"]
    assert res["verifiedClaims"] == 1


def test_narrative_director_flags_checklist_spoiler_and_missing_human_anchor():
    proj = {
        "script": {"lines": [{"id": "L1", "text": "Imagine waking up to a heist. Their three-step plan was smart."}]},
        "narrativeBeats": [
            {"id": "B1", "role": "CONTEXT", "newInformation": "Background"},
        ],
    }
    res = validate_narrative_beats(proj, strict=True)
    assert not res["ok"]
    assert any("GATE_CLICHE_HOOK" in e for e in res["errors"])
    assert any("GATE_CHECKLIST_SPOILER" in e for e in res["errors"])
    assert any("GATE_HOOK_ANOMALY" in e for e in res["errors"])
    assert any("GATE_NO_HUMAN_ANCHOR" in e for e in res["errors"])


def test_narrative_director_passes_anomaly_human_callback_arc():
    proj = {
        "script": {"lines": [{"id": "L1", "text": "On Friday morning in Dhaka, Zubair Bin Huda stared at an empty printer tray."}]},
        "narrativeBeats": [
            {"id": "B1", "role": "ANOMALY", "newInformation": "Empty SWIFT receipt printer tray", "humanAnchor": "Zubair Bin Huda", "callbackObject": "printer_tray"},
            {"id": "B2", "role": "DISCOVERY", "newInformation": "Dhaka weekend overlaps NY Fed working day"},
            {"id": "B3", "role": "CALLBACK", "newInformation": "Silent printer never sounded the alarm", "callbackObject": "printer_tray"},
        ],
    }
    res = validate_narrative_beats(proj, strict=True)
    assert res["ok"], res["errors"]
    assert res["hasHumanAnchor"] is True
    assert res["hasCallback"] is True


def test_narrative_director_blocks_cramming_multiple_chapters_into_2min_sample():
    proj = {
        "script": {
            "lines": [
                {"id": "L1", "text": "Wait until Part Three to unlock the ending."},
                {"id": "L2", "text": "Part One: The setup. Part Two: The escape. Part Three: The reveal."},
            ]
        },
        "shotSpecs": [
            {"shotId": "S1", "shotKind": "mystery_tease_stage", "payload": {"mode": "silhouette-tease", "unlockTag": "STAY FOR PART 3 TO UNLOCK"}},
            {"shotId": "S2", "shotKind": "mystery_tease_stage", "payload": {"mode": "chapter-stinger"}},
            {"shotId": "S3", "shotKind": "mystery_tease_stage", "payload": {"mode": "chapter-stinger"}},
        ],
        "narrativeBeats": [
            {"id": "B1", "role": "ANOMALY", "newInformation": "Printer silent", "humanAnchor": "Zubair Bin Huda"},
            {"id": "B2", "role": "CLIFFHANGER", "newInformation": "Wires flee to Manila"},
        ],
    }
    res = validate_narrative_beats(proj, strict=True)
    assert not res["ok"]
    assert any("GATE_CHAPTER_PROPORTION" in e for e in res["errors"])
    assert any("GATE_CHEAP_AI_GIMMICK" in e for e in res["errors"])


def test_subtitle_engine_generates_clean_srt_and_vtt_sidecars(tmp_path: Path):
    words = [
        {"word": "On", "startSec": 0.2, "endSec": 0.35},
        {"word": "Friday", "startSec": 0.36, "endSec": 0.70},
        {"word": "morning,", "startSec": 0.72, "endSec": 1.10},
        {"word": "the", "startSec": 1.12, "endSec": 1.25},
        {"word": "printer", "startSec": 1.26, "endSec": 1.68},
        {"word": "tray", "startSec": 1.70, "endSec": 1.95},
        {"word": "was", "startSec": 1.96, "endSec": 2.15},
        {"word": "empty.", "startSec": 2.16, "endSec": 2.60},
        {"word": "Millions", "startSec": 3.30, "endSec": 3.75},
        {"word": "had", "startSec": 3.76, "endSec": 3.92},
        {"word": "already", "startSec": 3.94, "endSec": 4.30},
        {"word": "left.", "startSec": 4.32, "endSec": 4.70},
    ]
    srt = generate_srt_from_words(words)
    vtt = generate_vtt_from_words(words)
    assert "00:00:00,200 --> 00:00:02,600" in srt
    assert "empty." in srt and "Millions had already left." in srt
    assert vtt.startswith("WEBVTT")

    out = write_subtitle_sidecars({"allWords": words}, tmp_path, "demo_ep")
    assert Path(out["srtPath"]).exists()
    assert Path(out["vttPath"]).exists()


def test_text_echo_vo_ratio_catches_verbatim_duplication():
    vo = "Eighty-one million dollars slipped past New York and vanished straight into Manila casinos."
    echo_heavy = "Eighty-one million dollars slipped past New York and vanished into Manila casinos."
    distilled = "$81M • 4 WIRES • PHILIPPINES"
    assert extract_text_echo_ratio(echo_heavy, vo) >= 0.85
    assert extract_text_echo_ratio(distilled, vo) < 0.35


def test_ocr_gate_rejects_lisboa_location_mismatch_and_aapl_stock_ticker(tmp_path: Path):
    dummy = tmp_path / "frame.jpg"
    dummy.write_bytes(b"fake")

    res_macau = screen_asset_candidate(
        dummy,
        location_lock="Manila",
        ocr_lines_override=["GRAND LISBOA", "CASINO", "MACAU"],
    )
    assert not res_macau["ok"]
    assert any("OCR_LOCATION_MISMATCH" in v for v in res_macau["violations"])

    res_stock = screen_asset_candidate(
        dummy,
        block_stock_tickers=True,
        ocr_lines_override=["AAPL", "P/E Ratio 28.4", "EBITDA Margin (%)"],
    )
    assert not res_stock["ok"]
    assert any("OCR_OFF_CONTEXT_TICKER" in v for v in res_stock["violations"])

    res_clean = screen_asset_candidate(
        dummy,
        location_lock="Manila",
        block_stock_tickers=True,
        ocr_lines_override=["SOLAIRE RESORT", "MANILA BAY"],
    )
    assert res_clean["ok"]


def test_edit_critic_catches_v12_structural_flaws():
    project = {
        "mediaAssets": {"printer": "printer.jpg", "city": "city.jpg"},
        "script": {"lines": [{"id": "L1", "text": "Eighty-one million dollars slipped past New York and vanished into Manila casinos."}]},
        "factLedger": [],
        "narrativeBeats": [],
    }
    radio_cut = {
        "totalDurationSec": 80.0,
        "allWords": [
            {"word": w, "startSec": 38.0 + i * 0.3, "endSec": 38.25 + i * 0.3}
            for i, w in enumerate("Eighty-one million dollars slipped past New York and vanished into Manila casinos.".split())
        ],
    }
    timeline = {
        "totalDurationSec": 80.0,
        "shots": [
            {
                "shotId": "S1",
                "shotKind": "kinetic_beat_montage",
                "startSec": 0.0,
                "endSec": 10.0,
                "payload": {
                    "beats": [
                        {"startSec": 0.0, "endSec": 3.0, "mediaKey": "printer", "headline": "PRINTER"},
                        {"startSec": 3.0, "endSec": 3.45, "mediaKey": "city", "headline": "NO GUNS."},
                    ]
                },
            },
            {
                "shotId": "S2",
                "shotKind": "corkboard_canvas_stage",
                "startSec": 10.0,
                "endSec": 37.0,
                "payload": {
                    "items": [{"id": "c1", "mediaKey": "printer", "appearAtSec": 1.0, "noteText": "Strike on Thursday night"}]
                },
            },
            {
                "shotId": "S3",
                "shotKind": "kinetic_beat_montage",
                "startSec": 37.0,
                "endSec": 44.0,
                "payload": {
                    "beats": [
                        {
                            "startSec": 0.0,
                            "endSec": 7.0,
                            "mediaKey": "city",
                            "textMode": "floating-headline-rack",
                            "headline": "Eighty-one million dollars slipped past New York and vanished into Manila casinos.",
                        }
                    ]
                },
            },
            {
                "shotId": "S4",
                "shotKind": "animated_map_stage",
                "startSec": 44.0,
                "endSec": 52.0,
                "payload": {"transitionFx": "torn-paper-rip"},
            },
            {
                "shotId": "S5",
                "shotKind": "kinetic_beat_montage",
                "startSec": 52.0,
                "endSec": 80.0,
                "payload": {
                    "beats": [
                        {"startSec": 0.0, "endSec": 9.0, "mediaKey": "city", "textMode": "giant-backdrop-word", "headline": "$870M"},
                        {"startSec": 9.0, "endSec": 18.0, "mediaKey": "city", "textMode": "giant-backdrop-word", "headline": "$81M"},
                        {"startSec": 18.0, "endSec": 28.0, "mediaKey": "city", "textMode": "giant-backdrop-word", "headline": "TYPO"},
                    ]
                },
            },
        ],
    }
    res = run_v13_edit_critic(project, timeline, radio_cut, strict=False)
    all_findings = res["errors"] + res["warnings"]
    assert any("GATE_MIN_BEAT_LEGIBILITY" in m for m in all_findings)
    assert any("GATE_SINGLE_STAGE_FATIGUE" in m for m in all_findings)
    assert any("GATE_ASSET_REUSE_WINDOW" in m for m in all_findings)
    assert any("GATE_TRANSITION_CONTINUITY" in m for m in all_findings)
    assert any("GATE_TEXT_ECHO_VO" in m for m in all_findings)
    assert any("GATE_FINALE_TRIPLE_TITLECARD" in m for m in all_findings)


def test_pronunciation_lexicon_maps_dhaka_and_restores_canonical_subtitle():
    spoken, rev = apply_pronunciation_lexicon("On Friday morning in Dhaka, Zubair Bin Huda checked the tray.")
    assert "Dah-kah" in spoken
    assert "Zoo-bair" in spoken
    assert rev["dah-kah"] == "Dhaka"
    assert rev["zoo-bair"] == "Zubair"


def test_v13_shot_kinds_and_renderer_accepted():
    assert "remotion-v13" in ALLOWED_V7_RENDERERS
    assert "flow_ledger_stage" in V7_FRAMEWORK_SHOT_KINDS
    assert "document_proof_stage" in V7_FRAMEWORK_SHOT_KINDS
    assert "animated_map_stage" in V7_FRAMEWORK_SHOT_KINDS


def test_3d_globe_and_v13_stages_wired_in_remotion():
    map_src = (ROOT / "packages/video-v5/src/framework/AnimatedMapStage.tsx").read_text(encoding="utf-8")
    comp_src = (ROOT / "packages/video-v5/src/framework/FrameworkShotComposition.tsx").read_text(encoding="utf-8")
    living_src = (ROOT / "packages/video-v5/src/framework/LivingCanvasPrimitives.tsx").read_text(encoding="utf-8")
    assert "geoOrthographic" in map_src
    assert "highlightedCountries" in map_src
    assert "cameraStops" in map_src
    assert "FlowLedgerStage" in comp_src
    assert "DocumentProofStage" in comp_src
    assert "MysteryTeaseStage" in comp_src
    assert "KineticCaptionOverlay" in comp_src
    assert "LivingSignalCord" in living_src
    assert "LiveGlowFrame" in living_src
    assert "TornPaperCard" in living_src
    assert "mystery_tease_stage" in V7_FRAMEWORK_SHOT_KINDS
    assert "remotion-v14" in ALLOWED_V7_RENDERERS
