"""Lane C — Godot 4 Headless 2D World, Particles, Bloom & Physics Engine Backend.

Supports `shotKind: "godot_world_stage"` for Kurzgesagt-scale climax scenes:
  - `MultiMeshInstance2D` crowds/swarms (hundreds of units at 60 FPS)
  - `GPUParticles2D` presets (`stardust`, `explosion_burst`, `shockwave_ring`, `rain_storm`)
  - 2D HDR Glow/Bloom (`WorldEnvironment`) + `PointLight2D` + 5-plane `ParallaxBackground`
  - Deterministic fixed-timestep export via `godot --display-driver headless --write-movie --fixed-fps`
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image, ImageDraw

from .native_vector_engine import _draw_rounded_card, _find_ffmpeg_and_hw, _load_font

ROOT = Path(__file__).resolve().parents[2]
GODOT_PROJECT_DIR = ROOT / "engines" / "godot-2d-stage"


def _find_godot_bin() -> str | None:
    env_bin = os.environ.get("GODOT_BIN")
    if env_bin and Path(env_bin).exists():
        return env_bin
    for name in ("godot4", "godot"):
        w = shutil.which(name)
        if w:
            return w
    mac_candidates = (
        Path.home() / ".local" / "bin" / "godot4",
        Path.home() / ".local" / "bin" / "godot",
        Path.home() / ".local" / "opt" / "Godot.app" / "Contents" / "MacOS" / "Godot",
        Path("/Applications/Godot.app/Contents/MacOS/Godot"),
        Path("/Applications/Godot_mono.app/Contents/MacOS/Godot"),
        Path.home() / "Applications" / "Godot.app" / "Contents" / "MacOS" / "Godot",
    )
    for cand in mac_candidates:
        if cand.exists():
            return str(cand)
    return None


def _render_hud_overlay_png(shot: dict[str, Any], width: int, height: int, out_png: Path) -> float | None:
    """Render unified top emphasisText / editorial-bar StampTitle onto a transparent PNG for Godot compositing."""
    payload = shot.get("payload") or {}
    emph = payload.get("emphasisText") if isinstance(payload.get("emphasisText"), dict) else None
    ov = shot.get("overlay") if isinstance(shot.get("overlay"), dict) else None
    if not (emph and emph.get("text")) and not (ov and ov.get("headline")):
        return None

    scale_r = width / 1920.0
    hud = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(hud, "RGBA")
    appear = 0.15

    if emph and emph.get("text"):
        appear = float(emph.get("atSec", 0.20))
        tone = str(emph.get("tone") or "gold")
        ebg = (229, 168, 35, 255) if tone == "gold" else ((30, 45, 64, 255) if tone == "navy" else (200, 43, 43, 255))
        eink = (20, 20, 22, 255) if tone == "gold" else (245, 239, 224, 255)
        font = _load_font(int(round(34 * scale_r)), bold=True)
        txt = str(emph["text"])
        tb = draw.textbbox((0, 0), txt, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        bw, bh = tw + int(round(56 * scale_r)), th + int(round(26 * scale_r))
        bx0, by0 = (width - bw) // 2, int(round(42 * scale_r))
        _draw_rounded_card(draw, (bx0, by0, bx0 + bw, by0 + bh), fill=ebg, radius=int(round(10 * scale_r)))
        draw.text(((width - tw) // 2, by0 + int(round(10 * scale_r))), txt, font=font, fill=eink)

    if ov and ov.get("headline"):
        appear = min(appear, float(ov.get("appearAtSec", 0.10)))
        font = _load_font(int(round(34 * scale_r)), bold=True)
        txt = str(ov["headline"])
        tb = draw.textbbox((0, 0), txt, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        bw, bh = tw + int(round(52 * scale_r)), th + int(round(26 * scale_r))
        bx0, by0 = int(round(68 * scale_r)), height - int(round(220 * scale_r))
        _draw_rounded_card(
            draw,
            (bx0, by0, bx0 + bw, by0 + bh),
            fill=(16, 19, 27, 235),
            outline=(56, 217, 245, 255),
            radius=int(round(10 * scale_r)),
        )
        draw.text((bx0 + int(round(24 * scale_r)), by0 + int(round(10 * scale_r))), txt, font=font, fill=(248, 250, 252, 255))

    hud.save(out_png)
    return max(0.0, appear)


class GodotWorldBackend:
    """Lane C: Headless Godot 4 Movie-Maker renderer for dense Kurzgesagt 2D particle/crowd/bloom scenes."""

    name = "godot-4"
    supported_shot_kinds: tuple[str, ...] = ("godot_world_stage",)

    def is_available(self) -> tuple[bool, str]:
        gbin = _find_godot_bin()
        if gbin and (GODOT_PROJECT_DIR / "project.godot").is_file():
            return True, f"Godot 4 headless ready ({gbin})"
        if not gbin:
            return False, "Install Godot 4 (`brew install --cask godot` on macOS or set GODOT_BIN=/path/to/godot4)"
        return False, f"Missing Godot project directory: {GODOT_PROJECT_DIR}"

    def supports(self, shot_kind: str, payload: dict[str, Any] | None = None) -> bool:
        return shot_kind in self.supported_shot_kinds

    def revision_hash(self) -> str:
        h = hashlib.sha256(Path(__file__).read_bytes())
        gd = GODOT_PROJECT_DIR / "MainDirector.gd"
        if gd.is_file():
            h.update(gd.read_bytes())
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
        gbin = _find_godot_bin()
        if not gbin:
            _, hint = self.is_available()
            raise RuntimeError(f"GodotWorldBackend unavailable: {hint}")

        t0 = time.perf_counter()
        shot_id = str(shot.get("shotId") or "shot")
        dur = float(shot.get("renderDurationSec") or shot.get("durationSec") or 4.0)
        total_frames = max(1, int(round(dur * fps)))
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg, use_vt = _find_ffmpeg_and_hw()

        job_spec = {
            "shotId": shot_id,
            "fps": fps,
            "width": width,
            "height": height,
            "totalFrames": 2 if animatic else total_frames,
            "durationSec": dur,
            "artDirection": timeline.get("artDirection") or {},
            "mediaPaths": timeline.get("mediaPaths") or {},
            "svgPaths": timeline.get("svgPaths") or {},
            "payload": shot.get("payload") or {},
        }

        with TemporaryDirectory(prefix=f"godot_{shot_id}_") as tmp:
            tmp_dir = Path(tmp)
            spec_json = tmp_dir / "shot_payload.json"
            spec_json.write_text(json.dumps(job_spec, ensure_ascii=False, indent=2), encoding="utf-8")
            raw_avi = tmp_dir / f"{shot_id}.avi"

            # NOTE: Godot `--display-driver headless` forces the dummy renderer (no pixels for --write-movie).
            # Use hardware OpenGL3 compatibility driver + deterministic `--quit-after` for reliable frame export.
            gcmd = [
                gbin,
                "--path", str(GODOT_PROJECT_DIR),
                "--rendering-driver", "opengl3",
                "--audio-driver", "Dummy",
                "--write-movie", str(raw_avi),
                "--fixed-fps", str(fps),
                "--resolution", f"{width}x{height}",
                "--quit-after", str(job_spec["totalFrames"] + 1),
                "--",
                "--shot-json", str(spec_json),
            ]
            gproc = subprocess.run(gcmd, capture_output=True, text=True, timeout=max(90, int(dur * 15)), check=False)
            if gproc.returncode != 0 or not raw_avi.exists():
                raise RuntimeError(f"Godot 4 headless render failed (rc={gproc.returncode}): {gproc.stderr[-600:]}")

            enc_args = (
                ["-c:v", "h264_videotoolbox", "-b:v", "4M" if draft else "10M"]
                if use_vt
                else ["-c:v", "libx264", "-preset", "veryfast" if draft else "fast", "-crf", "20" if draft else "17"]
            )
            hud_png = tmp_dir / "hud_overlay.png"
            hud_appear = _render_hud_overlay_png(shot, width, height, hud_png)
            if hud_appear is not None and hud_png.is_file():
                ff_cmd = [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(raw_avi),
                    "-loop", "1", "-framerate", str(fps), "-i", str(hud_png),
                    "-frames:v", str(total_frames),
                    "-filter_complex",
                    f"[0:v]scale={width}:{height},fps={fps}[bg];[bg][1:v]overlay=0:0:shortest=1:enable='gte(t,{hud_appear:.3f})'[vout]",
                    "-map", "[vout]",
                    *enc_args,
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
                    "-movflags", "+faststart", "-an",
                    str(output_mp4),
                ]
            else:
                ff_cmd = [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(raw_avi),
                    "-frames:v", str(total_frames),
                    "-vf", f"scale={width}:{height},fps={fps}",
                    *enc_args,
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
                    "-movflags", "+faststart", "-an",
                    str(output_mp4),
                ]
            fproc = subprocess.run(ff_cmd, capture_output=True, text=True, timeout=180, check=False)
            if fproc.returncode != 0 or not output_mp4.exists():
                raise RuntimeError(f"Godot AVI->MP4 transcode failed: {fproc.stderr.strip()}")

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
