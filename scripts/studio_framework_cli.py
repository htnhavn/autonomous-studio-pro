#!/usr/bin/env python3
"""
@file studio_framework_cli.py
@description Autonomous Studio Framework v7.0 — 100% Generic, Topic-Agnostic Video Production CLI.

ZERO hardcoded episode content, ZERO rigid single-brand lock, ZERO PIL UI rendering.
Every video project is a pure data directory (`projects/<slug>/project.json`):
  - Topic-adaptive `artDirection` tokens
  - Declarative `script` (4-bus real commercial-safe audio: Voice + Music + Ambience + Foley SFX)
  - Declarative `shotSpecs` (mapped onto Remotion Framework v7.0 primitives)
  - Atomic per-shot SHA-256 caching + surgical `--rerender-shot <shot_id>` editing
  - Mandatory deterministic Pre-Render & Post-Render Hard Quality Gates
  - Automatic `watchback_proxy.mp4` + `marketing_handoff.json` emission

Usage:
  python3 scripts/studio_framework_cli.py validate --project projects/<slug>
  python3 scripts/studio_framework_cli.py build-audio --project projects/<slug>
  python3 scripts/studio_framework_cli.py render --project projects/<slug> [--rerender-shot <id>]
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from audio_asset_hunter import find_ffmpeg  # noqa: E402
from chapter_audio_engine import framework_narration
from core.genre_director import GENRE_PRESET_DIR, VisualCutPlanner, load_genre_preset
from core.timeline_anchors import make_anchor_resolver as _make_anchor_resolver
from core.media_sourcing import (
    build_cut_contact_sheet,
    capture_real_webpage,
    fetch_entity_media,
)
from engines import (  # noqa: E402
    default_registry as _engine_registry,
    plan_project_lanes as _plan_project_lanes,
    recommend_stack_for_prompt as _recommend_stack_for_prompt,
)
from engines.skia_unified_engine import (  # noqa: E402
    build_skia_job_spec as _build_skia_job_spec,
    probe_skia_compositor as _probe_skia_compositor,
    render_skia_shots_batch as _render_skia_shots_batch,
)
from free_asset_hunter import (  # noqa: E402
    fetch_iconify_svg,
    fetch_lottie_animation,
    fetch_modular_character_pack,
)
from pdf_evidence_hand import render_pdf_page_with_highlights  # noqa: E402
from studio_quality_gates import (  # noqa: E402
    RENDERED_TRANSITION_OVERLAYS,
    XFADE_ALIASES,
    XFADE_TRANSITIONS,
    run_v13_edit_critic,
    validate_master_mp4_post_render,
    validate_script_gates,
    validate_shot_specs_schema,
    validate_timeline_pre_render,
)
from studio_sound_engine import build_framework_audio  # noqa: E402

RENDER_SHOT_MJS = ROOT / "packages" / "video-v5" / "scripts" / "render_framework_shot.mjs"


@functools.lru_cache(maxsize=2)
def _videotoolbox_available(ffmpeg: str) -> bool:
    if sys.platform != "darwin" or os.environ.get("STUDIO_DISABLE_HW_ENCODE") == "1":
        return False
    try:
        proc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10, check=False)
        return proc.returncode == 0 and "h264_videotoolbox" in proc.stdout
    except Exception:
        return False


def _h264_encode_args(ffmpeg: str, *, fast_hw: bool, bitrate: str, preset: str, crf: str, threads: str = "2") -> list[str]:
    if fast_hw and _videotoolbox_available(ffmpeg):
        return ["-c:v", "h264_videotoolbox", "-b:v", bitrate, "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p", "-threads", threads]


def _load_project(project_dir: Path) -> dict[str, Any]:
    pj = project_dir / "project.json"
    if not pj.exists():
        raise FileNotFoundError(f"Missing project.json in {project_dir}")
    project = json.loads(pj.read_text(encoding="utf-8"))
    gid = project.get("genreProfile")
    if gid:
        genre_data = load_genre_preset(gid)
        # Merge genre artDirection defaults with any project-specific overrides
        merged_art = {**(genre_data.get("artDirection") or {}), **(project.get("artDirection") or {})}
        project["artDirection"] = merged_art
    return project


def _resolve_media_path(project_dir: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    cand_proj = project_dir / p
    if cand_proj.exists():
        return cand_proj.resolve()
    return (ROOT / p).resolve()


def _hydrate_all_assets(
    project: dict[str, Any],
    project_dir: Path,
) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, Any]]:
    """
    Resolve `mediaAssets` + auto-hydrate:
      - `pdfAutoHydrate` (real PDFs via pypdfium2)
      - `svgAutoHydrate` (free static & pre-animated SMIL SVGs via Iconify)
      - `lottieAutoHydrate` (free Apache-2.0 / commercial-safe Lottie JSONs)
      - `characterRigAutoHydrate` (CC0 modular vector character packs via DiceBear Open Peeps)
    """
    media_paths: dict[str, str] = {}
    raw_media_map = {
        **(project.get("media") or {}),
        **(project.get("mediaAssets") or {}),
    }
    for k, raw_p in raw_media_map.items():
        if not raw_p:
            continue
        resolved = _resolve_media_path(project_dir, str(raw_p))
        if resolved.exists():
            media_paths[k] = str(resolved)

    pdf_boxes: dict[str, dict[str, Any]] = {}
    for spec in project.get("pdfAutoHydrate") or []:
        mkey = str(spec["mediaKey"])
        ev = render_pdf_page_with_highlights(
            pdf_url=str(spec["url"]),
            slug=str(spec["slug"]),
            page_index=int(spec.get("pageIndex", 0)),
            highlight_phrases=[str(p["phrase"]) for p in (spec.get("phrases") or [])],
            crop_top_pct=float(spec.get("cropTopFrac", 0.0)),
            crop_bottom_pct=float(spec.get("cropBottomFrac", 1.0)),
        )
        png_path = Path(ev["pngPath"])
        if not png_path.is_absolute():
            png_path = (ROOT / png_path).resolve()
        media_paths[mkey] = str(png_path)
        aspect = float(ev["width"]) / max(1.0, float(ev["height"]))
        hl_map = {str(h["phrase"]): (h.get("boxes") or []) for h in (ev.get("highlights") or [])}
        for p_cfg in spec.get("phrases") or []:
            tkey = str(p_cfg["targetKey"])
            phrase_str = str(p_cfg["phrase"])
            matched = hl_map.get(phrase_str) or []
            pdf_boxes[tkey] = {"boxes": matched, "aspectRatio": round(aspect, 4), "mediaKey": mkey}

    svg_paths: dict[str, str] = {}
    # v32.0: Auto-forge declared `castManifest` full-body Kurzgesagt / explainer SVG puppets into `project_dir/assets/puppets/`
    from engines.character_forge import hydrate_cast_manifest

    for ckey, cpath in hydrate_cast_manifest(project, project_dir).items():
        svg_paths[str(ckey)] = str(cpath)

    # v29.0: Hydrate explicit `svgAssets`, any `.svg` inside `media`, AND auto-discover `assets/puppets/<key>.svg`
    for skey, raw_p in (project.get("svgAssets") or {}).items():
        if not raw_p:
            continue
        resolved = _resolve_media_path(project_dir, str(raw_p))
        if resolved.exists():
            svg_paths[str(skey)] = str(resolved)
    for k, raw_p in raw_media_map.items():
        if raw_p and str(raw_p).lower().endswith(".svg"):
            resolved = _resolve_media_path(project_dir, str(raw_p))
            if resolved.exists():
                svg_paths[str(k)] = str(resolved)
    for sp in (project.get("shotSpecs") or []) + (project.get("visualCutSpecs") or []):
        pl = (sp.get("payload") or {}) if isinstance(sp, dict) else {}
        cand_keys: list[str] = []
        if pl.get("svgKey") or pl.get("puppetId"):
            cand_keys.append(str(pl.get("svgKey") or pl.get("puppetId")).strip())
        if pl.get("dioramaKey"):
            cand_keys.append(str(pl.get("dioramaKey")).strip())
        if pl.get("dioramaSvg"):
            d_res = _resolve_media_path(project_dir, str(pl["dioramaSvg"]))
            if d_res.exists():
                svg_paths[str(pl.get("dioramaKey") or d_res.stem)] = str(d_res.resolve())
        for act in pl.get("actors") or []:
            if isinstance(act, dict):
                cand_keys.append(str(act.get("svgKey") or act.get("puppetId") or "").strip())
                if act.get("actorSvg"):
                    a_res = _resolve_media_path(project_dir, str(act["actorSvg"]))
                    if a_res.exists():
                        svg_paths[str(act.get("svgKey") or act.get("id") or a_res.stem)] = str(a_res.resolve())
        for pkey in cand_keys:
            if pkey and pkey not in svg_paths:
                for cand in (
                    project_dir / "assets" / "dioramas" / f"{pkey}.svg",
                    ROOT / "assets" / "dioramas" / f"{pkey}.svg",
                    project_dir / "assets" / "cutouts" / f"{pkey}.svg",
                    ROOT / "assets" / "cutouts" / f"{pkey}.svg",
                    project_dir / "assets" / "puppets" / f"{pkey}.svg",
                    ROOT / "assets" / "puppets" / f"{pkey}.svg",
                ):
                    if cand.exists():
                        svg_paths[pkey] = str(cand.resolve())
                        break
    for spec in project.get("svgAutoHydrate") or []:
        skey = str(spec["svgKey"])
        res = fetch_iconify_svg(
            str(spec["iconId"]),
            color=spec.get("color"),
            height=int(spec.get("height", 128)),
        )
        svg_paths[skey] = str((ROOT / res["localPath"]).resolve())

    lottie_paths: dict[str, str] = {}
    for spec in project.get("lottieAutoHydrate") or []:
        lkey = str(spec["lottieKey"])
        res = fetch_lottie_animation(str(spec["source"]), slug=spec.get("slug"))
        lottie_paths[lkey] = str((ROOT / res["localPath"]).resolve())

    for spec in project.get("characterRigAutoHydrate") or []:
        prefix = str(spec["keyPrefix"])
        res = fetch_modular_character_pack(
            seed=str(spec["seed"]),
            style=str(spec.get("style", "open-peeps")),
            expressions=[str(e) for e in (spec.get("expressions") or ["calm", "concerned", "awe"])],
            clothing_color=str(spec.get("clothingColor", "2c3e50")),
            skin_color=str(spec.get("skinColor", "ffdbb4")),
        )
        for expr, rel_p in (res.get("expressions") or {}).items():
            media_paths[f"{prefix}_{expr}"] = str((ROOT / rel_p).resolve())

    # Framework v10: Real Chromium CDP Webpage Captures (replaces fake HTML press cards forever!)
    for spec in project.get("webAutoHydrate") or []:
        mkey = str(spec["mediaKey"])
        phrases_cfg = spec.get("phrases") or []
        res = capture_real_webpage(
            url=str(spec["url"]),
            focus_text=spec.get("focusText"),
            highlight_phrases=[str(p["phrase"]) for p in phrases_cfg],
            slug=str(spec.get("slug") or mkey),
            width=int(spec.get("width", 1440)),
            height=int(spec.get("height", 960)),
        )
        media_paths[mkey] = str(Path(res["imagePath"]).resolve())
        aspect = float(res.get("aspectRatio", 1.5))
        hl_map = {str(h["phrase"]): (h.get("boxes") or []) for h in (res.get("highlightBoxes") or [])}
        for p_cfg in phrases_cfg:
            tkey = str(p_cfg["targetKey"])
            phrase_str = str(p_cfg["phrase"])
            pdf_boxes[tkey] = {
                "boxes": hl_map.get(phrase_str) or [],
                "aspectRatio": round(aspect, 4),
                "mediaKey": mkey,
            }

    # Framework v10/v18: Entity-Specific Documentary & Reaction Photo Hunter (Pixabay/Pexels/Openverse/Wikimedia/NASA/Archive)
    for spec in project.get("entityAutoHydrate") or []:
        mkey = str(spec["mediaKey"])
        if mkey in media_paths and Path(media_paths[mkey]).exists():
            continue
        res = fetch_entity_media(
            query=str(spec["query"]),
            prefer_video=bool(spec.get("preferVideo", True)),
            prefer_source=spec.get("preferSource"),
            slug=str(spec.get("slug") or mkey),
            seek_sec=float(spec.get("seekSec", 0.0)),
            max_dur_sec=float(spec.get("maxDurSec", 18.0)),
        )
        media_paths[mkey] = str(Path(res["localPath"]).resolve())

    return media_paths, svg_paths, lottie_paths, pdf_boxes


def compile_timeline(project_dir: Path, *, fps_override: int | None = None) -> dict[str, Any]:
    """Resolve declarative `shotSpecs` against `radio_cut.json` into atomic `timeline.otio.json`."""
    project = _load_project(project_dir)
    rc_path = project_dir / "radio_cut.json"
    if not rc_path.exists():
        raise FileNotFoundError(f"Missing radio_cut.json in {project_dir}. Run `build-audio` first.")
    radio_cut = json.loads(rc_path.read_text(encoding="utf-8"))
    resolve = _make_anchor_resolver(radio_cut)
    media_paths, svg_paths, lottie_paths, pdf_boxes = _hydrate_all_assets(project, project_dir)

    raw_specs = project.get("shotSpecs") or []
    visual_specs = project.get("visualCutSpecs")
    if visual_specs is not None:
        if raw_specs:
            raise ValueError("Use either shotSpecs or visualCutSpecs in a project")
        planned = (radio_cut.get("visualCutPlan") or VisualCutPlanner().plan(radio_cut))["cuts"]
        if len(visual_specs) != len(planned):
            raise ValueError(f"visualCutSpecs needs {len(planned)} payloads, one per planned cut")
        raw_specs = [{**visual, **cut} for visual, cut in zip(visual_specs, planned)]
    chapter_times = radio_cut.get("chapters") or []
    fps = int(fps_override or project.get("fps", 30))
    compiled_shots: list[dict[str, Any]] = []
    for idx, sp in enumerate(raw_specs):
        st = resolve(sp.get("startAnchor", 0.0), sp.get("startOffsetSec", 0.0))
        en = resolve(sp.get("endAnchor", "end"), sp.get("endOffsetSec", 0.0))
        st, en = round(st * fps) / fps, round(en * fps) / fps
        if en <= st + 0.1:
            raise ValueError(f"Shot `{sp.get('shotId')}` has invalid interval [{st:.3f}, {en:.3f}]")

        payload = copy.deepcopy(sp.get("payload") or {})
        if sp.get("transitionFx") is not None:
            payload.setdefault("transitionFx", sp["transitionFx"])
        kind = str(sp.get("shotKind") or "")

        # Resolve relative internal timestamps (`atAnchor` -> `atSec` relative to shot start)
        impact = payload.get("impactFx")
        if impact and "atAnchor" in impact:
            abs_t = resolve(impact.pop("atAnchor"), impact.pop("atOffsetSec", 0.0))
            impact["atSec"] = round(max(0.0, abs_t - st), 3)
        if kind == "multiframe_character":
            for fr in payload.get("frames") or []:
                if "atAnchor" in fr:
                    abs_t = resolve(fr.pop("atAnchor"), fr.pop("atOffsetSec", 0.0))
                    fr["atSec"] = round(max(0.0, abs_t - st), 3)
        elif kind in ("device_hand_stage", "clean_device_3d"):
            for sc in payload.get("screens") or []:
                if "atAnchor" in sc:
                    abs_t = resolve(sc.pop("atAnchor"), sc.pop("atOffsetSec", 0.0))
                    sc["atSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "skeletal_rig_stage":
            for pk in payload.get("poseTrack") or []:
                if "atAnchor" in pk:
                    abs_t = resolve(pk.pop("atAnchor"), pk.pop("atOffsetSec", 0.0))
                    pk["atSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "animated_map_stage":
            for item in (payload.get("pins") or []) + (payload.get("routes") or []):
                if "appearAtAnchor" in item:
                    abs_t = resolve(item.pop("appearAtAnchor"), item.pop("appearOffsetSec", 0.0))
                    item["appearAtSec"] = round(max(0.0, abs_t - st), 3)
        elif kind in ("data_story_chart", "evidence_cutout_stage", "benchmark_matrix_stage"):
            if "highlightAtAnchor" in payload:
                abs_t = resolve(payload.pop("highlightAtAnchor"), payload.pop("highlightOffsetSec", 0.0))
                payload["highlightAtSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "visual_explainer_stage":
            for target, field in [(payload, "reveal"), (payload, "stamp")] + [
                (item, "reveal") for item in payload.get("items") or []
            ]:
                anchor = f"{field}AtAnchor"
                if anchor in target:
                    abs_t = resolve(target.pop(anchor), target.pop(f"{field}OffsetSec", 0.0))
                    target[f"{field}AtSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "progressive_architecture_stage":
            for nd in payload.get("nodes") or []:
                if "revealAtAnchor" in nd:
                    abs_t = resolve(nd.pop("revealAtAnchor"), nd.pop("revealOffsetSec", 0.0))
                    nd["revealAtSec"] = round(max(0.0, abs_t - st), 3)
                if "bottleneckAtAnchor" in nd:
                    abs_b = resolve(nd.pop("bottleneckAtAnchor"), nd.pop("bottleneckOffsetSec", 0.0))
                    nd["bottleneckAtSec"] = round(max(0.0, abs_b - st), 3)
            for ed in payload.get("edges") or []:
                if "revealAtAnchor" in ed:
                    abs_t = resolve(ed.pop("revealAtAnchor"), ed.pop("revealOffsetSec", 0.0))
                    ed["revealAtSec"] = round(max(0.0, abs_t - st), 3)
            if "focusAtAnchor" in payload:
                abs_f = resolve(payload.pop("focusAtAnchor"), payload.pop("focusOffsetSec", 0.0))
                payload["focusAtSec"] = round(max(0.0, abs_f - st), 3)
        elif kind == "shiki_code_diff_stage":
            if "focusAtAnchor" in payload:
                abs_f = resolve(payload.pop("focusAtAnchor"), payload.pop("focusOffsetSec", 0.0))
                payload["focusAtSec"] = round(max(0.0, abs_f - st), 3)
            if "diffRevealAtAnchor" in payload:
                abs_d = resolve(payload.pop("diffRevealAtAnchor"), payload.pop("diffRevealOffsetSec", 0.0))
                payload["diffRevealAtSec"] = round(max(0.0, abs_d - st), 3)
        elif kind == "three_hardware_topology_stage":
            for co in payload.get("callouts") or []:
                if "appearAtAnchor" in co:
                    abs_c = resolve(co.pop("appearAtAnchor"), co.pop("appearOffsetSec", 0.0))
                    co["appearAtSec"] = round(max(0.0, abs_c - st), 3)
            for cb in payload.get("cameraBeats") or []:
                if "atAnchor" in cb:
                    abs_cb = resolve(cb.pop("atAnchor"), cb.pop("atOffsetSec", 0.0))
                    cb["atSec"] = round(max(0.0, abs_cb - st), 3)
        elif kind in ("paper_diorama_stage", "svg_puppet_stage", "kurz_vector_stage", "openbone_rig_stage", "godot_world_stage"):
            for act in payload.get("actors") or []:
                if isinstance(act, dict):
                    for pk in act.get("poses") or []:
                        if isinstance(pk, dict) and "atAnchor" in pk:
                            abs_t = resolve(pk.pop("atAnchor"), pk.pop("atOffsetSec", 0.0))
                            pk["atSec"] = round(max(0.0, abs_t - st), 3)
            for ck in payload.get("cameraKeyframes") or []:
                if isinstance(ck, dict) and "atAnchor" in ck:
                    abs_c = resolve(ck.pop("atAnchor"), ck.pop("atOffsetSec", 0.0))
                    ck["atSec"] = round(max(0.0, abs_c - st), 3)
            for pr in payload.get("props") or []:
                if isinstance(pr, dict) and "appearAtAnchor" in pr:
                    abs_p = resolve(pr.pop("appearAtAnchor"), pr.pop("appearOffsetSec", 0.0))
                    pr["appearAtSec"] = round(max(0.0, abs_p - st), 3)
            em = payload.get("emphasisText")
            if isinstance(em, dict) and "atAnchor" in em:
                abs_e = resolve(em.pop("atAnchor"), em.pop("atOffsetSec", 0.0))
                em["atSec"] = round(max(0.0, abs_e - st), 3)
        elif kind == "animated_svg_stage":
            for item in payload.get("items") or []:
                if "appearAtAnchor" in item:
                    abs_t = resolve(item.pop("appearAtAnchor"), item.pop("appearOffsetSec", 0.0))
                    item["appearAtSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "photo_burst_stage":
            for item in payload.get("items") or []:
                if "atAnchor" in item:
                    abs_t = resolve(item.pop("atAnchor"), item.pop("atOffsetSec", 0.0))
                    item["atSec"] = round(max(0.0, abs_t - st), 3)
        elif kind == "escalation_chain_stage":
            for nd in payload.get("nodes") or []:
                if "atAnchor" in nd:
                    abs_t = resolve(nd.pop("atAnchor"), nd.pop("atOffsetSec", 0.0))
                    nd["atSec"] = round(max(0.0, abs_t - st), 3)
            if "rewindAtAnchor" in payload:
                abs_rw = resolve(payload.pop("rewindAtAnchor"), payload.pop("rewindOffsetSec", 0.0))
                payload["rewindAtSec"] = round(max(0.0, abs_rw - st), 3)
        elif kind == "two_clock_card_stage":
            for card in payload.get("cards") or []:
                if "atAnchor" in card:
                    abs_t = resolve(card.pop("atAnchor"), card.pop("atOffsetSec", 0.0))
                    card["atSec"] = round(max(0.0, abs_t - st), 3)
                if "highlightAtAnchor" in card:
                    abs_hl = resolve(card.pop("highlightAtAnchor"), card.pop("highlightOffsetSec", 0.0))
                    card["highlightAtSec"] = round(max(0.0, abs_hl - st), 3)
                tkey = card.pop("phraseTargetKey", None)
                if tkey and tkey in pdf_boxes:
                    card["highlightBoxes"] = pdf_boxes[tkey]["boxes"]
                    card.setdefault("imageKey", pdf_boxes[tkey]["mediaKey"])
        elif kind == "tilted_document_spotlight":
            for ft in payload.get("focusTargets") or []:
                if "atAnchor" in ft:
                    abs_t = resolve(ft.pop("atAnchor"), ft.pop("atOffsetSec", 0.0))
                    ft["atSec"] = round(max(0.0, abs_t - st), 3)
                tkey = ft.pop("phraseTargetKey", None)
                if tkey and tkey in pdf_boxes:
                    ft["boxes"] = pdf_boxes[tkey]["boxes"]
                    payload.setdefault("docAspectRatio", pdf_boxes[tkey]["aspectRatio"])
                    payload.setdefault("docImageKey", pdf_boxes[tkey]["mediaKey"])

        # Resolve relative anchors inside v10 2-track `alphaOverlay`
        ao = payload.get("alphaOverlay")
        if isinstance(ao, dict):
            if "appearAtAnchor" in ao:
                abs_ao = resolve(ao.pop("appearAtAnchor"), ao.pop("appearOffsetSec", 0.0))
                ao["appearAtSec"] = round(max(0.0, abs_ao - st), 3)
            if "highlightAtAnchor" in ao:
                abs_hl = resolve(ao.pop("highlightAtAnchor"), ao.pop("highlightOffsetSec", 0.0))
                ao["highlightAtSec"] = round(max(0.0, abs_hl - st), 3)
            tkey = ao.pop("phraseTargetKey", None)
            if tkey and tkey in pdf_boxes:
                ao["highlightBoxes"] = pdf_boxes[tkey]["boxes"]
                ao.setdefault("imageKey", pdf_boxes[tkey]["mediaKey"])

        # Tag deterministic mediaType ("video" vs "image") on footage spine shots for v10/v11 motion ratio gate
        if kind in ("graded_footage", "hero_video_slot", "smooth_still_stage"):
            mkey = str(payload.get("heroVideoKey") if kind == "hero_video_slot" else payload.get("mediaKey") or "")
            mpath = media_paths.get(mkey, "")
            if mpath:
                suf = Path(mpath).suffix.lower()
                payload["mediaType"] = "video" if suf in (".mp4", ".mov", ".webm", ".mkv") else "image"

        overlay = copy.deepcopy(sp.get("overlay"))
        if overlay and "appearAtAnchor" in overlay:
            abs_ov = resolve(overlay.pop("appearAtAnchor"), overlay.pop("appearOffsetSec", 0.0))
            overlay["appearAtSec"] = round(max(0.0, abs_ov - st), 3)

        schema_ver = str(project.get("schemaVersion") or "11.0.0")
        m_ver = re.match(r"^(\d+)\.", schema_ver.strip())
        ver_major = int(m_ver.group(1)) if m_ver else 9
        renderer_tag = f"remotion-v{ver_major}" if ver_major >= 10 else "remotion-v7"

        # v14 Living Animated Captions: slice word-level timestamps directly into each shot's local clock
        shot_captions: list[dict[str, Any]] = []
        if project.get("kineticCaptions", False) and sp.get("showKineticCaptions", True):
            for w in radio_cut.get("allWords") or []:
                w_st = float(w.get("startSec", w.get("start_sec", 0.0)))
                w_en = float(w.get("endSec", w.get("end_sec", w_st + 0.12)))
                if w_en >= st + 0.02 and w_st <= en - 0.02:
                    shot_captions.append({
                        "word": str(w.get("word") or ""),
                        "startSec": round(max(0.0, w_st - st), 3),
                        "endSec": round(max(0.05, min(en - st, w_en - st)), 3),
                    })

        compiled_shots.append(
            {
                "shotId": str(sp["shotId"]),
                "shotKind": kind,
                "renderer": renderer_tag,
                "startSec": round(st, 3),
                "endSec": round(en, 3),
                "durationSec": round(en - st, 3),
                "cameraMove": sp.get("cameraMove", "dolly-in"),
                "gradeMood": sp.get("gradeMood", "neutral-doc"),
                "transitionIn": sp.get("transitionIn", "cut" if idx == 0 else "cut"),
                "transitionDurSec": float(sp.get("transitionDurSec", 0.0)),
                **({"retentionBeat": sp["retentionBeat"]} if sp.get("retentionBeat") else {}),
                **({"cognitiveLoad": sp["cognitiveLoad"]} if sp.get("cognitiveLoad") else {}),
                **({"overlay": overlay} if overlay else {}),
                **({"captionWords": shot_captions, "showKineticCaptions": True} if shot_captions else {}),
                "payload": payload,
            }
        )

    if chapter_times:
        _chapter_shot_groups(chapter_times, compiled_shots, fps, radio_cut["totalDurationSec"])
    else:
        cursor = 0
        for shot in compiled_shots:
            start = round(shot["startSec"] * fps)
            end = round(shot["endSec"] * fps)
            if start != cursor or end <= start:
                raise ValueError(f"Shot {shot['shotId']!r} leaves a frame gap or overlaps the previous shot")
            cursor = end
        if cursor != round(float(radio_cut["totalDurationSec"]) * fps):
            raise ValueError("Shots must cover the full radio cut")

    # Compute exact renderDurationSec per shot compensating for outgoing xfade overlap
    # so every transition lands on the exact voice anchor AND total duration == radio_cut.totalDurationSec!
    for i, sh in enumerate(compiled_shots):
        out_overlap = 0.0
        if i + 1 < len(compiled_shots):
            nxt = compiled_shots[i + 1]
            if nxt.get("transitionIn") and nxt["transitionIn"] != "cut":
                out_overlap = _transition_overlap(nxt, fps) / fps
                if out_overlap >= min(sh["durationSec"], nxt["durationSec"]):
                    raise ValueError(f"Transition into {nxt['shotId']!r} exceeds its adjacent shots")
                nxt["transitionDurSec"] = out_overlap
        sh["renderDurationSec"] = round(sh["durationSec"] + out_overlap, 3)

    timeline = {
        "schemaVersion": str(project.get("schemaVersion") or "10.0.0"),
        "episodeId": project.get("episodeId", project_dir.name),
        "title": project.get("title", project_dir.name),
        **({"genreProfile": project["genreProfile"]} if project.get("genreProfile") else {}),
        "projectMode": project.get("projectMode", "documentary"),
        "polishPass": bool(project.get("polishPass", True)),
        **({"maxDurationSec": project["maxDurationSec"]} if "maxDurationSec" in project else {}),
        "fps": fps,
        "width": int(project.get("width", 1920)),
        "height": int(project.get("height", 1080)),
        "artDirection": project["artDirection"],
        "mediaPaths": media_paths,
        "svgPaths": svg_paths,
        "lottiePaths": lottie_paths,
        "totalDurationSec": radio_cut["totalDurationSec"],
        "shots": compiled_shots,
        **({"chapters": chapter_times, "midrollPauseTimestampsSec": radio_cut["midrollPauseTimestampsSec"]} if chapter_times else {}),
    }

    gate = validate_timeline_pre_render(timeline, radio_cut)
    timeline["preRenderGate"] = gate
    (project_dir / "timeline.otio.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate["ok"]:
        raise ValueError(f"[TIMELINE_PRE_RENDER_GATE_FAILED] {gate['errors']}")
    return timeline


def _referenced_assets(shot: dict[str, Any], paths: dict[str, str]) -> dict[str, str]:
    shot_json = json.dumps(shot)
    return {key: path for key, path in paths.items() if json.dumps(key) in shot_json}


def _needs_footage_overlay(shot: dict[str, Any]) -> bool:
    payload = shot.get("payload") or {}
    transition = payload.get("transitionFx")
    if transition is None:
        transition = shot.get("transitionIn")
    return bool(
        shot.get("overlay") or payload.get("alphaOverlay") or payload.get("impactFx")
        or transition in RENDERED_TRANSITION_OVERLAYS
        or (shot.get("showKineticCaptions") is not False and shot.get("captionWords"))
    )


def _shot_cache_hash(
    art_direction: dict[str, Any],
    shot: dict[str, Any],
    media_paths: dict[str, str],
    *,
    fps: int = 30,
    scale: float = 1.0,
    width: int = 1920,
    height: int = 1080,
    renderer_revision: str = "",
) -> str:
    # Hash ONLY asset keys referenced inside this shot's payload so swapping 1 asset never invalidates untouched shots!
    mtimes = {}
    for k, p in sorted(_referenced_assets(shot, media_paths).items()):
        pp = Path(p)
        if pp.exists():
            st = pp.stat()
            mtimes[k] = (str(pp.resolve()), st.st_size, st.st_mtime_ns)
    blob = json.dumps({
        "rendererRevision": renderer_revision, "fps": fps, "scale": round(scale, 4),
        "width": width, "height": height, "art": art_direction, "shot": shot, "m": mtimes,
    }, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def _renderer_revision() -> str:
    result = subprocess.run(
        ["node", str(RENDER_SHOT_MJS), "--mode", "revision"],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return str(json.loads(result.stdout)["rendererRevision"])


def _splice_chunk(
    chunk_files: list[tuple[dict[str, Any], Path]],
    out_mp4: Path,
    *,
    fps: int,
    draft: bool,
    polish: bool,
    target_dur: float | None = None,
    exact_frames: bool = False,
) -> Path:
    """Splice a bounded filter graph or a stream-copy list into video-only CFR."""
    ffmpeg = find_ffmpeg()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Fast lossless concat path when every transition inside this chunk is a clean hard cut and no polish pass!
    all_cuts = all(
        i == 0 or str(sh.get("transitionIn") or "cut") == "cut" or float(sh.get("transitionDurSec") or 0.0) <= 0.02
        for i, (sh, _p) in enumerate(chunk_files)
    )
    if all_cuts and not polish and target_dur is None:
        list_file = out_mp4.with_suffix(".concat.txt")
        lines = []
        for shot, mp4 in chunk_files:
            lines.append(_concat_file(mp4))
            if exact_frames:
                frames = round(float(shot["renderDurationSec"]) * fps)
                lines.append(f"duration {frames / fps:.6f}")
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-c:v", "copy", "-video_track_timescale", str(fps * 1000), "-an", str(out_mp4),
            ],
            capture_output=True, text=True, timeout=180, check=False,
        )
        list_file.unlink(missing_ok=True)
        if proc.returncode == 0 and out_mp4.exists():
            return out_mp4

    inputs: list[str] = []
    for _sh, mp4 in chunk_files:
        inputs += ["-threads", "2", "-i", str(mp4)]

    fparts: list[str] = []
    for i, (sh, _mp4) in enumerate(chunk_files):
        dur = float(sh["renderDurationSec"])
        fparts.append(
            f"[{i}:v]fps={fps},format=yuv420p,setsar=1,settb=1/{fps},"
            f"trim=end_frame={round(dur * fps)},setpts=PTS-STARTPTS[v{i}]"
        )

    cur_label = "v0"
    cur_dur = round(float(chunk_files[0][0]["renderDurationSec"]) * fps) / fps
    for i in range(1, len(chunk_files)):
        sh = chunk_files[i][0]
        tr = str(sh.get("transitionIn") or "cut")
        td = float(sh.get("transitionDurSec") or 0.0)
        next_dur = round(float(sh["renderDurationSec"]) * fps) / fps
        out_label = f"m{i}"
        if tr != "cut" and td > 0.02 and cur_dur > td + 0.05:
            offset = max(0.01, cur_dur - td)
            xf_cand = XFADE_ALIASES.get(tr, tr)
            xf_name = xf_cand if xf_cand in XFADE_TRANSITIONS else "fade"
            fparts.append(
                f"[{cur_label}][v{i}]xfade=transition={xf_name}:duration={td:.3f}:offset={offset:.4f},"
                f"fps={fps},settb=1/{fps},setpts=PTS-STARTPTS[{out_label}]"
            )
            cur_dur = offset + next_dur
        else:
            fparts.append(
                f"[{cur_label}][v{i}]concat=n=2:v=1:a=0,fps={fps},settb=1/{fps},setpts=PTS-STARTPTS[{out_label}]"
            )
            cur_dur = cur_dur + next_dur
        cur_label = out_label

    trim_suffix = (
        f"tpad=stop_mode=clone:stop=2,trim=end_frame={round(target_dur * fps)},setpts=PTS-STARTPTS"
        if target_dur is not None else "setpts=PTS-STARTPTS"
    )
    if polish:
        fparts.append(f"[{cur_label}]{trim_suffix},split=2[pbase][phi]")
        fparts.append("[phi]lutrgb=r='if(gt(val,224),val,0)':g='if(gt(val,228),val*0.58,0)':b='if(gt(val,236),val*0.28,0)',gblur=sigma=8[pglow]")
        fparts.append("[pbase][pglow]blend=all_mode=screen:all_opacity=0.06,noise=alls=1.5:allf=t+u[vfinal]")
    else:
        fparts.append(f"[{cur_label}]{trim_suffix}[vfinal]")

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex_threads", "2", "-filter_complex", ";".join(fparts),
        "-map", "[vfinal]",
        "-c:v", "libx264", "-preset", "veryfast" if draft else "medium",
        "-crf", "20" if draft else "16", "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709", "-threads", "2",
        "-video_track_timescale", str(fps * 1000), "-an",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(600, cur_dur * 12), check=False)
    if proc.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"FFmpeg chunk splice failed: {proc.stderr.strip()}")
    return out_mp4


def _concat_file(path: Path) -> str:
    quoted = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{quoted}'"


def _chapter_shot_groups(
    chapters: list[dict[str, Any]], shots: list[dict[str, Any]], fps: int, total_sec: float,
) -> list[list[dict[str, Any]]]:
    """Require frame-contiguous shots and a hard cut at each chapter edge."""
    groups = []
    cursor = 0
    index = 0
    for chapter in chapters:
        start = round(float(chapter["start_sec"]) * fps)
        end = round(float(chapter["end_sec"]) * fps)
        if start != cursor or end <= start:
            raise ValueError(f"Chapter {chapter['chapter_id']!r} does not continue the chapter timeline")
        group = []
        while index < len(shots) and cursor < end:
            shot = shots[index]
            shot_start = round(float(shot["startSec"]) * fps)
            shot_end = round(float(shot["endSec"]) * fps)
            if shot_start != cursor or not shot_start < shot_end <= end:
                raise ValueError(f"Shot {shot['shotId']!r} leaves a gap, overlaps, or crosses a chapter boundary")
            if not group and shot.get("transitionIn", "cut") != "cut":
                raise ValueError(f"Shot {shot['shotId']!r} must start its chapter with a hard cut")
            group.append(shot)
            index += 1
            cursor = shot_end
        if cursor != end:
            raise ValueError(f"Shots do not cover chapter {chapter['chapter_id']!r}")
        groups.append(group)
    if index != len(shots) or cursor != round(float(total_sec) * fps):
        raise ValueError("Chapters and shots must cover the full radio cut")
    return groups


def _transition_overlap(shot: dict[str, Any], fps: int) -> int:
    duration = float(shot.get("transitionDurSec") or 0.0)
    return round(duration * fps) if shot.get("transitionIn", "cut") != "cut" and duration > 0.02 else 0


def _splice_chapter(
    files: list[tuple[dict[str, Any], Path]], output: Path, work: Path, *,
    fps: int, draft: bool, polish: bool,
) -> None:
    """Keep filtered input groups bounded while preserving intra-chapter transitions."""
    max_inputs = 12
    level = 0
    while len(files) > max_inputs and (polish or any(_transition_overlap(shot, fps) for shot, _ in files[1:])):
        next_files = []
        for start in range(0, len(files), max_inputs):
            group = files[start : start + max_inputs]
            frames = sum(round(float(shot["renderDurationSec"]) * fps) for shot, _ in group)
            frames -= sum(_transition_overlap(shot, fps) for shot, _ in group[1:])
            part = work / f"{output.stem}_{level}_{start}.mp4"
            has_transitions = any(_transition_overlap(shot, fps) for shot, _ in group[1:])
            _splice_chunk(
                group, part, fps=fps, draft=draft, polish=False,
                target_dur=frames / fps if has_transitions else None, exact_frames=True,
            )
            next_files.append(({**group[0][0], "renderDurationSec": frames / fps}, part))
        files = next_files
        level += 1
    frames = sum(round(float(shot["renderDurationSec"]) * fps) for shot, _ in files)
    frames -= sum(_transition_overlap(shot, fps) for shot, _ in files[1:])
    needs_filter = polish or any(_transition_overlap(shot, fps) for shot, _ in files[1:])
    _splice_chunk(
        files, output, fps=fps, draft=draft, polish=polish,
        target_dur=frames / fps if needs_filter else None, exact_frames=True,
    )


def _mux_concat(list_file: Path, master_wav: Path, output_mp4: Path, duration: float) -> None:
    cmd = [
        find_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-i", str(master_wav), "-t", f"{duration:.4f}",
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-aac_coder", "fast", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart", "-shortest", str(output_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(180, duration * 0.4), check=False)
    if proc.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"FFmpeg final concat/mux failed: {proc.stderr.strip()}")


def _splice_shots_and_mux(
    timeline: dict[str, Any],
    shot_files: list[tuple[dict[str, Any], Path]],
    master_wav: Path,
    output_mp4: Path,
    *,
    draft: bool = False,
) -> Path:
    """Chapter-chunked OOM-safe FFmpeg splice + lossless -c:v copy concat + mastered audio mux."""
    fps = int(timeline.get("fps", 30))
    target_dur = float(timeline["totalDurationSec"])
    polish = bool(timeline.get("polishPass", True)) and not draft
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    chapters = timeline.get("chapters") or []
    if chapters:
        groups = _chapter_shot_groups(chapters, [shot for shot, _ in shot_files], fps, target_dur)
        chapter_dir = output_mp4.parent / "_chapter_chunks" / output_mp4.stem
        chapter_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=chapter_dir) as temp:
            work = Path(temp)
            chapter_mp4s = []
            offset = 0
            for index, group in enumerate(groups, 1):
                part = work / f"chapter_{index:02d}.mp4"
                _splice_chapter(shot_files[offset:offset + len(group)], part, work, fps=fps, draft=draft, polish=polish)
                chapter_mp4s.append(part)
                offset += len(group)
            list_file = work / "chapters.concat.txt"
            lines = []
            for part, chapter in zip(chapter_mp4s, chapters):
                frames = round(float(chapter["end_sec"]) * fps) - round(float(chapter["start_sec"]) * fps)
                lines.extend([_concat_file(part), f"duration {frames / fps:.6f}"])
            list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            staged_master = work / "master_mux.mp4"
            _mux_concat(list_file, master_wav, staged_master, target_dur)
            staged_master.replace(output_mp4)
            names = {part.name for part in chapter_mp4s}
            for part in chapter_mp4s:
                part.replace(chapter_dir / part.name)
            for stale in chapter_dir.glob("chapter_*.mp4"):
                if stale.name not in names:
                    stale.unlink()
        return output_mp4

    # Split into chapter-sized chunks (<=24 shots, always breaking on clean hard cuts when possible)
    chunk_size = 24
    chunks: list[list[tuple[dict[str, Any], Path]]] = []
    cur: list[tuple[dict[str, Any], Path]] = []
    for pair in shot_files:
        if len(cur) >= chunk_size and not _transition_overlap(pair[0], fps):
            chunks.append(cur)
            cur = []
        cur.append(pair)
    if cur:
        chunks.append(cur)

    chunk_dir = output_mp4.parent / "_chapter_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    chunk_mp4s: list[Path] = []
    for idx, ch in enumerate(chunks):
        ch_mp4 = chunk_dir / f"chunk_{idx:03d}.mp4"
        _splice_chunk(ch, ch_mp4, fps=fps, draft=draft, polish=polish)
        chunk_mp4s.append(ch_mp4)

    list_file = chunk_dir / "chunks_concat.txt"
    list_file.write_text("\n".join(_concat_file(p) for p in chunk_mp4s) + "\n", encoding="utf-8")
    try:
        _mux_concat(list_file, master_wav, output_mp4, target_dur)
    finally:
        for p in chunk_mp4s:
            p.unlink(missing_ok=True)
        list_file.unlink(missing_ok=True)
    return output_mp4


def _build_watchback_proxy(master_mp4: Path, proxy_mp4: Path, *, duration: float, animatic: bool) -> Path:
    ffmpeg = find_ffmpeg()
    enc = _h264_encode_args(
        ffmpeg, fast_hw=True, bitrate="1500k",
        preset="ultrafast" if animatic else "fast", crf="26", threads="2",
    )
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-threads",
        "2",
        "-i",
        str(master_mp4),
        "-vf",
        "scale=640:360,fps=24",
        *enc,
        "-c:a",
        "aac",
        "-aac_coder",
        "fast",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(proxy_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(180, 1.5 * duration), check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Watchback proxy failed: {proc.stderr.strip()}")
    return proxy_mp4


def _format_chapter_ts(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


def _extract_thumbnail_candidates(master_mp4: Path, duration_sec: float, out_dir: Path) -> list[str]:
    """Extract 3 crisp high-impact candidate frames (15%, 45%, 75%) for willway-automark packaging."""
    ffmpeg = find_ffmpeg()
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates: list[str] = []
    for idx, frac in enumerate((0.15, 0.45, 0.75), start=1):
        ts = max(0.5, min(max(0.5, duration_sec - 0.5), duration_sec * frac))
        jpg = out_dir / f"thumb_cand_{idx}.jpg"
        proc = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.2f}", "-i", str(master_mp4),
                "-frames:v", "1", "-q:v", "2", str(jpg),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode == 0 and jpg.exists():
            candidates.append(str(jpg.relative_to(ROOT)) if jpg.is_relative_to(ROOT) else str(jpg))
    return candidates


def _emit_marketing_handoff(
    project: dict[str, Any],
    radio_cut: dict[str, Any],
    master_mp4: Path,
    post_gate: dict[str, Any],
    *,
    proxy_mp4: Path | None = None,
    edit_critic: dict[str, Any] | None = None,
    render_mode: str = "master",
) -> Path:
    """Emit a validated master handoff or an explicitly identified review artifact."""
    gates_passed = post_gate.get("ok") is True and (edit_critic or {}).get("ok") is True
    validated_master = render_mode == "master" and gates_passed and master_mp4.is_file()
    out = master_mp4.parent / (
        "marketing_handoff.json" if validated_master else f"review_handoff.{render_mode}.json"
    )
    ep_id = str(project.get("episodeId") or master_mp4.parent.name)
    duration_sec = float(post_gate.get("actualDurationSec") or radio_cut.get("totalDurationSec") or 0.0)
    target_lang = str(project.get("targetLanguage") or "en")
    niche_track = str(project.get("nicheTrack") or project.get("genre") or "documentary-explainer")

    # Build chapters & mid-roll timestamps (support both explicit chaptered projects & single-act proofs)
    raw_chapters = radio_cut.get("chapters") or project.get("chapters") or []
    chapters_out: list[dict[str, Any]] = []
    if raw_chapters:
        for idx, ch in enumerate(raw_chapters):
            st = float(ch.get("start_sec", ch.get("startSec", 0.0)))
            # The playable end can move by a fraction of a frame during muxing.
            en = duration_sec if idx == len(raw_chapters) - 1 else float(ch.get("end_sec", ch.get("endSec", duration_sec)))
            chapters_out.append({
                "id": str(ch.get("chapter_id") or ch.get("id") or f"ch_{idx + 1:02d}"),
                "title": str(ch.get("title") or f"Chapter {idx + 1}"),
                "start_sec": round(st, 3),
                "end_sec": round(en, 3),
                "timestamp_label": _format_chapter_ts(st),
                "trailing_midroll_pause_sec": float(ch.get("trailing_pause_sec", ch.get("trailingMidrollPauseSec", 0.0))),
            })
    else:
        chapters_out.append({
            "id": "ch_01",
            "title": str(project.get("title") or ep_id),
            "start_sec": 0.0,
            "end_sec": round(duration_sec, 3),
            "timestamp_label": "00:00",
            "trailing_midroll_pause_sec": 0.0,
        })

    midroll_ts = list(radio_cut.get("midrollPauseTimestampsSec") or [])
    if "midrollPauseTimestampsSec" not in radio_cut and len(chapters_out) > 1:
        midroll_ts = [
            round(c["end_sec"] - c["trailing_midroll_pause_sec"] / 2, 3)
            for c in chapters_out[:-1] if c["trailing_midroll_pause_sec"] >= 0.8
        ]

    mla_tracks = [
        {"language": target_lang, "kind": "master", "path": str(radio_cut.get("masterWavPath") or "")},
        {"language": target_lang, "kind": "voice_only", "path": str(radio_cut.get("voiceWavPath") or "")},
    ]
    if radio_cut.get("meStemWavPath"):
        mla_tracks.append({"language": "und", "kind": "music_and_effects_stem", "path": str(radio_cut["meStemWavPath"])})

    citations: list[dict[str, Any]] = list(project.get("citations") or [])
    seen_sources = {
        str(c.get("sourceLabel") or c.get("source_label") or "").strip().lower()
        for c in citations
        if isinstance(c, dict)
    }
    for sp in project.get("shotSpecs") or project.get("visualCutSpecs") or []:
        pl = sp.get("payload") or {}
        src_label = str(pl.get("sourceLabel") or "").strip()
        if src_label and src_label.lower() not in seen_sources:
            seen_sources.add(src_label.lower())
            entry: dict[str, Any] = {
                "kind": "primary_source",
                "shotId": str(sp.get("shotId") or ""),
                "shotKind": str(sp.get("shotKind") or ""),
                "sourceLabel": src_label,
            }
            if pl.get("sourceUrl"):
                entry["sourceUrl"] = str(pl["sourceUrl"])
            if pl.get("asOfDate"):
                entry["asOfDate"] = str(pl["asOfDate"])
            citations.append(entry)
    for cred in radio_cut.get("audioCredits") or []:
        citations.append({"kind": "audio", **cred} if isinstance(cred, dict) else {"kind": "audio", "credit": str(cred)})

    thumb_candidates = (
        _extract_thumbnail_candidates(master_mp4, duration_sec, master_mp4.parent / "thumbnails")
        if render_mode == "master"
        else []
    )
    artifact_path = str(master_mp4.relative_to(ROOT)) if master_mp4.is_relative_to(ROOT) else str(master_mp4)
    checksum = None
    if master_mp4.is_file():
        with master_mp4.open("rb") as media:
            checksum = hashlib.file_digest(media, "sha256").hexdigest()
    tts_providers = set(radio_cut.get("ttsProvidersUsed") or [])

    handoff = {
        "schema_version": "1.0",
        "engine_version": str(project.get("schemaVersion") or "10.0.0"),
        "artifact_kind": render_mode,
        "quality_status": "master_validated" if validated_master else "review",
        # Deterministic gates do not constitute a semantic/editorial or licensing review.
        "publish_ready": False,
        "sha256": checksum,
        "episode_id": ep_id,
        "title": str(project.get("title") or ep_id),
        "niche_track": niche_track,
        "genre": str(project.get("genre") or niche_track),
        "target_language": target_lang,
        "mla_audio_tracks": mla_tracks,
        "duration_sec": round(duration_sec, 3),
        "master_mp4_path": artifact_path if validated_master else None,
        "artifact_mp4_path": artifact_path,
        "watchback_proxy_path": (
            str(proxy_mp4.relative_to(ROOT)) if proxy_mp4 and proxy_mp4.is_relative_to(ROOT) else (str(proxy_mp4) if proxy_mp4 else None)
        ),
        "thumbnail_candidates": thumb_candidates,
        "chapters": chapters_out,
        "midroll_pause_timestamps_sec": midroll_ts,
        "citations_bibliography": citations,
        "anti_slop_non_photorealistic_verified": False,
        "hostless_verified": False,
        "zero_synthetic_audio_verified": bool(tts_providers) and tts_providers <= {"human_wav", "silence"},
        "tts_providers_used": sorted(tts_providers),
        "loudness_mean_db": post_gate.get("meanVolumeDb"),
        "commercial_license_compliant": False,
        "post_render_gate": post_gate,
        "edit_critic": edit_critic,
    }
    with TemporaryDirectory(dir=out.parent) as temp:
        pending = Path(temp) / out.name
        pending.write_text(json.dumps(handoff, ensure_ascii=False, indent=2), encoding="utf-8")
        pending.replace(out)
    return out


def _render_graded_footage_hybrid(
    shot: dict[str, Any],
    video_path: Path,
    overlay_alpha_mov: Path | None,
    output_mp4: Path,
    *,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    animatic: bool = False,
) -> Path:
    """75x faster v10 2-Track FootageSpine: real MP4 or 2.5D archival photo + FFmpeg speed-ramp/whip-blur + Remotion AlphaOverlay."""
    ffmpeg = find_ffmpeg()
    dur = float(shot["renderDurationSec"])
    payload = shot.get("payload") or {}
    start_from = float(payload.get("startFromSec", 0.0))
    mood = str(shot.get("gradeMood") or "neutral-doc")
    cam = str(shot.get("cameraMove") or "dolly-in")
    speed_ramp = str(payload.get("speedRamp") or "")
    whip_blur_in = bool(payload.get("whipBlurIn", False))
    ov = shot.get("overlay") or {}
    ao = payload.get("alphaOverlay") or {}

    if mood == "cold-dystopia":
        eq_f = "eq=contrast=1.10:saturation=0.84:brightness=-0.04"
    elif mood == "warm-cinema":
        eq_f = "eq=contrast=1.06:saturation=1.08:brightness=-0.01"
    else:
        eq_f = "eq=contrast=1.04:saturation=1.02"

    is_still = video_path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    total_frames = max(2, int(round(dur * fps)))

    if is_still:
        # Smooth FFmpeg 2.5D Ken Burns push/pan on real archival/editorial photo (ZERO Chromium cost!)
        inputs = ["-loop", "1", "-framerate", str(fps), "-i", str(video_path)]
        if cam == "dolly-out":
            zp = f"zoompan=z='max(1.0,1.12-0.12*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={width}x{height}:fps={fps}"
        elif cam == "pan-right":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*on/{total_frames}':y='ih/2-(ih/zoom/2)':d={total_frames}:s={width}x{height}:fps={fps}"
        elif cam == "pan-left":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={width}x{height}:fps={fps}"
        else:
            zp = f"zoompan=z='min(1.12,1.0+0.12*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={width}x{height}:fps={fps}"
        base_chain = (
            f"[0:v]scale={int(width*1.35)}:{int(height*1.35)}:force_original_aspect_ratio=increase,"
            f"crop={int(width*1.35)}:{int(height*1.35)},{zp},{eq_f},vignette=PI/4.8,setsar=1[bg0]"
        )
    else:
        inputs = ["-stream_loop", "-1", "-ss", f"{start_from:.3f}", "-i", str(video_path)]
        pts_fx = ""
        if speed_ramp == "whip-in":
            pts_fx = "setpts='if(lt(T,0.75),PTS*0.45,PTS-0.4125/TB)',"
        elif speed_ramp == "dramatic-slow":
            pts_fx = "setpts=1.45*PTS,"
        base_chain = (
            f"[0:v]{pts_fx}fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},{eq_f},vignette=PI/4.8,setsar=1[bg0]"
        )

    fparts = [base_chain]
    cur = "bg0"

    # Optional 4-frame directional whip-pan motion blur on entry (high-energy editorial cut without cheesy xfade!)
    if whip_blur_in:
        fparts.append(f"[{cur}]avgblur=sizeX=26:sizeY=1:enable='lt(t,0.16)'[bgw]")
        cur = "bgw"

    # Focus Isolation optical blur/dim behind stamp-slam OR dense floating-evidence / floating-stat alpha overlays
    need_focus_blur = (
        (ov and ov.get("style") == "stamp-slam" and ov.get("blurBackground", True))
        or (isinstance(ao, dict) and ao.get("kind") == "floating-evidence" and payload.get("blurBackground", True))
        or bool(payload.get("blurBackground", False))
    )
    if need_focus_blur:
        appear_at = float(
            ov.get("appearAtSec", 0.08) if ov else (ao.get("appearAtSec", 0.14) if isinstance(ao, dict) else 0.10)
        )
        sigma = 9 if (isinstance(ao, dict) and ao.get("kind") == "floating-evidence") else 12
        fparts.append(
            f"[{cur}]split=2[sharp][toblur];"
            f"[toblur]gblur=sigma={sigma},eq=brightness=-0.16:contrast=1.05[blurred];"
            f"[sharp][blurred]overlay=0:0:enable='gte(t,{appear_at:.3f})'[bg1]"
        )
        cur = "bg1"

    if overlay_alpha_mov and overlay_alpha_mov.exists():
        if overlay_alpha_mov.suffix == ".png":
            inputs += ["-loop", "1", "-framerate", str(fps)]
        inputs += ["-i", str(overlay_alpha_mov)]
        fparts.append(f"[{cur}][1:v]overlay=0:0:format=auto:shortest=1[vout]")
        cur = "vout"

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    enc = _h264_encode_args(
        ffmpeg, fast_hw=(animatic or width < 1920), bitrate="4M" if width < 1920 else "8M",
        preset="ultrafast" if animatic else "veryfast", crf="24" if animatic else "18", threads="2",
    )
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-frames:v", str(total_frames),
        "-filter_complex_threads", "2", "-filter_complex", ";".join(fparts),
        "-map", f"[{cur}]",
        "-fps_mode", "cfr", "-r", str(fps),
        *enc,
        "-an",
        str(output_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Hybrid footage render failed for {shot['shotId']}: {proc.stderr.strip()}")
    return output_mp4


def render_project(
    project_dir: Path,
    *,
    output_mp4: Path | None = None,
    rerender_shot: str | None = None,
    draft_tts: bool = False,
    skip_audio: bool = False,
    concurrency: int = 2,
    rebundle: bool = False,
    draft: bool = False,
    animatic: bool = False,
    master_wav_override: Path | None = None,
    force_remotion: bool = False,
) -> dict[str, Any]:
    project = _load_project(project_dir)

    radio_path = project_dir / "radio_cut.json"
    if skip_audio:
        if not radio_path.is_file():
            raise FileNotFoundError(f"--skip-audio requires an existing radio cut: {radio_path}")
        radio_cut = json.loads(radio_path.read_text(encoding="utf-8"))
        if not radio_cut or (project.get("chapters") and not radio_cut.get("chapters")):
            raise ValueError("--skip-audio requires a compatible, completed radio cut")
    else:
        if master_wav_override is not None:
            raise ValueError("A derived master requires --skip-audio")
        radio_cut = build_framework_audio(project, project_dir, draft_tts=draft_tts)

    if master_wav_override is not None:
        derived = master_wav_override.resolve()
        if not derived.is_relative_to(project_dir.resolve()) or not derived.is_file():
            raise ValueError("Derived master must be an existing audio file inside the project")
        radio_cut = {**radio_cut, "masterWavPath": str(derived.relative_to(ROOT))}

    # On <=8GB RAM hosts, use crisp 960x540 (scale=0.5) for --draft previews (~2.2x faster & enables safe parallel renders!)
    host_ram_gb = 16.0
    try:
        mem_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
        host_ram_gb = mem_bytes / float(1024 ** 3)
    except Exception:
        pass
    draft_scale = (960.0 / 1920.0) if host_ram_gb <= 8.5 else (1280.0 / 1920.0)
    render_scale = draft_scale if (draft or animatic) else 1.0
    render_fps = 15 if (draft or animatic) else int(project.get("fps", 30))
    base_w = int(project.get("width", 1920))
    base_h = int(project.get("height", 1080))
    out_w = max(2, int(round(base_w * render_scale)) & ~1)
    out_h = max(2, int(round(base_h * render_scale)) & ~1)

    timeline = compile_timeline(project_dir, fps_override=render_fps)
    render_mode = "animatic" if animatic else ("draft" if draft else "master")
    edit_critic = run_v13_edit_critic(project, timeline, radio_cut, strict=False)
    if render_mode == "master" and not edit_critic["ok"]:
        return {
            "ok": False, "episodeId": timeline["episodeId"], "phase": "edit_critic",
            "editCritic": edit_critic, "marketingHandoffJson": None,
        }

    shots_cache = project_dir / "shots_cache"
    shots_cache.mkdir(parents=True, exist_ok=True)
    art = timeline["artDirection"]
    media_paths = timeline["mediaPaths"]
    svg_paths = timeline.get("svgPaths") or {}
    lottie_paths = timeline.get("lottiePaths") or {}
    registry = _engine_registry()
    resolved_backends = [registry.resolve(sh, force_remotion=force_remotion) for sh in timeline["shots"]]
    needs_remotion = any(b is None for b in resolved_backends)
    renderer_revision = _renderer_revision() if needs_remotion else "native-only"
    # Hybrid footage and mux behaviour depend ONLY on the Python video/mux helpers (not CLI flags/handoff).
    import inspect
    _py_render_sig = hashlib.sha256(
        (inspect.getsource(_render_graded_footage_hybrid) + inspect.getsource(_splice_chunk)).encode("utf-8")
    ).hexdigest()[:16]
    cache_revision = f"{renderer_revision}:{_py_render_sig}"

    native_backend_jobs: list[tuple[Any, dict[str, Any], Path]] = []
    batch_jobs: list[dict[str, Any]] = []
    hybrid_footage_jobs: list[tuple[dict[str, Any], Path, Path | None, Path]] = []
    shot_files: list[tuple[dict[str, Any], Path]] = []
    rendered_shots = 0

    rerender_set = {x.strip() for x in (rerender_shot or "").split(",") if x.strip()}
    for sh, native_backend in zip(timeline["shots"], resolved_backends):
        render_shot = copy.deepcopy(sh)
        render_shot["durationSec"] = float(sh["renderDurationSec"])
        shot_rev = (
            f"{native_backend.name}:{native_backend.revision_hash()}"
            if native_backend is not None
            else cache_revision
        )
        h = _shot_cache_hash(
            art, render_shot, {**media_paths, **svg_paths, **lottie_paths},
            fps=render_fps, scale=render_scale, width=timeline["width"], height=timeline["height"],
            renderer_revision=shot_rev,
        )
        full_mp4 = shots_cache / f"{sh['shotId']}_{h}.mp4"
        force_this = (rebundle and not rerender_set) or "ALL" in rerender_set or sh["shotId"] in rerender_set
        cached_mp4 = full_mp4
        if animatic and (force_this or not full_mp4.exists() or full_mp4.stat().st_size < 10_000):
            cached_mp4 = full_mp4.with_suffix(".animatic.mp4")

        # Detect whether this shot is a real MOVING VIDEO spine (still images route to GPU subpixel SmoothStillStage — ZERO zoompan jitter!)
        payload = render_shot.get("payload") or {}
        mkey_cand = str(payload.get("heroVideoKey") if sh["shotKind"] == "hero_video_slot" else payload.get("mediaKey") or "")
        mpath_cand = Path(media_paths[mkey_cand]) if mkey_cand in media_paths else None
        is_still_photo = bool(mpath_cand and mpath_cand.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        is_footage_video = (
            (sh["shotKind"] == "graded_footage" and not is_still_photo)
            or (sh["shotKind"] == "hero_video_slot" and mkey_cand in media_paths and not is_still_photo)
        )
        if sh["shotKind"] == "graded_footage" and is_still_photo:
            # Automatically upgrade still-photo graded_footage to jitter-free GPU subpixel SmoothStillStage!
            render_shot["shotKind"] = "smooth_still_stage"

        if force_this or not cached_mp4.exists() or cached_mp4.stat().st_size < 10_000:
            rendered_shots += 1
            if native_backend is not None:
                native_backend_jobs.append((native_backend, render_shot, cached_mp4))
            elif is_footage_video:
                mkey = str(payload.get("heroVideoKey") if sh["shotKind"] == "hero_video_slot" else payload.get("mediaKey"))
                vid_path = Path(media_paths[mkey])
                alpha_mov: Path | None = None
                if _needs_footage_overlay(sh):
                    alpha_ext = "png" if animatic else "mov"
                    alpha_mov = shots_cache / f"{sh['shotId']}_{h}_alpha.{alpha_ext}"
                    if force_this or not alpha_mov.exists() or alpha_mov.stat().st_size == 0:
                        ov_shot = copy.deepcopy(render_shot)
                        ov_shot["shotKind"] = "graded_footage"
                        ov_shot["payload"] = {**payload, "overlayOnly": True}
                        # Pass mediaPaths only if alphaOverlay references an imageKey
                        alpha = payload.get("alphaOverlay") or {}
                        ov_media = _referenced_assets(alpha, media_paths)
                        batch_jobs.append(
                            {
                                "props": {
                                    "artDirection": art,
                                    "shot": ov_shot,
                                    "mediaPaths": ov_media,
                                    "fps": render_fps,
                                    "width": timeline["width"],
                                    "height": timeline["height"],
                                },
                                "output": str(alpha_mov),
                                "transparent": True,
                                "scale": render_scale,
                                **({"mode": "still", "frame": int(render_shot["durationSec"] * render_fps * 0.6)} if animatic else {}),
                            }
                        )
                hybrid_footage_jobs.append((render_shot, vid_path, alpha_mov, cached_mp4))
            else:
                batch_jobs.append(
                    {
                        "props": {
                            "artDirection": art,
                            "shot": render_shot,
                            "mediaPaths": _referenced_assets(render_shot, media_paths),
                            "svgPaths": _referenced_assets(render_shot, svg_paths),
                            "lottiePaths": _referenced_assets(render_shot, lottie_paths),
                            "fps": render_fps,
                            "width": timeline["width"],
                            "height": timeline["height"],
                        },
                        "output": str(cached_mp4),
                        "scale": render_scale,
                        "crf": 22 if (draft or animatic) else 19,
                        **({"mode": "still", "frame": max(0, int(round(render_shot["durationSec"] * render_fps * 0.45)))} if animatic else {}),
                    }
                )
        shot_files.append((sh, cached_mp4))

    render_stats: list[dict[str, Any]] = []
    # Execute Lane A/B unified Rust-Skia + OpenBone shots in ONE persistent batch process (zero per-shot cold start!),
    # and run Lane C (Godot 4) or fallback native backends cleanly.
    skia_ready = bool(_probe_skia_compositor().get("ok"))
    skia_batch_entries: list[tuple[Any, dict[str, Any]]] = []
    other_native_jobs: list[tuple[Any, dict[str, Any], Path]] = []
    for backend, r_shot, out_cached in native_backend_jobs:
        can_batch = skia_ready and getattr(backend, "supports_skia_batch", False) and (
            backend.name != "open-bone" or bool(_probe_skia_compositor().get("openboneInProcess"))
        )
        if can_batch:
            skia_batch_entries.append((
                backend,
                _build_skia_job_spec(
                    r_shot,
                    timeline,
                    out_cached,
                    fps=render_fps,
                    width=out_w,
                    height=out_h,
                    draft=draft,
                    animatic=animatic,
                ),
            ))
        else:
            other_native_jobs.append((backend, r_shot, out_cached))

    if skia_batch_entries:
        batch_res = _render_skia_shots_batch([job for _b, job in skia_batch_entries])
        for (backend, _job), stat in zip(skia_batch_entries, batch_res):
            render_stats.append({**stat, "backend": backend.name})

    for backend, r_shot, out_cached in other_native_jobs:
        stat = backend.render_shot(
            r_shot,
            timeline,
            out_cached,
            fps=render_fps,
            width=out_w,
            height=out_h,
            draft=draft,
            animatic=animatic,
        )
        render_stats.append(stat)

    if batch_jobs:
        if animatic:
            # Animatic mode: render 1 representative still PNG per non-footage shot and wrap to MP4 in < 1s
            still_jobs = []
            still_targets: list[tuple[Path, Path, float]] = []
            for j in batch_jobs:
                if j.get("transparent"):
                    still_jobs.append(j)
                    continue
                out_mp4_p = Path(j["output"])
                png_p = out_mp4_p.with_suffix(".animatic.png")
                j2 = copy.deepcopy(j)
                j2["output"] = str(png_p)
                still_jobs.append(j2)
                still_targets.append((png_p, out_mp4_p, float(j["props"]["shot"]["durationSec"])))
            batch_json = shots_cache / "_batch_jobs_animatic.json"
            batch_json.write_text(json.dumps(still_jobs, indent=2), encoding="utf-8")
            cmd = ["node", str(RENDER_SHOT_MJS), "--batch", str(batch_json), "--concurrency", str(concurrency),
                   "--expected-revision", renderer_revision]
            if rebundle:
                cmd.append("--rebundle")
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(300, 20 * len(still_jobs)), check=False)
            if proc.returncode != 0:
                raise RuntimeError(f"Animatic still batch failed: {proc.stderr[-600:]}")
            ff = find_ffmpeg()
            for png_p, out_mp4_p, dur_s in still_targets:
                subprocess.run(
                    [
                        ff, "-y", "-hide_banner", "-loglevel", "error",
                        "-loop", "1", "-framerate", str(render_fps), "-i", str(png_p),
                        "-frames:v", str(round(dur_s * render_fps)),
                        "-vf", f"scale={out_w}:{out_h}",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p", "-threads", "2", "-an",
                        str(out_mp4_p),
                    ],
                    check=True,
                    capture_output=True,
                )
                png_p.unlink(missing_ok=True)
                render_stats.append({"ok": True, "mode": "animatic-still", "outputPath": str(out_mp4_p)})
        else:
            batch_json = shots_cache / "_batch_jobs.json"
            batch_json.write_text(json.dumps(batch_jobs, indent=2), encoding="utf-8")
            cmd = [
                "node",
                str(RENDER_SHOT_MJS),
                "--batch",
                str(batch_json),
                "--concurrency",
                str(concurrency),
                "--expected-revision",
                renderer_revision,
            ]
            if rebundle:
                cmd.append("--rebundle")
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(1800, 480 * len(batch_jobs)), check=False)
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            if proc.returncode != 0:
                raise RuntimeError(f"Remotion FrameworkShot batch failed (rc={proc.returncode}): {proc.stderr[-800:]}")
            parsed = json.loads(proc.stdout)
            render_stats = parsed.get("results") or []

    # Composite hybrid graded_footage shots with their freshly rendered Remotion alpha overlays
    for r_shot, vid_path, alpha_mov, out_cached in hybrid_footage_jobs:
        _render_graded_footage_hybrid(
            r_shot,
            vid_path,
            alpha_mov,
            out_cached,
            fps=render_fps,
            width=out_w,
            height=out_h,
            animatic=animatic,
        )
        if alpha_mov and alpha_mov.exists():
            alpha_mov.unlink(missing_ok=True)
        render_stats.append({"ok": True, "shotId": r_shot["shotId"], "mode": "hybrid-footage", "outputPath": str(out_cached)})

    ep_id = str(project.get("episodeId", project_dir.name))
    suffix = "v10_animatic" if animatic else ("v10_draft" if draft else "v10_master")
    out_mp4 = output_mp4 or (ROOT / "exports" / ep_id / f"{ep_id}_{suffix}.mp4")
    master_wav = ROOT / radio_cut["masterWavPath"]
    voice_wav = ROOT / radio_cut["voiceWavPath"]

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out_mp4.parent) as temp:
        candidate = Path(temp) / out_mp4.name
        _splice_shots_and_mux(timeline, shot_files, master_wav, candidate, draft=(draft or animatic))
        post_gate = validate_master_mp4_post_render(
            candidate,
            expected_duration_sec=float(radio_cut["totalDurationSec"]),
            voice_wav_path=voice_wav,
            intentional_silences=radio_cut.get("hardSilenceDrops"),
        )
        # v25.0 Draft UX: never discard a finished draft/animatic preview over soft audio-LRA warnings;
        # always emit watchback_proxy_draft.mp4 for visual/audio inspection while enforcing hard failure on master!
        if not post_gate["ok"] and not (draft or animatic):
            raise RuntimeError(f"[POST_RENDER_GATE_FAILED] {post_gate['errors']}")
        candidate.replace(out_mp4)
        staged_chapters = candidate.parent / "_chapter_chunks" / candidate.stem
        if staged_chapters.is_dir():
            chapter_dir = out_mp4.parent / "_chapter_chunks" / out_mp4.stem
            chapter_dir.mkdir(parents=True, exist_ok=True)
            chapters = sorted(staged_chapters.glob("chapter_*.mp4"))
            names = {part.name for part in chapters}
            for part in chapters:
                part.replace(chapter_dir / part.name)
            for stale in chapter_dir.glob("chapter_*.mp4"):
                if stale.name not in names:
                    stale.unlink()

    from concurrent.futures import ThreadPoolExecutor
    from core.subtitle_engine import write_subtitle_sidecars

    subtitles = write_subtitle_sidecars(radio_cut, out_mp4.parent, out_mp4.stem)
    review_suffix = "" if render_mode == "master" else f"_{render_mode}"
    proxy_mp4 = out_mp4.parent / f"watchback_proxy{review_suffix}.mp4"
    cut_ts = [
        (sh["shotId"], round(float(sh["startSec"]) + min(0.65, float(sh["durationSec"]) * 0.45), 3))
        for sh in timeline["shots"]
    ]
    contact_sheet_target = out_mp4.parent / f"cut_contact_sheet{review_suffix}.png"
    with ThreadPoolExecutor(max_workers=2) as post_pool:
        fut_proxy = post_pool.submit(
            _build_watchback_proxy, out_mp4, proxy_mp4, duration=radio_cut["totalDurationSec"], animatic=animatic
        )
        fut_sheet = post_pool.submit(build_cut_contact_sheet, out_mp4, cut_ts, contact_sheet_target)
        fut_proxy.result()
        contact_sheet_png = fut_sheet.result()
    handoff_path = _emit_marketing_handoff(
        project, radio_cut, out_mp4, post_gate, proxy_mp4=proxy_mp4,
        edit_critic=edit_critic, render_mode=render_mode,
    )

    return {
        "ok": edit_critic["ok"],
        "renderMode": render_mode,
        "episodeId": ep_id,
        "renderedShotsCount": rendered_shots,
        "cachedShotsCount": len(shot_files) - rendered_shots,
        "renderStats": render_stats,
        "artifactMp4": str(out_mp4),
        "masterMp4": str(out_mp4) if render_mode == "master" else None,
        "subtitleSrt": subtitles["srtPath"],
        "subtitleVtt": subtitles["vttPath"],
        "watchbackProxyMp4": str(proxy_mp4),
        "cutContactSheetPng": str(contact_sheet_png),
        "marketingHandoffJson": str(handoff_path) if render_mode == "master" else None,
        "reviewHandoffJson": str(handoff_path) if render_mode != "master" else None,
        "postRenderGate": post_gate,
        "editCritic": edit_critic,
    }


DIRECT_GUARDED_COMMANDS = ("build-audio", "render")
RUNNER_ENV_FLAG = "STUDIO_BATCH_RUNNER"


def _guard_direct_invocation(cmd: str, unsafe_direct: bool) -> None:
    """Refuse TTS/render commands unless launched by studio_batch_cli.py."""
    if cmd not in DIRECT_GUARDED_COMMANDS or unsafe_direct or os.environ.get(RUNNER_ENV_FLAG) == "1":
        if unsafe_direct:
            os.environ[RUNNER_ENV_FLAG] = "1"
        return
    sys.stderr.write(
        f"REFUSED: `{cmd}` must run through the budgeted batch gate (docs/AUTONOMOUS-AGENT-RUNBOOK.md):\n"
        "  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py preflight --manifest projects/<batch>/batch.json\n"
        "  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py audio --manifest projects/<batch>/batch.json\n"
        "  services/ai-sidecar/.venv/bin/python scripts/studio_batch_cli.py render-sample --manifest projects/<batch>/batch.json\n"
    )
    sys.exit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous Studio Framework v7.0 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate project script & timeline against deterministic v8.0 gates")
    p_val.add_argument("--project", required=True)

    parser.add_argument("--unsafe-direct", action="store_true", help=argparse.SUPPRESS)
    sub.add_parser("list-genres", help="List available multi-genre factory profiles & art direction mindsets")
    sub.add_parser("engine-status", help="Inspect availability of all 4 multi-engine 2D animation lanes")
    p_rec = sub.add_parser("recommend-stack", help="Deterministically pick Style Stack & Render Lanes for a topic prompt")
    p_rec.add_argument("--prompt", required=True, help="User topic or style prompt (Vietnamese or English)")
    p_rec.add_argument("--genre", default=None, help="Optional explicit genreProfile override")
    p_lanes = sub.add_parser("plan-lanes", help="Print deterministic per-shot lane assignment for a project before rendering")
    p_lanes.add_argument("--project", required=True)
    p_lanes.add_argument("--force-remotion", action="store_true")
    p_plan = sub.add_parser("plan-cuts", help="Print clause-level cuts from the project's radio cut")
    p_plan.add_argument("--project", required=True)

    p_aud = sub.add_parser("build-audio", help="Build 4-bus Radio Cut + Master Audio WAV")
    p_aud.add_argument("--project", required=True)
    p_aud.add_argument("--draft-tts", action="store_true")

    p_ren = sub.add_parser("render", help="Render shots (cached) -> splice -> post-render gates -> watchback proxy")
    p_ren.add_argument("--project", required=True)
    p_ren.add_argument("--output", default=None)
    p_ren.add_argument("--rerender-shot", default=None, help="Surgically re-render a single shotId (or ALL)")
    p_ren.add_argument("--draft-tts", action="store_true")
    p_ren.add_argument("--skip-audio", action="store_true")
    p_ren.add_argument("--concurrency", type=int, default=2)
    p_ren.add_argument("--rebundle", action="store_true")
    p_ren.add_argument("--draft", action="store_true", help="Fast 720p24 draft preview mode (~5x faster)")
    p_ren.add_argument("--animatic", action="store_true", help="Fast pacing animatic with one still per graphics shot and full audio")
    p_ren.add_argument("--force-remotion", action="store_true", help="Bypass native 2D animation backends and force Remotion Chromium")

    args = parser.parse_args()
    from engine_lock import enforce_engine_seal

    enforce_engine_seal()
    _guard_direct_invocation(args.cmd, args.unsafe_direct)
    if args.cmd == "engine-status":
        print(json.dumps(_engine_registry().health_report(), ensure_ascii=False, indent=2))
        return
    if args.cmd == "recommend-stack":
        print(json.dumps(
            _recommend_stack_for_prompt(args.prompt, genre_override=args.genre, registry=_engine_registry()),
            ensure_ascii=False, indent=2,
        ))
        return
    if args.cmd == "plan-lanes":
        proj_dir = Path(args.project).resolve()
        tl_path = proj_dir / "timeline.otio.json"
        data = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else _load_project(proj_dir)
        print(json.dumps(_plan_project_lanes(data, _engine_registry(), force_remotion=args.force_remotion), ensure_ascii=False, indent=2))
        return
    if args.cmd == "list-genres":
        genres = []
        for gf in sorted(GENRE_PRESET_DIR.glob("*.json")):
            g = load_genre_preset(gf.stem)
            genres.append({
                "genreId": g["genreId"],
                "displayName": g["displayName"],
                "allowedShotKinds": g.get("allowedShotKinds"),
                "forbiddenShotKinds": g.get("forbiddenShotKinds"),
                "visualPhilosophy": (g.get("mindset") or {}).get("visualPhilosophy"),
            })
        print(json.dumps({"genres": genres}, indent=2))
        return

    project_dir = Path(args.project).resolve()

    if args.cmd == "validate":
        proj = _load_project(project_dir)
        script, _ = framework_narration(proj)
        tl_path = project_dir / "timeline.otio.json"
        rc_path = project_dir / "radio_cut.json"
        timeline = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.exists() else None
        radio_cut = json.loads(rc_path.read_text(encoding="utf-8")) if rc_path.exists() else None
        s_gate = validate_script_gates(script, timeline=timeline, radio_cut=radio_cut)
        shot_gate = validate_shot_specs_schema(proj)
        out = {"scriptGate": s_gate, "shotSchemaGate": shot_gate}
        if timeline is not None:
            out["timelineGate"] = validate_timeline_pre_render(timeline, radio_cut)
        print(json.dumps(out, indent=2))
        if not s_gate["ok"] or not shot_gate["ok"] or (out.get("timelineGate") and not out["timelineGate"]["ok"]):
            sys.exit(1)
    elif args.cmd == "build-audio":
        proj = _load_project(project_dir)
        rc = build_framework_audio(proj, project_dir, draft_tts=args.draft_tts)
        print(json.dumps({"ok": True, "totalDurationSec": rc["totalDurationSec"], "masterWavPath": rc["masterWavPath"]}, indent=2))
    elif args.cmd == "plan-cuts":
        rc = json.loads((project_dir / "radio_cut.json").read_text(encoding="utf-8"))
        print(json.dumps(rc.get("visualCutPlan") or VisualCutPlanner().plan(rc), indent=2))
    elif args.cmd == "render":
        res = render_project(
            project_dir,
            output_mp4=Path(args.output).resolve() if args.output else None,
            rerender_shot=args.rerender_shot,
            draft_tts=args.draft_tts,
            skip_audio=args.skip_audio,
            concurrency=args.concurrency,
            rebundle=args.rebundle,
            draft=args.draft,
            animatic=args.animatic,
            force_remotion=args.force_remotion,
        )
        print(json.dumps(res, indent=2))
        if not res["ok"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
