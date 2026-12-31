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
from itertools import groupby
from pathlib import Path
from typing import Any

from audio_asset_hunter import find_ffmpeg
from core.genre_director import V10_SHOT_KINDS, load_genre_preset
from core.timeline_anchors import make_anchor_resolver

# Explicit audio blacklist (banned cheesy stock / mismatched foley)
BLACKLISTED_AUDIO_SLOTS = {
    "epic-trailer-drop",  # 2015 Avengers cliché orchestra
    "alarm-morning",      # 1950s cartoon brass bell
    "sub-impact-gong",    # Chinese temple gong
}
SFX_MAX_GAIN_DB = -13.5
CLIMAX_SFX_MAX_GAIN_DB = -11.0

BANNED_OPENING_PHRASES = (
    "hey guys",
    "welcome back",
    "in this video today",
    "before we start",
    "don't forget to subscribe",
    "my name is",
    "xin chào các bạn",
    "chào mừng các bạn",
    "trong video hôm nay",
)

PIVOT_CONNECTORS = (
    "but", "however", "yet", "except", "instead", "suddenly", "until",
    "because", "therefore", "so", "which meant", "which led", "as a result",
    "nhưng", "tuy nhiên", "thế nhưng", "vậy mà", "bởi vì", "vì thế", "do đó",
    "thế nên", "cho nên", "thành ra", "hóa ra", "trớ trêu", "kết quả là",
)
FLAT_ADDITIVE_STARTERS = ("and then", "next,", "after that", "also,", "meanwhile,")


ALLOWED_V7_OVERLAY_STYLES = {"stamp-slam", "world-pinned", "editorial-bar", "source-tag"}
BANNED_DIZZY_OVERLAY_STYLES = {"kinetic-drop-wobble", "wobble", "continuous-bounce", "shaky-text"}
ALLOWED_V7_CAMERA_MOVES = {"dolly-in", "dolly-out", "pan-left", "pan-right", "snap-in", "static"}
ALLOWED_V7_RENDERERS = {
    "remotion-v7", "remotion-v8", "remotion-v9", "remotion-v10",
    "remotion-v11", "remotion-v12", "remotion-v13", "remotion-v14",
    "remotion-v15", "remotion-v16", "remotion-v17", "remotion-v18",
    "remotion-v19", "remotion-v20", "remotion-v21", "remotion-v22",
    "remotion-v23", "remotion-v24", "remotion-v25", "remotion-v26",
    "remotion-v27", "remotion-v28", "remotion-v29", "remotion-v30",
    "remotion-v31", "remotion-v32",
}
ALLEGORY_FORBIDDEN_ECON_TERMS = (
    "leverage", "interest rate", "rate hike", "rates", "federal reserve", "fed ", "wall street",
    "margin call", "bonds", "bond yield", "short-term debt", "quarterly returns", "liquidity",
    "credit boom", "inflation", "silicon valley bank", "svb", "fdic", "0% rates", "+5.25%",
    "10x leverage", "balance sheet", "đòn bẩy", "lãi suất", "trái phiếu", "ngân hàng", "chứng khoán", "tín dụng",
)
VALID_COGNITIVE_LOADS = {"low", "medium", "high"}
ALLOWED_SIMULATION_MODES = {"queue_bottleneck", "memory_allocation", "unit_economics_flow"}
ALLOWED_THREE_TOPOLOGIES = {"gpu_cluster", "server_stack", "network_mesh"}
V7_FRAMEWORK_SHOT_KINDS = {
    "graded_footage",
    "alpha_overlay_stage",
    "smooth_still_stage",
    "two_clock_card_stage",
    "corkboard_canvas_stage",
    "kinetic_beat_montage",
    "mystery_tease_stage",
    "flow_ledger_stage",
    "document_proof_stage",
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
    "progressive_architecture_stage",
    "shiki_code_diff_stage",
    "systems_simulation_stage",
    "three_hardware_topology_stage",
    "benchmark_matrix_stage",
    "visual_explainer_stage",
    "paper_cutout_puppet_stage",
    "torn_paper_collage_stage",
    "cutting_mat_evidence_stage",
    "editorial_line_chart_stage",
    "paper_diorama_stage",
    "svg_puppet_stage",
    "kurz_vector_stage",
    "openbone_rig_stage",
    "godot_world_stage",
}

# Material and data-driven worlds that provide a visual change from SVG explainer layouts.
REAL_MEDIA_SHOT_KINDS = {
    "graded_footage", "kinetic_beat_montage", "tilted_document_spotlight",
    "evidence_cutout_stage", "data_story_chart", "smooth_still_stage",
    "animated_map_stage", "alpha_overlay_stage", "hero_video_slot",
    "photo_burst_stage", "document_proof_stage",
    "cutting_mat_evidence_stage", "editorial_line_chart_stage",
}
# v18 Creativity Contract: genuine character storytelling & real photographic/footage cuts (separate from charts).
CHARACTER_SHOT_KINDS = {"skeletal_rig_stage", "multiframe_character", "paper_diorama_stage", "svg_puppet_stage", "openbone_rig_stage", "kurz_vector_stage"}
PHOTO_FOOTAGE_SHOT_KINDS = {
    "graded_footage", "smooth_still_stage", "photo_burst_stage",
    "kinetic_beat_montage", "hero_video_slot",
}
# v19 High-End Documentary Editorial Presence: real photos/footage + primary press/document evidence (zero SVG avatar requirement).
EDITORIAL_PRESENCE_SHOT_KINDS = PHOTO_FOOTAGE_SHOT_KINDS | {
    "evidence_cutout_stage", "tilted_document_spotlight", "document_proof_stage",
}
# Flash, slam and fast-motion transitions require a synchronized acoustic accent.
EXPLOSIVE_TRANSITIONS = {
    "rgb-glitch-tear", "film-burn-flash", "solid-matte-wipe",
    "card-whip-slide", "breath-cutout-slam", "whip-pan-blur",
}
RENDERED_TRANSITION_OVERLAYS = EXPLOSIVE_TRANSITIONS | {"torn-paper-rip"}
XFADE_TRANSITIONS = {"fade", "fadeblack", "dissolve", "wipeleft", "wiperight", "smoothleft", "smoothright"}
XFADE_ALIASES = {"whipleft": "smoothleft", "whipright": "smoothright"}
IMPACT_FX_KINDS = {"drop-slam", "shatter-break", "firework-confetti"}
DEFAULT_IMPACT_AT_SEC = 0.45


def _enforce_combination_gates(schema_version: Any, strict: bool) -> bool:
    # Pre-v17 project contracts predate these episode-wide locks.
    major = str(schema_version or "").split(".", 1)[0]
    return strict or not major.isdecimal() or int(major) >= 17


def _enforce_v18_creativity_gates(schema_version: Any) -> bool:
    major = str(schema_version or "").split(".", 1)[0]
    return major.isdecimal() and int(major) == 18


def _enforce_v19_editorial_gates(schema_version: Any) -> bool:
    major = str(schema_version or "").split(".", 1)[0]
    return major.isdecimal() and int(major) >= 19


def _has_editorial_presence(shot: dict[str, Any]) -> bool:
    kind = str(shot.get("shotKind") or shot.get("shotType") or "")
    if kind in EDITORIAL_PRESENCE_SHOT_KINDS:
        return True
    payload = shot.get("payload") or {}
    return bool(payload.get("backdropPhotoKey") or payload.get("backdropImageKey"))


def _v19_editorial_creativity_errors(shots: list[dict[str, Any]], total_dur: float) -> list[str]:
    """Enforce v19 high-end satirical documentary visual presence & anti-monotony (no cartoon SVG avatars)."""
    errors: list[str] = []
    if len(shots) < 8 or total_dur < 45.0:
        return errors

    ed_shots = [sh for sh in shots if _has_editorial_presence(sh)]
    ed_sec = sum(_shot_duration(sh) for sh in ed_shots)
    if len(ed_shots) < 4 or (ed_sec / total_dur) < 0.25 - 1e-9:
        errors.append(
            f"GATE_EDITORIAL_HUMAN_PRESENCE: Real editorial photography/footage/primary-source evidence appears in "
            f"{len(ed_shots)} shots / {100 * ed_sec / total_dur:.1f}% of runtime (v19 requires >= 4 shots AND >= 25%)"
        )

    photo_shots = [sh for sh in shots if _has_real_photo_or_footage(sh)]
    photo_sec = sum(_shot_duration(sh) for sh in photo_shots)
    if len(photo_shots) < 4 or (photo_sec / total_dur) < 0.20 - 1e-9:
        errors.append(
            f"GATE_REAL_PHOTO_CUTS: Genuine real-photo/footage cuts appear in {len(photo_shots)} shots / "
            f"{100 * photo_sec / total_dur:.1f}% of runtime (v19 requires >= 4 shots AND >= 20% runtime; charts do not count)"
        )

    plain_sec = sum(_shot_duration(sh) for sh in shots if _is_plain_visual_explainer(sh))
    if (plain_sec / total_dur) > 0.35 + 1e-9:
        errors.append(
            f"GATE_EXPLAINER_MONOTONY_CAP: Plain 2-icon `visual_explainer_stage` occupies {100 * plain_sec / total_dur:.1f}% "
            f"of runtime (v19 cap <= 35%; mix in real editorial photography, clean devices, charts, or primary documents)"
        )

    for is_plain, group in groupby(_is_plain_visual_explainer(sh) for sh in shots):
        if is_plain:
            streak = len(list(group))
            if streak >= 3:
                errors.append(
                    f"GATE_EXPLAINER_MONOTONY_CAP: {streak} consecutive plain `visual_explainer_stage` shots (v19 max 2)"
                )
    return errors


def _v19_cognitive_pacing_errors(shots: list[dict[str, Any]]) -> list[str]:
    """Enforce v19 Cognitive Pacing (Sweller/Cowan): protect working memory on hard beats & punchy speed on short cuts."""
    errors: list[str] = []
    for sh in shots:
        sid = str(sh.get("shotId") or "?")
        kind = str(sh.get("shotKind") or sh.get("shotType") or "")
        dur = _shot_duration(sh)
        payload = sh.get("payload") or {}
        cog = sh.get("cognitiveLoad")
        if cog is not None and str(cog) not in VALID_COGNITIVE_LOADS:
            errors.append(
                f"GATE_COGNITIVE_PACING: `{sid}` has invalid cognitiveLoad `{cog}` (must be low | medium | high)"
            )
            continue

        if cog == "high":
            if kind == "shiki_code_diff_stage" and dur <= 4.5:
                code_lines = [ln for ln in str(payload.get("code") or "").splitlines() if ln.strip()]
                if len(code_lines) > 7:
                    errors.append(
                        f"GATE_COGNITIVE_PACING: `{sid}` (`high` load code shot, {dur:.2f}s <= 4.5s) has {len(code_lines)} non-empty lines (max 7 so eyes can parse)"
                    )
            if kind == "data_story_chart" and str(payload.get("chartStyle") or "bars") == "bars" and dur <= 4.5:
                pts = payload.get("points") or []
                if len(pts) > 4:
                    errors.append(
                        f"GATE_COGNITIVE_PACING: `{sid}` (`high` load chart, {dur:.2f}s <= 4.5s) has {len(pts)} bars (Cowan limit max 4)"
                    )

        if cog == "low" and dur > 6.5:
            has_beats = bool(
                len(payload.get("beats") or []) >= 2
                or len(payload.get("screens") or []) >= 2
                or len(payload.get("points") or []) >= 2
            )
            if not has_beats:
                errors.append(
                    f"GATE_COGNITIVE_PACING: `{sid}` (`low` load satire/hook) lasts {dur:.2f}s (> 6.5s without >=2 internal beats)"
                )

        if dur > 0 and dur < 2.2:
            headline = str(payload.get("headline") or (sh.get("overlay") or {}).get("headline") or "").strip()
            h_words = _word_tokens(headline)
            if len(h_words) > 6:
                errors.append(
                    f"GATE_COGNITIVE_PACING: `{sid}` lasts only {dur:.2f}s (< 2.2s) with {len(h_words)}-word headline '{headline}' (max 6 words for rapid legibility)"
                )
    return errors


def _is_plain_visual_explainer(shot: dict[str, Any]) -> bool:
    if str(shot.get("shotKind") or shot.get("shotType") or "") != "visual_explainer_stage":
        return False
    payload = shot.get("payload") or {}
    return not (payload.get("actorMediaKey") or payload.get("backdropPhotoKey"))


def _has_character_actor(shot: dict[str, Any]) -> bool:
    kind = str(shot.get("shotKind") or shot.get("shotType") or "")
    if kind in CHARACTER_SHOT_KINDS:
        return True
    payload = shot.get("payload") or {}
    return kind == "visual_explainer_stage" and bool(payload.get("actorMediaKey"))


def _has_real_photo_or_footage(shot: dict[str, Any]) -> bool:
    kind = str(shot.get("shotKind") or shot.get("shotType") or "")
    if kind in PHOTO_FOOTAGE_SHOT_KINDS:
        return True
    payload = shot.get("payload") or {}
    return bool(payload.get("backdropPhotoKey") or payload.get("backdropImageKey"))


def _v18_creativity_errors(shots: list[dict[str, Any]], total_dur: float) -> list[str]:
    """Enforce v18 script-driven creativity: animated characters + multi-cut real photography + anti-monotony."""
    errors: list[str] = []
    if len(shots) < 8 or total_dur < 45.0:
        return errors

    char_shots = [sh for sh in shots if _has_character_actor(sh)]
    char_sec = sum(_shot_duration(sh) for sh in char_shots)
    if len(char_shots) < 2 or (char_sec / total_dur) < 0.12 - 1e-9:
        errors.append(
            f"GATE_CHARACTER_STORYTELLING: Animated character storytelling appears in {len(char_shots)} shots / "
            f"{100 * char_sec / total_dur:.1f}% of runtime (v18 requires >= 2 shots AND >= 12% via `skeletal_rig_stage` "
            f"or `visual_explainer_stage.actorMediaKey`)"
        )

    photo_shots = [sh for sh in shots if _has_real_photo_or_footage(sh)]
    photo_sec = sum(_shot_duration(sh) for sh in photo_shots)
    if len(photo_shots) < 4 or (photo_sec / total_dur) < 0.20 - 1e-9:
        errors.append(
            f"GATE_REAL_PHOTO_CUTS: Genuine real-photo/footage cuts appear in {len(photo_shots)} shots / "
            f"{100 * photo_sec / total_dur:.1f}% of runtime (v18 requires >= 4 shots AND >= 20% runtime; charts do not count)"
        )

    plain_sec = sum(_shot_duration(sh) for sh in shots if _is_plain_visual_explainer(sh))
    if (plain_sec / total_dur) > 0.35 + 1e-9:
        errors.append(
            f"GATE_EXPLAINER_MONOTONY_CAP: Plain 2-icon `visual_explainer_stage` occupies {100 * plain_sec / total_dur:.1f}% "
            f"of runtime (v18 cap <= 35%; mix in animated characters, real-photo backdrops, or richer stages)"
        )

    for is_plain, group in groupby(_is_plain_visual_explainer(sh) for sh in shots):
        if is_plain:
            streak = len(list(group))
            if streak >= 3:
                errors.append(
                    f"GATE_EXPLAINER_MONOTONY_CAP: {streak} consecutive plain `visual_explainer_stage` shots (v18 max 2)"
                )
    return errors


def _shot_duration(shot: dict[str, Any]) -> float:
    start = float(shot.get("startSec") or 0.0)
    end_raw = shot.get("endSec")
    end = float(end_raw) if end_raw is not None else (start + float(shot.get("durationSec") or 0.0))
    return max(0.0, end - start)


def _match_allegory_forbidden(text: str) -> list[str]:
    low = (text or "").lower()
    hits: list[str] = []
    for term in ALLEGORY_FORBIDDEN_ECON_TERMS:
        needle = term.strip().lower()
        if not needle:
            continue
        if re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", low):
            hits.append(term)
    return hits


def _episode_duration(timeline: dict[str, Any], radio_cut: dict[str, Any] | None = None) -> float:
    shots = timeline.get("shots") or []
    return float(timeline.get("totalDurationSec") or (radio_cut or {}).get("totalDurationSec")
                 or sum(_shot_duration(shot) for shot in shots))


def _transition_values(shot: dict[str, Any], *, include_splice: bool = True) -> set[str]:
    payload = shot.get("payload") or {}
    overlay = payload.get("transitionFx")
    if overlay is None:
        overlay = shot.get("transitionFx")
    if overlay is None:
        overlay = shot.get("transitionIn")
    values = {overlay} if overlay in RENDERED_TRANSITION_OVERLAYS else set()
    splice = str(shot.get("transitionIn") or "cut")
    if include_splice and splice != "cut" and float(shot.get("transitionDurSec") or 0.0) > 0.02:
        transition = XFADE_ALIASES.get(splice, splice)
        values.add(transition if transition in XFADE_TRANSITIONS else "fade")
    return values


VIRAL_SVG_CORE_KINDS = {
    "visual_explainer_stage", "animated_svg_stage", "data_story_chart",
    "evidence_cutout_stage", "shiki_code_diff_stage", "tilted_document_spotlight",
    "flow_ledger_stage",
}


def _is_viral_svg_explainer(genre_profile: Any) -> bool:
    return str(genre_profile or "").strip().lower() == "viral-svg-explainer"


def _is_paper_cutout_puppet(genre_profile: Any) -> bool:
    return str(genre_profile or "").strip().lower() == "paper-cutout-puppet"


def _is_kurzgesagt_vector(genre_profile: Any) -> bool:
    return str(genre_profile or "").strip().lower() == "kurzgesagt-vector"


def _kurzgesagt_vector_errors(shots: list[dict[str, Any]], total_dur: float) -> list[str]:
    errors: list[str] = []
    if not shots or total_dur <= 0:
        return errors
    vec_shots = [
        sh for sh in shots
        if str(sh.get("shotKind") or "") in ("paper_diorama_stage", "kurz_vector_stage", "openbone_rig_stage", "godot_world_stage", "svg_puppet_stage")
    ]
    vec_sec = sum(_shot_duration(sh) for sh in vec_shots)
    if (vec_sec / total_dur) < 0.40 - 1e-9:
        errors.append(
            f"GATE_KURZ_STAGE_PRESENCE: Vector animation stages cover {100 * vec_sec / total_dur:.1f}% "
            "(kurzgesagt-vector requires >= 40% across paper_diorama_stage / kurz_vector_stage / svg_puppet_stage)"
        )
    return errors


def _schema_major_int(schema_version: Any) -> int:
    head = str(schema_version or "").split(".", 1)[0]
    return int(head) if head.isdecimal() else 0


def _paper_cutout_puppet_errors(
    shots: list[dict[str, Any]],
    total_dur: float,
    *,
    schema_version: Any = None,
) -> list[str]:
    """Enforce Stack-3 Paper-Cutout Puppet Theater craft lock (v23.0): real puppet casts, 2.5D depth, camera cuts, story FX."""
    errors: list[str] = []
    if not shots or total_dur <= 0:
        return errors
    sv_major = _schema_major_int(schema_version)
    puppet_shots = [
        sh for sh in shots
        if str(sh.get("shotKind") or "") in ("paper_cutout_puppet_stage", "svg_puppet_stage", "openbone_rig_stage")
    ]
    collage_shots = [sh for sh in shots if str(sh.get("shotKind") or "") == "torn_paper_collage_stage"]
    evidence_shots = [
        sh for sh in shots
        if str(sh.get("shotKind") or "") in ("cutting_mat_evidence_stage", "editorial_line_chart_stage", "data_story_chart")
    ]
    hero_collage_sec = sum(_shot_duration(sh) for sh in (puppet_shots + collage_shots))
    min_presence = 0.35 if sv_major >= 26 else 0.45
    if (hero_collage_sec / total_dur) < min_presence - 1e-9:
        errors.append(
            f"GATE_PUPPET_STAGE_PRESENCE: Collage/puppet stages cover {100 * hero_collage_sec / total_dur:.1f}% "
            f"(paper-cutout-puppet requires >= {int(min_presence * 100)}%)"
        )
    for sh in [s for s in shots if str(s.get("shotKind") or "") == "paper_cutout_puppet_stage"]:
        sid = str(sh.get("shotId") or "?")
        actors = (sh.get("payload") or {}).get("actors") or []
        char_actors = [a for a in actors if isinstance(a, dict) and a.get("role") != "setpiece"]
        if not actors:
            errors.append(f"GATE_PUPPET_ACTORS: `{sid}` paper_cutout_puppet_stage requires >=1 actor cutout")
        elif len(char_actors) > 3 or len(actors) > 5:
            errors.append(
                f"GATE_PUPPET_ACTORS: `{sid}` has {len(char_actors)} characters / {len(actors)} total actors "
                f"(max 3 characters and 5 total actors including setpieces for visual clarity)"
            )

    # v26.0 Million-View Collage + Documentary Economy Laws (learned from 6 multi-million-view teardowns!):
    if sv_major >= 26 and total_dur >= 45.0:
        min_shots = 10 if total_dur >= 90.0 else 6
        if len(shots) < min_shots:
            errors.append(
                f"GATE_V26_MILLION_VIEW_PACING: Only {len(shots)} shots across {total_dur:.1f}s "
                f"(v26 requires >={min_shots} fast visual beats so no scene stagnates for 15+ seconds)"
            )
        distinct_cutouts: set[str] = set()
        distinct_bgs: set[str] = set()
        for sh in shots:
            pl = sh.get("payload") or {}
            bg = str(pl.get("backdropImageKey") or pl.get("mediaKey") or "").strip()
            if bg:
                distinct_bgs.add(bg)
            for lyr in (pl.get("layers") or []):
                if isinstance(lyr, dict) and lyr.get("mediaKey"):
                    distinct_cutouts.add(str(lyr["mediaKey"]))
            for a in (pl.get("actors") or []):
                if isinstance(a, dict):
                    for ex in (a.get("expressions") or []):
                        if isinstance(ex, dict) and ex.get("mediaKey"):
                            distinct_cutouts.add(str(ex["mediaKey"]))
                    svg_key = str(a.get("svgKey") or a.get("puppetId") or "").strip()
                    if svg_key:
                        distinct_cutouts.add(svg_key)
                        for pk in (a.get("poses") or []):
                            if isinstance(pk, dict):
                                pose_tag = f"{svg_key}:{pk.get('pose') or 'idle'}:{pk.get('expression') or 'calm'}"
                                distinct_cutouts.add(pose_tag)
        if len(distinct_cutouts) < 5:
            errors.append(
                f"GATE_V26_CUTOUT_DIVERSITY: Only {len(distinct_cutouts)} distinct cutout illustrations "
                f"(v26 requires >=5 Perchance gouache cutouts across the fable)"
            )
        if len(distinct_bgs) < 4:
            errors.append(
                f"GATE_PUPPET_VISUAL_VARIETY: Only {len(distinct_bgs)} distinct backdrops/photos across episode "
                f"(v26 requires >=4 fresh scenes + real documentary photography)"
            )
        if not evidence_shots:
            errors.append(
                "GATE_V26_EDITORIAL_EVIDENCE: v26 economy episodes require >=1 `cutting_mat_evidence_stage` "
                "or `editorial_line_chart_stage` (How Money Works / Vox evidence desk)"
            )
        return errors

    # v23.0 Craft Lock: permanently ban flat 1-angle static wide puppet shows!
    if sv_major >= 23 and total_dur >= 45.0 and puppet_shots:
        has_camera_rig = any(
            len((sh.get("payload") or {}).get("cameraKeyframes") or []) >= 2
            for sh in puppet_shots
        )
        has_depth_or_weather = any(
            bool((sh.get("payload") or {}).get("foregroundLayers"))
            or str((sh.get("payload") or {}).get("weather") or "none") != "none"
            or bool((sh.get("payload") or {}).get("lightningAtSec"))
            for sh in puppet_shots
        )
        has_staging_fx = any(
            bool((sh.get("payload") or {}).get("storyFx"))
            or any(
                isinstance(a, dict) and a.get("buildAtSec") is not None
                for a in ((sh.get("payload") or {}).get("actors") or [])
            )
            for sh in puppet_shots
        )
        if not has_camera_rig:
            errors.append(
                "GATE_PUPPET_CRAFT_LOCK: v23 paper-cutout-puppet episode >= 45s requires >=1 shot with `cameraKeyframes` (>=2 camera angles/moves)"
            )
        if not has_depth_or_weather:
            errors.append(
                "GATE_PUPPET_CRAFT_LOCK: v23 paper-cutout-puppet episode >= 45s requires >=1 shot with `foregroundLayers`, `weather`, or `lightningAtSec`"
            )
        if not has_staging_fx:
            errors.append(
                "GATE_PUPPET_CRAFT_LOCK: v23 paper-cutout-puppet episode >= 45s requires >=1 shot with `storyFx` or progressive `buildAtSec` setpiece"
            )

    # v24.0 Label Clutter & Minimalism Lock: labels introduce characters/concepts ONCE, never spam the screen!
    if _schema_major_int(schema_version) >= 24:
        for sh in puppet_shots:
            sid = str(sh.get("shotId") or "?")
            pl = sh.get("payload") or {}
            pops = pl.get("sfxPops") or []
            if len(pops) > 2:
                errors.append(f"GATE_PUPPET_LABEL_CLUTTER: `{sid}` has {len(pops)} sfxPops (max 2 per shot)")
            actors = pl.get("actors") or []
            persistent_count = sum(
                1 for a in actors if isinstance(a, dict) and (
                    a.get("persistNameTag") or any(isinstance(e, dict) and e.get("persistTag") for e in (a.get("expressions") or []))
                )
            )
            if persistent_count > 1:
                errors.append(
                    f"GATE_PUPPET_LABEL_CLUTTER: `{sid}` has {persistent_count} permanently pinned actor labels "
                    f"(max 1; let intro badges auto-dismiss after 2.2s)"
                )

    # v25.0 Anti-Stiff / Anti-Sparse Puppet Laws:
    # Enforce Perchance multi-pose richness, fluid animation life, topic-matched free photo diversity,
    # and free SVG/Lottie prop enrichment!
    if _schema_major_int(schema_version) >= 25 and total_dur >= 45.0 and puppet_shots:
        distinct_char_poses: set[str] = set()
        distinct_backdrops: set[str] = set()
        prop_visual_count = 0
        long_puppet_shots = 0
        animated_long_shots = 0

        for sh in shots:
            pl = sh.get("payload") or {}
            bg = str(pl.get("backdropImageKey") or pl.get("mediaKey") or "").strip()
            if bg:
                distinct_backdrops.add(bg)

        for sh in puppet_shots:
            pl = sh.get("payload") or {}
            dur = _shot_duration(sh)
            actors = [a for a in (pl.get("actors") or []) if isinstance(a, dict)]
            prop_visual_count += len(pl.get("floatingProps") or [])
            has_life = False

            for a in actors:
                role = str(a.get("role") or "character")
                ap = a.get("attachedProp")
                if isinstance(ap, dict) and (ap.get("svgKey") or ap.get("lottieKey") or ap.get("mediaKey")):
                    prop_visual_count += 1
                exprs = [e for e in (a.get("expressions") or []) if isinstance(e, dict)]
                if role != "setpiece":
                    for e in exprs:
                        mk = str(e.get("mediaKey") or "").strip()
                        if mk:
                            distinct_char_poses.add(mk)
                        for ck in (e.get("poseCycleKeys") or []):
                            ck_s = str(ck or "").strip()
                            if ck_s:
                                distinct_char_poses.add(ck_s)
                        if len(e.get("poseCycleKeys") or []) >= 2:
                            has_life = True
                    if len(exprs) >= 2 or len(a.get("keyframes") or []) >= 2:
                        has_life = True
            if dur >= 5.0:
                long_puppet_shots += 1
                if has_life:
                    animated_long_shots += 1

        if len(distinct_char_poses) < 6:
            errors.append(
                f"GATE_PUPPET_POSE_DIVERSITY: Only {len(distinct_char_poses)} distinct character pose assets "
                f"(v25 requires >= 6 via Perchance AI multi-pose batching — never freeze 1-2 static poses!)"
            )
        if long_puppet_shots > 0 and (animated_long_shots / float(long_puppet_shots)) < 0.60 - 1e-9:
            errors.append(
                f"GATE_PUPPET_ANIMATION_LIFE: Only {animated_long_shots}/{long_puppet_shots} puppet shots >=5s "
                f"use poseCycleKeys, expression swaps, or stage keyframes (v25 requires >= 60% lively motion)"
            )
        if len(distinct_backdrops) < 4:
            errors.append(
                f"GATE_PUPPET_VISUAL_VARIETY: Only {len(distinct_backdrops)} distinct backdrops/photos across episode "
                f"(v25 requires >= 4 fresh Perchance scenes + topic-matched free Wikimedia/Openverse/Pexels photos)"
            )
        if prop_visual_count < 2:
            errors.append(
                f"GATE_PUPPET_FREE_PROPS_RICHNESS: Only {prop_visual_count} visual props/SVG/Lottie overlays "
                f"(v25 requires >= 2 free Iconify SVGs, Lottie animations, or attached/floating props)"
            )
    return errors


def _viral_svg_microbeat_errors(shots: list[dict[str, Any]], total_dur: float) -> list[str]:
    """Enforce Stack-2 viral-svg-explainer (@diepykien/@tienvetuiai): fast SVG motion & micro-beat rhythm, zero stock-photo bloat."""
    errors: list[str] = []
    if not shots or total_dur <= 0:
        return errors
    core_sec = sum(_shot_duration(sh) for sh in shots if str(sh.get("shotKind") or "") in VIRAL_SVG_CORE_KINDS)
    if (core_sec / total_dur) < 0.50 - 1e-9:
        errors.append(
            f"GATE_VIRAL_SVG_MICROBEAT: Core SVG/motion/evidence stages cover only {100 * core_sec / total_dur:.1f}% "
            f"of runtime (viral-svg-explainer requires >= 50%)"
        )
    for sh in shots:
        sid = str(sh.get("shotId") or "?")
        dur = _shot_duration(sh)
        pl = sh.get("payload") or {}
        if dur > 5.5:
            beat_marks = sum([
                1 if pl.get("stampAtSec") is not None else 0,
                1 if pl.get("strikeHeadlineAtSec") is not None else 0,
                1 if pl.get("highlightAtSec") is not None else 0,
                len([it for it in (pl.get("items") or []) if isinstance(it, dict) and (it.get("revealAtSec") is not None or it.get("appearAtSec") is not None)]),
                len(pl.get("points") or []),
            ])
            if beat_marks < 2:
                errors.append(
                    f"GATE_VIRAL_SVG_MICROBEAT: `{sid}` holds for {dur:.2f}s (> 5.5s without >=2 internal micro-beat reveals)"
                )
    return errors


def _episode_mix_errors(shots: list[dict[str, Any]], total_dur: float, strict: bool, *, genre_profile: Any = None) -> list[str]:
    errors: list[str] = []
    if not strict and len(shots) < 6:
        return errors
    viral_svg = _is_viral_svg_explainer(genre_profile)
    puppet_doc = _is_paper_cutout_puppet(genre_profile)
    kurz_vec = _is_kurzgesagt_vector(genre_profile)

    # Timeline order is authoritative. Montage internal cuts count toward transition variety.
    kinds = [str(shot.get("shotKind") or shot.get("shotType") or "") for shot in shots]
    for kind, group in groupby(kinds):
        count = len(list(group))
        if (
            (viral_svg and kind == "visual_explainer_stage")
            or (puppet_doc and kind in ("paper_diorama_stage", "paper_cutout_puppet_stage", "torn_paper_collage_stage", "svg_puppet_stage", "openbone_rig_stage"))
            or (kurz_vec and kind in ("paper_diorama_stage", "kurz_vector_stage", "openbone_rig_stage", "godot_world_stage", "svg_puppet_stage"))
        ):
            continue
        if kind and count >= 4:
            errors.append(f"GATE_CONSECUTIVE_STAGE_MONOTONY: {count} consecutive `{kind}` shots (max 3)")

    transitions: set[str] = set()
    for index, shot in enumerate(shots):
        transitions.update(_transition_values(shot, include_splice=index > 0))
        if shot.get("shotKind") == "kinetic_beat_montage":
            for beat in (shot.get("payload") or {}).get("beats") or []:
                transitions.update(_transition_values(beat, include_splice=False))
    if len(transitions) < 3:
        errors.append(f"GATE_TRANSITION_VARIETY: Only {len(transitions)} distinct rendered non-cut transitions (min 3)")

    if not viral_svg and not puppet_doc and not kurz_vec and total_dur > 0 and (strict or total_dur >= 30.0):
        explainer_sec = sum(_shot_duration(shot) for shot, kind in zip(shots, kinds)
                            if kind == "visual_explainer_stage")
        real_media_sec = sum(_shot_duration(shot) for shot, kind in zip(shots, kinds)
                             if kind in REAL_MEDIA_SHOT_KINDS)
        if explainer_sec / total_dur > 0.55 + 1e-9:
            errors.append(
                f"GATE_STAGE_DOMINANCE: `visual_explainer_stage` occupies {100 * explainer_sec / total_dur:.1f}% of runtime (> 55% cap)"
            )
        if real_media_sec / total_dur < 0.20 - 1e-9:
            errors.append(
                f"GATE_REAL_MEDIA_MIX: Non-explainer visual worlds occupy {100 * real_media_sec / total_dur:.1f}% of runtime (min 20%)"
            )
    return errors


def _impact_sync_errors(
    shots: list[dict[str, Any]],
    script: dict[str, Any],
    radio_cut: dict[str, Any],
    strict: bool = False,
) -> list[str]:
    if not strict and len(shots) < 6:
        return []
    if "sfxCuesResolved" not in radio_cut and "sfxCues" not in script:
        return []

    # Use actual mixed timestamps when available, including an explicitly empty resolved list.
    # Authored cues use the same anchor grammar as timeline compilation.
    timing = {**radio_cut}
    timing.setdefault("totalDurationSec", sum(_shot_duration(shot) for shot in shots))
    resolve = make_anchor_resolver(timing)
    cue_times: list[float] = []
    if "sfxCuesResolved" in radio_cut:
        cue_times = [float(cue["at_sec"]) for cue in radio_cut.get("sfxCuesResolved") or [] if "at_sec" in cue]
    else:
        for cue in script.get("sfxCues") or []:
            try:
                at = resolve(cue["at"], cue.get("offsetSec", 0.0))
            except (KeyError, ValueError, TypeError):
                continue
            default_pre = 0.14 if (cue.get("slot") in {"clean-whoosh", "whoosh-high", "paper-rustle", "riser-tension"}
                                   or cue.get("stack") in {"transition-3band", "impact-3band"}) else 0.0
            cue_times.append(max(0.0, at - float(cue.get("preLeadSec", default_pre))))

    silences: list[tuple[float, float]] = []
    for drop in radio_cut.get("hardSilenceDrops", script.get("hardSilenceDrops")) or []:
        if "start_sec" in drop and "end_sec" in drop:
            silences.append((float(drop["start_sec"]), float(drop["end_sec"])))
        else:
            try:
                start = resolve(drop["start"], drop.get("startOffsetSec", 0.0))
                end = (resolve(drop["end"], drop.get("endOffsetSec", 0.0)) if "end" in drop
                       else start + float(drop.get("durationSec", 0.45)))
            except (KeyError, ValueError, TypeError):
                continue
            silences.append((start, end))

    errors: list[str] = []
    for shot in shots:
        start = float(shot.get("startSec", 0.0))
        payload = shot.get("payload") or {}
        overlay = shot.get("overlay") or {}
        events: list[tuple[str, float]] = []
        if payload.get("stamp"):
            events.append(("stamp", start + float(payload.get("stampAtSec", 0.65))))
        if overlay.get("style") == "stamp-slam" and overlay.get("headline"):
            events.append(("stamp-slam", start + float(overlay.get("appearAtSec", 0.08))))
        impact = payload.get("impactFx") or {}
        if impact.get("kind") in IMPACT_FX_KINDS:
            events.append((impact["kind"], start + float(impact.get("atSec", DEFAULT_IMPACT_AT_SEC))))
        for transition in sorted(_transition_values(shot) & EXPLOSIVE_TRANSITIONS):
            events.append((transition, start))
        for kind, at in events:
            if any(lo <= at < hi for lo, hi in silences):
                continue
            if not any(abs(cue - at) <= 0.55 + 1e-9 for cue in cue_times):
                errors.append(
                    f"GATE_SFX_VISUAL_IMPACT_SYNC: `{shot.get('shotId', '?')}` {kind} at {at:.3f}s has no SFX cue within +/-0.55s"
                )
    return errors


def _word_tokens(text: str) -> list[str]:
    return re.findall(r"[\w$%'-]+", (text or "").lower())


def _split_sentences(text: str) -> list[str]:
    raw = re.split(r"[.!?]+", text or "")
    return [s.strip() for s in raw if len(_word_tokens(s)) >= 1]


def validate_script_gates(script_spec: dict[str, Any], *, timeline: dict[str, Any] | None = None,
                          radio_cut: dict[str, Any] | None = None, strict: bool = False) -> dict[str, Any]:
    """Run deterministic script-craft gates (Jeltema Hook + Kallaway Rhythm/Dance + Runia Spine)."""
    errors: list[str] = []
    warnings: list[str] = []

    lines = script_spec.get("lines") or []
    if not lines:
        return {"ok": False, "errors": ["GATE_SCRIPT_EMPTY: script has 0 lines"], "warnings": []}

    full_text = " ".join(str(l.get("text") or "") for l in lines)
    first_line_low = str(lines[0].get("text") or "").lower()

    # 0. Strict v10 Ban on robotic `edge-tts` + v17 Expressive TTS Lock (forbid flat Kokoro on sarcastic/dramatic scripts)
    voice_prov = str(((script_spec.get("voice") or {}).get("provider") or "")).lower().strip()
    if voice_prov == "edge-tts":
        errors.append("GATE_NO_EDGE_TTS: `edge-tts` is strictly banned (robotic cadence). Use `gemini-tts`, `elevenlabs`, or `human_wav`.")
    expressive_modes = {"sarcastic-punch", "disbelief-escalation", "dramatic-whisper", "hyped-hook"}
    used_expressive = sorted({
        str(l.get("deliveryMode") or "").strip().lower()
        for l in lines
        if str(l.get("deliveryMode") or "").strip().lower() in expressive_modes
    })
    if voice_prov in ("kokoro", "kokoro-local") and used_expressive:
        errors.append(
            f"GATE_FLAT_TTS_EMOTION: Provider `{voice_prov}` cannot act expressive delivery modes {used_expressive} "
            f"(speed-only modulation sounds flat). Use `gemini-tts` (free AI Studio with emotion prompts), `elevenlabs`, or `human_wav`."
        )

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
            if min(win3) >= 4 and max(win3) - min(win3) <= 1 and max(win3) <= 10:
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

    # Check declared moods against the same catalog and resolver used for mixing.
    music_slots = set()
    for cue in script_spec.get("musicCues") or []:
        slot = str(cue.get("slot") or "")
        mood = str(cue.get("mood") or "").strip().lower()
        if mood:
            from studio_sound_engine import VERIFIED_STUDIO_AUDIO, resolve_music_slot_for_mood

            resolved = slot or resolve_music_slot_for_mood(mood, script_spec.get("genreProfile"))
            track = VERIFIED_STUDIO_AUDIO.get(resolved, {})
            if track.get("kind") != "music" or mood not in track.get("moods", []):
                errors.append(f"GATE_MUSIC_MOOD_COHERENCE: music slot `{resolved}` does not match mood `{mood}`")
            slot = resolved
        if slot:
            music_slots.add(slot)

    for cue in script_spec.get("sfxCues") or []:
        gain_db = float(cue.get("gainDb", -17.0))
        max_db = CLIMAX_SFX_MAX_GAIN_DB if cue.get("climaxImpact") else SFX_MAX_GAIN_DB
        if gain_db > max_db:
            label = cue.get("slot") or cue.get("stack") or "unnamed"
            errors.append(f"GATE_SFX_HOT_GAIN: `{label}` requests {gain_db:g} dB (ceiling {max_db:g} dB)")

    # Multi-Mood Music Spotting Check (for sequences >= 25s)
    if len(lines) >= 6 and len(music_slots) < 2:
        warnings.append("GATE_SINGLE_MUSIC_BED: Consider >=2 contrasting music cues or silence drops for dynamic arc")

    # 6. Framework v7+ Environmental Ambience Bus Gate + v23 Puppet Audio World Lock
    sv = str(script_spec.get("schemaVersion") or "")
    sv_major = _schema_major_int(sv)
    is_v7 = sv.startswith("7.") or sv.startswith("8.") or sv.startswith("9.")
    if is_v7 and not script_spec.get("noAmbienceOk"):
        if len(script_spec.get("ambienceCues") or []) < 1:
            errors.append(
                "GATE_AMBIENCE_LAYER: v7.0 scripts must include >=1 real commercial-safe `ambienceCues` layer (rain/crowd/room-tone)"
            )
    if _is_paper_cutout_puppet(script_spec.get("genreProfile")) and sv_major >= 23 and not script_spec.get("noAmbienceOk"):
        est_dur = _episode_duration(timeline or {}, radio_cut) if (timeline or radio_cut) else (len(lines) * 4.5)
        if est_dur >= 30.0:
            min_amb = 2 if (sv_major >= 25 and est_dur >= 45.0) else 1
            distinct_amb = {
                str(c.get("slot") or "").strip()
                for c in (script_spec.get("ambienceCues") or [])
                if str(c.get("slot") or "").strip()
            }
            if len(distinct_amb) < min_amb:
                errors.append(
                    f"GATE_PUPPET_AUDIO_WORLD: paper-cutout-puppet requires >={min_amb} distinct environmental `ambienceCues` "
                    f"beds (got {len(distinct_amb)}; e.g. meadow-birds-ambience + storm-wind-ambience)"
                )
            if sv_major >= 25 and est_dur >= 45.0:
                distinct_music = {
                    str(c.get("slot") or "").strip()
                    for c in (script_spec.get("musicCues") or [])
                    if str(c.get("slot") or "").strip()
                }
                if len(distinct_music) < 2:
                    errors.append(
                        f"GATE_PUPPET_AUDIO_WORLD: v25 paper-cutout-puppet >=45s requires >=2 distinct `musicCues` "
                        f"tracks for emotional contrast (got {len(distinct_music)})"
                    )
            distinct_foley = {
                str(c.get("slot") or c.get("stack") or c.get("path") or "").strip()
                for c in (script_spec.get("sfxCues") or [])
                if str(c.get("slot") or c.get("stack") or c.get("path") or "").strip()
            }
            min_foley = 8 if (sv_major >= 25 and est_dur >= 45.0) else 4
            if len(distinct_foley) < min_foley:
                errors.append(
                    f"GATE_PUPPET_AUDIO_WORLD: paper-cutout-puppet requires >={min_foley} distinct physical foley/SFX cues "
                    f"(got {len(distinct_foley)}; use studio_sound_engine slots + free_asset_hunter fetch-sfx)"
                )

    # 7. v24.0 Storytelling Craft Locks: Pure Allegory Cold Open + Adrenaline Hook + Punch-and-Breathe Cadence
    if sv_major >= 24 and len(lines) >= 4:
        first_sent = _split_sentences(str(lines[0].get("text") or ""))
        if first_sent and len(_word_tokens(first_sent[0])) > 20:
            errors.append(
                f"GATE_HOOK_ADRENALINE: Opening hook sentence is {len(_word_tokens(first_sent[0]))} words "
                f"(v24 requires a sharp punchy hook <= 20 words to spike adrenaline immediately)"
            )
        if len(lines) >= 6:
            breathing_lines = sum(1 for ln in lines[:-1] if float(ln.get("pauseAfterSec", 0.0)) >= 0.30)
            if breathing_lines < max(2, int(len(lines) * 0.30)):
                errors.append(
                    f"GATE_PUNCH_AND_BREATHE: Only {breathing_lines}/{len(lines)} lines leave >=0.30s breathing room "
                    f"(v24 requires >=30% punch-and-breathe pauses so viewers absorb sharp lines & illustrations)"
                )

    allegory_end = str(script_spec.get("allegoryEndLineId") or "").strip()
    if allegory_end:
        line_ids = {str(ln.get("id") or "") for ln in lines}
        if allegory_end not in line_ids:
            errors.append(f"GATE_ALLEGORY_UNKNOWN_PIVOT: allegoryEndLineId `{allegory_end}` not found in script lines")
        for ln in lines:
            lid = str(ln.get("id") or "")
            if lid == allegory_end:
                break
            hits = _match_allegory_forbidden(str(ln.get("text") or ""))
            if hits:
                errors.append(
                    f"GATE_ALLEGORY_PURE_OPEN: Line `{lid}` inside pure fable cold open leaks economic jargon "
                    f"{hits} before pivot `{allegory_end}` (tell the relatable fable PURE first, then pivot!)"
                )

    # 8. v24.0 Audible M&E Stem Check (never let music + foley silently vanish under VO!)
    if isinstance(radio_cut, dict) and radio_cut.get("musicToVoiceDeltaDb") is not None:
        me_delta = float(radio_cut["musicToVoiceDeltaDb"])
        if me_delta < -14.5:
            errors.append(
                f"GATE_AUDIO_ME_STEM_AUDIBLE: M&E stem (music + foley + ambience) is {me_delta:.1f} dB below VO "
                f"(floor -14.5 dB — raise music/ambience/SFX levels or reduce musicDuckDb!)"
            )

    visual_timeline = timeline or script_spec
    shots = visual_timeline.get("shots") or []
    if shots and allegory_end:
        pre_pivot_ids = set()
        for ln in lines:
            if str(ln.get("id") or "") == allegory_end:
                break
            pre_pivot_ids.add(str(ln.get("id") or ""))
        for sh in shots:
            anchor = str(sh.get("startAnchor") or "")
            is_pre_pivot = anchor in ("0", "0.0", "") or any(anchor == f"line_start:{lid}" for lid in pre_pivot_ids)
            if not is_pre_pivot:
                continue
            pl = sh.get("payload") or {}
            vis_texts = [
                str(pl.get("headline") or ""),
                str(pl.get("twistHeadline") or ""),
                str(pl.get("stamp") or ""),
            ]
            for a in pl.get("actors") or []:
                if isinstance(a, dict):
                    vis_texts.append(str(a.get("nameTag") or ""))
                    if isinstance(a.get("attachedProp"), dict):
                        vis_texts.append(str(a["attachedProp"].get("placardText") or ""))
                    for ex in a.get("expressions") or []:
                        if isinstance(ex, dict):
                            vis_texts.append(str(ex.get("tag") or ""))
            hits = _match_allegory_forbidden(" ".join(vis_texts))
            if hits:
                errors.append(
                    f"GATE_ALLEGORY_PURE_OPEN: Shot `{sh.get('shotId')}` inside pure fable cold open displays "
                    f"economic text {hits} before pivot `{allegory_end}`"
                )
    if shots:
        findings = _impact_sync_errors(shots, script_spec, radio_cut or {}, strict)
        (errors if _enforce_combination_gates(visual_timeline.get("schemaVersion"), strict) else warnings).extend(findings)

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
    try:
        return load_genre_preset(genre_id)
    except FileNotFoundError:
        return None


def validate_shot_specs_schema(project: dict[str, Any]) -> dict[str, Any]:
    """Fast pre-audio static schema gate for `project.shotSpecs`.

    Catches common cheap-model authoring mistakes (`stage` instead of `shotKind`,
    `duration` instead of `startAnchor`/`endAnchor`, unknown or forbidden `shotKind`)
    in <5ms BEFORE any external Gemini TTS request is ever reserved.
    """
    errors: list[str] = []
    warnings: list[str] = []
    raw_specs = project.get("shotSpecs")
    if raw_specs is None:
        return {"ok": True, "shotCount": 0, "errors": [], "warnings": []}
    if not isinstance(raw_specs, list):
        return {"ok": False, "shotCount": 0, "errors": ["GATE_SHOT_SCHEMA: `shotSpecs` must be a JSON array"], "warnings": []}

    genre_preset = _load_genre_profile(project.get("genreProfile"))
    allowed_kinds = set((genre_preset or {}).get("allowedShotKinds") or [])
    forbidden_kinds = set((genre_preset or {}).get("forbiddenShotKinds") or [])

    seen_ids: set[str] = set()
    for idx, sh in enumerate(raw_specs):
        if not isinstance(sh, dict):
            errors.append(f"GATE_SHOT_SCHEMA: shotSpecs[{idx}] must be an object")
            continue
        sid = str(sh.get("shotId") or f"shotSpecs[{idx}]")
        if not sh.get("shotId"):
            errors.append(f"GATE_SHOT_SCHEMA: `{sid}` missing required `shotId`")
        elif sid in seen_ids:
            errors.append(f"GATE_SHOT_SCHEMA: duplicate shotId `{sid}`")
        seen_ids.add(sid)

        kind = str(sh.get("shotKind") or "").strip()
        if not kind:
            wrong_key = "stage" if "stage" in sh else ("shotType" if "shotType" in sh else None)
            hint = f" (found `{wrong_key}: {sh.get(wrong_key)!r}` — rename key to `shotKind`)" if wrong_key else ""
            errors.append(f"GATE_SHOT_SCHEMA: `{sid}` missing required `shotKind`{hint}")
        else:
            if kind not in V7_FRAMEWORK_SHOT_KINDS:
                errors.append(f"GATE_SHOT_SCHEMA: `{sid}` has unsupported `shotKind` `{kind}`")
            if forbidden_kinds and kind in forbidden_kinds:
                errors.append(f"GATE_GENRE_SHOT_FORBIDDEN: `{sid}` uses `{kind}` forbidden by genre `{project.get('genreProfile')}`")
            elif allowed_kinds and kind not in allowed_kinds:
                errors.append(f"GATE_GENRE_SHOT_DISALLOWED: `{sid}` uses `{kind}` not allowed by genre `{project.get('genreProfile')}`")

        if "startAnchor" not in sh or "endAnchor" not in sh:
            dur_hint = " (remove `duration` and use `startAnchor` / `endAnchor` like `line_start:L01`..`end`)" if "duration" in sh else ""
            errors.append(f"GATE_SHOT_SCHEMA: `{sid}` requires both `startAnchor` and `endAnchor`{dur_hint}")

        pl = sh.get("payload")
        if pl is not None and not isinstance(pl, dict):
            errors.append(f"GATE_SHOT_SCHEMA: `{sid}` `payload` must be an object")
            continue
        pl = pl or {}
        if kind == "svg_puppet_stage":
            actors = pl.get("actors")
            if not isinstance(actors, list) or not actors:
                errors.append(f"GATE_SHOT_SCHEMA: `{sid}` svg_puppet_stage requires non-empty `payload.actors` array")
        elif kind == "kurz_vector_stage" and "actor" in pl and "actors" not in pl:
            errors.append(f"GATE_SHOT_SCHEMA: `{sid}` uses `payload.actor` (string) — use `payload.actors: [{{id, svgKey, ...}}]`")

    # v32.0 Creative Direction, Cast, Scenery & Animation Density Gate (runs BEFORE TTS so lazy scripts are blocked free!)
    anim_res = validate_creative_animation_budget(project)
    errors.extend(anim_res["errors"])
    warnings.extend(anim_res["warnings"])

    return {
        "ok": len(errors) == 0,
        "shotCount": len(raw_specs),
        "creativeMetrics": anim_res["metrics"],
        "errors": errors,
        "warnings": warnings,
    }


def validate_creative_animation_budget(project: dict[str, Any], timeline: dict[str, Any] | None = None) -> dict[str, Any]:
    """Enforce rich Kurzgesagt/explainer creative direction: multi-character full-body cast,
    multi-scene backdrops, and high animation/choreography density (zero stiff 2-pose slides).

    Automatically enforced on:
      - Any project with `schemaVersion >= 31.0.0`, OR
      - Any project declaring `creativeBudget` (`minCharacters`, `minScenes`, `minAnimations`).
    """
    errors: list[str] = []
    warnings: list[str] = []
    shots = (timeline.get("shots") if isinstance(timeline, dict) else None) or project.get("shotSpecs") or []
    sv_major = _schema_major_int(project.get("schemaVersion"))
    budget = project.get("creativeBudget") if isinstance(project.get("creativeBudget"), dict) else None
    enforce = sv_major >= 31 or budget is not None

    # v35.0 Pure-SVG Paper-Cutout Diorama Craft Gate (replaces legacy GoAnimate doll-count quotas!)
    has_paper_diorama = any(str(sh.get("shotKind") or "") == "paper_diorama_stage" for sh in shots if isinstance(sh, dict))
    if sv_major >= 35 and has_paper_diorama:
        from validate_paper_svg import validate_paper_svg

        repo_root = Path(__file__).resolve().parents[1]
        diorama_errors: list[str] = []
        color_scripts_seen: set[str] = set()
        diorama_count = 0
        for sh in shots:
            if not isinstance(sh, dict):
                continue
            sid = str(sh.get("shotId") or "?")
            kind = str(sh.get("shotKind") or "")
            pl = sh.get("payload") or {}
            if kind in ("openbone_rig_stage", "godot_world_stage"):
                diorama_errors.append(
                    f"GATE_PAPER_DIORAMA_CRAFT: `{sid}` uses legacy `{kind}` which is forbidden in v35 Paper-Cutout Diorama films!"
                )
                continue
            if kind != "paper_diorama_stage":
                continue
            diorama_count += 1
            if pl.get("colorScript"):
                color_scripts_seen.add(str(pl["colorScript"]))
            d_raw = pl.get("dioramaSvg") or (f"assets/dioramas/{pl['dioramaKey']}.svg" if pl.get("dioramaKey") else "")
            if not d_raw:
                diorama_errors.append(f"GATE_PAPER_DIORAMA_CRAFT: `{sid}` missing `dioramaKey` or `dioramaSvg`")
            else:
                cand = Path(d_raw) if Path(d_raw).is_absolute() else (repo_root / d_raw)
                if not cand.is_file() and timeline and (timeline.get("svgPaths") or {}).get(str(pl.get("dioramaKey") or "")):
                    cand = Path(timeline["svgPaths"][str(pl["dioramaKey"])])
                if cand.is_file():
                    rep = validate_paper_svg(cand)
                    if not rep["ok"]:
                        diorama_errors.append(f"GATE_PAPER_DIORAMA_CRAFT: `{sid}` diorama SVG invalid: {rep['errors'][0]}")
                else:
                    diorama_errors.append(f"GATE_PAPER_DIORAMA_CRAFT: `{sid}` diorama SVG not found: `{d_raw}`")
            for act in pl.get("actors") or []:
                if not isinstance(act, dict):
                    continue
                a_raw = act.get("actorSvg") or (f"assets/cutouts/{act['svgKey']}.svg" if act.get("svgKey") else "")
                if a_raw:
                    acand = Path(a_raw) if Path(a_raw).is_absolute() else (repo_root / a_raw)
                    if not acand.is_file() and timeline and (timeline.get("svgPaths") or {}).get(str(act.get("svgKey") or "")):
                        acand = Path(timeline["svgPaths"][str(act["svgKey"])])
                    if acand.is_file():
                        arep = validate_paper_svg(acand)
                        if not arep["ok"]:
                            diorama_errors.append(f"GATE_PAPER_DIORAMA_CRAFT: `{sid}` actor SVG invalid: {arep['errors'][0]}")
        if diorama_count >= 3 and len(color_scripts_seen) < 2:
            diorama_errors.append(
                f"GATE_PAPER_COLOR_SCRIPT_VARIETY: v35 episode uses only {sorted(color_scripts_seen)} across {diorama_count} dioramas "
                "(vary `colorScript` across acts: gilded_institution, abyssal_ice, storm_amber, vault_crimson, noir_spotlight!)"
            )
        return {
            "ok": len(diorama_errors) == 0,
            "metrics": {"shotCount": len(shots), "dioramaShotCount": diorama_count, "colorScriptCount": len(color_scripts_seen)},
            "errors": diorama_errors,
            "warnings": [],
        }

    cast_ids: set[str] = set()
    for c in project.get("castManifest") or []:
        if isinstance(c, dict) and (c.get("id") or c.get("svgKey")):
            cast_ids.add(str(c.get("id") or c.get("svgKey")))

    used_actor_ids: set[str] = set()
    used_scenes: set[str] = set()
    animation_beats = 0
    frozen_shots: list[str] = []

    for sh in shots:
        if not isinstance(sh, dict):
            continue
        sid = str(sh.get("shotId") or "?")
        kind = str(sh.get("shotKind") or "")
        pl = sh.get("payload") or {}
        if not isinstance(pl, dict):
            continue

        scene_key = (
            str(pl.get("scenePreset") or "")
            or str(pl.get("backdropImageKey") or "")
            or (f"world:{kind}:{pl.get('title') or pl.get('physicsPreset') or sid}" if kind in ("godot_world_stage", "cutting_mat_evidence_stage", "editorial_line_chart_stage") else "")
        )
        if scene_key:
            used_scenes.add(scene_key)

        shot_beats = 0
        if pl.get("metaphor"):
            shot_beats += 3
        if pl.get("particlePreset"):
            shot_beats += 1
        if pl.get("physicsPreset"):
            shot_beats += 2
        if pl.get("inlineChart"):
            shot_beats += 1
        cam_kfs = pl.get("cameraKeyframes") or []
        if isinstance(cam_kfs, list) and len(cam_kfs) >= 2:
            shot_beats += len(cam_kfs)
        props = pl.get("props") or []
        if isinstance(props, list):
            shot_beats += len(props)

        actors = pl.get("actors") or []
        if kind == "openbone_rig_stage" and not actors and (pl.get("svgKey") or pl.get("obonePath")):
            used_actor_ids.add(str(pl.get("svgKey") or pl.get("obonePath")))
            shot_beats += 2

        for act in actors:
            if not isinstance(act, dict):
                continue
            akey = str(act.get("svgKey") or act.get("puppetId") or act.get("id") or "").strip()
            if akey:
                used_actor_ids.add(akey)
            poses = act.get("poses") or []
            if isinstance(poses, list) and poses:
                shot_beats += len(poses)
                prev_x = act.get("xPct")
                prev_expr = None
                for pk in poses:
                    if not isinstance(pk, dict):
                        continue
                    if pk.get("action") and pk.get("action") != "breathe-alive":
                        shot_beats += 1
                    if pk.get("emblem"):
                        shot_beats += 1
                    if pk.get("xPct") is not None and prev_x is not None and pk.get("xPct") != prev_x:
                        shot_beats += 1
                    if pk.get("xPct") is not None:
                        prev_x = pk.get("xPct")
                    if pk.get("expression") and prev_expr and pk.get("expression") != prev_expr:
                        shot_beats += 1
                    if pk.get("expression"):
                        prev_expr = pk.get("expression")
            elif act.get("action") or act.get("animation"):
                shot_beats += 2

        animation_beats += shot_beats
        if kind in ("svg_puppet_stage", "kurz_vector_stage") and shot_beats < 2:
            frozen_shots.append(sid)

    all_chars = used_actor_ids | cast_ids
    metrics = {
        "declaredCastCount": len(cast_ids),
        "activeActorCount": len(used_actor_ids),
        "uniqueCharacterCount": len(all_chars),
        "uniqueSceneCount": len(used_scenes),
        "animationBeatCount": animation_beats,
        "shotCount": len(shots),
    }

    if not enforce or not shots:
        return {"ok": True, "metrics": metrics, "errors": [], "warnings": []}

    # Determine required budgets (explicit `creativeBudget` overrides defaults; otherwise scales with shot count)
    min_chars = int((budget or {}).get("minCharacters") or min(12, max(3, len(shots) // 2 + 1)))
    min_scenes = int((budget or {}).get("minScenes") or min(10, max(3, (len(shots) + 1) // 2)))
    min_anims = int((budget or {}).get("minAnimations") or max(12, len(shots) * 4))

    if len(used_actor_ids) < min_chars:
        errors.append(
            f"GATE_CAST_AND_SCENE_BUDGET: Only {len(used_actor_ids)} active distinct characters animated "
            f"(requires >= {min_chars}; declare full-body characters in `castManifest` and animate them across `shotSpecs`!)"
        )
    if len(used_scenes) < min_scenes:
        errors.append(
            f"GATE_CAST_AND_SCENE_BUDGET: Only {len(used_scenes)} distinct scenes/backdrops used "
            f"(requires >= {min_scenes}; assign varied `payload.scenePreset` across the 12 Kurzgesagt parallax worlds or custom backdrops!)"
        )
    if animation_beats < min_anims:
        errors.append(
            f"GATE_ANIMATION_DENSITY: Only {animation_beats} total animation/choreography beats authored "
            f"(requires >= {min_anims}; add multi-keyframe `poses`, procedural `action` loops, `xPct` locomotion, `expression` shifts, `emblem` FX, and `cameraKeyframes`!)"
        )
    if frozen_shots:
        errors.append(
            f"GATE_NO_STATIC_FROZEN_SHOT: Character shots {frozen_shots} have <2 animation beats "
            "(every character shot must combine >=2 poses/actions/locomotion/camera moves so actors never look stiff!)"
        )

    # v33.0 Cinema Direction Quality Gates (prevents chaotic puppet-disco, collisions, chart overlap, & mood mismatch!)
    if sv_major >= 33:
        line_modes = {
            str(ln.get("id") or ""): str(ln.get("deliveryMode") or "").lower()
            for ln in ((project.get("script") or {}).get("lines") or [])
            if isinstance(ln, dict)
        }
        crisis_modes = {"urgent-escalation", "disbelief-escalation", "serious", "dramatic-whisper"}
        happy_actions = {"cheer-crowd", "hop-bounce"}
        happy_poses = {"jump-celebrate", "victory-fist", "clap-cheer", "lean-back-laugh"}
        framings_seen: set[str] = set()
        metaphor_count = 0

        for sh in shots:
            if not isinstance(sh, dict):
                continue
            sid = str(sh.get("shotId") or "?")
            kind = str(sh.get("shotKind") or "")
            pl = sh.get("payload") or {}
            if not isinstance(pl, dict):
                continue

            if pl.get("metaphor"):
                metaphor_count += 1
            if kind in ("svg_puppet_stage", "kurz_vector_stage", "openbone_rig_stage"):
                framings_seen.add(str(pl.get("framing") or "wide").lower())

            actors = [a for a in (pl.get("actors") or []) if isinstance(a, dict)]
            heroes = [a for a in actors if str(a.get("role") or "hero").lower() != "crowd"]

            # 1. Focal hierarchy: max 2 foreground `hero` actors (extras belong in `role: "crowd"` depth plane!)
            if len(heroes) > 2:
                errors.append(
                    f"GATE_FOCAL_HIERARCHY: `{sid}` puts {len(heroes)} foreground `hero` actors on one flat row "
                    "(max 2 heroes per shot; move supporting characters to `role: 'crowd'` for clean depth staging!)"
                )

            # 2. Anti-collision & anti-crossing between foreground heroes
            if len(heroes) == 2:
                def _x_range(act: dict[str, Any]) -> tuple[float, float]:
                    xs = [float(act.get("xPct", 50))]
                    for pk in act.get("poses") or []:
                        if isinstance(pk, dict) and pk.get("xPct") is not None:
                            xs.append(float(pk["xPct"]))
                    return min(xs), max(xs)

                a_lo, a_hi = _x_range(heroes[0])
                b_lo, b_hi = _x_range(heroes[1])
                if not (a_hi + 20.0 <= b_lo or b_hi + 20.0 <= a_lo):
                    errors.append(
                        f"GATE_NO_ACTOR_COLLISION: `{sid}` foreground heroes `{heroes[0].get('id')}` (x={a_lo:.0f}..{a_hi:.0f}%) "
                        f"and `{heroes[1].get('id')}` (x={b_lo:.0f}..{b_hi:.0f}%) overlap or cross paths (require >=20% separation!)"
                    )

            # 3. Chart vs Actor head clearance
            chart = pl.get("inlineChart")
            if isinstance(chart, dict) and heroes:
                chart_x = float(chart.get("xPct", 69))
                for h_act in heroes:
                    hx = float(h_act.get("xPct", 50))
                    if abs(hx - chart_x) < 28.0:
                        errors.append(
                            f"GATE_CHART_ACTOR_CLEARANCE: `{sid}` inlineChart (x={chart_x:.0f}%) overlaps foreground hero "
                            f"`{h_act.get('id')}` (x={hx:.0f}%) — keep hero and chart on opposite sides (>=28% apart!)"
                        )

            # 4. Emblem restraint: max 1 hero with floating emblem per shot (prevents chaotic icon spam)
            emblem_actors = [
                a.get("id") for a in heroes
                if a.get("emblem") or any(isinstance(pk, dict) and pk.get("emblem") for pk in (a.get("poses") or []))
            ]
            if len(emblem_actors) > 1:
                errors.append(
                    f"GATE_EMBLEM_RESTRAINT: `{sid}` puts floating emblems on {len(emblem_actors)} heroes simultaneously "
                    "(max 1 focal hero emblem per shot for clean Kurzgesagt readability)"
                )

            # 5. Emotion/Mood sync with narration deliveryMode
            start_anchor = str(sh.get("startAnchor") or "")
            line_id = start_anchor.split(":", 1)[1].split(":", 1)[0] if start_anchor.startswith(("line_start:", "line_word:")) else ""
            if line_modes.get(line_id) in crisis_modes and not pl.get("ironic"):
                for h_act in heroes:
                    bad_hit = None
                    if str(h_act.get("action") or "") in happy_actions or str(h_act.get("pose") or "") in happy_poses:
                        bad_hit = h_act.get("action") or h_act.get("pose")
                    for pk in h_act.get("poses") or []:
                        if isinstance(pk, dict):
                            if str(pk.get("action") or "") in happy_actions:
                                bad_hit = pk.get("action")
                            elif str(pk.get("pose") or "") in happy_poses:
                                bad_hit = pk.get("pose")
                    if bad_hit:
                        errors.append(
                            f"GATE_EMOTION_MOOD_SYNC: `{sid}` uses celebratory motion `{bad_hit}` during crisis/serious line "
                            f"`{line_id}` ({line_modes.get(line_id)}) — match solemn/urgent acting instead!"
                        )

        if len(shots) >= 4:
            if len(framings_seen) < 2 and len(framings_seen) > 0:
                errors.append(
                    f"GATE_CINEMATIC_FRAMING: v33 episode uses only {sorted(framings_seen)} framing across all character shots "
                    "(mix `wide` with `medium` or `closeup` for real cinematic storytelling!)"
                )
            if metaphor_count < 1:
                errors.append(
                    "GATE_VISUAL_METAPHOR_REQUIRED: v33 Kurzgesagt episode requires >= 1 shot with `payload.metaphor` "
                    "(e.g. `bank_vault_drain`, `bond_iceberg_freeze`, `domino_collapse`, `scale_balance_tip`, `server_overload`, `black_hole_pull`, `crowd_wave_silhouette`)"
                )

    # v34.0 Standardized Motion Restraint & Facial Expression Coherence Gates
    if sv_major >= 34:
        canonical_exprs = {
            "neutral", "calm", "explaining", "skeptic", "worried", "serious",
            "smug", "happy", "shock", "panic", "angry", "despair",
        }
        expr_aliases = {
            "default": "neutral", "deadpan": "neutral", "blank": "neutral", "idle": "neutral",
            "focused": "serious", "determined": "serious", "stern": "serious", "grim": "serious",
            "solemn": "serious", "somber": "serious", "analytical": "serious", "intense": "serious",
            "relaxed": "calm", "serene": "calm", "reassuring": "calm", "warm": "calm", "gentle": "calm", "hopeful": "calm",
            "curious": "explaining", "talking": "explaining", "presenting": "explaining",
            "teaching": "explaining", "inquisitive": "explaining", "thoughtful": "explaining", "thinking": "explaining",
            "confused": "skeptic", "doubtful": "skeptic", "suspicious": "skeptic",
            "cynical": "skeptic", "side-eye": "skeptic", "unimpressed": "skeptic", "skeptical": "skeptic",
            "awkward": "worried", "nervous": "worried", "anxious": "worried",
            "concerned": "worried", "uneasy": "worried", "tense": "worried", "stressed": "worried",
            "confident": "smug", "arrogant": "smug", "sarcastic": "smug",
            "cocky": "smug", "gleeful": "smug", "boastful": "smug",
            "excited": "happy", "joy": "happy", "joyful": "happy", "cheerful": "happy",
            "smile": "happy", "smiling": "happy", "celebrate": "happy", "celebrating": "happy", "proud": "happy",
            "surprised": "shock", "shocked": "shock", "stunned": "shock", "gasping": "shock",
            "amazed": "shock", "disbelief": "shock", "alarmed": "shock",
            "terrified": "panic", "panicked": "panic", "scared": "panic", "afraid": "panic",
            "fear": "panic", "horror": "panic", "freaking-out": "panic",
            "furious": "angry", "mad": "angry", "rage": "angry", "enraged": "angry",
            "annoyed": "angry", "frustrated": "angry", "irritated": "angry", "indignant": "angry",
            "sad": "despair", "devastated": "despair", "hopeless": "despair", "defeated": "despair",
            "grief": "despair", "exhausted": "despair", "exhausted-sad": "despair", "crying": "despair", "heartbroken": "despair",
        }

        def _norm_expr(raw_val: Any) -> tuple[str | None, bool]:
            if raw_val is None or str(raw_val).strip() == "":
                return None, True
            k = str(raw_val).strip().lower().replace("_", "-").replace(" ", "-")
            if k in canonical_exprs:
                return k, True
            if k in expr_aliases:
                return expr_aliases[k], True
            return k, False

        forbidden_expr_by_mode: dict[str, tuple[set[str], str]] = {
            "urgent-escalation": ({"happy", "calm", "smug"}, "worried"),
            "disbelief-escalation": ({"happy", "calm"}, "shock"),
            "serious": ({"happy", "smug", "calm"}, "serious"),
            "dramatic-whisper": ({"happy", "calm", "smug"}, "worried"),
            "hyped-hook": ({"despair"}, "explaining"),
        }
        calm_delivery_modes = {
            "calm-explainer", "deadpan", "measured-factual", "somber-reflection",
            "warm-conversational", "conversational", "neutral",
        }
        t3_poses = {
            "panic-hands-up", "jump-celebrate", "run-sprint", "fall-tumble",
            "shock-freeze", "crouch-hide", "clap-cheer", "carry-heavy",
            "push-strain", "kneel-plead", "victory-fist",
        }
        t3_hyper_actions = {"panic-tremble", "hop-bounce", "cheer-crowd"}
        side_view_poses = {"walk-stride", "run-sprint", "push-strain"}

        line_modes_v34 = {
            str(ln.get("id") or ""): str(ln.get("deliveryMode") or "").lower()
            for ln in ((project.get("script") or {}).get("lines") or [])
            if isinstance(ln, dict)
        }

        for sh in shots:
            if not isinstance(sh, dict):
                continue
            sid = str(sh.get("shotId") or "?")
            pl = sh.get("payload") or {}
            if not isinstance(pl, dict):
                continue
            start_anchor = str(sh.get("startAnchor") or "")
            line_id = start_anchor.split(":", 1)[1].split(":", 1)[0] if start_anchor.startswith(("line_start:", "line_word:")) else ""
            dmode = line_modes_v34.get(line_id, "")
            is_ironic = bool(pl.get("ironic"))
            actors = [a for a in (pl.get("actors") or []) if isinstance(a, dict)]
            heroes = [a for a in actors if str(a.get("role") or "hero").lower() != "crowd"]
            any_speaker = any(
                bool(h.get("speaking")) or any(isinstance(pk, dict) and pk.get("speaking") for pk in (h.get("poses") or []))
                for h in heroes
            )

            for act in actors:
                aid = str(act.get("id") or act.get("svgKey") or "actor")
                is_hero = str(act.get("role") or "hero").lower() != "crowd"
                act_ironic = is_ironic or bool(act.get("ironic"))
                poses = [pk for pk in (act.get("poses") or []) if isinstance(pk, dict)]
                act_speaking = bool(act.get("speaking")) or any(bool(pk.get("speaking")) for pk in poses)

                # 1. Validate expressions (canonical + 75 aliases) & deliveryMode coherence
                expr_samples = [(act.get("expression"), "actor")] + [(pk.get("expression"), f"atSec={pk.get('atSec')}") for pk in poses]
                for raw_e, loc in expr_samples:
                    norm_e, known = _norm_expr(raw_e)
                    if not known:
                        errors.append(
                            f"GATE_UNKNOWN_EXPRESSION: `{raw_e}` on `{aid}` ({loc}) in `{sid}` is not in FACIAL_TAXONOMY_V34 "
                            "(use: neutral, calm, explaining, skeptic, worried, serious, smug, happy, shock, panic, angry, despair)"
                        )
                    elif norm_e and is_hero and not act_ironic and dmode in forbidden_expr_by_mode:
                        forbid_set, suggest = forbidden_expr_by_mode[dmode]
                        if norm_e in forbid_set:
                            errors.append(
                                f"GATE_FACIAL_EMOTION_COHERENCE: `{sid}` uses `{norm_e}` on hero `{aid}` during `{dmode}` "
                                f"line `{line_id}` — forbidden (suggested: `{suggest}`)"
                            )

                # 2. GATE_NO_DANGLING_ELBOW: reject broken custom joint overrides & flamingo knees
                for pk in poses:
                    j = pk.get("joints")
                    if isinstance(j, dict):
                        al, fl = float(j.get("arm-l", 0)), float(j.get("forearm-l", 0))
                        ar, fr = float(j.get("arm-r", 0)), float(j.get("forearm-r", 0))
                        if (al > 55 and fl < -18) or (ar < -55 and fr > 18):
                            errors.append(
                                f"GATE_NO_DANGLING_ELBOW: `{sid}` `{aid}` custom joints produce dangling `┌ ┐` broken elbow "
                                f"(arm-l={al}, fore-l={fl}, arm-r={ar}, fore-r={fr})"
                            )
                        if str(pk.get("pose") or "") in side_view_poses:
                            if float(j.get("shin-l", 0)) < 0 or float(j.get("shin-r", 0)) < 0:
                                errors.append(
                                    f"GATE_NO_DANGLING_ELBOW: `{sid}` `{aid}` negative shin angle on side-view pose `{pk.get('pose')}` creates flamingo knee!"
                                )

                if not is_hero:
                    continue

                # 3. GATE_MOTION_RESTRAINT & GATE_EMOTION_SPRING_SYNC during calm storytelling
                if dmode in calm_delivery_modes and not act_ironic:
                    for pk in poses:
                        p_name = str(pk.get("pose") or "")
                        a_name = str(pk.get("action") or "")
                        if p_name in t3_poses or a_name in t3_hyper_actions:
                            errors.append(
                                f"GATE_MOTION_RESTRAINT: `{sid}` uses high-energy T3 motion (`{p_name or a_name}`) on hero `{aid}` "
                                f"during calm narration `{dmode}` (keep calm narration in T0/T1 poise!)"
                            )
                        if pk.get("spring") is True:
                            errors.append(
                                f"GATE_EMOTION_SPRING_SYNC: `{sid}` enables `spring: true` on hero `{aid}` during calm narration `{dmode}` "
                                "(disable cartoon spring bounce on calm storytelling!)"
                            )

                # 4. GATE_POSE_HOLD_RATIO: prevent rapid hyperactive pose ping-pong (<0.9s between non-locomotion pose changes)
                sorted_poses = sorted(poses, key=lambda p: float(p.get("atSec") or 0))
                for idx in range(1, len(sorted_poses)):
                    prev_p, cur_p = sorted_poses[idx - 1], sorted_poses[idx]
                    gap = float(cur_p.get("atSec") or 0) - float(prev_p.get("atSec") or 0)
                    same_pos = (prev_p.get("xPct") == cur_p.get("xPct"))
                    diff_pose = str(prev_p.get("pose") or "") != str(cur_p.get("pose") or "")
                    if diff_pose and same_pos and gap < 0.9:
                        errors.append(
                            f"GATE_POSE_HOLD_RATIO: `{sid}` hero `{aid}` switches poses `{prev_p.get('pose')}` -> `{cur_p.get('pose')}` "
                            f"in only {gap:.2f}s (<0.90s minimum hold; let gestures breathe instead of fidgeting!)"
                        )

                # 5. GATE_LISTENER_STILLNESS: non-speaking hero in a 2-hero dialogue stays calm
                if len(heroes) == 2 and any_speaker and not act_speaking:
                    bad_listen = [
                        pk.get("pose") or pk.get("action")
                        for pk in poses
                        if str(pk.get("pose") or "") in t3_poses or str(pk.get("action") or "") in t3_hyper_actions
                    ]
                    if bad_listen:
                        errors.append(
                            f"GATE_LISTENER_STILLNESS: `{sid}` non-speaking listener `{aid}` performs hyperactive `{bad_listen[0]}` "
                            "while co-actor is speaking (listeners stay calm in T0/T1 poise!)"
                        )

    return {"ok": len(errors) == 0, "metrics": metrics, "errors": errors, "warnings": warnings}


def _visual_explainer_errors(shot: dict[str, Any], svg_paths: dict[str, str]) -> list[str]:
    """Validate the five SVG layouts against their hydrated asset manifest."""
    sid = shot.get("shotId", "?")
    payload = shot.get("payload") or {}
    mode = payload.get("mode")
    expected_counts = {
        "equation": 2,
        "multiply-compare": 2,
        "metaphor-steps": 3,
        "verdict-stamp": 1,
        "highlight-grid": 1,
    }
    if not isinstance(mode, str) or mode not in expected_counts:
        return [f"GATE_EXPLAINER_MODE: `{sid}` requires a supported visual explainer mode"]
    items = payload.get("items")
    if not isinstance(items, list) or len(items) != expected_counts[mode] or any(
        not isinstance(item, dict) for item in items
    ):
        return [f"GATE_EXPLAINER_ITEMS: `{sid}` ({mode}) requires {expected_counts[mode]} icon items"]

    errors = []
    headline = payload.get("headline")
    if not isinstance(headline, str) or not headline.strip() or len(_word_tokens(headline)) > 7:
        errors.append(f"GATE_EXPLAINER_HEADLINE: `{sid}` requires a 1–7 word headline")
    accents = payload.get("accentWords", [])
    if not isinstance(accents, list) or any(not isinstance(word, str) or not word.strip() for word in accents):
        errors.append(f"GATE_EXPLAINER_HEADLINE: `{sid}` accentWords must be a list of non-empty strings")

    duration = float(shot.get("endSec", 0.0)) - float(shot.get("startSec", 0.0))
    label_limit = 4 if mode in ("metaphor-steps", "highlight-grid") else 3
    for item in items:
        label = item.get("label")
        if not isinstance(label, str) or not label.strip() or len(label.split()) > label_limit:
            errors.append(f"GATE_EXPLAINER_LABEL: `{sid}` icon labels require 1–{label_limit} words")
        has_lottie = isinstance(item.get("lottieKey"), str) and bool(item.get("lottieKey").strip())
        svg_keys = []
        if not has_lottie or item.get("svgKey"):
            svg_keys.append(item.get("svgKey"))
        if "overlaySvgKey" in item:
            svg_keys.append(item["overlaySvgKey"])
        for key in svg_keys:
            if not isinstance(key, str) or not key or not svg_paths.get(key) or not Path(svg_paths[key]).is_file():
                errors.append(f"GATE_EXPLAINER_SVG: `{sid}` missing hydrated SVG `{key}`")
        if item.get("tone", "ink") not in ("ink", "accent"):
            errors.append(f"GATE_EXPLAINER_TONE: `{sid}` item tone must be ink or accent")
        count = item.get("count", 1)
        if mode == "multiply-compare" and (type(count) is not int or not 1 <= count <= 16):
            errors.append(f"GATE_EXPLAINER_COUNT: `{sid}` multiplier must be an integer from 1 to 16")

    if mode == "highlight-grid":
        tot = payload.get("totalCount", 10)
        hl = payload.get("highlightCount", 3)
        if type(tot) is not int or not 4 <= tot <= 30:
            errors.append(f"GATE_EXPLAINER_COUNT: `{sid}` highlight-grid totalCount must be 4..30")
        if type(hl) is not int or not 1 <= hl <= (tot if isinstance(tot, int) else 30):
            errors.append(f"GATE_EXPLAINER_COUNT: `{sid}` highlight-grid highlightCount must be 1..totalCount")

    if mode == "equation" and payload.get("operator", "→") not in ("→", "->", "="):
        errors.append(f"GATE_EXPLAINER_OPERATOR: `{sid}` equation requires → or =")
    if mode == "verdict-stamp":
        if payload.get("stampTone", "red") not in ("red", "amber"):
            errors.append(f"GATE_EXPLAINER_VERDICT: `{sid}` stampTone must be red or amber")
        for field in ("metric", "stamp"):
            value = payload.get(field)
            if not isinstance(value, str) or not value.strip() or len(value.split()) > 4:
                errors.append(f"GATE_EXPLAINER_VERDICT: `{sid}` requires a short {field}")
    times = [(payload, "revealAtSec"), (payload, "stampAtSec")] + [
        (item, "revealAtSec") for item in items
    ]
    for target, field in times:
        if field not in target:
            continue
        value = target[field]
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < duration:
            errors.append(f"GATE_EXPLAINER_TIMING: `{sid}` {field} must be inside the shot")
    if mode == "metaphor-steps":
        default_reveal = payload.get("revealAtSec", 0)
        if isinstance(default_reveal, (int, float)):
            reveals = [item.get("revealAtSec", default_reveal + idx * 0.65) for idx, item in enumerate(items)]
            if all(type(value) in (int, float) for value in reveals) and (
                reveals != sorted(reveals) or reveals[-1] >= duration
            ):
                errors.append(f"GATE_EXPLAINER_TIMING: `{sid}` step reveals must be sequential and inside the shot")
    return errors


def validate_timeline_pre_render(timeline: dict[str, Any], radio_cut: dict[str, Any] | None = None,
                                 *, strict: bool = False) -> dict[str, Any]:
    """Run deterministic pre-render visual & pacing gates on `timeline.otio.json`."""
    errors: list[str] = []
    warnings: list[str] = []

    shots = timeline.get("shots") or []
    if not shots:
        return {"ok": False, "errors": ["GATE_TIMELINE_EMPTY: 0 shots in timeline"], "warnings": []}

    genre_profile = timeline.get("genreProfile")
    findings = _episode_mix_errors(shots, _episode_duration(timeline, radio_cut), strict, genre_profile=genre_profile)
    findings.extend(_impact_sync_errors(shots, {}, radio_cut or {}, strict))
    (errors if _enforce_combination_gates(timeline.get("schemaVersion"), strict) else warnings).extend(findings)
    if _is_viral_svg_explainer(genre_profile):
        errors.extend(_viral_svg_microbeat_errors(shots, _episode_duration(timeline, radio_cut)))
    elif _is_paper_cutout_puppet(genre_profile):
        errors.extend(
            _paper_cutout_puppet_errors(
                shots, _episode_duration(timeline, radio_cut), schema_version=timeline.get("schemaVersion")
            )
        )
    elif _enforce_v18_creativity_gates(timeline.get("schemaVersion")):
        errors.extend(_v18_creativity_errors(shots, _episode_duration(timeline, radio_cut)))
    elif _enforce_v19_editorial_gates(timeline.get("schemaVersion")):
        errors.extend(_v19_editorial_creativity_errors(shots, _episode_duration(timeline, radio_cut)))
        errors.extend(_v19_cognitive_pacing_errors(shots))
    elif any(sh.get("cognitiveLoad") is not None for sh in shots):
        errors.extend(_v19_cognitive_pacing_errors(shots))

    media_paths = timeline.get("mediaPaths") or {}
    sv_tl = str(timeline.get("schemaVersion") or "")
    is_v10 = sv_tl.startswith(("10.", "11."))
    is_v7 = is_v10 or sv_tl.startswith(("7.", "8.", "9.")) or any(
        sh.get("shotKind") in V7_FRAMEWORK_SHOT_KINDS for sh in shots
    )

    # 0. Framework v7/v8 Hard Architecture Gates (NO PIL UI, NO Dizzy Wobble, NO Sinusoidal Camera, Tight Hook Budget)
    if is_v7:
        for sh in shots:
            sid = sh.get("shotId", "?")
            rtag = str(sh.get("renderer") or "")
            if rtag not in ALLOWED_V7_RENDERERS and not re.fullmatch(r"remotion-v\d+", rtag):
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
                is_waffle = str(payload.get("chartStyle") or "bars") == "waffle-grid"
                if is_waffle:
                    if int(payload.get("totalCells") or 0) < 10 or payload.get("activeCells") is None:
                        errors.append(f"GATE_CHART_DATA_MIN: `{sid}` waffle-grid data_story_chart requires totalCells >= 10 and activeCells")
                elif len(payload.get("points") or []) < 2:
                    errors.append(f"GATE_CHART_DATA_MIN: `{sid}` data_story_chart requires >=2 data points")
            if sh.get("shotKind") == "progressive_architecture_stage":
                payload = sh.get("payload") or {}
                arch_nodes = payload.get("nodes") or []
                arch_edges = payload.get("edges") or []
                if len(arch_nodes) < 2:
                    errors.append(
                        f"GATE_ARCH_NODES_MIN: `{sid}` progressive_architecture_stage requires >=2 nodes"
                    )
                else:
                    # Prevent empty void slides from missing x/y coordinates or bad from/to edge keys!
                    xs = [nd.get("x") for nd in arch_nodes if isinstance(nd, dict) and isinstance(nd.get("x"), (int, float))]
                    ys = [nd.get("y") for nd in arch_nodes if isinstance(nd, dict) and isinstance(nd.get("y"), (int, float))]
                    if len(xs) != len(arch_nodes) or len(ys) != len(arch_nodes):
                        errors.append(
                            f"GATE_ARCH_GEOMETRY: `{sid}` progressive_architecture_stage nodes must define numeric `x` and `y` (not `xPct`/`yPct`)"
                        )
                    elif (max(xs) - min(xs)) < 320 and (max(ys) - min(ys)) < 180:
                        errors.append(
                            f"GATE_ARCH_GEOMETRY: `{sid}` progressive_architecture_stage nodes collapse into a tiny cluster (spread >= 320px horizontally or >= 180px vertically)"
                        )
                    node_ids = {nd.get("id") for nd in arch_nodes if isinstance(nd, dict)}
                    for ed in arch_edges:
                        if not isinstance(ed, dict) or ed.get("from") not in node_ids or ed.get("to") not in node_ids:
                            errors.append(
                                f"GATE_ARCH_GEOMETRY: `{sid}` edge must use valid `from` and `to` node IDs (not `fromId`/`toId`)"
                            )
                            break
            if sh.get("shotKind") == "shiki_code_diff_stage":
                payload = sh.get("payload") or {}
                if not str(payload.get("code") or "").strip():
                    errors.append(f"GATE_CODE_STAGE_EMPTY: `{sid}` shiki_code_diff_stage requires non-empty `code`")
            if sh.get("shotKind") == "systems_simulation_stage":
                payload = sh.get("payload") or {}
                sim_mode = str(payload.get("mode") or "")
                if sim_mode not in ALLOWED_SIMULATION_MODES:
                    errors.append(
                        f"GATE_SIM_MODE_INVALID: `{sid}` systems_simulation_stage mode `{sim_mode}` must be one of {sorted(ALLOWED_SIMULATION_MODES)}"
                    )
            if sh.get("shotKind") == "three_hardware_topology_stage":
                payload = sh.get("payload") or {}
                topo = str(payload.get("topology") or "")
                if topo not in ALLOWED_THREE_TOPOLOGIES:
                    errors.append(
                        f"GATE_THREE_TOPOLOGY_INVALID: `{sid}` three_hardware_topology_stage topology `{topo}` must be one of {sorted(ALLOWED_THREE_TOPOLOGIES)}"
                    )
                dur_3d = float(sh.get("durationSec") or (float(sh.get("endSec", 0.0)) - float(sh.get("startSec", 0.0))))
                cam_beats = payload.get("cameraBeats") or []
                if dur_3d > 9.5 and len(cam_beats) < 2:
                    errors.append(
                        f"GATE_3D_STATIC_CAMERA: `{sid}` three_hardware_topology_stage lasts {dur_3d:.1f}s (> 9.5s) without >=2 `cameraBeats` cuts"
                    )
            if sh.get("shotKind") == "visual_explainer_stage":
                errors.extend(_visual_explainer_errors(sh, timeline.get("svgPaths") or {}))
            if sh.get("shotKind") == "benchmark_matrix_stage":
                payload = sh.get("payload") or {}
                if not str(payload.get("sourceLabel") or "").strip():
                    errors.append(
                        f"GATE_BENCHMARK_SOURCE_REQUIRED: `{sid}` benchmark_matrix_stage requires a non-empty `sourceLabel` for auto-citation"
                    )
                if len(payload.get("columns") or []) < 2:
                    errors.append(
                        f"GATE_BENCHMARK_COLUMNS_MIN: `{sid}` benchmark_matrix_stage requires >=2 columns"
                    )
                if len(payload.get("rows") or []) < 2:
                    errors.append(
                        f"GATE_BENCHMARK_ROWS_MIN: `{sid}` benchmark_matrix_stage requires >=2 rows"
                    )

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

        # Framework v10/v11 Hard Cinema Gates (kill slideshow whiplash, fake HTML cards, split-attention & 14s static card loopholes!)
        if is_v10:
            total_dur_v10 = max(0.01, sum(float(s.get("durationSec", 0.0)) for s in shots))
            spine_dur = 0.0
            video_dur = 0.0
            has_video_tags = False
            graphic_streak = 0.0
            for sh in shots:
                sid = sh.get("shotId", "?")
                sk = str(sh.get("shotKind") or "")
                dur = float(sh.get("durationSec", 0.0))
                pl = sh.get("payload") or {}
                if sk not in V10_SHOT_KINDS:
                    errors.append(
                        f"GATE_V10_BANNED_STAGE: {sid!r} uses {sk!r}. Allowed v10/v11 shot kinds: {', '.join(sorted(V10_SHOT_KINDS))}"
                    )
                # v11 Split-Attention Guard: do NOT put a sparkline chart in a corner over unblurred moving video!
                ao = pl.get("alphaOverlay")
                if (
                    sv_tl.startswith("11.")
                    and sk == "graded_footage"
                    and pl.get("mediaType") == "video"
                    and isinstance(ao, dict)
                    and ao.get("kind") == "sparkline-overlay"
                    and not pl.get("blurBackground", False)
                ):
                    errors.append(
                        f"GATE_V11_NO_SPLIT_ATTENTION: `{sid}` stacks `sparkline-overlay` over unblurred moving video (set `blurBackground: true` or use a calm still/card stage)"
                    )
                if sk in ("graded_footage", "hero_video_slot", "smooth_still_stage"):
                    spine_dur += dur
                    graphic_streak = 0.0
                    if pl.get("mediaType"):
                        has_video_tags = True
                        if pl.get("mediaType") == "video":
                            video_dur += dur
                elif sk == "two_clock_card_stage" and len(pl.get("cards") or []) >= 2:
                    # 2-Clock Macro Canvas (Bee Sự Thật / Johnny Harris) counts toward healthy visual spine!
                    spine_dur += dur
                    graphic_streak = 0.0
                elif sk in ("corkboard_canvas_stage", "kinetic_beat_montage") and (
                    len(pl.get("items") or []) >= 2 or len(pl.get("beats") or []) >= 1
                ):
                    # v12 Living 2.5D Corkboard / Multi-Beat Duotone Montage counts toward active visual spine!
                    spine_dur += dur
                    graphic_streak = 0.0
                elif sk in (
                    "progressive_architecture_stage",
                    "shiki_code_diff_stage",
                    "systems_simulation_stage",
                    "three_hardware_topology_stage",
                    "benchmark_matrix_stage",
                    "visual_explainer_stage",
                ):
                    # v17 Tech-Teardown living programmatic stages (Canvas2D / WebGL / SVG packets / AST diff) count toward active motion spine!
                    spine_dur += dur
                    graphic_streak = 0.0
                else:
                    graphic_streak += dur
                    if graphic_streak > 7.5:
                        errors.append(
                            f"GATE_V10_MAX_GRAPHIC_STREAK: `{sid}` extends consecutive non-footage graphic streak to {graphic_streak:.2f}s (> 7.5s max; interleave moving footage!)"
                        )
            spine_ratio = spine_dur / total_dur_v10
            if spine_ratio < 0.60:
                errors.append(
                    f"GATE_V10_MOTION_SPINE_RATIO: Footage spine is {spine_ratio*100:.1f}% (< 60% minimum; avoid static slide decks!)"
                )
            if has_video_tags and (video_dur / total_dur_v10) < 0.40:
                errors.append(
                    f"GATE_V10_REAL_VIDEO_RATIO: Moving video is {(video_dur/total_dur_v10)*100:.1f}% (< 40% minimum; source real moving video clips!)"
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
        elif stype == "kinetic_beat_montage" and payload.get("beats"):
            asset = "kbm:" + "|".join(str(b.get("mediaKey") or b.get("headline") or b.get("id")) for b in payload["beats"])
        elif stype == "corkboard_canvas_stage" and payload.get("items"):
            asset = "cork:" + "|".join(str(it.get("mediaKey") or it.get("id")) for it in payload["items"])
        elif stype == "mystery_tease_stage":
            asset = f"mystery:{payload.get('mode')}:{payload.get('backdropMediaKey')}:{payload.get('headline')}"
        elif stype == "progressive_architecture_stage":
            asset = f"arch:{payload.get('title')}:{len(payload.get('nodes') or [])}"
        elif stype == "shiki_code_diff_stage":
            asset = f"shiki:{payload.get('filename')}:{payload.get('title')}"
        elif stype == "systems_simulation_stage":
            asset = f"sim:{payload.get('mode')}:{payload.get('title')}"
        elif stype == "three_hardware_topology_stage":
            asset = f"three:{payload.get('topology')}:{payload.get('title')}"
        elif stype == "visual_explainer_stage":
            items = payload.get("items")
            signature = [
                (item.get("svgKey"), item.get("overlaySvgKey"), item.get("label"), item.get("count", 1))
                for item in (items if isinstance(items, list) else []) if isinstance(item, dict)
            ]
            asset = f"explainer:{payload.get('mode')}:{signature}:{payload.get('metric')}:{payload.get('stamp')}:{payload.get('actorMediaKey')}:{payload.get('backdropPhotoKey')}"
        elif stype == "skeletal_rig_stage":
            asset = f"rig:{payload.get('layout')}:{payload.get('expressionMediaKeys')}:{payload.get('secondaryExpressionMediaKeys')}:{payload.get('headline')}"
        elif stype == "smooth_still_stage":
            asset = f"still:{payload.get('mediaKey')}:{(sh.get('overlay') or {}).get('headline')}"
        elif stype == "photo_burst_stage" and payload.get("items"):
            asset = "burst:" + "|".join(str(it.get("mediaKey")) for it in payload["items"])
        elif stype == "benchmark_matrix_stage":
            asset = f"bench:{payload.get('title')}:{payload.get('sourceLabel')}"
        elif stype == "data_story_chart":
            asset = f"chart:{payload.get('chartStyle', 'bars')}:{payload.get('title')}:{len(payload.get('points') or [])}"
        elif stype == "paper_cutout_puppet_stage":
            actor_sig = [
                (a.get("id"), [e.get("mediaKey") for e in (a.get("expressions") or [])])
                for a in (payload.get("actors") or []) if isinstance(a, dict)
            ]
            asset = f"puppet:{payload.get('headline')}:{actor_sig}"
        elif stype == "torn_paper_collage_stage":
            lyr_sig = [(l.get("id"), l.get("mediaKey")) for l in (payload.get("layers") or []) if isinstance(l, dict)]
            asset = f"collage:{payload.get('backdropImageKey')}:{lyr_sig}:{(payload.get('emphasisText') or {}).get('text')}"
        elif stype == "cutting_mat_evidence_stage":
            clip_sig = [
                (c.get("outlet") or c.get("label"), c.get("headline") or c.get("value"))
                for c in (payload.get("clippings") or payload.get("cards") or []) if isinstance(c, dict)
            ]
            asset = f"cuttingmat:{payload.get('title')}:{clip_sig}"
        elif stype in ("paper_diorama_stage", "svg_puppet_stage", "kurz_vector_stage", "openbone_rig_stage", "godot_world_stage"):
            act_sig = [
                (
                    a.get("id"),
                    a.get("svgKey") or a.get("puppetId") or a.get("obonePath"),
                    a.get("animation"),
                    [(p.get("pose"), p.get("expression")) for p in (a.get("poses") or []) if isinstance(p, dict)],
                )
                for a in (payload.get("actors") or []) if isinstance(a, dict)
            ]
            ov_t = (sh.get("overlay") or {}).get("title") or (sh.get("overlay") or {}).get("headline")
            asset = (
                f"{stype}:{payload.get('dioramaKey')}:{payload.get('dioramaSvg')}:{payload.get('colorScript')}:"
                f"{payload.get('backdropImageKey')}:{payload.get('skyTopColor')}:{payload.get('planet')}:"
                f"{payload.get('particlePreset')}:{payload.get('physicsPreset')}:{payload.get('obonePath')}:"
                f"{payload.get('animation')}:{act_sig}:{(payload.get('emphasisText') or {}).get('text')}:"
                f"{(payload.get('inlineChart') or {}).get('title')}:{ov_t}"
            )
        elif stype == "editorial_line_chart_stage":
            asset = f"linechart:{payload.get('title')}:{len(payload.get('series') or payload.get('points') or [])}"
        else:
            asset = str(sh.get("assetPath") or (sh.get("pdfEvidence") or {}).get("pngPath") or stype)
        # Allow consecutive PDF refocus ONLY when using unified multi-focus shot; forbid consecutive identical assets
        if asset == prev_asset and stype not in ("animated_ui_phone", "device_hand_stage"):
            errors.append(f"GATE_CONSECUTIVE_DUPLICATE_ASSET: `{sh['shotId']}` repeats exact asset `{asset}` back-to-back")
        prev_asset = asset
        if stype in ("real_footage", "animated_avatar", "windows_gpu_hero", "graded_footage", "multiframe_character", "hero_video_slot"):
            asset_counts[asset] += 1

    total_tl_for_recycle = max(1.0, sum(float(s.get("durationSec", 0.0)) for s in shots))
    first_asset = None
    last_asset = None
    if shots:
        p0, pN = (shots[0].get("payload") or {}), (shots[-1].get("payload") or {})
        first_asset = str(p0.get("mediaKey") or p0.get("heroVideoKey") or "")
        last_asset = str(pN.get("mediaKey") or pN.get("heroVideoKey") or "")

    for asset, cnt in asset_counts.items():
        is_bookend = is_v10 and asset and asset == first_asset and asset == last_asset and cnt == 2
        max_allowed = 1 if (is_v10 and total_tl_for_recycle < 90.0 and not is_bookend) else 2
        if cnt > max_allowed:
            errors.append(
                f"GATE_ASSET_RECYCLE: Asset `{asset}` reused {cnt} times (hard cap = {max_allowed} for {total_tl_for_recycle:.0f}s sequence; fetch distinct footage!)"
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
            or (stype == "data_story_chart" and (len(payload.get("points") or []) >= 2 or str(payload.get("chartStyle") or "") == "waffle-grid"))
            or (stype == "animated_svg_stage" and len(payload.get("items") or []) >= 1)
            or (stype == "photo_burst_stage" and len(payload.get("items") or []) >= 2)
            or (stype == "escalation_chain_stage" and len(payload.get("nodes") or []) >= 2)
            or (stype == "kinetic_beat_montage" and len(payload.get("beats") or []) >= 2)
            or (stype == "corkboard_canvas_stage" and (len(payload.get("items") or []) >= 2 or len(payload.get("cameraPath") or []) >= 2))
            or (stype == "flow_ledger_stage" and (len(payload.get("clockRows") or []) >= 2 or len(payload.get("unitGroups") or []) >= 2 or len(payload.get("nodes") or []) >= 2))
            or (stype == "document_proof_stage" and (len(payload.get("fields") or []) >= 2 or bool(payload.get("charDiffCompare"))))
            or (stype == "progressive_architecture_stage" and len(payload.get("nodes") or []) >= 2)
            or (stype == "shiki_code_diff_stage" and bool(payload.get("focusLines") or payload.get("addedLines") or payload.get("removedLines")))
            or (stype in ("systems_simulation_stage", "three_hardware_topology_stage"))
            or (stype == "benchmark_matrix_stage" and len(payload.get("rows") or []) >= 2)
            or (stype == "visual_explainer_stage" and bool(payload.get("items")))
            or (stype == "paper_cutout_puppet_stage" and bool(payload.get("actors")))
            or (stype == "torn_paper_collage_stage" and bool(payload.get("layers")))
            or (stype == "cutting_mat_evidence_stage" and bool(payload.get("clippings") or payload.get("cards")))
            or (stype == "editorial_line_chart_stage" and bool(payload.get("series") or payload.get("points")))
            or (stype == "paper_diorama_stage" and bool(payload.get("dioramaKey") or payload.get("dioramaSvg")))
            or (stype == "svg_puppet_stage" and bool(payload.get("actors")))
            or (stype == "kurz_vector_stage" and bool(payload.get("actors") or payload.get("particlePreset") or payload.get("inlineChart") or payload.get("planet")))
            or (stype == "openbone_rig_stage" and bool(payload.get("actors") or payload.get("obonePath") or payload.get("svgKey") or payload.get("puppetId")))
            or (stype == "godot_world_stage")
            or (stype == "smooth_still_stage" and bool(payload.get("zHeadline")) and str(sh.get("cameraMove") or "static") != "static")
        )
        backdrop_path = media_paths.get(payload.get("backdropMediaKey"), "")
        has_moving_tease = (
            stype == "mystery_tease_stage"
            and Path(backdrop_path or "").suffix.lower() in (".mp4", ".mov", ".webm")
        )
        if is_v10:
            is_two_clock_macro = stype == "two_clock_card_stage" and len(payload.get("cards") or []) >= 2
            # Close the v9 `has_internal_beats` loophole: NEVER allow 13-14s card holds! (2-Clock macro capped at 10.5s with >=2 micro cards)
            if st < 15.0 and raw_dur > (9.5 if is_two_clock_macro else 4.2):
                errors.append(
                    f"GATE_V10_HOOK_CADENCE_0_15: `{sh['shotId']}` lasts {raw_dur:.2f}s (> 4.2s hard cap in 0-15s hook)"
                )
            elif raw_dur > (10.5 if is_two_clock_macro else (7.5 if stype in ("animated_map_stage", "tilted_document_spotlight") and has_internal_beats else 6.5)):
                errors.append(
                    f"GATE_V10_MAX_SHOT_HOLD: `{sh['shotId']}` lasts {raw_dur:.2f}s (hard cap 6.5s, 7.5s multi-target map/evidence, 10.5s 2-Clock macro)"
                )
        elif st < 15.0 and raw_dur > 4.2 and not has_internal_beats:
            errors.append(
                f"GATE_HOOK_CADENCE_0_15: `{sh['shotId']}` lasts {raw_dur:.2f}s (> 4.2s max in 0-15s hook without internal state beats)"
            )
        elif raw_dur > 6.5 and not (has_internal_beats or has_moving_tease):
            errors.append(
                f"GATE_STATIC_HOLD: `{sh['shotId']}` lasts {raw_dur:.2f}s (> 6.5s max without internal state beats)"
            )
        # v17.1 Anti-Slide-Deck Hard Cap (v19 relaxes to 12.5s for Deep-Focus `cognitiveLoad: high` shots with progressive reveals)
        tech_hold_cap = 12.5 if (sh.get("cognitiveLoad") == "high" and has_internal_beats) else 10.5
        if stype in (
            "progressive_architecture_stage",
            "shiki_code_diff_stage",
            "systems_simulation_stage",
            "benchmark_matrix_stage",
            "visual_explainer_stage",
        ) and raw_dur > tech_hold_cap:
            errors.append(
                f"GATE_MAX_TECH_STAGE_HOLD: `{sh['shotId']}` ({stype}) lasts {raw_dur:.2f}s (> {tech_hold_cap:.1f}s hard cap — cut to a new angle or stage!)"
            )
        elif stype == "three_hardware_topology_stage" and raw_dur > 14.5:
            errors.append(
                f"GATE_MAX_TECH_STAGE_HOLD: `{sh['shotId']}` ({stype}) lasts {raw_dur:.2f}s (> 14.5s hard cap even with cameraBeats)"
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
        if float(sh.get("startSec", 99.0)) <= 10.0 and sh.get("shotKind") == "kinetic_beat_montage":
            for bt in (sh.get("payload") or {}).get("beats") or []:
                if str(bt.get("headline") or "").strip():
                    has_early_hook_text = True
                    break
        if float(sh.get("startSec", 99.0)) <= 10.0 and sh.get("shotKind") in (
            "visual_explainer_stage",
            "paper_cutout_puppet_stage",
            "torn_paper_collage_stage",
            "cutting_mat_evidence_stage",
            "paper_diorama_stage",
            "svg_puppet_stage",
            "kurz_vector_stage",
            "openbone_rig_stage",
            "godot_world_stage",
        ):
            pl = sh.get("payload") or {}
            cand_txt = (
                str(pl.get("headline") or "")
                or str((pl.get("emphasisText") or {}).get("text") or "")
                or str(pl.get("title") or "")
            )
            words = _word_tokens(cand_txt)
            if 1 <= len(words) <= 6:
                has_early_hook_text = True
        ov = sh.get("overlay")
        if not ov:
            continue
        style = str(ov.get("style") or "")
        headline = str(ov.get("headline") or ov.get("title") or "").strip()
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

    # Modern timelines must supply a media manifest. Legacy pacing-only timelines may omit it.
    schema_major = sv_tl.split(".", 1)[0]
    requires_media_manifest = schema_major.isdecimal() and int(schema_major) >= 14
    shots_to_check = shots if timeline.get("mediaPaths") is not None or requires_media_manifest else ()
    for sh in shots_to_check:
        sid = str(sh.get("shotId") or "unknown")
        pl = sh.get("payload") or {}
        ref_keys = [
            pl.get(field) for field in (
                "mediaKey", "backdropMediaKey", "backdropImageKey", "silhouetteMediaKey",
                "foregroundCutoutKey", "heroVideoKey", "docImageKey", "deviceBackdropKey", "thumbHandKey",
            )
        ]
        for collection, field in (
            ("beats", "mediaKey"), ("items", "mediaKey"), ("frames", "mediaKey"), ("cards", "imageKey"),
        ):
            ref_keys.extend(item.get(field) for item in pl.get(collection) or [])
        for actor in pl.get("actors") or []:
            if isinstance(actor, dict):
                ref_keys.extend(ex.get("mediaKey") for ex in (actor.get("expressions") or []) if isinstance(ex, dict))
                if isinstance(actor.get("attachedProp"), dict):
                    ref_keys.append(actor["attachedProp"].get("mediaKey"))
        for fg in pl.get("foregroundLayers") or []:
            if isinstance(fg, dict):
                ref_keys.append(fg.get("mediaKey"))
        ref_keys.append((pl.get("alphaOverlay") or {}).get("imageKey"))
        for field in ("expressionMediaKeys", "modularPartKeys"):
            ref_keys.extend((pl.get(field) or {}).values())
        for key in dict.fromkeys(str(ref) for ref in ref_keys if ref):
            media_path = media_paths.get(key)
            if not media_path:
                errors.append(f"GATE_MISSING_MEDIA_KEY: `{sid}` references `{key}` absent from `timeline.mediaPaths`")
            elif not Path(media_path).is_file():
                errors.append(f"GATE_MISSING_MEDIA_FILE: `{sid}` references `{key}` at `{media_path}`, which is not a file")

        # v29.0 Hard Contract Gate: Every `svg_puppet_stage` actor MUST reference a valid `svg-puppet-rig.v1` SVG!
        if str(sh.get("shotKind") or "") == "svg_puppet_stage":
            svg_paths_map = timeline.get("svgPaths") or {}
            actors_v29 = pl.get("actors") or []
            if not actors_v29:
                errors.append(f"GATE_V29_SVG_PUPPET_ACTORS: `{sid}` svg_puppet_stage requires >= 1 rigged SVG actor")
            else:
                from preview_svg_puppet import validate_svg_puppet  # local deterministic contract validator
                validated_cache: dict[str, dict[str, Any]] = {}
                for actor in actors_v29:
                    if not isinstance(actor, dict):
                        continue
                    skey = str(actor.get("svgKey") or actor.get("puppetId") or "").strip()
                    if not skey:
                        errors.append(f"GATE_V29_SVG_PUPPET_CONTRACT: `{sid}` actor `{actor.get('id', '?')}` missing `svgKey`/`puppetId`")
                        continue
                    spath = svg_paths_map.get(skey)
                    if not spath:
                        errors.append(f"GATE_V29_SVG_PUPPET_CONTRACT: `{sid}` references `{skey}` absent from `timeline.svgPaths`")
                        continue
                    sp_obj = Path(spath)
                    if not sp_obj.is_file():
                        errors.append(f"GATE_V29_SVG_PUPPET_CONTRACT: `{sid}` SVG puppet file missing: `{spath}`")
                        continue
                    if spath not in validated_cache:
                        validated_cache[spath] = validate_svg_puppet(sp_obj)
                    vres = validated_cache[spath]
                    if not vres.get("ok"):
                        errors.append(
                            f"GATE_V29_SVG_PUPPET_CONTRACT: `{sid}` puppet `{skey}` failed svg-puppet-rig.v1: {vres.get('errors')}"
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
    if p.returncode != 0 or not p.stdout.strip():
        return {
            "ok": False,
            "errors": [f"GATE_PROBE_FAILED: ffprobe failed (rc={p.returncode}): {p.stderr.strip()[:240]}"],
            "warnings": warnings,
        }
    try:
        info = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "errors": [f"GATE_PROBE_FAILED: ffprobe returned invalid JSON: {exc}"],
            "warnings": warnings,
        }
    actual_dur = float((info.get("format") or {}).get("duration") or 0.0)
    drift = abs(actual_dur - expected_duration_sec)
    if drift > 0.45:
        errors.append(
            f"GATE_AV_SYNC_DRIFT: MP4 duration {actual_dur:.2f}s drifts {drift:.2f}s from audio {expected_duration_sec:.2f}s (max 0.45s)"
        )

    # A near-black opening frame followed immediately by a bright frame is a visible flash.
    # Measure only frames 0 and 1 on a consistent 8-bit luminance scale.
    frames = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(mp4_path), "-map", "0:v:0",
         "-vf", "trim=end_frame=2,format=yuv420p,signalstats,metadata=mode=print:key=lavfi.signalstats.YAVG:file=-",
         "-frames:v", "2", "-f", "null", "-"],
        capture_output=True, text=True, timeout=20, check=False,
    )
    opening_yavg = [float(value) for value in re.findall(r"lavfi\.signalstats\.YAVG=(\d+(?:\.\d+)?)", frames.stdout)]
    if frames.returncode or len(opening_yavg) != 2:
        errors.append("GATE_FIRST_FRAME_STUTTER: could not measure luminance for the first two video frames")
    elif opening_yavg[0] <= 24.0 and opening_yavg[1] - opening_yavg[0] >= 16.0:
        errors.append(
            f"GATE_FIRST_FRAME_STUTTER: near-black opening frame jumps from {opening_yavg[0]:.2f} to "
            f"{opening_yavg[1]:.2f} YAVG in one frame"
        )

    # 2. Combined Broadcast Loudness + EBU R128 Gate (single -vn FFmpeg pass: 2x faster & fail-closed!)
    aproc = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(mp4_path), "-vn", "-af", "volumedetect,ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, timeout=max(60, actual_dur / 3), check=False,
    )
    m_mean = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", aproc.stderr)
    m_max = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", aproc.stderr)
    mean_db = float(m_mean.group(1)) if m_mean else -99.0
    max_db = float(m_max.group(1)) if m_max else -99.0
    if aproc.returncode != 0 or not m_mean or not m_max:
        errors.append(f"GATE_AUDIO_SCAN_FAILED: volumedetect/ebur128 failed (rc={aproc.returncode})")
    else:
        if mean_db < -22.0 or mean_db > -11.0:
            errors.append(f"GATE_LOUDNESS: mean_volume {mean_db:.1f} dB out of broadcast band [-22.0, -11.0]")
        if max_db > -0.2:
            errors.append(f"GATE_CLIPPING: max_volume {max_db:.1f} dB exceeds true-peak ceiling -0.2 dB")

    m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", aproc.stderr)
    m_lra = re.findall(r"LRA:\s*(\d+(?:\.\d+)?)\s*LU", aproc.stderr)
    m_tp = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", aproc.stderr)
    integrated_lufs = float(m_i[-1]) if m_i else None
    loudness_range_lu = float(m_lra[-1]) if m_lra else None
    true_peak_dbtp = float(m_tp[-1]) if m_tp else None
    if aproc.returncode == 0 and actual_dur >= 30.0 and (
        integrated_lufs is None or loudness_range_lu is None or true_peak_dbtp is None
    ):
        errors.append("GATE_EBUR128_FAILED: could not parse EBU R128 loudness metrics from FFmpeg output")
    if loudness_range_lu is not None and actual_dur >= 30.0:
        if loudness_range_lu < 2.8:
            errors.append(
                f"GATE_AUDIO_FLAT_LRA: Loudness Range is only {loudness_range_lu:.1f} LU (< 2.8 LU hard floor) — mix is brickwall-flat"
            )
        elif loudness_range_lu < 4.5:
            warnings.append(
                f"GATE_AUDIO_FLAT_LRA: Loudness Range is only {loudness_range_lu:.1f} LU (< 4.5 LU) — mix feels compressed"
            )
    if true_peak_dbtp is not None and true_peak_dbtp > -0.3:
        errors.append(f"GATE_TRUE_PEAK: True Peak {true_peak_dbtp:.1f} dBTP exceeds -0.3 dBTP broadcast ceiling")

    # 3. Dead-Air Lead-In Gate (Dave Jeltema <= 0.35s lead-in)
    if voice_wav_path and voice_wav_path.exists():
        sproc = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostats", "-i", str(voice_wav_path), "-af", "silencedetect=n=-35dB:d=0.4", "-f", "null", "-"],
            capture_output=True, text=True, timeout=max(25, actual_dur / 4), check=False,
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
        "integratedLufs": integrated_lufs,
        "loudnessRangeLu": loudness_range_lu,
        "truePeakDbtp": true_peak_dbtp,
        "openingFrameYavg": opening_yavg,
        "errors": errors,
        "warnings": warnings,
    }


def _vo_text_in_window(radio_cut: dict[str, Any], start_sec: float, end_sec: float) -> str:
    words = radio_cut.get("allWords") or []
    picked = [
        str(w.get("word") or "")
        for w in words
        if float(w.get("endSec", 0.0)) >= start_sec - 0.3 and float(w.get("startSec", 9999.0)) <= end_sec + 0.3
    ]
    if picked:
        return " ".join(picked)
    beats = radio_cut.get("beats") or []
    return " ".join(
        str(b.get("text") or "")
        for b in beats
        if float(b.get("endSec", 0.0)) >= start_sec and float(b.get("startSec", 9999.0)) <= end_sec
    )


def run_v13_edit_critic(
    project: dict[str, Any],
    timeline: dict[str, Any],
    radio_cut: dict[str, Any],
    *,
    strict: bool = False,
) -> dict[str, Any]:
    """Automated Documentary Edit Critic (v13.0).

    Audits the full timeline holistically before rendering to catch:
      1. Single-stage fatigue (>14.5s continuous or >26% of timeline in one scene family)
      2. Unmotivated asset reuse within <45s (unless marked isCallback=True)
      3. Swallowed rapid beats (<0.62s legibility floor)
      4. Text-echoing-VO syndrome (>7 on-screen words echoing >=60% of spoken VO)
      5. Layout echo (identical template repeated within <14s, or >=3 consecutive ending title cards)
      6. Transition material discontinuity (torn-paper-rip out of a non-paper dark shot)
      7. Fact ledger & narrative beat structural checks (delegated to core.editorial)
    """
    from core.editorial import validate_fact_ledger, validate_narrative_beats
    from core.subtitle_engine import extract_text_echo_ratio

    errors: list[str] = []
    warnings: list[str] = []
    shots = timeline.get("shots") or []
    total_dur = max(1.0, _episode_duration(timeline, radio_cut))
    genre_profile = timeline.get("genreProfile") or project.get("genreProfile")
    findings = _episode_mix_errors(shots, total_dur, strict, genre_profile=genre_profile)
    findings.extend(_impact_sync_errors(shots, project.get("script") or {}, radio_cut, strict))
    schema_version = timeline.get("schemaVersion") or project.get("schemaVersion")
    (errors if _enforce_combination_gates(schema_version, strict) else warnings).extend(findings)
    if _is_viral_svg_explainer(genre_profile):
        errors.extend(_viral_svg_microbeat_errors(shots, total_dur))
    elif _is_paper_cutout_puppet(genre_profile):
        errors.extend(
            _paper_cutout_puppet_errors(
                shots, total_dur, schema_version=timeline.get("schemaVersion") or project.get("schemaVersion")
            )
        )
    elif _is_kurzgesagt_vector(genre_profile):
        errors.extend(_kurzgesagt_vector_errors(shots, total_dur))
    elif _enforce_v18_creativity_gates(schema_version):
        errors.extend(_v18_creativity_errors(shots, total_dur))
    elif _enforce_v19_editorial_gates(schema_version):
        errors.extend(_v19_editorial_creativity_errors(shots, total_dur))
        errors.extend(_v19_cognitive_pacing_errors(shots))

    def _flag(msg: str, hard: bool = False) -> None:
        if hard or strict:
            errors.append(msg)
        else:
            warnings.append(msg)

    fact_res = validate_fact_ledger(project, strict=strict)
    narr_res = validate_narrative_beats(project, strict=strict)
    errors.extend(fact_res["errors"])
    warnings.extend(fact_res["warnings"])
    errors.extend(narr_res["errors"])
    warnings.extend(narr_res["warnings"])

    kind_totals: dict[str, float] = {}
    last_asset_seen: dict[str, tuple[float, str]] = {}
    layout_history: list[tuple[float, str, str]] = []
    still_second_half_sec = 0.0
    second_half_sec = 0.0
    media_assets = project.get("mediaAssets") or {}
    video_exts = (".mp4", ".mov", ".webm", ".mkv")

    def _is_video_key(mkey: str) -> bool:
        val = str(media_assets.get(mkey) or mkey).lower()
        return any(val.endswith(ext) for ext in video_exts)

    for idx, sh in enumerate(shots):
        sid = str(sh.get("shotId") or f"S{idx + 1}")
        kind = str(sh.get("shotKind") or sh.get("shotType") or "")
        st = float(sh.get("startSec", 0.0))
        en = float(sh.get("endSec", st))
        dur = max(0.0, en - st)
        payload = sh.get("payload") or {}

        kind_totals[kind] = kind_totals.get(kind, 0.0) + dur
        if dur > 14.5 and kind in (
            "corkboard_canvas_stage",
            "two_clock_card_stage",
            "smooth_still_stage",
            "progressive_architecture_stage",
            "shiki_code_diff_stage",
            "systems_simulation_stage",
            "three_hardware_topology_stage",
            "benchmark_matrix_stage",
            "visual_explainer_stage",
        ):
            _flag(
                f"GATE_SINGLE_STAGE_FATIGUE: `{sid}` ({kind}) runs continuously for {dur:.1f}s (> 14.5s max before visual world change)",
                hard=dur > 18.0 or kind in (
                    "progressive_architecture_stage",
                    "shiki_code_diff_stage",
                    "systems_simulation_stage",
                    "three_hardware_topology_stage",
                    "benchmark_matrix_stage",
                    "visual_explainer_stage",
                ),
            )

        if en > total_dur * 0.5:
            overlap = en - max(st, total_dur * 0.5)
            second_half_sec += overlap
            if kind == "smooth_still_stage":
                still_second_half_sec += overlap
            elif kind == "kinetic_beat_montage":
                beats = payload.get("beats") or []
                if beats and all(not _is_video_key(str(b.get("mediaKey") or "")) for b in beats):
                    still_second_half_sec += overlap

        tfx = str(payload.get("transitionFx") or sh.get("transitionIn") or "")
        if tfx == "torn-paper-rip" and idx > 0:
            prev = shots[idx - 1]
            prev_kind = str(prev.get("shotKind") or "")
            prev_payload = prev.get("payload") or {}
            prev_surface = str(prev_payload.get("surfaceMaterial") or prev_payload.get("surface") or "").lower()
            is_paper_out = (
                prev_surface in ("paper", "editorial-paper", "corkboard")
                or prev_kind in ("corkboard_canvas_stage", "document_proof_stage", "tilted_document_spotlight")
            )
            if not is_paper_out:
                _flag(
                    f"GATE_TRANSITION_CONTINUITY: `{sid}` uses `torn-paper-rip` immediately after non-paper shot `{prev.get('shotId')}` ({prev_kind})",
                    hard=True,
                )

        used_keys: list[tuple[str, float, bool]] = []
        if payload.get("mediaKey"):
            used_keys.append((str(payload["mediaKey"]), st, bool(payload.get("isCallback"))))
        for item in payload.get("items") or []:
            if item.get("mediaKey"):
                used_keys.append((str(item["mediaKey"]), st + float(item.get("appearAtSec", 0.0)), bool(item.get("isCallback"))))
        beats = payload.get("beats") or []
        for b_idx, bt in enumerate(beats):
            b_st = float(bt.get("startSec", 0.0))
            b_en = float(bt.get("endSec", b_st))
            b_dur = max(0.0, b_en - b_st)
            if b_dur < 0.62:
                _flag(
                    f"GATE_MIN_BEAT_LEGIBILITY: `{sid}` beat #{b_idx + 1} ('{bt.get('headline', '')}') lasts only {b_dur:.2f}s (< 0.62s floor — risks being swallowed)",
                    hard=True,
                )
            if bt.get("mediaKey"):
                used_keys.append((str(bt["mediaKey"]), st + b_st, bool(bt.get("isCallback"))))
            tmode = str(bt.get("textMode") or "")
            if tmode in ("floating-headline-rack", "sweep-highlight-bar"):
                layout_history.append((st + b_st, tmode, f"{sid}#b{b_idx + 1}"))
            hl = str(bt.get("headline") or "").strip()
            if len(_word_tokens(hl)) > 7:
                vo_seg = _vo_text_in_window(radio_cut, st + b_st, st + b_en)
                echo = extract_text_echo_ratio(hl, vo_seg)
                if echo >= 0.60:
                    _flag(
                        f"GATE_TEXT_ECHO_VO: `{sid}#b{b_idx + 1}` headline ({len(_word_tokens(hl))} words) echoes {echo*100:.0f}% of VO — distill to <=6-word evidence/metric",
                        hard=False,
                    )

        for c_idx, item in enumerate(payload.get("items") or []):
            note = str(item.get("noteText") or "").strip()
            if len(_word_tokens(note)) > 8:
                vo_seg = _vo_text_in_window(radio_cut, st, en)
                echo = extract_text_echo_ratio(note, vo_seg)
                if echo >= 0.65:
                    _flag(
                        f"GATE_TEXT_ECHO_VO: `{sid}` corkboard note #{c_idx + 1} echoes {echo*100:.0f}% of VO — keep notes concise (<=7 words)",
                        hard=False,
                    )

        for mkey, ts_at, is_cb in used_keys:
            if not mkey or is_cb:
                continue
            prev_seen = last_asset_seen.get(mkey)
            if prev_seen is not None and (ts_at - prev_seen[0]) < 45.0:
                _flag(
                    f"GATE_ASSET_REUSE_WINDOW: `{mkey}` reused in `{sid}` at {ts_at:.1f}s only {ts_at - prev_seen[0]:.1f}s after `{prev_seen[1]}` (< 45s; mark `isCallback: true` if intentional callback)",
                    hard=True,
                )
            last_asset_seen[mkey] = (ts_at, sid)

    for k, k_dur in kind_totals.items():
        if k in ("corkboard_canvas_stage", "two_clock_card_stage", "smooth_still_stage") and (k_dur / total_dur) > 0.26:
            _flag(
                f"GATE_STAGE_DOMINANCE: `{k}` occupies {100.0 * k_dur / total_dur:.1f}% of total runtime (> 26% cap)",
                hard=(k_dur / total_dur) > 0.30,
            )

    for i in range(len(layout_history) - 1):
        t1, m1, id1 = layout_history[i]
        t2, m2, id2 = layout_history[i + 1]
        if m1 == "floating-headline-rack" and m2 == "floating-headline-rack" and (t2 - t1) < 14.0:
            _flag(
                f"GATE_LAYOUT_ECHO: `floating-headline-rack` repeated at `{id1}` ({t1:.1f}s) and `{id2}` ({t2:.1f}s), only {t2 - t1:.1f}s apart (< 14s)",
                hard=False,
            )

    if shots:
        last_sh = shots[-1]
        if last_sh.get("shotKind") == "kinetic_beat_montage":
            fin_beats = (last_sh.get("payload") or {}).get("beats") or []
            slam_modes = [str(b.get("textMode") or "") for b in fin_beats]
            if len(slam_modes) >= 3 and all(m == "giant-backdrop-word" for m in slam_modes[-3:]):
                _flag(
                    f"GATE_FINALE_TRIPLE_TITLECARD: `{last_sh.get('shotId')}` ends with 3 consecutive centered `giant-backdrop-word` cards — end on a concrete visual callback instead",
                    hard=False,
                )

    if second_half_sec > 10.0 and (still_second_half_sec / second_half_sec) > 0.55:
        _flag(
            f"GATE_SECOND_HALF_MOTION: Second half of video is {100.0 * still_second_half_sec / second_half_sec:.0f}% still-image shots (> 55% cap) — inject live footage, 3D globe, or data visualization",
            hard=False,
        )

    # v17.1 Visual Cut Cadence Gate: catch slow slide-deck pacing (>9.5s/visual cut across videos >=30s)
    if total_dur >= 30.0 and shots:
        visual_cuts = 0
        for sh in shots:
            sk = str(sh.get("shotKind") or "")
            pl = sh.get("payload") or {}
            if sk == "kinetic_beat_montage" and len(pl.get("beats") or []) >= 1:
                visual_cuts += len(pl.get("beats") or [])
            elif sk == "three_hardware_topology_stage" and len(pl.get("cameraBeats") or []) >= 2:
                visual_cuts += len(pl.get("cameraBeats") or [])
            elif sk == "paper_cutout_puppet_stage":
                # Count distinct staged puppet beats (actor entrances, expression swaps, storyFx, stamps)
                puppet_events = 1
                for actor in pl.get("actors") or []:
                    if isinstance(actor, dict):
                        puppet_events += max(0, len(actor.get("expressions") or []) - 1)
                puppet_events += len(pl.get("storyFx") or []) + (1 if pl.get("stamp") else 0)
                visual_cuts += min(4, max(1, puppet_events))
            elif sk in ("paper_diorama_stage", "svg_puppet_stage", "kurz_vector_stage", "openbone_rig_stage", "godot_world_stage"):
                anim_events = 1 + max(0, len(pl.get("cameraKeyframes") or []) - 1) + len(pl.get("props") or [])
                for actor in pl.get("actors") or []:
                    if isinstance(actor, dict):
                        anim_events += max(0, len(actor.get("poses") or []) - 1)
                if pl.get("emphasisText") or pl.get("inlineChart"):
                    anim_events += 1
                visual_cuts += min(4, max(1, anim_events))
            else:
                visual_cuts += 1
        sec_per_cut = total_dur / max(1, visual_cuts)
        if sec_per_cut > 9.5:
            _flag(
                f"GATE_CUT_CADENCE_SLOW: Average {sec_per_cut:.2f}s per visual cut ({visual_cuts} cuts / {total_dur:.1f}s; max 9.5s/cut — add cameraBeats or tighter shot cuts!)",
                hard=True,
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "factLedger": fact_res,
        "narrativeBeats": narr_res,
    }
