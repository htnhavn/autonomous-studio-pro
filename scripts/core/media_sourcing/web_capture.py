"""Real webpage/article capture via Chromium CDP (replaces synthetic HTML EvidenceCutoutStage)."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CAPTURE_MJS = Path(__file__).resolve().parent / "chromium_capture.mjs"
CACHE_DIR = ROOT / "cache" / "media_v10" / "web_captures"


def capture_real_webpage(
    url: str,
    *,
    focus_text: str | None = None,
    highlight_phrases: list[str] | None = None,
    slug: str | None = None,
    width: int = 1040,
    height: int = 540,
    article_mode: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    """Capture a genuine public webpage/news/report PNG (stripped of browser chrome in article_mode) + exact highlight boxes."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    phrases = [p for p in (highlight_phrases or []) if p and p.strip()]
    if focus_text and focus_text not in phrases:
        phrases = [focus_text, *phrases]

    key_blob = json.dumps(
        {"v": 2, "url": url, "focus": focus_text or "", "phrases": phrases, "w": width, "h": height, "art": article_mode},
        sort_keys=True,
    )
    h = hashlib.sha1(key_blob.encode("utf-8")).hexdigest()[:12]
    safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in (slug or "page"))[:40]
    png_path = CACHE_DIR / f"{safe_slug}_{h}.png"
    meta_path = CACHE_DIR / f"{safe_slug}_{h}.json"

    if not force and png_path.exists() and meta_path.exists() and png_path.stat().st_size > 15_000:
        return json.loads(meta_path.read_text(encoding="utf-8"))

    cmd = [
        "node",
        str(CAPTURE_MJS),
        "--url",
        url,
        "--out",
        str(png_path),
        "--width",
        str(width),
        "--height",
        str(height),
    ]
    if focus_text:
        cmd += ["--focus", focus_text]
    for ph in phrases:
        cmd += ["--highlight", ph]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not png_path.exists():
        raise RuntimeError(f"Real webpage capture failed for {url}: {proc.stderr.strip()}")

    data = json.loads(proc.stdout)
    rel_png = str(png_path.relative_to(ROOT)) if png_path.is_relative_to(ROOT) else str(png_path)
    result = {
        "ok": True,
        "kind": "real_webpage_capture",
        "imagePath": str(png_path),
        "relPath": rel_png,
        "width": data.get("width", width * 2),
        "height": data.get("height", height * 2),
        "aspectRatio": data.get("aspectRatio", round(width / height, 4)),
        "title": data.get("title") or url,
        "url": data.get("url") or url,
        "highlightBoxes": data.get("highlightBoxes") or [],
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "citation": {
            "kind": "webpage",
            "title": data.get("title") or url,
            "url": data.get("url") or url,
        },
    }
    meta_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
