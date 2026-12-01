"""FastAPI + WebSocket entrypoint for Autonomous Studio Pro Sidecar Engine."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

SIDE_DIR = Path(__file__).resolve().parent
if str(SIDE_DIR) not in sys.path:
    sys.path.insert(0, str(SIDE_DIR))

from ai.capabilities import get_ai_capabilities
from render.job_manager import RenderJobManager
from routes.ai import router as ai_router
from routes.media import router as media_router
from routes.projects import router as projects_router
from routes.render import router as render_router
from routes.ws_bridge import manager as ws_manager
from routes.ws_bridge import router as ws_router
from storage.media_store import MediaStore
from storage.project_store import ProjectStore
from utils.binaries import ensure_data_dirs, find_binary_optional

ensure_data_dirs()

app = FastAPI(
    title="Autonomous Studio Pro • Real NLE & AI Sidecar",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Content-Range",
        "Accept-Ranges",
        "Content-Length",
        "ETag",
        "Content-Disposition",
    ],
)

app.state.media_store = MediaStore()
app.state.project_store = ProjectStore()
app.state.render_job_manager = RenderJobManager()

app.include_router(media_router)
app.include_router(projects_router)
app.include_router(render_router)
app.include_router(ai_router)
app.include_router(ws_router)


@app.get("/health")
async def health_check() -> dict[str, Any]:
    """Return sidecar status, binary availability, and live AI capabilities."""
    ffmpeg_path = find_binary_optional("ffmpeg")
    ffprobe_path = find_binary_optional("ffprobe")
    return {
        "status": "online" if (ffmpeg_path and ffprobe_path) else "degraded",
        "version": "2.0.0",
        "service": "Autonomous Studio Pro Sidecar",
        "ffmpeg": bool(ffmpeg_path),
        "ffprobe": bool(ffprobe_path),
        "capabilities": get_ai_capabilities(),
        "activeWebSocketClients": len(ws_manager.active_connections),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8765, reload=True)
