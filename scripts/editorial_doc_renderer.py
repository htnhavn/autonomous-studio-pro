#!/usr/bin/env python3
"""
@file editorial_doc_renderer.py
@description Generalized Multimedia Documentary & Visual Essay Renderer (`editorial-documentary`)
for Autonomous Studio Pro.

Topic-agnostic broadcast storytelling engine combining:
- Real hunted web & archival photos (Wikipedia / Openverse / Wikimedia Commons)
  with Ken Burns motion, editorial framing, and authentic source citations
- Free AI-generated custom illustrations (Pollinations Flux / Perchance / AI Horde)
- Live rotating 3D `.glb` / procedural 3D models (`model3d_renderer.py`) with
  3-point studio rim lighting and animated technical leader-line callouts
- Clean broadcast data charts, multi-year stacked graphs, timelines, causal
  flows, dual-evidence split-screens, and highlighter thesis cards
- 4 cohesive magazine/documentary themes (`obsidian`, `paper`, `navy`, `sepia`)

Pure deterministic function of (scene, assets, t_global, t_scene, scene_p, W, H).
"""

from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Themes & Typography (100% Vietnamese Unicode Safe)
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

_WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


@lru_cache(maxsize=128)
def doc_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    size = max(10, int(size))
    candidates = {
        "bold": [str(_WIN_FONTS / "segoeuib.ttf"), str(_WIN_FONTS / "arialbd.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
        "regular": [str(_WIN_FONTS / "segoeui.ttf"), str(_WIN_FONTS / "arial.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
        "serif": [str(_WIN_FONTS / "timesbd.ttf"), str(_WIN_FONTS / "times.ttf"), str(_WIN_FONTS / "segoeuib.ttf")],
        "mono": [str(_WIN_FONTS / "consolab.ttf"), str(_WIN_FONTS / "consola.ttf"), str(_WIN_FONTS / "segoeuib.ttf")],
    }
    for path in candidates.get(style, candidates["regular"]):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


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
# Cached Background & Image Helpers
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
        # Subtle editorial radial studio spotlight in upper center
        spot = np.exp(-((nx * 0.9) ** 2 + ((ny + 0.25) * 1.1) ** 2) * 1.4) * 18.0
        arr += spot[..., None]
        arr += rng.normal(0.0, 1.8, (H, W, 1)).astype(np.float32)
    else:
        arr += rng.normal(0.0, 2.2, (H, W, 1)).astype(np.float32)
        vig = np.clip((r2 - 0.8) * 9.0, 0.0, 12.0)[..., None]
        arr -= vig

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    # Ultra-subtle architectural grid lines (editorial feel)
    d = ImageDraw.Draw(img, "RGBA")
    grid_col = (255, 255, 255, 9) if th["dark"] else (35, 31, 32, 11)
    for gx in range(0, W, 80):
        d.line([(gx, 0), (gx, H)], fill=grid_col, width=1)
    for gy in range(0, H, 80):
        d.line([(0, gy), (W, gy)], fill=grid_col, width=1)
    return img


@lru_cache(maxsize=48)
def load_cached_image(path_str: str) -> Image.Image | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists() or not p.is_file():
        return None
    try:
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def ken_burns_crop(img: Image.Image, target_w: int, target_h: int, p: float, motion: str = "zoom-in", tone: str = "normal") -> Image.Image:
    im = img
    if tone == "sepia":
        g = np.asarray(im.convert("L"), dtype=np.float32)
        im = Image.fromarray(np.stack([np.clip(g * 1.05 + 14, 0, 255), np.clip(g * 0.95 + 6, 0, 255), np.clip(g * 0.80, 0, 255)], axis=2).astype(np.uint8))
    elif tone == "bw":
        im = im.convert("L").convert("RGB")

    motion = (motion or "zoom-in").lower()
    zoom = 1.0
    pan_x = pan_y = 0.0
    if motion == "zoom-in":
        zoom = 1.0 + 0.11 * p
    elif motion == "zoom-out":
        zoom = 1.11 - 0.11 * p
    elif motion == "pan-left":
        zoom = 1.10
        pan_x = 0.04 - 0.08 * p
    elif motion == "pan-right":
        zoom = 1.10
        pan_x = -0.04 + 0.08 * p
    elif motion == "pan-up":
        zoom = 1.10
        pan_y = 0.04 - 0.08 * p

    scale = max(target_w / im.width, target_h / im.height) * zoom
    nw, nh = max(target_w, int(im.width * scale)), max(target_h, int(im.height * scale))
    resized = im.resize((nw, nh), Image.BILINEAR)
    left = int(max(0, min(nw - target_w, (nw - target_w) * 0.5 + pan_x * nw)))
    top = int(max(0, min(nh - target_h, (nh - target_h) * 0.5 + pan_y * nh)))
    return resized.crop((left, top, left + target_w, top + target_h))


def _paste_framed_photo(
    canvas: Image.Image,
    photo: Image.Image | None,
    box: tuple[int, int, int, int],
    p: float,
    th: dict[str, Any],
    motion: str = "zoom-in",
    tone: str = "normal",
    citation: str = "",
) -> None:
    x0, y0, x1, y1 = box
    bw, bh = max(8, x1 - x0), max(8, y1 - y0)
    d = ImageDraw.Draw(canvas, "RGBA")
    # Soft drop shadow
    d.rounded_rectangle([x0 + 8, y0 + 10, x1 + 8, y1 + 10], radius=14, fill=(0, 0, 0, 85 if th["dark"] else 42))
    # Frame mat
    d.rounded_rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], radius=14, fill=th["card"], outline=th["border"], width=2)

    if photo is not None:
        cropped = ken_burns_crop(photo, bw, bh, p, motion=motion, tone=tone)
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=10, fill=255)
        canvas.paste(cropped, (x0, y0), mask)
    else:
        d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=th["card"], outline=th["border"], width=2)

    if citation:
        cf = fit_font(d, "regular", citation, bw - 20, 14, 11)
        tw = d.textlength(citation, font=cf)
        pill_x0 = x1 - tw - 22
        pill_y0 = y1 - 28
        d.rounded_rectangle([pill_x0, pill_y0, x1 - 6, y1 - 6], radius=6, fill=(10, 14, 22, 190))
        d.text((pill_x0 + 8, pill_y0 + 3), citation, font=cf, fill=(232, 238, 246, 240))


def _draw_top_header(canvas: Image.Image, eyebrow: str, title: str, p: float, th: dict[str, Any], W: int) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    ep = ease_out_cubic(sub_p(p, 0.0, 0.22))
    slide = int((1.0 - ep) * 16)
    y = 32 - slide
    if eyebrow:
        ef = doc_font("mono", 16)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([54, y, 54 + ew + 24, y + 28], radius=6, fill=(*th["accent"], 38), outline=(*th["accent"], 200), width=1)
        d.text((66, y + 5), eyebrow.upper(), font=ef, fill=th["accent"])
        y += 36
    if title:
        tf = fit_font(d, "bold", title, W - 120, 34, 20)
        d.text((54, y), title, font=tf, fill=(*th["text"], int(255 * ep)))
        # Crisp accent underline bar
        uw = min(220.0, d.textlength(title, font=tf)) * ep
        d.rectangle([54, y + tf.size + 8, 54 + uw, y + tf.size + 12], fill=th["accent"])


def _draw_stamp_badge(canvas: Image.Image, text: str, cx: float, cy: float, slam_p: float, color: tuple[int, int, int], angle: float = -10.0) -> None:
    if not text or slam_p <= 0.01:
        return
    t_in = clamp01(slam_p / 0.25)
    sc = 1.9 - 0.9 * ease_out_cubic(t_in)
    alpha = int(245 * clamp01(t_in * 1.4))
    f = doc_font("bold", 30)
    tw = ImageDraw.Draw(Image.new("RGBA", (8, 8))).textlength(text, font=f)
    sw, sh = int(tw + 40), int(f.size + 22)
    st = Image.new("RGBA", (sw + 12, sh + 12), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    sd.rounded_rectangle([6, 6, sw + 6, sh + 6], radius=8, fill=(14, 18, 26, int(alpha * 0.82)), outline=(*color, alpha), width=4)
    sd.text((26, 14), text, font=f, fill=(*color, alpha))
    st = st.resize((max(4, int(st.width * sc)), max(4, int(st.height * sc))), Image.BICUBIC)
    st = st.rotate(angle, expand=True, resample=Image.BICUBIC)
    canvas.paste(st, (int(cx - st.width * 0.5), int(cy - st.height * 0.5)), st)


# ---------------------------------------------------------------------------
# 8 Generalized Documentary Layouts
# ---------------------------------------------------------------------------

def _layout_hero_hook(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Full-bleed real photo or AI illustration with cinematic gradient scrim + bold title & chapter pill."""
    if photo is not None:
        bg = ken_burns_crop(photo, W, H, p, motion=str(cfg.get("kenBurns", "zoom-in")), tone=str(cfg.get("tone", "normal")))
        img.paste(bg, (0, 0))
        # Dark gradient scrim so editorial typography pops cleanly
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(H):
            frac = y / float(H)
            a = int(65 + 160 * (frac ** 1.4))
            sd.line([(0, y), (W, y)], fill=(10, 14, 22, a))
        img.paste(Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB"))

    d = ImageDraw.Draw(img, "RGBA")
    eyebrow = str(cfg.get("chapter", cfg.get("eyebrow", "")) or "").strip()
    title = str(cfg.get("title", "") or "").strip()
    subtitle = str(cfg.get("subtitle", "") or "").strip()
    stat_badge = str(cfg.get("statBadge", "") or "").strip()

    ep = ease_out_cubic(sub_p(p, 0.05, 0.25))
    slide = int((1.0 - ep) * 28)

    if eyebrow:
        ef = doc_font("mono", 18)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([68, H * 0.42 + slide, 68 + ew + 28, H * 0.42 + 34 + slide], radius=6, fill=(*th["accent"], 235))
        d.text((82, H * 0.42 + 6 + slide), eyebrow.upper(), font=ef, fill=(14, 18, 26, 255))

    if title:
        tf = fit_font(d, "bold", title, W * 0.78, 52, 26)
        lines = wrap_text(d, title, tf, W * 0.78, max_lines=3)
        y_cur = H * 0.49 + slide
        for ln in lines:
            d.text((70, y_cur + 3), ln, font=tf, fill=(0, 0, 0, 160))
            d.text((68, y_cur), ln, font=tf, fill=(252, 254, 255, int(255 * ep)))
            y_cur += tf.size * 1.18

    if subtitle:
        sp = ease_out_cubic(sub_p(p, 0.20, 0.28))
        sf = fit_font(d, "regular", subtitle, W * 0.76, 24, 15)
        d.text((68, H * 0.72 + int((1 - sp) * 14)), subtitle, font=sf, fill=(224, 232, 244, int(240 * sp)))

    if stat_badge:
        bp = ease_out_back(sub_p(p, 0.28, 0.25), 1.2)
        if bp > 0.1:
            bf = doc_font("bold", 28)
            bw = d.textlength(stat_badge, font=bf) + 40
            x0 = W - 64 - bw
            d.rounded_rectangle([x0, 44, W - 64, 102], radius=12, fill=(14, 18, 26, 215), outline=th["accent2"], width=2)
            d.text((x0 + 20, 56), stat_badge, font=bf, fill=th["accent2"])

    if citation:
        cf = doc_font("regular", 14)
        cw = d.textlength(citation, font=cf)
        d.rounded_rectangle([W - cw - 42, H - 40, W - 18, H - 14], radius=6, fill=(10, 14, 22, 180))
        d.text((W - cw - 32, H - 35), citation, font=cf, fill=(216, 224, 236, 230))


def _layout_photo_cutin(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Framed real archival/web photo on left + structured editorial fact cards on right."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    photo_side = str(cfg.get("photoSide", "left")).lower()
    if photo_side == "right":
        p_box = (int(W * 0.46), int(H * 0.20), int(W * 0.94), int(H * 0.80))
        t_x0, t_x1 = int(W * 0.05), int(W * 0.42)
    else:
        p_box = (int(W * 0.05), int(H * 0.20), int(W * 0.54), int(H * 0.80))
        t_x0, t_x1 = int(W * 0.58), int(W * 0.94)

    _paste_framed_photo(img, photo, p_box, p, th, motion=str(cfg.get("kenBurns", "zoom-in")), tone=str(cfg.get("tone", "normal")), citation=citation)

    d = ImageDraw.Draw(img, "RGBA")
    y_cur = int(H * 0.21)
    badge = str(cfg.get("badge", cfg.get("year", "")) or "").strip()
    if badge:
        bf = doc_font("mono", 20)
        bw = d.textlength(badge, font=bf) + 28
        d.rounded_rectangle([t_x0, y_cur, t_x0 + bw, y_cur + 38], radius=8, fill=th["accent"])
        d.text((t_x0 + 14, y_cur + 7), badge, font=bf, fill=(15, 19, 27) if th["dark"] else (255, 255, 255))
        y_cur += 52

    big_stat = str(cfg.get("stat", "") or "").strip()
    if big_stat:
        sp = ease_out_cubic(sub_p(p, 0.14, 0.26))
        sf = fit_font(d, "bold", big_stat, t_x1 - t_x0, 44, 24)
        d.text((t_x0, y_cur), big_stat, font=sf, fill=(*th["accent2"], int(255 * sp)))
        y_cur += sf.size + 18

    headline = str(cfg.get("headline", "") or "").strip()
    if headline:
        hf = fit_font(d, "bold", headline, t_x1 - t_x0, 26, 17)
        for ln in wrap_text(d, headline, hf, t_x1 - t_x0, max_lines=2):
            d.text((t_x0, y_cur), ln, font=hf, fill=th["text"])
            y_cur += hf.size + 6
        y_cur += 12

    bullets = list(cfg.get("bullets") or [])[:4]
    for idx, b_txt in enumerate(bullets):
        bp = ease_out_cubic(sub_p(p, 0.18 + idx * 0.13, 0.22))
        if bp <= 0.04:
            continue
        slide = int((1.0 - bp) * 18)
        bf = fit_font(d, "regular", str(b_txt), t_x1 - t_x0 - 34, 20, 14)
        lines = wrap_text(d, str(b_txt), bf, t_x1 - t_x0 - 34, max_lines=2)
        card_h = max(46, len(lines) * (bf.size + 6) + 20)
        d.rounded_rectangle([t_x0 + slide, y_cur, t_x1 + slide, y_cur + card_h], radius=10, fill=th["card"], outline=th["border"], width=1)
        d.rectangle([t_x0 + slide, y_cur + 8, t_x0 + slide + 5, y_cur + card_h - 8], fill=th["accent"])
        ly = y_cur + 10
        for ln in lines:
            d.text((t_x0 + 18 + slide, ly), ln, font=bf, fill=(*th["text"], int(255 * bp)))
            ly += bf.size + 5
        y_cur += card_h + 12

    stamp = str(cfg.get("stamp", "") or "").strip()
    if stamp:
        _draw_stamp_badge(img, stamp, (p_box[0] + p_box[2]) * 0.5, (p_box[1] + p_box[3]) * 0.5, sub_p(p, 0.50, 0.42), th["danger"])


def _layout_split_evidence(img: Image.Image, cfg: dict, photo_l: Image.Image | None, photo_r: Image.Image | None, cite_l: str, cite_r: str, p: float, th: dict, W: int, H: int) -> None:
    """50/50 side-by-side comparison of TWO real web photos / AI illustrations with stats & optional stamp."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    d = ImageDraw.Draw(img, "RGBA")
    div_p = ease_out_cubic(sub_p(p, 0.05, 0.25))
    d.line([(W * 0.5, H * 0.19), (W * 0.5, H * 0.19 + H * 0.65 * div_p)], fill=th["border"], width=2)

    left = cfg.get("left") or {}
    right = cfg.get("right") or {}
    specs = [
        (left, photo_l, cite_l, int(W * 0.05), int(W * 0.475), th["accent"]),
        (right, photo_r, cite_r, int(W * 0.525), int(W * 0.95), th["accent2"]),
    ]
    for idx, (scfg, ph, cite, x0, x1, def_col) in enumerate(specs):
        col = parse_color(scfg.get("color"), def_col)
        # Side header
        s_title = str(scfg.get("title", f"Phần {idx + 1}"))
        tf = fit_font(d, "bold", s_title, x1 - x0 - 20, 23, 15)
        d.rounded_rectangle([x0, int(H * 0.19), x1, int(H * 0.255)], radius=8, fill=(*col, 42), outline=col, width=2)
        d.text((x0 + 14, int(H * 0.205)), s_title, font=tf, fill=col if th["dark"] else th["text"])

        # Real Photo Panel
        p_box = (x0, int(H * 0.275), x1, int(H * 0.62))
        _paste_framed_photo(img, ph, p_box, p, th, motion="zoom-in" if idx == 0 else "pan-right", citation=cite)

        # Stat & Bullets below photo
        stat = str(scfg.get("stat", "") or "").strip()
        yy = int(H * 0.645)
        if stat:
            sf = fit_font(d, "bold", stat, x1 - x0, 28, 17)
            d.text((x0 + 4, yy), stat, font=sf, fill=col)
            yy += sf.size + 8
        for bi, b_txt in enumerate(list(scfg.get("bullets") or [])[:2]):
            bp = sub_p(p, 0.24 + idx * 0.12 + bi * 0.08, 0.20)
            if bp > 0.05:
                bf = fit_font(d, "regular", f"• {b_txt}", x1 - x0 - 8, 19, 13)
                d.text((x0 + 4, yy + bi * 26), f"• {b_txt}", font=bf, fill=(*th["text"], int(255 * bp)))

        stamp = str(scfg.get("stamp", "") or "").strip()
        if stamp:
            _draw_stamp_badge(img, stamp, (x0 + x1) * 0.5, int(H * 0.44), sub_p(p, 0.50 + idx * 0.08, 0.40), th["danger"])


def _layout_model3d_showcase(img: Image.Image, cfg: dict, model_ref: str, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Live rotating REAL 3D `.glb` / procedural 3D model with 3-point rim lighting + animated spec callouts."""
    _draw_top_header(img, str(cfg.get("eyebrow", "MÔ HÌNH 3D KỸ THUẬT")), str(cfg.get("title", "")), p, th, W)

    from model3d_renderer import render_3d_turntable_rgba

    yaw_start = float(cfg.get("yawStartDeg", -25.0))
    yaw_span = float(cfg.get("turntableDeg", 78.0))
    pitch = float(cfg.get("tiltDeg", 18.0))
    yaw = yaw_start + yaw_span * p

    render_w, render_h = int(W * 0.48), int(H * 0.64)
    sp_3d = render_3d_turntable_rgba(model_ref, width=render_w, height=render_h, yaw_deg=yaw, pitch_deg=pitch, accent_rgb=th["accent"])

    # Subtle tech halo behind the 3D object
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = int(W * 0.30), int(H * 0.53)
    for rad, alpha in [(190, 22), (140, 34), (92, 48)]:
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(*th["accent"], alpha), width=2)

    img.paste(sp_3d, (cx - render_w // 2, cy - render_h // 2), sp_3d)

    # Right-side animated engineering callout cards with leader lines pointing to the 3D model!
    callouts = list(cfg.get("callouts") or [
        {"label": "Độ chính xác", "value": "Cấp nanomet"},
        {"label": "Cấu trúc", "value": "Hệ thống quang học đa tầng"},
    ])[:4]

    rx0, rx1 = int(W * 0.58), int(W * 0.94)
    start_y = int(H * 0.24)
    step_y = min(116, int((H * 0.58) / max(1, len(callouts))))

    for i, c in enumerate(callouts):
        cp = ease_out_cubic(sub_p(p, 0.12 + i * 0.14, 0.24))
        if cp <= 0.05:
            continue
        yy = start_y + i * step_y
        # Animated leader line from 3D model to spec card
        anchor_x = cx + 115
        anchor_y = cy - 75 + i * 52
        mid_x = int(anchor_x + (rx0 - anchor_x) * cp)
        d.line([(anchor_x, anchor_y), (mid_x, yy + 30)], fill=(*th["accent"], int(200 * cp)), width=2)
        d.ellipse([anchor_x - 5, anchor_y - 5, anchor_x + 5, anchor_y + 5], fill=th["accent"])

        # Spec card
        d.rounded_rectangle([rx0, yy, rx1, yy + 84], radius=10, fill=th["card"], outline=th["border"], width=2)
        d.rectangle([rx0, yy + 10, rx0 + 5, yy + 74], fill=th["accent2"] if i % 2 else th["accent"])
        lbl = str(c.get("label", ""))
        val = str(c.get("value", ""))
        lf = doc_font("mono", 15)
        vf = fit_font(d, "bold", val, rx1 - rx0 - 30, 23, 14)
        d.text((rx0 + 18, yy + 12), lbl.upper(), font=lf, fill=th["muted"])
        d.text((rx0 + 18, yy + 38), val, font=vf, fill=th["text"])

    if citation:
        cf = doc_font("mono", 14)
        d.text((54, H - 94), citation, font=cf, fill=th["muted"])


def _layout_data_chart(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Broadcast data chart: 'bar', 'stacked', or 'kpi-cards' with optional inset real photo."""
    _draw_top_header(img, str(cfg.get("eyebrow", "DỮ LIỆU & QUY MÔ")), str(cfg.get("title", "")), p, th, W)
    d = ImageDraw.Draw(img, "RGBA")
    chart_type = str(cfg.get("chartType", "bar")).lower()

    if chart_type == "kpi-cards":
        cards = list(cfg.get("cards") or [])[:4]
        n = max(1, len(cards))
        gap = 24
        cw = int((W - 108 - gap * (n - 1)) / n)
        y0, y1 = int(H * 0.28), int(H * 0.72)
        for i, c in enumerate(cards):
            cp = ease_out_back(sub_p(p, 0.08 + i * 0.14, 0.25), 1.15)
            if cp <= 0.05:
                continue
            x0 = 54 + i * (cw + gap)
            col = parse_color(c.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
            d.rounded_rectangle([x0, y0, x0 + cw, y1], radius=14, fill=th["card"], outline=col, width=2)
            d.rectangle([x0 + 16, y0 + 16, x0 + cw - 16, y0 + 22], fill=col)
            val = str(c.get("value", ""))
            lbl = str(c.get("label", ""))
            sub = str(c.get("sublabel", ""))
            vf = fit_font(d, "bold", val, cw - 32, 46, 22)
            vtw = d.textlength(val, font=vf)
            d.text((x0 + (cw - vtw) * 0.5, y0 + 68), val, font=vf, fill=col)
            lf = fit_font(d, "bold", lbl, cw - 28, 22, 14)
            for li, ln in enumerate(wrap_text(d, lbl, lf, cw - 28, 2)):
                ltw = d.textlength(ln, font=lf)
                d.text((x0 + (cw - ltw) * 0.5, y0 + 150 + li * 28), ln, font=lf, fill=th["text"])
            if sub:
                sf = fit_font(d, "regular", sub, cw - 28, 16, 12)
                stw = d.textlength(sub, font=sf)
                d.text((x0 + (cw - stw) * 0.5, y1 - 44), sub, font=sf, fill=th["muted"])
        return

    # Optional inset real photo on right side when provided
    has_photo = photo is not None and chart_type != "stacked"
    x0 = int(W * 0.07)
    x1 = int(W * (0.58 if has_photo else 0.72 if chart_type == "stacked" else 0.92))
    base_y = int(H * 0.77)
    top_y = int(H * 0.26)
    ch = base_y - top_y
    d.line([(x0, base_y), (x1, base_y)], fill=th["border"], width=3)

    if chart_type == "stacked":
        series = list(cfg.get("series") or [])[:5]
        cols = list(cfg.get("columns") or [])[:6]
        max_s = max((sum(float(v or 0) for v in (c.get("values") or [])) for c in cols), default=100.0)
        step = (x1 - x0) / max(1, len(cols))
        bw = min(90.0, step * 0.62)
        for ci, c in enumerate(cols):
            xc = x0 + step * (ci + 0.5)
            cur_y = float(base_y)
            for si, raw_v in enumerate(list(c.get("values") or [])[:len(series)]):
                v = float(raw_v or 0)
                if v <= 0:
                    continue
                sp = ease_out_cubic(sub_p(p, 0.08 + si * 0.12 + ci * 0.05, 0.24))
                sh = (v / max(1.0, max_s)) * ch * sp
                if sh >= 2:
                    scol = parse_color(series[si].get("color"), th["accent"])
                    d.rounded_rectangle([xc - bw * 0.5, cur_y - sh, xc + bw * 0.5, cur_y], radius=4, fill=scol, outline=th["bg"], width=2)
                    cur_y -= sh
            lbl = str(c.get("label", ""))
            lf = fit_font(d, "bold", lbl, step - 6, 18, 12)
            d.text((xc - d.textlength(lbl, font=lf) * 0.5, base_y + 12), lbl, font=lf, fill=th["text"])
        # Legend on right
        lx = x1 + 36
        for si, s in enumerate(series):
            yy = top_y + 30 + si * 48
            scol = parse_color(s.get("color"), th["accent"])
            d.rounded_rectangle([lx, yy, lx + 24, yy + 24], radius=5, fill=scol)
            sf = fit_font(d, "regular", str(s.get("name", "")), W - lx - 48, 20, 13)
            d.text((lx + 34, yy + 1), str(s.get("name", "")), font=sf, fill=th["text"])
        return

    # Standard comparative bar chart
    bars = list(cfg.get("bars") or [])[:5]
    max_v = max((float(b["value"]) if b.get("value") is not None else 0.0 for b in bars), default=100.0)
    max_v = max(1.0, max_v)
    step = (x1 - x0) / max(1, len(bars))
    bw = min(124.0, step * 0.58)
    for i, b in enumerate(bars):
        xc = x0 + step * (i + 0.5)
        val = float(b["value"]) if b.get("value") is not None else 0.0
        gp = ease_out_cubic(sub_p(p, 0.08 + i * 0.11, 0.30))
        bh = (val / max_v) * ch * gp
        col = parse_color(b.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
        if bh > 4:
            d.rounded_rectangle([xc - bw * 0.5, base_y - bh, xc + bw * 0.5, base_y], radius=8, fill=col)
        vt = str(b.get("valueLabel", ""))
        if vt and gp > 0.55:
            vf = fit_font(d, "bold", vt, step + 20, 22, 13)
            d.text((xc - d.textlength(vt, font=vf) * 0.5, base_y - max(bh, 4) - vf.size - 8), vt, font=vf, fill=col if th["dark"] else th["text"])
        lbl = str(b.get("label", ""))
        lf = fit_font(d, "bold", lbl, step - 8, 19, 12)
        d.text((xc - d.textlength(lbl, font=lf) * 0.5, base_y + 12), lbl, font=lf, fill=th["text"])

    if has_photo:
        _paste_framed_photo(img, photo, (int(W * 0.62), int(H * 0.24), int(W * 0.94), int(H * 0.76)), p, th, citation=citation)


def _layout_story_flow(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Chronological timeline OR causal step-by-step chain with animated draw-on arrows."""
    _draw_top_header(img, str(cfg.get("eyebrow", "")), str(cfg.get("title", "")), p, th, W)
    d = ImageDraw.Draw(img, "RGBA")
    steps = list(cfg.get("steps") or cfg.get("milestones") or [])[:5]
    n = max(1, len(steps))
    x_s, x_e = W * 0.08, W * 0.92
    y_mid = H * 0.48

    # Connecting line / timeline rail
    rail_p = ease_out_cubic(sub_p(p, 0.05, 0.55))
    d.line([(x_s, y_mid), (x_s + (x_e - x_s) * rail_p, y_mid)], fill=th["accent"], width=4)

    card_w = min(230.0, (x_e - x_s) / n - 18)
    for i, st in enumerate(steps):
        frac = 0.5 if n == 1 else i / (n - 1)
        cx = x_s + frac * (x_e - x_s)
        sp = ease_out_back(sub_p(p, 0.10 + i * 0.14, 0.22), 1.2)
        if sp <= 0.05:
            continue
        col = parse_color(st.get("color"), th["accent"] if i % 2 == 0 else th["accent2"])
        d.ellipse([cx - 11, y_mid - 11, cx + 11, y_mid + 11], fill=col, outline=th["bg"], width=3)

        tag = str(st.get("year") or st.get("tag") or f"0{i + 1}")
        tf = doc_font("mono", 18)
        tw = d.textlength(tag, font=tf)
        d.rounded_rectangle([cx - tw * 0.5 - 14, y_mid - 64, cx + tw * 0.5 + 14, y_mid - 28], radius=8, fill=col)
        d.text((cx - tw * 0.5, y_mid - 57), tag, font=tf, fill=(14, 18, 26) if th["dark"] else (255, 255, 255))

        lbl = str(st.get("label", ""))
        sub = str(st.get("detail", ""))
        d.rounded_rectangle([cx - card_w * 0.5, y_mid + 24, cx + card_w * 0.5, y_mid + 132], radius=10, fill=th["card"], outline=th["border"], width=2)
        lf = fit_font(d, "bold", lbl, card_w - 20, 19, 13)
        yy = y_mid + 34
        for ln in wrap_text(d, lbl, lf, card_w - 20, 2):
            d.text((cx - d.textlength(ln, font=lf) * 0.5, yy), ln, font=lf, fill=th["text"])
            yy += lf.size + 4
        if sub:
            sf = fit_font(d, "regular", sub, card_w - 20, 15, 11)
            for ln in wrap_text(d, sub, sf, card_w - 20, 2):
                d.text((cx - d.textlength(ln, font=sf) * 0.5, yy + 4), ln, font=sf, fill=th["muted"])
                yy += sf.size + 3

    takeaway = str(cfg.get("takeaway", "") or "").strip()
    if takeaway:
        tp = ease_out_cubic(sub_p(p, 0.58, 0.25))
        if tp > 0.05:
            tf = fit_font(d, "bold", takeaway, W * 0.78, 24, 15)
            tw = d.textlength(takeaway, font=tf)
            d.rounded_rectangle([(W - tw) * 0.5 - 24, H * 0.77, (W + tw) * 0.5 + 24, H * 0.84], radius=10, fill=(*th["accent2"], 38), outline=th["accent2"], width=2)
            d.text(((W - tw) * 0.5, H * 0.785), takeaway, font=tf, fill=th["accent2"] if th["dark"] else th["text"])


def _layout_quote_thesis(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Editorial quote / philosophical takeaway over soft blurred photo or magazine paper with highlighter sweep."""
    if photo is not None:
        bg = ken_burns_crop(photo, W, H, p, motion="zoom-out").filter(ImageFilter.GaussianBlur(10))
        overlay = Image.new("RGB", (W, H), th["bg"])
        img.paste(Image.blend(bg, overlay, 0.72), (0, 0))

    d = ImageDraw.Draw(img, "RGBA")
    eyebrow = str(cfg.get("eyebrow", "BÀI HỌC CỐT LÕI") or "").strip()
    quote = str(cfg.get("quote", cfg.get("title", "")) or "").strip()
    highlight = str(cfg.get("highlightWord", "") or "").strip()
    attrib = str(cfg.get("attribution", "") or "").strip()

    if eyebrow:
        ef = doc_font("mono", 18)
        ew = d.textlength(eyebrow.upper(), font=ef)
        d.rounded_rectangle([(W - ew) * 0.5 - 18, H * 0.17, (W + ew) * 0.5 + 18, H * 0.17 + 34], radius=8, fill=th["accent"])
        d.text(((W - ew) * 0.5, H * 0.17 + 6), eyebrow.upper(), font=ef, fill=(14, 18, 26) if th["dark"] else (255, 255, 255))

    # Crisp centered card
    bx0, by0, bx1, by1 = int(W * 0.11), int(H * 0.27), int(W * 0.89), int(H * 0.72)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=16, fill=(*th["card"], 235), outline=th["border"], width=2)
    d.rectangle([bx0 + 36, by0, bx0 + 120, by0 + 5], fill=th["accent2"])

    qf = fit_font(d, "serif", quote, (bx1 - bx0) * 1.9, 38, 22)
    lines = wrap_text(d, quote, qf, bx1 - bx0 - 96, max_lines=4)
    lh = qf.size * 1.42
    yc = (by0 + by1) * 0.5 - len(lines) * lh * 0.5
    sw = ease_out_cubic(sub_p(p, 0.22, 0.42))

    for li, ln in enumerate(lines):
        tw = d.textlength(ln, font=qf)
        xs = (W - tw) * 0.5
        if highlight and highlight.lower() in ln.lower():
            idx = ln.lower().find(highlight.lower())
            pre = d.textlength(ln[:idx], font=qf)
            sub_w = d.textlength(ln[idx:idx + len(highlight)], font=qf)
            d.rounded_rectangle([xs + pre - 6, yc + 2, xs + pre + sub_w * sw + 6, yc + qf.size + 6], radius=6, fill=(*th["accent2"], 105 if th["dark"] else 135))
        elif not highlight and li == len(lines) - 1:
            d.rounded_rectangle([xs - 6, yc + 2, xs + tw * sw + 6, yc + qf.size + 6], radius=6, fill=(*th["accent"], 90))
        d.text((xs, yc), ln, font=qf, fill=th["text"])
        yc += lh

    if attrib:
        af = doc_font("regular", 20)
        atw = d.textlength(f"— {attrib}", font=af)
        d.text((bx1 - 44 - atw, by1 - 46), f"— {attrib}", font=af, fill=th["muted"])


def _layout_full_broll_overlay(img: Image.Image, cfg: dict, photo: Image.Image | None, citation: str, p: float, th: dict, W: int, H: int) -> None:
    """Full-bleed real web photo / AI scene with sleek animated lower-third & corner metric badge."""
    if photo is not None:
        bg = ken_burns_crop(photo, W, H, p, motion=str(cfg.get("kenBurns", "pan-right")), tone=str(cfg.get("tone", "normal")))
        img.paste(bg, (0, 0))
        # Subtle bottom gradient for lower-third & caption clarity
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for gy in range(int(H * 0.36)):
            a = int(195 * (gy / (H * 0.36)))
            sd.line([(0, H - int(H * 0.36) + gy), (W, H - int(H * 0.36) + gy)], fill=(8, 12, 20, a))
        img.paste(Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB"))

    d = ImageDraw.Draw(img, "RGBA")
    lp = ease_out_cubic(sub_p(p, 0.08, 0.25))
    slide = int((1.0 - lp) * 40)

    lt_title = str(cfg.get("title", "") or "").strip()
    lt_sub = str(cfg.get("subtitle", "") or "").strip()
    if lt_title:
        tf = fit_font(d, "bold", lt_title, W * 0.56, 28, 16)
        sf = fit_font(d, "regular", lt_sub, W * 0.56, 18, 13) if lt_sub else None
        bw = max(d.textlength(lt_title, font=tf), d.textlength(lt_sub, font=sf) if sf else 0) + 52
        bh = 86 if lt_sub else 56
        x0 = 48 - slide
        y0 = H - 178
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=10, fill=(14, 18, 27, int(225 * lp)), outline=(*th["accent"], 160), width=1)
        d.rectangle([x0, y0, x0 + 6, y0 + bh], fill=th["accent"])
        d.text((x0 + 22, y0 + 12), lt_title, font=tf, fill=(248, 250, 252, int(255 * lp)))
        if lt_sub and sf:
            d.text((x0 + 22, y0 + 48), lt_sub, font=sf, fill=(186, 200, 220, int(240 * lp)))

    stat_badge = str(cfg.get("statBadge", "") or "").strip()
    if stat_badge:
        bf = doc_font("bold", 26)
        bw = d.textlength(stat_badge, font=bf) + 38
        d.rounded_rectangle([W - 48 - bw, 36, W - 48, 90], radius=10, fill=(14, 18, 27, 215), outline=th["accent2"], width=2)
        d.text((W - 48 - bw + 19, 47), stat_badge, font=bf, fill=th["accent2"])

    if citation:
        cf = doc_font("regular", 14)
        cw = d.textlength(citation, font=cf)
        d.rounded_rectangle([W - cw - 36, H - 40, W - 16, H - 14], radius=6, fill=(10, 14, 22, 185))
        d.text((W - cw - 26, H - 35), citation, font=cf, fill=(218, 226, 238, 235))


def draw_editorial_caption(img: Image.Image, words: Sequence[Any], t: float, th: dict[str, Any]) -> Image.Image:
    if not words:
        return img
    visible = [w for w in words if w.start_sec <= t + 0.02]
    if not visible:
        return img
    chunk_size = 9
    active_idx = len(visible) - 1
    chunk_start = (active_idx // chunk_size) * chunk_size
    chunk = words[chunk_start:min(len(words), chunk_start + chunk_size)]
    line_text = " ".join(w.word for w in chunk)

    W, H = img.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    font = fit_font(d, "regular", line_text, W * 0.80, max(19, int(H * 0.032)), 14)
    tw = d.textlength(line_text, font=font)
    px, py = 22, 9
    bw, bh = tw + px * 2, font.size + py * 2
    x0 = (W - bw) * 0.5
    y0 = H * 0.935 - bh * 0.5
    pill_bg = (12, 16, 24, 215) if th["dark"] else (252, 249, 242, 226)
    pill_bd = (*th["border"], 140)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=12, fill=pill_bg, outline=pill_bd, width=1)

    xc = x0 + px
    for wi, w in enumerate(chunk):
        is_cur = (chunk_start + wi) == active_idx
        col = (*th["accent2"], 255) if (is_cur and th["dark"]) else ((*th["accent"], 255) if is_cur else (*th["text"], 238))
        wf = doc_font("bold", font.size) if is_cur else font
        d.text((xc, y0 + py - 2), w.word, font=wf, fill=col)
        xc += d.textlength(w.word + " ", font=wf)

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
) -> Image.Image:
    cfg = dict(scene_raw.get("docScene") or {})
    layout = str(cfg.get("layout", "photo-cutin") or "photo-cutin").lower().strip()
    theme_name = str(cfg.get("theme", "obsidian") or "obsidian").lower().strip()
    th = THEMES.get(theme_name, THEMES["obsidian"])

    img = get_theme_bg(W, H, theme_name).copy()

    # Load resolved primary asset (supports both top-level `scene.asset` and `docScene.asset`!)
    asset = scene_raw.get("asset") or cfg.get("asset") or {}
    photo = load_cached_image(str(asset.get("path") or "")) if asset.get("source") != "3d-model" else None
    citation = str(asset.get("citation") or cfg.get("citation") or "")

    if layout == "hero-hook":
        _layout_hero_hook(img, cfg, photo, citation, scene_p, th, W, H)
    elif layout == "photo-cutin":
        _layout_photo_cutin(img, cfg, photo, citation, scene_p, th, W, H)
    elif layout == "split-evidence":
        left_a = (cfg.get("left") or {}).get("asset") or {}
        right_a = (cfg.get("right") or {}).get("asset") or {}
        ph_l = load_cached_image(str(left_a.get("path") or "")) or photo
        ph_r = load_cached_image(str(right_a.get("path") or ""))
        _layout_split_evidence(
            img, cfg, ph_l, ph_r,
            str(left_a.get("citation") or ""), str(right_a.get("citation") or ""),
            scene_p, th, W, H,
        )
    elif layout == "model3d-showcase":
        model_ref = str(asset.get("path") or cfg.get("modelPath") or "procedural:wafer")
        _layout_model3d_showcase(img, cfg, model_ref, citation, scene_p, th, W, H)
    elif layout == "data-chart":
        _layout_data_chart(img, cfg, photo, citation, scene_p, th, W, H)
    elif layout == "story-flow":
        _layout_story_flow(img, cfg, photo, citation, scene_p, th, W, H)
    elif layout == "quote-thesis":
        _layout_quote_thesis(img, cfg, photo, citation, scene_p, th, W, H)
    elif layout == "full-broll-overlay":
        _layout_full_broll_overlay(img, cfg, photo, citation, scene_p, th, W, H)
    else:
        _layout_photo_cutin(img, cfg, photo, citation, scene_p, th, W, H)

    cap_style = str(scene_raw.get("captionStyleId", "editorial-doc-clean") or "editorial-doc-clean")
    if cap_style != "none":
        img = draw_editorial_caption(img, scene_words, t_global, th)

    return img
