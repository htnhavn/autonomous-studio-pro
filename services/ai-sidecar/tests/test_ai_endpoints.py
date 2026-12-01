"""Tests for real local/free AI endpoints, WebSocket bridge, and honest pipeline cleanups."""

from __future__ import annotations

import asyncio
import functools
import http.server
import importlib.util
import socketserver
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

SIDECAR_DIR = Path(__file__).resolve().parent.parent
if str(SIDECAR_DIR) not in sys.path:
    sys.path.insert(0, str(SIDECAR_DIR))

from pipelines.vision_vfx import NeuralVisionVFXPipeline
from pipelines.vlm_critic_pipeline import VLMCriticReviewer
from routes.ai import router as ai_router
from routes.media import router as media_router
from routes.ws_bridge import router as ws_router
from storage.media_store import MediaStore
from utils.binaries import find_binary, find_binary_optional


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.state.media_store = MediaStore(media_dir=tmp_path / "media_store")
    app.include_router(media_router)
    app.include_router(ai_router)
    app.include_router(ws_router)
    return TestClient(app)


def test_ai_capabilities(client: TestClient) -> None:
    res = client.get("/api/ai/capabilities")
    assert res.status_code == 200
    data = res.json()

    assert set(data.keys()) == {"tts", "asr", "broll", "silenceDetect"}
    assert isinstance(data["tts"]["edgeTts"], bool)
    assert isinstance(data["tts"]["macosSay"], bool)
    assert data["tts"]["macosSay"] is bool(find_binary_optional("say"))
    assert data["broll"]["wikimedia"] is True
    assert isinstance(data["broll"]["pexels"], bool)
    assert data["silenceDetect"]["ffmpeg"] is bool(find_binary_optional("ffmpeg"))

    fw_installed = importlib.util.find_spec("faster_whisper") is not None
    assert data["asr"]["fasterWhisper"] is fw_installed
    if fw_installed:
        assert data["asr"]["reason"] is None
    else:
        assert isinstance(data["asr"]["reason"], str) and len(data["asr"]["reason"]) > 0


@pytest.mark.skipif(find_binary_optional("say") is None, reason="macOS say binary not available")
def test_ai_tts_macos_say_real_wav(client: TestClient) -> None:
    res = client.post(
        "/api/ai/tts",
        json={"text": "Testing local macOS speech synthesis.", "engine": "macos-say"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["engineUsed"] == "macos-say"
    assert payload["wordTimings"] == []

    asset = payload["asset"]
    assert asset["id"].startswith("med_")
    assert asset["kind"] == "audio"
    assert asset["hasAudio"] is True
    assert asset["duration"] > 0.2
    assert asset["sizeBytes"] > 44
    assert asset["source"] == "ai-tts"

    # Verify stored asset is retrievable via MediaStore / media endpoint
    file_res = client.get(asset["fileUrl"])
    assert file_res.status_code == 200
    assert file_res.content[:4] == b"RIFF"


def test_ai_silence_detect_on_synthesized_wav(client: TestClient, tmp_path: Path) -> None:
    ffmpeg = find_binary("ffmpeg")
    wav_path = tmp_path / "speech_silence_speech.wav"

    # Concatenate: 0.8s sine(440Hz) + 1.0s silence + 0.8s sine(440Hz)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.8:sample_rate=44100",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono:d=1.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.8:sample_rate=44100",
            "-filter_complex",
            "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]",
            "-map",
            "[out]",
            "-ac",
            "1",
            "-y",
            str(wav_path),
        ],
        check=True,
    )

    with wav_path.open("rb") as fh:
        up_res = client.post(
            "/api/media/upload",
            files={"file": ("silence_test.wav", fh, "audio/wav")},
        )
    assert up_res.status_code == 200
    asset_id = up_res.json()["id"]

    sd_res = client.post(
        "/api/ai/silence-detect",
        json={
            "assetId": asset_id,
            "noiseDb": -32.0,
            "minSilenceSec": 0.45,
            "paddingSec": 0.08,
        },
    )
    assert sd_res.status_code == 200
    data = sd_res.json()

    assert data["duration"] == pytest.approx(2.6, abs=0.15)
    assert len(data["silences"]) >= 1
    assert any(s["start"] <= 0.95 and s["end"] >= 1.65 for s in data["silences"])

    keep_ranges = data["keepRanges"]
    assert len(keep_ranges) == 2
    assert keep_ranges[0]["start"] == pytest.approx(0.0, abs=0.05)
    assert keep_ranges[0]["end"] < 1.1
    assert keep_ranges[1]["start"] > 1.5
    assert keep_ranges[1]["end"] == pytest.approx(data["duration"], abs=0.05)


def test_ai_transcribe_honest_501_when_uninstalled(client: TestClient, tmp_path: Path) -> None:
    if importlib.util.find_spec("faster_whisper") is not None:
        pytest.skip("faster_whisper is installed; 501 unavailability check not applicable")

    ffmpeg = find_binary("ffmpeg")
    wav_path = tmp_path / "short.wav"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5:sample_rate=44100",
            "-y",
            str(wav_path),
        ],
        check=True,
    )
    with wav_path.open("rb") as fh:
        asset_id = client.post(
            "/api/media/upload",
            files={"file": ("short.wav", fh, "audio/wav")},
        ).json()["id"]

    res = client.post("/api/ai/transcribe", json={"assetId": asset_id})
    assert res.status_code == 501
    body = res.json()
    assert body["error"] == "asr_unavailable"
    assert "faster-whisper" in body["installHint"]


def test_ai_broll_import_rejects_html_with_422(client: TestClient) -> None:
    class _HtmlRejectHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            payload = b"<html><body>403 Forbidden</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    with socketserver.TCPServer(("127.0.0.1", 0), _HtmlRejectHandler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            res = client.post(
                "/api/ai/broll-import",
                json={
                    "url": f"http://127.0.0.1:{port}/forbidden.jpg",
                    "title": "Fake HTML",
                    "kind": "image",
                },
            )
            assert res.status_code == 422
        finally:
            httpd.shutdown()


def test_ai_broll_import_accepts_valid_image_via_http(client: TestClient, tmp_path: Path) -> None:
    ffmpeg = find_binary("ffmpeg")
    png_path = tmp_path / "valid.png"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=crimson:s=320x240:d=1",
            "-frames:v",
            "1",
            "-y",
            str(png_path),
        ],
        check=True,
    )

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            res = client.post(
                "/api/ai/broll-import",
                json={
                    "url": f"http://127.0.0.1:{port}/valid.png",
                    "title": "Crimson Frame",
                    "kind": "image",
                },
            )
            assert res.status_code == 200
            asset = res.json()
            assert asset["kind"] == "image"
            assert asset["width"] == 320
            assert asset["height"] == 240
            assert asset["source"] == "broll"
        finally:
            httpd.shutdown()


def test_ws_bridge_ping_and_execute_command(client: TestClient) -> None:
    with client.websocket_connect("/ws/studio") as ws:
        ws.send_json({"type": "PING"})
        pong = ws.receive_json()
        assert pong["type"] == "PONG"

        ws.send_json({"type": "EXECUTE_COMMAND", "command": {"type": "PLAY", "time": 1.5}})
        evt = ws.receive_json()
        assert evt["type"] == "EXECUTE_COMMAND"
        assert evt["command"] == {"type": "PLAY", "time": 1.5}


def test_honest_vlm_critic_and_vision_vfx(tmp_path: Path) -> None:
    ffmpeg = find_binary("ffmpeg")
    mp4_path = tmp_path / "qc_sample.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1.2:size=640x360:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1.2:sample_rate=44100",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            "-y",
            str(mp4_path),
        ],
        check=True,
    )

    async def _run() -> None:
        reviewer = VLMCriticReviewer()
        report = await reviewer.evaluate_render(
            mp4_path, expected_duration=1.2, expected_width=640, expected_height=360
        )
        assert report["verified"] is True
        assert report["qc"]["width"] == 640
        assert report["qc"]["height"] == 360
        assert report["overallScore"] != 9.42

        missing = await reviewer.evaluate_render(tmp_path / "missing.mp4")
        assert missing["verified"] is False
        assert missing["overallScore"] == 0.0

        vfx = NeuralVisionVFXPipeline()
        sam = await vfx.segment_subject_sam2(str(mp4_path))
        depth = await vfx.generate_3d_depth_parallax(str(mp4_path))
        reframe = await vfx.auto_reframe_aspect_ratio(str(mp4_path))
        rife = await vfx.interpolate_slowmo_rife(str(mp4_path))
        for res in (sam, depth, reframe, rife):
            assert res["supported"] is False
            assert res["error"] == "vfx_model_not_installed"

    asyncio.run(_run())


@pytest.mark.skipif(find_binary_optional("say") is None, reason="macOS say binary not available")
def test_ai_script_to_timeline_generates_real_audio_and_commands(client: TestClient) -> None:
    res = client.post(
        "/api/ai/script-to-timeline",
        json={
            "script": "Inflation rose sharply. Central banks responded quickly.",
            "includeBroll": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["engineUsed"] in {"edge-tts", "macos-say"}
    assert data["duration"] > 0.2
    assert data["timingSource"] in {"tts-word-boundaries", "sentence-duration"}
    assert len(data["assets"]) >= 1
    assert len(data["captions"]) >= 1
    cmd_types = [c["type"] for c in data["commands"]]
    assert "ADD_ASSET" in cmd_types
    assert "ADD_CLIP" in cmd_types
    assert "ADD_CAPTION" in cmd_types
    voice_clips = [c for c in data["commands"] if c["type"] == "ADD_CLIP" and c["trackId"] == "track-audio-voice"]
    assert len(voice_clips) == 1
