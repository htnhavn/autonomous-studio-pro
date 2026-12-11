#!/usr/bin/env python3
"""
@file studio_sound_engine.py
@description Explosive Multi-Track Studio Sound Engine (Zero Synth, Multi-Mood Music Spotting,
Hard Silence Drops, Real Broadcast Foley, Vocal Presence Mastering).

HARD POLICY:
  - 100% real commercial-safe online audio/foley ONLY (CC0 / CC-BY).
  - ZERO synthetic wave/sine/noise generation. ZERO OS default audio.
  - Supports MULTIPLE contrasting music tracks per video (e.g. intimate piano ->
    hard silence drop -> explosive epic trailer drop!) with `seek_sec` entry points
    so musical drops hit on the exact frame of the script twist.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.parse
import urllib.request
import wave
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from audio_asset_hunter import (
    _fetch_wikimedia_titles,
    _http_download,
    _probe_audio,
    _transcode_to_clean_wav,
    AUDIO_CACHE_DIR,
    find_ffmpeg,
)
from chapter_audio_engine import (
    SR,
    _compute_fast_ducking_gain,
    _loop_music_bed,
    _master_loudnorm,
    _read_wav_stereo_float32,
    _synthesize_utterance,
    _write_wav_stereo_int16,
    DEFAULT_EDGE_EN_VOICE,
    DEFAULT_ELEVENLABS_MODEL,
    DEFAULT_ELEVENLABS_VOICE_ID,
)
from studio_quality_gates import validate_script_gates

ROOT = Path(__file__).resolve().parent.parent

# Verified commercial-safe broadcast music & studio foley catalog on Wikimedia Commons
VERIFIED_STUDIO_AUDIO: dict[str, dict[str, Any]] = {
    # === MUSIC SCORES (Modern Cinema & Dark Atmospheric — ZERO cheesy 2015 trailer orchestra!) ===
    "piano-intimate": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        "trim_sec": None,
    },
    "dark-synth-pulse": {
        "kind": "music",
        "wiki_title": "File:WhiteWhyne - current (Phonk x Synthwave Instrumental, Dark & Atmospheric Beats).opus",
        "trim_sec": None,
    },
    "dark-tension-drone": {
        "kind": "music",
        "wiki_title": "File:Alex-Productions - Deep (Dark Ambient Background music).oga",
        "trim_sec": None,
    },
    "kai-engel-cinema": {
        "kind": "music",
        "wiki_title": "File:Kai Engel - 05 - Slum Canto.ogg",
        "trim_sec": None,
    },
    # === BUS 4: REAL ENVIRONMENTAL AMBIENCE (LEMMiNO / Vox world-building layer!) ===
    "rain-window": {
        "kind": "ambience",
        "wiki_title": "File:Rain against the window.ogg",
        "trim_sec": None,
        "eq_filter": "highpass=f=120,lowpass=f=5200",
    },
    "shibuya-street": {
        "kind": "ambience",
        "wiki_title": "File:TomJ-Shibuya.ogg",
        "trim_sec": None,
        "eq_filter": "highpass=f=140,lowpass=f=4800",
    },
    "air-room-tone": {
        "kind": "ambience",
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "trim_sec": None,
        "eq_filter": "highpass=f=45,lowpass=f=650",
    },
    # === MODERN BROADCAST FOLEY SFX (NO 1950s cartoon bell, NO temple gongs!) ===
    "stamp-slam": {
        "kind": "sfx",
        # Heavy chest-punching physical door slam EQ'd <280Hz for rock-solid title stamping!
        "wiki_title": "File:Slam closet door (Gravity Sound).wav",
        "trim_sec": 0.55,
        "eq_filter": "lowpass=f=280,bass=g=5.5:f=65",
    },
    "soft-chime": {
        "kind": "sfx",
        # Clean delicate piano/chime harmonic note from Scott Buckley (modern 2036 wake ping)
        "wiki_title": "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        "seek_sec": 14.4,
        "trim_sec": 0.65,
        "eq_filter": "highpass=f=420,afade=t=in:st=0:d=0.015",
    },
    "page-turn": {
        "kind": "sfx",
        "wiki_title": "File:Turning a page.ogg",
        "trim_sec": 0.65,
    },
    "camera-shutter": {
        "kind": "sfx",
        "wiki_title": "File:Canon T50 shutter noise.ogg",
        "trim_sec": 0.40,
    },
    "ui-click": {
        "kind": "sfx",
        "wiki_title": "File:Computer mouse single click.ogg",
        "trim_sec": 0.22,
    },
    "keyboard-burst": {
        "kind": "sfx",
        "wiki_title": "File:Typing on Keychron V1 Ultra (Red Linear Switch).wav",
        "trim_sec": 0.95,
    },
    "clean-whoosh": {
        "kind": "sfx",
        # Crisp filtered air swipe (280-2600Hz, 0.28s) for snap-zooms & transitions
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 1.2,
        "trim_sec": 0.28,
        "eq_filter": "highpass=f=280,lowpass=f=2600",
    },
    "sub-punch": {
        "kind": "sfx",
        # Modern tight sub-bass punch (<140Hz) sliced from dark-synth-pulse beat drop
        "wiki_title": "File:WhiteWhyne - current (Phonk x Synthwave Instrumental, Dark & Atmospheric Beats).opus",
        "seek_sec": 14.5,
        "trim_sec": 0.65,
        "eq_filter": "lowpass=f=150,bass=g=6:f=60",
    },
    # === v9.0 3-BAND HIGH-ENERGY TACTILE FOLEY & RISERS ===
    "marker-swipe": {
        "kind": "sfx",
        "wiki_title": "File:377124 tubbsmedia marker-lines.wav",
        "trim_sec": 0.45,
        "eq_filter": "highpass=f=220",
    },
    "paper-rustle": {
        "kind": "sfx",
        "wiki_title": "File:Book paper pages assorted.ogg",
        "seek_sec": 0.6,
        "trim_sec": 0.48,
        "eq_filter": "highpass=f=280",
    },
    "node-tick": {
        "kind": "sfx",
        "wiki_title": "File:Clock ticking.ogg",
        "seek_sec": 0.4,
        "trim_sec": 0.16,
        "eq_filter": "highpass=f=600,lowpass=f=7000",
    },
    "shutter-snap": {
        "kind": "sfx",
        "wiki_title": "File:Holga shuttersound.ogg",
        "trim_sec": 0.28,
        "eq_filter": "highpass=f=300",
    },
    "whoosh-high": {
        "kind": "sfx",
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 1.6,
        "trim_sec": 0.26,
        "eq_filter": "highpass=f=1200,lowpass=f=12000",
    },
    "riser-tension": {
        "kind": "sfx",
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 0.8,
        "trim_sec": 0.72,
        "eq_filter": "highpass=f=220,lowpass=f=4800,areverse,afade=t=in:st=0:d=0.66:curve=exp",
    },
}


def fetch_verified_studio_audio(slot: str, force: bool = False) -> dict[str, Any]:
    """Download, verify, and cache a commercial-safe studio music/foley track."""
    if slot not in VERIFIED_STUDIO_AUDIO:
        raise ValueError(f"Unknown studio audio slot `{slot}`. Available: {sorted(VERIFIED_STUDIO_AUDIO)}")
    spec = VERIFIED_STUDIO_AUDIO[slot]
    kind = spec["kind"]
    title = spec["wiki_title"]
    seek_sec = float(spec.get("seek_sec") or 0.0)
    trim_sec = spec.get("trim_sec")
    eq_filter = spec.get("eq_filter")

    cache_dir = AUDIO_CACHE_DIR / "studio_v6"
    cache_dir.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha1(f"{slot}|{title}|{seek_sec}|{trim_sec}|{eq_filter}".encode()).hexdigest()[:8]
    wav_path = cache_dir / f"{slot}_{sig}.wav"
    meta_path = cache_dir / f"{slot}_{sig}.json"

    if wav_path.exists() and meta_path.exists() and not force and wav_path.stat().st_size > 4096:
        return json.loads(meta_path.read_text(encoding="utf-8"))

    cands = _fetch_wikimedia_titles([title])
    if not cands:
        raise RuntimeError(f"[ZERO_SYNTH_POLICY] Could not resolve commercial-safe Wikimedia title: {title}")
    cand = cands[0]
    dl_url = cand["download_url"]
    ext = Path(urllib.parse.urlparse(dl_url).path).suffix or ".ogg"
    raw_path = cache_dir / "raw" / f"{slot}_{sig}{ext}"
    if not raw_path.exists() or force:
        _http_download(dl_url, raw_path)

    ffmpeg = find_ffmpeg()
    filters: list[str] = []
    if kind == "sfx":
        if seek_sec == 0.0:
            filters.append("silenceremove=start_periods=1:start_duration=0.01:start_threshold=-42dB")
        if eq_filter:
            filters.append(eq_filter)
        if trim_sec:
            fo_start = max(0.05, float(trim_sec) - 0.12)
            filters.append(f"atrim=0:{float(trim_sec):.3f}")
            filters.append("afade=t=in:st=0:d=0.008")
            filters.append(f"afade=t=out:st={fo_start:.3f}:d=0.12")
    else:
        if eq_filter:
            filters.append(eq_filter)
        filters.append("afade=t=in:st=0:d=0.15")

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if seek_sec > 0:
        cmd += ["-ss", f"{seek_sec:.3f}"]
    cmd += ["-i", str(raw_path)]
    if filters:
        cmd += ["-af", ",".join(filters)]
    cmd += ["-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not wav_path.exists():
        raise RuntimeError(f"FFmpeg studio audio transcode failed for {slot}: {proc.stderr.strip()}")

    dur, _sr, mean_db = _probe_audio(wav_path)
    meta = {
        "slot": slot,
        "kind": kind,
        "local_wav_path": str(wav_path.relative_to(ROOT)),
        "title": cand["title"],
        "author": cand["author"],
        "license_name": cand["license"],
        "source_url": cand["source_url"],
        "duration_sec": round(dur, 3),
        "mean_volume_db": round(mean_db, 2),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def _polish_voice_broadcast(in_wav: Path, out_wav: Path) -> Path:
    """Apply broadcast documentary vocal chain (highpass, presence clarity, warm compression)."""
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(in_wav),
        "-af",
        "highpass=f=75,equalizer=f=220:width_type=o:width=1.0:g=1.5,"
        "equalizer=f=3200:width_type=o:width=1.2:g=2.5,"
        "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=140:makeup=2",
        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Voice polish failed: {proc.stderr.strip()}")
    return out_wav


def build_radio_cut_and_explosive_mix(
    script_spec: dict[str, Any],
    project_dir: Path,
    *,
    draft_tts: bool = False,
) -> dict[str, Any]:
    """Build Stage 2 Radio Cut (ElevenLabs word timings) + Multi-Mood Explosive Audio Master."""
    # HARD DETERMINISTIC GATE: Block blacklisted audio, weak openings, flat rhythm, or missing But/Therefore pivots
    gate_report = validate_script_gates(script_spec)
    if not gate_report["ok"]:
        raise ValueError(f"[SCRIPT_QUALITY_GATE_FAILED] {gate_report['errors']}")

    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    voice_cfg = script_spec.get("voice") or {}
    provider = "edge-tts" if draft_tts else str(voice_cfg.get("provider") or "elevenlabs")
    voice_id = str(voice_cfg.get("voiceId") or DEFAULT_ELEVENLABS_VOICE_ID)
    model_id = str(voice_cfg.get("modelId") or DEFAULT_ELEVENLABS_MODEL)
    edge_voice = str(voice_cfg.get("edgeVoice") or DEFAULT_EDGE_EN_VOICE)

    # 1. Synthesize each narrative beat line with exact intentional dramatic pauses
    voice_segments: list[tuple[int, np.ndarray]] = []
    all_words: list[dict[str, Any]] = []
    beat_timings: list[dict[str, Any]] = []
    tts_providers: set[str] = set()

    cursor_sec = float(script_spec.get("leadInSec", 0.35))
    for line in script_spec.get("lines") or []:
        line_id = str(line["id"])
        text = str(line.get("text") or "").strip()
        pause_after = float(line.get("pauseAfterSec", 0.25))

        line_start = cursor_sec
        pcm, raw_words, prov = _synthesize_utterance(
            text,
            provider=provider,
            voice_id=voice_id,
            model_id=model_id,
            edge_voice=edge_voice,
        )
        tts_providers.add(prov)
        dur = pcm.shape[0] / float(SR)
        voice_segments.append((int(round(line_start * SR)), pcm))

        shifted_words = []
        for w in raw_words:
            wd = {
                "word": w.word,
                "start_sec": round(line_start + w.start_sec, 3),
                "end_sec": round(line_start + w.end_sec, 3),
                "line_id": line_id,
            }
            shifted_words.append(wd)
            all_words.append(wd)

        line_end = line_start + dur
        beat_timings.append({
            "line_id": line_id,
            "text": text,
            "voice_start_sec": round(line_start, 3),
            "voice_end_sec": round(line_end, 3),
            "pause_after_sec": round(pause_after, 3),
            "segment_end_sec": round(line_end + pause_after, 3),
            "words": shifted_words,
        })
        cursor_sec = line_end + pause_after

    total_sec = cursor_sec + float(script_spec.get("tailSec", 0.9))
    total_samples = int(round(total_sec * SR))

    # Assemble raw voice & polish with broadcast EQ/compression
    raw_voice = np.zeros((total_samples, 2), dtype=np.float32)
    for st_i, pcm in voice_segments:
        en_i = min(total_samples, st_i + pcm.shape[0])
        if en_i > st_i:
            raw_voice[st_i:en_i] += pcm[: en_i - st_i]

    raw_voice_wav = _write_wav_stereo_int16(audio_dir / "voice_raw.wav", raw_voice)
    voice_wav = _polish_voice_broadcast(raw_voice_wav, audio_dir / "voice_en.wav")
    raw_voice_wav.unlink(missing_ok=True)
    voice_polished = _read_wav_stereo_float32(voice_wav)
    if voice_polished.shape[0] < total_samples:
        voice_polished = np.pad(voice_polished, ((0, total_samples - voice_polished.shape[0]), (0, 0)))
    else:
        voice_polished = voice_polished[:total_samples]

    # Helper to resolve time anchors (either numeric sec or `after_line:<id>` / `word:<substring>`)
    line_map = {b["line_id"]: b for b in beat_timings}

    def resolve_time(spec_val: Any) -> float:
        if isinstance(spec_val, (int, float)):
            return float(spec_val)
        s = str(spec_val or "0")
        if s.startswith("line_start:"):
            return float(line_map[s.split(":", 1)[1]]["voice_start_sec"])
        if s.startswith("line_end:"):
            return float(line_map[s.split(":", 1)[1]]["voice_end_sec"])
        if s.startswith("segment_end:"):
            return float(line_map[s.split(":", 1)[1]]["segment_end_sec"])
        if s.startswith("word:"):
            needle = s.split(":", 1)[1].lower().strip()
            for w in all_words:
                if needle in w["word"].lower():
                    return float(w["start_sec"])
            # Fallback if TTS normalized a number word (e.g. "five" -> "550")
            return 0.0
        if s == "end":
            return total_sec
        return float(s)

    # 2. Multi-Track Music Spotting (Contrasting moods + hard silence cuts!)
    audio_credits: list[dict[str, Any]] = []
    seen_slots: set[str] = set()
    music_bus = np.zeros((total_samples, 2), dtype=np.float32)

    for cue in script_spec.get("musicCues") or []:
        slot = str(cue["slot"])
        meta = fetch_verified_studio_audio(slot)
        if slot not in seen_slots:
            audio_credits.append(meta)
            seen_slots.add(slot)

        j_cut = float(cue.get("jCutLeadSec", 0.0))
        st_s = max(0.0, resolve_time(cue.get("start", 0.0)) + float(cue.get("startOffsetSec", 0.0)) - j_cut)
        en_s = min(total_sec, resolve_time(cue.get("end", "end")) + float(cue.get("endOffsetSec", 0.0)))
        if en_s <= st_s + 0.05:
            continue

        track_pcm = _read_wav_stereo_float32(ROOT / meta["local_wav_path"])
        seek_i = int(round(float(cue.get("trackSeekSec", 0.0)) * SR))
        if seek_i < track_pcm.shape[0]:
            track_pcm = track_pcm[seek_i:]

        seg_len = int(round((en_s - st_s) * SR))
        seg = _loop_music_bed(track_pcm, seg_len)

        # Fade-in / hard-cut fade-out shaping
        fi = min(int(round(float(cue.get("fadeInSec", 0.35)) * SR)), seg_len // 2)
        fo = min(int(round(float(cue.get("fadeOutSec", 0.25)) * SR)), seg_len // 2)
        if fi > 0:
            seg[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        if fo > 0:
            seg[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

        gain_lin = float(10.0 ** (float(cue.get("gainDb", -13.0)) / 20.0))
        st_i = int(round(st_s * SR))
        en_i = min(total_samples, st_i + seg.shape[0])
        music_bus[st_i:en_i] += seg[: en_i - st_i] * gain_lin

    # Sidechain-like O(N) ducking driven by polished voice
    duck_db = float(script_spec.get("musicDuckDb", -11.5))
    duck_env = _compute_fast_ducking_gain(voice_polished, duck_db=duck_db, attack_sec=0.05, release_sec=0.35)

    # Apply explicit Hard Silence Drops (EmpLemon / Johnny Harris tension cuts!)
    silence_env = np.ones((total_samples,), dtype=np.float32)
    resolved_silences: list[dict[str, float]] = []
    for drop in script_spec.get("hardSilenceDrops") or []:
        ds = max(0.0, resolve_time(drop["start"]) + float(drop.get("startOffsetSec", 0.0)))
        de = min(total_sec, ds + float(drop.get("durationSec", 0.45)))
        s_i, e_i = int(ds * SR), int(de * SR)
        ramp = int(0.035 * SR)
        pre_s = max(0, s_i - ramp)
        post_e = min(total_samples, e_i + ramp)
        if s_i > pre_s:
            silence_env[pre_s:s_i] = np.minimum(silence_env[pre_s:s_i], np.linspace(1.0, 0.0, s_i - pre_s))
        silence_env[s_i:e_i] = 0.0
        if post_e > e_i:
            silence_env[e_i:post_e] = np.minimum(silence_env[e_i:post_e], np.linspace(0.0, 1.0, post_e - e_i))
        resolved_silences.append({"start_sec": round(ds, 3), "end_sec": round(de, 3)})

    music_shaped = music_bus * (duck_env * silence_env)[:, None]

    # Herman Huang VO Presence Carving: carve 1.2–3.0kHz (-3.5dB) out of music bus so voice cuts through energetic beats!
    if np.max(np.abs(music_shaped)) > 1e-4:
        tmp_mus_in = _write_wav_stereo_int16(audio_dir / "_mus_precarve.wav", music_shaped)
        tmp_mus_out = audio_dir / "_mus_carved.wav"
        ffmpeg = find_ffmpeg()
        cproc = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(tmp_mus_in),
                "-af", "equalizer=f=2200:width_type=o:width=1.4:g=-3.5",
                "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_mus_out),
            ],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if cproc.returncode == 0 and tmp_mus_out.exists():
            carved = _read_wav_stereo_float32(tmp_mus_out)
            if carved.shape[0] >= total_samples:
                music_shaped = carved[:total_samples]
            else:
                music_shaped = np.pad(carved, ((0, total_samples - carved.shape[0]), (0, 0)))
        tmp_mus_in.unlink(missing_ok=True)
        tmp_mus_out.unlink(missing_ok=True)

    # 3. Bus 4: Environmental Ambience Layer (rain, crowd, room tone — ducks softly under voice & drops on silence cuts!)
    ambience_bus = np.zeros((total_samples, 2), dtype=np.float32)
    resolved_ambience: list[dict[str, Any]] = []
    for amb in script_spec.get("ambienceCues") or []:
        slot = str(amb["slot"])
        meta = fetch_verified_studio_audio(slot)
        if slot not in seen_slots:
            audio_credits.append(meta)
            seen_slots.add(slot)
        st_s = max(0.0, resolve_time(amb.get("start", 0.0)) + float(amb.get("startOffsetSec", 0.0)))
        en_s = min(total_sec, resolve_time(amb.get("end", "end")) + float(amb.get("endOffsetSec", 0.0)))
        if en_s <= st_s + 0.05:
            continue
        amb_pcm = _read_wav_stereo_float32(ROOT / meta["local_wav_path"])
        seek_i = int(round(float(amb.get("trackSeekSec", 0.0)) * SR))
        if seek_i < amb_pcm.shape[0]:
            amb_pcm = amb_pcm[seek_i:]
        seg_len = int(round((en_s - st_s) * SR))
        seg = _loop_music_bed(amb_pcm, seg_len)
        fi = min(int(round(float(amb.get("fadeInSec", 0.35)) * SR)), seg_len // 2)
        fo = min(int(round(float(amb.get("fadeOutSec", 0.35)) * SR)), seg_len // 2)
        if fi > 0:
            seg[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        if fo > 0:
            seg[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
        gain_lin = float(10.0 ** (float(amb.get("gainDb", -22.0)) / 20.0))
        st_i = int(round(st_s * SR))
        en_i = min(total_samples, st_i + seg.shape[0])
        ambience_bus[st_i:en_i] += seg[: en_i - st_i] * gain_lin
        resolved_ambience.append({"slot": slot, "start_sec": round(st_s, 3), "end_sec": round(en_s, 3), "gain_db": float(amb.get("gainDb", -22.0))})

    amb_duck = _compute_fast_ducking_gain(voice_polished, duck_db=-4.5, attack_sec=0.08, release_sec=0.40)
    ambience_shaped = ambience_bus * (amb_duck * silence_env)[:, None]

    # 4. Layer Real Broadcast Foley SFX + 3-Band Vertical Stacking & Riser-to-Impact Timing
    sfx_bus = np.zeros((total_samples, 2), dtype=np.float32)
    resolved_sfx: list[dict[str, Any]] = []

    def _stamp_sfx(slot_name: str, at_sec: float, gain_db: float) -> None:
        meta_s = fetch_verified_studio_audio(slot_name)
        if slot_name not in seen_slots:
            audio_credits.append(meta_s)
            seen_slots.add(slot_name)
        clip = _read_wav_stereo_float32(ROOT / meta_s["local_wav_path"])
        g_lin = float(10.0 ** (gain_db / 20.0))
        st_idx = int(round(max(0.0, at_sec) * SR))
        en_idx = min(total_samples, st_idx + clip.shape[0])
        if en_idx > st_idx:
            sfx_bus[st_idx:en_idx] += clip[: en_idx - st_idx] * g_lin
        resolved_sfx.append({"slot": slot_name, "at_sec": round(max(0.0, at_sec), 3), "gain_db": round(gain_db, 1)})

    for sfx in script_spec.get("sfxCues") or []:
        t_s = max(0.0, resolve_time(sfx["at"]) + float(sfx.get("offsetSec", 0.0)))
        base_db = float(sfx.get("gainDb", -10.0))
        stack = sfx.get("stack")
        riser_lead = float(sfx.get("riserLeadSec", 0.0))
        if riser_lead > 0.05:
            _stamp_sfx("riser-tension", max(0.0, t_s - riser_lead), base_db - 4.5)

        if stack == "impact-3band":
            # Vertical 3-band punch: Low (stamp-slam) + Mid (clean-whoosh) + High (whoosh-high)
            _stamp_sfx("stamp-slam", t_s, base_db)
            _stamp_sfx("clean-whoosh", max(0.0, t_s - 0.04), base_db - 3.5)
            _stamp_sfx("whoosh-high", max(0.0, t_s - 0.02), base_db - 5.5)
        elif stack == "transition-3band":
            _stamp_sfx("sub-punch", t_s, base_db - 2.0)
            _stamp_sfx("paper-rustle", max(0.0, t_s - 0.03), base_db - 3.0)
            _stamp_sfx("whoosh-high", max(0.0, t_s - 0.02), base_db - 4.0)
        else:
            _stamp_sfx(str(sfx["slot"]), t_s, base_db)

    me_stem = music_shaped + ambience_shaped + sfx_bus
    raw_master = voice_polished + me_stem

    me_wav = _write_wav_stereo_int16(audio_dir / "me_stem.wav", me_stem)
    raw_master_wav = _write_wav_stereo_int16(audio_dir / "master_raw.wav", raw_master)
    target_lufs = float(script_spec.get("masterTargetLufs", -14.5))
    master_wav = _master_loudnorm(raw_master_wav, audio_dir / "master_en.wav", target_lufs=target_lufs, true_peak=-1.2)
    raw_master_wav.unlink(missing_ok=True)

    radio_cut = {
        "totalDurationSec": round(total_sec, 3),
        "ttsProvidersUsed": sorted(tts_providers),
        "voiceWavPath": str(voice_wav.relative_to(ROOT)),
        "meStemWavPath": str(me_wav.relative_to(ROOT)),
        "masterWavPath": str(master_wav.relative_to(ROOT)),
        "beats": beat_timings,
        "allWords": all_words,
        "hardSilenceDrops": resolved_silences,
        "ambienceCuesResolved": resolved_ambience,
        "sfxCuesResolved": resolved_sfx,
        "audioCredits": audio_credits,
    }
    (project_dir / "radio_cut.json").write_text(json.dumps(radio_cut, ensure_ascii=False, indent=2), encoding="utf-8")
    return radio_cut
