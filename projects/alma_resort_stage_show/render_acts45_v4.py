#!/usr/bin/env python3
"""
Alma Resort Cam Ranh 32:9 Stage LED Show — Acts 4 & 5 Surgical Revision (v4)

Implements:
  1. Act 4 (45.20s - 62.35s): 100% UPPERCASE typography in Avenir Next.ttc
       - Line 2A (cumulative single line, vanish together 57.30s-57.90s):
           HAPPINESS   |   HARMONY   |   HOME
       - Line 1 (55.00s-62.30s): ALMA RESORT CAM RANH
       - Line 2B (58.15s-62.30s): YOUR HOLIDAY HOME IN CAM RANH
  2. Act 4 Logo Reveal (53.10s - 54.85s, before Line 1):
       - Real black-background fireworks clip (fireworks_burst.mp4) projected along
         Z-axis from behind toward screen (0.30x -> 1.45x).
       - Firework luminance burst dynamically masks the blurred/dispersed Alma shell
         emblem coalescing into razor-sharp glowing white-neon logo (53.20s-54.75s).
  3. Act 5 (62.35s - 79.50s):
       - Fiery molten-gold calligraphic "Welcome" (WELCOME_STROKES Catmull-Rom) in
         lower-center (y_center=70%, boxW=36% of width).
       - Full white-neon Alma lockup (alma_full_logo_white_neon.png) blooms dead-center
         directly above "Welcome" (y_center=28.5%, height=42%) when "Welcome" is nearly
         finished drawing (72.40s-74.90s), holds to 78.25s, fades to black by 79.42s.

Supports:
  --mode stills   (renders QA stills to exports/alma_resort_stage_show/qa_stills_v4/)
  --mode draft    (1280x360 @ 30fps, splices Acts 1-3 + new Acts 4-5 + audio)
  --mode master   (3840x1080 @ 30fps, splices Acts 1-3 + new Acts 4-5 + audio)
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/will/Documents/Codes/AI Video Editor")
PROJ = ROOT / "projects" / "alma_resort_stage_show"
ASSETS = PROJ / "assets"
EXPORTS = ROOT / "exports" / "alma_resort_stage_show"
QA_DIR = EXPORTS / "qa_stills_v4"

FONT_PATH = "/System/Library/Fonts/Avenir Next.ttc"
FFMPEG = str(Path.home() / ".local" / "bin" / "ffmpeg")
FFPROBE = str(Path.home() / ".local" / "bin" / "ffprobe")

EMBLEM_PATH = ASSETS / "alma_emblem_white_neon.png"
FULL_LOGO_PATH = ASSETS / "alma_full_logo_white_neon.png"
FIREWORKS_PATH = ASSETS / "fireworks_burst.mp4"
AUDIO_PATH = ASSETS / "alma_show_audio.wav"

DRAFT_SRC = EXPORTS / "alma_resort_stage_show_draft.mp4"
DRAFT_OUT = EXPORTS / "alma_resort_stage_show_draft_v4.mp4"
MASTER_SRC = EXPORTS / "alma_resort_stage_show_3840x1080.mp4"
MASTER_OUT = EXPORTS / "alma_resort_stage_show_3840x1080_v4.mp4"

FPS = 30
TOTAL_FRAMES = 2385  # 79.500s @ 30fps
ACT4_START_FRAME = 1356  # 45.200s @ 30fps
ACT4_END_SEC = 62.35
ACT5_START_SEC = 62.35

# ---------------------------------------------------------------------------
# Easing helpers (matching packages/video-v5/src/alma/types.ts)
# ---------------------------------------------------------------------------

def clamp01(x: float) -> float:
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else x)


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(x: float) -> float:
    t = clamp01(x)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(x: float) -> float:
    t = clamp01(x)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


# ---------------------------------------------------------------------------
# Exact WELCOME_STROKES Catmull-Rom calligraphy waypoints
# (from packages/video-v5/src/alma/WelcomeFinaleStage.tsx)
# ---------------------------------------------------------------------------

WELCOME_STROKES = [
    # "W"
    (52, 48, 0.70), (64, 120, 1.15), (82, 210, 1.25), (100, 274, 1.00),
    (118, 220, 0.90), (146, 148, 0.95), (162, 196, 1.10), (180, 268, 1.10),
    (202, 204, 0.95), (230, 84, 0.85),
    # connector -> "e"
    (222, 186, 0.85), (238, 248, 0.95), (268, 236, 0.90),
    # "e"
    (300, 204, 0.85), (306, 178, 0.85), (282, 174, 0.90), (268, 212, 1.00),
    (286, 254, 1.05), (326, 246, 0.95),
    # "l"
    (364, 172, 0.85), (386, 74, 0.85), (374, 54, 0.85), (356, 108, 1.05),
    (350, 208, 1.15), (366, 258, 1.05), (404, 244, 0.90),
    # "c"
    (446, 192, 0.85), (472, 174, 0.90), (446, 176, 0.95), (424, 214, 1.05),
    (442, 256, 1.05), (486, 244, 0.92),
    # "o"
    (526, 206, 0.90), (562, 176, 0.95), (590, 198, 1.00), (582, 242, 1.05),
    (544, 258, 1.05), (520, 226, 0.95), (534, 184, 0.90), (574, 186, 0.85),
    (604, 214, 0.88),
    # "m"
    (626, 182, 0.95), (642, 178, 0.98), (646, 228, 1.05), (642, 256, 1.00),
    (658, 206, 0.90), (684, 176, 0.95), (702, 192, 1.00), (702, 248, 1.05),
    (718, 206, 0.90), (744, 176, 0.95), (764, 196, 1.00), (766, 248, 1.05),
    (794, 254, 0.95),
    # "e" + flourish tail
    (836, 220, 0.90), (862, 188, 0.90), (846, 170, 0.90), (818, 192, 1.00),
    (816, 238, 1.08), (848, 260, 1.05), (904, 258, 0.90), (958, 262, 0.65),
    (992, 268, 0.30),
]


def _catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        2.0 * p1
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def build_welcome_path() -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    pts = WELCOME_STROKES
    sub = 22
    raw_x: List[float] = []
    raw_y: List[float] = []
    raw_w: List[float] = []
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        for j in range(sub):
            t = j / sub
            raw_x.append(_catmull_rom(p0[0], p1[0], p2[0], p3[0], t))
            raw_y.append(_catmull_rom(p0[1], p1[1], p2[1], p3[1], t))
            raw_w.append(p1[2] * (1.0 - t) + p2[2] * t)
    raw_x.append(pts[-1][0])
    raw_y.append(pts[-1][1])
    raw_w.append(pts[-1][2])
    xs = np.array(raw_x, dtype=np.float32)
    ys = np.array(raw_y, dtype=np.float32)
    ws = np.array(raw_w, dtype=np.float32)
    seg = np.hypot(np.diff(xs), np.diff(ys))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = cum / max(float(cum[-1]), 1e-6)
    return xs, ys, ws, s


# Precomputed ember particles matching WelcomeFinaleStage.tsx
def build_embers(count: int = 180):
    i = np.arange(count, dtype=np.float32)
    return {
        "spawn_s": (i / count) * 0.98 + 0.01,
        "vx": np.sin(i * 17.3) * 38.0,
        "vy": -24.0 - ((i * 41.0) % 48.0),
        "size": 1.6 + ((i * 23.0) % 10.0) * 0.28,
        "life": 0.78 + ((i * 31.0) % 10.0) * 0.12,
    }


# ---------------------------------------------------------------------------
# Fireworks burst clip loader (real black-background video)
# ---------------------------------------------------------------------------

def load_fireworks_frames(crop_size: int = 720) -> np.ndarray:
    """
    Decode fireworks_burst.mp4 (1920x1080 @ 30fps) cropped squarely around the
    measured primary burst centroid (cx=0.502, cy=0.398), clean black floor so
    zero amber rectangle haze ever shows over our midnight-indigo stage.
    Returns float32 array of shape (N, crop_size, crop_size, 3) in [0, 1].
    """
    # Centered square crop in 1920x1080 space around (964, 430)
    src_w, src_h = 1920, 1080
    box = 860  # covers full symmetric burst cleanly inside 1080 height
    x0 = int(round(src_w * 0.502 - box / 2))
    y0 = int(round(src_h * 0.398 - box / 2))
    x0 = max(0, min(src_w - box, x0))
    y0 = max(0, min(src_h - box, y0))

    cmd = [
        FFMPEG, "-v", "error", "-i", str(FIREWORKS_PATH),
        "-vf", f"crop={box}:{box}:{x0}:{y0},scale={crop_size}:{crop_size}:flags=lanczos",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, crop_size, crop_size, 3).astype(np.float32) / 255.0

    # Deep smooth radial circular vignette so ZERO crop edge or secondary-burst rim ever appears
    yy, xx = np.mgrid[0:crop_size, 0:crop_size].astype(np.float32)
    rn = np.hypot((xx - crop_size * 0.5) / (crop_size * 0.48), (yy - crop_size * 0.5) / (crop_size * 0.48))
    vig = np.clip((1.0 - rn) / 0.58, 0.0, 1.0)
    vig = vig * vig * (3.0 - 2.0 * vig)
    vig = vig * vig  # extra silky falloff toward outer edge

    # Clean black floor: suppress low-level warm ambient background haze while keeping jewel-like gold sparks
    cleaned = np.empty_like(arr)
    for idx in range(arr.shape[0]):
        fr = arr[idx]
        bg_floor = np.percentile(fr[::4, ::4], 45, axis=(0, 1))
        bg_floor = np.clip(bg_floor * 1.25 + 0.045, 0.06, 0.36)
        c = np.clip((fr - bg_floor[None, None, :]) / (1.0 - bg_floor[None, None, :]), 0.0, 1.0)
        # Preserve rich warm gold/amber pyrotechnic colors (avoid flat clipped white blob!)
        lum = c.max(axis=2, keepdims=True)
        spark_boost = np.power(np.clip(lum, 0.0, 1.0), 1.48)
        color_norm = c / np.maximum(lum, 1e-4)
        # Subtle warm-white incandescent tips only at very highest energy
        hot = np.clip((lum - 0.72) / 0.28, 0.0, 1.0)
        color_hot = color_norm * (1.0 - 0.35 * hot) + 0.35 * hot
        # Tint slightly richer champagne gold (less reddish-magenta shift in sRGB highlight roll-off)
        gold_bias = np.array([1.00, 0.94, 0.78], dtype=np.float32)[None, None, :]
        c = np.clip(color_hot * gold_bias * spark_boost * 0.98, 0.0, 1.0)
        cleaned[idx] = c * vig[:, :, None]
    return cleaned


# ---------------------------------------------------------------------------
# Cached stage renderer for exact resolution
# ---------------------------------------------------------------------------

def render_text_layer(
    width: int,
    height: int,
    segments: List[Tuple[str, ImageFont.FreeTypeFont, float, float, float]],
    center_y_px: float,
    glow_color_tight: Tuple[float, float, float] = (210, 232, 255),
    glow_color_wide: Tuple[float, float, float] = (130, 175, 255),
    glow_tight_strength: float = 0.65,
    glow_wide_strength: float = 0.36,
    scale_factor: float = 1.0,
) -> Tuple[np.ndarray, int, int]:
    """
    Render tracked uppercase text (optional multiple font segments on one line)
    with crisp luminous backlit neon glow as a premultiplied float32 RGBA crop (RGB in 0..1, A in 0..1).
    segments: [(text, font, tracking_px, alpha_mult, y_offset_px), ...]
    Returns: (crop_rgba_float32, x0, y0)
    """
    # Measure each glyph advance using font.getlength
    seg_layouts = []
    total_w = 0.0
    max_ascent = 0
    max_descent = 0
    for txt, font, track, amul, yoff in segments:
        asc, desc = font.getmetrics()
        max_ascent = max(max_ascent, asc)
        max_descent = max(max_descent, desc)
        w = 0.0
        for ci, ch in enumerate(txt):
            w += font.getlength(ch)
            if ci < len(txt) - 1:
                w += track
        seg_layouts.append((txt, font, track, amul, yoff, w))
        total_w += w

    pad = max(18, int(round(92 * scale_factor)))
    text_h = max_ascent + max_descent
    cw = min(width, int(math.ceil(total_w)) + pad * 2)
    ch = min(height, int(math.ceil(text_h)) + pad * 2)

    x_start = int(round((width - cw) * 0.5))
    y_start = int(round(center_y_px - ch * 0.5))
    baseline_y = pad + max_ascent

    mask = Image.new("L", (cw, ch), 0)
    draw = ImageDraw.Draw(mask)

    cur_x = (cw - total_w) * 0.5
    for txt, font, track, amul, yoff, w in seg_layouts:
        fill_val = int(round(255 * clamp01(amul)))
        x = cur_x
        for ci, ch_c in enumerate(txt):
            if fill_val > 0 and ch_c != " ":
                draw.text((x, baseline_y + yoff), ch_c, font=font, fill=fill_val, anchor="ls")
            x += font.getlength(ch_c) + (track if ci < len(txt) - 1 else 0.0)
        cur_x += w

    core_a = np.array(mask, dtype=np.float32) / 255.0
    r_tight = max(1.2, 10.5 * scale_factor)
    r_wide = max(2.5, 28.0 * scale_factor)
    g_tight = np.array(mask.filter(ImageFilter.GaussianBlur(radius=r_tight)), dtype=np.float32) / 255.0
    g_wide = np.array(mask.filter(ImageFilter.GaussianBlur(radius=r_wide)), dtype=np.float32) / 255.0

    # Additive RGB bloom + crisp pure white core
    ct = np.array(glow_color_tight, dtype=np.float32) / 255.0
    cw_c = np.array(glow_color_wide, dtype=np.float32) / 255.0
    rgb = (
        g_wide[:, :, None] * glow_wide_strength * cw_c[None, None, :]
        + g_tight[:, :, None] * glow_tight_strength * ct[None, None, :]
        + core_a[:, :, None] * 1.0
    )
    rgb = np.clip(rgb, 0.0, 1.0)
    return rgb, x_start, y_start


def paste_additive(canvas: np.ndarray, patch_rgb: np.ndarray, x0: int, y0: int, gain: float = 1.0):
    """Add patch_rgb * gain onto canvas[y0:y1, x0:x1] with boundary clipping."""
    if gain <= 0.0005:
        return
    H, W, _ = canvas.shape
    ph, pw, _ = patch_rgb.shape
    sx0 = max(0, -x0)
    sy0 = max(0, -y0)
    dx0 = max(0, x0)
    dy0 = max(0, y0)
    cw = min(pw - sx0, W - dx0)
    ch = min(ph - sy0, H - dy0)
    if cw <= 0 or ch <= 0:
        return
    canvas[dy0:dy0+ch, dx0:dx0+cw] += patch_rgb[sy0:sy0+ch, sx0:sx0+cw] * gain


def paste_alpha_rgba(canvas: np.ndarray, patch_rgba: np.ndarray, x0: int, y0: int, opacity: float = 1.0):
    """Composite straight-alpha float32 patch_rgba (0..1) onto RGB float32 canvas (0..1)."""
    if opacity <= 0.0005:
        return
    H, W, _ = canvas.shape
    ph, pw, _ = patch_rgba.shape
    sx0 = max(0, -x0)
    sy0 = max(0, -y0)
    dx0 = max(0, x0)
    dy0 = max(0, y0)
    cw = min(pw - sx0, W - dx0)
    ch = min(ph - sy0, H - dy0)
    if cw <= 0 or ch <= 0:
        return
    src = patch_rgba[sy0:sy0+ch, sx0:sx0+cw]
    a = src[:, :, 3:4] * opacity
    canvas[dy0:dy0+ch, dx0:dx0+cw] = canvas[dy0:dy0+ch, dx0:dx0+cw] * (1.0 - a) + src[:, :, :3] * a


def scale_rgba_image(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    target_w = max(1, int(round(target_w)))
    target_h = max(1, int(round(target_h)))
    return img.resize((target_w, target_h), Image.Resampling.LANCZOS)


def make_radial_glow(width: int, height: int, cx_frac: float, cy_frac: float, rx_frac: float, ry_frac: float,
                     stops: List[Tuple[float, Tuple[float, float, float, float]]]) -> np.ndarray:
    """
    Create premultiplied RGBA radial ellipse gradient float32 array in 0..1.
    stops: [(pos, (r_0_255, g_0_255, b_0_255, a_0_1)), ...]
    """
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    dx = (xx - width * cx_frac) / max(width * rx_frac, 1e-4)
    dy = (yy - height * cy_frac) / max(height * ry_frac, 1e-4)
    d = np.hypot(dx, dy)

    pos = np.array([s[0] for s in stops], dtype=np.float32)
    rs = np.array([s[1][0] / 255.0 for s in stops], dtype=np.float32)
    gs = np.array([s[1][1] / 255.0 for s in stops], dtype=np.float32)
    bs = np.array([s[1][2] / 255.0 for s in stops], dtype=np.float32)
    al = np.array([s[1][3] for s in stops], dtype=np.float32)

    r = np.interp(d, pos, rs)
    g = np.interp(d, pos, gs)
    b = np.interp(d, pos, bs)
    a = np.interp(d, pos, al)
    return np.dstack([r * a, g * a, b * a])


def make_gaussian_glow(width: int, height: int, cx_frac: float, cy_frac: float,
                       rx_frac: float, ry_frac: float, color_rgb: Tuple[float, float, float],
                       peak_alpha: float, power: float = 2.0) -> np.ndarray:
    """Butter-smooth zero-banding Gaussian/super-Gaussian radial glow (RGB float32 in 0..1)."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    dx = (xx - width * cx_frac) / max(width * rx_frac, 1e-4)
    dy = (yy - height * cy_frac) / max(height * ry_frac, 1e-4)
    d2 = dx * dx + dy * dy
    w = np.exp(-np.power(np.maximum(d2, 0.0), power * 0.5) * 2.35) * peak_alpha
    col = np.array(color_rgb, dtype=np.float32) / 255.0
    return w[:, :, None] * col[None, None, :]


class AlmaStageV4Renderer:
    def __init__(self, width: int, height: int):
        self.W = width
        self.H = height
        self.s = width / 3840.0

        print(f"[Init] Building caches for {width}x{height} (scale={self.s:.4f})...")
        t0 = time.time()

        # Precompute Act 4 backdrop layers (butter-smooth zero-banding midnight indigo)
        base4 = np.full((height, width, 3), np.array([2.0, 5.0, 18.0], dtype=np.float32) / 255.0, dtype=np.float32)
        bg4_mid = make_gaussian_glow(width, height, 0.50, 0.52, 0.52, 0.66, (18, 30, 88), 0.78, power=1.85)
        side_l = make_gaussian_glow(width, height, 0.08, 0.55, 0.16, 0.58, (28, 50, 142), 0.34, power=1.9)
        side_r = make_gaussian_glow(width, height, 0.92, 0.55, 0.16, 0.58, (28, 50, 142), 0.34, power=1.9)
        self.act4_bg = np.clip(base4 + bg4_mid + side_l + side_r, 0.0, 1.0)

        # Backlit spotlight halo (silky smooth Gaussian — zero contour rings!)
        self.act4_spot = np.clip(
            make_gaussian_glow(width, height, 0.50, 0.50, 0.28, 0.42, (165, 205, 255), 0.26, power=1.9)
            + make_gaussian_glow(width, height, 0.50, 0.50, 0.42, 0.58, (80, 128, 240), 0.14, power=1.8),
            0.0, 1.0,
        )

        # Precompute Act 4 top-center emblem ignition halo
        self.logo_halo = np.clip(
            make_gaussian_glow(width, height, 0.50, 0.215, 0.09, 0.26, (255, 244, 212), 0.72, power=2.0)
            + make_gaussian_glow(width, height, 0.50, 0.215, 0.18, 0.44, (255, 190, 96), 0.34, power=1.85)
            + make_gaussian_glow(width, height, 0.50, 0.215, 0.28, 0.60, (120, 160, 255), 0.14, power=1.8),
            0.0, 1.0,
        )

        # Precompute Act 5 backdrop (butter-smooth midnight indigo)
        bg5_base = np.full((height, width, 3), np.array([2.0, 4.0, 18.0], dtype=np.float32) / 255.0, dtype=np.float32)
        bg5_mid = make_gaussian_glow(width, height, 0.50, 0.52, 0.50, 0.70, (18, 28, 86), 0.76, power=1.85)
        bg5_sl = make_gaussian_glow(width, height, 0.06, 0.52, 0.15, 0.62, (34, 48, 152), 0.32, power=1.9)
        bg5_sr = make_gaussian_glow(width, height, 0.94, 0.52, 0.15, 0.62, (34, 48, 152), 0.32, power=1.9)
        self.act5_bg = np.clip(bg5_base + bg5_mid + bg5_sl + bg5_sr, 0.0, 1.0)

        # Subtle cool-white atmospheric halo behind Act 5 full white Alma logo
        self.act5_logo_halo = np.clip(
            make_gaussian_glow(width, height, 0.50, 0.285, 0.15, 0.28, (205, 228, 255), 0.22, power=1.9)
            + make_gaussian_glow(width, height, 0.50, 0.285, 0.26, 0.44, (90, 134, 240), 0.10, power=1.8),
            0.0, 1.0,
        )

        # Load fonts (macOS native Avenir Next.ttc)
        # Verified indices: 2=Demi Bold, 5=Medium, 10=Ultra Light
        sz_l1 = max(12, int(round(134 * self.s)))
        sz_trio = max(12, int(round(114 * self.s)))
        sz_pipe = max(10, int(round(92 * self.s)))
        sz_tag = max(12, int(round(104 * self.s)))

        self.font_l1 = ImageFont.truetype(FONT_PATH, sz_l1, index=2)
        self.font_trio = ImageFont.truetype(FONT_PATH, sz_trio, index=5)
        self.font_pipe = ImageFont.truetype(FONT_PATH, sz_pipe, index=10)
        self.font_tag = ImageFont.truetype(FONT_PATH, sz_tag, index=5)

        # Pre-render Act 4 Line 1: ALMA RESORT CAM RANH
        self.l1_patch, self.l1_x0, self.l1_y0 = render_text_layer(
            width, height,
            [("ALMA RESORT CAM RANH", self.font_l1, 0.065 * sz_l1, 1.0, 0.0)],
            center_y_px=height * 0.495,
            glow_color_tight=(225, 240, 255),
            glow_color_wide=(130, 180, 255),
            glow_tight_strength=0.72,
            glow_wide_strength=0.40,
            scale_factor=self.s,
        )

        # Pre-render Act 4 Line 2B: YOUR HOLIDAY HOME IN CAM RANH
        self.tag_patch, self.tag_x0, self.tag_y0 = render_text_layer(
            width, height,
            [("YOUR HOLIDAY HOME IN CAM RANH", self.font_tag, 0.065 * sz_tag, 1.0, 0.0)],
            center_y_px=height * 0.735,
            glow_color_tight=(210, 232, 255),
            glow_color_wide=(130, 175, 255),
            glow_tight_strength=0.65,
            glow_wide_strength=0.35,
            scale_factor=self.s,
        )

        # Pre-compute fixed horizontal layout for trio: HAPPINESS  |  HARMONY  |  HOME
        track_trio = 0.095 * sz_trio
        gap_px = 56.0 * self.s
        def word_w(w: str, fnt: ImageFont.FreeTypeFont, tr: float) -> float:
            return sum(fnt.getlength(c) for c in w) + tr * max(0, len(w) - 1)

        w_hap = word_w("HAPPINESS", self.font_trio, track_trio)
        w_pipe = word_w("|", self.font_pipe, 0.0)
        w_har = word_w("HARMONY", self.font_trio, track_trio)
        w_hom = word_w("HOME", self.font_trio, track_trio)
        trio_total_w = w_hap + gap_px + w_pipe + gap_px + w_har + gap_px + w_pipe + gap_px + w_hom
        tx0 = (width - trio_total_w) * 0.5
        self.trio_y = height * 0.735

        def make_positioned_word(txt: str, fnt: ImageFont.FreeTypeFont, tr: float, x_left: float,
                                 w_val: float, glow_mult: float = 1.0, y_shift: float = 0.0):
            pad = max(18, int(round(92 * self.s)))
            asc, desc = fnt.getmetrics()
            cw = int(math.ceil(w_val)) + pad * 2
            ch = asc + desc + pad * 2
            mask = Image.new("L", (cw, ch), 0)
            draw = ImageDraw.Draw(mask)
            cx = float(pad)
            by = pad + asc + y_shift
            for ci, ch_c in enumerate(txt):
                draw.text((cx, by), ch_c, font=fnt, fill=255, anchor="ls")
                cx += fnt.getlength(ch_c) + (tr if ci < len(txt) - 1 else 0.0)
            core_a = np.array(mask, dtype=np.float32) / 255.0
            gt = np.array(mask.filter(ImageFilter.GaussianBlur(radius=max(1.2, 10.5 * self.s))), dtype=np.float32) / 255.0
            gw = np.array(mask.filter(ImageFilter.GaussianBlur(radius=max(2.5, 28.0 * self.s))), dtype=np.float32) / 255.0
            rgb = (
                gw[:, :, None] * (0.34 * glow_mult) * np.array([130, 175, 255], dtype=np.float32)[None, None, :] / 255.0
                + gt[:, :, None] * (0.65 * glow_mult) * np.array([210, 232, 255], dtype=np.float32)[None, None, :] / 255.0
                + core_a[:, :, None]
            )
            px = int(round(x_left - pad))
            py = int(round(self.trio_y - ch * 0.5))
            return np.clip(rgb, 0.0, 1.0), px, py, cx, w_val

        p = tx0
        self.trio_hap = make_positioned_word("HAPPINESS", self.font_trio, track_trio, p, w_hap, 1.0)
        p += w_hap + gap_px
        self.trio_p1 = make_positioned_word("|", self.font_pipe, 0.0, p, w_pipe, 0.45, y_shift=-4.0 * self.s)
        p += w_pipe + gap_px
        self.trio_har = make_positioned_word("HARMONY", self.font_trio, track_trio, p, w_har, 1.0)
        p += w_har + gap_px
        self.trio_p2 = make_positioned_word("|", self.font_pipe, 0.0, p, w_pipe, 0.45, y_shift=-4.0 * self.s)
        p += w_pipe + gap_px
        self.trio_hom = make_positioned_word("HOME", self.font_trio, track_trio, p, w_hom, 1.0)

        # Load Alma white-neon shell emblem (Act 4)
        self.emblem_src = Image.open(EMBLEM_PATH).convert("RGBA")
        # Base displayed size matching AlmaTypographyStage.tsx (310x295 slightly boosted for crisp presence)
        self.emb_base_w = max(32, int(round(330 * self.s)))
        self.emb_base_h = max(30, int(round(330 * self.s * (self.emblem_src.height / self.emblem_src.width))))
        self.emb_cx = width * 0.50
        self.emb_cy = height * 0.215
        emb_locked = scale_rgba_image(self.emblem_src, self.emb_base_w, self.emb_base_h)
        self.emb_locked_rgba = np.array(emb_locked, dtype=np.float32) / 255.0

        # Also prepare high-res emblem alpha + white image for firework reveal blur/coalesce
        # Padded working square so GaussianBlur never clips
        self.emb_work_size = max(128, int(round(max(self.emb_base_w, self.emb_base_h) * 1.65)))
        self.emb_pad_src = Image.new("RGBA", (self.emb_work_size, self.emb_work_size), (0, 0, 0, 0))
        ew_hi = int(round(self.emb_base_w * 1.15))
        eh_hi = int(round(self.emb_base_h * 1.15))
        self.emb_hi_img = self.emblem_src.resize((ew_hi, eh_hi), Image.Resampling.LANCZOS)

        # Load full white-neon Alma logo (Act 5)
        self.full_logo_src = Image.open(FULL_LOGO_PATH).convert("RGBA")
        self.fl_base_h = max(48, int(round(height * 0.42)))
        self.fl_base_w = max(64, int(round(self.fl_base_h * (self.full_logo_src.width / self.full_logo_src.height))))
        self.fl_cx = width * 0.50
        self.fl_cy = height * 0.285
        fl_locked = scale_rgba_image(self.full_logo_src, self.fl_base_w, self.fl_base_h)
        self.fl_locked_rgba = np.array(fl_locked, dtype=np.float32) / 255.0

        # Load real fireworks burst video frames (pre-cropped square)
        fw_res = 480 if width <= 1920 else 900
        self.fw_frames = load_fireworks_frames(crop_size=fw_res)
        self.fw_res = fw_res

        # Precompute Act 5 "Welcome" spline & embers
        self.wx, self.wy, self.ww, self.ws = build_welcome_path()
        self.embers = build_embers(180)
        # Position lower-center so full white logo sits cleanly above with generous gap
        self.w_box_w = width * 0.36
        self.w_box_h = self.w_box_w * 0.34
        self.w_ox = (width - self.w_box_w) * 0.5
        self.w_oy = height * 0.70 - self.w_box_h * 0.5
        self.w_sx = self.w_box_w / 1000.0
        self.w_sy = self.w_box_h / 340.0
        # Stroke scale relative to WelcomeFinaleStage's cw=2560 canvas
        self.w_stroke_s = width / 2560.0
        # Precompute screen coords for Welcome path
        self.w_px = self.w_ox + self.wx * self.w_sx
        self.w_py = self.w_oy + self.wy * self.w_sy

        print(f"[Init] Ready in {time.time()-t0:.2f}s (fw_frames={len(self.fw_frames)} @ {fw_res}px)")

    # -----------------------------------------------------------------------
    # Helper: scale & blit centered RGBA patch onto canvas
    # -----------------------------------------------------------------------
    def _blit_scaled_rgba(self, canvas: np.ndarray, src_img: Image.Image, cx: float, cy: float,
                          base_w: int, base_h: int, scale: float, opacity: float,
                          precomputed: np.ndarray | None = None):
        if opacity <= 0.002 or scale <= 0.01:
            return
        if precomputed is not None and abs(scale - 1.0) < 0.002:
            patch = precomputed
            ph, pw, _ = patch.shape
        else:
            pw = max(2, int(round(base_w * scale)))
            ph = max(2, int(round(base_h * scale)))
            patch = np.array(src_img.resize((pw, ph), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        x0 = int(round(cx - pw * 0.5))
        y0 = int(round(cy - ph * 0.5))
        paste_alpha_rgba(canvas, patch, x0, y0, opacity)

    # -----------------------------------------------------------------------
    # Render single Act 4 frame (45.20s - 62.35s)
    # -----------------------------------------------------------------------
    def render_act4(self, t: float) -> np.ndarray:
        W, H = self.W, self.H
        frame = np.zeros((H, W, 3), dtype=np.float32)

        haze_in = smoothstep(45.50, 48.20, t)
        haze_out = 1.0 - smoothstep(62.20, 62.55, t)
        stage_op = haze_in * haze_out
        if stage_op <= 0.001:
            return frame

        frame += self.act4_bg * stage_op

        # Trio timing (cumulative on ONE line, vanish together at 57.30-57.90)
        trio_out = 1.0 - smoothstep(57.30, 57.90, t)
        w1_in = smoothstep(48.85, 49.40, t)
        w2_in = smoothstep(50.40, 50.95, t)
        w3_in = smoothstep(51.95, 52.50, t)
        w1_a = w1_in * trio_out
        w2_a = w2_in * trio_out
        w3_a = w3_in * trio_out

        # Logo reveal timing (53.10s - 54.85s firework Z-axis burst -> razor-sharp lock)
        final_out = 1.0 - smoothstep(61.95, 62.35, t)
        logo_active = (t >= 53.10) and (final_out > 0.002)

        # Line 1 timing (55.00s - 62.30s)
        l1_in = smoothstep(55.00, 55.65, t)
        l1_a = l1_in * final_out

        # Line 2B tagline timing (58.15s - 62.30s)
        tag_in = smoothstep(58.15, 58.85, t)
        tag_a = tag_in * final_out

        # Reactive backlit spotlight blooms behind each entrance cue
        burst_glow = max(
            smoothstep(48.80, 49.25, t) * (1.0 - smoothstep(49.50, 50.20, t)),
            smoothstep(50.35, 50.80, t) * (1.0 - smoothstep(51.00, 51.70, t)),
            smoothstep(51.90, 52.35, t) * (1.0 - smoothstep(52.60, 53.30, t)),
            smoothstep(53.15, 53.65, t) * (1.0 - smoothstep(54.15, 54.90, t)),
            smoothstep(54.95, 55.40, t) * (1.0 - smoothstep(55.80, 56.90, t)),
            smoothstep(58.10, 58.60, t) * (1.0 - smoothstep(59.00, 60.40, t)),
        ) * 0.58
        active_pres = clamp01(max(w1_a, 1.0 if logo_active else 0.0, l1_a, tag_a))
        frame += self.act4_spot * clamp01((0.20 * active_pres + burst_glow) * stage_op)

        # --- TOP CENTER: Firework Z-Axis Burst -> Glowing White-Neon Alma Emblem ---
        if logo_active:
            fw_start = 53.10
            fw_fade_out = 1.0 - smoothstep(54.35, 55.05, t)
            fw_patch_scaled = None
            fw_pos = None

            if fw_start <= t <= 55.15 and fw_fade_out > 0.002:
                # Sample real firework clip starting right at ignition/explosion burst
                fw_t = 0.28 + (t - fw_start) * 0.85
                fw_f = fw_t * 30.0
                i0 = min(len(self.fw_frames) - 1, max(0, int(math.floor(fw_f))))
                i1 = min(len(self.fw_frames) - 1, i0 + 1)
                frac = fw_f - i0
                fw_raw = self.fw_frames[i0] * (1.0 - frac) + self.fw_frames[i1] * frac

                # Z-axis dramatic forward burst: 0.30x -> 1.38x
                u_fw = clamp01((t - fw_start) / 1.90)
                fw_scale = 0.30 + (1.38 - 0.30) * ease_out_cubic(u_fw)
                fw_disp = max(16, int(round(H * 0.72 * fw_scale)))

                fw_u8 = np.clip(fw_raw * 255.0, 0, 255).astype(np.uint8)
                fw_img = Image.fromarray(fw_u8, mode="RGB").resize((fw_disp, fw_disp), Image.Resampling.BILINEAR)
                fw_patch_scaled = np.array(fw_img, dtype=np.float32) / 255.0

                # Subtle shockwave center-clearing after 53.75s so coalescing emblem emerges HEROICALLY
                # through the expanding ring of golden fireworks instead of disappearing behind a white flash!
                clear_amt = smoothstep(53.65, 54.30, t) * 0.72
                if clear_amt > 0.01:
                    yy_f, xx_f = np.mgrid[0:fw_disp, 0:fw_disp].astype(np.float32)
                    rn_f = np.hypot((xx_f - fw_disp * 0.5) / (fw_disp * 0.22), (yy_f - fw_disp * 0.5) / (fw_disp * 0.22))
                    hole = 1.0 - clear_amt * np.exp(-rn_f * rn_f * 1.45)
                    fw_patch_scaled = fw_patch_scaled * hole[:, :, None]

                fx0 = int(round(self.emb_cx - fw_disp * 0.5))
                fy0 = int(round(self.emb_cy - fw_disp * 0.5))
                fw_pos = (fx0, fy0)

                # Radial ignition glow behind the emblem
                ign_in = smoothstep(53.10, 53.35, t)
                ign_out = 1.0 - smoothstep(53.85, 54.75, t)
                frame += self.logo_halo * (ign_in * ign_out * 0.85)

                # Project firework burst behind emblem along Z-axis (additive)
                fw_gain = smoothstep(53.10, 53.26, t) * fw_fade_out * 0.96
                paste_additive(frame, fw_patch_scaled, fx0, fy0, fw_gain)

            # Emblem reveal & coalesce (53.20s - 54.85s -> solid lock through 62.30s)
            if t >= 53.20:
                if t >= 54.85:
                    # Crisp locked razor-sharp white-neon emblem
                    self._blit_scaled_rgba(
                        frame, self.emblem_src, self.emb_cx, self.emb_cy,
                        self.emb_base_w, self.emb_base_h, 1.0, final_out,
                        precomputed=self.emb_locked_rgba,
                    )
                else:
                    # Z-axis scale: 0.42 -> 1.12 (53.20-54.25) -> 1.00 (54.25-54.80)
                    if t <= 54.25:
                        u_sc = ease_out_cubic(clamp01((t - 53.20) / 1.05))
                        emb_scale = 0.42 + (1.12 - 0.42) * u_sc
                    else:
                        u_st = smoothstep(54.25, 54.80, t)
                        emb_scale = 1.12 + (1.00 - 1.12) * u_st

                    # Blur radius: 18px (@3840w) -> 0px by 54.75s
                    u_sharp = ease_out_cubic(clamp01((t - 53.20) / 1.55))
                    blur_r = 18.0 * self.s * ((1.0 - u_sharp) ** 1.35)

                    ew = max(8, int(round(self.emb_base_w * emb_scale)))
                    eh = max(8, int(round(self.emb_base_h * emb_scale)))
                    pad_e = max(8, int(math.ceil(blur_r * 3.0)) + 8)
                    cw_e = ew + pad_e * 2
                    ch_e = eh + pad_e * 2
                    work = Image.new("RGBA", (cw_e, ch_e), (0, 0, 0, 0))
                    work.paste(self.emblem_src.resize((ew, eh), Image.Resampling.LANCZOS), (pad_e, pad_e))
                    if blur_r > 0.25:
                        work = work.filter(ImageFilter.GaussianBlur(radius=blur_r))

                    work_arr = np.array(work, dtype=np.float32) / 255.0
                    ex0 = int(round(self.emb_cx - cw_e * 0.5))
                    ey0 = int(round(self.emb_cy - ch_e * 0.5))

                    # Firework luminance dynamic reveal mask (53.20s - 54.25s)
                    solid_reveal = smoothstep(53.38, 54.20, t)
                    if fw_patch_scaled is not None and solid_reveal < 0.999:
                        fx0, fy0 = fw_pos
                        fw_lum = np.zeros((ch_e, cw_e), dtype=np.float32)
                        ix0 = max(ex0, fx0)
                        iy0 = max(ey0, fy0)
                        ix1 = min(ex0 + cw_e, fx0 + fw_patch_scaled.shape[1])
                        iy1 = min(ey0 + ch_e, fy0 + fw_patch_scaled.shape[0])
                        if ix1 > ix0 and iy1 > iy0:
                            sub_fw = fw_patch_scaled[iy0 - fy0:iy1 - fy0, ix0 - fx0:ix1 - fx0]
                            fw_lum[iy0 - ey0:iy1 - ey0, ix0 - ex0:ix1 - ex0] = sub_fw.max(axis=2)
                        mask_blur_r = max(2.0, 14.0 * self.s)
                        fw_m = np.array(
                            Image.fromarray(np.clip(fw_lum * 255.0, 0, 255).astype(np.uint8), mode="L")
                            .filter(ImageFilter.GaussianBlur(radius=mask_blur_r)),
                            dtype=np.float32,
                        ) / 255.0
                        fw_m = np.clip(fw_m * 3.0, 0.0, 1.0)
                        yy_e, xx_e = np.mgrid[0:ch_e, 0:cw_e].astype(np.float32)
                        rn_e = np.hypot((xx_e - cw_e * 0.5) / (cw_e * 0.44), (yy_e - ch_e * 0.5) / (ch_e * 0.44))
                        wave_r = smoothstep(53.20, 54.15, t) * 1.50
                        radial_m = np.clip((wave_r - rn_e) / 0.35, 0.0, 1.0)
                        reveal_m = np.clip(np.maximum(solid_reveal, fw_m * 0.92 * (0.45 + 0.55 * radial_m)), 0.0, 1.0)
                        warm_mix = (1.0 - smoothstep(53.45, 54.25, t)) * 0.34
                        work_arr[:, :, 0] = work_arr[:, :, 0] * (1.0 - warm_mix) + 1.0 * warm_mix
                        work_arr[:, :, 1] = work_arr[:, :, 1] * (1.0 - warm_mix) + 0.92 * warm_mix
                        work_arr[:, :, 2] = work_arr[:, :, 2] * (1.0 - warm_mix) + 0.72 * warm_mix
                        work_arr[:, :, 3] *= reveal_m

                    paste_alpha_rgba(frame, work_arr, ex0, ey0, final_out)

                    # Very delicate spark wisps skimming in front of outer emblem edge (keeps center razor legible!)
                    if fw_patch_scaled is not None and 53.28 <= t <= 54.35:
                        front_gain = smoothstep(53.28, 53.50, t) * (1.0 - smoothstep(53.95, 54.35, t)) * 0.28
                        paste_additive(frame, fw_patch_scaled, fx0, fy0, front_gain)

        # --- LINE 1: ALMA RESORT CAM RANH (55.00s - 62.30s) ---
        if l1_a > 0.002:
            l1_hold = clamp01((t - 55.0) / 7.3)
            l1_scale = 0.95 + ease_out_cubic(l1_in) * 0.05 + l1_hold * 0.02
            if abs(l1_scale - 1.0) < 0.004:
                paste_additive(frame, self.l1_patch, self.l1_x0, self.l1_y0, l1_a)
            else:
                ph, pw, _ = self.l1_patch.shape
                nw = max(4, int(round(pw * l1_scale)))
                nh = max(4, int(round(ph * l1_scale)))
                im = Image.fromarray(np.clip(self.l1_patch * 255.0, 0, 255).astype(np.uint8), mode="RGB")
                im = im.resize((nw, nh), Image.Resampling.BILINEAR)
                paste_additive(
                    frame, np.array(im, dtype=np.float32) / 255.0,
                    int(round(W * 0.5 - nw * 0.5)), int(round(H * 0.495 - nh * 0.5)), l1_a,
                )

            # Delicate hairline divider between Line 1 and Line 2
            div_w = 340.0 * self.s * smoothstep(55.10, 55.80, t)
            if div_w > 2.0:
                dy = int(round(H * 0.608))
                dh = max(1, int(round(2.0 * self.s)))
                dx0 = int(round(W * 0.5 - div_w * 0.5))
                dx1 = int(round(W * 0.5 + div_w * 0.5))
                xs = np.linspace(-1.0, 1.0, max(2, dx1 - dx0), dtype=np.float32)
                prof = (1.0 - np.abs(xs)) * l1_a * 0.72
                col = np.array([220, 236, 255], dtype=np.float32) / 255.0
                if 0 <= dy and dy + dh <= H and dx0 >= 0 and dx1 <= W:
                    frame[dy:dy+dh, dx0:dx1] += prof[None, :, None] * col[None, None, :]

        # --- LINE 2A: HAPPINESS  |  HARMONY  |  HOME (single line, cumulative, vanish ALL together) ---
        if trio_out > 0.002 and w1_in > 0.002:
            for item, a, vin, is_pipe in [
                (self.trio_hap, w1_a, w1_in, False),
                (self.trio_p1,  w2_a * 0.55, w2_in, True),
                (self.trio_har, w2_a, w2_in, False),
                (self.trio_p2,  w3_a * 0.55, w3_in, True),
                (self.trio_hom, w3_a, w3_in, False),
            ]:
                if a <= 0.002:
                    continue
                patch, px, py, _, _ = item
                sc = 1.0 if is_pipe else (0.92 + ease_out_cubic(vin) * 0.08)
                if abs(sc - 1.0) < 0.004:
                    paste_additive(frame, patch, px, py, a)
                else:
                    ph, pw, _ = patch.shape
                    nw = max(2, int(round(pw * sc)))
                    nh = max(2, int(round(ph * sc)))
                    cx = px + pw * 0.5
                    cy = py + ph * 0.5
                    im = Image.fromarray(np.clip(patch * 255.0, 0, 255).astype(np.uint8), mode="RGB")
                    im = im.resize((nw, nh), Image.Resampling.BILINEAR)
                    paste_additive(
                        frame, np.array(im, dtype=np.float32) / 255.0,
                        int(round(cx - nw * 0.5)), int(round(cy - nh * 0.5)), a,
                    )

        # --- LINE 2B: YOUR HOLIDAY HOME IN CAM RANH (58.15s - 62.30s) ---
        if tag_a > 0.002:
            tag_scale = 0.95 + ease_out_cubic(tag_in) * 0.05
            if abs(tag_scale - 1.0) < 0.004:
                paste_additive(frame, self.tag_patch, self.tag_x0, self.tag_y0, tag_a)
            else:
                ph, pw, _ = self.tag_patch.shape
                nw = max(4, int(round(pw * tag_scale)))
                nh = max(4, int(round(ph * tag_scale)))
                im = Image.fromarray(np.clip(self.tag_patch * 255.0, 0, 255).astype(np.uint8), mode="RGB")
                im = im.resize((nw, nh), Image.Resampling.BILINEAR)
                paste_additive(
                    frame, np.array(im, dtype=np.float32) / 255.0,
                    int(round(W * 0.5 - nw * 0.5)), int(round(H * 0.735 - nh * 0.5)), tag_a,
                )

        return np.clip(frame, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # Render single Act 5 frame (62.35s - 79.50s)
    # -----------------------------------------------------------------------
    def render_act5(self, t: float) -> np.ndarray:
        W, H = self.W, self.H
        stage_in = smoothstep(62.25, 62.75, t)
        final_fade = 1.0 - smoothstep(78.25, 79.42, t)
        master_a = stage_in * final_fade
        if master_a <= 0.001:
            return np.zeros((H, W, 3), dtype=np.float32)

        frame = self.act5_bg * master_a

        # 1. Fiery Molten-Gold Calligraphic "Welcome" (62.65s - 74.60s)
        draw_start = 62.65
        draw_end = 74.60
        draw_prog = clamp01((t - draw_start) / (draw_end - draw_start))
        climax_swell = smoothstep(75.20, 76.25, t) * (1.0 - smoothstep(76.40, 78.20, t)) * 0.35
        pulse = 0.92 + 0.08 * math.sin(t * 9.5) + climax_swell

        if draw_prog > 0.001:
            max_idx = int(np.searchsorted(self.ws, draw_prog, side="right")) - 1
            max_idx = max(0, min(len(self.ws) - 1, max_idx))

            # Cropped working bbox around "Welcome" for blistering speed + clean Gaussian bloom
            pad_w = max(24, int(round(62 * self.w_stroke_s)))
            bx0 = max(0, int(math.floor(self.w_px.min())) - pad_w)
            bx1 = min(W, int(math.ceil(self.w_px.max())) + pad_w)
            by0 = max(0, int(math.floor(self.w_py.min())) - pad_w)
            by1 = min(H, int(math.ceil(self.w_py.max())) + pad_w)
            bw, bh = bx1 - bx0, by1 - by0

            pts_main = [(float(self.w_px[i] - bx0), float(self.w_py[i] - by0)) for i in range(max_idx + 1)]
            w_echo_idx = min(max_idx, int(len(self.ws) * 0.21))
            ox_e = -8.0 * self.w_stroke_s
            oy_e = -4.0 * self.w_stroke_s
            pts_echo = [(float(self.w_px[i] - bx0 + ox_e), float(self.w_py[i] - by0 + oy_e)) for i in range(w_echo_idx + 1)]

            # Supersample core stroke mask at 2x for razor-smooth bold calligraphy curves
            aa = 2
            core_img = Image.new("L", (bw * aa, bh * aa), 0)
            dc = ImageDraw.Draw(core_img)
            if len(pts_main) >= 2:
                lw_core = max(3, int(round(6.2 * self.w_stroke_s * aa)))
                pts_aa = [(x * aa, y * aa) for x, y in pts_main]
                dc.line(pts_aa, fill=255, width=lw_core, joint="curve")
                r_cap = lw_core * 0.5
                for px, py in (pts_aa[0], pts_aa[-1]):
                    dc.ellipse((px - r_cap, py - r_cap, px + r_cap, py + r_cap), fill=255)
            core_1x = core_img.resize((bw, bh), Image.Resampling.BILINEAR)

            # Echo "W" mask (2x AA)
            echo_img = Image.new("L", (bw * aa, bh * aa), 0)
            if len(pts_echo) >= 2:
                de = ImageDraw.Draw(echo_img)
                lw_ec = max(2, int(round(5.4 * self.w_stroke_s * aa)))
                de.line([(x * aa, y * aa) for x, y in pts_echo], fill=255, width=lw_ec, joint="curve")
            echo_1x = echo_img.resize((bw, bh), Image.Resampling.BILINEAR)

            # Multi-layer optical fire bloom (matches WelcomeFinaleStage.tsx bold molten-gold presence!)
            ss = max(0.35, self.w_stroke_s)
            m_core = np.array(core_1x, dtype=np.float32) / 255.0
            m_b1 = np.array(core_1x.filter(ImageFilter.GaussianBlur(radius=max(0.8, 2.8 * ss))), dtype=np.float32) / 255.0
            m_b2 = np.array(core_1x.filter(ImageFilter.GaussianBlur(radius=max(1.8, 6.8 * ss))), dtype=np.float32) / 255.0
            m_b3 = np.array(core_1x.filter(ImageFilter.GaussianBlur(radius=max(3.6, 13.5 * ss))), dtype=np.float32) / 255.0
            m_b4 = np.array(core_1x.filter(ImageFilter.GaussianBlur(radius=max(7.0, 26.0 * ss))), dtype=np.float32) / 255.0
            m_ec1 = np.array(echo_1x.filter(ImageFilter.GaussianBlur(radius=max(0.8, 2.2 * ss))), dtype=np.float32) / 255.0
            m_ec2 = np.array(echo_1x.filter(ImageFilter.GaussianBlur(radius=max(2.2, 6.5 * ss))), dtype=np.float32) / 255.0

            fire = np.zeros((bh, bw, 3), dtype=np.float32)
            # Crimson double-edge echo on "W"
            fire += m_ec2[:, :, None] * (0.42 * master_a) * np.array([255, 52, 14], dtype=np.float32)[None, None, :] / 255.0
            fire += m_ec1[:, :, None] * (0.58 * master_a) * np.array([255, 92, 28], dtype=np.float32)[None, None, :] / 255.0
            # Rich 6-layer molten gold additive bloom
            fire += m_b4[:, :, None] * (0.48 * pulse * master_a) * np.array([255, 42, 8], dtype=np.float32)[None, None, :] / 255.0
            fire += m_b3[:, :, None] * (0.82 * pulse * master_a) * np.array([255, 76, 14], dtype=np.float32)[None, None, :] / 255.0
            fire += m_b2[:, :, None] * (1.05 * pulse * master_a) * np.array([255, 138, 26], dtype=np.float32)[None, None, :] / 255.0
            fire += m_b1[:, :, None] * (1.10 * pulse * master_a) * np.array([255, 198, 72], dtype=np.float32)[None, None, :] / 255.0
            fire += m_core[:, :, None] * (1.00 * master_a) * np.array([255, 250, 224], dtype=np.float32)[None, None, :] / 255.0

            frame[by0:by1, bx0:bx1] += fire

            # Blazing spark pen-tip while writing
            tip_fade = 1.0 - smoothstep(74.40, 75.15, t)
            if tip_fade > 0.01:
                tip_x = float(self.w_px[max_idx])
                tip_y = float(self.w_py[max_idx])
                tr = max(8, int(round(52 * self.w_stroke_s)))
                tx0 = max(0, int(math.floor(tip_x - tr)))
                tx1 = min(W, int(math.ceil(tip_x + tr)) + 1)
                ty0 = max(0, int(math.floor(tip_y - tr)))
                ty1 = min(H, int(math.ceil(tip_y + tr)) + 1)
                if tx1 > tx0 and ty1 > ty0:
                    yy, xx = np.mgrid[ty0:ty1, tx0:tx1].astype(np.float32)
                    d = np.hypot(xx - tip_x, yy - tip_y) / tr
                    pos = np.array([0.0, 0.25, 0.60, 1.0], dtype=np.float32)
                    cr = np.interp(d, pos, [1.0, 1.0, 1.0, 1.0])
                    cg = np.interp(d, pos, [1.0, 0.765, 0.294, 0.15])
                    cb = np.interp(d, pos, [0.96, 0.275, 0.07, 0.0])
                    ca = np.interp(d, pos, [0.98, 0.78, 0.34, 0.0]) * tip_fade * master_a
                    frame[ty0:ty1, tx0:tx1] += np.dstack([cr * ca, cg * ca, cb * ca])

            # Drifting golden ember sparks (soft antialiased pixie dots)
            emb_layer = Image.new("L", (W, H), 0)
            de_s = ImageDraw.Draw(emb_layer)
            sp_s = self.embers["spawn_s"]
            ages = t - (draw_start + sp_s * (draw_end - draw_start))
            alive = (ages >= 0.0) & (ages <= self.embers["life"])
            if np.any(alive):
                for idx in np.where(alive)[0]:
                    age = float(ages[idx])
                    life = float(self.embers["life"][idx])
                    p_idx = min(len(self.ws) - 1, int(math.floor(sp_s[idx] * (len(self.ws) - 1))))
                    ex = float(self.w_px[p_idx]) + float(self.embers["vx"][idx]) * age * self.w_stroke_s
                    ey = float(self.w_py[p_idx]) + (float(self.embers["vy"][idx]) * age + 18.0 * age * age) * self.w_stroke_s
                    rad = max(0.9, float(self.embers["size"][idx]) * (1.0 - 0.5 * (age / life)) * self.w_stroke_s)
                    ea = int(round(255 * (1.0 - age / life) * master_a * 0.90))
                    if ea > 2 and -rad <= ex <= W + rad and -rad <= ey <= H + rad:
                        de_s.ellipse((ex - rad, ey - rad, ex + rad, ey + rad), fill=ea)
                emb_soft = emb_layer.filter(ImageFilter.GaussianBlur(radius=max(0.5, 0.8 * self.w_stroke_s)))
                emb_arr = np.array(emb_soft, dtype=np.float32) / 255.0
                frame += emb_arr[:, :, None] * np.array([255, 206, 98], dtype=np.float32)[None, None, :] / 255.0

        # 2. Wrap-around golden side-wall accent lines (71.2s - 73.6s, 2x AA smooth curves)
        side_in = smoothstep(71.20, 73.60, t) * master_a
        if side_in > 0.01:
            line_len = W * 0.068 * ease_out_cubic(side_in)
            y_line = H * 0.64
            aa_s = 2
            sl_hi = Image.new("L", (W * aa_s, H * aa_s), 0)
            ds = ImageDraw.Draw(sl_hi)
            lw_s = max(2, int(round(5.0 * self.w_stroke_s * aa_s)))
            steps = 20
            lpts = []
            rpts = []
            for k in range(steps + 1):
                u = k / steps
                p0y, p1y, p2y = y_line - 10 * self.w_stroke_s, y_line + 6 * self.w_stroke_s, y_line + 2 * self.w_stroke_s
                yv = (1 - u) ** 2 * p0y + 2 * (1 - u) * u * p1y + u ** 2 * p2y
                xv = 2 * (1 - u) * u * (line_len * 0.55) + u ** 2 * line_len
                lpts.append((xv * aa_s, yv * aa_s))
                rpts.append(((W - xv) * aa_s, yv * aa_s))
            ds.line(lpts, fill=255, width=lw_s, joint="curve")
            ds.line(rpts, fill=255, width=lw_s, joint="curve")
            sl_img = sl_hi.resize((W, H), Image.Resampling.BILINEAR)
            sl_core = np.array(sl_img, dtype=np.float32) / 255.0
            sl_glow = np.array(sl_img.filter(ImageFilter.GaussianBlur(radius=max(1.5, 6.5 * self.w_stroke_s))), dtype=np.float32) / 255.0
            frame += sl_glow[:, :, None] * (0.55 * side_in) * np.array([255, 86, 18], dtype=np.float32)[None, None, :] / 255.0
            frame += sl_core[:, :, None] * (0.94 * side_in) * np.array([255, 206, 98], dtype=np.float32)[None, None, :] / 255.0

        # 3. FULL WHITE NEON ALMA LOGO centered DIRECTLY ABOVE "Welcome"
        #    Blooms smoothly when "Welcome" is nearly finished drawing (72.40s - 74.90s)!
        logo5_in = smoothstep(72.40, 74.90, t)
        if logo5_in > 0.002:
            logo5_a = logo5_in * final_fade
            logo5_scale = 0.93 + 0.07 * ease_out_cubic(logo5_in)
            # Soft cool-white stage halo behind the full white logo
            halo_swell = 1.0 + smoothstep(74.40, 75.80, t) * (1.0 - smoothstep(76.40, 78.20, t)) * 0.30
            frame += self.act5_logo_halo * (logo5_a * halo_swell)
            self._blit_scaled_rgba(
                frame, self.full_logo_src, self.fl_cx, self.fl_cy,
                self.fl_base_w, self.fl_base_h, logo5_scale, logo5_a,
                precomputed=self.fl_locked_rgba,
            )

        return np.clip(frame, 0.0, 1.0)

    def render_frame(self, t: float) -> np.ndarray:
        if t < ACT4_END_SEC:
            out = self.render_act4(t)
        else:
            out = self.render_act5(t)
        return np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

def run_stills(width: int, height: int):
    QA_DIR.mkdir(parents=True, exist_ok=True)
    renderer = AlmaStageV4Renderer(width, height)
    times = [
        (52.6, "01_act4_trio_52_6s.png"),
        (53.6, "02_act4_fw_burst_53_6s.png"),
        (54.1, "03_act4_fw_coalesce_54_1s.png"),
        (54.8, "04_act4_logo_sharp_54_8s.png"),
        (56.2, "05_act4_line1_trio_56_2s.png"),
        (60.2, "06_act4_final_tag_60_2s.png"),
        (73.4, "07_act5_logo_bloom_73_4s.png"),
        (76.5, "08_act5_finale_hold_76_5s.png"),
    ]
    for ts, name in times:
        t0 = time.time()
        rgb = renderer.render_frame(ts)
        out_p = QA_DIR / name
        Image.fromarray(rgb, mode="RGB").save(out_p)
        print(f"[Still] t={ts:5.2f}s -> {out_p.name} ({(time.time()-t0)*1000:.0f}ms)")


def run_video(width: int, height: int, src_mp4: Path, out_mp4: Path, crf: int = 18):
    if not src_mp4.exists():
        raise FileNotFoundError(f"Source video missing: {src_mp4}")
    if not AUDIO_PATH.exists():
        raise FileNotFoundError(f"Audio wav missing: {AUDIO_PATH}")

    renderer = AlmaStageV4Renderer(width, height)
    t_start = time.time()

    # Open ffmpeg encoder receiving exact 2385 raw RGB24 frames + audio wav
    enc_cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(FPS),
        "-i", "-",
        "-i", str(AUDIO_PATH),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        "-t", "79.500",
        str(out_mp4),
    ]
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
    assert enc.stdin is not None

    # 1. Stream Acts 1-3 (exact frames 0..1355 = 1356 frames) verbatim from src_mp4
    print(f"[Video] Streaming Acts 1-3 ({ACT4_START_FRAME} frames) from {src_mp4.name}...")
    dec_cmd = [
        FFMPEG, "-v", "error", "-i", str(src_mp4),
        "-frames:v", str(ACT4_START_FRAME),
        "-vf", f"scale={width}:{height}:flags=lanczos",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
    assert dec.stdout is not None
    frame_bytes = width * height * 3
    copied = 0
    while copied < ACT4_START_FRAME:
        buf = dec.stdout.read(frame_bytes)
        if len(buf) != frame_bytes:
            raise RuntimeError(f"Short read from source at frame {copied}: got {len(buf)} bytes")
        enc.stdin.write(buf)
        copied += 1
    dec.stdout.close()
    dec.wait()
    print(f"[Video] Copied {copied} frames in {time.time()-t_start:.1f}s")

    # 2. Render Acts 4-5 (frames 1356..2384 = 1029 frames)
    n_new = TOTAL_FRAMES - ACT4_START_FRAME
    t_r0 = time.time()
    for k in range(n_new):
        f_idx = ACT4_START_FRAME + k
        t_sec = f_idx / float(FPS)
        rgb = renderer.render_frame(t_sec)
        enc.stdin.write(rgb.tobytes())
        if (k + 1) % 150 == 0 or (k + 1) == n_new:
            el = time.time() - t_r0
            fps_r = (k + 1) / max(el, 1e-3)
            print(f"[Render] {k+1}/{n_new} frames (t={t_sec:.2f}s) | {fps_r:.1f} fps | elapsed {el:.1f}s")

    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg encoder failed with exit code {rc}")
    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"[Done] Wrote {out_mp4} ({size_mb:.2f} MB) in {time.time()-t_start:.1f}s total")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["stills", "draft", "master"], required=True)
    ap.add_argument("--width", type=int, default=0)
    ap.add_argument("--height", type=int, default=0)
    args = ap.parse_args()

    if args.mode == "stills":
        w = args.width or 1280
        h = args.height or 360
        run_stills(w, h)
    elif args.mode == "draft":
        run_video(1280, 360, DRAFT_SRC, DRAFT_OUT, crf=18)
    elif args.mode == "master":
        run_video(3840, 1080, MASTER_SRC, MASTER_OUT, crf=16)


if __name__ == "__main__":
    main()
