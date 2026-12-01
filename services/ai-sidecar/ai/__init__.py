"""Local and free AI capabilities for Autonomous Studio Pro sidecar."""

from __future__ import annotations

from ai.asr import AsrUnavailableError, transcribe_asset
from ai.broll import import_broll_url, search_broll
from ai.capabilities import get_ai_capabilities
from ai.script_planner import build_script_to_timeline
from ai.silence import detect_silences
from ai.tts import synthesize_tts

__all__ = [
    "AsrUnavailableError",
    "build_script_to_timeline",
    "detect_silences",
    "get_ai_capabilities",
    "import_broll_url",
    "search_broll",
    "synthesize_tts",
    "transcribe_asset",
]
