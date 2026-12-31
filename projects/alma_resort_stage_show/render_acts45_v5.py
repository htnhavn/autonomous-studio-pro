#!/usr/bin/env python3
"""
Alma Resort Cam Ranh — 19:8 Stage LED Show v5 Renderer (Acts 4 & 5 + 19:8 Crop Splice)
---------------------------------------------------------------------------------------
Exact Aspect Ratio: 19:8 (2.375)
  - Draft:  1292 x 544 @ 30fps
  - Master: 2584 x 1088 @ 30fps

Upgrades over v4:
  1. ZERO TEXT JITTER: All text layers are pre-rendered once at exact scale=1.0 and blitted
     at fixed integer coordinates (pure smooth optical fade-in + reactive glow, rock-solid in place).
  2. ALL UPPERCASE in Act 4:
       HAPPINESS | HARMONY | HOME  (cumulative 1-line, vanish together)
       ALMA RESORT CAM RANH
       YOUR HOLIDAY HOME IN CAM RANH
  3. SLOWER ALMA-SHAPED FIREWORK REVEAL (52.20s - 55.45s, 3.25s):
       - Phase A (52.20s - 53.75s): Real firework video clip (fireworks_burst.mp4) + 950 sampled
         pyrotechnic spark trails burst outward into the EXACT SHAPE OF THE ALMA SHELL LOGO
         at 1.72x larger scale!
       - Phase B (53.75s - 55.45s): As the firework cools into dying embers ("pháo hoa tàn"),
         the giant glowing Alma-shaped embers & soft silhouette contract/shrink inward (1.72x -> 1.00x)
         and sharpen into the razor-sharp pure white-neon Alma shell emblem!
  4. ACT 5 ("Welcome" + Compact Full White Logo):
       - "Welcome" keeps its ORIGINAL heroic size & dead-center vertical placement (y=54%).
       - Compact, refined full white Alma logo (height=22% of frame, all white details, zero blue bg)
         blooms dead-center above "Welcome" (y=19%) near the end of writing (72.4s - 74.85s).
  5. ACTS 1-3 (00:00.00 - 00:45.20): Center-cropped cleanly to exact 19:8 from the verified
     3840x1080 master MP4 (crop=2564:1080:638:0) with zero distortion, spliced cleanly at the
     pure-black 45.20s seam with mastered 79.50s audio.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PROJ = ROOT / "projects" / "alma_resort_stage_show"
ASSETS = PROJ / "assets"
EXPORTS = ROOT / "exports" / "alma_resort_stage_show"
QA_DIR = EXPORTS / "qa_stills_v5"

FONT_PATH = "/System/Library/Fonts/Avenir Next.ttc"
FFMPEG = str(Path.home() / ".local" / "bin" / "ffmpeg")
FFPROBE = str(Path.home() / ".local" / "bin" / "ffprobe")

EMBLEM_PATH = ASSETS / "alma_emblem_white_neon.png"
FULL_LOGO_PATH = ASSETS / "alma_full_logo_white_neon.png"
FIREWORKS_PATH = ASSETS / "fireworks_burst.mp4"
AUDIO_PATH = ASSETS / "alma_show_audio.wav"
MASTER_32X9_SRC = EXPORTS / "alma_resort_stage_show_3840x1080.mp4"

DRAFT_OUT = EXPORTS / "alma_resort_stage_show_19x8_draft_v5.mp4"
MASTER_OUT = EXPORTS / "alma_resort_stage_show_19x8_4K_3800x1600.mp4"

FPS = 30
TOTAL_SEC = 79.5
TOTAL_FRAMES = int(round(TOTAL_SEC * FPS))  # 2385
ACT4_START_FRAME = int(round(45.20 * FPS))  # 1356 (pure black seam!)


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(x: float) -> float:
    c = clamp01(x)
    return 1.0 - (1.0 - c) ** 3


def ease_in_out_cubic(x: float) -> float:
    c = clamp01(x)
    return 4.0 * c * c * c if c < 0.5 else 1.0 - ((-2.0 * c + 2.0) ** 3) / 2.0


# ---------------------------------------------------------------------------
# Exact WELCOME_STROKES Catmull-Rom path (matching v3 original Welcome!)
# ---------------------------------------------------------------------------
WELCOME_STROKES = [
    (52, 48), (64, 120), (82, 210), (100, 274), (118, 220),
    (146, 148), (162, 196), (180, 268), (202, 204), (230, 84),
    (222, 186), (238, 248), (268, 236),
    (300, 204), (306, 178), (282, 174), (268, 212), (286, 254), (326, 246),
    (364, 172), (386, 74), (374, 54), (356, 108), (350, 208), (366, 258), (404, 244),
    (446, 192), (472, 174), (446, 176), (424, 214), (442, 256), (486, 244),
    (526, 206), (562, 176), (590, 198), (582, 242), (544, 258), (520, 226),
    (534, 184), (574, 186), (604, 214),
    (626, 182), (642, 178), (646, 228), (642, 256), (658, 206), (684, 176),
    (702, 192), (702, 248), (718, 206), (744, 176), (764, 196), (766, 248), (794, 254),
    (836, 220), (862, 188), (846, 170), (818, 192), (816, 238), (848, 260),
    (904, 258), (958, 262), (992, 268),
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


def build_welcome_path():
    pts = WELCOME_STROKES
    raw = []
    sub = 22
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(n - 1, i + 2)]
        for j in range(sub):
            t = j / sub
            raw.append((
                _catmull_rom(p0[0], p1[0], p2[0], p3[0], t),
                _catmull_rom(p0[1], p1[1], p2[1], p3[1], t),
            ))
    raw.append(pts[-1])
    arr = np.array(raw, dtype=np.float32)
    diffs = np.diff(arr, axis=0)
    seg_lens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seg_lens)])
    s = cum / max(1e-6, cum[-1])
    return arr[:, 0], arr[:, 1], s


def build_embers(count: int = 180):
    i = np.arange(count, dtype=np.float32)
    return (
        (i / count) * 0.98 + 0.01,
        np.sin(i * 17.3) * 38.0,
        -24.0 - ((i * 41.0) % 48.0),
        1.6 + ((i * 23.0) % 10.0) * 0.28,
        0.78 + ((i * 31.0) % 10.0) * 0.12,
    )


# ---------------------------------------------------------------------------
# Load real fireworks_burst.mp4 frames centered on burst centroid
# ---------------------------------------------------------------------------
def load_fireworks_frames(crop_size: int = 420) -> list[np.ndarray]:
    probe = subprocess.check_output([
        FFPROBE, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "csv=p=0", str(FIREWORKS_PATH),
    ]).decode().strip().split(",")
    fw_w, fw_h = int(probe[0]), int(probe[1])

    raw = subprocess.check_output([
        FFMPEG, "-v", "error", "-i", str(FIREWORKS_PATH),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    n_frames = len(raw) // (fw_w * fw_h * 3)
    buf = np.frombuffer(raw[: n_frames * fw_w * fw_h * 3], dtype=np.uint8).reshape(n_frames, fw_h, fw_w, 3)

    cx = int(round(fw_w * 0.502))
    cy = int(round(fw_h * 0.398))
    half = min(cx, fw_w - cx, cy, fw_h - cy, int(round(fw_h * 0.42)))

    yy, xx = np.mgrid[0:crop_size, 0:crop_size].astype(np.float32)
    rn = np.hypot((xx - crop_size * 0.5) / (crop_size * 0.46), (yy - crop_size * 0.5) / (crop_size * 0.46))
    vig = np.clip((1.0 - rn) / 0.42, 0.0, 1.0)
    vig = vig * vig * (3.0 - 2.0 * vig)

    frames: list[np.ndarray] = []
    for k in range(n_frames):
        sub = buf[k, cy - half : cy + half, cx - half : cx + half]
        im = Image.fromarray(sub, mode="RGB").resize((crop_size, crop_size), Image.Resampling.BILINEAR)
        arr = np.array(im, dtype=np.float32) / 255.0
        lum = arr.max(axis=2)
        # Clean black-sky floor haze while keeping all bright real firework trails crisp!
        floor_mask = np.clip((lum - 0.14) / 0.22, 0.0, 1.0)
        arr = arr * floor_mask[:, :, None] * vig[:, :, None]
        frames.append(np.clip(arr * 1.18, 0.0, 1.0).astype(np.float32))
    return frames


# ---------------------------------------------------------------------------
# Sample deterministic pyrotechnic particles DIRECTLY ON THE ALMA SHELL SHAPE!
# ---------------------------------------------------------------------------
def sample_alma_shell_firework_particles(emblem_img: Image.Image, n_particles: int = 980):
    """
    Samples normalized (nx, ny) in [-0.5, +0.5] points strictly from the opaque Alma shell
    emblem silhouette (preferring crisp edges + evenly filling the twin shell wings & spiral curls)
    so fireworks burst OUTWARD into the EXACT unmistakable shape of the Alma shell logo, then
    contract inward as dying embers!
    """
    small = emblem_img.resize((220, 220), Image.Resampling.LANCZOS)
    a = np.array(small, dtype=np.float32)[:, :, 3] / 255.0
    # Weight strongly toward crisp feather contours & spiral edges so the giant firework shell
    # shows DISTINCT sparkling firework trails with dark sky between feathers (zero white blowout!)
    gx = np.abs(np.diff(a, axis=1, prepend=a[:, :1]))
    gy = np.abs(np.diff(a, axis=0, prepend=a[:1, :]))
    edge = np.clip((gx + gy) * 4.5, 0.0, 1.0)
    solid = (a > 0.58).astype(np.float32)
    weight = solid * (0.10 + 2.80 * edge)
    ys, xs = np.nonzero(weight > 0.01)
    probs = weight[ys, xs]
    probs = probs / probs.sum()

    rng = np.random.default_rng(20261231)
    chosen = rng.choice(len(xs), size=n_particles, replace=True, p=probs)
    tx = (xs[chosen] + rng.uniform(-0.5, 0.5, n_particles)) / 220.0 - 0.5
    ty = (ys[chosen] + rng.uniform(-0.5, 0.5, n_particles)) / 220.0 - 0.5

    # Per-particle slight timing/size/color variation for authentic pyrotechnic sparkle
    delay = rng.uniform(0.0, 0.16, n_particles).astype(np.float32)
    speed_j = rng.uniform(0.92, 1.08, n_particles).astype(np.float32)
    size = rng.uniform(1.0, 2.5, n_particles).astype(np.float32)
    tw_phase = rng.uniform(0.0, math.pi * 2.0, n_particles).astype(np.float32)
    tw_freq = rng.uniform(9.0, 19.0, n_particles).astype(np.float32)
    # 0 = blazing white-gold, 1 = warm champagne gold, 2 = soft incandescent peach-amber
    warmth = rng.uniform(0.0, 1.0, n_particles).astype(np.float32)
    # Slight radial overshoot scatter at peak burst
    ang = np.arctan2(ty, tx) + rng.uniform(-0.08, 0.08, n_particles)
    overshoot = rng.uniform(0.0, 0.045, n_particles).astype(np.float32)

    return {
        "tx": tx.astype(np.float32),
        "ty": ty.astype(np.float32),
        "delay": delay,
        "speed_j": speed_j,
        "size": size,
        "tw_phase": tw_phase,
        "tw_freq": tw_freq,
        "warmth": warmth,
        "ox": (np.cos(ang) * overshoot).astype(np.float32),
        "oy": (np.sin(ang) * overshoot).astype(np.float32),
    }


# ---------------------------------------------------------------------------
# Crisp pre-rendered static neon text layers (ZERO jitter, exact tracking)
# ---------------------------------------------------------------------------
def render_text_layer(
    width: int,
    height: int,
    segments: list[tuple[str, ImageFont.FreeTypeFont, float, float]],
    center_y_px: float,
    glow_tight_rgb=(225, 240, 255),
    glow_wide_rgb=(125, 175, 255),
    scale_ref: float = 1.0,
) -> list[tuple[np.ndarray, int, int]]:
    """
    Pre-renders each text segment ONCE at 100% crisp scale=1.0 with fixed (x0, y0)
    integer coordinates so every letter stays 0.000px rock-solid stationary!
    """
    meas = ImageDraw.Draw(Image.new("L", (4, 4), 0))
    seg_metrics = []
    total_w = 0.0
    max_ascent = 0
    max_descent = 0

    for text, font, track_em, gap_after in segments:
        fs = font.size
        track_px = track_em * fs
        ascent, descent = font.getmetrics()
        max_ascent = max(max_ascent, ascent)
        max_descent = max(max_descent, descent)
        advances = [meas.textlength(ch, font=font) for ch in text]
        sw = sum(advances) + track_px * max(0, len(text) - 1)
        seg_metrics.append((text, font, track_px, gap_after, advances, sw))
        total_w += sw + gap_after

    start_x = (width - total_w) * 0.5
    baseline_y = center_y_px + (max_ascent - max_descent) * 0.5 - max_descent * 0.12
    pad = max(18, int(round(62 * scale_ref)))
    line_h = max_ascent + max_descent

    out = []
    cur_x = start_x
    for text, font, track_px, gap_after, advances, sw in seg_metrics:
        pw = max(8, int(math.ceil(sw)) + pad * 2)
        ph = max(8, int(math.ceil(line_h)) + pad * 2)
        mask_im = Image.new("L", (pw, ph), 0)
        d = ImageDraw.Draw(mask_im)
        ascent, _ = font.getmetrics()
        draw_y = pad + (max_ascent - ascent)
        cx = float(pad)
        for idx, ch in enumerate(text):
            d.text((cx, draw_y), ch, fill=255, font=font)
            cx += advances[idx] + track_px

        r_wide = max(2.5, 22.0 * scale_ref)
        r_mid = max(1.4, 8.5 * scale_ref)
        r_tight = max(0.8, 2.5 * scale_ref)

        core = np.array(mask_im, dtype=np.float32) / 255.0
        g_wide = np.array(mask_im.filter(ImageFilter.GaussianBlur(radius=r_wide)), dtype=np.float32) / 255.0
        g_mid = np.array(mask_im.filter(ImageFilter.GaussianBlur(radius=r_mid)), dtype=np.float32) / 255.0
        g_tight = np.array(mask_im.filter(ImageFilter.GaussianBlur(radius=r_tight)), dtype=np.float32) / 255.0

        c_t = np.array(glow_tight_rgb, dtype=np.float32) / 255.0
        c_w = np.array(glow_wide_rgb, dtype=np.float32) / 255.0

        rgb = (
            core[:, :, None] * 1.0
            + g_tight[:, :, None] * c_t[None, None, :] * 0.42
            + g_mid[:, :, None] * c_t[None, None, :] * 0.48
            + g_wide[:, :, None] * c_w[None, None, :] * 0.56
        )
        rgb = np.clip(rgb, 0.0, 1.0).astype(np.float32)
        x0 = int(round(cur_x - pad))
        y0 = int(round(baseline_y - max_ascent - pad))
        out.append((rgb, x0, y0))
        cur_x += sw + gap_after
    return out


def paste_additive(canvas: np.ndarray, patch_rgb: np.ndarray, x0: int, y0: int, gain: float = 1.0):
    if gain <= 0.001:
        return
    H, W, _ = canvas.shape
    ph, pw, _ = patch_rgb.shape
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + pw), min(H, y0 + ph)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    canvas[dy0:dy1, dx0:dx1] += patch_rgb[dy0 - y0 : dy1 - y0, dx0 - x0 : dx1 - x0] * gain


def paste_alpha_rgba(canvas: np.ndarray, patch_rgba: np.ndarray, x0: int, y0: int, opacity: float = 1.0):
    if opacity <= 0.001:
        return
    H, W, _ = canvas.shape
    ph, pw, _ = patch_rgba.shape
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + pw), min(H, y0 + ph)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    sub = patch_rgba[dy0 - y0 : dy1 - y0, dx0 - x0 : dx1 - x0]
    a = sub[:, :, 3:4] * opacity
    canvas[dy0:dy1, dx0:dx1] = canvas[dy0:dy1, dx0:dx1] * (1.0 - a) + sub[:, :, :3] * a


def make_gaussian_glow(width: int, height: int, cx_f: float, cy_f: float, rx_f: float, ry_f: float,
                       rgb_255: tuple[int, int, int], peak: float) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    dx = (xx - width * cx_f) / max(1.0, width * rx_f)
    dy = (yy - height * cy_f) / max(1.0, height * ry_f)
    g = np.exp(-2.15 * (dx * dx + dy * dy)) * peak
    return (g[:, :, None] * (np.array(rgb_255, dtype=np.float32) / 255.0)[None, None, :]).astype(np.float32)


def make_radial_bg(width: int, height: int, cy_f: float) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    dx = (xx - width * 0.5) / (width * 0.52)
    dy = (yy - height * cy_f) / (height * 0.56)
    r2 = dx * dx + dy * dy
    g_core = np.exp(-1.5 * r2)
    g_mid = np.exp(-0.55 * r2)
    bg = (
        np.array([3, 6, 22], dtype=np.float32)[None, None, :] / 255.0
        + g_mid[:, :, None] * np.array([7, 13, 38], dtype=np.float32)[None, None, :] / 255.0
        + g_core[:, :, None] * np.array([10, 18, 52], dtype=np.float32)[None, None, :] / 255.0
    )
    side_l = make_gaussian_glow(width, height, 0.06, 0.54, 0.20, 0.54, (28, 46, 136), 0.32)
    side_r = make_gaussian_glow(width, height, 0.94, 0.54, 0.20, 0.54, (28, 46, 136), 0.32)
    return np.clip(bg + side_l + side_r, 0.0, 1.0).astype(np.float32)


# ---------------------------------------------------------------------------
# Main 19:8 Stage Renderer (Acts 4 & 5)
# ---------------------------------------------------------------------------
class AlmaStage19x8Renderer:
    def __init__(self, width: int, height: int):
        self.W = width
        self.H = height
        # Vertical scale factor relative to 1088p master height (2584x1088)
        self.s = height / 1088.0

        # Smooth velvet midnight-indigo backdrops
        self.act4_bg = make_radial_bg(width, height, 0.52)
        self.act4_spot = make_gaussian_glow(width, height, 0.50, 0.50, 0.34, 0.42, (205, 228, 255), 0.36)
        self.logo_halo = make_gaussian_glow(width, height, 0.50, 0.22, 0.16, 0.24, (255, 232, 180), 0.58)
        self.act5_bg = make_radial_bg(width, height, 0.52)

        # Load official white-neon shell emblem (Act 4)
        emb_raw = Image.open(EMBLEM_PATH).convert("RGBA")
        self.emblem_src = emb_raw
        emb_ar = emb_raw.width / emb_raw.height
        self.emb_base_h = int(round(height * 0.275))  # ~300px @ 1088h
        self.emb_base_w = int(round(self.emb_base_h * emb_ar))
        self.emb_cx = width * 0.5
        self.emb_cy = height * 0.220
        self.emb_locked_rgba = (
            np.array(emb_raw.resize((self.emb_base_w, self.emb_base_h), Image.Resampling.LANCZOS), dtype=np.float32)
            / 255.0
        )
        self.emb_locked_x0 = int(round(self.emb_cx - self.emb_base_w * 0.5))
        self.emb_locked_y0 = int(round(self.emb_cy - self.emb_base_h * 0.5))

        # Pre-compute tight alpha mask of the Alma shell emblem for exact firework shaping!
        self.emb_shape_mask_src = emb_raw.split()[3]
        self.shell_particles = sample_alma_shell_firework_particles(emb_raw, n_particles=980)

        # Pre-compute soft Gaussian-blurred radial glow sprite for blazing pyrotechnic embers
        spr_r = max(5, int(round(10 * self.s)))
        spr_d = spr_r * 2 + 1
        yy_s, xx_s = np.mgrid[0:spr_d, 0:spr_d].astype(np.float32)
        ds = np.hypot(xx_s - spr_r, yy_s - spr_r) / max(1.0, float(spr_r))
        self.spark_sprite = np.exp(-ds * ds * 4.5).astype(np.float32)
        self.spark_r = spr_r

        # Load real firework video frames
        self.fw_frames = load_fireworks_frames(crop_size=max(260, int(round(460 * self.s))))

        # Load compact FULL WHITE ALMA LOGO for Act 5 (ALL white details from user's image, ZERO blue bg!)
        full_raw = Image.open(FULL_LOGO_PATH).convert("RGBA")
        full_ar = full_raw.width / full_raw.height
        # Compact refined size ("nhỏ thôi", height = 23% of screen height -> clean breathing room above Welcome!)
        self.full_h = int(round(height * 0.235))
        self.full_w = int(round(self.full_h * full_ar))
        self.full_locked_rgba = (
            np.array(full_raw.resize((self.full_w, self.full_h), Image.Resampling.LANCZOS), dtype=np.float32)
            / 255.0
        )
        self.full_x0 = int(round(width * 0.5 - self.full_w * 0.5))
        self.full_y0 = int(round(height * 0.190 - self.full_h * 0.5))

        # --- Pre-render ALL Act 4 UPPERCASE text layers ONCE at exact scale=1.0 (0.000px JITTER!) ---
        fs_l1 = max(14, int(round(124 * self.s)))
        fs_trio = max(12, int(round(102 * self.s)))
        fs_pipe = max(10, int(round(82 * self.s)))
        fs_tag = max(12, int(round(88 * self.s)))

        f_l1 = ImageFont.truetype(FONT_PATH, fs_l1, index=2)     # Avenir Next Demi Bold
        f_trio = ImageFont.truetype(FONT_PATH, fs_trio, index=5) # Avenir Next Medium
        f_pipe = ImageFont.truetype(FONT_PATH, fs_pipe, index=10)# Avenir Next Ultra Light
        f_tag = ImageFont.truetype(FONT_PATH, fs_tag, index=5)   # Avenir Next Medium

        gap_trio = 44.0 * self.s
        trio_segs = render_text_layer(
            width, height,
            [
                ("HAPPINESS", f_trio, 0.10, gap_trio),
                ("|", f_pipe, 0.0, gap_trio),
                ("HARMONY", f_trio, 0.10, gap_trio),
                ("|", f_pipe, 0.0, gap_trio),
                ("HOME", f_trio, 0.10, 0.0),
            ],
            center_y_px=height * 0.740,
            scale_ref=self.s,
        )
        self.trio_hap, self.trio_p1, self.trio_har, self.trio_p2, self.trio_hom = trio_segs

        self.l1_layer = render_text_layer(
            width, height,
            [("ALMA RESORT CAM RANH", f_l1, 0.07, 0.0)],
            center_y_px=height * 0.505,
            scale_ref=self.s,
        )[0]

        self.tag_layer = render_text_layer(
            width, height,
            [("YOUR HOLIDAY HOME IN CAM RANH", f_tag, 0.06, 0.0)],
            center_y_px=height * 0.740,
            scale_ref=self.s,
        )[0]

        # --- Act 5: "Welcome" KEPT AT ORIGINAL HERO SIZE & CENTER POSITION! ---
        self.w_xs, self.w_ys, self.w_s = build_welcome_path()
        self.embers = build_embers(180)
        # Keep original grand centered scale (boxW = 56% of 19:8 width, dead-center y = 55%!)
        self.w_box_w = width * 0.56
        self.w_box_h = self.w_box_w * 0.34
        self.w_ox = (width - self.w_box_w) * 0.5
        self.w_oy = height * 0.56 - self.w_box_h * 0.48
        self.w_sx = self.w_box_w / 1000.0
        self.w_sy = self.w_box_h / 340.0
        # Cache completed Welcome glow layers once draw_prog == 1.0 (huge 4K speedup on final 5s hold!)
        self._welcome_full_cache = None

    # -----------------------------------------------------------------------
    # Render Alma-Shaped Firework Burst (1.72x) -> Dying Embers Shrink -> Sharp Neon Logo (1.00x)
    # -----------------------------------------------------------------------
    def _render_alma_firework_reveal(self, frame: np.ndarray, t: float, final_out: float):
        """
        Slow, cinematic 3.25-second sequence (52.20s -> 55.45s):
          - 52.20s - 53.75s: Real fireworks + 980 shaped pyrotechnic spark trails explode outward
                             in the EXACT SHAPE of the Alma shell logo at 1.72x scale!
          - 53.75s - 55.45s: Firework embers die down ("pháo hoa tàn") and gracefully contract/shrink
                             from 1.72x down to 1.00x, sharpening & cooling into the razor-sharp
                             pure white-neon Alma shell emblem!
          - >= 55.45s:       100% locked static razor-sharp white-neon emblem (ZERO jitter!).
        """
        if t < 52.20 or final_out <= 0.002:
            return

        if t >= 55.55:
            paste_alpha_rgba(frame, self.emb_locked_rgba, self.emb_locked_x0, self.emb_locked_y0, final_out)
            return

        H, W, _ = frame.shape
        cx, cy = self.emb_cx, self.emb_cy
        burst_start = 52.20
        peak_t = 53.75
        lock_t = 55.45

        # 1. Sample real fireworks_burst.mp4 frames (slowed cleanly to 0.72x speed for majestic burst!)
        fw_t = 0.25 + (t - burst_start) * 0.72
        fw_f = fw_t * 30.0
        i0 = min(len(self.fw_frames) - 1, max(0, int(math.floor(fw_f))))
        i1 = min(len(self.fw_frames) - 1, i0 + 1)
        frac = fw_f - i0
        fw_raw = self.fw_frames[i0] * (1.0 - frac) + self.fw_frames[i1] * frac

        # Current scale of the giant Alma-shaped firework shell:
        #   Phase A (52.20 -> 53.75): rockets outward from 0.22x -> 1.74x (BIGGER than final logo!)
        #   Phase B (53.75 -> 55.45): contracts/shrinks smoothly from 1.74x -> 1.00x (exact final logo!)
        if t <= peak_t:
            u_exp = ease_out_cubic(clamp01((t - burst_start) / (peak_t - burst_start)))
            cur_scale = 0.22 + (1.74 - 0.22) * u_exp
        else:
            u_shr = ease_in_out_cubic(clamp01((t - peak_t) / (lock_t - peak_t)))
            cur_scale = 1.74 + (1.00 - 1.74) * u_shr

        # Warm ignition radial glow behind the logo during burst
        ign_glow = smoothstep(52.20, 52.75, t) * (1.0 - smoothstep(53.75, 55.20, t))
        if ign_glow > 0.005:
            frame += self.logo_halo * (ign_glow * 0.72)

        # 2. Subtle wide real firework ambience radiating softly behind the shell (for depth!)
        bg_fw_fade = smoothstep(52.20, 52.60, t) * (1.0 - smoothstep(53.85, 55.10, t))
        if bg_fw_fade > 0.005:
            bg_sz = max(32, int(round(self.emb_base_h * max(0.45, cur_scale * 1.38))))
            fw_u8 = np.clip(fw_raw * 255.0, 0, 255).astype(np.uint8)
            bg_patch = np.array(
                Image.fromarray(fw_u8, mode="RGB").resize((bg_sz, bg_sz), Image.Resampling.BILINEAR),
                dtype=np.float32,
            ) / 255.0
            paste_additive(frame, bg_patch, int(round(cx - bg_sz * 0.5)), int(round(cy - bg_sz * 0.5)), bg_fw_fade * 0.26)

        # 3. REAL FIREWORK TEXTURE MASKED INTO THE EXACT ENLARGED ALMA SHELL SHAPE (1.74x -> 1.00x)!
        # This makes the real fireworks video literally explode IN THE SHAPE OF THE ALMA SHELL!
        shaped_fw_fade = smoothstep(52.32, 52.95, t) * (1.0 - smoothstep(54.15, 55.35, t))
        if shaped_fw_fade > 0.005:
            sw = max(16, int(round(self.emb_base_w * cur_scale)))
            sh = max(16, int(round(self.emb_base_h * cur_scale)))
            # Softened Alma shell mask so firework sparks glow organically along the wings & curls
            blur_m = max(1.2, (7.0 if t <= peak_t else 7.0 * (1.0 - smoothstep(peak_t, lock_t, t))) * self.s)
            pad_m = int(math.ceil(blur_m * 2.5)) + 6
            mw, mh = sw + pad_m * 2, sh + pad_m * 2
            m_im = Image.new("L", (mw, mh), 0)
            m_im.paste(self.emb_shape_mask_src.resize((sw, sh), Image.Resampling.BILINEAR), (pad_m, pad_m))
            if blur_m > 0.3:
                m_im = m_im.filter(ImageFilter.GaussianBlur(radius=blur_m))
            m_arr = np.array(m_im, dtype=np.float32) / 255.0

            # Stretch real firework burst texture across the exact Alma shell bounds!
            fw_u8 = np.clip(fw_raw * 255.0, 0, 255).astype(np.uint8)
            fw_fit = np.array(
                Image.fromarray(fw_u8, mode="RGB").resize((mw, mh), Image.Resampling.BILINEAR),
                dtype=np.float32,
            ) / 255.0
            # Pure real firework texture strictly inside the crisp feathered Alma shell (zero solid white blowout!)
            dying = smoothstep(peak_t, lock_t, t)
            warm_tint = np.array([1.0, 0.86 + 0.10 * dying, 0.58 + 0.28 * dying], dtype=np.float32)[None, None, :]
            shaped_rgb = np.clip(fw_fit * 1.15 * warm_tint, 0.0, 1.0) * m_arr[:, :, None]
            paste_additive(frame, shaped_rgb, int(round(cx - mw * 0.5)), int(round(cy - mh * 0.5)), shaped_fw_fade * 0.62)

        # 4. 980 PYROTECHNIC SPARK TRAILS FORMING THE GIANT ALMA SHELL -> SHRINKING EMBERS CONVERGING INTO LOGO!
        sp = self.shell_particles
        sp_alpha = smoothstep(52.20, 52.55, t) * (1.0 - smoothstep(54.85, 55.52, t))
        if sp_alpha > 0.005:
            dt = t - burst_start
            p_t = np.maximum(0.0, dt - sp["delay"])
            if t <= peak_t:
                u_p = np.clip(p_t / max(0.1, (peak_t - burst_start) * 0.92), 0.0, 1.0)
                r_p = (0.06 + (1.74 - 0.06) * (1.0 - (1.0 - u_p) ** 3)) * sp["speed_j"]
                scat = u_p * u_p
            else:
                u_c = np.clip((t - peak_t) / (lock_t - peak_t), 0.0, 1.0)
                e_c = np.where(u_c < 0.5, 4.0 * u_c**3, 1.0 - ((-2.0 * u_c + 2.0) ** 3) / 2.0)
                r_p = 1.74 * sp["speed_j"] * (1.0 - e_c) + 1.00 * e_c
                scat = (1.0 - e_c) ** 1.4

            pxs = cx + (sp["tx"] * r_p + sp["ox"] * scat * 1.65) * self.emb_base_w
            pys = cy + (sp["ty"] * r_p + sp["oy"] * scat * 1.65) * self.emb_base_h

            cool = smoothstep(peak_t + 0.15, lock_t - 0.10, t)
            tw = 0.42 + 0.58 * np.sin(t * sp["tw_freq"] + sp["tw_phase"])
            spark_layer = np.zeros((H, W, 3), dtype=np.float32)

            trail_dir = -0.068 if t <= peak_t else 0.052 * (1.0 - cool)
            for step_k, gain_k in [(0.0, 0.58), (0.5, 0.30), (1.0, 0.14)]:
                sx_k = pxs + (pxs - cx) * (trail_dir * step_k)
                sy_k = pys + (pys - cy) * (trail_dir * step_k)
                ix = np.round(sx_k).astype(np.int32)
                iy = np.round(sy_k).astype(np.int32)
                valid = (ix >= 2) & (ix < W - 2) & (iy >= 2) & (iy < H - 2)
                if not np.any(valid):
                    continue
                vix, viy = ix[valid], iy[valid]
                vw = sp["warmth"][valid]
                vtw = tw[valid] * gain_k * sp_alpha

                # Rich golden-amber pyrotechnic embers cooling smoothly into electric white-neon!
                r_c = np.ones_like(vw)
                g_c = (0.68 + 0.26 * (1.0 - vw)) * (1.0 - cool) + 0.96 * cool
                b_c = (0.24 + 0.46 * (1.0 - vw)) * (1.0 - cool) + 1.00 * cool

                for oy_k, ox_k, kw in [(0, 0, 1.0), (-1, 0, 0.36), (1, 0, 0.36), (0, -1, 0.36), (0, 1, 0.36)]:
                    np.add.at(spark_layer[:, :, 0], (viy + oy_k, vix + ox_k), r_c * vtw * kw)
                    np.add.at(spark_layer[:, :, 1], (viy + oy_k, vix + ox_k), g_c * vtw * kw)
                    np.add.at(spark_layer[:, :, 2], (viy + oy_k, vix + ox_k), b_c * vtw * kw)

            # Soft restrained bloom so individual sparkling firework embers stay super crisp & legible!
            spark_clamped = np.clip(spark_layer, 0.0, 1.0)
            sp_u8 = (spark_clamped * 255.0).astype(np.uint8)
            sp_bloom = np.array(
                Image.fromarray(sp_u8, mode="RGB").filter(ImageFilter.GaussianBlur(radius=max(1.2, 3.8 * self.s))),
                dtype=np.float32,
            ) / 255.0
            frame += np.clip(spark_clamped * 0.85 + sp_bloom * 0.55, 0.0, 1.0)

        # 5. CONVERGING / SHRINKING CRISP WHITE-NEON ALMA LOGO (53.85s -> 55.45s: 1.66x -> 1.00x, blur 16px -> 0px!)
        if t >= 53.80:
            u_conv = clamp01((t - 53.80) / (lock_t - 53.80))
            e_conv = ease_in_out_cubic(u_conv)
            logo_op = smoothstep(53.80, 54.85, t) * final_out
            if logo_op > 0.003:
                # Shrinks smoothly down from enlarged dying-firework size into exact final 1.00x neon emblem!
                logo_scale = cur_scale
                blur_r = 16.0 * self.s * ((1.0 - ease_out_cubic(u_conv)) ** 1.35)
                ew = max(8, int(round(self.emb_base_w * logo_scale)))
                eh = max(8, int(round(self.emb_base_h * logo_scale)))
                pad_e = max(8, int(math.ceil(blur_r * 3.0)) + 6)
                cw_e, ch_e = ew + pad_e * 2, eh + pad_e * 2
                work = Image.new("RGBA", (cw_e, ch_e), (0, 0, 0, 0))
                work.paste(self.emblem_src.resize((ew, eh), Image.Resampling.LANCZOS), (pad_e, pad_e))
                if blur_r > 0.25:
                    work = work.filter(ImageFilter.GaussianBlur(radius=blur_r))
                work_arr = np.array(work, dtype=np.float32) / 255.0
                # Warm champagne ember tint smoothly cooling to pure white-neon!
                warm_t = (1.0 - e_conv) * 0.40
                work_arr[:, :, 0] = work_arr[:, :, 0] * (1.0 - warm_t) + 1.00 * warm_t
                work_arr[:, :, 1] = work_arr[:, :, 1] * (1.0 - warm_t) + 0.90 * warm_t
                work_arr[:, :, 2] = work_arr[:, :, 2] * (1.0 - warm_t) + 0.68 * warm_t
                paste_alpha_rgba(
                    frame, work_arr,
                    int(round(cx - cw_e * 0.5)), int(round(cy - ch_e * 0.5)),
                    logo_op,
                )

    # -----------------------------------------------------------------------
    # Render single Act 4 frame (45.20s - 62.35s) — 100% ZERO-JITTER TEXT!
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

        # Trio timing (slightly earlier so the slower 3.25s firework-to-logo reveal breathes luxuriously!)
        trio_out = 1.0 - smoothstep(57.45, 58.05, t)
        w1_a = smoothstep(48.60, 49.20, t) * trio_out
        w2_a = smoothstep(50.00, 50.60, t) * trio_out
        w3_a = smoothstep(51.40, 52.00, t) * trio_out

        final_out = 1.0 - smoothstep(61.95, 62.35, t)
        l1_a = smoothstep(55.45, 56.15, t) * final_out
        tag_a = smoothstep(58.25, 58.95, t) * final_out

        # Reactive stage backlight bloom
        burst_glow = max(
            smoothstep(48.55, 49.05, t) * (1.0 - smoothstep(49.30, 50.00, t)),
            smoothstep(49.95, 50.45, t) * (1.0 - smoothstep(50.70, 51.40, t)),
            smoothstep(51.35, 51.85, t) * (1.0 - smoothstep(52.10, 52.80, t)),
            smoothstep(52.25, 53.15, t) * (1.0 - smoothstep(54.10, 55.35, t)),
            smoothstep(55.40, 55.90, t) * (1.0 - smoothstep(56.25, 57.30, t)),
            smoothstep(58.20, 58.75, t) * (1.0 - smoothstep(59.15, 60.45, t)),
        ) * 0.55
        active_pres = clamp01(max(w1_a, 1.0 if (t >= 52.20 and final_out > 0.01) else 0.0, l1_a, tag_a))
        frame += self.act4_spot * clamp01((0.20 * active_pres + burst_glow) * stage_op)

        # --- TOP CENTER: Slow Alma-Shaped Firework Burst -> Dying Embers Shrink -> White-Neon Logo ---
        self._render_alma_firework_reveal(frame, t, final_out)

        # --- LINE 1: ALMA RESORT CAM RANH (100% STATIC ROCK-SOLID, ZERO JITTER!) ---
        if l1_a > 0.002:
            patch, x0, y0 = self.l1_layer
            paste_additive(frame, patch, x0, y0, l1_a)

            # Delicate hairline divider between Line 1 and Line 2
            div_w = 320.0 * self.s * smoothstep(55.55, 56.25, t)
            if div_w > 2.0:
                dy = int(round(H * 0.616))
                dh = max(1, int(round(2.0 * self.s)))
                dx0 = int(round(W * 0.5 - div_w * 0.5))
                dx1 = int(round(W * 0.5 + div_w * 0.5))
                xs = np.linspace(-1.0, 1.0, max(2, dx1 - dx0), dtype=np.float32)
                prof = (1.0 - np.abs(xs)) * l1_a * 0.72
                col = np.array([220, 236, 255], dtype=np.float32) / 255.0
                if 0 <= dy and dy + dh <= H and dx0 >= 0 and dx1 <= W:
                    frame[dy : dy + dh, dx0:dx1] += prof[None, :, None] * col[None, None, :]

        # --- LINE 2A: HAPPINESS | HARMONY | HOME (100% STATIC ROCK-SOLID, ZERO JITTER!) ---
        if trio_out > 0.002 and w1_a > 0.002:
            for (patch, px, py), a in [
                (self.trio_hap, w1_a),
                (self.trio_p1, w2_a * 0.55),
                (self.trio_har, w2_a),
                (self.trio_p2, w3_a * 0.55),
                (self.trio_hom, w3_a),
            ]:
                if a > 0.002:
                    paste_additive(frame, patch, px, py, a)

        # --- LINE 2B: YOUR HOLIDAY HOME IN CAM RANH (100% STATIC ROCK-SOLID, ZERO JITTER!) ---
        if tag_a > 0.002:
            patch, x0, y0 = self.tag_layer
            paste_additive(frame, patch, x0, y0, tag_a)

        return np.clip(frame, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # Render single Act 5 frame (62.35s - 79.50s)
    #   - "Welcome" keeps ORIGINAL grand size & center placement!
    #   - Compact small full white Alma logo blooms neatly centered above "Welcome" near end!
    # -----------------------------------------------------------------------
    def render_act5(self, t: float) -> np.ndarray:
        W, H = self.W, self.H
        frame = np.zeros((H, W, 3), dtype=np.float32)
        if t < 62.25:
            return frame

        stage_in = smoothstep(62.25, 62.75, t)
        final_out = 1.0 - smoothstep(78.25, 79.42, t)
        master_a = stage_in * final_out
        if master_a <= 0.002:
            return frame

        frame += self.act5_bg * master_a

        # 1. Fiery Molten-Gold Calligraphic "Welcome" (ORIGINAL HERO SIZE & CENTER POSITION!)
        draw_start = 62.65
        draw_end = 74.60
        draw_prog = clamp01((t - draw_start) / (draw_end - draw_start))
        climax_swell = smoothstep(75.20, 76.25, t) * (1.0 - smoothstep(76.40, 78.20, t)) * 0.35
        pulse = 0.92 + 0.08 * math.sin(t * 9.5) + climax_swell

        if draw_prog > 0.001:
            max_idx = int(np.searchsorted(self.w_s, draw_prog, side="right")) - 1
            max_idx = max(1, min(len(self.w_s) - 1, max_idx))

            pts = [
                (self.w_ox + float(self.w_xs[i]) * self.w_sx, self.w_oy + float(self.w_ys[i]) * self.w_sy)
                for i in range(max_idx + 1)
            ]

            is_full = draw_prog >= 0.9999
            if is_full and self._welcome_full_cache is not None:
                echo_blur, echo_m, g3, g2, g1, body_m, core_m = self._welcome_full_cache
            else:
                # 2x supersampled crisp calligraphic stroke mask + multi-radius optical bloom
                ss = 2
                ms_w, ms_h = W * ss, H * ss
                pts_ss = [(x * ss, y * ss) for (x, y) in pts]

                def make_stroke_mask(line_w_px: float, pt_list: list[tuple[float, float]]) -> np.ndarray:
                    im = Image.new("L", (ms_w, ms_h), 0)
                    dr = ImageDraw.Draw(im)
                    lw = max(2, int(round(line_w_px * ss)))
                    dr.line(pt_list, fill=255, width=lw, joint="curve")
                    r = lw * 0.5
                    for x0, y0 in (pt_list[0], pt_list[-1]):
                        dr.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=255)
                    im = im.resize((W, H), Image.Resampling.BILINEAR)
                    return np.array(im, dtype=np.float32) / 255.0

                w_echo_idx = min(max_idx, int(len(self.w_s) * 0.21))
                echo_blur = None
                echo_m = None
                if w_echo_idx >= 2:
                    off_x = -8.0 * self.s * ss
                    off_y = -4.0 * self.s * ss
                    echo_pts = [(x + off_x, y + off_y) for (x, y) in pts_ss[: w_echo_idx + 1]]
                    echo_m = make_stroke_mask(4.2 * self.s, echo_pts)
                    echo_im = Image.fromarray(np.clip(echo_m * 255.0, 0, 255).astype(np.uint8), mode="L")
                    echo_blur = np.array(echo_im.filter(ImageFilter.GaussianBlur(radius=max(1.5, 5.0 * self.s))), dtype=np.float32) / 255.0

                core_m = make_stroke_mask(3.4 * self.s, pts_ss)
                body_m = make_stroke_mask(6.8 * self.s, pts_ss)
                body_im = Image.fromarray(np.clip(body_m * 255.0, 0, 255).astype(np.uint8), mode="L")
                g1 = np.array(body_im.filter(ImageFilter.GaussianBlur(radius=max(1.2, 4.5 * self.s))), dtype=np.float32) / 255.0
                g2 = np.array(body_im.filter(ImageFilter.GaussianBlur(radius=max(2.5, 11.0 * self.s))), dtype=np.float32) / 255.0
                g3 = np.array(body_im.filter(ImageFilter.GaussianBlur(radius=max(4.5, 22.0 * self.s))), dtype=np.float32) / 255.0

                if is_full:
                    self._welcome_full_cache = (echo_blur, echo_m, g3, g2, g1, body_m, core_m)

            if echo_blur is not None and echo_m is not None:
                frame += echo_blur[:, :, None] * np.array([1.0, 0.20, 0.06], dtype=np.float32)[None, None, :] * (0.36 * master_a)
                frame += echo_m[:, :, None] * np.array([1.0, 0.36, 0.11], dtype=np.float32)[None, None, :] * (0.50 * master_a)

            frame += g3[:, :, None] * np.array([1.0, 0.18, 0.03], dtype=np.float32)[None, None, :] * (0.48 * pulse * master_a)
            frame += g2[:, :, None] * np.array([1.0, 0.44, 0.08], dtype=np.float32)[None, None, :] * (0.64 * pulse * master_a)
            frame += g1[:, :, None] * np.array([1.0, 0.72, 0.18], dtype=np.float32)[None, None, :] * (0.78 * pulse * master_a)
            frame += body_m[:, :, None] * np.array([1.0, 0.88, 0.48], dtype=np.float32)[None, None, :] * (0.94 * master_a)
            frame += core_m[:, :, None] * np.array([1.0, 0.99, 0.92], dtype=np.float32)[None, None, :] * (0.98 * master_a)

            # Blazing active spark pen-tip while writing (generous radius so zero square edge!)
            tip_fade = 1.0 - smoothstep(74.40, 75.15, t)
            if tip_fade > 0.01:
                tx, ty = pts[-1]
                r_tip = max(22, int(round(88 * self.s)))
                d_tip = r_tip * 2 + 1
                yy_t, xx_t = np.mgrid[0:d_tip, 0:d_tip].astype(np.float32)
                rn = np.hypot(xx_t - r_tip, yy_t - r_tip) / max(1.0, float(r_tip))
                edge_soft = np.clip((1.0 - rn) / 0.35, 0.0, 1.0)
                c_in = np.exp(-rn * rn * 38.0)
                c_mid = np.exp(-rn * rn * 10.0)
                c_out = np.exp(-rn * rn * 3.8) * edge_soft
                tip_rgb = (
                    c_in[:, :, None] * np.array([1.0, 1.0, 0.96], dtype=np.float32)[None, None, :] * 1.0
                    + c_mid[:, :, None] * np.array([1.0, 0.78, 0.28], dtype=np.float32)[None, None, :] * 0.76
                    + c_out[:, :, None] * np.array([1.0, 0.30, 0.07], dtype=np.float32)[None, None, :] * 0.36
                )
                paste_additive(frame, tip_rgb, int(round(tx - r_tip)), int(round(ty - r_tip)), tip_fade * master_a)

            # Drifting golden ember sparks
            spawn_s, vx, vy, esize, elife = self.embers
            spawn_t = draw_start + spawn_s * (draw_end - draw_start)
            ages = t - spawn_t
            alive = np.nonzero((ages >= 0.0) & (ages <= elife))[0]
            if len(alive) > 0:
                sp_len = len(self.w_s) - 1
                for idx in alive:
                    age = float(ages[idx])
                    p_idx = min(sp_len, int(spawn_s[idx] * sp_len))
                    ex = self.w_ox + float(self.w_xs[p_idx]) * self.w_sx + float(vx[idx]) * self.s * age
                    ey = self.w_oy + float(self.w_ys[p_idx]) * self.w_sy + (float(vy[idx]) * age + 18.0 * age * age) * self.s
                    ea = (1.0 - age / float(elife[idx])) * master_a * 0.88
                    er = max(1.2, float(esize[idx]) * self.s * (1.0 - 0.5 * (age / float(elife[idx]))))
                    rr = int(math.ceil(er * 2.2))
                    ix, iy = int(round(ex)), int(round(ey))
                    if ix - rr < 0 or ix + rr >= W or iy - rr < 0 or iy + rr >= H:
                        continue
                    yy_e, xx_e = np.mgrid[-rr : rr + 1, -rr : rr + 1].astype(np.float32)
                    g_e = np.exp(-(xx_e * xx_e + yy_e * yy_e) / max(0.5, er * er * 1.4)) * ea
                    frame[iy - rr : iy + rr + 1, ix - rr : ix + rr + 1, 0] += g_e * 1.00
                    frame[iy - rr : iy + rr + 1, ix - rr : ix + rr + 1, 1] += g_e * 0.78
                    frame[iy - rr : iy + rr + 1, ix - rr : ix + rr + 1, 2] += g_e * 0.34

        # 2. Wrap-Around Golden Side-Wall Accent Lines
        side_in = smoothstep(71.20, 73.60, t) * master_a
        if side_in > 0.01:
            line_len = W * 0.072 * ease_out_cubic(side_in)
            y_line = H * 0.62
            ts_q = np.linspace(0.0, 1.0, 28)
            left_pts = [
                (
                    (2 * (1 - u) * u * (line_len * 0.55) + u * u * line_len) * 2,
                    ((1 - u) ** 2 * (y_line - 10 * self.s) + 2 * (1 - u) * u * (y_line + 6 * self.s) + u * u * (y_line + 2 * self.s)) * 2,
                )
                for u in ts_q
            ]
            right_pts = [(W * 2 - x, y) for (x, y) in left_pts]
            im_s = Image.new("L", (W * 2, H * 2), 0)
            dr_s = ImageDraw.Draw(im_s)
            lw_s = max(2, int(round(4.5 * self.s * 2)))
            dr_s.line(left_pts, fill=255, width=lw_s, joint="curve")
            dr_s.line(right_pts, fill=255, width=lw_s, joint="curve")
            im_s = im_s.resize((W, H), Image.Resampling.BILINEAR)
            sm = np.array(im_s, dtype=np.float32) / 255.0
            sb = np.array(im_s.filter(ImageFilter.GaussianBlur(radius=max(1.5, 6.0 * self.s))), dtype=np.float32) / 255.0
            frame += sb[:, :, None] * np.array([1.0, 0.34, 0.08], dtype=np.float32)[None, None, :] * (0.45 * side_in)
            frame += sm[:, :, None] * np.array([1.0, 0.76, 0.30], dtype=np.float32)[None, None, :] * (0.90 * side_in)

        # 3. COMPACT SMALL FULL WHITE ALMA LOGO (all white details, ZERO blue bg)
        #    Centered directly ABOVE "Welcome", blooming smoothly when "Welcome" is nearly done (72.4s-74.85s)!
        #    100% STATIC scale=1.0 -> ZERO JITTER!
        logo_in = smoothstep(72.40, 74.85, t)
        logo_a = logo_in * final_out
        if logo_a > 0.003:
            paste_alpha_rgba(frame, self.full_locked_rgba, self.full_x0, self.full_y0, logo_a)

        return np.clip(frame, 0.0, 1.0)

    def render_frame(self, t: float) -> np.ndarray:
        if t < 62.35:
            return self.render_act4(t)
        return self.render_act5(t)


def run_stills(width: int, height: int):
    QA_DIR.mkdir(parents=True, exist_ok=True)
    r = AlmaStage19x8Renderer(width, height)
    shots = [
        ("01_trio_52_0s", 52.00),
        ("02_fw_alma_burst_53_1s", 53.10),
        ("03_fw_alma_peak_53_7s", 53.75),
        ("04_fw_embers_shrink_54_5s", 54.50),
        ("05_logo_sharp_55_5s", 55.55),
        ("06_alma_trio_56_5s", 56.50),
        ("07_alma_tagline_60_2s", 60.20),
        ("08_welcome_logo_bloom_73_6s", 73.60),
        ("09_welcome_finale_76_5s", 76.50),
    ]
    for name, ts in shots:
        arr = r.render_frame(ts)
        out = QA_DIR / f"{name}.png"
        Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(out)
        print(f"[v5-stills] saved {out.name} (t={ts:.2f}s)", flush=True)


def run_video(width: int, height: int, out_mp4: Path, crf: int, high_quality: bool = False):
    EXPORTS.mkdir(parents=True, exist_ok=True)
    tmp_p1 = EXPORTS / f".v5_part1_{width}x{height}.mp4"
    tmp_p2 = EXPORTS / f".v5_part2_{width}x{height}.mp4"
    tmp_list = EXPORTS / f".v5_concat_{width}x{height}.txt"

    preset = "medium" if high_quality else "fast"
    color_flags = [
        "-profile:v", "high", "-level:v", "5.1",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    ]
    # Subtle micro-sharpening when upscaling Acts 1-3 cleanly to 4K LED wall
    vf_p1 = (
        f"crop=2564:1080:638:0,scale={width}:{height}:flags=lanczos,unsharp=5:5:0.42:5:5:0.0"
        if high_quality
        else f"crop=2564:1080:638:0,scale={width}:{height}:flags=lanczos"
    )

    # 1. Center-crop Acts 1-3 (00:00.00 - 00:45.20 = 1356 frames) from verified 3840x1080 master -> exact 19:8!
    print(f"[v5] Slicing & mastering Acts 1-3 (0..45.20s) to {width}x{height} (19:8, crf={crf})...", flush=True)
    subprocess.run([
        FFMPEG, "-y", "-v", "error",
        "-i", str(MASTER_32X9_SRC),
        "-frames:v", str(ACT4_START_FRAME),
        "-an",
        "-vf", vf_p1,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        *color_flags,
        str(tmp_p1),
    ], check=True)

    # 2. Stream newly rendered native 4K Acts 4-5 (frames 1356..2384 = 1029 frames) directly into FFmpeg!
    print(f"[v5] Rendering native {width}x{height} Acts 4-5 ({TOTAL_FRAMES - ACT4_START_FRAME} frames)...", flush=True)
    renderer = AlmaStage19x8Renderer(width, height)
    proc = subprocess.Popen([
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        *color_flags,
        str(tmp_p2),
    ], stdin=subprocess.PIPE)
    assert proc.stdin is not None
    total_new = TOTAL_FRAMES - ACT4_START_FRAME
    for k, fi in enumerate(range(ACT4_START_FRAME, TOTAL_FRAMES)):
        arr = renderer.render_frame(fi / FPS)
        proc.stdin.write(np.clip(arr * 255.0, 0, 255).astype(np.uint8).tobytes())
        if (k + 1) % 100 == 0 or k + 1 == total_new:
            print(f"[v5] Acts 4-5: {k + 1}/{total_new} ({int((k + 1) * 100 / total_new)}%)", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg Part 2 encoding failed")

    # 3. Seamless concat + mux with mastered 79.50s applause-free audio (320kbps AAC for PA sound)!
    tmp_list.write_text(f"file '{tmp_p1}'\nfile '{tmp_p2}'\n")
    audio_br = "320k" if high_quality else "256k"
    print(f"[v5] Muxing 4K 19:8 video + {audio_br} audio -> {out_mp4}", flush=True)
    subprocess.run([
        FFMPEG, "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(tmp_list),
        "-i", str(AUDIO_PATH),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", audio_br,
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)

    for p in (tmp_p1, tmp_p2, tmp_list):
        if p.exists():
            p.unlink()
    print(f"[v5] DONE -> {out_mp4}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["stills", "draft", "master"], default="stills")
    args = ap.parse_args()
    if args.mode == "stills":
        run_stills(1292, 544)
    elif args.mode == "draft":
        run_video(1292, 544, DRAFT_OUT, crf=20, high_quality=False)
    else:
        # True 4K 19:8 broadcast LED wall resolution: 3800 x 1600 (exact 19:8 = 2.375, <=3840px H.264 Level 5.1 safe!)
        run_video(3800, 1600, MASTER_OUT, crf=14, high_quality=True)


if __name__ == "__main__":
    main()
