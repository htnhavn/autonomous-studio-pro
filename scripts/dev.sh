#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIDECAR_DIR="$ROOT_DIR/services/ai-sidecar"
UVICORN_BIN="$SIDECAR_DIR/.venv/bin/uvicorn"

if [[ ! -x "$UVICORN_BIN" ]]; then
  echo "Missing sidecar venv at $UVICORN_BIN"
  echo "Run: uv venv --python 3.12 services/ai-sidecar/.venv && uv pip install --python services/ai-sidecar/.venv/bin/python -r services/ai-sidecar/requirements.txt"
  exit 1
fi

SIDECAR_PID=""
cleanup() {
  if [[ -n "$SIDECAR_PID" ]] && kill -0 "$SIDECAR_PID" 2>/dev/null; then
    kill "$SIDECAR_PID" 2>/dev/null || true
    wait "$SIDECAR_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "[dev.sh] Starting Python/FFmpeg Sidecar on http://127.0.0.1:8765 ..."
(
  cd "$SIDECAR_DIR"
  exec "$UVICORN_BIN" main:app --host 127.0.0.1 --port 8765
) &
SIDECAR_PID=$!

echo "[dev.sh] Starting React + Vite Frontend on http://localhost:5173 ..."
npm --prefix "$ROOT_DIR/apps/desktop" run dev
