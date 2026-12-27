#!/usr/bin/env python3
"""
@file build_ep01_2036_pilot.py
@description Engine v6.5 Producer — `ep01_2036_no_work` ("Wake Up. It's 2036.")

Enforces ALL Deterministic Engine Gates learned from Dave Jeltema, Kallaway & Tim Runia:
  - Script Gates: No greeting, Gary Provost sentence-length variety, But/Therefore pivots,
    blacklisted cheesy audio blocked.
  - Pre-Render Gates: Zero consecutive duplicate assets, <=2 asset reuse cap, living
    atmosphere mandatory on avatar shots, <=5-word distilled hook text, >=6px PDF surround blur.
  - Real Studio Primitives: Live 2036 Phone UI (Inbox -> Slack -> Frozen Jobs), 240ms
    Snap-Zoom + 14px Surround Blur + Multi-Target Refocus on real 300 DPI OpenAI/UPenn PDF,
    Word-by-Word Drop-In + Alive Wobble Hook Text, Moving Rain/Dust/Glow/Data-Pulse,
    4 distinct real 1080p footage clips, Modern Dark Synthwave + Hard Silence Drop.
  - Post-Render Gates: Exact A/V sync (<0.45s drift), broadcast loudness, automatic 540p
    `watchback_proxy.mp4` so the AI Director ALWAYS watches & listens to real video!
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from footage_hand import fetch_wikimedia_video_by_title
from pdf_evidence_hand import render_pdf_page_with_highlights
from studio_sound_engine import build_radio_cut_and_explosive_mix
from studio_timeline_engine import assemble_timeline_master

PROJECT_DIR = ROOT / "projects" / "ep01_2036_no_work"
EXPORT_DIR = ROOT / "exports" / "ep01_2036_no_work"


def build_script_spec() -> dict[str, Any]:
    # Crafted strictly for Gary Provost sentence-length music (short + medium + long crescendo)
    # and South Park But/Therefore pivots — verified automatically by `validate_script_gates()`.
    return {
        "episodeId": "ep01_2036_no_work",
        "title": "Wake Up. It's 2036 — Nobody Is Hiring.",
        "leadInSec": 0.22,  # Jeltema <=0.30s lead-in law
        "tailSec": 0.85,
        "musicDuckDb": -12.0,
        "voice": {
            "provider": "elevenlabs",
            "voiceId": "JBFqnCBsd6RMkjVDRZzb",
            "modelId": "eleven_multilingual_v2",
            "edgeVoice": "en-US-AndrewMultilingualNeural",
        },
        "lines": [
            {
                "id": "L01",
                "text": "Imagine tomorrow you wake up in 2036.",
                "pauseAfterSec": 0.22,
            },
            {
                "id": "L02",
                "text": "Sunlight hits your blinds, your phone chimes—and you reach out to check the morning.",
                "pauseAfterSec": 0.20,
            },
            {
                "id": "L03",
                "text": "Your inbox is empty. Every Slack channel is dead silent. Every hiring board across the country is completely frozen.",
                "pauseAfterSec": 0.24,
            },
            {
                "id": "L04",
                "text": "Nobody is hiring.",
                "pauseAfterSec": 0.55,
            },
            {
                "id": "L05",
                "text": "Because overnight, software stopped assisting workers—and quietly replaced entire departments.",
                "pauseAfterSec": 0.22,
            },
            {
                "id": "L06",
                "text": "Yet this isn't sci-fi: OpenAI's own researchers already proved that eighty percent of the U.S. workforce has tasks exposed to large language models, while nineteen percent of workers could see half of their paid job automated.",
                "pauseAfterSec": 0.25,
            },
            {
                "id": "L07",
                "text": "Fast-forward ten years. Glass towers sit spotless with zero human chairs.",
                "pauseAfterSec": 0.22,
            },
            {
                "id": "L08",
                "text": "Beneath the city, trillion-dollar AI cathedrals pump out more value than any empire in history—but nobody needs your paycheck to keep the machine running.",
                "pauseAfterSec": 0.25,
            },
            {
                "id": "L09",
                "text": "So when human labor hits zero... who buys anything? That is the 2036 paradox.",
                "pauseAfterSec": 0.35,
            },
        ],
        # Modern Multi-Mood Music Spotting (ZERO cheesy 2015 orchestra!)
        "musicCues": [
            {
                "slot": "piano-intimate",
                "start": 0.0,
                "end": "line_start:L04",
                "endOffsetSec": -0.05,
                "trackSeekSec": 14.0,
                "gainDb": -14.0,
                "fadeInSec": 0.35,
                "fadeOutSec": 0.14,
            },
            {
                "slot": "dark-synth-pulse",
                "start": "line_start:L05",
                "startOffsetSec": -0.08,
                "end": "end",
                "trackSeekSec": 14.2,
                "gainDb": -13.0,
                "fadeInSec": 0.16,
                "fadeOutSec": 0.80,
            },
        ],
        # Weaponized Hard Silence right on "Nobody is hiring."
        "hardSilenceDrops": [
            {
                "start": "line_start:L04",
                "startOffsetSec": -0.06,
                "durationSec": 1.55,
            }
        ],
        # Modern Broadcast Foley SFX (zero cartoon alarm bell, zero temple gong!)
        "sfxCues": [
            {"slot": "soft-chime", "at": "word:chimes", "offsetSec": -0.10, "gainDb": -9.5},
            {"slot": "ui-click", "at": "line_start:L03", "offsetSec": 0.05, "gainDb": -9.0},
            {"slot": "ui-click", "at": "word:slack", "offsetSec": -0.05, "gainDb": -9.0},
            {"slot": "ui-click", "at": "word:hiring", "offsetSec": -0.05, "gainDb": -8.5},
            {"slot": "sub-punch", "at": "line_start:L05", "offsetSec": -0.08, "gainDb": -6.0},
            {"slot": "page-turn", "at": "line_start:L06", "offsetSec": 0.05, "gainDb": -9.0},
            {"slot": "clean-whoosh", "at": "word:eighty", "offsetSec": -0.12, "gainDb": -8.5},
            {"slot": "camera-shutter", "at": "word:nineteen", "offsetSec": -0.08, "gainDb": -9.5},
            {"slot": "clean-whoosh", "at": "line_start:L07", "offsetSec": -0.08, "gainDb": -9.0},
            {"slot": "sub-punch", "at": "word:cathedrals", "offsetSec": -0.10, "gainDb": -7.0},
            {"slot": "sub-punch", "at": "word:paradox", "offsetSec": -0.08, "gainDb": -6.5},
        ],
    }


def _find_word_time(radio_cut: dict[str, Any], line_id: str, needle: str, default_sec: float) -> float:
    for b in radio_cut["beats"]:
        if b["line_id"] == line_id:
            for w in b["words"]:
                if needle.lower() in w["word"].lower():
                    return float(w["start_sec"])
    return default_sec


def main() -> None:
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Four COMPLETELY DISTINCT commercial-safe 1080p footage clips (zero recycling!)
    f_sunrise = fetch_wikimedia_video_by_title(
        "File:Sunrise Timelapse (30174294051).webm", slug="sunrise_bright", start_sec=16.0, duration_sec=6.0
    )
    f_manhattan = fetch_wikimedia_video_by_title(
        "File:Aerial views of Downtown Manhattan, New York City, USA in the morning including Freedom Tower, One World Trade, Manhattan Skyline.webm",
        slug="manhattan_clean_a", start_sec=22.0, duration_sec=7.0
    )
    f_shibuya = fetch_wikimedia_video_by_title(
        "File:Shibuya Crossing, Tokyo, Japan (video).webm", slug="shibuya_crowd", start_sec=4.0, duration_sec=6.0
    )
    f_night = fetch_wikimedia_video_by_title(
        "File:City at night.webm", slug="city_night_lights", start_sec=3.0, duration_sec=6.0
    )

    # 2. Real 300 DPI OpenAI/UPenn PDF ("GPTs are GPTs") with BOTH target bboxes on 1 page
    pdf_dual = render_pdf_page_with_highlights(
        "https://arxiv.org/pdf/2303.10130.pdf",
        slug="openai_gpts_are_gpts",
        page_index=0,
        crop_top_pct=0.04,
        crop_bottom_pct=0.68,
        highlight_phrases=["80% of the U.S. workforce", "19% of workers"],
    )
    boxes_80 = pdf_dual["highlights"][0]["boxes"]
    boxes_19 = pdf_dual["highlights"][1]["boxes"]

    # 3. Radio Cut + Modern Multi-Mood Audio Mix (enforces `validate_script_gates()` automatically!)
    script_spec = build_script_spec()
    (PROJECT_DIR / "script_spec.json").write_text(json.dumps(script_spec, indent=2), encoding="utf-8")
    radio_cut = build_radio_cut_and_explosive_mix(script_spec, PROJECT_DIR, draft_tts=False)
    beats = {b["line_id"]: b for b in radio_cut["beats"]}

    # 4. Exact Word-Locked 11-Shot High-Velocity Timeline
    total_sec = float(radio_cut["totalDurationSec"])
    t_l02 = beats["L02"]["voice_start_sec"]
    t_reach = _find_word_time(radio_cut, "L02", "reach", t_l02 + 2.5)
    t_l03 = beats["L03"]["voice_start_sec"]
    t_slack = _find_word_time(radio_cut, "L03", "slack", t_l03 + 1.6)
    t_hiring = _find_word_time(radio_cut, "L03", "hiring", t_l03 + 3.4)
    t_l04 = beats["L04"]["voice_start_sec"]
    t_l05 = beats["L05"]["voice_start_sec"]
    t_replaced = _find_word_time(radio_cut, "L05", "replaced", t_l05 + 2.6)
    t_l06 = beats["L06"]["voice_start_sec"]
    t_80 = _find_word_time(radio_cut, "L06", "eighty", t_l06 + 3.0)
    t_19 = _find_word_time(radio_cut, "L06", "nineteen", t_l06 + 7.4)
    t_l07 = beats["L07"]["voice_start_sec"]
    t_l08 = beats["L08"]["voice_start_sec"]
    t_paycheck = _find_word_time(radio_cut, "L08", "nobody", t_l08 + 4.4)
    t_l09 = beats["L09"]["voice_start_sec"]
    t_paradox = _find_word_time(radio_cut, "L09", "paradox", t_l09 + 3.5) - 0.6

    raw_shots = [
        # Shot 01: Real Golden Sunrise + Wobbling Dropping 4-Word Hook Text ("WAKE UP. IT'S 2036.")
        {
            "shotId": "shot_01_sunrise_hook",
            "startSec": 0.0,
            "endSec": t_l02,
            "shotType": "real_footage",
            "assetPath": f_sunrise["localMp4Path"],
            "trimInSec": 0.0,
            "gradeMood": "warm-cinema",
            "transitionIn": "cut",
            "overlay": {
                "style": "kinetic-drop-wobble",
                "headline": "WAKE UP. 2036.",
                "subline": "TUESDAY // 08:00 AM",
                "accent": "#F5A623",
                "accentWords": ["2036"],
                "blurBackground": True,
                "appearAtSec": 0.35,
            },
        },
        # Shot 02: Living Protagonist Waking Up (animated cyan `screen_glow` + snap-push, <=3.5s!)
        {
            "shotId": "shot_02_avatar_wake_glow",
            "startSec": t_l02,
            "endSec": t_reach,
            "shotType": "animated_avatar",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_01_waking_2036.jpg",
            "cameraMove": "snap-push",
            "atmosphere": "screen_glow",
            "rackFocusIn": True,
            "gradeMood": "warm-cinema",
            "transitionIn": "dissolve",
            "transitionDurSec": 0.22,
        },
        # Shot 03: LIVE ANIMATED 2036 SMARTPHONE UI (slides up as protagonist reaches for phone!)
        {
            "shotId": "shot_03_live_2036_phone_ui",
            "startSec": t_reach,
            "endSec": t_l04,
            "shotType": "animated_ui_phone",
            "backdropPath": "projects/ep01_2036_no_work/assets/avatar/scene_01_waking_2036.jpg",
            "transitionIn": "smoothup",
            "transitionDurSec": 0.24,
            "internalBeats": [
                {"atSec": 0.0, "screenIdx": 0, "label": "INBOX: EMPTY"},
                {"atSec": max(1.2, round(t_slack - t_reach - 0.1, 2)), "screenIdx": 1, "label": "SLACK: SILENT"},
                {"atSec": max(2.6, round(t_hiring - t_reach - 0.1, 2)), "screenIdx": 2, "label": "JOBS: FROZEN"},
            ],
        },
        # Shot 04: HARD SILENCE DROP (-91 dB) + Horizontal Slit-Wipe + Wobbling "NOBODY IS HIRING."
        {
            "shotId": "shot_04_silence_nobody_hiring",
            "startSec": t_l04,
            "endSec": t_l05,
            "shotType": "animated_avatar",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_02_empty_office_2036.jpg",
            "cameraMove": "slow-pull",
            "atmosphere": "dust_motes",
            "gradeMood": "warm-cinema",
            "transitionIn": "vertopen",
            "transitionDurSec": 0.26,
            "overlay": {
                "style": "kinetic-drop-wobble",
                "headline": "NOBODY IS HIRING.",
                "subline": "",
                "accent": "#F04438",
                "accentWords": ["hiring"],
                "blurBackground": True,
                "appearAtSec": 0.08,
            },
        },
        # Shot 05: MODERN DARK-SYNTH DROP -> Real 1080p Shibuya Human Commuter Crowd
        {
            "shotId": "shot_05_shibuya_workforce",
            "startSec": t_l05,
            "endSec": t_replaced,
            "shotType": "real_footage",
            "assetPath": f_shibuya["localMp4Path"],
            "trimInSec": 0.0,
            "gradeMood": "cold-dystopia",
            "transitionIn": "cut",
            "overlay": {
                "style": "lower-editorial",
                "subline": "THE SHIFT",
                "headline": "ASSISTANTS BECAME REPLACEMENTS",
                "accent": "#38D9F5",
                "appearAtSec": 0.15,
            },
        },
        # Shot 06: Real 4K Aerial Manhattan Towers (clean, zero watermark!)
        {
            "shotId": "shot_06_manhattan_towers",
            "startSec": t_replaced,
            "endSec": t_l06,
            "shotType": "real_footage",
            "assetPath": f_manhattan["localMp4Path"],
            "trimInSec": 0.0,
            "gradeMood": "cold-dystopia",
            "transitionIn": "cut",
            "overlay": {
                "style": "lower-editorial",
                "subline": "ENTERPRISE REALITY",
                "headline": "ENTIRE DEPARTMENTS AUTOMATED",
                "accent": "#F5A623",
                "appearAtSec": 0.12,
            },
        },
        # Shot 07: SIGNATURE SNAP-ZOOM + 14px BLUR-ISOLATE + CONTINUOUS DUAL-TARGET REAL OPENAI PDF!
        {
            "shotId": "shot_07_pdf_snap_zoom_blur",
            "startSec": t_l06,
            "endSec": t_l07,
            "shotType": "pdf_snap_zoom_blur",
            "pdfEvidence": pdf_dual,
            "surroundBlurSigma": 14.0,
            "transitionIn": "wiperight",
            "transitionDurSec": 0.24,
            "focusTargets": [
                {
                    "atSec": max(0.35, round(t_80 - t_l06 - 0.35, 2)),
                    "highlightDurSec": 0.45,
                    "zoom": 2.38,
                    "boxes": boxes_80,
                    "dropText": "80% WORKFORCE EXPOSED",
                },
                {
                    "atSec": max(3.5, round(t_19 - t_l06 - 0.30, 2)),
                    "highlightDurSec": 0.42,
                    "zoom": 2.45,
                    "boxes": boxes_19,
                    "dropText": "19% HALF AUTOMATED",
                },
            ],
            "overlay": {
                "style": "source-tag",
                "headline": "OPENAI × UPENN · arXiv:2303.10130",
                "appearAtSec": 0.12,
            },
        },
        # Shot 08: Empty Sunlit Office with Living Golden Dust Motes
        {
            "shotId": "shot_08_office_dust_motes",
            "startSec": t_l07,
            "endSec": t_l08,
            "shotType": "animated_avatar",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_02_empty_office_2036.jpg",
            "cameraMove": "pan-left-to-right",
            "atmosphere": "dust_motes",
            "gradeMood": "warm-cinema",
            "transitionIn": "dissolve",
            "transitionDurSec": 0.22,
            "overlay": {
                "style": "lower-editorial",
                "subline": "TEN YEARS LATER",
                "headline": "ZERO HUMAN CHAIRS",
                "accent": "#F5A623",
                "appearAtSec": 0.25,
            },
        },
        # Shot 09: HERO SLOT (Windows GPU Plug-in) — Subterranean AI Cathedral with Living Data Pulses
        {
            "shotId": "shot_09_cathedral_data_pulse",
            "startSec": t_l08,
            "endSec": t_paycheck,
            "shotType": "windows_gpu_hero",
            "heroRenderPath": "projects/ep01_2036_no_work/hero_renders/shot_09_cathedral_data_pulse.mp4",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_04_the_machine_core.jpg",
            "cameraMove": "snap-push",
            "atmosphere": "data_pulse",
            "rackFocusIn": True,
            "gradeMood": "cold-dystopia",
            "transitionIn": "smoothup",
            "transitionDurSec": 0.24,
        },
        # Shot 10A: Living Moving Rain Streaks on Protagonist ("nobody needs your paycheck")
        {
            "shotId": "shot_10a_rain_no_paycheck",
            "startSec": t_paycheck,
            "endSec": t_l09,
            "shotType": "animated_avatar",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_03_hiring_frozen_rain.jpg",
            "cameraMove": "slow-pull",
            "atmosphere": "rain",
            "gradeMood": "cold-dystopia",
            "transitionIn": "dissolve",
            "transitionDurSec": 0.22,
        },
        # Shot 10B: Real 1080p Night Megacity Lights + Wobbling Paradox Question ("ZERO LABOR. WHO BUYS?")
        {
            "shotId": "shot_10b_city_night_question",
            "startSec": t_l09,
            "endSec": t_paradox,
            "shotType": "real_footage",
            "assetPath": f_night["localMp4Path"],
            "trimInSec": 0.0,
            "gradeMood": "cold-dystopia",
            "transitionIn": "cut",
            "overlay": {
                "style": "kinetic-drop-wobble",
                "headline": "ZERO LABOR. WHO BUYS?",
                "subline": "THE DEMAND COLLAPSE",
                "accent": "#F04438",
                "accentWords": ["buys"],
                "blurBackground": True,
                "appearAtSec": 0.20,
            },
        },
        # Shot 11: Living Moving Rain Close-Up + Clean Blurred-Background Hook Title
        {
            "shotId": "shot_11_living_rain_paradox",
            "startSec": t_paradox,
            "endSec": total_sec,
            "shotType": "animated_avatar",
            "assetPath": "projects/ep01_2036_no_work/assets/avatar/scene_03_hiring_frozen_rain.jpg",
            "cameraMove": "snap-push",
            "atmosphere": "rain",
            "gradeMood": "cold-dystopia",
            "transitionIn": "zoomin",
            "transitionDurSec": 0.26,
            "overlay": {
                "style": "kinetic-drop-wobble",
                "headline": "THE 2036 PARADOX",
                "subline": "ACT I // THE END OF THE PAYCHECK",
                "accent": "#F5A623",
                "accentWords": ["2036"],
                "blurBackground": True,
                "appearAtSec": 0.25,
            },
        },
    ]

    shots_final: list[dict[str, Any]] = []
    for idx, sh in enumerate(raw_shots):
        dur = max(1.2, round(float(sh["endSec"]) - float(sh["startSec"]), 3))
        if idx + 1 < len(raw_shots):
            nxt = raw_shots[idx + 1]
            if str(nxt.get("transitionIn") or "cut") != "cut":
                dur = round(dur + float(nxt.get("transitionDurSec", 0.22)), 3)
        shots_final.append({**sh, "durationSec": dur})

    timeline_otio = {
        "OTIO_SCHEMA": "Timeline.1",
        "engineVersion": "6.5-deterministic-studio",
        "episodeId": "ep01_2036_no_work",
        "title": script_spec["title"],
        "fps": 30,
        "resolution": [1920, 1080],
        "totalDurationSec": radio_cut["totalDurationSec"],
        "audioMasterWavPath": radio_cut["masterWavPath"],
        "audioMeStemWavPath": radio_cut["meStemWavPath"],
        "audioVoiceWavPath": radio_cut["voiceWavPath"],
        "hardSilenceDrops": radio_cut["hardSilenceDrops"],
        "audioCredits": radio_cut["audioCredits"],
        "footageCredits": [f_sunrise, f_shibuya, f_manhattan, f_night],
        "pdfCitations": [
            {
                "id": "src-01",
                "label": "Eloundou, Manning, Mishkin, Rock — GPTs are GPTs (OpenAI / UPenn, arXiv:2303.10130)",
                "url": "https://arxiv.org/abs/2303.10130",
            }
        ],
        "shots": shots_final,
    }
    timeline_path = PROJECT_DIR / "timeline.otio.json"
    timeline_path.write_text(json.dumps(timeline_otio, ensure_ascii=False, indent=2), encoding="utf-8")

    out_mp4 = EXPORT_DIR / "ep01_2036_v65_master.mp4"
    res = assemble_timeline_master(timeline_path, output_mp4=out_mp4)
    print(json.dumps({**res, "durationSec": radio_cut["totalDurationSec"]}, indent=2))


if __name__ == "__main__":
    main()
