#!/usr/bin/env python3
"""
@file engine_lock.py
@description 3-Layer Engine Integrity Seal & OS Read-Only Lock for Autonomous Studio Pro.

Protects engine code (`scripts/`, `packages/`, `engines/`, `presets/`, `.agents/hooks*`)
from unauthorized modification by cheap production agents (`Hydrogen`, `flash_lite`,
DeepSeek, Hermes, etc.) even when no senior engineer is supervising:

  1. Cryptographic Seal (`scripts/.engine_seal.json`): SHA-256 of every core engine file.
     `studio_batch_cli.py` and `studio_framework_cli.py` verify this seal on EVERY run and
     refuse to execute (`exit 3: ENGINE_TAMPER_DETECTED`) if any engine file was altered.
  2. OS Filesystem Read-Only Lock (`chmod a-w`): Removes write bits on all protected files
     so any OS process / tool call gets `EACCES (Permission denied)` from the kernel.
  3. Antigravity `PreToolUse` Hook (`.agents/hooks.json` + `.agents/hooks/engine_guard.py`):
     Denies `edit_file` / `write_file` / mutating `run_command` targeting engine paths
     while `scripts/.engine_lock_mode` exists or when invoked by a cheap/producer model.

Engineer CLI:
  python scripts/engine_lock.py status
  python scripts/engine_lock.py verify
  python scripts/engine_lock.py seal        # Update SHA-256 seal (only while unlocked)
  python scripts/engine_lock.py lock        # Seal + write .engine_lock_mode + chmod a-w
  python scripts/engine_lock.py unlock      # Restore write bits + remove .engine_lock_mode
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SEAL_PATH = ROOT / "scripts" / ".engine_seal.json"
LOCK_FLAG_PATH = ROOT / "scripts" / ".engine_lock_mode"

PROTECTED_GLOBS: tuple[str, ...] = (
    "scripts/*.py",
    "scripts/engines/*.py",
    "scripts/engines/*.mjs",
    "scripts/core/**/*.py",
    "packages/video-v5/scripts/*.mjs",
    "packages/video-v5/src/framework/*.tsx",
    "packages/video-v5/src/framework/*.ts",
    "packages/core-schema/src/*.ts",
    "engines/godot-2d-stage/*.gd",
    "presets/genres/*.json",
    "presets/art-bibles/*.json",
    ".agents/hooks.json",
    ".agents/hooks/*.py",
    ".agents/rules/*.md",
)


def _iter_protected_files() -> list[Path]:
    found: set[Path] = set()
    for pattern in PROTECTED_GLOBS:
        for p in ROOT.glob(pattern):
            if p.is_file() and "__pycache__" not in p.parts:
                if p.resolve() in (SEAL_PATH.resolve(), LOCK_FLAG_PATH.resolve()):
                    continue
                found.add(p.resolve())
    return sorted(found, key=lambda x: str(x.relative_to(ROOT)))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_manifest() -> dict[str, str]:
    return {str(p.relative_to(ROOT)): _sha256_file(p) for p in _iter_protected_files()}


def _set_writable(path: Path, writable: bool) -> None:
    if not path.exists():
        return
    mode = path.stat().st_mode
    if writable:
        os.chmod(path, mode | stat.S_IWUSR)
    else:
        os.chmod(path, mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def verify_engine_seal(*, strict: bool = True) -> dict[str, Any]:
    """Verify every sealed engine file against `scripts/.engine_seal.json`."""
    if not SEAL_PATH.is_file():
        return {
            "ok": not strict,
            "sealed": False,
            "locked": LOCK_FLAG_PATH.is_file(),
            "modified": [],
            "missing": [],
            "added": [],
            "reason": "Engine seal file missing (`scripts/.engine_seal.json`)",
        }
    seal_doc = json.loads(SEAL_PATH.read_text(encoding="utf-8"))
    expected: dict[str, str] = dict(seal_doc.get("files") or {})
    current = compute_manifest()

    modified = sorted(k for k, v in expected.items() if k in current and current[k] != v)
    missing = sorted(k for k in expected if k not in current)
    added = sorted(k for k in current if k not in expected)
    ok = not (modified or missing or added)
    return {
        "ok": ok,
        "sealed": True,
        "locked": LOCK_FLAG_PATH.is_file(),
        "fileCount": len(expected),
        "modified": modified,
        "missing": missing,
        "added": added,
    }


def enforce_engine_seal() -> None:
    """Abort execution (exit 3) if the engine is locked/sealed and any core file was tampered with."""
    if os.environ.get("STUDIO_SKIP_ENGINE_SEAL") == "1" or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    if not SEAL_PATH.is_file():
        return
    report = verify_engine_seal(strict=True)
    if report["ok"]:
        return
    details = []
    if report["modified"]:
        details.append(f"modified={report['modified']}")
    if report["missing"]:
        details.append(f"missing={report['missing']}")
    if report["added"]:
        details.append(f"added={report['added']}")
    sys.stderr.write(
        "REFUSED [ENGINE_TAMPER_DETECTED]: Protected engine files were modified outside an authorized "
        f"engineer unlock/re-seal cycle ({'; '.join(details)}).\n"
        "Production agents are strictly forbidden from modifying engine code.\n"
        "Revert unauthorized engine edits (`git checkout -- scripts/ packages/ engines/ presets/`) "
        "or ask a human engineer to run `scripts/engine_lock.py unlock && ... && scripts/engine_lock.py lock`.\n"
    )
    sys.exit(3)


def seal_engine(*, lock_files: bool = False) -> dict[str, Any]:
    if SEAL_PATH.exists():
        _set_writable(SEAL_PATH, True)
    if LOCK_FLAG_PATH.exists():
        _set_writable(LOCK_FLAG_PATH, True)

    files = compute_manifest()
    doc = {
        "schemaVersion": "1.0",
        "fileCount": len(files),
        "files": files,
    }
    SEAL_PATH.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if lock_files:
        LOCK_FLAG_PATH.write_text(
            "LOCKED: Engine files are read-only in production mode. Only a human engineer may unlock.\n",
            encoding="utf-8",
        )
        for p in _iter_protected_files():
            _set_writable(p, False)
        _set_writable(SEAL_PATH, False)
        _set_writable(LOCK_FLAG_PATH, False)

    return {
        "ok": True,
        "locked": lock_files or LOCK_FLAG_PATH.is_file(),
        "fileCount": len(files),
        "sealPath": str(SEAL_PATH.relative_to(ROOT)),
    }


def unlock_engine() -> dict[str, Any]:
    for p in _iter_protected_files():
        _set_writable(p, True)
    if SEAL_PATH.exists():
        _set_writable(SEAL_PATH, True)
    if LOCK_FLAG_PATH.exists():
        _set_writable(LOCK_FLAG_PATH, True)
        LOCK_FLAG_PATH.unlink()
    return {"ok": True, "locked": False, "unlockedFiles": len(_iter_protected_files())}


def main() -> int:
    parser = argparse.ArgumentParser(description="Engine integrity seal & OS read-only lock manager")
    parser.add_argument("cmd", choices=("status", "verify", "seal", "lock", "unlock"))
    args = parser.parse_args()

    if args.cmd in ("status", "verify"):
        rep = verify_engine_seal(strict=(args.cmd == "verify"))
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 3
    if args.cmd == "seal":
        print(json.dumps(seal_engine(lock_files=False), indent=2))
        return 0
    if args.cmd == "lock":
        print(json.dumps(seal_engine(lock_files=True), indent=2))
        return 0
    if args.cmd == "unlock":
        print(json.dumps(unlock_engine(), indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
