#!/usr/bin/env python3
"""
@file editorial_doc_renderer.py
@description Generalized Multimedia Documentary & Visual Essay Renderer (`editorial-documentary`)
for Autonomous Studio Pro v3.5.

Upgrades over v3.0:
- Cross-platform Unicode-safe typography (macOS, Windows, Linux, env override)
- Subpixel smooth Affine Ken Burns (zero integer-crop micro-jitter)
- Real video B-Roll frame playback (.mp4/.webm/.mov) alongside photos & AI art
- Living canvas throughout [0..1] (ambient light drift, sequential card focus,
  generic numeric count-up, subtle top progress bar — zero dead-time!)
- Corner stamp ribbon placement (never slams across the center of the photo subject)
- Clause-aware captions with exact bold/regular width measurement
- Expanded story-flow cards & chart unit labels so text never clips or lacks units
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from studio_common import (
    animate_numeric_label,
    is_video_asset,
    ken_burns_affine,
    load_studio_font,
    load_video_broll_frame,
    measure_styled_words,
    resolve_portable_path,
    select_caption_chunk,
)

# ---------------------------------------------------------------------------
# Themes & Typography (100% Cross-Platform Vietnamese Unicode Safe)
# ---------------------------------------------------------------------------

THEMES: dict[str, dict[str, Any]] = {
    "obsidian": {
        "bg": (15, 19, 27),
        "card": (24, 30, 42),
        "border": (56, 68, 90),
        "text": (244, 247, 252),
        "muted": (156, 170, 192),
        "accent": (56, 189, 248),     # crisp cyan
        "accent2": (245, 158, 11),    # editorial amber
        "danger": (239, 68, 68),
        "success": (16, 185, 129),
        "dark": True,
    },
    "navy": {
        "bg": (17, 24, 39),
        "card": (28, 38, 58),
        "border": (66, 82, 112),
        "text": (248, 250, 252),
        "muted": (168, 180, 200),
        "accent": (251, 191, 36),     # gold
        "accent2": (52, 211, 153),    # emerald
        "danger": (248, 113, 113),
        "success": (52, 211, 153),
        "dark": True,
    },
    "paper": {
        "bg": (244, 239, 228),
        "card": (253, 250, 244),
        "border": (44, 42, 40),
        "text": (28, 26, 25),
        "muted": (96, 90, 84),
        "accent": (214, 72, 62),      # editorial crimson
        "accent2": (13, 148, 136),    # deep teal
        "danger": (214, 72, 62),
        "success": (22, 163, 74),
        "dark": False,
    },
    "sepia": {
        "bg": (236, 228, 210),
        "card": (248, 243, 232),
        "border": (68, 56, 44),
        "text": (38, 30, 24),
        "muted": (108, 92, 76),
        "accent": (180, 83, 9),       # archival ochre
        "accent2": (30, 64, 175),     # blueprint ink
        "danger": (185, 28, 28),
        "success": (21, 128, 61),
        "dark": False,
    },
}


def doc_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    return load_studio_font(style, size)


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float, overshoot: float = 1.25) -> float:
    x = clamp01(x)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def sub_p(p: float, start: float, span: float) -> float:
    if span <= 1e-6:
        return 1.0 if p >= start else 0.0
    return clamp01((p - start) / span)


def fit_font(draw: ImageDraw.ImageDraw, style: str, text: str, max_w: float, start_sz: int, min_sz: int = 12) -> ImageFont.FreeTypeFont:
    sz = max(min_sz, int(start_sz))
    while sz > min_sz:
        f = doc_font(style, sz)
        if draw.textlength(text, font=f) <= max_w:
            return f
        sz -= 2
    return doc_font(style, min_sz)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float, max_lines: int = 4) -> list[str]:
    words = [w for w in str(text or "").split() if w]
    if not words:
        return []
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        trial = " ".join(cur + [w])
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
            if len(lines) >= max_lines - 1:
                break
    if cur:
        used = sum(len(l.split()) for l in lines)
        rest = " ".join(words[used:])
        if draw.textlength(rest, font=font) > max_w and len(lines) == max_lines - 1:
            while len(rest) > 4 and draw.textlength(rest + "…", font=font) > max_w:
                rest = rest[:-1]
            rest = rest.rstrip() + "…"
        lines.append(rest)
    return lines[:max_lines]


def parse_color(val: Any, default: tuple[int, int, int]) -> tuple[int, int, int]:
    named = {
        "cyan": (56, 189, 248), "blue": (59, 130, 246), "amber": (245, 158, 11),
        "gold": (251, 191, 36), "red": (239, 68, 68), "crimson": (214, 72, 62),
        "green": (16, 185, 129), "emerald": (16, 185, 129), "purple": (168, 85, 247),
        "orange": (249, 115, 22), "teal": (20, 184, 166), "grey": (148, 163, 184),
        "gray": (148, 163, 184), "white": (248, 250, 252),
    }
    if isinstance(val, str):
        s = val.strip().lower()
        if s in named:
            return named[s]
        s = s.lstrip("#")
        if len(s) == 6:
            try:
                return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
            except ValueError:
                pass
    return default


# ---------------------------------------------------------------------------
# Cached Background, Ambient Motion & Media Loaders (Image + Real Video B-Roll)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=12)
def get_theme_bg(W: int, H: int, theme_name: str) -> Image.Image:
    th = THEMES.get(theme_name, THEMES["obsidian"])
    bg = th["bg"]
    rng = np.random.default_rng(77 + sum(bg))
    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[..., 0], arr[..., 1], arr[..., 2] = bg

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / W - 0.5) * 2.0
    ny = (yy / H - 0.5) * 2.0
    r2 = nx * nx + ny * ny

    if th["dark"]:
        spot = np.exp(-((nx * 0.9) ** 2 + ((ny + 0.25) * 1.1) ** 2) * 1.4) * 18.0
        arr += spot[..., None]
        arr += rng.normal(0.0, 1.8, (H, W, 1)).astype(np.float32)
    else:
        arr += rng.normal(0.0, 2.2, (H, W, 1)).astype(np.float32)
        vig = np.clip((r2 - 0.8) * 9.0, 0.0, 12.0)[..., None]
        arr -= vig

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    d = ImageDraw.Draw(img, "RGBA")
    grid_col = (255, 255, 255, 8) if th["dark"] else (35, 31, 32, 10)
    for gx in range(0, W, 80):
        d.line([(gx, 0), (gx, H)], fill=grid_col, width=1)
    for gy in range(0, H, 80):
        d.line([(0, gy), (W, gy)], fill=grid_col, width=1)
    return img


def _draw_ambient_motion(img: Image.Image, th: dict[str, Any], t_global: float, scene_p: float, W: int, H: int) -> None:
    """Subtle living visual texture so non-photo layouts never freeze during the second half of a scene."""
    d = ImageDraw.Draw(img, "RGBA")
    drift_x = int(W * (0.20 + 0.60 * (0.5 + 0.5 * math.sin(t_global * 0.35))))
    drift_y = int(H * (0.28 + 0.14 * math.cos(t_global * 0.28)))
    if th["dark"]:
        # Soft floating editorial radar rings & corner telemetry line
        for rad, alpha in [(240, 9), (165, 13)]:
            d.ellipse([drift_x - rad, drift_y - rad, drift_x + rad, drift_y + rad], outline=(*th["accent"], alpha), width=1)
    else:
        # Subtle warm diagonal archival hairlines
        offset = int((t_global * 10.0) % 160)
        d.line([(W - 220 + offset * 0.25, 0), (W, 220 - offset * 0.25)], fill=(*th["accent"], 16), width=1)

    # Ultra-clean thin scene timeline indicator along very top edge (2px)
    bar_w = int(W * clamp01(scene_p))
    if bar_w > 0:
        d.rectangle([0, 0, bar_w, 3], fill=(*th["accent"], 165))


@lru_cache(maxsize=48)
def load_cached_image(path_str: str) -> Image.Image | None:
    p = resolve_portable_path(path_str)
    if p is None:
        return None
    try:
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def load_visual_media(asset: dict[str, Any] | None, t_scene: float) -> Image.Image | None:
    """Load either a still photo/AI art OR the live frame at `t_scene` from a real video B-Roll."""
    if not isinstance(asset, dict):
        return None
    if asset.get("source") == "3d-model":
        return None
    path_str = str(asset.get("path") or "").strip()
    if not path_str:
        return None
    if is_video_asset(path_str) or asset.get("source") == "video":
        vid_frame = load_video_broll_frame(path_str, t_scene)
        if vid_frame is not None:
            return vid_frame
    return load_cached_image(path_str)


def ken_burns_crop(img: Image.Image, target_w: int, target_h: int, p: float, motion: str = "zoom-in", tone: str = "normal") -> Image.Image:
    return ken_burns_affine(img, target_w, target_h, p, motion=motion, tone=tone)


def _paste_framed_photo(
    canvas: Image.Image,
    photo: Image.Image | None,
    box: tuple[int, int, int, int],
    p: float,
    th: dict[str, Any],
    motion: str = "zoom-in",
    tone: str = "normal",
    citation: str = "",
    *,
    slide_dx: int = 0,
    slide_dy: int = 0,
    tilt_deg: float = 0.0,
    focus_scan_p: float | None = None,
) -> None:
    x0, y0, x1, y1 = box[0] + slide_dx, box[1] + slide_dy, box[2] + slide_dx, box[3] + slide_dy
    bw, bh = max(8, x1 - x0), max(8, y1 - y0)

    if abs(tilt_deg) > 0.08:
        pad = 22
        card = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle([pad + 8, pad + 10, pad + bw + 8, pad + bh + 10], radius=14, fill=(0, 0, 0, 90 if th["dark"] else 44))
        cd.rounded_rectangle([pad - 4, pad - 4, pad + bw + 4, pad + bh + 4], radius=14, fill=th["card"], outline=th["border"], width=2)
        if photo is not None:
            cropped = ken_burns_crop(photo, bw, bh, p, motion=motion, tone=tone)
            mask = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=10, fill=255)
            card.paste(cropped, (pad, pad), mask)
        else:
            cd.rounded_rectangle([pad, pad, pad + bw, pad + bh], radius=10, fill=th["card"], outline=th["border"], width=2)
        rotated = card.rotate(tilt_deg, expand=True, resample=Image.Resampling.BICUBIC)
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        canvas.paste(rotated, (int(cx - rotated.width * 0.5), int(cy - rotated.height * 0.5)), rotated)
        d = ImageDraw.Draw(canvas, "RGBA")
    else:
        d = ImageDraw.Draw(canvas, "RGBA")
        # Soft drop shadow
        d.rounded_rectangle([x0 + 8, y0 + 10, x1 + 8, y1 + 10], radius=14, fill=(0, 0, 0, 85 if th["dark"] else 40))
        # Frame mat
        d.rounded_rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], radius=14, fill=th["card"], outline=th["border"], width=2)

        if photo is not None:
            cropped = ken_burns_crop(photo, bw, bh, p, motion=motion, tone=tone)
            mask = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=10, fill=255)
            canvas.paste(cropped, (x0, y0), mask)
        else:
            d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=th["card"], outline=th["border"], width=2)

        # Subtle scanning focus ring & corner brackets when active
        if focus_scan_p is not None and 0.02 < focus_scan_p < 0.98:
            scan_y = int(y0 + bh * clamp01(focus_scan_p))
            d.line([(x0 + 8, scan_y), (x1 - 8, scan_y)], fill=(*th["accent"], 75), width=2)
            # Subtle targeting corner brackets
            bl = 16
            b_col = (*th["accent"], 180)
            for cx_b, cy_b, sx, sy in (
                (x0 + 10, y0 + 10, 1, 1),
                (x1 - 10, y0 + 10, -1, 1),
                (x0 + 10, y1 - 10, 1, -1),
                (x1 - 10, y1 - 10, -1, -1),
            ):
                d.line([(cx_b, cy_b), (cx_b + sx * bl, cy_b)], fill=b_col, width=2)
                d.line([(cx_b, cy_b), (cx_b, cy_b + sy * bl)], fill=b_col, width=2)

    if citation:
        cf = fit_font(d, "regular", citation, max(40, bw - 22), 13, 10)
        tw = d.textlength(citation, font=cf)
        pill_x0 = x1 - tw - 22
        pill_y0 = y1 - 26
        d.rounded_rectangle([pill_x0, pill_y0, x1 - 6, y1 - 6], radius=6, fill=(10, 14, 22, 192))
        d.text((pill_x0 + 8, pill_y0 + 3), citation, font=cf, fill=(232, 238, 246, 240))


def _draw_top_header(canvas: Image.Image, eyebrow: str, title: str, p: float, th: dict[str, Any], W: int, unit: str = "") -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    ep = ease_out_cubic(sub_p(p, 0.0, 0.20))
    slide = int((1.0 - ep) * 14)
    y = 30 - slide
    if eyebrow:
        ef = doc_font("mono", 15)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([54, y, 54 + ew + 24, y + 26], radius=6, fill=(*th["accent"], 38), outline=(*th["accent"], 200), width=1)
        d.text((66, y + 5), eyebrow.upper(), font=ef, fill=th["accent"])
        y += 34
    if title:
        max_tw = W - (240 if unit else 116)
        tf = fit_font(d, "bold", title, max_tw, 33, 20)
        d.text((54, y), title, font=tf, fill=(*th["text"], int(255 * ep)))
        # Continuous subtle breathing accent bar
        base_uw = min(220.0, d.textlength(title, font=tf))
        uw = base_uw * ep * (0.94 + 0.06 * math.sin(p * math.pi))
        d.rectangle([54, y + tf.size + 8, 54 + uw, y + tf.size + 12], fill=th["accent"])
    if unit:
        uf = doc_font("mono", 14)
        uw = d.textlength(unit, font=uf)
        ux0 = W - 54 - uw - 22
        d.rounded_rectangle([ux0, y + 4, W - 54, y + 32], radius=6, fill=th["card"], outline=th["border"], width=1)
        d.text((ux0 + 11, y + 10), unit, font=uf, fill=th["muted"])


def _draw_corner_stamp(
    canvas: Image.Image,
    text: str,
    photo_box: tuple[int, int, int, int],
    slam_p: float,
    color: tuple[int, int, int],
    angle: float = -7.0,
) -> None:
    """Place stamp cleanly in the upper-right corner of the photo frame (never covers the subject center!)."""
    if not text or slam_p <= 0.01:
        return
    x0, y0, x1, y1 = photo_box
    t_in = clamp01(slam_p / 0.25)
    sc = 1.45 - 0.45 * ease_out_cubic(t_in)
    alpha = int(238 * clamp01(t_in * 1.4))
    f = doc_font("bold", 21)
    tw = ImageDraw.Draw(Image.new("RGBA", (8, 8))).textlength(text.upper(), font=f)
    sw, sh = int(tw + 28), int(f.size + 16)
    st = Image.new("RGBA", (sw + 10, sh + 10), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    sd.rounded_rectangle([5, 5, sw + 5, sh + 5], radius=7, fill=(14, 18, 26, int(alpha * 0.86)), outline=(*color, alpha), width=3)
    sd.text((19, 11), text.upper(), font=f, fill=(*color, alpha))
    st = st.resize((max(4, int(st.width * sc)), max(4, int(st.height * sc))), Image.Resampling.BICUBIC)
    st = st.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    # Anchor inside upper-right corner with clean margin
    px = int(max(x0 + 8, min(x1 - st.width - 10, x1 - st.width - 14)))
    py = int(y0 + 12)
    canvas.paste(st, (px, py), st)


# ---------------------------------------------------------------------------
# Visual Hook Helpers: Spotlight Vignette, Montage Cycle & Kinetic Slam
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def _cached_spotlight_mask(W: int, H: int, spot_x: float, spot_y: float, radius: float, strength: float) -> np.ndarray:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / max(1.0, float(W)) - spot_x) * (float(W) / max(1.0, float(H)))
    ny = yy / max(1.0, float(H)) - spot_y
    dist = np.sqrt(nx * nx + ny * ny)
    falloff = np.clip((dist - radius * 0.55) / max(0.12, radius), 0.0, 1.0)
    return (1.0 - (falloff ** 1.55) * strength)[..., None]


def _apply_spotlight_vignette(
    img: Image.Image,
    W: int,
    H: int,
    *,
    spot_x: float = 0.55,
    spot_y: float = 0.45,
    radius: float = 0.46,
    strength: float = 0.62,
) -> None:
    """Apply a cached radial spotlight/vignette focus without topic-specific assumptions."""
    mask = _cached_spotlight_mask(W, H, round(spot_x, 3), round(spot_y, 3), round(radius, 3), round(strength, 3))
    arr = np.asarray(img, dtype=np.float32) * mask
    img.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB"))


def _split_kinetic_phrases(title: str) -> list[str]:
    """Split a headline into 2-4 rhythmic slam phrases (handles punctuation or word chunks)."""
    raw = str(title or "").strip()
    if not raw:
        return []
    for sep in (":", "—", "–", "|", "?"):
        if sep in raw:
            parts = [p.strip() for p in raw.split(sep) if p.strip()]
            if len(parts) >= 2:
                if sep == "?":
                    parts[0] = parts[0] + "?"
                return parts[:4]
    words = raw.split()
    if len(words) <= 3:
        return [raw]
    chunk_sz = 2 if len(words) <= 6 else 3
    chunks = [" ".join(words[i : i + chunk_sz]) for i in range(0, len(words), chunk_sz)]
    if len(chunks) > 4:
        chunks = chunks[:3] + [" ".join(chunks[3:])]
    return chunks


def _draw_kinetic_headline(
    img: Image.Image,
    title: str,
    p: float,
    x0: float,
    y0: float,
    max_w: float,
    th: dict[str, Any],
    *,
    base_size: int = 48,
    centered: bool = False,
    W: int = 1280,
) -> float:
    """Slam headline phrases sequentially with ease_out_back scale pop & accent highlight block."""
    phrases = _split_kinetic_phrases(title)
    if not phrases:
        return y0
    d = ImageDraw.Draw(img, "RGBA")
    y_cur = y0
    n = len(phrases)
    for idx, phrase in enumerate(phrases):
        kp = sub_p(p, 0.03 + idx * 0.11, 0.17)
        if kp <= 0.02:
            continue
        pop = ease_out_back(kp, 1.32)
        sc = 1.18 - 0.18 * clamp01(pop)
        alpha = int(255 * clamp01(kp * 2.2))
        slide_y = int((1.0 - ease_out_cubic(kp)) * 20)

        tf = fit_font(d, "bold", phrase, max_w, base_size, 22)
        sz_cur = max(18, int(round(tf.size * sc)))
        f_dyn = doc_font("bold", sz_cur)
        while d.textlength(phrase, font=f_dyn) > max_w and f_dyn.size > 18:
            f_dyn = doc_font("bold", f_dyn.size - 2)

        tw = d.textlength(phrase, font=f_dyn)
        tx = (W - tw) * 0.5 if centered else x0
        ty = y_cur + slide_y

        is_key = (idx == n - 1) or any(ch.isdigit() or ch in ("?", "!", "%") for ch in phrase)
        if is_key:
            pad_x, pad_y = 14, 5
            pill_col = th["accent2"] if idx == n - 1 else th["accent"]
            d.rounded_rectangle(
                [tx - pad_x, ty - pad_y, tx + tw + pad_x, ty + f_dyn.size + pad_y + 2],
                radius=8,
                fill=(*pill_col, int(232 * clamp01(kp * 1.8))),
            )
            d.text((tx, ty), phrase, font=f_dyn, fill=(14, 18, 26, alpha))
            y_cur += f_dyn.size + 18
        else:
            d.text((tx + 2, ty + 3), phrase, font=f_dyn, fill=(0, 0, 0, int(185 * clamp01(kp))))
            d.text((tx, ty), phrase, font=f_dyn, fill=(252, 254, 255, alpha) if th["dark"] else (*th["text"], alpha))
            y_cur += f_dyn.size + 12
    return y_cur


def _resolve_montage_media(
    cfg: dict[str, Any],
    fallback_photo: Image.Image | None,
    fallback_citation: str,
    t_scene: float,
    scene_p: float,
    scene_dur: float,
) -> tuple[Image.Image | None, str, float, int]:
    """Select active montage frame, citation, internal cut progress [0..1], and cut index."""
    raw_list = cfg.get("montageAssets") or cfg.get("assets")
    specs = [a for a in (raw_list or []) if isinstance(a, dict)]
    if not specs:
        return fallback_photo, fallback_citation, scene_p, 0

    n = len(specs)
    default_cut = max(0.80, min(1.35, scene_dur / max(1, n))) if n >= 2 else scene_dur
    cut_sec = max(0.65, min(1.50, float(cfg.get("cutDurationSec") or default_cut)))
    cut_float = max(0.0, t_scene) / cut_sec
    cut_idx = int(cut_float) % n
    cut_p = cut_float - int(cut_float)

    spec = specs[cut_idx]
    media = load_visual_media(spec, t_scene) or fallback_photo
    cite = str(spec.get("citation") or fallback_citation or "")
    return media, cite, cut_p, cut_idx


# ---------------------------------------------------------------------------
# Generalized Documentary Layouts (Hook Montage + Core Layouts)
# ---------------------------------------------------------------------------

def _layout_hook_montage(
    img: Image.Image,
    cfg: dict,
    photo: Image.Image | None,
    citation: str,
    p: float,
    t_global: float,
    t_scene: float,
    scene_dur: float,
    th: dict,
    W: int,
    H: int,
) -> None:
    """High-energy rapid montage hook (0.8-1.4s cuts, flash punch, spotlight, kinetic headline slam)."""
    media, active_cite, cut_p, cut_idx = _resolve_montage_media(cfg, photo, citation, t_scene, p, scene_dur)
    motions = ("zoom-in", "pan-right", "zoom-out", "pan-left")
    motion = str(cfg.get("kenBurns") or motions[cut_idx % len(motions)])
    tone = str(cfg.get("tone", "normal"))

    if media is not None:
        bg = ken_burns_crop(media, W, H, cut_p, motion=motion, tone=tone)
        # Rapid 120ms punch-in snap + brief bright flash at each internal montage cut
        if cut_p < 0.14:
            snap_t = 1.0 - ease_out_cubic(cut_p / 0.14)
            z = 1.0 + 0.08 * snap_t
            inv = 1.0 / z
            bg = bg.transform(
                (W, H),
                Image.Transform.AFFINE,
                (inv, 0.0, (W - W * inv) * 0.5, 0.0, inv, (H - H * inv) * 0.5),
                resample=Image.Resampling.BILINEAR,
            )
            if cut_idx > 0 and cut_p < 0.08:
                flash = Image.new("RGB", (W, H), (244, 248, 255))
                bg = Image.blend(bg, flash, 0.35 * (1.0 - cut_p / 0.08))
        img.paste(bg, (0, 0))

    # Spotlight vignette focus (customizable or center-biased)
    spot = cfg.get("spotlight") if isinstance(cfg.get("spotlight"), dict) else {}
    _apply_spotlight_vignette(
        img,
        W,
        H,
        spot_x=float(spot.get("x", 0.52)),
        spot_y=float(spot.get("y", 0.44)),
        radius=float(spot.get("radius", 0.48)),
        strength=float(spot.get("strength", 0.68)),
    )

    # Bottom gradient scrim + subtle cinema letterbox bars + diagonal light streak
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(int(H * 0.32), H):
        frac = max(0.0, (y - H * 0.32) / max(1.0, H * 0.68))
        sd.line([(0, y), (W, y)], fill=(8, 12, 20, int(195 * (frac ** 1.35))))
    bar_h = int(H * 0.042)
    sd.rectangle([0, 0, W, bar_h], fill=(8, 10, 14, 225))
    sd.rectangle([0, H - bar_h, W, H], fill=(8, 10, 14, 225))

    # Fast animated light sweep on beat start
    sweep_x = int((p * 1.6 - 0.2) * W)
    sd.polygon(
        [(sweep_x, 0), (sweep_x + 120, 0), (sweep_x - 160, H), (sweep_x - 280, H)],
        fill=(*th["accent"], 24),
    )
    img.paste(Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB"))

    d = ImageDraw.Draw(img, "RGBA")
    eyebrow = str(cfg.get("chapter", cfg.get("eyebrow", "")) or "").strip()
    title = str(cfg.get("title", "") or "").strip()
    subtitle = str(cfg.get("subtitle", "") or "").strip()
    stat_badge = str(cfg.get("statBadge", "") or "").strip()

    ep = ease_out_back(sub_p(p, 0.01, 0.16), 1.2)
    slide = int((1.0 - clamp01(ep)) * 22)
    if eyebrow:
        ef = doc_font("mono", 16)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([64, H * 0.32 + slide, 64 + ew + 28, H * 0.32 + 30 + slide], radius=6, fill=(*th["accent"], 242))
        d.text((78, H * 0.32 + 6 + slide), eyebrow.upper(), font=ef, fill=(14, 18, 26, 255))

    y_after = _draw_kinetic_headline(img, title, p, 64, H * 0.39, W * 0.78, th, base_size=48, W=W)

    if subtitle:
        sp = ease_out_cubic(sub_p(p, 0.24, 0.24))
        sf = fit_font(d, "regular", subtitle, W * 0.76, 22, 15)
        sub_y = min(H * 0.80, max(H * 0.66, y_after + 6))
        d.text((64, sub_y + int((1 - sp) * 10)), subtitle, font=sf, fill=(228, 236, 248, int(242 * sp)))

    if stat_badge:
        bp = ease_out_back(sub_p(p, 0.14, 0.24), 1.22)
        if bp > 0.1:
            disp_stat = animate_numeric_label(stat_badge, ease_out_cubic(sub_p(p, 0.16, 0.36)))
            bf = doc_font("bold", 26)
            bw = max(d.textlength(stat_badge, font=bf), d.textlength(disp_stat, font=bf)) + 40
            x0 = W - 58 - bw
            d.rounded_rectangle([x0, bar_h + 18, W - 58, bar_h + 72], radius=12, fill=(14, 18, 26, 228), outline=th["accent2"], width=2)
            d.text((x0 + 20, bar_h + 29), disp_stat, font=bf, fill=th["accent2"])

    if active_cite:
        cf = doc_font("regular", 13)
        cw = d.textlength(active_cite, font=cf)
        d.rounded_rectangle([W - cw - 38, H - bar_h - 30, W - 16, H - bar_h - 6], radius=6, fill=(10, 14, 22, 195))
        d.text((W - cw - 28, H - bar_h - 26), active_cite, font=cf, fill=(216, 224, 236, 235))


def _layout_hero_hook(
    img: Image.Image,
    cfg: dict,
    photo: Image.Image | None,
    citation: str,
    p: float,
    t_global: float,
    th: dict,
    W: int,
    H: int,
    *,
    t_scene: float = 0.0,
    scene_dur: float = 3.5,
) -> None:
    """Full-bleed real photo/video or montage with spotlight focus + kinetic headline slam."""
    media, active_cite, cut_p, cut_idx = _resolve_montage_media(cfg, photo, citation, t_scene, p, scene_dur)
    if media is not None:
        bg = ken_burns_crop(media, W, H, cut_p, motion=str(cfg.get("kenBurns", "zoom-in")), tone=str(cfg.get("tone", "normal")))
        img.paste(bg, (0, 0))
        _apply_spotlight_vignette(img, W, H, spot_x=0.56, spot_y=0.40, radius=0.52, strength=0.52)
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(H):
            frac = y / float(H)
            a = int(48 + 178 * (frac ** 1.38))
            sd.line([(0, y), (W, y)], fill=(10, 14, 22, a))
        # Subtle editorial sweep line
        sweep_x = int((p * 1.4 - 0.15) * W)
        sd.polygon([(sweep_x, 0), (sweep_x + 90, 0), (sweep_x - 140, H), (sweep_x - 230, H)], fill=(*th["accent"], 18))
        img.paste(Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB"))

    d = ImageDraw.Draw(img, "RGBA")
    eyebrow = str(cfg.get("chapter", cfg.get("eyebrow", "")) or "").strip()
    title = str(cfg.get("title", "") or "").strip()
    subtitle = str(cfg.get("subtitle", "") or "").strip()
    stat_badge = str(cfg.get("statBadge", "") or "").strip()

    ep = ease_out_cubic(sub_p(p, 0.02, 0.20))
    slide = int((1.0 - ep) * 24)

    if eyebrow:
        ef = doc_font("mono", 17)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([68, H * 0.35 + slide, 68 + ew + 28, H * 0.35 + 32 + slide], radius=6, fill=(*th["accent"], 238))
        d.text((82, H * 0.35 + 6 + slide), eyebrow.upper(), font=ef, fill=(14, 18, 26, 255))

    y_after_title = _draw_kinetic_headline(img, title, p, 68, H * 0.42, W * 0.78, th, base_size=48, W=W)

    if subtitle:
        sp = ease_out_cubic(sub_p(p, 0.20, 0.24))
        sf = fit_font(d, "regular", subtitle, W * 0.76, 23, 15)
        sub_y = min(H * 0.76, max(H * 0.66, y_after_title + 6))
        d.text((68, sub_y + int((1 - sp) * 12)), subtitle, font=sf, fill=(224, 232, 244, int(242 * sp)))

    if stat_badge:
        bp = ease_out_back(sub_p(p, 0.18, 0.24), 1.18)
        if bp > 0.1:
            disp_stat = animate_numeric_label(stat_badge, ease_out_cubic(sub_p(p, 0.20, 0.40)))
            bf = doc_font("bold", 26)
            bw = max(d.textlength(stat_badge, font=bf), d.textlength(disp_stat, font=bf)) + 40
            x0 = W - 64 - bw
            d.rounded_rectangle([x0, 42, W - 64, 98], radius=12, fill=(14, 18, 26, 222), outline=th["accent2"], width=2)
            d.text((x0 + 20, 54), disp_stat, font=bf, fill=th["accent2"])

    if active_cite:
        cf = doc_font("regular", 13)
        cw = d.textlength(active_cite, font=cf)
        d.rounded_rectangle([W - cw - 38, H - 36, W - 16, H - 12], radius=6, fill=(10, 14, 22, 185))
        d.text((W - cw - 28, H - 32), active_cite, font=cf, fill=(216, 224, 236, 235))


def _layout_photo_cutin(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Framed real photo/video with directional slide-in, slight rotation settle & corner reticle."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    photo_side = str(cfg.get("photoSide", "left")).lower()
    enter_p = ease_out_cubic(sub_p(p, 0.0, 0.24))
    if photo_side == "right":
        p_box = (int(W * 0.46), int(H * 0.19), int(W * 0.94), int(H * 0.80))
        t_x0, t_x1 = int(W * 0.05), int(W * 0.42)
        slide_dx = int((1.0 - enter_p) * 58)
        tilt_deg = (1.0 - enter_p) * 2.4
    else:
        p_box = (int(W * 0.05), int(H * 0.19), int(W * 0.54), int(H * 0.80))
        t_x0, t_x1 = int(W * 0.58), int(W * 0.94)
        slide_dx = -int((1.0 - enter_p) * 58)
        tilt_deg = -(1.0 - enter_p) * 2.4

    scan_p = sub_p(p, 0.20, 0.65)
    _paste_framed_photo(
        img,
        photo,
        p_box,
        p,
        th,
        motion=str(cfg.get("kenBurns", "zoom-in")),
        tone=str(cfg.get("tone", "normal")),
        citation=citation,
        slide_dx=slide_dx,
        tilt_deg=tilt_deg,
        focus_scan_p=scan_p if photo is not None else None,
    )

    d = ImageDraw.Draw(img, "RGBA")
    y_cur = int(H * 0.20)
    badge = str(cfg.get("badge", cfg.get("year", "")) or "").strip()
    if badge:
        bf = doc_font("mono", 19)
        bw = d.textlength(badge, font=bf) + 26
        d.rounded_rectangle([t_x0, y_cur, t_x0 + bw, y_cur + 36], radius=8, fill=th["accent"])
        d.text((t_x0 + 13, y_cur + 7), badge, font=bf, fill=(15, 19, 27) if th["dark"] else (255, 255, 255))
        y_cur += 48

    big_stat = str(cfg.get("stat", "") or "").strip()
    if big_stat:
        sp = ease_out_cubic(sub_p(p, 0.10, 0.34))
        disp_stat = animate_numeric_label(big_stat, sp)
        sf = fit_font(d, "bold", big_stat, t_x1 - t_x0, 42, 22)
        d.text((t_x0, y_cur), disp_stat, font=sf, fill=(*th["accent2"], int(255 * clamp01(sp * 1.4))))
        y_cur += sf.size + 16

    headline = str(cfg.get("headline", "") or "").strip()
    if headline:
        hf = fit_font(d, "bold", headline, t_x1 - t_x0, 24, 16)
        for ln in wrap_text(d, headline, hf, t_x1 - t_x0, max_lines=2):
            d.text((t_x0, y_cur), ln, font=hf, fill=th["text"])
            y_cur += hf.size + 6
        y_cur += 10

    bullets = list(cfg.get("bullets") or [])[:4]
    active_bi = min(len(bullets) - 1, int(clamp01((p - 0.16) / 0.78) * len(bullets))) if bullets else -1
    for idx, b_txt in enumerate(bullets):
        bp = ease_out_cubic(sub_p(p, 0.14 + idx * 0.16, 0.22))
        if bp <= 0.04:
            continue
        slide = int((1.0 - bp) * 18)
        bf = fit_font(d, "regular", str(b_txt), t_x1 - t_x0 - 34, 19, 13)
        lines = wrap_text(d, str(b_txt), bf, t_x1 - t_x0 - 34, max_lines=2)
        card_h = max(44, len(lines) * (bf.size + 6) + 18)
        is_active = idx == active_bi and p > 0.22
        outline_col = th["accent"] if is_active else th["border"]
        d.rounded_rectangle([t_x0 + slide, y_cur, t_x1 + slide, y_cur + card_h], radius=10, fill=th["card"], outline=outline_col, width=2 if is_active else 1)
        d.rectangle([t_x0 + slide, y_cur + 8, t_x0 + slide + 5, y_cur + card_h - 8], fill=th["accent2"] if is_active else th["accent"])
        ly = y_cur + 9
        for ln in lines:
            d.text((t_x0 + 18 + slide, ly), ln, font=bf, fill=(*th["text"], int(255 * bp)))
            ly += bf.size + 5
        y_cur += card_h + 11

    stamp = str(cfg.get("stamp", "") or "").strip()
    if stamp:
        _draw_corner_stamp(img, stamp, p_box, sub_p(p, 0.45, 0.40), th["danger"])


def _layout_split_evidence(img: Image.Image, cfg: dict, photo_l: Image.Image | None, photo_r: Image.Image | None, cite_l: str, cite_r: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """50/50 side-by-side comparison with symmetric slide-in & prominent VS/contrast badge."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    d = ImageDraw.Draw(img, "RGBA")
    div_p = ease_out_cubic(sub_p(p, 0.04, 0.24))
    d.line([(W * 0.5, H * 0.19), (W * 0.5, H * 0.19 + H * 0.66 * div_p)], fill=th["border"], width=2)

    left = cfg.get("left") or {}
    right = cfg.get("right") or {}
    specs = [
        (left, photo_l, cite_l, int(W * 0.05), int(W * 0.472), th["accent"], -1),
        (right, photo_r, cite_r, int(W * 0.528), int(W * 0.95), th["accent2"], +1),
    ]
    for idx, (scfg, ph, cite, x0, x1, def_col, dir_sign) in enumerate(specs):
        col = parse_color(scfg.get("color"), def_col)
        side_enter = ease_out_cubic(sub_p(p, 0.04 + idx * 0.10, 0.24))
        slide_dx = int((1.0 - side_enter) * 54 * dir_sign)
        sx0, sx1 = x0 + slide_dx, x1 + slide_dx
        s_title = str(scfg.get("title", f"Phần {idx + 1}"))
        tf = fit_font(d, "bold", s_title, x1 - x0 - 20, 22, 15)
        d.rounded_rectangle([sx0, int(H * 0.19), sx1, int(H * 0.255)], radius=8, fill=(*col, int(44 * side_enter)), outline=col, width=2)
        d.text((sx0 + 14, int(H * 0.205)), s_title, font=tf, fill=col if th["dark"] else th["text"])

        p_box = (x0, int(H * 0.275), x1, int(H * 0.62))
        _paste_framed_photo(
            img,
            ph,
            p_box,
            p,
            th,
            motion="zoom-in" if idx == 0 else "pan-right",
            citation=cite,
            slide_dx=slide_dx,
            focus_scan_p=sub_p(p, 0.25 + idx * 0.12, 0.45) if ph is not None else None,
        )

        stat = str(scfg.get("stat", "") or "").strip()
        yy = int(H * 0.642)
        if stat:
            disp_stat = animate_numeric_label(stat, ease_out_cubic(sub_p(p, 0.14 + idx * 0.14, 0.34)))
            sf = fit_font(d, "bold", stat, x1 - x0, 27, 16)
            d.text((sx0 + 4, yy), disp_stat, font=sf, fill=col)
            yy += sf.size + 8
        for bi, b_txt in enumerate(list(scfg.get("bullets") or [])[:2]):
            bp = sub_p(p, 0.22 + idx * 0.14 + bi * 0.08, 0.20)
            if bp > 0.05:
                bf = fit_font(d, "regular", f"• {b_txt}", x1 - x0 - 8, 18, 13)
                d.text((sx0 + 4, yy + bi * 25), f"• {b_txt}", font=bf, fill=(*th["text"], int(255 * bp)))

        stamp = str(scfg.get("stamp", "") or "").strip()
        if stamp:
            _draw_corner_stamp(img, stamp, (x0 + slide_dx, p_box[1], x1 + slide_dx, p_box[3]), sub_p(p, 0.46 + idx * 0.10, 0.38), th["danger"])

    # Pop central VS / comparison badge on the divider
    vs_p = ease_out_back(sub_p(p, 0.12, 0.22), 1.3)
    if vs_p > 0.15:
        vs_txt = str(cfg.get("dividerLabel") or "VS")
        vr = int(22 * clamp01(vs_p))
        vcx, vcy = int(W * 0.50), int(H * 0.445)
        d.ellipse([vcx - vr, vcy - vr, vcx + vr, vcy + vr], fill=th["card"], outline=th["accent2"], width=3)
        vf = doc_font("bold", 16)
        vtw = d.textlength(vs_txt, font=vf)
        d.text((vcx - vtw * 0.5, vcy - 10), vs_txt, font=vf, fill=th["accent2"])


def _layout_model3d_showcase(img: Image.Image, cfg: dict, model_ref: str, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Live rotating 2x SSAA 3D `.glb` / declarative parametric 3D model + animated spec callouts."""
    _draw_top_header(img, str(cfg.get("eyebrow", "MÔ HÌNH 3D KỸ THUẬT")), str(cfg.get("title", "")), p, th, W)

    from model3d_renderer import render_3d_turntable_rgba

    yaw_start = float(cfg.get("yawStartDeg", -25.0))
    yaw_span = float(cfg.get("turntableDeg", 78.0))
    pitch = float(cfg.get("tiltDeg", 18.0)) + math.sin(p * math.pi * 2.0) * 2.5
    yaw = yaw_start + yaw_span * p

    render_w, render_h = int(W * 0.48), int(H * 0.64)
    sp_3d = render_3d_turntable_rgba(
        model_ref,
        width=render_w,
        height=render_h,
        yaw_deg=yaw,
        pitch_deg=pitch,
        accent_rgb=th["accent"],
        geometry=cfg.get("geometry"),
        ssaa=2,
    )

    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = int(W * 0.30), int(H * 0.53)
    pulse = int(math.sin(t_global * 2.2) * 5)
    for rad, alpha in [(190 + pulse, 22), (140 - pulse // 2, 34), (92, 48)]:
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(*th["accent"], alpha), width=2)

    img.paste(sp_3d, (cx - render_w // 2, cy - render_h // 2), sp_3d)

    callouts = list(cfg.get("callouts") or [
        {"label": "Cấu trúc", "value": "Mô hình đa tầng"},
        {"label": "Độ chính xác", "value": "Thiết kế kỹ thuật"},
    ])[:4]

    rx0, rx1 = int(W * 0.58), int(W * 0.94)
    start_y = int(H * 0.24)
    step_y = min(116, int((H * 0.58) / max(1, len(callouts))))
    active_ci = min(len(callouts) - 1, int(clamp01((p - 0.14) / 0.78) * len(callouts))) if callouts else -1

    for i, c in enumerate(callouts):
        cp = ease_out_cubic(sub_p(p, 0.10 + i * 0.16, 0.24))
        if cp <= 0.05:
            continue
        yy = start_y + i * step_y
        is_active = i == active_ci and p > 0.20
        anchor_x = cx + 115
        anchor_y = cy - 75 + i * 52
        mid_x = int(anchor_x + (rx0 - anchor_x) * cp)
        line_col = th["accent2"] if is_active else th["accent"]
        d.line([(anchor_x, anchor_y), (mid_x, yy + 30)], fill=(*line_col, int(215 * cp)), width=2)
        d.ellipse([anchor_x - 5, anchor_y - 5, anchor_x + 5, anchor_y + 5], fill=line_col)

        d.rounded_rectangle([rx0, yy, rx1, yy + 84], radius=10, fill=th["card"], outline=line_col if is_active else th["border"], width=2)
        d.rectangle([rx0, yy + 10, rx0 + 5, yy + 74], fill=th["accent2"] if is_active else th["accent"])
        lbl = str(c.get("label", ""))
        val = str(c.get("value", ""))
        lf = doc_font("mono", 14)
        vf = fit_font(d, "bold", val, rx1 - rx0 - 30, 22, 14)
        d.text((rx0 + 18, yy + 12), lbl.upper(), font=lf, fill=th["muted"])
        d.text((rx0 + 18, yy + 38), val, font=vf, fill=th["text"])

    if citation:
        cf = doc_font("mono", 13)
        d.text((54, H - 90), citation, font=cf, fill=th["muted"])


def _layout_data_chart(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Broadcast data chart: 'bar', 'stacked', or 'kpi-cards' with count-up, units & active highlight."""
    unit = str(cfg.get("unit", "") or "").strip()
    _draw_top_header(img, str(cfg.get("eyebrow", "DỮ LIỆU & QUY MÔ")), str(cfg.get("title", "")), p, th, W, unit=unit)
    d = ImageDraw.Draw(img, "RGBA")
    chart_type = str(cfg.get("chartType", "bar")).lower()

    if chart_type == "kpi-cards":
        cards = list(cfg.get("cards") or [])[:4]
        n = max(1, len(cards))
        gap = 24
        cw = int((W - 108 - gap * (n - 1)) / n)
        y0, y1 = int(H * 0.27), int(H * 0.74)
        active_card = min(n - 1, int(clamp01((p - 0.14) / 0.80) * n))
        for i, c in enumerate(cards):
            cp = ease_out_back(sub_p(p, 0.06 + i * 0.15, 0.24), 1.12)
            if cp <= 0.05:
                continue
            x0 = 54 + i * (cw + gap)
            col = parse_color(c.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
            is_focus = i == active_card and p > 0.24
            lift = -8 if is_focus else 0
            grow = 4 if is_focus else 0
            if is_focus:
                pulse_a = int(65 + 45 * math.sin(t_global * 4.2))
                d.rounded_rectangle([x0 - 6, y0 + lift - 6, x0 + cw + 6, y1 + lift + 6], radius=18, outline=(*col, pulse_a), width=4)
            d.rounded_rectangle([x0 - grow, y0 + lift - grow, x0 + cw + grow, y1 + lift + grow], radius=14, fill=th["card"], outline=col, width=3 if is_focus else 2)
            d.rectangle([x0 + 16, y0 + 16 + lift, x0 + cw - 16, y0 + 22 + lift], fill=col)

            val = str(c.get("value", ""))
            disp_val = animate_numeric_label(val, ease_out_cubic(sub_p(p, 0.10 + i * 0.15, 0.36)))
            lbl = str(c.get("label", ""))
            sub = str(c.get("sublabel", ""))

            vf = fit_font(d, "bold", val, cw - 32, 46, 22)
            vtw = d.textlength(disp_val, font=vf)
            d.text((x0 + (cw - vtw) * 0.5, y0 + 64 + lift), disp_val, font=vf, fill=col)

            lf = fit_font(d, "bold", lbl, cw - 28, 22, 14)
            for li, ln in enumerate(wrap_text(d, lbl, lf, cw - 28, 2)):
                ltw = d.textlength(ln, font=lf)
                d.text((x0 + (cw - ltw) * 0.5, y0 + 148 + li * 28 + lift), ln, font=lf, fill=th["text"])
            if sub:
                sf = fit_font(d, "regular", sub, cw - 28, 16, 12)
                stw = d.textlength(sub, font=sf)
                d.text((x0 + (cw - stw) * 0.5, y1 - 44 + lift), sub, font=sf, fill=th["muted"])
        return

    has_photo = photo is not None and chart_type != "stacked"
    x0 = int(W * 0.08)
    x1 = int(W * (0.58 if has_photo else 0.72 if chart_type == "stacked" else 0.92))
    base_y = int(H * 0.77)
    top_y = int(H * 0.27)
    ch = base_y - top_y

    # Subtle horizontal reference gridlines
    for frac in (0.25, 0.5, 0.75, 1.0):
        gy = int(base_y - ch * frac)
        d.line([(x0, gy), (x1, gy)], fill=(*th["border"], 75), width=1)
    d.line([(x0, base_y), (x1, base_y)], fill=th["border"], width=3)

    if chart_type == "stacked":
        series = list(cfg.get("series") or [])[:5]
        cols = list(cfg.get("columns") or [])[:6]
        max_s = max((sum(float(v or 0) for v in (c.get("values") or [])) for c in cols), default=100.0)
        max_s = max(1.0, max_s)
        step = (x1 - x0) / max(1, len(cols))
        bw = min(90.0, step * 0.60)
        for ci, c in enumerate(cols):
            xc = x0 + step * (ci + 0.5)
            cur_y = float(base_y)
            tot_val = 0.0
            for si, raw_v in enumerate(list(c.get("values") or [])[:len(series)]):
                v = float(raw_v or 0)
                if v <= 0:
                    continue
                tot_val += v
                sp = ease_out_cubic(sub_p(p, 0.06 + ci * 0.12 + si * 0.06, 0.28))
                sh = (v / max_s) * ch * sp
                if sh >= 2:
                    scol = parse_color(series[si].get("color"), th["accent"])
                    d.rounded_rectangle([xc - bw * 0.5, cur_y - sh, xc + bw * 0.5, cur_y], radius=4, fill=scol, outline=th["bg"], width=2)
                    cur_y -= sh
            # Show clean column total above stacked bar
            tot_p = ease_out_cubic(sub_p(p, 0.12 + ci * 0.12, 0.30))
            if tot_val > 0 and tot_p > 0.35:
                tv_txt = str(c.get("totalLabel") or f"{int(round(tot_val * tot_p))}")
                tf = doc_font("mono", 15)
                d.text((xc - d.textlength(tv_txt, font=tf) * 0.5, cur_y - 22), tv_txt, font=tf, fill=th["muted"])
            lbl = str(c.get("label", ""))
            lf = fit_font(d, "bold", lbl, step - 6, 18, 12)
            d.text((xc - d.textlength(lbl, font=lf) * 0.5, base_y + 12), lbl, font=lf, fill=th["text"])
        lx = x1 + 34
        for si, s in enumerate(series):
            yy = top_y + 28 + si * 48
            scol = parse_color(s.get("color"), th["accent"])
            d.rounded_rectangle([lx, yy, lx + 24, yy + 24], radius=5, fill=scol)
            sf = fit_font(d, "regular", str(s.get("name", "")), W - lx - 48, 19, 13)
            d.text((lx + 34, yy + 2), str(s.get("name", "")), font=sf, fill=th["text"])
        return

    bars = list(cfg.get("bars") or [])[:5]
    max_v = max((float(b["value"]) if b.get("value") is not None else 0.0 for b in bars), default=100.0)
    max_v = max(1.0, max_v)
    step = (x1 - x0) / max(1, len(bars))
    bw = min(124.0, step * 0.58)
    active_bar = min(len(bars) - 1, int(clamp01((p - 0.12) / 0.78) * len(bars))) if bars else -1
    for i, b in enumerate(bars):
        xc = x0 + step * (i + 0.5)
        val = float(b["value"]) if b.get("value") is not None else 0.0
        gp = ease_out_cubic(sub_p(p, 0.08 + i * 0.14, 0.34))
        bh = (val / max_v) * ch * gp
        col = parse_color(b.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
        is_focus = i == active_bar and p > 0.22
        if bh > 4:
            if is_focus:
                d.rounded_rectangle([xc - bw * 0.5 - 4, base_y - bh - 4, xc + bw * 0.5 + 4, base_y], radius=10, outline=(*col, 130), width=3)
            d.rounded_rectangle([xc - bw * 0.5, base_y - bh, xc + bw * 0.5, base_y], radius=8, fill=col)
            if is_focus and bh > 10:
                d.rectangle([xc - bw * 0.5 + 6, base_y - bh + 2, xc + bw * 0.5 - 6, base_y - bh + 6], fill=(255, 255, 255, 190))
        vt = str(b.get("valueLabel", ""))
        if vt and gp > 0.25:
            disp_vt = animate_numeric_label(vt, gp)
            vf = fit_font(d, "bold", vt, step + 20, 24 if is_focus else 22, 13)
            d.text((xc - d.textlength(disp_vt, font=vf) * 0.5, base_y - max(bh, 4) - vf.size - 8), disp_vt, font=vf, fill=col if th["dark"] else th["text"])
        lbl = str(b.get("label", ""))
        lf = fit_font(d, "bold", lbl, step - 8, 18, 12)
        d.text((xc - d.textlength(lbl, font=lf) * 0.5, base_y + 12), lbl, font=lf, fill=th["text"])

    if has_photo:
        _paste_framed_photo(img, photo, (int(W * 0.62), int(H * 0.24), int(W * 0.94), int(H * 0.76)), p, th, citation=citation)


def _layout_story_flow(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Chronological timeline OR causal step-by-step chain with active 1.04x pulse focus & upcoming dim."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    d = ImageDraw.Draw(img, "RGBA")
    steps = list(cfg.get("steps") or cfg.get("milestones") or [])[:5]
    n = max(1, len(steps))
    x_s, x_e = W * 0.12, W * 0.88
    y_mid = H * 0.43

    rail_p = ease_out_cubic(sub_p(p, 0.04, 0.62))
    d.line([(x_s, y_mid), (x_s + (x_e - x_s) * rail_p, y_mid)], fill=th["accent"], width=4)

    card_w = min(228.0, (W * 0.90) / n - 18)
    active_step = min(n - 1, int(clamp01((p - 0.10) / 0.74) * n))
    for i, st in enumerate(steps):
        frac = 0.5 if n == 1 else i / (n - 1)
        cx = x_s + frac * (x_e - x_s)
        sp = ease_out_back(sub_p(p, 0.06 + i * 0.12, 0.20), 1.15)
        if sp <= 0.05:
            continue
        col = parse_color(st.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
        is_focus = i == active_step and p > 0.14
        is_future = i > active_step and p > 0.14
        alpha_mul = 0.48 if is_future else 1.0

        r_dot = 15 if is_focus else 10
        if is_focus:
            ring_r = 21 + int(3 * math.sin(t_global * 4.5))
            d.ellipse([cx - ring_r, y_mid - ring_r, cx + ring_r, y_mid + ring_r], outline=(*col, 145), width=2)
        d.ellipse([cx - r_dot, y_mid - r_dot, cx + r_dot, y_mid + r_dot], fill=(*col, int(255 * alpha_mul)), outline=th["bg"], width=3)

        tag = str(st.get("year") or st.get("tag") or f"0{i + 1}")
        tf = doc_font("mono", 17)
        tw = d.textlength(tag, font=tf)
        d.rounded_rectangle([cx - tw * 0.5 - 14, y_mid - 60, cx + tw * 0.5 + 14, y_mid - 26], radius=8, fill=(*col, int(255 * alpha_mul)))
        fg_tag = (14, 18, 26) if th["dark"] else (255, 255, 255)
        d.text((cx - tw * 0.5, y_mid - 53), tag, font=tf, fill=(*fg_tag, int(255 * alpha_mul)))

        lbl = str(st.get("label", ""))
        sub = str(st.get("detail", ""))
        cw_cur = card_w * (1.045 if is_focus else 1.0)
        card_top = y_mid + (20 if is_focus else 24)
        card_bot = y_mid + (165 if is_focus else 158)
        if is_focus:
            glow_a = int(80 + 55 * math.sin(t_global * 4.8))
            d.rounded_rectangle(
                [cx - cw_cur * 0.5 - 5, card_top - 5, cx + cw_cur * 0.5 + 5, card_bot + 5],
                radius=13,
                outline=(*col, glow_a),
                width=4,
            )
        d.rounded_rectangle(
            [cx - cw_cur * 0.5, card_top, cx + cw_cur * 0.5, card_bot],
            radius=10,
            fill=(*th["card"], int(255 * (0.68 if is_future else 1.0))),
            outline=(*col, 255) if is_focus else (*th["border"], int(255 * alpha_mul)),
            width=3 if is_focus else 1,
        )
        lf = fit_font(d, "bold", lbl, cw_cur - 22, 19 if is_focus else 18, 13)
        yy = card_top + 12
        for ln in wrap_text(d, lbl, lf, cw_cur - 22, 2):
            d.text((cx - d.textlength(ln, font=lf) * 0.5, yy), ln, font=lf, fill=(*th["text"], int(255 * alpha_mul)))
            yy += lf.size + 5
        if sub:
            sf = doc_font("regular", 14)
            yy += 4
            for ln in wrap_text(d, sub, sf, cw_cur - 22, 3):
                if yy + sf.size > card_bot - 8:
                    break
                d.text((cx - d.textlength(ln, font=sf) * 0.5, yy), ln, font=sf, fill=(*th["muted"], int(255 * alpha_mul)))
                yy += sf.size + 4

    takeaway = str(cfg.get("takeaway", "") or "").strip()
    if takeaway:
        tp = ease_out_cubic(sub_p(p, 0.56, 0.25))
        if tp > 0.05:
            tf = fit_font(d, "bold", takeaway, W * 0.80, 22, 14)
            tw = d.textlength(takeaway, font=tf)
            ty0 = int(H * 0.775)
            d.rounded_rectangle([(W - tw) * 0.5 - 22, ty0, (W + tw) * 0.5 + 22, ty0 + 44], radius=10, fill=(*th["accent2"], 38), outline=th["accent2"], width=2)
            d.text(((W - tw) * 0.5, ty0 + 10), takeaway, font=tf, fill=th["accent2"] if th["dark"] else th["text"])


def _layout_quote_thesis(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Editorial quote / thesis over blurred photo/video or living editorial backdrop."""
    if photo is not None:
        bg = ken_burns_crop(photo, W, H, p, motion="zoom-out").filter(ImageFilter.GaussianBlur(10))
        overlay = Image.new("RGB", (W, H), th["bg"])
        img.paste(Image.blend(bg, overlay, 0.68), (0, 0))
    else:
        # Living geometric editorial rings so pure-typography closing cards breathe cleanly
        bg_d = ImageDraw.Draw(img, "RGBA")
        ang = t_global * 0.25
        for idx, (rx, ry, rad) in enumerate([(0.18, 0.30, 210), (0.84, 0.70, 250)]):
            cx = int(W * rx + math.cos(ang + idx) * 18)
            cy = int(H * ry + math.sin(ang + idx) * 14)
            bg_d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(*th["accent"], 22), width=2)

    d = ImageDraw.Draw(img, "RGBA")
    eyebrow = str(cfg.get("eyebrow", "BÀI HỌC CỐT LÕI") or "").strip()
    quote = str(cfg.get("quote", cfg.get("title", "")) or "").strip()
    highlight = str(cfg.get("highlightWord", "") or "").strip()
    attrib = str(cfg.get("attribution", "") or "").strip()

    if eyebrow:
        ef = doc_font("mono", 17)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([(W - ew) * 0.5 - 18, H * 0.16, (W + ew) * 0.5 + 18, H * 0.16 + 32], radius=8, fill=th["accent"])
        d.text(((W - ew) * 0.5, H * 0.16 + 6), eyebrow.upper(), font=ef, fill=(14, 18, 26) if th["dark"] else (255, 255, 255))

    bx0, by0, bx1, by1 = int(W * 0.11), int(H * 0.26), int(W * 0.89), int(H * 0.72)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=16, fill=(*th["card"], 238), outline=th["border"], width=2)
    bar_len = int(90 + 130 * ease_out_cubic(sub_p(p, 0.05, 0.65)))
    d.rectangle([bx0 + 36, by0, bx0 + 36 + bar_len, by0 + 5], fill=th["accent2"])

    qf = fit_font(d, "serif", quote, (bx1 - bx0) * 1.9, 36, 22)
    lines = wrap_text(d, quote, qf, bx1 - bx0 - 96, max_lines=4)
    lh = qf.size * 1.44
    yc = (by0 + by1) * 0.5 - len(lines) * lh * 0.5
    sw = ease_out_cubic(sub_p(p, 0.20, 0.48))

    for li, ln in enumerate(lines):
        tw = d.textlength(ln, font=qf)
        xs = (W - tw) * 0.5
        if highlight and highlight.lower() in ln.lower():
            idx = ln.lower().find(highlight.lower())
            pre = d.textlength(ln[:idx], font=qf)
            sub_w = d.textlength(ln[idx:idx + len(highlight)], font=qf)
            d.rounded_rectangle([xs + pre - 6, yc + 2, xs + pre + sub_w * sw + 6, yc + qf.size + 6], radius=6, fill=(*th["accent2"], 108 if th["dark"] else 135))
        elif not highlight and li == len(lines) - 1:
            d.rounded_rectangle([xs - 6, yc + 2, xs + tw * sw + 6, yc + qf.size + 6], radius=6, fill=(*th["accent"], 90))
        d.text((xs, yc), ln, font=qf, fill=th["text"])
        yc += lh

    if attrib:
        af = doc_font("regular", 19)
        atw = d.textlength(f"— {attrib}", font=af)
        d.text((bx1 - 44 - atw, by1 - 44), f"— {attrib}", font=af, fill=th["muted"])


def _layout_full_broll_overlay(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, t_global: float, th: dict, W: int, H: int) -> None:
    """Full-bleed real photo/video or AI art with elevated lower-third cleanly clear of caption zone."""
    if photo is not None:
        bg = ken_burns_crop(photo, W, H, p, motion=str(cfg.get("kenBurns", "pan-right")), tone=str(cfg.get("tone", "normal")))
        img.paste(bg, (0, 0))
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for gy in range(int(H * 0.40)):
            a = int(198 * (gy / (H * 0.40)))
            sd.line([(0, H - int(H * 0.40) + gy), (W, H - int(H * 0.40) + gy)], fill=(8, 12, 20, a))
        img.paste(Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB"))

    d = ImageDraw.Draw(img, "RGBA")
    lp = ease_out_cubic(sub_p(p, 0.06, 0.24))
    slide = int((1.0 - lp) * 38)

    lt_title = str(cfg.get("title", "") or "").strip()
    lt_sub = str(cfg.get("subtitle", "") or "").strip()
    if lt_title:
        tf = fit_font(d, "bold", lt_title, W * 0.56, 26, 16)
        sf = fit_font(d, "regular", lt_sub, W * 0.56, 17, 13) if lt_sub else None
        bw = max(d.textlength(lt_title, font=tf), d.textlength(lt_sub, font=sf) if sf else 0) + 48
        bh = 82 if lt_sub else 52
        x0 = 48 - slide
        # Elevated safely above bottom caption pill (H*0.925)
        y0 = H - 204
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=10, fill=(14, 18, 27, int(228 * lp)), outline=(*th["accent"], 160), width=1)
        d.rectangle([x0, y0, x0 + 6, y0 + bh], fill=th["accent"])
        d.text((x0 + 20, y0 + 11), lt_title, font=tf, fill=(248, 250, 252, int(255 * lp)))
        if lt_sub and sf:
            d.text((x0 + 20, y0 + 46), lt_sub, font=sf, fill=(186, 200, 220, int(240 * lp)))

    stat_badge = str(cfg.get("statBadge", "") or "").strip()
    if stat_badge:
        disp_stat = animate_numeric_label(stat_badge, ease_out_cubic(sub_p(p, 0.14, 0.40)))
        bf = doc_font("bold", 25)
        bw = max(d.textlength(stat_badge, font=bf), d.textlength(disp_stat, font=bf)) + 36
        d.rounded_rectangle([W - 48 - bw, 36, W - 48, 88], radius=10, fill=(14, 18, 27, 220), outline=th["accent2"], width=2)
        d.text((W - 48 - bw + 18, 46), disp_stat, font=bf, fill=th["accent2"])

    if citation:
        cf = doc_font("regular", 13)
        cw = d.textlength(citation, font=cf)
        d.rounded_rectangle([W - cw - 34, H - 36, W - 16, H - 12], radius=6, fill=(10, 14, 22, 185))
        d.text((W - cw - 24, H - 32), citation, font=cf, fill=(218, 226, 238, 235))


def _layout_chapter_rehook(
    img: Image.Image,
    cfg: dict,
    photo: Image.Image | None,
    citation: str,
    p: float,
    t_global: float,
    th: dict,
    W: int,
    H: int,
    *,
    t_scene: float = 0.0,
    scene_dur: float = 3.5,
) -> None:
    """High-retention Cold Open / Chapter Re-Hook with visual focal inset, spotlight & kinetic slam."""
    media, active_cite, cut_p, _ = _resolve_montage_media(cfg, photo, citation, t_scene, p, scene_dur)
    if media is not None:
        bg = ken_burns_crop(media, W, H, cut_p, motion=str(cfg.get("kenBurns", "zoom-in")), tone=str(cfg.get("tone", "normal")))
        bg = bg.filter(ImageFilter.GaussianBlur(7))
        scrim = Image.new("RGB", (W, H), th["bg"])
        img.paste(Image.blend(bg, scrim, 0.72), (0, 0))

    d = ImageDraw.Draw(img, "RGBA")
    has_focal = media is not None
    cx = int(W * (0.31 if has_focal else 0.50))
    cy = int(H * 0.48)
    pulse = ease_out_cubic(sub_p(p, 0.0, 0.45))
    for i, base_r in enumerate((150, 230, 315)):
        rad = int(base_r * (0.78 + 0.28 * pulse) + math.sin(t_global * 2.5 + i) * 6)
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(*th["accent"], max(8, 36 - i * 10)), width=2)

    eyebrow = str(cfg.get("chapter", cfg.get("eyebrow", "CÂU HỎI MỞ")) or "").strip()
    title = str(cfg.get("title", "") or "").strip()
    subtitle = str(cfg.get("subtitle", "") or "").strip()
    stat_badge = str(cfg.get("statBadge", "") or "").strip()

    ep = ease_out_back(sub_p(p, 0.02, 0.20), 1.2)
    if has_focal:
        # Left kinetic question slam + Right crisp tilted visual evidence card
        x_txt = int(W * 0.055)
        max_tw = W * 0.48
        y_top = int(H * 0.21)
        if eyebrow:
            ef = doc_font("mono", 17)
            ew = d.textlength(eyebrow.upper(), font=ef)
            d.rounded_rectangle([x_txt, y_top, x_txt + ew + 28, y_top + 34], radius=8, fill=(*th["accent2"], 238))
            d.text((x_txt + 14, y_top + 7), eyebrow.upper(), font=ef, fill=(14, 18, 26, 255))
        y_after = _draw_kinetic_headline(img, title, p, x_txt, H * 0.31, max_tw, th, base_size=44, W=W)
        if subtitle:
            sp = ease_out_cubic(sub_p(p, 0.22, 0.24))
            sf = fit_font(d, "regular", subtitle, max_tw, 21, 14)
            yy = min(H * 0.78, max(H * 0.64, y_after + 8))
            for ln in wrap_text(d, subtitle, sf, max_tw, 2):
                d.text((x_txt, yy + int((1.0 - sp) * 10)), ln, font=sf, fill=(*th["muted"], int(245 * sp)))
                yy += sf.size + 6

        # Crisp tilted focal photo/video frame on right
        enter_p = ease_out_cubic(sub_p(p, 0.04, 0.24))
        p_box = (int(W * 0.57), int(H * 0.22), int(W * 0.94), int(H * 0.76))
        _paste_framed_photo(
            img,
            media,
            p_box,
            cut_p,
            th,
            motion=str(cfg.get("kenBurns", "zoom-in")),
            citation=active_cite,
            slide_dx=int((1.0 - enter_p) * 60),
            tilt_deg=-2.4 * enter_p,
            focus_scan_p=sub_p(p, 0.22, 0.65),
        )
    else:
        y_top = int(H * 0.21)
        if eyebrow:
            ef = doc_font("mono", 18)
            ew = d.textlength(eyebrow.upper(), font=ef)
            d.rounded_rectangle([(W - ew) * 0.5 - 20, y_top, (W + ew) * 0.5 + 20, y_top + 36], radius=8, fill=(*th["accent2"], 235))
            d.text(((W - ew) * 0.5, y_top + 7), eyebrow.upper(), font=ef, fill=(14, 18, 26, 255))
        y_after = _draw_kinetic_headline(img, title, p, 0, H * 0.32, W * 0.80, th, base_size=50, centered=True, W=W)
        if subtitle:
            sp = ease_out_cubic(sub_p(p, 0.22, 0.28))
            sf = fit_font(d, "regular", subtitle, W * 0.74, 24, 15)
            sw = d.textlength(subtitle, font=sf)
            d.text(((W - sw) * 0.5, min(H * 0.76, max(H * 0.66, y_after + 8)) + int((1.0 - sp) * 12)), subtitle, font=sf, fill=(*th["muted"], int(245 * sp)))

    if stat_badge:
        bp = ease_out_back(sub_p(p, 0.16, 0.24), 1.2)
        if bp > 0.1:
            disp = animate_numeric_label(stat_badge, ease_out_cubic(sub_p(p, 0.18, 0.36)))
            bf = doc_font("bold", 26)
            bw = max(d.textlength(stat_badge, font=bf), d.textlength(disp, font=bf)) + 38
            d.rounded_rectangle([W - 56 - bw, 38, W - 56, 92], radius=10, fill=(14, 18, 26, 224), outline=th["accent2"], width=2)
            d.text((W - 56 - bw + 19, 49), disp, font=bf, fill=th["accent2"])


def _layout_narrator_stage(
    img: Image.Image,
    cfg: dict,
    photo: Image.Image | None,
    citation: str,
    p: float,
    t_global: float,
    t_scene: float,
    scene_dur: float,
    voice_amp: float,
    narrator_cfg: dict[str, Any] | None,
    th: dict,
    W: int,
    H: int,
) -> None:
    """Dedicated animated AI narrator host beat gesturing at a visual evidence card beside them."""
    _draw_top_header(img, str(cfg.get("eyebrow", "PHÂN TÍCH")), str(cfg.get("title", "")), p, th, W)
    nar_side = str(cfg.get("narratorSide", (narrator_cfg or {}).get("side", "left"))).lower()
    if nar_side == "right":
        c_x0, c_x1 = int(W * 0.05), int(W * 0.62)
        n_cx = int(W * 0.80)
    else:
        c_x0, c_x1 = int(W * 0.36), int(W * 0.94)
        n_cx = int(W * 0.19)

    d = ImageDraw.Draw(img, "RGBA")
    y_top, y_bot = int(H * 0.20), int(H * 0.82)
    if photo is not None:
        p_box = (c_x0, y_top, c_x1, int(H * 0.60))
        _paste_framed_photo(img, photo, p_box, p, th, motion=str(cfg.get("kenBurns", "zoom-in")), citation=citation)
        yy = int(H * 0.63)
    else:
        d.rounded_rectangle([c_x0, y_top, c_x1, y_bot], radius=14, fill=th["card"], outline=th["border"], width=2)
        yy = y_top + 26

    stat = str(cfg.get("stat", "") or "").strip()
    if stat:
        sp = ease_out_cubic(sub_p(p, 0.10, 0.32))
        disp = animate_numeric_label(stat, sp)
        sf = fit_font(d, "bold", stat, c_x1 - c_x0 - 32, 42, 22)
        d.text((c_x0 + 16, yy), disp, font=sf, fill=th["accent2"])
        yy += sf.size + 14

    bullets = list(cfg.get("bullets") or [])[:3]
    for bi, b_txt in enumerate(bullets):
        bp = ease_out_cubic(sub_p(p, 0.16 + bi * 0.14, 0.22))
        if bp <= 0.04:
            continue
        bf = fit_font(d, "regular", f"• {b_txt}", c_x1 - c_x0 - 32, 20, 14)
        d.text((c_x0 + 16, yy + bi * 32), f"• {b_txt}", font=bf, fill=(*th["text"], int(255 * bp)))

    if isinstance(narrator_cfg, dict):
        from character_rig_engine import render_narrator_character_rgba

        enter_p = ease_out_cubic(sub_p(p, 0.0, 0.20))
        move_set = str(narrator_cfg.get("moveSet") or cfg.get("moveSet") or ("point-at-board-side" if nar_side == "right" else "point-at-chart-high"))
        flip = bool(narrator_cfg.get("flip", False))
        emote = str(narrator_cfg.get("emote") or "")
        sp = render_narrator_character_rgba(
            narrator_cfg,
            target_height=int(H * float(narrator_cfg.get("scale", 0.58) or 0.58)),
            t_scene=t_scene,
            scene_p=p,
            scene_duration=scene_dur,
            voice_amp=voice_amp,
            accent_rgb=th["accent"],
            move_set=move_set,
            flip_horizontal=flip,
            emote_override=emote,
        )
        if sp is not None:
            slide_y = int((1.0 - enter_p) * 44)
            px = int(n_cx - sp.width * 0.5)
            py = int(H * 0.90 - sp.height * 0.79) + slide_y
            img.paste(sp, (px, py), sp)


def _composite_narrator_overlay(
    img: Image.Image,
    narrator_cfg: dict[str, Any] | None,
    t_scene: float,
    scene_p: float,
    scene_dur: float,
    voice_amp: float,
    th: dict[str, Any],
    W: int,
    H: int,
) -> None:
    """Composite the animated multi-pose / 2-joint narrator cleanly into the corner of any layout."""
    if not isinstance(narrator_cfg, dict) or not narrator_cfg.get("show", False):
        return
    from character_rig_engine import render_narrator_character_rgba

    enter_p = ease_out_cubic(sub_p(scene_p, 0.02, 0.18))
    scale = float(narrator_cfg.get("scale", 0.36) or 0.36)
    side = str(narrator_cfg.get("side", "right") or "right").lower()
    move_set = str(narrator_cfg.get("moveSet") or "talk-explain-gestures")
    flip = bool(narrator_cfg.get("flip", False))
    emote = str(narrator_cfg.get("emote") or "")

    sp = render_narrator_character_rgba(
        narrator_cfg,
        target_height=int(H * max(0.24, min(0.60, scale))),
        t_scene=t_scene,
        scene_p=scene_p,
        scene_duration=scene_dur,
        voice_amp=voice_amp,
        accent_rgb=th["accent"],
        move_set=move_set,
        flip_horizontal=flip,
        emote_override=emote,
    )
    if sp is None:
        return
    slide_y = int((1.0 - enter_p) * 38)
    cx = int(W * (0.14 if side in ("left", "bottom-left") else 0.87))
    px = int(cx - sp.width * 0.5)
    py = int(H * 0.91 - sp.height * 0.78) + slide_y
    img.paste(sp, (px, py), sp)


# ---------------------------------------------------------------------------
# Layered Visual Annotations (`circle`, `arrow`, `callout`, `crossout`, `highlight`)
# ---------------------------------------------------------------------------

def _draw_editorial_annotations(
    img: Image.Image,
    annotations: Sequence[dict[str, Any]] | None,
    scene_p: float,
    th: dict[str, Any],
    W: int,
    H: int,
) -> Image.Image:
    """Draw animated highlighter circles, curved Bézier arrows, callouts & X crossouts on any layout."""
    if not annotations:
        return img
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    drawn_any = False

    for ann in annotations:
        if not isinstance(ann, dict):
            continue
        atype = str(ann.get("type") or "").lower().strip()
        if not atype:
            continue
        at_p = clamp01(float(ann.get("atProgress", 0.20) or 0.20))
        dur = float(ann.get("duration", 1.0 - at_p) or (1.0 - at_p))
        draw_span = max(0.05, float(ann.get("drawSpan", min(0.22, dur * 0.45)) or 0.18))
        local_t = scene_p - at_p
        if local_t < 0.0 or local_t > dur:
            continue
        draw_p = ease_out_cubic(clamp01(local_t / draw_span))
        fade_out = clamp01((dur - local_t) / 0.06) if local_t > dur - 0.06 and dur < 0.99 - at_p else 1.0
        alpha = int(248 * fade_out)
        if alpha <= 6 or draw_p <= 0.02:
            continue
        drawn_any = True

        if atype == "circle":
            col = parse_color(ann.get("color"), th["danger"])
            cx = float(ann.get("x", 0.5)) * W
            cy = float(ann.get("y", 0.5)) * H
            rx = max(14.0, float(ann.get("rx", 0.14)) * W)
            ry = max(12.0, float(ann.get("ry", float(ann.get("rx", 0.14)) * (W / max(1.0, float(H))) * 0.85)) * H)
            steps = max(8, int(44 * draw_p))
            pts: list[tuple[float, float]] = []
            max_ang = (2.0 * math.pi + 0.24) * draw_p
            for s_i in range(steps + 1):
                ang = -math.pi * 0.35 + (s_i / max(1, steps)) * max_ang
                wobble = 1.0 + 0.025 * math.sin(ang * 3.0)
                pts.append((cx + math.cos(ang) * rx * wobble, cy + math.sin(ang) * ry * wobble))
            if len(pts) >= 2:
                d.line(pts, fill=(*col, int(alpha * 0.28)), width=11, joint="curve")
                d.line(pts, fill=(*col, alpha), width=5, joint="curve")
            lbl = str(ann.get("label", "") or "").strip()
            if lbl and draw_p > 0.35:
                lp = clamp01((draw_p - 0.35) / 0.45)
                lf = doc_font("bold", max(14, int(H * 0.025)))
                tw = d.textlength(lbl, font=lf)
                bx0 = max(16.0, min(W - tw - 40.0, cx - tw * 0.5 - 12))
                by0 = max(44.0, cy - ry - lf.size - 22)
                d.rounded_rectangle([bx0, by0, bx0 + tw + 24, by0 + lf.size + 12], radius=8, fill=(14, 18, 26, int(230 * lp * fade_out)), outline=(*col, int(alpha * lp)), width=2)
                d.text((bx0 + 12, by0 + 5), lbl, font=lf, fill=(252, 254, 255, int(alpha * lp)))

        elif atype == "arrow":
            col = parse_color(ann.get("color"), th["accent2"])
            p_from = ann.get("from") or [0.28, 0.72]
            p_to = ann.get("to") or [0.48, 0.46]
            fx, fy = float(p_from[0]) * W, float(p_from[1]) * H
            tx, ty = float(p_to[0]) * W, float(p_to[1]) * H
            dx, dy = tx - fx, ty - fy
            curve = float(ann.get("curve", 0.18))
            mx, my = (fx + tx) * 0.5 - dy * curve, (fy + ty) * 0.5 + dx * curve

            steps = max(6, int(28 * draw_p))
            pts_a: list[tuple[float, float]] = []
            for s_i in range(steps + 1):
                u = (s_i / max(1, steps)) * draw_p
                bx = (1 - u) ** 2 * fx + 2 * (1 - u) * u * mx + u ** 2 * tx
                by = (1 - u) ** 2 * fy + 2 * (1 - u) * u * my + u ** 2 * ty
                pts_a.append((bx, by))
            if len(pts_a) >= 2:
                d.line(pts_a, fill=(*col, int(alpha * 0.25)), width=11, joint="curve")
                d.line(pts_a, fill=(*col, alpha), width=5, joint="curve")
                if draw_p > 0.65:
                    tip = pts_a[-1]
                    prev_pt = pts_a[-2]
                    ang = math.atan2(tip[1] - prev_pt[1], tip[0] - prev_pt[0])
                    head_len = max(14.0, H * 0.032) * clamp01((draw_p - 0.65) / 0.25)
                    w1 = (tip[0] - head_len * math.cos(ang - 0.45), tip[1] - head_len * math.sin(ang - 0.45))
                    w2 = (tip[0] - head_len * math.cos(ang + 0.45), tip[1] - head_len * math.sin(ang + 0.45))
                    d.polygon([tip, w1, w2], fill=(*col, alpha))
            lbl = str(ann.get("label", "") or "").strip()
            if lbl and draw_p > 0.20:
                lp = clamp01((draw_p - 0.20) / 0.40)
                lf = doc_font("bold", max(14, int(H * 0.025)))
                tw = d.textlength(lbl, font=lf)
                bx0 = max(16.0, min(W - tw - 40.0, fx - tw * 0.5 - 10))
                by0 = max(44.0, min(H - 96.0, fy + 8))
                d.rounded_rectangle([bx0, by0, bx0 + tw + 22, by0 + lf.size + 12], radius=8, fill=(14, 18, 26, int(230 * lp * fade_out)), outline=(*col, int(alpha * lp)), width=2)
                d.text((bx0 + 11, by0 + 5), lbl, font=lf, fill=(*col, int(alpha * lp)))

        elif atype == "callout":
            col = parse_color(ann.get("color"), th["accent"])
            ax = float(ann.get("x", 0.55)) * W
            ay = float(ann.get("y", 0.42)) * H
            text = str(ann.get("text") or ann.get("label") or "").strip()
            pop = ease_out_back(draw_p, 1.25)
            r_dot = max(4.0, 7.0 * clamp01(pop))
            d.ellipse([ax - r_dot * 2.0, ay - r_dot * 2.0, ax + r_dot * 2.0, ay + r_dot * 2.0], outline=(*col, int(alpha * 0.5)), width=2)
            d.ellipse([ax - r_dot, ay - r_dot, ax + r_dot, ay + r_dot], fill=(*col, alpha))
            if text:
                cf = doc_font("bold", max(15, int(H * 0.027)))
                tw = d.textlength(text, font=cf)
                bw, bh = tw + 30, cf.size + 18
                off_x = float(ann.get("dx", 28 if ax < W * 0.65 else -(bw + 28)))
                off_y = float(ann.get("dy", -bh - 22 if ay > H * 0.25 else 24))
                bx0 = max(20.0, min(W - bw - 20.0, ax + off_x))
                by0 = max(48.0, min(H - bh - 88.0, ay + off_y))
                # Leader line from anchor dot to callout edge
                lx = bx0 if bx0 > ax else bx0 + bw
                ly = by0 + bh * 0.5
                d.line([(ax, ay), (ax + (lx - ax) * clamp01(draw_p * 1.4), ay + (ly - ay) * clamp01(draw_p * 1.4))], fill=(*col, alpha), width=3)
                d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=10, fill=(14, 19, 28, int(236 * fade_out)), outline=(*col, alpha), width=2)
                d.rectangle([bx0, by0 + 6, bx0 + 5, by0 + bh - 6], fill=(*col, alpha))
                d.text((bx0 + 16, by0 + 8), text, font=cf, fill=(248, 250, 252, alpha))

        elif atype == "crossout":
            col = parse_color(ann.get("color"), th["danger"])
            cx = float(ann.get("x", 0.5)) * W
            cy = float(ann.get("y", 0.5)) * H
            cw = max(24.0, float(ann.get("w", 0.28)) * W)
            ch = max(20.0, float(ann.get("h", float(ann.get("w", 0.28)) * (W / max(1.0, float(H))) * 0.65)) * H)
            x0, y0, x1, y1 = cx - cw * 0.5, cy - ch * 0.5, cx + cw * 0.5, cy + ch * 0.5
            s1 = clamp01(draw_p * 2.0)
            s2 = clamp01((draw_p - 0.45) * 1.85)
            if s1 > 0.01:
                p1 = (x0 + (x1 - x0) * s1, y0 + (y1 - y0) * s1)
                d.line([(x0, y0), p1], fill=(*col, int(alpha * 0.28)), width=14)
                d.line([(x0, y0), p1], fill=(*col, alpha), width=7)
            if s2 > 0.01:
                p2 = (x1 - (x1 - x0) * s2, y0 + (y1 - y0) * s2)
                d.line([(x1, y0), p2], fill=(*col, int(alpha * 0.28)), width=14)
                d.line([(x1, y0), p2], fill=(*col, alpha), width=7)
            lbl = str(ann.get("label", "") or "").strip()
            if lbl and draw_p > 0.65:
                lp = clamp01((draw_p - 0.65) / 0.35)
                lf = doc_font("bold", max(14, int(H * 0.024)))
                tw = d.textlength(lbl, font=lf)
                bx0 = max(16.0, min(W - tw - 32.0, cx - tw * 0.5 - 12))
                by0 = min(H - 96.0, y1 + 10)
                d.rounded_rectangle([bx0, by0, bx0 + tw + 24, by0 + lf.size + 12], radius=8, fill=(14, 18, 26, int(230 * lp * fade_out)), outline=(*col, int(alpha * lp)), width=2)
                d.text((bx0 + 12, by0 + 5), lbl, font=lf, fill=(*col, int(alpha * lp)))

        elif atype == "highlight":
            col = parse_color(ann.get("color"), th["accent2"])
            hx = float(ann.get("x", 0.5)) * W
            hy = float(ann.get("y", 0.5)) * H
            hw = max(20.0, float(ann.get("w", 0.25)) * W) * draw_p
            hh = max(12.0, float(ann.get("h", 0.08)) * H)
            d.rounded_rectangle([hx - hw * 0.5, hy - hh * 0.5, hx + hw * 0.5, hy + hh * 0.5], radius=6, fill=(*col, int(80 * fade_out)), outline=(*col, alpha), width=2)

    if not drawn_any:
        return img
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _draw_open_loop_pill(img: Image.Image, open_loop: str, scene_p: float, th: dict[str, Any], align_left: bool = False) -> None:
    if not open_loop:
        return
    d = ImageDraw.Draw(img, "RGBA")
    ep = ease_out_cubic(sub_p(scene_p, 0.05, 0.22))
    ef = doc_font("mono", 13)
    txt = f"OPEN LOOP · {open_loop.upper()}"
    tw = d.textlength(txt, font=ef)
    W = img.width
    y0 = 16
    if align_left:
        x0 = 48
        x1 = x0 + tw + 24
    else:
        x1 = W - 26
        x0 = x1 - tw - 24
    d.rounded_rectangle([x0, y0, x1, y0 + 26], radius=6, fill=(14, 18, 28, int(218 * ep)), outline=(*th["accent2"], int(220 * ep)), width=1)
    d.text((x0 + 12, y0 + 6), txt, font=ef, fill=(*th["accent2"], int(250 * ep)))


def draw_editorial_caption(img: Image.Image, words: Sequence[Any], t: float, th: dict[str, Any]) -> Image.Image:
    chunk, active_local = select_caption_chunk(words, t, max_words=7, max_chars=44)
    if not chunk:
        return img

    W, H = img.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    # Fit font using exact mixed bold+regular measurement so bold active word NEVER overflows pill
    max_pill_w = W * 0.78
    base_sz = max(19, int(H * 0.032))
    reg_f = doc_font("regular", base_sz)
    bold_f = doc_font("bold", base_sz)
    tw, measured = measure_styled_words(d, chunk, active_local, reg_f, bold_f)
    while tw > max_pill_w and base_sz > 14:
        base_sz -= 2
        reg_f = doc_font("regular", base_sz)
        bold_f = doc_font("bold", base_sz)
        tw, measured = measure_styled_words(d, chunk, active_local, reg_f, bold_f)

    px, py = 22, 9
    bw, bh = tw + px * 2, base_sz + py * 2
    x0 = (W - bw) * 0.5
    y0 = H * 0.932 - bh * 0.5
    pill_bg = (12, 16, 24, 220) if th["dark"] else (252, 249, 242, 232)
    pill_bd = (*th["border"], 150)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=12, fill=pill_bg, outline=pill_bd, width=1)

    xc = x0 + px
    for wi, (txt, wf, adv) in enumerate(measured):
        is_cur = wi == active_local
        col = (*th["accent2"], 255) if (is_cur and th["dark"]) else ((*th["accent"], 255) if is_cur else (*th["text"], 238))
        d.text((xc, y0 + py - 2), txt, font=wf, fill=col)
        xc += adv

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


# ---------------------------------------------------------------------------
# Main Public Entrypoint for studio_render_engine.py
# ---------------------------------------------------------------------------

def render_editorial_doc_frame(
    scene_raw: dict,
    scene_words: Sequence[Any],
    t_global: float,
    t_scene: float,
    scene_p: float,
    W: int,
    H: int,
    *,
    voice_amp: float = 0.35,
    default_narrator: dict[str, Any] | None = None,
    scene_duration: float | None = None,
) -> Image.Image:
    cfg = dict(scene_raw.get("docScene") or {})
    layout = str(cfg.get("layout", "photo-cutin") or "photo-cutin").lower().strip()
    theme_name = str(cfg.get("theme", "obsidian") or "obsidian").lower().strip()
    th = THEMES.get(theme_name, THEMES["obsidian"])

    eff_dur = float(
        scene_duration
        or scene_raw.get("durationSec")
        or (t_scene / scene_p if 0.02 < scene_p < 0.99 and t_scene > 0.05 else 3.5)
    )

    # Merge top-level brief narrator defaults with per-scene narrator overrides
    scene_nar = scene_raw.get("narrator") or cfg.get("narrator")
    merged_nar: dict[str, Any] | None = None
    if isinstance(default_narrator, dict) or isinstance(scene_nar, dict):
        merged_nar = dict(default_narrator or {})
        if isinstance(scene_nar, dict):
            merged_nar.update(scene_nar)
        elif scene_nar is True:
            merged_nar["show"] = True
        elif scene_nar is False:
            merged_nar["show"] = False

    img = get_theme_bg(W, H, theme_name).copy()
    if layout not in ("hero-hook", "hook-montage", "full-broll-overlay"):
        _draw_ambient_motion(img, th, t_global, scene_p, W, H)

    asset = scene_raw.get("asset") or cfg.get("asset") or {}
    photo = load_visual_media(asset, t_scene)
    citation = str(asset.get("citation") or cfg.get("citation") or "")

    if layout == "hook-montage":
        _layout_hook_montage(img, cfg, photo, citation, scene_p, t_global, t_scene, eff_dur, th, W, H)
    elif layout == "hero-hook":
        _layout_hero_hook(img, cfg, photo, citation, scene_p, t_global, th, W, H, t_scene=t_scene, scene_dur=eff_dur)
    elif layout == "chapter-rehook":
        _layout_chapter_rehook(img, cfg, photo, citation, scene_p, t_global, th, W, H, t_scene=t_scene, scene_dur=eff_dur)
    elif layout == "narrator-stage":
        _layout_narrator_stage(img, cfg, photo, citation, scene_p, t_global, t_scene, eff_dur, voice_amp, merged_nar, th, W, H)
    elif layout == "photo-cutin":
        _layout_photo_cutin(img, cfg, photo, citation, scene_p, t_global, th, W, H)
    elif layout == "split-evidence":
        left_a = (cfg.get("left") or {}).get("asset") or {}
        right_a = (cfg.get("right") or {}).get("asset") or {}
        ph_l = load_visual_media(left_a, t_scene) or photo
        ph_r = load_visual_media(right_a, t_scene)
        _layout_split_evidence(
            img, cfg, ph_l, ph_r,
            str(left_a.get("citation") or ""), str(right_a.get("citation") or ""),
            scene_p, t_global, th, W, H,
        )
    elif layout == "model3d-showcase":
        model_ref = str(asset.get("path") or cfg.get("modelPath") or "procedural:globe")
        _layout_model3d_showcase(img, cfg, model_ref, citation, scene_p, t_global, th, W, H)
    elif layout == "data-chart":
        _layout_data_chart(img, cfg, photo, citation, scene_p, t_global, th, W, H)
    elif layout == "story-flow":
        _layout_story_flow(img, cfg, photo, citation, scene_p, t_global, th, W, H)
    elif layout == "quote-thesis":
        _layout_quote_thesis(img, cfg, photo, citation, scene_p, t_global, th, W, H)
    elif layout == "full-broll-overlay":
        _layout_full_broll_overlay(img, cfg, photo, citation, scene_p, t_global, th, W, H)
    else:
        _layout_photo_cutin(img, cfg, photo, citation, scene_p, t_global, th, W, H)

    # Composite corner animated AI narrator on any non-stage layout when requested
    if layout != "narrator-stage":
        _composite_narrator_overlay(img, merged_nar, t_scene, scene_p, eff_dur, voice_amp, th, W, H)

    # Draw animated layered annotations (`circle`, `arrow`, `callout`, `crossout`, `highlight`) on ANY layout!
    annotations = cfg.get("annotations") or scene_raw.get("annotations")
    if isinstance(annotations, (list, tuple)) and annotations:
        img = _draw_editorial_annotations(img, annotations, scene_p, th, W, H)

    # Kinetic zoom-punch pattern interrupt on hook-punch / twist-drop opening beat
    pacing = str(scene_raw.get("pacingMode") or cfg.get("pacingMode") or "").lower().strip()
    pi = str(scene_raw.get("patternInterrupt") or cfg.get("patternInterrupt") or "").lower().strip()
    if (pacing in ("hook-punch", "twist-drop") or pi == "zoom-punch") and t_scene < 0.34:
        punch_p = ease_out_cubic(clamp01(t_scene / 0.34))
        z = 1.0 + 0.065 * (1.0 - punch_p)
        if z > 1.003:
            inv = 1.0 / z
            x0 = (W - W * inv) * 0.5
            y0 = (H - H * inv) * 0.5
            img = img.transform((W, H), Image.Transform.AFFINE, (inv, 0.0, x0, 0.0, inv, y0), resample=Image.Resampling.BILINEAR)

    open_loop = str(cfg.get("openLoop") or scene_raw.get("openLoop") or "").strip()
    if open_loop:
        has_top_right_badge = bool(cfg.get("statBadge")) or layout in ("hero-hook", "hook-montage", "chapter-rehook", "full-broll-overlay")
        _draw_open_loop_pill(img, open_loop, scene_p, th, align_left=has_top_right_badge)

    cap_style = str(scene_raw.get("captionStyleId", "editorial-doc-clean") or "editorial-doc-clean")
    if cap_style != "none":
        img = draw_editorial_caption(img, scene_words, t_global, th)

    return img
