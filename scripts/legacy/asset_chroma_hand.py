#!/usr/bin/env python3
"""
asset_chroma_hand.py — Generic Chroma-Key & Spill-Suppression Tool for Studio Framework v7.0.

Converts any generated green-screen (`#00FF00`) foreground prop/hand/object asset
into a razor-clean transparent RGBA PNG with green spill desaturation & soft alpha edge.
100% generic & reusable for any episode asset (hands, props, stickers, cutaway objects).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def chroma_key_green_to_alpha(
    in_path: Path | str,
    out_png: Path | str,
    *,
    trim_transparent: bool = True,
    pad_px: int = 8,
) -> dict:
    """Key pure chroma green out of an RGB image with spill suppression and soft feather."""
    in_p = Path(in_path)
    out_p = Path(out_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    img = Image.open(in_p).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Green dominance metric: how far G exceeds max(R, B)
    max_rb = np.maximum(r, b)
    green_excess = g - max_rb

    # Smooth alpha ramp:
    #   green_excess <= 24 -> opaque (255)
    #   green_excess >= 76 -> fully transparent (0)
    low, high = 22.0, 72.0
    alpha_f = 1.0 - np.clip((green_excess - low) / (high - low), 0.0, 1.0)
    # Slightly tighten semi-transparent halo while preserving anti-aliased ink outline
    alpha_f = np.clip((alpha_f - 0.06) / 0.94, 0.0, 1.0)

    # Despill: clamp green channel on edge/foreground pixels so no green fringe bleeds
    despilled_g = np.minimum(g, max_rb + 6.0)
    # Only apply despill where green exceeds red/blue
    spill_mask = green_excess > 8.0
    g_out = np.where(spill_mask, despilled_g, g)

    rgba = np.zeros((arr.shape[0], arr.shape[1], 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(g_out, 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha_f * 255.0, 0, 255).astype(np.uint8)

    out_img = Image.fromarray(rgba, mode="RGBA")
    if trim_transparent:
        alpha_band = rgba[:, :, 3]
        ys, xs = np.where(alpha_band > 12)
        if len(xs) > 0 and len(ys) > 0:
            x0 = max(0, int(xs.min()) - pad_px)
            y0 = max(0, int(ys.min()) - pad_px)
            x1 = min(arr.shape[1], int(xs.max()) + 1 + pad_px)
            y1 = min(arr.shape[0], int(ys.max()) + 1 + pad_px)
            out_img = out_img.crop((x0, y0, x1, y1))

    out_img.save(out_p, format="PNG", optimize=True)
    return {
        "ok": True,
        "input": str(in_p),
        "output": str(out_p),
        "size": [out_img.width, out_img.height],
    }


def detect_dark_screen_quad(image_path: Path | str) -> dict:
    """Measure exact dark smartphone/tablet screen bounding rectangle & rotation angle."""
    img = Image.open(image_path).convert("RGB")
    w, h = img.size
    arr = np.asarray(img, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    # Dark phone OLED screen pixels (lum < 48) in the central-left region
    mask = lum < 46.0
    # Zero out outer 8% border
    mask[: int(h * 0.08), :] = False
    mask[int(h * 0.90) :, :] = False
    mask[:, : int(w * 0.15)] = False
    mask[:, int(w * 0.65) :] = False

    ys, xs = np.where(mask)
    if len(xs) < 1000:
        return {"ok": False, "reason": "No dark screen region found"}

    # Fit principal axis (PCA) to get exact screen tilt angle & unrotated dimensions
    cx = float(xs.mean())
    cy = float(ys.mean())
    pts = np.stack([xs - cx, ys - cy], axis=1)
    cov = np.cov(pts.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    # Major axis (tallest dimension of phone screen)
    major = eigvecs[:, 1]
    if major[1] < 0:
        major = -major
    # Angle of major axis relative to vertical (0, 1)
    angle_rad = np.arctan2(-major[0], major[1])
    angle_deg = float(np.degrees(angle_rad))

    # Project points onto rotated axes to find true screen width & height
    minor = np.array([major[1], -major[0]])
    proj_h = pts @ major
    proj_w = pts @ minor
    sw = float(np.percentile(proj_w, 98.5) - np.percentile(proj_w, 1.5))
    sh = float(np.percentile(proj_h, 98.5) - np.percentile(proj_h, 1.5))

    return {
        "ok": True,
        "imageSize": [w, h],
        "centerXPct": round(cx / w * 100.0, 2),
        "centerYPct": round(cy / h * 100.0, 2),
        "xPct": round((cx - sw / 2.0) / w * 100.0, 2),
        "yPct": round((cy - sh / 2.0) / h * 100.0, 2),
        "wPct": round(sw / w * 100.0, 2),
        "hPct": round(sh / h * 100.0, 2),
        "rotateDeg": round(angle_deg, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generic chroma-key & device screen geometry tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_key = sub.add_parser("chroma-key", help="Key chroma-green background to transparent PNG")
    p_key.add_argument("--input", required=True)
    p_key.add_argument("--output", required=True)
    p_key.add_argument("--no-trim", action="store_true")

    p_quad = sub.add_parser("detect-screen", help="Detect dark device screen quad & rotation")
    p_quad.add_argument("--input", required=True)

    args = parser.parse_args()
    import json

    if args.cmd == "chroma-key":
        res = chroma_key_green_to_alpha(args.input, args.output, trim_transparent=not args.no_trim)
        print(json.dumps(res, indent=2))
    elif args.cmd == "detect-screen":
        res = detect_dark_screen_quad(args.input)
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
