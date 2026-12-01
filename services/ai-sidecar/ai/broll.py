"""Real B-Roll search (Wikimedia Commons + optional Pexels) and verified HTTP download."""

from __future__ import annotations

import asyncio
import mimetypes
import os
import re
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from media.probe import probe_media
from storage.media_store import MediaStore
from utils.binaries import TMP_DIR, ensure_data_dirs

_USER_AGENT = "AutonomousStudioPro/1.0 (https://localhost; dev@autonomous-studio.local)"
_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
_VIDEO_MIMES = {"video/mp4", "video/webm", "video/ogg", "video/quicktime"}
_REJECTED_CONTENT_TYPES = (
    "text/html",
    "text/plain",
    "application/json",
    "application/xml",
    "text/xml",
    "application/xhtml+xml",
)
_HTML_SNIFF_PREFIXES = (
    b"<!doctype",
    b"<html",
    b"<head",
    b"<body",
    b"<script",
    b"<?xml",
    b"<xml",
    b"{\"error",
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"<[^>]+>", "", raw).strip()


def _infer_extension(url: str, content_type: str, kind: str) -> str:
    parsed_path = urlparse(url).path
    suffix = Path(parsed_path).suffix.lower()
    if suffix and len(suffix) <= 8 and suffix.lstrip(".").isalnum():
        return suffix

    mime_clean = (content_type or "").split(";", 1)[0].strip().lower()
    if mime_clean:
        guessed = mimetypes.guess_extension(mime_clean)
        if guessed:
            return ".jpg" if guessed == ".jpe" else guessed

    if kind == "video":
        return ".mp4"
    if kind == "audio":
        return ".mp3"
    return ".jpg"


async def _search_pexels(
    client: httpx.AsyncClient,
    query: str,
    media_type: str,
    limit: int,
    api_key: str,
) -> list[dict[str, Any]]:
    headers = {"Authorization": api_key, "User-Agent": _USER_AGENT}
    items: list[dict[str, Any]] = []

    if media_type in {"all", "video"}:
        try:
            resp = await client.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "per_page": limit},
                headers=headers,
            )
            if resp.status_code == 200:
                for vid in resp.json().get("videos", []):
                    files = [
                        vf
                        for vf in (vid.get("video_files") or [])
                        if (vf.get("file_type") or "").startswith("video/") and vf.get("link")
                    ]
                    files.sort(key=lambda vf: int(vf.get("width") or 0), reverse=True)
                    best = next((vf for vf in files if int(vf.get("width") or 0) <= 1920), files[0] if files else None)
                    if not best:
                        continue
                    items.append(
                        {
                            "id": f"pexels_vid_{vid.get('id')}",
                            "title": f"Pexels Video {vid.get('id')}",
                            "kind": "video",
                            "url": best["link"],
                            "thumbnailUrl": vid.get("image"),
                            "mimeType": best.get("file_type") or "video/mp4",
                            "width": int(best.get("width") or vid.get("width") or 0),
                            "height": int(best.get("height") or vid.get("height") or 0),
                            "duration": float(vid.get("duration") or 0.0),
                            "provider": "pexels",
                            "license": "Pexels License",
                        }
                    )
        except httpx.HTTPError:
            pass

    if media_type in {"all", "image"} and len(items) < limit:
        try:
            resp = await client.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": limit},
                headers=headers,
            )
            if resp.status_code == 200:
                for photo in resp.json().get("photos", []):
                    src = photo.get("src") or {}
                    url = src.get("large2x") or src.get("large") or src.get("original")
                    if not url:
                        continue
                    items.append(
                        {
                            "id": f"pexels_img_{photo.get('id')}",
                            "title": photo.get("alt") or f"Pexels Photo {photo.get('id')}",
                            "kind": "image",
                            "url": url,
                            "thumbnailUrl": src.get("medium") or url,
                            "mimeType": "image/jpeg",
                            "width": int(photo.get("width") or 0),
                            "height": int(photo.get("height") or 0),
                            "duration": 5.0,
                            "provider": "pexels",
                            "license": "Pexels License",
                        }
                    )
        except httpx.HTTPError:
            pass

    return items[:limit]


async def _search_wikimedia(
    client: httpx.AsyncClient,
    query: str,
    media_type: str,
    limit: int,
) -> list[dict[str, Any]]:
    search_query = query.strip()
    if media_type == "video":
        search_query = f"{search_query} filetype:video"

    resp = await client.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": search_query,
            "gsrlimit": str(min(30, max(limit * 3, 10))),
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
        },
        headers={"User-Agent": _USER_AGENT},
    )
    resp.raise_for_status()
    payload = resp.json()
    pages = (payload.get("query") or {}).get("pages") or {}
    items: list[dict[str, Any]] = []

    for page_id, page in pages.items():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        url = info.get("url")
        mime = str(info.get("mime") or "").lower()
        if not url or not mime:
            continue

        is_video = mime in _VIDEO_MIMES or (mime == "application/ogg" and url.lower().endswith(".ogv"))
        is_image = mime in _IMAGE_MIMES
        if not (is_video or is_image):
            continue

        kind = "video" if is_video else "image"
        if media_type != "all" and kind != media_type:
            continue

        extmeta = info.get("extmetadata") or {}
        license_name = _strip_html((extmeta.get("LicenseShortName") or {}).get("value")) or "Wikimedia Commons"
        raw_title = str(page.get("title") or "").removeprefix("File:")

        items.append(
            {
                "id": f"wikimedia_{page_id}",
                "title": raw_title or query,
                "kind": kind,
                "url": url,
                "thumbnailUrl": url if kind == "image" else None,
                "mimeType": mime,
                "width": int(info.get("width") or 0),
                "height": int(info.get("height") or 0),
                "duration": float(info.get("duration") or (5.0 if kind == "image" else 0.0)),
                "provider": "wikimedia",
                "license": license_name,
            }
        )
        if len(items) >= limit:
            break

    return items


async def search_broll(
    query: str,
    media_type: str = "all",
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Search real stock media on Pexels (if configured) and Wikimedia Commons."""
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ValueError("B-Roll search query must not be empty")

    normalized_type = (media_type or "all").strip().lower()
    if normalized_type not in {"all", "image", "video"}:
        raise ValueError(f"Unsupported media_type '{media_type}'")

    capped_limit = max(1, min(int(limit), 30))
    results: list[dict[str, Any]] = []
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()

    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
        if pexels_key:
            results.extend(
                await _search_pexels(client, cleaned_query, normalized_type, capped_limit, pexels_key)
            )
        if len(results) < capped_limit:
            try:
                wiki_items = await _search_wikimedia(
                    client,
                    cleaned_query,
                    normalized_type,
                    capped_limit - len(results),
                )
                results.extend(wiki_items)
            except httpx.HTTPError:
                pass

    return results[:capped_limit]


async def import_broll_url(
    url: str,
    title: str,
    kind: str,
    media_store: MediaStore,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Download a remote B-Roll URL, verify it is valid media (not HTML/empty), and import into MediaStore."""
    cleaned_url = (url or "").strip()
    if not cleaned_url.startswith(("http://", "https://")):
        raise ValueError("B-Roll URL must use http:// or https://")

    ensure_data_dirs()

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=30.0,
            transport=transport,
        ) as client:
            resp = await client.get(cleaned_url, headers={"User-Agent": _USER_AGENT})
    except httpx.HTTPError as exc:
        raise ValueError(f"Failed to download B-Roll URL: {exc}") from exc

    content_type = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    body = resp.content or b""

    if resp.status_code >= 400:
        raise ValueError(f"B-Roll URL returned HTTP {resp.status_code}")

    if any(content_type.startswith(bad) for bad in _REJECTED_CONTENT_TYPES):
        raise ValueError(f"URL returned non-media Content-Type '{content_type}'")

    if not body:
        raise ValueError("Downloaded B-Roll response is empty")

    head = body[:512].lstrip().lower()
    if any(head.startswith(prefix) for prefix in _HTML_SNIFF_PREFIXES):
        raise ValueError("Downloaded content is HTML/text markup, not valid media")

    ext = _infer_extension(cleaned_url, content_type, kind)
    tmp_file = TMP_DIR / f"broll_{uuid.uuid4().hex}{ext}"

    try:
        tmp_file.write_bytes(body)
        if tmp_file.stat().st_size == 0:
            raise ValueError("Downloaded B-Roll file is empty")

        try:
            meta = await asyncio.to_thread(probe_media, tmp_file)
        except Exception as exc:
            raise ValueError(f"Downloaded file failed ffprobe media validation: {exc}") from exc

        normalized_kind = (kind or "image").strip().lower()
        if normalized_kind in {"video", "image"} and not meta.get("hasVideo"):
            raise ValueError("Downloaded media does not contain a valid video or image stream")
        if normalized_kind == "audio" and not meta.get("hasAudio"):
            raise ValueError("Downloaded media does not contain a valid audio stream")
        if not meta.get("hasVideo") and not meta.get("hasAudio"):
            raise ValueError("Downloaded media contains no valid audio or video streams")

        display_name = (title or "").strip() or f"BRoll_{uuid.uuid4().hex[:6]}{ext}"
        return await asyncio.to_thread(
            media_store.import_local_path,
            tmp_file,
            True,
            "broll",
            display_name,
        )
    finally:
        tmp_file.unlink(missing_ok=True)
