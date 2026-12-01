"""Integration tests for media probing, thumbnails, waveforms, HTTP Range streaming, and projects."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

SIDECAR_DIR = Path(__file__).resolve().parent.parent
if str(SIDECAR_DIR) not in sys.path:
    sys.path.insert(0, str(SIDECAR_DIR))

from media.probe import probe_media
from routes.media import router as media_router
from routes.projects import router as projects_router
from storage.media_store import MediaStore
from storage.project_store import ProjectStore
from utils.binaries import find_binary


@pytest.fixture()
def ffmpeg_fixtures(tmp_path: Path) -> dict[str, Path]:
    """Synthesize real MP4 (h264 + 440Hz sine), PNG, and WAV fixtures."""
    ffmpeg = find_binary("ffmpeg")
    mp4_path = tmp_path / "sample_video.mp4"
    png_path = tmp_path / "sample_image.png"
    wav_path = tmp_path / "sample_audio.wav"

    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=2.0:size=640x360:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2.0:sample_rate=44100",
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

    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=dodgerblue:s=800x600:d=1",
            "-frames:v",
            "1",
            "-y",
            str(png_path),
        ],
        check=True,
    )

    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1.5:sample_rate=44100",
            "-ac",
            "2",
            "-y",
            str(wav_path),
        ],
        check=True,
    )

    return {"mp4": mp4_path, "png": png_path, "wav": wav_path}


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    """Create isolated FastAPI TestClient wired with tmp_path stores."""
    app = FastAPI()
    app.state.media_store = MediaStore(media_dir=tmp_path / "media_store")
    app.state.project_store = ProjectStore(projects_dir=tmp_path / "project_store")
    app.include_router(media_router)
    app.include_router(projects_router)
    return TestClient(app)


def test_probe_media_direct(ffmpeg_fixtures: dict[str, Path]) -> None:
    mp4_meta = probe_media(ffmpeg_fixtures["mp4"])
    assert mp4_meta["kind"] == "video"
    assert mp4_meta["width"] == 640
    assert mp4_meta["height"] == 360
    assert mp4_meta["fps"] == pytest.approx(30.0, abs=0.5)
    assert mp4_meta["duration"] == pytest.approx(2.0, abs=0.2)
    assert mp4_meta["hasVideo"] is True
    assert mp4_meta["hasAudio"] is True
    assert mp4_meta["sampleRate"] == 44100

    png_meta = probe_media(ffmpeg_fixtures["png"])
    assert png_meta["kind"] == "image"
    assert png_meta["width"] == 800
    assert png_meta["height"] == 600
    assert png_meta["duration"] == pytest.approx(5.0)
    assert png_meta["hasVideo"] is True
    assert png_meta["hasAudio"] is False

    wav_meta = probe_media(ffmpeg_fixtures["wav"])
    assert wav_meta["kind"] == "audio"
    assert wav_meta["hasVideo"] is False
    assert wav_meta["hasAudio"] is True
    assert wav_meta["channels"] == 2
    assert wav_meta["sampleRate"] == 44100
    assert wav_meta["duration"] == pytest.approx(1.5, abs=0.1)


def test_media_upload_thumbnail_waveform_and_range_streaming(
    client: TestClient, ffmpeg_fixtures: dict[str, Path]
) -> None:
    # 1. Upload MP4
    with ffmpeg_fixtures["mp4"].open("rb") as fh:
        res_mp4 = client.post(
            "/api/media/upload",
            files={"file": ("clip.mp4", fh, "video/mp4")},
        )
    assert res_mp4.status_code == 200
    mp4_asset = res_mp4.json()
    mp4_id = mp4_asset["id"]
    assert mp4_id.startswith("med_")
    assert mp4_asset["kind"] == "video"
    assert mp4_asset["width"] == 640
    assert mp4_asset["height"] == 360
    assert mp4_asset["hasAudio"] is True
    assert mp4_asset["thumbnailUrl"] == f"/api/media/{mp4_id}/thumbnail"
    assert mp4_asset["waveformUrl"] == f"/api/media/{mp4_id}/waveform"

    # 2. Upload PNG
    with ffmpeg_fixtures["png"].open("rb") as fh:
        res_png = client.post(
            "/api/media/upload",
            files={"file": ("still.png", fh, "image/png")},
        )
    assert res_png.status_code == 200
    png_asset = res_png.json()
    png_id = png_asset["id"]
    assert png_asset["kind"] == "image"
    assert png_asset["duration"] == pytest.approx(5.0)
    assert png_asset["thumbnailUrl"] == f"/api/media/{png_id}/thumbnail"
    assert png_asset["waveformUrl"] is None

    # 3. Upload WAV
    with ffmpeg_fixtures["wav"].open("rb") as fh:
        res_wav = client.post(
            "/api/media/upload",
            files={"file": ("tone.wav", fh, "audio/wav")},
        )
    assert res_wav.status_code == 200
    wav_asset = res_wav.json()
    wav_id = wav_asset["id"]
    assert wav_asset["kind"] == "audio"
    assert wav_asset["thumbnailUrl"] is None
    assert wav_asset["waveformUrl"] == f"/api/media/{wav_id}/waveform"

    # 4. Thumbnails
    mp4_thumb = client.get(f"/api/media/{mp4_id}/thumbnail")
    assert mp4_thumb.status_code == 200
    assert mp4_thumb.headers["content-type"].startswith("image/jpeg")
    assert mp4_thumb.content.startswith(b"\xff\xd8")

    png_thumb = client.get(f"/api/media/{png_id}/thumbnail")
    assert png_thumb.status_code == 200
    assert png_thumb.content.startswith(b"\xff\xd8")

    wav_thumb = client.get(f"/api/media/{wav_id}/thumbnail")
    assert wav_thumb.status_code == 404

    # 5. Waveforms (non-zero peaks for MP4 & WAV)
    mp4_wave = client.get(f"/api/media/{mp4_id}/waveform?bins=200")
    assert mp4_wave.status_code == 200
    mp4_peaks = mp4_wave.json()["peaks"]
    assert len(mp4_peaks) == 200
    assert 0.05 < max(mp4_peaks) <= 1.0

    wav_wave = client.get(f"/api/media/{wav_id}/waveform")
    assert wav_wave.status_code == 200
    wav_peaks = wav_wave.json()["peaks"]
    assert len(wav_peaks) == 1000
    assert 0.05 < max(wav_peaks) <= 1.0

    # 6. HTTP Range streaming (GET + HEAD)
    raw_mp4 = ffmpeg_fixtures["mp4"].read_bytes()
    total = len(raw_mp4)

    full_get = client.get(f"/api/media/{mp4_id}/file")
    assert full_get.status_code == 200
    assert full_get.headers["accept-ranges"] == "bytes"
    assert full_get.headers["access-control-allow-origin"] == "*"
    assert "etag" in full_get.headers
    assert int(full_get.headers["content-length"]) == total
    assert full_get.content == raw_mp4

    head_full = client.head(f"/api/media/{mp4_id}/file")
    assert head_full.status_code == 200
    assert int(head_full.headers["content-length"]) == total
    assert head_full.content == b""

    r1 = client.get(
        f"/api/media/{mp4_id}/file", headers={"Range": "bytes=0-1023"}
    )
    assert r1.status_code == 206
    assert r1.headers["content-range"] == f"bytes 0-1023/{total}"
    assert int(r1.headers["content-length"]) == 1024
    assert r1.content == raw_mp4[:1024]

    head_r1 = client.head(
        f"/api/media/{mp4_id}/file", headers={"Range": "bytes=0-1023"}
    )
    assert head_r1.status_code == 206
    assert head_r1.headers["content-range"] == f"bytes 0-1023/{total}"
    assert int(head_r1.headers["content-length"]) == 1024
    assert head_r1.content == b""

    r2 = client.get(
        f"/api/media/{mp4_id}/file", headers={"Range": "bytes=1024-"}
    )
    assert r2.status_code == 206
    assert r2.headers["content-range"] == f"bytes 1024-{total - 1}/{total}"
    assert int(r2.headers["content-length"]) == total - 1024
    assert r2.content == raw_mp4[1024:]

    r3 = client.get(
        f"/api/media/{mp4_id}/file", headers={"Range": "bytes=-256"}
    )
    assert r3.status_code == 206
    assert r3.headers["content-range"] == f"bytes {total - 256}-{total - 1}/{total}"
    assert int(r3.headers["content-length"]) == 256
    assert r3.content == raw_mp4[-256:]

    r_oob = client.get(
        f"/api/media/{mp4_id}/file", headers={"Range": f"bytes={total + 10}-"}
    )
    assert r_oob.status_code == 416
    assert r_oob.headers["content-range"] == f"bytes */{total}"

    r_inv = client.get(
        f"/api/media/{mp4_id}/file", headers={"Range": "bytes=500-100"}
    )
    assert r_inv.status_code == 416
    assert r_inv.headers["content-range"] == f"bytes */{total}"

    # 7. Import local path (referenced without copy)
    imp_res = client.post(
        "/api/media/import-local",
        json={"path": str(ffmpeg_fixtures["png"]), "copy": False, "name": "LinkedStill.png"},
    )
    assert imp_res.status_code == 200
    imp_asset = imp_res.json()
    assert imp_asset["name"] == "LinkedStill.png"
    assert imp_asset["source"] == "import"

    # 8. List & Delete media
    list_res = client.get("/api/media")
    assert list_res.status_code == 200
    assert len(list_res.json()["assets"]) == 4

    del_res = client.delete(f"/api/media/{mp4_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert client.get(f"/api/media/{mp4_id}").status_code == 404
    assert client.get(f"/api/media/{mp4_id}/file").status_code == 404
    assert client.get(f"/api/media/{mp4_id}/thumbnail").status_code == 404


def test_projects_crud_and_blob_url_rejection(client: TestClient) -> None:
    # Reject blob: URLs on create
    bad_snapshot = {
        "assets": [{"id": "med_1", "fileUrl": "blob:http://localhost:5173/abc-123"}],
        "tracks": [],
    }
    bad_res = client.post(
        "/api/projects",
        json={"name": "Bad Project", "snapshot": bad_snapshot},
    )
    assert bad_res.status_code == 400

    # Create valid project
    snapshot_v1 = {
        "fps": 30,
        "assets": [{"id": "med_1", "fileUrl": "/api/media/med_1/file"}],
        "tracks": [
            {
                "id": "track_v1",
                "type": "video",
                "clips": [{"id": "clip_1", "assetId": "med_1", "start": 0.0, "duration": 2.0}],
            }
        ],
    }
    create_res = client.post(
        "/api/projects",
        json={"name": "Launch Edit", "snapshot": snapshot_v1},
    )
    assert create_res.status_code == 200
    created = create_res.json()
    proj_id = created["id"]
    assert proj_id.startswith("proj_")
    assert created["name"] == "Launch Edit"

    # List projects
    list_res = client.get("/api/projects")
    assert list_res.status_code == 200
    projects = list_res.json()["projects"]
    assert len(projects) == 1
    assert projects[0]["id"] == proj_id
    assert projects[0]["assetCount"] == 1
    assert projects[0]["clipCount"] == 1

    # Get project
    get_res = client.get(f"/api/projects/{proj_id}")
    assert get_res.status_code == 200
    assert get_res.json()["snapshot"] == snapshot_v1

    # Reject blob: URLs on update
    bad_update = client.put(
        f"/api/projects/{proj_id}",
        json={
            "name": "Updated",
            "snapshot": {
                "tracks": [{"clips": [{"src": "blob:https://example.com/xyz"}]}]
            },
        },
    )
    assert bad_update.status_code == 400

    # Valid update
    snapshot_v2 = {
        **snapshot_v1,
        "fps": 60,
    }
    put_res = client.put(
        f"/api/projects/{proj_id}",
        json={"name": "Launch Edit v2", "snapshot": snapshot_v2},
    )
    assert put_res.status_code == 200
    updated = put_res.json()
    assert updated["name"] == "Launch Edit v2"
    assert updated["snapshot"]["fps"] == 60
    assert updated["createdAt"] == created["createdAt"]

    # Delete project
    del_res = client.delete(f"/api/projects/{proj_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert client.get(f"/api/projects/{proj_id}").status_code == 404
