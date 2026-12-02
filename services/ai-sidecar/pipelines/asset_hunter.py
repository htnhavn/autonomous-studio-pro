"""
@file asset_hunter.py
@description Autonomous Multi-Source Real Web & Archival Asset Hunter Pipeline.
Aggregates Wikipedia PageImages (en/vi), Openverse (700M+ CC photos), and
Wikimedia Commons with resolution/aspect-ratio filtering, Pillow validation,
authentic source attribution metadata, and local disk caching.
Zero fake mocks.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

USER_AGENT = "AutonomousStudioPro/3.0 (https://localhost; contact@autonomous-studio.local)"


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"<[^>]+>", "", str(raw)).strip()


def _http_get_json(url: str, timeout: int = 12) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class AutonomousAssetHunter:
    """
    Hunts and downloads REAL, verified web photos & archival imagery matching
    documentary scenes from Wikipedia PageImages, Openverse, and Wikimedia Commons.
    """

    def __init__(self, cache_dir: str = "./cache/assets") -> None:
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Source 1: Wikipedia PageImages (exact entity / person / landmark)
    # ------------------------------------------------------------------
    def _search_wikipedia_entity(self, query: str, lang: str = "en") -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            # First resolve exact Wikipedia page title via opensearch/search
            s_params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "list": "search",
                "srsearch": query,
                "srlimit": 4,
            })
            s_data = _http_get_json(f"https://{lang}.wikipedia.org/w/api.php?{s_params}", timeout=10)
            titles = [item.get("title") for item in (s_data.get("query") or {}).get("search", []) if item.get("title")]
            if not titles:
                return []

            p_params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "prop": "pageimages|info",
                "titles": "|".join(titles[:4]),
                "pithumbsize": 1400,
                "piprop": "thumbnail|original|name",
            })
            p_data = _http_get_json(f"https://{lang}.wikipedia.org/w/api.php?{p_params}", timeout=10)
            pages = (p_data.get("query") or {}).get("pages") or {}
            for page in pages.values():
                thumb = page.get("thumbnail") or {}
                orig = page.get("original") or {}
                url = thumb.get("source") or orig.get("source")
                w = int(thumb.get("width") or orig.get("width") or 0)
                h = int(thumb.get("height") or orig.get("height") or 0)
                if not url or w < 420 or h < 280:
                    continue
                low = url.lower()
                if any(bad in low for bad in (".svg", ".gif", "flag_of_", "logo", "icon", "commons-logo")):
                    continue
                title = str(page.get("title") or query)
                results.append({
                    "url": url,
                    "title": title,
                    "width": w,
                    "height": h,
                    "provider": "wikipedia",
                    "citation": f"Ảnh: Wikipedia · {title}",
                    "license": "Wikimedia / CC",
                    "score": 10.0 + (1.5 if w >= h else 0.0),
                })
        except Exception:
            pass
        return results

    # ------------------------------------------------------------------
    # Source 2: Openverse (700M+ Creative Commons real photos)
    # ------------------------------------------------------------------
    def _search_openverse(self, query: str, prefer_landscape: bool = True, limit: int = 8) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            params: dict[str, Any] = {
                "q": query,
                "page_size": min(20, max(limit * 2, 10)),
                "mature": "false",
            }
            if prefer_landscape:
                params["aspect_ratio"] = "wide"
            url = f"https://api.openverse.org/v1/images/?{urllib.parse.urlencode(params)}"
            data = _http_get_json(url, timeout=12)
            for item in data.get("results") or []:
                img_url = item.get("url") or item.get("thumbnail")
                w = int(item.get("width") or 0)
                h = int(item.get("height") or 0)
                if not img_url:
                    continue
                if w and w < 520:
                    continue
                low = img_url.lower()
                if any(bad in low for bad in (".svg", ".gif", ".tif")):
                    continue
                creator = (item.get("creator") or "").strip()
                source = (item.get("source") or "Openverse").strip()
                title = (item.get("title") or query).strip()
                cite = f"Ảnh: {creator} / {source}" if creator else f"Ảnh: {source} (CC)"
                ratio_bonus = 1.8 if (w >= h and prefer_landscape) else 0.5
                res_bonus = min(2.0, (w / 1000.0)) if w else 0.5
                results.append({
                    "url": img_url,
                    "fallbackUrl": item.get("thumbnail"),
                    "title": title,
                    "width": w,
                    "height": h,
                    "provider": f"openverse:{source}",
                    "citation": cite[:72],
                    "license": str(item.get("license") or "CC").upper(),
                    "score": 8.5 + ratio_bonus + res_bonus,
                })
        except Exception:
            pass
        return results

    # ------------------------------------------------------------------
    # Source 3: Wikimedia Commons (archival photos, science, landmarks)
    # ------------------------------------------------------------------
    def _search_wikimedia_commons(self, query: str, prefer_landscape: bool = True, limit: int = 8) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrnamespace": 6,
                "gsrlimit": min(20, max(limit * 2, 12)),
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "iiurlwidth": 1400,
            })
            data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=12)
            pages = (data.get("query") or {}).get("pages") or {}
            for page in pages.values():
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = (info.get("mime") or "").lower()
                if mime not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                w = int(info.get("thumbwidth") or info.get("width") or 0)
                h = int(info.get("thumbheight") or info.get("height") or 0)
                if w < 480 or h < 300:
                    continue
                img_url = info.get("thumburl") or info.get("url")
                if not img_url:
                    continue
                title = str(page.get("title") or "").removeprefix("File:").strip()
                low_t = title.lower()
                if any(bad in low_t for bad in ("logo", "flag of", "coat of arms", "signature", "icon")):
                    continue
                ext = info.get("extmetadata") or {}
                artist = _strip_html((ext.get("Artist") or {}).get("value"))
                lic = _strip_html((ext.get("LicenseShortName") or {}).get("value")) or "CC"
                cite = f"Ảnh: Wikimedia Commons ({artist[:34]})" if artist else "Ảnh: Wikimedia Commons"
                ratio_bonus = 1.8 if (w >= h and prefer_landscape) else 0.4
                results.append({
                    "url": img_url,
                    "title": title or query,
                    "width": w,
                    "height": h,
                    "provider": "wikimedia-commons",
                    "citation": cite[:72],
                    "license": lic,
                    "score": 8.8 + ratio_bonus + min(1.5, w / 1200.0),
                })
        except Exception:
            pass
        return results

    def search_candidates_sync(
        self,
        query: str,
        entity: str | None = None,
        prefer_landscape: bool = True,
        limit: int = 8,
    ) -> List[Dict[str, Any]]:
        """Aggregate and rank real web image candidates across Wikipedia, Openverse, and Wikimedia."""
        all_items: List[Dict[str, Any]] = []
        if entity:
            all_items.extend(self._search_wikipedia_entity(entity, lang="en"))
        all_items.extend(self._search_wikimedia_commons(query, prefer_landscape=prefer_landscape, limit=limit))
        all_items.extend(self._search_openverse(query, prefer_landscape=prefer_landscape, limit=limit))
        if not entity and len(all_items) < 3:
            all_items.extend(self._search_wikipedia_entity(query, lang="en"))

        # Deduplicate by URL and sort by relevance/resolution score
        seen: set[str] = set()
        ranked: List[Dict[str, Any]] = []
        for it in sorted(all_items, key=lambda x: float(x.get("score", 0.0)), reverse=True):
            u = it.get("url") or ""
            if u and u not in seen:
                seen.add(u)
                ranked.append(it)
        return ranked[:limit]

    def _download_and_verify_image(self, url: str, target_file: Path, min_width: int = 420) -> tuple[int, int, int]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"})
        with urllib.request.urlopen(req, timeout=16) as resp:
            ctype = (resp.headers.get("content-type") or "").lower()
            if "text/html" in ctype or "application/json" in ctype:
                raise ValueError(f"Non-image content-type: {ctype}")
            data = resp.read()
        if len(data) < 4096:
            raise ValueError(f"Image too small ({len(data)} bytes)")
        im = Image.open(io.BytesIO(data))
        im.load()
        w, h = im.size
        if w < min_width or h < 240:
            raise ValueError(f"Resolution too low: {w}x{h}")
        # Save normalized clean RGB JPEG to disk
        rgb = im.convert("RGB")
        if max(w, h) > 1920:
            rgb.thumbnail((1920, 1920), Image.LANCZOS)
            w, h = rgb.size
        rgb.save(target_file, format="JPEG", quality=90)
        return target_file.stat().st_size, w, h

    def hunt_web_image_sync(
        self,
        query: str,
        entity: str | None = None,
        prefer_landscape: bool = True,
        pick_index: int = 0,
    ) -> Dict[str, Any]:
        """Search real web sources, download, Pillow-verify, and cache with citation metadata."""
        key = hashlib.sha256(
            json.dumps({"q": query, "e": entity or "", "l": prefer_landscape, "i": pick_index}, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", (entity or query)).strip("_").lower()[:36] or "web"
        target_file = self.cache_dir / f"web_{slug}_{key}.jpg"
        meta_file = target_file.with_suffix(".meta.json")

        if target_file.exists() and target_file.stat().st_size > 4096 and meta_file.exists():
            try:
                cached = json.loads(meta_file.read_text(encoding="utf-8"))
                cached["localFilePath"] = str(target_file)
                cached["cached"] = True
                return cached
            except Exception:
                pass

        candidates = self.search_candidates_sync(query, entity=entity, prefer_landscape=prefer_landscape, limit=10)
        if not candidates:
            raise RuntimeError(f"No real web images found for query='{query}' entity='{entity}'")

        # Rotate candidates if pick_index > 0 so multiple scenes with similar queries get distinct photos
        ordered = candidates[pick_index % len(candidates):] + candidates[:pick_index % len(candidates)]
        last_err = "unknown"
        for cand in ordered:
            for try_url in [cand.get("url"), cand.get("fallbackUrl")]:
                if not try_url:
                    continue
                try:
                    size_bytes, w, h = self._download_and_verify_image(str(try_url), target_file)
                    record = {
                        "id": f"web_{key}",
                        "name": cand.get("title") or query,
                        "kind": "image",
                        "localFilePath": str(target_file),
                        "sizeBytes": size_bytes,
                        "width": w,
                        "height": h,
                        "citation": cand.get("citation") or "Ảnh: Nguồn tư liệu mở",
                        "aestheticScore": round(min(9.9, float(cand.get("score", 9.0))), 2),
                        "origin": {
                            "provider": cand.get("provider", "web"),
                            "sourceUrl": str(try_url),
                            "searchQuery": query,
                            "license": cand.get("license", "CC"),
                        },
                        "cached": False,
                    }
                    meta_file.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
                    return record
                except Exception as exc:
                    last_err = str(exc)
                    target_file.unlink(missing_ok=True)
                    continue

        raise RuntimeError(f"Failed to download valid image for '{query}': {last_err}")

    # Backward-compatible async wrappers used by existing scripts/sidecar routes
    async def search_free_stock_media(
        self,
        query: str,
        media_type: str = "image",
        min_aesthetic_score: float = 7.5,
        entity: str | None = None,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(self.hunt_web_image_sync, query, entity, True, 0)

    async def download_real_asset(
        self,
        source_url: str,
        asset_name: str,
        media_type: str = "image",
    ) -> Dict[str, Any]:
        safe = re.sub(r"[^\w\-_.]", "_", asset_name)
        if not safe.endswith(".jpg"):
            safe += ".jpg"
        target = self.cache_dir / safe
        size_bytes, w, h = await asyncio.to_thread(self._download_and_verify_image, source_url, target)
        return {
            "id": f"asset_{abs(hash(source_url)) % 1000000}",
            "name": asset_name,
            "kind": media_type,
            "localFilePath": str(target),
            "sizeBytes": size_bytes,
            "width": w,
            "height": h,
            "origin": {"provider": "direct-url", "sourceUrl": source_url},
        }
