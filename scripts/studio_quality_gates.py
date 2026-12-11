#!/usr/bin/env python3
"""
@file studio_quality_gates.py
@description Deterministic Pre-Render & Post-Render Quality Gates for Engine v6.5.

Derived directly from frame-by-frame empirical study of:
  - Dave Jeltema (`635ZL8nTsD8`): 30s hook budget, 3-5 word distilled essence text, <=0.55s dead air
  - Kallaway (`pNIYikmYsyw`, `t5Z-Q1bg1tU`): Visual Hook Sauce, 167-250ms snap-zoom/blur-focus,
    South Park But/Therefore dance, Gary Provost sentence-length music
  - Tim Runia (`NeTJRCycYXQ`): 5-Line Fractal Spine, Focus Isolation, Goldilocks Motion

HARD ENFORCEMENT: Engine refuses to render or pass master if ANY hard gate fails —
never relies on LLM luck.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from audio_asset_hunter import find_ffmpeg

# Explicit audio blacklist (banned cheesy stock / mismatched foley)
BLACKLISTED_AUDIO_SLOTS = {
    "epic-trailer-drop",  # 2015 Avengers cliché orchestra
    "alarm-morning",      # 1950s cartoon brass bell
    "sub-impact-gong",    # Chinese temple gong
}

BANNED_OPENING_PHRASES = (
    "hey guys",
    "welcome back",
    "in this video today",
    "before we start",
    "don't forget to subscribe",
    "my name is",
)

PIVOT_CONNECTORS = (
    "but", "however", "yet", "except", "instead", "suddenly", "until",
    "because", "therefore", "so", "which meant", "which led", "as a result",
)
FLAT_ADDITIVE_STARTERS = ("and then", "next,", "after that", "also,", "meanwhile,")


ALLOWED_V7_OVERLAY_STYLES = {"stamp-slam", "world-pinned", "editorial-bar", "source-tag"}
BANNED_DIZZY_OVERLAY_STYLES = {"kinetic-drop-wobble", "wobble", "continuous-bounce", "shaky-text"}
ALLOWED_V7_CAMERA_MOVES = {"dolly-in", "dolly-out", "pan-left", "pan-right", "snap-in", "static"}
ALLOWED_V7_RENDERERS = {"remotion-v7", "remotion-v8", "remotion-v9"}
V7_FRAMEWORK_SHOT_KINDS = {
    "graded_footage",
    "multiframe_character",
    "device_hand_stage",
    "clean_device_3d",
    "skeletal_rig_stage",
    "tilted_document_spotlight",
    "animated_map_stage",
    "data_story_chart",
    "evidence_cutout_stage",
    "animated_svg_stage",
    "photo_burst_stage",
    "escalation_chain_stage",
    "hero_video_slot",
}


def _word_tokens(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9$%'-]+", (text or "").lower())


def _split_sentences(text: str) -> list[str]:
    raw = re.split(r"[.!?]+", text or "")
    return [s.strip() for s in raw if len(_word_tokens(s)) >= 1]


def validate_script_gates(script_spec: dict[str, Any]) -> dict[str, Any]:
    """Run deterministic script-craft gates (Jeltema Hook + Kallaway Rhythm/Dance + Runia Spine)."""
    errors: list[str] = []
    warnings: list[str] = []

    lines = script_spec.get("lines") or []
    if not lines:
        return {"ok": False, "errors": ["GATE_SCRIPT_EMPTY: script has 0 lines"], "warnings": []}

    full_text = " ".join(str(l.get("text") or "") for l in lines)
    first_line_low = str(lines[0].get("text") or "").lower()

    # 1. Ban weak greeting formalities (Dave Jeltema Mistake #2)
    for bad in BANNED_OPENING_PHRASES:
        if bad in first_line_low:
            errors.append(f"GATE_NO_GREETING: Opening contains banned formality `{bad}`")

    # 2. Gary Provost Sentence-Length Rhythm Gate (Kallaway t5Z-Q1bg1tU)
    sentences = _split_sentences(full_text)
    word_counts = [len(_word_tokens(s)) for s in sentences]
    if len(word_counts) >= 5:
        # Stuck-record monotony detector: 3+ consecutive sentences within ±2 words
        for i in range(len(word_counts) - 2):
            win3 = word_counts[i : i + 3]
            if max(win3) - min(win3) <= 1 and max(win3) <= 10:
                errors.append(
                    f"GATE_RHYTHM_MONOTONY: 3 consecutive near-identical sentence lengths {win3} near '{sentences[i][:35]}...'"
                )
                break
        # Check sliding 4-sentence standard deviation
        stds = [statistics.pstdev(word_counts[i : i + 4]) for i in range(len(word_counts) - 3)]
        if max(stds) < 2.0:
            errors.append(
                f"GATE_RHYTHM_FLAT: Sentence length variance too flat (max 4-sent σ={max(stds):.2f} < 2.0)"
            )
        has_short = any(w <= 7 for w in word_counts)
        has_med = any(8 <= w <= 18 for w in word_counts)
        has_long = any(w >= 19 for w in word_counts)
        if not (has_short and has_med):
            warnings.append(f"GATE_RHYTHM_TIERS: Missing sentence tier variety (counts={word_counts})")
        if len(word_counts) >= 8 and not has_long:
            warnings.append("GATE_RHYTHM_NO_CRESCENDO: No >=19-word crescendo sentence found")

    # 3. South Park "But / Therefore" Dance Gate (Kallaway t5Z-Q1bg1tU)
    pivot_hits = sum(
        1 for s in sentences if any(re.search(rf"\b{re.escape(p)}\b", s.lower()) for p in PIVOT_CONNECTORS)
    )
    if len(sentences) >= 6 and pivot_hits < 2:
        errors.append(
            f"GATE_DANCE_PIVOTS: Only {pivot_hits} causal/conflict pivots (but/yet/because/so/therefore) across {len(sentences)} sentences"
        )
    consec_flat = 0
    for s in sentences:
        low = s.lower().strip()
        if any(low.startswith(f) for f in FLAT_ADDITIVE_STARTERS):
            consec_flat += 1
            if consec_flat >= 2:
                errors.append("GATE_DANCE_AND_THEN: 2+ consecutive flat 'and then / next' transitions")
                break
        else:
            consec_flat = 0

    # 4. Audio Blacklist Gate (ZERO cheesy stock orchestra or 1950s cartoon bells!)
    for cue in (script_spec.get("musicCues") or []) + (script_spec.get("sfxCues") or []) + (script_spec.get("ambienceCues") or []):
        slot = str(cue.get("slot") or "")
        if slot in BLACKLISTED_AUDIO_SLOTS:
            errors.append(f"GATE_AUDIO_BLACKLIST: Slot `{slot}` is permanently blacklisted (cheesy/mismatched)")

    # 5. Multi-Mood Music Spotting Check (for sequences >= 25s)
    music_slots = {str(c.get("slot")) for c in (script_spec.get("musicCues") or [])}
    if len(lines) >= 6 and len(music_slots) < 2:
        warnings.append("GATE_SINGLE_MUSIC_BED: Consider >=2 contrasting music cues or silence drops for dynamic arc")

    # 6. Framework v7/v8/v9 Environmental Ambience Bus Gate (LEMMiNO / Vox law)
    sv = str(script_spec.get("schemaVersion") or "")
    is_v7 = sv.startswith("7.") or sv.startswith("8.") or sv.startswith("9.")
    if is_v7 and not script_spec.get("noAmbienceOk"):
        if len(script_spec.get("ambienceCues") or []) < 1:
            errors.append(
                "GATE_AMBIENCE_LAYER: v7.0 scripts must include >=1 real commercial-safe `ambienceCues` layer (rain/crowd/room-tone)"
            )

    return {
        "ok": len(errors) == 0,
        "sentenceCount": len(sentences),
        "sentenceWordCounts": word_counts,
        "pivotHits": pivot_hits,
        "errors": errors,
        "warnings": warnings,
    }


def _load_genre_profile(genre_id: str | None) -> dict[str, Any] | None:
    if not genre_id:
        return None
    p = Path(__file__).resolve().parent.parent / "presets" / "genres" / f"{genre_id}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def validate_timeline_pre_render(timeline: dict[str, Any], radio_cut: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run deterministic pre-render visual & pacing gates on `timeline.otio.json`."""
    errors: list[str] = []
    warnings: list[str] = []

    shots = timeline.get("shots") or []
    if not shots:
        return {"ok": False, "errors": ["GATE_TIMELINE_EMPTY: 0 shots in timeline"], "warnings": []}

    sv_tl = str(timeline.get("schemaVersion") or "")
    is_v7 = sv_tl.startswith("7.") or sv_tl.startswith("8.") or sv_tl.startswith("9.") or any(
        sh.get("shotKind") in V7_FRAMEWORK_SHOT_KINDS for sh in shots
    )

    # 0. Framework v7/v8 Hard Architecture Gates (NO PIL UI, NO Dizzy Wobble, NO Sinusoidal Camera, Tight Hook Budget)
    if is_v7:
        for sh in shots:
            sid = sh.get("shotId", "?")
            if sh.get("renderer") not in ALLOWED_V7_RENDERERS:
                errors.append(
                    f"GATE_NO_PIL_UI_RENDER: `{sid}` has renderer `{sh.get('renderer')}` (v7/v8 requires `remotion-v7`/`remotion-v8`, PIL UI banned)"
                )
            cam = sh.get("cameraMove")
            if cam is not None and str(cam) not in ALLOWED_V7_CAMERA_MOVES:
                errors.append(
                    f"GATE_NO_DIZZY_CAMERA: `{sid}` cameraMove `{cam}` is forbidden (allowed unidirectional only: {sorted(ALLOWED_V7_CAMERA_MOVES)})"
                )
            ov = sh.get("overlay")
            if ov:
                st_name = str(ov.get("style") or "")
                if st_name in BANNED_DIZZY_OVERLAY_STYLES or (st_name and st_name not in ALLOWED_V7_OVERLAY_STYLES):
                    errors.append(
                        f"GATE_NO_DIZZY_TEXT_WOBBLE: `{sid}` overlay style `{st_name}` is banned (use `stamp-slam`/`world-pinned`/`editorial-bar`/`source-tag`)"
                    )
            if sh.get("shotKind") == "tilted_document_spotlight":
                payload = sh.get("payload") or {}
                if float(payload.get("surroundBlurPx", 15.0)) < 8.0:
                    errors.append(
                        f"GATE_PDF_BLUR_ISOLATION: `{sid}` surroundBlurPx < 8.0 (must isolate highlighted line with >=8px optical blur)"
                    )
            if sh.get("shotKind") == "device_hand_stage":
                payload = sh.get("payload") or {}
                if not payload.get("deviceBackdropKey"):
                    errors.append(f"GATE_REAL_DEVICE_ASSET: `{sid}` device_hand_stage requires a real generated `deviceBackdropKey` (no drawn ovals)")
                warnings.append(
                    f"GATE_PREFER_CLEAN_DEVICE_3D: `{sid}` uses legacy `device_hand_stage`; prefer `clean_device_3d` for 0.0px bezel alignment"
                )
            if sh.get("shotKind") == "clean_device_3d":
                payload = sh.get("payload") or {}
                if len(payload.get("screens") or []) < 1:
                    errors.append(f"GATE_EMPTY_DEVICE_SCREENS: `{sid}` clean_device_3d requires >=1 screen slide")
            if sh.get("shotKind") == "skeletal_rig_stage":
                payload = sh.get("payload") or {}
                if not (payload.get("expressionMediaKeys") or payload.get("modularPartKeys")):
                    errors.append(f"GATE_RIG_PARTS_REQUIRED: `{sid}` skeletal_rig_stage requires `expressionMediaKeys` or `modularPartKeys` (zero code-drawn characters)")
            if sh.get("shotKind") == "data_story_chart":
                payload = sh.get("payload") or {}
                if len(payload.get("points") or []) < 2:
                    errors.append(f"GATE_CHART_DATA_MIN: `{sid}` data_story_chart requires >=2 data points")

        max_budget = timeline.get("maxDurationSec")
        if max_budget is None and timeline.get("projectMode") == "hook":
            max_budget = 42.0
        if max_budget is not None:
            total_tl = max(float(s.get("endSec", 0.0)) for s in shots)
            if total_tl > float(max_budget):
                errors.append(
                    f"GATE_HOOK_BUDGET: Timeline duration {total_tl:.2f}s exceeds hard hook budget {float(max_budget):.1f}s"
                )

        # GATE_RETENTION_LOOPS: For long-form vertical slices (>=90s), enforce 0:30 pivot AND mid-video re-hook/silence!
        total_tl = max(float(s.get("endSec", 0.0)) for s in shots)
        if timeline.get("projectMode") == "retention_slice" or total_tl >= 90.0:
            has_30s_pivot = any(20.0 <= float(s.get("startSec", 0.0)) <= 42.0 for s in shots)
            has_mid_rehook = any(
                (75.0 <= float(s.get("startSec", 0.0)) <= 135.0 and (s.get("shotKind") == "escalation_chain_stage" or s.get("transitionIn") == "cut"))
                for s in shots
            )
            if not has_30s_pivot:
                errors.append("GATE_RETENTION_LOOPS: Retention slice missing 0:20-0:42 visual/thesis pivot cut")
            if not has_mid_rehook:
                errors.append("GATE_RETENTION_LOOPS: Retention slice missing mid-video (1:15-2:15) tension reset / re-hook")

        # GATE_STYLE_COHESION: Enforce single cohesive visual language per genre profile (kills Frankenstein style whiplash!)
        genre_prof = _load_genre_profile(timeline.get("genreProfile"))
        if genre_prof:
            forbidden = set(genre_prof.get("forbiddenShotKinds") or [])
            req_themes = genre_prof.get("requiredStageThemes") or {}
            no_overlay_kinds = set(genre_prof.get("forbidOverlayOnShotKinds") or [])
            gid = genre_prof.get("genreId")
            for sh in shots:
                sid = sh.get("shotId", "?")
                sk = str(sh.get("shotKind") or "")
                pl = sh.get("payload") or {}
                if sk in forbidden:
                    errors.append(
                        f"GATE_STYLE_COHESION: `{sid}` uses `{sk}` which is forbidden in genre `{gid}` (prevents style whiplash)"
                    )
                if sk in req_themes:
                    actual_theme = pl.get("theme")
                    if actual_theme != req_themes[sk]:
                        errors.append(
                            f"GATE_STYLE_COHESION: `{sid}` ({sk}) theme `{actual_theme}` must be `{req_themes[sk]}` for genre `{gid}`"
                        )
                if sk in no_overlay_kinds and sh.get("overlay"):
                    errors.append(
                        f"GATE_STYLE_COHESION: `{sid}` ({sk}) forbids stacked `overlay` to prevent colliding text on charts"
                    )

    # 1. GATE_ASSET_UNIQUENESS: Ban lazy slideshow recycling!
    asset_counts: Counter[str] = Counter()
    prev_asset: str | None = None
    for sh in shots:
        stype = str(sh.get("shotKind") or sh.get("shotType") or "")
        payload = sh.get("payload") or {}
        if stype == "multiframe_character" and payload.get("frames"):
            asset = "|".join(str(f.get("mediaKey")) for f in payload["frames"])
        elif stype == "device_hand_stage":
            asset = str(payload.get("deviceBackdropKey") or "device_hand_stage")
        elif stype == "tilted_document_spotlight":
            asset = str(payload.get("docImageKey") or "tilted_document_spotlight")
        elif stype in ("graded_footage", "hero_video_slot"):
            asset = str(payload.get("mediaKey") or payload.get("heroVideoKey") or (payload.get("fallbackFrames") or [{}])[0].get("mediaKey") or stype)
        else:
            asset = str(sh.get("assetPath") or (sh.get("pdfEvidence") or {}).get("pngPath") or stype)
        # Allow consecutive PDF refocus ONLY when using unified multi-focus shot; forbid consecutive identical assets
        if asset == prev_asset and stype not in ("animated_ui_phone", "device_hand_stage"):
            errors.append(f"GATE_CONSECUTIVE_DUPLICATE_ASSET: `{sh['shotId']}` repeats exact asset `{asset}` back-to-back")
        prev_asset = asset
        if stype in ("real_footage", "animated_avatar", "windows_gpu_hero", "graded_footage", "multiframe_character", "hero_video_slot"):
            asset_counts[asset] += 1

    for asset, cnt in asset_counts.items():
        if cnt > 2:
            errors.append(
                f"GATE_ASSET_RECYCLE: Asset `{asset}` reused {cnt} times (hard cap = 2 per sequence; fetch distinct footage/scenes!)"
            )

    # 2. GATE_HOOK_VISUAL_CADENCE: Max shot duration <= 4.5s in first 30s (<= 3.8s in 0-15s)
    for sh in shots:
        st = float(sh.get("startSec", 0.0))
        en = float(sh.get("endSec", st + float(sh.get("durationSec", 0.0))))
        raw_dur = en - st
        stype = str(sh.get("shotKind") or sh.get("shotType") or "")
        payload = sh.get("payload") or {}
        has_internal_beats = bool(
            (stype in ("animated_ui_phone", "pdf_snap_zoom_blur") and len(sh.get("internalBeats") or sh.get("focusTargets") or []) >= 2)
            or (stype in ("device_hand_stage", "clean_device_3d") and len(payload.get("screens") or []) >= 2)
            or (stype == "tilted_document_spotlight" and len(payload.get("focusTargets") or []) >= 2)
            or (stype == "multiframe_character" and len(payload.get("frames") or []) >= 2)
            or (stype == "skeletal_rig_stage" and len(payload.get("poseTrack") or []) >= 2)
            or (stype == "animated_map_stage" and len(payload.get("pins") or payload.get("routes") or []) >= 2)
            or (stype == "data_story_chart" and len(payload.get("points") or []) >= 2)
            or (stype == "animated_svg_stage" and len(payload.get("items") or []) >= 1)
            or (stype == "photo_burst_stage" and len(payload.get("items") or []) >= 2)
            or (stype == "escalation_chain_stage" and len(payload.get("nodes") or []) >= 2)
        )
        if st < 15.0 and raw_dur > 4.2 and not has_internal_beats:
            errors.append(
                f"GATE_HOOK_CADENCE_0_15: `{sh['shotId']}` lasts {raw_dur:.2f}s (> 4.2s max in 0-15s hook without internal state beats)"
            )
        elif raw_dur > 6.5 and not has_internal_beats:
            errors.append(
                f"GATE_STATIC_HOLD: `{sh['shotId']}` lasts {raw_dur:.2f}s (> 6.5s max without internal state beats)"
            )

    # 3. GATE_LIVING_AVATAR: Every `animated_avatar` / `multiframe_character` shot MUST have living motion (frames>=2 or atmosphere)
    for sh in shots:
        if sh.get("shotType") == "animated_avatar":
            if not sh.get("atmosphere"):
                errors.append(
                    f"GATE_FROZEN_ILLUSTRATION: `{sh['shotId']}` is an animated_avatar without a living `atmosphere` layer (rain/dust_motes/screen_glow)"
                )
        elif sh.get("shotKind") == "multiframe_character":
            payload = sh.get("payload") or {}
            if len(payload.get("frames") or []) < 2 and (not payload.get("atmosphere") or payload.get("atmosphere") == "none"):
                errors.append(
                    f"GATE_FROZEN_ILLUSTRATION: `{sh['shotId']}` multiframe_character has only 1 static frame and no atmosphere layer"
                )

    # 4. GATE_ESSENCE_HOOK_TEXT (Dave Jeltema 3-5 word rule & non-verbatim distillation)
    has_early_hook_text = False
    for sh in shots:
        ov = sh.get("overlay")
        if not ov:
            continue
        style = str(ov.get("style") or "")
        headline = str(ov.get("headline") or "").strip()
        words = _word_tokens(headline)
        if float(sh.get("startSec", 99.0)) <= 10.0 and headline:
            has_early_hook_text = True
        if style in ("kinetic-drop-wobble", "giant-year", "stamp-slam") and len(words) > 5:
            errors.append(
                f"GATE_ESSENCE_WORD_COUNT: `{sh['shotId']}` hook overlay '{headline}' has {len(words)} words (hard cap = 5 words per Jeltema rule)"
            )
        if style == "lower-editorial" and len(words) > 7:
            warnings.append(
                f"GATE_OVERLAY_VERBOSE: `{sh['shotId']}` lower overlay '{headline}' has {len(words)} words (prefer <= 5)"
            )
    if not has_early_hook_text:
        errors.append("GATE_MISSING_EARLY_HOOK_TEXT: No distilled 1-5 word visual hook text inside first 10 seconds")

    # 5. GATE_FOCUS_ISOLATION on PDF teardowns
    for sh in shots:
        if sh.get("shotType") == "pdf_snap_zoom_blur":
            if float(sh.get("surroundBlurSigma", 0.0)) < 6.0:
                errors.append(
                    f"GATE_PDF_BLUR_ISOLATION: `{sh['shotId']}` must set surroundBlurSigma >= 6.0 to isolate the highlighted line"
                )

    return {
        "ok": len(errors) == 0,
        "shotCount": len(shots),
        "uniqueVisualAssets": len(asset_counts),
        "errors": errors,
        "warnings": warnings,
    }


def validate_master_mp4_post_render(
    mp4_path: Path,
    expected_duration_sec: float,
    *,
    voice_wav_path: Path | None = None,
    intentional_silences: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Run hard post-render technical & acoustic gates directly on the exported MP4."""
    errors: list[str] = []
    warnings: list[str] = []

    if not mp4_path.exists() or mp4_path.stat().st_size < 100_000:
        return {"ok": False, "errors": [f"GATE_MISSING_MP4: {mp4_path} missing or corrupt"], "warnings": []}

    ffmpeg = find_ffmpeg()
    ffprobe = str(Path(ffmpeg).with_name("ffprobe"))
    if not Path(ffprobe).exists():
        ffprobe = "ffprobe"

    # 1. Exact Audio-Video Sync Gate (kills the 43s vs 69s bug forever!)
    p = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(mp4_path)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    info = json.loads(p.stdout)
    actual_dur = float((info.get("format") or {}).get("duration") or 0.0)
    drift = abs(actual_dur - expected_duration_sec)
    if drift > 0.45:
        errors.append(
            f"GATE_AV_SYNC_DRIFT: MP4 duration {actual_dur:.2f}s drifts {drift:.2f}s from audio {expected_duration_sec:.2f}s (max 0.45s)"
        )

    # 2. Broadcast Loudness Gate
    vproc = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    m_mean = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vproc.stderr)
    m_max = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vproc.stderr)
    mean_db = float(m_mean.group(1)) if m_mean else -99.0
    max_db = float(m_max.group(1)) if m_max else -99.0
    if mean_db < -22.0 or mean_db > -11.0:
        errors.append(f"GATE_LOUDNESS: mean_volume {mean_db:.1f} dB out of broadcast band [-22.0, -11.0]")
    if max_db > -0.2:
        errors.append(f"GATE_CLIPPING: max_volume {max_db:.1f} dB exceeds true-peak ceiling -0.2 dB")

    # 3. Dead-Air Lead-In Gate (Dave Jeltema <= 0.35s lead-in)
    if voice_wav_path and voice_wav_path.exists():
        sproc = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostats", "-i", str(voice_wav_path), "-af", "silencedetect=n=-35dB:d=0.4", "-f", "null", "-"],
            capture_output=True, text=True, timeout=25, check=False,
        )
        m_start = re.search(r"silence_start:\s*0(?:\.0+)?\b.*?silence_end:\s*(\d+(?:\.\d+)?)", sproc.stderr, re.S)
        if m_start and float(m_start.group(1)) > 0.40:
            warnings.append(f"GATE_LEADIN_SILENCE: Voice lead-in silence is {float(m_start.group(1)):.2f}s (target <= 0.35s)")

    return {
        "ok": len(errors) == 0,
        "actualDurationSec": round(actual_dur, 3),
        "expectedDurationSec": round(expected_duration_sec, 3),
        "driftSec": round(drift, 3),
        "meanVolumeDb": mean_db,
        "maxVolumeDb": max_db,
        "errors": errors,
        "warnings": warnings,
    }
