"""Real TTS synthesis via Edge-TTS (with WordBoundary timings) and macOS say fallback."""

from __future__ import annotations

import asyncio
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any

from storage.media_store import MediaStore
from utils.binaries import TMP_DIR, ensure_data_dirs, find_binary

_VOICE_LINE_RE = re.compile(r"^(.+?)\s+[a-z]{2,3}[_-][A-Za-z0-9_]+\s+#")
_PREFERRED_SAY_VOICES = ("Samantha", "Alex", "Daniel", "Karen", "Moira", "Albert")


def _list_macos_voices(say_bin: str) -> list[str]:
    proc = subprocess.run(
        [say_bin, "-v", "?"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    voices: list[str] = []
    for line in (proc.stdout or "").splitlines():
        match = _VOICE_LINE_RE.match(line.strip())
        if match:
            voices.append(match.group(1).strip())
    return voices


def _pick_macos_voice(say_bin: str, requested_voice: str | None) -> str | None:
    installed = _list_macos_voices(say_bin)
    if not installed:
        return None
    if requested_voice:
        req_lower = requested_voice.strip().lower()
        for candidate in installed:
            if candidate.lower() == req_lower:
                return candidate
    for preferred in _PREFERRED_SAY_VOICES:
        for candidate in installed:
            if candidate.lower() == preferred.lower():
                return candidate
    return installed[0]


def _rate_to_say_wpm(rate: str) -> int | None:
    raw = (rate or "").strip()
    if not raw or raw in {"+0%", "0%", "-0%"}:
        return None
    match = re.fullmatch(r"([+-]?\d+)%", raw)
    if not match:
        return None
    pct = int(match.group(1))
    wpm = int(round(175 * (1.0 + pct / 100.0)))
    return max(90, min(400, wpm))


async def _synthesize_edge_tts(text: str, voice: str | None, rate: str, out_mp3: Path) -> list[dict[str, Any]]:
    import edge_tts

    chosen_voice = voice or "vi-VN-HoaiMyNeural"
    communicate = edge_tts.Communicate(text, chosen_voice, rate=rate)
    word_timings: list[dict[str, Any]] = []

    with out_mp3.open("wb") as handle:
        async for chunk in communicate.stream():
            chunk_type = chunk.get("type")
            if chunk_type == "audio":
                data = chunk.get("data")
                if data:
                    handle.write(data)
            elif chunk_type == "WordBoundary":
                offset_ticks = float(chunk.get("offset", 0) or 0)
                duration_ticks = float(chunk.get("duration", 0) or 0)
                word = str(chunk.get("text") or "").strip()
                if word:
                    start_sec = round(offset_ticks / 10_000_000.0, 4)
                    end_sec = round((offset_ticks + duration_ticks) / 10_000_000.0, 4)
                    word_timings.append(
                        {
                            "word": word,
                            "start": start_sec,
                            "end": max(start_sec, end_sec),
                        }
                    )

    if not out_mp3.is_file() or out_mp3.stat().st_size == 0:
        raise RuntimeError("edge-tts produced empty audio output")
    return word_timings


def _synthesize_macos_say_sync(text: str, voice: str | None, rate: str, out_wav: Path) -> None:
    say_bin = find_binary("say")
    ffmpeg_bin = find_binary("ffmpeg")
    chosen_voice = _pick_macos_voice(say_bin, voice)
    wpm = _rate_to_say_wpm(rate)

    tmp_aiff = out_wav.with_suffix(".aiff")
    try:
        say_cmd = [say_bin]
        if chosen_voice:
            say_cmd.extend(["-v", chosen_voice])
        if wpm is not None:
            say_cmd.extend(["-r", str(wpm)])
        say_cmd.extend(["-o", str(tmp_aiff), text])

        say_proc = subprocess.run(say_cmd, capture_output=True, text=True, check=False)
        if say_proc.returncode != 0 or not tmp_aiff.is_file() or tmp_aiff.stat().st_size == 0:
            raise RuntimeError(
                f"macOS say failed (exit {say_proc.returncode}): {say_proc.stderr.strip()}"
            )

        ff_proc = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-y",
                "-i",
                str(tmp_aiff),
                "-acodec",
                "pcm_s16le",
                "-ar",
                "44100",
                "-ac",
                "1",
                str(out_wav),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if ff_proc.returncode != 0 or not out_wav.is_file() or out_wav.stat().st_size <= 44:
            raise RuntimeError(
                f"ffmpeg conversion of macOS say audio failed: {ff_proc.stderr.strip()}"
            )
    finally:
        tmp_aiff.unlink(missing_ok=True)


async def synthesize_tts(
    text: str,
    media_store: MediaStore,
    voice: str | None = None,
    rate: str = "+0%",
    engine: str = "auto",
) -> dict[str, Any]:
    """Synthesize speech audio into MediaStore using edge-tts or macOS say fallback."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("TTS text must not be empty")

    normalized_engine = (engine or "auto").strip().lower()
    if normalized_engine not in {"auto", "edge-tts", "macos-say"}:
        raise ValueError(f"Unsupported TTS engine '{engine}'")

    ensure_data_dirs()
    word_timings: list[dict[str, Any]] = []
    engine_used: str | None = None
    tmp_output: Path | None = None

    try:
        if normalized_engine in {"auto", "edge-tts"}:
            tmp_mp3 = TMP_DIR / f"tts_{uuid.uuid4().hex}.mp3"
            try:
                word_timings = await _synthesize_edge_tts(cleaned, voice, rate, tmp_mp3)
                tmp_output = tmp_mp3
                engine_used = "edge-tts"
            except Exception as exc:
                tmp_mp3.unlink(missing_ok=True)
                if normalized_engine == "edge-tts":
                    raise RuntimeError(f"edge-tts synthesis failed: {exc}") from exc

        if tmp_output is None:
            tmp_wav = TMP_DIR / f"tts_{uuid.uuid4().hex}.wav"
            await asyncio.to_thread(_synthesize_macos_say_sync, cleaned, voice, rate, tmp_wav)
            tmp_output = tmp_wav
            engine_used = "macos-say"
            word_timings = []

        ext = tmp_output.suffix
        asset = await asyncio.to_thread(
            media_store.import_local_path,
            tmp_output,
            True,
            "ai-tts",
            f"TTS_{engine_used}_{uuid.uuid4().hex[:6]}{ext}",
        )
        return {
            "asset": asset,
            "engineUsed": engine_used,
            "wordTimings": word_timings,
        }
    finally:
        if tmp_output is not None:
            tmp_output.unlink(missing_ok=True)
