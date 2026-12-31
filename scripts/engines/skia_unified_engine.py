"""Unified Rust-Skia + In-Process OpenBone Batch Execution Engine (v31.0).

Drives `skia_cinematic_compositor.mjs` so an entire multi-shot episode renders in ONE
persistent Node/Skia process (sharing decomposed SVG puppet limb sprites, OpenBone
instances, fonts, backdrops, and grain textures across all shots at 60-200+ FPS).
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
COMPOSITOR_MJS = Path(__file__).resolve().parent / "skia_cinematic_compositor.mjs"


def find_node_bin() -> str | None:
    env_bin = os.environ.get("NODE_BIN")
    if env_bin and Path(env_bin).exists():
        return env_bin
    w = shutil.which("node")
    if w:
        return w
    for cand in (
        Path.home() / ".local" / "bin" / "node",
        Path("/usr/local/bin/node"),
        Path("/opt/homebrew/bin/node"),
    ):
        if cand.exists():
            return str(cand)
    return None


@functools.lru_cache(maxsize=1)
def probe_skia_compositor() -> dict[str, Any]:
    if os.environ.get("STUDIO_DISABLE_SKIA_ENGINE") == "1":
        return {"ok": False, "reason": "Disabled via STUDIO_DISABLE_SKIA_ENGINE=1"}
    node = find_node_bin()
    if not node or not COMPOSITOR_MJS.is_file():
        return {"ok": False, "reason": "Node.js or skia_cinematic_compositor.mjs missing"}
    try:
        proc = subprocess.run(
            [node, str(COMPOSITOR_MJS), "--probe"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip().splitlines()[-1])
        return {"ok": False, "reason": proc.stderr.strip()[:240] or f"rc={proc.returncode}"}
    except Exception as exc:
        return {"ok": False, "reason": str(exc)}


def skia_compositor_revision() -> str:
    return hashlib.sha256(COMPOSITOR_MJS.read_bytes()).hexdigest()


def compile_svg_to_obone_file(svg_path: Path, out_obone_path: Path) -> dict[str, Any]:
    """Compile an `svg-puppet-rig.v1` SVG into a validated `.obone` skeleton with IK, physics & state machine."""
    node = find_node_bin()
    if not node:
        raise RuntimeError("Node.js is required for SVG -> .obone compilation")
    out_obone_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [node, str(COMPOSITOR_MJS), "--compile-obone", str(svg_path), "--out", str(out_obone_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0 or not out_obone_path.is_file():
        raise RuntimeError(f"SVG -> .obone compile failed: {proc.stderr.strip()[-500:]}")
    return json.loads(proc.stdout)


def build_skia_job_spec(
    shot: dict[str, Any],
    timeline: dict[str, Any],
    output_mp4: Path,
    *,
    fps: int,
    width: int,
    height: int,
    draft: bool = False,
    animatic: bool = False,
) -> dict[str, Any]:
    shot_json = json.dumps(shot)
    media_paths = {k: v for k, v in (timeline.get("mediaPaths") or {}).items() if json.dumps(k) in shot_json}
    svg_paths = {k: v for k, v in (timeline.get("svgPaths") or {}).items() if json.dumps(k) in shot_json}
    return {
        "shot": shot,
        "artDirection": timeline.get("artDirection") or {},
        "mediaPaths": media_paths,
        "svgPaths": svg_paths,
        "output": str(output_mp4),
        "fps": int(fps),
        "width": int(width),
        "height": int(height),
        "draft": bool(draft),
        "animatic": bool(animatic),
    }


def render_skia_shots_batch(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Render N shots in ONE persistent Rust-Skia + OpenBone process."""
    if not jobs:
        return []
    node = find_node_bin()
    if not node:
        raise RuntimeError("Node.js not found for SkiaUnifiedRunner")
    total_dur = sum(float((j.get("shot") or {}).get("renderDurationSec") or (j.get("shot") or {}).get("durationSec") or 4.0) for j in jobs)
    timeout_sec = max(120, int(total_dur * 12))
    with TemporaryDirectory(prefix="skia_batch_") as tmp:
        batch_file = Path(tmp) / "jobs.json"
        batch_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [node, str(COMPOSITOR_MJS), "--batch", str(batch_file)],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"SkiaUnifiedRunner batch failed (rc={proc.returncode}): {proc.stderr.strip()[-700:]}")
        parsed = json.loads(proc.stdout)
        return list(parsed.get("results") or [])
