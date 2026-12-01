"""Dynamic runtime capability probing for local and free AI features."""

from __future__ import annotations

import importlib.util
import os
from typing import Any

from utils.binaries import find_binary_optional


def _is_importable(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


def get_ai_capabilities() -> dict[str, Any]:
    """Probe runtime availability of TTS, ASR, B-Roll search, and FFmpeg silence detection."""
    edge_tts_ok = _is_importable("edge_tts")
    faster_whisper_ok = _is_importable("faster_whisper")
    say_available = bool(find_binary_optional("say"))
    ffmpeg_available = bool(find_binary_optional("ffmpeg"))
    pexels_available = bool(os.environ.get("PEXELS_API_KEY", "").strip())

    return {
        "tts": {
            "edgeTts": edge_tts_ok,
            "macosSay": say_available,
        },
        "asr": {
            "fasterWhisper": faster_whisper_ok,
            "reason": None if faster_whisper_ok else "faster-whisper is not installed in sidecar venv",
        },
        "broll": {
            "wikimedia": True,
            "pexels": pexels_available,
        },
        "silenceDetect": {
            "ffmpeg": ffmpeg_available,
        },
    }
