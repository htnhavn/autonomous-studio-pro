"""Media library upload, import, metadata, thumbnail, waveform, and HTTP Range streaming routes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterator

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from storage.media_store import CHUNK_SIZE, MediaStore

router = APIRouter(prefix="/api/media", tags=["media"])

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_default_media_store: MediaStore | None = None


def get_media_store(request: Request) -> MediaStore:
    """Resolve MediaStore from app.state for test isolation, else lazy singleton."""
    global _default_media_store
    store = getattr(request.app.state, "media_store", None)
    if store is not None:
        return store
    if _default_media_store is None:
        _default_media_store = MediaStore()
    return _default_media_store


class ImportLocalRequest(BaseModel):
    path: str = Field(..., min_length=1)
    copy_file: bool = Field(default=True, alias="copy")
    source: str = Field(default="import")
    name: str | None = Field(default=None)

    model_config = {"populate_by_name": True}


def _iter_file_range(file_path: Path, start: int, length: int) -> Iterator[bytes]:
    remaining = length
    with file_path.open("rb") as handle:
        handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _parse_byte_range(range_header: str, total: int) -> tuple[int, int] | None:
    match = _RANGE_RE.match(range_header.strip())
    if not match:
        return None
    start_s, end_s = match.groups()
    if not start_s and not end_s:
        return None
    if total <= 0:
        return None

    if not start_s:
        suffix = int(end_s)
        if suffix <= 0:
            return None
        start = max(0, total - suffix)
        end = total - 1
        return (start, end)

    start = int(start_s)
    if start >= total:
        return None

    if not end_s:
        return (start, total - 1)

    end = min(int(end_s), total - 1)
    if end < start:
        return None
    return (start, end)


@router.get("")
async def list_media_assets(request: Request) -> dict[str, Any]:
    store = get_media_store(request)
    assets = await run_in_threadpool(store.list_assets)
    return {"assets": assets}


@router.post("/upload")
async def upload_media_asset(
    request: Request,
    file: UploadFile = File(...),
    source: str = Form("upload"),
) -> dict[str, Any]:
    store = get_media_store(request)
    try:
        asset = await run_in_threadpool(
            store.save_upload,
            file.filename or "upload.bin",
            file,
            source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()
    return asset


@router.post("/import-local")
async def import_local_media(
    request: Request, body: ImportLocalRequest
) -> dict[str, Any]:
    store = get_media_store(request)
    try:
        return await run_in_threadpool(
            store.import_local_path,
            Path(body.path),
            body.copy_file,
            body.source,
            body.name,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{asset_id}")
async def get_media_asset(request: Request, asset_id: str) -> dict[str, Any]:
    store = get_media_store(request)
    asset = await run_in_threadpool(store.get_asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Media asset '{asset_id}' not found")
    return asset


@router.api_route("/{asset_id}/file", methods=["GET", "HEAD"])
async def stream_media_file(request: Request, asset_id: str) -> Response:
    store = get_media_store(request)
    asset = await run_in_threadpool(store.get_asset, asset_id)
    file_path = await run_in_threadpool(store.get_asset_path, asset_id)
    if asset is None or file_path is None:
        raise HTTPException(status_code=404, detail=f"Media asset '{asset_id}' not found")

    stat = file_path.stat()
    total = stat.st_size
    mime_type = asset.get("mimeType") or "application/octet-stream"
    etag = f'"{asset_id}-{total}-{int(stat.st_mtime)}"'

    base_headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": mime_type,
        "ETag": etag,
        "Access-Control-Allow-Origin": "*",
        "Cache-Control": "public, max-age=31536000, immutable",
    }

    range_header = request.headers.get("range")
    if range_header:
        parsed = _parse_byte_range(range_header, total)
        if parsed is None:
            return Response(
                status_code=416,
                headers={
                    **base_headers,
                    "Content-Range": f"bytes */{total}",
                },
            )
        start, end = parsed
        length = end - start + 1
        range_headers = {
            **base_headers,
            "Content-Range": f"bytes {start}-{end}/{total}",
            "Content-Length": str(length),
        }
        if request.method == "HEAD":
            return Response(status_code=206, headers=range_headers)
        return StreamingResponse(
            _iter_file_range(file_path, start, length),
            status_code=206,
            headers=range_headers,
            media_type=mime_type,
        )

    full_headers = {
        **base_headers,
        "Content-Length": str(total),
    }
    if request.method == "HEAD":
        return Response(status_code=200, headers=full_headers)
    return StreamingResponse(
        _iter_file_range(file_path, 0, total),
        status_code=200,
        headers=full_headers,
        media_type=mime_type,
    )


@router.get("/{asset_id}/thumbnail")
async def get_media_thumbnail(request: Request, asset_id: str) -> FileResponse:
    store = get_media_store(request)
    thumb_path = await run_in_threadpool(store.get_thumbnail_path, asset_id)
    if thumb_path is None:
        raise HTTPException(
            status_code=404, detail=f"Thumbnail not available for '{asset_id}'"
        )
    return FileResponse(
        thumb_path,
        media_type="image/jpeg",
        headers={"Access-Control-Allow-Origin": "*"},
    )


@router.get("/{asset_id}/waveform")
async def get_media_waveform(
    request: Request,
    asset_id: str,
    bins: int = Query(1000, ge=1, le=20000),
) -> dict[str, Any]:
    store = get_media_store(request)
    peaks = await run_in_threadpool(store.get_waveform_peaks, asset_id, bins)
    if peaks is None:
        raise HTTPException(status_code=404, detail=f"Media asset '{asset_id}' not found")
    return {
        "assetId": asset_id,
        "bins": len(peaks),
        "peaks": peaks,
    }


@router.delete("/{asset_id}")
async def delete_media_asset(request: Request, asset_id: str) -> dict[str, Any]:
    store = get_media_store(request)
    deleted = await run_in_threadpool(store.delete_asset, asset_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Media asset '{asset_id}' not found")
    return {"deleted": True, "id": asset_id}
