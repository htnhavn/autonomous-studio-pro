"""FFmpeg silencedetect wrapper and keep-range computation."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from utils.binaries import find_binary

_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
_SILENCE_END_RE = re.compile(
    r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)(?:\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?))?"
)


def detect_silences(
    file_path: Path,
    duration: float,
    noise_db: float = -32.0,
    min_silence_sec: float = 0.45,
    padding_sec: float = 0.08,
) -> dict[str, Any]:
    """Detect silent spans via FFmpeg silencedetect and compute padded inverse keepRanges."""
    resolved = Path(file_path)
    if not resolved.is_file():
        raise FileNotFoundError(f"Media file not found for silence detection: {resolved}")

    total_duration = max(0.0, float(duration))
    if total_duration <= 0.0:
        return {"duration": 0.0, "silences": [], "keepRanges": []}

    ffmpeg_bin = find_binary("ffmpeg")
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-i",
            str(resolved),
            "-af",
            f"silencedetect=noise={noise_db}dB:d={min_silence_sec}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg silencedetect failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )

    silences: list[dict[str, float]] = []
    open_start: float | None = None

    for line in (proc.stderr or "").splitlines():
        start_match = _SILENCE_START_RE.search(line)
        if start_match:
            if open_start is None:
                open_start = max(0.0, min(total_duration, float(start_match.group(1))))
            continue

        end_match = _SILENCE_END_RE.search(line)
        if end_match:
            end_val = max(0.0, min(total_duration, float(end_match.group(1))))
            if open_start is not None and end_val > open_start:
                silences.append(
                    {
                        "start": round(open_start, 4),
                        "end": round(end_val, 4),
                        "duration": round(end_val - open_start, 4),
                    }
                )
            open_start = None

    if open_start is not None and total_duration > open_start:
        silences.append(
            {
                "start": round(open_start, 4),
                "end": round(total_duration, 4),
                "duration": round(total_duration - open_start, 4),
            }
        )

    # Compute raw non-silent intervals
    raw_keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for silence in silences:
        s_start = silence["start"]
        s_end = silence["end"]
        if s_start > cursor:
            raw_keeps.append((cursor, s_start))
        cursor = max(cursor, s_end)
    if cursor < total_duration:
        raw_keeps.append((cursor, total_duration))

    # Apply padding and merge overlapping/adjacent intervals
    pad = max(0.0, float(padding_sec))
    padded: list[tuple[float, float]] = [
        (max(0.0, start - pad), min(total_duration, end + pad))
        for start, end in raw_keeps
        if end > start
    ]

    merged: list[tuple[float, float]] = []
    for start, end in padded:
        if not merged:
            merged.append((start, end))
            continue
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1e-6:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))

    keep_ranges = [
        {
            "start": round(start, 4),
            "end": round(end, 4),
            "duration": round(end - start, 4),
        }
        for start, end in merged
        if end - start > 1e-4
    ]

    return {
        "duration": round(total_duration, 4),
        "silences": silences,
        "keepRanges": keep_ranges,
    }
