"""Local speech transcription via faster-whisper (fails honestly when unavailable)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


class AsrUnavailableError(RuntimeError):
    """Raised when local ASR dependencies (faster-whisper) are not installed."""


def transcribe_asset(
    file_path: Path,
    language: str | None = None,
    model_size: str = "base",
) -> dict[str, Any]:
    """Transcribe an audio/video file with word timestamps using faster-whisper."""
    if importlib.util.find_spec("faster_whisper") is None:
        raise AsrUnavailableError(
            "faster-whisper is not installed. Install with: uv pip install faster-whisper"
        )

    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise AsrUnavailableError(
            "faster-whisper is not installed. Install with: uv pip install faster-whisper"
        ) from exc

    resolved = Path(file_path)
    if not resolved.is_file():
        raise FileNotFoundError(f"Media file not found for transcription: {resolved}")

    model = WhisperModel(model_size, compute_type="int8")
    segments_iter, info = model.transcribe(
        str(resolved),
        word_timestamps=True,
        language=language,
    )

    segments: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []

    for idx, seg in enumerate(segments_iter):
        seg_text = str(getattr(seg, "text", "") or "").strip()
        segments.append(
            {
                "id": idx,
                "start": round(float(seg.start), 4),
                "end": round(float(seg.end), 4),
                "text": seg_text,
            }
        )
        for word_obj in getattr(seg, "words", None) or []:
            word_text = str(getattr(word_obj, "word", "") or "").strip()
            if not word_text:
                continue
            words.append(
                {
                    "word": word_text,
                    "start": round(float(word_obj.start), 4),
                    "end": round(float(word_obj.end), 4),
                    "probability": round(float(getattr(word_obj, "probability", 1.0)), 4),
                }
            )

    return {
        "engine": "faster-whisper",
        "language": getattr(info, "language", None) or language,
        "segments": segments,
        "words": words,
    }
