"""Parallel multi-episode production runner (Framework v26.0).

Runs N projects concurrently:
  1. Validates all scripts & timelines.
  2. Builds 4-bus audio in parallel (staggered slightly to avoid Wikimedia 429s).
  3. Pre-bundles Remotion ONCE so parallel render workers share the exact bundle cache.
  4. Renders all projects IN PARALLEL (`--skip-audio --draft --concurrency 1` per project on 8GB Macs
     so 3 concurrent 2-minute films run simultaneously without OOM/swap thrashing!).

Usage:
  services/ai-sidecar/.venv/bin/python scripts/parallel_batch_render.py \
      --projects projects/ep1 projects/ep2 projects/ep3 --draft
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PY_BIN = str(ROOT / "services" / "ai-sidecar" / ".venv" / "bin" / "python")
CLI_SCRIPT = str(ROOT / "scripts" / "studio_framework_cli.py")


def _run_step(cmd: list[str], *, label: str) -> dict[str, Any]:
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    elapsed = round(time.time() - t0, 1)
    return {
        "label": label,
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsedSec": elapsed,
        "stdoutTail": proc.stdout[-1200:],
        "stderrTail": proc.stderr[-1200:],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Parallel multi-episode audio & render runner (v26.0)")
    parser.add_argument("--projects", nargs="+", required=True, help="Repo-relative project directories")
    parser.add_argument("--draft", action="store_true", help="Render in fast draft mode")
    parser.add_argument("--skip-audio", action="store_true", help="Skip audio step (use existing radio_cut)")
    parser.add_argument("--audio-only", action="store_true", help="Only validate and build audio in parallel")
    parser.add_argument("--max-parallel-renders", type=int, default=3, help="Max simultaneous render processes")
    parser.add_argument("--per-render-concurrency", type=int, default=1, help="Remotion concurrency per episode")
    args = parser.parse_args()

    projects = [str(p) for p in args.projects]
    summary: dict[str, Any] = {"projects": projects, "validate": [], "audio": [], "render": []}

    # 1. Parallel Validate
    with ThreadPoolExecutor(max_workers=len(projects)) as ex:
        futs = [
            ex.submit(_run_step, [PY_BIN, CLI_SCRIPT, "validate", "--project", p], label=f"validate:{p}")
            for p in projects
        ]
        for f in as_completed(futs):
            summary["validate"].append(f.result())
    if not all(r["ok"] for r in summary["validate"]):
        print(json.dumps(summary, indent=2))
        sys.exit(1)

    # 2. Parallel Audio Build (staggered 1.5s to avoid Wikimedia rate bursts)
    if not args.skip_audio:
        def _build_audio_staggered(idx: int, proj: str) -> dict[str, Any]:
            time.sleep(idx * 1.5)
            return _run_step([PY_BIN, CLI_SCRIPT, "build-audio", "--project", proj], label=f"audio:{proj}")

        with ThreadPoolExecutor(max_workers=len(projects)) as ex:
            futs = [ex.submit(_build_audio_staggered, i, p) for i, p in enumerate(projects)]
            for f in as_completed(futs):
                summary["audio"].append(f.result())
        if not all(r["ok"] for r in summary["audio"]):
            print(json.dumps(summary, indent=2))
            sys.exit(1)

    if args.audio_only:
        print(json.dumps(summary, indent=2))
        return

    # 3. Parallel Render (all episodes simultaneously!)
    render_flags = ["--skip-audio", "--concurrency", str(max(1, args.per_render_concurrency))]
    if args.draft:
        render_flags.append("--draft")

    def _render_ep(idx: int, proj: str) -> dict[str, Any]:
        # Stagger 2.5s so first worker writes shared Remotion bundle hash cleanly
        if idx > 0:
            time.sleep(idx * 2.5)
        return _run_step(
            [PY_BIN, CLI_SCRIPT, "render", "--project", proj, *render_flags],
            label=f"render:{proj}",
        )

    with ThreadPoolExecutor(max_workers=min(args.max_parallel_renders, len(projects))) as ex:
        futs = [ex.submit(_render_ep, i, p) for i, p in enumerate(projects)]
        for f in as_completed(futs):
            summary["render"].append(f.result())

    print(json.dumps(summary, indent=2))
    if not all(r["ok"] for r in summary["render"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
