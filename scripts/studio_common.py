#!/usr/bin/env python3
"""
@file studio_common.py
@description Shared cross-platform utilities for Autonomous Studio Pro renderers:
- Cross-platform Unicode/Vietnamese-safe font discovery (env override, macOS, Windows, Linux)
- Portable relative/cross-OS path resolution (never locks briefs to Windows/macOS absolute paths)
- Natural clause-aware caption chunking with exact bold/regular width measurement
- Subpixel-accurate smooth Affine Ken Burns crop/pan/zoom (zero integer-pixel micro-jitter)
- Fast deterministic video B-Roll frame extraction & disk frame-cache via FFmpeg
- Generic numeric counter parser for animated KPI/chart count-up (zero topic hardcoding)
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Cross-Platform Unicode-Safe Font Discovery (Env > macOS > Windows > Linux)
# ---------------------------------------------------------------------------

def _font_candidate_paths(style: str) -> list[str]:
    """Return ordered candidate TTF/TTC paths for `style` across all desktop OSes."""
    style_key = (style or "regular").lower().strip()
    out: list[str] = []

    # 1. User/project env overrides (zero hardcoding for custom brand typography)
    env_specific = os.environ.get(f"STUDIO_FONT_{style_key.upper()}", "").strip()
    if env_specific:
        out.append(env_specific)
    env_dir = os.environ.get("STUDIO_FONT_DIR", "").strip()
    if env_dir:
        d = Path(env_dir)
        if d.is_dir():
            for pat in ("*.ttf", "*.otf", "*.ttc"):
                out.extend(str(p) for p in sorted(d.glob(pat)))

    win_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

    mac_map: dict[str, list[str]] = {
        "bold": [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/Supplemental/Tahoma Bold.ttf",
        ],
        "regular": [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/Supplemental/Tahoma.ttf",
        ],
        "serif": [
            "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
            "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
            "/System/Library/Fonts/Supplemental/Georgia.ttf",
            "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ],
        "mono": [
            "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
            "/System/Library/Fonts/SFNSMono.ttf",
            "/System/Library/Fonts/Supplemental/Courier New.ttf",
            "/System/Library/Fonts/Menlo.ttc",
        ],
        "display": [
            "/System/Library/Fonts/Supplemental/Arial Black.ttf",
            "/System/Library/Fonts/Supplemental/Impact.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        ],
    }

    win_map: dict[str, list[str]] = {
        "bold": [
            str(win_dir / "segoeuib.ttf"),
            str(win_dir / "arialbd.ttf"),
            str(win_dir / "calibrib.ttf"),
            str(win_dir / "tahomabd.ttf"),
        ],
        "regular": [
            str(win_dir / "segoeui.ttf"),
            str(win_dir / "arial.ttf"),
            str(win_dir / "calibri.ttf"),
            str(win_dir / "tahoma.ttf"),
        ],
        "serif": [
            str(win_dir / "georgiab.ttf"),
            str(win_dir / "timesbd.ttf"),
            str(win_dir / "times.ttf"),
            str(win_dir / "segoeuib.ttf"),
        ],
        "mono": [
            str(win_dir / "consolab.ttf"),
            str(win_dir / "consola.ttf"),
            str(win_dir / "segoeuib.ttf"),
        ],
        "display": [
            str(win_dir / "impact.ttf"),
            str(win_dir / "ariblk.ttf"),
            str(win_dir / "segoeuib.ttf"),
            str(win_dir / "arialbd.ttf"),
        ],
    }

    linux_map: dict[str, list[str]] = {
        "bold": [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ],
        "regular": [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ],
        "serif": [
            "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ],
        "mono": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        ],
        "display": [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
    }

    key = style_key if style_key in mac_map else "regular"
    out.extend(win_map[key])
    out.extend(mac_map[key])
    out.extend(linux_map[key])
    return out


@lru_cache(maxsize=256)
def load_studio_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    """Load a Vietnamese/Unicode-safe FreeType font on macOS, Windows, or Linux."""
    sz = max(10, int(size))
    for path in _font_candidate_paths(style):
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=sz)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=sz)  # type: ignore[call-arg]
    except TypeError:
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 2. Portable Cross-OS Asset Path Resolution
# ---------------------------------------------------------------------------

def to_portable_path(path: str | Path, root: Path = ROOT_DIR) -> str:
    """Store paths inside repo root as POSIX relative paths (e.g. `cache/assets/foo.jpg`)."""
    raw = str(path or "").strip()
    if not raw or raw.startswith("procedural:"):
        return raw
    try:
        p = Path(raw).resolve()
        rel = p.relative_to(root.resolve())
        return rel.as_posix()
    except Exception:
        return raw


def resolve_portable_path(path_str: str | None, root: Path = ROOT_DIR) -> Path | None:
    """Resolve relative, native absolute, or foreign-OS (e.g. Windows `E:\\...\\cache\\...`) paths."""
    raw = str(path_str or "").strip()
    if not raw or raw.startswith("procedural:"):
        return None
    p = Path(raw)
    if p.exists() and p.is_file():
        return p.resolve()
    # Try relative to repo root
    rel_candidate = root / raw.replace("\\", "/")
    if rel_candidate.exists() and rel_candidate.is_file():
        return rel_candidate.resolve()
    # Salvage cross-OS paths pointing inside `cache/`, `exports/`, `assets/`, or `examples/`
    normalized = raw.replace("\\", "/")
    for anchor in ("cache/", "assets/", "exports/", "examples/"):
        idx = normalized.lower().find(anchor)
        if idx != -1:
            sub = normalized[idx:]
            cand = root / sub
            if cand.exists() and cand.is_file():
                return cand.resolve()
    return None


# ---------------------------------------------------------------------------
# 3. Natural Clause-Aware Caption Chunking & Exact Width Measurement
# ---------------------------------------------------------------------------

_HARD_BREAK_PUNCT = (".", "!", "?", ";", ":", "—", "–")
_SOFT_BREAK_PUNCT = (",", ")")


def build_caption_chunks(
    words: Sequence[Any],
    max_words: int = 7,
    max_chars: int = 44,
    pause_gap_sec: float = 0.28,
) -> list[tuple[int, int]]:
    """Split a word sequence into natural phrase chunks `(start_idx, end_idx_exclusive)`.

    Respects punctuation boundaries, natural speech pauses, and avoids 1-word orphans.
    """
    n = len(words)
    if n == 0:
        return []

    chunks: list[tuple[int, int]] = []
    start = 0
    while start < n:
        end = start
        char_count = 0
        best_soft_end: int | None = None

        while end < n:
            w_text = str(getattr(words[end], "word", "") or "").strip()
            add_chars = len(w_text) + (1 if end > start else 0)
            count = end - start + 1

            # Stop before exceeding soft limits if we already have at least 2 words
            if count > 2 and (count > max_words or (char_count + add_chars) > max_chars):
                if best_soft_end is not None and best_soft_end > start + 1:
                    end = best_soft_end
                break

            char_count += add_chars
            end += 1

            # Hard punctuation ends a phrase immediately (if >= 2 words)
            if w_text.endswith(_HARD_BREAK_PUNCT) and (end - start) >= 2:
                break
            # Track soft comma break as preferred split point
            if w_text.endswith(_SOFT_BREAK_PUNCT) and (end - start) >= 3:
                best_soft_end = end
                if (end - start) >= max_words - 2 or char_count >= int(max_chars * 0.72):
                    break

            # Natural pause gap between current word and next word
            if end < n and (end - start) >= 2:
                cur_end = float(getattr(words[end - 1], "end_sec", 0.0) or 0.0)
                nxt_start = float(getattr(words[end], "start_sec", 0.0) or 0.0)
                if nxt_start - cur_end >= pause_gap_sec:
                    break

        if end <= start:
            end = start + 1
        chunks.append((start, end))
        start = end

    # Rebalance 1-word trailing orphan by borrowing 1 word from previous chunk when possible
    if len(chunks) >= 2:
        last_s, last_e = chunks[-1]
        prev_s, prev_e = chunks[-2]
        if (last_e - last_s) == 1 and (prev_e - prev_s) >= 4:
            chunks[-2] = (prev_s, prev_e - 1)
            chunks[-1] = (prev_e - 1, last_e)

    return chunks


def select_caption_chunk(
    words: Sequence[Any],
    t: float,
    max_words: int = 7,
    max_chars: int = 44,
) -> tuple[list[Any], int]:
    """Return `(chunk_words, active_index_in_chunk)` for timestamp `t`, or `([], -1)`."""
    if not words:
        return [], -1
    visible_count = 0
    for w in words:
        if float(getattr(w, "start_sec", 0.0)) <= t + 0.025:
            visible_count += 1
        else:
            break
    if visible_count == 0:
        return [], -1
    active_global = visible_count - 1
    chunks = build_caption_chunks(words, max_words=max_words, max_chars=max_chars)
    for cs, ce in chunks:
        if cs <= active_global < ce:
            return list(words[cs:ce]), active_global - cs
    cs, ce = chunks[-1]
    return list(words[cs:ce]), min(active_global - cs, ce - cs - 1)


def measure_styled_words(
    draw: ImageDraw.ImageDraw,
    chunk_words: Sequence[Any],
    active_local_idx: int,
    regular_font: ImageFont.FreeTypeFont,
    bold_font: ImageFont.FreeTypeFont,
) -> tuple[float, list[tuple[str, ImageFont.FreeTypeFont, float]]]:
    """Measure exact pixel width of a caption chunk accounting for bold active word width."""
    items: list[tuple[str, ImageFont.FreeTypeFont, float]] = []
    space_w = float(draw.textlength(" ", font=regular_font))
    total = 0.0
    n = len(chunk_words)
    for idx, w in enumerate(chunk_words):
        txt = str(getattr(w, "word", "") or "")
        fnt = bold_font if idx == active_local_idx else regular_font
        ww = float(draw.textlength(txt, font=fnt))
        adv = ww + (space_w if idx < n - 1 else 0.0)
        items.append((txt, fnt, adv))
        total += adv
    return total, items


# ---------------------------------------------------------------------------
# 4. Subpixel Smooth Affine Ken Burns & Tone Grading
# ---------------------------------------------------------------------------

def apply_photo_tone(img: Image.Image, tone: str = "normal") -> Image.Image:
    tone_l = (tone or "normal").lower().strip()
    if tone_l == "sepia":
        g = np.asarray(img.convert("L"), dtype=np.float32)
        return Image.fromarray(
            np.stack(
                [
                    np.clip(g * 1.05 + 14.0, 0, 255),
                    np.clip(g * 0.95 + 6.0, 0, 255),
                    np.clip(g * 0.80, 0, 255),
                ],
                axis=2,
            ).astype(np.uint8)
        )
    if tone_l == "bw":
        return img.convert("L").convert("RGB")
    if tone_l == "cool":
        arr = np.asarray(img, dtype=np.float32)
        arr[..., 0] *= 0.92
        arr[..., 1] *= 0.98
        arr[..., 2] = np.clip(arr[..., 2] * 1.08 + 6.0, 0, 255)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return img


def ken_burns_affine(
    img: Image.Image,
    target_w: int,
    target_h: int,
    p: float,
    motion: str = "zoom-in",
    tone: str = "normal",
) -> Image.Image:
    """Subpixel-accurate smooth Ken Burns crop using PIL Affine + BICUBIC (zero integer jitter)."""
    im = apply_photo_tone(img, tone)
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    # Smooth subtle S-curve velocity so motion eases in and out gently
    sp = p * p * (3.0 - 2.0 * p)

    motion_l = (motion or "zoom-in").lower().strip()
    zoom = 1.0
    pan_x = 0.0
    pan_y = 0.0
    if motion_l in ("zoom-in", "ken-burns-in"):
        zoom = 1.0 + 0.10 * sp
    elif motion_l in ("zoom-out", "ken-burns-out"):
        zoom = 1.10 - 0.10 * sp
    elif motion_l == "pan-left":
        zoom = 1.09
        pan_x = 0.035 - 0.07 * sp
    elif motion_l == "pan-right":
        zoom = 1.09
        pan_x = -0.035 + 0.07 * sp
    elif motion_l == "pan-up":
        zoom = 1.09
        pan_y = 0.035 - 0.07 * sp
    elif motion_l == "pan-down":
        zoom = 1.09
        pan_y = -0.035 + 0.07 * sp
    elif motion_l == "static":
        zoom = 1.0

    # Inverse affine map from output (x_out, y_out) -> input (x_in, y_in)
    base_scale = max(target_w / max(1.0, float(im.width)), target_h / max(1.0, float(im.height))) * zoom
    inv_scale = 1.0 / base_scale

    src_crop_w = target_w * inv_scale
    src_crop_h = target_h * inv_scale

    cx = im.width * 0.5 + pan_x * im.width
    cy = im.height * 0.5 + pan_y * im.height

    x0 = max(0.0, min(max(0.0, im.width - src_crop_w), cx - src_crop_w * 0.5))
    y0 = max(0.0, min(max(0.0, im.height - src_crop_h), cy - src_crop_h * 0.5))

    return im.transform(
        (target_w, target_h),
        Image.Transform.AFFINE,
        (inv_scale, 0.0, x0, 0.0, inv_scale, y0),
        resample=Image.Resampling.BILINEAR,
    )


# ---------------------------------------------------------------------------
# 5. Video B-Roll Deterministic Frame Cache (FFmpeg-Backed)
# ---------------------------------------------------------------------------

VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".mkv", ".m4v", ".ogv"}


def is_video_asset(path: Path | str | None) -> bool:
    if not path:
        return False
    return Path(str(path)).suffix.lower() in VIDEO_EXTENSIONS


def _find_ffmpeg_quick() -> str | None:
    env = os.environ.get("FFMPEG_BIN")
    if env and Path(env).exists():
        return env
    w = shutil.which("ffmpeg")
    if w:
        return w
    for cand in (
        Path.home() / ".local" / "bin" / "ffmpeg",
        Path.home() / ".local" / "bin" / "ffmpeg.exe",
    ):
        if cand.exists():
            return str(cand)
    return None


def _ensure_video_frame_strip(video_path: Path, extract_fps: int = 15, max_width: int = 1280) -> list[Path]:
    """Decode a B-roll video once into a cached JPEG frame strip so 30fps multi-worker renders stay fast."""
    cache_root = ROOT_DIR / "cache" / "video_frames"
    stat = video_path.stat()
    sig = hashlib.sha256(
        f"{video_path.resolve()}|{stat.st_size}|{int(stat.st_mtime)}|{extract_fps}|{max_width}".encode("utf-8")
    ).hexdigest()[:16]
    strip_dir = cache_root / f"strip_{sig}"
    done_marker = strip_dir / ".ready"
    if done_marker.exists():
        frames = sorted(strip_dir.glob("f_*.jpg"))
        if frames:
            return frames

    ffmpeg = _find_ffmpeg_quick()
    if not ffmpeg:
        return []

    strip_dir.mkdir(parents=True, exist_ok=True)
    # Cap decode to 20s max of B-roll (loops cleanly if scene is longer)
    vf = f"fps={extract_fps},scale='min({max_width},iw)':-2:flags=lanczos"
    try:
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-i", str(video_path),
                "-t", "20",
                "-vf", vf,
                "-q:v", "3",
                str(strip_dir / "f_%04d.jpg"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        frames = sorted(strip_dir.glob("f_*.jpg"))
        if frames:
            done_marker.write_text(str(len(frames)), encoding="utf-8")
            return frames
    except Exception:
        pass
    return []


@lru_cache(maxsize=24)
def _cached_strip_paths(video_path_str: str, extract_fps: int = 15) -> tuple[str, ...]:
    p = resolve_portable_path(video_path_str)
    if p is None:
        return ()
    return tuple(str(f) for f in _ensure_video_frame_strip(p, extract_fps=extract_fps))


def load_video_broll_frame(
    video_path_str: str,
    t_scene: float,
    extract_fps: int = 15,
) -> Image.Image | None:
    """Return the exact looped RGB PIL frame at `t_scene` from a real B-Roll video clip."""
    frames = _cached_strip_paths(video_path_str, extract_fps=extract_fps)
    if not frames:
        return None
    idx = int(max(0.0, t_scene) * extract_fps) % len(frames)
    try:
        return Image.open(frames[idx]).convert("RGB")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 6. Generic Animated Numeric Count-Up Formatter (Zero Topic Hardcoding)
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"(?P<prefix>[^\d\-]*)(?P<num>\d+(?:[.,]\d+)*)(?P<suffix>.*)")


def animate_numeric_label(raw_text: str, progress: float) -> str:
    """Animate the primary numeric token in any metric label (e.g. `180 Tấn`, `100.000`, `99.9%`).

    Preserves exact thousand/decimal separators, prefix, and suffix cleanly.
    """
    text = str(raw_text or "")
    p = 0.0 if progress < 0.0 else (1.0 if progress > 1.0 else float(progress))
    if p >= 0.995 or not text:
        return text
    m = _NUM_RE.match(text)
    if not m:
        return text
    num_str = m.group("num")
    prefix = m.group("prefix")
    suffix = m.group("suffix")

    # Detect Vietnamese/European thousands dot (e.g., 100.000 or 5.000) vs decimal
    if "." in num_str and "," not in num_str:
        parts = num_str.split(".")
        if all(len(part) == 3 for part in parts[1:]) and len(parts) >= 2:
            val = int("".join(parts))
            cur = int(round(val * p))
            formatted = f"{cur:,}".replace(",", ".")
            return f"{prefix}{formatted}{suffix}"
        try:
            val_f = float(num_str)
            decimals = len(parts[-1])
            return f"{prefix}{val_f * p:.{decimals}f}{suffix}"
        except ValueError:
            return text
    if "," in num_str and "." not in num_str:
        parts = num_str.split(",")
        if all(len(part) == 3 for part in parts[1:]) and len(parts) >= 2:
            val = int("".join(parts))
            cur = int(round(val * p))
            return f"{prefix}{cur:,}{suffix}"
        try:
            val_f = float(num_str.replace(",", "."))
            decimals = len(parts[-1])
            return f"{prefix}{val_f * p:.{decimals}f}".replace(".", ",") + suffix
        except ValueError:
            return text
    try:
        val_i = int(num_str)
        # Do not count up 4-digit calendar years (1500..2100)
        if 1500 <= val_i <= 2100 and not suffix.strip():
            return text
        cur_i = int(round(val_i * p))
        return f"{prefix}{cur_i}{suffix}"
    except ValueError:
        return text
