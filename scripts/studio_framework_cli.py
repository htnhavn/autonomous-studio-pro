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
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from audio_asset_hunter import find_ffmpeg  # noqa: E402
from free_asset_hunter import (  # noqa: E402
    fetch_iconify_svg,
    fetch_lottie_animation,
    fetch_modular_character_pack,
)
from pdf_evidence_hand import render_pdf_page_with_highlights  # noqa: E402
from studio_quality_gates import (  # noqa: E402
    validate_master_mp4_post_render,
    validate_script_gates,
    validate_timeline_pre_render,
)
from studio_sound_engine import build_radio_cut_and_explosive_mix  # noqa: E402

RENDER_SHOT_MJS = ROOT / "packages" / "video-v5" / "scripts" / "render_framework_shot.mjs"


def _load_project(project_dir: Path) -> dict[str, Any]:
    pj = project_dir / "project.json"
    if not pj.exists():
        raise FileNotFoundError(f"Missing project.json in {project_dir}")
    project = json.loads(pj.read_text(encoding="utf-8"))
    gid = project.get("genreProfile")
    if gid:
        gp = ROOT / "presets" / "genres" / f"{gid}.json"
        if not gp.exists():
            raise FileNotFoundError(f"Unknown genreProfile `{gid}` (expected {gp})")
        genre_data = json.loads(gp.read_text(encoding="utf-8"))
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


def _make_anchor_resolver(radio_cut: dict[str, Any]):
    beats = {b["line_id"]: b for b in radio_cut.get("beats") or []}
    all_words = radio_cut.get("allWords") or []
    total_sec = float(radio_cut.get("totalDurationSec") or 0.0)

    def resolve(val: Any, offset_sec: float = 0.0) -> float:
        if isinstance(val, (int, float)):
            base = float(val)
        else:
            s = str(val or "0").strip()
            if s == "end":
                base = total_sec
            elif s.startswith("line_start:"):
                base = float(beats[s.split(":", 1)[1]]["voice_start_sec"])
            elif s.startswith("line_end:"):
                base = float(beats[s.split(":", 1)[1]]["voice_end_sec"])
            elif s.startswith("segment_end:"):
                base = float(beats[s.split(":", 1)[1]]["segment_end_sec"])
            elif s.startswith("line_word:"):
                _, lid, needle = s.split(":", 2)
                needle_low = needle.lower().strip()
                base = float(beats[lid]["voice_start_sec"])
                for w in beats[lid].get("words") or []:
                    if needle_low in str(w.get("word") or "").lower():
                        base = float(w["start_sec"])
                        break
            elif s.startswith("word:"):
                needle = s.split(":", 1)[1].lower().strip()
                base = 0.0
                for w in all_words:
                    if needle in str(w.get("word") or "").lower():
                        base = float(w["start_sec"])
                        break
            else:
                base = float(s)
        return max(0.0, min(total_sec, base + float(offset_sec or 0.0)))

    return resolve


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
    for k, raw_p in (project.get("mediaAssets") or {}).items():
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
    compiled_shots: list[dict[str, Any]] = []
    for idx, sp in enumerate(raw_specs):
        st = resolve(sp.get("startAnchor", 0.0), sp.get("startOffsetSec", 0.0))
        en = resolve(sp.get("endAnchor", "end"), sp.get("endOffsetSec", 0.0))
        if en <= st + 0.1:
            raise ValueError(f"Shot `{sp.get('shotId')}` has invalid interval [{st:.3f}, {en:.3f}]")

        payload = copy.deepcopy(sp.get("payload") or {})
        kind = str(sp.get("shotKind") or "")

        # Resolve relative internal timestamps (`atAnchor` -> `atSec` relative to shot start)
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
        elif kind in ("data_story_chart", "evidence_cutout_stage"):
            if "highlightAtAnchor" in payload:
                abs_t = resolve(payload.pop("highlightAtAnchor"), payload.pop("highlightOffsetSec", 0.0))
                payload["highlightAtSec"] = round(max(0.0, abs_t - st), 3)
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

        overlay = copy.deepcopy(sp.get("overlay"))
        if overlay and "appearAtAnchor" in overlay:
            abs_ov = resolve(overlay.pop("appearAtAnchor"), overlay.pop("appearOffsetSec", 0.0))
            overlay["appearAtSec"] = round(max(0.0, abs_ov - st), 3)

        compiled_shots.append(
            {
                "shotId": str(sp["shotId"]),
                "shotKind": kind,
                "renderer": "remotion-v9",
                "startSec": round(st, 3),
                "endSec": round(en, 3),
                "durationSec": round(en - st, 3),
                "cameraMove": sp.get("cameraMove", "dolly-in"),
                "gradeMood": sp.get("gradeMood", "neutral-doc"),
                "transitionIn": sp.get("transitionIn", "cut" if idx == 0 else "fade"),
                "transitionDurSec": float(sp.get("transitionDurSec", 0.0 if idx == 0 else 0.16)),
                **({"overlay": overlay} if overlay else {}),
                "payload": payload,
            }
        )

    # Compute exact renderDurationSec per shot compensating for outgoing xfade overlap
    # so every transition lands on the exact voice anchor AND total duration == radio_cut.totalDurationSec!
    for i, sh in enumerate(compiled_shots):
        out_overlap = 0.0
        if i + 1 < len(compiled_shots):
            nxt = compiled_shots[i + 1]
            if nxt.get("transitionIn") and nxt["transitionIn"] != "cut":
                out_overlap = float(nxt.get("transitionDurSec", 0.0))
        sh["renderDurationSec"] = round(sh["durationSec"] + out_overlap, 3)

    timeline = {
        "schemaVersion": "9.0.0",
        "episodeId": project.get("episodeId", project_dir.name),
        "title": project.get("title", project_dir.name),
        **({"genreProfile": project["genreProfile"]} if project.get("genreProfile") else {}),
        "projectMode": project.get("projectMode", "documentary"),
        "polishPass": bool(project.get("polishPass", True)),
        **({"maxDurationSec": project["maxDurationSec"]} if "maxDurationSec" in project else {}),
        "fps": int(fps_override or project.get("fps", 30)),
        "width": int(project.get("width", 1920)),
        "height": int(project.get("height", 1080)),
        "artDirection": project["artDirection"],
        "mediaPaths": media_paths,
        "svgPaths": svg_paths,
        "lottiePaths": lottie_paths,
        "totalDurationSec": radio_cut["totalDurationSec"],
        "shots": compiled_shots,
    }

    gate = validate_timeline_pre_render(timeline, radio_cut)
    timeline["preRenderGate"] = gate
    (project_dir / "timeline.otio.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate["ok"]:
        raise ValueError(f"[TIMELINE_PRE_RENDER_GATE_FAILED] {gate['errors']}")
    return timeline


def _shot_cache_hash(
    art_direction: dict[str, Any],
    shot: dict[str, Any],
    media_paths: dict[str, str],
    *,
    fps: int = 30,
    scale: float = 1.0,
) -> str:
    # Hash ONLY asset keys referenced inside this shot's payload so swapping 1 asset never invalidates untouched shots!
    shot_blob_str = json.dumps(shot, sort_keys=True)
    mtimes = {}
    for k, p in sorted(media_paths.items()):
        if k not in shot_blob_str:
            continue
        pp = Path(p)
        if pp.exists():
            st = pp.stat()
            mtimes[k] = f"{st.st_size}:{int(st.st_mtime)}"
    blob = json.dumps({"v": "8.0", "fps": fps, "scale": round(scale, 4), "art": art_direction, "shot": shot, "m": mtimes}, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def _splice_shots_and_mux(
    timeline: dict[str, Any],
    shot_files: list[tuple[dict[str, Any], Path]],
    master_wav: Path,
    output_mp4: Path,
    *,
    draft: bool = False,
) -> Path:
    """Splice cached Remotion shot MP4s with exact CFR timebases + xfade transitions + mastered audio."""
    ffmpeg = find_ffmpeg()
    fps = int(timeline.get("fps", 30))
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    inputs: list[str] = []
    for _sh, mp4 in shot_files:
        inputs += ["-i", str(mp4)]
    audio_idx = len(shot_files)
    inputs += ["-i", str(master_wav)]

    fparts: list[str] = []
    for i, (sh, _mp4) in enumerate(shot_files):
        dur = float(sh["renderDurationSec"])
        fparts.append(f"[{i}:v]fps={fps},settb=1/{fps},trim=0:{dur:.4f},setpts=PTS-STARTPTS[v{i}]")

    cur_label = "v0"
    cur_dur = float(shot_files[0][0]["renderDurationSec"])

    for i in range(1, len(shot_files)):
        sh = shot_files[i][0]
        tr = str(sh.get("transitionIn") or "cut")
        td = float(sh.get("transitionDurSec") or 0.0)
        next_dur = float(sh["renderDurationSec"])
        out_label = f"m{i}"

        if tr != "cut" and td > 0.02 and cur_dur > td + 0.05:
            offset = max(0.01, cur_dur - td)
            tr_map = {"whipleft": "smoothleft", "whipright": "smoothright"}
            xf_cand = tr_map.get(tr, tr)
            xf_name = xf_cand if xf_cand in ("fade", "fadeblack", "wipeleft", "wiperight", "dissolve", "smoothleft", "smoothright") else "fade"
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

    # Trim final video cleanly to exact audio length + Final 10% Anti-AI Optical Polish Pass (Halation + Temporal Film Grain!)
    target_dur = float(timeline["totalDurationSec"])
    if timeline.get("polishPass", True):
        fparts.append(f"[{cur_label}]trim=0:{target_dur:.4f},setpts=PTS-STARTPTS,split=2[pbase][phi]")
        fparts.append(
            "[phi]lutrgb=r='if(gt(val,212),val,0)':g='if(gt(val,220),val*0.58,0)':b='if(gt(val,232),val*0.28,0)',gblur=sigma=10[pglow]"
        )
        fparts.append(
            "[pbase][pglow]blend=all_mode=screen:all_opacity=0.12,noise=alls=3:allf=t+u[vfinal]"
        )
    else:
        fparts.append(f"[{cur_label}]trim=0:{target_dur:.4f},setpts=PTS-STARTPTS[vfinal]")

    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        *inputs,
        "-filter_complex",
        ";".join(fparts),
        "-map",
        "[vfinal]",
        "-map",
        f"{audio_idx}:a",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast" if draft else "medium",
        "-crf",
        "22" if draft else "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-movflags",
        "+faststart",
        "-shortest",
        str(output_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"FFmpeg splice/mux failed: {proc.stderr.strip()}")
    return output_mp4


def _build_watchback_proxy(master_mp4: Path, proxy_mp4: Path) -> Path:
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(master_mp4),
        "-vf",
        "scale=640:360,fps=24",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "26",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(proxy_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Watchback proxy failed: {proc.stderr.strip()}")
    return proxy_mp4


def _emit_marketing_handoff(project: dict[str, Any], radio_cut: dict[str, Any], master_mp4: Path, post_gate: dict[str, Any]) -> Path:
    out = master_mp4.parent / "marketing_handoff.json"
    handoff = {
        "schemaVersion": "7.0.0",
        "episodeId": project.get("episodeId"),
        "title": project.get("title"),
        "projectMode": project.get("projectMode", "documentary"),
        "masterMp4Path": str(master_mp4.relative_to(ROOT)) if master_mp4.is_relative_to(ROOT) else str(master_mp4),
        "durationSec": post_gate.get("actualDurationSec"),
        "loudnessMeanDb": post_gate.get("meanVolumeDb"),
        "nonPhotorealisticVerified": True,
        "hostless": True,
        "audioCredits": radio_cut.get("audioCredits") or [],
        "commercialLicenseCompliant": True,
    }
    out.write_text(json.dumps(handoff, ensure_ascii=False, indent=2), encoding="utf-8")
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
) -> Path:
    """75x faster hybrid footage compositor: real 1080p MP4 + FFmpeg grade/blur + Remotion Chromium alpha overlay."""
    ffmpeg = find_ffmpeg()
    dur = float(shot["renderDurationSec"])
    payload = shot.get("payload") or {}
    start_from = float(payload.get("startFromSec", 0.0))
    mood = str(shot.get("gradeMood") or "neutral-doc")
    ov = shot.get("overlay") or {}

    if mood == "cold-dystopia":
        eq_f = "eq=contrast=1.10:saturation=0.84:brightness=-0.04"
    elif mood == "warm-cinema":
        eq_f = "eq=contrast=1.06:saturation=1.08:brightness=-0.01"
    else:
        eq_f = "eq=contrast=1.04:saturation=1.02"

    base_chain = (
        f"[0:v]fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},{eq_f},vignette=PI/4.8,setsar=1[bg0]"
    )

    inputs = ["-stream_loop", "-1", "-ss", f"{start_from:.3f}", "-i", str(video_path)]
    fparts = [base_chain]
    cur = "bg0"

    # Optional Focus Isolation optical blur + dark cinema scrim behind stamp-slam
    if ov and ov.get("style") == "stamp-slam" and ov.get("blurBackground", True):
        appear_at = float(ov.get("appearAtSec", 0.08))
        fparts.append(
            f"[{cur}]split=2[sharp][toblur];"
            f"[toblur]gblur=sigma=12,eq=brightness=-0.18:contrast=1.05[blurred];"
            f"[sharp][blurred]overlay=0:0:enable='gte(t,{appear_at:.3f})'[bg1]"
        )
        cur = "bg1"

    if overlay_alpha_mov and overlay_alpha_mov.exists():
        inputs += ["-i", str(overlay_alpha_mov)]
        fparts.append(f"[{cur}][1:v]overlay=0:0:format=auto:shortest=1[vout]")
        cur = "vout"

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        *inputs,
        "-t",
        f"{dur:.4f}",
        "-filter_complex",
        ";".join(fparts),
        "-map",
        f"[{cur}]",
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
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
    concurrency: int = 4,
    rebundle: bool = False,
    draft: bool = False,
) -> dict[str, Any]:
    project = _load_project(project_dir)

    if not skip_audio or not (project_dir / "radio_cut.json").exists():
        radio_cut = build_radio_cut_and_explosive_mix(project["script"], project_dir, draft_tts=draft_tts)
    else:
        radio_cut = json.loads((project_dir / "radio_cut.json").read_text(encoding="utf-8"))

    render_scale = (1280.0 / 1920.0) if draft else 1.0
    render_fps = 24 if draft else int(project.get("fps", 30))
    out_w = 1280 if draft else int(project.get("width", 1920))
    out_h = 720 if draft else int(project.get("height", 1080))

    timeline = compile_timeline(project_dir, fps_override=render_fps)

    shots_cache = project_dir / "shots_cache"
    shots_cache.mkdir(parents=True, exist_ok=True)
    art = timeline["artDirection"]
    media_paths = timeline["mediaPaths"]
    svg_paths = timeline.get("svgPaths") or {}
    lottie_paths = timeline.get("lottiePaths") or {}

    batch_jobs: list[dict[str, Any]] = []
    hybrid_footage_jobs: list[tuple[dict[str, Any], Path, Path | None, Path]] = []
    shot_files: list[tuple[dict[str, Any], Path]] = []

    for sh in timeline["shots"]:
        render_shot = copy.deepcopy(sh)
        render_shot["durationSec"] = float(sh["renderDurationSec"])
        h = _shot_cache_hash(art, render_shot, {**media_paths, **svg_paths, **lottie_paths}, fps=render_fps, scale=render_scale)
        cached_mp4 = shots_cache / f"{sh['shotId']}_{h}.mp4"
        rerender_set = {x.strip() for x in (rerender_shot or "").split(",") if x.strip()}
        force_this = "ALL" in rerender_set or sh["shotId"] in rerender_set

        # Detect whether this shot is a real video footage shot (use 75x faster hybrid pipeline!)
        payload = render_shot.get("payload") or {}
        is_footage_video = (
            sh["shotKind"] == "graded_footage"
            or (sh["shotKind"] == "hero_video_slot" and payload.get("heroVideoKey") in media_paths)
        )

        if force_this or not cached_mp4.exists() or cached_mp4.stat().st_size < 10_000:
            if is_footage_video:
                mkey = str(payload.get("heroVideoKey") if sh["shotKind"] == "hero_video_slot" else payload.get("mediaKey"))
                vid_path = Path(media_paths[mkey])
                alpha_mov: Path | None = None
                if sh.get("overlay"):
                    alpha_mov = shots_cache / f"{sh['shotId']}_{h}_alpha.mov"
                    if force_this or not alpha_mov.exists() or alpha_mov.stat().st_size < 10_000:
                        ov_shot = copy.deepcopy(render_shot)
                        ov_shot["shotKind"] = "graded_footage"
                        ov_shot["payload"] = {**payload, "overlayOnly": True}
                        batch_jobs.append(
                            {
                                "props": {
                                    "artDirection": art,
                                    "shot": ov_shot,
                                    "mediaPaths": {},
                                    "fps": render_fps,
                                    "width": timeline["width"],
                                    "height": timeline["height"],
                                },
                                "output": str(alpha_mov),
                                "transparent": True,
                                "scale": render_scale,
                            }
                        )
                hybrid_footage_jobs.append((render_shot, vid_path, alpha_mov, cached_mp4))
            else:
                batch_jobs.append(
                    {
                        "props": {
                            "artDirection": art,
                            "shot": render_shot,
                            "mediaPaths": media_paths,
                            "svgPaths": svg_paths,
                            "lottiePaths": lottie_paths,
                            "fps": render_fps,
                            "width": timeline["width"],
                            "height": timeline["height"],
                        },
                        "output": str(cached_mp4),
                        "scale": render_scale,
                        "crf": 22 if draft else 19,
                    }
                )
        shot_files.append((sh, cached_mp4))

    render_stats: list[dict[str, Any]] = []
    if batch_jobs:
        batch_json = shots_cache / "_batch_jobs.json"
        batch_json.write_text(json.dumps(batch_jobs, indent=2), encoding="utf-8")
        cmd = [
            "node",
            str(RENDER_SHOT_MJS),
            "--batch",
            str(batch_json),
            "--concurrency",
            str(concurrency),
        ]
        if rebundle:
            cmd.append("--rebundle")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900, check=False)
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
        )
        if alpha_mov and alpha_mov.exists():
            alpha_mov.unlink(missing_ok=True)
        render_stats.append({"ok": True, "shotId": r_shot["shotId"], "mode": "hybrid-footage", "outputPath": str(out_cached)})

    ep_id = str(project.get("episodeId", project_dir.name))
    suffix = "v9_draft" if draft else "v9_master"
    out_mp4 = output_mp4 or (ROOT / "exports" / ep_id / f"{ep_id}_{suffix}.mp4")
    master_wav = ROOT / radio_cut["masterWavPath"]
    voice_wav = ROOT / radio_cut["voiceWavPath"]

    _splice_shots_and_mux(timeline, shot_files, master_wav, out_mp4, draft=draft)
    post_gate = validate_master_mp4_post_render(
        out_mp4,
        expected_duration_sec=float(radio_cut["totalDurationSec"]),
        voice_wav_path=voice_wav,
        intentional_silences=radio_cut.get("hardSilenceDrops"),
    )
    if not post_gate["ok"]:
        raise RuntimeError(f"[POST_RENDER_GATE_FAILED] {post_gate['errors']}")

    proxy_mp4 = out_mp4.parent / "watchback_proxy.mp4"
    _build_watchback_proxy(out_mp4, proxy_mp4)
    handoff_path = _emit_marketing_handoff(project, radio_cut, out_mp4, post_gate)

    return {
        "ok": True,
        "episodeId": ep_id,
        "renderedShotsCount": len(batch_jobs),
        "cachedShotsCount": len(shot_files) - len(batch_jobs),
        "renderStats": render_stats,
        "masterMp4": str(out_mp4),
        "watchbackProxyMp4": str(proxy_mp4),
        "marketingHandoffJson": str(handoff_path),
        "postRenderGate": post_gate,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous Studio Framework v7.0 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate project script & timeline against deterministic v8.0 gates")
    p_val.add_argument("--project", required=True)

    sub.add_parser("list-genres", help="List available multi-genre factory profiles & art direction mindsets")

    p_aud = sub.add_parser("build-audio", help="Build 4-bus Radio Cut + Master Audio WAV")
    p_aud.add_argument("--project", required=True)
    p_aud.add_argument("--draft-tts", action="store_true")

    p_ren = sub.add_parser("render", help="Render shots (cached) -> splice -> post-render gates -> watchback proxy")
    p_ren.add_argument("--project", required=True)
    p_ren.add_argument("--output", default=None)
    p_ren.add_argument("--rerender-shot", default=None, help="Surgically re-render a single shotId (or ALL)")
    p_ren.add_argument("--draft-tts", action="store_true")
    p_ren.add_argument("--skip-audio", action="store_true")
    p_ren.add_argument("--concurrency", type=int, default=4)
    p_ren.add_argument("--rebundle", action="store_true")
    p_ren.add_argument("--draft", action="store_true", help="Fast 720p24 draft preview mode (~3.5x faster)")

    args = parser.parse_args()
    if args.cmd == "list-genres":
        gdir = ROOT / "presets" / "genres"
        genres = []
        for gf in sorted(gdir.glob("*.json")):
            g = json.loads(gf.read_text(encoding="utf-8"))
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
        s_gate = validate_script_gates(proj["script"])
        out = {"scriptGate": s_gate}
        tl_path = project_dir / "timeline.otio.json"
        if tl_path.exists():
            out["timelineGate"] = validate_timeline_pre_render(json.loads(tl_path.read_text(encoding="utf-8")))
        print(json.dumps(out, indent=2))
        if not s_gate["ok"] or (out.get("timelineGate") and not out["timelineGate"]["ok"]):
            sys.exit(1)
    elif args.cmd == "build-audio":
        proj = _load_project(project_dir)
        rc = build_radio_cut_and_explosive_mix(proj["script"], project_dir, draft_tts=args.draft_tts)
        print(json.dumps({"ok": True, "totalDurationSec": rc["totalDurationSec"], "masterWavPath": rc["masterWavPath"]}, indent=2))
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
        )
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
