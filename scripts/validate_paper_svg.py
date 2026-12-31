#!/usr/bin/env python3
"""
@file validate_paper_svg.py
@description Strict Craft Contract Validator & Preview Renderer for `paper-diorama-svg.v1` and `paper-cutout-actor.v1`.

Mechanically guarantees every Helium-authored SVG obeys true borderless Paper-Cutout x Kurzgesagt craft:
  - Rejects thick black GoAnimate outlines (`#000`, `#141416`, `black`, `#111` with `stroke-width >= 2.0`).
  - Requires multi-plane Z-depth (`layer-sky`, `layer-far`, `layer-mid`, `layer-foreground`) for dioramas.
  - Requires structured poses + 7 core mood expressions (incl. non-smiling `expr-neutral`/`expr-worried`/`expr-despair`) for cutout actors.
  - Requires genuine gradient modeling (`>= 3` gradients for dioramas, `>= 2` for actors) and rich vector geometry (`>= 18` primitives).
  - Optional `--preview <out.png>` renders a crisp PNG preview via Skia/resvg so Helium & Director inspect visually!
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

BLACK_STROKE_COLORS = {
    "#000", "#000000", "black", "#141416", "#111", "#111111", "#0f0f0f", "#0a0a0a", "#1a1a1a",
}

DIORAMA_REQUIRED_LAYERS = ("layer-sky", "layer-far", "layer-mid", "layer-foreground")
ACTOR_REQUIRED_GROUPS = (
    "actor-body",
    "pose-poise",
    "pose-present",
    "pose-think",
    "pose-despair",
    "actor-head",
    "expr-neutral",
    "expr-explaining",
    "expr-skeptic",
    "expr-worried",
    "expr-smug",
    "expr-shock",
    "expr-despair",
    "mouth-talk",
)

SHAPE_TAGS = {"path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_style_attr(style: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in (style or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip().lower()
    return out


def validate_paper_svg(svg_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not svg_path.is_file():
        return {"ok": False, "path": str(svg_path), "errors": [f"File not found: {svg_path}"], "warnings": []}

    raw = svg_path.read_text(encoding="utf-8")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return {"ok": False, "path": str(svg_path), "errors": [f"Invalid XML: {exc}"], "warnings": []}

    if _local(root.tag) != "svg":
        errors.append(f"Root tag must be <svg>, got <{_local(root.tag)}>")

    contract = (root.attrib.get("data-contract") or "").strip()
    vb = (root.attrib.get("viewBox") or "").strip()
    is_diorama = contract == "paper-diorama-svg.v1"
    is_actor = contract == "paper-cutout-actor.v1"
    if not (is_diorama or is_actor):
        errors.append(
            f"Missing or invalid data-contract='{contract}' (must be 'paper-diorama-svg.v1' or 'paper-cutout-actor.v1')"
        )

    if is_diorama and vb != "0 0 1920 1080":
        errors.append(f"Diorama SVG must use viewBox='0 0 1920 1080', got '{vb}'")
    if is_actor and vb != "0 0 400 520":
        errors.append(f"Cutout actor SVG must use viewBox='0 0 400 520', got '{vb}'")

    ids: set[str] = set()
    gradients = 0
    primitives = 0
    banned_strokes: list[str] = []
    prop_layers: list[str] = []

    for elem in root.iter():
        tag = _local(elem.tag)
        eid = elem.attrib.get("id")
        if eid:
            ids.add(eid)
            if eid.startswith("layer-prop-"):
                prop_layers.append(eid)
        if tag in ("linearGradient", "radialGradient"):
            gradients += 1
        if tag in SHAPE_TAGS:
            primitives += 1
            st = _parse_style_attr(elem.attrib.get("style", ""))
            stroke = (elem.attrib.get("stroke") or st.get("stroke") or "").strip().lower()
            sw_raw = (elem.attrib.get("stroke-width") or st.get("stroke-width") or "0").strip()
            m_sw = re.match(r"([0-9.]+)", sw_raw)
            sw = float(m_sw.group(1)) if m_sw else 0.0
            if stroke in BLACK_STROKE_COLORS and sw >= 2.0:
                banned_strokes.append(f"<{tag} stroke='{stroke}' stroke-width='{sw}'>")

    if banned_strokes:
        errors.append(
            f"GATE_BORDERLESS_CRAFT: Found {len(banned_strokes)} thick black GoAnimate outlines "
            f"(first: {banned_strokes[0]}). Paper-cutout x Kurzgesagt SVGs must use value contrast & gradients, NEVER black strokes >= 2px!"
        )

    if is_diorama:
        missing_layers = [lid for lid in DIORAMA_REQUIRED_LAYERS if lid not in ids]
        if missing_layers:
            errors.append(f"Missing required diorama Z-planes: {missing_layers}")
        if gradients < 3:
            errors.append(f"Diorama has only {gradients} gradients (requires >= 3 for rich lighting & depth)")
        if primitives < 20:
            errors.append(f"Diorama has only {primitives} vector primitives (requires >= 20 — no lazy boxes!)")
    elif is_actor:
        missing_groups = [gid for gid in ACTOR_REQUIRED_GROUPS if gid not in ids]
        if missing_groups:
            errors.append(f"Missing required cutout actor groups: {missing_groups}")
        if not root.attrib.get("data-lid-color"):
            errors.append("Cutout actor SVG missing data-lid-color attribute for archetype-safe blinking")
        if gradients < 2:
            errors.append(f"Cutout actor has only {gradients} gradients (requires >= 2 for directional shading)")
        if primitives < 18:
            errors.append(f"Cutout actor has only {primitives} vector primitives (requires >= 18)")

    return {
        "ok": len(errors) == 0,
        "path": str(svg_path),
        "contract": contract,
        "viewBox": vb,
        "gradients": gradients,
        "primitives": primitives,
        "propLayers": sorted(prop_layers),
        "errors": errors,
        "warnings": warnings,
    }


def render_preview_png(svg_path: Path, out_png: Path, width: int = 960) -> None:
    """Render an SVG preview cleanly using `@napi-rs/canvas` + paper craft finish."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    js = """
    import fs from 'node:fs';
    import path from 'node:path';
    import { createRequire } from 'node:module';
    const [svgPath, outPng, wStr] = process.argv.slice(1);
    const req = createRequire(import.meta.url);
    let canvasMod = null;
    for (const base of [
      path.resolve('packages/video-v5/node_modules/@napi-rs/canvas'),
      path.resolve('node_modules/@napi-rs/canvas'),
      '/Users/will/.local/lib/node_modules/@openbone/cli/node_modules/@napi-rs/canvas',
      '/usr/local/lib/node_modules/@openbone/cli/node_modules/@napi-rs/canvas',
      '/opt/homebrew/lib/node_modules/@openbone/cli/node_modules/@napi-rs/canvas',
    ]) {
      try { canvasMod = req(base); break; } catch {}
    }
    if (!canvasMod) canvasMod = await import('@napi-rs/canvas');
    const { createCanvas, loadImage } = canvasMod;
    let raw = fs.readFileSync(svgPath, 'utf8');
    // For actor previews, show poise + explaining cleanly; hide alt poses/exprs
    if (raw.includes('paper-cutout-actor.v1')) {
      raw = raw.replace(/<g\\b([^>]*)>/gi, (full, attrs) => {
        const m = /\\bid\\s*=\\s*["']([^"']+)["']/i.exec(attrs);
        if (!m) return full;
        const id = m[1];
        if ((id.startsWith('pose-') && id !== 'pose-poise') ||
            (id.startsWith('expr-') && id !== 'expr-explaining') ||
            id === 'mouth-talk') {
          const cl = attrs.replace(/\\bdisplay\\s*=\\s*["'][^"']*["']/gi, '');
          return `<g${cl} display="none">`;
        }
        return full;
      });
    }
    const vbM = /viewBox\\s*=\\s*["']\\s*([\\d.-]+)[\\s,]+([\\d.-]+)[\\s,]+([\\d.-]+)[\\s,]+([\\d.-]+)\\s*["']/i.exec(raw);
    const vw = vbM ? parseFloat(vbM[3]) : 1920;
    const vh = vbM ? parseFloat(vbM[4]) : 1080;
    const outW = Math.max(240, parseInt(wStr, 10) || 960);
    const outH = Math.round(outW * (vh / vw));
    const norm = raw.replace(/<svg\\b([^>]*)>/i, (_f, a) => {
      const s = a.replace(/\\b(?:width|height)\\s*=\\s*["'][^"']*["']/gi, '');
      return `<svg${s} width="${outW}" height="${outH}">`;
    });
    const img = await loadImage(Buffer.from(norm, 'utf8'));
    const c = createCanvas(outW, outH);
    const ctx = c.getContext('2d');
    if (raw.includes('paper-cutout-actor.v1')) {
      ctx.fillStyle = '#1B2538';
      ctx.fillRect(0, 0, outW, outH);
    }
    ctx.drawImage(img, 0, 0, outW, outH);
    fs.writeFileSync(outPng, c.toBuffer('image/png'));
    """
    subprocess.run(
        ["node", "--input-type=module", "-e", js, str(svg_path), str(out_png), str(width)],
        cwd=ROOT,
        check=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate paper-diorama-svg.v1 / paper-cutout-actor.v1 SVGs")
    ap.add_argument("svg", nargs="+", help="Path(s) to SVG file(s)")
    ap.add_argument("--preview-dir", help="Optional directory to render preview PNGs")
    ap.add_argument("--width", type=int, default=960)
    args = ap.parse_args()

    all_ok = True
    results = []
    for raw_p in args.svg:
        p = Path(raw_p)
        rep = validate_paper_svg(p)
        if not rep["ok"]:
            all_ok = False
        if args.preview_dir and p.is_file() and rep["ok"]:
            out_png = Path(args.preview_dir) / f"{p.stem}_preview.png"
            render_preview_png(p, out_png, width=args.width)
            rep["previewPng"] = str(out_png)
        results.append(rep)

    print(json.dumps({"ok": all_ok, "results": results}, indent=2, ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
