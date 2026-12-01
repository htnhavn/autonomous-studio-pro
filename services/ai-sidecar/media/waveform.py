"""Audio waveform peak extraction via FFmpeg PCM pipe."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

from utils.binaries import find_binary


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".peaks_", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def extract_waveform_peaks(
    file_path: Path, bins: int = 1000, cache_path: Path | None = None
) -> list[float]:
    """Decode audio to 8kHz mono s16le PCM and return normalized [0..1] peak bins."""
    if bins <= 0:
        raise ValueError("bins must be >= 1")

    if cache_path is not None:
        cache_file = Path(cache_path)
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if (
                    isinstance(cached, dict)
                    and cached.get("bins") == bins
                    and isinstance(cached.get("peaks"), list)
                ):
                    return [float(x) for x in cached["peaks"]]
            except (OSError, ValueError, TypeError):
                pass

    src = Path(file_path)
    if not src.is_file():
        return []

    ffmpeg_bin = find_binary("ffmpeg")
    cmd = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(src),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "8000",
        "-f",
        "s16le",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    pcm = proc.stdout or b""
    usable_len = len(pcm) - (len(pcm) % 2)
    if proc.returncode != 0 or usable_len < 2:
        return []

    samples = array("h")
    samples.frombytes(pcm[:usable_len])
    if sys.byteorder == "big":
        samples.byteswap()

    total_samples = len(samples)
    if total_samples == 0:
        return []

    peaks: list[float] = []
    for idx in range(bins):
        start = (idx * total_samples) // bins
        end = ((idx + 1) * total_samples) // bins
        if end <= start:
            end = min(total_samples, start + 1)
        max_abs = 0
        for sample in samples[start:end]:
            val = -sample if sample < 0 else sample
            if val > max_abs:
                max_abs = val
        peaks.append(round(min(1.0, max_abs / 32768.0), 4))

    if cache_path is not None:
        _write_json_atomic(Path(cache_path), {"bins": bins, "peaks": peaks})

    return peaks
