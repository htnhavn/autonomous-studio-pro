"""Real FFmpeg multi-track compositor, ASS captions, QC, and async render route tests."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

SIDECAR_DIR = Path(__file__).resolve().parent.parent
if str(SIDECAR_DIR) not in sys.path:
    sys.path.insert(0, str(SIDECAR_DIR))

from render.ass_generator import generate_ass_file
from render.ffmpeg_compositor import compose_timeline
from render.job_manager import RenderJobManager
from render.qc import run_technical_qc
from routes.render import router as render_router
from utils.binaries import find_binary


def _run_ffmpeg(args: list[str]) -> None:
    ffmpeg_bin = find_binary("ffmpeg")
    proc = subprocess.run(
        [ffmpeg_bin, "-y", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Fixture ffmpeg failed: {proc.stderr}")


def _ffprobe_json(path: Path) -> dict:
    ffprobe_bin = find_binary("ffprobe")
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


@pytest.fixture()
def media_fixtures(tmp_path: Path) -> dict[str, Path]:
    """Synthesize real video+audio, static PNG overlay, voice WAV, and music WAV fixtures."""
    video_mp4 = tmp_path / "base_video.mp4"
    overlay_png = tmp_path / "overlay_badge.png"
    voice_wav = tmp_path / "voice.wav"
    music_wav = tmp_path / "music.wav"

    # 4s 640x360 testsrc2 video with 440Hz sine audio
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=30:duration=4.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=4.0",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(video_mp4),
        ]
    )

    # 320x180 solid blue PNG overlay
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:size=320x180:d=1",
            "-frames:v",
            "1",
            str(overlay_png),
        ]
    )

    # 3s voice trigger WAV (660Hz tone)
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:sample_rate=48000:duration=3.0",
            "-ac",
            "2",
            str(voice_wav),
        ]
    )

    # 4s music WAV (220Hz tone)
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:sample_rate=48000:duration=4.0",
            "-ac",
            "2",
            str(music_wav),
        ]
    )

    return {
        "video": video_mp4,
        "image": overlay_png,
        "voice": voice_wav,
        "music": music_wav,
    }


def test_ass_generator_formatting_and_escaping(tmp_path: Path) -> None:
    ass_path = tmp_path / "test.ass"
    generate_ass_file(
        captions=[
            {
                "id": "cap-1",
                "text": "Hello {world}\nLine two",
                "startTime": 0.0,
                "endTime": 1.999,
                "style": {"fontSize": 48, "color": "#FFCC00", "outlineColor": "#112233", "yMargin": 60},
            }
        ],
        width=1280,
        height=720,
        out_path=ass_path,
    )
    text = ass_path.read_text(encoding="utf-8")
    assert "PlayResX: 1280" in text
    assert "PlayResY: 720" in text
    assert "0:00:00.00,0:00:02.00" in text
    assert r"Hello \{world\}\NLine two" in text
    assert r"\fs48\c&H0000CCFF\3c&H00332211" in text


def test_full_multitrack_compose_and_qc(tmp_path: Path, media_fixtures: dict[str, Path]) -> None:
    """(a) Full multi-track render: 2 visual layers, speed=1.5, colorGrade, ASS captions, voice+music auto-ducking."""
    assets = {
        "vid-1": media_fixtures["video"],
        "img-1": media_fixtures["image"],
        "voc-1": media_fixtures["voice"],
        "mus-1": media_fixtures["music"],
    }

    snapshot = {
        "schemaVersion": 2,
        "audioMix": {"autoDucking": True},
        "tracks": [
            {
                "id": "track-base",
                "kind": "video",
                "order": 0,
                "visible": True,
                "clips": [
                    {
                        "id": "clip-vid",
                        "assetId": "vid-1",
                        "kind": "video",
                        "startTime": 0.0,
                        "duration": 2.0,
                        "sourceStart": 0.0,
                        "speed": 1.5,
                        "fit": "cover",
                        "colorGrade": {
                            "enabled": True,
                            "brightness": 0.05,
                            "contrast": 1.15,
                            "saturation": 1.2,
                            "gamma": 1.0,
                            "temperature": 0.15,
                            "tint": -0.05,
                        },
                        "audio": {"mute": True},
                    }
                ],
            },
            {
                "id": "track-overlay",
                "kind": "overlay",
                "order": 1,
                "visible": True,
                "clips": [
                    {
                        "id": "clip-img",
                        "assetId": "img-1",
                        "kind": "image",
                        "startTime": 0.25,
                        "duration": 1.5,
                        "fit": "contain",
                        "scaleX": 0.5,
                        "scaleY": 0.5,
                        "x": 120.0,
                        "y": -60.0,
                        "opacity": 0.75,
                    }
                ],
            },
            {
                "id": "track-voice",
                "kind": "audio-voice",
                "order": 2,
                "clips": [
                    {
                        "id": "clip-voc",
                        "assetId": "voc-1",
                        "kind": "audio",
                        "startTime": 0.1,
                        "duration": 1.8,
                        "audio": {"volume": 1.0, "fadeIn": 0.05, "fadeOut": 0.05, "duckingRole": "voice-trigger"},
                    }
                ],
            },
            {
                "id": "track-music",
                "kind": "audio-music",
                "order": 3,
                "clips": [
                    {
                        "id": "clip-mus",
                        "assetId": "mus-1",
                        "kind": "audio",
                        "startTime": 0.0,
                        "duration": 2.0,
                        "audio": {"volume": 0.6, "duckingRole": "music-ducked"},
                    }
                ],
            },
        ],
        "captions": [
            {"id": "c1", "text": "Multi-track Render\nVerified!", "startTime": 0.1, "endTime": 1.8},
        ],
    }

    out_mp4 = tmp_path / "full_multitrack.mp4"
    work_dir = tmp_path / "work_full"
    progress_updates: list[tuple[float, float]] = []

    meta = compose_timeline(
        snapshot=snapshot,
        asset_path_resolver=lambda aid: assets.get(aid),
        out_mp4=out_mp4,
        preset="720p_mp4_h264",
        fps=30,
        crf=20,
        burn_captions=True,
        work_dir=work_dir,
        on_progress=lambda p, t: progress_updates.append((p, t)),
    )

    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 10_000
    assert progress_updates and progress_updates[-1][0] == 1.0
    assert (work_dir / "subtitles.ass").is_file()

    probe = _ffprobe_json(out_mp4)
    video_s = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio_s = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    assert video_s["codec_name"] == "h264"
    assert video_s["pix_fmt"] == "yuv420p"
    assert video_s["width"] == 1280
    assert video_s["height"] == 720
    assert audio_s["codec_name"] == "aac"

    dur = float(probe["format"]["duration"])
    assert abs(dur - 2.0) <= 0.2

    qc = run_technical_qc(out_mp4, expected_duration=meta["durationSec"], expected_width=1280, expected_height=720)
    assert qc["verified"] is True
    assert qc["videoCodec"] == "h264"
    assert qc["audioCodec"] == "aac"
    assert qc["width"] == 1280
    assert qc["height"] == 720
    assert qc["fileSizeBytes"] > 10_000


def test_image_only_timeline_silent_audio_anchor(tmp_path: Path, media_fixtures: dict[str, Path]) -> None:
    """(b) Image-only timeline with ZERO audio clips emits valid h264 + aac silent anchor."""
    assets = {"img-only": media_fixtures["image"]}
    snapshot = {
        "schemaVersion": 2,
        "tracks": [
            {
                "id": "track-img",
                "kind": "video",
                "order": 0,
                "visible": True,
                "clips": [
                    {
                        "id": "clip-img",
                        "assetId": "img-only",
                        "kind": "image",
                        "startTime": 0.0,
                        "duration": 1.2,
                        "fit": "contain",
                    }
                ],
            }
        ],
        "captions": [],
    }

    out_mp4 = tmp_path / "image_only.mp4"
    compose_timeline(
        snapshot=snapshot,
        asset_path_resolver=lambda aid: assets.get(aid),
        out_mp4=out_mp4,
        preset="720p_mp4_h264",
        fps=30,
        burn_captions=False,
        work_dir=tmp_path / "work_img",
    )

    probe = _ffprobe_json(out_mp4)
    video_s = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio_s = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    assert video_s["codec_name"] == "h264"
    assert video_s["pix_fmt"] == "yuv420p"
    assert audio_s["codec_name"] == "aac"
    assert abs(float(probe["format"]["duration"]) - 1.2) <= 0.2

    qc = run_technical_qc(out_mp4, expected_duration=1.2, expected_width=1280, expected_height=720)
    assert qc["verified"] is True


@pytest.mark.parametrize("speed,timeline_dur", [(0.25, 1.5), (4.0, 0.8)])
def test_extreme_speeds_chained_atempo(
    tmp_path: Path,
    media_fixtures: dict[str, Path],
    speed: float,
    timeline_dur: float,
) -> None:
    """(c) Extreme speed=0.25 and speed=4.0 exercise chained atempo filters cleanly."""
    assets = {"vid": media_fixtures["video"]}
    snapshot = {
        "schemaVersion": 2,
        "tracks": [
            {
                "id": "track-v",
                "kind": "video",
                "order": 0,
                "clips": [
                    {
                        "id": "clip-speed",
                        "assetId": "vid",
                        "kind": "video",
                        "startTime": 0.0,
                        "duration": timeline_dur,
                        "sourceStart": 0.0,
                        "speed": speed,
                        "audio": {"mute": False, "volume": 0.8},
                    }
                ],
            }
        ],
    }

    out_mp4 = tmp_path / f"speed_{speed}.mp4"
    compose_timeline(
        snapshot=snapshot,
        asset_path_resolver=lambda aid: assets.get(aid),
        out_mp4=out_mp4,
        preset="720p_mp4_h264",
        fps=30,
        burn_captions=False,
        work_dir=tmp_path / f"work_speed_{speed}",
    )

    qc = run_technical_qc(out_mp4, expected_duration=timeline_dur, expected_width=1280, expected_height=720)
    assert qc["verified"] is True
    assert qc["videoCodec"] == "h264"
    assert qc["audioCodec"] == "aac"


def test_render_routes_end_to_end(tmp_path: Path, media_fixtures: dict[str, Path]) -> None:
    """(d) POST /api/render/jobs -> poll until completed -> GET /download (full + Range)."""

    class _MockMediaStore:
        def __init__(self, mapping: dict[str, Path]) -> None:
            self._mapping = mapping

        def get_asset(self, asset_id: str) -> dict[str, str] | None:
            p = self._mapping.get(asset_id)
            return {"filePath": str(p)} if p else None

    app = FastAPI()
    app.include_router(render_router)
    app.state.media_store = _MockMediaStore({"vid-route": media_fixtures["video"]})
    mgr = RenderJobManager(exports_dir=tmp_path / "exports", tmp_dir=tmp_path / "tmp")
    app.state.render_job_manager = mgr

    try:
        client = TestClient(app)
        payload = {
            "preset": "720p_mp4_h264",
            "fps": 30,
            "crf": 22,
            "burnCaptions": True,
            "snapshot": {
                "schemaVersion": 2,
                "tracks": [
                    {
                        "id": "v1",
                        "kind": "video",
                        "order": 0,
                        "clips": [
                            {
                                "id": "c1",
                                "assetId": "vid-route",
                                "kind": "video",
                                "startTime": 0.0,
                                "duration": 1.2,
                            }
                        ],
                    }
                ],
                "captions": [
                    {"id": "cap1", "text": "Route Test", "startTime": 0.0, "endTime": 1.0}
                ],
            },
        }

        create_resp = client.post("/api/render/jobs", json=payload)
        assert create_resp.status_code == 200
        job_data = create_resp.json()
        job_id = job_data["id"]
        assert job_data["status"] in {"queued", "running", "completed"}

        deadline = time.time() + 30.0
        final_data = job_data
        while time.time() < deadline:
            poll_resp = client.get(f"/api/render/jobs/{job_id}")
            assert poll_resp.status_code == 200
            final_data = poll_resp.json()
            if final_data["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.15)

        assert final_data["status"] == "completed", f"Render failed: {final_data.get('error')}"
        assert final_data["qcReport"]["verified"] is True
        assert final_data["downloadUrl"] == f"/api/render/jobs/{job_id}/download"

        dl_resp = client.get(final_data["downloadUrl"])
        assert dl_resp.status_code == 200
        assert dl_resp.headers["content-type"] == "video/mp4"
        assert "attachment;" in dl_resp.headers["content-disposition"]
        assert len(dl_resp.content) > 10_000

        range_resp = client.get(final_data["downloadUrl"], headers={"Range": "bytes=0-1023"})
        assert range_resp.status_code == 206
        assert len(range_resp.content) == 1024
        assert range_resp.headers["content-range"].startswith("bytes 0-1023/")
    finally:
        mgr.shutdown(wait=True)
