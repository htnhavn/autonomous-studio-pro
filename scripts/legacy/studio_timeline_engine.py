#!/usr/bin/env python3
"""
@file studio_timeline_engine.py
@description Engine v6.5 Modular Shot-by-Shot Studio Engine ("Hydrogen Brain × Studio Hands").

Deterministic Primitives & Hard Gates (empirically engineered from Dave Jeltema, Kallaway, Tim Runia):
  1. `real_footage`       — Commercial-safe 1080p/4K real video (exact duration lock, cinema grade)
  2. `animated_avatar`    — Stylized non-photorealistic human-avatar plates with MANDATORY living
                            atmosphere layers (`rain`, `dust_motes`, `screen_glow`, `data_pulse`)
  3. `animated_ui_phone`  — Kallaway-style 2036 smartphone bezel (350ms slide-up, 220ms vertical
                            swipe-ups across live Inbox -> Slack -> Frozen Hiring Board UI!)
  4. `pdf_snap_zoom_blur` — Real 300 DPI `pypdfium2` PDF with 240ms exponential SNAP-ZOOM onto exact
                            word bbox, 14px Gaussian blur + dim on all surrounding lines, 12fps
                            optical marker sweep, and smooth multi-target refocus (zero jump-cut!)
  5. `windows_gpu_hero`   — Plug-in slot for hero Blender/GPU MP4 renders from Windows PC
  6. `kinetic-drop-wobble`— Word-by-word spring drop-in from above + alive sinusoidal wobble +
                            automatic 12px background blur-isolate (`FocusIsolationGate`)

HARD ENFORCEMENT:
  - Runs `validate_timeline_pre_render()` BEFORE rendering (blocks recycled assets, static holds,
    missing living atmosphere, verbose >5-word hook text, missing PDF blur).
  - Runs `validate_master_mp4_post_render()` AFTER assembly (blocks A/V drift >0.45s, loudness/clip).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from audio_asset_hunter import find_ffmpeg
from studio_quality_gates import validate_master_mp4_post_render, validate_timeline_pre_render

ROOT = Path(__file__).resolve().parent.parent
W, H, FPS = 1920, 1080, 30


def _load_font(size: int, style: str = "display") -> ImageFont.FreeTypeFont:
    candidates_map = {
        "display": [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Supplemental/Futura.ttc",
            "/Library/Fonts/Arial Bold.ttf",
        ],
        "serif": [
            "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
            "/System/Library/Fonts/Supplemental/Georgia.ttf",
        ],
        "mono": [
            "/System/Library/Fonts/SFNSMono.ttf",
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
        ],
    }
    for p in candidates_map.get(style, candidates_map["display"]):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _ease_out_expo(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 if x >= 1.0 else 1.0 - (2.0 ** (-10.0 * x))


def _ease_out_back(x: float, overshoot: float = 1.65) -> float:
    x = max(0.0, min(1.0, x))
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def _ease_in_out_sine(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return -(math.cos(math.pi * x) - 1.0) / 2.0


def _apply_cinematic_grade_pil(img: Image.Image, mood: str = "warm-cinema") -> Image.Image:
    arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    if mood == "warm-cinema":
        r = np.clip(arr[:, :, 0] * 1.04 + 0.01, 0.0, 1.0)
        g = np.clip(arr[:, :, 1] * 1.00, 0.0, 1.0)
        b = np.clip(arr[:, :, 2] * 0.94 + 0.015 * (1.0 - arr[:, :, 2]), 0.0, 1.0)
        arr = np.stack([r, g, b], axis=-1)
    elif mood == "cold-dystopia":
        r = np.clip(arr[:, :, 0] * 0.91, 0.0, 1.0)
        g = np.clip(arr[:, :, 1] * 0.98, 0.0, 1.0)
        b = np.clip(arr[:, :, 2] * 1.07 + 0.015, 0.0, 1.0)
        arr = np.stack([r, g, b], axis=-1)
    return Image.fromarray((arr * 255.0).astype(np.uint8), mode="RGB")


def _draw_kinetic_drop_wobble(
    frame_img: Image.Image,
    *,
    overlay: dict[str, Any],
    t_local: float,
) -> Image.Image:
    """Kallaway + Jeltema Hero Kinetic Drop-In + Alive Wobble Text + Background Blur-Isolate."""
    appear_at = float(overlay.get("appearAtSec", 0.08))
    if t_local < appear_at:
        return frame_img

    dt = t_local - appear_at
    blur_ramp = _ease_out_expo(min(1.0, dt / 0.22))
    blur_bg = bool(overlay.get("blurBackground", True))

    # 1. Focus Isolation: Gaussian-blur + darken background behind hook text so it POPS!
    if blur_bg and blur_ramp > 0.05:
        bg_blurred = frame_img.filter(ImageFilter.GaussianBlur(radius=11.0 * blur_ramp)).convert("RGBA")
        scrim = Image.new("RGBA", (W, H), (6, 8, 13, int(132 * blur_ramp)))
        base = Image.alpha_composite(bg_blurred, scrim)
    else:
        base = frame_img.convert("RGBA")

    headline = str(overlay.get("headline") or "").strip()
    sub = str(overlay.get("subline") or "").strip()
    accent_hex = str(overlay.get("accent") or "#F5A623")
    ar, ag, ab = int(accent_hex[1:3], 16), int(accent_hex[3:5], 16), int(accent_hex[5:7], 16)
    accent_words = {w.lower() for w in (overlay.get("accentWords") or [])}

    words = headline.split()
    if not words:
        return base.convert("RGB")

    # Auto-fit total line width cleanly within W - 260
    max_w = W - 260
    f_size = int(overlay.get("fontSize", 176))
    font = _load_font(f_size, "display")
    probe_draw = ImageDraw.Draw(base)
    gap = int(f_size * 0.28)
    while f_size > 56:
        widths = [probe_draw.textbbox((0, 0), w, font=font)[2] for w in words]
        total_w = sum(widths) + gap * max(0, len(words) - 1)
        if total_w <= max_w:
            break
        f_size = int(f_size * 0.88)
        font = _load_font(f_size, "display")
        gap = int(f_size * 0.28)

    widths = [probe_draw.textbbox((0, 0), w, font=font)[2] for w in words]
    total_w = sum(widths) + gap * max(0, len(words) - 1)
    start_x = (W - total_w) // 2
    center_y = int(H * float(overlay.get("yPct", 0.47)))

    # Render each word individually with staggered drop-in + spring overshoot + alive wobble!
    cursor_x = start_x
    for idx, word in enumerate(words):
        w_dt = dt - idx * 0.085
        if w_dt <= 0.0:
            cursor_x += widths[idx] + gap
            continue

        drop_p = min(1.0, w_dt / 0.19)
        spring_s = _ease_out_back(drop_p, overshoot=1.55)
        y_drop = int((1.0 - _ease_out_expo(drop_p)) * -95.0)
        alpha = int(255 * min(1.0, w_dt / 0.09))

        # Continuous organic micro-wobble (tilts ±2.0 deg, floats ±5px, subtle scale drift!)
        wobble_rot = math.sin(dt * 2.0 * math.pi * 1.25 + idx * 1.1) * 1.9
        wobble_y = math.cos(dt * 2.0 * math.pi * 1.45 + idx * 0.8) * 5.5
        drift_scale = 1.0 + min(0.05, dt * 0.014)
        final_scale = max(0.3, (0.76 + 0.24 * spring_s) * drift_scale)

        is_accent = (
            word.lower().strip(".,!?") in accent_words
            or any(ch.isdigit() for ch in word)
            or (not accent_words and idx == len(words) - 1 and len(words) >= 2)
        )
        fill_col = (ar, ag, ab, alpha) if is_accent else (248, 245, 238, alpha)

        # Render word onto crisp padded RGBA sprite -> scale + rotate smoothly
        wb = probe_draw.textbbox((0, 0), word, font=font)
        ww = (wb[2] - wb[0]) + 40
        wh = (wb[3] - wb[1]) + 40
        spr = Image.new("RGBA", (ww, wh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spr)
        sd.text((20 - wb[0] + 5, 20 - wb[1] + 7), word, font=font, fill=(0, 0, 0, int(190 * (alpha / 255.0))))
        sd.text((20 - wb[0], 20 - wb[1]), word, font=font, fill=fill_col)

        nw = max(1, int(round(ww * final_scale)))
        nh = max(1, int(round(wh * final_scale)))
        spr = spr.resize((nw, nh), Image.Resampling.BILINEAR)
        spr = spr.rotate(wobble_rot, resample=Image.Resampling.BICUBIC, expand=True)

        px = int(cursor_x + widths[idx] * 0.5 - spr.width * 0.5)
        py = int(center_y + y_drop + wobble_y - spr.height * 0.5)
        base.alpha_composite(spr, dest=(px, py))
        cursor_x += widths[idx] + gap

    # Clean high-contrast pill subline beneath hero text (never unreadable!)
    if sub and dt > 0.22:
        sp = _ease_out_expo(min(1.0, (dt - 0.22) / 0.22))
        f_sub = _load_font(28, "mono")
        sb = probe_draw.textbbox((0, 0), sub, font=f_sub)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]
        pill = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pill)
        py_sub = center_y + int(f_size * 0.62) + int((1.0 - sp) * 18)
        px0 = (W - sw) // 2 - 22
        pd.rounded_rectangle(
            [px0, py_sub - 10, px0 + sw + 44, py_sub + sh + 16],
            radius=6,
            fill=(14, 16, 22, int(215 * sp)),
            outline=(ar, ag, ab, int(200 * sp)),
            width=2,
        )
        pd.text(((W - sw) // 2, py_sub - sb[1] + 2), sub, font=f_sub, fill=(246, 243, 235, int(255 * sp)))
        base = Image.alpha_composite(base, pill)

    return base.convert("RGB")


def _draw_minimal_editorial_stamp(
    frame_img: Image.Image,
    *,
    overlay: dict[str, Any] | None,
    t_local: float,
    dur: float,
) -> Image.Image:
    if not overlay:
        return frame_img
    style = str(overlay.get("style") or "lower-editorial")
    if style in ("kinetic-drop-wobble", "giant-year"):
        return _draw_kinetic_drop_wobble(frame_img, overlay=overlay, t_local=t_local)

    appear_at = float(overlay.get("appearAtSec", 0.12))
    if t_local < appear_at:
        return frame_img

    p = _ease_out_expo(min(1.0, (t_local - appear_at) / 0.26))
    img = frame_img.convert("RGBA")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    headline = str(overlay.get("headline") or "")
    sub = str(overlay.get("subline") or "")
    accent_hex = str(overlay.get("accent") or "#F5A623")
    ar, ag, ab = int(accent_hex[1:3], 16), int(accent_hex[3:5], 16), int(accent_hex[5:7], 16)
    alpha = int(255 * p)

    if style == "lower-editorial":
        # Sleek floating frosted dark badge in lower-left (clean contrast over any bright/dark footage)
        f_sub = _load_font(20, "mono")
        f_head = _load_font(48, "display")
        hb = draw.textbbox((0, 0), headline, font=f_head)
        sb = draw.textbbox((0, 0), sub.upper(), font=f_sub) if sub else (0, 0, 0, 0)
        box_w = max(hb[2] - hb[0], sb[2] - sb[0]) + 64
        x0 = 84 - int((1.0 - p) * 28)
        y0 = H - 188
        draw.rounded_rectangle(
            [x0, y0, x0 + box_w, y0 + 124],
            radius=8,
            fill=(10, 12, 18, int(218 * p)),
        )
        draw.rectangle([x0, y0, x0 + 6, y0 + 124], fill=(ar, ag, ab, alpha))
        if sub:
            draw.text((x0 + 26, y0 + 18), sub.upper(), font=f_sub, fill=(ar, ag, ab, alpha))
        if headline:
            draw.text((x0 + 26, y0 + 52), headline, font=f_head, fill=(246, 243, 235, alpha))
    elif style == "source-tag":
        f_tag = _load_font(19, "mono")
        tb = draw.textbbox((0, 0), headline, font=f_tag)
        tw = tb[2] - tb[0]
        # Top-right clean badge so it NEVER collides with lower PDF abstract text!
        draw.rounded_rectangle([W - tw - 96, 36, W - 48, 76], radius=6, fill=(14, 16, 22, int(225 * p)))
        draw.text((W - tw - 76, 46), headline, font=f_tag, fill=(245, 242, 234, alpha))

    return Image.alpha_composite(img, layer).convert("RGB")


def _apply_living_atmosphere(img: Image.Image, atmosphere: str, idx: int, fps: int) -> Image.Image:
    """Inject real per-frame moving environmental elements so illustrated scenes feel ALIVE."""
    if not atmosphere:
        return img
    t = idx / float(fps)
    base = img.convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    if atmosphere == "rain":
        # 170 real diagonal rain streaks moving fast across 2 depth planes + wet shimmer
        for i in range(170):
            layer = 1 if i < 55 else 0  # foreground vs midground
            speed_y = 1480.0 if layer == 1 else 920.0
            speed_x = -240.0 if layer == 1 else -140.0
            x_base = (i * 313 + 71) % (W + 300)
            y_base = (i * 197 + 43) % (H + 200)
            x = (x_base + t * speed_x) % (W + 200) - 100
            y = (y_base + t * speed_y) % (H + 160) - 80
            length = 58 if layer == 1 else 30
            dx = -10 if layer == 1 else -5
            alpha = 115 if layer == 1 else 62
            width = 2 if layer == 1 else 1
            draw.line([(x, y), (x + dx, y + length)], fill=(195, 225, 255, alpha), width=width)
    elif atmosphere == "dust_motes":
        # 75 golden sunlit dust particles drifting through office sunbeams
        for i in range(75):
            x = ((i * 251 + 19) % W) + math.sin(t * 0.7 + i) * 32.0
            y = (((i * 163 + 89) % H) - t * (16.0 + (i % 5) * 4.0)) % H
            r = 2.0 + (i % 4) * 1.1
            pulse = 0.45 + 0.45 * math.sin(t * 2.2 + i * 0.9)
            a = int(125 * pulse)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 226, 158, a))
    elif atmosphere == "screen_glow":
        # Subtle living cyan smartphone flicker illuminating the dark room & protagonist
        flicker = 0.55 + 0.45 * math.sin(t * 6.5) * math.cos(t * 2.3)
        a = int(34 * flicker)
        draw.ellipse([W * 0.44, H * 0.34, W * 0.80, H * 0.88], fill=(56, 217, 245, a))
        ov = ov.filter(ImageFilter.GaussianBlur(radius=42))
    elif atmosphere == "data_pulse":
        # Vertical glowing cyan/amber data pulses rising along the subterranean monoliths
        for i in range(28):
            col_x = int(((i * 179 + 120) % (W - 240)) + 120)
            y = H - ((t * (260 + (i % 4) * 70) + i * 95) % (H + 180))
            col = (56, 217, 245, 130) if i % 2 == 0 else (245, 166, 35, 125)
            draw.rectangle([col_x, y, col_x + 3, y + 68], fill=col)
        ov = ov.filter(ImageFilter.GaussianBlur(radius=2))

    return Image.alpha_composite(base, ov).convert("RGB")


def _render_real_footage_shot(shot: dict[str, Any], out_mp4: Path) -> Path:
    ffmpeg = find_ffmpeg()
    src = ROOT / shot["assetPath"]
    if not src.exists():
        raise FileNotFoundError(f"Missing real footage asset: {src}")

    dur = float(shot["durationSec"])
    trim_in = float(shot.get("trimInSec", 0.0))
    mood = str(shot.get("gradeMood", "warm-cinema"))
    overlay = shot.get("overlay")
    darken = float(shot.get("darken", 0.0))

    grade_filters = [
        f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
        f"crop={W}:{H}",
    ]
    if mood == "warm-cinema":
        grade_filters.append("eq=contrast=1.08:saturation=1.06:brightness=-0.02")
        grade_filters.append("colorbalance=rs=0.04:gs=0.01:bs=-0.04:rh=0.05:bh=-0.03")
    elif mood == "cold-dystopia":
        grade_filters.append("eq=contrast=1.14:saturation=0.82:brightness=-0.04")
        grade_filters.append("colorbalance=rs=-0.05:gs=0.0:bs=0.07:rm=-0.03:bm=0.05")
    if darken > 0:
        grade_filters.append(f"eq=brightness={-darken:.3f}")
    grade_filters.append("vignette=PI/4.5")
    grade_filters.append("noise=alls=5:allf=t+u")
    grade_filters.append(f"fps={FPS},format=yuv420p")

    if not overlay:
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-stream_loop", "-1",
            "-ss", f"{trim_in:.3f}",
            "-i", str(src),
            "-t", f"{dur:.3f}",
            "-an",
            "-vf", ",".join(grade_filters),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Real footage shot render failed ({shot['shotId']}): {proc.stderr.strip()}")
        return out_mp4

    tmp_graded = out_mp4.with_suffix(".graded.mp4")
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-stream_loop", "-1",
        "-ss", f"{trim_in:.3f}",
        "-i", str(src),
        "-t", f"{dur:.3f}",
        "-an",
        "-vf", ",".join(grade_filters),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        str(tmp_graded),
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)

    n_frames = max(1, int(round(dur * FPS)))
    dec = subprocess.Popen(
        [ffmpeg, "-v", "error", "-i", str(tmp_graded), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        stdout=subprocess.PIPE,
    )
    enc = subprocess.Popen(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "pipe:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )
    frame_bytes = W * H * 3
    last_pil: Image.Image | None = None
    for idx in range(n_frames):
        raw = dec.stdout.read(frame_bytes) if dec.stdout else b""
        if len(raw) == frame_bytes:
            last_pil = Image.frombytes("RGB", (W, H), raw)
        if last_pil is None:
            last_pil = Image.new("RGB", (W, H), (8, 10, 14))
        framed = _draw_minimal_editorial_stamp(last_pil, overlay=overlay, t_local=idx / FPS, dur=dur)
        if enc.stdin:
            enc.stdin.write(framed.tobytes())

    if dec.stdout:
        dec.stdout.close()
    dec.wait()
    if enc.stdin:
        enc.stdin.close()
    enc.wait()
    tmp_graded.unlink(missing_ok=True)
    return out_mp4


def _render_animated_avatar_shot(shot: dict[str, Any], out_mp4: Path) -> Path:
    """Render stylized editorial human-avatar illustration with 2.5D motion + living atmosphere."""
    ffmpeg = find_ffmpeg()
    src = ROOT / shot["assetPath"]
    if not src.exists():
        raise FileNotFoundError(f"Missing avatar illustration: {src}")

    dur = float(shot["durationSec"])
    n_frames = max(1, int(round(dur * FPS)))
    cam = str(shot.get("cameraMove", "slow-push"))
    mood = str(shot.get("gradeMood", "warm-cinema"))
    atmosphere = str(shot.get("atmosphere") or "")
    overlay = shot.get("overlay")
    rack_focus = bool(shot.get("rackFocusIn", False))

    base = Image.open(src).convert("RGB")
    work_w, work_h = int(W * 1.24), int(H * 1.24)
    src_ar = base.width / max(1, base.height)
    tgt_ar = work_w / work_h
    if src_ar > tgt_ar:
        new_h = work_h
        new_w = int(round(new_h * src_ar))
    else:
        new_w = work_w
        new_h = int(round(new_w / src_ar))
    resized = base.resize((new_w, new_h), Image.Resampling.LANCZOS)
    x0 = (new_w - work_w) // 2
    y0 = (new_h - work_h) // 2
    plate = _apply_cinematic_grade_pil(resized.crop((x0, y0, x0 + work_w, y0 + work_h)), mood=mood)

    enc = subprocess.Popen(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "pipe:0",
            "-vf", "vignette=PI/4.6,noise=alls=4:allf=t+u,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )

    for idx in range(n_frames):
        p = idx / max(1, n_frames - 1)
        t_sec = idx / FPS
        ep = _ease_out_cubic(p)
        drift_x = math.sin(t_sec * 1.8) * 5.5 + math.cos(t_sec * 0.9) * 3.0
        drift_y = math.cos(t_sec * 1.4) * 3.5

        if cam == "snap-push":
            # Kallaway-style rapid 250ms snap-in + slow creep
            snap = _ease_out_expo(min(1.0, t_sec / 0.28))
            scale = 1.0 + 0.11 * snap + 0.04 * p
            pan_x, pan_y = drift_x, drift_y
        elif cam == "dramatic-push-right":
            scale = 1.03 + 0.14 * ep
            pan_x = -60.0 * (1.0 - ep) + 45.0 * ep + drift_x
            pan_y = -18.0 * ep + drift_y
        elif cam == "slow-pull":
            scale = 1.15 - 0.11 * ep
            pan_x, pan_y = drift_x, drift_y
        elif cam == "pan-left-to-right":
            scale = 1.10
            pan_x = -85.0 + 170.0 * _ease_in_out_sine(p) + drift_x
            pan_y = drift_y
        else:
            scale = 1.02 + 0.10 * ep
            pan_x, pan_y = drift_x, drift_y

        inv = 1.0 / scale
        cx = work_w * 0.5 + pan_x
        cy = work_h * 0.5 + pan_y
        frame_im = plate.transform(
            (W, H),
            Image.Transform.AFFINE,
            (inv, 0.0, cx - (W * 0.5) * inv, 0.0, inv, cy - (H * 0.5) * inv),
            resample=Image.Resampling.BILINEAR,
        )

        if rack_focus and idx < 9:
            blur_r = (1.0 - idx / 9.0) * 6.0
            if blur_r > 0.4:
                frame_im = frame_im.filter(ImageFilter.GaussianBlur(radius=blur_r))

        frame_im = _apply_living_atmosphere(frame_im, atmosphere, idx, FPS)
        final_im = _draw_minimal_editorial_stamp(frame_im, overlay=overlay, t_local=t_sec, dur=dur)
        if enc.stdin:
            enc.stdin.write(final_im.tobytes())

    if enc.stdin:
        enc.stdin.close()
    enc.wait()
    return out_mp4


def _render_animated_ui_phone_shot(shot: dict[str, Any], out_mp4: Path) -> Path:
    """Kallaway-style live 2036 Smartphone UI (350ms slide-up + 220ms swipe transitions: Inbox -> Slack -> Frozen Jobs)."""
    ffmpeg = find_ffmpeg()
    dur = float(shot["durationSec"])
    n_frames = max(1, int(round(dur * FPS)))

    # Soft blurred dark backdrop (use protagonist apartment if provided)
    bg_path = shot.get("backdropPath")
    if bg_path and (ROOT / bg_path).exists():
        bg_raw = Image.open(ROOT / bg_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        bg = bg_raw.filter(ImageFilter.GaussianBlur(radius=18))
        bg = Image.fromarray((np.asarray(bg, dtype=np.float32) * 0.34).astype(np.uint8), mode="RGB")
    else:
        bg = Image.new("RGB", (W, H), (10, 12, 18))

    # Build 3 crisp high-DPI vertical phone screens stacked inside a tall strip (phone inner = 540x940)
    pw, ph = 540, 920
    f_time = _load_font(86, "display")
    f_h = _load_font(34, "display")
    f_m = _load_font(22, "mono")
    f_b = _load_font(24, "display")

    def build_screen(mode: str) -> Image.Image:
        sc = Image.new("RGBA", (pw, ph), (14, 17, 24, 255))
        d = ImageDraw.Draw(sc)
        # Status bar
        d.text((32, 26), "08:00", font=f_m, fill=(230, 232, 238, 255))
        d.text((pw - 132, 26), "5G  100%", font=f_m, fill=(140, 150, 168, 255))

        if mode == "inbox":
            d.text((34, 96), "INBOX", font=f_h, fill=(246, 243, 235, 255))
            d.text((34, 144), "TUESDAY · MARCH 11, 2036", font=f_m, fill=(245, 166, 35, 255))
            d.line([(34, 184), (pw - 34, 184)], fill=(45, 52, 68, 255), width=2)
            # Empty zero-inbox card
            d.rounded_rectangle([34, 224, pw - 34, 410], radius=16, fill=(22, 26, 38, 255), outline=(56, 217, 245, 140), width=2)
            d.text((62, 256), "0 NEW MESSAGES", font=f_h, fill=(56, 217, 245, 255))
            d.text((62, 312), "All 412 incoming threads were", font=f_b, fill=(185, 192, 205, 255))
            d.text((62, 346), "resolved overnight by AI-Agent.", font=f_b, fill=(185, 192, 205, 255))
            # Dimmed archived rows
            for r_i, label in enumerate(["Q3 Budget Review — Auto-Closed", "Client Proposal — Sent by Bot", "Weekly Standup — Cancelled"]):
                ry = 452 + r_i * 98
                d.rounded_rectangle([34, ry, pw - 34, ry + 78], radius=12, fill=(20, 23, 32, 210))
                d.text((54, ry + 24), label, font=f_b, fill=(112, 120, 136, 255))
        elif mode == "slack":
            d.text((34, 96), "# WORKSPACE", font=f_h, fill=(246, 243, 235, 255))
            d.rounded_rectangle([34, 148, 280, 186], radius=6, fill=(32, 38, 52, 255))
            d.text((48, 155), "0 HUMANS ONLINE", font=f_m, fill=(150, 158, 174, 255))
            channels = [
                ("# general", "Quiet for 19 days", False),
                ("# engineering", "AI-Dev-09 deployed 42 PRs", True),
                ("# marketing", "Archived — Autonomous", False),
                ("# hiring-ops", "CHANNEL LOCKED", True),
            ]
            for i, (ch, desc, hi) in enumerate(channels):
                cy = 224 + i * 138
                d.rounded_rectangle(
                    [34, cy, pw - 34, cy + 114],
                    radius=14,
                    fill=(24, 28, 40, 255),
                    outline=(240, 68, 56, 170) if "LOCKED" in desc else (45, 52, 68, 255),
                    width=2,
                )
                d.text((58, cy + 20), ch, font=f_h, fill=(235, 238, 244, 255))
                d.text((58, cy + 68), desc, font=f_m, fill=(240, 68, 56, 255) if "LOCKED" in desc else (130, 142, 162, 255))
        else:
            d.text((34, 96), "GLOBAL JOBS", font=f_h, fill=(246, 243, 235, 255))
            d.rounded_rectangle([34, 152, pw - 34, 214], radius=12, fill=(26, 30, 44, 255), outline=(80, 90, 110, 255), width=2)
            d.text((56, 170), "Search: Software / Analyst / Ops", font=f_m, fill=(185, 194, 210, 255))
            # Dramatic frozen crimson status card
            d.rounded_rectangle([34, 260, pw - 34, 540], radius=18, fill=(46, 16, 20, 255), outline=(240, 68, 56, 255), width=3)
            d.text((66, 306), "0 OPENINGS", font=_load_font(62, "display"), fill=(240, 68, 56, 255))
            d.text((66, 396), "HIRING FROZEN NATIONWIDE", font=f_m, fill=(248, 244, 238, 255))
            d.text((66, 444), "Updated: 1 minute ago", font=f_m, fill=(205, 145, 145, 255))
            # Bottom status ticker
            d.rounded_rectangle([34, 588, pw - 34, 700], radius=12, fill=(22, 26, 36, 255))
            d.text((58, 614), "ENTERPRISE HEADCOUNT DELTA", font=f_m, fill=(140, 148, 164, 255))
            d.text((58, 648), "-78.4% YoY (2036 Q1)", font=f_h, fill=(245, 166, 35, 255))
        return sc

    screens = [build_screen("inbox"), build_screen("slack"), build_screen("jobs")]
    # Tall vertical canvas containing all 3 screens stacked
    strip = Image.new("RGBA", (pw, ph * 3), (14, 17, 24, 255))
    for i, sc in enumerate(screens):
        strip.paste(sc, (0, i * ph))

    # Rounded mask for phone inner viewport
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw, ph], radius=42, fill=255)

    beats = shot.get("internalBeats") or [
        {"atSec": 0.0, "screenIdx": 0, "label": "INBOX: 0 NEW"},
        {"atSec": dur * 0.34, "screenIdx": 1, "label": "SLACK: SILENT"},
        {"atSec": dur * 0.66, "screenIdx": 2, "label": "JOBS: FROZEN"},
    ]

    enc = subprocess.Popen(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "pipe:0",
            "-vf", "vignette=PI/4.6,noise=alls=4:allf=t+u,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )

    f_side = _load_font(56, "display")
    f_side_sub = _load_font(22, "mono")

    for idx in range(n_frames):
        t = idx / FPS
        # 350ms Kallaway ease-out-expo phone slide-up from bottom!
        slide_p = _ease_out_expo(min(1.0, t / 0.35))
        phone_y = int((H - ph) // 2 + (1.0 - slide_p) * 620)
        phone_x = 180

        # Compute smooth vertical scroll offset between screen 0 -> 1 -> 2 (220ms swipe!)
        scroll_y = 0.0
        active_label = str(beats[0].get("label") or "")
        for b_i in range(1, len(beats)):
            bt_t = float(beats[b_i]["atSec"])
            if t >= bt_t:
                sw_p = _ease_out_expo(min(1.0, (t - bt_t) / 0.24))
                prev_idx = int(beats[b_i - 1]["screenIdx"])
                cur_idx = int(beats[b_i]["screenIdx"])
                scroll_y = (prev_idx + (cur_idx - prev_idx) * sw_p) * ph
                active_label = str(beats[b_i].get("label") or "")

        canvas = bg.copy().convert("RGBA")

        # Soft cyan/crimson outer phone glow
        glow_col = (240, 68, 56, 75) if scroll_y > ph * 1.4 else (56, 217, 245, 70)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rounded_rectangle([phone_x - 16, phone_y - 16, phone_x + pw + 16, phone_y + ph + 16], radius=54, fill=glow_col)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=24))
        canvas = Image.alpha_composite(canvas, glow)

        # Phone outer titanium bezel
        bd = ImageDraw.Draw(canvas)
        bd.rounded_rectangle(
            [phone_x - 10, phone_y - 10, phone_x + pw + 10, phone_y + ph + 10],
            radius=48,
            fill=(22, 26, 36, 255),
            outline=(110, 122, 148, 210),
            width=3,
        )

        # Crop active scrolled viewport from stacked strip
        sy = int(max(0, min(ph * 2, scroll_y)))
        viewport = strip.crop((0, sy, pw, sy + ph))
        canvas.paste(viewport, (phone_x, phone_y), mask)

        # Right-side bold distilled status stack (Kallaway 60/40 split-focus layout!)
        rx = phone_x + pw + 110
        ry = 340
        bd.text((rx, ry - 44), "LIVE 2036 FEED // 08:00 AM", font=f_side_sub, fill=(245, 166, 35, 255))
        for b_i, b in enumerate(beats):
            is_active = t >= float(b["atSec"]) and (b_i == len(beats) - 1 or t < float(beats[b_i + 1]["atSec"]))
            col = (248, 245, 238, 255) if is_active else (100, 108, 124, 150)
            bar_col = (240, 68, 56, 255) if (is_active and b_i == 2) else ((56, 217, 245, 255) if is_active else (60, 66, 80, 120))
            by = ry + b_i * 118
            bd.rectangle([rx, by + 6, rx + 8, by + 64], fill=bar_col)
            bd.text((rx + 28, by + 6), str(b.get("label") or ""), font=f_side, fill=col)

        if enc.stdin:
            enc.stdin.write(canvas.convert("RGB").tobytes())

    if enc.stdin:
        enc.stdin.close()
    enc.wait()
    return out_mp4


def _render_pdf_snap_zoom_blur_shot(shot: dict[str, Any], out_mp4: Path) -> Path:
    """Engine v6.5 Signature Primitive: Real 300 DPI PDF + 240ms Snap-Zoom + 14px Surround Blur-Isolate + Multi-Target Refocus."""
    ffmpeg = find_ffmpeg()
    pdf_meta = shot["pdfEvidence"]
    png_path = ROOT / pdf_meta["pngPath"]
    if not png_path.exists():
        raise FileNotFoundError(f"Missing rendered PDF page PNG: {png_path}")

    dur = float(shot["durationSec"])
    n_frames = max(1, int(round(dur * FPS)))
    blur_sigma = float(shot.get("surroundBlurSigma", 14.0))
    focus_targets = shot.get("focusTargets") or []
    overlay = shot.get("overlay")

    # Warm drafting-table background
    bg = Image.new("RGB", (W, H), (235, 230, 219))
    pdf_im = Image.open(png_path).convert("RGB")
    max_pw, max_ph = int(W * 0.78), int(H * 0.88)
    scale_fit = min(max_pw / pdf_im.width, max_ph / pdf_im.height)
    pw, ph = int(round(pdf_im.width * scale_fit)), int(round(pdf_im.height * scale_fit))
    pdf_fitted = pdf_im.resize((pw, ph), Image.Resampling.LANCZOS)
    px0 = (W - pw) // 2
    py0 = (H - ph) // 2

    # Sharp base canvas + pre-blurred dimmed surround canvas (ZERO per-frame GaussianBlur overhead!)
    sharp_base = bg.copy()
    sharp_base.paste(pdf_fitted, (px0, py0))
    blurred_surround = sharp_base.filter(ImageFilter.GaussianBlur(radius=blur_sigma))
    blurred_arr = (np.asarray(blurred_surround, dtype=np.float32) * 0.54).astype(np.uint8)
    blurred_dim = Image.fromarray(blurred_arr, mode="RGB")

    # Normalize focus targets -> exact pixel centers & sharp spotlight bands
    parsed_targets: list[dict[str, Any]] = []
    for ft in focus_targets:
        boxes = ft.get("boxes") or []
        if not boxes:
            continue
        cx = px0 + (sum(b["x"] + b["w"] * 0.5 for b in boxes) / len(boxes)) * pw
        cy = py0 + (sum(b["y"] + b["h"] * 0.5 for b in boxes) / len(boxes)) * ph
        min_y = min(py0 + b["y"] * ph for b in boxes)
        max_y = max(py0 + (b["y"] + b["h"]) * ph for b in boxes)
        parsed_targets.append({
            "atSec": float(ft.get("atSec", 0.25)),
            "hlDurSec": float(ft.get("highlightDurSec", 0.45)),
            "zoom": float(ft.get("zoom", 2.35)),
            "cx": cx,
            "cy": cy,
            "bandTop": int(min_y - 24),
            "bandBot": int(max_y + 24),
            "boxes": boxes,
            "dropText": str(ft.get("dropText") or ""),
        })

    if not parsed_targets:
        parsed_targets.append({
            "atSec": 0.25, "hlDurSec": 0.5, "zoom": 2.1,
            "cx": W * 0.5, "cy": H * 0.5, "bandTop": H // 2 - 40, "bandBot": H // 2 + 40, "boxes": [], "dropText": "",
        })

    enc = subprocess.Popen(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "pipe:0",
            "-vf", "vignette=PI/5.0,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )

    for idx in range(n_frames):
        t = idx / FPS

        # Determine active target & smooth 240ms snap-zoom / 300ms refocus interpolation!
        t0 = parsed_targets[0]
        snap_in = _ease_out_expo(min(1.0, max(0.0, (t - t0["atSec"]) / 0.26)))
        zoom = 1.04 + (t0["zoom"] - 1.04) * snap_in
        cx = W * 0.5 + (t0["cx"] - W * 0.5) * snap_in
        cy = H * 0.5 + (t0["cy"] - H * 0.5) * snap_in
        band_top = t0["bandTop"]
        band_bot = t0["bandBot"]
        blur_mix = snap_in
        active_drop = t0["dropText"] if t >= t0["atSec"] + 0.18 else ""
        active_drop_t = max(0.0, t - (t0["atSec"] + 0.18))

        for k in range(1, len(parsed_targets)):
            tk = parsed_targets[k]
            if t >= tk["atSec"]:
                refocus_p = _ease_out_expo(min(1.0, (t - tk["atSec"]) / 0.30))
                prev = parsed_targets[k - 1]
                zoom = prev["zoom"] + (tk["zoom"] - prev["zoom"]) * refocus_p
                cx = prev["cx"] + (tk["cx"] - prev["cx"]) * refocus_p
                cy = prev["cy"] + (tk["cy"] - prev["cy"]) * refocus_p
                band_top = int(prev["bandTop"] + (tk["bandTop"] - prev["bandTop"]) * refocus_p)
                band_bot = int(prev["bandBot"] + (tk["bandBot"] - prev["bandBot"]) * refocus_p)
                active_drop = tk["dropText"] if t >= tk["atSec"] + 0.16 else ""
                active_drop_t = max(0.0, t - (tk["atSec"] + 0.16))

        # Subtle alive micro-creep while focused
        zoom += 0.04 * (t / max(1.0, dur))

        # 1. Paint vivid 12fps optical yellow-amber highlights onto sharp_base copy
        sharp_arr = np.asarray(sharp_base, dtype=np.float32).copy()
        for ft in parsed_targets:
            if t < ft["atSec"] + 0.08:
                continue
            t_step = math.floor((t - (ft["atSec"] + 0.08)) * 12.0) / 12.0
            sw = max(0.0, min(1.0, t_step / max(0.12, ft["hlDurSec"])))
            for b in ft["boxes"]:
                bx0 = max(0, int(px0 + b["x"] * pw) - 4)
                by0 = max(0, int(py0 + b["y"] * ph) - 3)
                bx1 = min(W, int(px0 + (b["x"] + b["w"] * sw) * pw) + 4)
                by1 = min(H, int(py0 + (b["y"] + b["h"]) * ph) + 3)
                if bx1 > bx0 and by1 > by0:
                    sharp_arr[by0:by1, bx0:bx1] *= np.array([1.0, 0.86, 0.18], dtype=np.float32)

        sharp_hl = Image.fromarray(np.clip(sharp_arr, 0, 255).astype(np.uint8), mode="RGB")

        # 2. Composite sharp focal spotlight band over Gaussian-blurred dimmed surround!
        if blur_mix > 0.02:
            mask = Image.new("L", (W, H), int(255 * (1.0 - blur_mix)))
            md = ImageDraw.Draw(mask)
            md.rectangle([px0, max(0, band_top), px0 + pw, min(H, band_bot)], fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(radius=16))
            comp = Image.composite(sharp_hl, blurred_dim, mask)
        else:
            comp = sharp_hl

        # 3. Apply fast exponential Snap-Zoom camera transform straight onto the spotlight!
        inv = 1.0 / zoom
        zoomed = comp.transform(
            (W, H),
            Image.Transform.AFFINE,
            (inv, 0.0, cx - (W * 0.5) * inv, 0.0, inv, cy - (H * 0.5) * inv),
            resample=Image.Resampling.BILINEAR,
        )

        # 4. Drop-in wobbling 3-4 word distilled callout cleanly ABOVE the highlighted line!
        if active_drop:
            zoomed = _draw_kinetic_drop_wobble(
                zoomed,
                overlay={
                    "headline": active_drop,
                    "accent": "#F5A623",
                    "blurBackground": False,
                    "fontSize": 96,
                    "yPct": 0.21,
                    "appearAtSec": 0.0,
                },
                t_local=active_drop_t,
            )

        out_im = _draw_minimal_editorial_stamp(zoomed, overlay=overlay, t_local=t, dur=dur)
        if enc.stdin:
            enc.stdin.write(out_im.tobytes())

    if enc.stdin:
        enc.stdin.close()
    enc.wait()
    return out_mp4


def render_single_shot(shot: dict[str, Any], project_dir: Path, *, force: bool = False) -> Path:
    """Render & atomically cache ONE addressable shot (`shot_01`..`shot_N`)."""
    cache_dir = project_dir / "shots_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha256(json.dumps(shot, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    out_mp4 = cache_dir / f"{shot['shotId']}_{sig}.mp4"
    if out_mp4.exists() and not force and out_mp4.stat().st_size > 20_000:
        return out_mp4

    stype = shot["shotType"]
    if stype == "windows_gpu_hero":
        hero_path = ROOT / shot.get("heroRenderPath", "")
        if hero_path.is_file():
            shot_copy = {**shot, "assetPath": str(hero_path.relative_to(ROOT)), "shotType": "real_footage"}
            tmp = out_mp4.with_suffix(".part.mp4")
            _render_real_footage_shot(shot_copy, tmp)
            tmp.replace(out_mp4)
            return out_mp4
        stype = "animated_avatar"

    tmp_mp4 = out_mp4.with_suffix(".part.mp4")
    if stype == "real_footage":
        _render_real_footage_shot(shot, tmp_mp4)
    elif stype == "animated_avatar":
        _render_animated_avatar_shot(shot, tmp_mp4)
    elif stype == "animated_ui_phone":
        _render_animated_ui_phone_shot(shot, tmp_mp4)
    elif stype in ("pdf_snap_zoom_blur", "real_pdf_teardown"):
        _render_pdf_snap_zoom_blur_shot(shot, tmp_mp4)
    else:
        raise ValueError(f"Unsupported shotType: {stype}")
    tmp_mp4.replace(out_mp4)
    return out_mp4


def assemble_timeline_master(
    timeline_path: Path,
    *,
    output_mp4: Path,
    only_shot_id: str | None = None,
    force_shot: bool = False,
    skip_gates: bool = False,
) -> dict[str, Any]:
    """Enforce Pre-Render Gates -> Render Shots in Parallel -> Splice Master -> Enforce Post-Render Gates."""
    project_dir = timeline_path.parent
    tl = json.loads(timeline_path.read_text(encoding="utf-8"))

    # HARD PRE-RENDER GATE: Block recycled assets, frozen avatars, verbose hook text, missing PDF blur!
    pre_gate = validate_timeline_pre_render(tl)
    if not skip_gates and not pre_gate["ok"]:
        raise ValueError(f"[PRE_RENDER_QUALITY_GATE_FAILED] {json.dumps(pre_gate['errors'], indent=2)}")

    shots = tl.get("shots") or []

    def _render_one(sh: dict[str, Any]) -> tuple[dict[str, Any], Path]:
        force_this = force_shot and (only_shot_id is None or sh["shotId"] == only_shot_id)
        return sh, render_single_shot(sh, project_dir, force=force_this)

    with ThreadPoolExecutor(max_workers=4) as pool:
        rendered_paths = list(pool.map(_render_one, shots))

    ffmpeg = find_ffmpeg()
    master_wav = ROOT / tl["audioMasterWavPath"]
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    inputs: list[str] = []
    for _sh, p in rendered_paths:
        inputs += ["-i", str(p)]
    inputs += ["-i", str(master_wav)]
    audio_idx = len(rendered_paths)

    if len(rendered_paths) == 1:
        vf = "[0:v]format=yuv420p[vout]"
    else:
        filter_parts: list[str] = []
        for i in range(len(rendered_paths)):
            filter_parts.append(f"[{i}:v]fps={FPS},settb=1/{FPS},setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
        cur_label = "v0"
        cur_dur = float(rendered_paths[0][0]["durationSec"])
        for i in range(1, len(rendered_paths)):
            sh = rendered_paths[i][0]
            sh_dur = float(sh["durationSec"])
            trans = str(sh.get("transitionIn") or "cut")
            t_dur = float(sh.get("transitionDurSec", 0.22))
            next_label = f"xf{i}" if i < len(rendered_paths) - 1 else "vout"
            if trans == "cut" or t_dur <= 0.02:
                filter_parts.append(f"[{cur_label}][v{i}]concat=n=2:v=1:a=0,fps={FPS},settb=1/{FPS}[{next_label}]")
                cur_dur += sh_dur
            else:
                offset = max(0.05, cur_dur - t_dur)
                valid_xf = (
                    "fade", "dissolve", "wipeleft", "wiperight", "smoothleft",
                    "smoothright", "smoothup", "fadeblack", "vertopen", "horzopen", "zoomin",
                )
                xf_name = trans if trans in valid_xf else "fade"
                filter_parts.append(
                    f"[{cur_label}][v{i}]xfade=transition={xf_name}:duration={t_dur:.3f}:offset={offset:.3f},settb=1/{FPS}[{next_label}]"
                )
                cur_dur = offset + sh_dur
            cur_label = next_label
        vf = ";".join(filter_parts)

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", vf,
        "-map", "[vout]",
        "-map", f"{audio_idx}:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart",
        "-shortest",
        str(output_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Master assembly failed: {proc.stderr.strip()}")

    # HARD POST-RENDER GATE: Enforce exact A/V sync & broadcast loudness directly on exported MP4!
    voice_wav = ROOT / tl["audioVoiceWavPath"] if tl.get("audioVoiceWavPath") else None
    post_gate = validate_master_mp4_post_render(
        output_mp4,
        float(tl["totalDurationSec"]),
        voice_wav_path=voice_wav,
    )
    if not skip_gates and not post_gate["ok"]:
        raise ValueError(f"[POST_RENDER_QUALITY_GATE_FAILED] {json.dumps(post_gate['errors'], indent=2)}")

    # Auto-generate compact 540p MP4 watch-back proxy so AI Director ALWAYS watches & listens to real video!
    watchback_mp4 = project_dir / "watchback_proxy.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(output_mp4),
            "-vf", "scale=960:540",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
            "-c:a", "aac", "-b:a", "96k",
            str(watchback_mp4),
        ],
        check=False, capture_output=True, timeout=120,
    )

    return {
        "ok": True,
        "episodeId": tl["episodeId"],
        "shotsRendered": len(rendered_paths),
        "onlyShotForced": only_shot_id,
        "masterMp4": str(output_mp4),
        "watchbackProxyMp4": str(watchback_mp4),
        "timelinePath": str(timeline_path),
        "preRenderGate": pre_gate,
        "postRenderGate": post_gate,
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Engine v6.5 Modular OTIO Studio Engine")
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--rerender-shot", default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    res = assemble_timeline_master(
        Path(args.timeline),
        output_mp4=Path(args.output),
        only_shot_id=args.rerender_shot,
        force_shot=args.force or bool(args.rerender_shot),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
