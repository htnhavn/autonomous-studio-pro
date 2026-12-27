#!/usr/bin/env python3
"""
Pre-bake seamless 512x512 tactile PNG texture tiles for Remotion v10 (Phase 0).
Replaces CPU-killing runtime SVG <feTurbulence> / <feDisplacementMap> filters
with instant Chromium-cached static PNG tiles (5x-10x faster headless rendering).
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "packages" / "video-v5" / "public" / "textures"


def _make_seamless_noise(size: int, seed: int, blur_radius: float = 0.0) -> np.ndarray:
    """Generate a tileable [0, 1] noise array using periodic FFT frequency shaping."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal((size, size))
    if blur_radius <= 0:
        arr = white
    else:
        fy = np.fft.fftfreq(size)[:, None]
        fx = np.fft.fftfreq(size)[None, :]
        r2 = fx * fx + fy * fy
        # Periodic Gaussian low-pass in Fourier domain -> mathematically seamless tile!
        sigma_f = 1.0 / max(0.5, blur_radius * 2.2)
        filt = np.exp(-r2 / (2.0 * sigma_f * sigma_f))
        arr = np.fft.ifft2(np.fft.fft2(white) * filt).real
    lo, hi = np.percentile(arr, 1.5), np.percentile(arr, 98.5)
    norm = np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)
    return norm


def bake_all() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    size = 512

    # 1. Fine warm paper fiber grain (for paper-grain drafting backdrop)
    fine = _make_seamless_noise(size, seed=101, blur_radius=0.0)
    mid = _make_seamless_noise(size, seed=102, blur_radius=2.8)
    paper = np.clip(0.58 * fine + 0.42 * mid, 0.0, 1.0)
    # Center around light neutral grey so mixBlendMode='multiply' adds crisp paper fiber without muddying
    paper_u8 = np.clip(188 + (paper - 0.5) * 95, 110, 252).astype(np.uint8)
    p_path = OUT_DIR / "paper_grain_tile.png"
    Image.fromarray(paper_u8, mode="L").save(p_path, optimize=True)
    written.append(p_path)

    # 2. 4 seamless analog 35mm film grain tiles (stepped at 12fps on dark/footage stages)
    for i in range(4):
        g = _make_seamless_noise(size, seed=210 + i * 17, blur_radius=0.35)
        # Subtle dust specks baked directly into tile
        rng = np.random.default_rng(310 + i * 29)
        u8 = np.clip(g * 215, 0, 235).astype(np.uint8)
        for _ in range(10):
            y = int(rng.integers(4, size - 4))
            x = int(rng.integers(4, size - 4))
            u8[y : y + 2, x : x + 2] = 248
        out = OUT_DIR / f"film_grain_{i}.png"
        Image.fromarray(u8, mode="L").save(out, optimize=True)
        written.append(out)

    # 3. 4 seamless warm paper crumple tiles (stepped at 12fps over editorial desk backdrops)
    for i in range(4):
        low = _make_seamless_noise(size, seed=410 + i * 23, blur_radius=14.0)
        med = _make_seamless_noise(size, seed=510 + i * 23, blur_radius=4.5)
        hi = _make_seamless_noise(size, seed=610 + i * 23, blur_radius=0.0)
        crumple = np.clip(0.55 * low + 0.30 * med + 0.15 * hi, 0.0, 1.0)
        # Warm parchment tonal map (matches old feColorMatrix)
        r = np.clip((0.66 + 0.32 * crumple) * 255, 130, 255).astype(np.uint8)
        g = np.clip((0.64 + 0.31 * crumple) * 255, 125, 252).astype(np.uint8)
        b = np.clip((0.59 + 0.30 * crumple) * 255, 115, 245).astype(np.uint8)
        rgb = np.stack([r, g, b], axis=-1)
        out = OUT_DIR / f"paper_crumple_{i}.png"
        Image.fromarray(rgb, mode="RGB").filter(ImageFilter.SMOOTH_MORE).save(out, optimize=True)
        written.append(out)

    return written


if __name__ == "__main__":
    paths = bake_all()
    total_kb = sum(p.stat().st_size for p in paths) / 1024.0
    print(f"Baked {len(paths)} seamless 512x512 tactile PNG tiles ({total_kb:.1f} KB total) in {OUT_DIR}")
