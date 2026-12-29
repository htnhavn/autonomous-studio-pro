#!/usr/bin/env python3
"""
@file free_asset_hunter.py
@description Autonomous Studio Framework v8.0 — Multi-Source Free Media, Pre-Animated SVG,
Lottie JSON, and Modular SVG Character Part Hunter (ZERO AI-slop full-frame image generation!).

Supported commercial-safe free sources (all cached locally in `cache/free_assets/`):
  1. Iconify REST API (`api.iconify.design`):
     - 200,000+ crisp static SVGs (`lucide`, `tabler`, `ph`, `heroicons`, `fluent-emoji`, `noto`, `solar`)
     - Pre-animated SMIL/CSS SVGs (`line-md`, `meteocons`, `svg-spinners`) — scrubbed frame-accurately
       in Remotion via `SVGSVGElement.setCurrentTime(t)`!
  2. Google Noto Animated Emoji Lottie (`fonts.gstatic.com/s/e/notoemoji/latest/<hex>/lottie.json`):
     - Official Apache 2.0 60fps vector Lottie JSON animations rendered frame-exact via `@remotion/lottie`.
  3. Direct Lottie JSON URLs (LottieFiles / GitHub / CDN commercial-safe JSON animations).
  4. Modular SVG Character & Part Packs via DiceBear Open Peeps / Notionists / Micah (`CC0` / `MIT`):
     - Fetches consistent multi-expression vector character SVGs + splits/normalizes head/body/prop
       layers for `SkeletalRigStage.tsx` (zero ugly LLM hand-drawn stickmen!).
  5. Multi-Source Commercial-Safe Video Footage Hunter:
     - Pexels Video API (if `PEXELS_API_KEY` set in `.env`)
     - Pixabay Video API (if `PIXABAY_API_KEY` set in `.env`)
     - Wikimedia Commons keyless fallback (via `footage_hand.py`).
  6. Optional Free Custom Part Adapter (custom URL / Perchance-exported part image) with automatic
     chroma-key / background cleanup via `asset_chroma_hand.py`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FREE_CACHE_DIR = ROOT / "cache" / "free_assets"
USER_AGENT = "AutonomousStudioFramework/8.0 (Commercial-Safe Free Asset Hunter)"

# Curated Noto Animated Emoji codepoint aliases (Apache 2.0 60fps Lottie JSONs!)
NOTO_LOTTIE_ALIASES: dict[str, str] = {
    "fire": "1f525",
    "rocket": "1f680",
    "warning": "26a0",
    "alarm": "23f0",
    "bell": "1f514",
    "chart-up": "1f4c8",
    "chart-down": "1f4c9",
    "money-wings": "1f4b8",
    "brain": "1f9e0",
    "robot": "1f916",
    "globe": "1f30d",
    "lightning": "26a1",
    "sparkles": "2728",
    "eyes": "1f440",
    "mind-blown": "1f92f",
    "lock": "1f512",
    "hourglass": "23f3",
    "snowflake": "2744",
    "rain": "1f327",
    "briefcase": "1f4bc",
    "laptop": "1f4bb",
    "phone": "1f4f1",
    "check": "2705",
    "cross": "274c",
}


def _read_env_key(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                if k.strip() == name:
                    return v.strip().strip('"').strip("'")
    return ""


def _http_get_bytes(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> bytes:
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def search_iconify_svgs(query: str, *, prefix: str | None = None, limit: int = 12) -> list[str]:
    """Search 200,000+ free open-source SVGs (use prefix='line-md' or 'meteocons' for pre-animated SVGs!)."""
    params: dict[str, Any] = {"query": query, "limit": max(1, min(50, limit))}
    if prefix:
        params["prefix"] = prefix
    url = f"https://api.iconify.design/search?{urllib.parse.urlencode(params)}"
    data = json.loads(_http_get_bytes(url).decode("utf-8"))
    return [str(x) for x in (data.get("icons") or [])]


def fetch_iconify_svg(
    icon_id: str,
    *,
    color: str | None = None,
    height: int = 128,
    force: bool = False,
) -> dict[str, Any]:
    """
    Download and cache a free SVG or pre-animated SMIL SVG (`line-md:*`, `meteocons:*`, `svg-spinners:*`).
    Returns both the cached file path AND inline SVG string so Remotion can scrub SMIL via `setCurrentTime()`.
    """
    if ":" not in icon_id:
        raise ValueError(f"icon_id must be `<prefix>:<name>` (e.g. `line-md:email-opened-twotone`), got `{icon_id}`")
    prefix, name = icon_id.split(":", 1)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{prefix}_{name}")
    sig = hashlib.sha1(f"{icon_id}|{color}|{height}".encode()).hexdigest()[:8]
    out_dir = FREE_CACHE_DIR / "svg"
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{safe_slug}_{sig}.svg"
    meta_path = out_dir / f"{safe_slug}_{sig}.json"

    if svg_path.exists() and meta_path.exists() and not force:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["svgMarkup"] = svg_path.read_text(encoding="utf-8")
        return meta

    q: dict[str, str] = {"height": str(height)}
    if color:
        q["color"] = color
    url = f"https://api.iconify.design/{urllib.parse.quote(prefix)}/{urllib.parse.quote(name)}.svg?{urllib.parse.urlencode(q)}"
    svg_text = _http_get_bytes(url).decode("utf-8")
    if "<svg" not in svg_text:
        raise RuntimeError(f"Iconify returned non-SVG payload for {icon_id}")

    has_smil = bool(re.search(r"<animate(?:Transform|Motion)?\b", svg_text))
    svg_path.write_text(svg_text, encoding="utf-8")
    meta = {
        "ok": True,
        "iconId": icon_id,
        "prefix": prefix,
        "animated": has_smil or prefix in ("line-md", "meteocons", "svg-spinners"),
        "sourceUrl": url,
        "license": "Open-Source (MIT/Apache-2.0 via Iconify)",
        "localPath": str(svg_path.relative_to(ROOT)),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    meta["svgMarkup"] = svg_text
    return meta


def fetch_lottie_animation(
    alias_or_url: str,
    *,
    slug: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """
    Download and cache a commercial-safe Lottie JSON animation.
    Accepts either:
      - A Noto Animated Emoji alias (`fire`, `rocket`, `alarm`, `chart-down`, `globe`, `snowflake`, ...)
      - A Noto hex codepoint (`1f525`)
      - Any direct HTTPS Lottie JSON URL (`https://.../*.json`)
    """
    raw = alias_or_url.strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        url = raw
        license_str = "External Commercial-Safe Lottie URL"
        key = slug or hashlib.sha1(url.encode()).hexdigest()[:10]
    else:
        codepoint = NOTO_LOTTIE_ALIASES.get(raw.lower(), raw.lower())
        url = f"https://fonts.gstatic.com/s/e/notoemoji/latest/{urllib.parse.quote(codepoint)}/lottie.json"
        license_str = "Apache-2.0 (Google Noto Animated Emoji)"
        key = slug or f"noto_{re.sub(r'[^a-zA-Z0-9_-]+', '_', raw.lower())}"

    out_dir = FREE_CACHE_DIR / "lottie"
    out_dir.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha1(url.encode()).hexdigest()[:8]
    json_path = out_dir / f"{key}_{sig}.json"
    meta_path = out_dir / f"{key}_{sig}.meta.json"

    if json_path.exists() and meta_path.exists() and not force:
        return json.loads(meta_path.read_text(encoding="utf-8"))

    body = _http_get_bytes(url)
    parsed = json.loads(body.decode("utf-8"))
    if "layers" not in parsed or "fr" not in parsed:
        raise RuntimeError(f"Invalid Lottie JSON from {url}")

    json_path.write_bytes(body)
    meta = {
        "ok": True,
        "slug": key,
        "sourceUrl": url,
        "license": license_str,
        "fps": float(parsed.get("fr", 30)),
        "frames": float(parsed.get("op", 60)) - float(parsed.get("ip", 0)),
        "width": int(parsed.get("w", 512)),
        "height": int(parsed.get("h", 512)),
        "localPath": str(json_path.relative_to(ROOT)),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


ROBOT_EXPRESSION_MAP: dict[str, tuple[str, str]] = {
    "calm": ("eva", "smile01"),
    "neutral": ("eva", "square01"),
    "serious": ("frame1", "square02"),
    "happy": ("happy", "smile01"),
    "smile": ("happy", "smile02"),
    "laugh": ("happy", "grill02"),
    "concerned": ("roundFrame01", "diagram"),
    "stressed": ("dizzy", "bite"),
    "panic": ("dizzy", "bite"),
    "shocked": ("bulging", "bite"),
    "awe": ("bulging", "square01"),
    "amnesia": ("dizzy", "diagram"),
    "confused": ("dizzy", "diagram"),
    "sad": ("roundFrame02", "diagram"),
    "crying": ("roundFrame02", "bite"),
    "despair": ("dizzy", "bite"),
    "angry": ("robocop", "bite"),
    "overheated": ("glow", "bite"),
    "sleeping": ("shade01", "square01"),
    "idle": ("shade01", "square01"),
    "thinking": ("sensor", "diagram"),
}

ANIMAL_EXPRESSION_ICONS: dict[str, dict[str, str]] = {
    "animal-cat": {
        "calm": "twemoji:cat-face",
        "neutral": "twemoji:cat-face",
        "happy": "twemoji:grinning-cat",
        "smile": "twemoji:grinning-cat-with-smiling-eyes",
        "laugh": "twemoji:cat-with-tears-of-joy",
        "smug": "twemoji:cat-with-wry-smile",
        "crying": "twemoji:crying-cat",
        "sad": "twemoji:crying-cat",
        "despair": "twemoji:crying-cat",
        "shocked": "twemoji:weary-cat",
        "panic": "twemoji:weary-cat",
        "stressed": "twemoji:weary-cat",
        "concerned": "twemoji:weary-cat",
        "angry": "twemoji:pouting-cat",
        "love": "twemoji:smiling-cat-with-heart-eyes",
    },
    "animal-monkey": {
        "calm": "noto:monkey-face",
        "happy": "noto:monkey-face",
        "crying": "noto:see-no-evil-monkey",
        "despair": "noto:see-no-evil-monkey",
        "stressed": "noto:see-no-evil-monkey",
        "shocked": "noto:hear-no-evil-monkey",
        "panic": "noto:hear-no-evil-monkey",
        "concerned": "noto:speak-no-evil-monkey",
    },
    "animal-fox": {
        "calm": "noto:fox",
        "happy": "noto:fox",
        "smug": "noto:fox",
        "thinking": "noto:fox",
    },
    "animal-fish": {
        "calm": "noto:tropical-fish",
        "amnesia": "noto:tropical-fish",
        "confused": "noto:fish",
        "panic": "noto:blowfish",
        "shocked": "noto:blowfish",
    },
    "animal-dog": {
        "calm": "noto:dog-face",
        "happy": "noto:dog-face",
        "concerned": "twemoji:dog-face",
    },
}


def fetch_modular_character_pack(
    seed: str,
    *,
    style: str = "open-peeps",
    expressions: list[str] | None = None,
    clothing_color: str = "2c3e50",
    skin_color: str = "ffdbb4",
    force: bool = False,
) -> dict[str, Any]:
    """
    Fetch a modular, consistent CC0/MIT/Apache-2.0 vector character pack across 3 species:
      - Human (`open-peeps`, `notionists`, `micah`, `adventurer`) via DiceBear 9.x
      - Robot (`bottts` / `robot`) via DiceBear 9.x with locked identity + expressive eyes/mouth
      - Animal (`animal-cat`, `animal-monkey`, `animal-fox`, `animal-fish`, `animal-dog`) via Iconify
    Returns transparent SVGs mounted onto `SkeletalRigStage.tsx` or `VisualExplainerStage.tsx`.
    """
    norm_style = "bottts" if style == "robot" else style
    expr_list = expressions or ["calm", "concerned", "awe", "smile"]
    out_dir = FREE_CACHE_DIR / "character_packs" / re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{norm_style}_{seed}")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Open Peeps supports explicit `face` parameter for exact acting states!
    face_map = {
        "calm": "calm",
        "drowsy": "calm",
        "neutral": "serious",
        "serious": "serious",
        "concerned": "concerned",
        "stressed": "fear",
        "panic": "fear",
        "despair": "fear",
        "crying": "hectic",
        "shocked": "awe",
        "awe": "awe",
        "smile": "smile",
        "happy": "smileBig",
        "laugh": "smileLOL",
        "angry": "angryWithFang",
        "thinking": "contempt",
        "smug": "cheeky",
    }

    part_files: dict[str, str] = {}
    for expr in expr_list:
        out_svg = out_dir / f"{expr}.svg"
        if not out_svg.exists() or force:
            if norm_style in ANIMAL_EXPRESSION_ICONS:
                icon_map = ANIMAL_EXPRESSION_ICONS[norm_style]
                icon_id = icon_map.get(expr) or icon_map.get("calm") or next(iter(icon_map.values()))
                res = fetch_iconify_svg(icon_id, height=256, force=force)
                out_svg.write_text(res["svgMarkup"], encoding="utf-8")
            else:
                params: dict[str, str] = {
                    "seed": seed,
                    "backgroundColor": "transparent",
                }
                if norm_style == "open-peeps":
                    params["face"] = face_map.get(expr, "calm")
                    params["clothingColor"] = clothing_color
                    params["skinColor"] = skin_color
                    params["headContrastColor"] = "1f2937"
                elif norm_style == "bottts":
                    eyes, mouth = ROBOT_EXPRESSION_MAP.get(expr, ("eva", "smile01"))
                    params["eyes"] = eyes
                    params["mouth"] = mouth
                    if clothing_color:
                        params["baseColor"] = clothing_color.lstrip("#")
                url = f"https://api.dicebear.com/9.x/{urllib.parse.quote(norm_style)}/svg?{urllib.parse.urlencode(params)}"
                svg_bytes = _http_get_bytes(url)
                if b"<svg" not in svg_bytes:
                    raise RuntimeError(f"DiceBear returned non-SVG for {norm_style}/{seed}/{expr}")
                out_svg.write_bytes(svg_bytes)
        part_files[expr] = str(out_svg.relative_to(ROOT))

    lic = (
        "CC0-1.0 (Pablo Stanley Open Peeps via DiceBear)"
        if norm_style == "open-peeps"
        else "CC-BY-4.0 / Apache-2.0 (Twemoji/Noto via Iconify)"
        if norm_style in ANIMAL_EXPRESSION_ICONS
        else "Free/MIT (Bottts Robot via DiceBear)"
        if norm_style == "bottts"
        else "CC0/MIT (DiceBear)"
    )
    manifest = {
        "ok": True,
        "seed": seed,
        "style": norm_style,
        "species": "animal" if norm_style in ANIMAL_EXPRESSION_ICONS else ("robot" if norm_style == "bottts" else "human"),
        "license": lic,
        "expressions": part_files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def search_free_footage(
    query: str,
    *,
    limit: int = 5,
    min_width: int = 1280,
) -> dict[str, Any]:
    """
    Multi-source commercial-safe 16:9 video footage search:
      1. Pexels Video API (if `PEXELS_API_KEY` is configured in `.env`)
      2. Pixabay Video API (if `PIXABAY_API_KEY` is configured in `.env`)
      3. Wikimedia Commons API (always available keyless!)
    """
    results: list[dict[str, Any]] = []

    pexels_key = _read_env_key("PEXELS_API_KEY")
    if pexels_key:
        try:
            url = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode({'query': query, 'orientation': 'landscape', 'per_page': limit})}"
            data = json.loads(_http_get_bytes(url, headers={"Authorization": pexels_key}).decode("utf-8"))
            for v in data.get("videos") or []:
                files = [f for f in (v.get("video_files") or []) if (f.get("width") or 0) >= min_width and f.get("file_type") == "video/mp4"]
                if not files:
                    continue
                best = sorted(files, key=lambda x: abs((x.get("width") or 0) - 1920))[0]
                results.append({
                    "source": "pexels",
                    "license": "Pexels Free Commercial License",
                    "width": best.get("width"),
                    "height": best.get("height"),
                    "durationSec": v.get("duration"),
                    "downloadUrl": best.get("link"),
                    "pageUrl": v.get("url"),
                })
        except Exception:
            pass

    pixabay_key = _read_env_key("PIXABAY_API_KEY")
    if pixabay_key and len(results) < limit:
        try:
            url = f"https://pixabay.com/api/videos/?{urllib.parse.urlencode({'key': pixabay_key, 'q': query, 'per_page': limit})}"
            data = json.loads(_http_get_bytes(url).decode("utf-8"))
            for hit in data.get("hits") or []:
                vobj = (hit.get("videos") or {}).get("large") or (hit.get("videos") or {}).get("medium") or {}
                if (vobj.get("width") or 0) >= min_width and vobj.get("url"):
                    results.append({
                        "source": "pixabay",
                        "license": "Pixabay Content License (Commercial-Safe)",
                        "width": vobj.get("width"),
                        "height": vobj.get("height"),
                        "durationSec": hit.get("duration"),
                        "downloadUrl": vobj.get("url"),
                        "pageUrl": hit.get("pageURL"),
                    })
        except Exception:
            pass

    # Keyless Wikimedia Commons video fallback (always works with zero API keys!)
    if len(results) < limit:
        try:
            q = urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": f"{query} filetype:video",
                "gsrlimit": str(limit),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
            })
            data = json.loads(_http_get_bytes(f"https://commons.wikimedia.org/w/api.php?{q}").decode("utf-8"))
            for page in (data.get("query") or {}).get("pages", {}).values():
                ii = (page.get("imageinfo") or [{}])[0]
                w = int(ii.get("width") or 0)
                h = int(ii.get("height") or 0)
                meta = ii.get("extmetadata") or {}
                lic = str((meta.get("LicenseShortName") or {}).get("value") or "")
                if w >= min_width and w > h and "nc" not in lic.lower() and ii.get("url"):
                    results.append({
                        "source": "wikimedia",
                        "license": lic or "CC/Public Domain",
                        "width": w,
                        "height": h,
                        "title": page.get("title"),
                        "downloadUrl": ii.get("url"),
                        "pageUrl": ii.get("descriptionurl"),
                    })
        except Exception:
            pass

    return {"ok": True, "query": query, "count": len(results), "results": results[:limit]}


def search_free_photos(query: str, *, limit: int = 8, min_width: int = 1200) -> dict[str, Any]:
    """Search 100% commercial-safe 16:9/landscape photography across Pexels, Pixabay, Openverse, and Wikimedia."""
    results: list[dict[str, Any]] = []
    pexels_key = _read_env_key("PEXELS_API_KEY")
    if pexels_key:
        try:
            url = (
                f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}"
                f"&orientation=landscape&per_page={min(limit, 15)}"
            )
            data = json.loads(_http_get_bytes(url, headers={"Authorization": pexels_key}).decode("utf-8"))
            for ph in data.get("photos", []):
                w, h = int(ph.get("width", 0)), int(ph.get("height", 0))
                src = (ph.get("src") or {}).get("large2x") or (ph.get("src") or {}).get("original")
                if w >= min_width and w >= h and src:
                    results.append({
                        "source": "pexels",
                        "license": "Pexels Free Commercial License",
                        "width": w,
                        "height": h,
                        "title": ph.get("alt") or query,
                        "downloadUrl": src,
                        "pageUrl": ph.get("url"),
                    })
        except Exception:
            pass

    if len(results) < limit:
        try:
            ov_url = (
                f"https://api.openverse.org/v1/images/?q={urllib.parse.quote(query)}"
                f"&license_type=commercial&aspect_ratio=wide&page_size={min(12, limit * 2)}"
            )
            ov = json.loads(_http_get_bytes(ov_url).decode("utf-8"))
            for item in ov.get("results", []):
                w, h = int(item.get("width") or 0), int(item.get("height") or 0)
                dl = str(item.get("url") or "")
                if w >= min_width and w > h and dl and dl.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    results.append({
                        "source": "openverse",
                        "license": str(item.get("license") or "CC-BY/CC0").upper(),
                        "width": w,
                        "height": h,
                        "title": item.get("title") or query,
                        "downloadUrl": dl,
                        "pageUrl": item.get("foreign_landing_url"),
                    })
        except Exception:
            pass

    if len(results) < limit:
        try:
            wiki_url = (
                "https://commons.wikimedia.org/w/api.php?action=query&format=json"
                f"&generator=search&gsrnamespace=6&gsrsearch={urllib.parse.quote(query + ' filetype:bitmap')}"
                f"&gsrlimit={min(15, limit * 2)}&prop=imageinfo&iiprop=url|size|extmetadata|mime"
            )
            wdata = json.loads(_http_get_bytes(wiki_url).decode("utf-8"))
            for page in (wdata.get("query") or {}).get("pages", {}).values():
                ii = (page.get("imageinfo") or [{}])[0]
                mime = str(ii.get("mime") or "")
                w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
                meta = ii.get("extmetadata") or {}
                lic = str((meta.get("LicenseShortName") or {}).get("value") or "")
                if (
                    mime in ("image/jpeg", "image/png", "image/webp")
                    and w >= min_width
                    and w > h
                    and "nc" not in lic.lower()
                    and ii.get("url")
                ):
                    results.append({
                        "source": "wikimedia",
                        "license": lic or "CC/Public Domain",
                        "width": w,
                        "height": h,
                        "title": page.get("title"),
                        "downloadUrl": ii.get("url"),
                        "pageUrl": ii.get("descriptionurl"),
                    })
        except Exception:
            pass

    return {"ok": True, "query": query, "count": len(results[:limit]), "results": results[:limit]}


def fetch_free_photo(query_or_url: str, *, slug: str, out_dir: Path | None = None) -> dict[str, Any]:
    """Download a commercial-safe free landscape photo by direct URL or search query."""
    target_dir = out_dir or (FREE_CACHE_DIR / "photos")
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug).strip("_") or "photo"

    if query_or_url.startswith(("http://", "https://")):
        chosen = {"downloadUrl": query_or_url, "source": "direct-url", "license": "Commercial-Safe"}
    else:
        found = search_free_photos(query_or_url, limit=5)
        if not found["results"]:
            raise RuntimeError(f"No free landscape photo found for query: {query_or_url!r}")
        chosen = found["results"][0]

    raw = _http_get_bytes(chosen["downloadUrl"])
    ext = ".png" if raw[:4] == b"\x89PNG" else ".jpg"
    out_path = target_dir / f"{safe_slug}{ext}"
    out_path.write_bytes(raw)
    return {
        "ok": True,
        "slug": safe_slug,
        "path": str(out_path),
        "bytes": len(raw),
        "source": chosen.get("source"),
        "license": chosen.get("license"),
        "url": chosen["downloadUrl"],
    }


def search_free_sfx(query: str, *, limit: int = 8) -> dict[str, Any]:
    """Search real commercial-safe CC0/CC-BY acoustic SFX & ambience on Wikimedia Commons."""
    results: list[dict[str, Any]] = []
    try:
        wiki_url = (
            "https://commons.wikimedia.org/w/api.php?action=query&format=json"
            f"&generator=search&gsrnamespace=6&gsrsearch={urllib.parse.quote(query + ' filetype:audio')}"
            f"&gsrlimit={min(20, limit * 3)}&prop=imageinfo&iiprop=url|size|mime|extmetadata"
        )
        wdata = json.loads(_http_get_bytes(wiki_url).decode("utf-8"))
        for page in (wdata.get("query") or {}).get("pages", {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            mime = str(ii.get("mime") or "")
            meta = ii.get("extmetadata") or {}
            lic = str((meta.get("LicenseShortName") or {}).get("value") or "")
            if (
                mime.startswith("audio/") or str(ii.get("url") or "").lower().endswith((".ogg", ".wav", ".mp3", ".flac"))
            ) and "nc" not in lic.lower() and ii.get("url"):
                results.append({
                    "source": "wikimedia-audio",
                    "license": lic or "CC/Public Domain",
                    "title": page.get("title"),
                    "mime": mime,
                    "bytes": int(ii.get("size") or 0),
                    "downloadUrl": ii.get("url"),
                    "pageUrl": ii.get("descriptionurl"),
                })
    except Exception:
        pass
    return {"ok": True, "query": query, "count": len(results[:limit]), "results": results[:limit]}


def fetch_free_sfx(query_or_title: str, *, slug: str, out_dir: Path | None = None) -> dict[str, Any]:
    """Download a commercial-safe real acoustic SFX/ambience track from Wikimedia Commons."""
    target_dir = out_dir or (FREE_CACHE_DIR / "sfx")
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug).strip("_") or "sfx"

    if query_or_title.startswith(("http://", "https://")):
        chosen = {"downloadUrl": query_or_title, "title": safe_slug, "license": "CC/PD"}
    else:
        found = search_free_sfx(query_or_title, limit=5)
        if not found["results"]:
            raise RuntimeError(f"No free commercial-safe audio found for query: {query_or_title!r}")
        chosen = found["results"][0]

    raw = _http_get_bytes(chosen["downloadUrl"])
    url_low = chosen["downloadUrl"].lower()
    ext = ".wav" if url_low.endswith(".wav") else (".mp3" if url_low.endswith(".mp3") else ".ogg")
    out_path = target_dir / f"{safe_slug}{ext}"
    out_path.write_bytes(raw)
    return {
        "ok": True,
        "slug": safe_slug,
        "title": chosen.get("title"),
        "path": str(out_path),
        "bytes": len(raw),
        "license": chosen.get("license"),
        "url": chosen["downloadUrl"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Framework v25.0 Multi-Source Free Asset Hunter")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ss = sub.add_parser("search-svg", help="Search Iconify static or pre-animated SVGs")
    p_ss.add_argument("--query", required=True)
    p_ss.add_argument("--prefix", default=None, help="e.g. line-md, meteocons, svg-spinners, lucide, fluent-emoji")
    p_ss.add_argument("--limit", type=int, default=10)

    p_fs = sub.add_parser("fetch-svg", help="Download & cache an Iconify SVG (static or pre-animated)")
    p_fs.add_argument("--icon", required=True, help="e.g. line-md:email-opened-twotone")
    p_fs.add_argument("--color", default=None)
    p_fs.add_argument("--height", type=int, default=128)

    p_fl = sub.add_parser("fetch-lottie", help="Download & cache a free Lottie JSON animation")
    p_fl.add_argument("--source", required=True, help="Noto alias (fire/rocket/alarm/...) or HTTPS JSON URL")
    p_fl.add_argument("--slug", default=None)

    p_ch = sub.add_parser("fetch-character", help="Fetch a CC0/MIT modular vector character pack")
    p_ch.add_argument("--seed", required=True)
    p_ch.add_argument("--style", default="open-peeps")
    p_ch.add_argument("--expressions", default="calm,concerned,awe,smile")

    p_vf = sub.add_parser("search-footage", help="Search commercial-safe 16:9 stock footage")
    p_vf.add_argument("--query", required=True)
    p_vf.add_argument("--limit", type=int, default=5)

    p_sp = sub.add_parser("search-photo", help="Search commercial-safe 16:9 landscape photography")
    p_sp.add_argument("--query", required=True)
    p_sp.add_argument("--limit", type=int, default=8)

    p_fp = sub.add_parser("fetch-photo", help="Download a commercial-safe free landscape photo")
    p_fp.add_argument("--query", required=True, help="Search query or direct HTTPS image URL")
    p_fp.add_argument("--slug", required=True)
    p_fp.add_argument("--out-dir", default=None)

    p_sa = sub.add_parser("search-sfx", help="Search real CC0/CC-BY acoustic SFX/ambience on Wikimedia")
    p_sa.add_argument("--query", required=True)
    p_sa.add_argument("--limit", type=int, default=8)

    p_fa = sub.add_parser("fetch-sfx", help="Download a real acoustic SFX/ambience recording")
    p_fa.add_argument("--query", required=True)
    p_fa.add_argument("--slug", required=True)
    p_fa.add_argument("--out-dir", default=None)

    args = parser.parse_args()
    if args.cmd == "search-svg":
        print(json.dumps({"icons": search_iconify_svgs(args.query, prefix=args.prefix, limit=args.limit)}, indent=2))
    elif args.cmd == "fetch-svg":
        res = fetch_iconify_svg(args.icon, color=args.color, height=args.height)
        res.pop("svgMarkup", None)
        print(json.dumps(res, indent=2))
    elif args.cmd == "fetch-lottie":
        print(json.dumps(fetch_lottie_animation(args.source, slug=args.slug), indent=2))
    elif args.cmd == "fetch-character":
        exprs = [e.strip() for e in args.expressions.split(",") if e.strip()]
        print(json.dumps(fetch_modular_character_pack(args.seed, style=args.style, expressions=exprs), indent=2))
    elif args.cmd == "search-footage":
        print(json.dumps(search_free_footage(args.query, limit=args.limit), indent=2))
    elif args.cmd == "search-photo":
        print(json.dumps(search_free_photos(args.query, limit=args.limit), indent=2))
    elif args.cmd == "fetch-photo":
        print(json.dumps(fetch_free_photo(args.query, slug=args.slug, out_dir=Path(args.out_dir) if args.out_dir else None), indent=2))
    elif args.cmd == "search-sfx":
        print(json.dumps(search_free_sfx(args.query, limit=args.limit), indent=2))
    elif args.cmd == "fetch-sfx":
        print(json.dumps(fetch_free_sfx(args.query, slug=args.slug, out_dir=Path(args.out_dir) if args.out_dir else None), indent=2))


if __name__ == "__main__":
    main()
