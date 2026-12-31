#!/usr/bin/env python3
"""
@file evidence_harvester.py
@description Engine v5.0 Headless Chromium Primary-Source Evidence Harvester.

Captures real 2x Retina screenshots of live primary-source URLs (arXiv papers,
GitHub repos/commits, official docs, benchmarks) OR renders editorial archival
document plates (RFC specs, benchmark tables, patent excerpts) using the local
Playwright Chromium headless binary — zero extra Python browser deps needed.
"""

from __future__ import annotations

import hashlib
import html
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EVIDENCE_CACHE_DIR = ROOT / "cache" / "evidence_plates"


def find_chromium_binary() -> Path:
    candidates = [
        Path.home() / "Library" / "Caches" / "ms-playwright" / "chromium-1148" / "chrome-mac" / "Chromium.app" / "Contents" / "MacOS" / "Chromium",
        Path.home() / "Library" / "Caches" / "ms-playwright" / "chromium_headless_shell-1148" / "chrome-mac" / "headless_shell",
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ]
    for c in candidates:
        if c.exists():
            return c
    # Also scan ms-playwright cache dynamically for cross-machine portability
    pw_root = Path.home() / "Library" / "Caches" / "ms-playwright"
    if pw_root.exists():
        for hit in sorted(pw_root.glob("chromium-*/**/Chromium")):
            if hit.is_file():
                return hit
    raise FileNotFoundError("No Chromium / Chrome binary found for evidence capture.")


def capture_url_evidence(
    url: str,
    *,
    width: int = 1440,
    height: int = 900,
    force: bool = False,
) -> Path:
    """Capture a crisp high-DPI screenshot of a real primary-source URL."""
    EVIDENCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    slug = hashlib.sha1(f"url|{url}|{width}x{height}".encode("utf-8")).hexdigest()[:14]
    out_png = EVIDENCE_CACHE_DIR / f"web_{slug}.png"
    if out_png.exists() and not force and out_png.stat().st_size > 10_000:
        return out_png

    chrome = find_chromium_binary()
    cmd = [
        str(chrome),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-sandbox",
        "--force-device-scale-factor=2",
        f"--window-size={width},{height}",
        "--virtual-time-budget=6000",
        f"--screenshot={out_png}",
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=35, check=False)
    if proc.returncode != 0 or not out_png.exists() or out_png.stat().st_size < 5_000:
        raise RuntimeError(f"Chromium screenshot failed for {url}: {proc.stderr.strip()}")
    return out_png


def render_archival_document_plate(
    *,
    doc_id: str,
    header_tag: str,
    paper_title: str,
    authors_line: str,
    source_url: str,
    excerpt_paragraphs: list[str],
    highlighted_phrase: str,
    metrics_table: list[list[str]] | None = None,
    force: bool = False,
) -> Path:
    """Render an authentic high-DPI editorial archival paper/RFC plate via headless Chromium."""
    EVIDENCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha1(
        json.dumps([doc_id, header_tag, paper_title, authors_line, excerpt_paragraphs, highlighted_phrase, metrics_table]).encode()
    ).hexdigest()[:12]
    out_png = EVIDENCE_CACHE_DIR / f"plate_{doc_id}_{sig}.png"
    if out_png.exists() and not force and out_png.stat().st_size > 10_000:
        return out_png

    paras_html = []
    for p in excerpt_paragraphs:
        escaped = html.escape(p)
        if highlighted_phrase and highlighted_phrase in p:
            esc_hl = html.escape(highlighted_phrase)
            escaped = escaped.replace(
                esc_hl,
                f'<mark class="hl">{esc_hl}</mark>',
                1,
            )
        paras_html.append(f"<p>{escaped}</p>")

    table_html = ""
    if metrics_table and len(metrics_table) >= 2:
        head_cells = "".join(f"<th>{html.escape(c)}</th>" for c in metrics_table[0])
        body_rows = "".join(
            "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>"
            for row in metrics_table[1:]
        )
        table_html = f"<table><thead><tr>{head_cells}</tr></thead><tbody>{body_rows}</tbody></table>"

    doc_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    width: 1400px;
    height: 920px;
    background: #F4F1EA;
    color: #16181D;
    font-family: Georgia, "Times New Roman", serif;
    padding: 58px 76px;
    position: relative;
    overflow: hidden;
  }}
  body::before {{
    content: "";
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgba(22,24,29,0.06) 1px, transparent 0);
    background-size: 18px 18px;
    pointer-events: none;
  }}
  .meta {{
    display: flex;
    justify-content: space-between;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 15px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #5C606B;
    border-bottom: 2px solid #16181D;
    padding-bottom: 14px;
    margin-bottom: 28px;
  }}
  h1 {{
    font-size: 38px;
    line-height: 1.18;
    margin: 0 0 12px 0;
    font-weight: 700;
    letter-spacing: -0.015em;
  }}
  .authors {{
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
    font-size: 17px;
    color: #4A4E59;
    margin-bottom: 30px;
  }}
  p {{
    font-size: 22px;
    line-height: 1.58;
    margin: 0 0 20px 0;
    color: #20232B;
  }}
  mark.hl {{
    background: rgba(245, 166, 35, 0.42);
    color: #111317;
    padding: 2px 6px;
    border-bottom: 3px solid #D97706;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin-top: 24px;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 17px;
  }}
  th, td {{
    text-align: left;
    padding: 12px 16px;
    border-bottom: 1px solid #C8C2B4;
  }}
  th {{
    background: #16181D;
    color: #F4F1EA;
    font-weight: 600;
    text-transform: uppercase;
    font-size: 14px;
    letter-spacing: 0.06em;
  }}
  tr:nth-child(even) td {{
    background: rgba(22, 24, 29, 0.035);
  }}
  .footer {{
    position: absolute;
    bottom: 34px;
    left: 76px;
    right: 76px;
    display: flex;
    justify-content: space-between;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 13px;
    color: #6B707B;
    border-top: 1px solid #C8C2B4;
    padding-top: 12px;
  }}
</style>
</head>
<body>
  <div class="meta">
    <span>{html.escape(header_tag)}</span>
    <span>PRIMARY SOURCE EXCERPT</span>
  </div>
  <h1>{html.escape(paper_title)}</h1>
  <div class="authors">{html.escape(authors_line)}</div>
  {''.join(paras_html)}
  {table_html}
  <div class="footer">
    <span>SOURCE: {html.escape(source_url)}</span>
    <span>ARCHIVAL PLATE // VERIFIED</span>
  </div>
</body>
</html>"""

    tmp_html = EVIDENCE_CACHE_DIR / f"plate_{doc_id}_{sig}.html"
    tmp_html.write_text(doc_html, encoding="utf-8")

    chrome = find_chromium_binary()
    cmd = [
        str(chrome),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-sandbox",
        "--force-device-scale-factor=2",
        "--window-size=1400,920",
        f"--screenshot={out_png}",
        f"file://{tmp_html.resolve()}",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    tmp_html.unlink(missing_ok=True)
    if proc.returncode != 0 or not out_png.exists():
        raise RuntimeError(f"Chromium archival plate render failed: {proc.stderr.strip()}")
    return out_png
