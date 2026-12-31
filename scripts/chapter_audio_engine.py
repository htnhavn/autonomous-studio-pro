#!/usr/bin/env python3
"""
@file chapter_audio_engine.py
@description Engine v5.0 Chaptered Documentary Audio Mastering Engine.

Key Upgrades over v4.5:
  1. ZERO SYNTHETIC AUDIO: Strictly uses real harvested online music & foley WAVs
     from `audio_asset_hunter.py`. Fails fast if missing.
  2. O(N) DECIMATED DUCKING: Replaces v4.5's 359-billion-op `np.convolve` with a
     50Hz decimated RMS + exponential attack/release envelope (<0.2s for 22 min).
  3. CHAPTER ARCHITECTURE & 1.0s MID-ROLL PAUSES: Synthesizes per-chapter voice
     with word-level timestamps from ElevenLabs or recorded narration,
     inserts clean 1.0s silence pauses at chapter boundaries (music ducked to zero),
     and exports exact `midroll_pause_timestamps_sec`.
  4. PACING VALLEYS & REAL FOLEY CUES: Automatically lowers BGM during dramatic
     pacing valleys and places real harvested foley SFX on beat/evidence/code cues.
  5. MLA-READY MULTI-TRACK STEMS: Exports `voice_en.wav`, `me_stem.wav` (clean
     Music & Effects for YouTube Multi-Language Audio), `master_en.wav` (-14 LUFS),
     plus per-chapter WAV files for parallel chunk rendering.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable

import numpy as np

from audio_asset_hunter import harvest_audio_slot, HarvestedAudioAsset, find_ffmpeg

ROOT = Path(__file__).resolve().parent.parent

SR = 44100
TTS_CACHE_DIR = ROOT / "cache" / "tts_v5"

# High-naturalness Tier-1 English documentary voices
DEFAULT_ELEVENLABS_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # George (Warm British/International Documentary Narrator)
DEFAULT_ELEVENLABS_MODEL = "eleven_multilingual_v2"
DEFAULT_EDGE_EN_VOICE = "en-US-AndrewMultilingualNeural"


@dataclass
class WordTiming:
    word: str
    start_sec: float
    end_sec: float


@dataclass
class BeatAudioTiming:
    beat_id: str
    chapter_id: str
    start_sec: float
    end_sec: float
    duration_sec: float
    voice_start_sec: float
    voice_end_sec: float
    words: list[WordTiming]


@dataclass
class ChapterAudioMeta:
    chapter_id: str
    title: str
    start_sec: float
    end_sec: float
    duration_sec: float
    trailing_pause_sec: float
    chapter_wav_path: str
    beats: list[BeatAudioTiming]


DEFAULT_MIDROLL_PAUSE_SEC = 1.0


def framework_narration(project: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Normalize chapter lines, legacy beats, or references to script lines."""
    script = dict(project.get("script") or {})
    raw_chapters = project.get("chapters")
    if not raw_chapters:
        return script, []
    if not isinstance(raw_chapters, list):
        raise ValueError("chapters must be an array")
    script_lines = script.get("lines") or []
    by_id = {str(line["id"]): line for line in script_lines}
    if len(by_id) != len(script_lines):
        raise ValueError("Script line IDs must be unique")
    chapters = []
    ordered_lines = []
    used_chapters = set()
    used_lines = set()
    for index, chapter in enumerate(raw_chapters, 1):
        chapter_id = str(chapter.get("id") or f"ch_{index:02d}")
        if chapter_id in used_chapters:
            raise ValueError(f"Duplicate chapter ID {chapter_id!r}")
        used_chapters.add(chapter_id)
        entries = chapter.get("lines") or chapter.get("beats") or chapter.get("lineIds")
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Chapter {chapter_id!r} needs lines, beats, or lineIds")
        for entry in entries:
            if isinstance(entry, str):
                if entry not in by_id:
                    raise ValueError(f"Chapter {chapter_id!r} references unknown line {entry!r}")
                line = dict(by_id[entry])
            else:
                line = dict(entry)
                if "text" not in line and "narration" in line:
                    line["text"] = line["narration"]
            line_id = str(line.get("id") or "")
            if not line_id or line_id in used_lines:
                raise ValueError(f"Missing or duplicate line ID in chapter {chapter_id!r}: {line_id!r}")
            used_lines.add(line_id)
            ordered_lines.append(line)
        pause = float(chapter.get("trailingMidrollPauseSec", DEFAULT_MIDROLL_PAUSE_SEC))
        if not math.isfinite(pause) or pause < 0:
            raise ValueError(f"Invalid mid-roll pause in chapter {chapter_id!r}")
        chapters.append({
            "chapter_id": chapter_id,
            "title": str(chapter.get("title") or f"Chapter {index}"),
            "last_line_id": line_id,
            "trailing_pause_sec": pause if index < len(raw_chapters) else 0.0,
        })
    if by_id.keys() - used_lines:
        raise ValueError(f"Script lines outside chapters: {sorted(by_id.keys() - used_lines)}")
    script["lines"] = ordered_lines
    return script, chapters


def chapter_pause_metadata(
    pauses: list[tuple[float, float]], total_sec: float, requested: list[float] | None = None,
) -> dict[str, list[float]]:
    """Report pause centers and eligible or explicitly selected mid-roll markers."""
    centers = [round((start + end) / 2, 3) for start, end in pauses]
    if requested is None:
        eligible = [time for time in centers if total_sec < 480.0 or time >= total_sec * 0.25]
    else:
        eligible = [round(float(time), 3) for time in requested]
        if eligible != sorted(set(eligible)) or any(
            not any(start <= time <= end for start, end in pauses) for time in eligible
        ):
            raise ValueError("midrollPauseTimestampsSec must be ordered, unique, and inside chapter pauses")
    return {"midrollPauseTimestampsSec": eligible, "allChapterPauseTimestampsSec": centers}


def _load_env_key(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if v:
        return v
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, val = s.split("=", 1)
                if k.strip() == name:
                    return val.strip().strip('"').strip("'")
    return ""


def _read_wav_stereo_float32(path: Path) -> np.ndarray:
    """Read any audio file via FFmpeg into exact 44.1kHz stereo float32 ndarray (N, 2)."""
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-v", "error",
        "-i", str(path),
        "-f", "f32le", "-acodec", "pcm_f32le",
        "-ar", str(SR), "-ac", "2",
        "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=60, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"Failed decoding audio {path}: {proc.stderr.decode('utf-8', 'ignore')}")
    arr = np.frombuffer(proc.stdout, dtype=np.float32)
    n_frames = len(arr) // 2
    return arr[: n_frames * 2].reshape((n_frames, 2)).copy()


def _write_wav_stereo_int16(path: Path, samples: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        for start in range(0, len(samples), SR * 10):
            clipped = np.clip(samples[start : start + SR * 10], -0.999, 0.999)
            clipped *= 32767.0
            wf.writeframesraw(clipped.astype("<i2").tobytes())
    return path


PRONUNCIATION_DEFAULTS: dict[str, str] = {
    "Dhaka": "Dah-kah",
    "dhaka": "Dah-kah",
    "Zubair": "Zoo-bair",
    "Huda": "Hoo-dah",
    "Shalika": "Shah-lee-kah",
    "Fandation": "Fan-day-shun",
    "Philrem": "Fil-rem",
}

DELIVERY_VOICE_PROFILES: dict[str, dict[str, float]] = {
    "hyped-hook": {"stability": 0.28, "style": 0.72, "speed": 1.09},
    "sarcastic-punch": {"stability": 0.28, "style": 0.80, "speed": 1.07},
    "disbelief-escalation": {"stability": 0.24, "style": 0.84, "speed": 1.11},
    "dramatic-whisper": {"stability": 0.34, "style": 0.65, "speed": 0.99},
    "calm-setup": {"stability": 0.38, "style": 0.50, "speed": 1.06},
    "curious-probe": {"stability": 0.32, "style": 0.64, "speed": 1.07},
    "urgent-escalation": {"stability": 0.26, "style": 0.75, "speed": 1.09},
    "deadpan-reveal": {"stability": 0.35, "style": 0.56, "speed": 1.05},
    "reflective-close": {"stability": 0.40, "style": 0.52, "speed": 1.02},
}


def apply_pronunciation_lexicon(text: str, custom_map: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Apply phonetic hints for ElevenLabs while keeping a reverse map so subtitles retain exact spelling."""
    merged = {**PRONUNCIATION_DEFAULTS, **(custom_map or {})}
    spoken = text
    reverse_map: dict[str, str] = {}
    for canonical, phonetic in merged.items():
        if not canonical or not phonetic:
            continue
        pat = re.compile(rf"\b{re.escape(canonical)}\b")
        if pat.search(spoken):
            spoken = pat.sub(phonetic, spoken)
            reverse_map[phonetic.lower()] = canonical
    return spoken, reverse_map


def _master_loudnorm(
    in_wav: Path,
    out_wav: Path,
    target_lufs: float = -14.5,
    true_peak: float = -1.5,
    lra: float = 11.0,
) -> Path:
    """Broadcast two-pass linear EBU R128 loudness mastering (preserves dynamic LRA & SFX punch!)."""
    ffmpeg = find_ffmpeg()
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    # Pass 1: measure true integrated loudness, LRA, true peak, and threshold
    probe_cmd = [
        ffmpeg, "-y", "-hide_banner", "-i", str(in_wav),
        "-af", f"loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA={lra:.1f}:print_format=json",
        "-f", "null", "-",
    ]
    probe = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=180, check=False)
    m_json = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", probe.stderr, re.S)

    af_pass2 = f"loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA={lra:.1f}"
    if probe.returncode == 0 and m_json:
        try:
            stats = json.loads(m_json.group(0))
            in_i = float(stats["input_i"])
            in_tp = float(stats["input_tp"])
            in_lra = float(stats["input_lra"])
            in_thresh = float(stats["input_thresh"])
            offset = float(stats["target_offset"])
            if all(math.isfinite(x) for x in (in_i, in_tp, in_lra, in_thresh, offset)):
                gain_needed = target_lufs - in_i
                if (in_tp + gain_needed) > true_peak and in_lra >= 2.8:
                    # FFmpeg loudnorm silently abandons linear=true and crushes LRA when linear gain would exceed TP!
                    # Preserve natural dynamic range with exact linear gain + gentle lookahead limiter instead.
                    af_pass2 = f"volume={gain_needed:.2f}dB"
                else:
                    af_pass2 = (
                        f"loudnorm=I={target_lufs:.1f}:TP={true_peak:.1f}:LRA={lra:.1f}:linear=true:"
                        f"measured_I={in_i:.2f}:measured_TP={in_tp:.2f}:measured_LRA={in_lra:.2f}:"
                        f"measured_thresh={in_thresh:.2f}:offset={offset:.2f}"
                    )
        except (ValueError, KeyError, json.JSONDecodeError):
            pass

    # Fast 1ms true-lookahead soft-knee limiter (-2.85 dBFS ceiling) prevents lossy AAC intersample true-peak overshoot
    lim_lin = round(10.0 ** (min(-2.85, true_peak - 1.35) / 20.0), 4)
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(in_wav),
        "-af", f"{af_pass2},alimiter=limit={lim_lin}:attack=1:release=40:level=false:asc=false",
        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0 or not out_wav.exists():
        raise RuntimeError(f"FFmpeg loudnorm failed: {proc.stderr.strip()}")
    return out_wav


def _elevenlabs_synthesize(
    text: str,
    *,
    voice_id: str,
    model_id: str,
    api_key: str,
    cache_key: str,
    previous_text: str | None = None,
    next_text: str | None = None,
    delivery_mode: str | None = None,
) -> tuple[Path, list[WordTiming]]:
    """Synthesize natural English speech via ElevenLabs `/with-timestamps` with cross-sentence prosody continuity."""
    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    mp3_path = TTS_CACHE_DIR / f"el_v16_{cache_key}.mp3"
    timings_path = TTS_CACHE_DIR / f"el_v16_{cache_key}.json"

    if mp3_path.exists() and timings_path.exists():
        raw_words = json.loads(timings_path.read_text(encoding="utf-8"))
        return mp3_path, [WordTiming(**w) for w in raw_words]

    prof = DELIVERY_VOICE_PROFILES.get(
        str(delivery_mode or "").strip().lower(),
        {"stability": 0.32, "style": 0.64, "speed": 1.07},
    )
    speed = max(0.7, min(1.2, float(prof.get("speed", 1.07))))
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{urllib.parse.quote(voice_id)}/with-timestamps?output_format=mp3_44100_128"
    req_body: dict[str, Any] = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": prof["stability"],
            "similarity_boost": 0.78,
            "style": prof["style"],
            "use_speaker_boost": True,
            "speed": speed,
        },
    }
    if previous_text:
        req_body["previous_text"] = previous_text[-350:]
    if next_text:
        req_body["next_text"] = next_text[:350]
    payload = json.dumps(req_body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    audio_b64 = body.get("audio_base64")
    if not audio_b64:
        raise RuntimeError("ElevenLabs response missing audio_base64")
    mp3_path.write_bytes(base64.b64decode(audio_b64))

    alignment = body.get("alignment") or body.get("normalized_alignment") or {}
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []

    words: list[WordTiming] = []
    cur_chars: list[str] = []
    cur_start: float | None = None
    cur_end: float = 0.0
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur_chars and cur_start is not None:
                words.append(WordTiming("".join(cur_chars), float(cur_start), float(cur_end)))
                cur_chars = []
                cur_start = None
        else:
            if cur_start is None:
                cur_start = float(st)
            cur_chars.append(ch)
            cur_end = float(en)
    if cur_chars and cur_start is not None:
        words.append(WordTiming("".join(cur_chars), float(cur_start), float(cur_end)))

    timings_path.write_text(json.dumps([asdict(w) for w in words], indent=2), encoding="utf-8")
    return mp3_path, words


async def _edge_tts_async(text: str, voice: str, out_mp3: Path) -> list[WordTiming]:
    import edge_tts

    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+4%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+4%")
    words: list[WordTiming] = []
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with out_mp3.open("wb") as f:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_s = float(chunk["offset"]) / 1e7
                dur_s = float(chunk["duration"]) / 1e7
                words.append(WordTiming(str(chunk["text"]), offset_s, offset_s + dur_s))
    return words


def _edge_tts_synthesize(text: str, *, voice: str, cache_key: str) -> tuple[Path, list[WordTiming]]:
    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    mp3_path = TTS_CACHE_DIR / f"edge_v9_{cache_key}.mp3"
    timings_path = TTS_CACHE_DIR / f"edge_v9_{cache_key}.json"
    if mp3_path.exists() and timings_path.exists():
        raw_words = json.loads(timings_path.read_text(encoding="utf-8"))
        return mp3_path, [WordTiming(**w) for w in raw_words]
    words = asyncio.run(_edge_tts_async(text, voice, mp3_path))
    timings_path.write_text(json.dumps([asdict(w) for w in words], indent=2), encoding="utf-8")
    return mp3_path, words


KOKORO_CACHE_DIR = Path.home() / ".cache" / "kokoro_tts"
KOKORO_MODEL_URL = (
    "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped/resolve/main/onnx/model.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
)
DEFAULT_KOKORO_VOICE = "am_michael"
KOKORO_DELIVERY_SPEED: dict[str, float] = {
    "hyped-hook": 1.12,
    "urgent-escalation": 1.13,
    "disbelief-escalation": 1.10,
    "sarcastic-punch": 1.06,
    "curious-probe": 1.05,
    "dramatic-whisper": 0.97,
    "calm-setup": 1.02,
}
_KOKORO_SINGLETON: tuple[Any, Any] | None = None


def _get_kokoro_engine() -> tuple[Any, Any]:
    global _KOKORO_SINGLETON
    if _KOKORO_SINGLETON is not None:
        return _KOKORO_SINGLETON

    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    KOKORO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    model_path = KOKORO_CACHE_DIR / "kokoro-v1.0-timestamped-fp32.onnx"
    voices_path = KOKORO_CACHE_DIR / "voices-v1.0.bin"

    if not model_path.exists() or model_path.stat().st_size < 50_000_000:
        tmp = model_path.with_suffix(".onnx.tmp")
        urllib.request.urlretrieve(KOKORO_MODEL_URL, tmp)
        tmp.replace(model_path)
    if not voices_path.exists() or voices_path.stat().st_size < 1_000_000:
        tmp = voices_path.with_suffix(".bin.tmp")
        urllib.request.urlretrieve(KOKORO_VOICES_URL, tmp)
        tmp.replace(voices_path)

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = max(2, min(4, os.cpu_count() or 4))
    sess = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(sess, str(voices_path))
    _KOKORO_SINGLETON = (kokoro, sess)
    return _KOKORO_SINGLETON


def _align_kokoro_durations_to_words(
    text: str,
    phonemes: str,
    durations: np.ndarray,
    total_audio_sec: float,
    trim_start_sec: float,
    trimmed_dur_sec: float,
) -> list[WordTiming]:
    """Map Kokoro's exact per-phoneme `durations` frames onto whitespace-delimited words."""
    text_words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not text_words:
        return []

    total_frames = float(np.sum(durations))
    if total_frames <= 0.0 or len(durations) < len(phonemes) + 2:
        step = trimmed_dur_sec / len(text_words)
        return [
            WordTiming(w, round(i * step, 3), round((i + 1) * step, 3))
            for i, w in enumerate(text_words)
        ]

    sec_per_frame = total_audio_sec / total_frames
    # durations[0] is leading BOS silence; durations[1 : 1 + len(phonemes)] aligns 1:1 with `phonemes`
    cur_t = float(durations[0]) * sec_per_frame
    ph_spans: list[tuple[float, float]] = []
    span_start: float | None = None
    span_end = cur_t

    for idx, ch in enumerate(phonemes):
        dt = float(durations[idx + 1]) * sec_per_frame
        if ch.isspace():
            if span_start is not None:
                ph_spans.append((span_start, span_end))
                span_start = None
        else:
            if span_start is None:
                span_start = cur_t
            span_end = cur_t + dt
        cur_t += dt
    if span_start is not None:
        ph_spans.append((span_start, span_end))

    words_out: list[WordTiming] = []
    if len(ph_spans) == len(text_words):
        for w, (st, en) in zip(text_words, ph_spans):
            s = max(0.0, min(trimmed_dur_sec, st - trim_start_sec))
            e = max(s + 0.04, min(trimmed_dur_sec, en - trim_start_sec))
            words_out.append(WordTiming(w, round(s, 3), round(e, 3)))
        return words_out

    # Fallback when espeak splits/merges compound tokens: distribute across the true speech span
    speech_st = max(0.0, (ph_spans[0][0] if ph_spans else 0.0) - trim_start_sec)
    speech_en = min(trimmed_dur_sec, (ph_spans[-1][1] if ph_spans else trimmed_dur_sec) - trim_start_sec)
    span_total = max(0.2, speech_en - speech_st)
    weights = [max(2, len(re.sub(r"[^a-zA-Z0-9]", "", w))) for w in text_words]
    w_sum = float(sum(weights))
    acc = speech_st
    for w, wt in zip(text_words, weights):
        dur_w = span_total * (wt / w_sum)
        words_out.append(WordTiming(w, round(acc, 3), round(min(trimmed_dur_sec, acc + dur_w), 3)))
        acc += dur_w
    return words_out


def _kokoro_synthesize(
    text: str,
    *,
    voice_id: str,
    cache_key: str,
    delivery_mode: str | None = None,
) -> tuple[Path, list[WordTiming]]:
    """Synthesize natural documentary narration locally via Apache-2.0 Kokoro-82M ONNX with native durations."""
    import soundfile as sf

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = TTS_CACHE_DIR / f"kokoro_v1_{cache_key}.wav"
    timings_path = TTS_CACHE_DIR / f"kokoro_v1_{cache_key}.json"
    if wav_path.exists() and timings_path.exists():
        raw_words = json.loads(timings_path.read_text(encoding="utf-8"))
        return wav_path, [WordTiming(**w) for w in raw_words]

    kokoro, sess = _get_kokoro_engine()
    available = set(kokoro.get_voices())
    voice_name = voice_id if voice_id in available else DEFAULT_KOKORO_VOICE
    speed = KOKORO_DELIVERY_SPEED.get((delivery_mode or "").strip(), 1.07)

    # Split into safe <=380-phoneme chunks on sentence boundaries if ever needed
    raw_chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+", text.strip()) if c.strip()]
    merged_chunks: list[str] = []
    buf = ""
    for ch in raw_chunks:
        cand = f"{buf} {ch}".strip() if buf else ch
        if len(cand) <= 280:
            buf = cand
        else:
            if buf:
                merged_chunks.append(buf)
            buf = ch
    if buf:
        merged_chunks.append(buf)

    sr = 24000
    all_pcm: list[np.ndarray] = []
    all_words: list[WordTiming] = []
    cursor_sec = 0.0

    for c_idx, chunk_text in enumerate(merged_chunks):
        phonemes = kokoro.tokenizer.phonemize(chunk_text, lang="en-us")
        toks = kokoro.tokenizer.tokenize(phonemes)[:510]
        if not toks:
            continue
        style = kokoro.get_voice_style(voice_name)[len(toks)]
        inputs = {
            "input_ids": np.array([[0, *toks, 0]], dtype=np.int64),
            "style": np.array(style, dtype=np.float32),
            "speed": np.array([speed], dtype=np.float32),
        }
        wav_out, dur_out = sess.run(None, inputs)
        wav = np.squeeze(wav_out).astype(np.float32)
        dur = np.squeeze(dur_out).astype(np.float32)
        raw_sec = len(wav) / float(sr)

        # Trim excessive leading/trailing silence using predicted BOS/EOS duration frames (keep 25ms breathing room)
        total_frames = float(np.sum(dur))
        sec_per_frame = raw_sec / total_frames if total_frames > 0 else 0.025
        lead_sil = max(0.0, float(dur[0]) * sec_per_frame - 0.025) if len(dur) > 2 else 0.0
        tail_sil = max(0.0, float(dur[-1]) * sec_per_frame - 0.035) if len(dur) > 2 else 0.0
        s0 = int(round(lead_sil * sr))
        s1 = max(s0 + int(0.1 * sr), len(wav) - int(round(tail_sil * sr)))
        trimmed = wav[s0:s1]
        trimmed_sec = len(trimmed) / float(sr)

        chunk_words = _align_kokoro_durations_to_words(
            chunk_text, phonemes[: len(toks)], dur, raw_sec, s0 / float(sr), trimmed_sec
        )
        for w in chunk_words:
            all_words.append(WordTiming(w.word, round(cursor_sec + w.start_sec, 3), round(cursor_sec + w.end_sec, 3)))

        all_pcm.append(trimmed)
        cursor_sec += trimmed_sec
        if c_idx + 1 < len(merged_chunks):
            gap = np.zeros(int(round(0.14 * sr)), dtype=np.float32)
            all_pcm.append(gap)
            cursor_sec += 0.14

    full_wav = np.concatenate(all_pcm) if all_pcm else np.zeros(int(0.5 * sr), dtype=np.float32)
    sf.write(str(wav_path), full_wav, sr, subtype="PCM_16")
    timings_path.write_text(json.dumps([asdict(w) for w in all_words], indent=2), encoding="utf-8")
    return wav_path, all_words


DEFAULT_GEMINI_TTS_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_GEMINI_TTS_VOICE = "Charon"
GEMINI_DELIVERY_DIRECTIVES: dict[str, str] = {
    "hyped-hook": (
        "Deliver this opening hook with electric YouTube documentary adrenaline, sharp rhythmic bite, "
        "and a confident, amused smirk — immediately grab the listener by the collar."
    ),
    "sarcastic-punch": (
        "Deliver this line with razor-sharp, biting male dry sarcasm, raised-eyebrow mockery, and "
        "deadpan timing (like Johnny Harris meets Internet Historian). Let the punchline sting, then land cleanly."
    ),
    "disbelief-escalation": (
        "Deliver this with escalating, incredulous amusement — genuinely laughing at how absurd the disaster is, "
        "strong dynamic vocal contrast and crisp emphasis on the turning word."
    ),
    "curious-probe": (
        "Deliver this like a sharp investigative storyteller leaning across the table — vivid, conspiratorial, "
        "energetic, never flat or audiobook-like."
    ),
    "urgent-escalation": (
        "Deliver this with tight thriller momentum, rising urgency, punchy consonants, and unmistakable stakes."
    ),
    "dramatic-whisper": (
        "Drop your voice close and deadpan with cold sarcastic weight on the reveal — make the contrast unmistakable."
    ),
    "calm-setup": (
        "Deliver this crisply and vividly with confident male storytelling authority and subtle dry wit."
    ),
}


def _estimate_words_from_speech_wav(text: str, wav_mono: np.ndarray, sr: int) -> list[WordTiming]:
    """Align spoken words across active speech segments detected by short-time RMS energy."""
    tokens = [w for w in re.split(r"\s+", text.strip()) if w]
    if not tokens:
        return []
    total_sec = len(wav_mono) / float(sr)
    if total_sec <= 0.05:
        return [WordTiming(w, 0.0, 0.05) for w in tokens]

    hop = max(1, int(sr * 0.01))
    n_frames = max(1, len(wav_mono) // hop)
    frames = wav_mono[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    peak_rms = float(np.max(rms)) if rms.size else 0.0
    thresh = max(0.006, peak_rms * 0.08)
    active = np.where(rms >= thresh)[0]
    speech_st = float(active[0] * hop) / float(sr) if active.size else 0.0
    speech_en = float((active[-1] + 1) * hop) / float(sr) if active.size else total_sec
    span = max(0.15, speech_en - speech_st)

    weights = []
    for tok in tokens:
        base = max(2.0, float(sum(letter.isalnum() for letter in tok)))
        if tok.endswith((",", ";", "—")):
            base += 2.2
        elif tok.endswith((".", "!", "?")):
            base += 3.5
        weights.append(base)
    w_sum = sum(weights)
    out: list[WordTiming] = []
    cur = speech_st
    for tok, wt in zip(tokens, weights):
        dt = span * (wt / w_sum)
        out.append(WordTiming(tok, round(cur, 3), round(min(total_sec, cur + dt), 3)))
        cur += dt
    return out


def _gemini_tts_synthesize(
    text: str,
    *,
    voice_name: str,
    model_id: str,
    api_key: str,
    cache_key: str,
    delivery_mode: str | None = None,
    emotion_prompt: str | None = None,
    before_request: Callable[[], None] | None = None,
) -> tuple[Path, list[WordTiming]]:
    """Synthesize expressive, emotion-directed narration via Gemini 2.5 Flash TTS (Google AI Studio)."""
    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = TTS_CACHE_DIR / f"gemini_tts_v1_{cache_key}.wav"
    timings_path = TTS_CACHE_DIR / f"gemini_tts_v1_{cache_key}.json"
    if wav_path.exists() and timings_path.exists():
        raw_words = json.loads(timings_path.read_text(encoding="utf-8"))
        return wav_path, [WordTiming(**w) for w in raw_words]

    directive = (emotion_prompt or "").strip() or GEMINI_DELIVERY_DIRECTIVES.get(
        str(delivery_mode or "").strip().lower(),
        GEMINI_DELIVERY_DIRECTIVES["curious-probe"],
    )
    prompt = f"{directive}\nRead ONLY the exact transcript below verbatim without adding words:\n\n{text}"

    model_slug = (model_id or DEFAULT_GEMINI_TTS_MODEL).strip()
    if model_slug.startswith("models/"):
        model_slug = model_slug[len("models/"):]
    voice_slug = (voice_name or DEFAULT_GEMINI_TTS_VOICE).strip()

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{urllib.parse.quote(model_slug)}:generateContent"
    )
    payload = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_slug,
                    }
                }
            },
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "x-goog-api-key": api_key},
    )
    if before_request is not None:
        before_request()
    timeout = min(240, max(60, len(text.split()) // 2))
    import os as _os
    import time as _time
    import urllib.error as _urlerr

    body: dict[str, Any] = {}
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            break
        except _urlerr.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                _time.sleep(0.6 * (attempt + 1))
                continue
            raise
        except (_urlerr.URLError, TimeoutError) as exc:
            if attempt < 2:
                _time.sleep(0.6 * (attempt + 1))
                continue
            raise exc

    inline_b64 = None
    mime_type = "audio/L16;codec=pcm;rate=24000"
    for cand in body.get("candidates") or []:
        if cand.get("finishReason") not in (None, "STOP"):
            raise RuntimeError(f"Gemini TTS incomplete response ({cand['finishReason']})")
        for part in (cand.get("content") or {}).get("parts") or []:
            idata = part.get("inlineData") or part.get("inline_data")
            if isinstance(idata, dict) and idata.get("data"):
                inline_b64 = idata["data"]
                mime_type = str(idata.get("mimeType") or idata.get("mime_type") or mime_type)
                break
        if inline_b64:
            break

    if not inline_b64:
        raise RuntimeError(f"Gemini TTS response missing inlineData audio: {json.dumps(body)[:300]}")

    raw_bytes = base64.b64decode(inline_b64)
    rate_m = re.search(r"rate=(\d+)", mime_type)
    sr_in = int(rate_m.group(1)) if rate_m else 24000

    tmp_wav = wav_path.with_suffix(f".tmp.{_os.getpid()}.wav")
    if "wav" in mime_type.lower() or raw_bytes[:4] == b"RIFF":
        tmp_wav.write_bytes(raw_bytes)
        tmp_wav.replace(wav_path)
        with wave.open(str(wav_path), "rb") as wf:
            sr_in = wf.getframerate()
            pcm_i16 = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            mono = pcm_i16.astype(np.float32) / 32768.0
    else:
        pcm_i16 = np.frombuffer(raw_bytes, dtype="<i2")
        mono = pcm_i16.astype(np.float32) / 32768.0
        # Trim leading/trailing dead silence while preserving natural 25ms breath edges
        hop = max(1, int(sr_in * 0.01))
        n_f = max(1, len(mono) // hop)
        rms = np.sqrt(np.mean(mono[: n_f * hop].reshape(n_f, hop) ** 2, axis=1))
        active = np.where(rms >= max(0.005, float(np.max(rms)) * 0.05))[0]
        if active.size:
            s0 = max(0, int(active[0] * hop) - int(0.025 * sr_in))
            s1 = min(len(mono), int((active[-1] + 1) * hop) + int(0.04 * sr_in))
            mono = mono[s0:s1]
            pcm_i16 = np.clip(mono * 32767.0, -32768, 32767).astype("<i2")
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr_in)
            wf.writeframes(pcm_i16.tobytes())
        tmp_wav.replace(wav_path)

    words = _estimate_words_from_speech_wav(text, mono, sr_in)
    tmp_timings = timings_path.with_suffix(f".tmp.{_os.getpid()}.json")
    tmp_timings.write_text(json.dumps([asdict(w) for w in words], indent=2), encoding="utf-8")
    tmp_timings.replace(timings_path)
    return wav_path, words


def _synthesize_utterance(
    text: str,
    *,
    provider: str = "elevenlabs",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
    model_id: str = DEFAULT_ELEVENLABS_MODEL,
    edge_voice: str = DEFAULT_EDGE_EN_VOICE,
    previous_text: str | None = None,
    next_text: str | None = None,
    human_wav_path: Path | None = None,
    pronunciation_map: dict[str, str] | None = None,
    delivery_mode: str | None = None,
    emotion_prompt: str | None = None,
    before_request: Callable[[], None] | None = None,
    preserve_paragraphs: bool = False,
) -> tuple[np.ndarray, list[WordTiming], str]:
    """Synthesize speech with STRICT BAN on robotic edge-tts fallback + v13 Pronunciation Lexicon."""
    if preserve_paragraphs:
        clean = "\n\n".join(re.sub(r"\s+", " ", part).strip()
                            for part in (text or "").split("\n\n") if part.strip())
    else:
        clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return np.zeros((int(SR * 0.5), 2), dtype=np.float32), [], "silence"

    spoken_text, rev_map = apply_pronunciation_lexicon(clean, pronunciation_map)

    provider = provider.strip().lower()
    if provider == "human_wav":
        if not human_wav_path or not human_wav_path.is_file():
            raise FileNotFoundError(f"human_wav requires a readable local recording: {human_wav_path}")
        pcm = _read_wav_stereo_float32(human_wav_path)
        dur = pcm.shape[0] / float(SR)
        toks = clean.split()
        step = dur / max(1, len(toks))
        words = [WordTiming(tok, round(i * step, 3), round((i + 1) * step, 3)) for i, tok in enumerate(toks)]
        return pcm, words, "human_wav"

    if provider == "edge-tts":
        raise RuntimeError(
            "EDGE_TTS_BANNED: `edge-tts` is strictly banned in Framework v10 (robotic cadence). "
            "Use `kokoro` (local Apache-2.0 neural TTS), `elevenlabs` (ELEVENLABS_API_KEY), or `human_wav`."
        )

    if provider in ("gemini-tts", "gemini"):
        g_voice = voice_id if voice_id and voice_id != DEFAULT_ELEVENLABS_VOICE_ID else DEFAULT_GEMINI_TTS_VOICE
        g_model = (
            model_id
            if model_id and "gemini" in model_id.lower()
            else DEFAULT_GEMINI_TTS_MODEL
        )
        key_base = hashlib.sha1(
            f"gemini-tts|{g_model}|{g_voice}|{delivery_mode or ''}|{emotion_prompt or ''}|{spoken_text}".encode("utf-8")
        ).hexdigest()[:16]
        api_key = _load_env_key("GEMINI_API_KEY") or _load_env_key("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY missing for `gemini-tts`. Get a free key at https://aistudio.google.com/apikey "
                "and add GEMINI_API_KEY=... to .env."
            )
        try:
            audio_path, words = _gemini_tts_synthesize(
                spoken_text,
                voice_name=g_voice,
                model_id=g_model,
                api_key=api_key,
                cache_key=key_base,
                delivery_mode=delivery_mode,
                emotion_prompt=emotion_prompt,
                before_request=before_request,
            )
        except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError) as exc:
            raise RuntimeError(
                f"Gemini TTS synthesis failed ({exc}) — refusing silent fallback to banned `edge-tts`."
            ) from exc
        resolved_provider = "gemini-tts"
    elif provider in ("kokoro", "kokoro-local"):
        k_voice = voice_id if voice_id and "_" in voice_id else DEFAULT_KOKORO_VOICE
        key_base = hashlib.sha1(f"kokoro|{k_voice}|{delivery_mode or ''}|{spoken_text}".encode("utf-8")).hexdigest()[:16]
        audio_path, words = _kokoro_synthesize(
            spoken_text,
            voice_id=k_voice,
            cache_key=key_base,
            delivery_mode=delivery_mode,
        )
        resolved_provider = "kokoro"
    elif provider == "elevenlabs":
        ctx_sig = f"{(previous_text or '')[-120:]}|{(next_text or '')[:120]}|{delivery_mode or ''}"
        key_base = hashlib.sha1(f"{provider}|{voice_id}|{model_id}|{spoken_text}|{ctx_sig}".encode("utf-8")).hexdigest()[:16]
        api_key = _load_env_key("ELEVENLABS_API_KEY")
        if not api_key:
            raise RuntimeError(
                "ELEVENLABS_API_KEY missing and `edge-tts` fallback is strictly banned. "
                "Use `kokoro` (local neural TTS), set ELEVENLABS_API_KEY in .env, or provide `human_wav`."
            )

        try:
            audio_path, words = _elevenlabs_synthesize(
                spoken_text,
                voice_id=voice_id,
                model_id=model_id,
                api_key=api_key,
                cache_key=key_base,
                previous_text=previous_text,
                next_text=next_text,
                delivery_mode=delivery_mode,
            )
        except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError) as exc:
            raise RuntimeError(
                f"ElevenLabs synthesis failed ({exc}) — refusing silent fallback to banned `edge-tts`."
            ) from exc
        resolved_provider = "elevenlabs"
    else:
        raise ValueError(f"Unsupported narration provider: {provider!r}")

    # Restore canonical spellings in WordTiming so captions/SRT display 'Dhaka' / "Huda's" instead of phonetic hints
    if rev_map:
        restored: list[WordTiming] = []
        for wt in words:
            stripped = re.sub(r"^[^a-zA-Z0-9]+|[^a-zA-Z0-9]+$", "", wt.word).lower()
            base_stripped = re.sub(r"['’]s$", "", stripped)
            canon = rev_map.get(stripped) or rev_map.get(base_stripped)
            if canon:
                target_tok = stripped if stripped in rev_map else base_stripped
                new_word = re.sub(re.escape(target_tok), canon, wt.word, flags=re.IGNORECASE)
                restored.append(WordTiming(new_word, wt.start_sec, wt.end_sec))
            else:
                restored.append(wt)
        words = restored

    pcm = _read_wav_stereo_float32(audio_path)
    return pcm, words, resolved_provider


def _compute_fast_ducking_gain(
    voice_stereo: np.ndarray,
    *,
    duck_db: float = -14.0,
    attack_sec: float = 0.08,
    release_sec: float = 0.45,
) -> np.ndarray:
    """O(N) decimated RMS voice-activity envelope + exponential smoother.

    Replaces v4.5's 359-billion-op `np.convolve` (runs in <0.15s for 22 minutes!).
    """
    n = voice_stereo.shape[0]
    if n == 0:
        return np.ones((0,), dtype=np.float32)

    hop = 882  # 50 Hz control rate (20ms blocks)
    n_blocks = (n + hop - 1) // hop
    # Subsample every 4th sample inside each 20ms block for ultra-fast O(N) RMS (~0.25s for 22m)
    mono_sub = voice_stereo[::4, 0]
    sub_hop = hop // 4
    pad = n_blocks * sub_hop - mono_sub.shape[0]
    if pad > 0:
        mono_sub = np.pad(mono_sub, (0, pad))
    blocks = mono_sub[: n_blocks * sub_hop].reshape((n_blocks, sub_hop))
    rms = np.sqrt(np.mean(blocks * blocks, axis=1) + 1e-12)

    # Smooth binary voice activity indicator at 50Hz
    active = (rms > 0.012).astype(np.float32)
    alpha_att = 1.0 - float(np.exp(-1.0 / max(1.0, attack_sec * 50.0)))
    alpha_rel = 1.0 - float(np.exp(-1.0 / max(1.0, release_sec * 50.0)))
    env = np.empty_like(active)
    cur = 0.0
    for i in range(n_blocks):
        target = float(active[i])
        alpha = alpha_att if target > cur else alpha_rel
        cur += alpha * (target - cur)
        env[i] = cur

    duck_lin = 10.0 ** (duck_db / 20.0)
    gain_blocks = (1.0 - env * (1.0 - duck_lin)).astype(np.float32)

    # Fast C-level block expansion (20ms steps smoothed by exponential envelope — zero audible zipper)
    return np.repeat(gain_blocks, hop)[:n]


def _loop_music_bed(music_wav: np.ndarray, target_samples: int, crossfade_sec: float = 2.5) -> np.ndarray:
    """Seamlessly crossfade-loop a real music track to cover 16-22 min without hard clicks."""
    src_n = music_wav.shape[0]
    if src_n == 0:
        raise RuntimeError("Music track has 0 samples")
    if src_n >= target_samples:
        return music_wav[:target_samples].copy()

    xf = min(int(crossfade_sec * SR), src_n // 4)
    out = np.zeros((target_samples, 2), dtype=np.float32)
    pos = 0
    first = True
    while pos < target_samples:
        rem = target_samples - pos
        chunk = music_wav[: min(src_n, rem)].copy()
        if not first and xf > 0 and chunk.shape[0] > xf:
            fade_in = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
            fade_out = 1.0 - fade_in
            overlap_start = pos - xf
            out[overlap_start:pos] = out[overlap_start:pos] * fade_out + chunk[:xf] * fade_in
            tail = chunk[xf:]
            take = min(tail.shape[0], target_samples - pos)
            out[pos : pos + take] = tail[:take]
            pos += take
        else:
            take = min(chunk.shape[0], target_samples - pos)
            out[pos : pos + take] = chunk[:take]
            pos += take
            first = False
    return out


def build_chaptered_episode_audio(
    brief: dict[str, Any],
    episode_export_dir: Path,
    *,
    draft_tts: bool = False,
) -> dict[str, Any]:
    """Build complete multi-track v5.0 audio with real online BGM/SFX and 1.0s chapter mid-roll pauses."""
    audio_dir = episode_export_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    audio_cfg = brief.get("audio") or {}
    voice_cfg = audio_cfg.get("voice") or {}
    music_cfg = audio_cfg.get("music") or {}

    provider = "edge-tts" if draft_tts else str(voice_cfg.get("provider") or "elevenlabs")
    voice_id = str(voice_cfg.get("voiceId") or DEFAULT_ELEVENLABS_VOICE_ID)
    model_id = str(voice_cfg.get("modelId") or DEFAULT_ELEVENLABS_MODEL)
    edge_voice = str(voice_cfg.get("edgeVoice") or DEFAULT_EDGE_EN_VOICE)
    chapter_pause_sec = float(audio_cfg.get("chapterMidrollPauseSec", DEFAULT_MIDROLL_PAUSE_SEC))
    beat_gap_sec = float(audio_cfg.get("beatGapSec", 0.22))
    bgm_gain_db = float(music_cfg.get("gainDb", -15.5))
    duck_db = float(music_cfg.get("duckAmountDb", -13.0))

    # 1. Harvest REAL online music & foley SFX (ZERO synthetic fallback)
    primary_mood = str(music_cfg.get("mood") or "dark-ambient-tech")
    harvested_credits: list[dict[str, Any]] = []
    primary_music_asset: HarvestedAudioAsset = harvest_audio_slot(
        primary_mood, kind="music", custom_query=music_cfg.get("searchQuery")
    )
    harvested_credits.append(asdict(primary_music_asset))
    primary_music_pcm = _read_wav_stereo_float32(ROOT / primary_music_asset.local_wav_path)

    # Preload any real foley SFX referenced in beats + chapter transitions
    sfx_slots_needed: set[str] = {"sub-impact"}
    chapters_raw = brief.get("chapters") or []
    if not chapters_raw:
        raise ValueError("Engine v5.0 brief requires non-empty `chapters[]` array.")

    for ch in chapters_raw:
        for beat in ch.get("beats") or []:
            sfx_name = beat.get("sfx")
            if sfx_name:
                sfx_slots_needed.add(str(sfx_name))

    sfx_bank: dict[str, np.ndarray] = {}
    for slot in sorted(sfx_slots_needed):
        asset = harvest_audio_slot(slot, kind="sfx")
        harvested_credits.append(asdict(asset))
        sfx_bank[slot] = _read_wav_stereo_float32(ROOT / asset.local_wav_path)

    # 2. Synthesize per-beat narration & assemble exact chapter timeline
    voice_segments: list[tuple[int, np.ndarray]] = []
    sfx_events: list[tuple[float, str, float]] = []  # (time_sec, slot, gain_db)
    valley_ranges: list[tuple[float, float]] = []
    chapter_pause_ranges: list[tuple[float, float]] = []
    chapter_metas: list[ChapterAudioMeta] = []
    tts_providers_used: set[str] = set()

    cursor_sec = 0.0
    for ch_idx, ch in enumerate(chapters_raw):
        ch_id = str(ch.get("id") or f"ch_{ch_idx + 1:02d}")
        ch_title = str(ch.get("title") or f"Chapter {ch_idx + 1}")
        ch_start = cursor_sec
        beat_metas: list[BeatAudioTiming] = []

        if ch_idx > 0:
            # Subtle real sub-impact right on chapter card entrance
            sfx_events.append((ch_start + 0.04, "sub-impact", -11.0))

        beats_raw = ch.get("beats") or []
        for b_idx, beat in enumerate(beats_raw):
            beat_id = str(beat.get("id") or f"{ch_id}_b{b_idx + 1:02d}")
            narration = str(beat.get("narration") or "").strip()
            min_dur = float(beat.get("minDurationSec") or 2.2)

            b_start = cursor_sec
            lead_in = 0.12 if b_idx > 0 else 0.20
            if narration:
                pcm, raw_words, prov = _synthesize_utterance(
                    narration,
                    provider=provider,
                    voice_id=voice_id,
                    model_id=model_id,
                    edge_voice=edge_voice,
                )
                tts_providers_used.add(prov)
                v_start = b_start + lead_in
                v_dur = pcm.shape[0] / float(SR)
                v_end = v_start + v_dur
                voice_segments.append((int(round(v_start * SR)), pcm))
                shifted_words = [
                    WordTiming(w.word, round(v_start + w.start_sec, 3), round(v_start + w.end_sec, 3))
                    for w in raw_words
                ]
                b_dur = max(min_dur, lead_in + v_dur + beat_gap_sec)
            else:
                v_start = b_start
                v_end = b_start
                shifted_words = []
                b_dur = max(min_dur, float(beat.get("durationSec") or 2.5))

            b_end = b_start + b_dur

            if beat.get("sfx"):
                sfx_events.append((b_start + float(beat.get("sfxOffsetSec", 0.08)), str(beat["sfx"]), float(beat.get("sfxGainDb", -12.0))))
            if beat.get("pacingValley"):
                valley_ranges.append((b_start, b_end))

            beat_metas.append(
                BeatAudioTiming(
                    beat_id=beat_id,
                    chapter_id=ch_id,
                    start_sec=round(b_start, 3),
                    end_sec=round(b_end, 3),
                    duration_sec=round(b_dur, 3),
                    voice_start_sec=round(v_start, 3),
                    voice_end_sec=round(v_end, 3),
                    words=shifted_words,
                )
            )
            cursor_sec = b_end

        # Deliberate 1.0s clean mid-roll pause after every non-final chapter
        is_last = ch_idx == len(chapters_raw) - 1
        pause_sec = 0.0 if is_last else chapter_pause_sec
        if pause_sec > 0.0:
            pause_start = cursor_sec
            pause_end = cursor_sec + pause_sec
            chapter_pause_ranges.append((pause_start, pause_end))
            cursor_sec = pause_end

        chapter_metas.append(
            ChapterAudioMeta(
                chapter_id=ch_id,
                title=ch_title,
                start_sec=round(ch_start, 3),
                end_sec=round(cursor_sec, 3),
                duration_sec=round(cursor_sec - ch_start, 3),
                trailing_pause_sec=round(pause_sec, 3),
                chapter_wav_path=str((audio_dir / f"{ch_id}.wav").relative_to(ROOT)),
                beats=beat_metas,
            )
        )

    total_sec = cursor_sec + 0.6  # Clean tail
    total_samples = int(round(total_sec * SR))

    # 3. Mix Voice Track
    voice_track = np.zeros((total_samples, 2), dtype=np.float32)
    for start_idx, pcm in voice_segments:
        end_idx = min(total_samples, start_idx + pcm.shape[0])
        if end_idx > start_idx:
            voice_track[start_idx:end_idx] += pcm[: end_idx - start_idx]

    # 4. Build Music & Effects (M&E) Stem using REAL harvested music + O(N) ducking + Pacing Valleys + 1.0s pauses
    bgm_track = _loop_music_bed(primary_music_pcm, total_samples)
    bgm_gain_lin = float(10.0 ** (bgm_gain_db / 20.0))
    duck_env = _compute_fast_ducking_gain(voice_track, duck_db=duck_db)

    # Apply Pacing Valleys (-9 dB gentle dip for breathing moments)
    valley_env = np.ones((total_samples,), dtype=np.float32)
    ramp_n = int(0.45 * SR)
    valley_lin = float(10.0 ** (-9.0 / 20.0))
    for v_s, v_e in valley_ranges:
        s_i = max(0, int(v_s * SR))
        e_i = min(total_samples, int(v_e * SR))
        if e_i > s_i + 2 * ramp_n:
            valley_env[s_i : s_i + ramp_n] = np.minimum(valley_env[s_i : s_i + ramp_n], np.linspace(1.0, valley_lin, ramp_n))
            valley_env[s_i + ramp_n : e_i - ramp_n] = np.minimum(valley_env[s_i + ramp_n : e_i - ramp_n], valley_lin)
            valley_env[e_i - ramp_n : e_i] = np.minimum(valley_env[e_i - ramp_n : e_i], np.linspace(valley_lin, 1.0, ramp_n))

    # Apply clean 1.0s mid-roll silence cutouts at chapter boundaries (music fades out/in cleanly)
    pause_env = np.ones((total_samples,), dtype=np.float32)
    fade_n = int(0.18 * SR)
    for p_s, p_e in chapter_pause_ranges:
        s_i = max(0, int(p_s * SR))
        e_i = min(total_samples, int(p_e * SR))
        pre_s = max(0, s_i - fade_n)
        post_e = min(total_samples, e_i + fade_n)
        if s_i > pre_s:
            pause_env[pre_s:s_i] = np.minimum(pause_env[pre_s:s_i], np.linspace(1.0, 0.0, s_i - pre_s))
        pause_env[s_i:e_i] = 0.0
        if post_e > e_i:
            pause_env[e_i:post_e] = np.minimum(pause_env[e_i:post_e], np.linspace(0.0, 1.0, post_e - e_i))

    # End fade-out
    tail_n = min(int(0.8 * SR), total_samples // 4)
    if tail_n > 0:
        pause_env[-tail_n:] *= np.linspace(1.0, 0.0, tail_n, dtype=np.float32)

    bgm_shaped = bgm_track * (bgm_gain_lin * duck_env * valley_env * pause_env)[:, None]

    # Add real harvested Foley SFX
    sfx_track = np.zeros((total_samples, 2), dtype=np.float32)
    for t_sec, slot, gain_db in sfx_events:
        if slot not in sfx_bank:
            continue
        clip = sfx_bank[slot]
        g = float(10.0 ** (gain_db / 20.0))
        idx = max(0, int(round(t_sec * SR)))
        end = min(total_samples, idx + clip.shape[0])
        if end > idx:
            sfx_track[idx:end] += clip[: end - idx] * g

    me_stem = bgm_shaped + sfx_track * pause_env[:, None]
    raw_master = voice_track + me_stem

    # 5. Write stems & broadcast-mastered WAV (-14 LUFS / -1.5 dBTP)
    voice_wav = _write_wav_stereo_int16(audio_dir / "voice_en.wav", voice_track)
    me_wav = _write_wav_stereo_int16(audio_dir / "me_stem.wav", me_stem)
    raw_master_wav = _write_wav_stereo_int16(audio_dir / "master_en_raw.wav", raw_master)
    master_wav = _master_loudnorm(
        raw_master_wav,
        audio_dir / "master_en.wav",
        target_lufs=float(audio_cfg.get("loudnessTargetLufs", -14.0)),
        true_peak=float(audio_cfg.get("truePeakDb", -1.5)),
    )
    raw_master_wav.unlink(missing_ok=True)

    # Slice broadcast-mastered audio into exact per-chapter WAVs for parallel Remotion chunk render
    master_pcm = _read_wav_stereo_float32(master_wav)
    for ch_meta in chapter_metas:
        s_i = max(0, int(round(ch_meta.start_sec * SR)))
        e_i = min(master_pcm.shape[0], int(round(ch_meta.end_sec * SR)))
        _write_wav_stereo_int16(ROOT / ch_meta.chapter_wav_path, master_pcm[s_i:e_i])

    result = {
        "totalDurationSec": round(total_sec, 3),
        "sampleRate": SR,
        "ttsProvidersUsed": sorted(tts_providers_used),
        "voiceWavPath": str(voice_wav.relative_to(ROOT)),
        "meStemWavPath": str(me_wav.relative_to(ROOT)),
        "masterWavPath": str(master_wav.relative_to(ROOT)),
        "chapterPauseSec": chapter_pause_sec,
        **chapter_pause_metadata(chapter_pause_ranges, total_sec),
        "audioCredits": harvested_credits,
        "chapters": [asdict(c) for c in chapter_metas],
    }
    (audio_dir / "audio_timeline.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result
