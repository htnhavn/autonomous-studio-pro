"""
@file asset_hunter.py
@description Autonomous Multi-Source Real Web Photo & Video B-Roll Hunter Pipeline.
Aggregates Wikipedia PageImages (en/vi), Openverse (700M+ CC photos), Wikimedia
Commons (photos + CC video clips), and optional Pexels/Pixabay video APIs with
semantic lexical relevance ranking, noise/sign/plaque filtering, Pillow/FFmpeg
verification, authentic source attribution metadata, and local disk caching.
Zero topic hardcoding. Zero fake mocks.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image

USER_AGENT = "AutonomousStudioPro/3.5 (https://localhost; contact@autonomous-studio.local)"

# Generic English stopwords excluded from semantic query overlap scoring
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
    "photo", "image", "picture", "scene", "view", "shot", "high", "resolution",
    "modern", "editorial", "documentary", "dramatic", "cinematic",
})

# Visual noise tokens penalized unless explicitly requested by the query
_NOISE_TOKENS = frozenset({
    "plaque", "sign", "signboard", "inscription", "text", "poster", "flyer",
    "logo", "icon", "flag", "coat", "arms", "emblem", "seal", "signature",
    "screenshot", "diagram", "chart", "graph", "map", "clipart", "vector",
    "banner", "stamp", "certificate", "book", "cover", "page", "manuscript",
})


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", " ", str(raw))).strip()


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    tokens = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    return tokens - _STOPWORDS


def _http_get_json(url: str, timeout: int = 12, extra_headers: dict[str, str] | None = None) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _find_ffmpeg() -> str | None:
    env = os.environ.get("FFMPEG_BIN")
    if env and Path(env).exists():
        return env
    w = shutil.which("ffmpeg")
    if w:
        return w
    for cand in (
        Path.home() / ".local" / "bin" / "ffmpeg",
        Path.home() / ".local" / "bin" / "ffmpeg.exe",
    ):
        if cand.exists():
            return str(cand)
    return None


def score_candidate_relevance(
    query: str,
    title: str,
    description: str = "",
    *,
    entity: str | None = None,
    width: int = 0,
    height: int = 0,
    prefer_landscape: bool = True,
    provider: str = "web",
) -> float:
    """Topic-agnostic semantic + visual-quality relevance scorer for documentary candidates."""
    q_tokens = _tokenize(query)
    e_tokens = _tokenize(entity.replace("_", " ")) if entity else set()
    target_tokens = q_tokens | e_tokens

    t_tokens = _tokenize(title)
    d_tokens = _tokenize(description)
    all_cand_tokens = t_tokens | d_tokens

    if not target_tokens:
        overlap_score = 2.0
    else:
        exact_title = len(target_tokens & t_tokens)
        exact_desc = len(target_tokens & d_tokens)
        # Prefix/stem partial matches (e.g. "semiconductor" vs "semiconductors")
        stem_hits = 0
        for qt in target_tokens:
            if len(qt) >= 4 and qt not in all_cand_tokens:
                if any(ct.startswith(qt[:4]) or qt.startswith(ct[:4]) for ct in all_cand_tokens if len(ct) >= 4):
                    stem_hits += 1
        title_ratio = exact_title / max(1, len(target_tokens))
        desc_ratio = exact_desc / max(1, len(target_tokens))
        overlap_score = title_ratio * 9.0 + desc_ratio * 3.5 + min(2.5, stem_hits * 0.9)

        # Strong bonus when explicit entity title matches closely
        if e_tokens and len(e_tokens & t_tokens) >= max(1, len(e_tokens) // 2):
            overlap_score += 4.0

    # Penalize documentary noise (plaques, signs, diagrams, logos) unless asked for
    unwanted_noise = (_NOISE_TOKENS - target_tokens) & all_cand_tokens
    noise_penalty = len(unwanted_noise) * 3.2

    # Orientation & resolution quality score
    aspect_score = 0.0
    if width > 0 and height > 0:
        ratio = width / float(height)
        if prefer_landscape:
            if 1.25 <= ratio <= 2.15:
                aspect_score = 2.4
            elif ratio >= 1.0:
                aspect_score = 1.0
            else:
                aspect_score = -2.2  # Portrait image in wide documentary frame
        else:
            aspect_score = 1.0
        res_score = min(1.8, width / 1100.0)
    else:
        res_score = 0.4

    # Modest provider trust bonus (never overrides semantic mismatch!)
    prov_bonus = 0.8 if (provider == "wikipedia" and entity) else (0.5 if provider.startswith("openverse") else 0.4)

    return round(overlap_score + aspect_score + res_score + prov_bonus - noise_penalty, 3)


class AutonomousAssetHunter:
    """
    Hunts and downloads REAL, verified web photos & video B-roll matching
    documentary scenes from Wikipedia PageImages, Openverse, Wikimedia Commons,
    and optional Pexels/Pixabay video APIs.
    """

    def __init__(self, cache_dir: str = "./cache/assets") -> None:
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.video_cache_dir = self.cache_dir.parent / "videos"
        self.video_cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Source 1: Wikipedia PageImages (exact entity / person / landmark)
    # ------------------------------------------------------------------
    def _search_wikipedia_entity(
        self,
        query: str,
        entity: str | None = None,
        lang: str = "en",
        prefer_landscape: bool = True,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        search_term = (entity or query).replace("_", " ").strip()
        if not search_term:
            return results
        try:
            s_params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "list": "search",
                "srsearch": search_term,
                "srlimit": 5,
            })
            s_data = _http_get_json(f"https://{lang}.wikipedia.org/w/api.php?{s_params}", timeout=10)
            titles = [item.get("title") for item in (s_data.get("query") or {}).get("search", []) if item.get("title")]
            if not titles:
                return []

            p_params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "prop": "pageimages|description",
                "titles": "|".join(titles[:5]),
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
                if any(bad in low for bad in (".svg", ".gif", "flag_of_", "logo", "icon", "commons-logo", "map_of_")):
                    continue
                title = str(page.get("title") or search_term)
                desc = str(page.get("description") or "")
                img_name = str(page.get("pageimage") or "")
                score = score_candidate_relevance(
                    query,
                    f"{title} {img_name}",
                    desc,
                    entity=entity,
                    width=w,
                    height=h,
                    prefer_landscape=prefer_landscape,
                    provider="wikipedia",
                )
                results.append({
                    "url": url,
                    "title": title,
                    "description": desc,
                    "width": w,
                    "height": h,
                    "provider": "wikipedia",
                    "citation": f"Ảnh: Wikipedia · {title}",
                    "license": "Wikimedia / CC",
                    "score": score,
                })
        except Exception:
            pass
        return results

    # ------------------------------------------------------------------
    # Source 2: Openverse (700M+ Creative Commons real photos)
    # ------------------------------------------------------------------
    def _search_openverse(
        self,
        query: str,
        entity: str | None = None,
        prefer_landscape: bool = True,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            params: dict[str, Any] = {
                "q": query,
                "page_size": min(20, max(limit * 2, 12)),
                "mature": "false",
                "category": "photograph",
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
                title = (item.get("title") or "").strip()
                tags = " ".join(str(t.get("name", "")) for t in (item.get("tags") or []) if isinstance(t, dict))
                cite = f"Ảnh: {creator} / {source}" if creator else f"Ảnh: {source} (CC)"
                score = score_candidate_relevance(
                    query,
                    title or query,
                    tags,
                    entity=entity,
                    width=w,
                    height=h,
                    prefer_landscape=prefer_landscape,
                    provider=f"openverse:{source}",
                )
                results.append({
                    "url": img_url,
                    "fallbackUrl": item.get("thumbnail"),
                    "title": title or query,
                    "description": tags[:160],
                    "width": w,
                    "height": h,
                    "provider": f"openverse:{source}",
                    "citation": cite[:72],
                    "license": str(item.get("license") or "CC").upper(),
                    "score": score,
                })
        except Exception:
            pass
        return results

    # ------------------------------------------------------------------
    # Source 3: Wikimedia Commons (archival photos, science, landmarks)
    # ------------------------------------------------------------------
    def _search_wikimedia_commons(
        self,
        query: str,
        entity: str | None = None,
        prefer_landscape: bool = True,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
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
                ext = info.get("extmetadata") or {}
                desc = _strip_html((ext.get("ImageDescription") or {}).get("value"))
                artist = _strip_html((ext.get("Artist") or {}).get("value"))
                lic = _strip_html((ext.get("LicenseShortName") or {}).get("value")) or "CC"
                cite = f"Ảnh: Wikimedia Commons ({artist[:34]})" if artist else "Ảnh: Wikimedia Commons"
                score = score_candidate_relevance(
                    query,
                    title,
                    desc[:220],
                    entity=entity,
                    width=w,
                    height=h,
                    prefer_landscape=prefer_landscape,
                    provider="wikimedia-commons",
                )
                results.append({
                    "url": img_url,
                    "title": title or query,
                    "description": desc[:160],
                    "width": w,
                    "height": h,
                    "provider": "wikimedia-commons",
                    "citation": cite[:72],
                    "license": lic,
                    "score": score,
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
        """Aggregate and semantically rank real web image candidates."""
        all_items: List[Dict[str, Any]] = []
        if entity:
            all_items.extend(self._search_wikipedia_entity(query, entity=entity, lang="en", prefer_landscape=prefer_landscape))
        all_items.extend(self._search_openverse(query, entity=entity, prefer_landscape=prefer_landscape, limit=limit))
        all_items.extend(self._search_wikimedia_commons(query, entity=entity, prefer_landscape=prefer_landscape, limit=limit))
        if not entity and len(all_items) < 4:
            all_items.extend(self._search_wikipedia_entity(query, entity=None, lang="en", prefer_landscape=prefer_landscape))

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
        rgb = im.convert("RGB")
        if max(w, h) > 1920:
            rgb.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            w, h = rgb.size
        rgb.save(target_file, format="JPEG", quality=91)
        return target_file.stat().st_size, w, h

    def hunt_web_image_sync(
        self,
        query: str,
        entity: str | None = None,
        prefer_landscape: bool = True,
        pick_index: int = 0,
        min_relevance: float = 2.0,
    ) -> Dict[str, Any]:
        """Search real web sources, semantically rank, download, Pillow-verify, and cache."""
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

        # Reject weak/irrelevant top matches so caller can cleanly switch to AI illustration
        viable = [c for c in candidates if float(c.get("score", 0.0)) >= min_relevance]
        if not viable:
            raise RuntimeError(
                f"Low semantic relevance (best={candidates[0].get('score')}) for query='{query}' entity='{entity}'"
            )

        ordered = viable[pick_index % len(viable):] + viable[:pick_index % len(viable)]
        alt_summary = [
            {"pickIndex": idx, "title": c.get("title", "")[:72], "provider": c.get("provider"), "score": c.get("score")}
            for idx, c in enumerate(viable[:3])
        ]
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
                        "relevanceScore": float(cand.get("score", 0.0)),
                        "aestheticScore": round(min(9.9, max(5.0, float(cand.get("score", 7.0)))), 2),
                        "alternateCandidates": alt_summary,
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

    # ------------------------------------------------------------------
    # Source 4: Real Video B-Roll Hunting (Pexels -> Pixabay -> Wikimedia)
    # ------------------------------------------------------------------
    def _search_pexels_videos(self, query: str, limit: int = 6) -> List[Dict[str, Any]]:
        api_key = os.environ.get("PEXELS_API_KEY", "").strip()
        if not api_key:
            return []
        out: List[Dict[str, Any]] = []
        try:
            params = urllib.parse.urlencode({"query": query, "orientation": "landscape", "per_page": limit})
            data = _http_get_json(
                f"https://api.pexels.com/videos/search?{params}",
                timeout=12,
                extra_headers={"Authorization": api_key},
            )
            for item in data.get("videos") or []:
                files = [
                    vf for vf in (item.get("video_files") or [])
                    if str(vf.get("file_type", "")).startswith("video/mp4") and int(vf.get("width") or 0) >= 640
                ]
                files.sort(key=lambda vf: abs(int(vf.get("width") or 0) - 1280))
                if not files:
                    continue
                pick = files[0]
                author = str((item.get("user") or {}).get("name") or "Pexels")
                url = str(pick.get("link") or "")
                if not url:
                    continue
                out.append({
                    "url": url,
                    "title": str(item.get("url") or query).split("/")[-2].replace("-", " "),
                    "width": int(pick.get("width") or 1280),
                    "height": int(pick.get("height") or 720),
                    "duration": float(item.get("duration") or 5.0),
                    "provider": "pexels-video",
                    "citation": f"Video: {author} / Pexels",
                    "license": "Pexels License",
                    "score": 10.5,
                })
        except Exception:
            pass
        return out

    def _search_pixabay_videos(self, query: str, limit: int = 6) -> List[Dict[str, Any]]:
        api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
        if not api_key:
            return []
        out: List[Dict[str, Any]] = []
        try:
            params = urllib.parse.urlencode({"key": api_key, "q": query, "per_page": limit})
            data = _http_get_json(f"https://pixabay.com/api/videos/?{params}", timeout=12)
            for item in data.get("hits") or []:
                vids = item.get("videos") or {}
                pick = vids.get("medium") or vids.get("large") or vids.get("small") or {}
                url = str(pick.get("url") or "")
                if not url:
                    continue
                user = str(item.get("user") or "Pixabay")
                tags = str(item.get("tags") or query)
                out.append({
                    "url": url,
                    "title": tags,
                    "width": int(pick.get("width") or 1280),
                    "height": int(pick.get("height") or 720),
                    "duration": float(item.get("duration") or 5.0),
                    "provider": "pixabay-video",
                    "citation": f"Video: {user} / Pixabay",
                    "license": "Pixabay License",
                    "score": score_candidate_relevance(query, tags, provider="pixabay-video", width=1280, height=720) + 3.0,
                })
        except Exception:
            pass
        return out

    def _search_wikimedia_videos(self, query: str, limit: int = 8) -> List[Dict[str, Any]]:
        """Free, zero-API-key CC documentary video clips from Wikimedia Commons."""
        out: List[Dict[str, Any]] = []
        try:
            params = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": f"{query} filetype:video",
                "gsrnamespace": 6,
                "gsrlimit": min(16, max(limit * 2, 10)),
                "prop": "videoinfo",
                "viprop": "url|mime|size|extmetadata",
            })
            data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=12)
            pages = (data.get("query") or {}).get("pages") or {}
            for page in pages.values():
                infos = page.get("videoinfo") or []
                if not infos:
                    continue
                info = infos[0]
                size_bytes = int(info.get("size") or 0)
                # Avoid gigantic multi-hundred-MB raw files during autonomous hunting
                if size_bytes <= 10_000 or size_bytes > 45_000_000:
                    continue
                w = int(info.get("width") or 0)
                h = int(info.get("height") or 0)
                if w < 480 or h < 270:
                    continue
                url = str(info.get("url") or "")
                if not url:
                    continue
                title = str(page.get("title") or "").removeprefix("File:").strip()
                ext = info.get("extmetadata") or {}
                desc = _strip_html((ext.get("ImageDescription") or {}).get("value"))
                artist = _strip_html((ext.get("Artist") or {}).get("value"))
                cite = f"Video: Wikimedia Commons ({artist[:30]})" if artist else "Video: Wikimedia Commons"
                score = score_candidate_relevance(
                    query, title, desc[:200], width=w, height=h, prefer_landscape=True, provider="wikimedia-video"
                )
                out.append({
                    "url": url,
                    "title": title or query,
                    "width": w,
                    "height": h,
                    "duration": float(info.get("duration") or 6.0),
                    "provider": "wikimedia-video",
                    "citation": cite[:72],
                    "license": "Wikimedia / CC",
                    "score": score,
                })
        except Exception:
            pass
        return out

    def _download_and_normalize_video(self, url: str, target_mp4: Path, max_sec: float = 12.0) -> tuple[int, int, int]:
        """Download a video clip and transcode/trim cleanly to 720p H.264 MP4 via FFmpeg."""
        ffmpeg = _find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("FFmpeg required to normalize video B-roll")
        raw_tmp = target_mp4.with_suffix(".raw.tmp")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                ctype = (resp.headers.get("content-type") or "").lower()
                if "text/html" in ctype or "application/json" in ctype:
                    raise ValueError(f"Non-video content-type: {ctype}")
                data = resp.read(45_000_000)
            if len(data) < 16_000:
                raise ValueError(f"Video payload too small ({len(data)} bytes)")
            raw_tmp.write_bytes(data)
            subprocess.run(
                [
                    ffmpeg, "-y", "-v", "error",
                    "-i", str(raw_tmp),
                    "-t", f"{max_sec:.1f}",
                    "-an",
                    "-vf", "scale='min(1280,iw)':-2:flags=lanczos",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(target_mp4),
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60,
            )
            if not target_mp4.exists() or target_mp4.stat().st_size < 12_000:
                raise ValueError("Normalized MP4 is empty")
            return target_mp4.stat().st_size, 1280, 720
        finally:
            raw_tmp.unlink(missing_ok=True)

    def hunt_web_video_sync(
        self,
        query: str,
        pick_index: int = 0,
        min_relevance: float = 3.0,
    ) -> Dict[str, Any]:
        """Hunt real B-roll video (Pexels -> Pixabay -> Wikimedia Commons) and cache normalized MP4."""
        key = hashlib.sha256(json.dumps({"vq": query, "i": pick_index}, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", query).strip("_").lower()[:34] or "video"
        target_mp4 = self.video_cache_dir / f"vid_{slug}_{key}.mp4"
        meta_file = target_mp4.with_suffix(".meta.json")

        if target_mp4.exists() and target_mp4.stat().st_size > 12_000 and meta_file.exists():
            try:
                cached = json.loads(meta_file.read_text(encoding="utf-8"))
                cached["localFilePath"] = str(target_mp4)
                cached["cached"] = True
                return cached
            except Exception:
                pass

        cands: List[Dict[str, Any]] = []
        cands.extend(self._search_pexels_videos(query))
        cands.extend(self._search_pixabay_videos(query))
        cands.extend(self._search_wikimedia_videos(query))
        cands.sort(key=lambda x: float(x.get("score", 0.0)), reverse=True)
        viable = [c for c in cands if float(c.get("score", 0.0)) >= min_relevance]
        if not viable:
            raise RuntimeError(f"No matching real video B-roll found for query='{query}'")

        ordered = viable[pick_index % len(viable):] + viable[:pick_index % len(viable)]
        last_err = "unknown"
        for cand in ordered[:4]:
            try:
                size_bytes, w, h = self._download_and_normalize_video(str(cand["url"]), target_mp4)
                record = {
                    "id": f"vid_{key}",
                    "name": cand.get("title") or query,
                    "kind": "video",
                    "localFilePath": str(target_mp4),
                    "sizeBytes": size_bytes,
                    "width": w,
                    "height": h,
                    "citation": cand.get("citation") or "Video: Nguồn tư liệu mở",
                    "relevanceScore": float(cand.get("score", 0.0)),
                    "origin": {
                        "provider": cand.get("provider", "web-video"),
                        "sourceUrl": str(cand["url"]),
                        "searchQuery": query,
                        "license": cand.get("license", "CC"),
                    },
                    "cached": False,
                }
                meta_file.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
                return record
            except Exception as exc:
                last_err = str(exc)
                target_mp4.unlink(missing_ok=True)
                continue

        raise RuntimeError(f"Failed to download video B-roll for '{query}': {last_err}")

    # Backward-compatible async wrappers used by existing scripts/sidecar routes
    async def search_free_stock_media(
        self,
        query: str,
        media_type: str = "image",
        min_aesthetic_score: float = 7.5,
        entity: str | None = None,
    ) -> Dict[str, Any]:
        if media_type == "video":
            return await asyncio.to_thread(self.hunt_web_video_sync, query, 0)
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
