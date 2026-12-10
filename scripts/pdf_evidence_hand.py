#!/usr/bin/env python3
"""
@file pdf_evidence_hand.py
@description Studio Hand — Real Primary-Source PDF Harvester & Word-BBox Extractor (`pypdfium2`).

Downloads real published PDFs (arXiv papers, IMF/WEF/Goldman reports), renders crisp
300-400 DPI PNG pages via PDFium (`pypdfium2`), and extracts exact normalized [0..1]
phrase bounding boxes so the video compositor animates a real 12fps highlighter sweep
across the EXACT published words synced to narration timestamps.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PDF_CACHE_DIR = ROOT / "cache" / "pdf_evidence"
USER_AGENT = "AutonomousStudioPro/6.0 (documentary-evidence-harvester)"


def download_real_pdf(url: str, slug: str, force: bool = False) -> Path:
    PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug)
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    pdf_path = PDF_CACHE_DIR / f"{safe}_{h}.pdf"
    if pdf_path.exists() and not force and pdf_path.stat().st_size > 10_000:
        return pdf_path

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = pdf_path.with_suffix(".pdf.part")
    with urllib.request.urlopen(req, timeout=30) as resp, tmp.open("wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
    tmp.replace(pdf_path)
    return pdf_path


def render_pdf_page_with_highlights(
    pdf_url: str,
    *,
    slug: str,
    page_index: int = 0,
    highlight_phrases: list[str] | None = None,
    dpi: int = 300,
    crop_top_pct: float = 0.0,
    crop_bottom_pct: float = 1.0,
    force: bool = False,
) -> dict[str, Any]:
    """Render a real PDF page to high-DPI PNG + compute exact normalized highlight boxes."""
    import pypdfium2 as pdfium

    pdf_path = download_real_pdf(pdf_url, slug, force=force)
    doc = pdfium.PdfDocument(str(pdf_path))
    if page_index < 0 or page_index >= len(doc):
        raise IndexError(f"Page {page_index} out of range for {pdf_path} ({len(doc)} pages)")

    page = doc[page_index]
    page_w, page_h = page.get_size()  # PDF points (origin = bottom-left)

    out_png = pdf_path.with_name(f"{pdf_path.stem}_p{page_index}_{int(crop_top_pct*100)}_{int(crop_bottom_pct*100)}.png")
    scale = dpi / 72.0
    if not out_png.exists() or force:
        pil_full = page.render(scale=scale).to_pil().convert("RGB")
        fw, fh = pil_full.size
        cy0 = int(round(fh * crop_top_pct))
        cy1 = int(round(fh * crop_bottom_pct))
        cropped = pil_full.crop((0, cy0, fw, cy1))
        cropped.save(str(out_png))
        img_w, img_h = cropped.size
    else:
        from PIL import Image
        with Image.open(out_png) as im:
            img_w, img_h = im.size

    # Locate exact phrase bounding boxes via PDFium TextPage
    textpage = page.get_textpage()
    highlights: list[dict[str, Any]] = []
    clip_h_pct = max(1e-5, crop_bottom_pct - crop_top_pct)

    for phrase in (highlight_phrases or []):
        boxes: list[dict[str, float]] = []
        searcher = textpage.search(phrase, match_case=False, match_whole_word=False)
        match = searcher.get_next()
        while match is not None:
            char_idx, char_count = match
            n_rects = textpage.count_rects(char_idx, char_count)
            for r_i in range(n_rects):
                left, bottom, right, top = textpage.get_rect(r_i)
                # Convert PDF bottom-left coords to top-left normalized [0..1] relative to cropped region
                nx = left / max(1.0, page_w)
                nw = (right - left) / max(1.0, page_w)
                ny_full_top = 1.0 - (top / max(1.0, page_h))
                ny_full_bot = 1.0 - (bottom / max(1.0, page_h))
                ny = (ny_full_top - crop_top_pct) / clip_h_pct
                nh = (ny_full_bot - ny_full_top) / clip_h_pct
                if ny + nh > 0.0 and ny < 1.0:
                    boxes.append({
                        "x": round(max(0.0, nx), 5),
                        "y": round(max(0.0, ny), 5),
                        "w": round(min(1.0, nw), 5),
                        "h": round(min(1.0, nh), 5),
                    })
            # Only highlight first occurrence per phrase for crisp editorial focus
            break
        highlights.append({"phrase": phrase, "boxes": boxes})

    textpage.close()
    page.close()
    doc.close()

    return {
        "pdfPath": str(pdf_path.relative_to(ROOT)),
        "pngPath": str(out_png.relative_to(ROOT)),
        "width": img_w,
        "height": img_h,
        "pageIndex": page_index,
        "sourceUrl": pdf_url,
        "highlights": highlights,
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Real PDF Evidence Harvester (pypdfium2)")
    ap.add_argument("--url", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--phrase", action="append", default=[])
    ap.add_argument("--crop-top", type=float, default=0.0)
    ap.add_argument("--crop-bottom", type=float, default=1.0)
    args = ap.parse_args()
    res = render_pdf_page_with_highlights(
        args.url,
        slug=args.slug,
        page_index=args.page,
        highlight_phrases=args.phrase,
        crop_top_pct=args.crop_top,
        crop_bottom_pct=args.crop_bottom,
    )
    print(json.dumps(res, indent=2))
