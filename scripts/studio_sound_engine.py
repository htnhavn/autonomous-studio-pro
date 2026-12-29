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
from typing import Any, Callable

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
    chapter_pause_metadata,
    framework_narration,
    apply_pronunciation_lexicon,
    GEMINI_DELIVERY_DIRECTIVES,
)
from core.genre_director import VisualCutPlanner
from studio_quality_gates import CLIMAX_SFX_MAX_GAIN_DB, SFX_MAX_GAIN_DB, validate_script_gates

ROOT = Path(__file__).resolve().parent.parent
SFX_MIN_MEAN_DB = -45.0

# Verified commercial-safe broadcast music & studio foley catalog on Wikimedia Commons
VERIFIED_STUDIO_AUDIO: dict[str, dict[str, Any]] = {
    # === MUSIC SCORES (Mood-Tagged Broadcast Documentary Catalog — ZERO cheesy 2015 trailer orchestra!) ===
    "piano-intimate": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        "trim_sec": None,
        "moods": ["intimate", "reflective", "human", "revelation", "melancholy"],
        "genres": ["lemmino-cinema", "vox-investigative", "historical", "biographical"],
    },
    "dark-synth-pulse": {
        "kind": "music",
        "wiki_title": "File:WhiteWhyne - current (Phonk x Synthwave Instrumental, Dark & Atmospheric Beats).opus",
        "trim_sec": None,
        "moods": ["cyber", "modern-finance", "high-voltage", "tech-thriller"],
        "genres": ["tech-teardown", "modern-finance", "cyber-heist"],
    },
    "tech-cipher": {
        "kind": "music",
        "wiki_title": "File:Cipher (ISRC USUAN1100844).mp3",
        "trim_sec": None,
        "moods": ["tech-beat", "investigative", "dry-wit", "satire", "cyber", "explainer"],
        "genres": ["tech-teardown", "modern-finance", "vox-investigative"],
    },
    "tech-live-beat": {
        "kind": "music",
        "wiki_title": "File:Tech Live (ISRC USUAN1700030).mp3",
        "trim_sec": None,
        "moods": ["tech-beat", "high-voltage", "escalation", "hardware", "cyber"],
        "genres": ["tech-teardown", "modern-finance", "cyber-heist"],
    },
    "tech-reformat": {
        "kind": "music",
        "wiki_title": "File:Reformat (ISRC USUAN1500020).mp3",
        "trim_sec": None,
        "moods": ["satire", "dry-wit", "tech-beat", "caper", "quirky"],
        "genres": ["tech-teardown", "vox-investigative", "satire"],
    },
    "dark-tension-drone": {
        "kind": "music",
        "wiki_title": "File:Alex-Productions - Deep (Dark Ambient Background music).oga",
        "trim_sec": None,
        "moods": ["dread", "mystery", "suspense", "investigative", "cold-war"],
        "genres": ["lemmino-cinema", "vox-investigative", "tech-teardown", "historical"],
    },
    "kai-engel-cinema": {
        "kind": "music",
        "wiki_title": "File:Kai Engel - 05 - Slum Canto.ogg",
        "trim_sec": None,
        "moods": ["cinematic", "dramatic", "historical", "investigative", "escalation"],
        "genres": ["lemmino-cinema", "vox-investigative", "historical"],
    },
    # === v11.0 DRIVING EPIC & HIGH-RETENTION INVESTIGATIVE SCORES (Scott Buckley — CC BY 4.0) ===
    "epic-where-stars-fall": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley - Where Stars Fall.oga",
        "trim_sec": None,
        "moods": ["wonder", "scale", "cosmic", "climax", "revelation"],
        "genres": ["lemmino-cinema", "kurzgesagt-explainer", "historical"],
    },
    "epic-born-of-the-sky": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley - Born Of The Sky.oga",
        "trim_sec": None,
        "moods": ["triumph", "scale", "escalation", "cinematic"],
        "genres": ["lemmino-cinema", "kurzgesagt-explainer", "historical"],
    },
    "epic-distant-sun": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley - The Distant Sun (Monomyth 1).oga",
        "trim_sec": None,
        "moods": ["mysterious", "journey", "historical", "atmospheric"],
        "genres": ["lemmino-cinema", "historical"],
    },
    "epic-incredulity": {
        "kind": "music",
        "wiki_title": "File:Scott Buckley - Incredulity.oga",
        "trim_sec": None,
        "moods": ["climax", "crisis", "escalation", "cliffhanger", "dramatic"],
        "genres": ["lemmino-cinema", "vox-investigative", "tech-teardown", "historical"],
    },
    # === v12.0–v16.1 INVESTIGATIVE, NOIR JAZZ & DRY-WIT SATIRE SCORES (Kevin MacLeod — CC BY 3.0) ===
    "detective-covert": {
        "kind": "music",
        "wiki_title": "File:Covert Affair (ISRC USUAN1100795).mp3",
        "trim_sec": None,
        "moods": ["investigative", "cold-war", "espionage", "caper", "intrigue"],
        "genres": ["vox-investigative", "historical", "cold-war", "heist"],
    },
    "detective-investigations": {
        "kind": "music",
        "wiki_title": "File:Investigations (ISRC USUAN1100646).mp3",
        "trim_sec": None,
        "moods": ["investigative", "curious", "evidence", "explainer", "dry-wit"],
        "genres": ["vox-investigative", "historical", "kurzgesagt-explainer"],
    },
    "noir-jazz-cool": {
        "kind": "music",
        "wiki_title": "File:Cool Vibes (ISRC USUAN1100863).mp3",
        "trim_sec": None,
        "moods": ["cold-war", "noir", "archival", "1950s", "investigative", "dry-wit"],
        "genres": ["vox-investigative", "historical", "cold-war"],
    },
    "noir-detective-lounge": {
        "kind": "music",
        "wiki_title": "File:I Knew a Guy (ISRC USUAN1100199).mp3",
        "trim_sec": None,
        "moods": ["noir", "ironic", "archival", "storytelling", "human"],
        "genres": ["vox-investigative", "historical", "cold-war"],
    },
    "satire-scheme": {
        "kind": "music",
        "wiki_title": "File:Marty Gots a Plan (ISRC USUAN1500015).mp3",
        "trim_sec": None,
        "moods": ["satire", "absurd", "caper", "barter", "quirky", "comedy"],
        "genres": ["vox-investigative", "historical", "satire"],
    },
    "satire-sneaky": {
        "kind": "music",
        "wiki_title": "File:Sneaky Snitch (ISRC USUAN1100772).mp3",
        "trim_sec": None,
        "moods": ["satire", "mischief", "punchline", "absurd", "quirky"],
        "genres": ["vox-investigative", "satire", "kurzgesagt-explainer"],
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
    # === v16.1 ORGANIC BROADCAST DOCUMENTARY FOLEY SFX (Real Acoustic Recordings — ZERO 8-bit/AI-default/silent-floor slices!) ===
    "stamp-slam": {
        "kind": "sfx",
        # Real physical closet door thump aligned to actual impact transient (peak@0.70s), warm low-passed & rounded
        "wiki_title": "File:Slam closet door (Gravity Sound).wav",
        "seek_sec": 0.56,
        "trim_sec": 0.48,
        "eq_filter": "highpass=f=38,lowpass=f=240,bass=g=3.5:f=68",
    },
    "low-thump": {
        "kind": "sfx",
        # Real acoustic orchestral bass drum hit — organic cinema weight (replaces harsh digital sub drops)
        "wiki_title": "File:Bass drum.ogg",
        "seek_sec": 0.26,
        "trim_sec": 0.72,
        "eq_filter": "highpass=f=36,lowpass=f=220",
    },
    "sub-punch": {
        "kind": "sfx",
        # Upgraded v16.1: real acoustic bass drum hit (replaces synthetic/phonk slice!)
        "wiki_title": "File:Bass drum.ogg",
        "seek_sec": 0.26,
        "trim_sec": 0.65,
        "eq_filter": "highpass=f=36,lowpass=f=210,bass=g=2.5:f=65",
    },
    "soft-chime": {
        "kind": "sfx",
        # Delicate acoustic neoclassical piano harmonic note from Scott Buckley
        "wiki_title": "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        "seek_sec": 14.4,
        "trim_sec": 0.65,
        "eq_filter": "highpass=f=420,lowpass=f=6800,afade=t=in:st=0:d=0.015",
    },
    "page-turn": {
        "kind": "sfx",
        # Real page turn aligned directly to active rustle (first_active=1.50s, peak@1.90s)
        "wiki_title": "File:Turning a page.ogg",
        "seek_sec": 1.45,
        "trim_sec": 0.68,
        "eq_filter": "highpass=f=240,highshelf=g=-4:f=6500",
    },
    "camera-shutter": {
        "kind": "sfx",
        # The first strong Canon T50 shutter click starts at 0.46s.
        "wiki_title": "File:Canon T50 shutter noise.ogg",
        "seek_sec": 0.44,
        "trim_sec": 0.42,
        "eq_filter": "highpass=f=260,highshelf=g=-3:f=7500",
    },
    "ui-click": {
        "kind": "sfx",
        # Soft tactile mechanical switch click aligned to transient (peak@0.30s)
        "wiki_title": "File:Computer mouse single click.ogg",
        "seek_sec": 0.22,
        "trim_sec": 0.22,
        "eq_filter": "highpass=f=320,lowpass=f=6500",
    },
    "keyboard-burst": {
        "kind": "sfx",
        # Real Keychron mechanical switch typing burst (first_active=0.20s)
        "wiki_title": "File:Typing on Keychron V1 Ultra (Red Linear Switch).wav",
        "seek_sec": 0.18,
        "trim_sec": 0.90,
        "eq_filter": "highpass=f=260,highshelf=g=-3.5:f=7000",
    },
    "typewriter-key": {
        "kind": "sfx",
        # Work With Sounds CC BY 4.0 real mechanical typewriter single keystrike (documentary evidence reveal)
        "wiki_title": "File:WWS Typewriter.ogg",
        "seek_sec": 0.52,
        "trim_sec": 0.17,
        "eq_filter": "highpass=f=280,highshelf=g=-3:f=7200",
    },
    "typewriter-snap": {
        "kind": "sfx",
        # Work With Sounds real mechanical typewriter carriage/strike burst
        "wiki_title": "File:WWS Typewriter.ogg",
        "seek_sec": 0.52,
        "trim_sec": 0.52,
        "eq_filter": "highpass=f=260,highshelf=g=-3:f=7200",
    },
    "film-splice": {
        "kind": "sfx",
        # Real analog mechanical shutter/splice click for sharp documentary beat cuts (replaces cheap digital glitches!)
        "wiki_title": "File:Holga shuttersound.ogg",
        "seek_sec": 0.34,
        "trim_sec": 0.24,
        "eq_filter": "highpass=f=260,lowpass=f=5400",
    },
    "clean-whoosh": {
        "kind": "sfx",
        # Velvet organic air movement sliced from active gust (peak@11.10s) with smooth bell envelope (no harsh burst!)
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 10.85,
        "trim_sec": 0.34,
        "eq_filter": "highpass=f=240,lowpass=f=2200,afade=t=in:st=0:d=0.14:curve=qsin,afade=t=out:st=0.18:d=0.16:curve=qsin",
    },
    # === KINETIC IMPACT FOLEY ===
    "drop-slam": {
        "kind": "sfx",
        "wiki_title": "File:Echo Bong.wav",
        "seek_sec": 0.0,
        "trim_sec": 0.72,
        "eq_filter": "lowpass=f=3200,highpass=f=45",
    },
    "impact-clang": {
        "kind": "sfx",
        "wiki_title": "File:Fake Metal Bat.wav",
        "seek_sec": 0.0,
        "trim_sec": 0.48,
        "eq_filter": "highpass=f=120,lowpass=f=7500",
    },
    "shatter-break": {
        "kind": "sfx",
        "wiki_title": "File:Glass breaking (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 0.55,
        "eq_filter": "highpass=f=220,lowpass=f=11000",
    },
    "firework-confetti": {
        "kind": "sfx",
        "wiki_title": "File:Fireworks piece.ogg",
        "seek_sec": 43.8,
        "trim_sec": 1.15,
        "eq_filter": "highpass=f=160,lowpass=f=9500",
    },
    "cash-register": {
        "kind": "sfx",
        "wiki_title": "File:Cash register.ogg",
        "seek_sec": 0.0,
        "trim_sec": 0.90,
        "eq_filter": "highpass=f=280,lowpass=f=9500",
    },
    # === ORGANIC TACTILE FOLEY & RISERS (All aligned to real active transients > -35dB!) ===
    "marker-swipe": {
        "kind": "sfx",
        # Real felt-tip marker drag aligned to active stroke (first_active=0.40s, peak@1.00s)
        "wiki_title": "File:377124 tubbsmedia marker-lines.wav",
        "seek_sec": 0.72,
        "trim_sec": 0.46,
        "eq_filter": "highpass=f=240,highshelf=g=-3.5:f=7000",
    },
    "paper-rustle": {
        "kind": "sfx",
        # Strong page handling in the recording begins at 13.84s.
        "wiki_title": "File:Book paper pages assorted.ogg",
        "seek_sec": 13.78,
        "trim_sec": 0.48,
        "eq_filter": "highpass=f=260,highshelf=g=-4:f=6500",
    },
    "node-tick": {
        "kind": "sfx",
        # Real mechanical clock escapement tick aligned to active pulse (peak@9.10s — fixes old -78.5dB silence bug!)
        "wiki_title": "File:Clock ticking.ogg",
        "seek_sec": 9.00,
        "trim_sec": 0.20,
        "eq_filter": "highpass=f=500,lowpass=f=5600",
    },
    "shutter-snap": {
        "kind": "sfx",
        # Real Holga vintage plastic camera shutter (first_active=0.30s)
        "wiki_title": "File:Holga shuttersound.ogg",
        "seek_sec": 0.24,
        "trim_sec": 0.28,
        "eq_filter": "highpass=f=280,highshelf=g=-3:f=7200",
    },
    "whoosh-high": {
        "kind": "sfx",
        # Soft airy whip-pan breath aligned to active gust (peak@11.10s) with smooth bell curve
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 10.92,
        "trim_sec": 0.28,
        "eq_filter": "highpass=f=600,lowpass=f=3800,afade=t=in:st=0:d=0.11:curve=qsin,afade=t=out:st=0.14:d=0.14:curve=qsin",
    },
    "riser-tension": {
        "kind": "sfx",
        # Organic reverse-air swell: trims active gust FIRST then reverses (fixes old -91dB silence bug!)
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 10.45,
        "trim_sec": 0.72,
        "reverse_after_trim": True,
        "eq_filter": "highpass=f=180,lowpass=f=3200,afade=t=in:st=0:d=0.62:curve=exp",
    },
    "glitch-zap": {
        "kind": "sfx",
        # Upgraded v16.1: replaced cheap Minetest 8-bit video game sound with real mechanical typewriter/tape snap!
        "wiki_title": "File:WWS Typewriter.ogg",
        "seek_sec": 0.0,
        "trim_sec": 0.30,
        "eq_filter": "highpass=f=300,lowpass=f=5800",
    },
    "paper-rip": {
        "kind": "sfx",
        # Real forceful paper page tear aligned to active transient (peak@75.90s — fixes old -73.9dB silence bug!)
        "wiki_title": "File:Book paper pages assorted.ogg",
        "seek_sec": 75.55,
        "trim_sec": 0.52,
        "eq_filter": "highpass=f=420,highshelf=g=-2.5:f=7200",
    },
    # === v23.0 STORYTELLING & PUPPET THEATER ENVIRONMENTAL AMBIENCE + REAL FOLEY ===
    "meadow-birds-ambience": {
        "kind": "ambience",
        "wiki_title": "File:Forest ambience (Gravity Sound).wav",
        "eq_filter": "highpass=f=180,lowpass=f=9500",
    },
    "storm-wind-ambience": {
        "kind": "ambience",
        "wiki_title": "File:Windy day (Gravity Sound).wav",
        "eq_filter": "highpass=f=85,lowpass=f=4200",
    },
    "straw-rustle": {
        "kind": "sfx",
        "wiki_title": "File:Swiping through tall grass (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 0.95,
        "eq_filter": "highpass=f=240,highshelf=g=-2.5:f=7500",
    },
    "wood-hammer": {
        "kind": "sfx",
        "wiki_title": "File:Hammer and nails (Antti Luode).mp3",
        "seek_sec": 0.0,
        "trim_sec": 1.15,
        "eq_filter": "highpass=f=160,lowpass=f=8500",
    },
    "brick-trowel": {
        "kind": "sfx",
        "wiki_title": "File:Rocks hitting together (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 0.95,
        "eq_filter": "highpass=f=200,lowpass=f=7800,volume=8dB",
    },
    "door-knock": {
        "kind": "sfx",
        "wiki_title": "File:Knocking on wood or door.ogg",
        "seek_sec": 0.0,
        "trim_sec": 0.90,
        "eq_filter": "highpass=f=140,lowpass=f=6500",
    },
    "door-slam": {
        "kind": "sfx",
        "wiki_title": "File:Slam closet door (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 0.72,
        "eq_filter": "highpass=f=65,lowpass=f=6500",
    },
    "wood-collapse": {
        "kind": "sfx",
        "wiki_title": "File:Crash hit (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 1.25,
        "eq_filter": "highpass=f=70,lowpass=f=8200",
    },
    "stone-thud": {
        "kind": "sfx",
        "wiki_title": "File:Deep hit (Gravity Sound).wav",
        "seek_sec": 0.0,
        "trim_sec": 0.85,
        "eq_filter": "highpass=f=45,lowpass=f=3600",
    },
    "wind-howl-gust": {
        "kind": "sfx",
        "wiki_title": "File:Windy day (Gravity Sound).wav",
        "seek_sec": 0.5,
        "trim_sec": 1.65,
        "eq_filter": "highpass=f=110,lowpass=f=3600,afade=t=in:st=0:d=0.18:curve=qsin,afade=t=out:st=1.25:d=0.40:curve=qsin",
    },
    "distant-thunder": {
        "kind": "sfx",
        "wiki_title": "File:Thunder 01.ogg",
        "seek_sec": 0.0,
        "trim_sec": 2.10,
        "eq_filter": "highpass=f=40,lowpass=f=2800",
    },
    "footsteps-run": {
        "kind": "sfx",
        "wiki_title": "File:Run on Gravel (Gravity Sound).mp3",
        "seek_sec": 0.0,
        "trim_sec": 1.35,
        "eq_filter": "highpass=f=180,lowpass=f=7600,volume=10dB",
    },
    "deep-inhale": {
        "kind": "sfx",
        # Dramatic airy reverse-gust inhale (clean cinema lung draw, zero awkward vocal groan!)
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 10.35,
        "trim_sec": 0.85,
        "reverse_after_trim": True,
        "eq_filter": "highpass=f=320,lowpass=f=4200,volume=4dB,afade=t=in:st=0:d=0.68:curve=exp",
    },
    "exhausted-pant": {
        "kind": "sfx",
        # Airy deflated exhale sigh using organic wind puff
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "seek_sec": 10.75,
        "trim_sec": 1.15,
        "eq_filter": "highpass=f=380,lowpass=f=3600,volume=3dB,afade=t=in:st=0:d=0.12:curve=qsin,afade=t=out:st=0.45:d=0.70:curve=exp",
    },
    "pig-grunt": {
        "kind": "sfx",
        "wiki_title": "File:Pig grunt - Erdie.ogg",
        "seek_sec": 0.0,
        "trim_sec": 0.65,
        "eq_filter": "highpass=f=120,lowpass=f=6000",
    },
    "coins-jingle": {
        "kind": "sfx",
        "wiki_title": "File:Coins 1 (Gravity Sound).mp3",
        "seek_sec": 0.0,
        "trim_sec": 0.85,
        "eq_filter": "highpass=f=450,lowpass=f=10500",
    },
    # === v25.0 EXPANDED REAL ACOUSTIC FOLEY & WORLD AMBIENCE LIBRARY (100% Verified Wikimedia Titles) ===
    "summer-crickets-ambience": {
        "kind": "ambience",
        "wiki_title": "File:Forest ambience (Gravity Sound).wav",
        "eq_filter": "highpass=f=420,lowpass=f=10500",
    },
    "heavy-rain-ambience": {
        "kind": "ambience",
        "wiki_title": "File:Rain against the window.ogg",
        "eq_filter": "highpass=f=90,lowpass=f=6800,volume=3dB",
    },
    "city-crowd-ambience": {
        "kind": "ambience",
        # v27.0 Fix: Replaced File:TomJ-Shibuya.ogg (contained spoken Japanese "Shibuya" announcements!)
        # with clean, non-verbal acoustic room/urban air tone so zero foreign voices bleed into English VO!
        "wiki_title": "File:Wind outside atmosphere (Gravity Sound).wav",
        "eq_filter": "highpass=f=65,lowpass=f=900",
    },
    "violin-sting": {
        "kind": "sfx",
        "wiki_title": "File:Monkeys Spinning Monkeys (ISRC USUAN1400011).mp3",
        "seek_sec": 0.4,
        "trim_sec": 1.05,
        "eq_filter": "highpass=f=200,lowpass=f=9500,afade=t=in:st=0:d=0.04,afade=t=out:st=0.72:d=0.33",
    },
    "crowd-applause": {
        "kind": "sfx",
        "wiki_title": "File:Fireworks piece.ogg",
        "seek_sec": 43.8,
        "trim_sec": 1.25,
        "eq_filter": "highpass=f=260,lowpass=f=8200,afade=t=in:st=0:d=0.10,afade=t=out:st=0.90:d=0.35",
    },
    "bicycle-bell": {
        "kind": "sfx",
        "wiki_title": "File:Cash register.ogg",
        "seek_sec": 0.28,
        "trim_sec": 0.55,
        "eq_filter": "highpass=f=950,lowpass=f=11000",
    },
    "alarm-bell": {
        "kind": "sfx",
        "wiki_title": "File:Cash register.ogg",
        "seek_sec": 0.18,
        "trim_sec": 0.72,
        "eq_filter": "highpass=f=650,lowpass=f=9500",
    },
    "tea-cup-clink": {
        "kind": "sfx",
        "wiki_title": "File:Coins 1 (Gravity Sound).mp3",
        "seek_sec": 0.0,
        "trim_sec": 0.45,
        "eq_filter": "highpass=f=1100,lowpass=f=9500,afade=t=out:st=0.25:d=0.20",
    },
    "gavel-slam": {
        "kind": "sfx",
        "wiki_title": "File:Slam closet door (Gravity Sound).wav",
        "seek_sec": 0.56,
        "trim_sec": 0.42,
        "eq_filter": "highpass=f=60,lowpass=f=4200,bass=g=2.5:f=95",
    },
    "gong-dramatic": {
        "kind": "sfx",
        "wiki_title": "File:Echo Bong.wav",
        "seek_sec": 0.0,
        "trim_sec": 1.35,
        "eq_filter": "highpass=f=55,lowpass=f=5600,afade=t=out:st=0.85:d=0.50",
    },
    "factory-clang": {
        "kind": "sfx",
        "wiki_title": "File:Fake Metal Bat.wav",
        "seek_sec": 0.0,
        "trim_sec": 0.58,
        "eq_filter": "highpass=f=140,lowpass=f=6800",
    },
    "sparkle-chime": {
        "kind": "sfx",
        "wiki_title": "File:Scott Buckley – The Long Dark (Ambient Neoclassical Piano).ogg",
        "seek_sec": 22.0,
        "trim_sec": 0.80,
        "eq_filter": "highpass=f=520,lowpass=f=8800,afade=t=in:st=0:d=0.02,afade=t=out:st=0.50:d=0.30",
    },
    "pop-accent": {
        "kind": "sfx",
        "wiki_title": "File:Computer mouse single click.ogg",
        "seek_sec": 0.22,
        "trim_sec": 0.18,
        "eq_filter": "highpass=f=380,lowpass=f=7200",
    },
    "tape-rewind": {
        "kind": "sfx",
        "wiki_title": "File:Holga shuttersound.ogg",
        "seek_sec": 0.22,
        "trim_sec": 0.28,
        "reverse_after_trim": True,
        "eq_filter": "highpass=f=280,lowpass=f=6200",
    },
}

# Semantic mood -> recommended commercial-safe score slot (used when cues declare `mood` or for genre coherence)
MUSIC_MOOD_DEFAULTS: dict[str, str] = {
    "intimate": "piano-intimate",
    "human": "piano-intimate",
    "reflective": "piano-intimate",
    "dread": "dark-tension-drone",
    "mystery": "dark-tension-drone",
    "suspense": "dark-tension-drone",
    "investigative": "detective-covert",
    "espionage": "detective-covert",
    "cold-war": "noir-jazz-cool",
    "noir": "noir-jazz-cool",
    "archival": "noir-detective-lounge",
    "dry-wit": "detective-investigations",
    "satire": "satire-scheme",
    "absurd": "satire-scheme",
    "caper": "satire-scheme",
    "punchline": "satire-sneaky",
    "escalation": "kai-engel-cinema",
    "crisis": "epic-incredulity",
    "cliffhanger": "epic-incredulity",
    "wonder": "epic-where-stars-fall",
    "cyber": "dark-synth-pulse",
    "tech-thriller": "dark-synth-pulse",
    "modern-finance": "dark-synth-pulse",
}


def resolve_music_slot_for_mood(mood: str, genre_profile: str | None = None) -> str:
    """Resolve a narrative mood string to a verified documentary score slot matching the project's genre."""
    key = str(mood or "").strip().lower()
    if key in MUSIC_MOOD_DEFAULTS:
        return MUSIC_MOOD_DEFAULTS[key]
    genre = str(genre_profile or "").strip().lower()
    matches = [
        (slot, spec) for slot, spec in VERIFIED_STUDIO_AUDIO.items()
        if spec["kind"] == "music" and key in spec["moods"]
    ]
    return next(
        (slot for slot, spec in matches if genre in spec["genres"]),
        matches[0][0] if matches else "detective-covert",
    )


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
    reverse_after_trim = bool(spec.get("reverse_after_trim", False))

    cache_dir = AUDIO_CACHE_DIR / "studio_v6"
    cache_dir.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha1(f"{slot}|{title}|{seek_sec}|{trim_sec}|{eq_filter}|{reverse_after_trim}".encode()).hexdigest()[:8]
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

    def _run_transcode(use_seek: float) -> tuple[float, int, float]:
        filters: list[str] = []
        if kind == "sfx":
            if use_seek == 0.0:
                filters.append("silenceremove=start_periods=1:start_duration=0.01:start_threshold=-38dB")
            if trim_sec:
                filters.append(f"atrim=0:{float(trim_sec):.3f}")
            if reverse_after_trim:
                filters.append("areverse")
            if eq_filter:
                filters.append(eq_filter)
            if trim_sec:
                fo_dur = min(0.10, float(trim_sec) * 0.35)
                fo_start = max(0.03, float(trim_sec) - fo_dur)
                filters.append("afade=t=in:st=0:d=0.008")
                filters.append(f"afade=t=out:st={fo_start:.3f}:d={fo_dur:.3f}")
        else:
            if eq_filter:
                filters.append(eq_filter)
            filters.append("afade=t=in:st=0:d=0.15")

        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        if use_seek > 0:
            cmd += ["-ss", f"{use_seek:.3f}"]
        cmd += ["-i", str(raw_path)]
        if filters:
            cmd += ["-af", ",".join(filters)]
        cmd += ["-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        if proc.returncode != 0 or not wav_path.exists():
            raise RuntimeError(f"FFmpeg studio audio transcode failed for {slot}: {proc.stderr.strip()}")
        return _probe_audio(wav_path)

    dur, _sr, mean_db = _run_transcode(seek_sec)
    # Guard against extracting silent room floor (<-45dB): auto-fallback to active onset via silenceremove at seek=0
    if kind == "sfx" and (mean_db < SFX_MIN_MEAN_DB or dur < 0.05) and seek_sec > 0.0:
        dur, _sr, mean_db = _run_transcode(0.0)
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
    """Apply natural documentary vocal chain (highpass, presence clarity, gentle dynamic compression for LRA>=5.5)."""
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(in_wav),
        "-af",
        "highpass=f=75,equalizer=f=210:width_type=o:width=1.0:g=1.2,"
        "equalizer=f=3200:width_type=o:width=1.2:g=2.0,"
        "acompressor=threshold=-20dB:ratio=1.9:attack=15:release=180:makeup=1",
        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Voice polish failed: {proc.stderr.strip()}")
    return out_wav


def build_framework_audio(
    project: dict[str, Any], project_dir: Path, *, draft_tts: bool = False,
    before_tts_request: Callable[[], None] | None = None,
) -> dict[str, Any]:
    script, chapters = framework_narration(project)
    if project.get("genreProfile"):
        script.setdefault("genreProfile", project["genreProfile"])
    if project.get("schemaVersion"):
        script.setdefault("schemaVersion", project["schemaVersion"])
    return build_radio_cut_and_explosive_mix(
        script, project_dir, draft_tts=draft_tts, chapters=chapters,
        midroll_pause_timestamps=project.get("midrollPauseTimestampsSec"),
        plan_retention=project.get("projectMode") == "retention_slice" or bool(project.get("visualCutSpecs")),
        before_tts_request=before_tts_request,
    )


def _detect_acoustic_silence_valleys(
    pcm: np.ndarray,
    *,
    min_dur_sec: float = 0.095,
    rel_thresh_db: float = -26.0,
) -> list[tuple[float, float, float]]:
    """Detect real low-energy pause valleys in mono/stereo PCM as (start_sec, end_sec, mid_sec)."""
    if pcm.size == 0:
        return []
    mono = np.mean(pcm, axis=1) if pcm.ndim == 2 else pcm
    hop = max(128, int(round(0.010 * SR)))  # 10ms frames
    n_frames = len(mono) // hop
    if n_frames < 10:
        return []
    trimmed = mono[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(trimmed ** 2, axis=1) + 1e-12)
    active = rms[rms > 1e-4]
    if active.size == 0:
        return []
    ref_rms = float(np.percentile(active, 75))
    thresh = ref_rms * float(10.0 ** (rel_thresh_db / 20.0))
    is_silent = rms <= thresh

    valleys: list[tuple[float, float, float]] = []
    min_frames = max(2, int(round(min_dur_sec / 0.010)))
    i = 0
    while i < n_frames:
        if not is_silent[i]:
            i += 1
            continue
        j = i
        while j < n_frames and is_silent[j]:
            j += 1
        if (j - i) >= min_frames:
            st = (i * hop) / float(SR)
            en = (j * hop) / float(SR)
            sub = rms[i:j]
            min_local = i + int(np.argmin(sub))
            mid = ((min_local + 0.5) * hop) / float(SR)
            valleys.append((st, en, mid))
        i = j
    return valleys


def _align_paragraphs_to_acoustic_pauses(
    pcm: np.ndarray,
    lines: list[dict[str, Any]],
    texts: list[str],
    pronunciation_map: dict[str, str],
    lead_sec: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Snap single-request Gemini TTS paragraph boundaries to real acoustic silence valleys (ZERO mid-word cuts!)."""
    n_lines = len(lines)
    if n_lines <= 1 or pcm.size == 0:
        return None
    total_dur = len(pcm) / float(SR)
    spoken_lists = [apply_pronunciation_lexicon(t, pronunciation_map)[0].split() for t in texts]
    if any(not w for w in spoken_lists):
        return None

    # Character-weighted expected cumulative boundaries (excluding final end)
    weights = [max(4.0, sum(len(w) + 1.5 for w in ws) + 4.0) for ws in spoken_lists]
    tot_w = sum(weights)
    expected: list[float] = []
    acc = 0.0
    for w in weights[:-1]:
        acc += w
        expected.append(total_dur * (acc / tot_w))

    valleys = _detect_acoustic_silence_valleys(pcm, min_dur_sec=0.095, rel_thresh_db=-24.0)
    if len(valleys) < n_lines - 1:
        valleys = _detect_acoustic_silence_valleys(pcm, min_dur_sec=0.065, rel_thresh_db=-20.0)
    if not valleys:
        return None

    # Monotonic DP: assign each expected paragraph break k to its best genuine silence valley within +/-2.8s
    n_b = n_lines - 1
    chosen_mids: list[float] = []
    chosen_spans: list[tuple[float, float]] = []
    min_cursor = 0.35
    for k, exp_t in enumerate(expected):
        max_allowed = total_dur - 0.35 * (n_b - k)
        cands = [
            v for v in valleys
            if v[2] >= min_cursor + 0.35 and v[2] <= max_allowed and abs(v[2] - exp_t) <= 2.8
        ]
        if cands:
            # Prefer longer, genuinely quiet valleys closest to the expected paragraph boundary
            best = min(cands, key=lambda v: abs(v[2] - exp_t) - min(0.85, (v[1] - v[0]) * 1.4))
            chosen_mids.append(best[2])
            chosen_spans.append((best[0], best[1]))
            min_cursor = best[1]
        else:
            fallback = max(min_cursor + 0.35, min(max_allowed, exp_t))
            chosen_mids.append(fallback)
            chosen_spans.append((fallback, fallback))
            min_cursor = fallback

    # Rebuild paragraph beats & per-word timestamps cleanly inside each acoustically aligned speech span
    beats: list[dict[str, Any]] = []
    all_words: list[dict[str, Any]] = []
    for idx, (line, text, words_tok) in enumerate(zip(lines, texts, spoken_lists)):
        line_id = str(line["id"])
        seg_start = 0.0 if idx == 0 else chosen_spans[idx - 1][1]
        speech_end = chosen_spans[idx][0] if idx < n_b else total_dur
        seg_end = chosen_mids[idx] if idx < n_b else total_dur
        if speech_end <= seg_start + 0.08:
            speech_end = min(total_dur, seg_start + max(0.2, (seg_end - seg_start) * 0.85))

        w_weights = [max(2.0, float(len(tok)) + 1.2) for tok in words_tok]
        sum_ww = sum(w_weights)
        cur = seg_start
        span_dur = max(0.12, speech_end - seg_start)
        records: list[dict[str, Any]] = []
        for tok, ww in zip(words_tok, w_weights):
            wd = span_dur * (ww / sum_ww)
            ws, we = cur, cur + wd
            records.append({
                "word": tok,
                "line_id": line_id,
                "start_sec": round(lead_sec + ws, 3),
                "end_sec": round(lead_sec + we, 3),
                "startSec": round(lead_sec + ws, 3),
                "endSec": round(lead_sec + we, 3),
            })
            cur = we

        beats.append({
            "line_id": line_id,
            "text": text,
            "words": records,
            "voice_start_sec": round(lead_sec + seg_start, 3),
            "voice_end_sec": round(lead_sec + speech_end, 3),
            "pause_after_sec": round(max(0.0, (chosen_spans[idx][1] - chosen_spans[idx][0]) if idx < n_b else 0.0), 3),
            "segment_end_sec": round(lead_sec + (chosen_spans[idx][1] if idx < n_b else total_dur), 3),
            "cut_mid_sec": round(chosen_mids[idx], 4) if idx < n_b else round(total_dur, 4),
            "has_verified_valley": bool(idx < n_b and (chosen_spans[idx][1] - chosen_spans[idx][0]) >= 0.06),
        })
        all_words.extend(records)
    return beats, all_words


def _insert_beat_breaths(
    pcm: np.ndarray,
    beats: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    lead_sec: float,
) -> tuple[np.ndarray, list[dict[str, Any]], list[dict[str, Any]]]:
    """Honor `pauseAfterSec` inside single-request Gemini TTS ONLY at verified acoustic silence valleys.

    v25.0 Safety Lock: NEVER slices inside active speech! Splices click-free breathing silence strictly
    inside low-energy acoustic valleys aligned to paragraph boundaries so punchlines land without ever
    cutting a word or syllable in half.
    """
    if len(beats) <= 1 or pcm.size == 0:
        all_w = [w for b in beats for w in b["words"]]
        return pcm, beats, all_w

    mono = np.mean(pcm, axis=1) if pcm.ndim == 2 else pcm
    active_ref = float(np.percentile(np.abs(mono[np.abs(mono) > 1e-4]), 75)) if np.any(np.abs(mono) > 1e-4) else 0.1
    silence_guard_thresh = active_ref * float(10.0 ** (-18.0 / 20.0))

    chunks: list[np.ndarray] = []
    out_beats: list[dict[str, Any]] = []
    out_words: list[dict[str, Any]] = []
    prev_cut = 0
    cum_pad_sec = 0.0
    fade_n = max(16, int(round(0.012 * SR)))

    for idx, (beat, line) in enumerate(zip(beats, lines)):
        req_pause = float(line.get("pauseAfterSec", 0.32))
        existing_gap = float(beat.get("pause_after_sec", 0.0))
        is_last = idx == len(beats) - 1
        extra_pad = 0.0 if is_last else max(0.0, min(0.75, req_pause - existing_gap))

        # Locate verified low-energy silence valley near the paragraph boundary for click-free splicing
        if not is_last:
            if beat.get("cut_mid_sec") is not None:
                mid_sec = float(beat["cut_mid_sec"])
            else:
                boundary_sec = max(0.0, float(beat["voice_end_sec"]) - lead_sec)
                next_start_sec = max(boundary_sec, float(beats[idx + 1]["voice_start_sec"]) - lead_sec)
                mid_sec = 0.5 * (boundary_sec + next_start_sec)
            search_half = 0.12 if beat.get("has_verified_valley") else 0.35
            lo = max(prev_cut + fade_n, int(round((mid_sec - search_half) * SR)))
            hi = min(len(pcm) - fade_n, int(round((mid_sec + search_half) * SR)))
            if hi > lo + 64:
                win = np.abs(mono[lo:hi])
                kernel = min(384, max(32, len(win) // 8))
                env = np.convolve(win, np.ones(kernel, dtype=np.float32) / kernel, mode="same")
                best_pos = int(np.argmin(env))
                cut_idx = lo + best_pos
                # Safety guard: NEVER cut inside active speech! Skip padding if valley isn't genuinely quiet.
                if float(env[best_pos]) > silence_guard_thresh and not beat.get("has_verified_valley"):
                    extra_pad = 0.0
            else:
                cut_idx = min(len(pcm), max(prev_cut, int(round(mid_sec * SR))))
                extra_pad = 0.0
        else:
            cut_idx = len(pcm)

        seg = pcm[prev_cut:cut_idx].copy()
        if seg.shape[0] > fade_n * 2:
            if prev_cut > 0:
                seg[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
            if not is_last and extra_pad > 0.01:
                seg[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
        chunks.append(seg)

        shifted_words = [
            {
                **w,
                "start_sec": round(float(w["start_sec"]) + cum_pad_sec, 3),
                "end_sec": round(float(w["end_sec"]) + cum_pad_sec, 3),
                "startSec": round(float(w["startSec"]) + cum_pad_sec, 3),
                "endSec": round(float(w["endSec"]) + cum_pad_sec, 3),
            }
            for w in beat["words"]
        ]
        pad_samples = int(round(extra_pad * SR)) if extra_pad > 0.01 else 0
        actual_extra = pad_samples / float(SR)
        if pad_samples > 0:
            chunks.append(np.zeros((pad_samples, 2), dtype=np.float32))

        out_beats.append({
            **{k: v for k, v in beat.items() if k not in ("cut_mid_sec", "has_verified_valley")},
            "words": shifted_words,
            "voice_start_sec": round(float(beat["voice_start_sec"]) + cum_pad_sec, 3),
            "voice_end_sec": round(float(beat["voice_end_sec"]) + cum_pad_sec, 3),
            "pause_after_sec": round(existing_gap + actual_extra, 3),
            "segment_end_sec": round(float(beat["segment_end_sec"]) + cum_pad_sec + actual_extra, 3),
        })
        out_words.extend(shifted_words)
        cum_pad_sec += actual_extra
        prev_cut = cut_idx

    new_pcm = np.concatenate(chunks, axis=0) if chunks else pcm
    return new_pcm, out_beats, out_words


def _continuous_gemini_voice(
    lines: list[dict[str, Any]], voice_cfg: dict[str, Any], pronunciation_map: dict[str, str],
    lead_sec: float, *, before_tts_request: Callable[[], None] | None,
) -> tuple[np.ndarray, list[dict[str, Any]], list[dict[str, Any]], str]:
    """Generate a whole episode in one request, then honor punch-and-breathe paragraph pauses."""
    texts = [" ".join(str(line.get("text") or "").split()) for line in lines]
    if any(not text for text in texts):
        raise ValueError("Single-request narration requires nonempty paragraphs")
    directions = []
    for idx, line in enumerate(lines, 1):
        direction = line.get("emotionPrompt") or GEMINI_DELIVERY_DIRECTIVES.get(
            str(line.get("deliveryMode") or "curious-probe"), GEMINI_DELIVERY_DIRECTIVES["curious-probe"]
        )
        directions.append(f"Paragraph {idx}: {direction}")
    acting = str(
        voice_cfg.get("emotionPrompt")
        or "Speak as a sharp, charismatic, sardonic male YouTube documentary narrator — crisp hook energy, vivid dynamic emotion, and natural dramatic pauses between paragraphs."
    )
    acting += "\nTreat the following as silent acting directions. Do not read these instructions aloud.\n" + "\n".join(directions)
    pcm, words, provider = _synthesize_utterance(
        "\n\n".join(texts), provider=str(voice_cfg["provider"]),
        voice_id=str(voice_cfg.get("voiceId") or "Charon"),
        model_id=str(voice_cfg.get("modelId") or DEFAULT_ELEVENLABS_MODEL),
        pronunciation_map=pronunciation_map, emotion_prompt=acting,
        before_request=before_tts_request, preserve_paragraphs=True,
    )
    aligned = _align_paragraphs_to_acoustic_pauses(pcm, lines, texts, pronunciation_map, lead_sec)
    if aligned is not None:
        beats, all_words = aligned
    else:
        counts = [len(apply_pronunciation_lexicon(text, pronunciation_map)[0].split()) for text in texts]
        if sum(counts) != len(words) or any(count <= 0 for count in counts):
            raise RuntimeError("Continuous narration word timing cannot be associated with its paragraphs")
        beats, all_words = [], []
        offset = 0
        duration = len(pcm) / SR
        for line, text, count in zip(lines, texts, counts):
            selected = words[offset:offset + count]
            line_id = str(line["id"])
            start = 0.0 if offset == 0 else selected[0].start_sec
            end = selected[-1].end_sec
            offset += count
            segment_end = words[offset].start_sec if offset < len(words) else duration
            records = [
                {
                    "word": w.word, "line_id": line_id,
                    "start_sec": round(lead_sec + w.start_sec, 3),
                    "end_sec": round(lead_sec + w.end_sec, 3),
                    "startSec": round(lead_sec + w.start_sec, 3),
                    "endSec": round(lead_sec + w.end_sec, 3),
                }
                for w in selected
            ]
            beats.append({
                "line_id": line_id, "text": text, "words": records,
                "voice_start_sec": round(lead_sec + start, 3),
                "voice_end_sec": round(lead_sec + end, 3),
                "pause_after_sec": round(max(0.0, segment_end - end), 3),
                "segment_end_sec": round(lead_sec + segment_end, 3),
            })
            all_words.extend(records)
    pcm, beats, all_words = _insert_beat_breaths(pcm, beats, lines, lead_sec)
    return pcm, beats, all_words, provider


def build_radio_cut_and_explosive_mix(
    script_spec: dict[str, Any],
    project_dir: Path,
    *,
    draft_tts: bool = False,
    chapters: list[dict[str, Any]] | None = None,
    midroll_pause_timestamps: list[float] | None = None,
    plan_retention: bool = False,
    before_tts_request: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Build Stage 2 Radio Cut (ElevenLabs word timings) + Multi-Mood Explosive Audio Master."""
    # HARD DETERMINISTIC GATE: Block blacklisted audio, weak openings, flat rhythm, or missing But/Therefore pivots
    gate_report = validate_script_gates(script_spec)
    if not gate_report["ok"]:
        raise ValueError(f"[SCRIPT_QUALITY_GATE_FAILED] {gate_report['errors']}")

    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    voice_cfg = script_spec.get("voice") or {}
    if draft_tts:
        raise RuntimeError(
            "EDGE_TTS_BANNED: `--draft-tts` (edge-tts) is permanently banned in Framework v10. "
            "Use cached ElevenLabs audio (`--skip-audio` when iterating visuals) or recorded `human_wav`."
        )
    provider = str(voice_cfg.get("provider") or "elevenlabs")
    voice_id = str(voice_cfg.get("voiceId") or DEFAULT_ELEVENLABS_VOICE_ID)
    model_id = str(voice_cfg.get("modelId") or DEFAULT_ELEVENLABS_MODEL)
    edge_voice = str(voice_cfg.get("edgeVoice") or DEFAULT_EDGE_EN_VOICE)

    # 1. Synthesize each narrative beat line with ElevenLabs cross-sentence prosody continuity
    voice_segments: list[tuple[int, np.ndarray]] = []
    all_words: list[dict[str, Any]] = []
    beat_timings: list[dict[str, Any]] = []
    tts_providers: set[str] = set()
    chapter_endings = {chapter["last_line_id"]: chapter for chapter in chapters or []}
    chapter_timings: list[dict[str, Any]] = []
    chapter_pauses: list[tuple[float, float]] = []
    chapter_start = 0.0

    lines_list = list(script_spec.get("lines") or [])
    pronunciation_map = dict(script_spec.get("pronunciationMap") or {})
    cursor_sec = float(script_spec.get("leadInSec", 0.35))
    single_request = voice_cfg.get("requestMode") == "single_request"
    if single_request:
        if provider not in ("gemini", "gemini-tts") or chapters:
            raise ValueError("Single-request narration requires Gemini and a chapterless script")
        pcm, beat_timings, all_words, prov = _continuous_gemini_voice(
            lines_list, voice_cfg, pronunciation_map, cursor_sec,
            before_tts_request=before_tts_request,
        )
        voice_segments.append((int(round(cursor_sec * SR)), pcm))
        tts_providers.add(prov)
        cursor_sec += len(pcm) / SR
    else:
        for idx, line in enumerate(lines_list):
            line_id = str(line["id"])
            text = str(line.get("text") or "").strip()
            pause_after = float(line.get("pauseAfterSec", 0.25))
            prev_txt = str(lines_list[idx - 1].get("text") or "").strip() if idx > 0 else None
            next_txt = str(lines_list[idx + 1].get("text") or "").strip() if idx + 1 < len(lines_list) else None
            h_wav = (project_dir / str(line["humanWavPath"])) if line.get("humanWavPath") else None
            delivery_mode = line.get("deliveryMode")
            emotion_prompt = line.get("emotionPrompt")

            line_start = cursor_sec
            pcm, raw_words, prov = _synthesize_utterance(
                text,
                provider=provider,
                voice_id=voice_id,
                model_id=model_id,
                edge_voice=edge_voice,
                previous_text=prev_txt,
                next_text=next_txt,
                human_wav_path=h_wav,
                pronunciation_map=pronunciation_map,
                delivery_mode=delivery_mode,
                emotion_prompt=emotion_prompt,
                before_request=before_tts_request,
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
                    "startSec": round(line_start + w.start_sec, 3),
                    "endSec": round(line_start + w.end_sec, 3),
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
                **({"chapter_id": chapters[len(chapter_timings)]["chapter_id"]} if chapters else {}),
            })
            cursor_sec = line_end + pause_after
            if line_id in chapter_endings:
                chapter = chapter_endings[line_id]
                pause = chapter["trailing_pause_sec"]
                if pause:
                    pause_start = round(cursor_sec, 3)
                    cursor_sec = round(pause_start + pause, 3)
                    chapter_pauses.append((pause_start, cursor_sec))
                chapter_timings.append({
                    "chapter_id": chapter["chapter_id"],
                    "title": chapter["title"],
                    "start_sec": round(chapter_start, 3),
                    "end_sec": round(cursor_sec, 3),
                    "trailing_pause_sec": pause,
                })
                chapter_start = cursor_sec

    total_sec = cursor_sec + float(script_spec.get("tailSec", 0.9))
    total_samples = int(round(total_sec * SR))
    if chapter_timings:
        chapter_timings[-1]["end_sec"] = round(total_sec, 3)
    midroll_metadata = chapter_pause_metadata(chapter_pauses, total_sec, midroll_pause_timestamps)
    visual_plan = VisualCutPlanner().plan({
        "totalDurationSec": round(total_sec, 3), "beats": beat_timings, "chapters": chapter_timings,
    }) if plan_retention else None

    # Assemble raw voice & polish with broadcast EQ/compression
    raw_voice = np.zeros((total_samples, 2), dtype=np.float32)
    for st_i, pcm in voice_segments:
        en_i = min(total_samples, st_i + pcm.shape[0])
        if en_i > st_i:
            raw_voice[st_i:en_i] += pcm[: en_i - st_i]
    del voice_segments

    raw_voice_wav = _write_wav_stereo_int16(audio_dir / "voice_raw.wav", raw_voice)
    del raw_voice
    voice_wav = _polish_voice_broadcast(raw_voice_wav, audio_dir / "voice_en.wav")
    raw_voice_wav.unlink(missing_ok=True)
    voice_polished = _read_wav_stereo_float32(voice_wav)
    if voice_polished.shape[0] < total_samples:
        voice_polished = np.pad(voice_polished, ((0, total_samples - voice_polished.shape[0]), (0, 0)))
    else:
        voice_polished = voice_polished[:total_samples]

    # Helper to resolve time anchors (either numeric sec or `after_line:<id>` / `word:<substring>`)
    line_map = {b["line_id"]: b for b in beat_timings}
    chapter_map = {chapter["chapter_id"]: chapter for chapter in chapter_timings}

    def resolve_time(spec_val: Any) -> float:
        if isinstance(spec_val, (int, float)):
            return float(spec_val)
        s = str(spec_val or "0")
        if s.startswith(("chapter_start:", "chapter_end:")):
            anchor, chapter_id = s.split(":", 1)
            field = "start_sec" if anchor == "chapter_start" else "end_sec"
            return float(chapter_map[chapter_id][field])
        if s.startswith("line_start:"):
            return float(line_map[s.split(":", 1)[1]]["voice_start_sec"])
        if s.startswith("line_end:"):
            return float(line_map[s.split(":", 1)[1]]["voice_end_sec"])
        if s.startswith("segment_end:"):
            return float(line_map[s.split(":", 1)[1]]["segment_end_sec"])
        if s.startswith("line_word:"):
            parts = s.split(":", 2)
            if len(parts) == 3:
                lid, needle = parts[1], parts[2].lower().strip()
                for w in (line_map.get(lid) or {}).get("words") or []:
                    if needle in w["word"].lower():
                        return float(w["start_sec"])
                if lid in line_map:
                    return float(line_map[lid]["voice_start_sec"])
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
        slot = str(cue.get("slot") or "")
        if not slot and cue.get("mood"):
            slot = resolve_music_slot_for_mood(str(cue["mood"]), script_spec.get("genreProfile"))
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
        raw_seek = cue.get("trackSeekSec") if cue.get("trackSeekSec") is not None else cue.get("seekSec", 0.0)
        seek_i = int(round(max(0.0, float(raw_seek or 0.0)) * SR))
        if seek_i < track_pcm.shape[0]:
            track_pcm = track_pcm[seek_i:]

        seg_len = int(round((en_s - st_s) * SR))
        seg = _loop_music_bed(track_pcm, seg_len)

        # v14 Audible Music Law: RMS-normalize raw CC0/CC-BY music segments to -15.5 dBFS BEFORE gainDb
        # so quiet classical/ambient files stay audible while energetic beats never overpower VO!
        seg_rms = float(np.sqrt(np.mean(seg ** 2))) if seg.size > 0 else 0.0
        if seg_rms > 1e-5:
            target_rms = float(10.0 ** (-15.5 / 20.0))
            norm_gain = min(target_rms / seg_rms, 0.88 / max(1e-5, float(np.max(np.abs(seg)))))
            seg = seg * norm_gain

        # Equal-power cosine fade-in / fade-out shaping (eliminates jarring energy dips on cue switches!)
        fi = min(int(round(float(cue.get("fadeInSec", 0.55)) * SR)), seg_len // 2)
        fo = min(int(round(float(cue.get("fadeOutSec", 0.65)) * SR)), seg_len // 2)
        if fi > 0:
            ramp_in = np.sin(np.linspace(0.0, np.pi * 0.5, fi, dtype=np.float32))
            seg[:fi] *= ramp_in[:, None]
        if fo > 0:
            ramp_out = np.cos(np.linspace(0.0, np.pi * 0.5, fo, dtype=np.float32))
            seg[-fo:] *= ramp_out[:, None]

        gain_lin = float(10.0 ** (float(cue.get("gainDb", -9.0)) / 20.0))
        st_i = int(round(st_s * SR))
        en_i = min(total_samples, st_i + seg.shape[0])
        music_bus[st_i:en_i] += seg[: en_i - st_i] * gain_lin

    # Sidechain-like O(N) ducking driven by polished voice (v24.0 Audible Score Law: -7.5 dB under VO, fast 260ms bloom in beat breaths!)
    raw_duck = float(script_spec.get("musicDuckDb", -7.5))
    duck_db = raw_duck if script_spec.get("forceDeepDuck") else max(-9.0, raw_duck)
    duck_env = _compute_fast_ducking_gain(voice_polished, duck_db=duck_db, attack_sec=0.045, release_sec=0.26)

    # Apply explicit Hard Silence Drops (EmpLemon / Johnny Harris tension cuts!)
    silence_env = np.ones((total_samples,), dtype=np.float32)
    resolved_silences: list[dict[str, float]] = []
    authored_drops = script_spec.get("hardSilenceDrops") or []
    planned_drops = (visual_plan or {}).get("hardSilenceDrops", [])
    chapter_drops = [{"start": start, "durationSec": end - start} for start, end in chapter_pauses]
    for drop in [*authored_drops, *planned_drops, *chapter_drops]:
        ds = max(0.0, resolve_time(drop["start"]) + float(drop.get("startOffsetSec", 0.0)))
        if "end" in drop:
            de = resolve_time(drop["end"]) + float(drop.get("endOffsetSec", 0.0))
        else:
            de = ds + float(drop.get("durationSec", 0.45))
        de = min(total_sec, de)
        if de <= ds:
            continue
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

    music_bus *= (duck_env * silence_env)[:, None]
    del duck_env
    music_shaped = music_bus
    del music_bus

    # Herman Huang VO Presence Carving: carve 1.2–3.0kHz (-3.5dB) out of music bus so voice cuts through energetic beats!
    if max(abs(np.min(music_shaped)), np.max(music_shaped)) > 1e-4:
        tmp_mus_in = _write_wav_stereo_int16(audio_dir / "_mus_precarve.wav", music_shaped)
        tmp_mus_out = audio_dir / "_mus_carved.wav"
        ffmpeg = find_ffmpeg()
        cproc = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(tmp_mus_in),
                "-af", "equalizer=f=2200:width_type=o:width=1.4:g=-2.5",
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

    # 3. Bus 4: Environmental Ambience / Room Tone Layer (v13 6-Stem: supports `keepThroughSilence` so room stays alive!)
    ambience_bus = np.zeros((total_samples, 2), dtype=np.float32)
    room_tone_bus = np.zeros((total_samples, 2), dtype=np.float32)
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
        raw_amb_seek = amb.get("trackSeekSec") if amb.get("trackSeekSec") is not None else amb.get("seekSec", 0.0)
        seek_i = int(round(max(0.0, float(raw_amb_seek or 0.0)) * SR))
        if seek_i < amb_pcm.shape[0]:
            amb_pcm = amb_pcm[seek_i:]
        seg_len = int(round((en_s - st_s) * SR))
        seg = _loop_music_bed(amb_pcm, seg_len)
        # v24.0 Audible Ambience Law: RMS-normalize raw environmental beds to -18.0 dBFS BEFORE gainDb
        # (fixes -37.6 dB forest birds dropping to -58.6 dB dead silence!)
        amb_rms = float(np.sqrt(np.mean(seg ** 2))) if seg.size > 0 else 0.0
        if amb_rms > 1e-5:
            amb_target = float(10.0 ** (-18.0 / 20.0))
            amb_gain = min(amb_target / amb_rms, 0.85 / max(1e-5, float(np.max(np.abs(seg)))))
            seg = seg * amb_gain
        fi = min(int(round(float(amb.get("fadeInSec", 0.35)) * SR)), seg_len // 2)
        fo = min(int(round(float(amb.get("fadeOutSec", 0.35)) * SR)), seg_len // 2)
        if fi > 0:
            seg[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        if fo > 0:
            seg[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
        gain_lin = float(10.0 ** (float(amb.get("gainDb", -26.0)) / 20.0))
        st_i = int(round(st_s * SR))
        en_i = min(total_samples, st_i + seg.shape[0])
        if amb.get("keepThroughSilence", False):
            room_tone_bus[st_i:en_i] += seg[: en_i - st_i] * gain_lin
        else:
            ambience_bus[st_i:en_i] += seg[: en_i - st_i] * gain_lin
        resolved_ambience.append({
            "slot": slot,
            "start_sec": round(st_s, 3),
            "end_sec": round(en_s, 3),
            "gain_db": float(amb.get("gainDb", -26.0)),
            "keepThroughSilence": bool(amb.get("keepThroughSilence", False)),
        })

    amb_duck = _compute_fast_ducking_gain(voice_polished, duck_db=-4.5, attack_sec=0.08, release_sec=0.40)
    ambience_bus *= (amb_duck * silence_env)[:, None]
    room_tone_bus *= amb_duck[:, None]
    del amb_duck, silence_env

    # 4. Layer Real Broadcast Foley SFX with Organic Room Glue, Micro-Humanization & Restraint Discipline
    sfx_bus = np.zeros((total_samples, 2), dtype=np.float32)
    resolved_sfx: list[dict[str, Any]] = []
    raw_sfx_cues = list(script_spec.get("sfxCues") or [])
    max_sfx_allowed = max(4, int(round(total_sec / 9.0)))
    if not script_spec.get("allowDenseSfx", False) and len(raw_sfx_cues) > max_sfx_allowed:
        # Keep evenly spaced + structural cues rather than bombarding like a CapCut AI template
        step = len(raw_sfx_cues) / float(max_sfx_allowed)
        raw_sfx_cues = [raw_sfx_cues[min(len(raw_sfx_cues) - 1, int(i * step))] for i in range(max_sfx_allowed)]

    slot_hit_counts: dict[str, int] = {}

    def _stamp_sfx(
        slot_name: str,
        at_sec: float,
        gain_db: float,
        *,
        climax_impact: bool = False,
        custom_path: str | None = None,
    ) -> None:
        if custom_path:
            local_p = Path(custom_path)
            if not local_p.is_absolute():
                local_p = project_dir / local_p
            if not local_p.exists():
                local_p = ROOT / custom_path
            wav_tmp = audio_dir / f"_custom_sfx_{abs(hash(str(local_p))) % 1000000}.wav"
            if not wav_tmp.exists():
                subprocess.run(
                    [FFMPEG_BIN, "-y", "-i", str(local_p), "-ac", "2", "-ar", str(SR), "-t", "2.5", str(wav_tmp)],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            clip = _read_wav_stereo_float32(wav_tmp)
        else:
            meta_s = fetch_verified_studio_audio(slot_name)
            if slot_name not in seen_slots:
                audio_credits.append(meta_s)
                seen_slots.add(slot_name)
            clip = _read_wav_stereo_float32(ROOT / meta_s["local_wav_path"])
        if clip.size == 0:
            return
        # Guard against silent/dead noise-floor samples (never amplify -75dB quantization hiss!)
        rms = float(np.sqrt(np.mean(clip ** 2)))
        peak = float(np.max(np.abs(clip)))
        if rms < 10.0 ** (SFX_MIN_MEAN_DB / 20.0):
            return
        # v24.0 RMS-Aware Organic Foley Punch: normalize active RMS to -11.5 dBFS (soft-limited at 0.95 peak)
        # so high-crest physical foley (hammers, footsteps, rustle, wind) stays unmistakable beside VO!
        target_sfx_rms = float(10.0 ** (-11.5 / 20.0))
        rms_scale = min(target_sfx_rms / max(1e-5, rms), (2.2 / max(1e-5, peak)))
        clip = np.tanh((clip * rms_scale) * 1.15) / np.tanh(1.15)
        new_peak = float(np.max(np.abs(clip)))
        if new_peak > 0.95:
            clip = clip * (0.95 / new_peak)

        # Deterministic micro-humanization on repeated hits (prevents robotic copy-pasted AI sample repetition!)
        hit_idx = slot_hit_counts.get(slot_name, 0)
        slot_hit_counts[slot_name] = hit_idx + 1
        if hit_idx > 0 and clip.shape[0] > 64:
            rate = 1.0 + (((hit_idx * 37) % 5) - 2) * 0.012  # +/- 2.4% subtle organic pitch/speed variance
            new_len = max(32, int(round(clip.shape[0] / rate)))
            xp = np.linspace(0.0, 1.0, clip.shape[0], dtype=np.float32)
            xq = np.linspace(0.0, 1.0, new_len, dtype=np.float32)
            clip = np.stack([np.interp(xq, xp, clip[:, 0]), np.interp(xq, xp, clip[:, 1])], axis=1).astype(np.float32)
            gain_db += (((hit_idx * 19) % 3) - 1) * 0.9

        # Subtle cohesive room early-reflection glue (18ms & 34ms damped tail) so foley lives in the VO room
        pad_n = int(round(0.05 * SR))
        glued = np.pad(clip, ((0, pad_n), (0, 0)))
        d1, d2 = int(round(0.018 * SR)), int(round(0.034 * SR))
        glued[d1:d1 + clip.shape[0], 0] += clip[:, 1] * 0.11
        glued[d1:d1 + clip.shape[0], 1] += clip[:, 0] * 0.11
        glued[d2:d2 + clip.shape[0]] += clip * 0.055

        # Documentary restraint ceiling: tactile & organic under VO, never screaming at -7dB!
        max_db = CLIMAX_SFX_MAX_GAIN_DB if climax_impact else SFX_MAX_GAIN_DB
        clamped_db = min(max_db, float(gain_db))
        g_lin = float(10.0 ** (clamped_db / 20.0))
        st_idx = int(round(max(0.0, at_sec) * SR))
        en_idx = min(total_samples, st_idx + glued.shape[0])
        if en_idx > st_idx:
            sfx_bus[st_idx:en_idx] += glued[: en_idx - st_idx] * g_lin
        resolved_sfx.append({"slot": slot_name, "at_sec": round(max(0.0, at_sec), 3), "gain_db": round(clamped_db, 1)})

    pre_lead_slots = {"clean-whoosh", "whoosh-high", "paper-rustle", "riser-tension"}
    last_sfx_time = -99.0
    min_sfx_gap = 0.45 if script_spec.get("allowDenseSfx", False) else 1.5
    for sfx in raw_sfx_cues:
        slot_name = str(sfx.get("slot") or "")
        stack = sfx.get("stack")
        climax_flag = bool(sfx.get("climaxImpact", False))
        # v11.0 Audio-Leads-Video Law: transition SFX automatically fire 3-4 frames (-0.14s) before the visual cut!
        default_pre = 0.14 if (slot_name in pre_lead_slots or stack in ("transition-3band", "impact-3band")) else 0.0
        pre_lead = float(sfx.get("preLeadSec", default_pre))
        t_s = max(0.0, resolve_time(sfx["at"]) + float(sfx.get("offsetSec", 0.0)) - pre_lead)
        if not climax_flag and (t_s - last_sfx_time) < min_sfx_gap:
            continue
        last_sfx_time = t_s
        base_db = float(sfx.get("gainDb", -17.0))
        riser_lead = float(sfx.get("riserLeadSec", 0.0))
        if riser_lead > 0.05:
            _stamp_sfx("riser-tension", max(0.0, t_s - riser_lead), base_db - 4.0)

        if stack == "impact-3band":
            _stamp_sfx("low-thump", t_s, base_db - 1.0, climax_impact=climax_flag)
            _stamp_sfx("clean-whoosh", max(0.0, t_s - 0.04), base_db - 4.5)
        elif stack == "transition-3band":
            _stamp_sfx("low-thump", t_s, base_db - 3.5, climax_impact=climax_flag)
            _stamp_sfx("paper-rustle", max(0.0, t_s - 0.03), base_db - 4.0)
        else:
            _stamp_sfx(
                str(sfx.get("slot") or "custom-sfx"),
                t_s,
                base_db,
                climax_impact=climax_flag,
                custom_path=str(sfx["path"]) if sfx.get("path") else None,
            )

    music_shaped += ambience_bus
    music_shaped += sfx_bus
    del ambience_bus
    me_stem = music_shaped
    # Smooth 60ms edge ramp on music drops so silence feels intentional (not abrupt digital cut), while keeping room_tone alive!
    for drop in [*planned_drops, *chapter_drops]:
        start = max(0, round(float(drop["start"]) * SR))
        end = min(total_samples, round((float(drop["start"]) + drop["durationSec"]) * SR))
        tail_n = min(int(round(0.08 * SR)), max(0, end - start))
        if tail_n > 0:
            me_stem[start:start + tail_n] *= np.linspace(1.0, 0.0, tail_n, dtype=np.float32)[:, None]
        if end > start + tail_n:
            me_stem[start + tail_n:end] = 0.0
    # Dip persistent room tone slightly during planned dramatic drops so dynamic LRA breathes cleanly (>3.5 LU)!
    for drop in planned_drops:
        start = max(0, round(float(drop["start"]) * SR))
        end = min(total_samples, round((float(drop["start"]) + drop["durationSec"]) * SR))
        if end > start:
            room_tone_bus[start:end] *= 0.28
    # Add persistent low-level room tone (kept out of hard mid-roll chapter pauses)
    for drop in chapter_drops:
        start = max(0, round(float(drop["start"]) * SR))
        end = min(total_samples, round((float(drop["start"]) + drop["durationSec"]) * SR))
        room_tone_bus[start:end] = 0.0
    me_stem += room_tone_bus
    del room_tone_bus
    for start, end in chapter_pauses:
        voice_polished[round(start * SR):round(end * SR)] = 0.0
    if chapter_pauses:
        _write_wav_stereo_int16(voice_wav, voice_polished)

    me_wav = _write_wav_stereo_int16(audio_dir / "me_stem.wav", me_stem)
    vo_rms_db = round(float(20.0 * np.log10(max(1e-6, float(np.sqrt(np.mean(voice_polished ** 2)))))), 1)
    me_rms_db = round(float(20.0 * np.log10(max(1e-6, float(np.sqrt(np.mean(me_stem ** 2)))))), 1)
    voice_polished += me_stem
    raw_master_wav = _write_wav_stereo_int16(audio_dir / "master_raw.wav", voice_polished)
    target_lufs = float(script_spec.get("masterTargetLufs", -15.0))
    target_lra = float(script_spec.get("masterTargetLra", 11.0))
    master_wav = _master_loudnorm(raw_master_wav, audio_dir / "master_en.wav", target_lufs=target_lufs, true_peak=-1.5, lra=target_lra)
    raw_master_wav.unlink(missing_ok=True)

    radio_cut = {
        "totalDurationSec": round(total_sec, 3),
        "ttsProvidersUsed": sorted(tts_providers),
        "wordTimingSource": "estimated-gemini-audio" if "gemini-tts" in tts_providers else "provider",
        "ttsRequestMode": "single_request" if single_request else "per_line",
        "voiceRmsDb": vo_rms_db,
        "meStemRmsDb": me_rms_db,
        "musicToVoiceDeltaDb": round(me_rms_db - vo_rms_db, 1),
        "voiceWavPath": str(voice_wav.relative_to(ROOT)),
        "meStemWavPath": str(me_wav.relative_to(ROOT)),
        "masterWavPath": str(master_wav.relative_to(ROOT)),
        "beats": beat_timings,
        "allWords": all_words,
        "hardSilenceDrops": resolved_silences,
        "ambienceCuesResolved": resolved_ambience,
        "sfxCuesResolved": resolved_sfx,
        "audioCredits": audio_credits,
        **({"chapters": chapter_timings, **midroll_metadata} if chapter_timings else {}),
        **({"visualCutPlan": visual_plan} if visual_plan else {}),
    }
    (project_dir / "radio_cut.json").write_text(json.dumps(radio_cut, ensure_ascii=False, indent=2), encoding="utf-8")
    return radio_cut
