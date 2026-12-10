#!/usr/bin/env python3
"""
@file footage_hand.py
@description Studio Hand — Commercial-Safe Real Video Footage Harvester.

Downloads verified commercial-safe (CC0 / CC-BY / Public Domain / Pexels / Pixabay)
real 1080p/4K footage, normalizes clip segments via FFmpeg to 1920x1080@30fps H.264,
and caches provenance + license metadata in `cache/footage_library/manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from audio_asset_hunter import find_ffmpeg, _is_acceptable_license, _strip_html

ROOT = Path(__file__).resolve().parent.parent
FOOTAGE_CACHE_DIR = ROOT / "cache" / "footage_library"
MANIFEST_PATH = FOOTAGE_CACHE_DIR / "manifest.json"
USER_AGENT = "AutonomousStudioPro/6.0 (commercial-safe-footage-harvester)"


def _load_env(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    env_p = ROOT / ".env"
    if env_p.exists():
        for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip('"').strip("'")
    return ""


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 15) -> dict[str, Any]:
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _download_file(url: str, dest: Path, timeout: int = 90) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as f:
        while True:
            chunk = resp.read(131072)
            if not chunk:
                break
            f.write(chunk)
    tmp.replace(dest)
    return dest


def fetch_wikimedia_video_by_title(
    wiki_title: str,
    *,
    slug: str,
    start_sec: float = 0.0,
    duration_sec: float = 8.0,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch a verified commercial-safe Wikimedia Commons video and slice a clean 1080p clip."""
    FOOTAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug)
    sig = hashlib.sha1(f"{wiki_title}|{start_sec}|{duration_sec}".encode()).hexdigest()[:8]
    clip_mp4 = FOOTAGE_CACHE_DIR / f"{safe}_{sig}.mp4"
    meta_json = FOOTAGE_CACHE_DIR / f"{safe}_{sig}.json"

    if clip_mp4.exists() and meta_json.exists() and not force and clip_mp4.stat().st_size > 40_000:
        return json.loads(meta_json.read_text(encoding="utf-8"))

    params = urllib.parse.urlencode({
        "action": "query",
        "titles": wiki_title,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "format": "json",
    })
    data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}")
    pages = (data.get("query") or {}).get("pages") or {}
    info = None
    for p in pages.values():
        iis = p.get("imageinfo") or []
        if iis:
            info = iis[0]
            break
    if not info or not info.get("url"):
        raise RuntimeError(f"Wikimedia video not found: {wiki_title}")

    ext_meta = info.get("extmetadata") or {}
    lic = _strip_html((ext_meta.get("LicenseShortName") or {}).get("value", ""))
    if not _is_acceptable_license(lic):
        raise RuntimeError(f"License `{lic}` not commercial-safe for {wiki_title}")

    dl_url = str(info["url"])
    author = _strip_html((ext_meta.get("Artist") or {}).get("value", "")) or "Wikimedia Commons"
    desc_url = str(info.get("descriptionurl") or dl_url)

    # Use FFmpeg remote seek (`-ss` before `-i`) so we NEVER have to download a 500MB 4K video just to grab 8s!
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-user_agent", USER_AGENT,
        "-ss", f"{start_sec:.2f}",
        "-t", f"{duration_sec:.2f}",
        "-i", dl_url,
        "-an",
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-movflags", "+faststart",
        str(clip_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if proc.returncode != 0 or not clip_mp4.exists() or clip_mp4.stat().st_size < 20_000:
        raise RuntimeError(f"FFmpeg remote clip slice failed for {wiki_title}: {proc.stderr.strip()}")

    meta = {
        "slug": slug,
        "provider": "wikimedia-commons",
        "title": wiki_title.replace("File:", ""),
        "author": author[:120],
        "license": lic,
        "sourceUrl": desc_url,
        "startSec": start_sec,
        "durationSec": duration_sec,
        "localMp4Path": str(clip_mp4.relative_to(ROOT)),
    }
    meta_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def search_pexels_video(query: str, *, slug: str, duration_sec: float = 6.0) -> dict[str, Any] | None:
    """Optional Pexels 4K/1080p commercial-safe fetcher if PEXELS_API_KEY is configured in .env."""
    key = _load_env("PEXELS_API_KEY")
    if not key:
        return None
    url = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode({'query': query, 'per_page': 5, 'orientation': 'landscape'})}"
    data = _http_get_json(url, headers={"Authorization": key})
    for vid in data.get("videos") or []:
        files = sorted(
            [f for f in (vid.get("video_files") or []) if int(f.get("width") or 0) >= 1280],
            key=lambda x: int(x.get("width") or 0),
            reverse=True,
        )
        if not files:
            continue
        dl_url = files[0]["link"]
        FOOTAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug)
        out_mp4 = FOOTAGE_CACHE_DIR / f"pexels_{safe}.mp4"
        ffmpeg = find_ffmpeg()
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-t", f"{duration_sec:.2f}",
            "-i", dl_url,
            "-an",
            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            str(out_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)
        if proc.returncode == 0 and out_mp4.exists():
            return {
                "slug": slug,
                "provider": "pexels",
                "title": query,
                "author": str((vid.get("user") or {}).get("name") or "Pexels Creator"),
                "license": "Pexels License (Commercial OK)",
                "sourceUrl": str(vid.get("url") or dl_url),
                "localMp4Path": str(out_mp4.relative_to(ROOT)),
            }
    return None
