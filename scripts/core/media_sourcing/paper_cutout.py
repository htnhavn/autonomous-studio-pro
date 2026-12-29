"""Turn solid-white-background illustrations (e.g. Perchance AI) into blended storybook cutouts.

Zero external cloud APIs (uses PIL + NumPy):
  1. Flood-fills near-white border pixels to alpha=0 (preserves interior white shirts/teeth/paper!).
  2. Decontaminates fringe pixels so zero harsh white halo remains around painted edges.
  3. Supports three rim styles:
       - `integrated` (v24.0 default): crisp anti-aliased painted edge (0-2px ultra-subtle warm blend)
         so characters integrate naturally into scenic & documentary backgrounds instead of floating like stickers.
       - `subtle-paper`: soft 3px translucent warm-parchment edge (`alpha=0.52`).
       - `sticker`: legacy 9px opaque `#FAF6EE` vinyl-sticker border (opt-in only).
  4. Crops tightly to subject bounds with safe padding for clean Remotion `PaperCutoutPuppetStage` anchoring.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from PIL import Image, ImageFilter
import numpy as np


def make_paper_cutout(
    src_path: str | Path,
    dst_path: str | Path,
    *,
    white_thresh: int = 232,
    sat_thresh: int = 28,
    rim_px: int | None = None,
    rim_style: str = "integrated",
    rim_color: tuple[int, int, int] = (242, 234, 220),
    max_height: int = 1024,
    use_neural: bool = True,
) -> Path:
    style = str(rim_style or "integrated").strip().lower()
    # v27.0 Neural Segmentation Primary Path: eliminates cream paper halos, floor shadows & trapped holes!
    if use_neural and style == "integrated":
        try:
            from scripts.core.media_sourcing.onnx_matting import neural_cutout

            out = neural_cutout(src_path, dst_path, max_height=max_height)
            if out is not None:
                return out
        except Exception:
            pass

    im = Image.open(src_path).convert("RGBA")
    if im.height > max_height:
        ratio = max_height / im.height
        im = im.resize((int(im.width * ratio), max_height), Image.Resampling.LANCZOS)

    arr = np.array(im, dtype=np.uint8)
    rgb = arr[:, :, :3].astype(np.int16)
    h, w, _ = rgb.shape

    # Background candidate: bright & low-saturation (white/off-white studio backdrop)
    ch_max = rgb.max(axis=2)
    ch_min = rgb.min(axis=2)
    is_bg_cand = (ch_min >= white_thresh) & ((ch_max - ch_min) <= sat_thresh)

    # BFS flood-fill strictly from image borders so interior white areas stay opaque!
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    # v26.0 Trapped-Pocket Fix: Perchance sometimes paints a thin ground shadow connecting two feet,
    # trapping an enclosed pure-white triangle between the legs. Clear enclosed near-white pockets in
    # the lower 42% of the frame (area >= 0.12% of image) so cutouts never show white leg triangles!
    lower_y0 = int(h * 0.58)
    pure_white = (ch_min >= max(white_thresh, 240)) & ((ch_max - ch_min) <= min(sat_thresh, 18))
    seen_inner = visited.copy()
    min_hole_px = max(120, int(h * w * 0.0012))
    for y in range(lower_y0, h):
        for x in range(w):
            if pure_white[y, x] and not seen_inner[y, x]:
                comp: list[tuple[int, int]] = []
                iq: deque[tuple[int, int]] = deque([(y, x)])
                seen_inner[y, x] = True
                while iq:
                    iy, ix = iq.popleft()
                    comp.append((iy, ix))
                    for ny, nx in ((iy - 1, ix), (iy + 1, ix), (iy, ix - 1), (iy, ix + 1)):
                        if lower_y0 <= ny < h and 0 <= nx < w and not seen_inner[ny, nx] and pure_white[ny, nx]:
                            seen_inner[ny, nx] = True
                            iq.append((ny, nx))
                if len(comp) >= min_hole_px:
                    for iy, ix in comp:
                        visited[iy, ix] = True

    fg_mask = Image.fromarray(np.where(visited, 0, 255).astype(np.uint8), mode="L")
    # Clean stray 1-2px noise and erode 1px to kill bright white AI-generation fringe!
    fg_mask = fg_mask.filter(ImageFilter.MedianFilter(size=3))
    if style == "integrated":
        eff_rim_px = 0 if rim_px is None else max(0, int(rim_px))
        rim_opacity = 0.22 if eff_rim_px > 0 else 0.0
    elif style == "subtle-paper":
        eff_rim_px = 3 if rim_px is None else max(1, int(rim_px))
        rim_opacity = 0.52
    else:
        eff_rim_px = 9 if rim_px is None else max(1, int(rim_px))
        rim_opacity = 1.0

    # Slightly erode foreground alpha in integrated mode to remove white anti-aliasing halo from Perchance white bg
    fg_clean = fg_mask.filter(ImageFilter.MinFilter(size=3)) if style == "integrated" else fg_mask
    fg_soft = fg_clean.filter(ImageFilter.GaussianBlur(radius=0.9))
    fg_alpha = np.clip((np.array(fg_soft, dtype=np.float32) / 255.0 - 0.25) * 2.2, 0.0, 1.0)

    if eff_rim_px > 0 and rim_opacity > 0.0:
        rim_mask = fg_clean.filter(ImageFilter.MaxFilter(size=max(3, eff_rim_px * 2 + 1)))
        rim_mask = rim_mask.filter(ImageFilter.GaussianBlur(radius=1.1))
        rim_arr = np.array(rim_mask, dtype=np.float32) / 255.0
        rim_alpha = np.clip((rim_arr - 0.35) * 3.0, 0.0, 1.0) * rim_opacity

        out_rgb = np.zeros((h, w, 3), dtype=np.float32)
        for c in range(3):
            out_rgb[:, :, c] = rim_color[c] * (1.0 - fg_alpha) + arr[:, :, c] * fg_alpha
        out_alpha = np.maximum(rim_alpha, fg_alpha)
    else:
        # Pure blended painted edge — pull interior edge color outward so semi-transparent boundary never turns white!
        eroded_rgb = im.convert("RGB").filter(ImageFilter.MinFilter(size=3))
        eroded_arr = np.array(eroded_rgb, dtype=np.float32)
        inner_weight = np.clip((fg_alpha - 0.65) / 0.35, 0.0, 1.0)
        out_rgb = arr[:, :, :3].astype(np.float32) * inner_weight[:, :, None] + eroded_arr * (1.0 - inner_weight[:, :, None])
        out_alpha = fg_alpha

    out_rgba = np.dstack([
        np.clip(out_rgb, 0, 255).astype(np.uint8),
        np.clip(out_alpha * 255.0, 0, 255).astype(np.uint8),
    ])
    out_im = Image.fromarray(out_rgba, mode="RGBA")
    bbox = out_im.getbbox()
    if bbox:
        pad = 12
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(w, bbox[2] + pad)
        y1 = min(h, bbox[3] + pad)
        out_im = out_im.crop((x0, y0, x1, y1))

    dst = Path(dst_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(dst, format="PNG")
    return dst
