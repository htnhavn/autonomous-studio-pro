"""FastAPI routes for async render jobs, cancellation, status polling, and Range MP4 download."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from render.job_manager import RenderJobManager

router = APIRouter(prefix="/api/render", tags=["render"])

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_CHUNK_SIZE = 256 * 1024


class CreateRenderJobRequest(BaseModel):
    snapshot: dict[str, Any]
    preset: str = "1080p_mp4_h264"
    fps: int = Field(default=30, ge=1, le=120)
    crf: int = Field(default=18, ge=0, le=51)
    burnCaptions: bool = True
    outputName: str | None = None


def _get_job_manager(request: Request) -> RenderJobManager:
    mgr = getattr(request.app.state, "render_job_manager", None)
    if mgr is None:
        mgr = RenderJobManager()
        request.app.state.render_job_manager = mgr
    return mgr


def _extract_path_from_record(record: Any) -> Path | None:
    if record is None:
        return None
    if isinstance(record, (str, Path)):
        return Path(record)
    if isinstance(record, dict):
        for key in ("filePath", "localPath", "path", "file_path", "local_path"):
            val = record.get(key)
            if val:
                return Path(str(val))
        return None
    for attr in ("filePath", "localPath", "path", "file_path", "local_path"):
        val = getattr(record, attr, None)
        if val:
            return Path(str(val))
    return None


def _build_asset_resolver(request: Request, snapshot: dict[str, Any]):
    media_store = getattr(request.app.state, "media_store", None)
    snapshot_assets = snapshot.get("assets") or {}
    if isinstance(snapshot_assets, list):
        snapshot_assets_map = {str(item.get("id")): item for item in snapshot_assets if isinstance(item, dict) and item.get("id")}
    elif isinstance(snapshot_assets, dict):
        snapshot_assets_map = snapshot_assets
    else:
        snapshot_assets_map = {}

    def _resolve(asset_id: str) -> Path | None:
        if media_store is not None:
            for method_name in ("resolve_path", "get_asset_path", "get_path"):
                fn = getattr(media_store, method_name, None)
                if callable(fn):
                    res = fn(asset_id)
                    if res:
                        return Path(res)
            for method_name in ("get_asset", "get"):
                fn = getattr(media_store, method_name, None)
                if callable(fn):
                    rec = fn(asset_id)
                    extracted = _extract_path_from_record(rec)
                    if extracted:
                        return extracted

        if asset_id in snapshot_assets_map:
            extracted = _extract_path_from_record(snapshot_assets_map[asset_id])
            if extracted:
                return extracted
        return None

    return _resolve


def _iter_file_range(path: Path, start: int, end: int) -> Iterator[bytes]:
    remaining = (end - start) + 1
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.post("/jobs")
async def create_render_job(req: CreateRenderJobRequest, request: Request) -> dict[str, Any]:
    """Queue a new asynchronous FFmpeg timeline render job."""
    mgr = _get_job_manager(request)
    resolver = _build_asset_resolver(request, req.snapshot)
    job = mgr.submit_job(
        snapshot=req.snapshot,
        asset_path_resolver=resolver,
        preset=req.preset,
        fps=req.fps,
        crf=req.crf,
        burn_captions=req.burnCaptions,
        output_name=req.outputName,
    )
    return job.to_dict()


@router.get("/jobs")
async def list_render_jobs(request: Request) -> dict[str, Any]:
    """List known render jobs ordered newest-first."""
    mgr = _get_job_manager(request)
    return {"jobs": [j.to_dict() for j in mgr.list_jobs()]}


@router.get("/jobs/{job_id}")
async def get_render_job(job_id: str, request: Request) -> dict[str, Any]:
    """Poll status, progress, and technical QC report for a render job."""
    mgr = _get_job_manager(request)
    job = mgr.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Render job '{job_id}' not found")
    return job.to_dict()


@router.post("/jobs/{job_id}/cancel")
async def cancel_render_job(job_id: str, request: Request) -> dict[str, Any]:
    """Cancel a queued or running render job and terminate its FFmpeg subprocess."""
    mgr = _get_job_manager(request)
    job = mgr.cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Render job '{job_id}' not found")
    return job.to_dict()


@router.get("/jobs/{job_id}/download")
async def download_render_output(job_id: str, request: Request) -> StreamingResponse:
    """Download the rendered MP4 with HTTP byte Range support and attachment disposition."""
    mgr = _get_job_manager(request)
    job = mgr.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Render job '{job_id}' not found")
    if job.status != "completed" or not job.outputPath:
        raise HTTPException(status_code=409, detail=f"Render job '{job_id}' is not completed (status={job.status})")

    out_path = Path(job.outputPath)
    if not out_path.is_file():
        raise HTTPException(status_code=404, detail="Rendered output file missing on disk")

    file_size = out_path.stat().st_size
    filename = out_path.name
    base_headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": f'attachment; filename="{filename}"',
    }

    range_header = request.headers.get("range")
    if range_header:
        match = _RANGE_RE.match(range_header.strip())
        if not match:
            raise HTTPException(status_code=416, detail="Invalid Range header")
        raw_start, raw_end = match.groups()
        if raw_start == "" and raw_end == "":
            raise HTTPException(status_code=416, detail="Empty Range bounds")

        if raw_start == "":
            suffix_len = int(raw_end)
            if suffix_len <= 0:
                raise HTTPException(status_code=416, detail="Invalid suffix Range length")
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        else:
            start = int(raw_start)
            end = int(raw_end) if raw_end != "" else file_size - 1
            if start >= file_size or end < start:
                raise HTTPException(
                    status_code=416,
                    detail="Requested Range Not Satisfiable",
                    headers={"Content-Range": f"bytes */{file_size}"},
                )
            end = min(end, file_size - 1)

        content_len = (end - start) + 1
        headers = {
            **base_headers,
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(content_len),
        }
        return StreamingResponse(
            _iter_file_range(out_path, start, end),
            status_code=206,
            media_type="video/mp4",
            headers=headers,
        )

    headers = {
        **base_headers,
        "Content-Length": str(file_size),
    }
    return StreamingResponse(
        _iter_file_range(out_path, 0, max(0, file_size - 1)) if file_size > 0 else iter(()),
        status_code=200,
        media_type="video/mp4",
        headers=headers,
    )
