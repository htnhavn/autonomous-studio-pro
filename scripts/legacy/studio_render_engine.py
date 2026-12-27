#!/usr/bin/env python3
"""
@file studio_render_engine.py
@description Brief-driven deterministic render engine for Autonomous Studio Pro.

The AI director writes a `DirectorBrief` JSON (research, script, shot choices,
effects, pacing, grade). This engine does the deterministic work: bone-accurate
rig animation, frame-accurate karaoke captions, real-asset compositing, shot
effects, color grading, audio mixing (ElevenLabs voice + ducked music + EBU R128)
and H.264 encoding.

Design rules
------------
* Everything is a pure function of (brief, time) — no randomness without a seed.
* No network calls except the optional ElevenLabs TTS request.
* Missing API key never breaks a render: it falls back to a music bed and says so.
* The engine never invents content; it only renders what the brief specifies.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from studio_common import (
    load_studio_font,
    resolve_portable_path,
    to_portable_path,
)


def _load_dotenv() -> None:
    """Load key=value secrets from gitignored `.env` into os.environ if not already set."""
    env_file = ROOT_DIR / ".env"
    if not env_file.is_file():
        return
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v and k not in os.environ:
                os.environ[k] = v
    except Exception:
        pass


_load_dotenv()

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

_FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def _font_candidates(style: str) -> list[str]:
    mac = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    ]
    win = [
        str(_FONT_DIR / "arialbd.ttf"),
        str(_FONT_DIR / "arial.ttf"),
        str(_FONT_DIR / "segoeuib.ttf"),
        str(_FONT_DIR / "segoeui.ttf"),
        str(_FONT_DIR / "timesbd.ttf"),
        str(_FONT_DIR / "times.ttf"),
        str(_FONT_DIR / "georgiab.ttf"),
        str(_FONT_DIR / "georgia.ttf"),
        str(_FONT_DIR / "impact.ttf"),
        str(_FONT_DIR / "consolab.ttf"),
        str(_FONT_DIR / "consola.ttf"),
        str(_FONT_DIR / "tahomabd.ttf"),
        str(_FONT_DIR / "tahoma.ttf"),
    ]
    linux = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    order = {
        "display": [win[8], win[0], win[2], win[6], *mac, *linux],
        "sans": [win[0], win[2], win[1], win[3], *mac, *linux],
        "serif": [win[4], win[5], win[0], *mac, *linux],
        "mono": [win[9], win[10], win[11], *mac, *linux],
    }
    return order.get(style, order["sans"])


def load_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    for path in _font_candidates(style):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)  # type: ignore[call-arg]
    except TypeError:
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# FFmpeg discovery
# ---------------------------------------------------------------------------

_FFMPEG_CACHE: str | None = None


def find_ffmpeg() -> str | None:
    """Find a working ffmpeg binary: env override, PATH, Playwright cache, repo."""
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is not None:
        return _FFMPEG_CACHE or None

    candidates: list[str] = []
    env = os.environ.get("FFMPEG_BIN")
    if env:
        candidates.append(env)
    which = shutil.which("ffmpeg")
    if which:
        candidates.append(which)
    candidates += [
        str(Path.home() / ".local" / "bin" / "ffmpeg.exe"),
        str(Path.home() / ".local" / "bin" / "ffmpeg"),
    ]

    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates += sorted(
            str(p) for p in Path(local).glob("ms-playwright/ffmpeg-*/ffmpeg-win64.exe")
        )
    candidates += [
        str(ROOT_DIR / "dist-native" / "ffmpeg.exe"),
        str(ROOT_DIR / "native" / "ffmpeg.exe"),
        str(ROOT_DIR / "references" / "Clypra" / "src-tauri" / "bin" / "ffmpeg-x86_64-pc-windows-msvc.exe"),
    ]

    for candidate in candidates:
        if not candidate or not Path(candidate).exists():
            continue
        try:
            subprocess.run(
                [candidate, "-hide_banner", "-version"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=15,
            )
            _FFMPEG_CACHE = candidate
            return candidate
        except Exception:
            continue
    _FFMPEG_CACHE = ""
    return None


# ---------------------------------------------------------------------------
# Brief compilation
# ---------------------------------------------------------------------------

WORDS_PER_SECOND = {
    "economics-stickman": 2.8,
    "universe-cosmic": 2.8,
    "lore-chronicle": 2.8,
    "vox-documentary": 3.3,
    "pixel-retro-arcade": 3.4,
    "sketch-economics-essay": 2.9,
    "editorial-documentary": 3.0,
}

EMPHASIS_HINTS = (
    "không", "chỉ", "nhưng", "vì", "sụp", "khủng hoảng", "triều", "ngập",
    "nguy hiểm", "bí mật", "sự thật", "miễn phí", "zero", "never", "only",
    "crash", "collapse", "free", "why", "how",
)


@dataclass
class CompiledWord:
    word: str
    start_sec: float
    end_sec: float
    is_keyword: bool


@dataclass
class CompiledScene:
    index: int
    raw: dict
    start_sec: float
    duration_sec: float
    words: list[CompiledWord] = field(default_factory=list)

    @property
    def end_sec(self) -> float:
        return self.start_sec + self.duration_sec

    @property
    def narration(self) -> str:
        return str(self.raw.get("narration", "")).strip()


@dataclass
class CompiledBrief:
    raw: dict
    scenes: list[CompiledScene]
    total_duration_sec: float
    fps: int
    width: int
    height: int
    genre: str
    voice_envelope: tuple[float, ...] = ()


def _is_keyword_word(raw: str) -> bool:
    cleaned = "".join(ch for ch in raw.lower() if ch.isalnum())
    if not cleaned:
        return False
    if len(cleaned) >= 9:
        return True
    return any(hint in cleaned for hint in EMPHASIS_HINTS)


def build_word_timings(narration: str, start_sec: float, duration_sec: float) -> list[CompiledWord]:
    words = [w for w in narration.split() if w]
    if not words:
        return []
    weights = [0.6 + min(2.4, len(w) / 5.0) for w in words]
    total = sum(weights)
    out: list[CompiledWord] = []
    cursor = start_sec
    for idx, (word, weight) in enumerate(zip(words, weights)):
        span = (weight / total) * duration_sec
        end = start_sec + duration_sec if idx == len(words) - 1 else cursor + span
        out.append(CompiledWord(word, cursor, end, _is_keyword_word(word)))
        cursor = end
    return out


def compile_brief(brief: dict) -> CompiledBrief:
    meta = brief.get("meta", {})
    genre = str(meta.get("genreKit", "economics-stickman"))
    fps = int(meta.get("fps", 30) or 30)
    width = int(meta.get("widthPx", 1280) or 1280)
    height = int(meta.get("heightPx", 720) or 720)
    wps = WORDS_PER_SECOND.get(genre, 2.8)

    scenes: list[CompiledScene] = []
    cursor = 0.0
    for idx, raw in enumerate(brief.get("scenes", [])):
        narration = str(raw.get("narration", "")).strip()
        words = len(narration.split()) if narration else 0
        derived = (words / wps) if words else 3.0
        explicit = raw.get("durationSec")
        duration = float(explicit) if explicit is not None else derived
        duration = max(1.2, min(30.0, round(duration, 2)))
        scene = CompiledScene(index=idx, raw=raw, start_sec=round(cursor, 3), duration_sec=duration)
        scene.words = build_word_timings(narration, scene.start_sec, duration)
        scenes.append(scene)
        cursor += duration

    return CompiledBrief(
        raw=brief,
        scenes=scenes,
        total_duration_sec=round(cursor, 3),
        fps=fps,
        width=width,
        height=height,
        genre=genre,
    )


def validate_brief(brief: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(brief, dict):
        return ["Brief must be a JSON object."]
    meta = brief.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta: missing")
    else:
        for key in ("title", "genreKit", "fps", "widthPx", "heightPx"):
            if not meta.get(key):
                errors.append(f"meta.{key}: required")
    scenes = brief.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes: at least one scene required")
        return errors
    for i, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"scenes[{i}]: must be an object")
            continue
        if not str(scene.get("narration", "")).strip():
            errors.append(f"scenes[{i}].narration: required for captions/TTS")
        is_sketch = bool(scene.get("sketchScene")) or (
            isinstance(meta, dict) and meta.get("genreKit") == "sketch-economics-essay"
        )
        is_doc = bool(scene.get("docScene")) or (
            isinstance(meta, dict) and meta.get("genreKit") == "editorial-documentary"
        )
        if is_doc:
            ds = scene.get("docScene")
            if not isinstance(ds, dict) or not ds.get("layout"):
                errors.append(f"scenes[{i}].docScene.layout: required for editorial-documentary")
        elif is_sketch:
            sk = scene.get("sketchScene")
            if not isinstance(sk, dict) or not sk.get("template"):
                errors.append(f"scenes[{i}].sketchScene.template: required for sketch-economics-essay")
        else:
            if not scene.get("cameraRig"):
                errors.append(f"scenes[{i}].cameraRig: required")
            if not scene.get("backdrop"):
                errors.append(f"scenes[{i}].backdrop: required")
            if not scene.get("actors"):
                errors.append(f"scenes[{i}].actors: at least one actor required")
    return errors


def audit_brief_quality(brief: dict) -> list[str]:
    """Return non-blocking structural & editorial quality warnings (100% topic-agnostic)."""
    warnings: list[str] = []
    scenes = brief.get("scenes") or []
    if not isinstance(scenes, list) or not scenes:
        return warnings

    genre = str((brief.get("meta") or {}).get("genreKit") or "")
    has_audio_groups = any(str(s.get("audioGroup") or s.get("narrationGroup") or "").strip() for s in scenes if isinstance(s, dict))
    if len(scenes) >= 10 and not has_audio_groups and genre in ("editorial-documentary", "sketch-economics-essay"):
        warnings.append(
            "pacing: >=10 scenes with no `audioGroup` — consider grouping 2-3 visual cuts per spoken beat to avoid uniform sentence pauses."
        )

    stamp_count = 0
    prev_sig = None
    seen_titles: set[str] = set()
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        ds = sc.get("docScene") or {}
        sk = sc.get("sketchScene") or {}
        lay = str(ds.get("layout") or sk.get("template") or "")
        th = str(ds.get("theme") or sk.get("mood") or "")
        sig = (lay, th)
        if lay and prev_sig == sig:
            warnings.append(f"scenes[{i}]: repeats identical layout+theme `{lay}/{th}` back-to-back.")
        prev_sig = sig

        title = str(ds.get("title") or sk.get("title") or sk.get("header") or "").strip().lower()
        if title:
            if title in seen_titles:
                warnings.append(f"scenes[{i}]: duplicate on-screen title `{title}`.")
            seen_titles.add(title)

        if ds.get("stamp") or (ds.get("left") or {}).get("stamp") or (ds.get("right") or {}).get("stamp") or sk.get("stamp"):
            stamp_count += 1

        if ds.get("layout") == "data-chart" and ds.get("chartType") in ("stacked", "bar") and not ds.get("unit"):
            # Only warn if values aren't already percentage-labeled
            bars = ds.get("bars") or []
            all_pct = bool(bars) and all("%" in str(b.get("valueLabel", "")) for b in bars)
            if not all_pct:
                warnings.append(f"scenes[{i}]: data-chart missing explicit `unit` label (avoid unitless numbers).")

        # Check for non-portable OS-specific absolute paths in asset slots
        for cand_a in (sc.get("asset"), ds.get("asset"), (ds.get("left") or {}).get("asset"), (ds.get("right") or {}).get("asset")):
            if isinstance(cand_a, dict):
                ap = str(cand_a.get("path") or "")
                if (":\\" in ap) or ap.startswith(("/Users/", "/home/", "C:/", "D:/", "E:/")):
                    warnings.append(f"scenes[{i}]: asset path `{ap}` is OS-absolute; run `hunt-assets` to normalize to portable relative path.")

    if len(scenes) >= 6 and (stamp_count / float(len(scenes))) > 0.35:
        warnings.append(f"visual: {stamp_count}/{len(scenes)} scenes use stamps (>35%); reserve stamps for key emphasis beats only.")

    return warnings


# ---------------------------------------------------------------------------
# Camera rigs (mirrors packages/stage-engine/src/camera-choreography.ts)
# ---------------------------------------------------------------------------

@dataclass
class CameraFrame:
    zoom: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    rotation_deg: float = 0.0
    tilt_x_deg: float = 0.0
    tilt_y_deg: float = 0.0
    vignette: float = 0.15


def _smoothstep(p: float) -> float:
    return p * p * (3 - 2 * p)


def evaluate_camera(preset: str, p: float, t: float) -> CameraFrame:
    p = max(0.0, min(1.0, p))
    s = _smoothstep(p)
    ease_out_expo = 1.0 if p >= 1 else 1 - math.pow(2, -10 * p)
    cam = CameraFrame()

    if preset == "dolly-push-cosmic":
        cam.zoom = 1.0 + p * 0.28
        cam.vignette = 0.35
    elif preset == "dolly-pull-reveal":
        cam.zoom = 1.45 - s * 0.45
        cam.vignette = 0.25
    elif preset == "multiplane-parallax-drift":
        cam.zoom = 1.12
        cam.pan_x = -0.15 + p * 0.3
        cam.pan_y = math.sin(t * 0.8) * 0.03
        cam.tilt_y_deg = -6 + p * 12
    elif preset == "whiteboard-pan-left-to-right":
        cam.zoom = 1.18
        cam.pan_x = -0.25 + s * 0.5
    elif preset == "crash-zoom-actor-face":
        shake = math.sin(t * 45) * 0.015 if p < 0.25 else 0.0
        cam.zoom = 1.0 + ease_out_expo * 0.65
        cam.pan_x = -0.18 + shake
        cam.pan_y = -0.12 - shake
        cam.rotation_deg = shake * 40
        cam.vignette = 0.4
    elif preset == "spotlight-dark-focus":
        cam.zoom = 1.15
        cam.vignette = 0.85
    elif preset == "isometric-tactical-tilt":
        cam.zoom = 1.1 + p * 0.1
        cam.tilt_x_deg = 28
        cam.tilt_y_deg = -8 + p * 16
        cam.vignette = 0.45
    elif preset == "handheld-documentary-float":
        cam.zoom = 1.05
        cam.pan_x = math.sin(t * 1.7) * 0.02
        cam.pan_y = math.cos(t * 2.3) * 0.015
        cam.rotation_deg = math.sin(t * 1.1) * 0.6
    elif preset == "split-screen-versus-duel":
        cam.zoom = 1.15
        cam.pan_x = math.sin(t * 0.5) * 0.05
        cam.tilt_y_deg = 12 * (-1 if p > 0.5 else 1)
        cam.vignette = 0.5
    elif preset == "vertigo-contra-zoom":
        cam.zoom = 1.0 + p * 0.4
        cam.vignette = 0.3 + p * 0.3
    elif preset == "whip-pan-target-snap":
        cam.zoom = 1.1
        cam.pan_x = (1 - ease_out_expo) * -0.6
    elif preset == "vox-map-flyover-topdown":
        cam.zoom = 1.22 - s * 0.12
        cam.pan_x = math.sin(t * 0.35) * 0.04
        cam.pan_y = -0.18 + s * 0.28
        cam.tilt_x_deg = 52 + s * 8
        cam.tilt_y_deg = -6 + s * 6
        cam.vignette = 0.4
    elif preset == "vox-schematic-push":
        cam.zoom = 1.0 + s * 0.35
        cam.pan_x = 0.05 - s * 0.1
        cam.pan_y = -0.06 + s * 0.08
        cam.vignette = 0.3
    elif preset == "pixel-side-scroll-lock":
        cam.zoom = 1.1
        cam.pan_x = -0.3 + s * 0.6
        cam.tilt_x_deg = 8
        cam.vignette = 0.1
    elif preset == "pixel-crash-zoom-8bit":
        step = min(5, int(p * 6)) / 10.0
        cam.zoom = 1.0 + step
        cam.vignette = 0.12
    return cam


# ---------------------------------------------------------------------------
# Puppet rig (mirrors packages/stage-engine/src/puppet-rig.ts)
# ---------------------------------------------------------------------------

DEFAULT_POSE = {
    "root_x": 0.0,
    "root_y": 0.0,
    "squash_x": 1.0,
    "stretch_y": 1.0,
    "torso_lean": 0.0,
    "head_tilt": 0.0,
    "shoulder_l": -25.0,
    "elbow_l": -20.0,
    "shoulder_r": 25.0,
    "elbow_r": 20.0,
    "hip_l": -8.0,
    "knee_l": 0.0,
    "hip_r": 8.0,
    "knee_r": 0.0,
    "mouth": 0.35,
    "emote": "",
}


def evaluate_move_set(move_set: str, t: float, amplitude: float = 0.35) -> dict:
    breathe = math.sin(t * 2.5)
    fast = math.sin(t * 12.0)
    med = math.sin(t * 5.0)
    mouth = min(1.0, max(0.0, amplitude * 1.4))
    pose = dict(DEFAULT_POSE)
    pose.update(
        {
            "root_y": breathe * 2,
            "stretch_y": 1.0 + breathe * 0.015,
            "head_tilt": math.sin(t * 1.8) * 3,
            "mouth": mouth,
        }
    )

    if move_set == "talk-explain-gestures":
        pose.update(
            torso_lean=math.sin(t * 3.0) * 4,
            head_tilt=math.sin(t * 4.5) * 6,
            shoulder_l=-45 + med * 25,
            elbow_l=-50 + math.cos(t * 5.0) * 20,
            shoulder_r=55 + math.cos(t * 4.0) * 30,
            elbow_r=-65 + med * 25,
        )
    elif move_set == "point-at-chart-high":
        pose.update(
            torso_lean=-6,
            head_tilt=-15 + breathe * 3,
            shoulder_l=-30,
            elbow_l=-15,
            shoulder_r=135 + math.sin(t * 6.0) * 8,
            elbow_r=-10,
            emote="📈",
        )
    elif move_set == "panic-head-grab":
        pose.update(
            root_y=abs(fast) * -8,
            squash_x=1.0 + fast * 0.05,
            stretch_y=1.0 - fast * 0.05,
            torso_lean=fast * 8,
            head_tilt=fast * 12,
            shoulder_l=-140,
            elbow_l=-110,
            shoulder_r=140,
            elbow_r=110,
            hip_l=-20 + fast * 10,
            hip_r=20 - fast * 10,
            emote="💦",
        )
    elif move_set == "shrug-confused":
        lift = min(1.0, (math.sin(t * 3.0) + 1) * 0.6)
        pose.update(
            head_tilt=18 * lift,
            shoulder_l=-75 * lift - 20,
            elbow_l=-85 * lift,
            shoulder_r=75 * lift + 20,
            elbow_r=85 * lift,
            emote="❓",
        )
    elif move_set == "money-printer-crank":
        pose.update(
            torso_lean=10 + fast * 3,
            shoulder_r=70 + math.sin(t * 15.0) * 45,
            elbow_r=40 + math.cos(t * 15.0) * 45,
            emote="💸",
        )
    elif move_set == "celebrate-stonks-up":
        pose.update(
            root_y=abs(math.sin(t * 7.0)) * -24,
            shoulder_l=-155 + med * 15,
            elbow_l=-20,
            shoulder_r=155 - med * 15,
            elbow_r=20,
            hip_l=-25,
            knee_l=35,
            hip_r=25,
            knee_r=-35,
            emote="🚀",
        )
    elif move_set == "float-zero-gravity":
        pose.update(
            root_x=math.sin(t * 0.9) * 18,
            root_y=math.cos(t * 1.2) * 22,
            torso_lean=math.sin(t * 0.7) * 18,
            head_tilt=math.cos(t * 1.1) * 10,
            shoulder_l=-65 + math.sin(t * 1.5) * 20,
            elbow_l=-25,
            shoulder_r=65 + math.cos(t * 1.5) * 20,
            elbow_r=25,
            hip_l=-25 + math.sin(t * 1.3) * 15,
            knee_l=30,
            hip_r=20 + math.cos(t * 1.3) * 15,
            knee_r=25,
            emote="🪐",
        )
    elif move_set == "lore-sword-raise":
        pose.update(
            torso_lean=-8,
            head_tilt=-10,
            shoulder_l=-40,
            elbow_l=-45,
            shoulder_r=145 + breathe * 5,
            elbow_r=-15,
            hip_l=-22,
            hip_r=18,
            emote="⚔️",
        )
    elif move_set == "walk-confident":
        pose.update(
            root_y=abs(med) * -6,
            torso_lean=5,
            shoulder_l=med * 35,
            elbow_l=-30,
            shoulder_r=-med * 35,
            elbow_r=-30,
            hip_l=-med * 32,
            knee_l=max(0, med * 40),
            hip_r=med * 32,
            knee_r=max(0, -med * 40),
        )
    elif move_set == "point-at-board-side":
        pose.update(
            torso_lean=-4,
            head_tilt=-8,
            shoulder_l=-20,
            elbow_l=-15,
            shoulder_r=80 + math.sin(t * 3.0) * 10,
            elbow_r=15,
        )
    elif move_set == "facepalm-disappointed":
        pose.update(
            torso_lean=12 + breathe * 2,
            head_tilt=25,
            shoulder_l=-25,
            elbow_l=-15,
            shoulder_r=135,
            elbow_r=110,
            emote="🤦",
        )
    elif move_set == "eureka-lightbulb":
        pose.update(
            torso_lean=-5,
            head_tilt=-12,
            shoulder_l=-30,
            elbow_l=-20,
            shoulder_r=160 + breathe * 4,
            elbow_r=-10,
            emote="💡",
        )
    elif move_set == "typing-furious":
        pose.update(
            torso_lean=15 + math.sin(t * 8.0) * 2,
            head_tilt=15,
            shoulder_l=-45,
            elbow_l=-85 + fast * 15,
            shoulder_r=45,
            elbow_r=85 - fast * 15,
        )
    elif move_set == "telescope-observe":
        pose.update(
            torso_lean=-10,
            head_tilt=-20,
            shoulder_l=-60,
            elbow_l=-70,
            shoulder_r=75,
            elbow_r=80,
        )
    elif move_set == "lore-scroll-read":
        pose.update(
            torso_lean=8 + breathe * 2,
            head_tilt=18,
            shoulder_l=-50,
            elbow_l=-65,
            shoulder_r=50,
            elbow_r=65,
            emote="📜",
        )
    elif move_set == "bowtie-adjust-smug":
        pose.update(
            torso_lean=-8,
            head_tilt=-5 + math.sin(t * 2.0) * 4,
            shoulder_l=-70 + med * 10,
            elbow_l=-100,
            shoulder_r=70 - med * 10,
            elbow_r=100,
        )
    elif move_set == "run-flee-danger":
        pose.update(
            root_y=abs(fast) * -14,
            torso_lean=22,
            shoulder_l=-120 + fast * 45,
            elbow_l=-60,
            shoulder_r=120 - fast * 45,
            elbow_r=60,
            hip_l=-fast * 55,
            knee_l=max(0, fast * 70),
            hip_r=fast * 55,
            knee_r=max(0, -fast * 70),
            emote="💨",
        )
    elif move_set == "vox-point-map":
        pose.update(
            torso_lean=-5,
            head_tilt=-12 + breathe * 2,
            shoulder_l=-28,
            elbow_l=-12,
            shoulder_r=118 + math.sin(t * 2.4) * 10,
            elbow_r=8,
            emote="🗺️",
        )
    elif move_set == "vox-explain-schematic":
        pose.update(
            torso_lean=4,
            head_tilt=8,
            shoulder_l=-55,
            elbow_l=-75 + med * 8,
            shoulder_r=62,
            elbow_r=78 - med * 8,
        )
    elif move_set == "pixel-hp-low-stagger":
        pose.update(
            root_x=math.sin(t * 2.2) * 10,
            root_y=abs(math.sin(t * 3.1)) * -4,
            torso_lean=16 + math.sin(t * 2.0) * 6,
            head_tilt=20 + math.sin(t * 1.7) * 8,
            shoulder_l=-35 + math.sin(t * 2.3) * 12,
            elbow_l=-25,
            shoulder_r=35 - math.sin(t * 2.3) * 12,
            elbow_r=25,
            hip_l=-14,
            hip_r=14,
            emote="💔",
        )
    elif move_set == "pixel-victory-jump":
        jump = abs(math.sin(t * 4.2))
        pose.update(
            root_y=jump * -30,
            squash_x=1.0 + math.sin(t * 4.2) * 0.08,
            stretch_y=1.0 - math.sin(t * 4.2) * 0.08,
            shoulder_l=-150,
            elbow_l=-15,
            shoulder_r=150,
            elbow_r=15,
            hip_l=-20,
            knee_l=30,
            hip_r=20,
            knee_r=-30,
            emote="⭐",
        )
    return pose


# ---------------------------------------------------------------------------
# Costumes (RIG.TSX)
# ---------------------------------------------------------------------------

COSTUMES: dict[str, dict[str, Any]] = {
    "pipHood": dict(jacket="#D32F2F", pants="#1F1E29", skin="#F5E6D3", hair="#2B1B12",
                    accent="#FFD54F", headwear="hood", rim="#FFD54F", rim_blur=6),
    "mo": dict(jacket="#5E6E46", pants="#2B2B2B", skin="#E8C4A0", hair="#3A2A1E",
               accent="#C9D6A3", headwear="curls", rim=None, rim_blur=0),
    "sis": dict(jacket="#3E8C86", pants="#1A2A28", skin="#F8D8B8", hair="#22160F",
                accent="#8FE3DA", headwear="bunches", rim=None, rim_blur=0),
    "suit": dict(jacket="#2B2F3A", pants="#1C1F26", skin="#F0D0B0", hair="#1A1410",
                 accent="#7DD3FC", headwear="suit-collar", rim=None, rim_blur=0),
    "reporter": dict(jacket="#243B53", pants="#141C24", skin="#E8C4A0", hair="#1B120C",
                     accent="#38BDF8", headwear="press-cap", rim="#38BDF8", rim_blur=5),
    "pixelHero": dict(jacket="#EAB308", pants="#7C3AED", skin="#FDE68A", hair="#111827",
                      accent="#22D3EE", headwear="pixel-helmet", rim="#22D3EE", rim_blur=4),
    "wizard": dict(jacket="#1A237E", pants="#0D47A1", skin="#E0E0E0", hair="#E5E7EB",
                   accent="#7C4DFF", headwear="wizard-hat", rim="#7C4DFF", rim_blur=8),
    "crown": dict(jacket="#7F1D1D", pants="#1C1917", skin="#F0D0B0", hair="#2A1B10",
                  accent="#FBBF24", headwear="crown", rim="#FBBF24", rim_blur=6),
}

ARCHETYPE_COSTUME = {
    "stickman-classic": "mo",
    "stickman-economist": "suit",
    "stickman-wallstreet": "suit",
    "astronaut-explorer": "suit",
    "lore-chronicler-hooded": "pipHood",
    "king-emperor-crown": "crown",
    "investigative-reporter": "reporter",
    "pixel-hero-sprite": "pixelHero",
    "mograph-wizard-npc": "wizard",
    "custom-sprite-rig": "mo",
}

ARCHETYPE_LABEL = {
    "stickman-classic": "NGƯỜI QUE",
    "stickman-economist": "CHUYÊN GIA KINH TẾ",
    "stickman-wallstreet": "DÂN PHỐ WALL",
    "astronaut-explorer": "PHI HÀNH GIA",
    "lore-chronicler-hooded": "HỌC GIẢ CỔ THƯ",
    "king-emperor-crown": "HOÀNG ĐẾ",
    "investigative-reporter": "PHÓNG VIÊN ĐIỀU TRA",
    "pixel-hero-sprite": "SPRITE ANH HÙNG",
    "mograph-wizard-npc": "PHÁP SƯ NPC",
    "custom-sprite-rig": "SPRITE TÙY CHỈNH",
}


def _rotate(dx: float, dy: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return dx * c - dy * s, dx * s + dy * c


def _skeleton_points(pose: dict, cx: float, cy: float, scale: float, flip: bool) -> dict[str, tuple[float, float]]:
    """Return joint positions in screen space. Origin is the hip."""
    s = scale
    sign = -1.0 if flip else 1.0
    lean = pose["torso_lean"]
    head_tilt = pose["head_tilt"]

    hip = (cx + pose["root_x"] * s * sign, cy + pose["root_y"] * s)
    neck_local = _rotate(0, -58 * s, lean)
    neck = (hip[0] + neck_local[0] * sign, hip[1] + neck_local[1])
    head_local = _rotate(0, -26 * s, lean + head_tilt)
    head = (neck[0] + head_local[0] * sign, neck[1] + head_local[1])

    def arm(side: str, shoulder_deg: float, elbow_deg: float):
        sx = neck[0] + (10 * s * (1 if side == "r" else -1)) * sign
        sy = neck[1] + 6 * s
        # Mirror the authored angle per side so both arms swing outward.
        ang = shoulder_deg * (1.0 if side == "l" else -1.0)
        ux, uy = _rotate(0, 34 * s, ang)
        ex = (sx + ux * sign, sy + uy)
        fx, fy = _rotate(0, 30 * s, ang + elbow_deg * (1.0 if side == "l" else -1.0))
        hand = (ex[0] + fx * sign, ex[1] + fy)
        return (sx, sy), ex, hand

    shoulder_l, elbow_l, hand_l = arm("l", pose["shoulder_l"], pose["elbow_l"])
    shoulder_r, elbow_r, hand_r = arm("r", pose["shoulder_r"], pose["elbow_r"])

    def leg(side: str, hip_deg: float, knee_deg: float):
        hx = hip[0] + (9 * s * (1 if side == "r" else -1)) * sign
        hy = hip[1]
        ang = hip_deg * (1.0 if side == "l" else -1.0)
        kx, ky = _rotate(0, 40 * s, ang)
        knee = (hx + kx * sign, hy + ky)
        fx, fy = _rotate(0, 38 * s, ang + knee_deg * (1.0 if side == "l" else -1.0))
        foot = (knee[0] + fx * sign, knee[1] + fy)
        return (hx, hy), knee, foot

    hip_l, knee_l, foot_l = leg("l", pose["hip_l"], pose["knee_l"])
    hip_r, knee_r, foot_r = leg("r", pose["hip_r"], pose["knee_r"])

    return {
        "hip": hip, "neck": neck, "head": head,
        "shoulder_l": shoulder_l, "elbow_l": elbow_l, "hand_l": hand_l,
        "shoulder_r": shoulder_r, "elbow_r": elbow_r, "hand_r": hand_r,
        "hip_l": hip_l, "knee_l": knee_l, "foot_l": foot_l,
        "hip_r": hip_r, "knee_r": knee_r, "foot_r": foot_r,
        "head_r": 22 * s,
    }


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def draw_actor(layer: Image.Image, actor: dict, t_scene: float, cam: CameraFrame,
               W: int, H: int, pixel_mode: bool = False) -> tuple[float, float, float]:
    """Draw one actor on the RGBA layer. Returns (cx, cy, head_radius) for QA."""
    draw = ImageDraw.Draw(layer)
    archetype = actor.get("archetype", "stickman-classic")
    costume_id = actor.get("costumeId") or ARCHETYPE_COSTUME.get(archetype, "mo")
    costume = COSTUMES.get(costume_id, COSTUMES["mo"])
    move = actor.get("moveSet", "talk-explain-gestures")
    pose = evaluate_move_set(move, t_scene, float(actor.get("amplitude", 0.35)))

    base_scale = float(actor.get("scale", 1.0)) * (H / 720.0) * 1.8
    nx = float(actor.get("stageX", 0.3))
    ny = float(actor.get("stageY", 0.72))
    # Camera transform in normalized space.
    nx = (nx - 0.5) * cam.zoom + 0.5 + cam.pan_x
    ny = (ny - 0.5) * cam.zoom + 0.5 + cam.pan_y
    cx = nx * W
    # stageY anchors the FEET, so a full body always fits the frame.
    cy = ny * H - 78.0 * base_scale
    flip = bool(actor.get("flipHorizontal", False))

    pts = _skeleton_points(pose, cx, cy, base_scale, flip)
    line_w = max(3, int(9 * base_scale / 1.35))
    jacket = _hex(costume["jacket"])
    pants = _hex(costume["pants"])
    skin = _hex(costume["skin"])
    accent = _hex(costume["accent"])

    if pixel_mode:
        # Chunky sprite look: quantize positions to an 8px grid and thick strokes.
        pts = {k: (round(v[0] / 6) * 6, round(v[1] / 6) * 6) if isinstance(v, tuple) else v
               for k, v in pts.items()}
        line_w = max(5, line_w)

    # Rim light: draw a blurred silhouette first, then the figure on top.
    rim = costume.get("rim")
    if rim:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        _draw_figure(gd, pts, jacket, pants, skin, accent, costume, line_w + 6, pixel_mode, pose["mouth"])
        glow = glow.filter(ImageFilter.GaussianBlur(costume.get("rim_blur", 5)))
        tint = Image.new("RGBA", (W, H), (*_hex(rim), 150))
        glow = Image.composite(tint, Image.new("RGBA", (W, H), (0, 0, 0, 0)), glow.split()[3])
        layer.alpha_composite(glow)

    _draw_figure(draw, pts, jacket, pants, skin, accent, costume, line_w, pixel_mode, pose["mouth"])

    # Headwear
    hx, hy = pts["head"]
    r = pts["head_r"]
    headwear = costume.get("headwear", "none")
    if headwear == "hood":
        draw.ellipse([hx - r * 1.5, hy - r * 1.55, hx + r * 1.5, hy + r * 0.9], fill=jacket)
        draw.ellipse([hx - r * 1.05, hy - r * 1.05, hx + r * 1.05, hy + r * 0.75], fill=skin)
    elif headwear == "press-cap":
        draw.pieslice([hx - r * 1.3, hy - r * 1.55, hx + r * 1.3, hy + r * 0.1], 180, 360, fill=jacket)
        draw.rectangle([hx - r * 1.35, hy - r * 0.72, hx + r * 1.45, hy - r * 0.5], fill=accent)
    elif headwear == "wizard-hat":
        draw.polygon([(hx - r * 1.15, hy - r * 0.7), (hx, hy - r * 2.7), (hx + r * 1.15, hy - r * 0.7)], fill=jacket)
        draw.ellipse([hx - r * 1.25, hy - r * 0.95, hx + r * 1.25, hy - r * 0.35], fill=accent)
    elif headwear == "crown":
        draw.polygon([(hx - r, hy - r * 0.9), (hx - r * 0.6, hy - r * 1.7), (hx, hy - r * 1.0),
                      (hx + r * 0.6, hy - r * 1.7), (hx + r, hy - r * 0.9)], fill=accent)
    elif headwear == "curls":
        for i in range(5):
            ang = math.pi * (0.15 + i * 0.175)
            draw.ellipse([hx + math.cos(ang) * r * 1.15 - 5, hy - math.sin(ang) * r * 1.1 - 5,
                          hx + math.cos(ang) * r * 1.15 + 5, hy - math.sin(ang) * r * 1.1 + 5], fill=costume["hair"])
    elif headwear == "bunches":
        draw.ellipse([hx - r * 1.9, hy - r * 0.2, hx - r * 0.9, hy + r * 0.8], fill=costume["hair"])
        draw.ellipse([hx + r * 0.9, hy - r * 0.2, hx + r * 1.9, hy + r * 0.8], fill=costume["hair"])
    elif headwear == "pixel-helmet":
        draw.rectangle([hx - r * 1.3, hy - r * 1.3, hx + r * 1.3, hy - r * 0.1], fill=accent)
        draw.rectangle([hx - r * 1.05, hy - r * 1.05, hx - r * 0.35, hy - r * 0.45], fill=(255, 255, 255))

    # Emote badge (vector, not emoji: the render font has no colour emoji glyphs)
    emote = pose.get("emote")
    if emote:
        _draw_emote(draw, hx + r * 1.3, hy - r * 2.1, str(emote), max(16, int(22 * base_scale / 1.8)))

    return cx, cy, r


def _draw_figure(draw: ImageDraw.ImageDraw, pts: dict, jacket, pants, skin, accent,
                 costume: dict, line_w: int, pixel_mode: bool, mouth: float = 0.3) -> None:
    torso_w = line_w + 3
    # Legs
    for side in ("l", "r"):
        draw.line([pts[f"hip_{side}"], pts[f"knee_{side}"]], fill=pants, width=line_w, joint="curve")
        draw.line([pts[f"knee_{side}"], pts[f"foot_{side}"]], fill=pants, width=line_w, joint="curve")
    # Torso (jacket)
    draw.line([pts["hip"], pts["neck"]], fill=jacket, width=torso_w + 4, joint="curve")
    # Arms
    for side in ("l", "r"):
        draw.line([pts[f"shoulder_{side}"], pts[f"elbow_{side}"]], fill=jacket, width=torso_w, joint="curve")
        draw.line([pts[f"elbow_{side}"], pts[f"hand_{side}"]], fill=skin, width=max(2, line_w - 2), joint="curve")
    # Head
    hx, hy = pts["head"]
    r = pts["head_r"]
    draw.ellipse([hx - r, hy - r, hx + r, hy + r], fill=skin, outline=jacket, width=max(2, line_w // 3))
    # Face dots
    dot = max(1, int(r * 0.13))
    draw.ellipse([hx - r * 0.4 - dot, hy - r * 0.2 - dot, hx - r * 0.4 + dot, hy - r * 0.2 + dot], fill=(20, 20, 20))
    draw.ellipse([hx + r * 0.4 - dot, hy - r * 0.2 - dot, hx + r * 0.4 + dot, hy - r * 0.2 + dot], fill=(20, 20, 20))
    # Mouth openness
    mouth_w = max(2, int(r * (0.25 + 0.45 * max(0.0, min(1.0, mouth)))))
    draw.line([(hx - mouth_w, hy + r * 0.45), (hx + mouth_w, hy + r * 0.45)],
              fill=(60, 20, 20), width=max(2, int(r * 0.12)))
    # Accent collar
    draw.line([pts["neck"][0] - 8, pts["neck"][1] + 4, pts["neck"][0] + 8, pts["neck"][1] + 4], fill=accent, width=3)


def _draw_emote(draw: ImageDraw.ImageDraw, x: float, y: float, emote: str, size: int) -> None:
    """Vector emotes — no colour-emoji font required."""
    s = float(size)
    white = (255, 255, 255)
    if emote == "📈":
        draw.line([(x, y + s), (x + s * 0.8, y + s * 0.2), (x + s * 1.6, y + s * 0.5)], fill=(80, 240, 160), width=4)
        draw.polygon([(x + s * 1.7, y + s * 0.15), (x + s * 1.2, y + s * 0.35), (x + s * 1.6, y + s * 0.7)], fill=(80, 240, 160))
    elif emote in ("❓", "?"):
        draw.text((x, y), "?", font=load_font("display", int(s * 1.3)), fill=white)
    elif emote == "💦":
        for i in range(3):
            draw.ellipse([x + i * s * 0.45, y + i * s * 0.25, x + i * s * 0.45 + s * 0.28, y + i * s * 0.25 + s * 0.42], fill=(90, 190, 255))
    elif emote == "💡":
        draw.ellipse([x, y, x + s, y + s], fill=(255, 220, 90))
        draw.rectangle([x + s * 0.35, y + s * 0.9, x + s * 0.65, y + s * 1.15], fill=(150, 150, 150))
    elif emote == "⭐":
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = s * (0.55 if i % 2 == 0 else 0.24)
            pts.append((x + s * 0.5 + math.cos(ang) * rr, y + s * 0.5 + math.sin(ang) * rr))
        draw.polygon(pts, fill=(255, 220, 80))
    elif emote == "🗺️":
        draw.rectangle([x, y, x + s, y + s * 0.75], fill=(240, 235, 220), outline=(80, 80, 80), width=2)
        draw.line([(x + s * 0.1, y + s * 0.55), (x + s * 0.4, y + s * 0.3), (x + s * 0.9, y + s * 0.5)], fill=(0, 180, 140), width=3)
    elif emote == "💸":
        for i in range(3):
            draw.rectangle([x + i * s * 0.3, y + i * s * 0.2, x + i * s * 0.3 + s * 0.6, y + i * s * 0.2 + s * 0.32], fill=(70, 200, 110))
    elif emote == "🚀":
        draw.polygon([(x, y + s * 0.8), (x + s * 0.5, y), (x + s, y + s * 0.8), (x + s * 0.5, y + s * 0.6)], fill=(250, 120, 90))
    elif emote == "⚔️":
        draw.line([(x, y + s), (x + s, y)], fill=(220, 220, 230), width=4)
        draw.line([(x + s, y + s), (x, y)], fill=(220, 220, 230), width=4)
    elif emote == "📜":
        draw.rectangle([x, y + s * 0.15, x + s * 0.9, y + s * 0.85], fill=(230, 210, 160), outline=(120, 90, 40), width=2)
    elif emote == "💨":
        for i in range(3):
            draw.line([(x + i * s * 0.2, y + i * s * 0.3), (x + s + i * s * 0.2, y + i * s * 0.3)], fill=(200, 220, 235), width=4)
    elif emote == "💔":
        draw.polygon([(x, y + s * 0.3), (x + s * 0.5, y + s * 0.9), (x + s, y + s * 0.3), (x + s * 0.5, y)], fill=(230, 70, 90))
        draw.line([(x + s * 0.5, y + s * 0.2), (x + s * 0.35, y + s * 0.55), (x + s * 0.6, y + s * 0.6)], fill=(120, 20, 30), width=2)
    else:
        draw.text((x, y), "!", font=load_font("display", int(s * 1.3)), fill=white)


# ---------------------------------------------------------------------------
# Backdrops
# ---------------------------------------------------------------------------

def draw_backdrop(img: Image.Image, backdrop: str, cam: CameraFrame, t: float, genre: str) -> None:
    W, H = img.size
    draw = ImageDraw.Draw(img)
    ox = int(cam.pan_x * W)
    oy = int(cam.pan_y * H)

    if backdrop.startswith("vox."):
        _draw_vox_backdrop(draw, backdrop, W, H, ox, oy, t)
    elif backdrop.startswith("pixel."):
        _draw_pixel_backdrop(draw, backdrop, W, H, ox, oy, t)
    elif genre == "universe-cosmic" or backdrop.startswith("cosmic."):
        _draw_cosmic_backdrop(draw, W, H, ox, oy, t)
    elif genre == "lore-chronicle" or backdrop.startswith("lore."):
        _draw_lore_backdrop(draw, W, H, ox, oy, t)
    else:
        _draw_econ_backdrop(draw, W, H, ox, oy, t)


def _draw_econ_backdrop(draw, W, H, ox, oy, t):
    draw.rectangle([0, 0, W, H], fill=(11, 18, 26))
    grid = 64
    for gx in range(-grid, W + grid, grid):
        draw.line([(gx + ox % grid, 0), (gx + ox % grid, H)], fill=(20, 32, 44), width=1)
    for gy in range(-grid, H + grid, grid):
        draw.line([(0, gy + oy % grid), (W, gy + oy % grid)], fill=(20, 32, 44), width=1)
    draw.rectangle([0, H - 110, W, H], fill=(8, 14, 20))


def _draw_cosmic_backdrop(draw, W, H, ox, oy, t):
    draw.rectangle([0, 0, W, H], fill=(6, 8, 22))
    rng = np.random.default_rng(7)
    for _ in range(180):
        x = int(rng.integers(0, W))
        y = int(rng.integers(0, H))
        r = int(rng.integers(1, 3))
        tw = 0.5 + 0.5 * math.sin(t * 2 + x * 0.01)
        c = int(120 + 135 * tw)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(c, c, min(255, c + 20)))
    # Nebula glow
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W * 0.55 + ox, H * 0.15 + oy, W * 1.05 + ox, H * 0.75 + oy], fill=(40, 20, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    # Composite is handled by caller? Keep simple: draw translucent ellipses.
    draw.ellipse([W * 0.62 + ox, H * 0.2 + oy, W * 0.98 + ox, H * 0.6 + oy], fill=(18, 12, 42))


def _draw_lore_backdrop(draw, W, H, ox, oy, t):
    draw.rectangle([0, 0, W, H], fill=(30, 23, 15))
    for i in range(0, W, 90):
        draw.line([(i + ox % 90, 0), (i + ox % 90, H)], fill=(38, 29, 19), width=2)
    for j in range(0, H, 90):
        draw.line([(0, j + oy % 90), (W, j + oy % 90)], fill=(38, 29, 19), width=2)
    draw.rectangle([0, H - 120, W, H], fill=(24, 18, 11))


def _draw_vox_backdrop(draw, backdrop: str, W, H, ox, oy, t):
    if backdrop == "vox.hydraulic-cross-section":
        draw.rectangle([0, 0, W, H], fill=(236, 236, 232))
        water_top = int(H * (0.42 + 0.05 * math.sin(t * 0.8)))
        # River
        draw.rectangle([0, water_top, int(W * 0.42), H], fill=(120, 170, 190))
        for i in range(12):
            yy = water_top + 18 + i * 22
            draw.line([(0, yy), (int(W * 0.42), yy)], fill=(100, 150, 175), width=2)
        # Bank / wall
        draw.rectangle([int(W * 0.42), int(H * 0.18), int(W * 0.52), H], fill=(190, 186, 176))
        for i in range(8):
            yy = int(H * 0.18) + i * 40
            draw.line([(int(W * 0.42), yy), (int(W * 0.52), yy)], fill=(160, 156, 146), width=2)
        # Road
        draw.rectangle([int(W * 0.52), int(H * 0.3), W, int(H * 0.62)], fill=(70, 70, 72))
        draw.line([(int(W * 0.52), int(H * 0.46)), (W, int(H * 0.46))], fill=(230, 210, 90), width=5)
        # Tide marker
        draw.line([(0, water_top), (W, water_top)], fill=(220, 60, 50), width=4)
        font = load_font("sans", max(14, int(H * 0.028)))
        draw.text((18, water_top - 30), "MỰC TRIỀU +1.78m", font=font, fill=(200, 40, 35))
        # Elevation ticks
        for i in range(6):
            y = int(H * 0.18) + i * int(H * 0.12)
            draw.line([(int(W * 0.53), y), (int(W * 0.53) + 14, y)], fill=(240, 240, 240), width=2)
            draw.text((int(W * 0.53) + 18, y - 10), f"{2.5 - i * 0.5:.1f}m", font=font, fill=(60, 60, 60))
    elif backdrop == "vox.telemetry-server-rack":
        draw.rectangle([0, 0, W, H], fill=(10, 12, 16))
        for rack in range(4):
            x0 = int(W * (0.06 + rack * 0.24)) + ox
            draw.rounded_rectangle([x0, int(H * 0.12) + oy, x0 + int(W * 0.18), int(H * 0.92) + oy],
                                   radius=6, fill=(24, 27, 34), outline=(50, 55, 66), width=2)
            for row in range(14):
                yy = int(H * 0.16) + oy + row * int(H * 0.052)
                draw.rectangle([x0 + 8, yy, x0 + int(W * 0.18) - 8, yy + int(H * 0.032)], fill=(32, 36, 45))
                for led in range(4):
                    on = (row + led + int(t * 6)) % 5 == 0
                    color = (60, 220, 120) if on else (30, 70, 45)
                    draw.ellipse([x0 + 14 + led * 10, yy + 6, x0 + 20 + led * 10, yy + 12], fill=color)
        # Monitor
        draw.rounded_rectangle([int(W * 0.2) + ox, int(H * 0.18) + oy, int(W * 0.8) + ox, int(H * 0.62) + oy],
                               radius=10, fill=(8, 14, 18), outline=(56, 189, 248), width=2)
        pts = []
        for i in range(120):
            x = int(W * 0.22) + i * int(W * 0.56) / 120
            y = int(H * 0.4) + math.sin(i * 0.22 + t * 3) * H * 0.08
            pts.append((x, y))
        draw.line(pts, fill=(56, 189, 248), width=3)
    else:  # satellite aerial gray
        draw.rectangle([0, 0, W, H], fill=(58, 60, 62))
        rng = np.random.default_rng(11)
        for _ in range(260):
            x = int(rng.integers(0, W)) + ox
            y = int(rng.integers(0, H)) + oy
            w = int(rng.integers(20, 90))
            h = int(rng.integers(16, 70))
            shade = int(rng.integers(52, 82))
            draw.rectangle([x, y, x + w, y + h], fill=(shade, shade, shade + 2))
        # River vector trace
        river = []
        for i in range(80):
            x = int(W * 0.05) + i * int(W * 0.012)
            y = int(H * 0.55) + int(math.sin(i * 0.18) * H * 0.09) + int(math.sin(i * 0.05) * H * 0.05)
            river.append((x + ox, y + oy))
        draw.line(river, fill=(0, 255, 204), width=5)
        # City label
        font = load_font("sans", max(16, int(H * 0.03)))
        draw.text((int(W * 0.08) + ox, int(H * 0.12) + oy), "TP. HỒ CHÍ MINH · GIS", font=font, fill=(220, 220, 220))


def _draw_pixel_backdrop(draw, backdrop: str, W, H, ox, oy, t):
    px = 8
    if backdrop == "pixel.arcade-level-1":
        draw.rectangle([0, 0, W, H], fill=(92, 148, 252))
        # Clouds
        for cx, cy in [(0.15, 0.18), (0.55, 0.12), (0.82, 0.22)]:
            x = int(W * cx) + ox
            y = int(H * cy) + oy
            for dx, dy in [(0, 0), (18, 0), (36, 0), (9, -14), (27, -14)]:
                draw.rectangle([x + dx, y + dy, x + dx + 18, y + dy + 16], fill=(255, 255, 255))
        # Ground
        draw.rectangle([0, int(H * 0.78), W, H], fill=(120, 76, 40))
        draw.rectangle([0, int(H * 0.78), W, int(H * 0.82)], fill=(80, 180, 70))
        for i in range(0, W, px * 6):
            draw.rectangle([i + ox % (px * 6), int(H * 0.84), i + ox % (px * 6) + px * 2, int(H * 0.86)], fill=(100, 60, 30))
        # Bricks
        for row in range(3):
            for col in range(14):
                x = int(W * 0.06) + col * int(W * 0.065) + ox
                y = int(H * 0.22) + row * int(H * 0.08) + oy
                draw.rectangle([x, y, x + int(W * 0.055), y + int(H * 0.06)], fill=(190, 90, 40), outline=(120, 50, 20), width=2)
        # Pipe
        x = int(W * 0.78) + ox
        draw.rectangle([x, int(H * 0.62) + oy, x + int(W * 0.06), int(H * 0.82) + oy], fill=(40, 180, 70))
        draw.rectangle([x - 6, int(H * 0.6) + oy, x + int(W * 0.06) + 6, int(H * 0.64) + oy], fill=(30, 150, 55))
    elif backdrop == "pixel.retro-os-desktop":
        draw.rectangle([0, 0, W, H], fill=(0, 128, 128))
        draw.rounded_rectangle([int(W * 0.16) + ox, int(H * 0.18) + oy, int(W * 0.84) + ox, int(H * 0.78) + oy],
                               radius=4, fill=(192, 192, 192), outline=(0, 0, 0), width=3)
        draw.rectangle([int(W * 0.16) + ox + 3, int(H * 0.18) + oy + 3, int(W * 0.84) + ox - 3, int(H * 0.18) + oy + 30],
                       fill=(0, 0, 128))
        font = load_font("mono", max(14, int(H * 0.026)))
        draw.text((int(W * 0.17) + ox, int(H * 0.185) + oy + 5), "HỆ THỐNG.EXE", font=font, fill=(255, 255, 255))
        draw.rectangle([int(W * 0.82) + ox, int(H * 0.185) + oy + 5, int(W * 0.835) + ox, int(H * 0.185) + oy + 25],
                       fill=(192, 192, 192), outline=(0, 0, 0))
    else:  # bedroom 8bit
        draw.rectangle([0, 0, W, H], fill=(28, 22, 48))
        # Wall + floor
        draw.rectangle([0, 0, W, int(H * 0.7)], fill=(44, 36, 72))
        draw.rectangle([0, int(H * 0.7), W, H], fill=(70, 52, 40))
        # Window
        draw.rectangle([int(W * 0.66) + ox, int(H * 0.12) + oy, int(W * 0.86) + ox, int(H * 0.4) + oy],
                       fill=(30, 40, 80), outline=(90, 80, 120), width=4)
        draw.ellipse([int(W * 0.72) + ox, int(H * 0.18) + oy, int(W * 0.78) + ox, int(H * 0.26) + oy], fill=(240, 230, 150))
        # Bed
        draw.rectangle([int(W * 0.08) + ox, int(H * 0.58) + oy, int(W * 0.55) + ox, int(H * 0.8) + oy],
                       fill=(120, 80, 50), outline=(80, 50, 30), width=4)
        draw.rectangle([int(W * 0.1) + ox, int(H * 0.6) + oy, int(W * 0.53) + ox, int(H * 0.72) + oy], fill=(60, 90, 160))
        draw.rectangle([int(W * 0.12) + ox, int(H * 0.6) + oy, int(W * 0.26) + ox, int(H * 0.68) + oy], fill=(230, 230, 240))
        # Router + charger LEDs
        draw.rectangle([int(W * 0.78) + ox, int(H * 0.55) + oy, int(W * 0.9) + ox, int(H * 0.62) + oy], fill=(40, 40, 46))
        for i in range(3):
            on = int(t * 4 + i) % 2 == 0
            draw.rectangle([int(W * 0.8) + ox + i * 12, int(H * 0.57) + oy, int(W * 0.8) + ox + i * 12 + 5, int(H * 0.57) + oy + 5],
                           fill=(60, 240, 120) if on else (20, 80, 40))
        font = load_font("mono", max(12, int(H * 0.022)))
        draw.text((int(W * 0.78) + ox, int(H * 0.63) + oy), "ROUTER", font=font, fill=(150, 150, 170))


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

def _widget_rect(widget: dict, W: int, H: int, cam: CameraFrame) -> tuple[float, float, float, float]:
    nx = (float(widget.get("stageX", 0.68)) - 0.5) * cam.zoom + 0.5 + cam.pan_x
    ny = (float(widget.get("stageY", 0.45)) - 0.5) * cam.zoom + 0.5 + cam.pan_y
    scale = float(widget.get("scale", 1.0)) * (min(W, H) / 720.0)
    w = 380 * scale
    h = 250 * scale
    return nx * W - w / 2, ny * H - h / 2, nx * W + w / 2, ny * H + h / 2


def _fit_font(draw: ImageDraw.ImageDraw, style: str, text: str, max_width: float, start_size: int) -> ImageFont.FreeTypeFont:
    size = max(10, start_size)
    while size > 10:
        font = load_font(style, size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return load_font(style, 10)


def draw_widget(layer: Image.Image, widget: dict, t_scene: float, p: float,
                cam: CameraFrame, W: int, H: int) -> tuple[float, float, float, float]:
    draw = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = _widget_rect(widget, W, H, cam)
    accent = _hex(widget.get("accentColorHex", "#38BDF8"))
    kind = str(widget.get("kind", ""))
    pixel = kind.startswith("pixel.")
    radius = 2 if pixel else 16

    panel = (24, 24, 30) if pixel else (16, 22, 32)
    x0 = max(8.0, x0)
    y0 = max(8.0, y0)
    x1 = min(float(W - 8), x1)
    y1 = min(float(H - 8), y1)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=panel, outline=accent, width=2)

    title_font = _fit_font(draw, "mono" if pixel else "sans", str(widget.get("title", "")),
                           x1 - x0 - 32, max(12, int(H * 0.022)))
    value_font = _fit_font(draw, "mono" if pixel else "sans", str(widget.get("primaryValueLabel", "")),
                           x1 - x0 - 32, max(18, int(H * 0.038)))
    draw.text((x0 + 16, y0 + 12), str(widget.get("title", "")), font=title_font, fill=(220, 226, 235))
    draw.text((x0 + 16, y0 + 36), str(widget.get("primaryValueLabel", "")), font=value_font, fill=accent)

    inner = [x0 + 16, y0 + 78, x1 - 16, y1 - 16]

    if kind == "vox.water-level-gauge":
        _draw_gauge(draw, inner, p, accent, title_font)
    elif kind == "vox.map-route-trace":
        _draw_route(draw, inner, p, accent)
    elif kind == "vox.telemetry-waveform":
        _draw_waveform(draw, inner, t_scene, accent)
    elif kind == "vox.hud-timestamp-counter":
        _draw_timestamp(draw, inner, p, accent, value_font)
    elif kind == "pixel.energy-status-bar":
        _draw_energy(draw, inner, p, accent, value_font)
    elif kind == "pixel.retro-dialog-box":
        _draw_dialog(draw, inner, accent, title_font)
    elif kind == "pixel.score-counter":
        _draw_score(draw, inner, p, accent, value_font)
    elif kind == "pixel.research-ab-card":
        _draw_ab(draw, inner, p, accent, title_font)
    elif kind.startswith("econ."):
        _draw_econ_widget(draw, inner, p, accent, kind)
    elif kind.startswith("cosmic."):
        _draw_cosmic_widget(draw, inner, p, accent)
    elif kind.startswith("lore."):
        _draw_lore_widget(draw, inner, p, accent)
    else:
        _draw_econ_widget(draw, inner, p, accent, kind)

    return x0, y0, x1, y1


def _draw_gauge(draw, box, p, accent, font):
    x0, y0, x1, y1 = box
    h = y1 - y0
    level = 0.15 + 0.75 * p
    draw.rectangle([x0, y0, x0 + 26, y1], fill=(30, 40, 52), outline=accent, width=2)
    fill_top = int(y1 - h * level)
    draw.rectangle([x0 + 2, fill_top, x0 + 24, y1 - 2], fill=(60, 160, 220))
    for i in range(6):
        yy = y0 + i * h / 5
        draw.line([(x0 + 30, yy), (x0 + 38, yy)], fill=(160, 170, 180), width=2)
        draw.text((x0 + 42, yy - 8), f"{2.5 - i * 0.5:.1f}", font=font, fill=(190, 198, 208))
    draw.text((x0 + 90, y0 + 8), "MỰC NƯỚC", font=font, fill=accent)


def _draw_route(draw, box, p, accent):
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=(48, 50, 52))
    for i in range(6):
        draw.line([(x0, y0 + i * (y1 - y0) / 5), (x1, y0 + i * (y1 - y0) / 5)], fill=(62, 64, 66), width=1)
    pts = []
    n = 40
    for i in range(n):
        frac = i / (n - 1)
        x = x0 + frac * (x1 - x0)
        y = y0 + (y1 - y0) * (0.55 + 0.22 * math.sin(frac * 5.0))
        pts.append((x, y))
    shown = max(2, int(len(pts) * min(1.0, p * 1.2)))
    draw.line(pts[:shown], fill=accent, width=4)
    draw.ellipse([pts[shown - 1][0] - 5, pts[shown - 1][1] - 5, pts[shown - 1][0] + 5, pts[shown - 1][1] + 5], fill=(255, 255, 255))


def _draw_waveform(draw, box, t, accent):
    x0, y0, x1, y1 = box
    mid = (y0 + y1) / 2
    pts = []
    for i in range(80):
        x = x0 + i * (x1 - x0) / 79
        y = mid + math.sin(i * 0.35 + t * 4.0) * (y1 - y0) * 0.22 * math.sin(i * 0.05 + t)
        pts.append((x, y))
    draw.line(pts, fill=accent, width=3)


def _draw_timestamp(draw, box, p, accent, font):
    x0, y0, x1, y1 = box
    total = int(4 * 60 * 60)
    seconds = int(total * p)
    hh, rem = divmod(seconds, 3600)
    mm, ss = divmod(rem, 60)
    draw.text((x0 + 8, y0 + 10), f"{hh:02d}:{mm:02d}:{ss:02d}", font=font, fill=accent)
    draw.line([(x0 + 8, y1 - 12), (x1 - 8, y1 - 12)], fill=(60, 70, 80), width=3)
    draw.line([(x0 + 8, y1 - 12), (x0 + 8 + (x1 - x0 - 16) * p, y1 - 12)], fill=accent, width=3)


def _draw_energy(draw, box, p, accent, font):
    x0, y0, x1, y1 = box
    value = max(0.02, 1.0 - p * 0.94)
    draw.text((x0, y0), f"NĂNG LƯỢNG {int(value * 100)}%", font=font, fill=accent)
    bar_y = y0 + 34
    draw.rectangle([x0, bar_y, x1, bar_y + 22], fill=(30, 30, 36), outline=(120, 120, 130), width=2)
    color = (60, 220, 90) if value > 0.5 else (240, 200, 60) if value > 0.25 else (240, 70, 60)
    draw.rectangle([x0 + 2, bar_y + 2, x0 + 2 + (x1 - x0 - 4) * value, bar_y + 20], fill=color)
    for i in range(1, 10):
        xx = x0 + (x1 - x0) * i / 10
        draw.line([(xx, bar_y), (xx, bar_y + 22)], fill=(20, 20, 24), width=2)


def _draw_dialog(draw, box, accent, font):
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=(192, 192, 192), outline=(0, 0, 0), width=3)
    draw.rectangle([x0 + 3, y0 + 3, x1 - 3, y0 + 28], fill=(0, 0, 128))
    draw.text((x0 + 8, y0 + 6), "CẢNH BÁO", font=font, fill=(255, 255, 255))
    draw.text((x0 + 40, y0 + 46), "!", font=load_font("sans", 40), fill=(200, 160, 0))
    draw.text((x0 + 80, y0 + 46), "NÓI-THẬT.TXT", font=font, fill=(0, 0, 0))
    draw.text((x0 + 80, y0 + 72), "BỊT MẮT CHỈ CHẶN", font=font, fill=(0, 0, 0))
    draw.text((x0 + 80, y0 + 94), "ÁNH SÁNG", font=font, fill=(0, 0, 0))
    draw.rectangle([x1 - 150, y1 - 44, x1 - 80, y1 - 12], fill=(192, 192, 192), outline=(0, 0, 0), width=2)
    draw.rectangle([x1 - 72, y1 - 44, x1 - 8, y1 - 12], fill=(192, 192, 192), outline=(0, 0, 0), width=2)
    draw.text((x1 - 132, y1 - 36), "OK", font=font, fill=(0, 0, 0))
    draw.text((x1 - 58, y1 - 36), "HỦY", font=font, fill=(0, 0, 0))


def _draw_score(draw, box, p, accent, font):
    x0, y0, x1, y1 = box
    value = int(9999 * p)
    draw.text((x0 + 10, y0 + 6), f"{value:05d}", font=font, fill=accent)
    draw.text((x0 + 10, y0 + 42), "COIN", font=font, fill=(220, 200, 90))


def _draw_ab(draw, box, p, accent, font):
    x0, y0, x1, y1 = box
    draw.text((x0, y0), "ĐEO KÍN", font=font, fill=(80, 220, 140))
    draw.text((x0, y0 + 60), "LỌT SÁNG", font=font, fill=(240, 90, 80))
    for i, (label, color, value) in enumerate([("TỈNH TÁO", (80, 220, 140), 0.82), ("GHI NHỚ", (80, 220, 140), 0.76)]):
        yy = y0 + 92 + i * 30
        draw.text((x0, yy), label, font=font, fill=(210, 210, 210))
        draw.rectangle([x0 + 110, yy, x1, yy + 16], fill=(40, 40, 46), outline=(90, 90, 96))
        draw.rectangle([x0 + 110, yy, x0 + 110 + (x1 - x0 - 110) * value * p, yy + 16], fill=color)


def _draw_econ_widget(draw, box, p, accent, kind):
    x0, y0, x1, y1 = box
    if "candlestick" in kind:
        base = y1 - 8
        n = 9
        for i in range(n):
            x = x0 + 14 + i * (x1 - x0 - 28) / n
            up = math.sin(i * 1.7) > -0.2
            high = 0.25 + 0.6 * abs(math.sin(i * 0.9))
            low = max(0.1, high - 0.18)
            col = (16, 185, 129) if up else (239, 68, 68)
            draw.line([(x, base - high * (y1 - y0)), (x, base - low * (y1 - y0))], fill=col, width=3)
            draw.rectangle([x - 6, base - high * (y1 - y0), x + 6, base - low * (y1 - y0)], fill=col)
    elif "supply" in kind or "curve" in kind:
        pts = []
        for i in range(60):
            frac = i / 59
            x = x0 + frac * (x1 - x0)
            y = y1 - (0.15 + 0.7 * frac) * (y1 - y0)
            pts.append((x, y))
        draw.line(pts, fill=accent, width=4)
        pts2 = [(x, y1 - (0.85 - 0.7 * (i / 59)) * (y1 - y0)) for i, (x, _) in enumerate(pts)]
        draw.line(pts2, fill=(239, 68, 68), width=4)
    else:
        for i in range(6):
            h = (0.2 + 0.12 * i) * (y1 - y0)
            draw.rectangle([x0 + i * (x1 - x0) / 6, y1 - h, x0 + (i + 1) * (x1 - x0) / 6 - 4, y1], fill=accent)


def _draw_cosmic_widget(draw, box, p, accent):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(x1 - x0, y1 - y0) * 0.38
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=accent, width=3)
    ang = p * math.pi * 4
    px = cx + math.cos(ang) * r
    py = cy + math.sin(ang) * r
    draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(255, 255, 255))


def _draw_lore_widget(draw, box, p, accent):
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=(44, 34, 22), outline=accent, width=2)
    for i in range(4):
        yy = y0 + 18 + i * (y1 - y0 - 30) / 4
        draw.line([(x0 + 12, yy), (x1 - 12, yy)], fill=(80, 62, 40), width=2)
    draw.line([(x0 + 12, y1 - 20), (x0 + 12 + (x1 - x0 - 24) * p, y1 - 20)], fill=accent, width=4)


# ---------------------------------------------------------------------------
# Captions
# ---------------------------------------------------------------------------

CAPTION_STYLES = {
    "hormozi-punch": dict(font="sans", size=0.062, color=(255, 255, 255), active=(250, 204, 21),
                          stroke=(0, 0, 0), stroke_w=0.008, uppercase=True, y=0.86, max_words=4),
    "ali-abdaal-minimal": dict(font="sans", size=0.044, color=(245, 245, 245), active=(255, 255, 255),
                               stroke=(0, 0, 0), stroke_w=0.003, uppercase=False, y=0.88, max_words=6),
    "capcut-neon-glow": dict(font="sans", size=0.058, color=(255, 255, 255), active=(34, 211, 238),
                             stroke=(0, 0, 0), stroke_w=0.006, uppercase=True, y=0.86, max_words=4),
    "cinematic-serif-sub": dict(font="serif", size=0.042, color=(240, 236, 228), active=(255, 214, 120),
                                stroke=(0, 0, 0), stroke_w=0.0025, uppercase=False, y=0.88, max_words=7),
    "karaoke-word-fill": dict(font="sans", size=0.056, color=(230, 230, 230), active=(255, 214, 60),
                              stroke=(0, 0, 0), stroke_w=0.006, uppercase=True, y=0.86, max_words=4),
    "glassmorphism-pill": dict(font="sans", size=0.046, color=(255, 255, 255), active=(255, 255, 255),
                               stroke=(0, 0, 0), stroke_w=0.002, uppercase=False, y=0.86, max_words=6),
}


def _wrap_words(words: Sequence[str], font: ImageFont.FreeTypeFont, draw: ImageDraw.ImageDraw,
                max_width: float, max_words: int) -> list[list[str]]:
    lines: list[list[str]] = []
    current: list[str] = []
    for word in words:
        trial = current + [word]
        if len(trial) > max_words:
            lines.append(current)
            current = [word]
            continue
        text = " ".join(trial)
        if draw.textlength(text, font=font) > max_width and current:
            lines.append(current)
            current = [word]
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def draw_captions(img: Image.Image, scene: CompiledScene, t: float, style_id: str) -> Image.Image:
    style = CAPTION_STYLES.get(style_id, CAPTION_STYLES["hormozi-punch"])
    W, H = img.size
    font_size = max(16, int(H * style["size"]))
    font = load_font(style["font"], font_size)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Words visible in this scene, with the active word at time t.
    words = scene.words
    if not words:
        return img
    visible = [w for w in words if w.start_sec <= t + 0.001]
    if not visible:
        return img
    # Keep a rolling window of recent words so the caption doesn't grow forever.
    window = visible[-max(6, int(style["max_words"]) * 2):]
    texts = [w.word.upper() if style["uppercase"] else w.word for w in window]

    max_width = W * 0.78
    lines = _wrap_words(texts, font, draw, max_width, int(style["max_words"]))
    if not lines:
        return img

    line_h = font_size * 1.22
    total_h = line_h * len(lines)
    base_y = H * style["y"] - total_h
    # Entrance animation: slide up 18px + fade during the first 220ms.
    elapsed = t - scene.start_sec
    entrance = min(1.0, max(0.0, elapsed / 0.22))
    slide = (1.0 - entrance) * 18
    alpha = int(255 * entrance)

    cursor = 0
    active_flat = len(window) - 1

    for line_idx, line in enumerate(lines):
        line_text = " ".join(line)
        line_w = draw.textlength(line_text, font=font)
        x = (W - line_w) / 2
        y = base_y + line_idx * line_h + slide
        if style_id == "glassmorphism-pill":
            pad_x, pad_y = 18, 8
            draw.rounded_rectangle([x - pad_x, y - pad_y, x + line_w + pad_x, y + line_h - pad_y + 2],
                                   radius=int(line_h * 0.5), fill=(10, 14, 22, int(150 * entrance)))
        for token in line:
            w_text = token
            is_active = cursor == active_flat
            color = style["active"] if is_active else style["color"]
            stroke_w = max(1, int(H * style["stroke_w"]))
            scale = 1.12 if is_active else 1.0
            wf = load_font(style["font"], int(font_size * scale)) if is_active else font
            tw = draw.textlength(w_text, font=wf)
            draw.text((x, y), w_text, font=wf, fill=(*color, alpha),
                      stroke_width=stroke_w, stroke_fill=(*style["stroke"], alpha))
            x += tw + draw.textlength(" ", font=font)
            cursor += 1
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


# ---------------------------------------------------------------------------
# Effects
# ---------------------------------------------------------------------------

def apply_color_grade(img: Image.Image, grade: dict) -> Image.Image:
    if not grade or not grade.get("enabled", True):
        return img
    arr = np.asarray(img).astype(np.float32) / 255.0
    exposure = float(grade.get("exposure", 0.0))
    contrast = float(grade.get("contrast", 1.0))
    saturation = float(grade.get("saturation", 1.0))
    temperature = float(grade.get("temperature", 0.0))
    tint = float(grade.get("tint", 0.0))

    arr = np.clip(arr * (2.0 ** exposure), 0.0, 1.0)
    arr = np.clip((arr - 0.5) * contrast + 0.5, 0.0, 1.0)
    luma = arr @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    arr = np.clip(luma[..., None] + (arr - luma[..., None]) * saturation, 0.0, 1.0)
    arr[..., 0] = np.clip(arr[..., 0] + temperature * 0.12, 0.0, 1.0)
    arr[..., 2] = np.clip(arr[..., 2] - temperature * 0.12, 0.0, 1.0)
    arr[..., 1] = np.clip(arr[..., 1] + tint * 0.08, 0.0, 1.0)
    return Image.fromarray((arr * 255).astype(np.uint8))


def apply_effect(img: Image.Image, effect_id: str, intensity: float, t: float) -> Image.Image:
    if intensity <= 0:
        return img
    W, H = img.size
    arr = np.asarray(img).astype(np.float32)

    if effect_id == "claude.vignette-focus":
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        nx = (xx / W - 0.5) * 2
        ny = (yy / H - 0.5) * 2
        d = np.sqrt(nx * nx + ny * ny) / math.sqrt(2)
        mask = np.clip((d - 0.45) / 0.55, 0, 1) * intensity * 0.9
        arr *= (1 - mask[..., None])
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    if effect_id == "claude.film-grain-35mm":
        rng = np.random.default_rng(int(t * 1000) & 0xFFFF)
        noise = rng.normal(0, 12 * intensity, (H, W, 1))
        arr = np.clip(arr + noise, 0, 255)
        return Image.fromarray(arr.astype(np.uint8))

    if effect_id == "claude.halation-glow":
        luma = arr.max(axis=2)
        hot = np.clip((luma - 210) / 45, 0, 1) * intensity
        glow = Image.fromarray((hot * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
        g = np.asarray(glow).astype(np.float32) / 255.0
        tint = np.array([1.0, 0.45, 0.22], dtype=np.float32)
        arr = np.clip(arr + g[..., None] * tint * 120 * intensity, 0, 255)
        return Image.fromarray(arr.astype(np.uint8))

    if effect_id == "claude.rgb-split-chromatic":
        shift = max(1, int(4 * intensity))
        r = np.roll(arr[..., 0], shift, axis=1)
        b = np.roll(arr[..., 2], -shift, axis=1)
        arr[..., 0] = r
        arr[..., 2] = b
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    if effect_id == "claude.glitch-scanline":
        arr[::3, :, :] *= (1 - 0.25 * intensity)
        shift = int(2 * intensity * math.sin(t * 40))
        arr = np.roll(arr, shift, axis=1)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    if effect_id == "claude.flash-transition":
        white = Image.new("RGB", (W, H), (255, 255, 255))
        return Image.blend(img, white, min(1.0, intensity))

    if effect_id == "claude.light-sweep":
        band_x = int(((t * 0.9) % 1.0) * W * 1.4) - W * 0.2
        overlay = Image.new("L", (W, H), 0)
        od = ImageDraw.Draw(overlay)
        od.polygon([(band_x, 0), (band_x + 160, 0), (band_x + 160 - H * 0.7, H), (band_x - H * 0.7, H)],
                   fill=int(120 * intensity))
        overlay = overlay.filter(ImageFilter.GaussianBlur(18))
        white = Image.new("RGB", (W, H), (255, 255, 255))
        return Image.composite(white, img, overlay)

    if effect_id == "claude.color-isolation":
        gray = img.convert("L").convert("RGB")
        return Image.blend(img, gray, min(0.95, intensity))

    if effect_id == "claude.liquid-glass":
        small = img.resize((max(1, W // 4), max(1, H // 4)), Image.BILINEAR)
        sa = np.asarray(small).astype(np.float32)
        yy, xx = np.mgrid[0:sa.shape[0], 0:sa.shape[1]].astype(np.float32)
        dx = (np.sin(yy * 0.18 + t * 5.0) * 2.0 * intensity).astype(np.int32)
        shifted = np.take_along_axis(sa, np.clip(xx + dx, 0, sa.shape[1] - 1)[..., None].repeat(3, axis=2), axis=1)
        warped = Image.fromarray(np.clip(shifted, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
        return Image.blend(img, warped, min(0.85, intensity))

    if effect_id == "claude.headline-storm":
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        font = load_font("sans", max(14, int(H * 0.024)))
        headlines = [
            "BREAKING: SỰ THẬT BỊ CHE GIẤU",
            "JUST IN: 6 TRIỆU NGƯỜI BỊ ẢNH HƯỞNG",
            "CẢNH BÁO: MỰC NƯỚC CAO NHẤT",
        ]
        for i, text in enumerate(headlines):
            phase = (t * 0.9 + i * 0.17) % 1.0
            x = int(-W * 0.4 + phase * W * 1.8)
            y = int(H * (0.1 + i * 0.11))
            angle = -0.22 + (i % 4) * 0.1
            tw = od.textlength(text, font=font)
            banner = Image.new("RGBA", (int(tw) + 28, int(font.size * 1.7)), (12, 12, 14, 210))
            bd = ImageDraw.Draw(banner)
            bd.text((14, 4), text, font=font, fill=(255, 255, 255, 255))
            banner = banner.rotate(math.degrees(angle), expand=True, resample=Image.BICUBIC)
            overlay.alpha_composite(banner, (max(0, min(W - 1, x)), max(0, min(H - 1, y))))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if effect_id == "claude.lower-third-card":
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        slide = int((1 - min(1.0, t * 4)) * 60)
        x0 = int(W * 0.06) - slide
        y0 = int(H * 0.74)
        w = int(W * 0.34)
        h = int(H * 0.12)
        od.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=8, fill=(10, 14, 22, 220))
        od.rectangle([x0, y0, x0 + 6, y0 + h], fill=(56, 189, 248, 255))
        f1 = load_font("sans", max(14, int(H * 0.028)))
        f2 = load_font("sans", max(11, int(H * 0.019)))
        od.text((x0 + 20, y0 + 12), "PHÓNG SỰ DỮ LIỆU", font=f1, fill=(255, 255, 255, 255))
        od.text((x0 + 20, y0 + 44), "Autonomous Studio · Vox Kit", font=f2, fill=(160, 200, 230, 255))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if effect_id == "claude.studio-reveal":
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for side in (0, 1):
            x = int(W * 0.04) if side == 0 else int(W * 0.86)
            od.rounded_rectangle([x, int(H * 0.2), x + int(W * 0.1), int(H * 0.55)], radius=10,
                                 fill=(240, 240, 240, 220))
        flick = 0.5 + 0.5 * math.sin(t * 14)
        od.rounded_rectangle([int(W * 0.4), int(H * 0.06), int(W * 0.6), int(H * 0.12)], radius=8,
                             fill=(180, 20, 20, int(200 * flick)))
        od.text((int(W * 0.44), int(H * 0.075)), "ON AIR", font=load_font("display", int(H * 0.035)),
                fill=(255, 255, 255, 255))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if effect_id == "claude.sound-waveform-bar":
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        bars = 24
        bw = max(3, int(W * 0.006))
        for i in range(bars):
            amp = abs(math.sin(t * 9 + i * 0.6)) * H * 0.09 * intensity
            x = int(W * 0.08) + i * bw * 2
            od.rectangle([x, int(H * 0.78) - amp, x + bw, int(H * 0.78)], fill=(34, 211, 238, 220))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if effect_id == "claude.outro-punch-badge":
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        drop = int((1 - min(1.0, t * 5)) * H * 0.3)
        size = int(H * 0.16)
        cx, cy = W // 2, int(H * 0.42) + drop
        od.ellipse([cx - size, cy - size, cx + size, cy + size], fill=(250, 204, 21, 235), outline=(120, 60, 0, 255), width=5)
        od.text((cx - size * 0.55, cy - size * 0.35), "XONG!", font=load_font("display", int(size * 0.55)), fill=(30, 20, 0, 255))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if effect_id == "claude.snap-zoom":
        z = 1.0 + 0.38 * intensity
        nw, nh = int(W / z), int(H / z)
        left = (W - nw) // 2
        top = (H - nh) // 2
        return img.crop((left, top, left + nw, top + nh)).resize((W, H), Image.BILINEAR)

    return img


def _effect_intensity(cue: dict, scene_p: float) -> float:
    at = float(cue.get("atProgress", 0.2))
    base = float(cue.get("intensity", 1.0))
    duration = float(cue.get("durationSec", 0.6) or 0.6)
    scene_dur = float(cue.get("_sceneDuration", 3.0))
    window = max(0.001, duration / max(0.001, scene_dur))
    dist = abs(scene_p - at)
    if dist > window:
        return 0.0
    # 120ms attack, smooth decay.
    return base * (1.0 - dist / window) ** 1.4


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def decode_pcm(path: Path, sr: int = 44100) -> np.ndarray:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found; cannot decode audio")
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-f", "s16le", "-acodec", "pcm_s16le",
         "-ac", "1", "-ar", str(sr), "-"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def write_wav(path: Path, samples: np.ndarray, sr: int = 44100) -> None:
    data = np.clip(samples, -1.0, 1.0)
    pcm = (data * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _chars_to_word_timings(alignment: dict | None, offset_sec: float = 0.0) -> list[dict[str, Any]]:
    """Convert ElevenLabs character alignment arrays into exact word timings."""
    if not isinstance(alignment, dict):
        return []
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    if not chars or len(chars) != len(starts) or len(chars) != len(ends):
        return []
    words: list[dict[str, Any]] = []
    cur_chars: list[str] = []
    w_start: float | None = None
    w_end: float = 0.0
    for ch, st, en in zip(chars, starts, ends):
        if str(ch).isspace():
            if cur_chars and w_start is not None:
                words.append({"word": "".join(cur_chars), "start": offset_sec + w_start, "end": offset_sec + w_end})
                cur_chars = []
                w_start = None
        else:
            if w_start is None:
                w_start = float(st)
            w_end = float(en)
            cur_chars.append(str(ch))
    if cur_chars and w_start is not None:
        words.append({"word": "".join(cur_chars), "start": offset_sec + w_start, "end": offset_sec + w_end})
    return words


def elevenlabs_tts_with_timings(text: str, voice_plan: dict, out_path: Path, cache_dir: Path) -> tuple[Path | None, list[dict[str, Any]], int]:
    """Call ElevenLabs `/with-timestamps` (cached permanently in `cache/tts/` to save free credits!).
    Returns (audio_path, word_timings, newly_billed_chars)."""
    import base64

    env_var = str(voice_plan.get("apiKeyEnvVar", "ELEVENLABS_API_KEY") or "ELEVENLABS_API_KEY")
    api_key = os.environ.get(env_var, "").strip()
    if not api_key:
        return None, [], 0
    voice_id = str(voice_plan.get("voiceId", "") or "").strip()
    if not voice_id or voice_id == "REPLACE_WITH_ELEVENLABS_VOICE_ID":
        # Default to premade storyteller voice "George" (works on ElevenLabs Free Tier + fluent vi via eleven_flash_v2_5)
        voice_id = "JBFqnCBsd6RMkjVDRZzb"

    model_id = str(voice_plan.get("modelId") or "eleven_flash_v2_5")
    output_fmt = str(voice_plan.get("outputFormat") or "mp3_44100_128")
    speed = float(voice_plan.get("speed") or 1.02)
    cache_key = {
        "text": text,
        "voiceId": voice_id,
        "modelId": model_id,
        "stability": round(float(voice_plan.get("stability", 0.45)), 2),
        "similarityBoost": round(float(voice_plan.get("similarityBoost", 0.78)), 2),
        "style": round(float(voice_plan.get("style", 0.25)), 2),
        "speed": round(speed, 2),
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(json.dumps(cache_key, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    cached_mp3 = cache_dir / f"11labs_{digest}.mp3"
    cached_ts = cache_dir / f"11labs_{digest}.words.json"

    if cached_mp3.exists() and cached_mp3.stat().st_size > 512:
        shutil.copy2(cached_mp3, out_path)
        words = json.loads(cached_ts.read_text(encoding="utf-8")) if cached_ts.exists() else []
        return out_path, words, 0

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format={output_fmt}"
    payload = {
        "text": text,
        "model_id": model_id,
        "language_code": str(voice_plan.get("language") or "vi")[:2],
        "voice_settings": {
            "stability": cache_key["stability"],
            "similarity_boost": cache_key["similarityBoost"],
            "style": cache_key["style"],
            "use_speaker_boost": True,
            "speed": max(0.7, min(1.2, speed)),
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        audio_b64 = data.get("audio_base64")
        if not audio_b64:
            raise ValueError("ElevenLabs response missing audio_base64")
        audio_bytes = base64.b64decode(audio_b64)
        cached_mp3.write_bytes(audio_bytes)
        words = _chars_to_word_timings(data.get("alignment") or data.get("normalized_alignment"))
        cached_ts.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
        shutil.copy2(cached_mp3, out_path)
        return out_path, words, len(text)
    except Exception as exc:
        # On ElevenLabs Free Tier, community/professional library voices return HTTP 402.
        # When `provider == "elevenlabs"` is explicitly chosen, retry with a compatible premade storyteller
        # voice (configurable via `fallbackVoiceId`, default "JBFqnCBsd6RMkjVDRZzb" George on eleven_flash_v2_5)
        # so the user ALWAYS gets real ElevenLabs AI voice instead of silently downgrading to robotic TTS.
        if "402" in str(exc):
            explicit_fb = str(voice_plan.get("fallbackVoiceId") or "").strip()
            provider_req = str(voice_plan.get("provider") or "auto").lower().strip()
            lang_prefix = str(voice_plan.get("language") or "vi").lower()[:2]
            allow_premade_fb = bool(
                voice_plan.get("allowPremadeFallbackOn402", provider_req == "elevenlabs" or lang_prefix == "en")
            )
            fb_id = explicit_fb or ("JBFqnCBsd6RMkjVDRZzb" if allow_premade_fb else "")
            if fb_id and fb_id != voice_id:
                fallback_plan = dict(voice_plan)
                fallback_plan["voiceId"] = fb_id
                return elevenlabs_tts_with_timings(text, fallback_plan, out_path, cache_dir)
        print(f"[warn] ElevenLabs TTS failed ({exc}); falling back.", file=sys.stderr)
        return None, [], 0


def elevenlabs_tts(text: str, voice_plan: dict, out_path: Path, cache_dir: Path) -> Path | None:
    """Backward-compatible wrapper returning audio Path or None."""
    p, _, _ = elevenlabs_tts_with_timings(text, voice_plan, out_path, cache_dir)
    return p


_EDGE_TTS_CONSECUTIVE_FAILS = 0

_EDGE_DEFAULT_VOICES: dict[str, str] = {
    "vi": "vi-VN-NamMinhNeural",
    "en": "en-US-AndrewMultilingualNeural",
    "ja": "ja-JP-KeitaNeural",
    "ko": "ko-KR-InJoonNeural",
    "zh": "zh-CN-YunxiNeural",
    "fr": "fr-FR-HenriNeural",
    "de": "de-DE-ConradNeural",
    "es": "es-ES-AlvaroNeural",
}


def _resolve_edge_voice(voice_plan: dict, language: str = "vi") -> str:
    lang_key = str(voice_plan.get("language") or language or "vi").lower()[:2]
    default_v = _EDGE_DEFAULT_VOICES.get(lang_key, "en-US-AndrewMultilingualNeural")
    cand = str(voice_plan.get("edgeVoice") or voice_plan.get("voice") or "").strip()
    if cand and "Neural" in cand:
        return cand
    vid = str(voice_plan.get("voiceId") or "").strip()
    if vid and "Neural" in vid:
        return vid
    return default_v


def _edge_tts_sync(text: str, voice_plan: dict, out_path: Path, cache_dir: Path, language: str = "vi") -> tuple[Path | None, list[dict[str, Any]]]:
    """Synthesize speech with free neural Edge-TTS + native WordBoundary timestamps with robust retry."""
    global _EDGE_TTS_CONSECUTIVE_FAILS
    if _EDGE_TTS_CONSECUTIVE_FAILS >= 5:
        return None, []
    try:
        import asyncio
        import time
        import edge_tts
    except ImportError:
        return None, []
    voice = _resolve_edge_voice(voice_plan, language=language)
    rate = str(voice_plan.get("rate") or "+4%")
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(
        json.dumps({"p": "edge_wb", "t": text, "v": voice, "r": rate}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:20]
    cached = cache_dir / f"edge_{digest}.mp3"
    cached_ts = cache_dir / f"edge_{digest}.words.json"
    if cached.exists() and cached.stat().st_size > 512:
        shutil.copy2(cached, out_path)
        words = json.loads(cached_ts.read_text(encoding="utf-8")) if cached_ts.exists() else []
        _EDGE_TTS_CONSECUTIVE_FAILS = 0
        return out_path, words

    last_exc: Exception | None = None
    backoffs = (1.2, 2.2, 3.5, 5.0, 6.0)
    for attempt in range(len(backoffs)):
        captured_words: list[dict[str, Any]] = []
        try:
            async def _run_edge(use_wb: bool) -> None:
                speak_text = text if attempt == 0 else text.replace("—", ", ").replace("...", ", ").replace("…", ", ")
                if use_wb:
                    try:
                        comm = edge_tts.Communicate(speak_text, voice, rate=rate, boundary="WordBoundary")
                    except TypeError:
                        comm = edge_tts.Communicate(speak_text, voice, rate=rate)
                else:
                    comm = edge_tts.Communicate(speak_text, voice, rate=rate)
                audio_chunks: list[bytes] = []
                async for chunk in comm.stream():
                    ctype = chunk.get("type")
                    if ctype == "audio" and chunk.get("data"):
                        audio_chunks.append(chunk["data"])
                    elif ctype == "WordBoundary":
                        w_txt = str(chunk.get("text") or "").strip()
                        if w_txt:
                            st = float(chunk.get("offset", 0)) / 1e7
                            dur = float(chunk.get("duration", 0)) / 1e7
                            captured_words.append({"word": w_txt, "start": round(st, 4), "end": round(st + max(0.04, dur), 4)})
                if audio_chunks:
                    cached.write_bytes(b"".join(audio_chunks))

            asyncio.run(_run_edge(use_wb=(attempt < 3)))
            if cached.exists() and cached.stat().st_size > 512:
                cached_ts.write_text(json.dumps(captured_words, ensure_ascii=False), encoding="utf-8")
                shutil.copy2(cached, out_path)
                _EDGE_TTS_CONSECUTIVE_FAILS = 0
                # Polite inter-request pause to avoid Microsoft Edge WebSocket burst throttling (1006)
                time.sleep(0.9)
                return out_path, captured_words
        except Exception as exc:
            last_exc = exc
            cached.unlink(missing_ok=True)
            if attempt < len(backoffs) - 1:
                time.sleep(backoffs[attempt])

    _EDGE_TTS_CONSECUTIVE_FAILS += 1
    print(f"[warn] Edge-TTS failed after {len(backoffs)} attempts ({last_exc})", file=sys.stderr)
    return None, []


def _gtts_sync(text: str, voice_plan: dict, out_path: Path, cache_dir: Path, language: str = "vi") -> Path | None:
    """Synthesize speech via free Google TTS (gTTS) with broadcast tempo & EQ polish."""
    try:
        from gtts import gTTS
    except ImportError:
        return None
    lang = str(voice_plan.get("language") or language or "vi").split("-")[0]
    speed = float(voice_plan.get("speed") or 1.14)
    speed = max(0.85, min(1.35, speed))
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(
        json.dumps({"p": "gtts", "t": text, "l": lang, "s": round(speed, 2)}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:20]
    cached = cache_dir / f"gtts_{digest}.wav"
    if cached.exists() and cached.stat().st_size > 1024:
        shutil.copy2(cached, out_path)
        return out_path
    raw_mp3 = cache_dir / f"gtts_{digest}_raw.mp3"
    try:
        gTTS(text=text, lang=lang, slow=False).save(str(raw_mp3))
        ffmpeg = find_ffmpeg()
        if ffmpeg and raw_mp3.exists() and raw_mp3.stat().st_size > 256:
            # Broadcast polish: warm subtle tempo lift, strip mud <80Hz, gentle presence & trim silence
            af = (
                f"atempo={speed:.3f},"
                "highpass=f=80,"
                "equalizer=f=2800:width_type=o:width=1.4:g=2.0,"
                "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.35:stop_threshold=-45dB"
            )
            _run([ffmpeg, "-y", "-i", str(raw_mp3), "-af", af, "-ar", "44100", "-ac", "1", str(cached)])
            raw_mp3.unlink(missing_ok=True)
            if cached.exists() and cached.stat().st_size > 1024:
                shutil.copy2(cached, out_path)
                return out_path
        elif raw_mp3.exists() and raw_mp3.stat().st_size > 256:
            shutil.copy2(raw_mp3, out_path)
            return out_path
    except Exception as exc:
        print(f"[warn] gTTS synthesis failed ({exc})", file=sys.stderr)
    finally:
        raw_mp3.unlink(missing_ok=True)
    return None


def synthesize_scene_voice(text: str, voice_plan: dict | None, out_path: Path, cache_dir: Path, language: str = "vi") -> tuple[Path | None, str | None, list[dict[str, Any]], int]:
    """Unified studio voice provider chain: elevenlabs -> edge-tts -> gtts.
    Returns (path, provider_used, exact_word_timings, elevenlabs_billed_chars)."""
    if not text.strip():
        return None, None, [], 0
    plan = voice_plan or {"provider": "auto"}
    provider = str(plan.get("provider", "auto") or "auto").lower().strip()

    if provider in ("elevenlabs", "auto"):
        res, words, billed = elevenlabs_tts_with_timings(text, plan, out_path, cache_dir)
        if res is not None:
            return res, "elevenlabs", words, billed

    if provider in ("edge-tts", "auto", "elevenlabs"):
        res, e_words = _edge_tts_sync(text, plan, out_path, cache_dir, language=language)
        if res is not None:
            return res, "edge-tts", e_words, 0

    if provider in ("gtts", "auto", "edge-tts", "elevenlabs"):
        res = _gtts_sync(text, plan, out_path, cache_dir, language=language)
        if res is not None:
            return res, "gtts", [], 0

    return None, None, [], 0


def synthesize_sfx(kind: str, sr: int = 44100) -> np.ndarray:
    """Deterministic procedural SFX tailored to editorial documentary & sketchpad animation."""
    kind = (kind or "pop").lower().strip()
    if kind == "shutter":
        dur = 0.14
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        rng = np.random.default_rng(404)
        click1 = rng.normal(0, 0.55, t.shape).astype(np.float32) * np.exp(-t * 95.0)
        t2 = np.maximum(0.0, t - 0.048)
        click2 = rng.normal(0, 0.35, t.shape).astype(np.float32) * np.exp(-t2 * 85.0) * (t >= 0.048)
        return np.clip((click1 + click2) * 0.42, -1.0, 1.0)
    if kind in ("hit", "boom"):
        dur = 0.65 if kind == "boom" else 0.55
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        freq = (78.0 if kind == "boom" else 92.0) * np.exp(-t * 5.5) + 32.0
        sub = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 4.6)
        return np.clip(sub * (0.56 if kind == "boom" else 0.45), -1.0, 1.0)
    if kind == "riser":
        dur = 0.72
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        prog = t / dur
        rng = np.random.default_rng(707)
        noise = rng.normal(0.0, 1.0, t.shape).astype(np.float32)
        k = np.ones(18, dtype=np.float32) / 18.0
        smooth_n = np.convolve(noise, k, mode="same")
        sweep_f = 180.0 + 760.0 * (prog ** 2.1)
        tone = np.sin(2 * np.pi * np.cumsum(sweep_f) / sr) * 0.28
        env = (prog ** 2.2) * np.exp(-np.maximum(0.0, prog - 0.92) * 38.0)
        return np.clip((smooth_n * 0.30 + tone) * env * 0.45, -1.0, 1.0).astype(np.float32)
    if kind == "stamp":
        dur = 0.24
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        freq = 145.0 * np.exp(-t * 16.0) + 42.0
        thud = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 18.0)
        rng = np.random.default_rng(101)
        snap = rng.normal(0, 0.35, t.shape).astype(np.float32) * np.exp(-t * 55.0)
        return np.clip((thud * 0.75 + snap * 0.45) * 0.48, -1.0, 1.0)
    if kind == "ding":
        dur = 0.45
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        sig = (
            0.55 * np.sin(2 * np.pi * 1046.5 * t)
            + 0.30 * np.sin(2 * np.pi * 1568.0 * t)
            + 0.15 * np.sin(2 * np.pi * 2093.0 * t)
        ) * np.exp(-t * 7.5)
        return (sig * 0.24).astype(np.float32)
    if kind == "whoosh":
        dur = 0.26
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        rng = np.random.default_rng(202)
        noise = rng.normal(0, 1.0, t.shape).astype(np.float32)
        # Smooth bandpass-like moving average
        win = 28
        kernel = np.ones(win, dtype=np.float32) / win
        smooth = np.convolve(noise, kernel, mode="same")
        env = np.sin(np.pi * (t / dur)) ** 1.8
        return (smooth * env * 0.28).astype(np.float32)
    if kind == "scribble":
        dur = 0.18
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        rng = np.random.default_rng(303)
        noise = rng.normal(0, 0.35, t.shape).astype(np.float32)
        mod = 0.5 + 0.5 * np.sin(2 * np.pi * 34.0 * t)
        env = np.sin(np.pi * (t / dur))
        return (noise * mod * env * 0.16).astype(np.float32)
    # Default: warm wooden pop
    dur = 0.11
    t = np.arange(int(dur * sr), dtype=np.float32) / sr
    freq = 320.0 + 420.0 * (t / dur)
    sig = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 28.0)
    return (sig * 0.28).astype(np.float32)


def synthesize_bed(genre: str, duration_sec: float, sr: int = 44100) -> np.ndarray:
    """Warm procedural documentary/essay music bed with low-pass warmth, subtle texture & 3-act dynamics."""
    n = max(1, int(duration_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    if genre in ("sketch-economics-essay", "editorial-documentary"):
        chords = (
            [
                (196.00, 233.08, 293.66, 349.23),  # Gm7 (cinematic investigative tension)
                (174.61, 220.00, 261.63, 329.63),  # Fmaj7
                (155.56, 196.00, 233.08, 293.66),  # Ebmaj7
                (146.83, 220.00, 261.63, 293.66),  # Dm7sus4
            ]
            if genre == "editorial-documentary"
            else [
                (261.63, 329.63, 392.00, 493.88),  # Cmaj7
                (220.00, 261.63, 329.63, 392.00),  # Am7
                (174.61, 220.00, 261.63, 329.63),  # Fmaj7
                (196.00, 246.94, 293.66, 329.63),  # G6
            ]
        )
        bar_sec = 3.2 if genre == "editorial-documentary" else 2.6
        sig = np.zeros(n, dtype=np.float32)
        total_bars = int(math.ceil(duration_sec / bar_sec))
        rng = np.random.default_rng(1729)
        for bar_i in range(total_bars):
            s0 = int(bar_i * bar_sec * sr)
            s1 = min(n, int((bar_i + 1) * bar_sec * sr))
            if s1 <= s0:
                continue
            lt = np.arange(s1 - s0, dtype=np.float32) / sr
            chord = chords[bar_i % len(chords)]
            # 3-act macro energy curve (calm intro -> richer middle -> resolved outro)
            prog = (bar_i + 0.5) / max(1, total_bars)
            act_energy = 0.72 + 0.35 * math.sin(prog * math.pi)
            # Warm detuned analog pad (slow swell + natural decay)
            pad_env = (1.0 - np.exp(-lt * 4.2)) * np.exp(-lt * 0.42)
            bar_sig = np.zeros_like(lt)
            for idx_f, f_hz in enumerate(chord):
                detune = 1.0 + (0.0024 if idx_f % 2 == 0 else -0.0024)
                bar_sig += 0.036 * np.sin(2 * np.pi * f_hz * lt) * pad_env
                bar_sig += 0.022 * np.sin(2 * np.pi * (f_hz * detune) * lt + 0.35) * pad_env
                bar_sig += 0.008 * np.sin(2 * np.pi * (f_hz * 0.5) * lt) * pad_env
            # Deep sub-bass anchor on beat 0 & soft pulse on beat 2
            bass_f = chord[0] * 0.5
            for bi, b_off in enumerate((0.0, bar_sec * 0.5)):
                m = lt >= b_off
                bt = lt[m] - b_off
                amp = 0.085 if bi == 0 else 0.045 * act_energy
                bar_sig[m] += amp * np.sin(2 * np.pi * bass_f * bt) * np.exp(-bt * 2.8)
            # Subtle muted piano/felt pulse only during mid-body energy
            if act_energy > 0.80:
                for step in range(4):
                    st_off = step * (bar_sec * 0.25)
                    m = lt >= st_off
                    st = lt[m] - st_off
                    note = chord[(step + bar_i) % len(chord)] * (1.5 if step % 2 == 1 else 2.0)
                    bar_sig[m] += 0.015 * act_energy * np.sin(2 * np.pi * note * st) * np.exp(-st * 8.5)
            # Soft brushed air shaker on off-beats for organic texture
            for sh_off in (bar_sec * 0.25, bar_sec * 0.75):
                m = lt >= sh_off
                st = lt[m] - sh_off
                env_sh = np.exp(-st * 28.0) * (st < 0.14)
                bar_sig[m] += rng.normal(0.0, 0.012, st.shape).astype(np.float32) * env_sh * act_energy
            sig[s0:s1] += bar_sig * act_energy

        # Warm analog low-pass smoothing (removes synthetic sine harshness)
        lp_k = np.hanning(15).astype(np.float32)
        lp_k /= lp_k.sum()
        sig = np.convolve(sig, lp_k, mode="same").astype(np.float32)

        fade = min(1.8, duration_sec * 0.15)
        ramp = int(sr * fade)
        if ramp > 0 and ramp * 2 < n:
            sig[:ramp] *= np.linspace(0, 1, ramp, dtype=np.float32)
            sig[-ramp:] *= np.linspace(1, 0, ramp, dtype=np.float32)
        return (sig * 0.55).astype(np.float32)
    if genre == "pixel-retro-arcade":
        base = 220.0
        sig = 0.10 * np.sign(np.sin(2 * np.pi * base * t))
        sig += 0.05 * np.sign(np.sin(2 * np.pi * base * 1.5 * t))
        sig += 0.03 * np.sign(np.sin(2 * np.pi * base * 2.0 * t))
        beat = (np.sin(2 * np.pi * 2.0 * t) > 0.7).astype(np.float32)
        sig *= 0.6 + 0.4 * beat
    elif genre == "vox-documentary":
        base = 55.0
        sig = 0.10 * np.sin(2 * np.pi * base * t)
        sig += 0.05 * np.sin(2 * np.pi * base * 1.5 * t + 0.4)
        pulse = 0.5 + 0.5 * np.sin(2 * np.pi * 0.5 * t)
        sig *= pulse
    else:
        base = 110.0
        sig = 0.08 * np.sin(2 * np.pi * base * t)
        sig += 0.04 * np.sin(2 * np.pi * base * 1.25 * t + 1.1)
    fade = min(1.0, duration_sec / 1.5)
    env = np.ones_like(t)
    ramp = int(sr * fade)
    if ramp > 0:
        env[:ramp] = np.linspace(0, 1, ramp)
        env[-ramp:] = np.linspace(1, 0, ramp)
    return (sig * env * 0.5).astype(np.float32)


def _group_audio_beats(scenes: list[CompiledScene]) -> list[list[CompiledScene]]:
    """Group consecutive scenes sharing the same non-empty `audioGroup` / `narrationGroup`
    into one continuous spoken narration segment so visual cuts flow with zero robotic pauses."""
    groups: list[list[CompiledScene]] = []
    for sc in scenes:
        grp_id = str(sc.raw.get("audioGroup") or sc.raw.get("narrationGroup") or "").strip()
        if grp_id and groups:
            prev_id = str(groups[-1][0].raw.get("audioGroup") or groups[-1][0].raw.get("narrationGroup") or "").strip()
            if prev_id == grp_id:
                groups[-1].append(sc)
                continue
        groups.append([sc])
    return groups


def _split_group_timings(
    group: list[CompiledScene],
    spoken_sec: float,
    raw_words: list[dict[str, Any]],
    group_start_sec: float,
    lead_in_sec: float,
    end_pause_sec: float,
) -> list[CompiledScene]:
    """Slice one continuous audio group's word timings across its visual scenes at exact word boundaries."""
    counts = [max(0, len(sc.narration.split())) for sc in group]
    total_words = sum(counts)

    # Single-scene group fast path
    if len(group) == 1:
        sc = group[0]
        min_dur = float(sc.raw.get("minDurationSec", 2.0) or 2.0)
        explicit_pause = sc.raw.get("pauseAfterSec")
        pause = float(explicit_pause) if explicit_pause is not None else end_pause_sec
        dur = round(max(min_dur, spoken_sec + lead_in_sec + pause), 3)
        ns = CompiledScene(index=sc.index, raw=sc.raw, start_sec=round(group_start_sec, 3), duration_sec=dur)
        if raw_words:
            ns.words = [
                CompiledWord(
                    word=str(item["word"]),
                    start_sec=ns.start_sec + lead_in_sec + float(item["start"]),
                    end_sec=ns.start_sec + lead_in_sec + float(item["end"]),
                    is_keyword=_is_keyword_word(str(item["word"])),
                )
                for item in raw_words
            ]
        else:
            ns.words = build_word_timings(sc.narration, ns.start_sec + lead_in_sec, max(0.5, spoken_sec))
        return [ns]

    # Multi-scene continuous beat group: map exact word slices onto each scene
    if not raw_words:
        # Build proportional fallback word timings across the full spoken segment
        joined = " ".join(sc.narration for sc in group if sc.narration)
        synth_w = build_word_timings(joined, 0.0, max(0.5, spoken_sec))
        raw_words = [{"word": w.word, "start": w.start_sec, "end": w.end_sec} for w in synth_w]

    n_aligned = len(raw_words)
    out_scenes: list[CompiledScene] = []
    cur_t = group_start_sec
    word_cursor = 0

    for gi, (sc, wc) in enumerate(zip(group, counts)):
        is_last = gi == len(group) - 1
        if total_words > 0 and n_aligned > 0:
            if is_last:
                slice_end = n_aligned
            else:
                # Proportional alignment in case TTS tokenizer splits punctuation slightly differently
                share = max(1, int(round((wc / float(total_words)) * n_aligned)))
                slice_end = min(n_aligned, word_cursor + share)
            chunk_w = raw_words[word_cursor:slice_end]
            word_cursor = slice_end
        else:
            chunk_w = []

        if is_last:
            explicit_pause = sc.raw.get("pauseAfterSec")
            tail_pause = float(explicit_pause) if explicit_pause is not None else end_pause_sec
            scene_end = group_start_sec + lead_in_sec + spoken_sec + tail_pause
        elif word_cursor < n_aligned:
            # Cut cleanly right at the start of the next scene's first spoken word!
            next_start_rel = float(raw_words[word_cursor]["start"])
            prev_end_rel = float(chunk_w[-1]["end"]) if chunk_w else next_start_rel
            cut_rel = 0.5 * (prev_end_rel + next_start_rel)
            scene_end = group_start_sec + lead_in_sec + cut_rel
        else:
            scene_end = cur_t + max(1.5, spoken_sec / len(group))

        dur = round(max(0.8, scene_end - cur_t), 3)
        ns = CompiledScene(index=sc.index, raw=sc.raw, start_sec=round(cur_t, 3), duration_sec=dur)
        ns.words = [
            CompiledWord(
                word=str(item["word"]),
                start_sec=group_start_sec + lead_in_sec + float(item["start"]),
                end_sec=group_start_sec + lead_in_sec + float(item["end"]),
                is_keyword=_is_keyword_word(str(item["word"])),
            )
            for item in chunk_w
        ]
        out_scenes.append(ns)
        cur_t += dur

    return out_scenes


def prepare_audio_and_sync_brief(
    brief: dict,
    compiled: CompiledBrief,
    out_wav: Path,
    work_dir: Path,
) -> tuple[CompiledBrief, dict]:
    """Synthesize real TTS per scene or continuous `audioGroup`, sync scene durations & exact
    word-level captions, mix restrained SFX & auto-ducked real/procedural BGM."""
    audio_plan = brief.get("audio", {}) or {}
    sr = 44100
    language = str(brief.get("meta", {}).get("language", "vi") or "vi")
    voice_plan = audio_plan.get("voice")
    sync_to_voice = bool(
        audio_plan.get("syncDurationToVoice", compiled.genre in ("sketch-economics-essay", "editorial-documentary"))
    )
    default_pause = float(audio_plan.get("scenePauseSec", 0.24))
    lead_in_sec = 0.06

    cache_dir = ROOT_DIR / "cache" / "tts"
    groups = _group_audio_beats(compiled.scenes)
    group_pcms: list[np.ndarray | None] = [None] * len(groups)
    group_word_timings: list[list[dict[str, Any]]] = [[] for _ in groups]
    providers_used: set[str] = set()
    voice_clips = 0
    elevenlabs_billed_chars = 0

    def _group_pacing(grp: list[CompiledScene]) -> str:
        for sc in grp:
            pm = str(sc.raw.get("pacingMode") or (sc.raw.get("docScene") or {}).get("pacingMode") or "").lower().strip()
            if pm:
                return pm
        return "deep-explain"

    def _voice_plan_for_group(grp: list[CompiledScene]) -> dict | None:
        if not isinstance(voice_plan, dict):
            return voice_plan
        plan = dict(voice_plan)
        pm = _group_pacing(grp)
        base_speed = float(plan.get("speed") or 1.02)
        base_style = float(plan.get("style") or 0.25)
        if pm == "hook-punch":
            plan["speed"] = round(min(1.15, base_speed * 1.06), 2)
            plan["style"] = round(min(0.65, max(base_style, 0.42)), 2)
        elif pm == "fast-escalate":
            plan["speed"] = round(min(1.14, base_speed * 1.05), 2)
            plan["style"] = round(min(0.55, max(base_style, 0.34)), 2)
        elif pm == "twist-drop":
            plan["speed"] = round(max(0.92, base_speed * 0.96), 2)
            plan["style"] = round(min(0.60, max(base_style, 0.38)), 2)
        return plan

    def _synth_group(g_idx: int) -> tuple[int, np.ndarray | None, str | None, list[dict[str, Any]], int]:
        grp = groups[g_idx]
        text = " ".join(s.narration for s in grp if s.narration).strip()
        prov_chk = str((voice_plan or {}).get("provider", "")).lower().strip() if isinstance(voice_plan, dict) else ""
        if prov_chk == "none" or voice_plan is False:
            return g_idx, None, None, [], 0
        if not text or (voice_plan is None and compiled.genre not in ("sketch-economics-essay", "editorial-documentary")):
            return g_idx, None, None, [], 0
        clip_path = work_dir / f"voice_g{g_idx:03d}.wav"
        grp_plan = _voice_plan_for_group(grp)
        res_path, used, w_timings, billed = synthesize_scene_voice(text, grp_plan, clip_path, cache_dir, language=language)
        if res_path is None:
            return g_idx, None, None, [], 0
        return g_idx, decode_pcm(res_path, sr), used, w_timings, billed

    if groups:
        prov_hint = str((voice_plan or {}).get("provider", "auto")).lower() if isinstance(voice_plan, dict) else "auto"
        # Edge-TTS WebSocket drops concurrent bursts; synthesize Edge sequentially (cached + fast), 2 workers for ElevenLabs
        is_eleven = prov_hint in ("elevenlabs", "auto") and bool(os.environ.get("ELEVENLABS_API_KEY"))
        max_tts_workers = 2 if is_eleven else 1
        idx0, pcm0, used0, wt0, b0 = _synth_group(0)
        group_pcms[idx0] = pcm0
        group_word_timings[idx0] = wt0
        elevenlabs_billed_chars += b0
        if pcm0 is not None:
            voice_clips += 1
        if used0:
            providers_used.add(used0)
        if len(groups) > 1:
            if max_tts_workers <= 1:
                for g_idx in range(1, len(groups)):
                    idx_i, pcm_i, used_i, wt_i, b_i = _synth_group(g_idx)
                    group_pcms[idx_i] = pcm_i
                    group_word_timings[idx_i] = wt_i
                    elevenlabs_billed_chars += b_i
                    if pcm_i is not None:
                        voice_clips += 1
                    if used_i:
                        providers_used.add(used_i)
            else:
                from concurrent.futures import ThreadPoolExecutor

                with ThreadPoolExecutor(max_workers=max_tts_workers) as tpool:
                    for idx_i, pcm_i, used_i, wt_i, b_i in tpool.map(_synth_group, range(1, len(groups))):
                        group_pcms[idx_i] = pcm_i
                        group_word_timings[idx_i] = wt_i
                        elevenlabs_billed_chars += b_i
                        if pcm_i is not None:
                            voice_clips += 1
                        if used_i:
                            providers_used.add(used_i)

    # Re-time scenes to exact spoken audio duration + exact word boundaries (supports continuous audioGroup!)
    group_starts: list[float] = []
    if sync_to_voice and voice_clips > 0:
        new_scenes: list[CompiledScene] = []
        cursor = 0.0
        for grp, pcm, wt in zip(groups, group_pcms, group_word_timings):
            group_starts.append(cursor)
            if pcm is not None and pcm.size > 0:
                spoken_sec = len(pcm) / float(sr)
                last_ds = grp[-1].raw.get("docScene") or {}
                grp_pm = _group_pacing(grp)
                is_act_end = bool(last_ds.get("chapter") or last_ds.get("layout") in ("hero-hook", "chapter-rehook", "quote-thesis"))
                if grp_pm in ("hook-punch", "fast-escalate"):
                    end_pause = min(default_pause, 0.14)
                elif grp_pm == "twist-drop":
                    end_pause = max(default_pause, 0.36)
                elif is_act_end:
                    end_pause = max(default_pause, 0.32)
                else:
                    end_pause = default_pause
                sliced = _split_group_timings(grp, spoken_sec, wt, cursor, lead_in_sec, end_pause)
                new_scenes.extend(sliced)
                cursor = sliced[-1].end_sec
            else:
                for sc in grp:
                    ns = CompiledScene(index=sc.index, raw=sc.raw, start_sec=round(cursor, 3), duration_sec=sc.duration_sec)
                    ns.words = build_word_timings(sc.narration, ns.start_sec, max(0.5, sc.duration_sec - 0.15))
                    new_scenes.append(ns)
                    cursor += sc.duration_sec
        compiled = CompiledBrief(
            raw=compiled.raw,
            scenes=new_scenes,
            total_duration_sec=round(cursor, 3),
            fps=compiled.fps,
            width=compiled.width,
            height=compiled.height,
            genre=compiled.genre,
        )
    else:
        for grp in groups:
            group_starts.append(grp[0].start_sec)

    total = compiled.total_duration_sec
    n = max(1, int(total * sr))
    voice_track = np.zeros(n, dtype=np.float32)
    sfx_track = np.zeros(n, dtype=np.float32)

    # Lay down each continuous audio group PCM smoothly with zero internal clipping
    for g_start, pcm in zip(group_starts, group_pcms):
        if pcm is not None and pcm.size > 0:
            start = int((g_start + lead_in_sec) * sr)
            end = min(n, start + len(pcm))
            if end > start:
                voice_track[start:end] += pcm[: end - start]

    # Compute normalized 30fps voice RMS envelope so rigged AI characters animate in lockstep with real speech!
    env_frames = max(1, int(math.ceil(total * compiled.fps)))
    spf = max(1, int(sr / max(1, compiled.fps)))
    raw_env = np.zeros(env_frames, dtype=np.float32)
    for fi in range(env_frames):
        s0 = fi * spf
        s1 = min(n, s0 + spf)
        if s1 > s0:
            seg = voice_track[s0:s1]
            raw_env[fi] = float(np.sqrt(np.mean(seg * seg)))
    p95 = float(np.percentile(raw_env, 95)) if raw_env.size else 0.0
    if p95 > 1e-4:
        norm_env = np.clip(raw_env / p95, 0.0, 1.0)
        # Mild 3-frame smoothing so character gestures never jitter harshly
        if norm_env.size >= 3:
            norm_env = np.convolve(norm_env, np.array([0.25, 0.5, 0.25], dtype=np.float32), mode="same")
        compiled.voice_envelope = tuple(round(float(v), 3) for v in norm_env)

    # Retention-aware SFX policy (`restrained` default: impact beats on hooks, chapter re-hooks, twists, stamps)
    auto_sfx_mode = str(audio_plan.get("autoSfx", "restrained") or "restrained").lower().strip()
    prev_theme = None
    for scene in compiled.scenes:
        sfx_cues = list(scene.raw.get("sfx") or [])
        ds = scene.raw.get("docScene") or {}
        pm = str(scene.raw.get("pacingMode") or ds.get("pacingMode") or "").lower().strip()
        cur_theme = str(ds.get("theme") or "")
        theme_changed = prev_theme is not None and cur_theme and cur_theme != prev_theme
        prev_theme = cur_theme or prev_theme

        if not sfx_cues and auto_sfx_mode != "none":
            if compiled.genre == "editorial-documentary":
                lay = str(ds.get("layout", ""))
                if scene.index == 0 or pm == "hook-punch":
                    sfx_cues.append({"kind": "boom", "atProgress": 0.01, "gain": 0.78})
                elif pm == "twist-drop" or lay == "chapter-rehook":
                    sfx_cues.append({"kind": "riser", "atProgress": 0.0, "gain": 0.65})
                    sfx_cues.append({"kind": "boom", "atProgress": 0.14, "gain": 0.75})
                elif auto_sfx_mode == "full" or theme_changed or ds.get("chapter"):
                    sfx_cues.append({"kind": "whoosh", "atProgress": 0.02, "gain": 0.60})
                if auto_sfx_mode == "full" and lay in ("photo-cutin", "split-evidence"):
                    sfx_cues.append({"kind": "shutter", "atProgress": 0.14})
                elif auto_sfx_mode == "full" and lay in ("data-chart", "story-flow", "model3d-showcase"):
                    sfx_cues.append({"kind": "pop", "atProgress": 0.16})
                if ds.get("stamp") or (ds.get("left") or {}).get("stamp") or (ds.get("right") or {}).get("stamp"):
                    sfx_cues.append({"kind": "stamp", "atProgress": 0.46})
            elif compiled.genre == "sketch-economics-essay":
                sk = scene.raw.get("sketchScene") or {}
                tpl = str(sk.get("template", ""))
                if scene.index == 0:
                    sfx_cues.append({"kind": "pop", "atProgress": 0.02})
                elif auto_sfx_mode == "full" or tpl in ("title-card", "monopoly-board"):
                    sfx_cues.append({"kind": "whoosh", "atProgress": 0.02})
                if sk.get("stamp") or (sk.get("left") or {}).get("stamp") or (sk.get("right") or {}).get("stamp"):
                    sfx_cues.append({"kind": "stamp", "atProgress": 0.52})
                elif tpl == "monopoly-board":
                    sfx_cues.append({"kind": "ding", "atProgress": 0.25})

        for cue in sfx_cues:
            at_p = float(cue.get("atProgress", 0.05) or 0.05)
            sfx_gain = float(cue.get("gain", 0.72) or 0.72)
            sfx_pcm = synthesize_sfx(str(cue.get("kind", "pop")), sr) * sfx_gain
            s_idx = int((scene.start_sec + at_p * scene.duration_sec) * sr)
            e_idx = min(n, s_idx + len(sfx_pcm))
            if 0 <= s_idx < e_idx:
                sfx_track[s_idx:e_idx] += sfx_pcm[: e_idx - s_idx]

    missing_voice = max(0, len(groups) - voice_clips) if voice_clips > 0 else 0
    if missing_voice > 0:
        print(f"[warn] {missing_voice}/{len(groups)} audioGroups missing voice audio!", file=sys.stderr)
    report: dict[str, Any] = {
        "voiceClips": voice_clips,
        "audioGroups": len(groups),
        "missingVoiceGroups": missing_voice,
        "ttsProvider": ",".join(sorted(providers_used)) if providers_used else None,
        "elevenlabsBilledChars": elevenlabs_billed_chars,
        "bed": False,
        "music": None,
        "syncedToVoice": sync_to_voice and voice_clips > 0,
    }

    # Music: portable real BGM file (brief `sourcePath` or `STUDIO_BGM_PATH` env) -> upgraded procedural bed
    music_plan = audio_plan.get("music") or {}
    music_source_raw = music_plan.get("sourcePath") or os.environ.get("STUDIO_BGM_PATH")
    music_path = resolve_portable_path(str(music_source_raw)) if music_source_raw else None
    music = None
    if music_path is not None:
        pcm = decode_pcm(music_path, sr)
        if len(pcm) < n:
            reps = int(math.ceil(n / max(1, len(pcm))))
            pcm = np.tile(pcm, reps)[:n]
        else:
            pcm = pcm[:n]
        # Smooth fade-in/out on looped real BGM
        fade_n = min(int(sr * 1.5), n // 4)
        if fade_n > 0:
            pcm[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
            pcm[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
        music = pcm * (10 ** (float(music_plan.get("gainDb", -15.0)) / 20.0))
        report["music"] = to_portable_path(music_path, ROOT_DIR)
    elif (not voice_clips) or compiled.genre in ("sketch-economics-essay", "editorial-documentary"):
        bed_gain = 10 ** (float(music_plan.get("gainDb", -16.0)) / 20.0)
        music = synthesize_bed(compiled.genre, total, sr) * (bed_gain * 3.0 if voice_clips else 1.0)
        report["bed"] = True

    mix = voice_track + sfx_track
    if music is not None:
        # Carve dramatic -24 dB BGM dropout pockets on twist-drop / musicDrop scenes (auditory pattern interrupt!)
        drop_env = np.ones(n, dtype=np.float32)
        for scene in compiled.scenes:
            ds = scene.raw.get("docScene") or {}
            pm = str(scene.raw.get("pacingMode") or ds.get("pacingMode") or "").lower().strip()
            if bool(scene.raw.get("musicDrop") or ds.get("musicDrop") or pm == "twist-drop"):
                d_s = max(0, int((scene.start_sec - 0.10) * sr))
                d_e = min(n, int((scene.start_sec + min(1.1, scene.duration_sec * 0.42)) * sr))
                if d_e > d_s:
                    drop_env[d_s:d_e] = 0.06
        if np.any(drop_env < 0.99):
            dk = np.ones(int(sr * 0.12), dtype=np.float32)
            dk /= dk.sum()
            drop_env = np.convolve(drop_env, dk, mode="same")

        if voice_clips > 0:
            duck_db = float(music_plan.get("duckAmountDb", -14.0))
            duck_gain = 10 ** (duck_db / 20.0)
            win = int(sr * 0.05)
            env = np.zeros(n, dtype=np.float32)
            for i in range(0, n, win):
                chunk = voice_track[i : i + win]
                env[i : i + win] = float(np.sqrt(np.mean(chunk ** 2))) if chunk.size else 0.0
            active = np.clip(env / 0.02, 0, 1)
            kernel = np.ones(int(sr * 0.14), dtype=np.float32)
            kernel /= kernel.sum()
            active = np.convolve(active, kernel, mode="same")
            gain = (1.0 + (duck_gain - 1.0) * active) * drop_env
            mix += music * gain
        else:
            mix += music * drop_env

    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.96:
        mix = mix * (0.96 / peak)

    write_wav(out_wav, mix, sr)
    report["durationSec"] = round(total, 2)
    report["sampleRate"] = sr
    return compiled, report


def build_audio_track(brief: dict, compiled: CompiledBrief, out_wav: Path,
                      work_dir: Path) -> dict:
    """Backward-compatible wrapper returning audio report."""
    _, report = prepare_audio_and_sync_brief(brief, compiled, out_wav, work_dir)
    return report


def apply_loudness(in_wav: Path, out_wav: Path, target_lufs: float, true_peak_db: float) -> bool:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False
    try:
        _run([
            ffmpeg, "-y", "-i", str(in_wav),
            "-af", f"loudnorm=I={target_lufs}:TP={true_peak_db}:LRA=11",
            "-ar", "44100", "-ac", "1", str(out_wav),
        ])
        return True
    except subprocess.CalledProcessError:
        return False


# ---------------------------------------------------------------------------
# Frame renderer
# ---------------------------------------------------------------------------

def _asset_layer(asset: dict, W: int, H: int, t_scene: float, scene_p: float) -> Image.Image | None:
    path = asset.get("path")
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        img = Image.open(p).convert("RGB")
    except Exception:
        return None

    # Reference frames often carry burned-in subtitles; allow the brief to crop
    # that band before it is scaled into the frame.
    crop_bottom = float(asset.get("cropBottomRatio", 0.0) or 0.0)
    if 0.0 < crop_bottom < 0.9:
        img = img.crop((0, 0, img.width, int(img.height * (1.0 - crop_bottom))))

    zoom = 1.0
    pan_x = pan_y = 0
    motion = asset.get("motion", "ken-burns-in")
    if motion == "ken-burns-in":
        zoom = 1.0 + 0.12 * scene_p
    elif motion == "ken-burns-out":
        zoom = 1.12 - 0.12 * scene_p
    elif motion == "pan-left":
        pan_x = int(-W * 0.06 + W * 0.12 * scene_p)
    elif motion == "pan-right":
        pan_x = int(W * 0.06 - W * 0.12 * scene_p)

    scale = max(W / img.width, H / img.height) * zoom
    nw, nh = max(1, int(img.width * scale)), max(1, int(img.height * scale))
    resized = img.resize((nw, nh), Image.LANCZOS)
    left = max(0, min(nw - W, (nw - W) // 2 + pan_x))
    top = max(0, min(nh - H, (nh - H) // 2 + pan_y))
    cropped = resized.crop((left, top, left + W, top + H))

    layout = asset.get("layout", "full")
    if layout == "full" or layout == "background":
        return cropped
    # Card layouts: draw a rounded card occupying one third of the frame.
    card_w = int(W * 0.38)
    card_h = int(H * 0.42)
    card = cropped.resize((card_w, card_h), Image.LANCZOS)
    mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card_w, card_h], radius=18, fill=255)
    card_rgba = card.convert("RGBA")
    card_rgba.putalpha(mask)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x = int(W * 0.06) if layout == "card-left" else int(W - W * 0.06 - card_w)
    y = int(H * 0.24)
    layer.alpha_composite(card_rgba, (x, y))
    border = ImageDraw.Draw(layer)
    border.rounded_rectangle([x, y, x + card_w, y + card_h], radius=18, outline=(255, 255, 255, 90), width=2)
    return layer.convert("RGB")


def resolve_brief_assets(brief_path: Path, force: bool = False) -> dict[str, Any]:
    """Resolve all declared `web`, `ai-image`, and `3d-model` assets inside a DirectorBrief JSON
    using the real Studio pipelines (Wikipedia/Openverse/Wikimedia, Pollinations/Perchance/AI-Horde,
    Khronos/PolyHaven 3D), write verified local paths + citations back to the JSON, and return a report."""
    from concurrent.futures import ThreadPoolExecutor

    sidecar_dir = str(ROOT_DIR / "services" / "ai-sidecar")
    if sidecar_dir not in sys.path:
        sys.path.insert(0, sidecar_dir)
    from pipelines.ai_image_gen import FreeAIImageGenerator
    from pipelines.asset_hunter import AutonomousAssetHunter
    from pipelines.model3d_hunter import Free3DModelHunter

    brief_path = Path(brief_path).resolve()
    brief = json.loads(brief_path.read_text(encoding="utf-8"))

    web_hunter = AutonomousAssetHunter(cache_dir=str(ROOT_DIR / "cache" / "assets"))
    ai_gen = FreeAIImageGenerator(cache_dir=str(ROOT_DIR / "cache" / "ai_images"))
    m3d_hunter = Free3DModelHunter(cache_dir=str(ROOT_DIR / "cache" / "models3d"))

    # Collect every asset slot across scenes (`web`, `video`, `ai-image`, `3d-model`, incl. montageAssets)
    valid_sources = ("web", "video", "ai-image", "3d-model")
    slots: list[tuple[str, dict[str, Any]]] = []
    for idx, sc in enumerate(brief.get("scenes") or []):
        sid = str(sc.get("id") or f"s{idx + 1}")
        if isinstance(sc.get("asset"), dict) and sc["asset"].get("source") in valid_sources:
            slots.append((sid, sc["asset"]))
        for mi, ma in enumerate(list(sc.get("montageAssets") or [])):
            if isinstance(ma, dict) and ma.get("source") in valid_sources:
                slots.append((f"{sid}.montage[{mi}]", ma))
        ds = sc.get("docScene")
        if isinstance(ds, dict):
            if isinstance(ds.get("asset"), dict) and ds["asset"].get("source") in valid_sources:
                slots.append((f"{sid}.doc", ds["asset"]))
            for mi, ma in enumerate(list(ds.get("montageAssets") or ds.get("assets") or [])):
                if isinstance(ma, dict) and ma.get("source") in valid_sources:
                    slots.append((f"{sid}.doc.montage[{mi}]", ma))
            for side_key in ("left", "right"):
                sub = ds.get(side_key)
                if isinstance(sub, dict) and isinstance(sub.get("asset"), dict) and sub["asset"].get("source") in valid_sources:
                    slots.append((f"{sid}.{side_key}", sub["asset"]))

    def _resolve_one(item: tuple[str, dict[str, Any]]) -> dict[str, Any]:
        slot_id, asset = item
        src = str(asset.get("source") or "").lower()
        existing = str(asset.get("path") or "")
        resolved_existing = resolve_portable_path(existing, ROOT_DIR) if existing and not existing.startswith("procedural:") else None
        if not force and (existing.startswith("procedural:") or resolved_existing is not None):
            portable = existing if existing.startswith("procedural:") else to_portable_path(resolved_existing, ROOT_DIR)
            asset["path"] = portable
            return {"slot": slot_id, "source": src, "status": "already-resolved", "path": portable, "citation": asset.get("citation", "")}
        try:
            if src == "video":
                q = str(asset.get("query") or asset.get("searchQuery") or "").strip()
                pick_idx = int(asset.get("pickIndex", 0) or 0)
                try:
                    rec = web_hunter.hunt_web_video_sync(q, pick_index=pick_idx)
                except Exception:
                    try:
                        rec = web_hunter.hunt_web_image_sync(q, entity=asset.get("entity"), prefer_landscape=True, pick_index=pick_idx)
                    except Exception:
                        rec = ai_gen.generate_sync(q or "cinematic documentary footage frame")
                portable = to_portable_path(rec["localFilePath"], ROOT_DIR)
                asset["path"] = portable
                asset["citation"] = asset.get("citation") or rec.get("citation", "")
                asset["resolvedProvider"] = (rec.get("origin") or {}).get("provider", "video")
                return {
                    "slot": slot_id, "source": src, "status": "ok",
                    "provider": asset["resolvedProvider"], "path": portable,
                    "citation": asset["citation"], "relevanceScore": rec.get("relevanceScore"),
                }
            if src == "web":
                q = str(asset.get("query") or asset.get("searchQuery") or "").strip()
                ent = str(asset.get("entity") or "").strip() or None
                pick_idx = int(asset.get("pickIndex", 0) or 0)
                try:
                    rec = web_hunter.hunt_web_image_sync(q, entity=ent, prefer_landscape=True, pick_index=pick_idx)
                except Exception:
                    rec = ai_gen.generate_sync(q or (ent or "editorial documentary photo"))
                portable = to_portable_path(rec["localFilePath"], ROOT_DIR)
                asset["path"] = portable
                asset["citation"] = asset.get("citation") or rec.get("citation", "")
                asset["resolvedProvider"] = (rec.get("origin") or {}).get("provider", "web")
                return {
                    "slot": slot_id, "source": src, "status": "ok",
                    "provider": asset["resolvedProvider"], "path": portable,
                    "citation": asset["citation"], "relevanceScore": rec.get("relevanceScore"),
                    "alternateCandidates": rec.get("alternateCandidates", []),
                }
            if src == "ai-image":
                prompt = str(asset.get("prompt") or asset.get("query") or "").strip()
                prov = str(asset.get("provider") or "auto")
                rec = ai_gen.generate_sync(prompt, width=1024, height=576, provider=prov)
                portable = to_portable_path(rec["localFilePath"], ROOT_DIR)
                asset["path"] = portable
                asset["citation"] = asset.get("citation") or rec.get("citation", "")
                asset["resolvedProvider"] = (rec.get("origin") or {}).get("provider", "pollinations")
                return {"slot": slot_id, "source": src, "status": "ok", "provider": asset["resolvedProvider"], "path": portable, "citation": asset["citation"]}
            if src == "3d-model":
                q = str(asset.get("query") or asset.get("preset") or "globe").strip()
                preset = str(asset.get("preset") or "").strip() or None
                rec = m3d_hunter.hunt_3d_model_sync(q, preset=preset)
                portable = to_portable_path(rec["localFilePath"], ROOT_DIR)
                asset["path"] = portable
                asset["citation"] = asset.get("citation") or rec.get("citation", "")
                asset["resolvedProvider"] = (rec.get("origin") or {}).get("provider", "3d")
                return {"slot": slot_id, "source": src, "status": "ok", "provider": asset["resolvedProvider"], "path": portable, "citation": asset["citation"]}
        except Exception as exc:
            return {"slot": slot_id, "source": src, "status": "error", "error": str(exc)}
        return {"slot": slot_id, "source": src, "status": "skipped"}

    results: list[dict[str, Any]] = []
    if slots:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_resolve_one, slots))

    # Also resolve & auto-segment top-level `narrator` character sprite(s) & multi-pose dictionaries!
    nar_cfg = brief.get("narrator")
    if isinstance(nar_cfg, dict):
        img_raw = str(nar_cfg.get("imagePath") or nar_cfg.get("rigPath") or "").strip()
        resolved_img = resolve_portable_path(img_raw, ROOT_DIR) if img_raw else None
        if resolved_img is None and nar_cfg.get("prompt"):
            try:
                rec = ai_gen.generate_sync(
                    str(nar_cfg["prompt"]),
                    width=768,
                    height=1024,
                    provider=str(nar_cfg.get("provider") or "auto"),
                    style_suffix="standing front-facing character illustration, arms slightly out away from torso, clean flat solid green screen #00FF66 background, crisp editorial vector art, no text, no shadows",
                )
                resolved_img = Path(rec["localFilePath"])
                nar_cfg["imagePath"] = to_portable_path(resolved_img, ROOT_DIR)
            except Exception as exc:
                results.append({"slot": "narrator", "source": "ai-image", "status": "error", "error": str(exc)})
        if resolved_img is not None:
            portable_nar = to_portable_path(resolved_img, ROOT_DIR)
            nar_cfg["imagePath"] = portable_nar
            try:
                from character_rig_engine import auto_segment_character_rig

                rig = auto_segment_character_rig(resolved_img, cut_overrides=nar_cfg.get("cutOverrides"), force=force)
                results.append({
                    "slot": "narrator.rig",
                    "source": "character-rig",
                    "status": "ok",
                    "path": portable_nar,
                    "rigId": rig.rig_id,
                    "parts": sorted(rig.parts.keys()),
                })
            except Exception as exc:
                results.append({"slot": "narrator.rig", "source": "character-rig", "status": "error", "error": str(exc)})

        poses_cfg = nar_cfg.get("poses")
        if isinstance(poses_cfg, dict):
            from character_rig_engine import auto_segment_character_rig

            for pkey, pval in list(poses_cfg.items()):
                praw = str(pval.get("path") or pval.get("imagePath") or "") if isinstance(pval, dict) else str(pval or "")
                res_p = resolve_portable_path(praw, ROOT_DIR) if praw.strip() else None
                if res_p is not None:
                    port_p = to_portable_path(res_p, ROOT_DIR)
                    if isinstance(pval, dict):
                        pval["path"] = port_p
                    else:
                        poses_cfg[pkey] = port_p
                    try:
                        rig_p = auto_segment_character_rig(res_p, cut_overrides=nar_cfg.get("cutOverrides"), force=force)
                        results.append({"slot": f"narrator.poses.{pkey}", "source": "character-rig", "status": "ok", "path": port_p, "rigId": rig_p.rig_id})
                    except Exception as exc:
                        results.append({"slot": f"narrator.poses.{pkey}", "source": "character-rig", "status": "error", "error": str(exc)})

    if slots or isinstance(nar_cfg, dict):
        brief_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "ok": True,
        "briefPath": str(brief_path),
        "resolvedCount": sum(1 for r in results if r.get("status") in ("ok", "already-resolved")),
        "errorCount": sum(1 for r in results if r.get("status") == "error"),
        "assets": results,
    }


def render_frame(compiled: CompiledBrief, scene: CompiledScene, t: float,
                 t_scene: float, scene_p: float) -> Image.Image:
    W, H = compiled.width, compiled.height

    # Generalized multimedia documentary & visual essay renderer (real web photos/video + AI art + 3D + rigged narrator)
    if compiled.genre == "editorial-documentary" or scene.raw.get("docScene"):
        _script_dir = str(Path(__file__).resolve().parent)
        if _script_dir not in sys.path:
            sys.path.insert(0, _script_dir)
        from editorial_doc_renderer import render_editorial_doc_frame

        voice_amp = 0.38
        if compiled.voice_envelope:
            env_idx = min(len(compiled.voice_envelope) - 1, max(0, int(round(t * compiled.fps))))
            voice_amp = float(compiled.voice_envelope[env_idx])

        img = render_editorial_doc_frame(
            scene.raw,
            scene.words,
            t,
            t_scene,
            scene_p,
            W,
            H,
            voice_amp=voice_amp,
            default_narrator=compiled.raw.get("narrator"),
            scene_duration=scene.duration_sec,
        )
        grade = compiled.raw.get("colorGrade") or {}
        if grade.get("enabled"):
            img = apply_color_grade(img, grade)
        return img

    # Dedicated high-craft editorial hand-drawn sketchpad essay renderer
    if compiled.genre == "sketch-economics-essay" or scene.raw.get("sketchScene"):
        _script_dir = str(Path(__file__).resolve().parent)
        if _script_dir not in sys.path:
            sys.path.insert(0, _script_dir)
        from sketch_essay_renderer import render_sketch_essay_frame

        asset = scene.raw.get("asset") or {}
        asset_img = None
        asset_path = asset.get("path")
        if asset_path:
            p_obj = resolve_portable_path(str(asset_path), ROOT_DIR)
            if p_obj is not None:
                try:
                    asset_img = Image.open(p_obj).convert("RGB")
                except Exception:
                    asset_img = None
        img = render_sketch_essay_frame(
            scene.raw, scene.words, t, t_scene, scene_p, W, H, asset_img=asset_img
        )
        # Apply optional subtle color grade if explicitly enabled
        grade = compiled.raw.get("colorGrade") or {}
        if grade.get("enabled"):
            img = apply_color_grade(img, grade)
        return img

    cam = evaluate_camera(str(scene.raw.get("cameraRig", "static-stage-wide")), scene_p, t)

    img = Image.new("RGB", (W, H), (10, 12, 18))
    draw_backdrop(img, str(scene.raw.get("backdrop", "")), cam, t, compiled.genre)

    asset = scene.raw.get("asset") or {}
    asset_img = _asset_layer(asset, W, H, t_scene, scene_p)
    if asset_img is not None:
        opacity = float(asset.get("opacity", 1.0))
        if opacity >= 0.99:
            img = asset_img
        else:
            img = Image.blend(img, asset_img, max(0.0, min(1.0, opacity)))
        draw = ImageDraw.Draw(img)
        # Legibility gradient under captions.
        grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for gy in range(int(H * 0.22)):
            a = int(170 * (gy / (H * 0.22)))
            gd.line([(0, H - int(H * 0.22) + gy), (W, H - int(H * 0.22) + gy)], fill=(0, 0, 0, a))
        img = Image.alpha_composite(img.convert("RGBA"), grad).convert("RGB")

    # Stage layer (actors + widgets) with camera transform baked into coordinates.
    stage = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for widget in scene.raw.get("widgets", []) or []:
        draw_widget(stage, widget, t_scene, scene_p, cam, W, H)
    actor_boxes = []
    for actor in scene.raw.get("actors", []) or []:
        cx, cy, r = draw_actor(stage, actor, t_scene, cam, W, H,
                               pixel_mode=compiled.genre == "pixel-retro-arcade")
        actor_boxes.append((cx, cy, r))
    img = Image.alpha_composite(img.convert("RGBA"), stage).convert("RGB")

    # Grade
    img = apply_color_grade(img, compiled.raw.get("colorGrade", {}))

    # Effects (scene-local cues)
    for cue in scene.raw.get("effects", []) or []:
        cue = dict(cue)
        cue["_sceneDuration"] = scene.duration_sec
        intensity = _effect_intensity(cue, scene_p)
        if intensity > 0:
            img = apply_effect(img, str(cue.get("effectId", "")), intensity, t_scene)

    # Captions last so they always read cleanly.
    img = draw_captions(img, scene, t, str(scene.raw.get("captionStyleId", "hormozi-punch")))
    return img


_VARIETY_TRANSITIONS = (
    "whip-pan-left",
    "split-shutter",
    "iris-circle",
    "whip-pan-right",
    "zoom-punch-cut",
    "crossfade",
)
_BEAT_FAST_TRANSITIONS = (
    "whip-pan-left",
    "split-shutter",
    "whip-pan-right",
    "zoom-punch-cut",
    "crossfade",
)


def _scene_raw_dict(sc: Any) -> dict[str, Any]:
    return sc.raw if hasattr(sc, "raw") else (sc if isinstance(sc, dict) else {})


def resolve_scene_transition(
    scenes: Sequence[Any],
    scene_idx: int,
    *,
    genre: str = "editorial-documentary",
) -> tuple[str, float]:
    """Smart Variety Transition Scheduler: honors explicit transitionIn and never repeats back-to-back."""
    if scene_idx <= 0 or scene_idx >= len(scenes):
        return "cut", 0.0

    dark_set = {"obsidian", "navy"}
    prev_resolved_type = "cut"
    cur_res = ("cut", 0.0)
    var_cursor = 0

    for i in range(1, scene_idx + 1):
        raw = _scene_raw_dict(scenes[i])
        prev_raw = _scene_raw_dict(scenes[i - 1])
        trans = raw.get("transitionIn")
        if isinstance(trans, dict) and trans.get("type"):
            t_type = str(trans.get("type", "cut")).lower().strip()
            t_dur = float(trans.get("durationSec", 0.25) or 0.0)
        elif genre in ("editorial-documentary", "sketch-economics-essay"):
            cur_grp = str(raw.get("audioGroup") or raw.get("narrationGroup") or "")
            prev_grp = str(prev_raw.get("audioGroup") or prev_raw.get("narrationGroup") or "")
            cur_th = str((raw.get("docScene") or {}).get("theme") or "")
            prev_th = str((prev_raw.get("docScene") or {}).get("theme") or "")
            pacing = str(raw.get("pacingMode") or (raw.get("docScene") or {}).get("pacingMode") or "").lower().strip()

            if cur_th and prev_th and ((cur_th in dark_set) != (prev_th in dark_set)):
                cand_type = "dip-to-black" if prev_resolved_type != "dip-to-black" else "iris-circle"
                t_type, t_dur = cand_type, 0.28
            elif pacing in ("twist-drop", "hook-punch"):
                cand = "glitch-flash" if prev_resolved_type != "glitch-flash" else "zoom-punch-cut"
                t_type, t_dur = cand, 0.24
            elif cur_grp and cur_grp == prev_grp:
                cand = _BEAT_FAST_TRANSITIONS[var_cursor % len(_BEAT_FAST_TRANSITIONS)]
                if cand == prev_resolved_type:
                    var_cursor += 1
                    cand = _BEAT_FAST_TRANSITIONS[var_cursor % len(_BEAT_FAST_TRANSITIONS)]
                var_cursor += 1
                t_type, t_dur = cand, 0.18
            else:
                cand = _VARIETY_TRANSITIONS[var_cursor % len(_VARIETY_TRANSITIONS)]
                if cand == prev_resolved_type:
                    var_cursor += 1
                    cand = _VARIETY_TRANSITIONS[var_cursor % len(_VARIETY_TRANSITIONS)]
                var_cursor += 1
                t_type, t_dur = cand, 0.26
        else:
            t_type, t_dur = "cut", 0.0

        prev_resolved_type = t_type
        cur_res = (t_type, t_dur)

    return cur_res


def _directional_motion_blur(arr: np.ndarray, dx_px: float, dy_px: float, taps: int = 9) -> np.ndarray:
    """Fast vectorized directional motion blur streak along `(dx_px, dy_px)` in NumPy."""
    if abs(dx_px) < 1.0 and abs(dy_px) < 1.0:
        return arr
    h, w = arr.shape[:2]
    acc = np.zeros_like(arr, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    weight_sum = 0.0
    half = taps // 2
    for k in range(-half, half + 1):
        frac = k / float(max(1, half))
        w_tap = 1.0 - 0.55 * abs(frac)
        sx = np.clip(np.rint(xx + dx_px * frac).astype(np.int32), 0, w - 1)
        sy = np.clip(np.rint(yy + dy_px * frac).astype(np.int32), 0, h - 1)
        acc += arr[sy, sx].astype(np.float32) * w_tap
        weight_sum += w_tap
    return np.clip(acc / max(1e-5, weight_sum), 0, 255).astype(np.uint8)


def _zoom_rgb(im: Image.Image, zoom: float) -> Image.Image:
    if zoom <= 1.002:
        return im
    W, H = im.size
    inv = 1.0 / zoom
    x0 = (W - W * inv) * 0.5
    y0 = (H - H * inv) * 0.5
    return im.transform((W, H), Image.Transform.AFFINE, (inv, 0.0, x0, 0.0, inv, y0), resample=Image.Resampling.BICUBIC)


def apply_scene_transition(
    prev: Image.Image,
    cur: Image.Image,
    t_type: str,
    raw_a: float,
) -> Image.Image:
    """Apply a deterministic cinema transition between `prev` and `cur` at progress `raw_a` in [0..1]."""
    raw_a = max(0.0, min(1.0, float(raw_a)))
    a = raw_a * raw_a * (3.0 - 2.0 * raw_a)
    cubic_io = (4.0 * (raw_a ** 3)) if raw_a < 0.5 else (1.0 - ((-2.0 * raw_a + 2.0) ** 3) * 0.5)
    ease_out_c = 1.0 - (1.0 - raw_a) ** 3
    W, H = cur.size
    tt = (t_type or "crossfade").lower().strip()

    if tt in ("cut", ""):
        return cur

    if tt in ("whip-pan-left", "whip", "whip-pan"):
        shift = int(round(W * cubic_io))
        out = Image.new("RGB", (W, H), (0, 0, 0))
        out.paste(prev, (-shift, 0))
        out.paste(cur, (W - shift, 0))
        blur_px = math.sin(math.pi * raw_a) ** 1.2 * max(10.0, W * 0.042)
        arr = _directional_motion_blur(np.asarray(out), blur_px, 0.0, taps=9)
        seam_x = max(0, min(W - 1, W - shift))
        s0, s1 = max(0, seam_x - 3), min(W, seam_x + 3)
        if s1 > s0:
            arr[:, s0:s1, :] = np.clip(arr[:, s0:s1, :].astype(np.int16) + int(65 * math.sin(math.pi * raw_a)), 0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="RGB")

    if tt == "whip-pan-right":
        shift = int(round(W * cubic_io))
        out = Image.new("RGB", (W, H), (0, 0, 0))
        out.paste(prev, (shift, 0))
        out.paste(cur, (shift - W, 0))
        blur_px = math.sin(math.pi * raw_a) ** 1.2 * max(10.0, W * 0.042)
        arr = _directional_motion_blur(np.asarray(out), -blur_px, 0.0, taps=9)
        seam_x = max(0, min(W - 1, shift))
        s0, s1 = max(0, seam_x - 3), min(W, seam_x + 3)
        if s1 > s0:
            arr[:, s0:s1, :] = np.clip(arr[:, s0:s1, :].astype(np.int16) + int(65 * math.sin(math.pi * raw_a)), 0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="RGB")

    if tt == "whip-pan-up":
        shift = int(round(H * cubic_io))
        out = Image.new("RGB", (W, H), (0, 0, 0))
        out.paste(prev, (0, -shift))
        out.paste(cur, (0, H - shift))
        blur_py = math.sin(math.pi * raw_a) ** 1.2 * max(8.0, H * 0.048)
        arr = _directional_motion_blur(np.asarray(out), 0.0, blur_py, taps=9)
        return Image.fromarray(arr, mode="RGB")

    if tt in ("iris-circle", "iris"):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dist = np.sqrt((xx - W * 0.5) ** 2 + (yy - H * 0.5) ** 2)
        max_r = math.hypot(W * 0.5, H * 0.5) + 8.0
        r_cur = max_r * cubic_io
        feather = max(4.0, W * 0.014)
        mask = np.clip((r_cur - dist + feather * 0.5) / feather, 0.0, 1.0)[..., None]
        p_arr = np.asarray(prev, dtype=np.float32)
        c_arr = np.asarray(cur, dtype=np.float32)
        blended = p_arr * (1.0 - mask) + c_arr * mask
        # Subtle glowing accent ring right on the expanding iris perimeter
        ring = np.exp(-((dist - r_cur) / max(2.0, feather * 0.45)) ** 2) * (1.0 - abs(raw_a - 0.5) * 1.4)
        ring = np.clip(ring, 0.0, 1.0)[..., None]
        rim_col = np.array([120.0, 215.0, 255.0], dtype=np.float32)
        blended = np.clip(blended + ring * rim_col * 0.55, 0, 255)
        return Image.fromarray(blended.astype(np.uint8), mode="RGB")

    if tt == "split-shutter":
        half_gap = int(round((W * 0.5) * cubic_io))
        mid_x = W // 2
        out = cur.copy()
        if half_gap < mid_x:
            left_prev = prev.crop((0, 0, mid_x, H))
            right_prev = prev.crop((mid_x, 0, W, H))
            out.paste(left_prev, (-half_gap, 0))
            out.paste(right_prev, (mid_x + half_gap, 0))
            d = ImageDraw.Draw(out, "RGBA")
            glow_a = int(215 * (1.0 - abs(raw_a - 0.45) * 1.3))
            if glow_a > 10:
                lx = mid_x - half_gap
                rx = mid_x + half_gap
                d.rectangle([lx - 2, 0, lx + 2, H], fill=(100, 210, 255, glow_a))
                d.rectangle([rx - 2, 0, rx + 2, H], fill=(100, 210, 255, glow_a))
        return out

    if tt in ("zoom-punch-cut", "zoom", "zoom-through"):
        if raw_a < 0.46:
            zp = (raw_a / 0.46) ** 2
            frame = _zoom_rgb(prev, 1.0 + 0.36 * zp)
            if raw_a > 0.34:
                flash = Image.new("RGB", (W, H), (240, 246, 255))
                frame = Image.blend(frame, flash, 0.28 * ((raw_a - 0.34) / 0.12))
            return frame
        sub_p = max(0.0, min(1.0, (raw_a - 0.46) / 0.54))
        sp = (1.0 - sub_p) ** 3
        frame = _zoom_rgb(cur, 1.0 + 0.24 * sp)
        if raw_a < 0.56:
            flash = Image.new("RGB", (W, H), (240, 246, 255))
            frame = Image.blend(frame, flash, 0.26 * (1.0 - (raw_a - 0.46) / 0.10))
        return frame

    if tt == "glitch-flash":
        base = prev if raw_a < 0.44 else cur
        arr = np.asarray(base, dtype=np.float32).copy()
        peak = math.sin(math.pi * raw_a) ** 1.3
        rgb_shift = max(2, int(round(14.0 * peak)))
        arr[..., 0] = np.roll(arr[..., 0], rgb_shift, axis=1)
        arr[..., 2] = np.roll(arr[..., 2], -rgb_shift, axis=1)
        rng = np.random.default_rng(1337 + int(raw_a * 24))
        for _ in range(5):
            y0 = int(rng.integers(0, max(1, H - 18)))
            bh = int(rng.integers(6, max(8, H // 14)))
            dx = int(rng.integers(-28, 29) * peak)
            if dx != 0:
                arr[y0 : min(H, y0 + bh)] = np.roll(arr[y0 : min(H, y0 + bh)], dx, axis=1)
        # Brief high-contrast flash right across the cut
        flash_amt = max(0.0, 1.0 - abs(raw_a - 0.45) / 0.14) * 0.48
        if flash_amt > 0.01:
            arr = arr * (1.0 - flash_amt) + 250.0 * flash_amt
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    if tt in ("wipe", "wipe-left"):
        split_x = int(W * (1.0 - a))
        out = prev.copy()
        out.paste(cur, (split_x, 0))
        return out
    if tt in ("slide", "slide-left"):
        shift = int(W * a)
        out = Image.new("RGB", (W, H), (0, 0, 0))
        out.paste(prev, (-shift, 0))
        out.paste(cur, (W - shift, 0))
        return out
    if tt == "slide-up":
        shift = int(H * a)
        out = Image.new("RGB", (W, H), (0, 0, 0))
        out.paste(prev, (0, -shift))
        out.paste(cur, (0, H - shift))
        return out
    if tt == "dip-to-black":
        black = Image.new("RGB", (W, H), (10, 13, 18))
        if raw_a < 0.5:
            return Image.blend(prev, black, raw_a * 2.0)
        return Image.blend(black, cur, (raw_a - 0.5) * 2.0)
    if tt == "flash":
        white = Image.new("RGB", (W, H), (248, 250, 255))
        if raw_a < 0.4:
            return Image.blend(prev, white, raw_a / 0.4)
        return Image.blend(white, cur, (raw_a - 0.4) / 0.6)
    return Image.blend(prev, cur, a)


def render_timeline_frame(compiled: CompiledBrief, frame_idx: int) -> Image.Image:
    """Render frame `frame_idx` including smooth cinema transitions (explicit or smart variety scheduler)."""
    fps = compiled.fps
    t = frame_idx / float(fps)
    scene_idx = len(compiled.scenes) - 1
    for idx, candidate in enumerate(compiled.scenes):
        if candidate.start_sec <= t < candidate.end_sec:
            scene_idx = idx
            break
    scene = compiled.scenes[scene_idx]
    t_scene = max(0.0, t - scene.start_sec)
    scene_p = 0.0 if scene.duration_sec <= 0 else min(1.0, t_scene / scene.duration_sec)
    cur = render_frame(compiled, scene, t, t_scene, scene_p)

    t_type, t_dur = resolve_scene_transition(compiled.scenes, scene_idx, genre=compiled.genre)

    if scene_idx > 0 and t_type != "cut" and t_dur > 0.01 and t_scene < t_dur:
        prev_scene = compiled.scenes[scene_idx - 1]
        prev = render_frame(compiled, prev_scene, prev_scene.end_sec - 0.01, prev_scene.duration_sec, 1.0)
        raw_a = max(0.0, min(1.0, t_scene / t_dur))
        return apply_scene_transition(prev, cur, t_type, raw_a)
    return cur


# Worker state for fast multiprocessing frame generation
_MP_COMPILED: CompiledBrief | None = None


def _mp_init(compiled: CompiledBrief) -> None:
    global _MP_COMPILED
    _MP_COMPILED = compiled


def _mp_render_chunk(frame_indices: list[int]) -> list[bytes]:
    assert _MP_COMPILED is not None
    return [render_timeline_frame(_MP_COMPILED, idx).tobytes() for idx in frame_indices]


def render_brief(brief_path: Path, output_mp4: Path, *, with_audio: bool = True,
                 max_frames: int | None = None, frame_dir: Path | None = None,
                 workers: int | None = None) -> dict:
    from concurrent.futures import ProcessPoolExecutor

    brief = json.loads(Path(brief_path).read_text(encoding="utf-8"))
    errors = validate_brief(brief)
    if errors:
        raise ValueError("Invalid brief:\n- " + "\n- ".join(errors))

    compiled = compile_brief(brief)
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise RuntimeError(
            "ffmpeg not found. Set FFMPEG_BIN or install ffmpeg "
            "(Playwright's bundled binary is also detected)."
        )

    work = Path(frame_dir) if frame_dir else Path(tempfile.mkdtemp(prefix="studio_brief_frames_"))
    work.mkdir(parents=True, exist_ok=True)
    cleanup = frame_dir is None

    try:
        # 1. Audio FIRST so scenes can sync cleanly to exact voiceover duration!
        audio_path = None
        audio_report: dict[str, Any] = {"enabled": False}
        if with_audio:
            raw_wav = work / "mix_raw.wav"
            compiled, audio_report = prepare_audio_and_sync_brief(brief, compiled, raw_wav, work)
            target = float(brief.get("audio", {}).get("loudnessTargetLufs", -14.0))
            true_peak = float(brief.get("audio", {}).get("truePeakDb", -1.5))
            mastered = work / "mix_mastered.wav"
            if apply_loudness(raw_wav, mastered, target, true_peak):
                audio_path = mastered
            else:
                audio_path = raw_wav
            audio_report["targetLufs"] = target

        fps = compiled.fps
        W, H = compiled.width, compiled.height
        total_frames = int(round(compiled.total_duration_sec * fps))
        if max_frames is not None:
            total_frames = min(total_frames, max_frames)

        output_mp4 = Path(output_mp4).resolve()
        output_mp4.parent.mkdir(parents=True, exist_ok=True)

        # 2. Stream raw RGB frames directly into FFmpeg (zero temp-JPG disk overhead)
        cmd = [
            ffmpeg, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(fps),
            "-i", "pipe:0",
        ]
        if audio_path is not None:
            cmd += ["-i", str(audio_path)]
        cmd += [
            "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        ]
        if audio_path is not None:
            cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += [str(output_mp4)]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        n_workers = workers if workers is not None else min(6, max(1, (os.cpu_count() or 2) - 1))
        chunk_size = 15
        chunks = [list(range(i, min(total_frames, i + chunk_size))) for i in range(0, total_frames, chunk_size)]

        try:
            if n_workers > 1 and total_frames >= 30 and frame_dir is None:
                with ProcessPoolExecutor(max_workers=n_workers, initializer=_mp_init, initargs=(compiled,)) as pool:
                    for rendered_chunk in pool.map(_mp_render_chunk, chunks):
                        for raw_bytes in rendered_chunk:
                            proc.stdin.write(raw_bytes)
            else:
                for i in range(total_frames):
                    frame = render_timeline_frame(compiled, i)
                    if frame_dir is not None:
                        frame.save(work / f"frame_{i:05d}.jpg", quality=92)
                    proc.stdin.write(frame.tobytes())
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.stdin = None

        _, stderr_bytes = proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg encode failed ({proc.returncode}): {stderr_bytes.decode('utf-8', errors='replace')[-800:]}")

        return {
            "ok": True,
            "outputMp4": str(output_mp4),
            "sizeBytes": output_mp4.stat().st_size,
            "durationSec": round(total_frames / fps, 2),
            "fps": fps,
            "width": W,
            "height": H,
            "genre": compiled.genre,
            "scenes": len(compiled.scenes),
            "frames": total_frames,
            "audio": audio_report,
            "ffmpeg": ffmpeg,
        }
    finally:
        if cleanup:
            shutil.rmtree(work, ignore_errors=True)


def render_probe_frames(brief_path: Path, out_dir: Path, frames_per_scene: int = 1) -> dict:
    brief = json.loads(Path(brief_path).read_text(encoding="utf-8"))
    errors = validate_brief(brief)
    if errors:
        raise ValueError("Invalid brief:\n- " + "\n- ".join(errors))
    compiled = compile_brief(brief)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    thumbs: list[tuple[str, Image.Image]] = []
    for scene in compiled.scenes:
        for k in range(max(1, frames_per_scene)):
            frac = 0.65 if frames_per_scene == 1 else (k + 1) / (frames_per_scene + 1)
            t = scene.start_sec + scene.duration_sec * frac
            frame = render_frame(compiled, scene, t, scene.duration_sec * frac, frac)
            path = out_dir / f"probe_s{scene.index:02d}_{k}.jpg"
            frame.save(path, quality=90)
            tpl = (
                (scene.raw.get("docScene") or {}).get("layout")
                or (scene.raw.get("sketchScene") or {}).get("template")
                or scene.raw.get("backdrop")
                or ""
            )
            eff_asset = scene.raw.get("asset") or (scene.raw.get("docScene") or {}).get("asset") or {}
            src_tag = eff_asset.get("resolvedProvider") or eff_asset.get("source") or ""
            label = f"S{scene.index + 1:02d} ({scene.duration_sec:.1f}s) · {tpl}" + (f" [{src_tag}]" if src_tag else "")
            thumbs.append((label, frame.resize((384, 216), Image.LANCZOS)))
            manifest.append({
                "sceneIndex": scene.index,
                "sceneId": scene.raw.get("id", f"scene_{scene.index + 1}"),
                "template": tpl,
                "progress": round(frac, 3),
                "timeSec": round(t, 3),
                "durationSec": scene.duration_sec,
                "path": str(path),
            })

    # Build one compact Contact Sheet image so cheap AI models (Hydrogen) can QA ALL scenes in 1 vision call!
    contact_path = out_dir / "contact_sheet.jpg"
    if thumbs:
        cols = min(4, len(thumbs))
        rows = int(math.ceil(len(thumbs) / cols))
        tw, th, pad, lbl_h = 384, 216, 12, 26
        sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lbl_h + pad) + pad), (28, 30, 36))
        sd = ImageDraw.Draw(sheet)
        lf = load_font("sans", 15)
        for idx, (lbl, im) in enumerate(thumbs):
            r, c = divmod(idx, cols)
            x = pad + c * (tw + pad)
            y = pad + r * (th + lbl_h + pad)
            sheet.paste(im, (x, y))
            sd.text((x + 4, y + th + 4), lbl, font=lf, fill=(235, 240, 248))
        sheet.save(contact_path, quality=86)

    return {
        "ok": True,
        "probeCount": len(manifest),
        "estimatedDurationSec": compiled.total_duration_sec,
        "contactSheetPath": str(contact_path),
        "frames": manifest,
        "width": compiled.width,
        "height": compiled.height,
        "genre": compiled.genre,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Render a DirectorBrief to MP4.")
    parser.add_argument("--brief", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--probe", help="Render probe frames into this directory instead of a video")
    parser.add_argument("--frames-per-scene", type=int, default=1)
    args = parser.parse_args()

    if args.probe:
        result = render_probe_frames(Path(args.brief), Path(args.probe), args.frames_per_scene)
    else:
        result = render_brief(Path(args.brief), Path(args.output), with_audio=not args.no_audio)
    print(json.dumps(result, ensure_ascii=False, indent=2))
