"""Persistent JSON project storage with validation against ephemeral blob: URLs."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from utils.binaries import PROJECTS_DIR

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_no_blob_urls(node: Any, path: str = "snapshot") -> None:
    """Reject any snapshot containing ephemeral browser blob: URLs."""
    if isinstance(node, str):
        if node.strip().lower().startswith("blob:"):
            raise ValueError(
                f"Project snapshot contains forbidden ephemeral blob: URL at '{path}'"
            )
        return
    if isinstance(node, dict):
        for key, value in node.items():
            _validate_no_blob_urls(value, f"{path}.{key}")
        return
    if isinstance(node, list):
        for idx, item in enumerate(node):
            _validate_no_blob_urls(item, f"{path}[{idx}]")


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".proj_", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _project_summary(record: dict[str, Any]) -> dict[str, Any]:
    snapshot = record.get("snapshot") or {}
    tracks = snapshot.get("tracks") or []
    assets = snapshot.get("assets") or []
    clip_count = sum(
        len(t.get("clips") or []) for t in tracks if isinstance(t, dict)
    )
    if not clip_count and isinstance(snapshot.get("clips"), list):
        clip_count = len(snapshot["clips"])
    return {
        "id": record["id"],
        "name": record["name"],
        "createdAt": record["createdAt"],
        "updatedAt": record["updatedAt"],
        "assetCount": len(assets) if isinstance(assets, list) else 0,
        "clipCount": clip_count,
    }


class ProjectStore:
    """Thread-safe file-per-project JSON store."""

    def __init__(self, projects_dir: Path | None = None) -> None:
        self.projects_dir = (
            Path(projects_dir) if projects_dir is not None else PROJECTS_DIR
        )
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _project_path(self, project_id: str) -> Path | None:
        if not _SAFE_ID_RE.match(project_id or ""):
            return None
        candidate = (self.projects_dir / f"{project_id}.json").resolve()
        if candidate.parent != self.projects_dir.resolve():
            return None
        return candidate

    def list_projects(self) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        with self._lock:
            for file_path in self.projects_dir.glob("*.json"):
                if file_path.name.startswith("."):
                    continue
                try:
                    data = json.loads(file_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and "id" in data and "name" in data:
                        summaries.append(_project_summary(data))
                except (OSError, json.JSONDecodeError):
                    continue
        summaries.sort(key=lambda item: item.get("updatedAt", ""), reverse=True)
        return summaries

    def create_project(self, name: str, snapshot: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(snapshot, dict):
            raise ValueError("snapshot must be a JSON object")
        _validate_no_blob_urls(snapshot)

        clean_name = (name or "").strip() or "Untitled Project"
        project_id = f"proj_{uuid.uuid4().hex[:12]}"
        now = _utc_now_iso()
        record = {
            "id": project_id,
            "name": clean_name,
            "createdAt": now,
            "updatedAt": now,
            "snapshot": snapshot,
        }
        path = self._project_path(project_id)
        assert path is not None
        with self._lock:
            _write_json_atomic(path, record)
        return record

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        path = self._project_path(project_id)
        if path is None or not path.is_file():
            return None
        with self._lock:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else None
            except (OSError, json.JSONDecodeError):
                return None

    def update_project(
        self, project_id: str, name: str | None, snapshot: dict[str, Any]
    ) -> dict[str, Any] | None:
        if not isinstance(snapshot, dict):
            raise ValueError("snapshot must be a JSON object")
        _validate_no_blob_urls(snapshot)

        path = self._project_path(project_id)
        if path is None:
            return None

        with self._lock:
            if not path.is_file():
                return None
            existing = json.loads(path.read_text(encoding="utf-8"))
            updated_name = (
                name.strip() if isinstance(name, str) and name.strip() else existing["name"]
            )
            record = {
                "id": existing["id"],
                "name": updated_name,
                "createdAt": existing.get("createdAt") or _utc_now_iso(),
                "updatedAt": _utc_now_iso(),
                "snapshot": snapshot,
            }
            _write_json_atomic(path, record)
        return record

    def delete_project(self, project_id: str) -> bool:
        path = self._project_path(project_id)
        if path is None:
            return False
        with self._lock:
            if not path.is_file():
                return False
            path.unlink()
            return True
