"""Technical Quality Control (QC) using real ffprobe and ffmpeg volumedetect."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from utils.binaries import find_binary

_MEAN_VOL_RE = re.compile(r"mean_volume:\s*([+-]?(?:\d+(?:\.\d+)?|inf))\s*dB", re.IGNORECASE)
_MAX_VOL_RE = re.compile(r"max_volume:\s*([+-]?(?:\d+(?:\.\d+)?|inf))\s*dB", re.IGNORECASE)


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in {"0/0", "N/A"}:
        return 0.0
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            return round(num / den, 3) if den > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


def _parse_db_value(match: re.Match[str] | None) -> float | None:
    if not match:
        return None
    raw = match.group(1).lower()
    if raw in {"-inf", "inf"}:
        return -120.0
    try:
        return float(raw)
    except ValueError:
        return None


def run_technical_qc(
    mp4_path: Path,
    expected_duration: float,
    expected_width: int,
    expected_height: int,
) -> dict[str, Any]:
    """Inspect rendered MP4 via ffprobe and ffmpeg volumedetect."""
    mp4_path = Path(mp4_path)
    warnings: list[str] = []

    if not mp4_path.is_file():
        return {
            "verified": False,
            "durationSec": 0.0,
            "width": 0,
            "height": 0,
            "fps": 0.0,
            "videoCodec": None,
            "audioCodec": None,
            "fileSizeBytes": 0,
            "meanVolumeDb": None,
            "maxVolumeDb": None,
            "warnings": [f"Output file does not exist: {mp4_path}"],
        }

    file_size = mp4_path.stat().st_size
    ffprobe_bin = find_binary("ffprobe")
    ffmpeg_bin = find_binary("ffmpeg")

    probe_proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe_proc.returncode != 0:
        return {
            "verified": False,
            "durationSec": 0.0,
            "width": 0,
            "height": 0,
            "fps": 0.0,
            "videoCodec": None,
            "audioCodec": None,
            "fileSizeBytes": file_size,
            "meanVolumeDb": None,
            "maxVolumeDb": None,
            "warnings": [f"ffprobe failed: {probe_proc.stderr.strip()}"],
        }

    probe_data = json.loads(probe_proc.stdout or "{}")
    streams = probe_data.get("streams", [])
    fmt = probe_data.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration_sec = 0.0
    try:
        duration_sec = float(fmt.get("duration") or (video_stream or {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        duration_sec = 0.0

    width = int((video_stream or {}).get("width") or 0)
    height = int((video_stream or {}).get("height") or 0)
    fps = _parse_fps((video_stream or {}).get("avg_frame_rate") or (video_stream or {}).get("r_frame_rate"))
    video_codec = (video_stream or {}).get("codec_name")
    audio_codec = (audio_stream or {}).get("codec_name")

    mean_vol_db: float | None = None
    max_vol_db: float | None = None

    if audio_stream is not None:
        vol_proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-i",
                str(mp4_path),
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        vol_output = (vol_proc.stderr or "") + "\n" + (vol_proc.stdout or "")
        mean_vol_db = _parse_db_value(_MEAN_VOL_RE.search(vol_output))
        max_vol_db = _parse_db_value(_MAX_VOL_RE.search(vol_output))

    verified = True
    if file_size <= 0:
        verified = False
        warnings.append("Rendered file is empty (0 bytes)")
    if video_stream is None:
        verified = False
        warnings.append("Missing video stream")
    if width != expected_width or height != expected_height:
        verified = False
        warnings.append(
            f"Resolution mismatch: got {width}x{height}, expected {expected_width}x{expected_height}"
        )
    if audio_stream is None:
        verified = False
        warnings.append("Missing audio stream")

    duration_tol = max(0.35, expected_duration * 0.05)
    if abs(duration_sec - expected_duration) > duration_tol:
        verified = False
        warnings.append(
            f"Duration mismatch: got {duration_sec:.3f}s, expected {expected_duration:.3f}s"
        )

    if mean_vol_db is not None and mean_vol_db <= -90.0:
        warnings.append("Audio track is effectively silent (mean volume <= -90 dB)")
    if max_vol_db is not None and max_vol_db >= -0.1:
        warnings.append("Audio peak approaches 0 dBFS clipping threshold")

    return {
        "verified": verified,
        "durationSec": round(duration_sec, 4),
        "width": width,
        "height": height,
        "fps": fps,
        "videoCodec": video_codec,
        "audioCodec": audio_codec,
        "fileSizeBytes": file_size,
        "meanVolumeDb": mean_vol_db,
        "maxVolumeDb": max_vol_db,
        "warnings": warnings,
    }
