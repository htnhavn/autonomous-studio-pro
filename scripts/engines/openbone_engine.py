"""Lane B — UXCentury/open-bone Headless 2D Skeletal IK / Weighted-Mesh / State-Machine Backend.

Supports `shotKind: "openbone_rig_stage"` (and `svg_puppet_stage` with `obonePath` / `rigMode: "ik-mesh"`).
Uses `@openbone/cli` (`openbone export --format mp4`) in a single native pass with `OPENBONE_FFMPEG`,
supporting animations, Rive-style `--state-machine` + `--steps`, `--motion-blur`, and `--skin`.
Also provides `convert_svg_puppet_to_obone_manifest()` to bridge Helium's `svg-puppet-rig.v1`.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .native_vector_engine import JOINT_KEYS, _find_ffmpeg_and_hw

ROOT = Path(__file__).resolve().parents[2]


def _find_openbone_cmd() -> list[str] | None:
    env_bin = os.environ.get("OPENBONE_BIN")
    if env_bin and Path(env_bin).exists():
        return [env_bin]
    direct = shutil.which("openbone")
    if direct:
        return [direct]
    for cand in (
        Path.home() / ".local" / "bin" / "openbone",
        ROOT / "node_modules" / ".bin" / "openbone",
    ):
        if cand.exists():
            return [str(cand)]
    return None


def convert_svg_puppet_to_obone_manifest(svg_path: Path, out_json: Path) -> dict[str, Any]:
    """Extract `svg-puppet-rig.v1` bone hierarchy & `data-pivot` coordinates into an OpenBone rig descriptor."""
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    bones: list[dict[str, Any]] = []
    parent_map = {
        "upper-body": "puppet-root",
        "head": "upper-body",
        "arm-l": "upper-body",
        "forearm-l": "arm-l",
        "arm-r": "upper-body",
        "forearm-r": "arm-r",
        "leg-l": "puppet-root",
        "shin-l": "leg-l",
        "leg-r": "puppet-root",
        "shin-r": "leg-r",
    }
    id_nodes = {el.attrib["id"]: el for el in root.iter() if el.attrib.get("id")}
    bones.append({"name": "puppet-root", "parent": None, "x": 200.0, "y": 480.0})
    for jid in JOINT_KEYS:
        el = id_nodes.get(jid)
        px, py = 200.0, 260.0
        if el is not None and el.attrib.get("data-pivot"):
            parts = [p.strip() for p in el.attrib["data-pivot"].split(",") if p.strip()]
            if len(parts) == 2:
                try:
                    px, py = float(parts[0]), float(parts[1])
                except ValueError:
                    pass
        bones.append({"name": jid, "parent": parent_map.get(jid, "puppet-root"), "x": px, "y": py})

    manifest = {
        "format": "openbone-bridge.v1",
        "sourceSvg": str(svg_path),
        "viewBox": root.attrib.get("viewBox", "0 0 400 520"),
        "bones": bones,
        "ikConstraints": [
            {"name": "ik-leg-l", "bones": ["leg-l", "shin-l"], "target": "foot-target-l"},
            {"name": "ik-leg-r", "bones": ["leg-r", "shin-r"], "target": "foot-target-r"},
        ],
        "stateMachine": {
            "default": "idle",
            "states": ["idle", "walk", "talk", "point-accuse", "panic", "celebrate"],
        },
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


class OpenBoneBackend:
    """Lane B: In-process Skia + @openbone/runtime weighted-mesh IK & state-machine renderer (with CLI fallback)."""

    name = "open-bone"
    supports_skia_batch = True
    supported_shot_kinds: tuple[str, ...] = ("openbone_rig_stage",)

    def is_available(self) -> tuple[bool, str]:
        from .skia_unified_engine import probe_skia_compositor

        probe = probe_skia_compositor()
        if probe.get("ok") and probe.get("openboneInProcess"):
            return True, "In-process @openbone/runtime + Rust Skia multi-layer stage compositor ready"
        cmd = _find_openbone_cmd()
        if cmd:
            return True, f"openbone CLI ready ({' '.join(cmd)})"
        return (
            False,
            "Install UXCentury/open-bone CLI (`npm i -g @openbone/cli` and symlink to ~/.local/bin/openbone or set OPENBONE_BIN)",
        )

    def supports(self, shot_kind: str, payload: dict[str, Any] | None = None) -> bool:
        pl = payload or {}
        return shot_kind in self.supported_shot_kinds or bool(pl.get("obonePath")) or pl.get("rigMode") == "ik-mesh"

    def revision_hash(self) -> str:
        from .skia_unified_engine import probe_skia_compositor, skia_compositor_revision

        h = hashlib.sha256(Path(__file__).read_bytes())
        if probe_skia_compositor().get("ok"):
            h.update(skia_compositor_revision().encode("utf-8"))
        return h.hexdigest()

    def render_shot(
        self,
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
        from .skia_unified_engine import build_skia_job_spec, probe_skia_compositor, render_skia_shots_batch

        probe = probe_skia_compositor()
        if probe.get("ok") and probe.get("openboneInProcess"):
            job = build_skia_job_spec(
                shot, timeline, output_mp4, fps=fps, width=width, height=height, draft=draft, animatic=animatic
            )
            res = render_skia_shots_batch([job])[0]
            return {**res, "backend": self.name}

        cmd_prefix = _find_openbone_cmd()
        if not cmd_prefix:
            _, hint = self.is_available()
            raise RuntimeError(f"OpenBoneBackend unavailable: {hint}")

        t0 = time.perf_counter()
        shot_id = str(shot.get("shotId") or "shot")
        payload = shot.get("payload") or {}
        rig_file = Path(str(payload.get("obonePath") or ""))
        if not rig_file.is_absolute():
            rig_file = ROOT / rig_file
        if not rig_file.is_file():
            raise FileNotFoundError(f"openbone_rig_stage `{shot_id}` missing .obone file: {rig_file}")

        dur = float(shot.get("renderDurationSec") or shot.get("durationSec") or 3.0)
        total_frames = max(1, int(round(dur * fps)))
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg, use_vt = _find_ffmpeg_and_hw()
        env = os.environ.copy()
        env["OPENBONE_FFMPEG"] = ffmpeg

        enc_args = (
            ["-c:v", "h264_videotoolbox", "-b:v", "4M" if draft else "10M"]
            if use_vt
            else ["-c:v", "libx264", "-preset", "veryfast" if draft else "fast", "-crf", "20" if draft else "17"]
        )

        with TemporaryDirectory(prefix=f"obone_{shot_id}_") as tmp:
            tmp_dir = Path(tmp)
            scale_val = float(payload.get("scale", 0.5 if draft else 1.0))
            if animatic:
                still_png = tmp_dir / "still.png"
                cmd = [*cmd_prefix, "render", str(rig_file), "--time", f"{dur * 0.45:.3f}", "--scale", f"{scale_val:.3f}", "--out", str(still_png)]
                if payload.get("animation"):
                    cmd += ["--animation", str(payload["animation"])]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env, check=False)
                if proc.returncode != 0 or not still_png.exists():
                    raise RuntimeError(f"openbone render still failed: {proc.stderr.strip()}")
                src_input = ["-loop", "1", "-framerate", str(fps), "-i", str(still_png)]
            else:
                out_dir = tmp_dir / "export"
                out_dir.mkdir(parents=True, exist_ok=True)
                cmd = [
                    *cmd_prefix, "export", str(rig_file),
                    "--format", "mp4",
                    "--out", str(out_dir),
                    "--fps", str(fps),
                    "--duration", f"{dur:.4f}",
                    "--scale", f"{scale_val:.3f}",
                    "--no-audio",
                    "--quality", "0.80" if draft else "0.92",
                ]
                if payload.get("stateMachine"):
                    cmd += ["--state-machine", str(payload["stateMachine"])]
                    if payload.get("steps"):
                        cmd += ["--steps", json.dumps(payload["steps"])]
                elif payload.get("animation"):
                    cmd += ["--animation", str(payload["animation"])]
                if payload.get("skin"):
                    cmd += ["--skin", str(payload["skin"])]
                if payload.get("motionBlur") and not draft:
                    cmd += ["--motion-blur", str(int(payload["motionBlur"]))]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(120, int(dur * 20)), env=env, check=False)
                mp4s = sorted(out_dir.glob("*.mp4"))
                if proc.returncode != 0 or not mp4s:
                    raise RuntimeError(f"openbone export mp4 failed (rc={proc.returncode}): {proc.stderr.strip()[-500:]}")
                src_input = ["-i", str(mp4s[0])]

            # Normalize exact WxH, CFR, bt709 & frame count so FFmpeg -c:v copy concat is 100% lossless
            bg_hex = str(payload.get("backgroundColor") or "#0B1026").lstrip("#")
            vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x{bg_hex},fps={fps},setsar=1"
            fproc = subprocess.run(
                [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    *src_input,
                    "-frames:v", str(total_frames),
                    "-vf", vf,
                    *enc_args,
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
                    "-movflags", "+faststart", "-an", str(output_mp4),
                ],
                capture_output=True, text=True, timeout=180, check=False,
            )
            if fproc.returncode != 0 or not output_mp4.exists():
                raise RuntimeError(f"OpenBone normalize encode failed: {fproc.stderr.strip()}")

        elapsed = round(time.perf_counter() - t0, 2)
        return {
            "ok": True,
            "backend": self.name,
            "shotId": shot_id,
            "frames": total_frames,
            "elapsedSec": elapsed,
            "effectiveFps": round(total_frames / max(0.05, elapsed), 2),
            "outputPath": str(output_mp4),
        }
