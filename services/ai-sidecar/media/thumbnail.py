"""FFmpeg-based JPEG thumbnail generation for video and image assets."""

from __future__ import annotations

import subprocess
from pathlib import Path

from utils.binaries import find_binary


def _run_thumb_ffmpeg(ffmpeg_bin: str, args: list[str], out_jpg: Path) -> bool:
    proc = subprocess.run(
        [ffmpeg_bin, "-v", "error", *args],
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0 and out_jpg.is_file() and out_jpg.stat().st_size > 0


def generate_thumbnail(
    file_path: Path, out_jpg: Path, kind: str, duration: float
) -> bool:
    """Generate a JPEG thumbnail scaled to max width 480px. Returns False for audio."""
    if kind == "audio":
        return False

    src = Path(file_path)
    if not src.is_file():
        return False

    out_path = Path(out_jpg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_binary("ffmpeg")

    scale_filter = "scale='min(480,iw)':-2"
    if kind == "video":
        seek_sec = min(1.0, max(0.0, float(duration) * 0.2))
        primary_args = [
            "-ss",
            f"{seek_sec:.3f}",
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-vf",
            scale_filter,
            "-q:v",
            "3",
            "-y",
            str(out_path),
        ]
        if _run_thumb_ffmpeg(ffmpeg_bin, primary_args, out_path):
            return True

    fallback_args = [
        "-ss",
        "0",
        "-i",
        str(src),
        "-frames:v",
        "1",
        "-vf",
        scale_filter,
        "-q:v",
        "3",
        "-y",
        str(out_path),
    ]
    return _run_thumb_ffmpeg(ffmpeg_bin, fallback_args, out_path)
