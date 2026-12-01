"""Script-to-timeline planner using real TTS timings and Wikimedia B-Roll."""

from __future__ import annotations

import re
import uuid
from typing import Any

from ai.broll import import_broll_url, search_broll
from ai.tts import synthesize_tts
from storage.media_store import MediaStore

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n+")
_WORD_QUERY_RE = re.compile(r"[A-Za-z0-9À-ỹ]{3,}")


def _split_sentences(script: str) -> list[str]:
    raw_parts = _SENTENCE_SPLIT_RE.split((script or "").strip())
    sentences = [part.strip() for part in raw_parts if part and part.strip()]
    if not sentences and (script or "").strip():
        sentences = [script.strip()]
    return sentences


def _extract_scene_query(sentence: str) -> str:
    words = _WORD_QUERY_RE.findall(sentence)
    if not words:
        return "cinematic technology landscape"
    return " ".join(words[:5])


def _build_captions_from_word_timings(word_timings: list[dict[str, Any]], group_size: int = 5) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    for idx in range(0, len(word_timings), group_size):
        chunk = word_timings[idx : idx + group_size]
        if not chunk:
            continue
        start_time = round(float(chunk[0]["start"]), 4)
        end_time = round(max(float(chunk[-1]["end"]), start_time + 0.1), 4)
        cues.append(
            {
                "id": f"cap_{uuid.uuid4().hex[:8]}",
                "text": " ".join(str(item["word"]) for item in chunk),
                "startTime": start_time,
                "endTime": end_time,
            }
        )
    return cues


def _build_captions_from_sentences(sentences: list[str], total_duration: float) -> list[dict[str, Any]]:
    if not sentences or total_duration <= 0.0:
        return []
    weights = [max(1, len(s)) for s in sentences]
    total_chars = sum(weights)
    cues: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, sentence in enumerate(sentences):
        if idx == len(sentences) - 1:
            end_time = total_duration
        else:
            seg_dur = total_duration * (weights[idx] / total_chars)
            end_time = min(total_duration, cursor + seg_dur)
        cues.append(
            {
                "id": f"cap_{uuid.uuid4().hex[:8]}",
                "text": sentence,
                "startTime": round(cursor, 4),
                "endTime": round(max(cursor + 0.05, end_time), 4),
            }
        )
        cursor = end_time
    return cues


async def build_script_to_timeline(
    script: str,
    media_store: MediaStore,
    voice: str | None = None,
    include_broll: bool = True,
) -> dict[str, Any]:
    """Convert a narration script into real TTS audio, optional B-Roll assets, captions, and TimelineCommands."""
    cleaned_script = (script or "").strip()
    if not cleaned_script:
        raise ValueError("Script must not be empty")

    sentences = _split_sentences(cleaned_script)
    tts_result = await synthesize_tts(cleaned_script, media_store, voice=voice)
    tts_asset = tts_result["asset"]
    word_timings = tts_result.get("wordTimings") or []
    duration = float(tts_asset.get("duration") or 0.0)
    if duration <= 0.0:
        duration = max(1.0, round(len(cleaned_script.split()) * 0.4, 4))

    if word_timings:
        caption_cues = _build_captions_from_word_timings(word_timings, group_size=5)
        timing_source = "tts-word-boundaries"
    else:
        caption_cues = _build_captions_from_sentences(sentences, duration)
        timing_source = "sentence-duration"

    assets: list[dict[str, Any]] = [tts_asset]
    commands: list[dict[str, Any]] = [
        {"type": "ADD_ASSET", "asset": tts_asset},
        {
            "type": "ADD_CLIP",
            "trackId": "track-audio-voice",
            "clip": {
                "id": f"clip_voice_{uuid.uuid4().hex[:8]}",
                "assetId": tts_asset["id"],
                "trackId": "track-audio-voice",
                "kind": "audio",
                "name": tts_asset["name"],
                "startTime": 0.0,
                "duration": round(duration, 4),
                "sourceStart": 0.0,
                "sourceDuration": round(duration, 4),
            },
        },
    ]

    broll_assets: list[dict[str, Any]] = []
    if include_broll:
        scene_queries = [_extract_scene_query(s) for s in sentences[:3]]
        for query in scene_queries:
            try:
                candidates = await search_broll(query, media_type="all", limit=3)
            except Exception:
                candidates = []
            for candidate in candidates:
                try:
                    imported = await import_broll_url(
                        candidate["url"],
                        candidate.get("title") or query,
                        candidate.get("kind") or "image",
                        media_store,
                    )
                    broll_assets.append(imported)
                    break
                except Exception:
                    continue

    if broll_assets:
        slot_dur = duration / len(broll_assets)
        for idx, broll_asset in enumerate(broll_assets):
            start_t = round(idx * slot_dur, 4)
            end_t = round(duration if idx == len(broll_assets) - 1 else (idx + 1) * slot_dur, 4)
            clip_dur = round(max(0.1, end_t - start_t), 4)
            assets.append(broll_asset)
            commands.append({"type": "ADD_ASSET", "asset": broll_asset})
            commands.append(
                {
                    "type": "ADD_CLIP",
                    "trackId": "track-video-main",
                    "clip": {
                        "id": f"clip_broll_{uuid.uuid4().hex[:8]}",
                        "assetId": broll_asset["id"],
                        "trackId": "track-video-main",
                        "kind": broll_asset.get("kind") or "image",
                        "name": broll_asset["name"],
                        "startTime": start_t,
                        "duration": clip_dur,
                        "sourceStart": 0.0,
                        "sourceDuration": clip_dur,
                    },
                }
            )

    for cue in caption_cues:
        commands.append(
            {
                "type": "ADD_CAPTION",
                "trackId": "track-caption-1",
                "cue": cue,
            }
        )

    return {
        "commands": commands,
        "assets": assets,
        "captions": caption_cues,
        "timingSource": timing_source,
        "duration": round(duration, 4),
        "engineUsed": tts_result["engineUsed"],
        "sentences": sentences,
    }
