#!/usr/bin/env python3
"""
@file sketch_essay_renderer.py
@description High-craft programmatic renderer for the `sketch-economics-essay`
genre kit in Autonomous Studio Pro.

Reverse-engineered from hand-drawn Vietnamese economics explainer essays:
- Warm sketchpad paper canvas (#F4EFE0) with subtle grain & cool slate mood shifts
- Deterministic wobbly hand-drawn ink outlines (#231F20) with authentic 6fps line boil
- 2x supersampled chibi narrator & companion character rig (yellow hoodie mascot,
  friend, landlord, vendor, economist, cheering crowd) with blinking, speech sync,
  gestures, and speech bubbles
- 10 reusable declarative visual scene templates:
    1. title-card
    2. monopoly-board
    3. causal-diagram
    4. bar-compare
    5. stacked-bar
    6. split-compare
    7. archival-card (single & 3-card triad)
    8. timeline-flow
    9. trap-dilemma (receipt-squeeze, bear-traps, auction-phone, balance-scale)
   10. quote-highlight (highlighter sweep & historical word-fade)

Pure function of (scene, t_global, t_scene, scene_p, W, H) — zero hardcoding of
any specific topic, fully driven by DirectorBrief JSON.
"""

from __future__ import annotations

import hashlib
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Color Palettes (Exact Editorial Sketchpad Tokens)
# ---------------------------------------------------------------------------

INK = (35, 31, 32)             # #231F20 rich charcoal ink
INK_SOFT = (78, 72, 68)        # #4E4844 secondary ink
PAPER_CARD = (252, 249, 240)   # #FCF9F0 crisp cream card
WHITE = (255, 255, 255)
SHADOW_RGBA = (35, 31, 32, 36)

MOOD_BACKGROUNDS: dict[str, tuple[int, int, int]] = {
    "cream": (244, 239, 224),     # #F4EFE0 warm artisan paper
    "slate": (227, 234, 242),     # #E3EAF2 institutional/systemic blue-grey
    "vintage": (237, 229, 210),   # #EDE5D2 historical archival paper
    "mint": (233, 243, 236),      # #E9F3EC calm resolution paper
    "blush": (246, 233, 230),     # #F6E9E6 subtle tension paper
}

NAMED_COLORS: dict[str, tuple[int, int, int]] = {
    "green": (82, 183, 101),      # #52B765 profit / salary
    "red": (224, 82, 77),         # #E0524D rent / loss / stamp
    "orange": (232, 146, 66),     # #E89242 fixed fee / warning
    "yellow": (240, 198, 70),     # #F0C646 payment / highlight / hoodie
    "grey": (210, 207, 199),      # #D2CFC7 free / baseline
    "gray": (210, 207, 199),
    "blue": (75, 156, 211),       # #4B9CD3 tech / platform
    "purple": (155, 107, 214),    # #9B6BD6 premium / leverage
    "teal": (64, 175, 165),       # #40AFA5
    "brown": (156, 114, 78),      # #9C724E
    "pink": (232, 134, 162),      # #E886A2
    "cream": (252, 249, 240),
}


def parse_color(val: Any, default: tuple[int, int, int] = (82, 183, 101)) -> tuple[int, int, int]:
    if isinstance(val, (tuple, list)) and len(val) >= 3:
        return (int(val[0]), int(val[1]), int(val[2]))
    if not isinstance(val, str) or not val.strip():
        return default
    s = val.strip().lower()
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    s = s.lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            return default
    return default


# ---------------------------------------------------------------------------
# Vietnamese-Safe Font Loader (Cached)
# ---------------------------------------------------------------------------

_WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


@lru_cache(maxsize=128)
def sketch_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    size = max(10, int(size))
    candidates_map = {
        "regular": [
            str(_WIN_FONTS / "segoeui.ttf"),
            str(_WIN_FONTS / "calibri.ttf"),
            str(_WIN_FONTS / "candara.ttf"),
            str(_WIN_FONTS / "tahoma.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ],
        "bold": [
            str(_WIN_FONTS / "segoeuib.ttf"),
            str(_WIN_FONTS / "calibrib.ttf"),
            str(_WIN_FONTS / "candarab.ttf"),
            str(_WIN_FONTS / "tahomabd.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
        "serif": [
            str(_WIN_FONTS / "timesbd.ttf"),
            str(_WIN_FONTS / "times.ttf"),
            str(_WIN_FONTS / "segoeuib.ttf"),
            str(_WIN_FONTS / "tahoma.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ],
        "mono": [
            str(_WIN_FONTS / "consolab.ttf"),
            str(_WIN_FONTS / "consola.ttf"),
            str(_WIN_FONTS / "segoeuib.ttf"),
        ],
    }
    for path in candidates_map.get(style, candidates_map["regular"]):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)  # type: ignore[call-arg]
    except TypeError:
        return ImageFont.load_default()


def fit_text_font(draw: ImageDraw.ImageDraw, style: str, text: str, max_w: float, start_size: int, min_size: int = 12) -> ImageFont.FreeTypeFont:
    sz = max(min_size, int(start_size))
    while sz > min_size:
        f = sketch_font(style, sz)
        if draw.textlength(text, font=f) <= max_w:
            return f
        sz -= 2
    return sketch_font(style, min_size)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float, max_lines: int = 4) -> list[str]:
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
        rem_idx = sum(len(l.split()) for l in lines)
        rest = " ".join(words[rem_idx:])
        if draw.textlength(rest, font=font) > max_w and len(lines) == max_lines - 1:
            while len(rest) > 4 and draw.textlength(rest + "…", font=font) > max_w:
                rest = rest[:-1]
            rest = rest.rstrip() + "…"
        lines.append(rest)
    return lines[:max_lines]


# ---------------------------------------------------------------------------
# Easing & Deterministic Hashing
# ---------------------------------------------------------------------------

def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float, overshoot: float = 1.45) -> float:
    x = clamp01(x)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def ease_in_out_quad(x: float) -> float:
    x = clamp01(x)
    return 2 * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 2) / 2


def sub_progress(p: float, start: float, span: float) -> float:
    if span <= 1e-6:
        return 1.0 if p >= start else 0.0
    return clamp01((p - start) / span)


def _hash_f(seed: int, idx: int) -> float:
    """Fast deterministic pseudo-random float in [-1.0, 1.0]."""
    n = (seed * 374761393 + idx * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n / 2147483647.5) - 1.0


def str_seed(s: str) -> int:
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16)


# ---------------------------------------------------------------------------
# Cached Paper Texture Canvas
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def get_paper_canvas(W: int, H: int, mood: str) -> Image.Image:
    base_rgb = MOOD_BACKGROUNDS.get(mood, MOOD_BACKGROUNDS["cream"])
    rng = np.random.default_rng(42 + str_seed(mood) % 997)
    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[..., 0] = base_rgb[0]
    arr[..., 1] = base_rgb[1]
    arr[..., 2] = base_rgb[2]

    # Subtle paper fiber grain (very light so canvas stays ultra-clean)
    grain = rng.normal(0.0, 2.2, (H, W, 1)).astype(np.float32)
    # Very gentle radial warmth vignette at extreme corners
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / W - 0.5) * 2.0
    ny = (yy / H - 0.5) * 2.0
    dist2 = nx * nx + ny * ny
    vig = np.clip((dist2 - 0.85) * 7.5, 0.0, 10.0)[..., None]

    arr = np.clip(arr + grain - vig, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


# ---------------------------------------------------------------------------
# Hand-Drawn Wobbly Ink Primitive Engine
# ---------------------------------------------------------------------------

class SketchDraw:
    """Wraps ImageDraw with authentic organic hand-drawn wobbly ink lines & boxes."""

    def __init__(self, img: Image.Image, boil_step: int = 0):
        self.img = img
        self.draw = ImageDraw.Draw(img, "RGBA")
        self.boil = boil_step

    def line(
        self,
        p0: tuple[float, float],
        p1: tuple[float, float],
        color: tuple[int, ...] = INK,
        width: int = 3,
        seed: int = 1,
        amp: float = 1.5,
        progress: float = 1.0,
        dashed: bool = False,
    ) -> None:
        progress = clamp01(progress)
        if progress <= 0.005:
            return
        x0, y0 = p0
        x1, y1 = p1
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist < 1.0:
            return
        nx, ny = -dy / dist, dx / dist
        steps = max(2, int(dist / 24.0))
        pts: list[tuple[float, float]] = []
        s_eff = seed + self.boil * 17
        for i in range(steps + 1):
            u = i / steps
            if u > progress:
                # interpolate exact endpoint
                u_end = progress
                off = _hash_f(s_eff, i) * amp * (1.0 - abs(2 * u_end - 1))
                pts.append((x0 + dx * u_end + nx * off, y0 + dy * u_end + ny * off))
                break
            edge_fade = 0.25 if (i == 0 or i == steps) else 1.0
            off = _hash_f(s_eff, i) * amp * edge_fade
            pts.append((x0 + dx * u + nx * off, y0 + dy * u + ny * off))

        if len(pts) < 2:
            return
        if dashed:
            for i in range(0, len(pts) - 1, 2):
                self.draw.line([pts[i], pts[i + 1]], fill=color, width=width)
        else:
            self.draw.line(pts, fill=color, width=width, joint="curve")

    def rect(
        self,
        box: tuple[float, float, float, float],
        fill: tuple[int, ...] | None = PAPER_CARD,
        outline: tuple[int, ...] | None = INK,
        width: int = 3,
        seed: int = 10,
        amp: float = 1.4,
        shadow: bool = False,
        overshoot: float = 2.0,
    ) -> None:
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        if shadow:
            self.draw.rectangle([x0 + 5, y0 + 6, x1 + 5, y1 + 6], fill=SHADOW_RGBA)
        if fill is not None:
            self.draw.rectangle([x0, y0, x1, y1], fill=fill)
        if outline is not None and width > 0:
            ov = overshoot
            self.line((x0 - ov, y0), (x1 + ov, y0), outline, width, seed + 1, amp)
            self.line((x1, y0 - ov), (x1, y1 + ov), outline, width, seed + 2, amp)
            self.line((x1 + ov, y1), (x0 - ov, y1), outline, width, seed + 3, amp)
            self.line((x0, y1 + ov), (x0, y0 - ov), outline, width, seed + 4, amp)

    def rounded_box(
        self,
        box: tuple[float, float, float, float],
        radius: int = 14,
        fill: tuple[int, ...] | None = PAPER_CARD,
        outline: tuple[int, ...] | None = INK,
        width: int = 3,
        shadow: bool = True,
    ) -> None:
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        if shadow:
            self.draw.rounded_rectangle([x0 + 4, y0 + 5, x1 + 4, y1 + 5], radius=radius, fill=SHADOW_RGBA)
        self.draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=width)

    def arrow(
        self,
        p0: tuple[float, float],
        p1: tuple[float, float],
        progress: float = 1.0,
        color: tuple[int, ...] = INK,
        width: int = 4,
        seed: int = 33,
        curve: float = 0.0,
        dashed: bool = False,
        head_size: float = 15.0,
    ) -> None:
        progress = clamp01(progress)
        if progress <= 0.01:
            return
        x0, y0 = p0
        x1, y1 = p1
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        dx, dy = x1 - x0, y1 - y0
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist
        cx, cy = mx + nx * curve, my + ny * curve

        n_seg = max(8, int(dist / 16.0))
        pts: list[tuple[float, float]] = []
        s_eff = seed + self.boil * 19
        for i in range(n_seg + 1):
            u = (i / n_seg) * progress
            bx = (1 - u) ** 2 * x0 + 2 * (1 - u) * u * cx + u ** 2 * x1
            by = (1 - u) ** 2 * y0 + 2 * (1 - u) * u * cy + u ** 2 * y1
            wob = _hash_f(s_eff, i) * 1.2
            pts.append((bx + nx * wob, by + ny * wob))

        if len(pts) >= 2:
            if dashed:
                for i in range(0, len(pts) - 1, 2):
                    self.draw.line([pts[i], pts[i + 1]], fill=color, width=width)
            else:
                self.draw.line(pts, fill=color, width=width, joint="curve")

        if progress > 0.72 and len(pts) >= 2:
            tip = pts[-1]
            prev = pts[-2]
            ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
            hs = head_size * clamp01((progress - 0.72) / 0.28)
            a1 = ang + math.radians(148)
            a2 = ang - math.radians(148)
            p_l = (tip[0] + math.cos(a1) * hs, tip[1] + math.sin(a1) * hs)
            p_r = (tip[0] + math.cos(a2) * hs, tip[1] + math.sin(a2) * hs)
            self.draw.line([p_l, tip, p_r], fill=color, width=width, joint="curve")

    def title_banner(
        self,
        text: str,
        W: int,
        y_center: float,
        scale_p: float = 1.0,
        fill: tuple[int, ...] = PAPER_CARD,
        text_color: tuple[int, ...] = INK,
        seed: int = 99,
        max_w_ratio: float = 0.74,
    ) -> tuple[float, float, float, float]:
        if not text:
            return (0, 0, 0, 0)
        sc = ease_out_back(scale_p, 1.15)
        if sc <= 0.05:
            return (0, 0, 0, 0)
        font = fit_text_font(self.draw, "bold", text, W * max_w_ratio - 48, int(34 * sc), 16)
        tw = self.draw.textlength(text, font=font)
        bw = min(W * max_w_ratio, max(220.0, tw + 64.0)) * min(1.0, sc)
        bh = max(46.0, font.size * 1.65) * min(1.0, sc)
        x0 = (W - bw) * 0.5
        y0 = y_center - bh * 0.5
        x1 = x0 + bw
        y1 = y0 + bh
        self.rect((x0, y0, x1, y1), fill=fill, outline=INK, width=3, seed=seed, shadow=True)
        if sc > 0.55:
            tx = (W - tw) * 0.5
            ty = y_center - font.size * 0.58
            self.draw.text((tx, ty), text, font=font, fill=text_color)
        return (x0, y0, x1, y1)

    def rubber_stamp(
        self,
        text: str,
        cx: float,
        cy: float,
        slam_p: float,
        color: tuple[int, int, int] = (212, 52, 48),
        angle_deg: float = -12.0,
    ) -> None:
        """Animated red rubber stamp slamming onto the canvas with overshoot."""
        if slam_p <= 0.001:
            return
        # Slam scale: drops from 2.2x down to 1.0x fast
        t_in = clamp01(slam_p / 0.25)
        scale = 2.1 - 1.1 * ease_out_cubic(t_in)
        alpha = int(245 * clamp01(t_in * 1.4))
        font = sketch_font("bold", 34)
        tmp_draw = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        tw = tmp_draw.textlength(text, font=font)
        pad_x, pad_y = 22, 12
        sw = int(tw + pad_x * 2)
        sh = int(font.size + pad_y * 2)
        stamp = Image.new("RGBA", (sw + 16, sh + 16), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        c_rgba = (*color, alpha)
        sd.rounded_rectangle([6, 6, sw + 10, sh + 10], radius=10, fill=(255, 250, 248, int(alpha * 0.78)), outline=c_rgba, width=5)
        sd.rounded_rectangle([12, 12, sw + 4, sh + 4], radius=7, outline=(*color, int(alpha * 0.65)), width=2)
        sd.text((8 + pad_x, 8 + pad_y - 3), text, font=font, fill=c_rgba)
        if abs(scale - 1.0) > 0.01:
            stamp = stamp.resize((max(4, int(stamp.width * scale)), max(4, int(stamp.height * scale))), Image.BICUBIC)
        stamp = stamp.rotate(angle_deg, expand=True, resample=Image.BICUBIC)
        px = int(cx - stamp.width * 0.5)
        py = int(cy - stamp.height * 0.5)
        self.img.paste(stamp, (px, py), stamp)


# ---------------------------------------------------------------------------
# 2x Supersampled Adorable Chibi Character Rig
# ---------------------------------------------------------------------------

CHIBI_ROLES: dict[str, dict[str, Any]] = {
    "narrator": {
        "hoodie": (240, 180, 60),     # signature warm yellow hoodie
        "shirt": (252, 250, 245),
        "pants": (58, 56, 64),
        "hair": (42, 37, 38),
        "skin": (253, 224, 198),
        "hat": None,
        "glasses": False,
    },
    "friend": {
        "hoodie": (182, 188, 196),    # grey t-shirt friend
        "shirt": (182, 188, 196),
        "pants": (74, 86, 118),
        "hair": (46, 40, 38),
        "skin": (252, 220, 194),
        "hat": None,
        "glasses": False,
    },
    "landlord": {
        "hoodie": (66, 74, 90),       # charcoal suit
        "shirt": (245, 245, 248),
        "pants": (48, 52, 62),
        "hair": (52, 48, 48),
        "skin": (248, 214, 188),
        "tie": (218, 66, 62),
        "hat": "tophat",
        "glasses": False,
    },
    "vendor": {
        "hoodie": (196, 152, 138),    # traditional earth/blouse tone
        "shirt": (244, 232, 220),
        "pants": (62, 54, 52),
        "hair": (44, 36, 34),
        "skin": (246, 212, 184),
        "hat": "nonla",
        "glasses": False,
    },
    "economist": {
        "hoodie": (132, 98, 72),      # tweed jacket
        "shirt": (246, 240, 228),
        "pants": (72, 62, 54),
        "hair": (118, 114, 112),
        "skin": (248, 218, 194),
        "hat": None,
        "glasses": True,
    },
}


def draw_chibi_character(
    canvas: Image.Image,
    cx: float,
    cy: float,
    size: float = 160.0,
    role: str = "narrator",
    expression: str = "happy",
    t: float = 0.0,
    enter_p: float = 1.0,
    flip: bool = False,
    talking: bool = False,
    speech_bubble: str = "",
) -> None:
    """Render an ultra-clean 2x supersampled chibi character directly onto canvas."""
    if role == "crowd":
        _draw_chibi_crowd(canvas, cx, cy, size, t, enter_p)
        return

    sc = ease_out_back(enter_p, 1.35)
    if sc <= 0.04:
        return

    cfg = CHIBI_ROLES.get(role, CHIBI_ROLES["narrator"])
    bob = math.sin(t * 2.8 + (cx * 0.01)) * (size * 0.018)
    eff_size = max(44.0, size * sc)

    # Render at 2x resolution for crisp comic line art
    S = 2
    box_w = int(eff_size * 1.5 * S)
    box_h = int(eff_size * 1.55 * S)
    sprite = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(sprite)

    ox = box_w * 0.5
    oy = box_h * 0.54
    u = (eff_size / 160.0) * S
    lw = max(3, int(3.4 * u))

    # Soft ground shadow
    d.ellipse([ox - 34 * u, oy + 62 * u, ox + 34 * u, oy + 76 * u], fill=(35, 31, 32, 34))

    # Legs & white sneakers
    for side in (-1, 1):
        lx = ox + side * 13 * u
        d.rounded_rectangle([lx - 9 * u, oy + 38 * u, lx + 9 * u, oy + 62 * u], radius=int(6 * u), fill=cfg["pants"], outline=INK, width=lw)
        d.ellipse([lx - 12 * u, oy + 55 * u, lx + 12 * u, oy + 69 * u], fill=WHITE, outline=INK, width=lw)

    # Torso (hoodie / jacket)
    body_top = oy + 8 * u
    body_bot = oy + 49 * u
    d.rounded_rectangle([ox - 26 * u, body_top, ox + 26 * u, body_bot], radius=int(14 * u), fill=cfg["hoodie"], outline=INK, width=lw)
    # Inner shirt V / center stripe
    d.rectangle([ox - 8 * u, body_top + 2 * u, ox + 8 * u, body_bot - 4 * u], fill=cfg["shirt"])
    d.line([(ox - 8 * u, body_top + 3 * u), (ox - 8 * u, body_bot - 4 * u)], fill=INK, width=max(2, int(2 * u)))
    d.line([(ox + 8 * u, body_top + 3 * u), (ox + 8 * u, body_bot - 4 * u)], fill=INK, width=max(2, int(2 * u)))
    # Kangaroo pocket on narrator hoodie
    if role == "narrator":
        d.rounded_rectangle([ox - 16 * u, oy + 32 * u, ox + 16 * u, oy + 46 * u], radius=int(5 * u), fill=cfg["hoodie"], outline=INK, width=max(2, int(2.2 * u)))
    elif cfg.get("tie"):
        d.polygon([(ox - 4 * u, body_top + 5 * u), (ox + 4 * u, body_top + 5 * u), (ox + 6 * u, oy + 36 * u), (ox, oy + 42 * u), (ox - 6 * u, oy + 36 * u)], fill=cfg["tie"], outline=INK)

    # Arms based on expression
    arm_wave = math.sin(t * 5.0) * 6 * u
    if expression == "point":
        # Left arm relaxed, right arm pointing outward
        d.rounded_rectangle([ox - 34 * u, oy + 14 * u, ox - 20 * u, oy + 40 * u], radius=int(7 * u), fill=cfg["hoodie"], outline=INK, width=lw)
        d.line([(ox + 22 * u, oy + 22 * u), (ox + 54 * u, oy + 8 * u + arm_wave * 0.4)], fill=INK, width=int(15 * u), joint="curve")
        d.line([(ox + 22 * u, oy + 22 * u), (ox + 52 * u, oy + 9 * u + arm_wave * 0.4)], fill=cfg["hoodie"], width=int(9 * u), joint="curve")
        d.ellipse([ox + 48 * u, oy + 1 * u + arm_wave * 0.4, ox + 62 * u, oy + 15 * u + arm_wave * 0.4], fill=cfg["skin"], outline=INK, width=max(2, int(2.5 * u)))
    elif expression == "celebrate":
        for side in (-1, 1):
            d.line([(ox + side * 22 * u, oy + 22 * u), (ox + side * 44 * u, oy - 8 * u + arm_wave * side)], fill=INK, width=int(15 * u))
            d.line([(ox + side * 22 * u, oy + 22 * u), (ox + side * 43 * u, oy - 7 * u + arm_wave * side)], fill=cfg["hoodie"], width=int(9 * u))
            d.ellipse([ox + side * 43 * u - 7 * u, oy - 14 * u + arm_wave * side, ox + side * 43 * u + 7 * u, oy + arm_wave * side], fill=cfg["skin"], outline=INK, width=max(2, int(2.5 * u)))
    elif expression == "shocked":
        for side in (-1, 1):
            d.line([(ox + side * 23 * u, oy + 22 * u), (ox + side * 38 * u, oy - 12 * u)], fill=INK, width=int(14 * u))
            d.line([(ox + side * 23 * u, oy + 22 * u), (ox + side * 37 * u, oy - 11 * u)], fill=cfg["hoodie"], width=int(8 * u))
    elif expression == "think":
        # Left arm relaxed, right hand under chin
        d.rounded_rectangle([ox - 34 * u, oy + 14 * u, ox - 20 * u, oy + 40 * u], radius=int(7 * u), fill=cfg["hoodie"], outline=INK, width=lw)
        d.line([(ox + 22 * u, oy + 24 * u), (ox + 12 * u, oy + 10 * u)], fill=INK, width=int(13 * u))
        d.line([(ox + 22 * u, oy + 24 * u), (ox + 12 * u, oy + 10 * u)], fill=cfg["hoodie"], width=int(8 * u))
        d.ellipse([ox + 4 * u, oy + 4 * u, ox + 18 * u, oy + 18 * u], fill=cfg["skin"], outline=INK, width=max(2, int(2.4 * u)))
    else:
        for side in (-1, 1):
            ax0 = ox + (20 * u if side == 1 else -33 * u)
            ax1 = ox + (33 * u if side == 1 else -20 * u)
            d.rounded_rectangle([ax0, oy + 14 * u, ax1, oy + 41 * u], radius=int(7 * u), fill=cfg["hoodie"], outline=INK, width=lw)
            hx = ox + side * 26 * u
            d.ellipse([hx - 6 * u, oy + 36 * u, hx + 6 * u, oy + 48 * u], fill=cfg["skin"], outline=INK, width=max(2, int(2.2 * u)))

    # Big Cute Chibi Head
    hr = 46 * u
    hcx, hcy = ox, oy - 31 * u
    # Ears
    for side in (-1, 1):
        d.ellipse([hcx + side * (hr - 2 * u) - 8 * u, hcy - 5 * u, hcx + side * (hr - 2 * u) + 8 * u, hcy + 11 * u], fill=cfg["skin"], outline=INK, width=lw)
    # Head circle
    d.ellipse([hcx - hr, hcy - hr * 0.94, hcx + hr, hcy + hr * 0.94], fill=cfg["skin"], outline=INK, width=lw)

    # Hair cap (clean rounded bob + bangs + ahoge cowlick)
    d.pieslice([hcx - hr * 1.04, hcy - hr * 1.04, hcx + hr * 1.04, hcy + hr * 0.72], 188, 352, fill=cfg["hair"], outline=INK, width=lw)
    # Cute bangs scallop
    d.polygon([
        (hcx - hr * 0.96, hcy - hr * 0.18),
        (hcx - hr * 0.45, hcy - hr * 0.48),
        (hcx - hr * 0.12, hcy - hr * 0.14),
        (hcx + hr * 0.22, hcy - hr * 0.48),
        (hcx + hr * 0.58, hcy - hr * 0.18),
        (hcx + hr * 0.96, hcy - hr * 0.22),
        (hcx + hr * 0.85, hcy - hr * 0.78),
        (hcx - hr * 0.85, hcy - hr * 0.78),
    ], fill=cfg["hair"])
    # Signature little ahoge cowlick
    d.arc([hcx - 10 * u, hcy - hr * 1.24, hcx + 16 * u, hcy - hr * 0.82], 190, 320, fill=INK, width=max(3, int(3.8 * u)))

    # Hats if any
    if cfg.get("hat") == "nonla":
        d.polygon([(hcx - hr * 1.38, hcy - hr * 0.42), (hcx, hcy - hr * 1.48), (hcx + hr * 1.38, hcy - hr * 0.42)], fill=(224, 198, 146), outline=INK, width=lw)
        d.line([(hcx - hr * 0.75, hcy - hr * 0.65), (hcx + hr * 0.75, hcy - hr * 0.65)], fill=(182, 152, 102), width=max(2, int(2 * u)))
    elif cfg.get("hat") == "tophat":
        d.rectangle([hcx - hr * 0.62, hcy - hr * 1.62, hcx + hr * 0.62, hcy - hr * 0.82], fill=(50, 52, 60), outline=INK, width=lw)
        d.rectangle([hcx - hr * 0.96, hcy - hr * 0.90, hcx + hr * 0.96, hcy - hr * 0.74], fill=(50, 52, 60), outline=INK, width=lw)
        d.rectangle([hcx - hr * 0.60, hcy - hr * 1.06, hcx + hr * 0.60, hcy - hr * 0.92], fill=(218, 66, 62))

    # Rosy cheeks
    for side in (-1, 1):
        d.ellipse([hcx + side * 24 * u - 8 * u, hcy + 10 * u, hcx + side * 24 * u + 8 * u, hcy + 19 * u], fill=(244, 162, 162, 150))

    # Eyes (blink every 3.4s)
    blinking = ((t + cx * 0.007) % 3.4) > 3.26
    ey = hcy + 1 * u
    for side in (-1, 1):
        ex = hcx + side * 17 * u
        if expression == "celebrate" or blinking:
            d.arc([ex - 8 * u, ey - 5 * u, ex + 8 * u, ey + 7 * u], 195, 345, fill=INK, width=max(3, int(3.2 * u)))
        elif expression == "smug":
            d.ellipse([ex - 6.5 * u, ey - 5 * u, ex + 6.5 * u, ey + 6 * u], fill=INK)
            d.rectangle([ex - 8 * u, ey - 8 * u, ex + 8 * u, ey - 1 * u], fill=cfg["skin"])
            d.line([(ex - 9 * u, ey - 1 * u), (ex + 9 * u, ey - 1 * u)], fill=INK, width=max(3, int(3 * u)))
        elif expression == "shocked":
            d.ellipse([ex - 8.5 * u, ey - 8.5 * u, ex + 8.5 * u, ey + 8.5 * u], fill=WHITE, outline=INK, width=max(2, int(2.8 * u)))
            d.ellipse([ex - 3 * u, ey - 3 * u, ex + 3 * u, ey + 3 * u], fill=INK)
        elif expression == "cry":
            d.arc([ex - 7 * u, ey - 2 * u, ex + 7 * u, ey + 7 * u], 15, 165, fill=INK, width=max(3, int(3 * u)))
            d.rectangle([ex - 3 * u, ey + 5 * u, ex + 3 * u, ey + 24 * u], fill=(104, 194, 240, 210))
        else:
            d.ellipse([ex - 6.5 * u, ey - 7.5 * u, ex + 6.5 * u, ey + 7.5 * u], fill=INK)
            # Cute white eye highlight dot
            d.ellipse([ex - 3.5 * u, ey - 4.5 * u, ex + 0.5 * u, ey - 0.5 * u], fill=WHITE)

        # Eyebrows
        brow_y = ey - 13 * u
        if expression in ("nervous", "cry"):
            d.line([(ex - 8 * u, brow_y + (3 if side == -1 else -2) * u), (ex + 8 * u, brow_y + (-2 if side == -1 else 3) * u)], fill=INK, width=max(3, int(3.2 * u)))
        elif expression == "smug":
            d.line([(ex - 9 * u, brow_y - 1 * u), (ex + 9 * u, brow_y + 1 * u)], fill=INK, width=max(3, int(3.5 * u)))
        else:
            d.arc([ex - 8 * u, brow_y - 4 * u, ex + 8 * u, brow_y + 5 * u], 200, 340, fill=INK, width=max(3, int(3 * u)))

    # Glasses if economist
    if cfg.get("glasses"):
        for side in (-1, 1):
            ex = hcx + side * 17 * u
            d.ellipse([ex - 11 * u, ey - 10 * u, ex + 11 * u, ey + 10 * u], outline=INK, width=max(2, int(2.5 * u)))
        d.line([(hcx - 6 * u, ey), (hcx + 6 * u, ey)], fill=INK, width=max(2, int(2.5 * u)))

    # Mouth (synced with talking or expression)
    my = hcy + 19 * u
    talk_open = talking and (math.sin(t * 14.0) > -0.15)
    if expression == "nervous":
        pts = [(hcx - 9 * u, my + 2 * u), (hcx - 4 * u, my - 2 * u), (hcx, my + 2 * u), (hcx + 4 * u, my - 2 * u), (hcx + 9 * u, my + 2 * u)]
        d.line(pts, fill=INK, width=max(2, int(2.8 * u)), joint="curve")
    elif expression == "shocked":
        d.ellipse([hcx - 7 * u, my - 6 * u, hcx + 7 * u, my + 8 * u], fill=(212, 92, 92), outline=INK, width=max(2, int(2.8 * u)))
    elif expression == "celebrate":
        d.pieslice([hcx - 12 * u, my - 8 * u, hcx + 12 * u, my + 12 * u], 0, 180, fill=(214, 96, 96), outline=INK, width=max(2, int(2.8 * u)))
    elif expression == "smug":
        d.arc([hcx - 10 * u, my - 6 * u, hcx + 12 * u, my + 7 * u], 10, 145, fill=INK, width=max(2, int(3 * u)))
    elif expression == "cry":
        d.arc([hcx - 9 * u, my - 1 * u, hcx + 9 * u, my + 10 * u], 200, 340, fill=INK, width=max(2, int(2.8 * u)))
    elif talk_open:
        d.pieslice([hcx - 9 * u, my - 5 * u, hcx + 9 * u, my + 10 * u], 0, 180, fill=(214, 96, 96), outline=INK, width=max(2, int(2.6 * u)))
    else:
        d.arc([hcx - 9 * u, my - 6 * u, hcx + 9 * u, my + 7 * u], 15, 165, fill=INK, width=max(2, int(2.8 * u)))

    # Expression prop badges (sweat drop, question mark, lightbulb)
    if expression == "nervous":
        sx, sy = hcx + hr * 0.86, hcy - hr * 0.25
        d.polygon([(sx, sy - 12 * u), (sx - 6 * u, sy + 2 * u), (sx + 6 * u, sy + 2 * u)], fill=(96, 188, 240), outline=INK)
        d.ellipse([sx - 6 * u, sy - 2 * u, sx + 6 * u, sy + 10 * u], fill=(96, 188, 240), outline=INK, width=max(2, int(2 * u)))
    elif expression == "think":
        qf = sketch_font("bold", int(26 * u))
        d.text((hcx + hr * 0.78, hcy - hr * 1.1), "?", font=qf, fill=(224, 82, 77))

    if flip:
        sprite = sprite.transpose(Image.FLIP_LEFT_RIGHT)

    # Downsample 2x -> 1x with LANCZOS for silky-smooth anti-aliased comic lines
    final_sp = sprite.resize((max(4, box_w // S), max(4, box_h // S)), Image.LANCZOS)
    px = int(cx - final_sp.width * 0.5)
    py = int(cy - final_sp.height * 0.54 + bob)
    canvas.paste(final_sp, (px, py), final_sp)

    # Optional crisp speech bubble above the character
    if speech_bubble and enter_p > 0.35:
        _draw_speech_bubble(canvas, cx, py - 14, speech_bubble, clamp01((enter_p - 0.35) / 0.45))


def _draw_chibi_crowd(canvas: Image.Image, cx: float, cy: float, size: float, t: float, enter_p: float) -> None:
    """Three cheering mini chibis peeking above a board or frame (reference f2 style)."""
    offsets = [(-0.56, 0.04, "friend"), (0.0, 0.0, "vendor"), (0.56, 0.03, "economist")]
    for idx, (ox, oy, r_name) in enumerate(offsets):
        p_i = sub_progress(enter_p, idx * 0.12, 0.55)
        draw_chibi_character(
            canvas,
            cx + ox * size,
            cy + oy * size,
            size=size * 0.62,
            role=r_name,
            expression="celebrate",
            t=t + idx * 0.4,
            enter_p=p_i,
        )


def _draw_speech_bubble(canvas: Image.Image, cx: float, bottom_y: float, text: str, p: float) -> None:
    if p <= 0.05:
        return
    W, H = canvas.size
    sd = SketchDraw(canvas)
    font = fit_text_font(sd.draw, "bold", text, 260, 19, 13)
    lines = wrap_lines(sd.draw, text, font, 250, max_lines=2)
    tw = max((sd.draw.textlength(l, font=font) for l in lines), default=80)
    bw = max(110.0, tw + 30.0)
    lh = font.size * 1.28
    bh = len(lines) * lh + 18.0
    x0 = max(16.0, min(W - bw - 16.0, cx - bw * 0.5))
    y0 = max(14.0, bottom_y - bh)
    sd.rounded_box((x0, y0, x0 + bw, y0 + bh), radius=12, fill=WHITE, outline=INK, width=2, shadow=True)
    # Little pointer triangle
    tx = max(x0 + 18, min(x0 + bw - 18, cx))
    sd.draw.polygon([(tx - 8, y0 + bh - 1), (tx + 8, y0 + bh - 1), (tx, y0 + bh + 11)], fill=WHITE, outline=INK)
    sd.draw.line([(tx - 7, y0 + bh - 1), (tx + 7, y0 + bh - 1)], fill=WHITE, width=3)
    for i, line in enumerate(lines):
        lw_px = sd.draw.textlength(line, font=font)
        sd.draw.text((x0 + (bw - lw_px) * 0.5, y0 + 9 + i * lh), line, font=font, fill=INK)


# ---------------------------------------------------------------------------
# Hand-Drawn Procedural Vector Icons (for Split-Compare, Timelines, Cards)
# ---------------------------------------------------------------------------

def draw_sketch_icon(
    sd: SketchDraw,
    icon: str,
    cx: float,
    cy: float,
    size: float = 120.0,
    accent: tuple[int, int, int] = (240, 198, 70),
    seed: int = 11,
) -> None:
    s = size * 0.5
    d = sd.draw
    icon = (icon or "money").lower().strip()

    if icon in ("shophouse", "store", "shop"):
        # Vietnamese street-front shophouse with awning & shutter
        sd.rect((cx - s * 0.85, cy - s * 0.85, cx + s * 0.85, cy + s * 0.85), fill=(242, 232, 212), outline=INK, width=3, seed=seed, shadow=True)
        # Awning stripes
        aw_y0, aw_y1 = cy - s * 0.15, cy + s * 0.12
        for i in range(5):
            ax0 = cx - s * 0.90 + i * (s * 1.8 / 5)
            ax1 = ax0 + (s * 1.8 / 5)
            col = (224, 82, 77) if i % 2 == 0 else WHITE
            d.rectangle([ax0, aw_y0, ax1, aw_y1], fill=col, outline=INK, width=2)
        # Upper balcony window
        sd.rect((cx - s * 0.45, cy - s * 0.65, cx + s * 0.45, cy - s * 0.25), fill=(176, 214, 232), outline=INK, width=2, seed=seed + 5)
        # Door / shopfront
        sd.rect((cx - s * 0.52, cy + s * 0.18, cx + s * 0.52, cy + s * 0.85), fill=(214, 206, 190), outline=INK, width=2, seed=seed + 9)
        for k in range(3):
            yy = cy + s * 0.34 + k * s * 0.16
            sd.line((cx - s * 0.50, yy), (cx + s * 0.50, yy), INK_SOFT, 2, seed + 12 + k)
    elif icon in ("alley", "alley-shop", "house"):
        # Cozy smaller house / roof
        d.polygon([(cx - s * 0.88, cy - s * 0.05), (cx, cy - s * 0.85), (cx + s * 0.88, cy - s * 0.05)], fill=accent, outline=INK, width=3)
        sd.rect((cx - s * 0.68, cy - s * 0.05, cx + s * 0.68, cy + s * 0.82), fill=PAPER_CARD, outline=INK, width=3, seed=seed, shadow=True)
        sd.rect((cx - s * 0.22, cy + s * 0.25, cx + s * 0.22, cy + s * 0.82), fill=(166, 126, 86), outline=INK, width=2, seed=seed + 3)
        sd.rect((cx - s * 0.52, cy + s * 0.12, cx - s * 0.28, cy + s * 0.38), fill=(176, 214, 232), outline=INK, width=2, seed=seed + 6)
    elif icon in ("coffee", "cup"):
        sd.rounded_box((cx - s * 0.52, cy - s * 0.28, cx + s * 0.45, cy + s * 0.68), radius=12, fill=PAPER_CARD, outline=INK, width=3, shadow=True)
        d.rectangle([cx - s * 0.44, cy + s * 0.04, cx + s * 0.37, cy + s * 0.38], fill=accent, outline=INK, width=2)
        d.arc([cx + s * 0.28, cy - s * 0.12, cx + s * 0.72, cy + s * 0.42], 270, 90, fill=INK, width=4)
        # Steam curls
        for dx in (-s * 0.22, 0, s * 0.22):
            d.arc([cx + dx - 8, cy - s * 0.78, cx + dx + 8, cy - s * 0.38], 100, 260, fill=INK_SOFT, width=3)
    elif icon in ("smartphone", "phone", "app"):
        sd.rounded_box((cx - s * 0.52, cy - s * 0.88, cx + s * 0.52, cy + s * 0.88), radius=16, fill=(52, 56, 66), outline=INK, width=3, shadow=True)
        d.rounded_rectangle([cx - s * 0.42, cy - s * 0.72, cx + s * 0.42, cy + s * 0.66], radius=8, fill=PAPER_CARD, outline=INK, width=2)
        d.rounded_rectangle([cx - s * 0.28, cy - s * 0.46, cx + s * 0.28, cy - s * 0.10], radius=6, fill=accent, outline=INK, width=2)
        for k in range(3):
            yy = cy + s * 0.06 + k * s * 0.18
            sd.line((cx - s * 0.28, yy), (cx + s * 0.26, yy), INK_SOFT, 3, seed + k)
        d.ellipse([cx - 6, cy + s * 0.72, cx + 6, cy + s * 0.82], fill=WHITE)
    elif icon in ("money", "cash", "banknote", "coin"):
        for k in range(3):
            off = k * 7
            sd.rect((cx - s * 0.78 + off, cy - s * 0.36 - off, cx + s * 0.72 + off, cy + s * 0.38 - off), fill=(138, 212, 146), outline=INK, width=3, seed=seed + k, shadow=(k == 0))
        d.ellipse([cx - s * 0.20 + 14, cy - s * 0.22 - 14, cx + s * 0.26 + 14, cy + s * 0.24 - 14], fill=PAPER_CARD, outline=INK, width=2)
        f = sketch_font("bold", max(14, int(s * 0.42)))
        d.text((cx - s * 0.06 + 12, cy - s * 0.18 - 14), "$", font=f, fill=INK)
    elif icon in ("calendar", "clock"):
        sd.rect((cx - s * 0.72, cy - s * 0.68, cx + s * 0.72, cy + s * 0.72), fill=WHITE, outline=INK, width=3, seed=seed, shadow=True)
        d.rectangle([cx - s * 0.72, cy - s * 0.68, cx + s * 0.72, cy - s * 0.32], fill=(224, 82, 77), outline=INK, width=3)
        f = sketch_font("bold", max(18, int(s * 0.62)))
        tw = d.textlength("31", font=f)
        d.text((cx - tw * 0.5, cy - s * 0.14), "31", font=f, fill=INK)
    elif icon in ("patent", "scroll", "doc", "contract"):
        sd.rect((cx - s * 0.62, cy - s * 0.82, cx + s * 0.62, cy + s * 0.82), fill=(248, 240, 218), outline=INK, width=3, seed=seed, shadow=True)
        for k in range(5):
            yy = cy - s * 0.52 + k * s * 0.22
            sd.line((cx - s * 0.42, yy), (cx + s * (0.42 if k != 4 else 0.12), yy), INK_SOFT, 3, seed + k)
        d.ellipse([cx + s * 0.16, cy + s * 0.32, cx + s * 0.48, cy + s * 0.64], fill=(224, 82, 77), outline=INK, width=2)
    elif icon in ("globe", "world"):
        d.ellipse([cx - s * 0.78, cy - s * 0.78, cx + s * 0.78, cy + s * 0.78], fill=(138, 198, 232), outline=INK, width=3)
        d.ellipse([cx - s * 0.38, cy - s * 0.78, cx + s * 0.38, cy + s * 0.78], outline=INK, width=2)
        d.line([(cx - s * 0.78, cy), (cx + s * 0.78, cy)], fill=INK, width=2)
        d.ellipse([cx - s * 0.52, cy - s * 0.45, cx - s * 0.08, cy + s * 0.08], fill=(112, 194, 122), outline=INK, width=2)
        d.ellipse([cx + s * 0.06, cy - s * 0.15, cx + s * 0.56, cy + s * 0.36], fill=(112, 194, 122), outline=INK, width=2)
    elif icon in ("bank", "institution", "building"):
        d.polygon([(cx - s * 0.88, cy - s * 0.34), (cx, cy - s * 0.82), (cx + s * 0.88, cy - s * 0.34)], fill=accent, outline=INK, width=3)
        d.rectangle([cx - s * 0.82, cy + s * 0.56, cx + s * 0.82, cy + s * 0.76], fill=PAPER_CARD, outline=INK, width=3)
        for i in range(4):
            px = cx - s * 0.62 + i * (s * 1.24 / 3)
            d.rectangle([px - s * 0.10, cy - s * 0.34, px + s * 0.10, cy + s * 0.56], fill=PAPER_CARD, outline=INK, width=2)
    elif icon in ("chart-up", "chart-down"):
        sd.rect((cx - s * 0.82, cy - s * 0.65, cx + s * 0.82, cy + s * 0.65), fill=PAPER_CARD, outline=INK, width=3, seed=seed, shadow=True)
        col = (82, 183, 101) if icon == "chart-up" else (224, 82, 77)
        pts = (
            [(cx - s * 0.6, cy + s * 0.38), (cx - s * 0.2, cy + s * 0.10), (cx + s * 0.15, cy + s * 0.22), (cx + s * 0.62, cy - s * 0.40)]
            if icon == "chart-up"
            else [(cx - s * 0.6, cy - s * 0.38), (cx - s * 0.2, cy - s * 0.05), (cx + s * 0.15, cy - s * 0.18), (cx + s * 0.62, cy + s * 0.40)]
        )
        d.line(pts, fill=col, width=5, joint="curve")
    elif icon in ("trap", "bear-trap"):
        d.arc([cx - s * 0.75, cy - s * 0.35, cx + s * 0.75, cy + s * 0.55], 0, 180, fill=(100, 104, 114), width=8)
        for i in range(5):
            tx = cx - s * 0.55 + i * s * 0.275
            d.polygon([(tx - 6, cy - s * 0.02), (tx, cy - s * 0.26), (tx + 6, cy - s * 0.02)], fill=(120, 124, 134), outline=INK)
        d.ellipse([cx - s * 0.28, cy + s * 0.10, cx + s * 0.28, cy + s * 0.34], fill=(224, 82, 77), outline=INK, width=2)
    else:
        # Generic illustrated badge circle
        d.ellipse([cx - s * 0.68, cy - s * 0.68, cx + s * 0.68, cy + s * 0.68], fill=accent, outline=INK, width=3)
        f = sketch_font("bold", max(16, int(s * 0.55)))
        ch = icon[:2].upper()
        tw = d.textlength(ch, font=f)
        d.text((cx - tw * 0.5, cy - f.size * 0.55), ch, font=f, fill=INK)


# ---------------------------------------------------------------------------
# 10 Programmatic Visual Scene Templates
# ---------------------------------------------------------------------------

def _render_title_card(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    chapter = str(cfg.get("chapter", "") or "").strip()
    title = str(cfg.get("title", "KINH TẾ HỌC ĐỜI THƯỜNG") or "").strip()
    subtitle = str(cfg.get("subtitle", "") or "").strip()

    # Subtle floating corner doodles (coins, mini arrows, grid marks)
    d = sd.draw
    for i, (fx, fy) in enumerate([(0.12, 0.22), (0.88, 0.24), (0.14, 0.76), (0.86, 0.74)]):
        dy = math.sin(t * 2.0 + i * 1.4) * 7
        cx, cy = W * fx, H * fy + dy
        d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(240, 198, 70, 90), outline=(35, 31, 32, 120), width=2)

    if chapter:
        cp = sub_progress(p, 0.0, 0.22)
        sc = ease_out_back(cp, 1.2)
        f_ch = sketch_font("bold", max(14, int(20 * sc)))
        tw = d.textlength(chapter, font=f_ch)
        bw = tw + 36
        bh = 38
        sd.rounded_box((W * 0.5 - bw * 0.5, H * 0.22 - bh * 0.5, W * 0.5 + bw * 0.5, H * 0.22 + bh * 0.5),
                       radius=18, fill=(240, 198, 70), outline=INK, width=2, shadow=True)
        d.text((W * 0.5 - tw * 0.5, H * 0.22 - f_ch.size * 0.58), chapter, font=f_ch, fill=INK)

    # Central framed title box
    tp = sub_progress(p, 0.06, 0.28)
    sc = ease_out_back(tp, 1.15)
    if sc > 0.05:
        f_t = fit_text_font(d, "bold", title, W * 0.68, int(46 * min(1.0, sc)), 22)
        lines = wrap_lines(d, title, f_t, W * 0.66, max_lines=3)
        lh = f_t.size * 1.25
        bw = min(W * 0.74, max((d.textlength(l, font=f_t) for l in lines), default=300) + 84) * min(1.0, sc)
        bh = max(92.0, len(lines) * lh + 48) * min(1.0, sc)
        bx0, by0 = (W - bw) * 0.5, H * 0.44 - bh * 0.5
        sd.rect((bx0, by0, bx0 + bw, by0 + bh), fill=PAPER_CARD, outline=INK, width=4, seed=101, shadow=True)
        if sc > 0.5:
            y_cur = by0 + (bh - len(lines) * lh) * 0.5
            for line in lines:
                tw = d.textlength(line, font=f_t)
                d.text(((W - tw) * 0.5, y_cur), line, font=f_t, fill=INK)
                y_cur += lh

    if subtitle:
        sp = sub_progress(p, 0.25, 0.30)
        if sp > 0.05:
            f_s = fit_text_font(d, "regular", subtitle, W * 0.68, 24, 15)
            tw = d.textlength(subtitle, font=f_s)
            alpha = int(255 * ease_out_cubic(sp))
            d.text(((W - tw) * 0.5, H * 0.64), subtitle, font=f_s, fill=(*INK_SOFT, alpha))

    # Narrator chibi peeking on bottom-left or bottom-right
    chibi = cfg.get("chibi") or {"role": "narrator", "expression": "happy", "side": "right"}
    side = chibi.get("side", "right")
    cx = W * (0.84 if side == "right" else 0.16)
    draw_chibi_character(
        img, cx, H * 0.74, size=150,
        role=str(chibi.get("role", "narrator")),
        expression=str(chibi.get("expression", "happy")),
        t=t, enter_p=sub_progress(p, 0.12, 0.30),
        flip=(side == "right"),
        talking=True,
        speech_bubble=str(chibi.get("speechBubble", "") or ""),
    )


def _render_monopoly_board(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Reference f1/f2/f6 centerpiece: Hand-drawn Monopoly board + popping houses + moving pawn + chibis."""
    title = str(cfg.get("title", "") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.085, sub_progress(p, 0.0, 0.22), seed=201)

    has_crowd = bool(cfg.get("showCrowd"))
    if title and has_crowd:
        b_size = min(W * 0.34, H * 0.56)
        by0 = H * 0.57 - b_size * 0.5
    else:
        b_size = min(W * 0.39, H * 0.66)
        by0 = H * (0.52 if title else 0.49) - b_size * 0.5
    bx0 = (W - b_size) * 0.5
    bx1, by1 = bx0 + b_size, by0 + b_size
    tile = b_size / 9.0
    board_p = ease_out_back(sub_progress(p, 0.0, 0.22), 1.1)

    if board_p > 0.05:
        # Outer square & center fill
        sd.rect((bx0, by0, bx1, by1), fill=(250, 246, 232), outline=INK, width=4, seed=210, shadow=True)
        sd.rect((bx0 + tile, by0 + tile, bx1 - tile, by1 - tile), fill=(242, 237, 218), outline=INK, width=3, seed=211)

        # Property strip colors around the 4 sides
        top_cols = [None, (224, 82, 77), (224, 82, 77), None, (240, 198, 70), (240, 198, 70), (240, 198, 70), None]
        right_cols = [None, (82, 183, 101), (82, 183, 101), None, (75, 156, 211), (75, 156, 211), None, None]
        bot_cols = [None, (124, 196, 236), (124, 196, 236), None, (156, 114, 78), (156, 114, 78), None, None]
        left_cols = [None, (232, 146, 66), (232, 146, 66), None, (224, 118, 168), (224, 118, 168), None, None]

        d = sd.draw
        strip_t = tile * 0.24
        # Grid dividers & color strips
        for i in range(1, 9):
            # Top & Bottom vertical dividers
            x = bx0 + i * tile
            d.line([(x, by0), (x, by0 + tile)], fill=INK, width=2)
            d.line([(x, by1 - tile), (x, by1)], fill=INK, width=2)
            # Left & Right horizontal dividers
            y = by0 + i * tile
            d.line([(bx0, y), (bx0 + tile, y)], fill=INK, width=2)
            d.line([(bx1 - tile, y), (bx1, y)], fill=INK, width=2)

            if i < 8:
                if top_cols[i]:
                    d.rectangle([x, by0 + tile - strip_t, x + tile, by0 + tile], fill=top_cols[i], outline=INK, width=1)
                if bot_cols[i]:
                    d.rectangle([x, by1 - tile, x + tile, by1 - tile + strip_t], fill=bot_cols[i], outline=INK, width=1)
                if left_cols[i]:
                    d.rectangle([bx0 + tile - strip_t, y, bx0 + tile, y + tile], fill=left_cols[i], outline=INK, width=1)
                if right_cols[i]:
                    d.rectangle([bx1 - tile, y, bx1 - tile + strip_t, y + tile], fill=right_cols[i], outline=INK, width=1)

        # Corner "XUẤT PHÁT" tile (bottom-right)
        start_label = str(cfg.get("startLabel", "XUẤT\nPHÁT") or "XUẤT\nPHÁT")
        f_go = sketch_font("bold", max(10, int(tile * 0.24)))
        for idx_l, ln in enumerate(start_label.split("\n")[:2]):
            tw = d.textlength(ln, font=f_go)
            d.text((bx1 - tile * 0.5 - tw * 0.5, by1 - tile * 0.85 + idx_l * f_go.size * 1.05), ln, font=f_go, fill=INK)
        # Red left arrow in START corner
        d.line([(bx1 - tile * 0.20, by1 - tile * 0.18), (bx1 - tile * 0.80, by1 - tile * 0.18)], fill=(224, 82, 77), width=3)
        d.polygon([(bx1 - tile * 0.84, by1 - tile * 0.18), (bx1 - tile * 0.68, by1 - tile * 0.26), (bx1 - tile * 0.68, by1 - tile * 0.10)], fill=(224, 82, 77))

        # Popping little green houses & red hotels on tiles
        house_spots = [
            (bx0 + 1.5 * tile, by0 + 0.42 * tile, (82, 183, 101)),
            (bx0 + 2.5 * tile, by0 + 0.42 * tile, (82, 183, 101)),
            (bx0 + 5.5 * tile, by0 + 0.42 * tile, (224, 82, 77)),
            (bx0 + 0.48 * tile, by0 + 6.5 * tile, (82, 183, 101)),
            (bx1 - 0.48 * tile, by0 + 5.5 * tile, (224, 82, 77)),
        ]
        for hi, (hx, hy, hcol) in enumerate(house_spots):
            hp = ease_out_back(sub_progress(p, 0.18 + hi * 0.08, 0.20), 1.4)
            if hp > 0.1:
                hs = tile * 0.24 * hp
                d.polygon([(hx - hs, hy), (hx, hy - hs), (hx + hs, hy)], fill=hcol, outline=INK)
                d.rectangle([hx - hs * 0.85, hy, hx + hs * 0.85, hy + hs * 0.85], fill=hcol, outline=INK, width=2)

        # Animated player pawn hopping along bottom/left track
        perimeter: list[tuple[float, float]] = []
        for i in range(8, 0, -1):
            perimeter.append((bx0 + (i + 0.5) * tile, by1 - 0.5 * tile))
        for i in range(8, 0, -1):
            perimeter.append((bx0 + 0.5 * tile, by0 + (i + 0.5) * tile))
        for i in range(0, 8):
            perimeter.append((bx0 + (i + 0.5) * tile, by0 + 0.5 * tile))
        for i in range(0, 8):
            perimeter.append((bx1 - 0.5 * tile, by0 + (i + 0.5) * tile))
        idx_f = (p * 10.0) % len(perimeter)
        i0 = int(idx_f) % len(perimeter)
        i1 = (i0 + 1) % len(perimeter)
        frac = idx_f - int(idx_f)
        px = perimeter[i0][0] * (1 - frac) + perimeter[i1][0] * frac
        py = perimeter[i0][1] * (1 - frac) + perimeter[i1][1] * frac - abs(math.sin(frac * math.pi)) * 12
        d.ellipse([px - 7, py - 14, px + 7, py], fill=(224, 82, 77), outline=INK, width=2)
        d.polygon([(px - 9, py + 8), (px, py - 6), (px + 9, py + 8)], fill=(224, 82, 77), outline=INK)

        # Center board text / badge if specified
        center_text = str(cfg.get("centerText", "") or "").strip()
        center_sub = str(cfg.get("centerSubtext", "") or "").strip()
        if center_text:
            f_c = fit_text_font(d, "bold", center_text, b_size * 0.66, 30, 16)
            lines = wrap_lines(d, center_text, f_c, b_size * 0.66, max_lines=3)
            lh = f_c.size * 1.22
            yc = (by0 + by1) * 0.5 - len(lines) * lh * 0.5 - (12 if center_sub else 0)
            for ln in lines:
                tw = d.textlength(ln, font=f_c)
                d.text(((bx0 + bx1) * 0.5 - tw * 0.5, yc), ln, font=f_c, fill=INK)
                yc += lh
            if center_sub:
                f_cs = fit_text_font(d, "regular", center_sub, b_size * 0.64, 19, 13)
                tw = d.textlength(center_sub, font=f_cs)
                d.text(((bx0 + bx1) * 0.5 - tw * 0.5, yc + 6), center_sub, font=f_cs, fill=INK_SOFT)

        # Floating cash badge (e.g. LƯƠNG +200)
        cash_label = str(cfg.get("cashBadge", "") or "").strip()
        if cash_label and p > 0.25:
            cp = ease_out_back(sub_progress(p, 0.25, 0.22), 1.3)
            cx_b = bx1 + 54
            cy_b = by1 - 60 - 18 * math.sin(p * math.pi)
            sd.rect((cx_b - 44 * cp, cy_b - 22 * cp, cx_b + 44 * cp, cy_b + 22 * cp), fill=(144, 214, 148), outline=INK, width=2, seed=244)
            f_b = fit_text_font(d, "bold", cash_label, 78, 16, 11)
            tw = d.textlength(cash_label, font=f_b)
            d.text((cx_b - tw * 0.5, cy_b - f_b.size * 0.55), cash_label, font=f_b, fill=INK)

    # Flanking characters (left, right, optional top crowd)
    left_c = cfg.get("leftChibi") or {"role": "narrator", "expression": "smug"}
    right_c = cfg.get("rightChibi") or {"role": "friend", "expression": "nervous"}
    if left_c:
        draw_chibi_character(
            img, W * 0.16, H * 0.66, size=170,
            role=str(left_c.get("role", "narrator")),
            expression=str(left_c.get("expression", "smug")),
            t=t, enter_p=sub_progress(p, 0.05, 0.25),
            flip=False, talking=True,
            speech_bubble=str(left_c.get("speechBubble", "") or ""),
        )
    if right_c:
        draw_chibi_character(
            img, W * 0.84, H * 0.68, size=158,
            role=str(right_c.get("role", "friend")),
            expression=str(right_c.get("expression", "nervous")),
            t=t + 0.5, enter_p=sub_progress(p, 0.12, 0.25),
            flip=True, talking=False,
            speech_bubble=str(right_c.get("speechBubble", "") or ""),
        )
    if cfg.get("showCrowd"):
        _draw_chibi_crowd(img, W * 0.5, by0 - 34, 125, t, sub_progress(p, 0.28, 0.30))

    # Optional red stamp slam
    stamp = str(cfg.get("stamp", "") or "").strip()
    if stamp:
        sd.rubber_stamp(stamp, W * 0.5, (by0 + by1) * 0.5, sub_progress(p, 0.52, 0.45))


def _render_causal_diagram(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Reference f3 style: [ header ] + [ Node A ] ---> [ Node B ] ---> [ Node C ] + verdict."""
    header = str(cfg.get("header", cfg.get("title", "")) or "").strip()
    nodes = list(cfg.get("nodes") or ["Nguyên nhân", "Kết quả"])[:4]
    verdict = str(cfg.get("verdict", "") or "").strip()
    crossed_out = bool(cfg.get("crossedOut", False))
    arrow_color = parse_color(cfg.get("arrowColor"), INK)

    if header:
        sd.title_banner(header, W, H * 0.18, sub_progress(p, 0.0, 0.22), seed=301)

    n = max(1, len(nodes))
    margin_x = W * 0.08
    gap = 78.0 if n <= 3 else 52.0
    usable = W - 2 * margin_x - gap * (n - 1)
    box_w = min(380.0, usable / n)
    total_w = n * box_w + (n - 1) * gap
    start_x = (W - total_w) * 0.5
    cy = H * 0.48

    d = sd.draw
    boxes: list[tuple[float, float, float, float]] = []
    for i, node_raw in enumerate(nodes):
        if isinstance(node_raw, dict):
            label = str(node_raw.get("label", ""))
            fill = parse_color(node_raw.get("color"), PAPER_CARD)
        else:
            label = str(node_raw)
            fill = PAPER_CARD

        np_i = ease_out_back(sub_progress(p, 0.10 + i * 0.16, 0.22), 1.2)
        cx = start_x + i * (box_w + gap) + box_w * 0.5
        if np_i > 0.05:
            f = fit_text_font(d, "bold", label, box_w - 28, 28, 15)
            lines = wrap_lines(d, label, f, box_w - 28, max_lines=3)
            lh = f.size * 1.25
            bh = max(72.0, len(lines) * lh + 32.0) * min(1.0, np_i)
            bw = box_w * min(1.0, np_i)
            box = (cx - bw * 0.5, cy - bh * 0.5, cx + bw * 0.5, cy + bh * 0.5)
            sd.rect(box, fill=fill, outline=INK, width=3, seed=310 + i * 7, shadow=True)
            boxes.append(box)
            if np_i > 0.5:
                yc = cy - len(lines) * lh * 0.5
                for ln in lines:
                    tw = d.textlength(ln, font=f)
                    d.text((cx - tw * 0.5, yc), ln, font=f, fill=INK)
                    yc += lh
        else:
            boxes.append((cx, cy, cx, cy))

        # Arrow from previous node
        if i > 0:
            ap = sub_progress(p, 0.16 + (i - 1) * 0.16, 0.18)
            p_from = (start_x + (i - 1) * (box_w + gap) + box_w + 10, cy)
            p_to = (start_x + i * (box_w + gap) - 10, cy)
            sd.arrow(p_from, p_to, progress=ap, color=arrow_color, width=5, seed=350 + i)

    # Optional red X strikeout across myth diagram
    if crossed_out and p > 0.58:
        xp = ease_out_cubic(sub_progress(p, 0.58, 0.18))
        sd.line((start_x + 30, cy - 68), (start_x + total_w - 30, cy + 68), (224, 82, 77), 8, seed=380, progress=xp)
        sd.line((start_x + total_w - 30, cy - 68), (start_x + 30, cy + 68), (224, 82, 77), 8, seed=381, progress=xp)

    # Optional bottom verdict callout banner
    if verdict:
        vp = sub_progress(p, 0.55, 0.25)
        if vp > 0.05:
            sd.title_banner(verdict, W, H * 0.72, vp, fill=(240, 198, 70), seed=390, max_w_ratio=0.72)

    chibi = cfg.get("chibi")
    if chibi is None:
        chibi = {"role": "narrator", "expression": "think" if not crossed_out else "point"}
    if chibi:
        draw_chibi_character(
            img, W * 0.89, H * 0.75, size=130,
            role=str(chibi.get("role", "narrator")),
            expression=str(chibi.get("expression", "point")),
            t=t, enter_p=sub_progress(p, 0.15, 0.25), flip=True, talking=True,
        )


def _render_bar_compare(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Reference f4 style: Bold hand-drawn vertical bars + animated red rent/fee squeeze + threshold line."""
    title = str(cfg.get("title", "") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.11, sub_progress(p, 0.0, 0.20), seed=401)

    bars = list(cfg.get("bars") or [
        {"label": "Cột A", "value": 85, "color": "green", "eatRatio": 0.65, "eatLabel": "Chi phí nuốt"},
        {"label": "Cột B", "value": 30, "color": "green"},
    ])[:4]

    n = len(bars)
    base_y = H * 0.76
    top_y = H * 0.24
    chart_h = base_y - top_y
    axis_x0 = W * 0.18
    axis_x1 = W * 0.82
    max_val = max((float(b.get("value", 100) or 100) for b in bars), default=100.0)
    max_val = max(1.0, max_val)

    # Hand-drawn horizontal baseline
    sd.line((axis_x0, base_y), (axis_x1, base_y), INK, 4, seed=405, progress=sub_progress(p, 0.0, 0.18))

    bar_w = min(150.0, (axis_x1 - axis_x0) / (n * 1.9))
    spacing = (axis_x1 - axis_x0) / n
    d = sd.draw

    for i, b in enumerate(bars):
        bx_c = axis_x0 + spacing * (i + 0.5)
        val = float(b.get("value", 50) or 50)
        col = parse_color(b.get("color"), (82, 183, 101))
        grow = ease_out_cubic(sub_progress(p, 0.10 + i * 0.10, 0.30))
        bh = (val / max_val) * chart_h * grow
        x0, x1 = bx_c - bar_w * 0.5, bx_c + bar_w * 0.5
        y0 = base_y - bh

        if bh > 4:
            sd.rect((x0, y0, x1, base_y), fill=col, outline=INK, width=4, seed=410 + i * 5, shadow=True)

            # Animated red "eaten by rent/fee" slice expanding down from top of bar!
            eat_ratio = float(b.get("eatRatio", 0.0) or 0.0)
            if eat_ratio > 0.01 and p > 0.42:
                ep = ease_in_out_quad(sub_progress(p, 0.42, 0.35))
                eat_h = bh * min(0.95, eat_ratio) * ep
                if eat_h > 3:
                    eat_col = parse_color(b.get("eatColor"), (224, 82, 77))
                    sd.rect((x0, y0, x1, y0 + eat_h), fill=eat_col, outline=INK, width=3, seed=440 + i)
                    eat_lbl = str(b.get("eatLabel", "") or "").strip()
                    if eat_lbl and eat_h > 32:
                        ef = fit_text_font(d, "bold", eat_lbl, bar_w - 14, 18, 12)
                        tw = d.textlength(eat_lbl, font=ef)
                        d.text((bx_c - tw * 0.5, y0 + eat_h * 0.5 - ef.size * 0.55), eat_lbl, font=ef, fill=WHITE)

            # Value label above bar
            val_txt = str(b.get("valueLabel", "") or "").strip()
            if val_txt and grow > 0.6:
                vf = fit_text_font(d, "bold", val_txt, bar_w + 50, 22, 14)
                tw = d.textlength(val_txt, font=vf)
                d.text((bx_c - tw * 0.5, y0 - vf.size - 10), val_txt, font=vf, fill=INK)

        # X-axis label under bar
        lbl = str(b.get("label", "") or "")
        lf = fit_text_font(d, "bold", lbl, spacing - 14, 24, 14)
        tw = d.textlength(lbl, font=lf)
        d.text((bx_c - tw * 0.5, base_y + 14), lbl, font=lf, fill=INK)

    # Optional dashed equilibrium / threshold line (like "ngang ngửa" in reference!)
    thresh_val = cfg.get("thresholdValue")
    thresh_lbl = str(cfg.get("thresholdLabel", "") or "").strip()
    if thresh_val is not None and p > 0.48:
        ty = base_y - (float(thresh_val) / max_val) * chart_h
        tp = sub_progress(p, 0.48, 0.20)
        sd.line((axis_x0 - 10, ty), (axis_x1 + 10, ty), (224, 82, 77), 3, seed=488, progress=tp, dashed=True)
        if thresh_lbl and tp > 0.45:
            tf = fit_text_font(d, "bold", thresh_lbl, W - axis_x1 - 28, 20, 13)
            d.text((axis_x1 + 14, ty - 14), thresh_lbl, font=tf, fill=(224, 82, 77))

    # Mini chibi narrator in top-right corner
    chibi = cfg.get("chibi")
    if chibi is None:
        chibi = {"role": "narrator", "expression": "point"}
    if chibi:
        draw_chibi_character(
            img, W * 0.90, H * 0.20, size=112,
            role=str(chibi.get("role", "narrator")),
            expression=str(chibi.get("expression", "point")),
            t=t, enter_p=sub_progress(p, 0.08, 0.22), flip=True, talking=True,
        )


def _render_stacked_bar(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Reference f5 exact layout: Top boxed title + multi-year stacked columns + right legend + top-right mini chibi!"""
    title = str(cfg.get("title", "Các mức phí theo thời gian") or "").strip()
    sd.title_banner(title, W, H * 0.11, sub_progress(p, 0.0, 0.20), seed=501)

    series = list(cfg.get("series") or [
        {"name": "miễn phí", "color": "grey"},
        {"name": "phí cố định", "color": "orange"},
        {"name": "phí thanh toán", "color": "yellow"},
        {"name": "phí dịch vụ", "color": "red"},
    ])[:5]
    columns = list(cfg.get("columns") or [
        {"label": "năm 1", "values": [5, 0, 0, 0]},
        {"label": "năm 2", "values": [5, 22, 0, 0]},
        {"label": "năm 3", "values": [5, 28, 18, 0]},
        {"label": "năm 4", "values": [5, 34, 24, 10]},
        {"label": "năm 5", "values": [5, 38, 28, 22]},
    ])[:6]

    n_cols = len(columns)
    max_sum = max((sum(float(v or 0) for v in (c.get("values") or [])) for c in columns), default=100.0)
    max_sum = max(1.0, max_sum)

    axis_x0 = W * 0.10
    axis_x1 = W * 0.69
    base_y = H * 0.78
    chart_h = H * 0.50

    sd.line((axis_x0, base_y), (axis_x1, base_y), INK, 4, seed=505, progress=sub_progress(p, 0.0, 0.16))

    col_step = (axis_x1 - axis_x0) / max(1, n_cols)
    bar_w = min(98.0, col_step * 0.68)
    d = sd.draw

    for ci, col in enumerate(columns):
        xc = axis_x0 + col_step * (ci + 0.5)
        vals = list(col.get("values") or [])
        cur_y = base_y
        for si, raw_v in enumerate(vals[:len(series)]):
            v = float(raw_v or 0)
            if v <= 0:
                continue
            # Sequential stacking reveal: column by column, layer by layer
            delay = 0.08 + si * 0.14 + ci * 0.05
            sp = ease_out_cubic(sub_progress(p, delay, 0.22))
            seg_h = (v / max_sum) * chart_h * sp
            if seg_h >= 2.0:
                s_col = parse_color(series[si].get("color"), (232, 146, 66))
                sd.rect((xc - bar_w * 0.5, cur_y - seg_h, xc + bar_w * 0.5, cur_y),
                        fill=s_col, outline=INK, width=3, seed=520 + ci * 11 + si, overshoot=1.0)
                cur_y -= seg_h

        lbl = str(col.get("label", f"#{ci + 1}"))
        lf = fit_text_font(d, "regular", lbl, col_step - 8, 21, 13)
        tw = d.textlength(lbl, font=lf)
        d.text((xc - tw * 0.5, base_y + 14), lbl, font=lf, fill=INK)

    # Right-side color swatch legend (exact f5 layout!)
    leg_x = W * 0.74
    leg_y0 = H * 0.32
    for si, s_item in enumerate(series):
        lp = sub_progress(p, 0.10 + si * 0.14, 0.18)
        if lp <= 0.05:
            continue
        yy = leg_y0 + si * 54
        s_col = parse_color(s_item.get("color"), (232, 146, 66))
        sc = ease_out_back(lp, 1.3)
        sz = 28 * min(1.0, sc)
        sd.rect((leg_x, yy, leg_x + sz, yy + sz), fill=s_col, outline=INK, width=3, seed=570 + si)
        s_name = str(s_item.get("name", ""))
        sf = fit_text_font(d, "regular", s_name, W * 0.22, 22, 14)
        d.text((leg_x + 40, yy + 2), s_name, font=sf, fill=INK)

    # Signature mini pointing narrator chibi in top-right corner (reference f5!)
    draw_chibi_character(
        img, W * 0.91, H * 0.16, size=106,
        role="narrator", expression="point",
        t=t, enter_p=sub_progress(p, 0.05, 0.22), flip=True, talking=True,
    )


def _render_split_compare(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """50/50 split-screen comparison with sliding ink divider, custom hand-drawn icons, bullets, & slam stamp."""
    title = str(cfg.get("title", "") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.095, sub_progress(p, 0.0, 0.18), seed=601)

    div_p = ease_out_cubic(sub_progress(p, 0.05, 0.22))
    top_div = H * (0.17 if title else 0.08)
    bot_div = H * 0.86
    sd.line((W * 0.5, top_div), (W * 0.5, top_div + (bot_div - top_div) * div_p), INK, 4, seed=605)

    left = cfg.get("left") or {}
    right = cfg.get("right") or {}
    d = sd.draw

    for idx, (side_cfg, cx) in enumerate([(left, W * 0.255), (right, W * 0.745)]):
        sp = sub_progress(p, 0.08 + idx * 0.14, 0.25)
        if sp <= 0.04:
            continue
        sc = ease_out_back(sp, 1.1)
        accent = parse_color(side_cfg.get("color"), (82, 183, 101) if idx == 0 else (232, 146, 66))

        # Side header badge
        s_title = str(side_cfg.get("title", f"Phương án {idx + 1}"))
        tf = fit_text_font(d, "bold", s_title, W * 0.40, 28, 16)
        tw = d.textlength(s_title, font=tf)
        bw = min(W * 0.42, tw + 46)
        sd.rect((cx - bw * 0.5, H * 0.20, cx + bw * 0.5, H * 0.275), fill=accent, outline=INK, width=3, seed=610 + idx, shadow=True)
        d.text((cx - tw * 0.5, H * 0.214), s_title, font=tf, fill=WHITE if accent != NAMED_COLORS["yellow"] else INK)

        # Hand-drawn central illustration icon
        icon_name = str(side_cfg.get("icon", "shophouse" if idx == 0 else "alley-shop"))
        draw_sketch_icon(sd, icon_name, cx, H * 0.43, size=140 * min(1.0, sc), accent=accent, seed=620 + idx * 13)

        # Key stat badge
        stat = str(side_cfg.get("stat", "") or "").strip()
        if stat:
            sf = fit_text_font(d, "bold", stat, W * 0.40, 26, 15)
            stw = d.textlength(stat, font=sf)
            sd.rounded_box((cx - stw * 0.5 - 18, H * 0.565, cx + stw * 0.5 + 18, H * 0.635), radius=10, fill=PAPER_CARD, outline=INK, width=2, shadow=True)
            d.text((cx - stw * 0.5, H * 0.580), stat, font=sf, fill=INK)

        # Bullet points
        bullets = list(side_cfg.get("bullets") or [])[:3]
        for bi, b_txt in enumerate(bullets):
            bp = sub_progress(p, 0.24 + idx * 0.14 + bi * 0.08, 0.18)
            if bp > 0.05:
                bf = fit_text_font(d, "regular", f"• {b_txt}", W * 0.40, 21, 14)
                d.text((cx - W * 0.19, H * 0.665 + bi * 32), f"• {b_txt}", font=bf, fill=(*INK, int(255 * bp)))

        # Optional red rubber stamp slam on this panel
        stamp = str(side_cfg.get("stamp", "") or "").strip()
        if stamp:
            sd.rubber_stamp(stamp, cx, H * 0.44, sub_progress(p, 0.52 + idx * 0.08, 0.40))


def _render_archival_card(img: Image.Image, sd: SketchDraw, cfg: dict, asset_img: Image.Image | None, t: float, p: float, W: int, H: int) -> None:
    """Historical portrait/patent showcase (single archival frame OR 3-economist triad with converging arrows)."""
    title = str(cfg.get("title", "") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.095, sub_progress(p, 0.0, 0.20), seed=701)

    cards = list(cfg.get("cards") or [])
    d = sd.draw

    if len(cards) >= 2:
        # 3-Economist / Multi-Card Triad with converging arrows to thesis box!
        cards = cards[:3]
        n = len(cards)
        cw = min(290.0, (W * 0.84) / n - 24)
        ch = H * 0.34
        total_w = n * cw + (n - 1) * 34
        start_x = (W - total_w) * 0.5
        y0 = H * 0.19
        thesis_y = H * 0.72

        for i, card in enumerate(cards):
            cp = ease_out_back(sub_progress(p, 0.08 + i * 0.14, 0.22), 1.15)
            cx = start_x + i * (cw + 34) + cw * 0.5
            if cp > 0.05:
                bw, bh = cw * min(1.0, cp), ch * min(1.0, cp)
                bx0, by0 = cx - bw * 0.5, y0 + (ch - bh) * 0.5
                sd.rect((bx0, by0, bx0 + bw, by0 + bh), fill=(246, 240, 224), outline=INK, width=3, seed=710 + i * 5, shadow=True)
                # Vintage oval silhouette/portrait icon
                draw_chibi_character(
                    img, cx, by0 + bh * 0.42, size=88 * min(1.0, cp),
                    role=str(card.get("role", "economist")),
                    expression=str(card.get("expression", "think")),
                    t=t + i * 0.6, enter_p=1.0,
                )
                name = str(card.get("name", ""))
                year = str(card.get("year", ""))
                nf = fit_text_font(d, "bold", name, bw - 18, 22, 13)
                ntw = d.textlength(name, font=nf)
                d.text((cx - ntw * 0.5, by0 + bh * 0.70), name, font=nf, fill=INK)
                if year:
                    yf = fit_text_font(d, "regular", year, bw - 18, 16, 12)
                    ytw = d.textlength(year, font=yf)
                    d.text((cx - ytw * 0.5, by0 + bh * 0.84), year, font=yf, fill=INK_SOFT)

            # Converging arrow down to central synthesis thesis box
            ap = sub_progress(p, 0.36 + i * 0.08, 0.22)
            sd.arrow((cx, y0 + ch + 10), (W * 0.5 + (i - (n - 1) / 2) * 70, thesis_y - 46),
                     progress=ap, color=(224, 82, 77), width=4, seed=740 + i)

        thesis = str(cfg.get("thesis", cfg.get("citation", "Quy luật của cuộc chơi quyết định kết quả")) or "")
        if thesis:
            sd.title_banner(thesis, W, thesis_y, sub_progress(p, 0.52, 0.25), fill=(240, 198, 70), seed=760, max_w_ratio=0.76)
        return

    # Single featured archival document / photo / portrait card
    card = cards[0] if cards else cfg
    fx0, fy0, fx1, fy1 = W * 0.10, H * 0.20, W * 0.50, H * 0.76
    fp = ease_out_back(sub_progress(p, 0.05, 0.25), 1.1)
    if fp > 0.05:
        sd.rect((fx0, fy0, fx1, fy1), fill=(242, 234, 214), outline=INK, width=4, seed=770, shadow=True)
        if asset_img is not None:
            inner_w, inner_h = int(fx1 - fx0 - 20), int(fy1 - fy0 - 54)
            sepia = _to_sepia(asset_img).resize((max(4, inner_w), max(4, inner_h)), Image.LANCZOS)
            img.paste(sepia, (int(fx0 + 10), int(fy0 + 10)))
            d.rectangle([fx0 + 10, fy0 + 10, fx0 + 10 + inner_w, fy0 + 10 + inner_h], outline=INK, width=2)
        else:
            # Vintage illustrated patent/portrait card
            icon = str(card.get("icon", "patent"))
            draw_sketch_icon(sd, icon, (fx0 + fx1) * 0.5, (fy0 + fy1) * 0.46, size=185, accent=(240, 198, 70), seed=775)
        cite = str(card.get("citation", card.get("year", "Tư liệu lịch sử")) or "")
        cf = fit_text_font(d, "serif", cite, fx1 - fx0 - 24, 18, 12)
        ctw = d.textlength(cite, font=cf)
        d.text(((fx0 + fx1) * 0.5 - ctw * 0.5, fy1 - 36), cite, font=cf, fill=INK_SOFT)

    # Right-side narrative breakdown card
    rx0, ry0, rx1, ry1 = W * 0.55, H * 0.24, W * 0.90, H * 0.72
    year_badge = str(card.get("year", "") or "").strip()
    if year_badge:
        yb_p = sub_progress(p, 0.14, 0.20)
        if yb_p > 0.05:
            sd.rounded_box((rx0, ry0, rx0 + 170, ry0 + 44), radius=10, fill=(224, 82, 77), outline=INK, width=3, shadow=True)
            yf = fit_text_font(d, "bold", year_badge, 150, 22, 14)
            ytw = d.textlength(year_badge, font=yf)
            d.text((rx0 + 85 - ytw * 0.5, ry0 + 9), year_badge, font=yf, fill=WHITE)

    headline = str(card.get("name", card.get("headline", "")) or "")
    if headline:
        hf = fit_text_font(d, "bold", headline, rx1 - rx0, 32, 18)
        h_lines = wrap_lines(d, headline, hf, rx1 - rx0, max_lines=2)
        for hi, hl in enumerate(h_lines):
            d.text((rx0, ry0 + 62 + hi * hf.size * 1.25), hl, font=hf, fill=INK)

    bullets = list(card.get("bullets") or [])[:3]
    for bi, b_txt in enumerate(bullets):
        bp = sub_progress(p, 0.28 + bi * 0.12, 0.20)
        if bp > 0.05:
            bf = fit_text_font(d, "regular", f"• {b_txt}", rx1 - rx0, 22, 14)
            blines = wrap_lines(d, f"• {b_txt}", bf, rx1 - rx0, max_lines=2)
            for li, bl in enumerate(blines):
                d.text((rx0, ry0 + 154 + bi * 64 + li * 26), bl, font=bf, fill=(*INK_SOFT, int(255 * bp)))


def _to_sepia(img: Image.Image) -> Image.Image:
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    r = np.clip(gray * 1.04 + 14, 0, 255)
    g = np.clip(gray * 0.96 + 8, 0, 255)
    b = np.clip(gray * 0.82, 0, 255)
    return Image.fromarray(np.stack([r, g, b], axis=2).astype(np.uint8))


def _render_timeline_flow(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Horizontal hand-drawn timeline with sequential milestone pop-ins."""
    title = str(cfg.get("title", "Dòng thời gian") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.11, sub_progress(p, 0.0, 0.20), seed=801)

    milestones = list(cfg.get("milestones") or [
        {"year": "1904", "label": "Khởi nguồn", "icon": "patent"},
        {"year": "1935", "label": "Thương mại hóa", "icon": "money"},
        {"year": "2026", "label": "Kinh tế số", "icon": "smartphone"},
    ])[:5]

    n = len(milestones)
    x_start, x_end = W * 0.10, W * 0.90
    y_axis = H * 0.52
    sd.arrow((x_start - 18, y_axis), (x_end + 22, y_axis), progress=sub_progress(p, 0.04, 0.55), color=INK, width=5, seed=805)

    d = sd.draw
    for i, m in enumerate(milestones):
        frac = 0.5 if n == 1 else i / (n - 1)
        mx = x_start + frac * (x_end - x_start)
        mp = ease_out_back(sub_progress(p, 0.10 + i * 0.15, 0.22), 1.3)
        if mp <= 0.05:
            continue
        col = parse_color(m.get("color"), [NAMED_COLORS["blue"], NAMED_COLORS["orange"], NAMED_COLORS["red"], NAMED_COLORS["green"], NAMED_COLORS["purple"]][i % 5])
        # Node dot on axis
        r = 12 * min(1.0, mp)
        d.ellipse([mx - r, y_axis - r, mx + r, y_axis + r], fill=col, outline=INK, width=3)

        # Icon above axis
        icon = str(m.get("icon", "calendar"))
        draw_sketch_icon(sd, icon, mx, y_axis - 110, size=88 * min(1.0, mp), accent=col, seed=820 + i)

        # Year pill
        yr = str(m.get("year", ""))
        yf = fit_text_font(d, "bold", yr, 140, 22, 13)
        ytw = d.textlength(yr, font=yf)
        sd.rounded_box((mx - ytw * 0.5 - 14, y_axis + 22, mx + ytw * 0.5 + 14, y_axis + 56), radius=10, fill=col, outline=INK, width=2, shadow=True)
        d.text((mx - ytw * 0.5, y_axis + 27), yr, font=yf, fill=WHITE if col != NAMED_COLORS["yellow"] else INK)

        # Label below year
        lbl = str(m.get("label", ""))
        max_lw = (x_end - x_start) / max(1.5, n - 0.3)
        lf = fit_text_font(d, "bold", lbl, max_lw, 20, 13)
        lines = wrap_lines(d, lbl, lf, max_lw, max_lines=2)
        for li, ln in enumerate(lines):
            ltw = d.textlength(ln, font=lf)
            d.text((mx - ltw * 0.5, y_axis + 68 + li * 25), ln, font=lf, fill=INK)

    takeaway = str(cfg.get("takeaway", "") or "").strip()
    if takeaway:
        sd.title_banner(takeaway, W, H * 0.84, sub_progress(p, 0.62, 0.24), fill=(240, 198, 70), seed=890, max_w_ratio=0.72)


def _render_trap_dilemma(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Metaphorical economic dilemma: receipt-squeeze, bear-traps, auction-phone, or balance-scale."""
    title = str(cfg.get("title", "") or "").strip()
    if title:
        sd.title_banner(title, W, H * 0.10, sub_progress(p, 0.0, 0.20), seed=901)

    variant = str(cfg.get("variant", "receipt-squeeze") or "receipt-squeeze").lower()
    d = sd.draw

    if variant == "receipt-squeeze":
        # Long unrolling receipt on left + shrinking green profit bar + sweating narrator on right
        items = list(cfg.get("items") or [
            {"label": "Phí cố định", "cost": "-8%"},
            {"label": "Phí thanh toán", "cost": "-4%"},
            {"label": "Quảng cáo đấu thầu", "cost": "-15%"},
            {"label": "Voucher ép giảm", "cost": "-10%"},
        ])[:5]
        rx0, rx1 = W * 0.24, W * 0.62
        ry0 = H * 0.21
        unroll = ease_out_cubic(sub_progress(p, 0.06, 0.45))
        full_h = 80 + len(items) * 46
        cur_h = max(60.0, full_h * unroll)
        sd.rect((rx0, ry0, rx1, ry0 + cur_h), fill=WHITE, outline=INK, width=3, seed=910, shadow=True)
        # Zigzag torn bottom edge
        zx_steps = 12
        zpts = []
        for zi in range(zx_steps + 1):
            zx = rx0 + zi * (rx1 - rx0) / zx_steps
            zy = ry0 + cur_h + (8 if zi % 2 == 0 else -4)
            zpts.append((zx, zy))
        d.line(zpts, fill=INK, width=3)

        hf = sketch_font("bold", 22)
        d.text((rx0 + 22, ry0 + 16), str(cfg.get("receiptTitle", "HÓA ĐƠN CHI PHÍ")), font=hf, fill=INK)
        sd.line((rx0 + 18, ry0 + 48), (rx1 - 18, ry0 + 48), INK_SOFT, 2, seed=912, dashed=True)

        for idx, it in enumerate(items):
            iy = ry0 + 62 + idx * 44
            if iy + 26 < ry0 + cur_h:
                lf = fit_text_font(d, "regular", str(it.get("label", "")), (rx1 - rx0) * 0.64, 20, 13)
                cf = sketch_font("bold", 20)
                d.text((rx0 + 24, iy), str(it.get("label", "")), font=lf, fill=INK)
                c_txt = str(it.get("cost", ""))
                ctw = d.textlength(c_txt, font=cf)
                d.text((rx1 - 24 - ctw, iy), c_txt, font=cf, fill=(224, 82, 77))

        # Shrinking profit meter at bottom
        py0 = H * 0.75
        bar_full = W * 0.46
        rem_ratio = max(0.08, 1.0 - 0.84 * ease_in_out_quad(sub_progress(p, 0.22, 0.55)))
        sd.rect((W * 0.24, py0, W * 0.24 + bar_full, py0 + 38), fill=(224, 82, 77, 50), outline=INK, width=3, seed=920)
        sd.rect((W * 0.24, py0, W * 0.24 + bar_full * rem_ratio, py0 + 38), fill=(82, 183, 101), outline=INK, width=3, seed=921)
        pl = str(cfg.get("profitLabel", "Lợi nhuận còn lại"))
        pf = sketch_font("bold", 20)
        d.text((W * 0.24, py0 - 30), f"{pl}: {int(rem_ratio * 100)}%", font=pf, fill=INK)

        draw_chibi_character(img, W * 0.80, H * 0.58, size=175, role="narrator", expression="nervous", t=t, enter_p=sub_progress(p, 0.1, 0.25), flip=True, talking=True)

    elif variant == "bear-traps":
        # Central prize/box flanked by two snapping bottleneck traps
        center_lbl = str(cfg.get("centerLabel", "DOANH THU"))
        left_lbl = str(cfg.get("leftLabel", "Bẫy Mặt Bằng"))
        right_lbl = str(cfg.get("rightLabel", "Bẫy Thuật Toán"))
        sd.rect((W * 0.37, H * 0.32, W * 0.63, H * 0.62), fill=(240, 198, 70), outline=INK, width=4, seed=930, shadow=True)
        draw_sketch_icon(sd, "money", W * 0.5, H * 0.44, size=110, seed=931)
        cf = fit_text_font(d, "bold", center_lbl, W * 0.24, 24, 15)
        ctw = d.textlength(center_lbl, font=cf)
        d.text((W * 0.5 - ctw * 0.5, H * 0.54), center_lbl, font=cf, fill=INK)

        for idx, (tx, lbl) in enumerate([(W * 0.18, left_lbl), (W * 0.82, right_lbl)]):
            tp = ease_out_back(sub_progress(p, 0.18 + idx * 0.16, 0.24), 1.4)
            if tp > 0.05:
                draw_sketch_icon(sd, "trap", tx, H * 0.48, size=135 * min(1.0, tp), seed=940 + idx)
                lf = fit_text_font(d, "bold", lbl, W * 0.24, 22, 14)
                ltw = d.textlength(lbl, font=lf)
                sd.rounded_box((tx - ltw * 0.5 - 14, H * 0.63, tx + ltw * 0.5 + 14, H * 0.70), radius=10, fill=(224, 82, 77), outline=INK, width=2, shadow=True)
                d.text((tx - ltw * 0.5, H * 0.646), lbl, font=lf, fill=WHITE)
                sd.arrow((tx + (84 if idx == 0 else -84), H * 0.48), (W * (0.36 if idx == 0 else 0.64), H * 0.48),
                         progress=sub_progress(p, 0.32 + idx * 0.14, 0.20), color=(224, 82, 77), width=4, seed=945 + idx)

    elif variant == "auction-phone":
        # Center smartphone flanked by competing chibi bidders lifting cash + dropping red auction banner
        draw_sketch_icon(sd, "smartphone", W * 0.50, H * 0.52, size=220, accent=(240, 198, 70), seed=950)
        draw_chibi_character(img, W * 0.18, H * 0.62, size=155, role="narrator", expression="nervous", t=t, enter_p=sub_progress(p, 0.08, 0.22), flip=False, talking=True, speech_bubble=str(cfg.get("leftBid", "Trả 15%!")))
        draw_chibi_character(img, W * 0.82, H * 0.62, size=155, role="friend", expression="shocked", t=t + 0.3, enter_p=sub_progress(p, 0.18, 0.22), flip=True, talking=False, speech_bubble=str(cfg.get("rightBid", "Tôi trả 25%!")))
        sd.arrow((W * 0.27, H * 0.52), (W * 0.41, H * 0.48), progress=sub_progress(p, 0.28, 0.22), color=(82, 183, 101), width=4, curve=-24, dashed=True, seed=955)
        sd.arrow((W * 0.73, H * 0.52), (W * 0.59, H * 0.48), progress=sub_progress(p, 0.36, 0.22), color=(82, 183, 101), width=4, curve=24, dashed=True, seed=956)
        stamp = str(cfg.get("stamp", "ĐẤU GIÁ QUẢNG CÁO"))
        sd.rubber_stamp(stamp, W * 0.50, H * 0.30, sub_progress(p, 0.48, 0.42), angle_deg=-5.0)

    else:
        # balance-scale: tipping balance beam comparing two economic forces
        left_lbl = str(cfg.get("leftLabel", "Công sức lao động"))
        right_lbl = str(cfg.get("rightLabel", "Đặc quyền sở hữu"))
        tilt_deg = float(cfg.get("tiltDeg", 14.0) or 14.0) * ease_in_out_quad(sub_progress(p, 0.18, 0.55))
        piv_x, piv_y = W * 0.5, H * 0.48
        # Stand
        d.polygon([(piv_x - 36, H * 0.74), (piv_x, piv_y), (piv_x + 36, H * 0.74)], fill=(156, 114, 78), outline=INK, width=3)
        d.rectangle([piv_x - 90, H * 0.74, piv_x + 90, H * 0.78], fill=(156, 114, 78), outline=INK, width=3)
        # Tilting beam
        rad = math.radians(tilt_deg)
        half_b = W * 0.24
        lx, ly = piv_x - math.cos(rad) * half_b, piv_y - math.sin(rad) * half_b
        rx, ry = piv_x + math.cos(rad) * half_b, piv_y + math.sin(rad) * half_b
        sd.line((lx, ly), (rx, ry), INK, 7, seed=970)
        d.ellipse([piv_x - 10, piv_y - 10, piv_x + 10, piv_y + 10], fill=(240, 198, 70), outline=INK, width=3)
        for sx, sy, lbl, col in [(lx, ly, left_lbl, (82, 183, 101)), (rx, ry, right_lbl, (224, 82, 77))]:
            sd.line((sx, sy), (sx, sy + 64), INK, 3, seed=975)
            sd.rounded_box((sx - 125, sy + 58, sx + 125, sy + 120), radius=12, fill=col, outline=INK, width=3, shadow=True)
            lf = fit_text_font(d, "bold", lbl, 224, 21, 13)
            ltw = d.textlength(lbl, font=lf)
            d.text((sx - ltw * 0.5, sy + 76), lbl, font=lf, fill=WHITE)


def _render_quote_highlight(img: Image.Image, sd: SketchDraw, cfg: dict, t: float, p: float, W: int, H: int) -> None:
    """Editorial quote / thesis card with sweeping yellow highlighter OR historical word-fade."""
    eyebrow = str(cfg.get("eyebrow", "") or "").strip()
    quote = str(cfg.get("quote", cfg.get("title", "")) or "").strip()
    highlight_word = str(cfg.get("highlightWord", "") or "").strip()
    fade_to_word = str(cfg.get("fadeToWord", "") or "").strip()
    attribution = str(cfg.get("attribution", "") or "").strip()
    d = sd.draw

    if eyebrow:
        sd.title_banner(eyebrow, W, H * 0.16, sub_progress(p, 0.0, 0.20), fill=(240, 198, 70), seed=1001)

    # Large crisp editorial quote card
    bx0, by0, bx1, by1 = W * 0.12, H * 0.27, W * 0.88, H * 0.68
    sd.rect((bx0, by0, bx1, by1), fill=PAPER_CARD, outline=INK, width=4, seed=1010, shadow=True)

    f_q = fit_text_font(d, "serif", quote, (bx1 - bx0) * 1.9, 36, 20)
    lines = wrap_lines(d, quote, f_q, bx1 - bx0 - 90, max_lines=4)
    lh = f_q.size * 1.42
    y_cur = (by0 + by1) * 0.5 - len(lines) * lh * 0.5

    sweep_p = ease_out_cubic(sub_progress(p, 0.22, 0.40))
    fade_p = ease_in_out_quad(sub_progress(p, 0.45, 0.40)) if fade_to_word else 0.0

    for li, line in enumerate(lines):
        tw = d.textlength(line, font=f_q)
        x_start = (W - tw) * 0.5
        if fade_to_word:
            words = line.split()
            xc = x_start
            for w in words:
                is_keep = fade_to_word.lower() in w.lower()
                alpha = 255 if is_keep else int(255 * max(0.10, 1.0 - fade_p * 0.90))
                col = (224, 82, 77, 255) if (is_keep and fade_p > 0.25) else (*INK, alpha)
                if is_keep and fade_p > 0.20:
                    ww = d.textlength(w, font=f_q)
                    d.rectangle([xc - 6, y_cur + 2, xc + ww + 6, y_cur + f_q.size + 6], fill=(240, 198, 70, int(190 * fade_p)))
                d.text((xc, y_cur), w, font=f_q, fill=col)
                xc += d.textlength(w + " ", font=f_q)
        else:
            # Optional yellow marker highlighter sweep behind the highlight line/word
            if highlight_word and highlight_word.lower() in line.lower():
                idx_sub = line.lower().find(highlight_word.lower())
                pre_w = d.textlength(line[:idx_sub], font=f_q)
                sub_w = d.textlength(line[idx_sub:idx_sub + len(highlight_word)], font=f_q)
                d.rectangle([x_start + pre_w - 6, y_cur + 4, x_start + pre_w + sub_w * sweep_p + 6, y_cur + f_q.size + 6],
                            fill=(240, 198, 70, 170))
            elif not highlight_word and li == len(lines) - 1:
                d.rectangle([x_start - 8, y_cur + 4, x_start + tw * sweep_p + 8, y_cur + f_q.size + 6],
                            fill=(240, 198, 70, 130))
            d.text((x_start, y_cur), line, font=f_q, fill=INK)
        y_cur += lh

    if attribution:
        af = fit_text_font(d, "regular", f"— {attribution}", bx1 - bx0 - 80, 21, 14)
        atw = d.textlength(f"— {attribution}", font=af)
        d.text((bx1 - 44 - atw, by1 - 44), f"— {attribution}", font=af, fill=INK_SOFT)

    chibi = cfg.get("chibi") or {"role": "narrator", "expression": "think"}
    if chibi:
        draw_chibi_character(
            img, W * 0.87, H * 0.76, size=144,
            role=str(chibi.get("role", "narrator")),
            expression=str(chibi.get("expression", "think")),
            t=t, enter_p=sub_progress(p, 0.12, 0.25), flip=True, talking=True,
        )


# ---------------------------------------------------------------------------
# Subtle Editorial Minimal Captions (Optional Clean Bottom Pill)
# ---------------------------------------------------------------------------

def draw_sketch_editorial_caption(img: Image.Image, words: Sequence[Any], t: float) -> Image.Image:
    """Clean, unobtrusive editorial documentary caption at bottom margin (never overlaps charts)."""
    if not words:
        return img
    visible = [w for w in words if w.start_sec <= t + 0.02]
    if not visible:
        return img
    # Show current natural phrase window (up to 9 words, refreshed per chunk so it reads cleanly)
    chunk_size = 9
    active_idx = len(visible) - 1
    chunk_start = (active_idx // chunk_size) * chunk_size
    chunk = words[chunk_start:min(len(words), chunk_start + chunk_size)]
    line_text = " ".join(w.word for w in chunk)

    W, H = img.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    font = fit_text_font(d, "regular", line_text, W * 0.82, max(18, int(H * 0.032)), 14)
    tw = d.textlength(line_text, font=font)
    px, py = 20, 8
    bw = tw + px * 2
    bh = font.size + py * 2
    x0 = (W - bw) * 0.5
    y0 = H * 0.945 - bh * 0.5
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=12, fill=(252, 249, 240, 218), outline=(35, 31, 32, 95), width=2)

    xc = x0 + px
    for wi, w in enumerate(chunk):
        is_cur = (chunk_start + wi) == active_idx
        col = (204, 54, 48, 255) if is_cur else (*INK, 235)
        wf = sketch_font("bold", font.size) if is_cur else font
        d.text((xc, y0 + py - 2), w.word, font=wf, fill=col)
        xc += d.textlength(w.word + " ", font=wf)

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


# ---------------------------------------------------------------------------
# Main Public Entrypoint for studio_render_engine.py
# ---------------------------------------------------------------------------

def render_sketch_essay_frame(
    scene_raw: dict,
    scene_words: Sequence[Any],
    t_global: float,
    t_scene: float,
    scene_p: float,
    W: int,
    H: int,
    asset_img: Image.Image | None = None,
) -> Image.Image:
    """Render one frame of a `sketch-economics-essay` scene."""
    sketch_cfg = dict(scene_raw.get("sketchScene") or {})
    template = str(sketch_cfg.get("template", "causal-diagram") or "causal-diagram").lower().strip()
    mood = str(sketch_cfg.get("mood", "cream") or "cream").lower().strip()

    # 6fps authentic hand-drawn line boil
    boil_step = int(t_global * 6.0) % 3
    img = get_paper_canvas(W, H, mood).copy()
    sd = SketchDraw(img, boil_step=boil_step)

    if template == "title-card":
        _render_title_card(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "monopoly-board":
        _render_monopoly_board(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "causal-diagram":
        _render_causal_diagram(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "bar-compare":
        _render_bar_compare(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "stacked-bar":
        _render_stacked_bar(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "split-compare":
        _render_split_compare(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "archival-card":
        _render_archival_card(img, sd, sketch_cfg, asset_img, t_global, scene_p, W, H)
    elif template == "timeline-flow":
        _render_timeline_flow(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "trap-dilemma":
        _render_trap_dilemma(img, sd, sketch_cfg, t_global, scene_p, W, H)
    elif template == "quote-highlight":
        _render_quote_highlight(img, sd, sketch_cfg, t_global, scene_p, W, H)
    else:
        # Sensible fallback to causal-diagram with onScreenText
        fallback = {"header": scene_raw.get("onScreenText") or "Phân tích", "nodes": [scene_raw.get("narration", "")[:48]]}
        _render_causal_diagram(img, sd, fallback, t_global, scene_p, W, H)

    # Gentle living micro-camera breathe (1.00 -> 1.028) so frames never feel frozen
    cam_mode = str(sketch_cfg.get("cameraMotion", "gentle-zoom-in") or "gentle-zoom-in")
    if cam_mode != "static":
        z = 1.0 + (0.028 * scene_p if cam_mode == "gentle-zoom-in" else 0.028 * (1.0 - scene_p))
        if z > 1.002:
            nw, nh = int(W / z), int(H / z)
            left = (W - nw) // 2
            top = (H - nh) // 2
            img = img.crop((left, top, left + nw, top + nh)).resize((W, H), Image.BILINEAR)

    # Subtle editorial subtitle pill (enabled unless explicitly set to "none")
    cap_style = str(scene_raw.get("captionStyleId", "sketch-editorial-minimal") or "sketch-editorial-minimal")
    if cap_style != "none":
        img = draw_sketch_editorial_caption(img, scene_words, t_global)

    return img
