"""FFprobe-based media inspection."""

from __future__ import annotations

import json
import mimetypes
import subprocess
from pathlib import Path
from typing import Any

from utils.binaries import find_binary

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
IMAGE_CODECS = {"png", "mjpeg", "webp", "bmp", "gif"}
IMAGE_FORMATS = {"image2", "png_pipe", "jpeg_pipe", "webp_pipe", "bmp_pipe"}

MIME_FALLBACKS = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
}


def _parse_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "N/A":
        return default
    try:
        parsed = float(value)
        return parsed if parsed >= 0.0 else default
    except (TypeError, ValueError):
        return default


def _parse_int(value: Any, default: int = 0) -> int:
    if value is None or value == "N/A":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _parse_fps(stream: dict[str, Any] | None) -> float:
    if not stream:
        return 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = stream.get(key)
        if not raw or raw in ("0/0", "N/A"):
            continue
        if isinstance(raw, str) and "/" in raw:
            num_s, den_s = raw.split("/", 1)
            try:
                num = float(num_s)
                den = float(den_s)
                if den > 0 and num > 0:
                    return round(num / den, 6)
            except ValueError:
                continue
        else:
            val = _parse_float(raw, 0.0)
            if val > 0:
                return round(val, 6)
    return 0.0


def _guess_mime_type(file_path: Path, kind: str) -> str:
    ext = file_path.suffix.lower()
    if ext in MIME_FALLBACKS:
        return MIME_FALLBACKS[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    if guessed:
        return guessed
    if kind == "image":
        return "image/png"
    if kind == "audio":
        return "audio/mpeg"
    return "video/mp4"


def probe_media(file_path: Path) -> dict[str, Any]:
    """Inspect a media file using ffprobe and return normalized metadata."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")

    ffprobe_bin = find_binary("ffprobe")
    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffprobe failed for {path} (exit {proc.returncode}): {proc.stderr.strip()}"
        )

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid ffprobe JSON for {path}: {exc}") from exc

    streams: list[dict[str, Any]] = payload.get("streams") or []
    fmt: dict[str, Any] = payload.get("format") or {}

    real_video_streams = [
        s
        for s in streams
        if s.get("codec_type") == "video"
        and not (s.get("disposition") or {}).get("attached_pic")
    ]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    video_stream = real_video_streams[0] if real_video_streams else None
    audio_stream = audio_streams[0] if audio_streams else None

    raw_duration = _parse_float(fmt.get("duration"), 0.0)
    if raw_duration <= 0.0 and video_stream:
        raw_duration = _parse_float(video_stream.get("duration"), 0.0)
    if raw_duration <= 0.0 and audio_stream:
        raw_duration = _parse_float(audio_stream.get("duration"), 0.0)

    ext = path.suffix.lower()
    format_names = {
        name.strip().lower()
        for name in str(fmt.get("format_name") or "").split(",")
        if name.strip()
    }
    video_codec = str(video_stream.get("codec_name")).lower() if video_stream and video_stream.get("codec_name") else None
    audio_codec = str(audio_stream.get("codec_name")).lower() if audio_stream and audio_stream.get("codec_name") else None
    nb_frames = _parse_int(video_stream.get("nb_frames")) if video_stream else 0

    is_image_format_or_codec = (
        (video_codec in IMAGE_CODECS and nb_frames <= 1)
        or bool(format_names & IMAGE_FORMATS)
    ) and raw_duration <= 0.1

    if not audio_streams and (ext in IMAGE_EXTENSIONS or is_image_format_or_codec):
        kind = "image"
    elif video_stream is None and audio_stream is not None:
        kind = "audio"
    else:
        kind = "video"

    has_video = kind in ("video", "image") and video_stream is not None
    has_audio = audio_stream is not None

    duration = 5.0 if (kind == "image" and raw_duration <= 0.0) else raw_duration
    width = _parse_int(video_stream.get("width"), 0) if (video_stream and has_video) else 0
    height = _parse_int(video_stream.get("height"), 0) if (video_stream and has_video) else 0
    fps = _parse_fps(video_stream) if kind == "video" else 0.0

    sample_rate = _parse_int(audio_stream.get("sample_rate"), 0) if audio_stream else 0
    channels = _parse_int(audio_stream.get("channels"), 0) if audio_stream else 0

    return {
        "kind": kind,
        "mimeType": _guess_mime_type(path, kind),
        "duration": round(duration, 6),
        "rawDuration": round(raw_duration, 6),
        "width": width,
        "height": height,
        "fps": fps,
        "hasVideo": has_video,
        "hasAudio": has_audio,
        "sampleRate": sample_rate,
        "channels": channels,
        "videoCodec": video_codec if has_video else None,
        "audioCodec": audio_codec,
    }
