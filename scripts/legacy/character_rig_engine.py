#!/usr/bin/env python3
"""
@file character_rig_engine.py
@description Zero-Hardcode Multi-Pose Character State Machine & 2-Joint Skeletal Rig Animator.

Supports two complementary workflows with zero topic or character hardcoding:
  1. Multi-Pose Sprite State Machine (`poses` dict, `poseDir` folder, or `poseGrid` sprite sheet):
     - Switches between distinct character poses/expressions (`idle`, `explain`, `point`,
       `shock`, `think`, etc.) at 1-2 decisive `poseBeats` per scene
     - Transitions with anticipation dip -> 100ms cross-dissolve -> ease_out_back squash-and-stretch
       pop (1.04 -> 1.0) -> steady living hold (subtle chest breathe, natural blink, speech nod)
     - Optional `cartoonFps` (default 12fps) for crisp 2D cartoon timing instead of floaty drift
  2. Clean Single-Image Auto-Cut 2-Joint Rig Fallback:
     - Vectorized border flood-fill + chroma spill suppression
     - Row-contour armpit valley detection + diagonal shoulder-to-armpit seam + 8-connected arm
       isolation (eliminates dangling jacket/hem slivers and torso stubs!)
     - 2-joint hierarchical arm split (`upper_arm` + `forearm` at detected elbow pivot) while
       keeping legacy `left_arm` / `right_arm` parts for backward compatibility
     - Decisive eased beat keyframes with settled holds instead of continuous 30fps sin(t) flapping
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from studio_common import ROOT_DIR, load_studio_font, resolve_portable_path


# ---------------------------------------------------------------------------
# 1. Background Keying / Border Flood-Fill Matte Extraction
# ---------------------------------------------------------------------------

def extract_foreground_rgba(img: Image.Image, color_tolerance: float = 48.0) -> Image.Image:
    """Convert any character image on a clean solid/chroma background into crisp RGBA.

    Preserves native alpha if the image already has a transparent background.
    Uses border-seeded flood-fill so interior clothing matching the background is safe.
    """
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.float32)
    h, w = arr.shape[:2]

    alpha = arr[..., 3]
    border_alpha = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
    if float((border_alpha < 30).mean()) > 0.35:
        return rgba

    pad = max(4, min(14, min(w, h) // 20))
    corners = np.concatenate([
        arr[:pad, :pad, :3].reshape(-1, 3),
        arr[:pad, -pad:, :3].reshape(-1, 3),
        arr[-pad:, :pad, :3].reshape(-1, 3),
        arr[-pad:, -pad:, :3].reshape(-1, 3),
    ], axis=0)
    bg_rgb = np.median(corners, axis=0)

    diff = arr[..., :3] - bg_rgb[None, None, :]
    dist = np.sqrt((diff * diff).sum(axis=2))

    is_green_screen = bool(bg_rgb[1] > bg_rgb[0] + 30 and bg_rgb[1] > bg_rgb[2] + 30)
    if is_green_screen:
        green_excess = arr[..., 1] - np.maximum(arr[..., 0], arr[..., 2])
        bg_candidate = (dist < color_tolerance * 1.45) | (green_excess > 32.0)
    else:
        bg_candidate = dist < color_tolerance

    visited = np.zeros((h, w), dtype=bool)
    visited[0, :] = bg_candidate[0, :]
    visited[-1, :] = bg_candidate[-1, :]
    visited[:, 0] = bg_candidate[:, 0]
    visited[:, -1] = bg_candidate[:, -1]

    frontier = visited.copy()
    while frontier.any():
        nxt = np.zeros_like(frontier)
        nxt[1:, :] |= frontier[:-1, :]
        nxt[:-1, :] |= frontier[1:, :]
        nxt[:, 1:] |= frontier[:, :-1]
        nxt[:, :-1] |= frontier[:, 1:]
        nxt &= bg_candidate & (~visited)
        visited |= nxt
        frontier = nxt

    fg_mask = (~visited).astype(np.float32) * 255.0
    mask_img = Image.fromarray(fg_mask.astype(np.uint8), mode="L")
    soft_mask = mask_img.filter(ImageFilter.GaussianBlur(0.8))
    soft_arr = np.asarray(soft_mask, dtype=np.float32)
    soft_arr = np.clip((soft_arr - 28.0) * (255.0 / 215.0), 0.0, 255.0)

    out = arr.copy()
    if is_green_screen:
        max_rb = np.maximum(out[..., 0], out[..., 2])
        spill = np.maximum(0.0, out[..., 1] - max_rb)
        edge_zone = (soft_arr > 0) & (soft_arr < 248)
        out[..., 1] = np.where(edge_zone | (spill > 24.0), out[..., 1] - spill * 0.72, out[..., 1])

    out[..., 3] = soft_arr
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")


# ---------------------------------------------------------------------------
# 2. Clean Anatomical Silhouette Segmentation (Zero Slivers + 2-Joint Arms)
# ---------------------------------------------------------------------------

@dataclass
class RigPart:
    name: str
    image: Image.Image
    pivot_local: tuple[float, float]   # pivot inside this part's own image coords
    pivot_rig: tuple[float, float]     # pivot in normalized rig canvas coords


@dataclass
class CharacterRig:
    rig_id: str
    width: int
    height: int
    is_half_body: bool
    parts: dict[str, RigPart]
    hip_pivot: tuple[float, float]
    neck_pivot: tuple[float, float]
    left_shoulder: tuple[float, float]
    right_shoulder: tuple[float, float]
    head_top_y: float
    left_elbow: tuple[float, float] = (0.0, 0.0)
    right_elbow: tuple[float, float] = (0.0, 0.0)
    left_arm_rest_deg: float = 0.0
    right_arm_rest_deg: float = 0.0
    full_rgba: Image.Image | None = None


@dataclass
class MultiPoseCharacter:
    poses: dict[str, CharacterRig]
    default_pose: str = "idle"
    pose_order: tuple[str, ...] = field(default_factory=tuple)


def _crop_part_with_mask(
    full_rgba: np.ndarray,
    part_mask: np.ndarray,
    pivot_xy: tuple[float, float],
    name: str,
) -> RigPart | None:
    ys, xs = np.nonzero(part_mask & (full_rgba[..., 3] > 18))
    if len(xs) < 24:
        return None
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    sub = full_rgba[y0:y1, x0:x1].copy()
    sub_mask = part_mask[y0:y1, x0:x1]
    seam = Image.fromarray((sub_mask.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(1.0))
    seam_f = np.asarray(seam, dtype=np.float32) / 255.0
    sub[..., 3] = np.clip(sub[..., 3].astype(np.float32) * seam_f, 0, 255).astype(np.uint8)
    part_img = Image.fromarray(sub, mode="RGBA")
    return RigPart(
        name=name,
        image=part_img,
        pivot_local=(float(pivot_xy[0] - x0), float(pivot_xy[1] - y0)),
        pivot_rig=(float(pivot_xy[0]), float(pivot_xy[1])),
    )


def _keep_connected_component_from_seed(mask: np.ndarray, seed_mask: np.ndarray) -> np.ndarray:
    """Keep only the 8-connected component(s) of `mask` reachable from `seed_mask`."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return mask
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    sub = mask[y0:y1, x0:x1].copy()
    frontier = (sub & seed_mask[y0:y1, x0:x1]).copy()
    if not frontier.any():
        # Fall back to topmost pixel of the candidate mask (shoulder end)
        top_ys, top_xs = np.nonzero(sub)
        frontier[int(top_ys[0]), int(top_xs[0])] = True

    visited = frontier.copy()
    while frontier.any():
        nxt = np.zeros_like(frontier)
        nxt[1:, :] |= frontier[:-1, :]
        nxt[:-1, :] |= frontier[1:, :]
        nxt[:, 1:] |= frontier[:, :-1]
        nxt[:, :-1] |= frontier[:, 1:]
        nxt[1:, 1:] |= frontier[:-1, :-1]
        nxt[1:, :-1] |= frontier[:-1, 1:]
        nxt[:-1, 1:] |= frontier[1:, :-1]
        nxt[:-1, :-1] |= frontier[1:, 1:]
        nxt &= sub & (~visited)
        visited |= nxt
        frontier = nxt

    out = np.zeros_like(mask)
    out[y0:y1, x0:x1] = visited
    return out


def _detect_anatomical_cuts(alpha: np.ndarray, cut_overrides: dict[str, float] | None = None) -> dict[str, Any]:
    """Detect neck pinch, shoulder seam, armpit valleys, row-wise torso contour, and hip line."""
    h, w = alpha.shape
    opaque = alpha > 40
    ov = cut_overrides or {}

    row_widths = np.zeros(h, dtype=np.float32)
    row_centers = np.full(h, w * 0.5, dtype=np.float32)
    for y in range(h):
        xs = np.nonzero(opaque[y])[0]
        if len(xs) >= 2:
            row_widths[y] = float(xs[-1] - xs[0] + 1)
            row_centers[y] = float(xs.mean())

    k = np.ones(max(3, int(h * 0.018) | 1), dtype=np.float32)
    k /= k.sum()
    smooth_w = np.convolve(row_widths, k, mode="same")

    n_lo, n_hi = int(h * 0.16), int(h * 0.45)
    if "neckY" in ov:
        neck_y = float(ov["neckY"]) * h
    elif n_hi > n_lo + 4:
        neck_slice = smooth_w[n_lo:n_hi]
        valid_neck = np.where(neck_slice > w * 0.04, neck_slice, 1e9)
        neck_y = float(n_lo + int(np.argmin(valid_neck)))
    else:
        neck_y = h * 0.28

    head_rows = row_centers[max(0, int(h * 0.06)):max(1, int(neck_y))]
    cx = float(np.median(head_rows)) if len(head_rows) > 0 else w * 0.5

    aspect = w / max(1.0, float(h))
    is_half_body = bool(ov.get("isHalfBody", aspect > 0.74))
    default_hip_y = h * 0.96 if is_half_body else h * 0.68
    shoulder_y = float(ov["shoulderY"]) * h if "shoulderY" in ov else (neck_y + (default_hip_y - neck_y) * 0.14)

    # Detect crotch/leg split row (only below mid-torso) so central torso scan stops cleanly BEFORE the legs split!
    crotch_y = h
    if not is_half_body and "hipY" not in ov:
        c_xi_probe = int(max(1, min(w - 2, round(cx))))
        crotch_start = int(neck_y + (h - neck_y) * 0.34)
        crotch_end = int(h * 0.78)
        for y in range(crotch_start, crotch_end):
            # Look for a clear gap right near cx flanked by opaque pixels on both legs
            band = opaque[y, max(0, c_xi_probe - int(w * 0.05)) : min(w, c_xi_probe + int(w * 0.05) + 1)]
            if len(band) >= 3 and not band.all():
                has_l_leg = opaque[y, max(0, int(cx - w * 0.25)) : c_xi_probe].any()
                has_r_leg = opaque[y, c_xi_probe : min(w, int(cx + w * 0.25))].any()
                if has_l_leg and has_r_leg:
                    crotch_y = y
                    break

    hip_y = float(ov["hipY"]) * h if "hipY" in ov else min(default_hip_y, max(neck_y + (h - neck_y) * 0.38, float(crotch_y - 4)))

    # Trace central torso edge per row (`central_l[y]`, `central_r[y]`) from neck down to hip_y (above crotch).
    c_xi = int(max(1, min(w - 2, round(cx))))
    central_l = np.full(h, max(4.0, cx - w * 0.19), dtype=np.float32)
    central_r = np.full(h, min(w - 4.0, cx + w * 0.19), dtype=np.float32)
    has_gap_l = np.zeros(h, dtype=bool)
    has_gap_r = np.zeros(h, dtype=bool)

    scan_y0 = max(0, int(neck_y))
    scan_y1 = min(h, int(hip_y) + 2)
    for y in range(scan_y0, scan_y1):
        row = opaque[y]
        anchor = c_xi
        if not row[anchor]:
            found = False
            for d_off in range(1, max(4, int(w * 0.06))):
                if anchor - d_off >= 0 and row[anchor - d_off]:
                    anchor = anchor - d_off
                    found = True
                    break
                if anchor + d_off < w and row[anchor + d_off]:
                    anchor = anchor + d_off
                    found = True
                    break
            if not found:
                continue

        xl = anchor
        while xl > 0 and row[xl - 1]:
            xl -= 1
        xr = anchor
        while xr < w - 1 and row[xr + 1]:
            xr += 1

        if xl >= 3 and row[: max(1, xl - 1)].any():
            has_gap_l[y] = True
        central_l[y] = float(xl)

        if xr <= w - 4 and row[min(w - 1, xr + 2) :].any():
            has_gap_r[y] = True
        central_r[y] = float(xr)

    # Also measure outer bounding width of hips/legs below hip_y for hand isolation
    leg_l_bound = float(central_l[min(h - 1, max(0, int(hip_y)))])
    leg_r_bound = float(central_r[min(h - 1, max(0, int(hip_y)))])
    for y in range(max(0, int(hip_y)), min(h, int(hip_y + h * 0.22))):
        l_xs = np.nonzero(opaque[y, max(0, int(cx - w * 0.28)) : c_xi])[0]
        r_xs = np.nonzero(opaque[y, c_xi : min(w, int(cx + w * 0.28))])[0]
        if len(l_xs) > 0:
            leg_l_bound = min(leg_l_bound, float(max(0, int(cx - w * 0.28)) + int(l_xs[0])))
        if len(r_xs) > 0:
            leg_r_bound = max(leg_r_bound, float(c_xi + int(r_xs[-1])))

    def _find_armpit_and_shoulder(side: int) -> tuple[float, float, float, float, float, float]:
        gaps = has_gap_l if side < 0 else has_gap_r
        edges = central_l if side < 0 else central_r
        min_y = max(scan_y0 + 2, int(shoulder_y))
        max_y = min(scan_y1 - 2, int(hip_y - max(6.0, (hip_y - neck_y) * 0.12)))

        gap_ys = [
            y for y in range(min_y, max(min_y + 1, max_y))
            if gaps[y] and (w * 0.06 < abs(edges[y] - cx) < w * 0.34)
        ]

        if "torsoHalfW" in ov:
            ax = cx + side * float(ov["torsoHalfW"]) * w
            ay = float(gap_ys[0]) if gap_ys else (shoulder_y + (hip_y - shoulder_y) * 0.24)
        elif gap_ys:
            ay = float(gap_ys[0])
            sample_ys = gap_ys[: min(8, len(gap_ys))]
            ax = float(np.median([edges[y] for y in sample_ys]))
        else:
            ay = shoulder_y + (hip_y - shoulder_y) * 0.24
            ax = cx + side * w * 0.19

        sh_top_y = max(neck_y + 2.0, shoulder_y - max(4.0, (hip_y - neck_y) * 0.04))
        sh_top_x = ax + side * max(2.0, w * 0.015)
        x_probe = int(max(2, min(w - 3, round(ax + side * w * 0.025))))
        col_ys = np.nonzero(opaque[max(0, int(neck_y)) : int(ay), x_probe])[0]
        if len(col_ys) > 0:
            sh_top_y = float(max(neck_y + 2.0, int(neck_y) + int(col_ys[0])))
            sh_top_x = float(x_probe)

        # True anatomical shoulder socket center sits slightly outward/below the top ridge
        piv_x = (ax + sh_top_x) * 0.5 + side * w * 0.018
        piv_y = sh_top_y + max(6.0, (ay - sh_top_y) * 0.30)
        return ax, ay, sh_top_x, sh_top_y, piv_x, piv_y

    ax_l, ay_l, sh_top_xl, sh_top_yl, piv_xl, piv_yl = _find_armpit_and_shoulder(-1)
    ax_r, ay_r, sh_top_xr, sh_top_yr, piv_xr, piv_yr = _find_armpit_and_shoulder(+1)

    return {
        "cx": cx,
        "neck_y": neck_y,
        "shoulder_y": (piv_yl + piv_yr) * 0.5,
        "hip_y": hip_y,
        "x_sh_l": piv_xl,
        "x_sh_r": piv_xr,
        "y_sh_l": piv_yl,
        "y_sh_r": piv_yr,
        "ax_l": ax_l,
        "ay_l": ay_l,
        "sh_top_xl": sh_top_xl,
        "sh_top_yl": sh_top_yl,
        "ax_r": ax_r,
        "ay_r": ay_r,
        "sh_top_xr": sh_top_xr,
        "sh_top_yr": sh_top_yr,
        "central_l": central_l,
        "central_r": central_r,
        "has_gap_l": has_gap_l,
        "has_gap_r": has_gap_r,
        "leg_l_bound": leg_l_bound,
        "leg_r_bound": leg_r_bound,
        "is_half_body": 1.0 if is_half_body else 0.0,
    }


def _build_clean_arm_and_torso_masks(
    arr_alpha: np.ndarray,
    cuts: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build diagonal-seam, gap-isolated left_arm / right_arm / torso masks with ZERO slivers."""
    h, w = arr_alpha.shape
    opaque = arr_alpha > 32
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    cx = float(cuts["cx"])
    neck_y = float(cuts["neck_y"])
    hip_y = float(cuts["hip_y"])
    ov_y = max(3.0, h * 0.020)
    seam_ov = max(2.0, w * 0.008)

    central_l: np.ndarray = cuts["central_l"]
    central_r: np.ndarray = cuts["central_r"]
    has_gap_l: np.ndarray = cuts["has_gap_l"]
    has_gap_r: np.ndarray = cuts["has_gap_r"]

    arm_y_max = min(float(h), hip_y + h * 0.16)

    def _diag_line_x(y_arr: np.ndarray, x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
        dy = max(1.0, y1 - y0)
        t = np.clip((y_arr - y0) / dy, 0.0, 1.0)
        return x0 + (x1 - x0) * t

    # Determine hip/leg outer bounds so low-hanging hands never catch trouser pixels
    leg_min_x = float(cuts.get("leg_l_bound", max(4.0, cx - w * 0.22)))
    leg_max_x = float(cuts.get("leg_r_bound", min(w - 4.0, cx + w * 0.22)))

    # Row-wise boundary array between central torso and left/right arm
    diag_l = _diag_line_x(yy, float(cuts["sh_top_xl"]), float(cuts["sh_top_yl"]), float(cuts["ax_l"]), float(cuts["ay_l"]))
    diag_r = _diag_line_x(yy, float(cuts["sh_top_xr"]), float(cuts["sh_top_yr"]), float(cuts["ax_r"]), float(cuts["ay_r"]))

    ay_l = float(cuts["ay_l"])
    ay_r = float(cuts["ay_r"])

    # Below armpit, torso outer edge per row comes from central_l/central_r where a gap exists
    row_bound_l = np.full(h, float(cuts["ax_l"]), dtype=np.float32)
    row_bound_r = np.full(h, float(cuts["ax_r"]), dtype=np.float32)
    for y in range(h):
        if y < ay_l:
            row_bound_l[y] = float(diag_l[y, 0])
        elif y <= hip_y and has_gap_l[y]:
            row_bound_l[y] = float(central_l[y]) - 1.5
        elif y <= hip_y:
            row_bound_l[y] = min(float(cuts["ax_l"]), leg_min_x) - 2.0
        else:
            row_bound_l[y] = leg_min_x - 3.0

        if y < ay_r:
            row_bound_r[y] = float(diag_r[y, 0])
        elif y <= hip_y and has_gap_r[y]:
            row_bound_r[y] = float(central_r[y]) + 1.5
        elif y <= hip_y:
            row_bound_r[y] = max(float(cuts["ax_r"]), leg_max_x) + 2.0
        else:
            row_bound_r[y] = leg_max_x + 3.0

    # Circular ball-joint socket radius at shoulder so rotating arm never cracks open at shoulder seam
    socket_r = max(10.0, h * 0.052)
    sh_l_disk = ((xx - float(cuts["x_sh_l"])) ** 2 + (yy - float(cuts["y_sh_l"])) ** 2) <= (socket_r ** 2)
    sh_r_disk = ((xx - float(cuts["x_sh_r"])) ** 2 + (yy - float(cuts["y_sh_r"])) ** 2) <= (socket_r ** 2)

    # Candidate left/right arm masks (only allow socket overlap above ay_l/ay_r, never across gap!)
    left_cand = opaque & (
        (
            (yy >= max(0.0, float(cuts["sh_top_yl"]) - ov_y * 0.5))
            & (yy <= arm_y_max)
            & (xx <= row_bound_l[:, None] + np.where(yy < ay_l, seam_ov, 0.0))
        )
        | (sh_l_disk & (yy < ay_l + 4.0) & (xx <= float(cuts["ax_l"]) + socket_r * 0.55))
    )
    right_cand = opaque & (
        (
            (yy >= max(0.0, float(cuts["sh_top_yr"]) - ov_y * 0.5))
            & (yy <= arm_y_max)
            & (xx >= row_bound_r[:, None] - np.where(yy < ay_r, seam_ov, 0.0))
        )
        | (sh_r_disk & (yy < ay_r + 4.0) & (xx >= float(cuts["ax_r"]) - socket_r * 0.55))
    )

    seed_l = (
        left_cand
        & (yy >= float(cuts["sh_top_yl"]))
        & (yy <= min(float(h), ay_l + max(18.0, h * 0.05)))
        & (xx < float(cuts["ax_l"]) - 2.0)
    )
    if not seed_l.any():
        seed_l = left_cand & (yy <= ay_l + 24.0)
    left_arm_mask = _keep_connected_component_from_seed(left_cand, seed_l)

    seed_r = (
        right_cand
        & (yy >= float(cuts["sh_top_yr"]))
        & (yy <= min(float(h), ay_r + max(18.0, h * 0.05)))
        & (xx > float(cuts["ax_r"]) + 2.0)
    )
    if not seed_r.any():
        seed_r = right_cand & (yy <= ay_r + 24.0)
    right_arm_mask = _keep_connected_component_from_seed(right_cand, seed_r)

    # Torso keeps central body strictly inside diagonal shoulder seams & central torso edges (no outer arm stubs!)
    torso_left_inner = np.where(yy < ay_l, diag_l - seam_ov * 0.5, row_bound_l[:, None])
    torso_right_inner = np.where(yy < ay_r, diag_r + seam_ov * 0.5, row_bound_r[:, None])
    torso_mask = (
        (yy >= neck_y - ov_y * 0.5)
        & (yy <= hip_y + ov_y)
        & (xx >= torso_left_inner)
        & (xx <= torso_right_inner)
    )
    arm_core_l = left_arm_mask & (xx < np.minimum(diag_l, float(cuts["ax_l"])) - seam_ov) & (~sh_l_disk)
    arm_core_r = right_arm_mask & (xx > np.maximum(diag_r, float(cuts["ax_r"])) + seam_ov) & (~sh_r_disk)
    torso_mask = torso_mask & (~arm_core_l) & (~arm_core_r)

    return left_arm_mask, right_arm_mask, torso_mask


def _split_arm_two_joints(
    arm_mask: np.ndarray,
    shoulder_xy: tuple[float, float],
    side: int,
) -> tuple[np.ndarray | None, np.ndarray | None, tuple[float, float], float]:
    """Split a clean arm mask along its axis into `(upper_arm_mask, forearm_mask, elbow_xy, rest_deg)`."""
    ys, xs = np.nonzero(arm_mask)
    if len(xs) < 40:
        return None, None, shoulder_xy, 0.0

    sx, sy = shoulder_xy
    dx = xs.astype(np.float32) - sx
    dy = ys.astype(np.float32) - sy
    dist = np.sqrt(dx * dx + dy * dy)
    max_d = float(np.percentile(dist, 96))
    if max_d < 32.0:
        return None, None, shoulder_xy, 0.0

    distal = dist >= max_d * 0.65
    if not distal.any():
        return None, None, shoulder_xy, 0.0
    vx = float(dx[distal].mean())
    vy = float(dy[distal].mean())
    vlen = max(1e-5, math.hypot(vx, vy))
    ux, uy = vx / vlen, vy / vlen

    rest_deg = math.degrees(math.atan2(-ux, uy))

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    proj_sub = (xx - sx) * ux + (yy - sy) * uy

    elbow_proj = max_d * 0.44
    band = arm_mask[y0:y1, x0:x1] & (np.abs(proj_sub - elbow_proj) <= max(3.5, max_d * 0.05))
    if band.any():
        bys, bxs = np.nonzero(band)
        ex = float(x0 + bxs.mean())
        ey = float(y0 + bys.mean())
    else:
        ex = sx + ux * elbow_proj
        ey = sy + uy * elbow_proj

    # Circular ball-joint overlap at elbow so rotating forearm never shows a wedge crack!
    joint_ov = max(5.0, max_d * 0.065)
    elbow_disk = ((xx - ex) ** 2 + (yy - ey) ** 2) <= (joint_ov ** 2)
    upper_mask = np.zeros_like(arm_mask)
    fore_mask = np.zeros_like(arm_mask)
    sub_mask = arm_mask[y0:y1, x0:x1]
    upper_mask[y0:y1, x0:x1] = sub_mask & ((proj_sub <= elbow_proj + joint_ov * 0.6) | elbow_disk)
    fore_mask[y0:y1, x0:x1] = sub_mask & ((proj_sub >= elbow_proj - joint_ov * 0.6) | elbow_disk)

    if upper_mask.sum() < 24 or fore_mask.sum() < 24:
        return None, None, (ex, ey), rest_deg
    return upper_mask, fore_mask, (ex, ey), rest_deg


def auto_segment_character_rig(
    source_path: str | Path,
    cache_root: Path | None = None,
    cut_overrides: dict[str, float] | None = None,
    force: bool = False,
) -> CharacterRig:
    """Auto-cut ANY AI-generated character image into a cached articulated rig (with 2-joint arms).

    Also supports loading a pre-cut rig directory containing `rig.json` + part PNGs.
    """
    src = resolve_portable_path(str(source_path), ROOT_DIR) or Path(source_path)
    if src.is_dir() and (src / "rig.json").is_file():
        return _load_cached_rig_dir(src)

    if not src.exists():
        raise FileNotFoundError(f"Character sprite not found: {source_path}")

    cache_base = (cache_root or (ROOT_DIR / "cache" / "rigs")).resolve()
    stat = src.stat()
    sig = hashlib.sha256(
        json.dumps({
            "path": str(src.resolve()),
            "size": stat.st_size,
            "mtime": int(stat.st_mtime),
            "ov": cut_overrides or {},
            "v": 4,
        }, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    rig_dir = cache_base / f"rig_{sig}"
    manifest_path = rig_dir / "rig.json"

    if not force and manifest_path.is_file():
        try:
            return _load_cached_rig_dir(rig_dir)
        except Exception:
            pass

    rig_dir.mkdir(parents=True, exist_ok=True)
    raw = Image.open(src)
    fg = extract_foreground_rgba(raw)

    bbox = fg.getbbox()
    if bbox is None:
        raise ValueError(f"Foreground extraction returned empty matte for {src}")
    fg = fg.crop(bbox)
    if fg.height > 640:
        scale = 640.0 / fg.height
        fg = fg.resize((max(16, int(fg.width * scale)), 640), Image.Resampling.LANCZOS)

    full_path = rig_dir / "full.png"
    fg.save(full_path, format="PNG")

    arr = np.asarray(fg, dtype=np.uint8)
    h, w = arr.shape[:2]
    cuts = _detect_anatomical_cuts(arr[..., 3], cut_overrides=cut_overrides)
    cx = float(cuts["cx"])
    neck_y = float(cuts["neck_y"])
    sh_yl = float(cuts.get("y_sh_l", cuts["shoulder_y"]))
    sh_yr = float(cuts.get("y_sh_r", cuts["shoulder_y"]))
    hip_y = float(cuts["hip_y"])
    x_sh_l = float(cuts["x_sh_l"])
    x_sh_r = float(cuts["x_sh_r"])
    is_half = bool(cuts["is_half_body"] > 0.5)

    yy, _ = np.mgrid[0:h, 0:w]
    ov_y = max(4.0, h * 0.024)

    head_mask = (yy <= neck_y + ov_y)
    left_arm_mask, right_arm_mask, torso_mask = _build_clean_arm_and_torso_masks(arr[..., 3], cuts)
    leg_l_x = float(cuts.get("leg_l_bound", max(0.0, cx - w * 0.25))) - 4.0
    leg_r_x = float(cuts.get("leg_r_bound", min(float(w), cx + w * 0.25))) + 4.0
    _, xx = np.mgrid[0:h, 0:w]
    legs_mask = (
        ((yy >= hip_y - ov_y) & (xx >= leg_l_x) & (xx <= leg_r_x) & (~left_arm_mask) & (~right_arm_mask))
        if not is_half
        else np.zeros((h, w), dtype=bool)
    )

    l_upper, l_fore, l_elbow, l_rest_deg = _split_arm_two_joints(left_arm_mask, (x_sh_l, sh_yl), -1)
    r_upper, r_fore, r_elbow, r_rest_deg = _split_arm_two_joints(right_arm_mask, (x_sh_r, sh_yr), +1)

    part_specs: list[tuple[str, np.ndarray, tuple[float, float]]] = [
        ("head", head_mask, (cx, neck_y)),
        ("torso", torso_mask, (cx, hip_y)),
        ("left_arm", left_arm_mask, (x_sh_l, sh_yl)),
        ("right_arm", right_arm_mask, (x_sh_r, sh_yr)),
        ("legs", legs_mask, (cx, hip_y)),
    ]
    if l_upper is not None and l_fore is not None:
        part_specs.append(("left_upper_arm", l_upper, (x_sh_l, sh_yl)))
        part_specs.append(("left_forearm", l_fore, l_elbow))
    if r_upper is not None and r_fore is not None:
        part_specs.append(("right_upper_arm", r_upper, (x_sh_r, sh_yr)))
        part_specs.append(("right_forearm", r_fore, r_elbow))

    parts_meta: dict[str, Any] = {}
    parts_obj: dict[str, RigPart] = {}
    for pname, pmask, piv in part_specs:
        rp = _crop_part_with_mask(arr, pmask, piv, pname)
        if rp is not None:
            p_file = f"{pname}.png"
            rp.image.save(rig_dir / p_file, format="PNG")
            parts_obj[pname] = rp
            parts_meta[pname] = {
                "file": p_file,
                "pivotLocal": list(rp.pivot_local),
                "pivotRig": list(rp.pivot_rig),
                "size": [rp.image.width, rp.image.height],
            }

    manifest = {
        "rigId": f"rig_{sig}",
        "version": 3,
        "source": str(src),
        "width": w,
        "height": h,
        "isHalfBody": is_half,
        "hipPivot": [cx, hip_y],
        "neckPivot": [cx, neck_y],
        "leftShoulder": [x_sh_l, sh_yl],
        "rightShoulder": [x_sh_r, sh_yr],
        "leftElbow": list(l_elbow),
        "rightElbow": list(r_elbow),
        "leftArmRestDeg": round(l_rest_deg, 2),
        "rightArmRestDeg": round(r_rest_deg, 2),
        "headTopY": 0.0,
        "parts": parts_meta,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return CharacterRig(
        rig_id=manifest["rigId"],
        width=w,
        height=h,
        is_half_body=is_half,
        parts=parts_obj,
        hip_pivot=(cx, hip_y),
        neck_pivot=(cx, neck_y),
        left_shoulder=(x_sh_l, sh_yl),
        right_shoulder=(x_sh_r, sh_yr),
        head_top_y=0.0,
        left_elbow=l_elbow,
        right_elbow=r_elbow,
        left_arm_rest_deg=l_rest_deg,
        right_arm_rest_deg=r_rest_deg,
        full_rgba=fg,
    )


def _load_cached_rig_dir(rig_dir: Path) -> CharacterRig:
    manifest = json.loads((rig_dir / "rig.json").read_text(encoding="utf-8"))
    parts_obj: dict[str, RigPart] = {}
    for pname, pm in (manifest.get("parts") or {}).items():
        img = Image.open(rig_dir / pm["file"]).convert("RGBA")
        parts_obj[pname] = RigPart(
            name=pname,
            image=img,
            pivot_local=(float(pm["pivotLocal"][0]), float(pm["pivotLocal"][1])),
            pivot_rig=(float(pm["pivotRig"][0]), float(pm["pivotRig"][1])),
        )
    full_path = rig_dir / "full.png"
    full_rgba = Image.open(full_path).convert("RGBA") if full_path.is_file() else None
    le = manifest.get("leftElbow") or manifest["leftShoulder"]
    re = manifest.get("rightElbow") or manifest["rightShoulder"]
    return CharacterRig(
        rig_id=str(manifest.get("rigId", rig_dir.name)),
        width=int(manifest["width"]),
        height=int(manifest["height"]),
        is_half_body=bool(manifest.get("isHalfBody", False)),
        parts=parts_obj,
        hip_pivot=(float(manifest["hipPivot"][0]), float(manifest["hipPivot"][1])),
        neck_pivot=(float(manifest["neckPivot"][0]), float(manifest["neckPivot"][1])),
        left_shoulder=(float(manifest["leftShoulder"][0]), float(manifest["leftShoulder"][1])),
        right_shoulder=(float(manifest["rightShoulder"][0]), float(manifest["rightShoulder"][1])),
        head_top_y=float(manifest.get("headTopY", 0.0)),
        left_elbow=(float(le[0]), float(le[1])),
        right_elbow=(float(re[0]), float(re[1])),
        left_arm_rest_deg=float(manifest.get("leftArmRestDeg", 0.0)),
        right_arm_rest_deg=float(manifest.get("rightArmRestDeg", 0.0)),
        full_rgba=full_rgba,
    )


@lru_cache(maxsize=24)
def get_cached_character_rig(source_path_str: str) -> CharacterRig | None:
    if not source_path_str:
        return None
    try:
        return auto_segment_character_rig(source_path_str)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 3. Multi-Pose Loading (Dict / Pose Folder / Sprite Sheet Grid)
# ---------------------------------------------------------------------------

_IMAGE_EXTS = {".png", ".webp", ".jpg", ".jpeg"}


def _slice_pose_grid_to_cache(grid_cfg: dict[str, Any]) -> dict[str, str]:
    """Slice a sprite sheet / pose grid image into individual cached pose PNGs."""
    raw_path = str(grid_cfg.get("path") or grid_cfg.get("imagePath") or "").strip()
    src = resolve_portable_path(raw_path, ROOT_DIR) or Path(raw_path)
    if not raw_path or not src.is_file():
        return {}
    cols = max(1, int(grid_cfg.get("cols", 2) or 2))
    rows = max(1, int(grid_cfg.get("rows", 2) or 2))
    names = list(grid_cfg.get("names") or grid_cfg.get("poses") or [])
    if not names:
        defaults = ["idle", "explain", "point", "shock", "think", "celebrate"]
        names = [defaults[i] if i < len(defaults) else f"pose_{i}" for i in range(cols * rows)]

    stat = src.stat()
    sig = hashlib.sha256(
        json.dumps({"src": str(src.resolve()), "sz": stat.st_size, "mt": int(stat.st_mtime), "c": cols, "r": rows, "n": names}).encode("utf-8")
    ).hexdigest()[:14]
    out_dir = (ROOT_DIR / "cache" / "rigs" / f"grid_{sig}").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    sheet = Image.open(src).convert("RGBA")
    cw = max(8, sheet.width // cols)
    ch = max(8, sheet.height // rows)
    result: dict[str, str] = {}
    for idx, pname in enumerate(names[: cols * rows]):
        r, c = divmod(idx, cols)
        tile_path = out_dir / f"{str(pname).strip().lower()}.png"
        if not tile_path.is_file():
            cell = sheet.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
            fg = extract_foreground_rgba(cell)
            bbox = fg.getbbox()
            if bbox is None:
                continue
            fg.crop(bbox).save(tile_path, format="PNG")
        result[str(pname).strip().lower()] = str(tile_path)
    return result


def _collect_pose_paths_from_cfg(narrator_cfg: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Resolve `poses` dict, `poseDir`, `poseGrid`, and fallback `imagePath` into normalized paths."""
    pose_paths: dict[str, str] = {}
    default_pose = str(narrator_cfg.get("defaultPose") or "idle").strip().lower()

    # 1. Explicit `poses` dictionary
    raw_poses = narrator_cfg.get("poses")
    if isinstance(raw_poses, dict):
        for k, val in raw_poses.items():
            pkey = str(k).strip().lower()
            if not pkey:
                continue
            p_raw = str(val.get("path") or val.get("imagePath") or "") if isinstance(val, dict) else str(val or "")
            p_raw = p_raw.strip()
            if p_raw:
                pose_paths[pkey] = p_raw

    # 2. Directory of pose images (`poseDir` / `posesDir`, or `imagePath` as directory without rig.json)
    dir_raw = str(narrator_cfg.get("poseDir") or narrator_cfg.get("posesDir") or "").strip()
    if not dir_raw:
        img_raw = str(narrator_cfg.get("imagePath") or narrator_cfg.get("rigPath") or "").strip()
        if img_raw:
            cand_dir = Path(img_raw) if Path(img_raw).is_dir() else (ROOT_DIR / img_raw)
            if cand_dir.is_dir() and not (cand_dir / "rig.json").is_file():
                dir_raw = str(cand_dir)
    if dir_raw:
        pdir = Path(dir_raw) if Path(dir_raw).is_dir() else (ROOT_DIR / dir_raw)
        if pdir.is_dir():
            for fp in sorted(pdir.iterdir()):
                if fp.is_file() and fp.suffix.lower() in _IMAGE_EXTS:
                    pose_paths.setdefault(fp.stem.strip().lower(), str(fp))

    # 3. Sprite sheet grid (`poseGrid` / `spriteSheet`)
    grid_cfg = narrator_cfg.get("poseGrid") or narrator_cfg.get("spriteSheet")
    if isinstance(grid_cfg, dict):
        for k, v in _slice_pose_grid_to_cache(grid_cfg).items():
            pose_paths.setdefault(k, v)

    # 4. Single image fallback
    fallback_img = str(narrator_cfg.get("imagePath") or narrator_cfg.get("rigPath") or "").strip()
    if fallback_img and not pose_paths:
        pose_paths[default_pose] = fallback_img

    return pose_paths, default_pose


@lru_cache(maxsize=24)
def _cached_multi_pose_from_items(items: tuple[tuple[str, str], ...], default_pose: str) -> MultiPoseCharacter | None:
    poses: dict[str, CharacterRig] = {}
    order: list[str] = []
    for pkey, pstr in items:
        rig = get_cached_character_rig(pstr)
        if rig is not None:
            poses[pkey] = rig
            order.append(pkey)
    if not poses:
        return None
    if default_pose not in poses:
        for pref in ("idle", "explain", "neutral"):
            if pref in poses:
                default_pose = pref
                break
        else:
            default_pose = order[0]
    return MultiPoseCharacter(poses=poses, default_pose=default_pose, pose_order=tuple(order))


def resolve_narrator_poses(narrator_cfg: dict[str, Any] | None) -> MultiPoseCharacter | None:
    if not isinstance(narrator_cfg, dict):
        return None
    pose_paths, default_pose = _collect_pose_paths_from_cfg(narrator_cfg)
    if not pose_paths:
        return None
    items = tuple((k, pose_paths[k]) for k in sorted(pose_paths.keys()))
    return _cached_multi_pose_from_items(items, default_pose)


# ---------------------------------------------------------------------------
# 4. Pose State Machine & Decisive Eased Beat Keyframes (Zero Arm-Flapping!)
# ---------------------------------------------------------------------------

def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))


def _ease_out_cubic(x: float) -> float:
    x = _clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def _ease_out_back(x: float, overshoot: float = 1.45) -> float:
    x = _clamp01(x)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def map_moveset_to_pose_name(move_set: str, available_poses: Iterable[str], fallback: str = "idle") -> str:
    """Resolve a semantic `moveSet` or pose alias cleanly to an available pose key."""
    avail = [str(p).lower().strip() for p in available_poses]
    if not avail:
        return fallback
    ms = (move_set or "").lower().strip()
    if ms in avail:
        return ms

    alias_groups: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("point", "chart", "board", "vox-point", "telescope"), ("point", "point_right", "point_left", "explain")),
        (("shock", "panic", "excited", "eureka", "celebrate", "twist"), ("shock", "excited", "surprise", "point", "explain")),
        (("think", "shrug", "doubt", "facepalm", "scroll"), ("think", "doubt", "confused", "explain", "idle")),
        (("explain", "talk", "schematic"), ("explain", "talk", "idle")),
        (("idle", "breathe", "neutral"), ("idle", "neutral", "explain")),
    ]
    for triggers, targets in alias_groups:
        if any(tok in ms for tok in triggers):
            for tgt in targets:
                if tgt in avail:
                    return tgt
    return fallback if fallback in avail else avail[0]


def _default_pose_beats(
    move_set: str,
    available_poses: Sequence[str],
    default_pose: str,
) -> list[dict[str, Any]]:
    """Auto-schedule at most 1-2 crisp, decisive beats for a scene (never continuous flapping)."""
    ms = (move_set or "talk-explain-gestures").lower().strip()
    if len(available_poses) >= 2:
        start_pose = "idle" if "idle" in available_poses else ("explain" if "explain" in available_poses else default_pose)
        target_pose = map_moveset_to_pose_name(ms, available_poses, fallback=start_pose)
        if target_pose != start_pose:
            return [
                {"atProgress": 0.0, "pose": start_pose, "moveSet": "idle-breathe"},
                {"atProgress": 0.12, "pose": target_pose, "moveSet": ms},
            ]
        return [{"atProgress": 0.0, "pose": target_pose, "moveSet": ms}]

    # Single-pose rig: enter briefly in calm stance, then hit decisive target moveSet cleanly
    if ms not in ("idle-breathe", "idle"):
        return [
            {"atProgress": 0.0, "pose": default_pose, "moveSet": "idle-breathe"},
            {"atProgress": 0.08, "pose": default_pose, "moveSet": ms},
        ]
    return [{"atProgress": 0.0, "pose": default_pose, "moveSet": ms}]


def evaluate_pose_state_machine(
    t_scene: float,
    scene_p: float,
    scene_duration: float,
    move_set: str,
    pose_beats: Sequence[dict[str, Any]] | None,
    available_poses: Sequence[str],
    default_pose: str = "idle",
) -> dict[str, Any]:
    """Evaluate active pose, cross-dissolve blend, anticipation dip, and squash-stretch pop."""
    dur = max(0.6, float(scene_duration or 3.5))
    p = _clamp01(scene_p)
    avail = [str(k).lower().strip() for k in available_poses] or [default_pose]

    raw_beats: list[dict[str, Any]] = []
    if isinstance(pose_beats, (list, tuple)) and len(pose_beats) > 0:
        for idx, b in enumerate(pose_beats):
            if not isinstance(b, dict):
                continue
            if "atProgress" in b:
                bp = _clamp01(float(b.get("atProgress", 0.0) or 0.0))
            elif "atSec" in b:
                bp = _clamp01(float(b.get("atSec", 0.0) or 0.0) / dur)
            else:
                bp = 0.0 if idx == 0 else min(0.85, idx * 0.40)
            req_pose = str(b.get("pose") or "").strip().lower()
            req_ms = str(b.get("moveSet") or move_set or "talk-explain-gestures").strip()
            resolved_pose = (
                req_pose if req_pose in avail
                else map_moveset_to_pose_name(req_pose or req_ms, avail, fallback=default_pose)
            )
            raw_beats.append({
                "atProgress": bp,
                "pose": resolved_pose,
                "moveSet": req_ms,
                "emote": str(b.get("emote") or ""),
            })
        raw_beats.sort(key=lambda item: float(item["atProgress"]))
    if not raw_beats:
        raw_beats = _default_pose_beats(move_set, avail, default_pose)

    if raw_beats[0]["atProgress"] > 0.02:
        init_pose = "idle" if "idle" in avail else raw_beats[0]["pose"]
        raw_beats.insert(0, {"atProgress": 0.0, "pose": init_pose, "moveSet": "idle-breathe", "emote": ""})

    cur_idx = 0
    for i, b in enumerate(raw_beats):
        if p + 1e-6 >= float(b["atProgress"]):
            cur_idx = i
        else:
            break

    cur_b = raw_beats[cur_idx]
    prev_b = raw_beats[max(0, cur_idx - 1)]
    dt_since_beat = max(0.0, (p - float(cur_b["atProgress"])) * dur)

    # Pre-beat anticipation check (last 70ms right before next beat)
    anticipation = 0.0
    if cur_idx + 1 < len(raw_beats):
        nxt_b = raw_beats[cur_idx + 1]
        dt_to_next = (float(nxt_b["atProgress"]) - p) * dur
        if 0.0 <= dt_to_next <= 0.075:
            anticipation = math.sin(_clamp01(1.0 - dt_to_next / 0.075) * math.pi)

    # Fast 100ms cross-dissolve + 220ms squash-and-stretch settle (1.04 -> 1.0)
    dissolve_dur = 0.10
    settle_dur = 0.22
    is_transitioning = cur_idx > 0 or (len(raw_beats) == 1 and dt_since_beat < settle_dur)
    blend = _clamp01(dt_since_beat / dissolve_dur) if (cur_idx > 0 and prev_b["pose"] != cur_b["pose"]) else 1.0
    pop_t = _clamp01(dt_since_beat / settle_dur) if is_transitioning else 1.0

    # Squash-and-stretch pop: 1.04 -> 1.0 using eased damped overshoot
    if anticipation > 0.01:
        pop_sy = 1.0 - 0.032 * anticipation
        pop_sx = 1.0 + 0.026 * anticipation
        pop_y = 4.5 * anticipation
    elif is_transitioning and pop_t < 1.0:
        # Bell curve peaking at 1.04 vertically right after switch, then settling cleanly to 1.0
        bump = math.sin(pop_t * math.pi) * (1.0 - pop_t * 0.35)
        pop_sy = 1.0 + 0.040 * bump
        pop_sx = 1.0 - 0.025 * bump
        pop_y = -4.0 * bump
    else:
        pop_sx, pop_sy, pop_y = 1.0, 1.0, 0.0

    return {
        "cur_pose": cur_b["pose"],
        "prev_pose": prev_b["pose"],
        "blend": blend,
        "pop_sx": pop_sx,
        "pop_sy": pop_sy,
        "pop_y": pop_y,
        "cur_move_set": cur_b["moveSet"],
        "prev_move_set": prev_b["moveSet"],
        "beat_local_p": _clamp01(dt_since_beat / 0.24),
        "beat_emote": cur_b.get("emote", ""),
        "dt_since_beat": dt_since_beat,
    }


def _target_rig_angles(
    move_set: str,
    left_rest_deg: float,
    right_rest_deg: float,
) -> dict[str, float | str]:
    """Compute settled, natural 2-joint posture offsets relative to the rig's rest arm angles."""
    ms = (move_set or "talk-explain-gestures").lower().strip()

    # Tuck wide A-pose arms comfortably inward toward ~16 deg from vertical during idle/explain
    tuck_l = max(-22.0, min(6.0, 16.0 - left_rest_deg))
    tuck_r = min(22.0, max(-6.0, -16.0 - right_rest_deg))

    base: dict[str, float | str] = {
        "root_y": 0.0,
        "torso_deg": 0.0,
        "head_deg": 0.0,
        "l_upper_deg": tuck_l,
        "l_fore_deg": -18.0,
        "r_upper_deg": tuck_r,
        "r_fore_deg": 18.0,
        "emote": "",
    }

    if ms in ("idle-breathe", "idle", "neutral"):
        base.update(
            l_upper_deg=tuck_l,
            l_fore_deg=-10.0,
            r_upper_deg=tuck_r,
            r_fore_deg=10.0,
        )
    elif ms in ("talk-explain-gestures", "explain", "vox-explain-schematic"):
        base.update(
            torso_deg=-2.0,
            head_deg=2.8,
            l_upper_deg=tuck_l * 0.75,
            l_fore_deg=-26.0,
            r_upper_deg=tuck_r * 0.45 - 6.0,
            r_fore_deg=28.0,
        )
    elif ms in ("point-at-chart-high", "point-right", "vox-point-map", "point"):
        base.update(
            torso_deg=3.5,
            head_deg=-5.0,
            l_upper_deg=tuck_l,
            l_fore_deg=-14.0,
            r_upper_deg=-28.0,
            r_fore_deg=-26.0,
            emote="📈" if ms == "point-at-chart-high" else "",
        )
    elif ms in ("point-at-board-side", "point-left"):
        base.update(
            torso_deg=-3.5,
            head_deg=5.0,
            l_upper_deg=28.0,
            l_fore_deg=26.0,
            r_upper_deg=tuck_r,
            r_fore_deg=14.0,
        )
    elif ms in ("panic-head-grab", "shock-hands-up", "shock"):
        base.update(
            root_y=-3.5,
            torso_deg=-2.5,
            head_deg=-4.0,
            l_upper_deg=24.0,
            l_fore_deg=-52.0,
            r_upper_deg=-24.0,
            r_fore_deg=52.0,
            emote="⚡",
        )
    elif ms in ("shrug-confused", "doubt", "think"):
        base.update(
            torso_deg=2.0,
            head_deg=7.0,
            l_upper_deg=8.0,
            l_fore_deg=-34.0,
            r_upper_deg=-8.0,
            r_fore_deg=34.0,
            emote="?",
        )
    elif ms in ("eureka-lightbulb", "twist-reveal"):
        base.update(
            torso_deg=-3.5,
            head_deg=-6.5,
            l_upper_deg=tuck_l,
            l_fore_deg=-12.0,
            r_upper_deg=-30.0,
            r_fore_deg=-30.0,
            emote="💡",
        )
    elif ms in ("celebrate-stonks-up", "excited-hook", "excited"):
        base.update(
            root_y=-5.0,
            torso_deg=-2.0,
            head_deg=-4.0,
            l_upper_deg=24.0,
            l_fore_deg=14.0,
            r_upper_deg=-24.0,
            r_fore_deg=-14.0,
            emote="!",
        )
    elif ms in ("facepalm-disappointed", "serious-warning"):
        base.update(
            torso_deg=4.5,
            head_deg=9.0,
            l_upper_deg=tuck_l,
            l_fore_deg=-12.0,
            r_upper_deg=-14.0,
            r_fore_deg=54.0,
        )
    return base


def _evaluate_narrator_motion(
    move_set: str,
    t: float,
    voice_amp: float,
    *,
    prev_move_set: str | None = None,
    beat_local_p: float = 1.0,
    left_rest_deg: float = 28.0,
    right_rest_deg: float = -28.0,
) -> dict[str, float | str]:
    """Compute eased 1-beat posture interpolation + calm living breath & speech nod (zero arm-flapping)."""
    amp = max(0.0, min(1.0, float(voice_amp)))
    breathe = math.sin(t * 2.1)
    # Damped speech head cadence (subtle, never frantic oscillation)
    speech_nod = math.sin(t * 6.2) * (1.8 * amp)

    tgt = _target_rig_angles(move_set, left_rest_deg, right_rest_deg)
    src = _target_rig_angles(prev_move_set or move_set, left_rest_deg, right_rest_deg)
    blend = _ease_out_back(beat_local_p, 1.18) if prev_move_set and prev_move_set != move_set else 1.0

    def _lerp(k: str) -> float:
        return float(src[k]) + (float(tgt[k]) - float(src[k])) * blend

    # Subtle periodic micro-blink head settle (~90ms every 3.4s)
    blink_phase = t % 3.4
    blink_squash = 0.014 if 3.22 <= blink_phase <= 3.32 else 0.0

    l_up = _lerp("l_upper_deg") + breathe * 1.1
    r_up = _lerp("r_upper_deg") - breathe * 1.1
    l_fo = _lerp("l_fore_deg") + breathe * 1.4
    r_fo = _lerp("r_fore_deg") - breathe * 1.4

    return {
        "root_x": 0.0,
        "root_y": _lerp("root_y") + breathe * 1.6 - amp * 2.2,
        "squash_x": 1.0 - amp * 0.008 + blink_squash * 0.5,
        "stretch_y": 1.0 + breathe * 0.007 + amp * 0.012 - blink_squash,
        "torso_deg": _lerp("torso_deg") + breathe * 0.9,
        "head_deg": _lerp("head_deg") + breathe * 1.2 + speech_nod,
        "left_upper_deg": l_up,
        "left_forearm_deg": l_fo,
        "right_upper_deg": r_up,
        "right_forearm_deg": r_fo,
        # Keep legacy single-arm values populated too
        "left_arm_deg": l_up,
        "right_arm_deg": r_up,
        "emote": str(tgt.get("emote") or ""),
    }


# ---------------------------------------------------------------------------
# 5. Compositors (Single Rig + Multi-Pose Cross-Dissolve + Studio Rim Glow)
# ---------------------------------------------------------------------------

def _rot2d(dx: float, dy: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return dx * c - dy * s, dx * s + dy * c


def _paste_pivoted_part(
    canvas: Image.Image,
    part: RigPart,
    target_xy: tuple[float, float],
    angle_deg: float,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> None:
    """Rotate a sprite smoothly around its true anatomical pivot and paste onto `canvas`."""
    im = part.image
    px, py = part.pivot_local
    if abs(scale_x - 1.0) > 0.003 or abs(scale_y - 1.0) > 0.003:
        nw = max(2, int(round(im.width * scale_x)))
        nh = max(2, int(round(im.height * scale_y)))
        im = im.resize((nw, nh), Image.Resampling.BICUBIC)
        px *= scale_x
        py *= scale_y

    # Circular radius padding ensures NO rotated limb/fingertip corner ever clips!
    max_dx = max(px, im.width - px)
    max_dy = max(py, im.height - py)
    radius = int(math.ceil(math.hypot(max_dx, max_dy))) + 6
    padded = Image.new("RGBA", (radius * 2, radius * 2), (0, 0, 0, 0))
    padded.paste(im, (int(round(radius - px)), int(round(radius - py))))

    if abs(angle_deg) > 0.15:
        rotated = padded.rotate(-angle_deg, resample=Image.Resampling.BILINEAR, expand=False)
    else:
        rotated = padded

    tx = int(round(target_xy[0] - radius))
    ty = int(round(target_xy[1] - radius))
    canvas.alpha_composite(rotated, (tx, ty))


def _draw_narrator_emote(draw: ImageDraw.ImageDraw, cx: float, cy: float, emote: str, accent: tuple[int, int, int]) -> None:
    if not emote:
        return
    r = 22
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(16, 22, 34, 232), outline=(*accent, 245), width=2)
    sym = "?" if emote == "?" else ("!" if emote in ("!", "⚡") else ("▲" if emote == "📈" else "*"))
    f = load_studio_font("bold", 24)
    tw = draw.textlength(sym, font=f)
    draw.text((cx - tw * 0.5, cy - 14), sym, font=f, fill=(*accent, 255))


def _apply_rim_and_resize(
    canvas: Image.Image,
    rig_height: int,
    target_height: int,
    accent_rgb: tuple[int, int, int],
    flip_horizontal: bool = False,
) -> Image.Image:
    if flip_horizontal:
        canvas = canvas.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    # Downsample BEFORE rim-glow blur for 6x faster 30fps compositing at identical visual quality!
    scale_out = max(32, int(target_height)) / max(1.0, float(rig_height))
    out_w = max(32, int(round(canvas.width * scale_out)))
    out_h = max(32, int(round(canvas.height * scale_out)))
    resized = canvas.resize((out_w, out_h), Image.Resampling.BILINEAR)

    alpha_ch = resized.split()[3]
    glow_alpha = alpha_ch.filter(ImageFilter.GaussianBlur(3.2))
    glow_layer = Image.new("RGBA", resized.size, (*accent_rgb, 112))
    glow_out = Image.composite(glow_layer, Image.new("RGBA", resized.size, (0, 0, 0, 0)), glow_alpha)
    glow_out.alpha_composite(resized)
    return glow_out


def _quantize_cartoon_time(t_scene: float, cartoon_fps: int) -> float:
    if cartoon_fps and cartoon_fps > 0:
        return math.floor(max(0.0, t_scene) * cartoon_fps) / float(cartoon_fps)
    return max(0.0, t_scene)


def _render_single_rig_canvas(
    rig: CharacterRig,
    t_eval: float,
    move_set: str,
    voice_amp: float,
    *,
    prev_move_set: str | None = None,
    beat_local_p: float = 1.0,
    pop_sx: float = 1.0,
    pop_sy: float = 1.0,
    pop_y: float = 0.0,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    emote_override: str = "",
    preserve_native_pose: bool = False,
) -> Image.Image:
    """Render an unscaled RGBA canvas for one `CharacterRig`."""
    pad_x = int(rig.width * 0.72)
    pad_y = int(rig.height * 0.40)
    cw = rig.width + pad_x * 2
    ch = rig.height + pad_y * 2
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    if preserve_native_pose and rig.full_rgba is not None:
        # Multi-pose sprite mode: preserve the artist's drawn arms/hands intact, add living breathe + nod + pop!
        breathe = math.sin(t_eval * 2.1)
        amp = max(0.0, min(1.0, float(voice_amp)))
        blink_phase = t_eval % 3.4
        blink_sq = 0.015 if 3.22 <= blink_phase <= 3.32 else 0.0
        sx = pop_sx * (1.0 - amp * 0.008)
        sy = pop_sy * (1.0 + breathe * 0.007 + amp * 0.012 - blink_sq)
        tilt = breathe * 0.8 + math.sin(t_eval * 5.8) * (1.4 * amp)
        anchor_x = pad_x + rig.hip_pivot[0]
        anchor_y = pad_y + rig.height + pop_y + breathe * 1.4 - amp * 2.0
        sprite_part = RigPart(
            name="full",
            image=rig.full_rgba,
            pivot_local=(float(rig.hip_pivot[0]), float(rig.height)),
            pivot_rig=(float(rig.hip_pivot[0]), float(rig.height)),
        )
        _paste_pivoted_part(canvas, sprite_part, (anchor_x, anchor_y), tilt, sx, sy)
        if emote_override:
            d = ImageDraw.Draw(canvas, "RGBA")
            _draw_narrator_emote(
                d,
                pad_x + rig.neck_pivot[0] + rig.width * 0.28,
                max(28.0, pad_y + rig.neck_pivot[1] - rig.height * 0.24),
                emote_override,
                accent_rgb,
            )
        return canvas

    pose = _evaluate_narrator_motion(
        move_set,
        t_eval,
        voice_amp,
        prev_move_set=prev_move_set,
        beat_local_p=beat_local_p,
        left_rest_deg=rig.left_arm_rest_deg or 28.0,
        right_rest_deg=rig.right_arm_rest_deg or -28.0,
    )

    ox = pad_x + float(pose["root_x"])
    oy = pad_y + float(pose["root_y"]) + pop_y
    hip_x = ox + rig.hip_pivot[0]
    hip_y = oy + rig.hip_pivot[1]

    torso_deg = float(pose["torso_deg"])
    head_deg = float(pose["head_deg"])
    sx = float(pose["squash_x"]) * pop_sx
    sy = float(pose["stretch_y"]) * pop_sy

    def _world_from_hip(pt: tuple[float, float]) -> tuple[float, float]:
        dx = (pt[0] - rig.hip_pivot[0]) * sx
        dy = (pt[1] - rig.hip_pivot[1]) * sy
        rx, ry = _rot2d(dx, dy, torso_deg)
        return hip_x + rx, hip_y + ry

    neck_w = _world_from_hip(rig.neck_pivot)
    lsh_w = _world_from_hip(rig.left_shoulder)
    rsh_w = _world_from_hip(rig.right_shoulder)

    if "legs" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["legs"], (hip_x, hip_y), 0.0, sx, 1.0)

    # Hierarchical 2-joint left arm (`upper_arm -> elbow -> forearm`), or clean single-part fallback
    l_up_deg = float(pose["left_upper_deg"])
    l_fo_deg = float(pose["left_forearm_deg"])
    if "left_upper_arm" in rig.parts and "left_forearm" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["left_upper_arm"], lsh_w, torso_deg + l_up_deg, sx, sy)
        edx = (rig.left_elbow[0] - rig.left_shoulder[0]) * sx
        edy = (rig.left_elbow[1] - rig.left_shoulder[1]) * sy
        erx, ery = _rot2d(edx, edy, torso_deg + l_up_deg)
        _paste_pivoted_part(canvas, rig.parts["left_forearm"], (lsh_w[0] + erx, lsh_w[1] + ery), torso_deg + l_up_deg + l_fo_deg, sx, sy)
    elif "left_arm" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["left_arm"], lsh_w, torso_deg + l_up_deg, sx, sy)

    if "torso" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["torso"], (hip_x, hip_y), torso_deg, sx, sy)

    # Hierarchical 2-joint right arm (`upper_arm -> elbow -> forearm`)
    r_up_deg = float(pose["right_upper_deg"])
    r_fo_deg = float(pose["right_forearm_deg"])
    if "right_upper_arm" in rig.parts and "right_forearm" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["right_upper_arm"], rsh_w, torso_deg + r_up_deg, sx, sy)
        edx = (rig.right_elbow[0] - rig.right_shoulder[0]) * sx
        edy = (rig.right_elbow[1] - rig.right_shoulder[1]) * sy
        erx, ery = _rot2d(edx, edy, torso_deg + r_up_deg)
        _paste_pivoted_part(canvas, rig.parts["right_forearm"], (rsh_w[0] + erx, rsh_w[1] + ery), torso_deg + r_up_deg + r_fo_deg, sx, sy)
    elif "right_arm" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["right_arm"], rsh_w, torso_deg + r_up_deg, sx, sy)

    if "head" in rig.parts:
        _paste_pivoted_part(canvas, rig.parts["head"], neck_w, torso_deg + head_deg, sx, sy)

    emote = emote_override or str(pose.get("emote") or "")
    if emote:
        d = ImageDraw.Draw(canvas, "RGBA")
        _draw_narrator_emote(d, neck_w[0] + rig.width * 0.28, max(28.0, neck_w[1] - rig.height * 0.26), emote, accent_rgb)

    return canvas


def render_rigged_character_rgba(
    rig: CharacterRig,
    target_height: int,
    t_scene: float,
    *,
    move_set: str = "talk-explain-gestures",
    voice_amp: float = 0.35,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    flip_horizontal: bool = False,
    emote_override: str = "",
    scene_p: float | None = None,
    scene_duration: float = 3.5,
    pose_beats: Sequence[dict[str, Any]] | None = None,
    cartoon_fps: int = 12,
) -> Image.Image:
    """Render one animated RGBA frame of an auto-cut 2-joint AI character rig with decisive beats."""
    dur = max(0.6, float(scene_duration or 3.5))
    p = _clamp01((t_scene / dur) if scene_p is None else scene_p)
    sm = evaluate_pose_state_machine(
        t_scene, p, dur, move_set, pose_beats, [move_set], default_pose=move_set
    )
    t_eval = _quantize_cartoon_time(t_scene, cartoon_fps)
    canvas = _render_single_rig_canvas(
        rig,
        t_eval,
        str(sm["cur_move_set"]),
        voice_amp,
        prev_move_set=str(sm["prev_move_set"]),
        beat_local_p=float(sm["beat_local_p"]),
        pop_sx=float(sm["pop_sx"]),
        pop_sy=float(sm["pop_sy"]),
        pop_y=float(sm["pop_y"]),
        accent_rgb=accent_rgb,
        emote_override=emote_override or str(sm.get("beat_emote") or ""),
        preserve_native_pose=False,
    )
    return _apply_rim_and_resize(canvas, rig.height, target_height, accent_rgb, flip_horizontal=flip_horizontal)


@lru_cache(maxsize=48)
def _scaled_full_rgba(rig_id: str, target_h: int, full_rgba_bytes: bytes, orig_size: tuple[int, int]) -> Image.Image:
    im = Image.frombytes("RGBA", orig_size, full_rgba_bytes)
    sc = max(32, int(target_h)) / max(1.0, float(orig_size[1]))
    nw = max(16, int(round(orig_size[0] * sc)))
    nh = max(32, int(target_h))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


@lru_cache(maxsize=128)
def _cached_multipose_frame(
    cur_rig_id: str,
    prev_rig_id: str,
    t_eval: float,
    q_amp: float,
    pop_sx: float,
    pop_sy: float,
    pop_y: float,
    blend_q: float,
    target_height: int,
    accent_rgb: tuple[int, int, int],
    flip_horizontal: bool,
    emote: str,
    cur_full_bytes: bytes,
    cur_size: tuple[int, int],
    cur_hip_x_ratio: float,
    cur_neck_x_ratio: float,
    cur_neck_y_ratio: float,
    prev_full_bytes: bytes,
    prev_size: tuple[int, int],
    prev_hip_x_ratio: float,
) -> Image.Image:
    """Fast target-resolution multi-pose compositor with 12fps cartoon LRU frame cache."""
    th = max(32, int(target_height))
    cur_im = _scaled_full_rgba(cur_rig_id, th, cur_full_bytes, cur_size)
    cw = int(cur_im.width * 1.48) + 24
    ch = int(th * 1.24) + 24
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    breathe = math.sin(t_eval * 2.1)
    blink_sq = 0.015 if 3.22 <= (t_eval % 3.4) <= 3.32 else 0.0
    sx = pop_sx * (1.0 - q_amp * 0.008)
    sy = pop_sy * (1.0 + breathe * 0.007 + q_amp * 0.012 - blink_sq)
    tilt = breathe * 0.8 + math.sin(t_eval * 5.8) * (1.4 * q_amp)

    pad_x = (cw - cur_im.width) * 0.5
    pad_y = ch - th - 8
    hip_x = pad_x + cur_im.width * cur_hip_x_ratio
    anchor_y = pad_y + th + (pop_y * (th / 640.0)) + breathe * 1.1 - q_amp * 1.5

    sp_cur = RigPart(
        name="full",
        image=cur_im,
        pivot_local=(cur_im.width * cur_hip_x_ratio, float(th)),
        pivot_rig=(cur_im.width * cur_hip_x_ratio, float(th)),
    )
    _paste_pivoted_part(canvas, sp_cur, (hip_x, anchor_y), tilt, sx, sy)

    if blend_q < 0.995 and prev_full_bytes and prev_rig_id != cur_rig_id:
        prev_im = _scaled_full_rgba(prev_rig_id, th, prev_full_bytes, prev_size)
        prev_canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sp_prev = RigPart(
            name="full_prev",
            image=prev_im,
            pivot_local=(prev_im.width * prev_hip_x_ratio, float(th)),
            pivot_rig=(prev_im.width * prev_hip_x_ratio, float(th)),
        )
        _paste_pivoted_part(prev_canvas, sp_prev, (pad_x + prev_im.width * prev_hip_x_ratio, anchor_y), tilt, sx, sy)
        canvas = Image.blend(prev_canvas, canvas, _ease_out_cubic(blend_q))

    if emote:
        d = ImageDraw.Draw(canvas, "RGBA")
        _draw_narrator_emote(
            d,
            pad_x + cur_im.width * cur_neck_x_ratio + cur_im.width * 0.28,
            max(22.0, pad_y + th * cur_neck_y_ratio - th * 0.22),
            emote,
            accent_rgb,
        )

    if flip_horizontal:
        canvas = canvas.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    alpha_ch = canvas.split()[3]
    glow_alpha = alpha_ch.filter(ImageFilter.GaussianBlur(3.2))
    glow_layer = Image.new("RGBA", canvas.size, (*accent_rgb, 112))
    glow_out = Image.composite(glow_layer, Image.new("RGBA", canvas.size, (0, 0, 0, 0)), glow_alpha)
    glow_out.alpha_composite(canvas)
    return glow_out


def render_narrator_character_rgba(
    narrator_cfg: dict[str, Any],
    target_height: int,
    t_scene: float,
    *,
    scene_p: float | None = None,
    scene_duration: float = 3.5,
    voice_amp: float = 0.35,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    move_set: str = "talk-explain-gestures",
    flip_horizontal: bool = False,
    emote_override: str = "",
) -> Image.Image | None:
    """Render either a Multi-Pose Sprite State Machine OR single-image 2-joint rig from `narrator_cfg`."""
    multi = resolve_narrator_poses(narrator_cfg)
    if multi is None:
        return None

    dur = max(0.6, float(scene_duration or 3.5))
    p = _clamp01((t_scene / dur) if scene_p is None else scene_p)
    cartoon_fps = int(narrator_cfg.get("cartoonFps", 12) if narrator_cfg.get("cartoonFps") is not None else 12)
    pose_beats = narrator_cfg.get("poseBeats")
    avail = list(multi.poses.keys())

    # Single-pose rig: delegate to clean 2-joint cutout animation with decisive beats
    if len(avail) == 1:
        only_rig = multi.poses[avail[0]]
        return render_rigged_character_rgba(
            only_rig,
            target_height,
            t_scene,
            move_set=move_set,
            voice_amp=voice_amp,
            accent_rgb=accent_rgb,
            flip_horizontal=flip_horizontal,
            emote_override=emote_override,
            scene_p=p,
            scene_duration=dur,
            pose_beats=pose_beats,
            cartoon_fps=cartoon_fps,
        )

    # Multi-pose sprite state machine: crisp cross-dissolve + anticipation + ease_out_back pop!
    sm = evaluate_pose_state_machine(
        t_scene, p, dur, move_set, pose_beats, avail, default_pose=multi.default_pose
    )
    t_eval = _quantize_cartoon_time(t_scene, cartoon_fps)
    cur_rig = multi.poses[sm["cur_pose"]]
    prev_rig = multi.poses[sm["prev_pose"]]
    emote = emote_override or str(sm.get("beat_emote") or "")

    if cur_rig.full_rgba is not None:
        q_amp = round(max(0.0, min(1.0, float(voice_amp))), 1)
        blend_q = round(float(sm["blend"]), 2)
        pop_sx_q = round(float(sm["pop_sx"]), 3)
        pop_sy_q = round(float(sm["pop_sy"]), 3)
        pop_y_q = round(float(sm["pop_y"]), 1)
        return _cached_multipose_frame(
            cur_rig.rig_id,
            prev_rig.rig_id,
            round(t_eval, 3),
            q_amp,
            pop_sx_q,
            pop_sy_q,
            pop_y_q,
            blend_q,
            int(target_height),
            tuple(int(c) for c in accent_rgb),
            bool(flip_horizontal),
            emote,
            cur_rig.full_rgba.tobytes(),
            cur_rig.full_rgba.size,
            cur_rig.hip_pivot[0] / max(1.0, float(cur_rig.width)),
            cur_rig.neck_pivot[0] / max(1.0, float(cur_rig.width)),
            cur_rig.neck_pivot[1] / max(1.0, float(cur_rig.height)),
            prev_rig.full_rgba.tobytes() if prev_rig.full_rgba is not None else b"",
            prev_rig.full_rgba.size if prev_rig.full_rgba is not None else (0, 0),
            prev_rig.hip_pivot[0] / max(1.0, float(prev_rig.width)),
        )

    cur_canvas = _render_single_rig_canvas(
        cur_rig,
        t_eval,
        str(sm["cur_move_set"]),
        voice_amp,
        pop_sx=float(sm["pop_sx"]),
        pop_sy=float(sm["pop_sy"]),
        pop_y=float(sm["pop_y"]),
        accent_rgb=accent_rgb,
        emote_override=emote,
        preserve_native_pose=True,
    )
    return _apply_rim_and_resize(cur_canvas, cur_rig.height, target_height, accent_rgb, flip_horizontal=flip_horizontal)
