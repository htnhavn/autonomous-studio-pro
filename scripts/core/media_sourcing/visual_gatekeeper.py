"""Hydrogen Visual Gatekeeper: Builds a single-image Candidate Contact Sheet for pre-render asset vetting."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .entity_hunter import _find_ffmpeg, probe_media_quality

VISION_OCR_OBJC = Path(__file__).resolve().parent / "vision_ocr.m"
VISION_OCR_BIN = Path.home() / ".cache" / "studio_vision_ocr" / "vision_ocr"

WATERMARK_OCR_TOKENS = (
    "shutterstock", "gettyimages", "getty images", "istock", "alamy", "123rf",
    "dreamstime", "depositphotos", "vecteezy", "pond5", "storyblocks",
)
STOCK_TICKER_NOISE = (
    "aapl", "msft", "googl", "amzn", "tsla", "nvda", "ebitda", "p/e ratio",
    "eps (ttm)", "market cap", "dividend yield", "nasdaq", "s&p 500",
)
KNOWN_LOCATION_CONFLICTS: dict[str, tuple[str, ...]] = {
    "manila": ("lisboa", "macau", "macao", "las vegas", "monte carlo", "venetian", "bellagio"),
    "philippines": ("lisboa", "macau", "macao", "las vegas", "monte carlo"),
    "dhaka": ("shanghai", "tokyo", "hong kong", "dubai", "singapore", "times square"),
    "bangladesh": ("shanghai", "tokyo", "hong kong", "dubai", "singapore"),
    "new york": ("london", "tokyo", "hong kong", "shanghai", "frankfurt"),
    "sri lanka": ("macau", "las vegas", "dubai", "tokyo"),
}


def _ensure_vision_ocr_binary() -> Path | None:
    """Compile local macOS Vision ObjC helper once (<0.5s compile, 0 LLM tokens, ~100ms/image)."""
    if VISION_OCR_BIN.exists() and VISION_OCR_OBJC.exists() and VISION_OCR_BIN.stat().st_mtime >= VISION_OCR_OBJC.stat().st_mtime:
        return VISION_OCR_BIN
    clang = shutil.which("clang")
    if not clang or not VISION_OCR_OBJC.exists():
        return None
    VISION_OCR_BIN.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [
                clang, "-fobjc-arc", "-O2",
                str(VISION_OCR_OBJC),
                "-framework", "Foundation",
                "-framework", "Vision",
                "-framework", "AppKit",
                "-o", str(VISION_OCR_BIN),
            ],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode == 0 and VISION_OCR_BIN.exists():
        os.chmod(VISION_OCR_BIN, 0o755)
        return VISION_OCR_BIN
    return None


def extract_image_ocr_tokens(media_path: Path) -> list[str]:
    """Run local macOS Vision OCR on an image (or midpoint frame of a video). Returns recognized lines."""
    p = Path(media_path)
    if not p.exists():
        return []
    ocr_bin = _ensure_vision_ocr_binary()
    if ocr_bin is None:
        return []

    target_img = p
    tmp_dir_obj: tempfile.TemporaryDirectory[str] | None = None
    try:
        if p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
            tmp_dir_obj = tempfile.TemporaryDirectory()
            mid_jpg = Path(tmp_dir_obj.name) / "mid.jpg"
            probe = probe_media_quality(p)
            ts = max(0.2, float(probe.get("durationSec") or 2.0) * 0.5)
            ffmpeg = _find_ffmpeg()
            subprocess.run(
                [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{ts:.2f}", "-i", str(p), "-frames:v", "1", "-q:v", "2", str(mid_jpg)],
                capture_output=True, timeout=20, check=False,
            )
            if not mid_jpg.exists():
                return []
            target_img = mid_jpg

        proc = subprocess.run([str(ocr_bin), str(target_img)], capture_output=True, text=True, timeout=15, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        raw = json.loads(proc.stdout)
        return [str(x).strip() for x in raw if str(x).strip()]
    except Exception:
        return []
    finally:
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()


def screen_asset_candidate(
    media_path: Path,
    *,
    location_lock: str | None = None,
    forbidden_terms: list[str] | None = None,
    block_stock_tickers: bool = False,
    ocr_lines_override: list[str] | None = None,
) -> dict[str, Any]:
    """Zero-token OCR semantic & geographic gate before an asset enters project.json."""
    lines = list(ocr_lines_override) if ocr_lines_override is not None else extract_image_ocr_tokens(media_path)
    joined_low = " ".join(lines).lower()
    violations: list[str] = []

    for wm in WATERMARK_OCR_TOKENS:
        if wm in joined_low:
            violations.append(f"OCR_WATERMARK: detected '{wm}'")

    if block_stock_tickers:
        for tk in STOCK_TICKER_NOISE:
            if re.search(rf"\b{re.escape(tk)}\b", joined_low):
                violations.append(f"OCR_OFF_CONTEXT_TICKER: detected '{tk}' on non-stock document/screen")

    if location_lock:
        loc_low = location_lock.strip().lower()
        for loc_key, bad_places in KNOWN_LOCATION_CONFLICTS.items():
            if loc_key in loc_low:
                for bad in bad_places:
                    if re.search(rf"\b{re.escape(bad)}\b", joined_low):
                        violations.append(
                            f"OCR_LOCATION_MISMATCH: expected '{location_lock}' but frame contains '{bad.upper()}'"
                        )

    for term in forbidden_terms or []:
        t_low = str(term).strip().lower()
        if t_low and t_low in joined_low:
            violations.append(f"OCR_FORBIDDEN_TERM: frame contains forbidden text '{term}'")

    return {
        "ok": len(violations) == 0,
        "path": str(media_path),
        "detectedText": lines,
        "violations": violations,
    }


def _extract_thumbnail(media_path: Path, tmp_dir: Path, idx: int) -> Image.Image:
    """For videos, build a 3-frame strip (15% / 50% / 85%) so Hydrogen catches mid-clip jump cuts & late posters!"""
    if media_path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
        ffmpeg = _find_ffmpeg()
        probe = probe_media_quality(media_path)
        dur = max(1.0, float(probe.get("durationSec") or 3.0))
        frames: list[Image.Image] = []
        for fi, frac in enumerate((0.15, 0.50, 0.85)):
            out_jpg = tmp_dir / f"cand_{idx:02d}_{fi}.jpg"
            ts = max(0.1, dur * frac)
            subprocess.run(
                [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{ts:.2f}", "-i", str(media_path),
                    "-frames:v", "1", "-q:v", "3", str(out_jpg),
                ],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if out_jpg.exists():
                frames.append(Image.open(out_jpg).convert("RGB"))
        if len(frames) == 3:
            tw, th = 220, 140
            strip = Image.new("RGB", (tw * 3, th), (12, 14, 18))
            for fi, im in enumerate(frames):
                strip.paste(im.resize((tw, th)), (fi * tw, 0))
            return strip
        if frames:
            return frames[0]
    return Image.open(media_path).convert("RGB")


def build_candidate_contact_sheet(
    candidates: list[dict[str, Any]],
    out_png: Path,
    *,
    cols: int = 3,
    tile_w: int = 560,
    tile_h: int = 315,
) -> Path:
    """Build a crisp labeled contact sheet so Hydrogen vets ALL candidate assets in 1 cheap vision call.

    Each candidate dict expects: `id`, `path`, `intendedLine`, optional `source`, `mediaType`.
    """
    out_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_png.parent / "_gatekeeper_thumbs"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    header_h = 54
    pad = 16
    rows = max(1, math.ceil(len(candidates) / cols))
    canvas_w = cols * (tile_w + pad) + pad
    canvas_h = rows * (tile_h + header_h + pad) + pad
    canvas = Image.new("RGB", (canvas_w, canvas_h), (18, 20, 26))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    for idx, cand in enumerate(candidates):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + header_h + pad)
        p = Path(cand["path"])
        try:
            img = _extract_thumbnail(p, tmp_dir, idx)
            img.thumbnail((tile_w, tile_h))
            canvas.paste(img, (x0 + (tile_w - img.width) // 2, y0 + header_h + (tile_h - img.height) // 2))
        except Exception as exc:
            draw.rectangle([x0, y0 + header_h, x0 + tile_w, y0 + header_h + tile_h], fill=(80, 20, 20))
            draw.text((x0 + 12, y0 + header_h + 20), f"LOAD ERR: {str(exc)[:60]}", fill=(255, 220, 220), font=font)

        badge = "VIDEO" if str(p.suffix).lower() in (".mp4", ".mov", ".webm") else "STILL"
        label1 = f"[{cand.get('id', f'A{idx+1}')}] {badge} | {cand.get('source', p.name)}"
        label2 = f"Line: {str(cand.get('intendedLine', ''))[:78]}"
        draw.rectangle([x0, y0, x0 + tile_w, y0 + header_h], fill=(28, 32, 42))
        draw.text((x0 + 8, y0 + 8), label1, fill=(255, 220, 96), font=font)
        draw.text((x0 + 8, y0 + 28), label2, fill=(225, 232, 240), font=font)

    canvas.save(out_png, optimize=True)
    return out_png


def build_cut_contact_sheet(
    master_mp4: Path,
    cut_timestamps: list[tuple[str, float]],
    out_png: Path,
    *,
    cols: int = 4,
    tile_w: int = 440,
    tile_h: int = 248,
) -> Path:
    """Build a 1-frame-per-cut contact sheet from rendered MP4 for Blind Critic inspection."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_png.parent / "_cut_frames"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_ffmpeg()

    header_h = 34
    pad = 12
    rows = max(1, math.ceil(max(1, len(cut_timestamps)) / cols))
    canvas = Image.new("RGB", (cols * (tile_w + pad) + pad, rows * (tile_h + header_h + pad) + pad), (14, 16, 22))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    def extract_frame(item: tuple[int, tuple[str, float]]) -> Path:
        idx, (label, ts) = item
        jpg = tmp_dir / f"cut_{idx:03d}.jpg"
        jpg.unlink(missing_ok=True)
        result = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{max(0.0, ts):.3f}", "-threads", "2", "-i", str(master_mp4),
                "-filter_threads", "1", "-vf", f"scale={tile_w}:{tile_h}:out_range=full",
                "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "2", str(jpg),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode != 0 or not jpg.exists():
            raise RuntimeError(f"Could not extract contact frame for {label} at {ts:.3f}s: {result.stderr.strip()}")
        return jpg

    with ThreadPoolExecutor(max_workers=2) as pool:
        frames = list(pool.map(extract_frame, enumerate(cut_timestamps)))

    for idx, ((label, ts), jpg) in enumerate(zip(cut_timestamps, frames)):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + header_h + pad)
        draw.rectangle([x0, y0, x0 + tile_w, y0 + header_h], fill=(26, 30, 40))
        draw.text((x0 + 8, y0 + 10), f"{label} @ {ts:.2f}s", fill=(250, 225, 110), font=font)
        with Image.open(jpg) as frame:
            canvas.paste(frame, (x0, y0 + header_h))

    canvas.save(out_png, optimize=True)
    return out_png
