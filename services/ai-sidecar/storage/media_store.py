"""Persistent disk-backed media asset library with FFprobe, thumbnails, and waveforms."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from media.probe import probe_media
from media.thumbnail import generate_thumbnail
from media.waveform import extract_waveform_peaks
from utils.binaries import MEDIA_DIR

CHUNK_SIZE = 128 * 1024  # 128 KB streaming chunk size
_EXT_RE = re.compile(r"^\.[a-z0-9]{1,10}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_ext(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    return ext if _EXT_RE.match(ext) else ""


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".index_", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _to_public_asset(record: dict[str, Any]) -> dict[str, Any]:
    asset_id = record["id"]
    has_thumb = bool(record.get("hasThumbnail"))
    has_audio = bool(record.get("hasAudio"))
    return {
        "id": asset_id,
        "name": record["name"],
        "kind": record["kind"],
        "mimeType": record["mimeType"],
        "fileUrl": f"/api/media/{asset_id}/file",
        "thumbnailUrl": f"/api/media/{asset_id}/thumbnail" if has_thumb else None,
        "waveformUrl": f"/api/media/{asset_id}/waveform" if has_audio else None,
        "sizeBytes": record["sizeBytes"],
        "duration": record["duration"],
        "width": record["width"],
        "height": record["height"],
        "fps": record["fps"],
        "hasAudio": has_audio,
        "sampleRate": record["sampleRate"],
        "channels": record["channels"],
        "source": record.get("source", "upload"),
        "createdAt": record["createdAt"],
    }


class MediaStore:
    """Thread-safe persistent media asset repository backed by index.json."""

    def __init__(self, media_dir: Path | None = None) -> None:
        self.media_dir = Path(media_dir) if media_dir is not None else MEDIA_DIR
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.media_dir / "index.json"
        self._lock = threading.RLock()

    def _load_index(self) -> dict[str, dict[str, Any]]:
        if not self.index_path.is_file():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if isinstance(data, dict) and isinstance(data.get("assets"), dict):
            return data["assets"]
        if isinstance(data, dict):
            return data
        return {}

    def _save_index(self, assets: dict[str, dict[str, Any]]) -> None:
        _write_json_atomic(self.index_path, {"assets": assets})

    def _probe_and_index(
        self,
        *,
        asset_id: str,
        display_name: str,
        media_path: Path,
        managed: bool,
        source: str,
    ) -> dict[str, Any]:
        size_bytes = media_path.stat().st_size
        meta = probe_media(media_path)

        thumb_path = self.media_dir / f"{asset_id}.thumb.jpg"
        has_thumb = generate_thumbnail(
            media_path, thumb_path, meta["kind"], meta["duration"]
        )
        if not has_thumb and thumb_path.exists():
            thumb_path.unlink(missing_ok=True)

        if meta["hasAudio"]:
            peaks_path = self.media_dir / f"{asset_id}.peaks.json"
            extract_waveform_peaks(media_path, bins=1000, cache_path=peaks_path)

        record: dict[str, Any] = {
            "id": asset_id,
            "name": display_name,
            "kind": meta["kind"],
            "mimeType": meta["mimeType"],
            "sizeBytes": size_bytes,
            "duration": meta["duration"],
            "rawDuration": meta["rawDuration"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "hasVideo": meta["hasVideo"],
            "hasAudio": meta["hasAudio"],
            "sampleRate": meta["sampleRate"],
            "channels": meta["channels"],
            "videoCodec": meta["videoCodec"],
            "audioCodec": meta["audioCodec"],
            "hasThumbnail": has_thumb,
            "source": source,
            "managed": managed,
            "fileName": media_path.name if managed else None,
            "externalPath": None if managed else str(media_path),
            "createdAt": _utc_now_iso(),
        }

        with self._lock:
            assets = self._load_index()
            assets[asset_id] = record
            self._save_index(assets)

        return _to_public_asset(record)

    def _cleanup_asset_files(self, asset_id: str, media_path: Path | None = None) -> None:
        if media_path is not None:
            media_path.unlink(missing_ok=True)
        (self.media_dir / f"{asset_id}.thumb.jpg").unlink(missing_ok=True)
        for peak_file in self.media_dir.glob(f"{asset_id}.peaks*.json"):
            peak_file.unlink(missing_ok=True)

    def save_upload(
        self, filename: str, stream_or_uploadfile: Any, source: str = "upload"
    ) -> dict[str, Any]:
        """Stream an uploaded file in 128KB chunks to disk, probe, and index it."""
        stream: BinaryIO = getattr(stream_or_uploadfile, "file", stream_or_uploadfile)
        if hasattr(stream, "seek"):
            try:
                stream.seek(0)
            except OSError:
                pass

        asset_id = f"med_{uuid.uuid4().hex[:12]}"
        clean_name = Path(filename or "upload.bin").name
        ext = _safe_ext(clean_name)
        dest_path = self.media_dir / f"{asset_id}{ext}"

        try:
            with dest_path.open("wb") as out:
                while True:
                    chunk = stream.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)

            if dest_path.stat().st_size == 0:
                raise ValueError("Uploaded media file is empty")

            return self._probe_and_index(
                asset_id=asset_id,
                display_name=clean_name,
                media_path=dest_path,
                managed=True,
                source=source,
            )
        except Exception:
            self._cleanup_asset_files(asset_id, dest_path)
            raise

    def import_local_path(
        self,
        src_path: Path,
        copy: bool = True,
        source: str = "import",
        name: str | None = None,
    ) -> dict[str, Any]:
        """Register an existing local media file (copied into media_dir or referenced)."""
        resolved = Path(src_path).expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Local media file not found: {resolved}")

        asset_id = f"med_{uuid.uuid4().hex[:12]}"
        display_name = name or resolved.name
        ext = _safe_ext(resolved.name)

        if copy:
            dest_path = self.media_dir / f"{asset_id}{ext}"
            try:
                with resolved.open("rb") as src_handle, dest_path.open("wb") as dst_handle:
                    while True:
                        chunk = src_handle.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        dst_handle.write(chunk)
                return self._probe_and_index(
                    asset_id=asset_id,
                    display_name=display_name,
                    media_path=dest_path,
                    managed=True,
                    source=source,
                )
            except Exception:
                self._cleanup_asset_files(asset_id, dest_path)
                raise

        try:
            return self._probe_and_index(
                asset_id=asset_id,
                display_name=display_name,
                media_path=resolved,
                managed=False,
                source=source,
            )
        except Exception:
            self._cleanup_asset_files(asset_id, None)
            raise

    def list_assets(self) -> list[dict[str, Any]]:
        with self._lock:
            assets = self._load_index()
            items = [_to_public_asset(rec) for rec in assets.values()]
        items.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
        return items

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._load_index().get(asset_id)
            return _to_public_asset(record) if record else None

    def _resolve_record_path(self, record: dict[str, Any]) -> Path | None:
        if record.get("managed"):
            file_name = record.get("fileName")
            if not file_name:
                return None
            candidate = (self.media_dir / file_name).resolve()
            if candidate.parent != self.media_dir.resolve():
                return None
            return candidate if candidate.is_file() else None

        ext_path = record.get("externalPath")
        if not ext_path:
            return None
        candidate = Path(ext_path)
        return candidate if candidate.is_file() else None

    def get_asset_path(self, asset_id: str) -> Path | None:
        with self._lock:
            record = self._load_index().get(asset_id)
        if not record:
            return None
        return self._resolve_record_path(record)

    def get_thumbnail_path(self, asset_id: str) -> Path | None:
        with self._lock:
            record = self._load_index().get(asset_id)
        if not record or not record.get("hasThumbnail"):
            return None
        thumb_path = self.media_dir / f"{asset_id}.thumb.jpg"
        return thumb_path if thumb_path.is_file() else None

    def get_waveform_peaks(self, asset_id: str, bins: int = 1000) -> list[float] | None:
        with self._lock:
            record = self._load_index().get(asset_id)
        if not record:
            return None
        if not record.get("hasAudio"):
            return []
        asset_path = self._resolve_record_path(record)
        if asset_path is None:
            return None
        cache_name = (
            f"{asset_id}.peaks.json" if bins == 1000 else f"{asset_id}.peaks.{bins}.json"
        )
        return extract_waveform_peaks(
            asset_path, bins=bins, cache_path=self.media_dir / cache_name
        )

    def delete_asset(self, asset_id: str) -> bool:
        with self._lock:
            assets = self._load_index()
            record = assets.pop(asset_id, None)
            if record is None:
                return False
            self._save_index(assets)

        media_path = None
        if record.get("managed") and record.get("fileName"):
            candidate = (self.media_dir / record["fileName"]).resolve()
            if candidate.parent == self.media_dir.resolve():
                media_path = candidate
        self._cleanup_asset_files(asset_id, media_path)
        return True
