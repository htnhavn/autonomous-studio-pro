"""Binary resolution and sidecar data directory helpers."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

SIDECAR_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIDECAR_DIR.parent.parent
DATA_DIR = SIDECAR_DIR / "data"
MEDIA_DIR = DATA_DIR / "media"
PROJECTS_DIR = DATA_DIR / "projects"
EXPORTS_DIR = DATA_DIR / "exports"
TMP_DIR = DATA_DIR / "tmp"

EXTRA_BIN_DIRS = (
    Path.home() / ".local" / "bin",
    Path("/opt/homebrew/bin"),
    Path("/usr/local/bin"),
    Path("/usr/bin"),
    Path("/bin"),
)


def ensure_data_dirs() -> None:
    """Create persistent sidecar storage directories if missing."""
    for directory in (DATA_DIR, MEDIA_DIR, PROJECTS_DIR, EXPORTS_DIR, TMP_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def find_binary(name: str) -> str:
    """Resolve an executable from PATH or common macOS/Linux install locations."""
    env_override = os.environ.get(f"{name.upper()}_PATH")
    if env_override and Path(env_override).is_file():
        return env_override

    found = shutil.which(name)
    if found:
        return found

    for directory in EXTRA_BIN_DIRS:
        for suffix in ("", ".exe"):
            candidate = directory / f"{name}{suffix}"
            if candidate.is_file() and (suffix == ".exe" or os.access(candidate, os.X_OK)):
                return str(candidate)

    raise FileNotFoundError(
        f"Required binary '{name}' not found in PATH or {EXTRA_BIN_DIRS}"
    )


def find_binary_optional(name: str) -> str | None:
    """Return executable path if available, otherwise None."""
    try:
        return find_binary(name)
    except FileNotFoundError:
        return None
