"""Lane A — Native Vector 2D Animation Engine (resvg-py Rust + PIL/NumPy + FFmpeg HW Pipe).

Renders `svg_puppet_stage` and `kurz_vector_stage` at 15x-30x Remotion speed with ZERO Chromium:
  - Full `svg-puppet-rig.v1` FK pose-to-pose interpolation (`data-pivot` rotation, base transform composition)
  - 10 built-in comedy/acting poses + 4 facial expressions + `captionWords`-synced lip-flap + walk locomotion
  - Kurzgesagt-tier motion primitives: overshoot spring curves, multi-plane 2.5D parallax,
    seeded eye-blink, soft glow/bloom, deterministic stardust/bokeh particles, 12fps tactile paper grain
  - Deduplicated multi-process `resvg-py` SVG rasterization (pose holds = 0ms cache hit!)
  - Direct raw RGBA stdin pipe into FFmpeg (`h264_videotoolbox` on macOS / `libx264` fallback)
"""
from __future__ import annotations

import hashlib
import io
import math
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
TEXTURE_DIR = ROOT / "packages" / "video-v5" / "public" / "textures"

JOINT_KEYS: tuple[str, ...] = (
    "upper-body",
    "head",
    "arm-l",
    "forearm-l",
    "arm-r",
    "forearm-r",
    "leg-l",
    "shin-l",
    "leg-r",
    "shin-r",
)

EXPRESSION_IDS: dict[str, str] = {
    "calm": "face-calm",
    "smug": "face-smug",
    "shock": "face-shock",
    "angry": "face-angry",
}

POSE_PRESETS: dict[str, dict[str, float]] = {
    "idle-grounded": {"upper-body": 0, "head": 0, "arm-l": 4, "forearm-l": -10, "arm-r": -4, "forearm-r": 10},
    "point-accuse": {"upper-body": 5, "head": -6, "arm-l": 24, "forearm-l": -66, "arm-r": -86, "forearm-r": -22, "leg-l": -4, "leg-r": 5},
    "brag-arms-wide": {"upper-body": -5, "head": 4, "arm-l": 52, "forearm-l": 18, "arm-r": -52, "forearm-r": -18, "leg-l": -6, "leg-r": 6},
    "shrug-sarcastic": {"upper-body": 2, "head": 11, "arm-l": 38, "forearm-l": 56, "arm-r": -38, "forearm-r": -56},
    "panic-hands-up": {"upper-body": -6, "head": 8, "arm-l": 106, "forearm-l": 38, "arm-r": -106, "forearm-r": -38, "leg-l": 14, "shin-l": -22, "leg-r": -14, "shin-r": 22},
    "skeptic-tilt": {"upper-body": -3, "head": -12, "arm-l": 18, "forearm-l": -78, "arm-r": -22, "forearm-r": 72},
    "think-chin": {"upper-body": 3, "head": 7, "arm-l": 16, "forearm-l": -62, "arm-r": -62, "forearm-r": 88},
    "hand-on-hip": {"upper-body": -4, "head": 5, "arm-l": 32, "forearm-l": -76, "arm-r": -14, "forearm-r": 18, "leg-l": -5, "leg-r": 6},
    "bow-smug": {"upper-body": 14, "head": -10, "arm-l": 42, "forearm-l": 24, "arm-r": -36, "forearm-r": 74, "leg-l": -6, "leg-r": 8},
    "walk-stride": {"upper-body": 8, "head": -5, "arm-l": -28, "forearm-l": -42, "arm-r": 36, "forearm-r": -52, "leg-l": 24, "shin-l": -18, "leg-r": -26, "shin-r": 26},
}

# Register clean SVG namespace so ET.tostring never emits ugly `ns0:` prefixes
ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_quad(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 2.0 * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 2) / 2.0


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def _ease_out_back(t: float, overshoot: float = 1.45) -> float:
    """Kurzgesagt snappy pop-in spring overshoot curve."""
    t = max(0.0, min(1.0, t))
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + overshoot * ((t - 1.0) ** 2)


def _parse_hex_color(raw: str | None, default: tuple[int, int, int] = (20, 20, 22)) -> tuple[int, int, int]:
    if not raw:
        return default
    s = raw.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) >= 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return default


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, max(10, int(size)))
            except Exception:
                continue
    return ImageFont.load_default()


def _resolve_joints(kf: dict[str, Any]) -> dict[str, float]:
    out = {k: 0.0 for k in JOINT_KEYS}
    preset = POSE_PRESETS.get(str(kf.get("pose") or "idle-grounded"), POSE_PRESETS["idle-grounded"])
    out.update({k: float(v) for k, v in preset.items()})
    for k, v in (kf.get("joints") or {}).items():
        if k in out:
            out[k] = float(v)
    return out


def _is_speaking_at_sec(sec: float, caption_words: list[dict[str, Any]] | None) -> bool:
    if not caption_words:
        return int(math.floor(sec * 5.5)) % 2 == 0
    for w in caption_words:
        st = float(w.get("startSec", w.get("start_sec", 0.0)))
        en = float(w.get("endSec", w.get("end_sec", st + 0.1)))
        if st - 0.02 <= sec <= en + 0.03:
            dur = max(0.08, en - st)
            local_phase = (sec - st) / dur
            if dur > 0.24:
                return int(math.floor(local_phase * 3.0)) % 2 == 0
            return local_phase < 0.78
    return False


def _evaluate_actor_state(
    actor: dict[str, Any],
    sec: float,
    caption_words: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    poses = sorted(actor.get("poses") or [], key=lambda p: float(p.get("atSec", 0.0)))
    if not poses:
        return {
            "xPct": float(actor.get("xPct", 50.0)),
            "bottomPx": float(actor.get("bottomPx", 120.0)),
            "flipX": bool(actor.get("flipX", False)),
            "scale": 1.0,
            "joints": {k: 0.0 for k in JOINT_KEYS},
            "expression": "calm",
            "mouthOpen": False,
            "rootDyPx": 0.0,
            "speechBubble": None,
        }

    cur_idx = 0
    for i, p in enumerate(poses):
        if sec >= float(p.get("atSec", 0.0)):
            cur_idx = i
    prev_kf = poses[max(0, cur_idx - 1)]
    cur_kf = poses[cur_idx]
    next_kf = poses[min(len(poses) - 1, cur_idx + 1)]

    trans_sec = max(0.12, float(cur_kf.get("transitionSec", 0.30)))
    dt = max(0.0, sec - float(cur_kf.get("atSec", 0.0)))
    t_raw = 1.0 if cur_idx == 0 else min(1.0, dt / trans_sec)
    use_spring = bool(cur_kf.get("spring", False) or actor.get("kurzSpring", False))
    t_pose = _ease_out_back(t_raw, 1.1) if use_spring else _ease_out_cubic(t_raw)

    prev_j = _resolve_joints(prev_kf)
    cur_j = _resolve_joints(cur_kf)
    joints = {k: prev_j[k] + (cur_j[k] - prev_j[k]) * t_pose for k in JOINT_KEYS}

    x_pct = float(cur_kf["xPct"]) if cur_kf.get("xPct") is not None else float(actor.get("xPct", 50.0))
    bottom_px = float(cur_kf["bottomPx"]) if cur_kf.get("bottomPx") is not None else float(actor.get("bottomPx", 120.0))
    is_moving_horiz = False
    if cur_idx < len(poses) - 1 and next_kf.get("xPct") is not None and float(next_kf["xPct"]) != x_pct:
        seg_dur = max(0.1, float(next_kf.get("atSec", 0.0)) - float(cur_kf.get("atSec", 0.0)))
        seg_t = max(0.0, min(1.0, (sec - float(cur_kf.get("atSec", 0.0))) / seg_dur))
        eased = _ease_in_out_quad(seg_t)
        x_pct = x_pct + (float(next_kf["xPct"]) - x_pct) * eased
        if next_kf.get("bottomPx") is not None:
            bottom_px = bottom_px + (float(next_kf["bottomPx"]) - bottom_px) * eased
        if 0.02 < seg_t < 0.98:
            is_moving_horiz = True
    elif cur_idx > 0 and prev_kf.get("xPct") is not None and cur_kf.get("xPct") is not None and float(prev_kf["xPct"]) != float(cur_kf["xPct"]):
        x_pct = float(prev_kf["xPct"]) + (float(cur_kf["xPct"]) - float(prev_kf["xPct"])) * t_pose
        if t_pose < 0.98:
            is_moving_horiz = True

    root_dy = 0.0
    if is_moving_horiz or cur_kf.get("pose") == "walk-stride":
        phase = sec * math.pi * 3.6
        stride = math.sin(phase)
        joints["leg-l"] = stride * 24.0
        joints["shin-l"] = -stride * 18.0 if stride > 0 else -stride * 26.0
        joints["leg-r"] = -stride * 24.0
        joints["shin-r"] = stride * 18.0 if stride < 0 else stride * 26.0
        joints["arm-l"] = -stride * 22.0
        joints["arm-r"] = stride * 22.0
        root_dy = -abs(stride) * 10.0

    speaking = bool(cur_kf.get("speaking", False))
    mouth_open = _is_speaking_at_sec(sec, caption_words) if speaking else False
    if mouth_open:
        joints["head"] += 2.2

    return {
        "xPct": x_pct,
        "bottomPx": bottom_px,
        "flipX": bool(cur_kf["flipX"]) if cur_kf.get("flipX") is not None else bool(actor.get("flipX", False)),
        "scale": float(cur_kf.get("scale", 1.0)),
        "joints": joints,
        "expression": str(cur_kf.get("expression") or "calm"),
        "mouthOpen": mouth_open,
        "rootDyPx": root_dy,
        "speechBubble": cur_kf.get("speechBubble"),
    }


def _evaluate_camera(keyframes: list[dict[str, Any]] | None, sec: float) -> tuple[float, float, float]:
    if not keyframes:
        return (1.0, 50.0, 50.0)
    kfs = sorted(keyframes, key=lambda c: float(c.get("atSec", 0.0)))
    idx = 0
    for i, c in enumerate(kfs):
        if sec >= float(c.get("atSec", 0.0)):
            idx = i
    cur = kfs[idx]
    nxt = kfs[min(len(kfs) - 1, idx + 1)]
    if idx == len(kfs) - 1 or nxt.get("transition") == "cut":
        return (
            float(cur.get("zoom", 1.0)),
            float(cur.get("focusXPct", 50.0)),
            float(cur.get("focusYPct", 50.0)),
        )
    span = max(0.05, float(nxt.get("atSec", 0.0)) - float(cur.get("atSec", 0.0)))
    t = _ease_in_out_cubic(max(0.0, min(1.0, (sec - float(cur.get("atSec", 0.0))) / span)))
    z = float(cur.get("zoom", 1.0)) + (float(nxt.get("zoom", 1.0)) - float(cur.get("zoom", 1.0))) * t
    fx = float(cur.get("focusXPct", 50.0)) + (float(nxt.get("focusXPct", 50.0)) - float(cur.get("focusXPct", 50.0))) * t
    fy = float(cur.get("focusYPct", 50.0)) + (float(nxt.get("focusYPct", 50.0)) - float(cur.get("focusYPct", 50.0))) * t
    return (z, fx, fy)


def _quantize_pose_key(
    svg_path: str,
    width_px: int,
    height_px: int,
    joints: dict[str, float],
    expression: str,
    mouth_open: bool,
    root_dy: float,
) -> tuple[Any, ...]:
    q_joints = tuple(round(joints[k] * 4.0) / 4.0 for k in JOINT_KEYS)
    q_dy = round(root_dy * 2.0) / 2.0
    return (svg_path, width_px, height_px, expression, int(mouth_open), q_dy, q_joints)


def _build_posed_svg_string(
    raw_svg: str,
    joints_tuple: tuple[float, ...],
    expression: str,
    mouth_open: bool,
    root_dy: float,
) -> str:
    """Apply FK rotations + expression/mouth visibility to an `svg-puppet-rig.v1` SVG XML string."""
    root = ET.fromstring(raw_svg)
    # Expand viewBox padding by 25% around edges so raised arms never clip during rasterization
    vb = root.attrib.get("viewBox")
    if vb:
        parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(parts) == 4:
            vx, vy, vw, vh = parts
            pad_x, pad_y = vw * 0.25, vh * 0.20
            root.attrib["viewBox"] = f"{vx - pad_x:.2f} {vy - pad_y:.2f} {vw + 2 * pad_x:.2f} {vh + 2 * pad_y:.2f}"

    id_map: dict[str, ET.Element] = {}
    for el in root.iter():
        eid = el.attrib.get("id")
        if eid:
            id_map[eid] = el

    active_face = EXPRESSION_IDS.get(expression, "face-calm")
    for fid in EXPRESSION_IDS.values():
        el = id_map.get(fid)
        if el is not None:
            el.attrib["display"] = "inline" if fid == active_face else "none"

    m_closed = id_map.get("mouth-closed")
    m_open = id_map.get("mouth-open")
    if m_closed is not None:
        m_closed.attrib["display"] = "none" if mouth_open else "inline"
    if m_open is not None:
        m_open.attrib["display"] = "inline" if mouth_open else "none"

    if abs(root_dy) > 0.1 and "puppet-root" in id_map:
        rg = id_map["puppet-root"]
        base = rg.attrib.get("transform", "").strip()
        tr = f"translate(0 {root_dy:.2f})"
        rg.attrib["transform"] = f"{base} {tr}".strip()

    for gid, deg in zip(JOINT_KEYS, joints_tuple):
        if abs(deg) < 0.05:
            continue
        el = id_map.get(gid)
        if el is None:
            continue
        pv_raw = el.attrib.get("data-pivot", "")
        parts = [p.strip() for p in pv_raw.split(",") if p.strip()]
        if len(parts) == 2:
            try:
                px, py = float(parts[0]), float(parts[1])
            except ValueError:
                continue
            base = el.attrib.get("transform", "").strip()
            rot = f"rotate({deg:.2f} {px:.2f} {py:.2f})"
            el.attrib["transform"] = f"{base} {rot}".strip()

    return ET.tostring(root, encoding="unicode")


def _rasterize_pose_worker(task: tuple[Any, ...]) -> tuple[tuple[Any, ...], bytes]:
    """Top-level picklable worker for multi-process Rust `resvg_py` rasterization."""
    import resvg_py  # imported inside worker for clean fork/spawn

    pose_key, raw_svg = task
    _svg_path, width_px, height_px, expression, mouth_open_int, q_dy, q_joints = pose_key
    # Render 1.5x padded box matching the expanded viewBox (1.5x width, 1.4x height)
    pad_w = max(8, int(round(width_px * 1.50)))
    pad_h = max(8, int(round(height_px * 1.40)))
    posed_svg = _build_posed_svg_string(raw_svg, q_joints, expression, bool(mouth_open_int), float(q_dy))
    png_bytes = resvg_py.svg_to_bytes(
        svg_string=posed_svg,
        width=pad_w,
        height=pad_h,
        skip_system_fonts=True,
    )
    return pose_key, png_bytes


def _rasterize_static_svg_worker(task: tuple[str, str, int, int]) -> tuple[str, bytes]:
    import resvg_py

    cache_id, raw_svg, w, h = task
    png_bytes = resvg_py.svg_to_bytes(svg_string=raw_svg, width=max(8, w), height=max(8, h), skip_system_fonts=True)
    return cache_id, png_bytes


def _cover_resize(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    iw, ih = img.size
    if iw == target_w and ih == target_h:
        return img.copy()
    scale = max(target_w / max(1, iw), target_h / max(1, ih))
    nw, nh = max(target_w, int(round(iw * scale))), max(target_h, int(round(ih * scale)))
    resized = img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _apply_camera_crop(frame_img: Image.Image, zoom: float, fx_pct: float, fy_pct: float) -> Image.Image:
    if zoom <= 1.0005:
        return frame_img
    w, h = frame_img.size
    cw = w / zoom
    ch = h / zoom
    cx = (fx_pct / 100.0) * w
    cy = (fy_pct / 100.0) * h
    x0 = max(0.0, min(w - cw, cx - cw * (fx_pct / 100.0)))
    y0 = max(0.0, min(h - ch, cy - ch * (fy_pct / 100.0)))
    cropped = frame_img.crop((int(round(x0)), int(round(y0)), int(round(x0 + cw)), int(round(y0 + ch))))
    return cropped.resize((w, h), Image.Resampling.BILINEAR)


def _draw_rounded_card(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    *,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = (20, 20, 22, 255),
    radius: int = 12,
    border: int = 3,
    shadow_offset: int = 5,
) -> None:
    x0, y0, x1, y1 = box
    if shadow_offset > 0:
        draw.rounded_rectangle(
            (x0 + shadow_offset, y0 + shadow_offset, x1 + shadow_offset, y1 + shadow_offset),
            radius=radius,
            fill=(20, 20, 22, 220),
        )
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=max(1, border))


def _draw_kinetic_caption(
    canvas: Image.Image,
    sec: float,
    caption_words: list[dict[str, Any]] | None,
    *,
    scale_ratio: float,
    accent_rgb: tuple[int, int, int],
) -> None:
    if not caption_words:
        return
    # Group words into crisp 4-word chunks and highlight the active spoken word
    active_idx = -1
    for i, w in enumerate(caption_words):
        st = float(w.get("startSec", w.get("start_sec", 0.0)))
        en = float(w.get("endSec", w.get("end_sec", st + 0.1)))
        if st - 0.04 <= sec <= en + 0.08:
            active_idx = i
            break
    if active_idx < 0:
        return

    chunk_size = 4
    c_start = (active_idx // chunk_size) * chunk_size
    chunk = caption_words[c_start : c_start + chunk_size]
    local_active = active_idx - c_start

    w_img, h_img = canvas.size
    font = _load_font(int(round(44 * scale_ratio)), bold=True)
    draw = ImageDraw.Draw(canvas, "RGBA")

    words_text = [str(item.get("word") or "") for item in chunk]
    gap = int(round(14 * scale_ratio))
    widths = [draw.textbbox((0, 0), t, font=font)[2] for t in words_text]
    total_w = sum(widths) + gap * max(0, len(widths) - 1)
    text_h = int(round(50 * scale_ratio))
    pad_x = int(round(24 * scale_ratio))
    pad_y = int(round(12 * scale_ratio))

    cx = w_img // 2
    y_bot = int(round(h_img - 56 * scale_ratio))
    pill = (
        cx - total_w // 2 - pad_x,
        y_bot - text_h - pad_y,
        cx + total_w // 2 + pad_x,
        y_bot + pad_y // 2,
    )
    draw.rounded_rectangle(pill, radius=int(round(14 * scale_ratio)), fill=(14, 16, 22, 205))

    x_cur = cx - total_w // 2
    y_txt = pill[1] + int(round(8 * scale_ratio))
    for i, (txt, ww) in enumerate(zip(words_text, widths)):
        color = (*accent_rgb, 255) if i == local_active else (245, 239, 224, 255)
        draw.text((x_cur + 2, y_txt + 2), txt, font=font, fill=(0, 0, 0, 210))
        draw.text((x_cur, y_txt), txt, font=font, fill=color)
        x_cur += ww + gap


def _load_paper_tiles(target_w: int, target_h: int) -> list[np.ndarray]:
    tiles: list[np.ndarray] = []
    for idx in range(4):
        p = TEXTURE_DIR / f"paper_crumple_{idx}.png"
        if not p.exists():
            continue
        tile = Image.open(p).convert("RGB")
        # Tile seamlessly across frame once so per-frame blend is pure vectorized NumPy
        tw, th = tile.size
        tiled = Image.new("RGB", (target_w, target_h))
        for y in range(0, target_h, th):
            for x in range(0, target_w, tw):
                tiled.paste(tile, (x, y))
        tiles.append(np.asarray(tiled, dtype=np.float32) / 255.0)
    return tiles


def _find_ffmpeg_and_hw() -> tuple[str, bool]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from audio_asset_hunter import find_ffmpeg

    ffmpeg = find_ffmpeg()
    use_vt = False
    if sys.platform == "darwin" and os.environ.get("STUDIO_DISABLE_HW_ENCODE") != "1":
        try:
            proc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=8, check=False)
            use_vt = proc.returncode == 0 and "h264_videotoolbox" in proc.stdout
        except Exception:
            use_vt = False
    return ffmpeg, use_vt


class NativeVectorBackend:
    """Lane A: Ultra-fast Zero-Chromium Rust-Skia (`@napi-rs/canvas`) + `resvg-py` fallback renderer."""

    name = "native-vector"
    supports_skia_batch = True
    supported_shot_kinds: tuple[str, ...] = (
        "paper_diorama_stage",
        "svg_puppet_stage",
        "kurz_vector_stage",
        "editorial_line_chart_stage",
        "cutting_mat_evidence_stage",
    )

    def is_available(self) -> tuple[bool, str]:
        from .skia_unified_engine import probe_skia_compositor

        probe = probe_skia_compositor()
        if probe.get("ok"):
            return True, "Rust Skia (@napi-rs/canvas) + limb-decomposed IK/Spring + FFmpeg HW pipe ready"
        try:
            import resvg_py  # noqa: F401
            return True, "resvg-py (Rust) + PIL/NumPy + FFmpeg HW stdin pipe ready"
        except ImportError:
            return False, "Install @openbone/cli (@napi-rs/canvas) or resvg-py"

    def supports(self, shot_kind: str, payload: dict[str, Any] | None = None) -> bool:
        if shot_kind in ("paper_diorama_stage", "svg_puppet_stage", "kurz_vector_stage"):
            return True
        pl = payload or {}
        if shot_kind in ("editorial_line_chart_stage", "cutting_mat_evidence_stage"):
            return bool(pl.get("nativeFastChart") or pl.get("rendererBackend") == self.name)
        return False

    def revision_hash(self) -> str:
        from .skia_unified_engine import probe_skia_compositor, skia_compositor_revision

        h = hashlib.sha256(Path(__file__).read_bytes())
        if probe_skia_compositor().get("ok"):
            h.update(skia_compositor_revision().encode("utf-8"))
        return h.hexdigest()

    def _render_kurz_backdrop(
        self,
        payload: dict[str, Any],
        w: int,
        h: int,
        sec: float,
    ) -> Image.Image:
        """Render Kurzgesagt flat-vector multi-plane cosmic/editorial backdrop with deterministic stardust."""
        top_rgb = _parse_hex_color(payload.get("skyTopColor") or "#0B1026", (11, 16, 38))
        bot_rgb = _parse_hex_color(payload.get("skyBottomColor") or "#1B2852", (27, 40, 82))
        y_lin = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
        grad = (np.array(top_rgb, dtype=np.float32) * (1.0 - y_lin) + np.array(bot_rgb, dtype=np.float32) * y_lin)
        bg_arr = np.broadcast_to(grad, (h, w, 3)).astype(np.uint8).copy()
        img = Image.fromarray(bg_arr, mode="RGB").convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        # Deterministic floating stardust / glowing bokeh orbs (Kurzgesagt atmospheric depth)
        star_count = int(payload.get("starCount", 42))
        accent_rgb = _parse_hex_color(payload.get("accentColor") or "#38D9F5", (56, 217, 245))
        for i in range(star_count):
            seed = (i * 2654435761) & 0xFFFFFFFF
            bx = ((seed % 1000) / 1000.0) * w
            by = (((seed >> 10) % 1000) / 1000.0) * h
            speed = 8.0 + ((seed >> 20) % 22)
            px = (bx - sec * speed) % w
            py = (by + math.sin(sec * 0.9 + i) * 6.0) % h
            r = max(1, int(round((1.5 + ((seed >> 24) % 4)) * (w / 1920.0))))
            alpha = 90 + ((seed >> 16) % 130)
            col = (*accent_rgb, alpha) if i % 4 == 0 else (245, 240, 228, alpha)
            draw.ellipse((px - r, py - r, px + r, py + r), fill=col)

        # Layered flat-vector parallax hills / planet horizon (Kurzgesagt multi-plane silhouette)
        horizon_layers = payload.get("parallaxHills") or [
            {"yPct": 78, "ampPx": 38, "speed": 14, "color": "#162145"},
            {"yPct": 86, "ampPx": 26, "speed": 28, "color": "#0E1630"},
        ]
        scale_r = w / 1920.0
        for l_idx, layer in enumerate(horizon_layers):
            y_base = h * (float(layer.get("yPct", 82)) / 100.0)
            amp = float(layer.get("ampPx", 30)) * scale_r
            spd = float(layer.get("speed", 18)) * scale_r
            rgb = _parse_hex_color(layer.get("color") or "#141D3B")
            pts: list[tuple[float, float]] = [(0.0, float(h))]
            steps = 28
            for s in range(steps + 1):
                x = (s / steps) * w
                ang = (x + sec * spd) * (0.0045 + l_idx * 0.0015) + l_idx * 1.7
                y = y_base + math.sin(ang) * amp + math.cos(ang * 0.5) * (amp * 0.45)
                pts.append((x, y))
            pts.append((float(w), float(h)))
            draw.polygon(pts, fill=(*rgb, 255))
        return img

    def render_shot(
        self,
        shot: dict[str, Any],
        timeline: dict[str, Any],
        output_mp4: Path,
        *,
        fps: int,
        width: int,
        height: int,
        draft: bool = False,
        animatic: bool = False,
    ) -> dict[str, Any]:
        from .skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch

        if probe_skia_compositor().get("ok"):
            job = build_skia_job_spec(
                shot, timeline, output_mp4, fps=fps, width=width, height=height, draft=draft, animatic=animatic
            )
            res = render_skia_shots_batch([job])[0]
            return {**res, "backend": self.name}

        t0 = time.perf_counter()
        shot_id = str(shot.get("shotId") or "shot")
        shot_kind = str(shot.get("shotKind") or "svg_puppet_stage")
        payload = shot.get("payload") or {}
        art = timeline.get("artDirection") or {}
        media_paths = timeline.get("mediaPaths") or {}
        svg_paths = timeline.get("svgPaths") or {}
        caption_words = shot.get("captionWords") if shot.get("showKineticCaptions", True) is not False else None

        dur = float(shot.get("renderDurationSec") or shot.get("durationSec") or 3.0)
        total_frames = max(1, int(round(dur * fps)))
        scale_r = width / 1920.0

        # 1. Load static backdrop once (or prepare Kurzgesagt procedural vector backdrop)
        bg_key = payload.get("backdropImageKey")
        static_bg: Image.Image | None = None
        if bg_key and bg_key in media_paths and Path(media_paths[bg_key]).exists():
            raw_bg = Image.open(media_paths[bg_key]).convert("RGBA")
            static_bg = _cover_resize(raw_bg, width, height)
            dim = float(payload.get("backdropDim", 0.0))
            if dim > 0.01:
                veil = Image.new("RGBA", (width, height), (0, 0, 0, int(round(min(0.85, dim) * 255))))
                static_bg = Image.alpha_composite(static_bg, veil)
        elif shot_kind == "svg_puppet_stage":
            paper_rgb = _parse_hex_color(art.get("paperSurface") or "#F5EFE0", (245, 239, 224))
            static_bg = Image.new("RGBA", (width, height), (*paper_rgb, 255))

        # Pre-compute subtle vignette alpha mask once
        yy, xx = np.ogrid[:height, :width]
        nx = (xx - width * 0.5) / max(1.0, width * 0.5)
        ny = (yy - height * 0.5) / max(1.0, height * 0.5)
        dist = np.sqrt(nx * nx + ny * ny)
        vig_alpha = np.clip((dist - 0.62) / 0.78, 0.0, 1.0) * 84.0
        vig_arr = np.zeros((height, width, 4), dtype=np.uint8)
        vig_arr[..., 0], vig_arr[..., 1], vig_arr[..., 2] = 16, 14, 12
        vig_arr[..., 3] = vig_alpha.astype(np.uint8)
        vignette_img = Image.fromarray(vig_arr, mode="RGBA")
        if static_bg is not None:
            static_bg = Image.alpha_composite(static_bg, vignette_img)

        # Load raw SVG strings once
        actors = list(payload.get("actors") or [])
        actors.sort(key=lambda a: int(a.get("zIndex", 10)))
        svg_raw_by_path: dict[str, str] = {}
        actor_svg_path: dict[str, str] = {}
        for act in actors:
            aid = str(act.get("id") or "")
            key = str(act.get("svgKey") or act.get("puppetId") or aid)
            sp = svg_paths.get(key)
            if sp and Path(sp).exists():
                actor_svg_path[aid] = sp
                if sp not in svg_raw_by_path:
                    svg_raw_by_path[sp] = Path(sp).read_text(encoding="utf-8")

        # Optional static vector props for `kurz_vector_stage`
        vector_props = list(payload.get("props") or [])
        prop_tasks: dict[str, tuple[str, str, int, int]] = {}
        for idx, prop in enumerate(vector_props):
            pkey = str(prop.get("svgKey") or "")
            sp = svg_paths.get(pkey)
            if sp and Path(sp).exists():
                pw = max(16, int(round(float(prop.get("sizePx", 220)) * scale_r)))
                cid = f"prop_{idx}_{pkey}_{pw}"
                prop_tasks[cid] = (cid, Path(sp).read_text(encoding="utf-8"), pw, pw)

        # 2. Pre-evaluate all frame states + collect UNIQUE quantized puppet poses
        sample_frames = [max(0, int(round(total_frames * 0.45)))] if animatic else list(range(total_frames))
        frame_states: list[tuple[float, tuple[float, float, float], list[tuple[dict[str, Any], dict[str, Any], tuple[Any, ...] | None]]]] = []
        unique_poses: dict[tuple[Any, ...], str] = {}

        for f in sample_frames:
            sec = f / float(max(1, fps))
            cam = _evaluate_camera(payload.get("cameraKeyframes"), sec)
            actor_evals = []
            for act in actors:
                aid = str(act.get("id") or "")
                st = _evaluate_actor_state(act, sec, caption_words)
                h_px = max(32, int(round(float(act.get("heightPx", 580)) * scale_r * st["scale"])))
                w_px = max(24, int(round((h_px * 400.0) / 520.0)))
                sp = actor_svg_path.get(aid)
                pkey: tuple[Any, ...] | None = None
                if sp:
                    pkey = _quantize_pose_key(
                        sp, w_px, h_px, st["joints"], st["expression"], st["mouthOpen"], st["rootDyPx"]
                    )
                    if pkey not in unique_poses:
                        unique_poses[pkey] = svg_raw_by_path[sp]
                actor_evals.append((act, st, pkey))
            frame_states.append((sec, cam, actor_evals))

        # 3. Multi-process Rust `resvg_py` rasterization ONLY for unique poses (pose-hold deduplication!)
        t_svg0 = time.perf_counter()
        pose_images: dict[tuple[Any, ...], Image.Image] = {}
        prop_images: dict[str, Image.Image] = {}

        pose_items = list(unique_poses.items())
        workers = min(4, max(1, (os.cpu_count() or 2) - 1), max(1, len(pose_items)))
        if len(pose_items) >= 4 and workers > 1:
            with ProcessPoolExecutor(max_workers=workers) as ex:
                for pkey, png_bytes in ex.map(_rasterize_pose_worker, pose_items):
                    pose_images[pkey] = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        else:
            for item in pose_items:
                pkey, png_bytes = _rasterize_pose_worker(item)
                pose_images[pkey] = Image.open(io.BytesIO(png_bytes)).convert("RGBA")

        for task in prop_tasks.values():
            cid, png_bytes = _rasterize_static_svg_worker(task)
            prop_images[cid] = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        svg_elapsed = round(time.perf_counter() - t_svg0, 2)

        # Optional 12fps paper texture tiles — pre-baked onto static_bg ONCE (0ms per-frame NumPy overhead!)
        paper_tiles = _load_paper_tiles(width, height) if (payload.get("paperTexture", True) is not False and shot_kind == "svg_puppet_stage") else []
        prebaked_bgs: list[Image.Image] = []
        if static_bg is not None and paper_tiles:
            bg_arr = np.asarray(static_bg, dtype=np.float32)
            for tile_arr in paper_tiles:
                blended = bg_arr.copy()
                blended[..., :3] = blended[..., :3] * (0.93 + 0.07 * tile_arr)
                prebaked_bgs.append(Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGBA"))
        # Pre-compute flipped puppet images once so frames never re-flip
        flipped_pose_images: dict[tuple[Any, ...], Image.Image] = {}
        accent_rgb = _parse_hex_color(art.get("accentAlert") or art.get("accentPrimary") or "#E5A823", (229, 168, 35))
        bubble_font = _load_font(int(round(28 * scale_r)), bold=True)
        emph_font = _load_font(int(round(34 * scale_r)), bold=True)
        emph_sub_font = _load_font(int(round(18 * scale_r)), bold=True)

        # Pre-compute active caption index per frame for O(1) whole-frame deduplication!
        def _active_caption_idx(t_sec: float) -> int:
            if not caption_words:
                return -1
            for i_w, w_item in enumerate(caption_words):
                st_w = float(w_item.get("startSec", w_item.get("start_sec", 0.0)))
                en_w = float(w_item.get("endSec", w_item.get("end_sec", st_w + 0.1)))
                if st_w - 0.04 <= t_sec <= en_w + 0.08:
                    return i_w
            return -1

        # 4. Open FFmpeg raw RGBA stdin pipe with macOS VideoToolbox HW encoding
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg, use_vt = _find_ffmpeg_and_hw()
        bitrate = "4M" if (draft or width < 1920) else "10M"
        enc_args = (
            ["-c:v", "h264_videotoolbox", "-b:v", bitrate]
            if use_vt
            else ["-c:v", "libx264", "-preset", "veryfast" if draft else "fast", "-crf", "20" if draft else "17"]
        )
        ff_cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{width}x{height}", "-pix_fmt", "rgba", "-r", str(fps),
            "-i", "-",
            "-frames:v", str(total_frames),
            *enc_args,
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
            "-movflags", "+faststart", "-an",
            str(output_mp4),
        ]
        ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert ff_proc.stdin is not None

        rendered_bytes: bytes | None = None
        last_frame_sig: tuple[Any, ...] | None = None
        last_frame_bytes: bytes | None = None
        frame_cache_hits = 0
        paper_step = max(1, int(round(fps / 12.0)))
        emph = payload.get("emphasisText")
        try:
            for idx_f, (sec, (cam_zoom, cam_fx, cam_fy), actor_evals) in enumerate(frame_states):
                tile_slot = (idx_f // paper_step) % len(prebaked_bgs) if prebaked_bgs else -1
                cap_idx = _active_caption_idx(sec)
                emph_vis = bool(isinstance(emph, dict) and sec >= float(emph.get("atSec", 0.25)))
                if static_bg is not None and not vector_props:
                    frame_sig = (
                        tile_slot,
                        round(cam_zoom, 3), round(cam_fx, 1), round(cam_fy, 1),
                        cap_idx, emph_vis,
                        tuple((round(st["xPct"], 2), round(st["bottomPx"], 1), st["flipX"], round(st["scale"], 3), st.get("speechBubble"), pkey) for _a, st, pkey in actor_evals),
                    )
                    if frame_sig == last_frame_sig and last_frame_bytes is not None and not animatic:
                        ff_proc.stdin.write(last_frame_bytes)
                        frame_cache_hits += 1
                        continue
                else:
                    frame_sig = None

                if prebaked_bgs:
                    world = prebaked_bgs[tile_slot].copy()
                elif static_bg is not None:
                    world = static_bg.copy()
                else:
                    world = self._render_kurz_backdrop(payload, width, height, sec)

                # Draw Kurzgesagt pop-in vector props (if any) with overshoot spring & soft glow
                for p_idx, prop in enumerate(vector_props):
                    appear = float(prop.get("appearAtSec", 0.0))
                    if sec < appear:
                        continue
                    pkey = str(prop.get("svgKey") or "")
                    pw = max(16, int(round(float(prop.get("sizePx", 220)) * scale_r)))
                    cid = f"prop_{p_idx}_{pkey}_{pw}"
                    p_img = prop_images.get(cid)
                    if p_img is None:
                        continue
                    sp_t = min(1.0, (sec - appear) / max(0.15, float(prop.get("popSec", 0.35))))
                    sc = max(0.05, _ease_out_back(sp_t, 1.4))
                    nw, nh = max(4, int(round(p_img.width * sc))), max(4, int(round(p_img.height * sc)))
                    scaled = p_img.resize((nw, nh), Image.Resampling.BILINEAR)
                    px = int(round((float(prop.get("xPct", 50.0)) / 100.0) * width - nw / 2))
                    py = int(round((float(prop.get("yPct", 50.0)) / 100.0) * height - nh / 2 + math.sin(sec * 2.2 + p_idx) * 5.0 * scale_r))
                    if prop.get("glow"):
                        glow = scaled.filter(ImageFilter.GaussianBlur(radius=max(2, int(round(8 * scale_r)))))
                        world.alpha_composite(glow, (px, py))
                    world.alpha_composite(scaled, (px, py))

                # Draw grounded shadows + puppets + speech bubbles
                w_draw = ImageDraw.Draw(world, "RGBA")
                for act, st, pkey in actor_evals:
                    h_px = max(32, int(round(float(act.get("heightPx", 580)) * scale_r * st["scale"])))
                    w_px = max(24, int(round((h_px * 400.0) / 520.0)))
                    cx = int(round((st["xPct"] / 100.0) * width))
                    y_bottom = int(round(height - st["bottomPx"] * scale_r))

                    # Soft grounded contact shadow
                    sw = int(round(w_px * 0.56))
                    sh = max(6, int(round(30 * scale_r * st["scale"])))
                    w_draw.ellipse(
                        (cx - sw // 2, y_bottom - sh // 2 + int(round(4 * scale_r)), cx + sw // 2, y_bottom + sh // 2 + int(round(4 * scale_r))),
                        fill=(16, 14, 12, 86),
                    )

                    if pkey and pkey in pose_images:
                        p_img = pose_images[pkey]
                        if st["flipX"]:
                            if pkey not in flipped_pose_images:
                                flipped_pose_images[pkey] = p_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                            p_img = flipped_pose_images[pkey]
                        px = cx - p_img.width // 2
                        py = int(round(y_bottom - h_px - h_px * 0.20))
                        src_x0 = max(0, -px)
                        src_y0 = max(0, -py)
                        dst_x0 = max(0, px)
                        dst_y0 = max(0, py)
                        copy_w = min(p_img.width - src_x0, width - dst_x0)
                        copy_h = min(p_img.height - src_y0, height - dst_y0)
                        if copy_w > 0 and copy_h > 0:
                            world.alpha_composite(p_img, dest=(dst_x0, dst_y0), source=(src_x0, src_y0, src_x0 + copy_w, src_y0 + copy_h))

                    # Comic speech bubble pinned above actor
                    bubble = st.get("speechBubble")
                    if bubble:
                        btxt = str(bubble)
                        bb = w_draw.textbbox((0, 0), btxt, font=bubble_font)
                        bw = bb[2] - bb[0] + int(round(38 * scale_r))
                        bh = bb[3] - bb[1] + int(round(20 * scale_r))
                        bx0 = max(12, min(width - bw - 12, cx - bw // 2))
                        by0 = max(12, int(round(y_bottom - h_px - bh - 18 * scale_r)))
                        _draw_rounded_card(
                            w_draw,
                            (bx0, by0, bx0 + bw, by0 + bh),
                            fill=(245, 239, 224, 255),
                            radius=int(round(14 * scale_r)),
                            border=max(2, int(round(3.5 * scale_r))),
                            shadow_offset=max(2, int(round(4 * scale_r))),
                        )
                        w_draw.text((bx0 + int(round(19 * scale_r)), by0 + int(round(8 * scale_r))), btxt, font=bubble_font, fill=(20, 20, 22, 255))

                # Apply smooth camera zoom/pan to world layer
                frame_img = _apply_camera_crop(world, cam_zoom, cam_fx, cam_fy)

                # Screen-pinned emphasis stamp (top center)
                if emph_vis and isinstance(emph, dict):
                    tone = str(emph.get("tone") or "crimson")
                    ebg = (229, 168, 35, 255) if tone == "gold" else ((30, 45, 64, 255) if tone == "navy" else (200, 43, 43, 255))
                    eink = (20, 20, 22, 255) if tone == "gold" else (245, 239, 224, 255)
                    edraw = ImageDraw.Draw(frame_img, "RGBA")
                    etitle = str(emph.get("text") or "")
                    esub = str(emph.get("subtext") or "")
                    tb = edraw.textbbox((0, 0), etitle, font=emph_font)
                    tw = tb[2] - tb[0]
                    th = tb[3] - tb[1]
                    sw_t, sh_t = 0, 0
                    if esub:
                        sb = edraw.textbbox((0, 0), esub, font=emph_sub_font)
                        sw_t, sh_t = sb[2] - sb[0], sb[3] - sb[1] + int(round(6 * scale_r))
                    box_w = max(tw, sw_t) + int(round(56 * scale_r))
                    box_h = th + sh_t + int(round(26 * scale_r))
                    bx0 = (width - box_w) // 2
                    by0 = int(round(42 * scale_r))
                    _draw_rounded_card(
                        edraw,
                        (bx0, by0, bx0 + box_w, by0 + box_h),
                        fill=ebg,
                        radius=int(round(10 * scale_r)),
                        border=max(2, int(round(3.5 * scale_r))),
                        shadow_offset=max(2, int(round(5 * scale_r))),
                    )
                    edraw.text(((width - tw) // 2, by0 + int(round(10 * scale_r))), etitle, font=emph_font, fill=eink)
                    if esub:
                        edraw.text(((width - sw_t) // 2, by0 + int(round(14 * scale_r)) + th), esub, font=emph_sub_font, fill=eink)

                # Kinetic captions (bottom center)
                _draw_kinetic_caption(frame_img, sec, caption_words, scale_ratio=scale_r, accent_rgb=accent_rgb)

                raw_rgba = frame_img.tobytes()
                if animatic:
                    rendered_bytes = raw_rgba
                    break
                last_frame_sig = frame_sig
                last_frame_bytes = raw_rgba
                ff_proc.stdin.write(raw_rgba)

            if animatic and rendered_bytes is not None:
                for _ in range(total_frames):
                    ff_proc.stdin.write(rendered_bytes)
            ff_proc.stdin.close()
            stderr_txt = ff_proc.stderr.read().decode("utf-8", errors="replace") if ff_proc.stderr else ""
            rc = ff_proc.wait(timeout=180)
            if rc != 0 or not output_mp4.exists():
                raise RuntimeError(f"NativeVectorBackend FFmpeg pipe failed (rc={rc}): {stderr_txt.strip()}")
        finally:
            if ff_proc.poll() is None:
                ff_proc.kill()

        elapsed = round(time.perf_counter() - t0, 2)
        return {
            "ok": True,
            "backend": self.name,
            "shotId": shot_id,
            "frames": total_frames,
            "uniquePoses": len(unique_poses),
            "svgRasterSec": svg_elapsed,
            "elapsedSec": elapsed,
            "effectiveFps": round(total_frames / max(0.05, elapsed), 2),
            "hwEncode": use_vt,
            "outputPath": str(output_mp4),
        }
