"""Entity-Specific Documentary Media Hunter (Anti-YPP-Bucket-2 Filler!).

Priority sources (commercial-safe / public domain / CC0 / Pixabay-ready):
  1. Pixabay & Pexels Video/Photo APIs (automatically active when PIXABAY_API_KEY / PEXELS_API_KEY set)
  2. Internet Archive (archive.org) — keyless public-domain/CC0 real documentary & archival MP4s
  3. NASA Image & Video Library (images-api.nasa.gov) — keyless US Govt Public Domain 1080p MP4/JPGs
  4. Entity-specific Wikimedia Commons (strict 2.5s rate limit, high-res landscape filter)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = ROOT / "cache" / "media_v10" / "entities"
USER_AGENT = "AutonomousStudioPro/10.0 (documentary-production; https://github.com/htnhavn/autonomous-studio-pro)"
_LAST_WIKI_TS = 0.0


def _read_env_key(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    for env_path in (ROOT / ".env", ROOT / "services" / "ai-sidecar" / ".env"):
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith(f"{name}="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _find_ffmpeg() -> str:
    for cand in (Path.home() / ".local" / "bin" / "ffmpeg", Path("/opt/homebrew/bin/ffmpeg"), Path("/usr/local/bin/ffmpeg")):
        if cand.exists():
            return str(cand)
    return "ffmpeg"


def _find_ffprobe() -> str:
    ff = Path(_find_ffmpeg())
    fp = ff.parent / "ffprobe"
    return str(fp) if fp.exists() else "ffprobe"


def _http_get_json(url: str, *, headers: dict[str, str] | None = None, timeout: int = 20) -> Any:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    for attempt in range(2):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                time.sleep(3.5)
                continue
            raise
    raise RuntimeError(f"Failed JSON request: {url}")


def _download_file(url: str, dest: Path, *, timeout: int = 60, max_bytes: int = 80 * 1024 * 1024) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    safe_url = urllib.parse.quote(url, safe=":/?&=%+-_.~")
    for attempt in range(3):
        if "wikimedia.org" in safe_url and attempt > 0:
            time.sleep(2.5 * attempt)
        req = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as f:
                total = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        break
                    f.write(chunk)
            return dest
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                time.sleep(3.5 * (attempt + 1))
                continue
            raise
    return dest


def probe_media_quality(path: Path) -> dict[str, Any]:
    """Verify resolution, landscape aspect ratio, duration, and video stream validity via ffprobe."""
    ffprobe = _find_ffprobe()
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip()}
    info = json.loads(proc.stdout)
    vstream = next((s for s in info.get("streams") or [] if s.get("codec_type") == "video"), None)
    if not vstream:
        return {"ok": False, "error": "no_video_stream"}
    w = int(vstream.get("width") or 0)
    h = int(vstream.get("height") or 0)
    dur = float((info.get("format") or {}).get("duration") or vstream.get("duration") or 0.0)
    aspect = (w / h) if h > 0 else 0.0
    is_video = path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".ogv")
    return {
        "ok": w >= 720 and aspect >= 1.15,
        "width": w,
        "height": h,
        "aspect": round(aspect, 3),
        "durationSec": round(dur, 2),
        "isVideo": is_video,
    }


def _normalize_video_clip(raw_path: Path, out_mp4: Path, *, max_dur_sec: float = 20.0, seek_sec: float = 0.0) -> Path:
    """Trim & transcode archival/stock video into a clean CFR 16:9 H.264 MP4 for fast hybrid compositing."""
    ffmpeg = _find_ffmpeg()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, seek_sec):.2f}",
        "-i", str(raw_path),
        "-t", f"{max_dur_sec:.2f}",
        "-vf", "scale='min(1920,iw)':-2:flags=lanczos",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if proc.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Video normalize failed: {proc.stderr.strip()}")
    return out_mp4


def search_pixabay_videos(query: str, *, limit: int = 4) -> list[dict[str, Any]]:
    key = _read_env_key("PIXABAY_API_KEY")
    if not key:
        return []
    url = f"https://pixabay.com/api/videos/?key={urllib.parse.quote(key)}&q={urllib.parse.quote(query)}&per_page={max(3, limit)}&safesearch=true"
    try:
        data = _http_get_json(url)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for hit in data.get("hits") or []:
        vids = hit.get("videos") or {}
        best = vids.get("large") or vids.get("medium") or {}
        if best.get("url") and int(best.get("width") or 0) >= 960:
            out.append({
                "source": "pixabay",
                "license": "Pixabay Content License (Commercial OK)",
                "mediaType": "video",
                "title": hit.get("tags") or query,
                "url": best["url"],
                "pageUrl": hit.get("pageURL") or "",
                "width": int(best.get("width") or 0),
                "height": int(best.get("height") or 0),
                "durationSec": float(hit.get("duration") or 0),
            })
    return out[:limit]


def search_pexels_videos(query: str, *, limit: int = 4) -> list[dict[str, Any]]:
    key = _read_env_key("PEXELS_API_KEY")
    if not key:
        return []
    url = f"https://api.pexels.com/videos/search?query={urllib.parse.quote(query)}&orientation=landscape&per_page={limit}"
    try:
        data = _http_get_json(url, headers={"Authorization": key})
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for vid in data.get("videos") or []:
        files = [f for f in (vid.get("video_files") or []) if f.get("file_type") == "video/mp4" and int(f.get("width") or 0) >= 1280]
        files.sort(key=lambda f: abs(int(f.get("width") or 0) - 1920))
        if files:
            f0 = files[0]
            out.append({
                "source": "pexels",
                "license": "Pexels License (Commercial OK)",
                "mediaType": "video",
                "title": query,
                "url": f0["link"],
                "pageUrl": vid.get("url") or "",
                "width": int(f0.get("width") or 0),
                "height": int(f0.get("height") or 0),
                "durationSec": float(vid.get("duration") or 0),
            })
    return out[:limit]


def search_nasa_media(query: str, *, media_type: str = "video", limit: int = 4) -> list[dict[str, Any]]:
    """Keyless NASA Image & Video Library API (US Govt Public Domain — 100% Commercial Safe)."""
    url = (
        f"https://images-api.nasa.gov/search?q={urllib.parse.quote(query)}"
        f"&media_type={urllib.parse.quote(media_type)}&page_size={max(5, limit * 2)}"
    )
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for item in ((data.get("collection") or {}).get("items") or []):
        d0 = (item.get("data") or [{}])[0]
        href = item.get("href")
        if not href:
            continue
        try:
            assets = _http_get_json(href, timeout=12)
        except Exception:
            continue
        if media_type == "video":
            mp4s = [u for u in assets if isinstance(u, str) and u.lower().endswith(".mp4")]
            # Prefer HD (~large / ~orig) over low-res ~medium / ~mobile
            mp4s.sort(key=lambda u: (0 if "~large" in u else 1 if "~orig" in u else 2 if "~medium" in u else 3))
            if not mp4s:
                continue
            pick = mp4s[0]
        else:
            imgs = [u for u in assets if isinstance(u, str) and u.lower().endswith((".jpg", ".jpeg", ".png"))]
            imgs.sort(key=lambda u: (0 if "~large" in u or "~medium" in u else 1))
            if not imgs:
                continue
            pick = imgs[0]
        out.append({
            "source": "nasa",
            "license": "NASA Public Domain (Commercial OK)",
            "mediaType": media_type,
            "title": d0.get("title") or query,
            "nasaId": d0.get("nasa_id") or "",
            "url": pick,
            "pageUrl": f"https://images.nasa.gov/details/{d0.get('nasa_id', '')}",
        })
        if len(out) >= limit:
            break
    return out


def search_internet_archive_videos(query: str, *, limit: int = 4) -> list[dict[str, Any]]:
    """Keyless Internet Archive (archive.org) public-domain / CC0 documentary & archival MP4s."""
    q = f"({query}) AND mediatype:(movies) AND (licenseurl:*publicdomain* OR licenseurl:*zero* OR collection:prelinger OR collection:nasa)"
    url = (
        "https://archive.org/advancedsearch.php?"
        + urllib.parse.urlencode({
            "q": q,
            "fl[]": ["identifier", "title", "licenseurl"],
            "sort[]": "downloads desc",
            "rows": str(max(6, limit * 2)),
            "output": "json",
        }, doseq=True)
    )
    try:
        data = _http_get_json(url, timeout=20)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for doc in ((data.get("response") or {}).get("docs") or []):
        ident = doc.get("identifier")
        if not ident:
            continue
        try:
            meta = _http_get_json(f"https://archive.org/metadata/{urllib.parse.quote(ident)}/files", timeout=15)
        except Exception:
            continue
        mp4_files = [
            f for f in (meta.get("result") or [])
            if str(f.get("name") or "").lower().endswith(".mp4")
            and 500_000 < int(f.get("size") or 0) < 120_000_000
        ]
        if not mp4_files:
            continue
        mp4_files.sort(key=lambda f: int(f.get("size") or 0), reverse=True)
        chosen = mp4_files[0]
        fname = chosen["name"]
        out.append({
            "source": "internet-archive",
            "license": str(doc.get("licenseurl") or "Public Domain / Archive.org"),
            "mediaType": "video",
            "title": doc.get("title") or ident,
            "identifier": ident,
            "url": f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(fname)}",
            "pageUrl": f"https://archive.org/details/{ident}",
        })
        if len(out) >= limit:
            break
    return out


def search_wikimedia_entity_photos(query: str, *, limit: int = 4) -> list[dict[str, Any]]:
    """Polite throttled entity-specific Wikimedia Commons real photography (no SVGs, landscape >= 850px)."""
    global _LAST_WIKI_TS
    wait = 2.0 - (time.monotonic() - _LAST_WIKI_TS)
    if wait > 0:
        time.sleep(wait)
    _LAST_WIKI_TS = time.monotonic()

    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": query,
        "gsrlimit": str(max(10, limit * 3)),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1920",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=20)
    except Exception:
        return []

    pages = (data.get("query") or {}).get("pages") or {}
    out: list[dict[str, Any]] = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
        mime = str(ii.get("mime") or "")
        url = ii.get("thumburl") or ii.get("url")
        if not url or "image/" not in mime or "svg" in mime or "tiff" in mime or w < 850 or h < 480 or (w / max(1, h)) < 1.15:
            continue
        lic = (((ii.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value") or "Wikimedia Commons")
        title_low = str(p.get("title") or "").lower()
        if any(bad in title_low for bad in ("clipart", "cartoon", "vector", "drawing", "confederate", "counterfeit", "fake ", "being shouted at")):
            continue
        lic_low = lic.lower()
        if any(tok in lic_low for tok in ("-nc", "noncommercial", "non-commercial", "-nd", "noderiv")):
            continue
        out.append({
            "source": "wikimedia-commons",
            "license": lic,
            "mediaType": "image",
            "title": p.get("title") or query,
            "url": url,
            "pageUrl": ii.get("descriptionurl") or "",
            "width": w,
            "height": h,
        })
        if len(out) >= limit:
            break
    return out


_LAST_OPENVERSE_TS = 0.0


def search_openverse_photos(query: str, *, limit: int = 4) -> list[dict[str, Any]]:
    """Keyless Openverse commercial-safe real photography (Flickr/Wikimedia CC0/PDM/CC-BY/CC-BY-SA)."""
    global _LAST_OPENVERSE_TS
    wait = 0.8 - (time.monotonic() - _LAST_OPENVERSE_TS)
    if wait > 0:
        time.sleep(wait)
    _LAST_OPENVERSE_TS = time.monotonic()

    params = urllib.parse.urlencode({
        "q": query,
        "license_type": "commercial",
        "page_size": str(max(12, limit * 4)),
    })
    try:
        data = _http_get_json(f"https://api.openverse.org/v1/images/?{params}", timeout=18)
    except Exception:
        return []

    out: list[dict[str, Any]] = []
    for item in (data.get("results") or []):
        url = str(item.get("url") or "")
        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        lic = str(item.get("license") or "").lower()
        if not url or url.lower().endswith(".svg") or "nd" in lic:
            continue
        if w < 800 or h < 450 or (w / max(1, h)) < 1.15:
            continue
        out.append({
            "source": f"openverse-{item.get('source') or 'cc'}",
            "license": f"CC-{lic.upper()}" if lic and not lic.startswith("cc") else (lic.upper() or "CC"),
            "mediaType": "image",
            "title": str(item.get("title") or query),
            "url": url,
            "pageUrl": str(item.get("foreign_landing_url") or url),
            "width": w,
            "height": h,
        })
        if len(out) >= limit:
            break
    return out


def fetch_entity_media(
    query: str,
    *,
    prefer_video: bool = True,
    prefer_source: str | None = None,
    slug: str | None = None,
    seek_sec: float = 0.0,
    max_dur_sec: float = 18.0,
    force: bool = False,
) -> dict[str, Any]:
    """Search & download a verified, commercial-safe, entity-specific video or photo."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(f"{query}|{prefer_video}|{prefer_source or ''}|{seek_sec}".encode("utf-8")).hexdigest()[:10]
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (slug or query))[:36]
    meta_path = CACHE_DIR / f"{safe}_{h}.json"
    if not force and meta_path.exists():
        cached = json.loads(meta_path.read_text(encoding="utf-8"))
        if Path(cached.get("localPath", "")).exists():
            return cached

    candidates: list[dict[str, Any]] = []
    if prefer_video:
        candidates.extend(search_pixabay_videos(query, limit=3))
        candidates.extend(search_pexels_videos(query, limit=3))
        if not candidates:
            candidates.extend(search_nasa_media(query, media_type="video", limit=3))
        if not candidates:
            candidates.extend(search_internet_archive_videos(query, limit=3))
    else:
        if prefer_source == "openverse":
            candidates.extend(search_openverse_photos(query, limit=4))
            candidates.extend(search_wikimedia_entity_photos(query, limit=3))
        else:
            candidates.extend(search_wikimedia_entity_photos(query, limit=3))
            candidates.extend(search_openverse_photos(query, limit=3))
        if not candidates:
            candidates.extend(search_nasa_media(query, media_type="image", limit=3))

    for cand in candidates:
        ext = ".mp4" if cand["mediaType"] == "video" else ".jpg"
        raw_file = CACHE_DIR / f"{safe}_{h}_raw{ext}"
        final_file = CACHE_DIR / f"{safe}_{h}{ext}"
        try:
            _download_file(cand["url"], raw_file)
            if cand["mediaType"] == "video":
                _normalize_video_clip(raw_file, final_file, max_dur_sec=max_dur_sec, seek_sec=seek_sec)
                raw_file.unlink(missing_ok=True)
            else:
                raw_file.replace(final_file)
            probe = probe_media_quality(final_file)
            if not probe.get("ok"):
                final_file.unlink(missing_ok=True)
                continue
            rel = str(final_file.relative_to(ROOT)) if final_file.is_relative_to(ROOT) else str(final_file)
            res = {
                "ok": True,
                "query": query,
                "localPath": str(final_file),
                "relPath": rel,
                "mediaType": cand["mediaType"],
                "source": cand["source"],
                "license": cand["license"],
                "title": cand["title"],
                "pageUrl": cand.get("pageUrl") or cand["url"],
                "probe": probe,
            }
            meta_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            return res
        except Exception:
            raw_file.unlink(missing_ok=True)
            continue

    raise RuntimeError(f"No valid entity media found for query={query!r} (prefer_video={prefer_video})")
